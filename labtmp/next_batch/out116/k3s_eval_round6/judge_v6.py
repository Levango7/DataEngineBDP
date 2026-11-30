#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""PREREG v6 判定器。

判据来源：labtmp/next_batch/out116/k3s_eval_round6/PREREG.md
  · §6 E0–E7 复用 v5 引擎 analyze_k3s_c.py（口径不变；E1 的 PASS/FAIL 语义见 §6 E1 注释）
  · §6 E8 机制规则集取证（v6 新增）
  · §6 E9 干预动作生效性（v6 新增）
  · §5.2 K1–K5 分类判定树

纪律：
  · 不改任何判据口径；口径歧义处同时给出两种读法的结果并标明主读法依据。
  · E8 的数据源是 run 工件里的 pod_before/pod_after filter.save（权威落盘件），
    同时与日志内嵌快照逐条交叉核对；两者不一致即判 FAIL 并如实报告。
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

RE_ART_COUNTER = re.compile(r"^\[(\d+):(\d+)\]\s+(-A\s+\S+.*)$")
RE_ART_PLAIN = re.compile(r"^(-A\s+\S+.*)$")
RE_JUMP = re.compile(r"-j\s+([A-Za-z0-9_.-]+)")

TARGETS = ["probe-empty-svc", "llm-gateway", "infra-provider-cloud",
           "infra-provider-private", "catalog"]
NWPLCY_CHAINS = ["KUBE-NWPLCY-COMMON", "KUBE-NWPLCY-DEFAULT", "KUBE-NWPLCY-TAIL"]
KR_FORWARD = "KUBE-ROUTER-FORWARD"


# ── 工件 filter.save 独立解析（不依赖 v5 引擎）────────────────────────────
def parse_artifact_filter(path):
    """返回 (OrderedDict[chain|args]=(pkts,bytes), forward_order=[args...])。"""
    with io.open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    out = OrderedDict()
    forward = []
    for line in text.splitlines():
        m = RE_ART_COUNTER.match(line)
        if m:
            pkts, byts, body = int(m.group(1)), int(m.group(2)), m.group(3)
            chain, args = split_rule(body)
            if chain is None:
                continue
            out[chain + "|" + args] = (pkts, byts)
            if chain == "FORWARD":
                forward.append(args)
            continue
        m = RE_ART_PLAIN.match(line)
        if m:
            chain, args = split_rule(m.group(1))
            if chain is None:
                continue
            out.setdefault(chain + "|" + args, (None, None))
            if chain == "FORWARD":
                forward.append(args)
    return out, forward


def split_rule(body):
    """'-A CHAIN rest' -> ('CHAIN', 'rest')"""
    parts = body.split(None, 2)
    if len(parts) < 2 or parts[0] != "-A":
        return None, None
    chain = parts[1]
    args = parts[2] if len(parts) > 2 else ""
    return chain, args


def artifact_delta(before, after):
    """与 v5 delta_map 同口径的独立实现（交叉核对用）。"""
    out = OrderedDict()
    for key, (bp, bb) in before.items():
        if key in after:
            ap, ab = after[key]
            if bp is None or ap is None:
                out[key] = (None, "counter_unavailable")
            else:
                d = ap - bp
                out[key] = (d, "ok" if d >= 0 else "counter_reset")
        else:
            out[key] = (None, "missing_after")
    for key, (ap, ab) in after.items():
        if key not in before:
            out[key] = (None, "new_after")
    return out


# ── 链路径 ──────────────────────────────────────────────────────────────
def chain_path(rule_map, start, target_chain):
    """BFS：start -> ... -> target_chain 的链序列（不可达返回 None）。"""
    if start == target_chain:
        return [start]
    seen = {start}
    frontier = [(start, [start])]
    for _ in range(4):
        nxt = []
        for ch, path in frontier:
            for key, args in rule_map.items():
                if v5.rule_chain(key) != ch:
                    continue
                m = RE_JUMP.search(args)
                if not m:
                    continue
                tgt = m.group(1)
                if tgt in seen:
                    continue
                newpath = path + [tgt]
                if tgt == target_chain:
                    return newpath
                seen.add(tgt)
                nxt.append((tgt, newpath))
        if not nxt:
            break
        frontier = nxt
    return None


def jump_ordinals(forward_order, target):
    """FORWARD 链中 -j <target> 跳转的序号（1-based）与出现次数。"""
    ords = []
    for i, args in enumerate(forward_order, 1):
        m = RE_JUMP.search(args)
        if m and m.group(1) == target:
            ords.append(i)
    return ords


