#!/usr/bin/env python3
"""Chart 敏感信息注入卫生校验（台账 #12）。

背景：台账 #12 记录过"敏感信息只能进 ConfigMap、任何具备 get configmap 权限者可读"。
2026-10-10 全量复核（本脚本的真判定跑在 88 个 Chart 上）结论是**现状已达标**：
  · 19 个 Chart 用 `secretKeyRef` / `secretRef` / 独立 Secret 模板注入敏感值；
  · ConfigMap 的 data 段零敏感键（9 处疑似命中经逐条核对全是误报：chart 名、注释、
    velero 的 `credential.name` 是**外部 Secret 名称引用**且位于非 ConfigMap 文档）；
  · values.yaml 零弱默认口令。
本脚本把该结论固化为**门禁**（与 #36 资产键名、#52 三副本快照同款做法），防再回归。

判据（文本级扫描，Helm 模板不是合法 YAML；按 `---` 文档边界 + 缩进判定）：
  A. ConfigMap 文档的 data/stringData 段内，敏感键（PASSWORD/PASSWD/SECRET/TOKEN/
     ACCESS_KEY/CREDENTIAL/PRIVATE_KEY，忽略大小写）不得带非空值；
  B. 工作负载文档（Deployment/StatefulSet/DaemonSet/Job/CronJob）的 env 条目，
     name 命中敏感模式时不得使用字面量 `value:`（必须 valueFrom.secretKeyRef，
     或整体走 envFrom.secretRef）；
  C. values.yaml 中凭据键不得带非空默认值。2027-01-01 收紧并修盲区：原先只挡弱口令词表，
     且用 `(Key|Name)$` 后缀豁免"引用型键"（值是 Secret 内键名 / 对象名的键）——该后缀规则把
     对象存储语义下**就是凭据本身**的 accessKey / secretKey 一并放过，milvus chart 的
     `secretKey: "minioadmin"` 因此一直处在门禁眼皮下而门禁报"values 无弱口令"。现在：
     · 引用型键走显式键名集合（_REF_KEYS）+ 带理由的显式例外（_REF_KEY_EXCEPTIONS）；
     · 其余命中敏感模式的键视为凭据键：非空即红（弱口令词表内另注"弱口令"）；
       `REPLACE_WITH_*` 是显式占位符，放行。

退出码：0 = 干净；1 = 有命中。`--self-test` 先跑合成正反例再跑真判定（同其余门禁）。
"""

from __future__ import annotations

import glob
import os
import re
import sys
import tempfile

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHART_ROOT = os.path.join(REPO, 'design', 'deploy', 'charts')

SENS = re.compile(r'(PASSWORD|PASSWD|SECRET|TOKEN|ACCESS_KEY|CREDENTIAL|PRIVATE_KEY)', re.I)
WORKLOAD_KINDS = ('Deployment', 'StatefulSet', 'DaemonSet', 'Job', 'CronJob', 'ReplicaSet')
WEAK = {
    'admin', 'password', 'passwd', 'changeme', 'change-me', 'change_me', '123456',
    'root', 'postgres', 'minioadmin', 'demo', 'test', 'secret', 'default',
}
KEY_LINE = re.compile(r'^(\s*)([A-Za-z0-9_.\-]+)\s*:\s*(.*)$')
ENV_NAME_LINE = re.compile(r'^\s*-\s*name:\s*([A-Za-z0-9_.\-]+)\s*$')
VALUES_SENS_LINE = re.compile(
    r'^(\s*)([A-Za-z0-9_]*?(?:password|passwd|secret|token|accesskey|credential|privatekey)[A-Za-z0-9_]*)\s*:\s*(.+?)\s*$',
    re.I,
)
# 引用型键（显式键名，小写比较）：值是 Secret 内的键名 / Secret 对象名，不是口令本身。
# 不能退回后缀规则——accessKey / secretKey 在对象存储语义下就是凭据本身。
_REF_KEYS = frozenset({
    'existingsecret', 'existingsecretname', 'secretname', 'credentialname',
    'jwtsecretkey', 'passwordkey', 'passwordkeyref', 'accesskeykey', 'secretkeykey',
    'accesskeyidkey', 'secretaccesskeykey', 'rootpasswordkey', 'credentialkeykey',
    'apikeysecretkey', 'passwordsecretkey', 'tokenkey', 'tokenkeyref', 'secretkeyref',
})
# 键名像凭据、实为引用的例外：(chart, key) -> 理由。按 chart 整体生效，新增须经 reviewer 判定语义。
_REF_KEY_EXCEPTIONS = {
    ('keda', 'secretKey'): 'ScaledObject triggerAuthentication 的 secretKeyRef.key（Secret 内键名），非口令',
}
# 命中敏感模式、但与口令无关的键
_NON_CREDENTIAL_KEYS = frozenset({'imagepullsecrets', 'bearer_token_file'})


