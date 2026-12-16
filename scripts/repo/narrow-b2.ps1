# narrow-b2.ps1 -- B2 资产收窄（原生 PowerShell，不需要 WSL/bash）
#
# 只做"移动"，不删数据：
#   platform/<name>            -> design/planned/platform-<name>/
#   design/deploy/charts/<ch>  -> design/planned/charts-<ch>/
# 还原：把目录反向移回即可。
#
# 用法：
#   # 1) 预览（默认，不动任何文件）
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\repo\narrow-b2.ps1
#
#   # 2) 只做 karmada（B2-b）
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\repo\narrow-b2.ps1 -Stage b -Apply
#
#   # 3) 做某个骨架组件（B2-c，建议一次 1-2 个）
#   powershell -NoProfile -ExecutionPolicy Bypass -File scripts\repo\narrow-b2.ps1 -Stage c -Components ml-platform,llmops -Apply
#
# 注意：本脚本不改 workflow / docker-compose。
# 那些点名引用必须按 docs/ledger/B2-NARROWING-PLAN.md §2.2 逐条人工处理，否则 CI 会红。

param(
  [ValidateSet("all", "b", "c")] [string] $Stage = "all",
  [string[]] $Components = @(),
  [switch] $Apply
)

$ErrorActionPreference = "Stop"
$repo  = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)   # scripts/repo -> repo root
$nexus = Split-Path -Parent $repo
$planned = Join-Path $repo "design\planned"
$charts  = Join-Path $repo "design\deploy\charts"

if (-not (Test-Path $repo)) { Write-Error "仓库根目录不存在: $repo"; exit 2 }
Write-Host "仓库: $repo"
Write-Host ("模式: " + $(if ($Apply) { "APPLY（真移动）" } else { "DRY-RUN（只列）" }))
Write-Host ""

# karmada 全家（B2-b）
$karmadaPlatform = @("karmada")
$karmadaCharts   = @("karmada-api", "failover-api", "failover-engine", "federated-query", "karmada-controlplane")

# 9 个骨架（B2-c）；industry-templates 引用最多，建议最后做
$skeletonPlatform = @(
  "ml-platform", "llmops", "llm-gateway", "vector-engine", "master-data",
  "data-standard", "open-api-catalog", "nl2sql", "knowledge-engine", "industry-templates"
)

function Move-Plan([string] $src, [string] $dst) {
  $name = Split-Path -Leaf $src
  if (-not (Test-Path -LiteralPath $src)) {
    Write-Host ("  SKIP 不存在: " + $name)
    return 0
  }
  if (Test-Path -LiteralPath $dst) {
    Write-Host ("  SKIP 目标已存在: " + $dst)
    return 0
  }
  if ($Apply) {
    Move-Item -LiteralPath $src -Destination $dst
    Write-Host ("  MOVED  " + $name + " -> " + $dst)
  } else {
    Write-Host ("  WOULD  " + $name + " -> " + $dst)
  }
  return 1
}

$plannedCount = 0

if ($Stage -in @("all", "b")) {
  Write-Host "=== B2-b: karmada ==="
  foreach ($c in $karmadaPlatform) {
    $plannedCount += Move-Plan (Join-Path $repo "platform\$c") (Join-Path $planned "platform-$c")
  }
  foreach ($ch in $karmadaCharts) {
    $plannedCount += Move-Plan (Join-Path $charts $ch) (Join-Path $planned "charts-$ch")
  }
  Write-Host ""
  Write-Host "  后续必须手工处理（否则 CI 红）："
  Write-Host "   - tests/integration/docker-compose.yml : 删除 4 个 karmada-extra 服务与 profile"
  Write-Host "   - tests/integration/test_karmada_services.py : 删除"
  Write-Host "   - .github/workflows/ci.yml : Integration Test 去掉 --profile karmada-extra"
  Write-Host "   - docs/karmada-federation.md : 标注已退役"
  Write-Host ""
}

if ($Stage -in @("all", "c")) {
  $targets = @()
  if ($Components.Count -gt 0) { $targets = $Components } else { $targets = $skeletonPlatform }
  Write-Host ("=== B2-c: 骨架组件 (" + $targets.Count + " 个) ===")
  if ($Components.Count -eq 0 -and -not $Apply) {
    Write-Host "  提示：未指定 -Components 时只预览全部；执行时请一次 1-2 个。"
  }
  foreach ($c in $targets) {
    $plannedCount += Move-Plan (Join-Path $repo "platform\$c") (Join-Path $planned "platform-$c")
    if (Test-Path -LiteralPath (Join-Path $charts $c)) {
      $plannedCount += Move-Plan (Join-Path $charts $c) (Join-Path $planned "charts-$c")
    }
  }
  Write-Host ""
  Write-Host "  后续必须手工处理（逐个组件）："
  Write-Host "   1) tests/integration/docker-compose.yml 中该服务的定义"
  Write-Host "   2) 引用它的 workflow 点名（见 B2-NARROWING-PLAN.md §2.2）"
  Write-Host "   3) ci.yml / it-k3s.yml 的 chart roots 列表"
  Write-Host "   4) umbrella 的 requirements/values 条目"
  Write-Host "   5) STATUS.yaml 的 state 与 evidence"
  Write-Host ""
}

Write-Host ("合计 " + $plannedCount + " 项" + $(if ($Apply) { " 已移动" } else { " 待移动" }))
if (-not $Apply) {
  Write-Host "确认无误后加 -Apply 执行。"
}
Write-Host "还原示例：Move-Item 'design\planned\platform-karmada' 'platform\karmada'"