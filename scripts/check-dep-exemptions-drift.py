#!/usr/bin/env python3
"""漂移门禁：依赖漏洞豁免账 ↔ 仓内实际声明必须逐字一致。

事实源：`docs/dependency-vuln-exemptions.yaml`（豁免账，唯一事实源）。
被门禁的对象：
  ① `.github/workflows/*.yml` 里的 `pip-audit --ignore-vuln <ID>`（隐形豁免）；
  ② 仓内真实的依赖声明（pom.xml / requirements*.txt / package.json）。

判据
----
  1. 隐形豁免（workflow → 账本）：workflow 里每个 `--ignore-vuln <ID>` 都必须在账本里有同名 `id`。
  2. 账本 → workflow（仅 `pip_audit_ignore: true` 的条目）：该 ID 必须在至少一个 workflow 的
     `--ignore-vuln` 里真的出现（注释里提到不算「在用」）。
  3. 声明一致（账本 declared ↔ 仓内实际声明）：maven / python / npm 三种生态各按本仓写法逐字符比对。
  4. installed 一致：账本 `installed` 必须与仓内实际版本逐字符相等。
  5. 过期豁免：`expired_at` 必须是 YYYY-MM-DD 且不早于今天（UTC）。
  6. 账本自身合法性：YAML 解析失败 / 结构不对 / 缺必填字段 / 缺 `declared` 块。

退出码
------
  0  一致（无隐形豁免、无漂移、无过期、无失明）
  1  漂移 / 违规（隐形豁免、声明不符、installed 不符、过期、账本登记未使用）
  2  失明（账本不可用 / 声明定位不到 / 账本自身不合法）⇒ **不放行**

用法：
  python3 scripts/check-dep-exemptions-drift.py             # 真判定
  python3 scripts/check-dep-exemptions-drift.py --self-test # 离线夹具（不碰真实仓、不碰网络）
  python3 scripts/check-dep-exemptions-drift.py --root <假仓根> --ledger <假账本>
"""
import argparse
import datetime
import io
import json
import os
import re
import shutil
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LEDGER_REL = os.path.join('docs', 'dependency-vuln-exemptions.yaml')
WORKFLOW_DIR_REL = os.path.join('.github', 'workflows')
WORKFLOW_DIR_DISPLAY = '.github/workflows'

REQUIRED_FIELDS = ('id', 'package', 'installed', 'severity', 'expired_at', 'source')

try:
    import yaml
except ImportError:  # pragma: no cover - 只走「缺依赖 ⇒ rc=2」这一条路
    yaml = None

if yaml is not None:
    class _LedgerLoader(yaml.SafeLoader):
        """只保留字符串 / 布尔 / 空值解析。

        为什么不用 safe_load 原样：YAML 1.1 会把 `26.10` 解析成 float 26.1、把
        `2027-01-31` 解析成 date 对象 —— 版本号与日期必须保持**字面量**，否则
        「逐字符相等」这个判据本身就不可靠。这里显式去掉 int / float / timestamp
        三个隐式解析器。
        """

    _LedgerLoader.yaml_implicit_resolvers = {
        key: [(tag, regexp) for tag, regexp in value
              if tag not in ('tag:yaml.org,2002:float',
                             'tag:yaml.org,2002:int',
                             'tag:yaml.org,2002:timestamp')]
        for key, value in yaml.SafeLoader.yaml_implicit_resolvers.items()
    }


# --------------------------------------------------------------------------
# 小工具
# --------------------------------------------------------------------------
def _text(value):
    """把标量转成「用于逐字符比较」的文本。"""
    if isinstance(value, str):
        return value
    if value is None:
        return ''
    if isinstance(value, bool):
        return 'true' if value else 'false'
    if isinstance(value, (datetime.datetime, datetime.date)):
        return value.isoformat()
    return str(value)


def _is_blank(value):
    if value is None:
        return True
    if isinstance(value, str):
        return value.strip() == ''
    return False


def _is_true(value):
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in ('true', 'yes', 'on')
    return False


def _normalize_rel(rel):
    if not isinstance(rel, str):
        return ''
    return rel.replace('\\', '/').strip()


def _rel_display(root, path):
    try:
        rel = os.path.relpath(path, root)
    except ValueError:
        return path
    if rel.startswith('..'):
        return path
    return rel.replace('\\', '/')


def _resolve_under_root(root, rel):
    """把账本里写的仓内相对路径解析成绝对路径；越界/缺失 ⇒ 返回原因。"""
    norm = _normalize_rel(rel)
    if not norm:
        return None, 'declared.file 缺失或不是字符串'
    if os.path.isabs(norm) or norm.startswith('/') or (len(norm) > 1 and norm[1] == ':'):
        return None, 'declared.file 必须是仓内相对路径：%s' % norm
    parts = [p for p in norm.split('/') if p not in ('', '.')]
    if any(p == '..' for p in parts):
        return None, 'declared.file 越出仓根：%s' % norm
    return os.path.join(root, *parts), None


def _read_repo_text(root, rel):
    """读仓内文件文本；返回 (text, err)，err 非空即「定位不到」。"""
    path, err = _resolve_under_root(root, rel)
    if err:
        return None, err
    if not os.path.isfile(path):
        return None, '仓内找不到文件：%s' % _normalize_rel(rel)
    try:
        with io.open(path, encoding='utf-8') as fh:
            return fh.read(), None
    except (IOError, OSError) as exc:
        return None, '读取文件失败：%s（%s）' % (_normalize_rel(rel), exc)
    except UnicodeDecodeError as exc:
        return None, '文件不是合法 UTF-8：%s（%s）' % (_normalize_rel(rel), exc)


