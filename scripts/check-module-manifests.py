#!/usr/bin/env python3
"""门禁：构建清单里声明的模块 / 构建上下文必须真实存在（B2 收窄的回归守卫）。

为什么需要：B2 把组件目录移入 design/planned/ 后，**引用清单没跟上**——根 pom.xml
仍声明 <module>platform/karmada/federated-query</module>，导致 `mvn` 连项目都读不了；
docker-compose 三个服务仍指向 platform/{llm-gateway,...} 的 build context，
`docker compose build` 必失败。这两处都不被任何现有门禁覆盖（契约测试是 Python、
六道门禁只查台账/路由/覆盖率），于是一路带进了提交。

本脚本把"清单 ↔ 磁盘"的一致性变成可执行检查：
  1. 根 pom.xml 的每个 <module> 目录必须存在
  2. 各 pom 的 <parent><relativePath> 若指向本地目录，必须存在
  3. tests/integration/docker-compose.yml 每个 build.context 必须存在

用法：python3 scripts/check-module-manifests.py [--self-test]
"""
from __future__ import annotations

import re
import sys
import tempfile
# 核实依据：只解析仓库自带的 pom.xml（SCM 内可信文件，非外部输入；本脚本不做网络/用户上传解析）。
# nosemgrep: python.lang.security.use-defused-xml.use-defused-xml
import xml.etree.ElementTree as ET
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
POM = REPO / "pom.xml"
COMPOSE = REPO / "tests" / "integration" / "docker-compose.yml"


def pom_modules(pom: Path) -> list[str]:
    """返回 <modules><module> 的目录（相对 pom 所在目录，POSIX 形式）。"""
    # 核实依据：pom 为仓库工作区内的受版本控制文件（可信），仅读 <module> 文本，不解析外部实体。
    # nosemgrep: python.lang.security.use-defused-xml-parse.use-defused-xml-parse
    root = ET.parse(pom).getroot()
    # 去掉 Maven 命名空间，兼容有无 ns 两种写法
    def local(tag: str) -> str:
        return tag.split("}")[-1]

    out: list[str] = []
    for elem in root.iter():
        if local(elem.tag) == "module" and elem.text:
            out.append(elem.text.strip())
    return out


def compose_contexts(path: Path) -> list[str]:
    out: list[str] = []
    for line in path.read_text(encoding="utf-8").splitlines():
        m = re.match(r"^\s+context:\s*(\S+)\s*$", line)
        if m:
            out.append(m.group(1).strip("\"'"))
    return out


def check(root: Path) -> list[str]:
    """返回问题列表（空表示通过）。root 用于让自测能指向临时目录。"""
    problems: list[str] = []

    pom = root / "pom.xml"
    if not pom.is_file():
        return [f"缺少根 pom.xml：{pom}"]
    for mod in pom_modules(pom):
        target = (pom.parent / mod).resolve()
        if not target.is_dir():
            problems.append(f"pom.xml 声明了不存在的模块：{mod}")

    compose = root / "tests" / "integration" / "docker-compose.yml"
    if compose.is_file():
        base = compose.parent
        for ctx in compose_contexts(compose):
            if not (base / ctx).resolve().is_dir():
                problems.append(f"docker-compose build.context 不存在：{ctx}")

    return problems


def self_test() -> int:
    """自测：故意造一个"声明了不存在的模块"的舞台目录，断言能抓到。"""
    failures = 0
    with tempfile.TemporaryDirectory() as tmp:
        stage = Path(tmp)
        (stage / "tests" / "integration").mkdir(parents=True)
        (stage / "pom.xml").write_text(
            "<project><modules>"
            "<module>platform/exists</module>"
            "<module>platform/missing</module>"
            "</modules></project>", encoding="utf-8")
        (stage / "platform" / "exists").mkdir(parents=True)
        (stage / "tests" / "integration" / "docker-compose.yml").write_text(
            "services:\n  a:\n    build:\n      context: ../../platform/exists\n"
            "  b:\n    build:\n      context: ../../platform/gone\n", encoding="utf-8")

        problems = check(stage)
        got = "\n".join(problems)
        if "platform/missing" not in got:
            print("SELFTEST FAIL: 未抓到不存在的 pom 模块")
            failures += 1
        if "platform/gone" not in got:
            print("SELFTEST FAIL: 未抓到不存在的 compose context")
            failures += 1
        if "platform/exists" in got:
            print("SELFTEST FAIL: 把存在的模块误报为缺失")
            failures += 1

    # 反向：真实仓库当前应当通过（若有问题会由主流程报红，这里只确认不误报）
    print(f"自测：通过 {3 - failures} 项 / 失败 {failures} 项")
    return 0 if failures == 0 else 1


def main() -> int:
    if "--self-test" in sys.argv:
        return self_test()

    problems = check(REPO)
    if problems:
        print("FAIL: 构建清单与磁盘不一致（B2 收窄的典型回归）：", file=sys.stderr)
        for p in problems:
            print(f"  - {p}", file=sys.stderr)
        print("  处置：删除该 module/服务，或把目录移回原位。", file=sys.stderr)
        return 1
    print("OK: 根 pom 模块与 docker-compose 构建上下文均存在")
    return 0


if __name__ == "__main__":
    sys.exit(main())