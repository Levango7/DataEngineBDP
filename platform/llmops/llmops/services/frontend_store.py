"""前端契约视图的租户内存存储（台账 #1b / llmops 单一权威）。

背景：网关 `/api/v1/llmops` 此前指向 `encaps-layer`（其 `LLMOpsService` 自持 4 个仓储，
与本服务重复）。裁决「以专用服务为权威」后，`llmops` 需完整承载
`frontend/src/api/llmops.ts` 的 9 个端点及其**前端视图形状**。

本模块提供三类前端视图实体的最小租户隔离内存存储：
- 评估指标（`EvalMetric`：id/modelName/modelVersion/evalType/accuracy/...）
- 微调任务视图（`FinetuneResult`：taskId/modelName/baseModel/...）
- 推理服务（`InferenceService`：id/serviceName/modelName/.../endpoint）

模型注册表（`/llmops/models`）复用既有 `registry.modelService`，微调任务提交复用
`registry.trainingService`；本模块只承载**前端视图专有**、既有服务模型不覆盖的字段。

说明：进程内存实现，满足当前 mock/mlflow 两种后端下的契约对齐；后续若需持久化，
可替换为与 `repositories` 同构的存储而不改端点契约。
"""

from __future__ import annotations

from datetime import datetime, timezone
import threading
from typing import Any, Optional
import uuid


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


class _TenantBucket(dict):
    """tenantId → 实体 dict 的薄封装（值由各 store 自行解释）。"""


class FrontendContractStore:
    """租户隔离的前端视图实体存储（进程内、线程安全）。"""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._metrics: dict[str, list[dict[str, Any]]] = _TenantBucket()
        self._finetunes: dict[str, dict[str, dict[str, Any]]] = _TenantBucket()
        self._inference: dict[str, list[dict[str, Any]]] = _TenantBucket()

    # ---------- 评估指标 ----------
    def create_metric(self, tenant: str, payload: dict[str, Any]) -> dict[str, Any]:
        metric: dict[str, Any] = {
            "id": str(uuid.uuid4()),
            "modelName": payload.get("modelName", ""),
            "modelVersion": payload.get("modelVersion"),
            "evalType": payload.get("evalType"),
            "accuracy": payload.get("accuracy"),
            "hallucinationRate": payload.get("hallucinationRate"),
            "baseLiftPt": payload.get("baseLiftPt"),
            "dataset": payload.get("dataset"),
            "createdAt": _now(),
        }
        with self._lock:
            self._metrics.setdefault(tenant, []).append(metric)
        return dict(metric)

    def list_metrics(self, tenant: str, model_name: Optional[str] = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._metrics.get(tenant, []))
        if model_name:
            items = [m for m in items if m.get("modelName") == model_name]
        return [dict(m) for m in items]

    # ---------- 微调任务视图 ----------
    def upsert_finetune(self, tenant: str, task_id: str, view: dict[str, Any]) -> dict[str, Any]:
        with self._lock:
            bucket = self._finetunes.setdefault(tenant, {})
            existing = bucket.get(task_id, {})
            merged = {**existing, **view, "taskId": task_id}
            bucket[task_id] = merged
        return dict(merged)

    def list_finetunes(self, tenant: str) -> list[dict[str, Any]]:
        with self._lock:
            return [dict(v) for v in self._finetunes.get(tenant, {}).values()]

    def get_finetune(self, tenant: str, task_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            v = self._finetunes.get(tenant, {}).get(task_id)
            return dict(v) if v is not None else None

    # ---------- 推理服务 ----------
    def list_inference(self, tenant: str, status: Optional[str] = None) -> list[dict[str, Any]]:
        with self._lock:
            items = list(self._inference.get(tenant, []))
        if status:
            items = [s for s in items if str(s.get("status", "")).upper() == status.upper()]
        return [dict(s) for s in items]

    def list_inference_all(self) -> list[dict[str, Any]]:
        """全租户推理服务视图（reconcile 对账用；每条附 tenantId 便于回写，非前端形状）."""
        with self._lock:
            return [{**svc, "tenantId": tenant} for tenant, items in self._inference.items() for svc in items]

    # ---------- 推理服务 CRUD（#133：llmops 承接推理域权威，契约级状态机，无真编排） ----------
    def deploy_inference(
        self, tenant: str, payload: dict[str, Any], *, initial_status: str = "RUNNING"
    ) -> dict[str, Any]:
        model_name = (payload.get("modelName") or "").strip()
        replicas = payload.get("replicas") or 1
        svc_id = str(uuid.uuid4())
        svc: dict[str, Any] = {
            "id": svc_id,
            "serviceName": (payload.get("serviceName") or model_name).strip() or model_name,
            "modelName": model_name,
            "modelVersion": payload.get("version") or payload.get("modelVersion") or "1",
            # 契约级默认创建即 RUNNING（见台账 #133）；真编排由 orchestrator 传 DEPLOYING，
            # 状态随后由集群实况对账改写（B 线）。
            "status": initial_status,
            "replicas": int(replicas),
            "desiredReplicas": int(replicas),
            "endpoint": f"/llmops/inference-services/{svc_id}/invoke",
            "deployedAt": _now(),
        }
        with self._lock:
            self._inference.setdefault(tenant, []).append(svc)
        return dict(svc)

    def patch_inference(self, tenant: str, service_id: str, patch: dict[str, Any]) -> Optional[dict[str, Any]]:
        """按 service_id 合并补丁字段（orchestrator/reconcile 对账通道；与 PG 版同语义）."""
        with self._lock:
            for svc in self._inference.get(tenant, []):
                if svc.get("id") == service_id:
                    svc.update(patch)
                    return dict(svc)
        return None

    def patch_inference_signed_at_cas(
        self, tenant: str, service_id: str, old_signed_at: str, new_signed_at: str
    ) -> bool:
        """modelUrlSignedAt 的 compare-and-swap（HA 重签去重锁；与 PG 版同语义）.

        仅当视图当前 modelUrlSignedAt == old_signed_at 时才更新为 new_signed_at
        （缺键按空串处理，与 PG 的 coalesce 对齐），命中返回 True；否则返回 False
        （另一 replica 已抢先改写 ⇒ 调用方跳过重签，避免多副本互相覆盖）。
        """
        with self._lock:
            for svc in self._inference.get(tenant, []):
                if svc.get("id") == service_id:
                    if (svc.get("modelUrlSignedAt") or "") != old_signed_at:
                        return False
                    svc["modelUrlSignedAt"] = new_signed_at
                    return True
        return False

    def stop_inference(self, tenant: str, service_id: str) -> Optional[dict[str, Any]]:
        with self._lock:
            for svc in self._inference.get(tenant, []):
                if svc.get("id") == service_id:
                    svc["status"] = "STOPPED"
                    svc["replicas"] = 0
                    svc["desiredReplicas"] = 0
                    return dict(svc)
        return None

    def scale_inference(self, tenant: str, service_id: str, replicas: int) -> Optional[dict[str, Any]]:
        with self._lock:
            for svc in self._inference.get(tenant, []):
                if svc.get("id") == service_id:
                    svc["replicas"] = replicas
                    svc["desiredReplicas"] = replicas
                    svc["status"] = "STOPPED" if replicas == 0 else "RUNNING"
                    return dict(svc)
        return None
