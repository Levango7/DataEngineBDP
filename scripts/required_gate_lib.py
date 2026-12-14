"""required 判据权威实现（口径修正版）—— 分支保护 required 上下文 → 该提交是否可合并。

分层声明（仓内 Quality Gate 判据族三件，各管一层、互不复制规则）：
  - 本模块（scripts/required_gate_lib.py）
      对象：main 分支保护的 required 上下文列表（9 个具名上下文）
            → 该 SHA 上这些上下文的**最新代次**是否全部 completed/success。
      职责：required 桶分类与收敛判定、退出码语义分离、分页取全。
      不负责：Quality Gate 章该不该盖、盖什么结论（不产生任何 check-run）。
  - scripts/quality-gate-aggregate.py
      对象：四个前置工作流在该 SHA 上的运行状态 → 该不该盖章 / 盖什么指纹 / 去重。
  - scripts/quality-gate-verdict.py
      对象：前置工作流结论集合 → 聚合结论 success / failure / neutral。
  本模块与后两者不是同一层，也不复制它们的规则。

背景（2026-12-13/14 本机取证）：三支本地等待/复读脚本因同一根因以 failed 结束，
而 required 判据其实早已满足。那三支脚本是本地工具、**未随仓提交**，本模块只收录
其中「判据口径」这一层，并按仓内形态独立实现；配套离线自测见
scripts/required_gate_selftest.py。

本模块口径：
  1. required 名单从 branches/main/protection 权威读取；取不到时回落已知 9 名并打印告警。
  2. 收敛判据 = required 每个上下文的**最新代次**（started_at 最大；并列时取 id 较大者）
     均 completed/success，且 required 桶内无红、无 pending、无 neutral、无 missing。
  3. 以下都不是判据，只作信息项：
     - 非 required 的在飞 workflow run 与非 required 的失败 check-run；
     - Quality Gate 章（checks.create 通道，name='Quality Gate'，**是** required 上下文）
       可以有多代，取最新代次判定，旧代次不阻塞；
     - 'Aggregate Quality Gate'（job check-run 通道，**非** required）里的 cancelled 是
       quality-gate.yml 并发组 cancel-in-progress 的同代次取代，不是内容红。
  4. conclusion 可能为 None（未完成）⇒ 过滤 None 后再排序/比较；字段读取全部容错。
  5. API 取数失败 = HARNESS_ERROR（rc=2），绝不计入 RED。
  6. 退出码：0=required 已收敛 / 2=HARNESS_ERROR（取数失败，不冒充 RED）/
     3=仪器超时（仍打印 required 终值，不是红判据）/ 4=required 判据红 /
     5=取数成功但未收敛（快照模式，不冒充超时）。
"""
import json
import os
import subprocess
import time
from datetime import datetime

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO_LOCAL = os.environ.get("REQUIRED_GATE_REPO_LOCAL", REPO_ROOT)

DEFAULT_REPO_SLUG = "Levango7/DataEngineBDP"


def resolve_slug(env_value=None, default=DEFAULT_REPO_SLUG):
    """把 'owner/repo' 形式的 slug 解析成 (owner, repo)；格式不对时回落默认值。

    防御：环境变量存在但不含恰好一个 '/'（CI 里 GITHUB_REPOSITORY 被改写等）时**不能抛异常**
    ——否则整个模块导入即崩，连离线自测都跑不起来。格式不对一律回落默认 slug。
    """
    if env_value is None:
        env_value = os.environ.get("GITHUB_REPOSITORY", "")
    raw = (env_value or "").strip()
    fallback = tuple(default.split("/", 1))
    if raw.count("/") != 1:
        return fallback
    owner, name = raw.split("/", 1)
    if not owner or not name:
        return fallback
    return owner, name


OWNER, REPO_NAME = resolve_slug()


