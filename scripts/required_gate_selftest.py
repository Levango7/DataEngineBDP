"""required 判据（分支保护 required 上下文 → 提交是否可合并）的合成载荷离线自测。

配套：scripts/required_gate_lib.py（判据实现）。本自测**不碰网络、不取真实数据**，
只用合成载荷把判据口径钉死 ⇒ 可在 CI 里离线跑，成本可忽略。

覆盖：
  1) 新判据在「QG 章多代 + Aggregate 含未完成代次 + 非 required 失败 + 非 required 在飞」
     的真实组合下仍判 required 绿（这是旧口径误判为不收敛并空等超时的场景）；
  2) 旧口径（old_criterion）在同一载荷上会误拒 —— 证明本次修复确实改变了判定结果；
  3) conclusion=None（未完成）不再触发排序崩溃；
  4) required 桶内红 / pending / neutral / missing 都会被正确识别为「未收敛」；
  5) 分页 URL 拼接（已带查询串时用 '&'，不产生第二个 '?'）；
  6) 退出码语义分离（工具报错 / 超时 / 判据红 / 未收敛互不冒充）；
  7) started_at 并列时的代次取舍确定（取 id 较大者），且与输入顺序无关；
  8) 仓库 slug 解析的防御（环境变量不含 '/' 时回落默认，不抛异常）。

用法：python3 scripts/required_gate_selftest.py --self-test
"""
import os
import sys

# 自举：保证无论从哪个 cwd 调用，都能 import 到同目录的 required_gate_lib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import required_gate_lib as R

REQ = list(R.FALLBACK_REQUIRED)

if "--self-test" not in sys.argv:
    print("用法：python3 scripts/required_gate_selftest.py --self-test")
    sys.exit(2)


def mk(name, status, conclusion, started, cid):
    return {"name": name, "status": status, "conclusion": conclusion,
            "started_at": started, "id": cid, "output": {}}


def base_payload():
    checks = []
    cid = 100
    for i, nm in enumerate(REQ):
        checks.append(mk(nm, "completed", "success", f"2026-12-12T10:0{i}:00Z", cid))
        cid += 1
    return checks


def case_good():
    checks = base_payload()
    # ① QG 章第二代（更晚，仍 success）
    checks.append(mk("Quality Gate", "completed", "success", "2026-12-12T11:00:00Z", 900))
    # ② Aggregate 代次：一代 cancelled（cancel-in-progress 同代次取代）、一代未完成 conclusion=None
    checks.append(mk("Aggregate Quality Gate", "completed", "cancelled", "2026-12-12T10:30:00Z", 800))
    checks.append(mk("Aggregate Quality Gate", "in_progress", None, "2026-12-12T10:45:00Z", 801))
    # ③ 非 required 失败（Kind Smoke Test 这类）
    checks.append(mk("Kind Smoke Test", "completed", "failure", "2026-12-12T10:20:00Z", 700))
    # ④ 非 required 在飞
    checks.append(mk("Docker Build Verify", "queued", None, "2026-12-12T10:25:00Z", 701))
    runs = [
        {"name": "Build", "status": "in_progress", "conclusion": None, "created_at": "2026-12-12T10:00:00Z", "id": 1},
        {"name": "Quality Gate", "status": "in_progress", "conclusion": None, "created_at": "2026-12-12T10:00:00Z", "id": 2},
        {"name": "CI", "status": "completed", "conclusion": "success", "created_at": "2026-12-12T09:00:00Z", "id": 3},
    ]
    return checks, runs


def case_pending():
    checks, runs = case_good()
    for r in checks:
        if r["name"] == "Frontend Build":
            r["status"], r["conclusion"] = "queued", None
    return checks, runs


def case_red():
    checks, runs = case_good()
    for r in checks:
        if r["name"] == "Python Test":
            r["status"], r["conclusion"] = "completed", "failure"
    return checks, runs


def case_neutral():
    checks, runs = case_good()
    for r in checks:
        if r["name"] == "Quality Gate" and r.get("id") == 900:
            r["status"], r["conclusion"] = "completed", "neutral"
    return checks, runs


def case_missing():
    checks, runs = case_good()
    checks = [r for r in checks if r["name"] != "Analyze (go)"]
    return checks, runs


CASES = [
    ("GOOD 真实组合（QG章多代+Aggregate含None代次+非required红+非required在飞）", case_good, True, False),
    ("PENDING required Frontend Build 未完成", case_pending, False, False),
    ("RED required Python Test 失败", case_red, False, False),
    ("NEUTRAL required Quality Gate 章 neutral", case_neutral, False, False),
    ("MISSING required Analyze (go) 缺失", case_missing, False, False),
]

