#!/usr/bin/env python3
"""采集管道契约门禁（台账：采集层三工程问题）。

为什么有这个门禁
----------------
采集层必须提前解决三个工程问题（背压 / Schema 演进 / 幂等 Exactly-Once），
否则故障恢复时不丢不重无法保证、上游加列改类型下游无法平滑适配、
采集端不随消费能力调整会 OOM 或消息堆积。仓内采集模板
（platform/flink-cdc/src/main/resources/cdc-*-template.yaml）已编码这些字段，
本门禁保证「新增/修改采集模板时三契约不丢失」——缺字段即判红，不放行。

判据（fail-closed，任一不满足 rc=1）
------------------------------------
对每个 cdc-*-template.yaml：
  C1 背压/容错：job.checkpointIntervalMs 存在且为正整数。
  C2 Schema 演进：schemaRegistry 段存在且 compatibility 非空。
  C3 幂等/Exactly-Once：至少一个 sink 声明 deliveryGuarantee；
     若 deliveryGuarantee == EXACTLY_ONCE 则 transactionalIdPrefix 必填；
     sink.properties.enable.idempotence 必填。

用法
----
  python3 scripts/check-ingestion-contract.py            # 真判定
  python3 scripts/check-ingestion-contract.py --self-test # 离线自测（不碰网络）

退出码：0 满足；1 契约缺失；2 解析失败（门禁失明，不放行）。
"""
import argparse
import glob
import os
import sys

try:
    import yaml
except ImportError:  # pragma: no cover - CI 已装 PyYAML
    yaml = None

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
TEMPLATE_GLOB = os.path.join(
    ROOT, "platform", "flink-cdc", "src", "main", "resources", "cdc-*-template.yaml")


def load_templates():
    paths = sorted(glob.glob(TEMPLATE_GLOB))
    if not paths:
        return []
    if yaml is None:
        print("ERROR: PyYAML 不可用（门禁失明）", file=sys.stderr)
        sys.exit(2)
    out = []
    for p in paths:
        with open(p, "r", encoding="utf-8-sig") as f:
            out.append((p, yaml.safe_load(f)))
    return out


def check_template(path, doc):
    """返回 (violations, ok)。violations 为人类可读字符串列表。"""
    v = []
    if not isinstance(doc, dict):
        return [f"{path}: 顶层不是映射"], False

    # C1 背压/容错
    job = doc.get("job") or {}
    ci = job.get("checkpointIntervalMs")
    if not isinstance(ci, int) or ci <= 0:
        v.append(f"{path}: C1 缺 job.checkpointIntervalMs（正整数）")

    # C2 Schema 演进
    sr = doc.get("schemaRegistry") or {}
    compat = sr.get("compatibility")
    if not compat:
        v.append(f"{path}: C2 缺 schemaRegistry.compatibility")

    # C3 幂等/Exactly-Once
    sinks = doc.get("sinks") or []
    if not isinstance(sinks, list) or not sinks:
        v.append(f"{path}: C3 无 sink 声明")
    else:
        has_dg = False
        for s in sinks:
            if not isinstance(s, dict):
                continue
            dg = s.get("deliveryGuarantee")
            if dg:
                has_dg = True
                if str(dg).upper() == "EXACTLY_ONCE" and not s.get("transactionalIdPrefix"):
                    v.append(
                        f"{path}: C3 sink '{s.get('name')}' EXACTLY_ONCE "
                        f"缺 transactionalIdPrefix")
            props = s.get("properties") or {}
            if props.get("enable.idempotence") is None:
                v.append(
                    f"{path}: C3 sink '{s.get('name')}' 缺 "
                    f"properties.enable.idempotence")
        if not has_dg:
            v.append(f"{path}: C3 无 sink 声明 deliveryGuarantee")

    return v, not v


def run():
    templates = load_templates()
    if not templates:
        print("ERROR: 未发现采集模板（门禁失明）", file=sys.stderr)
        return 2
    all_violations = []
    for path, doc in templates:
        v, _ = check_template(path, doc)
        all_violations.extend(v)
    if all_violations:
        for x in all_violations:
            print("FAIL:", x)
        return 1
    print(f"OK: 采集契约满足（{len(templates)} 个模板，C1/C2/C3 全过）")
    return 0


def self_test():
    """离线夹具：正例全过 + 三个反例各判红。"""
    ok_doc = {
        "job": {"checkpointIntervalMs": 60000},
        "schemaRegistry": {"compatibility": "BACKWARD"},
        "sinks": [{"name": "k", "deliveryGuarantee": "EXACTLY_ONCE",
                   "transactionalIdPrefix": "tx-",
                   "properties": {"enable.idempotence": "true"}}],
    }
    v, ok = check_template("fixture-ok.yaml", ok_doc)
    assert ok and not v, f"正例不应判红: {v}"

    c1 = {"schemaRegistry": {"compatibility": "BACKWARD"},
          "sinks": [{"deliveryGuarantee": "AT_LEAST_ONCE",
                     "properties": {"enable.idempotence": "true"}}]}
    v, ok = check_template("fixture-c1.yaml", c1)
    assert not ok and any("C1" in x for x in v), f"C1 反例未判红: {v}"

    c2 = {"job": {"checkpointIntervalMs": 60000},
          "sinks": [{"deliveryGuarantee": "AT_LEAST_ONCE",
                     "properties": {"enable.idempotence": "true"}}]}
    v, ok = check_template("fixture-c2.yaml", c2)
    assert not ok and any("C2" in x for x in v), f"C2 反例未判红: {v}"

    c3 = {"job": {"checkpointIntervalMs": 60000},
          "schemaRegistry": {"compatibility": "BACKWARD"},
          "sinks": [{"deliveryGuarantee": "EXACTLY_ONCE",
                     "properties": {"enable.idempotence": "true"}}]}
    v, ok = check_template("fixture-c3.yaml", c3)
    assert not ok and any("C3" in x for x in v), f"C3 反例未判红: {v}"

    print("OK: self-test 4/4（正例 1 + 反例 3）")
    return 0


def main():
    ap = argparse.ArgumentParser(description="采集管道契约门禁")
    ap.add_argument("--self-test", action="store_true")
    args = ap.parse_args()
    if args.self_test:
        return self_test()
    return run()


if __name__ == "__main__":
    sys.exit(main())
