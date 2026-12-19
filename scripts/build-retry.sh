#!/usr/bin/env bash
# base 镜像源的构建层兜底（台账 #93 的①）。
#
# 为什么要有这个脚本：`scripts/pick-base-registry.sh` 只能在构建**开始前**判断某个源
# 此刻像不像活的（/v2/ 与 tag 级 HEAD 两道探测）。但 2026-10-23 的真实抖动形态是
# **按请求随机失败**——同一轮 CI 里 40 个镜像从同一个加速器拉成功，而
# `golang:1.26-alpine`（job 120428648218）与 `eclipse-temurin:17-jre`（job 436182667）
# 各失败一次，签名都是 `net/http: TLS handshake timeout`。探测层再密也拦不住这种。
#
# 所以兜底放在构建层：同一镜像用上游源重试**一次**，并把「探测通过但拉取失败」
# 单独打印出来，让"挂在哪一层"在日志里可读（#93 的③）。
#
# 用法（把 `docker build` / `docker buildx build` 整条命令交给它）：
#   bash scripts/build-retry.sh docker build --build-arg "BASE_REGISTRY=$BASE_REGISTRY" -t x -f Df .
#
# 退出码（沿用 #86 的分类口径：一码一义，不再把两类失败混成一个 1）：
#   0  构建成功（首次成功，换源重试后成功，或上游限流 / 上游 404 冷却重试后成功）
#   1  构建失败，但失败与镜像源传输无关（代码/依赖/上下文等真失败；含「Central 对已声明坐标回 404」
#      且冷却重试耗尽后的失败——见 UPSTREAM_NOTFOUND_PATTERN，它不冒充限流；
#      也含换源兜底后仍是「镜像坐标查无此物」的失败——见 CONTENT_NOTFOUND_PATTERN）
#   2  构建失败，且两次尝试都命中传输类签名 ⇒ 基础设施类（base 镜像源不可达）
#   3  构建失败，且失败命中**上游依赖仓库限流**签名 ⇒ 非代码问题，但换源救不了
#      （缺省不重试；设了 UPSTREAM_RATE_LIMIT_RETRIES 时先冷却重试，耗尽后仍是 3）
#   64 用法错误
#
# 环境变量：
#   BASE_REGISTRY_FALLBACK   重试时改用的源，默认 docker.io
#   BASE_REGISTRY_ACCEL      「加速器」宿主名，只有当前源等于它才换源重试，默认 docker.m.daocloud.io
#   BASE_RETRY_LOG           把每次尝试的日志落盘到此前缀（默认不落盘），便于 CI 取证据
#   BASE_HANG_TIMEOUT        单次构建的挂起超时秒数，默认 600（台账 #97）
#   UPSTREAM_RATE_LIMIT_RETRIES       命中上游限流（Maven Central 429）或「Central 对已声明坐标回 404」后的
#                                    冷却重试次数，默认 0（=不重试，保持原行为）
#   UPSTREAM_RATE_LIMIT_WAIT          每次冷却重试前等待的秒数，默认 120
#   UPSTREAM_RATE_LIMIT_BREAKER_FILE  熔断标记文件，默认只在 CI 作业内启用（见下方 2026-12-13 增补）
#
# 2026-10-31 增补（台账 #97）：daocloud 还有第三种抖动形态——**无输出挂起**：拉取既不报错
# 也不退出，传输类签名永远等不到，单组件吃满整个 job 预算（PR #745 三次 45m18s 撞墙的根因：
# 21:36 构建正常推进后在 spark-cluster 拉取上静默挂起 28 分钟）。所以给每次 attempt 套
# per-attempt 超时，超时（exit 124/137）写入 BUILD_HANG_TIMEOUT 标记行并归入传输类，
# 让既有换源兜底得以触发。
#
# 2026-12-13 增补（台账 #86 的第三条腿）：上游限流的**冷却重试**（缺省关，CI 显式打开）。
# 镜像内的 mvn 不吃宿主机 .mvn/maven.config 的重试参数（约 30 秒就放弃），所以「限流持续
# 一两分钟」这种抖动会直接以 exit 3 红掉整条作业，只能靠人点重跑。实例：main `7dd914c1`
# 的 Kind Smoke（job 150686248875）与 PR #984 门禁的 Local E2E（job 149280250529）。
# 打开后：命中限流签名 ⇒ 等 UPSTREAM_RATE_LIMIT_WAIT 秒、**原参**重试（不改 BASE_REGISTRY，
# 换源对它无效）；重试后的结果按**最后一次尝试的日志**走原有分类（转成功 ⇒ 0；转传输类 ⇒
# 照常换源；转代码类 ⇒ 1）。
# 熔断：冷却重试耗尽后仍是限流 ⇒ 落 UPSTREAM_RATE_LIMIT_BREAKER_FILE，同一作业内后续调用
# 不再重试。没有它，持续限流时「Docker Build Verify」的 21 个 Java 镜像会各付一遍
# （2 次 ×（120s 冷却 + 重建）），90 分钟的作业预算被拖成 cancelled，比直接红更糟。
set -uo pipefail

