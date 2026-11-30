#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""打印六臂机制层关键事实（供台账落笔取数，不做新判定）。"""
import io
import json
import os
import re
import sys
from collections import OrderedDict

HERE = os.path.dirname(os.path.abspath(__file__))
JUDGE = os.path.join(HERE, "judge_v6_all", "v6_judgement.json")
FINAL = os.path.join(HERE, "V6_FINAL_JUDGEMENT.json")

MARK20 = "0x20000"
MARK10 = "0x10000"


def main():
    with io.open(JUDGE, "r", encoding="utf-8") as fh:
        v6 = {r["arm"]: r for r in json.load(fh)}
    with io.open(FINAL, "r", encoding="utf-8") as fh:
        fin = json.load(fh)
    fin_by = {r["arm"]: r for r in fin["arms"]}

    for arm in ("B0", "B1", "B2", "B3", "B4", "B5"):
        r = v6[arm]
        f = fin_by[arm]
        print("=" * 110)
        print("ARM %s  ver=%s action=%s sig=%s K=%s valid=%s" % (
            arm, r["version"], r["action"], r["signature"], r["classification_K"], f["arm_valid"]))
        e8 = r["E8"]
        # ── FORWARD 链逐条（pod_before 快照）＋ 该条是否在 M 中命中 ──
        M = r.get("M") or {}
        order = r.get("forward_order_before") or []
        print("  FORWARD 链（pod_before，%d 条；★=M 中命中）：" % len(order))
        for i, args in enumerate(order, 1):
            key = "FORWARD|" + args
            hit = "★" if key in M else " "
            print("    %2d %s %s" % (i, hit, args[:150]))
        # ── 终局 verdict：只列 FORWARD 可达子树内、命中数≥3 的规则 ──
        agg = OrderedDict()
        for t, info in e8["per_target"].items():
            for ev in info["early_verdict_hits"]:
                k = (ev["chain"], ev["rule"], ev["verdict"])
                agg.setdefault(k, []).append(t)
        print("  终局 verdict 命中规则（命中目标数≥3 的）：")
        any_v = False
        for (ch, rule, vd), tg in agg.items():
            if len(tg) < 3:
                continue
            any_v = True
            print("    [%s] %s | targets=%d/5 | %s" % (ch, vd, len(tg), rule[:130]))
        if not any_v:
            print("    （无）")
        # ── KUBE-NWPLCY 三链关键规则 ──
        print("  KUBE-NWPLCY 关键规则 delta：")
        for key, row in e8["nwplcy_rule_set"].items():
            args = row["rule"]
            if MARK20 in args or MARK10 in args or "ESTABLISHED" in args or "INVALID" in args:
                print("    d=%-6s %-6s hits=%-2d %s" % (
                    row["delta"], row["status"], len(e8["hit_targets"].get(key, [])), args[:120]))
        rej = f.get("reject_detail") or {}
        nrej = sum(1 for v in rej.values() if v.get("status") == "PASS")
        print("  E4.2 KUBE-SERVICES REJECT 命中目标数 = %d/5" % nrej)
        print("  E4.3 FLANNEL-FWD ACCEPT 命中目标数 = %d/5" % (
            sum(1 for v in (f.get("flannel_detail") or {}).values() if v.get("status") == "PASS")))
        print("  M 中 FORWARD 链自身命中的规则数 = %d" % len(
            [k for k in M if k.startswith("FORWARD|")]))
        print("  KUBE-ROUTER-FORWARD 规则集条数 = %d；工件交叉核对 = %s（%s）" % (
            len(e8["kr_forward_rule_set"]), r["E8_crosscheck"]["status"],
            r["E8_crosscheck"]["detail"]))
    print("=" * 110)
    s = fin["summary"]
    print("SUMMARY matched_row=%s" % s["matched_row"])
    print("SUMMARY conclusion_key=%s" % s["conclusion_key"])
    print("SUMMARY evidence_level=%s" % s["evidence_level"])
    for m in s["mechanism_statements"]:
        print("SUMMARY mech[%s] %s" % (m["evidence_level"], m["statement"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