def split_docs(text: str) -> list:
    """按 `---` 切分成文档（保留行号偏移以便报错定位）。"""
    docs, cur, start = [], [], 1
    for i, line in enumerate(text.split('\n'), 1):
        if re.match(r'^---\s*$', line):
            docs.append((start, cur))
            cur, start = [], i + 1
        else:
            cur.append(line)
    docs.append((start, cur))
    return docs


def doc_kind(lines: list) -> str:
    for l in lines:
        m = re.match(r'^kind:\s*(\S+)\s*$', l)
        if m:
            return m.group(1)
    return ''


def check_configmap(rel: str, start: int, lines: list) -> list:
    """规则 A：ConfigMap 的 data/stringData 段内敏感键不得带非空值。"""
    out = []
    in_data, data_indent = False, 0
    for i, l in enumerate(lines, start):
        if l.lstrip().startswith('#'):
            continue
        m = re.match(r'^(data|stringData):\s*$', l)
        if m:
            in_data, data_indent = True, 0
            continue
        if in_data:
            km = KEY_LINE.match(l)
            if not km:
                in_data = False
                continue
            indent, key, value = len(km.group(1)), km.group(2), km.group(3).strip()
            if indent == 0:
                in_data = False
                continue
            if SENS.search(key) and value and not value.startswith('#'):
                out.append('%s:%d  ConfigMap.%s 带值 "%s"' % (rel, i, key, value[:40]))
    return out


def check_workload(rel: str, start: int, lines: list) -> list:
    """规则 B：敏感 env 不得用字面量 value。"""
    out = []
    for i, l in enumerate(lines, start):
        m = ENV_NAME_LINE.match(l)
        if not m or not SENS.search(m.group(1)):
            continue
        base_indent = len(l) - len(l.lstrip())
        has_valuefrom = False
        for j in range(i - start + 1, min(i - start + 8, len(lines))):
            nxt = lines[j]
            nl = nxt.lstrip()
            indent = len(nxt) - len(nl)
            if nl.strip() == '':
                continue
            if indent < base_indent:
                break
            if re.match(r'^\s*value:\s*\S', nxt):
                out.append('%s:%d  env %s 使用字面量 value' % (rel, i, m.group(1)))
                break
            if re.match(r'^\s*valueFrom:', nxt):
                has_valuefrom = True
                break
        if has_valuefrom:
            continue
    return out


def check_values(rel: str, lines: list) -> list:
    """规则 C：values.yaml 凭据键不得带非空默认值（引用型键显式放行）。"""
    out = []
    chart = re.split(r'[\\/]', rel)[0]
    for i, l in enumerate(lines, 1):
        if l.lstrip().startswith('#'):
            continue
        m = VALUES_SENS_LINE.match(l)
        if not m:
            continue
        key = m.group(2)
        key_l = key.lower()
        if key_l in _NON_CREDENTIAL_KEYS or key_l in _REF_KEYS or (chart, key) in _REF_KEY_EXCEPTIONS:
            continue
        val = m.group(3).strip().strip('"').strip("'")
        if not val or val.startswith('REPLACE_WITH_'):
            continue
        weak = val.lower() in WEAK
        out.append('%s:%d  %s 的非空默认值 "%s"%s' % (rel, i, key, val[:40], '（弱口令）' if weak else ''))
    return out


def scan(root: str) -> list:
    findings = []
    for cdir in sorted(os.listdir(root)):
        base = os.path.join(root, cdir)
        if not os.path.isdir(base) or cdir.startswith('_'):
            continue
        values = os.path.join(base, 'values.yaml')
        if os.path.isfile(values):
            t = open(values, encoding='utf-8', errors='replace').read()
            findings += check_values(os.path.relpath(values, root), t.split('\n'))
        for f in glob.glob(os.path.join(base, 'templates', '**', '*'), recursive=True):
            if not os.path.isfile(f) or not f.endswith(('.yaml', '.yml', '.tpl')):
                continue
            rel = os.path.relpath(f, root)
            text = open(f, encoding='utf-8', errors='replace').read()
            for start, lines in split_docs(text):
                kind = doc_kind(lines)
                if kind == 'ConfigMap':
                    findings += check_configmap(rel, start, lines)
                elif kind in WORKLOAD_KINDS:
                    findings += check_workload(rel, start, lines)
    return findings