# 传输类失败签名。只认这些才换源重试——否则会把"代码写错"也拿去重试一遍，白烧 2 倍时间。
# BUILD_HANG_TIMEOUT 是 note_hang 写入日志的标记行（挂起超时按传输类处理，见上）。
# 2026-10-30（台账 #97①）：Go 模块代理被掐时打的是 HTTP/2 流错误
# （`stream error: stream ID 235; INTERNAL_ERROR; received from peer`），
# 与 `TLS handshake timeout` 同族，原先不在表里 ⇒ 被误判成代码/依赖类。
# 2026-11-06（台账 #114）：加速器在 manifest HEAD 上回 5xx 时，BuildKit 打的是
# `failed to resolve source metadata for <base>: unexpected status from HEAD request to
#  https://<accel>/v2/.../manifests/<tag>: 500 Internal Server Error`。实证：main `5ab02ca3`
# 的 Build run 42157747248 里 Go(job 127715521150) 与 Java(job 127715521171) 同时吃这一条，
# 当时的表里没有 ⇒ 打印「未命中传输类签名 ⇒ 代码/依赖类失败，不重试」并以 exit 1 红掉整条 Build。
# 只认 5xx：**404 不能进表**（那是钉错 tag／发布线被挤出，属内容类，见台账 #112）。
# 401 原判「鉴权配错、换源无用」，2026-12-16 Kind Smoke Test（job 153308276226）推翻：
# daocloud 的 token 端点抖动时会对**公共镜像**的 manifest HEAD 回 401，换 docker.io 可救 ⇒ 纳入；
# 403 仍不进（权限类，换源无用）。
# 2026-12-11：镜像源侧的 **429 也进表**（`unexpected status from ...: 429`）。与 5xx 同族
# （源侧问题），且换源确实能绕开——不同源的配额彼此独立。注意它与 Maven Central 的 429
# 不是一回事：后者打的是 `status code: 429`，换 base 镜像源无效，单独归入下面的
# UPSTREAM_RATE_LIMIT_PATTERN（exit 3，不重试）。
#
# 2026-12-18：加速器对 **digest 引用** 的 manifest 回了一个错的内容类型
# （`application/octet-stream`），BuildKit 的 `load metadata` 步就打：
#   `unexpected media type application/octet-stream for sha256:<hex>: not found`
# 实证（同一句逐字一致，两处不同作业）：
#   · CI「Docker Build Verify」job 154446948252（run 50093842894 attempt 1）
#     日志 L615 / L627；
#   · Local E2E「Kind Smoke Test」job 154447463323（run 50093842913 attempt 1）
#     日志 L3267 / L3279。
# 该形态是**加速器侧的内容类型错发**（源侧问题）：同一 head 的 attempt 2 里
# 同一条 digest 引用 12 次 `resolve … done`、0 次 media-type（见 run 50093842894 attempt 2），
# 故按传输类处理 ⇒ 走既有换源兜底（台账 #93①），不再被判成「代码/依赖类失败」。
# 只认实测措辞：`application/octet-stream` + `sha256:<hex>` + `not found`；
# 其它 media-type 未取证，不纳入。
#
# 2026-12-18（第二轮健壮性）：再补几个**无状态码**的网络类签名（`unexpected EOF` /
# `connection refused` / `no route to host` / DNS 临时失败）与 docker.io 的 OAuth token 端点
# 429/5xx（`failed to fetch oauth token …: 429`，Docker Build Verify 实证）；POST 也纳入 status 形态。
# 注意：不能把 `failed to resolve source metadata` 单独当传输类——它同样出现在 404 报文中（内容类），
# 会让「加速器 HEAD 404 ⇒ 1」的既有判据回归成 2（本批自测已抓到）。
TRANSPORT_PATTERN='TLS handshake timeout|no such host|context deadline exceeded|i/o timeout|connection reset by peer|TLS handshake failure|BUILD_HANG_TIMEOUT|stream error|received from peer|INTERNAL_ERROR|unexpected EOF|connection refused|no route to host|temporary failure in name resolution|failed to fetch oauth token.*(429|5[0-9][0-9])|unexpected status from (HEAD|GET|POST) request to [^ ]*: (5[0-9][0-9]|429|401)|unexpected media type application/octet-stream for sha256:[0-9a-f]+: not found'

# 上游依赖仓库限流签名（Maven Central / npm / PyPI 等**构建期下载依赖**的仓库）。
#
# 为什么不并进 TRANSPORT_PATTERN：本脚本的兜底动作只改 `BASE_REGISTRY`（**base 镜像源**），
# 压根不碰 Maven 的 repository 配置。所以 Maven Central 回 429 时，换 base 镜像源重试
# **必然再打一次 Maven Central、必然再 429**，白烧一轮构建时间——正是上面注释警告的
# "把代码写错也拿去重试一遍"的同类代价。所以这类**不换源**：缺省只归因、不重试；
# 2026-12-13 起另开了一条与换源无关的「冷却后原参重试」（UPSTREAM_RATE_LIMIT_RETRIES，见文件头）。
#
# 实证：main `b97072e2` 的 PR #984 门禁，Local E2E 的 Kind Smoke Test
# （run 48577258964 / job 149280250529）打出：
#   [FATAL] Non-resolvable parent POM ... spring-boot-starter-parent:pom:4.1.1:
#   Could not transfer artifact ... from/to central (https://repo.maven.apache.org/maven2):
#   status code: 429, reason phrase: Too Many Requests (429)
# 当时未命中任何签名 ⇒ 打印「未命中传输类签名 ⇒ 代码/依赖类失败」并以 exit 1 红掉整条
# Build，把一次纯外部限流说成了代码写坏。这与台账 #97①／#114 是同一类误判的第三次。
#
# 只认 Maven 的 `status code: 429` 措辞：镜像源限流打的是
# `unexpected status from HEAD request to <accel>/v2/...: 429 Too Many Requests`，
# 那种换源**是有效的**，属传输类，不能落到这里。
UPSTREAM_RATE_LIMIT_PATTERN='status code: 429'

# 上游对「已声明坐标」回 404 的签名（2026-12-14 起；与上面的 429 分开处理）。
#
# 实证（两次，同一 job 名、同一句、都在 1.3 秒内失败）：
#   Local E2E 的 Kind Smoke Test，镜像内 `mvn -B -q install -N`：
#     job 151049540349（2026-12-13T11:41Z）与 job 151405955901（2026-12-14T05:04Z）
#   报文：`Could not find artifact org.springframework.boot:spring-boot-starter-parent:pom:4.1.1
#   in central (https://repo.maven.apache.org/maven2)`——而该 POM 现查 200。
#   本机状态码探针（404/410/403/429/503，Maven 3.9.9）证实：只有 404 会得到这句措辞
#   （410/403/429/503 都是 `Could not transfer artifact … status code: N`）。
#
# 与 429 的差别：404 **也可能是坐标真写错**（版本号打错、发布线被挤出）。所以：
#   · 打开 UPSTREAM_RATE_LIMIT_RETRIES 时，同样做「冷却后原参重试」（救上游瞬时异常）；
#   · 但重试耗尽后按**依赖类**红（exit 1），不冒充「限流」（exit 3）——排查看得到两种可能。
# 只认 `... in central (https://repo.maven.apache.org/maven2)` 的 Maven Central 措辞；
# 镜像源的 `unexpected status ...: 404` 是内容类，仍在 TRANSPORT_PATTERN 之外、不走这里。
UPSTREAM_NOTFOUND_PATTERN='Could not (find|transfer) artifact .+ (in|from/to) central \(https://repo\.maven\.apache\.org/maven2\)'

