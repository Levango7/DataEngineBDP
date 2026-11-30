#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PREREG v6 干预臂判定器（E5a / E9.1 / E9.2 / E9.3）+ E4.1 阳性对照。

判据来源（逐字照抄 PREREG v6 §6，不改口径）：
  · E5a 干预自检：remove / move_end / insert_head / prepend 各自的判据
  · E9.1 位置非空操作检查：move/insert 类要求 before_ordinal != after_ordinal；
                           remove 类要求「跳转在 AFTER 中不存在」
  · E9.2 探针前后链状态复查：用 pod_before_* / pod_after_* 的 FORWARD_ORDER
  · E9.3 跳转计数一致：remove 类 = 0，move/insert 类 = 1
  · E4.1 阳性对照：host 视角 KUBE-SERVICES REJECT 规则 delta ≥ 1

证据源（全部来自 arm 的 raw run 级日志，不依赖脚本自述以外的任何人工判断）：
  · INTERVENTION_RESULT / INTERVENTION_CHAIN_{BEFORE,AFTER}
  · pod_before_* / pod_after_* / host_before_* / host_after_* 的 FORWARD_ORDER 与 filter 快照

口径纪律：
  · before_ordinal 取自 INTERVENTION_RESULT（v6 §7 新增字段），同时用
    INTERVENTION_CHAIN_BEFORE 实测序号独立复核；两者不一致即记 discrepancy。
  · 「其余规则多重集不变」按 Counter（多重集）比较，不按集合（去重）。
