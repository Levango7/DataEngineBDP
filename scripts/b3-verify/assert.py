#!/usr/bin/env python3
"""B3 运行时断言：对真实 APISIX 验证生成物里绑定的插件确实生效。

断言按配置实际内容自适应：
  - 有 limit-req 的路由  → 基线 200，突发洪泛应出现 429
  - 有 jwt-auth 的路由   → 无/错/过期 token 401；带 key claim 的合法 token 200
  - 有 ip-restriction    → 白名单来源（127.0.0.1）放行，不应 403

密钥不硬编码：从容器内已加载的 consumer 配置读取。
"""
import base64
import hashlib
import hmac
import json
import subprocess
import sys
import time
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor

import yaml

BASE = "http://127.0.0.1:19080"
results: list[tuple[bool, str]] = []


def check(cond: bool, msg: str) -> None:
    results.append((cond, msg))
    print(("PASS  " if cond else "FAIL  ") + msg)


def load_cfg() -> dict:
    out = subprocess.run(
        ["docker", "exec", "b3-apisix", "cat", "/usr/local/apisix/conf/apisix.yaml"],
        capture_output=True, text=True).stdout
    return yaml.safe_load(out.replace("#END", ""))


def b64(b: bytes) -> str:
    return base64.urlsafe_b64encode(b).rstrip(b"=").decode()


def make_jwt(secret: str, consumer_key: str, exp_delta: int = 3600,
             with_key_claim: bool = True) -> str:
    payload = {"exp": int(time.time()) + exp_delta, "sub": "b3-verify"}
    if with_key_claim:
        payload["key"] = consumer_key
    header = {"alg": "HS256", "typ": "JWT"}
    h = b64(json.dumps(header, separators=(",", ":")).encode())
    p = b64(json.dumps(payload, separators=(",", ":")).encode())
    sig = b64(hmac.new(secret.encode(), f"{h}.{p}".encode(), hashlib.sha256).digest())
    return f"{h}.{p}.{sig}"


def get(uri: str, token: str | None = None) -> int:
    req = urllib.request.Request(BASE + uri)
    if token:
        req.add_header("Authorization", "Bearer " + token)
    try:
        # 核实依据：URL=BASE+uri；BASE 来自 b3-verify 本地配置（验证者可控），uri 为脚本内写死的 /v1 路径，非终端用户输入；仅本机验证脚本。
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return -1


def post(uri: str) -> int:
    """B1：AK/SK 调用为 POST，且不经网关 jwt-auth（应用层 X-API-Key 鉴权）。"""
    req = urllib.request.Request(BASE + uri, data=b"{}", method="POST")
    try:
        # 核实依据：同 get()：URL=BASE+uri，BASE 为 b3-verify 本地配置，uri 为脚本内常量，非终端用户输入。
        # nosemgrep: python.lang.security.audit.dynamic-urllib-use-detected.dynamic-urllib-use-detected
        with urllib.request.urlopen(req, timeout=5) as r:
            return r.status
    except urllib.error.HTTPError as e:
        return e.code
    except Exception:
        return -1


def base_uri(uri: str) -> str:
    return uri.split("/**")[0].rstrip("/")


def main() -> int:
    cfg = load_cfg()
    consumer = cfg["consumers"][0]["plugins"]["jwt-auth"]
    secret, ckey = consumer["secret"], consumer["key"]

    by_kind: dict[str, str] = {}
    for r in cfg["routes"]:
        p = r.get("plugins") or {}
        for kind in ("jwt-auth", "limit-req", "ip-restriction"):
            if kind in p and kind not in by_kind:
                by_kind[kind] = base_uri(r["uri"])
    print("被测路由：" + ", ".join(f"{k}={v}" for k, v in by_kind.items()))
    print(f"consumer：username={cfg['consumers'][0]['username']} key={ckey} "
          f"secret_len={len(secret)}")

    # ---- limit-req ----
    if "limit-req" in by_kind:
        uri = by_kind["limit-req"]
        # 若该路由同时开了 jwt-auth，必须带合法 token 才能走到限流阶段
        route_plugins = next(r["plugins"] for r in cfg["routes"]
                             if base_uri(r["uri"]) == uri)
        tok = make_jwt(secret, ckey) if "jwt-auth" in route_plugins else None
        check(get(uri, tok) == 200, f"{uri} 基线应 200")
        # 串行请求速率达不到 rate=100/s，必须并发才能越过 burst 门槛
        with ThreadPoolExecutor(max_workers=24) as ex:
            codes = list(ex.map(lambda _: get(uri, tok), range(600)))
        check(429 in codes, f"{uri} 并发洪泛应出现 429（实测 {codes.count(429)}/600）")

    # ---- jwt-auth ----
    if "jwt-auth" in by_kind:
        uri = by_kind["jwt-auth"]
        check(get(uri) == 401, f"{uri} 无 token 应 401")
        check(get(uri, make_jwt(secret, ckey, with_key_claim=False)) == 401,
              f"{uri} 缺 key claim 的 token 应 401（这正是开关开启前必须补 claim 的原因）")
        check(get(uri, make_jwt("wrong-secret", ckey)) == 401, f"{uri} 错签名 应 401")
        check(get(uri, make_jwt(secret, ckey, exp_delta=-60)) == 401, f"{uri} 过期 应 401")
        check(get(uri, make_jwt(secret, ckey)) == 200,
              f"{uri} 合法 token（含 key claim）应 200")
    else:
        print("SKIP  jwt-auth 未启用（STATUS gateway.auth.enforce_jwt=false）")

    # ---- ip-restriction ----
    if "ip-restriction" in by_kind:
        uri = by_kind["ip-restriction"]
        code = get(uri)
        check(code != 403, f"{uri} 白名单来源不应 403（实际 {code}）")

    # ---- B1：AK/SK 豁免路由（更具体路由不带 jwt-auth，POST 应放行）----
    aksk_routes = [r for r in cfg["routes"]
                   if r["uri"] == "/api/v1/apis/*/call"]
    if aksk_routes:
        uri = aksk_routes[0]["uri"]
        check("jwt-auth" not in (aksk_routes[0].get("plugins") or {}),
              f"{uri} 不应带 jwt-auth（AK/SK 走应用层鉴权）")
        check(post("/api/v1/apis/foo/call") == 200,
              f"{uri} 无 JWT 的 POST 应放行到上游（不是 401）")

    failed = [m for ok, m in results if not ok]
    print(f"\n结果：{len(results)-len(failed)} passed / {len(failed)} failed")
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())