# 「镜像坐标查无此物」的签名（2026-12-18 增补）。
#
# 为什么需要它：media-type 形态被纳入 TRANSPORT_PATTERN 后，换源兜底会真的跑起来；
# 但如果那条 digest **本来就查无此物**（坐标写错／镜像被删），换源也只会再撞一次墙，
# 此时若仍按 exit 2（基础设施类）上报，就把「内容写错了」说成了「源坏了」——
# 排查方向会被带偏（去查加速器，而不是查 Dockerfile 里的钉法）。
# 所以换源重试后单独判一次：命中本表 ⇒ 内容类（exit 1），不命中 ⇒ 仍按 exit 2。
#
# 前置条件（重要）：本判据只在**未命中 TRANSPORT_PATTERN**时生效。
# 否则兜底源也回 media-type 时会被误判成内容类——那正是媒体类型错发，属基础设施类。
#
# 只认「查无此物」措辞，不认 `not found` 泛形：`COPY failed: file not found in build context`
# 这类代码类措辞不在表内，不会被误吞。
CONTENT_NOTFOUND_PATTERN='manifest unknown|no such manifest|manifest for [^ ]+:? not found|failed to resolve source metadata for [^ ]+: not found|repository name not known to registry'

FALLBACK="${BASE_REGISTRY_FALLBACK:-docker.io}"
ACCEL="${BASE_REGISTRY_ACCEL:-docker.m.daocloud.io}"
HANG_TIMEOUT="${BASE_HANG_TIMEOUT:-600}"
RATE_LIMIT_RETRIES="${UPSTREAM_RATE_LIMIT_RETRIES:-0}"
RATE_LIMIT_WAIT="${UPSTREAM_RATE_LIMIT_WAIT:-120}"
# 熔断标记只在 CI 作业内（$RUNNER_TEMP 存在）缺省启用：本地开发机的 /tmp 会跨次残留，
# 一个陈旧标记会让之后所有打开重试的本地调用静默不重试。
RATE_LIMIT_BREAKER="${UPSTREAM_RATE_LIMIT_BREAKER_FILE-${RUNNER_TEMP:+$RUNNER_TEMP/build-retry.rate-limit-breaker}}"

# per-attempt 挂起超时命令：GNU coreutils 有 timeout，macOS 的等价物叫 gtimeout，
# 两者都没有时退化为「不带超时执行」——绝不能因为缺少 timeout 就让整条重试脚本
# 直接 127 失败（那会被判成代码类失败，反而把兜底路径堵死）。
if command -v timeout >/dev/null 2>&1; then
  TIMEOUT_CMD=(timeout "${HANG_TIMEOUT}")
elif command -v gtimeout >/dev/null 2>&1; then
  TIMEOUT_CMD=(gtimeout "${HANG_TIMEOUT}")
else
  TIMEOUT_CMD=()
fi

log() { echo "[build-retry] $*" >&2; }

# 从参数里取 BASE_REGISTRY 的取值：兼容
#   --build-arg BASE_REGISTRY=x / --build-arg=BASE_REGISTRY=x / BASE_REGISTRY=x
registry_in_args() {
  local a found=""
  for a in "$@"; do
    case "$a" in
      BASE_REGISTRY=*) found="${a#BASE_REGISTRY=}" ;;
      --build-arg=BASE_REGISTRY=*) found="${a#--build-arg=BASE_REGISTRY=}" ;;
    esac
  done
  printf '%s' "$found"
}

# 把参数里的 BASE_REGISTRY 换成给定值，其余原样保留
rewrite_registry_arg() {
  local new="$1"; shift
  local a
  for a in "$@"; do
    case "$a" in
      BASE_REGISTRY=*) printf '%s\n' "BASE_REGISTRY=$new" ;;
      --build-arg=BASE_REGISTRY=*) printf '%s\n' "--build-arg=BASE_REGISTRY=$new" ;;
      *) printf '%s\n' "$a" ;;
    esac
  done
}

# 挂起超时标记（台账 #97）：timeout 杀掉的 attempt（exit 124/137）写标记行进日志，
# 使其命中 TRANSPORT_PATTERN ⇒ 归入传输类、触发换源兜底，而不是被误判为代码失败。
note_hang() {
  local log_path="$1" rc="$2"
  if [ "$rc" -eq 124 ] || [ "$rc" -eq 137 ]; then
    echo "BUILD_HANG_TIMEOUT: 构建超过 ${HANG_TIMEOUT}s 被强制终止（无输出挂起形态）⇒ 按传输类处理" >> "$log_path"
  fi
}

# 跑一次构建。输出原样打到 stdout；同时把本次输出路径记到 RUN_LOG_PATH、退码记到 RUN_RC。
# 整条命令套 per-attempt 挂起超时（台账 #97）：daocloud 的无输出挂起形态靠它收敛到兜底重试。
run_once() {
  local tag="$1"; shift
  RUN_LOG_PATH=""
  if [ -n "${BASE_RETRY_LOG:-}" ]; then
    RUN_LOG_PATH="${BASE_RETRY_LOG}.${tag}.log"
    "${TIMEOUT_CMD[@]+${TIMEOUT_CMD[@]}}" "$@" >"$RUN_LOG_PATH" 2>&1
    RUN_RC=$?
    note_hang "$RUN_LOG_PATH" "$RUN_RC"
    cat "$RUN_LOG_PATH"
  else
    RUN_LOG_PATH="$(mktemp -t build-retry.XXXXXX)"
    "${TIMEOUT_CMD[@]+${TIMEOUT_CMD[@]}}" "$@" >"$RUN_LOG_PATH" 2>&1
    RUN_RC=$?
    note_hang "$RUN_LOG_PATH" "$RUN_RC"
    cat "$RUN_LOG_PATH"
  fi
}