def _line_number(text, pos):
    return text.count('\n', 0, pos) + 1


def _find_ledger_line(text, cid):
    """在账本原文里定位 `id:` 行号（给报告当行号线索）。"""
    if not isinstance(cid, str) or not cid:
        return None
    m = re.search(r"(?m)^[ \t]*-[ \t]+id:[ \t]*[\"']?%s[\"']?[ \t]*$" % re.escape(cid), text)
    if not m:
        return None
    return _line_number(text, m.start())


def _parse_date(value):
    """按 YYYY-MM-DD 解析；解析不出来返回 None。"""
    if isinstance(value, datetime.datetime):
        return value.date()
    if isinstance(value, datetime.date):
        return value
    if isinstance(value, str):
        try:
            return datetime.datetime.strptime(value.strip(), '%Y-%m-%d').date()
        except ValueError:
            return None
    return None


def _res(status, version=None, loc=None, reason=None, notes=None):
    return {'status': status, 'version': version, 'loc': loc,
            'reason': reason, 'notes': notes or []}


# --------------------------------------------------------------------------
# 账本
# --------------------------------------------------------------------------
def _load_ledger(path):
    """返回 (entries, fatal_errors, text)。fatal_errors 非空 ⇒ 账本不可用。"""
    if not os.path.isfile(path):
        return None, ['豁免账不存在：%s' % path], ''
    try:
        with io.open(path, encoding='utf-8') as fh:
            text = fh.read()
    except (IOError, OSError) as exc:
        return None, ['豁免账读取失败：%s（%s）' % (path, exc)], ''
    except UnicodeDecodeError as exc:
        return None, ['豁免账不是合法 UTF-8：%s（%s）' % (path, exc)], ''
    try:
        doc = yaml.load(text, Loader=_LedgerLoader)
    except Exception as exc:
        return None, ['豁免账 YAML 解析失败：%s' % exc], text
    if not isinstance(doc, dict):
        return None, ['豁免账顶层不是字典（实际 %s）' % type(doc).__name__], text
    entries = doc.get('vulnerabilities')
    if not isinstance(entries, list):
        return None, ['豁免账的 vulnerabilities 不是列表（实际 %s）'
                      % type(entries).__name__], text
    return entries, [], text


# --------------------------------------------------------------------------
# workflow 扫描
# --------------------------------------------------------------------------
def _strip_comment(line):
    """去掉行内注释（尊重单/双引号），返回「可执行部分」。

    为什么要去注释：workflow 里常有「本轮定向豁免：--ignore-vuln PYSEC-xxx」这种
    注释。注释里提到 ≠ 真的在用；判据 2 要求「workflow 真的在用这个豁免」，
    所以扫描必须只认未被注释掉的部分。
    """
    out = []
    quote = None
    i = 0
    while i < len(line):
        ch = line[i]
        if quote:
            if ch == '\\' and quote == '"' and i + 1 < len(line):
                out.append(ch)
                out.append(line[i + 1])
                i += 2
                continue
            if ch == quote:
                quote = None
            out.append(ch)
        else:
            if ch in ('"', "'"):
                quote = ch
                out.append(ch)
            elif ch == '#':
                break
            else:
                out.append(ch)
        i += 1
    return ''.join(out)


IGNORE_VULN_RE = re.compile(r'--ignore-vuln(?:[=\s]+)([A-Za-z0-9][A-Za-z0-9._-]*)')


def _scan_workflows(root):
    """返回 (wf_ids, err)。wf_ids: {ID: [(仓内相对路径, 行号), ...]}。"""
    wf_dir = os.path.join(root, WORKFLOW_DIR_REL)
    if not os.path.isdir(wf_dir):
        return None, '找不到 workflow 目录：%s' % WORKFLOW_DIR_DISPLAY
    wf_ids = {}
    try:
        names = sorted(n for n in os.listdir(wf_dir) if n.endswith('.yml'))
    except OSError as exc:
        return None, 'workflow 目录读取失败：%s（%s）' % (WORKFLOW_DIR_DISPLAY, exc)
    for name in names:
        path = os.path.join(wf_dir, name)
        try:
            with io.open(path, encoding='utf-8') as fh:
                lines = fh.read().split('\n')
        except (IOError, OSError) as exc:
            return None, 'workflow 读取失败：%s（%s）' % (name, exc)
        except UnicodeDecodeError as exc:
            return None, 'workflow 不是合法 UTF-8：%s（%s）' % (name, exc)
        for lineno, raw in enumerate(lines, 1):
            for m in IGNORE_VULN_RE.finditer(_strip_comment(raw)):
                wf_ids.setdefault(m.group(1), []).append(
                    ('%s/%s' % (WORKFLOW_DIR_DISPLAY, name), lineno))
    return wf_ids, None


# --------------------------------------------------------------------------
# declared 解析：maven / python / npm / go
# --------------------------------------------------------------------------
MAVEN_DEP_BLOCK_RE = re.compile(r'<dependency>(.*?)</dependency>', re.S)
MAVEN_PROPS_RE = re.compile(r'<properties>(.*?)</properties>', re.S)
PROP_REF_RE = re.compile(r'^\$\{([^}]+)\}$')


