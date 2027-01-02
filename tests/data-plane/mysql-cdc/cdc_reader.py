#!/usr/bin/env python3
"""MySQL binlog CDC 消费器（pymysqlreplication）→ JSONL 事件流。

用法（先启动本脚本，再跑 workload_sim.py）：
    python cdc_reader.py --host 127.0.0.1 --port 13306 --out cdc-events.jsonl --idle-timeout 6
输出：每行一条 CDC 事件 {"ts","schema","table","op","before","after"}；
结束打印 CDC_SUMMARY {...} 并写 <out>.summary.json（含 by_op/by_table 计数）。
依赖：pymysql、mysql-replication（见 requirements.txt）。
"""
from __future__ import annotations

import argparse
import json
import time
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Any

from pymysqlreplication import BinLogStreamReader
from pymysqlreplication.row_event import DeleteRowsEvent, UpdateRowsEvent, WriteRowsEvent


def json_default(value: Any) -> Any:
    if isinstance(value, Decimal):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, (bytes, bytearray)):
        return value.decode("utf-8", "replace")
    return str(value)


def main() -> None:
    parser = argparse.ArgumentParser(description="MySQL binlog → JSONL CDC 事件消费器")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=13306)
    parser.add_argument("--user", default="root")
    parser.add_argument("--password", default="")
    parser.add_argument("--schema", default="biz")
    parser.add_argument("--tables", default="orders,order_items,payments")
    parser.add_argument("--out", default="cdc-events.jsonl")
    parser.add_argument("--server-id", type=int, default=4242)
    parser.add_argument("--idle-timeout", type=float, default=6.0)
    parser.add_argument("--max-seconds", type=float, default=90.0)
    args = parser.parse_args()
    tables = [t.strip() for t in args.tables.split(",") if t.strip()]

    stream = BinLogStreamReader(
        connection_settings={
            "host": args.host,
            "port": args.port,
            "user": args.user,
            "passwd": args.password,
            "charset": "utf8mb4",
        },
        server_id=args.server_id,
        blocking=False,
        resume_stream=True,
        only_schemas=[args.schema],
        only_tables=tables,
        only_events=[WriteRowsEvent, UpdateRowsEvent, DeleteRowsEvent],
    )
    started = time.time()
    last_event_at: float | None = None
    counts: dict[str, Any] = {"read": 0, "by_op": {"c": 0, "u": 0, "d": 0}, "by_table": {}}
    summary_path = args.out + ".summary.json"

    with open(args.out, "w", encoding="utf-8") as fh:

        def emit(op: str, table: str, before: dict, after: dict) -> None:
            ev = {
                "ts": datetime.now(timezone.utc).isoformat(),
                "schema": args.schema,
                "table": table,
                "op": op,
                "before": before,
                "after": after,
            }
            fh.write(json.dumps(ev, ensure_ascii=False, default=json_default) + "\n")
            counts["read"] += 1
            counts["by_op"][op] += 1
            counts["by_table"][table] = counts["by_table"].get(table, 0) + 1
            fh.flush()

        print("CDC_READER_READY", flush=True)
        try:
            while True:
                event = stream.fetchone()
                now = time.time()
                if event is None:
                    if last_event_at is not None and now - last_event_at > args.idle_timeout:
                        break
                    if now - started > args.max_seconds:
                        break
                    time.sleep(0.2)
                    continue
                last_event_at = now
                if isinstance(event, WriteRowsEvent):
                    for row in event.rows:
                        emit("c", event.table, {}, row["values"])
                elif isinstance(event, UpdateRowsEvent):
                    for row in event.rows:
                        emit("u", event.table, row["before_values"], row["after_values"])
                elif isinstance(event, DeleteRowsEvent):
                    for row in event.rows:
                        emit("d", event.table, row["values"], {})
        finally:
            stream.close()

    counts["out"] = args.out
    with open(summary_path, "w", encoding="utf-8") as sf:
        json.dump(counts, sf, ensure_ascii=False, sort_keys=True)
    print("CDC_SUMMARY " + json.dumps(counts, ensure_ascii=False, sort_keys=True), flush=True)


if __name__ == "__main__":
    main()
