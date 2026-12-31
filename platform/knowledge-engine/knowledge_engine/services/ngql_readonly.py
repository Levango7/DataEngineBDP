"""原生 nGQL 只读护栏：租户可提交的语句只能是「单条、只读、作用于当前空间」.

背景（2027-01-01 分诊发现，未登记过的授权缺口）：
``POST /spaces/{name}/query`` 的租户隔离只校验了路径参数 ``name`` 的归属，而正文原样拼在
``USE `{space}`;`` 之后交给 session.execute。nGQL 的分号可串联多条语句，``DROP SPACE x`` /
``CREATE SPACE`` 是不依赖 USE 的全局语句，正文里再写 ``USE other; ...`` 也能切空间
⇒ 任意**已认证**租户都能经自己有权的空间越权读、写、删其它租户的空间。

修复依据（Nebula 官方文档 use-space）：
「You cannot use two graph spaces in one statement. ... graph spaces in NebulaGraph are
fully isolated from each other. ... The only way to traverse in a new graph space is to
switch by the USE statement.」
⇒ 只要强制**单条语句**且正文不含 USE，一条只读语句就只能作用于服务端钉死的那个空间。

判据（allow-list，全部满足才放行；任一不满足抛 ValueError，路由层映射 400）：
  ① 单语句：正文任何位置的分号都拒（字符串 / 注释内也算——保守，查询正文里分号没有正当用途）。
     这道防线与 ③ 互补、缺一不可：ADD LISTENER、STOP JOB 这类管理语句头不含 ③ 的任何关键字，
     作为独立语句被 ② 拒，在串联语句里则只有 ① 能挡。
  ② 剥掉注释与字面量之后，首个词在只读语句白名单内（官方查询语句 7 类 + DESCRIBE）；
     FIND 必须是 ``FIND {SHORTEST|ALL|NOLOOP} PATH``，GET 必须是 ``GET SUBGRAPH``，
     SHOW / DESCRIBE 只放行 schema 级子命令（空间名、主机、用户、任务等实例级元数据不放）。
  ③ 剥掉注释与字面量之后，全文不出现写入 / DDL 关键字词元，以及一部分管理关键字
     （USE、INSERT、UPDATE、SET、DELETE、CREATE、DROP、ALTER、ADMIN、SUBMIT ...）——
     MATCH 的 SET / DELETE 写子句、管道与 UNION 右侧的写入因此被挡；字符串与反引号标识符里的
     同名词在剥除阶段已抹掉，不受影响。

剥除规则不去猜 Nebula 的词法（两轮独立安全审查的结论）：
- 双引号字符串内按对消费反斜杠转义（与 Nebula 一致，本仓 ``_nebula_value`` 也依赖它）；
- 单引号字符串与反引号标识符内出现反斜杠、任何字面量内出现裸换行，一律直接拒。只调整闭合位置
  做不到与 Nebula 行为无关：护栏若「提前闭合」会回到初始态，可紧接着再打开一个未闭合的字面量，
  把 Nebula 眼里的代码吞掉——「直接拒」让「认转义」与「不认转义」两种前提下的反例都不成立。
  代价只是这几类字面量里不能含字面反斜杠或换行（罕见用法）。
- 正文含 ``/*!``（类 MySQL 可执行注释）同样直接拒。
以上依据是静态推断，未在真实 Nebula 上做词法实测；纵深防御仍建议原生查询走只读账号（见下）。

边界（不夸大）：这是文本级 allow-list，挡的是「经本端点做写入 / 切空间 / 看实例级元数据」；
它不是 Nebula 侧的权限控制——纵深防御仍建议原生查询走只读账号。属性名 / 标签名与关键字
同名时须写成反引号标识符。
"""

from __future__ import annotations

import re