def _pom_property(pom_text, raw_version, declared_property):
    """解析 pom 里的 <version>：字面量直接用；${prop} 去同文件 <properties> 里查。"""
    m = PROP_REF_RE.match(raw_version)
    if not m:
        if '${' in raw_version:
            return None, None, '版本写成复合属性引用 %s，解析器失明' % raw_version
        return raw_version, None, None
    actual_prop = m.group(1).strip()
    prop = actual_prop
    if isinstance(declared_property, str) and declared_property.strip():
        prop = declared_property.strip()
    props = MAVEN_PROPS_RE.search(pom_text)
    if not props:
        return None, actual_prop, '文件里没有 <properties> 块，属性 %s 解析不到' % actual_prop
    pm = re.search(r'<%s>[ \t]*([^<]*?)[ \t]*</%s>' % (re.escape(prop), re.escape(prop)),
                   props.group(1))
    if not pm:
        return None, actual_prop, '在 <properties> 里解析不到属性 %s' % prop
    value = pm.group(1).strip()
    if '${' in value:
        return None, actual_prop, '属性 %s 的值 %s 仍是属性引用，解析器失明' % (prop, value)
    return value, actual_prop, None


def _resolve_maven(root, decl):
    coordinate = decl.get('coordinate')
    if not isinstance(coordinate, str) or coordinate.count(':') != 1:
        return _res('blind', reason='declared.coordinate 不是合法的 groupId:artifactId：%r'
                    % (coordinate,))
    group, artifact = coordinate.split(':')
    rel = _normalize_rel(decl.get('file'))
    text, err = _read_repo_text(root, decl.get('file'))
    if err:
        return _res('blind', reason=err)
    found = []
    for m in MAVEN_DEP_BLOCK_RE.finditer(text):
        block = m.group(1)
        if not re.search(r'<groupId>[ \t]*%s[ \t]*</groupId>' % re.escape(group), block):
            continue
        if not re.search(r'<artifactId>[ \t]*%s[ \t]*</artifactId>' % re.escape(artifact), block):
            continue
        vm = re.search(r'<version>(.*?)</version>', block, re.S)
        if not vm:
            continue
        value, actual_prop, perr = _pom_property(text, vm.group(1).strip(), decl.get('property'))
        if perr:
            return _res('blind', reason='%s（%s）' % (perr, rel))
        notes = []
        declared_prop = decl.get('property')
        if (isinstance(declared_prop, str) and declared_prop.strip()
                and actual_prop and declared_prop.strip() != actual_prop):
            notes.append('[漂移] 账本 declared.property 与 pom 里 <version> 实际引用的属性名不一致'
                         '  - %s：账本写 %s / pom 里是 %s'
                         % (rel, declared_prop.strip(), actual_prop))
        found.append((value, _line_number(text, m.start()), notes))
    if not found:
        return _res('blind', reason='在 %s 里找不到同时含 <groupId>%s</groupId> 与 '
                                   '<artifactId>%s</artifactId> 的 <dependency> 块'
                    % (rel, group, artifact))
    distinct = set(v for v, _, _ in found)
    if len(distinct) > 1:
        return _res('blind', reason='%s 里 %s 有多个 <dependency> 块且版本不一致（%s），解析器失明'
                    % (rel, coordinate, '、'.join(sorted(distinct))))
    value, lineno, notes = found[0]
    return _res('ok', version=value, loc='%s:%d' % (rel, lineno), notes=notes)


def _resolve_python(root, decl):
    package = decl.get('package')
    if not isinstance(package, str) or not package.strip():
        return _res('blind', reason='declared.package 缺失或不是字符串')
    version = decl.get('version')
    if not isinstance(version, str) or not version.strip():
        return _res('blind', reason='declared.version 缺失或不是字符串')
    pkg = package.strip()
    rel = _normalize_rel(decl.get('file'))
    text, err = _read_repo_text(root, decl.get('file'))
    if err:
        return _res('blind', reason=err)
    pins = []
    mentions = []
    pkg_pat = re.escape(pkg)
    for lineno, raw in enumerate(text.split('\n'), 1):
        line = raw.rstrip('\r')
        m = re.match(r'^[ \t]*%s(?:\[[^\]]*\])?[ \t]*==[ \t]*([^\s#;]+)[ \t]*(#.*)?$' % pkg_pat, line)
        if m:
            pins.append((m.group(1), lineno))
        elif re.search(r'(?<![A-Za-z0-9._-])%s(?![A-Za-z0-9._-])' % pkg_pat, line):
            mentions.append((lineno, line.strip()))
    if pins:
        value, lineno = pins[0]
        actual = '、'.join('%s（第 %d 行）' % (v, ln) for v, ln in pins)
        return _res('ok', version=value, loc='%s:%d' % (rel, lineno),
                    reason='仓内实际是 %s' % actual)
    if mentions:
        lineno, snippet = mentions[0]
        return _res('drift', loc='%s:%d' % (rel, lineno),
                    reason='期望（账本 declared.version）：%s；实际：%s 里提到了 %s，'
                           '但没有 ==%s 的精确 pin（出现于第 %d 行：%s）'
                           % (version.strip(), rel, pkg, version.strip(), lineno, snippet))
    return _res('blind', reason='在 %s 里完全找不到包名 %s' % (rel, pkg))


NPM_BLOCKS = ('dependencies', 'devDependencies', 'overrides')