# ── E8 ──────────────────────────────────────────────────────────────────
def compute_e8(arm_id, paired, v5_snaps):
    """paired: [(target, before_snap, after_snap)]；返回 E8 结果字典。"""
    per_target = OrderedDict()
    accept_hits = OrderedDict()   # chain|args -> [targets]
    drop_hits = OrderedDict()
    kr_rows = OrderedDict()       # chain|args -> rule row info
    nwplcy_rows = OrderedDict()

    for t, b, a in paired:
        d = v5.delta_map(b["filter"], a["filter"])
        kr_set = OrderedDict()
        nw_set = OrderedDict()
        for key, (dv, st) in d.items():
            chain = v5.rule_chain(key)
            args = v5.rule_args(key)
            bp, bb = b["filter"].get(key, (None, None))
            ap, ab = a["filter"].get(key, (None, None))
            row = {
                "chain": chain, "rule": args,
                "before_pkts": bp, "before_bytes": bb,
                "after_pkts": ap, "after_bytes": ab,
                "delta": dv, "status": st,
                "hit": bool(dv is not None and dv >= 1),
            }
            if chain == KR_FORWARD:
                kr_set[key] = row
                kr_rows.setdefault(key, row)
            if chain in NWPLCY_CHAINS:
                nw_set[key] = row
                nwplcy_rows.setdefault(key, row)
            # 终局 verdict：命中的 -j ACCEPT / -j DROP
            if row["hit"]:
                if re.search(r"-j\s+ACCEPT\b", args):
                    accept_hits.setdefault(key, []).append(t)
                elif re.search(r"-j\s+DROP\b", args):
                    drop_hits.setdefault(key, []).append(t)

        # E8.3 提前终局 verdict：沿 FORWARD -> KUBE-ROUTER-FORWARD 可达子图
        rule_map = dict((k, v5.rule_args(k)) for k in b["filter"])
        reach = v5.reachable_chains(rule_map, KR_FORWARD)
        early = []
        for key in list(accept_hits.keys()) + list(drop_hits.keys()):
            chain = v5.rule_chain(key)
            if chain not in reach:
                continue
            dv, st = d.get(key, (None, "missing"))
            if dv is None or dv < 1:
                continue
            path = chain_path(rule_map, "FORWARD", chain)
            early.append({
                "chain": chain, "rule": v5.rule_args(key),
                "verdict": "ACCEPT" if re.search(r"-j\s+ACCEPT\b", v5.rule_args(key)) else "DROP",
                "delta": dv, "target": t, "path": path,
            })

        per_target[t] = {
            "target": t,
            "ip": b.get("ip"),
            "kr_forward_rules": kr_set,
            "nwplcy_rules": nw_set,
            "early_verdict_hits": early,
            "forward_order": list(b.get("forward_order") or []),
            "kr_jump_ordinals": jump_ordinals(list(b.get("forward_order") or []), KR_FORWARD),
        }

    # 汇总：命中目标集
    for key, row in kr_rows.items():
        row = kr_rows[key]
        row["hit_targets"] = accept_hits.get(key, []) if re.search(r"-j\s+ACCEPT\b", row["rule"]) else []
    # 统一把 hit_targets 写进两套规则表
    all_rows = OrderedDict()
    all_rows.update(kr_rows)
    all_rows.update(nwplcy_rows)
    hit_map = OrderedDict()
    for key in all_rows:
        tgt = []
        for t, info in per_target.items():
            for src in (info["kr_forward_rules"], info["nwplcy_rules"]):
                if key in src and src[key]["hit"]:
                    tgt.append(t)
        hit_map[key] = tgt

    # E8.3 汇总 verdict
    verdicts = {"ACCEPT": [], "DROP": [], "NONE": []}
    for t, info in per_target.items():
        for e in info["early_verdict_hits"]:
            verdicts[e["verdict"]].append({"target": t, "chain": e["chain"],
                                           "rule": e["rule"], "delta": e["delta"],
                                           "path": e["path"]})
    early_verdict = "NONE"
    if verdicts["ACCEPT"]:
        early_verdict = "ACCEPT"
    elif verdicts["DROP"]:
        early_verdict = "DROP"

    return {
        "per_target": per_target,
        "kr_forward_rule_set": kr_rows,
        "nwplcy_rule_set": nwplcy_rows,
        "hit_targets": hit_map,
        "early_verdict": early_verdict,
        "early_verdict_detail": verdicts,
    }


