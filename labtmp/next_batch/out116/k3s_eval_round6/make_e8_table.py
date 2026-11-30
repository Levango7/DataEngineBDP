#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""生成 PREREG v6 §6 E8 的「机制规则集表」（MD）+ 控制台摘要。

E8 的产出物 = 一张「机制规则集表」（链路径 × 规则原文 × delta × 命中目标集）。
没有这张表，不得写任何机制层陈述（§6 E8 末句）。
"""
import argparse
import io
import json
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

RE_JUMP = re.compile(r"-j\s+([A-Za-z0-9_.-]+)")


def esc(s):
    """表格单元格转义：ASCII 管道符必须写成 \\| 。"""
    return str(s).replace("|", "\\|")


def build_table(res):
    e8 = res["E8"]
    rows = []
    # KUBE-ROUTER-FORWARD 全规则集
    for key, row in e8["kr_forward_rule_set"].items():
        hits = e8["hit_targets"].get(key, [])
        rows.append({
            "chain": "KUBE-ROUTER-FORWARD",
            "rule": row["rule"],
            "b": "%s/%s" % (row["before_pkts"], row["before_bytes"]),
            "a": "%s/%s" % (row["after_pkts"], row["after_bytes"]),
            "d": row["delta"],
            "st": row["status"],
            "hits": ",".join(hits) if hits else "—",
        })
    # KUBE-NWPLCY 三链
    for key, row in e8["nwplcy_rule_set"].items():
        hits = e8["hit_targets"].get(key, [])
        rows.append({
            "chain": row["chain"],
            "rule": row["rule"],
            "b": "%s/%s" % (row["before_pkts"], row["before_bytes"]),
            "a": "%s/%s" % (row["after_pkts"], row["after_bytes"]),
            "d": row["delta"],
            "st": row["status"],
            "hits": ",".join(hits) if hits else "—",
        })
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--judge-dir", required=True)
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    with io.open(os.path.join(args.judge_dir, "v6_judgement.json"), "r", encoding="utf-8") as fh:
        results = json.load(fh)

    lines = []
    lines.append("# PREREG v6 §6 E8 机制规则集表")
    lines.append("")
    lines.append("> 数据源：run 工件 `k3s-forward-diag-*` 的 `pod_before_*/pod_after_*.filter.save`；")
    lines.append("> 与日志内嵌快照逐条交叉核对结果见每节的「工件交叉核对」。")
    lines.append("> delta 口径与 v5 `analyze_k3s_c.py:delta_map` 一致：按「链名 + 规则原文」匹配；")
    lines.append("> `delta < 0` ⇒ `counter_reset`（不计入命中）；AFTER 才有 ⇒ `new_after`。")
    lines.append("")
    for res in results:
        e8 = res["E8"]
        lines.append("## %s（%s / action=%s / run=%s）" % (
            res["arm"], res["version"], res["action"], res.get("run")))
        lines.append("")
        lines.append("- 行为签名：**%s** %s" % (res["signature"], json.dumps(res["signature_counts"], ensure_ascii=False)))
        lines.append("- E1（v6 口径）：**%s** —— %s" % (res["E1_v6"]["status"], res["E1_v6"]["detail"]))
        lines.append("- §5.2 归类：**%s** —— %s" % (res["classification_K"], res["classification_reason"]))
        lines.append("- M 规模：%d" % res["M_size"])
        lines.append("- E8.3 提前终局 verdict：**%s**" % e8["early_verdict"])
        lines.append("- E8 交叉核对（工件 filter.save vs 日志内嵌快照）：**%s** —— %s"
                     % (res["E8_crosscheck"]["status"], res["E8_crosscheck"]["detail"]))
        lines.append("")
        lines.append("### FORWARD 链顺序（探针时点，pod_before 快照）")
        lines.append("")
        for i, fw_rule in enumerate(res["forward_order_before"], 1):
            lines.append("%d. `%s`" % (i, fw_rule))
        lines.append("")
        lines.append("### E8.1/E8.2/E8.4 机制规则集（链 × 规则原文 × BEFORE/AFTER × delta × 命中目标集）")
        lines.append("")
        lines.append("| 链 | 规则原文 | BEFORE pkts/bytes | AFTER pkts/bytes | delta | 状态 | 命中目标集 |")
        lines.append("|---|---|---|---|---|---|---|")
        for row in build_table(res):
            lines.append("| %s | `%s` | %s | %s | %s | %s | %s |" % (
                esc(row["chain"]), esc(row["rule"]), esc(row["b"]), esc(row["a"]),
                row["d"], row["st"], esc(row["hits"])))
        lines.append("")
        lines.append("### E8.3/E8.5 提前终局 verdict 的逐目标可达性证据")
        lines.append("")
        if e8["early_verdict"] == "NONE":
            lines.append("- 无命中的终局 verdict（ACCEPT/DROP）。")
        else:
            lines.append("| 目标 | verdict | 链路径 | 规则原文 | delta |")
            lines.append("|---|---|---|---|---|")
            seen = set()
            for t, info in e8["per_target"].items():
                for ev in info["early_verdict_hits"]:
                    sig = (t, ev["chain"], ev["rule"], ev["verdict"])
                    if sig in seen:
                        continue
                    seen.add(sig)
                    lines.append("| %s | %s | %s | `%s` | %s |" % (
                        esc(t), ev["verdict"], " → ".join(ev["path"] or []) or "—",
                        esc(ev["rule"]), ev["delta"]))
        lines.append("")
        lines.append("### E9 干预动作生效性")
        lines.append("")
        for k in ("E9.1", "E9.2", "E9.3"):
            if k in res["E9"]:
                v = res["E9"][k]
                lines.append("- %s **%s** — %s" % (k, v["status"], v["detail"]))
        lines.append("")
    with io.open(args.out, "w", encoding="utf-8", newline="\n") as fh:
        fh.write("\n".join(lines))
    print("E8_TABLE_WRITTEN %s lines=%d" % (args.out, len(lines)))
    # 控制台摘要
    for res in results:
        e8 = res["E8"]
        print("=== %s sig=%s K=%s M=%d early=%s ===" % (
            res["arm"], res["signature"], res["classification_K"], res["M_size"], e8["early_verdict"]))
        for key, row in e8["kr_forward_rule_set"].items():
            print("  KR  d=%-6s %-6s hits=%-30s %s" % (
                row["delta"], row["status"],
                ",".join(e8["hit_targets"].get(key, [])) or "-", row["rule"][:110]))
        for key, row in e8["nwplcy_rule_set"].items():
            print("  NW  d=%-6s %-6s hits=%-30s %s" % (
                row["delta"], row["status"],
                ",".join(e8["hit_targets"].get(key, [])) or "-", row["rule"][:110]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
