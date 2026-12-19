#!/usr/bin/env bash
# docker compose 这条路的 base 源兜底（台账 #93① 的补集）。
#
# scripts/build-retry.sh 只包住了显式的 `docker build` / `docker buildx build`，
# 而 CI 里还有一批腿是 `docker compose up` 时**顺带构建**镜像的。2026-10-23 实测：
#   - Playwright E2E（job 120622656117）在 `maven:3.9-eclipse-temurin-17` 上
#     `net/http: TLS handshake timeout`（打向 docker.m.daocloud.io）
#   - ZAP DAST（job 120622656508）在 `python:3.11-slim` 上同签名
#   - ZAP DAST（job 120583916887）在构建内部拉 `spring-core:7.0.9` 时
#     Maven Central `Connection reset`
# 三条都没有任何兜底 ⇒ 一次抖动就把腿判红，而 exit 1 不告诉你是哪一层。
#
# BASE_REGISTRY 对 compose 是**环境变量**（tests/integration/docker-compose.yml 的
# x-base-args 读 ${BASE_REGISTRY:-…}），不是命令行参数，所以这里改的是环境而不是 argv。
#
# 用法（把整条 compose 命令交给它）：
#   bash scripts/compose-retry.sh docker compose up -d --wait --wait-timeout 600
#
# 退出码（与 build-retry.sh 同一口径，#86：一码一义）：
#   0  成功（首次成功，或重试后成功）
#   1  失败，且输出不含传输类/上游签名 ⇒ 代码/配置类真失败，不重试
#      （含换源兜底后仍是「镜像坐标查无此物」的失败——见 CONTENT_NOTFOUND_PATTERN）
#   2  失败，且两次都命中传输类签名 ⇒ 基础设施类
#   3  失败，且命中**上游依赖仓库限流**（Maven Central 429）⇒ 非代码问题，但换源救不了
#      （缺省不重试；设了 UPSTREAM_RATE_LIMIT_RETRIES 时先冷却重试，耗尽后仍是 3）
#   64 用法错误
#
# 环境变量：
#   BASE_REGISTRY            本次 compose 构建用的 base 镜像源（选源脚本注入）
#   BASE_REGISTRY_FALLBACK   当前源是加速器时改用的兜底源，默认 docker.io
#   BASE_REGISTRY_ACCEL      加速器宿主名，默认 docker.m.daocloud.io
#                            （compose 文件里 BASE_REGISTRY 未设时的默认值就是它）
#   COMPOSE_RETRY_LOG        给定前缀则把每次尝试的日志落盘，便于 CI 取证
#   UPSTREAM_RATE_LIMIT_RETRIES       命中上游限流（429）或「Central 对已声明坐标回 404」后的冷却重试次数，默认 0
#   UPSTREAM_RATE_LIMIT_WAIT          每次冷却重试前等待的秒数，默认 120
#   UPSTREAM_RATE_LIMIT_BREAKER_FILE  熔断标记文件，默认只在 CI 作业内启用
#
# 2026-12-15 增补（台账 #86 残余项）：compose 顺带构建的镜像里跑 `mvn -B -q install -N` 时，
# Central 对已声明坐标回 404/429 会让**整条 compose up 失败**（ZAP DAST job 151858883917 实证：
# `target encaps-layer: failed to solve: … install -N … exit 1`）。这类既非传输类（换源无效）也非
# 代码类（镜像里父 POM 明明存在），按 build-retry.sh 同口径做「冷却后原参重试 + 熔断」；429 耗尽
# 仍归 3，404 耗尽归 1（可能是坐标写错，报文把两种可能都写出来）。
set -uo pipefail