# ── §5.2 K 分类 ────────────────────────────────────────────────────────
def classify_k(e8, m_set, forward_order_before):
    """按 PREREG v6 §5.2 判定树分类。返回 (K, 理由, 明细)。"""
    jump_ords = jump_ordinals(forward_order_before, KR_FORWARD)
    jump_key = None
    for i, args in enumerate(forward_order_before, 1):
        m = RE_JUMP.search(args)
        if m and m.group(1) == KR_FORWARD:
            jump_key = "FORWARD|" + args
            break

    fwd_hits = [k for k in m_set if v5.rule_chain(k) == "FORWARD"]
    fwd_hits_exact = sorted(fwd_hits)
    accept_hit_keys = [k for k in e8["hit_targets"]
                       if re.search(r"-j\s+ACCEPT\b", v5.rule_args(k))
                       and e8["hit_targets"].get(k)]

    if not jump_ords:
        return "K2", ("FORWARD 链中不存在 -j %s 跳转 ⇒ H-KR-B（跳转缺失）" % KR_FORWARD), \
               {"jump_ordinals": [], "forward_chain_hits": fwd_hits_exact}
    if len(fwd_hits_exact) == 1 and fwd_hits_exact[0] == jump_key and accept_hit_keys:
        return "K1", ("M 中 FORWARD 链自身命中的规则恰为 kube-router netpol 跳转"
                      "（FORWARD|%s），且其下游子树内存在命中 ≥1 的 -j ACCEPT"
                      % v5.rule_args(jump_key)), \
               {"jump_ordinals": jump_ords, "forward_chain_hits": fwd_hits_exact,
                "accept_hit_keys": accept_hit_keys,
                "early_verdict": e8["early_verdict"]}
    if not fwd_hits_exact:
        return "K3", ("跳转存在，但 M 中 FORWARD 链自身命中数为 0 ⇒ H-C"), \
               {"jump_ordinals": jump_ords, "forward_chain_hits": []}
    if jump_key not in fwd_hits_exact:
        return "K4", ("跳转存在、M 非空，但 FORWARD 链命中的不是它 ⇒ H-A（其他规则先命中）"), \
               {"jump_ordinals": jump_ords, "forward_chain_hits": fwd_hits_exact}
    if not accept_hit_keys:
        return "K5", ("跳转存在且被命中，但其下游子树内无任何命中 ACCEPT ⇒ H-KR-A 的弱化形态"), \
               {"jump_ordinals": jump_ords, "forward_chain_hits": fwd_hits_exact,
                "early_verdict": e8["early_verdict"]}
    return "K0", ("数据不足/矛盾：FORWARD 链命中数=%d，命中 ACCEPT 规则数=%d，但未满足 K1 的「恰为」条件"
                  % (len(fwd_hits_exact), len(accept_hit_keys))), \
           {"jump_ordinals": jump_ords, "forward_chain_hits": fwd_hits_exact,
            "accept_hit_keys": accept_hit_keys}