passed = 0
failed = 0
print("=" * 100)
print("合成载荷自测 / 变异验证（新判据 vs 原判据）")
print("=" * 100)
for name, fn, exp_new, exp_old in CASES:
    checks, runs = fn()
    try:
        b = R.classify(checks, REQ)
        info = R.non_required_view(checks, REQ, runs)
        new_ok = b["required_green"]
        old_ok = R.old_criterion(checks, REQ, runs)
        # None 安全：conclusion 集合排序不得抛异常
        concl = sorted({x for x in [r.get("conclusion") for r in info["qg_aggregate"]] if x is not None})
        ok = (new_ok == exp_new) and (old_ok == exp_old)
        print(f"[{'PASS' if ok else 'FAIL'}] {name}")
        print(f"        新判据 required_green={new_ok}（期望 {exp_new}） | "
              f"原判据收敛={old_ok}（期望 {exp_old}）")
        print(f"        桶: green={len(b['green'])} skipped={len(b['skipped'])} neutral={len(b['neutral'])} "
              f"pending={len(b['pending'])} red={len(b['red'])} missing={len(b['missing'])}")
        print(f"        非判据: 非required红={info['nonreq_red']} Aggregate代次={len(info['qg_aggregate'])} "
              f"(cancelled={len(info['qg_aggregate_cancelled'])}) 在飞run={info['active_runs']} "
              f"QG章代次={len(info['qg_chapters'])} | Aggregate conclusions={concl}")
        if ok:
            passed += 1
        else:
            failed += 1
    except Exception as ex:
        print(f"[FAIL] {name} => 抛异常 {type(ex).__name__}: {ex}")
        failed += 1

# 关键变异断言：GOOD 载荷下新判据判绿、旧判据误拒 ⇒ 修复确实改变了判定结果
checks, runs = case_good()
new_ok = R.classify(checks, REQ)["required_green"]
old_ok = R.old_criterion(checks, REQ, runs)
print("-" * 100)
if new_ok is True and old_ok is False:
    print("[PASS] 关键变异：GOOD 载荷下 新判据=收敛 / 原判据=不收敛 ⇒ 原脚本确实会空等到超时")
    passed += 1
else:
    print(f"[FAIL] 关键变异：新={new_ok} 旧={old_ok}")
    failed += 1

# 原崩溃点复现：旧口径对 conclusion 集合直接 sorted(...) 且未滤 None ⇒ TypeError
try:
    sorted({r.get("conclusion") for r in checks if r.get("name") == "Aggregate Quality Gate"})
    print("[INFO] 原崩溃点在本载荷未复现（Aggregate 代次均已完成）")
except TypeError as ex:
    print(f"[INFO] 原崩溃点复现：sorted(conclusions) 在含 None 时抛 TypeError: {ex}")
    print("[PASS] 修正版已过滤 None（见上文 Aggregate conclusions=[] 正常输出）")
    passed += 1

print("-" * 100)
# 回归：分页 URL 拼接（2026-12-13 实测发现的第二个缺陷：双 '?' 使 workflow-runs 恒取 0 条）
from urllib.parse import urlparse, parse_qs
url_ok = R.build_url("actions/runs?head_sha=abc123", 100, 1)
url_bad = "actions/runs?head_sha=abc123?per_page=100&page=1"
if url_ok.count("?") == 1 and url_ok.endswith("&per_page=100&page=1"):
    print(f"[PASS] 分页 URL 拼接（已带查询串时用 '&'）：{url_ok}")
    passed += 1
else:
    print(f"[FAIL] 分页 URL 拼接：{url_ok}")
    failed += 1
q_bad = parse_qs(urlparse(url_bad).query)
_bad_sha = (q_bad.get("head_sha") or [""])[0]
if url_bad.count("?") == 2 and _bad_sha != "abc123" and "?per_page" in _bad_sha:
    print(f"[INFO] 原缺陷形态复现：{url_bad}")
    print(f"       ⇒ 第二个 '?' 之后的内容被并进 head_sha 的值（解析得 head_sha={_bad_sha!r}），"
          f"API 按不存在的 sha 过滤 ⇒ 恒返回 0 条")
    print("[PASS] 修正后 head_sha 值保持干净（"
          f"{(parse_qs(urlparse(url_ok).query).get('head_sha') or [''])[0]!r}）")
    passed += 1