# 传输类签名：base 镜像源的 TLS/DNS/超时 + 构建内部拉依赖的网络中断。
# 只认这些才重试——否则会把"代码写错"再跑一遍，白烧一倍时间。
# 2026-10-30（台账 #97①）：构建内部 `go mod download` 走 HTTP/2 被掐时打的是
# `stream error: stream ID 235; INTERNAL_ERROR; received from peer`，与上面的传输类同族。
# 2026-12-16（台账 #116 同族）：加速器对 manifest 的 GET/HEAD 直接回 5xx 时，buildkit 打的是
# `failed to resolve source metadata …: unexpected status from GET|HEAD request to URL: 500 Internal
# Server Error`。build-retry.sh 早已收录该形态，compose 侧漏了 ⇒ Integration Test（run
# 49636571487 / job 152891006633）被判「代码/配置类失败」不重试。两脚本口径已对齐。
# 2026-12-16 再补：daocloud 的 token 端点抖动时 manifest HEAD 会回 401（Kind Smoke Test job
# 153308276226 实证），对已认证公共镜像等价于「本波拿不到鉴权」⇒ 同样归传输类，换源可救。
# 2026-12-18：加速器对 **digest 引用** 的 manifest 回错内容类型（`application/octet-stream`），
# BuildKit 的 `load metadata` 步就打 `unexpected media type application/octet-stream for
# sha256:<hex>: not found`（实测原句见 job 154446948252 日志 L615/L627、
# job 154447463323 日志 L3267/L3279；两处都在**构建**路径，compose 侧属预防性对称扩表）。
# 只认实测措辞；其它 media-type 未取证，不纳入。
# 2026-12-18（第二轮健壮性）：同 build-retry——补无状态码网络签名与 docker.io OAuth token
# 端点 429/5xx；POST 纳入 status 形态。不把 `failed to resolve source metadata` 单独当传输类
# （它同样出现在 404 报文里，会把内容类误判成可重试）。
TRANSPORT_PATTERN='TLS handshake timeout|no such host|context deadline exceeded|i/o timeout|connection reset by peer|TLS handshake failure|Could not transfer artifact|Connection reset|stream error|received from peer|INTERNAL_ERROR|unexpected EOF|connection refused|no route to host|temporary failure in name resolution|failed to fetch oauth token.*(429|5[0-9][0-9])|unexpected status from (HEAD|GET|POST) request to [^ ]*: (5[0-9][0-9]|429|401)|unexpected media type application/octet-stream for sha256:[0-9a-f]+: not found'
FALLBACK="${BASE_REGISTRY_FALLBACK:-docker.io}"
ACCEL="${BASE_REGISTRY_ACCEL:-docker.m.daocloud.io}"
# 上游依赖仓库签名（2026-12-15，见文件头）：429 与「Central 回 404」都属「换源救不了」；
# 冷却重试默认关闭（保持原行为），CI 显式打开。
UPSTREAM_RATE_PATTERN='status code: 429'
UPSTREAM_NOTFOUND_PATTERN='Could not (find|transfer) artifact .+ (in|from/to) central \(https://repo\.maven\.apache\.org/maven2\)'
# 「镜像坐标查无此物」的签名（2026-12-18 增补，与 build-retry.sh 同口径）：
# media-type 纳入传输类后，换源兜底会真的跑起来；若那条 digest 本就查无此物，
# 换源也救不了 ⇒ 此时应报内容类（exit 1），不能冒充基础设施类（exit 2）。
# 只在本表命中且**未命中 TRANSPORT_PATTERN**时生效（兜底源也回 media-type 时属基础设施类）。
CONTENT_NOTFOUND_PATTERN='manifest unknown|no such manifest|manifest for [^ ]+:? not found|failed to resolve source metadata for [^ ]+: not found|repository name not known to registry'
RATE_LIMIT_RETRIES="${UPSTREAM_RATE_LIMIT_RETRIES:-0}"
RATE_LIMIT_WAIT="${UPSTREAM_RATE_LIMIT_WAIT:-120}"
RATE_LIMIT_BREAKER="${UPSTREAM_RATE_LIMIT_BREAKER_FILE-${RUNNER_TEMP:+$RUNNER_TEMP/compose-retry.rate-limit-breaker}}"

log() { echo "[compose-retry] $*" >&2; }

run_once() {
  local tag="$1"; shift
  RUN_LOG_PATH=""
  if [ -n "${COMPOSE_RETRY_LOG:-}" ]; then
    RUN_LOG_PATH="${COMPOSE_RETRY_LOG}.${tag}.log"
    "$@" >"$RUN_LOG_PATH" 2>&1
    RUN_RC=$?
    cat "$RUN_LOG_PATH"
  else
    RUN_LOG_PATH="$(mktemp -t compose-retry.XXXXXX)"
    "$@" >"$RUN_LOG_PATH" 2>&1
    RUN_RC=$?
    cat "$RUN_LOG_PATH"
  fi
}