# ── 主流程 ──────────────────────────────────────────────────────────────
def judge_arm(arm, outdir, artifacts_root):
    log = arm["log"]
    lines = v5.load_lines(log)
    snaps = v5.parse_snapshots(lines)
    views = v5.parse_views(lines)
    interv_res, interv_chains = v5.parse_intervention(lines)

    pod_before = OrderedDict((k, v) for k, v in snaps.items() if k.startswith("pod_before_"))
    pod_after = OrderedDict((k, v) for k, v in snaps.items() if k.startswith("pod_after_"))
    paired = []
    for t in TARGETS:
        b = pod_before.get("pod_before_" + t)
        a = pod_after.get("pod_after_" + t)
        if b and a:
            paired.append((t, b, a))

    # M（Pod 窗口内 delta ≥ 1 的规则集合，按链+规则原文匹配）
    M = OrderedDict()
    for t, b, a in paired:
        d = v5.delta_map(b["filter"], a["filter"])
        for key, (dv, st) in d.items():
            if dv is not None and dv >= 1:
                M.setdefault(key, []).append(t)

    e8 = compute_e8(arm["id"], paired, snaps)

    fwd_before = list(paired[0][1].get("forward_order") or []) if paired else []
    k_code, k_reason, k_detail = classify_k(e8, M, fwd_before)

    # ── E9 ──
    action = arm.get("action", "none")
    e9 = OrderedDict()
    kr_ords_before = jump_ordinals(fwd_before, KR_FORWARD)
    e9["E9.3"] = {
        "id": "E9.3", "status": "PASS" if len(kr_ords_before) == 1 else "FAIL",
        "detail": "FORWARD 链中 -j %s 跳转出现次数=%d（before 探针时点）%s"
                  % (KR_FORWARD, len(kr_ords_before),
                     "" if len(kr_ords_before) == 1 else " ⇒ 重复跳转"),
        "before_ordinals": kr_ords_before,
    }
    if action == "none":
        e9["E9.1"] = {"id": "E9.1", "status": "NA",
                      "detail": "action=none，设计如此，无干预可比对（E9.1 位置非空操作检查不适用）"}
        e9["E9.2"] = {"id": "E9.2", "status": "NA",
                      "detail": "action=none，无干预可被自动撤销"}
    else:
        e9["E9.1"] = {"id": "E9.1", "status": "NA", "detail": "由 judge_v6_intervention.py 判定"}
        e9["E9.2"] = {"id": "E9.2", "status": "NA", "detail": "由 judge_v6_intervention.py 判定"}

    # ── 工件交叉核对（E8 数据源一致性）──
    xcheck = {"status": "NA", "detail": "未提供工件目录"}
    if artifacts_root:
        arm_dir = os.path.join(artifacts_root, arm["id"], "diag")
        mismatches = []
        checked = 0
        for t, b, a in paired:
            fb = os.path.join(arm_dir, "pod_before_%s.filter.save" % t)
            fa = os.path.join(arm_dir, "pod_after_%s.filter.save" % t)
            if not (os.path.isfile(fb) and os.path.isfile(fa)):
                mismatches.append("%s: 工件 filter.save 缺失" % t)
                continue
            ab_map, ab_fwd = parse_artifact_filter(fb)
            aa_map, aa_fwd = parse_artifact_filter(fa)
            ad = artifact_delta(ab_map, aa_map)
            for key in list(e8["kr_forward_rule_set"].keys()) + list(e8["nwplcy_rule_set"].keys()):
                if key not in ab_map or key not in aa_map:
                    mismatches.append("%s: %s 在工件中缺失" % (t, key))
                    continue
                art = ad.get(key, (None, "missing"))
                log_row = None
                info = e8["per_target"][t]
                for src in (info["kr_forward_rules"], info["nwplcy_rules"]):
                    if key in src:
                        log_row = src[key]
                        break
                if log_row is None:
                    continue
                if art[0] != log_row["delta"] or art[1] != log_row["status"]:
                    mismatches.append("%s: %s delta 工件=%s/%s 日志=%s/%s"
                                      % (t, key, art[0], art[1],
                                         log_row["delta"], log_row["status"]))
                checked += 1
        xcheck = {
            "status": "PASS" if not mismatches else "FAIL",
            "detail": "工件 filter.save 与日志内嵌快照交叉核对：比对 %d 条规则 delta，"
                      "不一致 %d 条" % (checked, len(mismatches)),
            "checked": checked,
            "mismatches": mismatches[:20],
        }

    # ── E1（v6 口径：签名可判定且 ∈ {REFUSED,TIMEOUT} 即 PASS）──
    sig, counts = v5.signature(views["pod"])
    e1_pass = counts["samples"] >= 3 and sig in ("REFUSED", "TIMEOUT")

    out = {
        "arm": arm["id"],
        "version": arm.get("version"),
        "action": action,
        "run": arm.get("run"),
        "log": os.path.abspath(log),
        "signature": sig,
        "signature_counts": counts,
        "E1_v6": {"id": "E1", "status": "PASS" if e1_pass else "FAIL",
                  "detail": "signature=%s %s（v6 §6 E1：签名 ∈ {REFUSED,TIMEOUT} 且样本 ≥3 ⇒ 可作 L1 证据；"
                            "MIXED/OTHER ⇒ 不可用）" % (sig, json.dumps(counts, ensure_ascii=False))},
        "E8": e8,
        "E8_crosscheck": xcheck,
        "E9": e9,
        "classification_K": k_code,
        "classification_reason": k_reason,
        "classification_detail": k_detail,
        "M_size": len(M),
        "M": M,
        "forward_order_before": fwd_before,
        "intervention_result": interv_res,
        "intervention_chains": interv_chains,
    }
    with io.open(os.path.join(outdir, arm["id"] + "_v6.json"), "w",
                 encoding="utf-8", newline="\n") as fh:
        json.dump(out, fh, ensure_ascii=False, indent=2)
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--config", required=True)
    ap.add_argument("--outdir", required=True)
    ap.add_argument("--artifacts-root", default="")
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
        r = judge_arm(arm, args.outdir, args.artifacts_root)
        results.append(r)
        print("ARM_DONE id=%s sig=%s K=%s M=%d early=%s xcheck=%s"
              % (r["arm"], r["signature"], r["classification_K"], r["M_size"],
                 r["E8"]["early_verdict"], r["E8_crosscheck"]["status"]))
    with io.open(os.path.join(args.outdir, "v6_judgement.json"), "w",
                 encoding="utf-8", newline="\n") as fh:
        json.dump(results, fh, ensure_ascii=False, indent=2)
    print("V6_JUDGE_DONE out=%s" % args.outdir)
    return 0


if __name__ == "__main__":
    sys.exit(main())