def _resolve_npm(root, decl):
    package = decl.get('package')
    if not isinstance(package, str) or not package.strip():
        return _res('blind', reason='declared.package 缺失或不是字符串')
    version = decl.get('version')
    if not isinstance(version, str) or not version.strip():
        return _res('blind', reason='declared.version 缺失或不是字符串')
    pkg = package.strip()
    rel = _normalize_rel(decl.get('file'))
    if os.path.basename(rel) != 'package.json':
        return _res('blind', reason='declared.file 必须是 package.json：%s' % rel)
    text, err = _read_repo_text(root, rel)
    if err:
        return _res('blind', reason=err)
    try:
        doc = json.loads(text)
    except ValueError as exc:
        return _res('blind', reason='package.json 解析失败：%s（%s）' % (rel, exc))
    if not isinstance(doc, dict):
        return _res('blind', reason='package.json 顶层不是对象：%s' % rel)
    hits = []
    for block in NPM_BLOCKS:
        value = doc.get(block)
        if isinstance(value, dict) and pkg in value and isinstance(value[pkg], str):
            hits.append((block, value[pkg]))
    if not hits:
        return _res('blind', reason='在 %s 的 dependencies / devDependencies / overrides '
                                   '三个块里都找不到 key %s' % (rel, pkg))
    detail = '、'.join('%s=%s' % (b, v) for b, v in hits)
    return _res('ok', version=hits[0][1], loc='%s:%s.%s' % (rel, hits[0][0], pkg),
                reason='仓内实际是 %s' % detail)


def _resolve_go(root, decl):
    """go 生态：go.mod 里 `require <module> <version>` 的字面版本。"""
    package = decl.get('package')
    if not isinstance(package, str) or not package.strip():
        return _res('blind', reason='declared.package 缺失或不是字符串')
    version = decl.get('version')
    if not isinstance(version, str) or not version.strip():
        return _res('blind', reason='declared.version 缺失或不是字符串')
    module = package.strip()
    rel = _normalize_rel(decl.get('file'))
    if os.path.basename(rel) != 'go.mod':
        return _res('blind', reason='declared.file 必须是 go.mod：%s' % rel)
    text, err = _read_repo_text(root, rel)
    if err:
        return _res('blind', reason=err)
    pattern = r'(?m)^[ \t]*(?:require[ \t]+)?%s[ \t]+([^\s/]+)' % re.escape(module)
    pins = [(m.group(1), _line_number(text, m.start())) for m in re.finditer(pattern, text)]
    if not pins:
        return _res('blind', reason='在 %s 里找不到模块 %s 的 require 声明' % (rel, module))
    distinct = set(v for v, _ in pins)
    if len(distinct) > 1:
        return _res('blind', reason='%s 里 %s 有多个 require 且版本不一致（%s），解析器失明'
                    % (rel, module, '、'.join(sorted(distinct))))
    return _res('ok', version=pins[0][0], loc='%s:%d' % (rel, pins[0][1]))


RESOLVERS = {
    'maven': _resolve_maven,
    'python': _resolve_python,
    'npm': _resolve_npm,
    'go': _resolve_go,
}


# --------------------------------------------------------------------------
# 核心判定
# --------------------------------------------------------------------------
def _render(blind, drift, n_entries):
    lines = []
    if blind:
        lines.append('══ 失明（⇒ rc=2，不放行）══')
        for block in blind:
            lines.extend(block)
    if drift:
        lines.append('══ 漂移 / 违规（⇒ rc=1）══')
        for block in drift:
            lines.extend(block)
    if not blind and not drift:
        lines.append('一致：豁免账 %d 条、workflow --ignore-vuln 与仓内实际声明逐字对齐' % n_entries)
    rc = 2 if blind else (1 if drift else 0)
    lines.append('结论：rc=%d（失明 %d 项 / 漂移 %d 项）' % (rc, len(blind), len(drift)))
    return lines


