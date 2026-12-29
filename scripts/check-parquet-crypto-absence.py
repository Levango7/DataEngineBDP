#!/usr/bin/env python3
"""Parquet 加密模块缺席守卫（#1036 / CVE-2026-73334）。

背景：CVE-2026-73334 影响 org.apache.parquet.crypto.keytools（类在
parquet-hadoop 内），NVD 范围 1.12.2+ 无上限且无修复版 ⇒ 升级不能根治。
本仓对 Parquet 仅做普通（未加密）读写，受影响代码路径在源码面与运行时面
均不出现。根治手段分两层：
  ① 运行时面：spark-cluster Dockerfile 的 parquet-crypto-strip 步骤把
     /opt/spark/jars 下所有 jar 里的 /parquet/crypto/ 类条目物理剥离，
     并在剥离后断言「运行时类路径无 /parquet/crypto/」（残留即构建失败）；
  ② 源码面：本守卫。

本脚本钉两件事（防豁免静默腐烂）：
  A. 全仓源码（platform/ 下 .java/.scala/.kt/.py/.go）不得引用
     org.apache.parquet.crypto / parquet.crypto.keytools / CryptoProperties
     —— 一旦有人开始使用 Parquet 模块化加密，本守卫转红，迫使重新评估
     R6 豁免与运行时剥离，而不是让豁免静默覆盖新风险。
  B. spark-cluster Dockerfile 必须含运行时剥离步骤与剥离后断言
     （接线断言：标记 parquet-crypto-strip + /parquet/crypto/ 残留断言）。

用法：
    python3 scripts/check-parquet-crypto-absence.py             # 扫描 + 接线断言
    python3 scripts/check-parquet-crypto-absence.py --self-test  # 离线自测

退出码：0=通过；1=发现引用或接线缺失；2=用法错误。
"""

from __future__ import annotations

import argparse
import os
import re
import sys
from pathlib import Path
from typing import List, Tuple

REPO_ROOT = Path(__file__).resolve().parents[1]

# 源码面扫描根与扩展名（排除文档/生成物，避免抑制账本自身的说明文字误命中）
SCAN_ROOTS = ["platform"]
SCAN_SUFFIXES = (".java", ".scala", ".kt", ".py", ".go")
EXCLUDE_DIRS = {"target", "build", "node_modules", ".git"}

# 引用模式：Parquet 加密模块的入口面（keytools / CryptoProperties / 加密读写）
SOURCE_PATTERNS = [
    re.compile(r"org\.apache\.parquet\.crypto", re.IGNORECASE),
    re.compile(r"parquet\.crypto\.keytools", re.IGNORECASE),
    re.compile(r"parquet\.crypto\.CryptoProperties", re.IGNORECASE),
]

SPARK_DOCKERFILE = REPO_ROOT / "platform" / "batch-pipeline" / "docker" / "spark-cluster" / "Dockerfile"

# 接线断言：运行时剥离步骤与剥离后断言必须在 Dockerfile 里
WIRING_MARKERS = ["parquet-crypto-strip", "/parquet/crypto/"]


def scan_texts(pairs: List[Tuple[str, str]]) -> List[str]:
    """对 (路径, 文本) 列表做源码面扫描，返回违规项描述。"""
    violations: List[str] = []
    for rel, text in pairs:
        for lineno, line in enumerate(text.splitlines(), start=1):
            for pat in SOURCE_PATTERNS:
                if pat.search(line):
                    violations.append(f"{rel}:{lineno}: 引用 Parquet 加密模块（{pat.pattern}）")
                    break
    return violations


def scan_tree(root: Path) -> List[str]:
    """扫描 root 下所有源码文件，返回违规项描述。"""
    pairs: List[Tuple[str, str]] = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames[:] = [d for d in dirnames if d not in EXCLUDE_DIRS]
        for fn in filenames:
            if fn.endswith(SCAN_SUFFIXES):
                p = Path(dirpath) / fn
                try:
                    text = p.read_text(encoding="utf-8", errors="ignore")
                except OSError:
                    continue
                pairs.append((str(p.relative_to(REPO_ROOT)), text))
    return scan_texts(pairs)


def wiring_violations(dockerfile_text: str) -> List[str]:
    """接线断言：剥离步骤与残留断言都必须在 Dockerfile 里。"""
    return [f"spark-cluster Dockerfile 缺少接线标记：{m}"
            for m in WIRING_MARKERS if m not in dockerfile_text]


def run_checks() -> Tuple[int, List[str]]:
    """执行真实检查，返回 (违规数, 违规列表)。"""
    findings: List[str] = []
    findings += scan_tree(REPO_ROOT / "platform")
    try:
        df_text = SPARK_DOCKERFILE.read_text(encoding="utf-8")
    except OSError as exc:
        findings.append(f"无法读取 {SPARK_DOCKERFILE}：{exc}")
        df_text = ""
    findings += wiring_violations(df_text)
    return len(findings), findings


# ── 离线自测（不碰网络、不依赖真实仓库内容）──────────────────────────

def _self_test() -> int:
    failures = 0

    def check(desc: str, ok: bool) -> None:
        nonlocal failures
        print(f"  [{'PASS' if ok else 'FAIL'}] {desc}")
        if not ok:
            failures += 1

    print("-- 源码面扫描（合成夹具）--")
    good = "import org.apache.parquet.hadoop.ParquetReader;  // 普通读写，不涉及加密"
    bad = "import org.apache.parquet.crypto.keytools.KeyToolMetadata;"
    bad2 = "org.apache.parquet.crypto.CryptoProperties props = CryptoProperties.builder().build();"
    check("普通 parquet 引用不误报", scan_texts([("ok.java", good)]) == [])
    check("keytools 引用被识别", len(scan_texts([("bad.java", bad)])) == 1)
    check("CryptoProperties 引用被识别", len(scan_texts([("bad2.java", bad2)])) == 1)
    check("大小写不敏感", len(scan_texts([("bad3.java", "ORG.APACHE.PARQUET.CRYPTO.KeyToolMetadata")])) == 1)
    check("单文件多行只报一次/行", len(scan_texts([("m.java", bad + "\n" + bad)])) == 2)

    print("-- 接线断言（合成夹具）--")
    check("齐全接线通过", wiring_violations("RUN ... parquet-crypto-strip ... /parquet/crypto/ ...") == [])
    check("缺剥离步骤被识别", len(wiring_violations("echo hi")) == 2)
    check("缺残留断言被识别", len(wiring_violations("parquet-crypto-strip only")) == 1)

    print("-- 自包含性：扫描根与排除目录存在性 --")
    check("SCAN_ROOTS 非空", len(SCAN_ROOTS) > 0)
    check("排除目录含 target", "target" in EXCLUDE_DIRS)

    print(f"\nself-test: {'PASS' if failures == 0 else 'FAIL'}（{failures} 项失败）")
    return 1 if failures else 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--self-test", action="store_true", help="离线自测（不扫描真实仓库）")
    args = parser.parse_args()

    if args.self_test:
        return _self_test()

    count, findings = run_checks()
    if count:
        print(f"[FAIL] Parquet 加密模块缺席守卫发现 {count} 项：")
        for f in findings:
            print(f"  - {f}")
        print("处置：本仓对 Parquet 仅做普通读写；若确需使用 Parquet 模块化加密，")
        print("必须先重新评估 R6 豁免与运行时剥离（#1036 / CVE-2026-73334）。")
        return 1
    print("[OK] 源码面零引用 Parquet 加密模块；spark-cluster Dockerfile 剥离接线完整。")
    return 0


if __name__ == "__main__":
    sys.exit(main())
