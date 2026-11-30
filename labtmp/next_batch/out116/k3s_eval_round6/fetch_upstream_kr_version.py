#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""独立取证：k3s v1.36.5+k3s1 与 v1.36.6+k3s1 的 kube-router 版本对应关系。

方法（不依赖任何未核实的中转结论）：
  · 直接从 k3s-io/k3s 官方仓库的 tag ref 读取 go.mod（模块依赖即 kube-router 版本 pin）
    与 Dockerfile（构建期 ARG pin），两者互为交叉印证。
  · 只输出与 kube-router 相关的行，避免大文件噪声。

输出：upstream_kuberouter_version.json
"""
import io
import json
import os
import re
import subprocess
import sys
from collections import OrderedDict

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)),
                   "upstream_kuberouter_version.json")
RE_KR = re.compile(r"kube-router|kuberouter", re.I)
RE_VERSION_ARG = re.compile(r"(?i)(KUBE_?ROUTER[A-Z_]*VERSION|KR_VERSION)")


def gh_raw(repo, path, ref):
    url = "repos/%s/contents/%s?ref=%s" % (repo, path, ref.replace("+", "%2B"))
    p = subprocess.run(["gh", "api", "-H", "Accept: application/vnd.github.raw", url],
                       capture_output=True)
    return p.returncode, p.stdout.decode("utf-8", "replace"), p.stderr.decode("utf-8", "replace")


def kr_lines(text):
    out = []
    for i, ln in enumerate(text.splitlines(), 1):
        if RE_KR.search(ln):
            out.append({"line_no": i, "text": ln.strip()})
    return out


def main():
    repo = "k3s-io/k3s"
    tags = ["v1.36.5+k3s1", "v1.36.6+k3s1"]
    result = {"source": "GitHub API contents endpoint, repo=%s" % repo,
              "method": "读取 tag ref 下的 go.mod / Dockerfile，筛出 kube-router 相关行",
              "tags": OrderedDict()}
    for tag in tags:
        entry = OrderedDict()
        for path in ("go.mod", "Dockerfile"):
            rc, out, err = gh_raw(repo, path, tag)
            item = {"http_rc": rc}
            if rc == 0:
                lines = kr_lines(out)
                item["bytes"] = len(out.encode("utf-8"))
                item["kube_router_lines"] = lines
                # go.mod：抽出版本号；Dockerfile：抽出 ARG 定义行
                vers = []
                for l in lines:
                    # 权威来源：replace 指令指向 k3s-io/kube-router 的具体版本
                    m = re.search(r"=>\s*github\.com/k3s-io/kube-router/v2\s+(v[\w.\-]+)", l["text"])
                    if m:
                        vers.append({"kind": "replace_directive",
                                     "module": "github.com/cloudnativelabs/kube-router/v2",
                                     "resolved_to": "github.com/k3s-io/kube-router/v2",
                                     "version": m.group(1),
                                     "line_no": l["line_no"], "text": l["text"]})
                    m2 = re.search(r"(?i)ARG\s+([A-Z_]*KUBE_?ROUTER[A-Z_]*VERSION[A-Z_]*)=(\S+)", l["text"])
                    if m2:
                        vers.append({"kind": "dockerfile_arg",
                                     "arg": m2.group(1), "version": m2.group(2),
                                     "line_no": l["line_no"], "text": l["text"]})
                item["parsed_versions"] = vers
                item["all_kube_router_lines"] = [l["text"] for l in lines]
            else:
                item["stderr"] = err.strip()[:400]
            entry[path] = item
        result["tags"][tag] = entry

    # 交叉结论
    concl = []
    for tag in tags:
        e = result["tags"][tag]
        vers = []
        for path in ("go.mod", "Dockerfile"):
            for v in e[path].get("parsed_versions") or []:
                vers.append((path, v.get("version")))
        concl.append({"tag": tag, "versions": sorted(set(v for _, v in vers if v)),
                      "sources": [p for p, _ in vers]})
    result["cross_summary"] = concl
    diff = (concl[0]["versions"] != concl[1]["versions"]) if len(concl) == 2 else None
    result["versions_differ_between_tags"] = diff
    result["status"] = "MEASURED" if all(
        result["tags"][t][p].get("http_rc") == 0 for t in tags for p in ("go.mod", "Dockerfile")
    ) else "PARTIAL"

    with io.open(OUT, "w", encoding="utf-8", newline="\n") as fh:
        json.dump(result, fh, ensure_ascii=False, indent=2)
    print("UPSTREAM_WRITE %s status=%s" % (OUT, result["status"]))
    for c in concl:
        print("TAG %-16s versions=%s sources=%s" % (c["tag"], c["versions"], c["sources"]))
    print("DIFFER=%s" % result["versions_differ_between_tags"])
    return 0


if __name__ == "__main__":
    sys.exit(main())
