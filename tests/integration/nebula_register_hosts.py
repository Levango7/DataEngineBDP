"""把集成栈里的 NebulaGraph storage 主机登记到 metad（一次性引导脚本）.

NebulaGraph 3.x 的 storaged 不会自动注册：没有 ``ADD HOSTS <storaged>:9779`` 时，
storaged 一直报 ``Heartbeat failed, status:Machine not existed!``，host 状态是
OFFLINE，CREATE SPACE 也无法选主/分配分区。官方镜像不带 nebula-console，所以这里
直接用 ``nebula3-python``（已由 knowledge-engine 镜像的 ``.[nebula]`` extra 安装）。

容器启动命令是 ``python /app/nebula_register_hosts.py && exec python main.py``。
脚本幂等：重建容器再次启动会得到 ``Existed!``，视为已登记并继续等待 ONLINE。
"""
from __future__ import annotations

import os
import sys
import time

from nebula3.Config import Config
from nebula3.gclient.net import ConnectionPool


def _connect(host: str, port: int, user: str, password: str):
    config = Config()
    config.max_connection_pool_size = 4
    pool = ConnectionPool()
    if not pool.init([(host, port)], config):
        raise RuntimeError(f"NebulaGraph ConnectionPool.init failed: {host}:{port}")
    session = pool.get_session(user, password)
    if not session.ping():
        raise RuntimeError(f"NebulaGraph session ping failed: {host}:{port}")
    return pool, session


def _show_hosts_online(session, expected_prefix: str) -> bool:
    """SHOW HOSTS 中至少有一行 host 以 expected_prefix 开头且状态 ONLINE。"""
    resp = session.execute("SHOW HOSTS")
    if not resp.is_succeeded():
        return False
    for row in resp.rows() or []:
        vals = [v.get_sVal().decode("utf-8", "replace") if v.getType() == v.SVAL else str(v) for v in row.values]
        text = " ".join(vals)
        if expected_prefix in text and "ONLINE" in text:
            return True
    return False


def main() -> int:
    host = os.getenv("NEBULA_GRAPH_HOST", "nebula-graphd")
    port = int(os.getenv("NEBULA_GRAPH_PORT", "9669"))
    user = os.getenv("NEBULA_USER", "root")
    password = os.getenv("NEBULA_PASSWORD", "nebula")
    storage_hosts = [h.strip() for h in os.getenv("NEBULA_STORAGE_HOSTS", "nebula-storaged:9779").split(",") if h.strip()]
    timeout = float(os.getenv("NEBULA_REGISTER_TIMEOUT_SECS", "120"))
    deadline = time.monotonic() + timeout
    last_error = ""

    while time.monotonic() < deadline:
        try:
            pool, session = _connect(host, port, user, password)
            try:
                for item in storage_hosts:
                    storage_host, _, storage_port = item.rpartition(":")
                    resp = session.execute(f'ADD HOSTS "{storage_host}":{storage_port}')
                    error = resp.error_msg() or ""
                    if not resp.is_succeeded() and "exist" not in error.lower():
                        raise RuntimeError(f"ADD HOSTS {item} failed: {error}")
                for item in storage_hosts:
                    prefix = item.rpartition(":")[0]
                    while time.monotonic() < deadline:
                        if _show_hosts_online(session, prefix):
                            break
                        time.sleep(1)
                    else:
                        raise RuntimeError(f"storaged {item} 未在 {timeout:g}s 内变为 ONLINE")
                print(f"NebulaGraph storage hosts ONLINE: {', '.join(storage_hosts)}", flush=True)
                return 0
            finally:
                session.release()
                pool.close()
        except Exception as exc:  # noqa: BLE001 - 报告最后一次连接/注册错误后重试
            last_error = str(exc)
            print(f"waiting for NebulaGraph to accept ADD HOSTS: {last_error}", file=sys.stderr, flush=True)
            time.sleep(2)

    print(f"nebula host registration timed out after {timeout:g}s: {last_error}", file=sys.stderr, flush=True)
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
