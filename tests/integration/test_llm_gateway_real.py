"""LLM Gateway（platform/llm-gateway）集成验证 —— 真实 OpenAI 兼容上游 chat 往返.

默认 skip：CI 没有真实上游凭据，也不允许访问本机 127.0.0.1 的模型网关。
本地验收时显式设置 ``LLM_GATEWAY_REAL_URL``（一个已配置真实 qianwen provider 的
llm-gateway 实例），可使用本机 DSH 已配好的 OpenAI 兼容网关作为上游：

    LLM_GATEWAY_REAL_URL=http://127.0.0.1:18085 \
    LLM_GATEWAY_REAL_MODEL=openrouter/liquid/lfm-3-1.7b:free \
    pytest -q tests/integration/test_llm_gateway_real.py -s

该测试只发一个小请求（max_tokens 默认 256），不保存/打印凭据；真实上游的 token
消耗计入运行者配置的额度。由于 CI 不执行真实上游路径，本测试不能作为 B0
c2_real_dep 的 CI 证据——这需要把上游凭据配进 GitHub Actions Secret 或自托管 runner。
"""
from __future__ import annotations

import os
import time

import httpx
import jwt
import pytest

REAL_URL = os.environ.get("LLM_GATEWAY_REAL_URL", "").rstrip("/")
REAL_MODEL = os.environ.get("LLM_GATEWAY_REAL_MODEL", "openrouter/liquid/lfm-3-1.7b:free")
REAL_MAX_TOKENS = int(os.environ.get("LLM_GATEWAY_REAL_MAX_TOKENS", "256"))
JWT_SECRET = os.environ.get("JWT_SECRET", "it-test-jwt-secret-at-least-32-bytes-long")
JWT_ISSUER = os.environ.get("JWT_ISSUER", "shuqing-bigdata")

pytestmark = pytest.mark.skipif(
    not REAL_URL,
    reason="LLM_GATEWAY_REAL_URL 未设置：真实 LLM 上游验收仅在本地/配了 Secret 的环境执行",
)


def _auth_headers() -> dict[str, str]:
    now = int(time.time())
    token = jwt.encode(
        {
            "iss": JWT_ISSUER,
            "sub": "it-llm-gateway-real",
            "tenantId": "it-test-tenant",
            "role": "admin",
            "iat": now,
            "exp": now + 900,
        },
        JWT_SECRET,
        algorithm="HS256",
    )
    return {"Authorization": f"Bearer {token}"}


def test_health_reports_real_upstream_up() -> None:
    """gateway 的 /health 必须显示 qianwen 真实上游健康（不是 DEGRADED/mock）。"""
    resp = httpx.get(f"{REAL_URL}/health", timeout=30.0)
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("component") == "llm-gateway"
    assert body.get("status") == "UP", body
    assert "qianwen" in (body.get("providers") or []), body


def test_auth_required_without_bearer() -> None:
    """真实模式下未带 Bearer token 的业务请求必须 401（JWT_DEV_MODE=false）。"""
    resp = httpx.post(
        f"{REAL_URL}/v1/chat/completions",
        json={
            "model": REAL_MODEL,
            "messages": [{"role": "user", "content": "hi"}],
            "max_tokens": 1,
        },
        timeout=10.0,
    )
    assert resp.status_code == 401, resp.text


def test_real_chat_roundtrip_through_gateway() -> None:
    """经 gateway → 真实上游返回非空 assistant 内容，usage 有真实 token 计数。"""
    resp = httpx.post(
        f"{REAL_URL}/v1/chat/completions",
        headers=_auth_headers(),
        json={
            "model": REAL_MODEL,
            "messages": [{"role": "user", "content": "Reply with exactly one word: pong"}],
            "max_tokens": REAL_MAX_TOKENS,
            "temperature": 0,
            "stream": False,
        },
        timeout=90.0,
    )
    assert resp.status_code == 200, resp.text
    body = resp.json()
    assert body.get("object") == "chat.completion", body
    assert body.get("model") == REAL_MODEL, body
    choices = body.get("choices") or []
    assert choices, body
    message = choices[0].get("message") or {}
    content = message.get("content")
    assert isinstance(content, str) and content.strip(), body
    usage = body.get("usage") or {}
    assert int(usage.get("total_tokens") or 0) > 0, body
    print(
        "LLM_GATEWAY_REAL_CHAT "
        f"status={resp.status_code} model={body.get('model')} finish={choices[0].get('finish_reason')} "
        f"prompt_tokens={usage.get('prompt_tokens')} completion_tokens={usage.get('completion_tokens')} "
        f"total_tokens={usage.get('total_tokens')} content={content.strip()!r}"
    )