main() {
  if [ "${1:-}" = "--self-test" ]; then
    self_test
    exit $?
  fi
  if [ "$#" -eq 0 ]; then
    echo "用法：$0 <docker compose …up 命令及其参数…>" >&2
    exit 64
  fi
  case "$RATE_LIMIT_RETRIES" in
    ''|*[!0-9]*) echo "::error::UPSTREAM_RATE_LIMIT_RETRIES 必须是非负整数（exit 64）" >&2; exit 64 ;;
  esac
  case "$RATE_LIMIT_WAIT" in
    ''|*[!0-9]*) echo "::error::UPSTREAM_RATE_LIMIT_WAIT 必须是非负整数（秒，exit 64）" >&2; exit 64 ;;
  esac

  local current first_log rc new
  current="${BASE_REGISTRY:-}"
  log "本次 compose 的 base 镜像源：${current:-<未设，由 compose 文件默认值决定>}；兜底源：${FALLBACK}"

  run_once first "$@"
  rc=$RUN_RC
  first_log="$RUN_LOG_PATH"
  if [ "$rc" -eq 0 ]; then
    rm -f "$first_log"
    log "compose 成功（首次尝试，重试 0 次）"
    return 0
  fi

  # 上游依赖仓库签名（429 / Central 404）：换源无效 ⇒ 冷却后原参重试（默认关闭，CI 显式打开）。
  # 与 build-retry.sh 同口径：429 耗尽仍归 3；404 耗尽归 1（报文同时写出两种可能）。
  local upstream_kind="" rl_n=0
  if grep -qE "$UPSTREAM_RATE_PATTERN" "$first_log" 2>/dev/null; then
    upstream_kind=rate
  elif grep -qE "$UPSTREAM_NOTFOUND_PATTERN" "$first_log" 2>/dev/null; then
    upstream_kind=notfound
  fi
  while [ "$rc" -ne 0 ] && [ -n "$upstream_kind" ] && [ "$rl_n" -lt "$RATE_LIMIT_RETRIES" ] && [ ! -e "$RATE_LIMIT_BREAKER" ]; do
    rl_n=$((rl_n + 1))
    rm -f "$first_log"
    if [ "$upstream_kind" = "rate" ]; then
      log "compose 构建失败命中上游限流签名（Maven Central 429）⇒ 非代码问题；冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl_n}/${RATE_LIMIT_RETRIES} 次，不换源）"
    else
      log "compose 构建失败命中「Central 对已声明坐标回 404」签名 ⇒ 可能是上游瞬时异常，也可能是坐标写错；冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl_n}/${RATE_LIMIT_RETRIES} 次，不换源）"
    fi
    if [ "$RATE_LIMIT_WAIT" -gt 0 ]; then
      sleep "$RATE_LIMIT_WAIT"
    fi
    run_once "rl${rl_n}" "$@"
    rc=$RUN_RC
    first_log="$RUN_LOG_PATH"
    upstream_kind=""
    if grep -qE "$UPSTREAM_RATE_PATTERN" "$first_log" 2>/dev/null; then
      upstream_kind=rate
    elif grep -qE "$UPSTREAM_NOTFOUND_PATTERN" "$first_log" 2>/dev/null; then
      upstream_kind=notfound
    fi
  done
  if [ "$rc" -eq 0 ] && [ "$rl_n" -gt 0 ]; then
    rm -f "$first_log"
    log "compose 成功（上游签名冷却重试 ${rl_n} 次后）——这是一次真实的上游抖动，值得记一笔"
    return 0
  fi
  if [ "$rc" -ne 0 ] && [ -n "$upstream_kind" ]; then
    if [ "$rl_n" -gt 0 ]; then
      touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true
    fi
    rm -f "$first_log"
    if [ "$upstream_kind" = "rate" ]; then
      log "compose 失败命中上游限流签名（429）⇒ 非代码问题，换源无效（冷却重试已用 ${rl_n}/${RATE_LIMIT_RETRIES} 次；exit 3）；建议重跑"
      return 3
    fi
    log "compose 失败命中「Central 对已声明坐标回 404」⇒ 可能是上游瞬时异常，也可能是坐标真写错（冷却重试已用 ${rl_n}/${RATE_LIMIT_RETRIES} 次；exit 1）：坐标本应存在则处置是重跑，否则修正坐标"
    return 1
  fi

  if ! grep -qE "$TRANSPORT_PATTERN" "$first_log" 2>/dev/null; then
    rm -f "$first_log"
    log "失败但未命中传输类签名 ⇒ 代码/配置类失败，不重试（exit 1）"
    return 1
  fi

  # 当前源是加速器（含"未设 ⇒ compose 默认就是加速器"）时换上游；
  # 否则源已是上游，换源无处可换，只做同参重试（覆盖构建内部依赖下载被 reset 的形态）。
  if [ -z "$current" ] || [ "$current" = "$ACCEL" ]; then
    new="$FALLBACK"
    log "传输类失败且当前源是加速器 ⇒ 换 ${new} 重试一次"
  else
    new="$current"
    log "传输类失败但当前源 ${current} 不是加速器 ⇒ 同参重试一次（不换源）"
  fi

  BASE_REGISTRY="$new"
  export BASE_REGISTRY
  run_once retry "$@"
  rc=$RUN_RC

  # 2026-12-16（与 build-retry 同口径）：换源重试后仍可能命中 Maven Central 的 429/404
  # （镜像内 mvn 与 base 源无关）。此前该路径直接 exit 2，把上游限流报成基础设施失败。
  local retry_log rl2=0 rl2f=0 kind=""
  retry_log="$RUN_LOG_PATH"
  kind_of() {
    if grep -qE "$UPSTREAM_RATE_PATTERN" "$1" 2>/dev/null; then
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
      log "换源重试后又命中上游限流签名（429）⇒ 冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl2}/${RATE_LIMIT_RETRIES} 次）"
    else
      [ "$rl2f" -lt "$RATE_LIMIT_RETRIES" ] || break
      rl2f=$((rl2f + 1))
      tag="nf2_${rl2f}"
      log "换源重试后又命中「Central 对已声明坐标回 404」签名 ⇒ 冷却 ${RATE_LIMIT_WAIT}s 后原参重试（第 ${rl2f}/${RATE_LIMIT_RETRIES} 次）"
    fi
    rm -f "$retry_log"
    if [ "$RATE_LIMIT_WAIT" -gt 0 ]; then sleep "$RATE_LIMIT_WAIT"; fi
    run_once "$tag" "$@"
    rc=$RUN_RC
    retry_log="$RUN_LOG_PATH"
    kind="$(kind_of "$retry_log")"
  done

  if [ "$rc" -eq 0 ]; then
    rm -f "$first_log" "$retry_log"
    log "换源重试 + 上游冷却后成功（源 ${current:-<未设>} → ${new}；429 ${rl2} 次 / 404 ${rl2f} 次）"
    return 0
  fi
  if [ "$kind" = "rate" ]; then
    if [ "$rl2" -gt 0 ]; then touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true; fi
    rm -f "$first_log" "$retry_log"
    log "换源重试后仍命中上游限流签名（429）⇒ 非代码问题（冷却重试已用 ${rl2}/${RATE_LIMIT_RETRIES} 次；exit 3）；建议重跑"
    return 3
  fi
  if [ "$kind" = "notfound" ]; then
    if [ "$rl2f" -gt 0 ]; then touch "$RATE_LIMIT_BREAKER" 2>/dev/null || true; fi
    rm -f "$first_log" "$retry_log"
    log "换源重试后仍命中「Central 回 404」⇒ 可能是瞬时异常也可能是坐标写错（冷却重试已用 ${rl2f}/${RATE_LIMIT_RETRIES} 次；exit 1）"
    return 1
  fi
  # 换源重试后仍失败 ⇒ 先分「镜像坐标查无此物」（内容类）与「源侧基础设施类」。
  # 前置：必须**未命中 TRANSPORT_PATTERN**——否则兜底源也回 media-type 时会被误判成内容类。
  if ! grep -qE "$TRANSPORT_PATTERN" "$retry_log" 2>/dev/null \
     && grep -qE "$CONTENT_NOTFOUND_PATTERN" "$retry_log" 2>/dev/null; then
    rm -f "$first_log" "$retry_log"
    log "换源重试后仍是「镜像坐标查无此物」（manifest unknown / not found）⇒ 内容类：坐标或钉法写错，换源也救不了（exit 1）"
    return 1
  fi
  rm -f "$first_log" "$retry_log"
  log "重试仍失败（源 ${new}，重试 1 次，exit 2）"
  return 2
}

