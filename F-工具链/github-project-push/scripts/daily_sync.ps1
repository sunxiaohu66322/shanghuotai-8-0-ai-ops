#Requires -Version 7.0
<#
  github-project-push · daily_sync.ps1（每日自动版本化同步）
  ------------------------------------------------------------------
  作用：到点扫一遍登记表里所有已登记项目，源有改动就出一个新版本推上去；
        没改动 sync.ps1 自己会跳过，不会造空版本。
  为什么这样做（不另造摘要比对）：判「有没有改动」的逻辑已经在 sync.ps1 第 7~8 步里，
        这里再自算一套摘要只会多一个会漂移的真源。这里只负责「到点触发 + 逐个串行 + 记账」。

  用法：
    daily_sync.ps1                 # 全部已登记项目（当天已成功过则跳过）
    daily_sync.ps1 -Project xxx    # 只跑一个
    daily_sync.ps1 -CheckOnly      # 只做前置检查（gh 登录态 / 脚本齐备 / 登记表可读），不跑同步
    daily_sync.ps1 -Force          # 忽略「当天已跑过」的短路

  退出码：0 = 全部成功或无改动跳过 / 2 = 有项目失败 / 3 = 前置检查失败（gh 未登录等）
  日志：<skill>\logs\daily-YYYYMMDD.log（人读）· daily-YYYYMMDD.jsonl（机读）
#>
[CmdletBinding()]
param(
  [string]$Project = '',
  [switch]$CheckOnly,
  [switch]$Force
)

$ErrorActionPreference = 'Stop'
$skillDir = Split-Path -Parent $PSScriptRoot
$syncScript = Join-Path $skillDir 'scripts\sync.ps1'
$registry = Join-Path $skillDir 'registry.json'
$logDir = Join-Path $skillDir 'logs'
$today = Get-Date -Format 'yyyyMMdd'
$logFile = Join-Path $logDir "daily-$today.log"
$evFile = Join-Path $logDir "daily-$today.jsonl"
$stateFile = Join-Path $logDir 'daily-state.json'

New-Item -ItemType Directory -Path $logDir -Force | Out-Null

function Log($msg) {
  $line = "[{0}] {1}" -f (Get-Date -Format 'yyyy-MM-dd HH:mm:ss'), $msg
  Write-Host $line
  Add-Content -LiteralPath $logFile -Value $line -Encoding utf8
}
function LogEvent($obj) {
  try { Add-Content -LiteralPath $evFile -Value ($obj | ConvertTo-Json -Compress) -Encoding utf8 } catch {}
}

Log '=== 每日自动同步开始 ==='
LogEvent @{ ev = 'start'; ts = (Get-Date).ToString('o'); pid = $PID; project = $Project }

# ---------- 1. 前置检查 ----------
$rc = 0
if (-not (Test-Path -LiteralPath $syncScript)) { Log "缺 sync.ps1：$syncScript"; LogEvent @{ ev='fail'; reason='no_sync_script' }; exit 3 }
if (-not (Test-Path -LiteralPath $registry)) { Log "缺登记表：$registry"; LogEvent @{ ev='fail'; reason='no_registry' }; exit 3 }

# 登录态检查带重试：2026-11-29 实测 gh auth status 会偶发误报 "token in keyring is invalid"
# （同一分钟内连打 3 次全 OK、同一 token 直接打 /user 也 200）。每天只跑一次的任务，
# 一次误报等于这一天白跑，所以重试 3 次、间隔 5 秒；三次都失败才判真未登录。
$auth = ''
for ($i = 1; $i -le 3; $i++) {
  $auth = (& gh auth status 2>&1 | Out-String)
  if ($LASTEXITCODE -eq 0 -and $auth -match 'Logged in' -and $auth -notmatch 'invalid') { break }
  if ($i -lt 3) { Log "登录态检查未通过（第 $i 次），5 秒后重试"; Start-Sleep -Seconds 5 }
}
if ($auth -notmatch 'Logged in' -or $auth -match 'invalid') {
  Log '前置失败：gh 未登录或令牌失效（去知识库《GitHub Token 总表.md》取有效 token，再 gh auth login --with-token）'
  LogEvent @{ ev = 'fail'; reason = 'gh_auth_invalid'; detail = ($auth -replace '\s+', ' ').Trim().Substring(0, [Math]::Min(200, ($auth -replace '\s+',' ').Trim().Length)) }
  exit 3
}
Log '前置 PASS：gh 已登录'

$reg = Get-Content -LiteralPath $registry -Raw -Encoding UTF8 | ConvertFrom-Json
$keys = @($reg.projects.PSObject.Properties.Name)
if ($Project) {
  if ($keys -notcontains $Project) { Log "未登记项目：$Project（现有：$($keys -join ', ')）"; exit 3 }
  $keys = @($Project)
}
Log "待处理项目：$($keys -join ', ')"

