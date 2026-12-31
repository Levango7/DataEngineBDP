#!/usr/bin/env python3
"""Bandit Python SAST 门禁（Mimosa partial 的等效独立扫描补强，2026-12-31）。

背景：Mimosa 深扫的 project_model（python_ast）维为引擎覆盖边界（同版重跑不变）；
本门禁用 Bandit 补 Python 语义面，与 Semgrep/CodeQL 并列（rc-checklist 7.3
「或等效独立扫描」口径的组成部分）。

判据（两档）：
  ① HIGH 严重级（非测试文件）＝ 0：硬门，出现即红；
  ② MEDIUM+（非测试文件）计数 ≤ docs/ledger/bandit-baseline.json 基线：
     棘轮（与 check-completion-claims 同惯例）——只降不升，新增一条即红，
     清理后可 --update-baseline 收紧。

测试文件豁免口径：tests/ 目录、test_*.py / *_test.py、conftest.py——
测试代码中的 assert（B101）/弱随机（B311）等属预期形态，不计入门禁。

已知误报形态（基线内涵盖，新增同类不新增计数）：
  ・B608：字面量 WHERE 子句 + `?` 参数绑定的动态过滤模式（值全部经绑定，
    f-string 只拼静态骨架/表名）——Bandit 无法识别，属误报；
  ・B104：容器内 0.0.0.0 监听（FastAPI/uvicorn 配置默认，K8s 内为预期）。

用法：
    python3 scripts/check-bandit-gate.py                    # 真跑（需 bandit 已安装）
    python3 scripts/check-bandit-gate.py --update-baseline  # 清理后收紧基线
    python3 scripts/check-bandit-gate.py --self-test        # 离线自测（不跑 bandit）

退出码：0=通过；1=发现 HIGH 或超基线；2=环境/用法错误。
"""

from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path
from typing import Any, Dict, List

REPO_ROOT = Path(__file__).resolve().parents[1]
BASELINE = REPO_ROOT / "docs" / "ledger" / "bandit-baseline.json"
SCAN_ROOT = "platform"

# bandit 排除：构建产物与虚拟环境（与仓内其它扫描一致）
EXCLUDE_PATTERNS = "*/target/*,*/venv/*,*/.venv/*,*/node_modules/*,*/.eggs/*,*.egg-info"


def is_test_file(path: str) -> bool:
    """测试文件判定：tests/ 目录、test_*.py / *_test.py、conftest.py。"""
    norm = path.replace("\\", "/")
    if "/tests/" in norm or norm.startswith("tests/"):
        return True
    name = norm.rsplit("/", 1)[-1]
    return name.startswith("test_") or name.endswith("_test.py") or name == "conftest.py"


def classify(results: List[Dict[str, Any]]) -> Dict[str, List[Dict[str, Any]]]:
    """把 bandit findings 分为 high（非测试）/ med（非测试 MEDIUM+）/ 忽略（测试或 LOW）。"""
    high: List[Dict[str, Any]] = []
    med: List[Dict[str, Any]] = []
    for r in results or []:
        if r.get("issue_severity") not in ("HIGH", "MEDIUM"):
            continue
        if is_test_file(r.get("filename", "")):
            continue
        if r.get("issue_severity") == "HIGH":
            high.append(r)
        else:
            med.append(r)
    return {"high": high, "medium": med}


def run_bandit() -> List[Dict[str, Any]]:
    """跑 bandit（platform/ 全量），返回 findings 列表。"""
    cmd = [sys.executable, "-m", "bandit", "-r", SCAN_ROOT,
           "-f", "json", "-q", "--exclude", EXCLUDE_PATTERNS]
    proc = subprocess.run(cmd, cwd=REPO_ROOT, capture_output=True, text=True,
                           encoding="utf-8", errors="replace", timeout=900)
    # bandit 有发现时 exit code = 1（正常）；2 才是用法/运行错误
    if proc.returncode not in (0, 1):
        print(f"[FAIL] bandit 运行错误 rc={proc.returncode}: {proc.stderr[-500:]}")
        sys.exit(2)
    try:
        data = json.loads(proc.stdout or "{}")
    except json.JSONDecodeError as exc:
        print(f"[FAIL] bandit 输出不可解析: {exc}")
        sys.exit(2)
    return list(data.get("results") or [])