main() {
  if [ "${1:-}" = "--self-test" ]; then
    self_test
    exit $?
  fi
  if [ "$#" -eq 0 ]; then
    echo "用法：$0 <构建命令及其参数…>" >&2
    exit 64
  fi
  # 非法的重试参数必须当场报错：否则 [ "$rl_n" -lt "$abc" ] 只会静默判假，重试被悄悄关掉
  case "$RATE_LIMIT_RETRIES" in
    ''|*[!0-9]*)
      echo "::error::UPSTREAM_RATE_LIMIT_RETRIES 必须是非负整数，实为「$RATE_LIMIT_RETRIES」（exit 64）" >&2
      exit 64 ;;
  esac
  case "$RATE_LIMIT_WAIT" in
    ''|*[!0-9]*)
      echo "::error::UPSTREAM_RATE_LIMIT_WAIT 必须是非负整数（秒），实为「$RATE_LIMIT_WAIT」（exit 64）" >&2
      exit 64 ;;
  esac

  local current first_log rc rl_n=0 rl_nf_n=0
  current="$(registry_in_args "$@")"
  log "本次构建的 base 镜像源：${current:-<未传 BASE_REGISTRY>}；传输类失败时的兜底源：${FALLBACK}"

  run_once first "$@"
  rc=$RUN_RC
  first_log="$RUN_LOG_PATH"

  # 上游依赖仓库限流的冷却重试（2026-12-13，见文件头）。只有「非传输类 + 命中限流签名」才进
  # 这条路径：传输类（含镜像源自己的 429）照旧走下面的换源重试，优先级不变。
  while [ "$rc" -ne 0 ] && [ "$rl_n" -lt "$RATE_LIMIT_RETRIES" ] && [ ! -e "$RATE_LIMIT_BREAKER" ] \
        && ! grep -qE "$TRANSPORT_PATTERN" "$first_log" 2>/dev/null \
        && grep -qE "$UPSTREAM_RATE_LIMIT_PATTERN" "$first_log" 2>/dev/null; do
    rl_n=$((rl_n + 1))
    rm -f "$first_log"
    log "构建失败命中上游依赖仓库限流签名（429）⇒ 非代码问题；冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl_n}/${RATE_LIMIT_RETRIES} 次，不改 base 镜像源）"
    if [ "$RATE_LIMIT_WAIT" -gt 0 ]; then
      sleep "$RATE_LIMIT_WAIT"
    fi
    run_once "rl${rl_n}" "$@"
    rc=$RUN_RC
    first_log="$RUN_LOG_PATH"
  done

  # 熔断：重试额度用尽后仍是限流 ⇒ 这不是抖动而是持续状态。落标记，同作业内后续调用直接 exit 3。
  if [ "$rl_n" -gt 0 ] && [ "$rl_n" -ge "$RATE_LIMIT_RETRIES" ] && [ "$rc" -ne 0 ] \
     && [ ! -e "$RATE_LIMIT_BREAKER" ] \
     && ! grep -qE "$TRANSPORT_PATTERN" "$first_log" 2>/dev/null \
     && grep -qE "$UPSTREAM_RATE_LIMIT_PATTERN" "$first_log" 2>/dev/null; then
    touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true
    log "冷却重试 ${rl_n} 次后仍是上游限流 ⇒ 已落熔断标记，同一作业内后续构建不再冷却重试"
  fi

  # 上游「查无此物」（Central 对已声明坐标回 404）的冷却重试（2026-12-14，第二次实证后加入）。
  # 与 429 互斥（同一次构建只会命中其一）；同样原参重试、同样受熔断约束。
  while [ "$rc" -ne 0 ] && [ "$rl_nf_n" -lt "$RATE_LIMIT_RETRIES" ] && [ ! -e "$RATE_LIMIT_BREAKER" ] \
        && ! grep -qE "$TRANSPORT_PATTERN" "$first_log" 2>/dev/null \
        && grep -qE "$UPSTREAM_NOTFOUND_PATTERN" "$first_log" 2>/dev/null; do
    rl_nf_n=$((rl_nf_n + 1))
    rm -f "$first_log"
    log "构建失败命中「Central 对已声明坐标回 404」签名（Maven：Could not find artifact … in central）⇒ 可能是上游瞬时异常，也可能是坐标写错；冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl_nf_n}/${RATE_LIMIT_RETRIES} 次，不改 base 镜像源）"
    if [ "$RATE_LIMIT_WAIT" -gt 0 ]; then
      sleep "$RATE_LIMIT_WAIT"
    fi
    run_once "nf${rl_nf_n}" "$@"
    rc=$RUN_RC
    first_log="$RUN_LOG_PATH"
  done

  # 同样熔断：404 重试耗尽后仍是「查无此物」⇒ 不再让同作业内后续构建逐个付冷却等待
  if [ "$rl_nf_n" -gt 0 ] && [ "$rl_nf_n" -ge "$RATE_LIMIT_RETRIES" ] && [ "$rc" -ne 0 ] \
     && [ ! -e "$RATE_LIMIT_BREAKER" ] \
     && ! grep -qE "$TRANSPORT_PATTERN" "$first_log" 2>/dev/null \
     && grep -qE "$UPSTREAM_NOTFOUND_PATTERN" "$first_log" 2>/dev/null; then
    touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true
    log "冷却重试 ${rl_nf_n} 次后仍是「Central 回 404」⇒ 已落熔断标记，同一作业内后续构建不再冷却重试"
  fi

  if [ "$rc" -eq 0 ]; then
    rm -f "$first_log"
    if [ "$rl_n" -gt 0 ]; then
      log "构建成功（上游限流冷却重试 ${rl_n} 次后）——这是一次真实的上游限流抖动，值得记一笔"
    elif [ "$rl_nf_n" -gt 0 ]; then
      log "构建成功（上游「查无此物」冷却重试 ${rl_nf_n} 次后）——Central 的这次 404 是瞬时异常，值得记一笔"
    else
      log "构建成功（首次尝试，重试 0 次）"
    fi
    return 0
  fi

  if ! grep -qE "$TRANSPORT_PATTERN" "$first_log" 2>/dev/null; then
    # 未命中传输类，但要先摘出「上游依赖仓库限流」：它不是代码问题，也不该被说成
    # 代码问题（否则排查会去翻 pom/Dockerfile）。换源对它无效，所以不走下面的换源重试。
    if grep -qE "$UPSTREAM_RATE_LIMIT_PATTERN" "$first_log" 2>/dev/null; then
      rm -f "$first_log"
      if [ -e "$RATE_LIMIT_BREAKER" ]; then
        log "构建失败命中上游依赖仓库限流签名（429）⇒ 非代码问题；同作业内冷却重试已耗尽过（熔断），不再重试（exit 3）；建议重跑"
      else
        log "构建失败命中上游依赖仓库限流签名（429）⇒ 非代码问题，换源无效故不换源（冷却重试已用 ${rl_n}/${RATE_LIMIT_RETRIES} 次；exit 3）；建议重跑"
      fi
      return 3
    fi
    # 「Central 对已声明坐标回 404」：可能是上游瞬时异常，也可能是坐标真写错。重试耗尽后按依赖类红
    # （exit 1），不冒充限流；报文把两种可能都写出来，排查不必二选一猜。
    if grep -qE "$UPSTREAM_NOTFOUND_PATTERN" "$first_log" 2>/dev/null; then
      rm -f "$first_log"
      log "构建失败命中「Central 对已声明坐标回 404」签名（Maven：Could not find artifact … in central）⇒ 可能是上游瞬时异常，也可能是坐标真写错；冷却重试已用 ${rl_nf_n}/${RATE_LIMIT_RETRIES} 次仍失败 ⇒ 按依赖类红（exit 1）：坐标本应存在则处置是重跑，否则修正坐标"
      return 1
    fi
    rm -f "$first_log"
    log "构建失败但未命中传输类签名 ⇒ 代码/依赖类失败，不重试（exit 1）"
    return 1
  fi

  # 只有当前源就是那个加速器时才换源：换源的目标是"绕过加速器"，不是"随便换个陌生的源"
  if [ "$current" != "$ACCEL" ]; then
    rm -f "$first_log"
    log "传输类失败，但当前源 ${current:-<未传>} 不是加速器 ${ACCEL} ⇒ 不换源（基础设施类，exit 2）"
    return 2
  fi

  log "探测层通过但拉取失败（传输类）⇒ 换 ${FALLBACK} 重试一次（台账 #93①）"
  local -a retry_args
  mapfile -t retry_args < <(rewrite_registry_arg "$FALLBACK" "$@")
  run_once retry "${retry_args[@]}"
  rc=$RUN_RC
  rm -f "$first_log"

  if [ "$rc" -eq 0 ]; then
    rm -f "$RUN_LOG_PATH"
    log "换源重试成功（源 ${current} → ${FALLBACK}，重试 1 次）——这是一次真实的源抖动，值得记一笔"
    return 0
  fi

  # 2026-12-16（Kind Smoke job 153527754178 实证）：换源重试后仍可能命中 **Maven Central** 的
  # 429/404（镜像内的 mvn 与 base 镜像源无关）。此前该路径只看 transport 就 exit 2，把
  # 「上游限流」报成了基础设施失败。这里补一次同口径的冷却重试（沿用换源后的参数）。
  local retry_log="$RUN_LOG_PATH" rl2=0 rl2f=0 kind=""
  kind_of() {
    if grep -qE "$UPSTREAM_RATE_LIMIT_PATTERN" "$1" 2>/dev/null; then
      echo rate
    elif grep -qE "failed to fetch oauth token.*(429|5[0-9][0-9])" "$1" 2>/dev/null; then
      echo rate
    elif grep -qE "$UPSTREAM_NOTFOUND_PATTERN" "$1" 2>/dev/null; then
      echo notfound
    else
      echo ""
    fi
  }
  kind="$(kind_of "$retry_log")"
  while [ "$rc" -ne 0 ] && [ -n "$kind" ] && [ "$RATE_LIMIT_RETRIES" -gt 0 ] && [ ! -e "$RATE_LIMIT_BREAKER" ]; do
    if [ "$kind" = "rate" ]; then
      [ "$rl2" -lt "$RATE_LIMIT_RETRIES" ] || break
      rl2=$((rl2 + 1))
      tag="rl2_${rl2}"
      log "换源重试后又命中上游限流签名（429）⇒ 非代码问题；冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl2}/${RATE_LIMIT_RETRIES} 次）"
    else
      [ "$rl2f" -lt "$RATE_LIMIT_RETRIES" ] || break
      rl2f=$((rl2f + 1))
      tag="nf2_${rl2f}"
      log "换源重试后又命中「Central 对已声明坐标回 404」签名 ⇒ 冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl2f}/${RATE_LIMIT_RETRIES} 次）"
    fi
    rm -f "$retry_log"
    if [ "$RATE_LIMIT_WAIT" -gt 0 ]; then sleep "$RATE_LIMIT_WAIT"; fi
    run_once "$tag" "${retry_args[@]}"
    rc=$RUN_RC
    retry_log="$RUN_LOG_PATH"
    kind="$(kind_of "$retry_log")"
  done

  if [ "$rc" -eq 0 ]; then
    rm -f "$retry_log"
    log "换源重试 + 上游冷却后成功（源 ${current} → ${FALLBACK}；429 ${rl2} 次 / 404 ${rl2f} 次）"
    return 0
  fi
  if [ "$kind" = "rate" ]; then
    if [ "$rl2" -gt 0 ]; then touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true; fi
    rm -f "$retry_log"
    log "换源重试后仍命中上游限流签名（429）⇒ 非代码问题，换源无效（冷却重试已用 ${rl2}/${RATE_LIMIT_RETRIES} 次；exit 3）；建议重跑"
    return 3
  fi
  if [ "$kind" = "notfound" ]; then
    if [ "$rl2f" -gt 0 ]; then touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true; fi
    rm -f "$retry_log"
    log "换源重试后仍命中「Central 回 404」⇒ 可能是瞬时异常也可能是坐标写错（冷却重试已用 ${rl2f}/${RATE_LIMIT_RETRIES} 次；exit 1）"
    return 1
  fi
  # 换源重试后仍失败 ⇒ 先分「镜像坐标查无此物」（内容类）与「源侧基础设施类」。
  # 前置：必须**未命中 TRANSPORT_PATTERN**——否则兜底源也回 media-type 时会被误判成内容类。
  if ! grep -qE "$TRANSPORT_PATTERN" "$retry_log" 2>/dev/null \
     && grep -qE "$CONTENT_NOTFOUND_PATTERN" "$retry_log" 2>/dev/null; then
    rm -f "$retry_log"
    log "换源重试后仍是「镜像坐标查无此物」（manifest unknown / not found）⇒ 内容类：坐标或钉法写错，换源也救不了（exit 1）"
    return 1
  fi
  rm -f "$retry_log"
  log "换源重试仍失败（源 ${current} → ${FALLBACK}，重试 1 次，exit 2）"
  return 2
}