if ($CheckOnly) { Log 'CheckOnly：前置检查全部通过，不执行同步'; exit 0 }

# ---------- 2. 当天已跑过的跳过（避免同一天多次推送） ----------
$state = @{}
if (Test-Path -LiteralPath $stateFile) {
  try { $state = (Get-Content -LiteralPath $stateFile -Raw -Encoding UTF8 | ConvertFrom-Json).PSObject.Properties | ForEach-Object { @{ $_.Name = $_.Value } } | ForEach-Object { $_ } } catch { $state = @{} }
  $flat = @{}
  foreach ($h in $state) { foreach ($k in $h.Keys) { $flat[$k] = $h[$k] } }
  $state = $flat
}

# ---------- 3. 逐个项目串行跑 ----------
$results = @()
foreach ($k in $keys) {
  if (-not $Force -and $state[$k] -eq $today) {
    Log "[$k] 今天已经同步过一次（$($state[$k])），跳过（-Force 可强制）"
    $results += [pscustomobject]@{ project = $k; state = 'skipped_today' }
    continue
  }
  Log "[$k] 开始同步…"
  $sw = [Diagnostics.Stopwatch]::StartNew()
  $out = @()
  $code = 0
  try {
    $out = @(& pwsh -NoProfile -ExecutionPolicy Bypass -File $syncScript -Project $k -Note "每日自动同步 $(Get-Date -Format 'yyyy-MM-dd')" 2>&1)
    $code = $LASTEXITCODE
  } catch {
    $out = @("$($_.Exception.Message)")
    $code = 99
  }
  $sw.Stop()
  $text = ($out | Out-String)
  # 取最后一段 JSON 回执。**必须是括号平衡提取**：sync.ps1 的回执是 ConvertTo-Json
  # 的多行美化输出，按「单行以 { 开头」去抓只能拿到第一行的 '{'，于是每次都误判成失败。
  $receipt = $null
  try {
    $end = $text.LastIndexOf('}')
    if ($end -ge 0) {
      $depth = 0
      for ($i = $end; $i -ge 0; $i--) {
        $ch = $text[$i]
        if ($ch -eq '}') { $depth++ }
        elseif ($ch -eq '{') { $depth--; if ($depth -eq 0) { $receipt = $text.Substring($i, $end - $i + 1) | ConvertFrom-Json; break } }
      }
    }
  } catch { $receipt = $null }
  $tag = if ($receipt) { $receipt.tag } else { '' }
  $skipped = if ($receipt) { [bool]$receipt.skipped } else { $false }
  $okFlag = if ($receipt) { [bool]$receipt.ok } else { $false }

  if ($code -eq 0 -and $receipt -and ($okFlag -or $skipped)) {
    if ($skipped) {
      Log "[$k] 无实质改动 → 跳过（$([int]$sw.Elapsed.TotalSeconds)s）"
      $results += [pscustomobject]@{ project = $k; state = 'no_change'; tag = $tag }
    } else {
      Log "[$k] 成功 $tag（$([int]$sw.Elapsed.TotalSeconds)s）"
      $results += [pscustomobject]@{ project = $k; state = 'ok'; tag = $tag }
      $state[$k] = $today
    }
    LogEvent @{ ev = 'sync'; project = $k; state = if ($skipped) { 'no_change' } else { 'ok' }; tag = $tag; sec = [int]$sw.Elapsed.TotalSeconds }
  } else {
    $rc = 2
    $reason = ($text -split "`n" | Where-Object { $_ -match 'ABORT|Fail|失败|error|错误|denied|not logged|未登录' } | Select-Object -First 2) -join ' | '
    if (-not $reason) { $reason = ($text.Trim() -split "`n" | Select-Object -Last 3) -join ' | ' }
    Log "[$k] 失败（exit=$code）：$reason"
    $results += [pscustomobject]@{ project = $k; state = 'fail'; tag = $tag; reason = $reason }
    LogEvent @{ ev = 'sync'; project = $k; state = 'fail'; code = $code; reason = $reason; sec = [int]$sw.Elapsed.TotalSeconds }
  }
}

# ---------- 4. 落状态 ----------
try {
  $obj = [ordered]@{}
  foreach ($k in $state.Keys) { $obj[$k] = $state[$k] }
  $obj | ConvertTo-Json | Set-Content -LiteralPath $stateFile -Encoding utf8
} catch {}

$okCount = @($results | Where-Object { $_.state -eq 'ok' }).Count
$noChange = @($results | Where-Object { $_.state -eq 'no_change' }).Count
$failCount = @($results | Where-Object { $_.state -eq 'fail' }).Count
Log "=== 结束：成功 $okCount · 无改动 $noChange · 失败 $failCount ==="
LogEvent @{ ev = 'end'; ok = $okCount; no_change = $noChange; fail = $failCount }
exit $(if ($failCount -gt 0) { 2 } else { 0 })