FALLBACK_REQUIRED = [
    "Java Build & Test", "Frontend Build", "Go Build & Test", "Python Test",
    "Analyze (java)", "Analyze (go)", "Analyze (python)", "Analyze (javascript)",
    "Quality Gate",
]

# 内容红（cancelled 不在其中：cancel-in-progress 同代次取代不是内容红）
HARD = ("failure", "timed_out", "action_required", "stale")

EXIT_OK = 0
EXIT_HARNESS = 2
EXIT_TIMEOUT = 3
EXIT_RED = 4
EXIT_NOTGREEN = 5      # 取数成功但 required 口径未收敛（快照模式；不冒充超时/红）


def now():
    return datetime.now().strftime("%H:%M:%S")


def gh_json(args, retries=5, sleep=8):
    """跑 gh api 并解析 JSON；失败重试。返回 (obj, err)。"""
    err = None
    for attempt in range(retries):
        p = subprocess.run(["gh", "api"] + list(args), cwd=REPO_LOCAL, capture_output=True)
        if p.returncode == 0:
            try:
                return json.loads(p.stdout.decode("utf-8", "replace")), None
            except Exception as ex:
                err = f"attempt {attempt + 1}: JSON parse failed: {ex}"
        else:
            err = (f"attempt {attempt + 1}: rc={p.returncode} "
                   f"{p.stderr.decode('utf-8', 'replace').strip()[:160]}")
        time.sleep(sleep)
    return None, err


def current_tip(fetch=True):
    """运行时取 origin/main（不硬编码）。"""
    if fetch:
        subprocess.run(["git", "-C", REPO_LOCAL, "fetch", "origin"], capture_output=True)
    p = subprocess.run(["git", "-C", REPO_LOCAL, "rev-parse", "origin/main"], capture_output=True)
    return p.stdout.decode("utf-8", "replace").strip() or None


def required_contexts():
    """权威 required 名单。返回 (list, caveat)。"""
    obj, err = gh_json([f"repos/{OWNER}/{REPO_NAME}/branches/main/protection"])
    if obj is None:
        return list(FALLBACK_REQUIRED), f"protection API 读取失败，回落已知 9 名名单：{err}"
    ctx = ((obj.get("required_status_checks") or {}).get("contexts")) or []
    if not ctx:
        return list(FALLBACK_REQUIRED), "protection API 未返回 required contexts，回落已知 9 名名单"
    return list(ctx), None


def build_url(path, per_page=100, page=1):
    """拼分页 URL。path 可能已带查询串（如 actions/runs?head_sha=…）。

    历史缺陷：这里曾无条件追加 '?per_page=…'，对已带 '?' 的 path 会产生
    '…runs?head_sha=<sha>?per_page=100&page=1' —— 第二个 '?' 之后的内容被并进
    head_sha 的值，API 恒返回 0 条（实测 workflow-runs total_count=0，
    而同一 sha 的 check-runs 取到 79 条 ⇒ '在飞 run' 信息项失明）。
    """
    sep = "&" if "?" in path else "?"
    return f"{path}{sep}per_page={per_page}&page={page}"


def paginate(path, key, per_page=100, max_pages=30):
    """分页取全：必须拉到短页（len(batch) < per_page）才算取全；并校验 fetched>=total_count。

    返回 (items, meta, err)。
    """
    items = []
    total = None
    page = 1
    while page <= max_pages:
        obj, err = gh_json([f"repos/{OWNER}/{REPO_NAME}/{build_url(path, per_page, page)}"])
        if obj is None:
            return None, {"total_count": total, "fetched": len(items), "pages": page - 1}, err
        if total is None:
            total = obj.get("total_count")
        batch = obj.get(key) or []
        items.extend(batch)
        if len(batch) < per_page:          # 短页 ⇒ 取全
            break
        page += 1
    else:
        return None, {"total_count": total, "fetched": len(items), "pages": max_pages}, "分页超过上限"
    meta = {"total_count": total, "fetched": len(items), "pages": page}
    if total is not None and len(items) < total:
        # 取数不完整 ⇒ 报 HARNESS_ERROR（绝不拿残缺数据下结论）
        return None, meta, f"取数不完整：fetched={len(items)} < total_count={total}"
    return items, meta, None