self_test() {
  local tmp rc=0
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/build-retry-selftest.XXXXXX")"
  trap 'rm -rf "$tmp"' RETURN

  # 桩：记录收到的参数（用于断言换源确实生效），按 STUB_MODE 决定行为
  cat >"$tmp/stub.sh" <<'STUB'
#!/usr/bin/env bash
printf '%s\n' "$@" > "$STUB_ARGS_FILE"
n=0
if [ -n "${STUB_COUNT_FILE:-}" ]; then
  n=$(cat "$STUB_COUNT_FILE" 2>/dev/null || echo 0); echo $((n+1)) > "$STUB_COUNT_FILE"
fi
# Maven Central 429 的原文（取自 job 149280250529）与传输类原文，供「先限流、后转性」的序列模式复用
M429='[FATAL] Non-resolvable parent POM for com.levango7.dataenginebdp:dataenginebdp-parent:2.1.0-RC: Could not transfer artifact org.springframework.boot:spring-boot-starter-parent:pom:4.1.1 from/to central (https://repo.maven.apache.org/maven2): status code: 429, reason phrase: Too Many Requests (429)'
# 2026-12-14：Central 对已声明坐标回 404 的原文（Kind Smoke Test 两次同句，job 151049540349 / 151405955901）
M404='[FATAL] Non-resolvable parent POM for com.levango7.dataenginebdp:dataenginebdp-parent:2.1.0-RC: The following artifacts could not be resolved: org.springframework.boot:spring-boot-starter-parent:pom:4.1.1 (absent): Could not find artifact org.springframework.boot:spring-boot-starter-parent:pom:4.1.1 in central (https://repo.maven.apache.org/maven2)'
TLS='ERROR: failed to do request: Head "https://x/v2/...": net/http: TLS handshake timeout'
# 2026-12-18：加速器把 manifest 当成 application/octet-stream 发回（实测原句）
MEDIATYPE='ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: unexpected media type application/octet-stream for sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found'
# 兜底源回「镜像坐标查无此物」时的原句（docker 客户端措辞）
MANIFEST_UNKNOWN='Error response from daemon: manifest for python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found'
case "${STUB_MODE:-ok}" in
  ok) echo "BUILD OK"; exit 0 ;;
  transport) echo "$TLS" >&2; exit 1 ;;
  goproxy) echo 'go: github.com/go-playground/locales@v0.14.1: read "https://proxy.golang.org/github.com/go-playground/locales/@v/v0.14.1.zip": stream error: stream ID 235; INTERNAL_ERROR; received from peer' >&2; exit 1 ;;
  registry500) echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/golang:1.26-alpine: unexpected status from HEAD request to https://docker.m.daocloud.io/v2/library/golang/manifests/1.26-alpine: 500 Internal Server Error' >&2; exit 1 ;;
  registry404) echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/spark:4.2.0: unexpected status from HEAD request to https://docker.m.daocloud.io/v2/library/spark/manifests/4.2.0: 404 Not Found' >&2; exit 1 ;;
  registry429) echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/golang:1.26-alpine: unexpected status from HEAD request to https://docker.m.daocloud.io/v2/library/golang/manifests/1.26-alpine: 429 Too Many Requests' >&2; exit 1 ;;
  mediatype) echo "$MEDIATYPE" >&2; exit 1 ;;
  mediatypeonce) if [ "$n" -eq 0 ]; then echo "$MEDIATYPE" >&2; exit 1; fi; echo "BUILD OK"; exit 0 ;;
  mediatypenotfound) if [ "$n" -eq 0 ]; then echo "$MEDIATYPE" >&2; else echo "$MANIFEST_UNKNOWN" >&2; fi; exit 1 ;;
  mediatypeandunknown) echo "$MEDIATYPE" >&2; echo "$MANIFEST_UNKNOWN" >&2; exit 1 ;;
  maven429) echo "$M429" >&2; exit 1 ;;
  maven429once) if [ "$n" -eq 0 ]; then echo "$M429" >&2; exit 1; fi; echo "BUILD OK"; exit 0 ;;
  maven429thenCode) if [ "$n" -eq 0 ]; then echo "$M429" >&2; else echo "ERROR: COPY failed: file not found" >&2; fi; exit 1 ;;
  maven429thenTransport) if [ "$n" -eq 0 ]; then echo "$M429" >&2; else echo "$TLS" >&2; fi; exit 1 ;;
  maven404) echo "$M404" >&2; exit 1 ;;
  maven404once) if [ "$n" -eq 0 ]; then echo "$M404" >&2; exit 1; fi; echo "BUILD OK"; exit 0 ;;
  transportThen429) if [ "$n" -eq 0 ]; then echo "$TLS" >&2; else echo "$M429" >&2; fi; exit 1 ;;
  transportThen429once) if [ "$n" -eq 0 ]; then echo "$TLS" >&2; exit 1; elif [ "$n" -eq 1 ]; then echo "$M429" >&2; exit 1; else echo "BUILD OK"; exit 0; fi ;;
  transportThen404) if [ "$n" -eq 0 ]; then echo "$TLS" >&2; else echo "$M404" >&2; fi; exit 1 ;;
  transportThenAuth429once) if [ "$n" -eq 0 ]; then echo "$TLS" >&2; exit 1; elif [ "$n" -eq 1 ]; then echo 'ERROR: failed to authorize: failed to fetch oauth token: unexpected status from POST request to https://auth.docker.io/token: 429 Too Many Requests: too many failed login attempts for username' >&2; exit 1; else echo "BUILD OK"; exit 0; fi ;;
  transportThenAuth429) if [ "$n" -eq 0 ]; then echo "$TLS" >&2; else echo 'ERROR: failed to fetch oauth token: unexpected status from POST request to https://auth.docker.io/token: 429 Too Many Requests' >&2; fi; exit 1 ;;
  code) echo "ERROR: COPY failed: file not found" >&2; exit 1 ;;
  *) exit 1 ;;
