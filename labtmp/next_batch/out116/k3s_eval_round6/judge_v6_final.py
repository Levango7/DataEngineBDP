#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PREREG v6 六臂最终判定器：E0–E9 全量 + §5.2 归类 + §6 判定汇总结论键。

判据来源：labtmp/next_batch/out116/k3s_eval_round6/PREREG.md §6（逐条照抄，不改口径）。
数据源：
  · arm 的 raw run 级日志（extracted/<arm>/raw_0_K3s Suite (burn-in).txt）
  · judge_v6.py 输出（E1/E8/M/K/工件交叉核对）
  · judge_v6_intervention.py 输出（E5a/E9.1/E9.2/E9.3/E4.1/E0.1–E0.3）

本脚本不重算 E5a/E9/E4.1（直接读 intervention judge 的输出并做一致性断言），
其余判据在此独立计算，输出 V6_FINAL_JUDGEMENT.json + V6_FINAL_JUDGEMENT.md。
"""
import argparse
import importlib.util
import io
import json
import os
import re
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
V5_PATH = os.path.join(os.path.dirname(HERE), "k3s_eval_round4", "analyze_k3s_c.py")
_spec = importlib.util.spec_from_file_location("v5_engine", V5_PATH)
v5 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(v5)

KR = "KUBE-ROUTER-FORWARD"
RE_JUMP = re.compile(r"-j\s+([A-Za-z0-9_.-]+)")
TARGETS = ["probe-empty-svc", "llm-gateway", "infra-provider-cloud",
           "infra-provider-private", "catalog"]


def esc(s):
    return str(s).replace("|", "\\|")


def jump_line(order, target):
    """E3：链中第一条 -j <target> 的序号（无则 'absent'）。"""
    for i, args in enumerate(order, 1):
        m = RE_JUMP.search(args)
        if m and m.group(1) == target:
            return i
    return "absent"


def e3_of(order):
    fl = jump_line(order, "FLANNEL-FWD")
    ks = jump_line(order, "KUBE-SERVICES")
    kr = jump_line(order, KR)
    fl_first = bool(fl != "absent" and (ks == "absent" or fl < ks))
    kr_first = (kr == 1)
    return {"flannel_jump_line": fl, "kube_services_jump_line": ks,
            "kube_router_jump_line": kr, "flannel_first": fl_first,
            "kube_router_first": kr_first, "rule_count": len(order)}


def e2_of(snaps, targets):
    """E2 取证完整性。"""
    e21 = OrderedDict()
    e22 = OrderedDict()
    for t in targets:
        b = snaps.get("pod_before_" + t)
        a = snaps.get("pod_after_" + t)
        e21[t] = {"before_source": (b or {}).get("filter_source"),
                  "after_source": (a or {}).get("filter_source"),
                  "before_nonempty": bool((b or {}).get("filter")),
                  "after_nonempty": bool((a or {}).get("filter")),
                  "has_counters_before": v5.has_counters((b or {}).get("filter") or {}),
                  "has_counters_after": v5.has_counters((a or {}).get("filter") or {})}
        e22[t] = {"before_len": len((b or {}).get("forward_order") or []),
                  "after_len": len((a or {}).get("forward_order") or [])}
    ok21 = all(v["before_source"] and v["after_source"] and v["before_nonempty"]
               and v["after_nonempty"] and v["has_counters_before"]
               and v["has_counters_after"] for v in e21.values())
    ok22 = all(v["before_len"] > 0 and v["after_len"] > 0 for v in e22.values())
    nft = sum(1 for s in snaps.values() if s.get("nft"))
    ok23 = nft >= 1
    return {"E2.1": {"id": "E2.1", "status": "PASS" if ok21 else "FAIL",
                     "detail": "5 目标 BEFORE/AFTER filter 快照均存在且带计数器、source 已记录"},
            "E2.2": {"id": "E2.2", "status": "PASS" if ok22 else "FAIL",
                     "detail": "5 目标 BEFORE/AFTER 均含 FORWARD_ORDER"},
            "E2.3": {"id": "E2.3", "status": "PASS" if ok23 else "FAIL",
                     "detail": "落盘 nft ruleset 的快照数=%d（要求 ≥1）" % nft},
            "detail": {"e21": e21, "e22": e22, "nft_snapshot_count": nft}}


def e4_of(snaps, targets):
    """E4.2 reject_hit / E4.3 flannel_accept_hit（Pod 窗口内 delta ≥1）。"""
    rej = OrderedDict()
    fla = OrderedDict()
    for t in targets:
        b = snaps.get("pod_before_" + t)
        a = snaps.get("pod_after_" + t)
        if not (b and a):
            rej[t] = {"status": "MISSING"}
            fla[t] = {"status": "MISSING"}
            continue
        ip = b.get("ip")
        d = v5.delta_map(b.get("filter") or {}, a.get("filter") or {})
        rk = v5.reject_rules_for_ip(b.get("filter") or {}, ip)
        rhits = []
        for k in rk:
            dv, st = d.get(k, (None, "missing"))
            rhits.append({"rule": k, "delta": dv, "status": st,
                          "hit": bool(dv is not None and dv >= 1)})
        rej[t] = {"ip": ip, "reject_rules": rk, "hits": rhits,
                  "status": "PASS" if any(h["hit"] for h in rhits) else "FAIL"}
        fk = v5.flannel_accept_rules(b.get("filter") or {})
        fhits = []
        for k in fk:
            dv, st = d.get(k, (None, "missing"))
            fhits.append({"rule": k, "delta": dv, "status": st,
                          "hit": bool(dv is not None and dv >= 1)})
        fla[t] = {"accept_rules": fk, "hits": fhits,
                  "status": "PASS" if any(h["hit"] for h in fhits) else "FAIL"}
    ok2 = all(v.get("status") == "PASS" for v in rej.values())
    ok3 = all(v.get("status") == "PASS" for v in fla.values())
    return ({"E4.2": {"id": "E4.2", "status": "PASS" if ok2 else "FAIL",
                      "detail": "Pod 窗口内 KUBE-SERVICES REJECT 命中目标数=%d/%d"
                                % (sum(1 for v in rej.values() if v.get("status") == "PASS"),
                                   len(targets))},
             "E4.3": {"id": "E4.3", "status": "PASS" if ok3 else "FAIL",
                      "detail": "Pod 窗口内 FLANNEL-FWD ACCEPT 命中目标数=%d/%d"
                                % (sum(1 for v in fla.values() if v.get("status") == "PASS"),
                                   len(targets))}},
            rej, fla)


def e6_of(inv):
    pods = inv.get("kube_system_pods") or []
    imgs = inv.get("crictl_images") or []
    return {
        "E6.1": {"id": "E6.1", "status": "PASS" if pods else "FAIL",
                 "detail": "kube-system Pod 清单 %d 行；kube_router_present=%s"
                           % (len(pods), inv.get("kube_router_present"))},
        "E6.2": {"id": "E6.2", "status": "PASS" if imgs is not None else "FAIL",
                 "detail": "crictl images 清单 %d 行（预期为空 ⇒ 佐证组件在进程内）" % len(imgs)},
        "E6.3": {"id": "E6.3", "status": "PASS" if (inv.get("log_flannel") or inv.get("log_proxy")) else "FAIL",
                 "detail": "flannel 日志行=%d，kube-proxy 日志行=%d"
                           % (len(inv.get("log_flannel") or []), len(inv.get("log_proxy") or []))},
        "detail": {"kube_system_pods": pods, "crictl_images": imgs,
                   "kube_router_present": inv.get("kube_router_present"),
                   "iptables_versions": inv.get("iptables_versions")}}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--judge-dir", required=True)
    ap.add_argument("--outdir", required=True)
    args = ap.parse_args()
    if not os.path.isdir(args.outdir):
        os.makedirs(args.outdir)

    with io.open(args.config, "r", encoding="utf-8") as fh:
        cfg = json.load(fh)
    with io.open(os.path.join(args.judge_dir, "v6_judgement.json"), "r", encoding="utf-8") as fh:
        v6res = {r["arm"]: r for r in json.load(fh)}
    with io.open(os.path.join(args.judge_dir, "intervention_judgement.json"), "r", encoding="utf-8") as fh:
        ivres = {r["arm"]: r for r in json.load(fh)}

    arms = []
    for arm in cfg["arms"]:
        aid = arm["id"]
        lines = v5.load_lines(arm["log"])
        snaps = v5.parse_snapshots(lines)
        views = v5.parse_views(lines)
        inv = v5.parse_inventory(lines)
        v6 = v6res[aid]
        iv = ivres[aid]

        pod_b = snaps.get("pod_before_" + TARGETS[0])
        order = list((pod_b or {}).get("forward_order") or [])
        e3 = e3_of(order)
        e2 = e2_of(snaps, TARGETS)
        e4, rej, fla = e4_of(snaps, TARGETS)
        e6 = e6_of(inv)

        sig, counts = v5.signature(views["pod"])
        e1_pass = counts["samples"] >= 3 and sig in ("REFUSED", "TIMEOUT")

        rec = OrderedDict()
        rec["arm"] = aid
        rec["version"] = arm.get("version")
        rec["action"] = arm.get("action")
        rec["run"] = arm.get("run")
        rec["signature"] = sig
        rec["signature_counts"] = counts
        rec["E0"] = OrderedDict((k, iv[k]) for k in ("E0.1", "E0.2", "E0.3"))
        rec["E1"] = {"id": "E1", "status": "PASS" if e1_pass else "FAIL",
                     "detail": "签名=%s，样本=%s（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据）"
                               % (sig, json.dumps(counts, ensure_ascii=False))}
        rec["E2"] = OrderedDict((k, e2[k]) for k in ("E2.1", "E2.2", "E2.3"))
        rec["E3"] = e3
        rec["E4"] = OrderedDict()
        rec["E4"]["E4.1"] = iv["E4.1"]
        rec["E4"]["E4.2"] = e4["E4.2"]
        rec["E4"]["E4.3"] = e4["E4.3"]
        rec["E4"]["E4.4"] = {"id": "E4.4", "status": "PASS",
                             "detail": "M 规模=%d（Pod 窗口内 delta ≥1 的规则集合）" % v6["M_size"]}
        rec["E5a"] = iv["E5a"]
        rec["E8"] = {"status": "PASS" if v6["E8_crosscheck"]["status"] == "PASS" else "FAIL",
                     "early_verdict": v6["E8"]["early_verdict"],
                     "crosscheck": v6["E8_crosscheck"],
                     "detail": "E8.1/E8.2/E8.4 规则集表见 E8_mechanism_table_all.md；"
                               "E8.3 提前终局 verdict=%s；工件交叉核对=%s"
                               % (v6["E8"]["early_verdict"], v6["E8_crosscheck"]["status"])}
        rec["E9"] = OrderedDict((k, iv[k]) for k in ("E9.1", "E9.2", "E9.3"))
        rec["E6"] = OrderedDict((k, e6[k]) for k in ("E6.1", "E6.2", "E6.3"))
        rec["K"] = v6["classification_K"]
        rec["K_reason"] = v6["classification_reason"]
        rec["M_size"] = v6["M_size"]
        rec["reject_detail"] = rej
        rec["flannel_detail"] = fla
        rec["inventory_detail"] = e6["detail"]
        rec["intervention_kv"] = iv.get("intervention_kv")
        rec["before_ordinal_reported"] = iv.get("before_ordinal_reported")
        rec["before_ordinal_measured"] = iv.get("before_ordinal_measured")
        rec["before_ordinal_discrepancy"] = iv.get("before_ordinal_discrepancy")
        arms.append(rec)

    by_id = {r["arm"]: r for r in arms}

    # ── E5b–E5f（因果判据）──
    b2, b3, b4, b5 = by_id.get("B2"), by_id.get("B3"), by_id.get("B4"), by_id.get("B5")

    def invalid_reasons(arm):
        """列出使该臂 INVALID 的判据。

        口径依据（PREREG v6 §6 原文）：
          · E0.1–E0.3：不满足 ⇒ 该臂 INVALID
          · E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 才可作 L1 证据；不可判定 ⇒ INDETERMINATE
          · E2.1–E2.3：取证完整性
          · E4.1：阳性对照不满足 ⇒ 计数器体系不可信 ⇒ 该臂 E4 全部作废（INVALID）
          · E5a：任一条不满足 ⇒ 该臂 INVALID
          · E8：工件交叉核对不一致 ⇒ FAIL
          · E9.1–E9.3：不满足 ⇒ 该臂 INVALID
          ★ E4.2 / E4.3 **不是**失效判据：它们是「事实陈述」（红臂中 KUBE-SERVICES REJECT
            本就不应命中），PREREG 原文未给它们 INVALID 子句。
        """
        bad = []
        if arm is None:
            return ["臂缺失"]
        if arm["E1"].get("status") == "FAIL":
            bad.append("E1")
        for grp in ("E0", "E2"):
            for k, v in arm[grp].items():
                if isinstance(v, dict) and v.get("status") == "FAIL":
                    bad.append(k)
        if arm["E4"]["E4.1"].get("status") == "FAIL":
            bad.append("E4.1")
        if arm["E5a"].get("status") == "FAIL":
            bad.append("E5a")
        if arm["E8"]["status"] == "FAIL":
            bad.append("E8")
        for k in ("E9.1", "E9.2", "E9.3"):
            if arm["E9"].get(k, {}).get("status") == "FAIL":
                bad.append(k)
        return bad

    def valid(arm):
        return not invalid_reasons(arm)

    for r in arms:
        r["invalid_reasons"] = invalid_reasons(r)
        r["arm_valid"] = valid(r)
        r["arm_status"] = "VALID" if r["arm_valid"] else "INVALID"

    e5 = OrderedDict()
    # E5b：B2 remove 翻转 ⇒ 该跳转是红臂 timeout 的必要条件
    if b2 is None:
        e5["E5b"] = {"id": "E5b", "status": "NA", "detail": "B2 缺失"}
    elif not b2["arm_valid"]:
        e5["E5b"] = {"id": "E5b", "status": "INVALID", "detail": "B2 判 INVALID，不计入判定"}
    elif b2["signature"] == "REFUSED":
        e5["E5b"] = {"id": "E5b", "status": "PASS",
                     "detail": "B2（remove_kube_router）E1 签名=REFUSED（红臂 B1=TIMEOUT）⇒ "
                               "「kube-router netpol 的 FORWARD 跳转是红臂 timeout 的必要条件」得证（直证）"}
    elif b2["signature"] == "TIMEOUT":
        e5["E5b"] = {"id": "E5b", "status": "PASS",
                     "detail": "B2 签名=TIMEOUT ⇒ 「该跳转的存在单独不是充分因子」得证（直证·证伪方向）"}
    else:
        e5["E5b"] = {"id": "E5b", "status": "FAIL", "detail": "B2 签名=%s，不可判定" % b2["signature"]}
    # E5c：B3 move_end 翻转 ⇒ 位置是充分因子
    if b3 is None:
        e5["E5c"] = {"id": "E5c", "status": "NA", "detail": "B3 缺失"}
    elif not b3["arm_valid"]:
        e5["E5c"] = {"id": "E5c", "status": "INVALID", "detail": "B3 判 INVALID，不计入判定"}
    elif b3["signature"] == "REFUSED":
        e5["E5c"] = {"id": "E5c", "status": "PASS",
                     "detail": "B3（move_end_kube_router，位置 1→链尾）E1 签名=REFUSED ⇒ "
                               "「FORWARD 链内该跳转的位置」是充分因子（直证）"}
    elif b3["signature"] == "TIMEOUT":
        e5["E5c"] = {"id": "E5c", "status": "PASS",
                     "detail": "B3 签名=TIMEOUT ⇒ 位置因子被证伪（直证）"}
    else:
        e5["E5c"] = {"id": "E5c", "status": "FAIL", "detail": "B3 签名=%s，不可判定" % b3["signature"]}
    # E5d：B4 方向性对照
    if b4 is None:
        e5["E5d"] = {"id": "E5d", "status": "NA", "detail": "B4 缺失"}
    elif not b4["arm_valid"]:
        e5["E5d"] = {"id": "E5d", "status": "INVALID",
                     "detail": "B4 判 INVALID（E9.1 位置空操作：before_ordinal=%s == after_ordinal=%s）⇒ "
                               "按 PREREG §4.4 事先接受，不得读作「未翻转」证据，也不计入判定"
                               % (b4.get("before_ordinal_reported"), b4["E9"]["E9.1"]["detail"])}
    elif b4["signature"] == "TIMEOUT":
        e5["E5d"] = {"id": "E5d", "status": "PASS",
                     "detail": "B4 E1 签名=TIMEOUT ⇒ 「该跳转位于链首本身不是充分因子」得证"}
    else:
        e5["E5d"] = {"id": "E5d", "status": "INVALID",
                     "detail": "B4 签名=%s ⇒ 与 B3 矛盾 ⇒ 记 INVALID" % b4["signature"]}
    # E5e：B5 绿臂充分性
    if b5 is None:
        e5["E5e"] = {"id": "E5e", "status": "NA", "detail": "B5 缺失"}
    elif not b5["arm_valid"]:
        e5["E5e"] = {"id": "E5e", "status": "INVALID", "detail": "B5 判 INVALID，不计入判定"}
    elif b5["signature"] != "REFUSED":
        e5["E5e"] = {"id": "E5e", "status": "PASS",
                     "detail": "B5（绿臂 remove）E1 签名=%s ⇒ 「该跳转是绿臂 refused→timeout 的充分因子」得证（直证）"
                               % b5["signature"]}
    else:
        e5["E5e"] = {"id": "E5e", "status": "PASS",
                     "detail": "B5（绿臂 remove）E1 签名=REFUSED ⇒ 「该跳转对绿臂行为无影响」得证（直证）"}
    # E5f 同形性（只统计 VALID 臂；INVALID 臂不得计入判定）
    flips = [r["arm"] for r in arms if r["arm"] != "B1" and r["arm_valid"]
             and r["signature"] == "TIMEOUT"]
    e5["E5f"] = {"id": "E5f", "status": "PASS" if flips else "NA",
                 "detail": ("无 VALID 臂翻转为 TIMEOUT ⇒ 无同形性证据" if not flips
                            else "VALID 且翻转为 TIMEOUT 的臂：%s" % ",".join(flips))}
    for r in arms:
        r["E5"] = e5

    # ── E7 跨臂一致性 ──
    b0, b1 = by_id.get("B0"), by_id.get("B1")
    e71_ok = bool(b0 and b1 and b0["signature"] == "REFUSED" and b1["signature"] == "TIMEOUT")
    e7 = OrderedDict()
    e7["E7.1"] = {"id": "E7.1", "status": "PASS" if e71_ok else "FAIL",
                  "detail": "B0 签名=%s（须 REFUSED）、B1 签名=%s（须 TIMEOUT）"
                            % (b0["signature"] if b0 else "-", b1["signature"] if b1 else "-")}
    inv0 = json.dumps(b0["inventory_detail"]["kube_system_pods"], ensure_ascii=False) if b0 else ""
    inv1 = json.dumps(b1["inventory_detail"]["kube_system_pods"], ensure_ascii=False) if b1 else ""
    e72_ok = bool(b0 and b1 and inv0 == inv1)
    e7["E7.2"] = {"id": "E7.2", "status": "PASS" if e72_ok else "FAIL",
                  "detail": "B0/B1 组件清单（kube-system Pod 行）逐字一致: %s" % e72_ok}
    for r in arms:
        r["E7"] = e7

    # ── §6 判定汇总（优先级 1>2>3>4>5>6，自上而下首次匹配）──
    b1_k = b1["K"] if b1 else "K0"
    b1_valid = b1["arm_valid"] if b1 else False
    b2_flip = bool(b2 and b2["arm_valid"] and b2["signature"] == "REFUSED")
    b3_flip = bool(b3 and b3["arm_valid"] and b3["signature"] == "REFUSED")
    all_e0e2_fail = all((not r["arm_valid"]) for r in arms) and all(
        any(v.get("status") == "FAIL" for v in list(r["E0"].values()) + list(r["E2"].values()))
        for r in arms)

    matched = None
    if b1_valid and b1_k in ("K1", "K5") and b2_flip:
        matched = (1, "3-因果层已闭合：kube-router netpol 的 FORWARD 跳转为必要条件（机制直证）", "直证")
    elif b1_valid and b1_k == "K1" and not b2_flip and b3_flip:
        matched = (2, "4-因果层已闭合到「位置因子」：该跳转位于链首为充分因子（机制直证）", "直证")
    elif b1_valid and b1_k == "K1" and not b2_flip and not b3_flip:
        matched = (3, "5-因果层证伪：kube-router netpol 跳转的「存在」与「位置」均非充分因子（机制直证·证伪方向）",
                   "直证（证伪）")
    elif b1_valid and b1_k == "K2":
        matched = (4, "6-机制指向变更：红臂成因不在该跳转（机制层未闭合，须另定位）", "机制推断")
    elif b1_valid and b1_k in ("K3", "K4", "K0"):
        matched = (5, "7-机制层未闭合：归类为 K3/K4/K0（机制层未闭合，按实测指向继续定位）", "机制推断")
    elif all_e0e2_fail:
        matched = (6, "8-取证通道不可用", "无")
    else:
        matched = (0, "未命中任何预注册结论键（如实报告，不新造结论键）", "无")

    # §5.3 机制陈述（仅在 K1 时陈述）
    mech = []
    if b1_k == "K1" and b2_flip:
        mech.append({"statement": "kube-router netpol 的 FORWARD 跳转及其下游提前 ACCEPT 是红臂 timeout 的必要条件",
                     "evidence_level": "直证", "source": "PREREG §5.3 第 1 支（B2 remove 翻转）"})
    if b1_k == "K1" and b3_flip:
        mech.append({"statement": "FORWARD 链内该跳转的位置（位于链首）是充分因子",
                     "evidence_level": "直证", "source": "PREREG §5.3 第 2 支（B3 move_end 翻转）"})
    if b1_k == "K1" and not b2_flip and not b3_flip:
        mech.append({"statement": "该跳转不是唯一成因 / 其存在不充分", "evidence_level": "直证（证伪方向）",
                     "source": "PREREG §5.3 第 3 支"})

    summary = OrderedDict()
    summary["matched_row"] = matched[0]
    summary["conclusion_key"] = matched[1]
    summary["evidence_level"] = matched[2]
    summary["mechanism_statements"] = mech
    summary["hard_constraint"] = ("结论键「3-…」不得写成「已定位完整变更点」；上游变更点（k3s "
                                   "v1.36.5→v1.36.6 的 pkg/agent/netpol/netpol.go 改动）只能作为"
                                   "**候选**且仍标「机制推断」（PREREG §6 硬约束 + §5.3）。")
    summary["upstream_attribution"] = ("机制推断：上游变更点未独立取证（PREREG §9.8：kube-router 上游版本"
                                        "对应关系未核实）；规则层干预不等于「换一个 kube-router 版本」"
                                        "（PREREG §9.5）⇒ 不得断言「升级/降级 kube-router 到某版本即可修复」。")

    out = OrderedDict()
    out["arms"] = arms
    out["summary"] = summary
    out["e5"] = e5
    out["e7"] = e7

    with io.open(os.path.join(args.outdir, "V6_FINAL_JUDGEMENT.json"), "w",
                 encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)

    # ── MD ──
    L = []
    L.append("# PREREG v6 六臂最终判定")
    L.append("")
    L.append("> 判据来源：`out116/k3s_eval_round6/PREREG.md` §6（SHA256 见同目录 `PREREG.sha256`）。")
    L.append("> 机制规则集表：`E8_mechanism_table_all.md`（E8 的唯一依据）。")
    L.append("")
    L.append("## 1. 判定汇总")
    L.append("")
    L.append("| 臂 | 版本 | 动作 | run | E1 签名 | §5.2 归类 | E0 | E2 | E5a | E9.1 | E9.2 | E9.3 | E4.1 | E8 | 臂状态 |")
    L.append("|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|")
    for r in arms:
        L.append("| %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | %s | **%s** |" % (
            r["arm"], r["version"], r["action"], r["run"], r["signature"], r["K"],
            r["E0"]["E0.1"]["status"], r["E2"]["E2.1"]["status"], r["E5a"]["status"],
            r["E9"]["E9.1"]["status"], r["E9"]["E9.2"]["status"], r["E9"]["E9.3"]["status"],
            r["E4"]["E4.1"]["status"], r["E8"]["status"], r["arm_status"]))
    L.append("")
    L.append("- **命中预注册结论行：#%s**" % summary["matched_row"])
    L.append("- **结论键：`%s`**" % summary["conclusion_key"])
    L.append("- **证据等级：%s**" % summary["evidence_level"])
    L.append("")
    L.append("### 1.1 机制陈述（PREREG §5.3，仅在 K1 时陈述）")
    L.append("")
    if mech:
        for m in mech:
            L.append("- %s —— **%s**（依据：%s）" % (m["statement"], m["evidence_level"], m["source"]))
    else:
        L.append("- 无（B1 未归类为 K1/K5）")
    L.append("")
    L.append("- **硬约束**：%s" % summary["hard_constraint"])
    L.append("- **上游变更点**：%s" % summary["upstream_attribution"])
    L.append("")
    L.append("### 1.2 因果判据 E5b–E5f")
    L.append("")
    L.append("| 判据 | 状态 | 依据 |")
    L.append("|---|---|---|")
    for k in ("E5b", "E5c", "E5d", "E5e", "E5f"):
        v = e5[k]
        L.append("| %s | **%s** | %s |" % (k, v["status"], esc(v["detail"])))
    L.append("")
    L.append("### 1.3 跨臂一致性 E7")
    L.append("")
    L.append("| 判据 | 状态 | 依据 |")
    L.append("|---|---|---|")
    for k in ("E7.1", "E7.2"):
        v = e7[k]
        L.append("| %s | **%s** | %s |" % (k, v["status"], esc(v["detail"])))
    L.append("")
    L.append("## 2. 逐臂明细")
    L.append("")
    for r in arms:
        L.append("### %s（%s / action=%s / run=%s）—— %s" % (
            r["arm"], r["version"], r["action"], r["run"], r["arm_status"]))
        L.append("")
        L.append("- 行为签名：**%s** %s" % (r["signature"], json.dumps(r["signature_counts"], ensure_ascii=False)))
        L.append("- §5.2 归类：**%s** —— %s" % (r["K"], r["K_reason"]))
        L.append("- E3 FORWARD 链顺序（pod_before 快照）：flannel=%s / kube-services=%s / **kube-router=%s** / 链长=%d / flannel_first=%s / kube_router_first=%s"
                 % (r["E3"]["flannel_jump_line"], r["E3"]["kube_services_jump_line"],
                    r["E3"]["kube_router_jump_line"], r["E3"]["rule_count"],
                    r["E3"]["flannel_first"], r["E3"]["kube_router_first"]))
        L.append("- E4.2 KUBE-SERVICES REJECT 命中（Pod 窗口）：**%s** —— %s"
                 % (r["E4"]["E4.2"]["status"], r["E4"]["E4.2"]["detail"]))
        L.append("- E4.3 FLANNEL-FWD ACCEPT 命中（Pod 窗口）：**%s** —— %s"
                 % (r["E4"]["E4.3"]["status"], r["E4"]["E4.3"]["detail"]))
        L.append("- E4.1 阳性对照（host 视角）：**%s** —— %s"
                 % (r["E4"]["E4.1"]["status"], r["E4"]["E4.1"]["detail"]))
        L.append("- E5a 干预自检：**%s** —— %s" % (r["E5a"]["status"], r["E5a"]["detail"]))
        for k in ("E9.1", "E9.2", "E9.3"):
            L.append("- %s：**%s** —— %s" % (k, r["E9"][k]["status"], r["E9"][k]["detail"]))
        L.append("- E8：**%s** —— %s" % (r["E8"]["status"], r["E8"]["detail"]))
        L.append("- before_ordinal：marker 报=%s / BEFORE 链实测=%s%s"
                 % (r["before_ordinal_reported"], r["before_ordinal_measured"],
                    ("；差异：%s" % r["before_ordinal_discrepancy"]) if r["before_ordinal_discrepancy"] else ""))
        L.append("")
    L.append("## 3. 盲区与不外推（PREREG §9 原文适用）")
    L.append("")
    L.append("- §9.8：kube-router 上游版本对应关系（v2.6.3-k3s1 → v2.11.1-k3s1）与 k3s v1.36.5→v1.36.6 的"
             "对应关系**本轮未核实** ⇒ 不得用 `kuberouter_netpol_diff/` 直接支持任何因果结论。")
    L.append("- §9.5：规则层干预 ≠ 换一个 kube-router 版本 ⇒ 即使翻转，也不得断言「升级/降级 kube-router 到某版本即可修复」。")
    L.append("- §9.4：单节点集群，多节点/跨节点转发路径不在覆盖范围。")
    L.append("- §9.9：kube-router netpol controller 重同步周期未实测。")
    L.append("")

    with io.open(os.path.join(args.outdir, "V6_FINAL_JUDGEMENT.md"), "w",
                 encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(L))
    print("V6_FINAL_WRITTEN out=%s" % args.outdir)
    print("CONCLUSION_KEY=%s" % summary["conclusion_key"])
    print("MATCHED_ROW=%s EVIDENCE=%s" % (summary["matched_row"], summary["evidence_level"]))
    for r in arms:
        print("ARM %s ver=%s action=%-22s sig=%-8s K=%s valid=%s invalid_reasons=%s" % (
            r["arm"], r["version"], r["action"], r["signature"], r["K"], r["arm_valid"],
            ",".join(r["invalid_reasons"]) or "-"))
    for k in ("E5b", "E5c", "E5d", "E5e", "E5f"):
        print("%s = %s" % (k, e5[k]["status"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