def check_runs(sha):
    return paginate(f"commits/{sha}/check-runs", "check_runs")


def workflow_runs(sha):
    return paginate(f"actions/runs?head_sha={sha}", "workflow_runs")


def latest_by_name(checks):
    """同名 check-run 取最新代次：先按 started_at，**并列时取 id 较大者**。

    2026-12-14 实测依据：CI #3357 attempt 2 中，4 个 CI 侧 required 出现了
    **started_at / completed_at 完全相同的两个 check-run**（rerun 时 GitHub 为下游作业
    生成的同内容副本，新 id、旧 id 并存）。原先用严格 `>` 比较，并列时结果取决于
    API 返回顺序 ⇒ 判据不确定。改为 (started_at, id) 元组比较后结果确定。
    两副本结论一致（均 success），故本次改动不改变绿判据结论，只消除不确定性。
    """
    latest = {}
    for r in checks or []:
        nm = r.get("name")
        key = (r.get("started_at") or "", r.get("id") or 0)
        cur = latest.get(nm)
        if cur is None or key > ((cur.get("started_at") or ""), (cur.get("id") or 0)):
            latest[nm] = r
    return latest


def classify(checks, required):
    """required 桶分类。None 安全。"""
    latest = latest_by_name(checks)
    green, skipped, neutral, pending, red, missing = [], [], [], [], [], []
    for nm in required:
        r = latest.get(nm)
        if r is None:
            missing.append(f"{nm}[MISSING]")
            continue
        st, cc = r.get("status"), r.get("conclusion")
        tag = f"{nm}#{r.get('id')}[{st}/{cc}]"
        if st == "completed":
            if cc == "success":
                green.append(tag)
            elif cc == "skipped":
                skipped.append(tag)          # GitHub 语义：skipped 满足 required，但单列报告
            elif cc == "neutral":
                neutral.append(tag)           # 仓内口径：neutral＝继续等，不是红
            else:
                red.append(tag)
        else:
            pending.append(tag)
    return {
        "green": green, "skipped": skipped, "neutral": neutral,
        "pending": pending, "red": red, "missing": missing,
        "required_green": (not red and not pending and not neutral and not missing
                           and len(green) + len(skipped) == len(required)),
    }


def non_required_view(checks, required, runs):
    """非判据信息项：非 required 红 / QG 两通道代次 / 在飞 workflow run。"""
    req = set(required)
    nonreq_red = []
    for r in checks or []:
        if r.get("status") == "completed" and r.get("conclusion") in HARD \
                and r.get("name") not in req:
            nonreq_red.append(f"{r.get('name')}[{r.get('conclusion')}]#{r.get('id')}")
    chapters = [r for r in (checks or []) if r.get("name") == "Quality Gate"]
    agg = [r for r in (checks or []) if r.get("name") == "Aggregate Quality Gate"]
    agg_cancel = [r.get("id") for r in agg
                  if r.get("status") == "completed" and r.get("conclusion") == "cancelled"]
    latest_runs = {}
    for r in runs or []:
        nm = r.get("name")
        if nm not in latest_runs or (r.get("created_at") or "") > (latest_runs[nm].get("created_at") or ""):
            latest_runs[nm] = r
    active = sorted([f"{nm}:{r.get('status')}" for nm, r in latest_runs.items()
                      if r.get("status") != "completed"])
    run_hard = sorted([f"{nm}[{r.get('conclusion')}]" for nm, r in latest_runs.items()
                       if r.get("status") == "completed" and r.get("conclusion") in HARD])
    return {
        "nonreq_red": sorted(nonreq_red),
        "qg_chapters": chapters,
        "qg_aggregate": agg,
        "qg_aggregate_cancelled": agg_cancel,
        "active_runs": active,
        "workflow_hard": run_hard,
        "latest_runs": latest_runs,
    }


