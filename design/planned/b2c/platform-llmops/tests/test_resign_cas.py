"""HA 多副本重签去重锁（PG 行级 CAS）行为对账.

场景：多 replica 同轮命中 TTL 窗口 ⇒ 只有一个 CAS 命中执行重签，其余跳过；
失败回滚后另一 replica 可重试（保留「失败下轮重试」语义）。
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone

from test_inference_orchestrator import _orch, _presigned_for

from llmops.services.frontend_store import FrontendContractStore


def _old() -> str:
    return (datetime.now(timezone.utc) - timedelta(seconds=1800)).isoformat()


def _get(store: FrontendContractStore, tenant: str, sid: str) -> dict:
    return next(s for s in store.list_inference(tenant) if s.get("id") == sid)


def test_signed_at_cas_memory_semantics() -> None:
    """内存版 CAS：命中改值、未命中跳过、缺键按空串对齐."""
    store = FrontendContractStore()
    svc = store.deploy_inference("t1", {"modelName": "m"})
    store.patch_inference("t1", svc["id"], {"modelUrlSignedAt": "v1"})
    # 命中：v1 → v2
    assert store.patch_inference_signed_at_cas("t1", svc["id"], "v1", "v2") is True
    assert _get(store, "t1", svc["id"])["modelUrlSignedAt"] == "v2"
    # 未命中（旧值已被改）：v1 → v3 跳过
    assert store.patch_inference_signed_at_cas("t1", svc["id"], "v1", "v3") is False
    assert _get(store, "t1", svc["id"])["modelUrlSignedAt"] == "v2"
    # 缺键按空串：新 svc 无 modelUrlSignedAt 键 ⇒ 旧值 '' 命中
    svc2 = store.deploy_inference("t1", {"modelName": "m2"})
    assert store.patch_inference_signed_at_cas("t1", svc2["id"], "", "v1") is True


def test_resign_cas_dedup_two_replicas() -> None:
    """两 replica 同轮判定：A 执行重签（k8s patch），B CAS 未命中跳过（零新增调用）."""
    orch, store, fake = _orch()
    svc = orch.deploy("t1", {"modelName": "m"}, model_url=_presigned_for("demo-bucket", "models/qwen.gguf"))
    old = _old()
    store.patch_inference("t1", svc["id"], {"modelUrlSignedAt": old})
    view = orch._find("t1", svc["id"])

    # replica A：CAS 命中 ⇒ 执行重签
    orch._resign_if_needed("t1", svc["id"], view)
    patches_a = [c for c in fake.calls if c[0] == "patch_secret"]
    assert len(patches_a) == 1
    new_signed_at = orch._find("t1", svc["id"])["modelUrlSignedAt"]
    assert new_signed_at != old

    # replica B：同轮 CAS（旧值已被 A 改掉）⇒ 未命中跳过，k8s 零新增调用
    calls_before = len(fake.calls)
    orch._resign_if_needed("t1", svc["id"], view)  # view 里 signedAt 仍是旧值（B 视角）
    assert len(fake.calls) == calls_before  # 无新增 k8s 调用（去重生效）


def test_resign_failure_rollback_allows_retry() -> None:
    """重签失败（k8s patch 抛错）⇒ signedAt 回滚旧值，另一 replica 可重试."""
    orch, store, fake = _orch()
    svc = orch.deploy("t1", {"modelName": "m"}, model_url=_presigned_for("demo-bucket", "models/qwen.gguf"))
    old = _old()
    store.patch_inference("t1", svc["id"], {"modelUrlSignedAt": old})
    view = orch._find("t1", svc["id"])

    # 让 k8s patch 抛错（非 404），触发失败回滚
    def _boom(**kwargs):
        raise RuntimeError("k8s api down")

    fake.patch_namespaced_secret = _boom
    orch._resign_if_needed("t1", svc["id"], view)
    # 回滚后 signedAt 仍为旧值（可被下一 replica 重试）
    assert orch._find("t1", svc["id"])["modelUrlSignedAt"] == old

    # 另一 replica 用健康 k8s client 重试成功（不覆盖成 boom 的那个）
    orch2, _, _ = _orch()
    orch2._store = store  # 共享 store（PG 语义）
    orch2._resign_if_needed("t1", svc["id"], view)
    assert orch._find("t1", svc["id"])["modelUrlSignedAt"] != old