else:
    print(f"[FAIL] 原缺陷形态未复现：{url_bad} -> {q_bad}")
    failed += 1

# 回归：非 required 红不进入判据红桶（rc=4 的口径依据）
b_good = R.classify(case_good()[0], REQ)
if b_good["red"] == [] and b_good["required_green"] is True:
    print("[PASS] 判据红桶只含 required 上下文：GOOD 载荷里含非 required 失败 check-run，"
          "判据红桶仍为空")
    passed += 1
else:
    print(f"[FAIL] 判据红桶口径：red={b_good['red']} required_green={b_good['required_green']}")
    failed += 1

# 回归：退出码语义分离（工具报错 / 超时 / 判据红 / 未收敛互不冒充）
_codes = {"OK": R.EXIT_OK, "HARNESS": R.EXIT_HARNESS, "TIMEOUT": R.EXIT_TIMEOUT,
          "RED": R.EXIT_RED, "NOTGREEN": R.EXIT_NOTGREEN}
if len(set(_codes.values())) == len(_codes) and R.EXIT_NOTGREEN not in (R.EXIT_TIMEOUT, R.EXIT_RED):
    print(f"[PASS] 退出码语义分离：{_codes}")
    passed += 1
else:
    print(f"[FAIL] 退出码语义重叠：{_codes}")
    failed += 1

print("-" * 100)
# 回归：started_at 并列时的代次取舍必须确定
# （2026-12-14 实测：CI #3357 attempt 2 中 4 个 CI 侧 required 出现
#  started_at/completed_at 完全相同的两个 check-run —— rerun 时 GitHub 为下游作业
#  生成的同内容副本，新 id 与旧 id 并存；原先严格 `>` 比较使结果依赖 API 返回顺序）
_tie_a = mk("Java Build & Test", "completed", "success", "2026-12-14T04:00:00Z", 111)
_tie_b = mk("Java Build & Test", "completed", "success", "2026-12-14T04:00:00Z", 222)
_latest_tie = R.latest_by_name([_tie_a, _tie_b])
_got_tie = (_latest_tie.get("Java Build & Test") or {}).get("id")
if _got_tie == 222:
    print("[PASS] started_at 并列时代次取舍确定（取 id 较大者 = 222），不依赖 API 返回顺序")
    passed += 1
else:
    print(f"[FAIL] started_at 并列时代次取舍不确定：got id={_got_tie}（期望 222）")
    failed += 1
# 反向：交换输入顺序，结果不变（确定性证明）
_latest_tie_rev = R.latest_by_name([_tie_b, _tie_a])
_got_rev = (_latest_tie_rev.get("Java Build & Test") or {}).get("id")
if _got_rev == 222:
    print("[PASS] 输入顺序互换后取到的仍是 id=222 ⇒ 并列取舍与 API 返回顺序无关")
    passed += 1
else:
    print(f"[FAIL] 输入顺序影响结果：got id={_got_rev}（期望 222）")
    failed += 1
# 并列副本不得把绿判据翻红（两副本均 success）
_b_tie = R.classify([_tie_a, _tie_b], ["Java Build & Test"])
if _b_tie["required_green"] is True and _b_tie["red"] == []:
    print("[PASS] 并列同内容副本（均 success）不把 required 判据翻红")
    passed += 1
else:
    print(f"[FAIL] 并列副本影响绿判据：{_b_tie}")
    failed += 1


# 回归：仓库 slug 解析防御（环境变量格式不对时回落默认，不抛异常）
_slug_ok = R.resolve_slug("Levango7/DataEngineBDP")
_slug_bad = R.resolve_slug("no-slash-here")
_slug_empty = R.resolve_slug("/")
_slug_many = R.resolve_slug("a/b/c")
if (_slug_ok == ("Levango7", "DataEngineBDP")
        and _slug_bad == ("Levango7", "DataEngineBDP")
        and _slug_empty == ("Levango7", "DataEngineBDP")
        and _slug_many == ("Levango7", "DataEngineBDP")):
    print("[PASS] 仓库 slug 解析防御：格式不对时回落默认 slug，不抛异常")
    passed += 1
else:
    print(f"[FAIL] 仓库 slug 解析防御：ok={_slug_ok} bad={_slug_bad} "
          f"empty={_slug_empty} many={_slug_many}")
    failed += 1

print("-" * 100)
print(f"SELFTEST TOTAL={passed + failed} PASS={passed} FAIL={failed} VERDICT="
      f"{'PASS' if failed == 0 else 'FAIL'}")
sys.exit(0 if failed == 0 else 1)