def check_repo(root, ledger_path):
    """核心判定。返回 (rc, report_lines)：0=一致 / 1=漂移违规 / 2=失明。"""
    if yaml is None:
        return 2, ['[失明] PyYAML 未安装：无法解析豁免账（先 pip install pyyaml 再重跑）']

    entries, fatal, ledger_text = _load_ledger(ledger_path)
    if fatal:
        return 2, ['[失明] 豁免账不可用：%s' % f for f in fatal]

    blind = []
    drift = []
    ledger_rel = _rel_display(root, ledger_path)

    wf_ids, wf_err = _scan_workflows(root)
    if wf_err:
        blind.append(['[失明] %s' % wf_err])
        wf_ids = {}

    ledger_ids = {}
    for item in entries:
        if isinstance(item, dict):
            cid = item.get('id')
            if isinstance(cid, str) and cid.strip():
                ledger_ids[cid.strip()] = item

    # 判据 1：隐形豁免（workflow → 账本）
    for vid in sorted(wf_ids):
        if vid not in ledger_ids:
            occ = '、'.join('%s:%d' % (p, n) for p, n in wf_ids[vid])
            drift.append(['[漂移] 隐形豁免：workflow 里有、账本里没有',
                          '  - %s' % vid,
                          '    出现于：%s' % occ])

    today = datetime.datetime.now(datetime.timezone.utc).date()

    for index, item in enumerate(entries):
        if not isinstance(item, dict):
            blind.append(['[失明] 账本条目不是映射（%s 第 %d 条）' % (ledger_rel, index + 1)])
            continue
        cid = item.get('id')
        cid_text = cid.strip() if isinstance(cid, str) and cid.strip() else '<无 id>'
        line_no = _find_ledger_line(ledger_text, cid) if isinstance(cid, str) else None
        if line_no:
            where = '%s:%d' % (ledger_rel, line_no)
        else:
            where = '%s（第 %d 条）' % (ledger_rel, index + 1)

        missing = [f for f in REQUIRED_FIELDS if _is_blank(item.get(f))]
        if missing:
            blind.append(['[失明] 账本条目缺必填字段：%s' % '、'.join(missing),
                          '  - %s（%s）' % (cid_text, where)])

        # 判据 5：过期豁免
        if 'expired_at' not in missing:
            exp_date = _parse_date(item.get('expired_at'))
            if exp_date is None:
                blind.append(['[失明] expired_at 不是 YYYY-MM-DD（无法判定是否过期）',
                              '  - %s（%s）expired_at=%r'
                              % (cid_text, where, item.get('expired_at'))])
            elif exp_date < today:
                drift.append(['[漂移] 豁免已过期',
                              '  - %s（%s）expired_at=%s < 今天（UTC）%s'
                              % (cid_text, where, exp_date.isoformat(), today.isoformat())])

        # 判据 2：账本 → workflow（仅 pip_audit_ignore: true）
        if _is_true(item.get('pip_audit_ignore')) and isinstance(cid, str) and cid.strip():
            if cid.strip() not in wf_ids:
                drift.append(['[漂移] 账本登记了豁免但 workflow 没在用',
                              '  - %s（%s）' % (cid.strip(), where),
                              '    workflow 里找不到 --ignore-vuln %s' % cid.strip()])

        # 判据 3 / 4：declared ↔ 仓内实际声明、installed ↔ 仓内实际版本
        declared = item.get('declared')
        if not isinstance(declared, list) or not declared:
            blind.append(['[失明] 账本条目缺 declared 定位块（无法核对仓内实际声明）',
                          '  - %s（%s）' % (cid_text, where)])
            continue
        for d_index, decl in enumerate(declared):
            if not isinstance(decl, dict):
                blind.append(['[失明] declared[%d] 不是映射（%s）' % (d_index, where)])
                continue
            eco = decl.get('ecosystem')
            if not isinstance(eco, str) or not eco.strip():
                blind.append(['[失明] declared[%d] 缺 ecosystem（%s）' % (d_index, where)])
                continue
            resolver = RESOLVERS.get(eco.strip().lower())
            if resolver is None:
                blind.append(['[失明] declared[%d] 不支持的 ecosystem：%s（%s）'
                              % (d_index, eco.strip(), where)])
                continue
            res = resolver(root, decl)
            label = '%s（%s）declared[%d] %s' % (cid_text, where, d_index, eco.strip())
            pkg_label = decl.get('coordinate') or decl.get('package') or ''
            if res['status'] == 'blind':
                blind.append(['[失明] 声明定位不到（不放行）',
                              '  - %s %s' % (label, pkg_label),
                              '    原因：%s' % res['reason']])
                continue
            if res['status'] == 'drift':
                drift.append(['[漂移] 账本 declared 与仓内实际声明不符',
                              '  - %s %s' % (label, pkg_label),
                              '    %s' % res['reason']])
                continue
            actual = res['version']
            loc = res['loc']
            declared_version = _text(decl.get('version'))
            if declared_version != actual:
                drift.append(['[漂移] 账本 declared 版本与仓内实际声明不符',
                              '  - %s %s' % (label, pkg_label),
                              '    期望（账本 declared.version）：%s' % declared_version,
                              '    实际（仓内 %s）：%s' % (loc, actual)])
            installed = _text(item.get('installed'))
            if installed != actual:
                drift.append(['[漂移] 账本 installed 与仓内实际声明不符',
                              '  - %s %s' % (label, pkg_label),
                              '    期望（账本 installed）：%s' % installed,
                              '    实际（仓内 %s）：%s' % (loc, actual)])
            for note in res.get('notes') or []:
                drift.append([note])

    rc = 2 if blind else (1 if drift else 0)
    return rc, _render(blind, drift, len(entries))


# --------------------------------------------------------------------------
# 自测：离线夹具（不碰真实仓、不碰网络）
# --------------------------------------------------------------------------
LEDGER_FIXTURE = """vulnerabilities:
  - id: GHSA-mcr4-qmvw-px4g
    package: org.lz4:lz4-java
    installed: "1.8.1"
    fixed: ""
    severity: HIGH
    reason: "夹具条目"
    followup: "夹具条目"
    expired_at: {future}
    source: "夹具"
    declared:
      - ecosystem: maven
        file: pom.xml
        coordinate: org.lz4:lz4-java
        version: "1.8.1"

  - id: GHSA-black-fixture
    package: black
    installed: "26.10.1"
    fixed: ""
    severity: HIGH
    reason: "夹具条目"
    expired_at: {future}
    source: "夹具"
    declared:
      - ecosystem: python
        file: requirements.txt
        package: black
        version: "26.10.1"

  - id: GHSA-npm-fixture
    package: uuid
    installed: "11.1.1"
    fixed: ""
    severity: MEDIUM
    reason: "夹具条目"
    expired_at: {future}
    source: "夹具"
    declared:
      - ecosystem: npm
        file: frontend/package.json
        package: uuid
        version: "11.1.1"

  - id: PYSEC-2026-0001
    package: mlflow
    installed: "3.15.1"
    fixed: ""
    severity: HIGH
    reason: "夹具条目"
    expired_at: {future}
    source: "夹具"
    pip_audit_ignore: true
    declared:
      - ecosystem: python
        file: requirements.txt
        package: mlflow
        version: "3.15.1"
"""