esac
STUB
  chmod +x "$tmp/stub.sh"

  check() {
    local name="$1" want="$2" got="$3"
    if [ "$want" = "$got" ]; then
      echo "  [PASS] $name（=$got）"
    else
      echo "  [FAIL] $name 期望 $want，实为 '$got'"; rc=1
    fi
  }

  echo "SELFTEST（桩构建命令，不碰网络、不调 docker）"
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=ok \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "首次成功 ⇒ 0" 0 $?
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=code \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "代码类失败 ⇒ 1（不重试）" 1 $?
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=transport \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "传输类失败且重试仍失败 ⇒ 2" 2 $?
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=transport \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.io" 2>/dev/null
  check "当前源已是 docker.io ⇒ 2（不是加速器，不换源）" 2 $?

  # 台账 #97①：Go 模块代理的 HTTP/2 流错误与 TLS 超时同族，必须命中传输类
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=goproxy \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "Go 代理流错误且重试仍失败 ⇒ 2（命中传输类）" 2 $?

  # 台账 #114：加速器 manifest HEAD 回 5xx ⇒ 必须算传输类并换源重试
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=registry500     bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "加速器 HEAD 500 且重试仍失败 ⇒ 2（命中传输类）" 2 $?
  # 反例：同一条文案但是 404（钉错 tag／发布线被挤出）⇒ 属内容类，不许换源重跑
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=registry404     bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "加速器 HEAD 404 ⇒ 1（内容类，不重试）" 1 $?

  # 2026-12-18：加速器把 manifest 当成 application/octet-stream 发回 ⇒ 传输类 ⇒ 换源兜底
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/cmt" STUB_MODE=mediatypeonce \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "media-type 一次后恢复 ⇒ 0" 0 $?
  check "media-type 恢复路径确实尝试 2 次" 2 "$(cat "$tmp/cmt" 2>/dev/null)"
  check "media-type 恢复路径确实换到上游源" "BASE_REGISTRY=docker.io" \
    "$(grep -m1 '^BASE_REGISTRY=' "$tmp/args" 2>/dev/null)"

  echo 0 >"$tmp/cmt2"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/cmt2" STUB_MODE=mediatype \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "两侧都 media-type ⇒ 2（基础设施类，不冒充内容类）" 2 $?
  check "两侧都 media-type 尝试 2 次" 2 "$(cat "$tmp/cmt2" 2>/dev/null)"

  echo 0 >"$tmp/cmt3"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/cmt3" STUB_MODE=mediatypenotfound \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "media-type 后兜底源回「查无此物」⇒ 1（内容类，不冒充基础设施类）" 1 $?
  check "media-type 后兜底源回「查无此物」尝试 2 次" 2 "$(cat "$tmp/cmt3" 2>/dev/null)"

  # 传输类优先：同一条日志里既有 media-type（源侧错发）又有「查无此物」措辞时 ⇒ 仍按基础设施类（2），
  # 因为无法排除源侧异常在先（内容类判据的前置条件就是「未命中 TRANSPORT_PATTERN」）。
  echo 0 >"$tmp/cmt4"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/cmt4" STUB_MODE=mediatypeandunknown \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "media-type 与「查无此物」同现 ⇒ 2（传输类优先）" 2 $?
  check "同现场景尝试 2 次" 2 "$(cat "$tmp/cmt4" 2>/dev/null)"

  # 上游依赖仓库限流（Maven Central 429）：归因为基础设施类，但换 base 镜像源救不了
  # ⇒ 缺省（未打开冷却重试）必须是 3，且**只尝试 1 次**（换源是白烧，见脚本头部注释）
  echo 0 >"$tmp/c429"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c429" STUB_MODE=maven429 \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "Maven Central 429 ⇒ 3（不重试）" 3 $?
  check "Maven 429 确实只尝试了 1 次" 1 "$(cat "$tmp/c429" 2>/dev/null)"
  # 反例：镜像源自己的 429（`unexpected status from ...: 429`）换源有效，不许落到 3
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=registry429    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "镜像源 429 ⇒ 2（传输类，换源后仍失败）" 2 $?

  # 2026-12-13（台账 #86 第三条腿）：上游限流的冷却重试——CI 显式打开。重试是**原参**重试，
  # 不得改 BASE_REGISTRY；最终定性以**最后一次尝试的日志**为准。
  local -a rl_env=(UPSTREAM_RATE_LIMIT_RETRIES=2 UPSTREAM_RATE_LIMIT_WAIT=0 "UPSTREAM_RATE_LIMIT_BREAKER_FILE=$tmp/brk")
  present() { [ -e "$1" ] && echo present || echo absent; }

  rm -f "$tmp/brk"; echo 0 >"$tmp/c429b"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c429b" STUB_MODE=maven429once \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "限流一次后恢复 + 冷却重试=2 ⇒ 0" 0 $?
  check "确实尝试了 2 次（首次 + 1 次冷却重试）" 2 "$(cat "$tmp/c429b" 2>/dev/null)"
  check "冷却重试是原参重试（BASE_REGISTRY 没被改写）" "BASE_REGISTRY=docker.m.daocloud.io" \
    "$(grep -m1 '^BASE_REGISTRY=' "$tmp/args" 2>/dev/null)"
  check "成功路径不落熔断标记" absent "$(present "$tmp/brk")"

  rm -f "$tmp/brk"; echo 0 >"$tmp/c429c"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c429c" STUB_MODE=maven429 \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "持续限流 + 冷却重试=2 ⇒ 3（换源无效，不走换源那一轮）" 3 $?
  check "确实尝试了 3 次（首次 + 2 次冷却重试）" 3 "$(cat "$tmp/c429c" 2>/dev/null)"
  check "耗尽后落熔断标记" present "$(present "$tmp/brk")"

  echo 0 >"$tmp/c429d"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c429d" STUB_MODE=maven429 \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "熔断标记已在 ⇒ 同作业内后续调用仍是 3" 3 $?
  check "熔断后只尝试 1 次（不再冷却重试）" 1 "$(cat "$tmp/c429d" 2>/dev/null)"

  rm -f "$tmp/brk"; echo 0 >"$tmp/c429e"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c429e" STUB_MODE=maven429thenCode \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "限流重试后转为代码类失败 ⇒ 1（以最后一次尝试的日志定性）" 1 $?
  check "转为代码类后不再冷却重试（共 2 次）" 2 "$(cat "$tmp/c429e" 2>/dev/null)"
  check "代码类失败不落熔断标记" absent "$(present "$tmp/brk")"

  rm -f "$tmp/brk"; echo 0 >"$tmp/c429f"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c429f" STUB_MODE=maven429thenTransport \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "限流重试后转为传输类 ⇒ 走既有换源重试，仍失败 ⇒ 2" 2 $?
  check "共 3 次（首次限流 + 1 次冷却重试 + 1 次换源）" 3 "$(cat "$tmp/c429f" 2>/dev/null)"

  # 2026-12-14（Kind Smoke Test 两次同句）：Central 对已声明坐标回 404——缺省仍是依赖类（1，不冒充限流）；
  # 打开冷却重试时先救上游瞬时异常，耗尽后仍按依赖类红。
  rm -f "$tmp/brk"; echo 0 >"$tmp/c404"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c404" STUB_MODE=maven404 \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "Central 404 缺省 ⇒ 1（依赖类，不冒充限流）" 1 $?
  check "Central 404 缺省只尝试 1 次" 1 "$(cat "$tmp/c404" 2>/dev/null)"

  rm -f "$tmp/brk"; echo 0 >"$tmp/c404b"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c404b" STUB_MODE=maven404once \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "404 一次后恢复 + 冷却重试=2 ⇒ 0" 0 $?
  check "确实尝试了 2 次（首次 + 1 次冷却重试）" 2 "$(cat "$tmp/c404b" 2>/dev/null)"
  check "404 冷却重试也是原参重试（BASE_REGISTRY 没被改写）" "BASE_REGISTRY=docker.m.daocloud.io" \
    "$(grep -m1 '^BASE_REGISTRY=' "$tmp/args" 2>/dev/null)"

  rm -f "$tmp/brk"; echo 0 >"$tmp/c404c"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/c404c" STUB_MODE=maven404 \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "持续 404 + 冷却重试=2 ⇒ 1（依赖类，不是 3）" 1 $?
  check "确实尝试了 3 次（首次 + 2 次冷却重试）" 3 "$(cat "$tmp/c404c" 2>/dev/null)"
  check "404 耗尽后落熔断标记" present "$(present "$tmp/brk")"

  STUB_ARGS_FILE="$tmp/args" STUB_MODE=ok UPSTREAM_RATE_LIMIT_RETRIES=abc \
    bash "$0" "$tmp/stub.sh" --tag t 2>/dev/null
  check "UPSTREAM_RATE_LIMIT_RETRIES 非整数 ⇒ 64（拒绝静默关掉重试）" 64 $?
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=ok UPSTREAM_RATE_LIMIT_WAIT=-1 \
    bash "$0" "$tmp/stub.sh" --tag t 2>/dev/null
  check "UPSTREAM_RATE_LIMIT_WAIT 非整数 ⇒ 64" 64 $?

  # 2026-12-18（Kind/K3s 实证）：换源重试后仍命中 Maven 429/404——必须进入冷却重试而不是 exit 2
  rm -f "$tmp/brk"; echo 0 >"$tmp/ct1"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/ct1" STUB_MODE=transportThen429once \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "换源后 429 一次即恢复 ⇒ 0" 0 $?
  check "换源后 429 冷却路径共 3 次（TLS + 换源 429 + 冷却成功）" 3 "$(cat "$tmp/ct1" 2>/dev/null)"
  check "冷却仍沿用换源后的 docker.io" "BASE_REGISTRY=docker.io" "$(grep -m1 '^BASE_REGISTRY=' "$tmp/args" 2>/dev/null)"

  rm -f "$tmp/brk"; echo 0 >"$tmp/ct2"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/ct2" STUB_MODE=transportThen429 \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "换源后持续 429 + 冷却=2 ⇒ 3（不冒充基础设施失败）" 3 $?
  check "换源后持续 429 共 4 次（TLS + 换源 + 2 冷却）" 4 "$(cat "$tmp/ct2" 2>/dev/null)"
  check "持续 429 耗尽落熔断标记" present "$(present "$tmp/brk")"

  rm -f "$tmp/brk"; echo 0 >"$tmp/ct3"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/ct3" STUB_MODE=transportThen404 \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "换源后持续 404 + 冷却=2 ⇒ 1（依赖类）" 1 $?
  check "换源后持续 404 共 4 次" 4 "$(cat "$tmp/ct3" 2>/dev/null)"

  rm -f "$tmp/brk"; echo 0 >"$tmp/ct4"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/ct4" STUB_MODE=transportThenAuth429once \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "换源后 docker auth 429 一次即恢复 ⇒ 0" 0 $?
  check "docker auth 429 冷却路径共 3 次" 3 "$(cat "$tmp/ct4" 2>/dev/null)"

  rm -f "$tmp/brk"; echo 0 >"$tmp/ct5"
  STUB_ARGS_FILE="$tmp/args" STUB_COUNT_FILE="$tmp/ct5" STUB_MODE=transportThenAuth429 \
    env "${rl_env[@]}" bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "换源后持续 docker auth 429 ⇒ 3" 3 $?
  check "持续 docker auth 429 共 4 次" 4 "$(cat "$tmp/ct5" 2>/dev/null)"

  # 换源确实生效：stub 记录的参数里 BASE_REGISTRY 应变成 docker.io
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=transport \
    bash "$0" "$tmp/stub.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null >/dev/null
  check "重试时 --build-arg 被改写为上游源" "BASE_REGISTRY=docker.io" \
    "$(grep -m1 '^BASE_REGISTRY=' "$tmp/args" 2>/dev/null)"

  # 一次传输类失败 + 一次成功后应返回 0
  cat >"$tmp/flaky.sh" <<'FLAKY'