def self_test() -> int:
    """合成正反例：三类规则各造正例 + 干净反例，断言命中集合。"""
    with tempfile.TemporaryDirectory() as td:
        chart = os.path.join(td, 'probe', 'templates')
        os.makedirs(chart)
        open(os.path.join(td, 'probe', 'values.yaml'), 'w', encoding='utf-8').write(
            'db:\n'
            '  password: changeme\n'
            '  host: pg\n'
            '  secretName: my-secret\n'
            '  passwordKey: password\n'
            's3:\n'
            '  credentials:\n'
            '    existingSecret: default\n'
            '    accessKey: minioadmin\n'
            '    secretKey: minioadmin\n'
            '    accessKeyKey: access-key\n'
            '    secretKeyKey: secret-key\n'
            'plain:\n'
            '  dbPassword: "Strong-Literal-9f3a"\n'
            'placeholder:\n'
            '  adminPassword: REPLACE_WITH_KEYCLOAK_ADMIN_PASSWORD\n'
            '  token: REPLACE_WITH_DS_TOKEN\n'
            'misc:\n'
            '  imagePullSecrets: []\n'
            '  bearer_token_file: /var/run/secrets/sa/token\n'
            'emptyCreds:\n'
            '  accessKey: ""\n'
            '  secretKey: ""\n')
        os.makedirs(os.path.join(td, 'keda', 'templates'))
        open(os.path.join(td, 'keda', 'values.yaml'), 'w', encoding='utf-8').write(
            'triggerAuthentication:\n  secretKey: token\n')
        open(os.path.join(chart, 'configmap.yaml'), 'w', encoding='utf-8').write(
            'apiVersion: v1\nkind: ConfigMap\nmetadata:\n  name: {{ include "x" . }}\n'
            'data:\n  DB_HOST: pg\n  DB_PASSWORD: hunter2\n')
        open(os.path.join(chart, 'deployment.yaml'), 'w', encoding='utf-8').write(
            'apiVersion: apps/v1\nkind: Deployment\nspec:\n  template:\n    spec:\n'
            '      containers:\n        - name: c\n          env:\n'
            '            - name: JWT_SECRET\n              value: literal-bad\n'
            '            - name: DB_PASSWORD\n              valueFrom:\n'
            '                secretKeyRef:\n                  name: s\n                  key: k\n'
            '            - name: LOG_LEVEL\n              value: info\n')
        found = scan(td)
        text = '\n'.join(found)
        checks = [
            ('values 弱口令字面量命中', 'password 的非空默认值 "changeme"（弱口令）' in text),
            ('accessKey / secretKey 不再被后缀规则放过',
             'accessKey 的非空默认值 "minioadmin"（弱口令）' in text
             and 'secretKey 的非空默认值 "minioadmin"（弱口令）' in text),
            ('凭据键的非弱口令字面量也命中', 'dbPassword 的非空默认值 "Strong-Literal-9f3a"' in text),
            ('values 命中数恰为 4（无多余误报）', sum(1 for f in found if 'values.yaml' in f) == 4),
            ('总命中数恰为 6（values 4 + ConfigMap 1 + env 1）', len(found) == 6),
            ('ConfigMap 敏感键带值', 'ConfigMap.DB_PASSWORD' in text),
            ('env 字面量 value', 'env JWT_SECRET 使用字面量 value' in text),
            ('secretKeyRef 正例不误报', text.count('DB_PASSWORD') == 1),
            ('非敏感键不误报', 'DB_HOST' not in text and 'LOG_LEVEL' not in text),
            ('引用型键不误报', all(k not in text for k in (
                'secretName', 'passwordKey', 'existingSecret', 'accessKeyKey', 'secretKeyKey'))),
            ('显式占位符放行', 'REPLACE_WITH' not in text),
            ('非口令键不误报', 'imagePullSecrets' not in text and 'bearer_token_file' not in text),
            ('凭据键留空放行', 'emptyCreds' not in text),
            ('keda 的引用型 secretKey 显式例外生效', 'keda' not in text),
        ]
        bad = [n for n, ok in checks if not ok]
        if bad:
            print('FAIL self-test: ' + '; '.join(bad))
            for f in found:
                print('  hit:', f)
            return 1
        print('✓ self-test 通过（三类规则正例均命中，反例无误报）')
    return 0


def main() -> int:
    if '--self-test' in sys.argv and self_test() != 0:
        return 1
    if not os.path.isdir(CHART_ROOT):
        print('!! 未找到 %s' % CHART_ROOT)
        return 1
    findings = scan(CHART_ROOT)
    if findings:
        print('FAIL: Chart 敏感信息注入卫生校验命中 %d 处：' % len(findings))
        for f in findings:
            print('  ' + f)
        print('判据见本脚本 docstring（台账 #12）')
        return 1
    n_charts = sum(1 for d in os.listdir(CHART_ROOT)
                   if os.path.isdir(os.path.join(CHART_ROOT, d)) and not d.startswith('_'))
    print('OK: %d 个 Chart 通过敏感信息注入卫生校验（ConfigMap 无敏感键 / 敏感 env 走 Secret / values 无弱口令）'
          % n_charts)
    return 0


if __name__ == '__main__':
    sys.exit(main())
