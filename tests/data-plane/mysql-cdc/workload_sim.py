#!/usr/bin/env python3
"""MySQL 业务场景模拟器（orders / order_items / payments）。

目标：针对启用了 binlog（ROW/FULL）的 MySQL 8.4 业务库写入一组成体系的
下单 → 明细 → 支付 → 取消 → 删除 操作，供 cdc_reader.py 捕获 CDC 事件。

用法（先起 cdc_reader.py 再运行）：
    python workload_sim.py --host 127.0.0.1 --port 13306 --orders 16 --seed 42
依赖：pymysql（见 requirements.txt）。
"""
from __future__ import annotations

import argparse
import json
import random
from typing import Any

import pymysql

DDL = [
    "DROP TABLE IF EXISTS order_items",
    "DROP TABLE IF EXISTS payments",
    "DROP TABLE IF EXISTS orders",
    """CREATE TABLE orders (
        order_id BIGINT PRIMARY KEY,
        customer_id INT NOT NULL,
        status VARCHAR(16) NOT NULL,
        amount DECIMAL(10, 2) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE order_items (
        item_id BIGINT PRIMARY KEY,
        order_id BIGINT NOT NULL,
        sku VARCHAR(24) NOT NULL,
        qty INT NOT NULL,
        price DECIMAL(10, 2) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
    """CREATE TABLE payments (
        payment_id BIGINT PRIMARY KEY,
        order_id BIGINT NOT NULL,
        method VARCHAR(16) NOT NULL,
        amount DECIMAL(10, 2) NOT NULL,
        status VARCHAR(16) NOT NULL
    ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4""",
]

SKUS = ["SKU-1001", "SKU-1002", "SKU-1003", "SKU-2001", "SKU-2002"]
PRICES = [9.90, 19.90, 29.90, 59.00]
METHODS = ["ALIPAY", "WECHAT", "CARD"]


def bump(expected: dict[str, dict[str, int]], table: str, op: str) -> None:
    expected.setdefault(table, {"c": 0, "u": 0, "d": 0})
    expected[table][op] += 1


def execute(cursor: Any, expected: dict[str, dict[str, int]], table: str, op: str, sql: str, params: tuple) -> None:
    cursor.execute(sql, params)
    bump(expected, table, op)


def run(args: argparse.Namespace) -> dict:
    rng = random.Random(args.seed)
    conn = pymysql.connect(
        host=args.host,
        port=args.port,
        user=args.user,
        password=args.password,
        database=args.db,
        charset="utf8mb4",
        autocommit=False,
    )
    expected: dict[str, dict[str, int]] = {}
    try:
        with conn.cursor() as cur:
            for ddl in DDL:
                cur.execute(ddl)
            conn.commit()
            for i in range(1, args.orders + 1):
                order_id = i
                customer_id = 1000 + rng.randrange(50)
                execute(cur, expected, "orders", "c",
                        "INSERT INTO orders(order_id, customer_id, status, amount) VALUES(%s,%s,%s,%s)",
                        (order_id, customer_id, "CREATED", 0))
                total = 0.0
                for j in range(1 + rng.randrange(3)):
                    item_id = order_id * 10 + j
                    qty = 1 + rng.randrange(4)
                    price = rng.choice(PRICES)
                    total += price * qty
                    execute(cur, expected, "order_items", "c",
                            "INSERT INTO order_items(item_id, order_id, sku, qty, price) VALUES(%s,%s,%s,%s,%s)",
                            (item_id, order_id, rng.choice(SKUS), qty, price))
                execute(cur, expected, "orders", "u",
                        "UPDATE orders SET amount=%s WHERE order_id=%s", (round(total, 2), order_id))
                if i % 3 == 0:
                    execute(cur, expected, "payments", "c",
                            "INSERT INTO payments(payment_id, order_id, method, amount, status) VALUES(%s,%s,%s,%s,%s)",
                            (order_id, order_id, rng.choice(METHODS), round(total, 2), "SUCCESS"))
                    execute(cur, expected, "orders", "u",
                            "UPDATE orders SET status=%s WHERE order_id=%s", ("PAID", order_id))
                if i % 5 == 0:
                    execute(cur, expected, "orders", "u",
                            "UPDATE orders SET status=%s WHERE order_id=%s", ("CANCELLED", order_id))
                if i % 7 == 0:
                    execute(cur, expected, "order_items", "d",
                            "DELETE FROM order_items WHERE item_id=%s", (order_id * 10,))
                if i % 33 == 0:
                    execute(cur, expected, "payments", "d",
                            "DELETE FROM payments WHERE order_id=%s", (order_id,))
                conn.commit()
        conn.commit()
        with conn.cursor() as cur:
            counts = {}
            for table in ("orders", "order_items", "payments"):
                cur.execute(f"SELECT COUNT(*) FROM {table}")
                counts[table] = int(cur.fetchone()[0])
    finally:
        conn.close()
    total_expected = sum(sum(v.values()) for v in expected.values())
    return {
        "orders_requested": args.orders,
        "seed": args.seed,
        "expected_events": expected,
        "total_expected_events": total_expected,
        "final_row_counts": counts,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="MySQL 业务场景模拟器（产生 binlog CDC 事件）")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=13306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="")
    parser.add_argument("--db", default="biz")
    parser.add_argument("--orders", type=int, default=16)
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    print("WORKLOAD_SUMMARY " + json.dumps(run(args), ensure_ascii=False, sort_keys=True))


if __name__ == "__main__":
    main()