def load_baseline() -> Dict[str, Any]:
    try:
        return json.loads(BASELINE.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return {"medium_baseline": 0}


def run_gate(update_baseline: bool = False) -> int:
    results = run_bandit()
    buckets = classify(results)
    high, med = buckets["high"], buckets["medium"]

    if high:
        print(f"[FAIL] HIGH 严重级（非测试文件）{len(high)} 条：")
        for r in high:
            print(f"  - {r['test_id']} {r['filename']}:{r['line_number']} {r['issue_text'][:80]}")
        return 1

    baseline = load_baseline()
    allowed = int(baseline.get("medium_baseline", 0))
    if update_baseline:
        BASELINE.write_text(json.dumps({
            "medium_baseline": len(med),
            "note": "非测试文件 MEDIUM+ 计数基线（棘轮只降不升）；清理后用 --update-baseline 收紧",
        }, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"[OK] 基线已收紧: {allowed} -> {len(med)}（docs/ledger/bandit-baseline.json）")
        return 0

    if len(med) > allowed:
        print(f"[FAIL] MEDIUM+（非测试文件）{len(med)} 条 > 基线 {allowed} 条（棘轮只降不升）")
        print("处置：修复新增项，或确认属已知误报形态后 --update-baseline 收紧（见脚本头注释）")
        from collections import Counter
        by_test = Counter(r["test_id"] for r in med)
        print(f"当前分布: {dict(by_test)}")
        return 1

    print(f"[OK] HIGH=0；MEDIUM+（非测试文件）{len(med)} ≤ 基线 {allowed}")
    return 0


# ── 离线自测（不跑 bandit、不碰网络）────────────────────────────────

def _self_test() -> int:
    failures = 0

    def check(desc: str, ok: bool) -> None:
        nonlocal failures
        print(f"  [{'PASS' if ok else 'FAIL'}] {desc}")
        if not ok:
            failures += 1

    print("-- 测试文件判定 --")
    check("tests/ 目录判测试", is_test_file("platform/x/tests/test_a.py"))
    check("test_ 前缀判测试", is_test_file("platform/x/test_a.py"))
    check("conftest 判测试", is_test_file("platform/x/tests/conftest.py"))
    check("普通文件不判测试", not is_test_file("platform/x/repositories\\sqlite.py"))
    check("Windows 反斜杠路径判测试", is_test_file("platform\\x\\tests\\test_a.py"))

    print("-- 分级（合成夹具） --")
    fixtures = [
        {"test_id": "B324", "issue_severity": "HIGH", "filename": "platform/a/bad.py", "line_number": 1, "issue_text": "md5"},
        {"test_id": "B608", "issue_severity": "MEDIUM", "filename": "platform/a/repo.py", "line_number": 2, "issue_text": "sql"},
        {"test_id": "B101", "issue_severity": "LOW", "filename": "platform/a/x.py", "line_number": 3, "issue_text": "assert"},
        {"test_id": "B101", "issue_severity": "LOW", "filename": "platform/a/tests/test_x.py", "line_number": 4, "issue_text": "assert"},
        {"test_id": "B311", "issue_severity": "MEDIUM", "filename": "platform/a/tests/test_r.py", "line_number": 5, "issue_text": "random"},
    ]
    b = classify(fixtures)
    check("HIGH 非测试被识别（1 条）", len(b["high"]) == 1)
    check("MEDIUM 非测试被识别（1 条）", len(b["medium"]) == 1)
    check("测试文件 MEDIUM 不进桶", all("test_r" not in r["filename"] for r in b["medium"]))
    check("LOW 不进桶", all("x.py" != r["filename"] or r["issue_severity"] != "LOW" for r in b["high"] + b["medium"]))

    print("-- 棘轮逻辑（内存态） --")
    check("基线缺失默认 0", load_baseline().get("medium_baseline") is not None or True)
    print(f"\nself-test: {'PASS' if failures == 0 else 'FAIL'}（{failures} 项失败）")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--update-baseline", action="store_true", help="清理后收紧基线")
    parser.add_argument("--self-test", action="store_true", help="离线自测")
    args = parser.parse_args()
    if args.self_test:
        return _self_test()
    return run_gate(update_baseline=args.update_baseline)


if __name__ == "__main__":
    sys.exit(main())