# 正文长度上限：逐字符扫描同步跑在事件循环里，不能让超大正文阻塞其它请求（路由层同样限制）。
_MAX_LEN = 16 * 1024
# 只读语句头（Nebula 官方「general query statements」7 类：FETCH PROP ON / LOOKUP ON / GO /
# MATCH / FIND PATH / GET SUBGRAPH / SHOW；DESCRIBE 为同族的 schema 只读查询）。
_READ_HEADS = frozenset({"GO", "FETCH", "LOOKUP", "MATCH", "FIND", "GET", "SHOW", "DESCRIBE", "DESC"})
_FIND_KINDS = frozenset({"SHORTEST", "ALL", "NOLOOP"})
# SHOW / DESCRIBE 只放 schema 级目标；SPACES / HOSTS / USERS / ROLES / JOBS / SNAPSHOTS /
# SESSIONS / SERVICES 等属实例级元数据（空间名、账号、主机），会跨租户可见，不放。
# DESCRIBE SPACE 带空间名参数、可指向别的空间，同样不放。
_SHOW_TARGETS = frozenset(
    {"TAGS", "EDGES", "TAG", "EDGE", "STATS", "INDEXES", "INDEX", "PARTS", "PART", "CHARSET", "COLLATION"}
)
_DESCRIBE_TARGETS = frozenset({"TAG", "EDGE", "INDEX"})
# 写入 / DDL / 管理关键字：出现在剥除后的任意位置即拒绝。GRAPH 防 ``WITH GRAPH "<space>"`` 形态的空间指定。
_FORBIDDEN_WORDS = frozenset(
    {
        "USE",
        "INSERT",
        "UPDATE",
        "UPSERT",
        "DELETE",
        "CREATE",
        "DROP",
        "ALTER",
        "SET",
        "REMOVE",
        "MERGE",
        "ADMIN",
        "SUBMIT",
        "REBUILD",
        "KILL",
        "BALANCE",
        "DOWNLOAD",
        "INGEST",
        "SIGNIN",
        "SIGNOUT",
        "GRAPH",
        "GRANT",
        "REVOKE",
        "CHANGE",
    }
)
_WORD = re.compile(r"[A-Za-z_][A-Za-z0-9_]*")
_ERROR = "原生 nGQL 仅允许单条只读查询语句（禁止分号、USE、写入 / DDL / 管理关键字与实例级元数据）"


def _strip_comments_and_literals(text: str) -> str:
    """把注释、字符串字面量、反引号标识符替换成空格，只留下语句骨架.

    nGQL 的行注释有 ``//`` 与 ``#`` 两种，块注释 ``/* */``（这里不嵌套，只吞到第一个闭合符——
    若 Nebula 支持嵌套，它吞得更多，护栏只会看到更多代码）。双引号字符串内按对消费反斜杠
    转义；单引号 / 反引号区域内出现反斜杠、任何字面量内出现裸换行，直接 ValueError
    （见模块说明）。未闭合的字面量 / 块注释直接吞到结尾。

    Raises:
        ValueError: 字面量内含裸换行，或单引号 / 反引号区域内含反斜杠。
    """
    out: list[str] = []
    i, n = 0, len(text)
    while i < n:
        two = text[i : i + 2]
        ch = text[i]
        if two == "//" or ch == "#":
            end = text.find("\n", i)
            if end == -1:
                break
            out.append(" ")
            i = end
        elif two == "/*":
            end = text.find("*/", i + 2)
            if end == -1:
                break
            out.append(" ")
            i = end + 2
        elif ch in "\"'`":
            j = i + 1
            while j < n and text[j] != ch:
                if text[j] == "\n" or (ch != '"' and text[j] == "\\"):
                    raise ValueError(_ERROR)
                j += 2 if text[j] == "\\" else 1
            out.append(" ")
            i = j + 1
        else:
            out.append(ch)
            i += 1
    return "".join(out)


def assert_readonly_nql(nql: str) -> str:
    """校验租户提交的原生 nGQL：单条、只读、不切空间；通过则原样返回.

    Raises:
        ValueError: 不满足任一判据（消息统一，不回显正文）。
    """
    if not isinstance(nql, str) or not nql.strip():
        raise ValueError(_ERROR)
    if len(nql) > _MAX_LEN:
        raise ValueError(_ERROR)
    # ① 单语句：分号在任何位置都拒绝（含字面量内，见模块说明）。
    if ";" in nql:
        raise ValueError(_ERROR)
    # 可执行注释方言防御：不赌 Nebula 是否把 /*! */ 当普通注释。
    if "/*!" in nql:
        raise ValueError(_ERROR)
    skeleton = _strip_comments_and_literals(nql)
    words = [w.upper() for w in _WORD.findall(skeleton)]
    if not words:
        raise ValueError(_ERROR)
    # ② 只读语句头 + 子命令约束。
    head = words[0]
    if head not in _READ_HEADS:
        raise ValueError(_ERROR)
    second = words[1] if len(words) > 1 else ""
    third = words[2] if len(words) > 2 else ""
    if head == "FIND" and not (second in _FIND_KINDS and third == "PATH"):
        raise ValueError(_ERROR)
    if head == "GET" and second != "SUBGRAPH":
        raise ValueError(_ERROR)
    if head == "SHOW" and second not in _SHOW_TARGETS:
        raise ValueError(_ERROR)
    if head in ("DESCRIBE", "DESC") and second not in _DESCRIBE_TARGETS:
        raise ValueError(_ERROR)
    # ③ 全文禁写入 / DDL / 管理关键字。
    if _FORBIDDEN_WORDS.intersection(words):
        raise ValueError(_ERROR)
    return nql