self_test() {
  local tmp rc=0
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/compose-retry-selftest.XXXXXX")"
  trap 'rm -rf "$tmp"' RETURN

  # 桩：记下每次尝试看到的 BASE_REGISTRY，按 STUB_MODE 决定行为
  cat >"$tmp/stub.sh" <<'STUB'
#!/usr/bin/env bash
echo "BASE_REGISTRY=${BASE_REGISTRY-<unset>}" >> "$STUB_ENV_FILE"
case "${STUB_MODE:-ok}" in
  ok) echo "Container started"; exit 0 ;;
  transport) echo 'failed to do request: Head "https://docker.m.daocloud.io/v2/library/maven/manifests/3.9-eclipse-temurin-17": net/http: TLS handshake timeout' >&2; exit 1 ;;
  reset) echo 'Could not transfer artifact org.springframework:spring-core:jar:7.0.9: Connection reset' >&2; exit 1 ;;
  goproxy) echo 'go: github.com/go-playground/locales@v0.14.1: read "https://proxy.golang.org/github.com/go-playground/locales/@v/v0.14.1.zip": stream error: stream ID 235; INTERNAL_ERROR; received from peer' >&2; exit 1 ;;
  manifest500) echo 'target federated-query: failed to solve: docker.m.daocloud.io/library/maven:3.9-eclipse-temurin-17: failed to resolve source metadata for docker.m.daocloud.io/library/maven:3.9-eclipse-temurin-17: unexpected status from HEAD request to https://docker.m.daocloud.io/v2/library/maven/manifests/17: 500 Internal Server Error' >&2; exit 1 ;;
  manifest500once) if [ "$(grep -c . "$STUB_ENV_FILE" 2>/dev/null)" -le 1 ]; then echo 'target x: failed to resolve source metadata for docker.m.daocloud.io/library/maven:3.9: unexpected status from GET request to https://docker.m.daocloud.io/v2/library/maven/manifests/sha256:abc: 500 Internal Server Error' >&2; exit 1; fi; echo "Container started"; exit 0 ;;
  mediatype) echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: unexpected media type application/octet-stream for sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found' >&2; exit 1 ;;
  mediatypeonce) if [ "$(grep -c . "$STUB_ENV_FILE" 2>/dev/null)" -le 1 ]; then echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: unexpected media type application/octet-stream for sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found' >&2; exit 1; fi; echo "Container started"; exit 0 ;;
  mediatypenotfound) if [ "$(grep -c . "$STUB_ENV_FILE" 2>/dev/null)" -le 1 ]; then echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: unexpected media type application/octet-stream for sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found' >&2; exit 1; else echo 'Error response from daemon: manifest for python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found' >&2; exit 1; fi ;;
  mediatypeandunknown) echo 'ERROR: failed to resolve source metadata for docker.m.daocloud.io/library/python:3.12-slim@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: unexpected media type application/octet-stream for sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found' >&2; echo 'Error response from daemon: manifest for python@sha256:5b5fe805d367f8f5a359ded6ab2652b7f9a206453ee6ee789c0045ba6ec15016: not found' >&2; exit 1 ;;
  transportThen429) if [ "$(grep -c . "$STUB_ENV_FILE" 2>/dev/null)" -le 1 ]; then echo 'failed to do request: Head "https://docker.m.daocloud.io/v2/library/maven/manifests/3.9-eclipse-temurin-17": net/http: TLS handshake timeout' >&2; else echo 'Non-resolvable parent POM ... status code: 429, reason phrase: Too Many Requests (429)' >&2; fi; exit 1 ;;
  transportThen429once) n=$(grep -c . "$STUB_ENV_FILE" 2>/dev/null); if [ "$n" -le 1 ]; then echo 'net/http: TLS handshake timeout' >&2; exit 1; elif [ "$n" -eq 2 ]; then echo 'Non-resolvable parent POM ... status code: 429, reason phrase: Too Many Requests (429)' >&2; exit 1; else echo "Container started"; exit 0; fi ;;
  transportThenAuth429once) n=$(grep -c . "$STUB_ENV_FILE" 2>/dev/null); if [ "$n" -le 1 ]; then echo 'net/http: TLS handshake timeout' >&2; exit 1; elif [ "$n" -eq 2 ]; then echo 'ERROR: failed to fetch oauth token: unexpected status from POST request to https://auth.docker.io/token: 429 Too Many Requests' >&2; exit 1; else echo "Container started"; exit 0; fi ;;
  maven429) echo 'Non-resolvable parent POM ... Could not transfer artifact org.springframework.boot:spring-boot-starter-parent:pom:4.1.1 from/to central (https://repo.maven.apache.org/maven2): status code: 429, reason phrase: Too Many Requests (429)' >&2; exit 1 ;;
  maven429once) if [ "$(grep -c . "$STUB_ENV_FILE" 2>/dev/null)" -le 1 ]; then echo 'Non-resolvable parent POM ... status code: 429, reason phrase: Too Many Requests (429)' >&2; exit 1; fi; echo "Container started"; exit 0 ;;
  maven404) echo 'Non-resolvable parent POM ... (absent): Could not find artifact org.springframework.boot:spring-boot-starter-parent:pom:4.1.1 in central (https://repo.maven.apache.org/maven2)' >&2; exit 1 ;;
  code) echo 'COPY failed: file not found in build context' >&2; exit 1 ;;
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
  attempts() { wc -l <"$1" 2>/dev/null | tr -d ' '; }
  present() { [ -e "$1" ] && echo present || echo absent; }

  echo "SELFTEST（桩 compose 命令，不碰网络、不调 docker）"

  # 1) 首次成功 ⇒ 0，且只有一次尝试
  : >"$tmp/e1"; STUB_ENV_FILE="$tmp/e1" STUB_MODE=ok \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --wait 2>/dev/null
  check "首次成功 ⇒ 0" 0 $?
  check "首次成功只尝试 1 次" 1 "$(attempts "$tmp/e1")"

  # 2) 代码类失败 ⇒ 1，不重试
  : >"$tmp/e2"; STUB_ENV_FILE="$tmp/e2" STUB_MODE=code \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "代码类失败 ⇒ 1" 1 $?
  check "代码类失败不重试" 1 "$(attempts "$tmp/e2")"

  # 3) 传输类失败 + 当前源是加速器 ⇒ 换 docker.io 重试
  : >"$tmp/e3"; STUB_ENV_FILE="$tmp/e3" STUB_MODE=transport \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "加速器传输失败且重试仍失败 ⇒ 2" 2 $?
  check "重试确实换到上游源" "BASE_REGISTRY=docker.io" "$(sed -n '2p' "$tmp/e3")"

  # 4) 未设 BASE_REGISTRY（compose 文件默认值就是加速器）⇒ 也要换源重试
  : >"$tmp/e4"; STUB_ENV_FILE="$tmp/e4" STUB_MODE=transport \
    env -u BASE_REGISTRY bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "未设源时传输失败 ⇒ 2" 2 $?
  check "未设源时重试补上上游源" "BASE_REGISTRY=docker.io" "$(sed -n '2p' "$tmp/e4")"

  # 5) 当前源已是上游 ⇒ 不换源，只做同参重试
  : >"$tmp/e5"; STUB_ENV_FILE="$tmp/e5" STUB_MODE=reset \
    BASE_REGISTRY=docker.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "上游源遇 reset ⇒ 2" 2 $?
  check "上游源不换源（两次同一取值）" "BASE_REGISTRY=docker.io" "$(sed -n '2p' "$tmp/e5")"
  check "上游源仍重试一次" 2 "$(attempts "$tmp/e5")"

  # 5b) 台账 #97①：构建内部 Go 模块代理的 HTTP/2 流错误也属传输类
  : >"$tmp/e5b"; STUB_ENV_FILE="$tmp/e5b" STUB_MODE=goproxy \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "Go 代理流错误且重试仍失败 ⇒ 2" 2 $?
  check "Go 代理流错误确实重试一次" 2 "$(attempts "$tmp/e5b")"

  # 5c) 台账 #116 同族（2026-12-16）：加速器对 manifest 的 GET/HEAD 回 5xx 也属传输类
  : >"$tmp/e5c"; STUB_ENV_FILE="$tmp/e5c" STUB_MODE=manifest500 \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "manifest 500 且重试仍失败 ⇒ 2" 2 $?
  check "manifest 500 确实换源重试一次" 2 "$(attempts "$tmp/e5c")"
  check "manifest 500 重试换到上游源" "BASE_REGISTRY=docker.io" "$(sed -n '2p' "$tmp/e5c")"

  : >"$tmp/e5d"; STUB_ENV_FILE="$tmp/e5d" STUB_MODE=manifest500once \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "manifest 500 一次后恢复 ⇒ 0" 0 $?
  check "manifest 500 恢复路径尝试 2 次" 2 "$(attempts "$tmp/e5d")"

  # 2026-12-18：加速器把 manifest 当成 application/octet-stream 发回 ⇒ 传输类 ⇒ 换源兜底
  : >"$tmp/e5e"; STUB_ENV_FILE="$tmp/e5e" STUB_MODE=mediatypeonce \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "media-type 一次后恢复 ⇒ 0" 0 $?
  check "media-type 恢复路径尝试 2 次" 2 "$(attempts "$tmp/e5e")"
  check "media-type 恢复路径换到上游源" "BASE_REGISTRY=docker.io" "$(sed -n '2p' "$tmp/e5e")"

  : >"$tmp/e5f"; STUB_ENV_FILE="$tmp/e5f" STUB_MODE=mediatype \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "两侧都 media-type ⇒ 2（基础设施类，不冒充内容类）" 2 $?
  check "两侧都 media-type 尝试 2 次" 2 "$(attempts "$tmp/e5f")"

  : >"$tmp/e5g"; STUB_ENV_FILE="$tmp/e5g" STUB_MODE=mediatypenotfound \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "media-type 后兜底源回「查无此物」⇒ 1（内容类，不冒充基础设施类）" 1 $?
  check "media-type 后兜底源回「查无此物」尝试 2 次" 2 "$(attempts "$tmp/e5g")"

  # 传输类优先：同一条日志里既有 media-type 又有「查无此物」措辞时 ⇒ 仍按基础设施类（2）
  : >"$tmp/e5h"; STUB_ENV_FILE="$tmp/e5h" STUB_MODE=mediatypeandunknown \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "media-type 与「查无此物」同现 ⇒ 2（传输类优先）" 2 $?
  check "同现场景尝试 2 次" 2 "$(attempts "$tmp/e5h")"

  # 6) flaky：首次传输失败、重试成功 ⇒ 0，两次尝试
  cat >"$tmp/flaky.sh" <<'FLAKY'
