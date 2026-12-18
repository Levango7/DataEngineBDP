#!/usr/bin/env bash
# 在 CI runner 上安装指定版本的 Apache Maven，并加到后续步骤的 PATH。
#
# 为什么要有这个脚本（替代第三方 action `stCarolas/setup-maven@v5`）：
#   该 action 只对发行包做**一次** GET。2026-12-12 main `61f1e7ae` 的 CI run 48961755248、
#   `Java Lint (Checkstyle+SpotBugs+PMD)`（job 150592336878）第 4 步原文：
#     downloading https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/3.9.9/apache-maven-3.9.9-bin.tar.gz
#     ##[error]Unexpected HTTP response: 429
#   ⇒ 一行 Java 检查都没跑，job 直接红；同型 403 见台账 #86 行（job 119102412523）。
#   `Java Build & Test`（required）与 SonarQube 用的是同一个 action ⇒ required 检查会被一次
#   零重试的发行包下载打掉。这正是台账 #86 行留的「待裁的第三条腿」。
#
# 本脚本做三件事：
#   1. 重试：只对**瞬时**错误重试（超时与 HTTP 408/429/500/502/503/504，curl 的默认重试语义）；
#      404/403 属确定性应答，不重试、直接换下一个源。
#   2. 双源：先 Maven Central（与原 action 同址），失败再 Apache 官方归档 archive.apache.org；
#      两个源出的是同一份 Apache 官方发行包。
#   3. 校验：sha512 必须等于仓内登记值才解压安装；**校验和不符立即终止**——不换源、不安装
#      （校验和不符是篡改或损坏的信号，静默换源会把这条信号吃掉）。
#
# 用法：
#   bash scripts/setup-maven.sh [版本]        安装（缺省 3.9.9），把 <安装目录>/bin 追加到 $GITHUB_PATH
#   bash scripts/setup-maven.sh --self-test   自测：桩 HTTP 服务 + 假发行包，不联网、不装真 Maven
#
# 退出码：0 已安装（或复用了已装好的同一版本）/ 1 下载失败或校验和不符 / 64 用法错误
#
# 环境变量（均有缺省，平时不需要设）：
#   MAVEN_SETUP_SHA512      该版本的 sha512（未登记的版本必须显式给；自测也走这里）
#   MAVEN_DIST_URLS         覆盖下载源列表（空格分隔，按序尝试；自测用）
#   MAVEN_INSTALL_ROOT      安装根目录，缺省 $RUNNER_TEMP（再缺省取 $TMPDIR / /tmp）
#   CURL_RETRY / CURL_RETRY_DELAY / CURL_RETRY_MAX_TIME / CURL_CONNECT_TIMEOUT / CURL_MAX_TIME
#                           curl 参数，缺省 12 次 / 15 秒 / 300 秒 / 15 秒 / 300 秒（自测调小）
set -euo pipefail

CURL_RETRY="${CURL_RETRY:-12}"
CURL_RETRY_DELAY="${CURL_RETRY_DELAY:-15}"
CURL_RETRY_MAX_TIME="${CURL_RETRY_MAX_TIME:-300}"
CURL_CONNECT_TIMEOUT="${CURL_CONNECT_TIMEOUT:-15}"
CURL_MAX_TIME="${CURL_MAX_TIME:-300}"

log() { echo "[setup-maven] $*"; }

usage() {
  echo "用法：$0 [版本]（缺省 3.9.9）｜$0 --self-test" >&2
  exit 64
}

# 仓内登记的发行包 sha512（来源：archive.apache.org 与 repo.maven.apache.org 两处 .sha512 逐字相同，
# 并与 2026-12-13 本机下载后实算一致）。未登记的版本必须经 MAVEN_SETUP_SHA512 显式给出。
known_sha512() {
  case "$1" in
    3.9.9)
      echo "a555254d6b53d267965a3404ecb14e53c3827c09c3b94b5678835887ab404556bfaf78dcfe03ba76fa2508649dca8531c74bca4d5846513522404d48e8c4ac8b" ;;
    *)
      return 1 ;;
  esac
}

default_sources() {  # <版本>
  local v="$1"
  echo "https://repo.maven.apache.org/maven2/org/apache/maven/apache-maven/${v}/apache-maven-${v}-bin.tar.gz"
  echo "https://archive.apache.org/dist/maven/maven-3/${v}/binaries/apache-maven-${v}-bin.tar.gz"
}

sha512_of() {  # <文件>
  if command -v sha512sum >/dev/null 2>&1; then sha512sum "$1" | awk '{print $1}'
  elif command -v shasum >/dev/null 2>&1; then shasum -a 512 "$1" | awk '{print $1}'
  elif command -v openssl >/dev/null 2>&1; then openssl dgst -sha512 "$1" | awk '{print $NF}'
  else
    echo "::error::找不到 sha512sum / shasum / openssl，无法校验发行包" >&2
    return 1
  fi
}