POM_FIXTURE = """<?xml version="1.0" encoding="UTF-8"?>
<project xmlns="http://maven.apache.org/POM/4.0.0">
  <modelVersion>4.0.0</modelVersion>
  <groupId>org.example</groupId>
  <artifactId>fixture</artifactId>
  <version>1.0.0</version>
  <properties>
    <lz4.version>1.8.1</lz4.version>
  </properties>
  <dependencyManagement>
    <dependencies>
      <dependency>
        <groupId>org.lz4</groupId>
        <artifactId>lz4-java</artifactId>
        <version>${lz4.version}</version>
      </dependency>
    </dependencies>
  </dependencyManagement>
</project>
"""

REQS_FIXTURE = """# 夹具
black==26.10.1
mlflow==3.15.1
"""

PKG_FIXTURE = """{
  "name": "fixture",
  "version": "1.0.0",
  "dependencies": {
    "uuid": "11.1.1"
  }
}
"""

WORKFLOW_FIXTURE = """name: fixture-audit
on:
  push:
    branches: [main]
jobs:
  pip-audit:
    runs-on: ubuntu-latest
    steps:
      - name: pip-audit
        # 夹具：这一行是定向豁免
        run: pip-audit --strict -r requirements.txt --ignore-vuln PYSEC-2026-0001 --format=json
"""


def _write_fixture_file(path, text):
    parent = os.path.dirname(path)
    if parent and not os.path.isdir(parent):
        os.makedirs(parent)
    with io.open(path, 'w', encoding='utf-8', newline='\n') as fh:
        fh.write(text)


def _build_fixture(tmp):
    """写一份结构完整、与真仓同形的夹具（账本 + 假仓）。"""
    future = (datetime.datetime.now(datetime.timezone.utc).date()
              + datetime.timedelta(days=400)).isoformat()
    paths = {
        'ledger': os.path.join(tmp, 'docs', 'dependency-vuln-exemptions.yaml'),
        'pom': os.path.join(tmp, 'pom.xml'),
        'reqs': os.path.join(tmp, 'requirements.txt'),
        'pkg': os.path.join(tmp, 'frontend', 'package.json'),
        'wf': os.path.join(tmp, '.github', 'workflows', 'x.yml'),
    }
    _write_fixture_file(paths['ledger'], LEDGER_FIXTURE.format(future=future))
    _write_fixture_file(paths['pom'], POM_FIXTURE)
    _write_fixture_file(paths['reqs'], REQS_FIXTURE)
    _write_fixture_file(paths['pkg'], PKG_FIXTURE)
    _write_fixture_file(paths['wf'], WORKFLOW_FIXTURE)
    return paths


def _fixture_index(ledger_path):
    """从夹具账本里读出各生态的 (id, declared) 与 pip_audit_ignore 的 id（动态取，不硬编码）。"""
    with io.open(ledger_path, encoding='utf-8') as fh:
        doc = yaml.load(fh.read(), Loader=_LedgerLoader)
    by_eco = {}
    pip_id = None
    for item in (doc.get('vulnerabilities') or []):
        if _is_true(item.get('pip_audit_ignore')):
            pip_id = item.get('id')
        for decl in (item.get('declared') or []):
            eco = (decl.get('ecosystem') or '').strip().lower()
            by_eco.setdefault(eco, (item.get('id'), decl))
    return by_eco, pip_id


def _read_text(path):
    with io.open(path, encoding='utf-8') as fh:
        return fh.read()


def _locate(path, pattern, flags=0):
    """用正则定位待变异目标；返回 match 或 None。"""
    return re.search(pattern, _read_text(path), flags)


def _apply_re(path, pattern, repl, flags=0):
    """按正则改写；返回是否真的改到了（防「变异空转」）。"""
    text = _read_text(path)
    new_text, count = re.subn(pattern, repl, text, count=1, flags=flags)
    if count == 0 or new_text == text:
        return False
    _write_fixture_file(path, new_text)
    return True


def _replace_once(path, old, new):
    """把已定位到的原文片段替换掉；返回是否真的改到了。"""
    text = _read_text(path)
    if old not in text:
        return False
    _write_fixture_file(path, text.replace(old, new, 1))
    return True


def _derive_unused_id(vid):
    """从已存在的 ID 派生出另一个**账本里没有**的 ID（动态，不硬编码具体内容）。"""
    m = re.search(r'(\d+)(\D*)$', vid)
    if m:
        return vid[:m.start(1)] + str(int(m.group(1)) + 1) + m.group(2)
    return vid + '-x'


def _remove_declared_block(path):
    """删掉账本里第一处 declared 块（行级操作；目标由正则定位）。"""
    with io.open(path, encoding='utf-8') as fh:
        lines = fh.read().split('\n')
    start = None
    for i, line in enumerate(lines):
        if re.match(r'^[ \t]*declared:[ \t]*$', line):
            start = i
            break
    if start is None:
        return False
    end = start + 1
    while end < len(lines) and not re.match(r'^[ \t]*-[ \t]+id:', lines[end]):
        end += 1
    if end == start + 1:
        return False
    new_lines = lines[:start] + lines[end:]
    _write_fixture_file(path, '\n'.join(new_lines))
    return True