"""
import argparse
import importlib.util
import io
import json
import os
import re
import sys
from collections import Counter, OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
V5_PATH = os.path.join(os.path.dirname(HERE), "k3s_eval_round4", "analyze_k3s_c.py")

_spec = importlib.util.spec_from_file_location("v5_engine", V5_PATH)
v5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v5)

KR = "KUBE-ROUTER-FORWARD"
RE_JUMP = re.compile(r"-j\s+([A-Za-z0-9_.-]+)")
FALLBACK_HASH = "TEMCG2JMHZYE7H7T"
TARGETS = ["probe-empty-svc", "llm-gateway", "infra-provider-cloud",
           "infra-provider-private", "catalog"]


def kr_ordinals(order):
    """FORWARD 链中 -j KUBE-ROUTER-FORWARD 的序号列表（1-based）。"""
    out = []
    for i, args in enumerate(order, 1):
        m = RE_JUMP.search(args)
        if m and m.group(1) == KR:
            out.append(i)
    return out


def chain_args(lines):
    """INTERVENTION_CHAIN_BEFORE/AFTER 的规则原文（去掉 '-A FORWARD ' 前缀）。"""
    res, chains = v5.parse_intervention(lines)
    out = {}
    for k in ("BEFORE", "AFTER"):
        out[k] = [ln[len("-A FORWARD "):] if ln.startswith("-A FORWARD ") else ln
                  for ln in chains.get(k, [])]
    return res, out


def parse_kv(detail):
    out = OrderedDict()
    for tok in detail.split():
        if "=" in tok:
            k, v = tok.split("=", 1)
            out[k] = v
    return out


def state_of(action, order):
    """按动作语义判定「该跳转在给定 FORWARD 链中的状态」是否合规。

    返回 (ok: bool|None, ords: list, note: str)
    """
    ords = kr_ordinals(order)
    n = len(order)
    if action == "remove_kube_router":
        ok = (len(ords) == 0)
        return ok, ords, ("跳转不存在（期望 0 条）" if ok else "跳转仍存在（ordinals=%s）" % ords)
    if action == "move_end_kube_router":
        ok = (len(ords) == 1 and ords[0] == n)
        return ok, ords, ("跳转在链尾 ordinal=%d/%d" % (ords[0], n) if ok
                          else "跳转不在链尾（ordinals=%s, 链长=%d）" % (ords, n))
    if action in ("insert_head_kube_router", "prepend_kube_router"):
        ok = (len(ords) == 1 and ords[0] == 1)
        return ok, ords, ("跳转在链首 ordinal=%d" % ords[0] if ok
                          else "跳转不在链首（ordinals=%s）" % ords)
    return None, ords, "action=%s 无预注册状态语义" % action


def multiset_diff(before, after):
    """返回 (相等?, before 减 after 的剩余, after 减 before 的剩余)。"""
    cb, ca = Counter(before), Counter(after)
    left = cb - ca
    right = ca - cb
    return (not left and not right), left, right


def judge_arm(arm, outdir):
    log = arm["log"]
    lines = v5.load_lines(log)
    snaps = v5.parse_snapshots(lines)
    res, chains = chain_args(lines)
    action = arm.get("action", "none")

    before_chain = chains["BEFORE"]
    after_chain = chains["AFTER"]

    result = None
    for r in res:
        if r["action"] == action:
            result = r
    if result is None and res:
        result = res[0]
    kv = parse_kv(result["detail"]) if result else OrderedDict()

    reported_before_ordinal = kv.get("before_ordinal")
    reported_before_ordinal = int(reported_before_ordinal) if reported_before_ordinal and \
        reported_before_ordinal.isdigit() else None

    measured_before_ords = kr_ordinals(before_chain)
    measured_before_ordinal = measured_before_ords[0] if measured_before_ords else None
    discrepancy = []
    if reported_before_ordinal is not None and measured_before_ordinal is not None \
            and reported_before_ordinal != measured_before_ordinal:
        discrepancy.append("before_ordinal 脚本报=%s / BEFORE 链实测=%s"
                           % (reported_before_ordinal, measured_before_ordinal))

    after_ords = kr_ordinals(after_chain)
    after_ordinal = after_ords[0] if after_ords else None

    out = OrderedDict()
    out["arm"] = arm["id"]
    out["action"] = action
    out["version"] = arm.get("version")
    out["run"] = arm.get("run")
    out["intervention_result"] = result
    out["intervention_kv"] = kv
    out["chain_before_rules"] = len(before_chain)
    out["chain_after_rules"] = len(after_chain)
    out["before_chain_jump_ordinals"] = measured_before_ords
    out["after_chain_jump_ordinals"] = after_ords
    out["before_ordinal_reported"] = reported_before_ordinal
    out["before_ordinal_measured"] = measured_before_ordinal
    out["before_ordinal_discrepancy"] = discrepancy

    # ── E9.1 位置非空操作检查 ──
    if action == "none":
        out["E9.1"] = {"id": "E9.1", "status": "NA",
                       "detail": "action=none，设计如此，无干预可比对"}
    else:
        if action == "remove_kube_router":
            ok = (len(after_ords) == 0)
            detail = ("AFTER 链中 -j %s 出现 %d 次（remove 类要求 0 次）⇒ %s"
                      % (KR, len(after_ords),
                         "非空操作成立" if ok else "跳转仍在 ⇒ 非空操作成立，但需同时看 E9.3"))
        else:
            ok = (reported_before_ordinal is not None and after_ordinal is not None
                  and reported_before_ordinal != after_ordinal)
            detail = ("before_ordinal=%s（marker 实测 BEFORE 链=%s）vs after_ordinal=%s ⇒ %s"
                      % (reported_before_ordinal, measured_before_ordinal, after_ordinal,
                         "位置确实改变（非空操作）" if ok else "位置未改变 ⇒ 空操作"))
        out["E9.1"] = {"id": "E9.1", "status": "PASS" if ok else "FAIL", "detail": detail}

    # ── E9.3 跳转计数一致 ──
    if action == "none":
        out["E9.3"] = {"id": "E9.3", "status": "NA", "detail": "action=none，无干预"}
    else:
        expect = 0 if action == "remove_kube_router" else 1
        ok = (len(after_ords) == expect)
        out["E9.3"] = {"id": "E9.3", "status": "PASS" if ok else "FAIL",
                       "detail": "干预后 FORWARD 链中 -j %s 出现 %d 次（期望 %d）"
                                 % (KR, len(after_ords), expect)}

    # ── E5a 干预自检 ──
    if action == "none":
        out["E5a"] = {"id": "E5a", "status": "NA", "detail": "action=none，设计如此"}
        out["E5a_detail"] = {"status_ok": True, "multiset_ok": True, "semantics_ok": True}
    else:
        status_ok = (result is not None and result.get("status") == "ok")
        sem_ok, sem_ords, sem_note = state_of(action, after_chain)
        if action == "remove_kube_router":
            removed = before_chain[(reported_before_ordinal - 1)] if reported_before_ordinal else None
            expect_after = [x for x in before_chain if x != removed] if removed else None
            if expect_after is None:
                ms_ok = False
                left = Counter(before_chain)
                right = Counter(after_chain)
                ms_note = "无法定位被删规则（before_ordinal=%s）" % reported_before_ordinal
            else:
                ms_ok, left, right = multiset_diff(expect_after, after_chain)
                ms_note = "多重集自检：before 集合减去被删那一条 vs AFTER ⇒ %s" % (
                    "相等" if ms_ok else "不等（before 多 %s / after 多 %s）" % (dict(left), dict(right)))
            # remove 的语义要求：跳转在 AFTER 中不存在
            sem_ok = (len(after_ords) == 0)
            sem_note = "AFTER 链中跳转 ordinals=%s（remove 要求 0 条）" % after_ords
        else:
            ms_ok, left, right = multiset_diff(before_chain, after_chain)
            ms_note = "多重集自检：before vs AFTER ⇒ %s" % (
                "相等" if ms_ok else "不等（before 多 %s / after 多 %s）" % (dict(left), dict(right)))
        e5a_ok = bool(status_ok and ms_ok and sem_ok)
        out["E5a"] = {"id": "E5a", "status": "PASS" if e5a_ok else "FAIL",
                      "detail": "status=ok? %s；%s；动作语义: %s"
                                % (status_ok, ms_note, sem_note)}
        out["E5a_detail"] = {"status_ok": bool(status_ok), "multiset_ok": bool(ms_ok),
                             "semantics_ok": bool(sem_ok), "multiset_note": ms_note,
                             "semantics_note": sem_note}

    # ── E9.2 探针前后链状态复查（pod_before_* / pod_after_* 的 FORWARD_ORDER）──
    if action == "none":
        out["E9.2"] = {"id": "E9.2", "status": "NA", "detail": "action=none，无干预"}
        out["E9.2_detail"] = {}
    else:
        per_target = OrderedDict()
        before_ok_all, after_ok_all, present = True, True, True
        for t in TARGETS:
            sb = snaps.get("pod_before_" + t)
            sa = snaps.get("pod_after_" + t)
            if sb is None or sa is None:
                per_target[t] = {"status": "MISSING",
                                 "detail": "pod_before/pod_after 快照缺失（before=%s after=%s）"
                                           % (sb is not None, sa is not None)}
                before_ok_all = after_ok_all = present = False
                continue
            ok_b, ords_b, note_b = state_of(action, list(sb.get("forward_order") or []))
            ok_a, ords_a, note_a = state_of(action, list(sa.get("forward_order") or []))
            per_target[t] = {
                "pod_before_jump_ordinals": ords_b,
                "pod_before_state_ok": ok_b, "pod_before_note": note_b,
                "pod_after_jump_ordinals": ords_a,
                "pod_after_state_ok": ok_a, "pod_after_note": note_a,
                "status": "PASS" if (ok_b and ok_a) else "FAIL",
            }
            before_ok_all = before_ok_all and bool(ok_b)
            after_ok_all = after_ok_all and bool(ok_a)
        e92_ok = present and before_ok_all and after_ok_all
        out["E9.2"] = {"id": "E9.2", "status": "PASS" if e92_ok else "FAIL",
                       "detail": "探针前（pod_before_*）干预状态全部保持: %s；"
                                 "探针后（pod_after_*）干预状态全部保持: %s；"
                                 "5 个目标快照齐全: %s"
                                 % (before_ok_all, after_ok_all, present)}
        out["E9.2_detail"] = per_target

    # ── E4.1 阳性对照（host 视角 KUBE-SERVICES REJECT delta ≥ 1）──
    per_t = OrderedDict()
    ok_all, present = True, True
    for t in TARGETS:
        hb = snaps.get("host_before_" + t)
        ha = snaps.get("host_after_" + t)
        if hb is None or ha is None:
            per_t[t] = {"status": "MISSING",
                        "detail": "host_before/host_after 快照缺失（before=%s after=%s）"
                                  % (hb is not None, ha is not None)}
            ok_all = present = False
            continue
        ip = hb.get("ip")
        rejects = v5.reject_rules_for_ip(hb.get("filter") or {}, ip)
        d = v5.delta_map(hb.get("filter") or {}, ha.get("filter") or {})
        hits = []
        for k in rejects:
            dv, st = d.get(k, (None, "missing"))
            if dv is not None and dv >= 1:
                hits.append({"rule": k, "delta": dv, "status": st})
        ok = len(hits) >= 1
        per_t[t] = {"ip": ip, "reject_rules": rejects, "hit_rules": hits,
                    "status": "PASS" if ok else "FAIL",
                    "detail": "host 视角 KUBE-SERVICES REJECT 命中规则数=%d" % len(hits)}
        ok_all = ok_all and ok
    out["E4.1"] = {"id": "E4.1", "status": "PASS" if (ok_all and present) else "FAIL",
                   "detail": "host 视角阳性对照 5 目标全命中: %s；快照齐全: %s" % (ok_all, present)}
    out["E4.1_detail"] = per_t

    # ── E0.1 k3s 实际版本 ──
    inv = v5.parse_inventory(lines)
    ver = inv.get("version")
    want = arm.get("version")
    ver_ok = (ver is not None and want is not None and want in ver)
    out["E0.1"] = {"id": "E0.1", "status": "PASS" if ver_ok else "FAIL",
                   "detail": "DIAG_K3S_VERSION raw=%s，臂指定版本=%s" % (ver, want)}
    out["version_raw"] = ver

    # ── E0.2/E0.3 ──
    pod_samples = v5.parse_views(lines)["pod"]
    n_pod = len(pod_samples)
    e02_ok = n_pod >= 3
    out["E0.2"] = {"id": "E0.2", "status": "PASS" if e02_ok else "FAIL",
                   "detail": "Pod 视角探针样本数=%d（要求 ≥3）" % n_pod}
    paired = 0
    nonempty = True
    for t in TARGETS:
        sb = snaps.get("pod_before_" + t)
        sa = snaps.get("pod_after_" + t)
        if sb and sa and sb.get("filter") and sa.get("filter"):
            paired += 1
        else:
            nonempty = False
    e03_ok = (paired == len(TARGETS))
    out["E0.3"] = {"id": "E0.3", "status": "PASS" if e03_ok else "FAIL",
                   "detail": "成对 pod_before/pod_after filter 快照 %d/%d 对"
                             % (paired, len(TARGETS))}

    with io.open(os.path.join(outdir, arm["id"] + "_intervention.json"), "w",
                 encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    if not os.path.isdir(args.outdir):
        os.makedirs(args.outdir)
    with io.open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    results = []
    for arm in cfg["arms"]:
        if not os.path.exists(arm["log"]):
            print("LOG_MISSING arm=%s" % arm["id"])
            continue
        r = judge_arm(arm, args.outdir)
        results.append(r)
        print("INTERV_DONE arm=%s action=%s E5a=%s E9.1=%s E9.2=%s E9.3=%s E4.1=%s E0.1=%s E0.2=%s E0.3=%s"
              % (r["arm"], r["action"], r["E5a"]["status"], r["E9.1"]["status"],
                 r["E9.2"]["status"], r["E9.3"]["status"], r["E4.1"]["status"],
                 r["E0.1"]["status"], r["E0.2"]["status"], r["E0.3"]["status"]))
    with io.open(os.path.join(args.outdir, "intervention_judgement.json"), "w",
                 encoding="utf-8", newline="\n") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)
    print("INTERV_JUDGE_DONE out=%s" % args.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