#!/usr/bin/env bash
echo "BASE_REGISTRY=${BASE_REGISTRY-<unset>}" >> "$STUB_ENV_FILE"
n=$(grep -c . "$STUB_ENV_FILE")
if [ "$n" -le 1 ]; then echo "net/http: TLS handshake timeout" >&2; exit 1; fi
echo "Container started"; exit 0
FLAKY
  chmod +x "$tmp/flaky.sh"
  : >"$tmp/e6"; STUB_ENV_FILE="$tmp/e6" \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/flaky.sh" up -d 2>/dev/null
  check "首次传输失败、换源后成功 ⇒ 0" 0 $?
  check "确实尝试了两次" 2 "$(attempts "$tmp/e6")"

  # 8) 2026-12-15：上游签名（429 / Central 404）的冷却重试与熔断
  : >"$tmp/e8"; STUB_ENV_FILE="$tmp/e8" STUB_MODE=maven429 \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "Central 429 缺省 ⇒ 3（不重试）" 3 $?
  check "Central 429 缺省只尝试 1 次" 1 "$(attempts "$tmp/e8")"

  rm -f "$tmp/brk"; : >"$tmp/e9"; STUB_ENV_FILE="$tmp/e9" STUB_MODE=maven429once \
    UPSTREAM_RATE_LIMIT_RETRIES=2 UPSTREAM_RATE_LIMIT_WAIT=0 UPSTREAM_RATE_LIMIT_BREAKER_FILE="$tmp/brk" \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d --build --wait 2>/dev/null
  check "429 一次后恢复 + 冷却重试=2 ⇒ 0" 0 $?
  check "429 冷却路径确实尝试了 2 次" 2 "$(attempts "$tmp/e9")"
  check "429 成功路径不落熔断标记" absent "$(present "$tmp/brk")"

  rm -f "$tmp/brk"; : >"$tmp/e10"; STUB_ENV_FILE="$tmp/e10" STUB_MODE=maven404 \
    UPSTREAM_RATE_LIMIT_RETRIES=2 UPSTREAM_RATE_LIMIT_WAIT=0 UPSTREAM_RATE_LIMIT_BREAKER_FILE="$tmp/brk" \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "持续 404 + 冷却重试=2 ⇒ 1（依赖类，不冒充限流）" 1 $?
  check "持续 404 确实尝试了 3 次" 3 "$(attempts "$tmp/e10")"
  check "404 耗尽落熔断标记" present "$(present "$tmp/brk")"

  # 9) 2026-12-18：换源重试后仍命中上游 429 / docker auth 429——必须冷却重试而不是 exit 2
  rm -f "$tmp/brk"; : >"$tmp/e11"; STUB_ENV_FILE="$tmp/e11" STUB_MODE=transportThen429once \
    UPSTREAM_RATE_LIMIT_RETRIES=2 UPSTREAM_RATE_LIMIT_WAIT=0 UPSTREAM_RATE_LIMIT_BREAKER_FILE="$tmp/brk" \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "换源后 429 一次即恢复 ⇒ 0" 0 $?
  check "换源后 429 冷却路径共 3 次（TLS + 换源 429 + 冷却成功）" 3 "$(attempts "$tmp/e11")"
  check "换源后 429 冷却成功不落熔断标记" absent "$(present "$tmp/brk")"

  rm -f "$tmp/brk"; : >"$tmp/e12"; STUB_ENV_FILE="$tmp/e12" STUB_MODE=transportThen429 \
    UPSTREAM_RATE_LIMIT_RETRIES=2 UPSTREAM_RATE_LIMIT_WAIT=0 UPSTREAM_RATE_LIMIT_BREAKER_FILE="$tmp/brk" \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "换源后持续 429 + 冷却=2 ⇒ 3" 3 $?
  check "换源后持续 429 共 4 次（TLS + 换源 + 2 冷却）" 4 "$(attempts "$tmp/e12")"
  check "持续 429 耗尽落熔断标记" present "$(present "$tmp/brk")"

  rm -f "$tmp/brk"; : >"$tmp/e13"; STUB_ENV_FILE="$tmp/e13" STUB_MODE=transportThenAuth429once \
    UPSTREAM_RATE_LIMIT_RETRIES=2 UPSTREAM_RATE_LIMIT_WAIT=0 UPSTREAM_RATE_LIMIT_BREAKER_FILE="$tmp/brk" \
    BASE_REGISTRY=docker.m.daocloud.io bash "$0" "$tmp/stub.sh" up -d 2>/dev/null
  check "换源后 docker auth 429 一次即恢复 ⇒ 0" 0 $?
  check "docker auth 429 冷却路径共 3 次" 3 "$(attempts "$tmp/e13")"

  # 7) 无参数 ⇒ 64
  bash "$0" 2>/dev/null
  check "无参数 ⇒ 64（用法错误）" 64 $?

  return "$rc"
}

main "$@"