def run_self_test():
    if yaml is None:
        print('[失明] PyYAML 未安装：无法运行自测（先 pip install pyyaml 再重跑）', file=sys.stderr)
        return 2

    passed = 0
    failed = 0

    def check(name, expect, got):
        nonlocal passed, failed
        if got == expect:
            passed += 1
            print('  ✓ %s ⇒ %s' % (name, got))
        else:
            failed += 1
            print('  ✗ %s ⇒ %s（期望 %s）' % (name, got, expect))

    def check_contains(name, report, needle):
        hit = any(needle in line for line in report)
        check(name, True, hit)

    print('-- 依赖豁免漂移门禁自测（离线夹具，不碰真实仓、不碰网络）--')
    tmp = tempfile.mkdtemp(prefix='dep-exemptions-drift-selftest.')
    try:
        paths = _build_fixture(tmp)
        root = tmp
        ledger = paths['ledger']

        # ① 真夹具 ⇒ rc=0
        rc, report = check_repo(root, ledger)
        check('真夹具（账本 + 假仓声明齐全）⇒ 绿（rc=0）', 0, rc)
        if rc != 0:
            for line in report[:6]:
                print('      %s' % line)

        # ② 账本 declared 版本与仓内声明不符 ⇒ rc=1
        _build_fixture(tmp)
        by_eco, _ = _fixture_index(ledger)
        maven_id = by_eco['maven'][0]
        pattern = r'(?ms)(-[ \t]+id:[ \t]*%s\b.*?version:[ \t]*")([^"]+)(")' % re.escape(maven_id)
        check('变异①定位到账本里的 declared 版本行', True, _locate(ledger, pattern) is not None)
        check('变异①真的改到了账本里的 declared 版本', True,
              _apply_re(ledger, pattern,
                        lambda m: m.group(1) + m.group(2) + '-driftprobe' + m.group(3)))
        rc, report = check_repo(root, ledger)
        check('变异①账本 declared 版本与仓内声明不符 ⇒ 判红（rc=1）', 1, rc)
        check_contains('变异①报告点出了 declared 版本漂移', report, 'declared 版本与仓内实际声明不符')

        # ③ 账本 installed 与仓内实际版本不符 ⇒ rc=1
        _build_fixture(tmp)
        by_eco, _ = _fixture_index(ledger)
        maven_id = by_eco['maven'][0]
        pattern = r'(?ms)(-[ \t]+id:[ \t]*%s\b.*?installed:[ \t]*")([^"]+)(")' % re.escape(maven_id)
        check('变异②定位到账本里的 installed 行', True, _locate(ledger, pattern) is not None)
        check('变异②真的改到了账本里的 installed', True,
              _apply_re(ledger, pattern,
                        lambda m: m.group(1) + m.group(2) + '-driftprobe' + m.group(3)))
        rc, report = check_repo(root, ledger)
        check('变异②账本 installed 与仓内实际版本不符 ⇒ 判红（rc=1）', 1, rc)
        check_contains('变异②报告点出了 installed 漂移', report, 'installed 与仓内实际声明不符')

        # ④ 过期条目 ⇒ rc=1
        _build_fixture(tmp)
        yesterday = (datetime.datetime.now(datetime.timezone.utc).date()
                     - datetime.timedelta(days=1)).isoformat()
        pattern = r'(?m)^([ \t]*expired_at:[ \t]*)(\S+)([ \t]*)$'
        check('变异③定位到账本里的 expired_at 行', True, _locate(ledger, pattern) is not None)
        check('变异③真的改到了账本里的 expired_at', True,
              _apply_re(ledger, pattern, lambda m: m.group(1) + yesterday + m.group(3)))
        rc, report = check_repo(root, ledger)
        check('变异③过期条目 ⇒ 判红（rc=1）', 1, rc)
        check_contains('变异③报告点出了豁免已过期', report, '豁免已过期')

        # ⑤ workflow 有 --ignore-vuln 但账本无 ⇒ rc=1（隐形豁免）
        _build_fixture(tmp)
        m = _locate(paths['wf'], r'--ignore-vuln(?:[=\s]+)([A-Za-z0-9][A-Za-z0-9._-]*)')
        check('变异④定位到 workflow 里的 --ignore-vuln', True, m is not None)
        new_id = _derive_unused_id(m.group(1)) if m else 'PYSEC-0000-0000'
        pattern = r'(--ignore-vuln(?:[=\s]+))([A-Za-z0-9][A-Za-z0-9._-]*)'
        check('变异④真的改到了 workflow 的 --ignore-vuln', True,
              _apply_re(paths['wf'], pattern,
                        lambda mm: mm.group(0) + ' --ignore-vuln ' + new_id))
        rc, report = check_repo(root, ledger)
        check('变异④workflow 有 --ignore-vuln 但账本无 ⇒ 判红（rc=1）', 1, rc)
        check_contains('变异④报告点出了隐形豁免', report, '隐形豁免')

        # ⑥ 账本 pip_audit_ignore 登记但 workflow 没引用 ⇒ rc=1
        _build_fixture(tmp)
        by_eco, pip_id = _fixture_index(ledger)
        pattern = r'--ignore-vuln(?:[=\s]+)%s(?![A-Za-z0-9._-])' % re.escape(pip_id)
        check('变异⑤定位到 workflow 里对应账本 id 的 --ignore-vuln', True,
              _locate(paths['wf'], pattern) is not None)
        check('变异⑤真的改到了 workflow 的 --ignore-vuln', True,
              _apply_re(paths['wf'], pattern, ''))
        rc, report = check_repo(root, ledger)
        check('变异⑤账本登记了豁免但 workflow 没引用 ⇒ 判红（rc=1）', 1, rc)
        check_contains('变异⑤报告点出了「账本登记了豁免但 workflow 没在用」', report,
                       '账本登记了豁免但 workflow 没在用')

        # ⑦ maven 块定位不到 ⇒ rc=2
        _build_fixture(tmp)
        by_eco, _ = _fixture_index(ledger)
        coordinate = by_eco['maven'][1].get('coordinate')
        group = coordinate.split(':')[0]
        pom_text = _read_text(paths['pom'])
        target = None
        for bm in re.finditer(r'<dependency>.*?</dependency>', pom_text, re.S):
            if re.search(r'<groupId>[ \t]*%s[ \t]*</groupId>' % re.escape(group), bm.group(0)):
                target = bm.group(0)
                break
        check('变异⑥定位到 pom 里的 <dependency> 块', True, target is not None)
        check('变异⑥真的改到了 pom 里的 <dependency> 块', True,
              _replace_once(paths['pom'], target, '') if target else False)
        rc, report = check_repo(root, ledger)
        check('变异⑥maven 块定位不到 ⇒ 失明（rc=2）', 2, rc)
        check_contains('变异⑥报告点出了声明定位不到', report, '声明定位不到')

        # ⑧ python 包名定位不到 ⇒ rc=2
        _build_fixture(tmp)
        by_eco, _ = _fixture_index(ledger)
        python_pkg = by_eco['python'][1].get('package')
        pattern = r'(?m)^([ \t]*)%s[ \t]*==[^\n]*\n?' % re.escape(python_pkg)
        check('变异⑦定位到 requirements 里的包行', True, _locate(paths['reqs'], pattern) is not None)
        check('变异⑦真的改到了 requirements 的包行', True,
              _apply_re(paths['reqs'], pattern, ''))
        rc, report = check_repo(root, ledger)
        check('变异⑦python 包名定位不到 ⇒ 失明（rc=2）', 2, rc)
        check_contains('变异⑦报告点出了声明定位不到', report, '声明定位不到')

        # ⑨ npm key 定位不到 ⇒ rc=2
        _build_fixture(tmp)
        by_eco, _ = _fixture_index(ledger)
        npm_pkg = by_eco['npm'][1].get('package')
        pattern = r'(?m)^([ \t]*)"%s"[ \t]*:[^\n]*\n?' % re.escape(npm_pkg)
        check('变异⑧定位到 package.json 里的依赖行', True, _locate(paths['pkg'], pattern) is not None)
        check('变异⑧真的改到了 package.json 的依赖行', True,
              _apply_re(paths['pkg'], pattern, ''))
        rc, report = check_repo(root, ledger)
        check('变异⑧npm key 定位不到 ⇒ 失明（rc=2）', 2, rc)
        check_contains('变异⑧报告点出了声明定位不到', report, '声明定位不到')

        # ⑩ 账本缺 declared 块 ⇒ rc=2
        _build_fixture(tmp)
        check('变异⑨定位到账本里的 declared 块', True, _locate(ledger, r'(?m)^[ \t]*declared:[ \t]*$') is not None)
        check('变异⑨真的删掉了账本里的 declared 块', True, _remove_declared_block(ledger))
        rc, report = check_repo(root, ledger)
        check('变异⑨账本缺 declared 块 ⇒ 失明（rc=2）', 2, rc)
        check_contains('变异⑨报告点出了缺 declared 定位块', report, '缺 declared 定位块')

        # ⑪ 账本 YAML 坏 ⇒ rc=2
        _build_fixture(tmp)
        pattern = r'(?m)^vulnerabilities:[ \t]*$'
        check('变异⑩定位到账本的 vulnerabilities 行', True, _locate(ledger, pattern) is not None)
        check('变异⑩真的改坏了账本 YAML', True,
              _apply_re(ledger, pattern, lambda m: m.group(0) + '\n  - id: [broken'))
        rc, report = check_repo(root, ledger)
        check('变异⑩账本 YAML 坏 ⇒ 失明（rc=2）', 2, rc)
        check_contains('变异⑩报告点出了 YAML 解析失败', report, 'YAML 解析失败')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)

    print('自测结果：通过 %d 项 / 失败 %d 项' % (passed, failed))
    return 0 if failed == 0 else 1


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------
def main(argv=None):
    parser = argparse.ArgumentParser(description='依赖漏洞豁免账漂移门禁')
    parser.add_argument('--root', default=ROOT,
                        help='仓根目录（默认：脚本所在目录的父目录；可指向假仓根做夹具验证）')
    parser.add_argument('--ledger', default=None,
                        help='豁免账路径（默认：<root>/docs/dependency-vuln-exemptions.yaml）')
    parser.add_argument('--self-test', action='store_true',
                        help='离线夹具自测（不碰真实仓、不碰网络）')
    args = parser.parse_args(argv)

    root = os.path.abspath(args.root)
    ledger = os.path.abspath(args.ledger) if args.ledger else os.path.join(root, LEDGER_REL)

    if args.self_test:
        return run_self_test()

    rc, report = check_repo(root, ledger)
    stream = sys.stdout if rc == 0 else sys.stderr
    for line in report:
        print(line, file=stream)
    return rc


if __name__ == '__main__':
    raise SystemExit(main())