#!/usr/bin/env bash
n=$(cat "$FLAKY_COUNT" 2>/dev/null || echo 0); n=$((n+1)); echo "$n" > "$FLAKY_COUNT"
if [ "$n" -le 1 ]; then echo "net/http: TLS handshake timeout" >&2; exit 1; fi
echo "BUILD OK"; exit 0
FLAKY
  chmod +x "$tmp/flaky.sh"
  FLAKY_COUNT="$tmp/count" bash "$0" "$tmp/flaky.sh" --build-arg "BASE_REGISTRY=docker.m.daocloud.io" 2>/dev/null
  check "首次传输失败、换源后成功 ⇒ 0" 0 $?
  check "确实尝试了两次" 2 "$(cat "$tmp/count" 2>/dev/null)"

  # 未传 BASE_REGISTRY 且传输失败 ⇒ 无处可换，2
  STUB_ARGS_FILE="$tmp/args" STUB_MODE=transport bash "$0" "$tmp/stub.sh" --tag t 2>/dev/null
  check "未传 BASE_REGISTRY ⇒ 不换源，2" 2 $?
  # 无参数 ⇒ 64
  bash "$0" 2>/dev/null
  check "无参数 ⇒ 64（用法错误）" 64 $?

  return "$rc"
}

main "$@"