fetch() {  # <url> <目标文件>
  local rc=0
  # 不加 --retry-all-errors：404/403 不该被重试（那是确定性的「没有/不给」，换源才有意义）
  curl --fail --location --silent --show-error \
    --connect-timeout "$CURL_CONNECT_TIMEOUT" --max-time "$CURL_MAX_TIME" \
    --retry "$CURL_RETRY" --retry-delay "$CURL_RETRY_DELAY" --retry-max-time "$CURL_RETRY_MAX_TIME" \
    --output "$2" "$1" 2>&1 || rc=$?
  return "$rc"
}

install_maven() {  # <版本>
  local version="$1"
  local expected archive work install_dir extracted url sum
  local -a src_array=()
  expected="${MAVEN_SETUP_SHA512:-}"
  if [ -z "$expected" ]; then
    expected="$(known_sha512 "$version" || true)"
  fi
  if [ -z "$expected" ]; then
    echo "::error::版本 $version 的 sha512 未登记：请在 known_sha512 里补登（附来源），或经 MAVEN_SETUP_SHA512 显式给出" >&2
    return 64
  fi
  if [ -n "${MAVEN_DIST_URLS:-}" ]; then
    # shellcheck disable=SC2206  # 源列表按空白切分是本变量的契约
    src_array=($MAVEN_DIST_URLS)
  else
    mapfile -t src_array < <(default_sources "$version")
  fi
  if [ "${#src_array[@]}" -eq 0 ]; then
    echo "::error::下载源列表为空（MAVEN_DIST_URLS）" >&2
    return 64
  fi
  local root="${MAVEN_INSTALL_ROOT:-${RUNNER_TEMP:-${TMPDIR:-/tmp}}}"
  mkdir -p "$root"
  install_dir="$root/apache-maven-$version"
  if [ -x "$install_dir/bin/mvn" ]; then
    log "已有同版本安装，复用：$install_dir"
  else
    work="$(mktemp -d "$root/maven-setup.XXXXXX")"
    # RETURN trap 是全局的：必须自我清除，否则外层函数返回时会再触发一次，
    # 那时 $work 已出域，set -u 会把一次成功的安装判成失败（自测首跑实测）。
    trap 'rm -rf "$work"; trap - RETURN' RETURN
    archive="$work/apache-maven-$version-bin.tar.gz"
    local ok=0
    for url in "${src_array[@]}"; do
      log "下载 $url"
      rm -f "$archive"
      if fetch "$url" "$archive"; then
        sum="$(sha512_of "$archive")"
        if [ "$sum" != "$expected" ]; then
          echo "::error::发行包校验和不符（来源 $url）：期望 ${expected:0:16}…，实得 ${sum:0:16}… ⇒ 疑似损坏或篡改，终止安装且不换源" >&2
          return 1
        fi
        log "校验和一致（sha512 ${sum:0:16}…）"
        ok=1
        break
      fi
      log "上一个源下载失败，尝试下一个源"
    done
    if [ "$ok" -ne 1 ]; then
      echo "::error::Maven $version 发行包在 ${#src_array[@]} 个源上均下载失败（最后一个源：$url）⇒ 基础设施/网络类，处置是重跑" >&2
      return 1
    fi
    tar -xzf "$archive" -C "$work"
    extracted="$work/apache-maven-$version"
    if [ ! -x "$extracted/bin/mvn" ]; then
      echo "::error::发行包解压后没有 bin/mvn：$extracted" >&2
      return 1
    fi
    rm -rf "$install_dir"
    mv "$extracted" "$install_dir"
  fi
  if [ -n "${GITHUB_PATH:-}" ]; then
    echo "$install_dir/bin" >> "$GITHUB_PATH"
  fi
  if [ -n "${GITHUB_ENV:-}" ]; then
    echo "MAVEN_HOME=$install_dir" >> "$GITHUB_ENV"
  fi
  if [ -n "${GITHUB_OUTPUT:-}" ]; then
    echo "maven-home=$install_dir" >> "$GITHUB_OUTPUT"
  fi
  log "已安装 Maven $version：$install_dir"
  "$install_dir/bin/mvn" -v 2>&1 | head -n 3 || echo "::warning::mvn -v 未能执行（JAVA_HOME 是否已就绪？后续步骤会给出真实结论）"
}