def old_criterion(checks, required, runs):
    """原脚本收敛判据的忠实复刻（仅用于变异对照，不用于任何判定）。"""
    latest = latest_by_name(checks)
    green = [nm for nm in required
             if (latest.get(nm) or {}).get("status") == "completed"
             and (latest.get(nm) or {}).get("conclusion") == "success"]
    notgreen = [nm for nm in required if nm not in green]
    hard = [r for r in (checks or []) if r.get("status") == "completed"
            and r.get("conclusion") in HARD]          # 老口径：横跨全部 check-runs
    active = [r for r in (runs or []) if r.get("status") != "completed"]
    qg = [r for r in (checks or []) if r.get("name") == "Quality Gate"]
    return (len(green) == 9 and not notgreen and not hard and not active
            and len(qg) == 1 and qg[0].get("conclusion") == "success")


def verdict_line(sha, required, buckets, info):
    ts = now()
    line = (f"[{ts}] required 口径（main 尖单源，sha={sha[:8]}）: "
            f"GREEN={len(buckets['green'])}/{len(required)}"
            f" SKIPPED={len(buckets['skipped'])} NEUTRAL={len(buckets['neutral'])}"
            f" PENDING={len(buckets['pending'])} RED={len(buckets['red'])}"
            f" MISSING={len(buckets['missing'])}"
            f" | required_green={buckets['required_green']}")
    line += f" | 非判据项: 非required红={len(info['nonreq_red'])}"
    line += f" QG章代次={len(info['qg_chapters'])}"
    line += f" Aggregate代次={len(info['qg_aggregate'])}(cancelled={len(info['qg_aggregate_cancelled'])})"
    line += f" 在飞run={len(info['active_runs'])}"
    return line


def print_full(sha, required, buckets, info, caveat=None):
    ts = now()
    print(f"[{ts}] 复读的 main 尖 sha = {sha}", flush=True)
    if caveat:
        print(f"[{ts}] 告警：{caveat}", flush=True)
    print(f"[{ts}] required 名单（{len(required)}）: {required}", flush=True)
    for k in ("green", "skipped", "neutral", "pending", "red", "missing"):
        for item in buckets[k]:
            print(f"    {k:8s} {item}", flush=True)
    print(f"[{ts}] required_green = {buckets['required_green']}（单源口径，不写 GREEN=18）", flush=True)
    print("[ts] --- 非判据信息项 ---".replace("[ts]", f"[{ts}]"), flush=True)
    for item in info["nonreq_red"]:
        print(f"    非required红  {item}", flush=True)
    for item in info["active_runs"]:
        print(f"    在飞run        {item}", flush=True)
    for item in info["workflow_hard"]:
        print(f"    工作流红      {item}", flush=True)
    print(f"    Quality Gate 章（checks.create 通道，required 上下文）代次数 = {len(info['qg_chapters'])}", flush=True)
    for r in sorted(info["qg_chapters"], key=lambda x: x.get("started_at") or ""):
        out = r.get("output") or {}
        print(f"      id={r.get('id')} started={r.get('started_at')} "
              f"{r.get('status')}/{r.get('conclusion')} title={out.get('title')}", flush=True)
    print(f"    Aggregate Quality Gate（job 通道，非 required）代次数 = {len(info['qg_aggregate'])}"
          f"，其中 cancelled（cancel-in-progress 同代次取代）= {len(info['qg_aggregate_cancelled'])}", flush=True)
    for r in sorted(info["qg_aggregate"], key=lambda x: x.get("started_at") or ""):
        print(f"      id={r.get('id')} started={r.get('started_at')} "
              f"{r.get('status')}/{r.get('conclusion')}", flush=True)