# 桩 HTTP 服务（仅自测用，只监听 127.0.0.1）。按路径首段分派：
#   /flaky/<文件>   前 2 次回 429，之后出 <根目录>/ok/<文件>
#   /ok/<文件>      出 <根目录>/ok/<文件>
#   /always404/…    恒 404（确定性应答，不应被重试）
#   /always429/…    恒 429
#   /badsum/<文件>  出一段内容不对的字节（校验和必然不符）
# 每个请求追加一行到 <命中日志>；实际监听端口写入 <端口文件>。
self_test() {
  local tmp root stub_pid="" rc=0 got run_out good_sum
  tmp="$(mktemp -d "${TMPDIR:-/tmp}/setup-maven-selftest.XXXXXX")"
  # 同上：一次性 RETURN trap（清桩进程 + 清临时目录）。
  trap 'kill "$stub_pid" 2>/dev/null || true; rm -rf "$tmp"; trap - RETURN' RETURN
  root="$tmp/root"
  mkdir -p "$root/ok/apache-maven-9.9.9/bin" "$root/badsum"
  printf '#!/usr/bin/env bash\necho "Apache Maven 9.9.9 (self-test stub)"\n' > "$root/ok/apache-maven-9.9.9/bin/mvn"
  chmod +x "$root/ok/apache-maven-9.9.9/bin/mvn"
  tar -czf "$root/ok/apache-maven-9.9.9-bin.tar.gz" -C "$root/ok" apache-maven-9.9.9
  printf 'this is not the maven distribution\n' > "$root/badsum/apache-maven-9.9.9-bin.tar.gz"
  good_sum="$(sha512_of "$root/ok/apache-maven-9.9.9-bin.tar.gz")"

  cat > "$tmp/stub.py" <<'PY'
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(sys.argv[1]).resolve()
PORT_FILE = Path(sys.argv[2])
HIT_LOG = Path(sys.argv[3])
STATE = {"flaky": 0}


def build():
    class H(BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, fmt, *args):
            pass

        def serve(self, head):
            mode, _, name = self.path.lstrip("/").partition("/")
            with HIT_LOG.open("a", encoding="utf-8") as fh:
                fh.write("%s %d\n" % (mode, round(time.time() * 1000)))
            body = b""
            if mode == "flaky":
                STATE["flaky"] += 1
                code = 429 if STATE["flaky"] <= 2 else 200
                body = (ROOT / "ok" / name).read_bytes() if code == 200 else b"slow down\n"
            elif mode == "ok":
                code = 200
                body = (ROOT / "ok" / name).read_bytes()
            elif mode == "always404":
                code = 404
            elif mode == "always429":
                code = 429
                body = b"slow down\n"
            elif mode == "badsum":
                code = 200
                body = (ROOT / "badsum" / name).read_bytes()
            else:
                code = 404
            self.send_response(code)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if not head:
                self.wfile.write(body)

        def do_GET(self):
            self.serve(False)

        def do_HEAD(self):
            self.serve(True)

        def handle_one_request(self):
            # curl 放弃重试后会直接关连接；Windows 上服务端读下一行请求得到的是
            # ConnectionResetError 而不是空行（Linux 是空行）。只关连接，不刷栈。
            try:
                super().handle_one_request()
            except (ConnectionResetError, ConnectionAbortedError, BrokenPipeError):
                self.close_connection = True

    return H


srv = ThreadingHTTPServer(("127.0.0.1", 0), build())
PORT_FILE.write_text(str(srv.server_address[1]), encoding="utf-8")
try:
    srv.serve_forever()
except KeyboardInterrupt:
    pass
PY

  local hit_log="$tmp/hits.log" port_file="$tmp/port"
  : > "$hit_log"
  python3 "$tmp/stub.py" "$root" "$port_file" "$hit_log" &
  stub_pid=$!
  local waited=0
  while [ ! -s "$port_file" ] && [ "$waited" -lt 50 ]; do
    sleep 0.1
    waited=$((waited + 1))
  done
  if [ ! -s "$port_file" ]; then
    echo "  [FAIL] 桩 HTTP 服务没有起来（python3 是否可用？）" >&2
    return 1
  fi
  local base
  base="http://127.0.0.1:$(cat "$port_file")"

  local RUN_INST RUN_GPATH
  local run_out
  run_case() {  # <用例名> <安装根> <期望退码> <源列表> [sha512 覆盖]
    local name="$1" inst="$2" want="$3" urls="$4" sum_override="${5:-$good_sum}" got
    local gpath="$tmp/path-$name" genv="$tmp/env-$name"
    mkdir -p "$inst"
    : > "$gpath"; : > "$genv"; : > "$hit_log"
    got=0
    run_out="$(env "MAVEN_SETUP_SHA512=$sum_override" \
      "CURL_RETRY=6" "CURL_RETRY_DELAY=1" "CURL_RETRY_MAX_TIME=40" \
      "CURL_CONNECT_TIMEOUT=5" "CURL_MAX_TIME=20" \
      "MAVEN_DIST_URLS=$urls" "MAVEN_INSTALL_ROOT=$inst" \
      "GITHUB_PATH=$gpath" "GITHUB_ENV=$genv" "GITHUB_OUTPUT=$tmp/out-$name" \
      bash "$0" 9.9.9 2>&1)" || got=$?
    RUN_INST="$inst"; RUN_GPATH="$gpath"
    if [ "$got" -eq "$want" ]; then
      echo "  [PASS] $name（退码 $got）"
    else
      echo "  [FAIL] $name 期望退码 $want，实为 $got" >&2
      echo "      ${run_out//$'\n'/$'\n'      }" >&2
      rc=1
    fi
  }
  check() {  # <断言名> <条件命令…>
    local name="$1"; shift
    if "$@"; then
      echo "  [PASS] $name"
    else
      echo "  [FAIL] $name" >&2
      rc=1
    fi
  }
  has() { echo "$run_out" | grep -q "$1"; }
  hits_of() { [ "$(grep -c "^$1 " "$hit_log")" -eq "$2" ]; }

  echo "SELFTEST（桩 HTTP 服务 + 假发行包 9.9.9，不联网、不装真 Maven）"
  local f="$base/flaky/apache-maven-9.9.9-bin.tar.gz" o="$base/ok/apache-maven-9.9.9-bin.tar.gz"

  run_case "主源 429 两次后恢复 ⇒ 重试到位并安装成功" "$tmp/i-a" 0 "$f $o"
  check "主源恰被请求 3 次（前两次 429、第三次成功）" hits_of flaky 3
  check "没有落到备源" hits_of ok 0
  check "安装目录有可执行的 bin/mvn" test -x "$RUN_INST/apache-maven-9.9.9/bin/mvn"
  check "GITHUB_PATH 指向安装目录的 bin" grep -q "apache-maven-9.9.9/bin$" "$RUN_GPATH"
  check "安装前做了 sha512 校验" has "校验和一致"

  run_case "主源恒 404 ⇒ 不重试、换 Apache 归档源成功" "$tmp/i-b" 0 "$base/always404/apache-maven-9.9.9-bin.tar.gz $o"
  check "404 只请求 1 次（确定性应答不重试）" hits_of always404 1
  check "备源恰被请求 1 次" hits_of ok 1
  check "备源安装成功" test -x "$RUN_INST/apache-maven-9.9.9/bin/mvn"

  run_case "校验和不符 ⇒ 终止（不换源、不安装）" "$tmp/i-c" 1 "$base/badsum/apache-maven-9.9.9-bin.tar.gz $o"
  check "未安装" test ! -e "$RUN_INST/apache-maven-9.9.9"
  check "文案点明校验和不符" has "校验和不符"
  check "没有换到备源" hits_of ok 0

  run_case "全部源恒 429 ⇒ 重试耗尽后判下载失败" "$tmp/i-d" 1 "$base/always429/apache-maven-9.9.9-bin.tar.gz"
  check "文案点明「均下载失败」而非「校验和」" has "均下载失败"
  check "确实做了多次重试（请求数 > 1）" test "$(grep -c '^always429 ' "$hit_log")" -gt 1

  run_case "重复安装同一版本 ⇒ 复用（退码 0）" "$tmp/i-a" 0 "$f $o"
  check "第二次安装走复用分支（未再请求网络）" has "复用"
  check "复用分支零网络请求" test "$(grep -c . "$hit_log")" -eq 0

  # 未登记版本且未显式给 sha512 ⇒ 用法错误（防止「换个版本号就静默跳过校验」）
  got=0
  run_out="$(env "MAVEN_INSTALL_ROOT=$tmp/i-e" bash "$0" 3.9.30 2>&1)" || got=$?
  check "未登记版本且未给 sha512 ⇒ 退 64" test "$got" -eq 64
  check "文案点明 sha512 未登记" has "未登记"

  # 过程文件不残留：失败路径（校验和不符）走 RETURN trap 清理临时目录，必须真的清掉了
  check "各安装根下没有残留的 maven-setup.* 临时目录" \
    test "$(find "$tmp" -maxdepth 2 -name 'maven-setup.*' 2>/dev/null | wc -l)" -eq 0

  if [ "$rc" -eq 0 ]; then
    echo "SELFTEST 全部通过"
  else
    echo "SELFTEST 存在失败项" >&2
  fi
  return "$rc"
}

main() {
  if [ "${1:-}" = "--self-test" ]; then
    self_test
    return $?
  fi
  if [ "$#" -gt 1 ]; then
    usage
  fi
  local version="${1:-3.9.9}"
  case "$version" in
    [0-9].[0-9].[0-9]|[0-9].[0-9].[0-9][0-9]) ;;
    *) usage ;;
  esac
  install_maven "$version"
}

main "$@"
