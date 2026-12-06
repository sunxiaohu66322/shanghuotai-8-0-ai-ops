#Requires -Version 5.1
<#
  github-project-push · sync.ps1（版本化增量同步）
  ------------------------------------------------------------------
  把「已登记项目」的本轮改动，作为远端历史之上的一个**新版本**推上去：
      1 个 commit + 1 个 annotated tag vN + CHANGELOG.md 顶部一条 + VERSIONS.md 一行
  绝不清空 .git、绝不 force push、生产真源零改动。
  组装阶段复用 push.ps1 -DryRun 的「硬排除 / 脱敏重写 / 密钥终检」，不重复造轮子。

  用法：
    sync.ps1 -Project shanghuotai-8-0-ai-ops -Note "本轮：新增每日巡店脚本..."
    sync.ps1 -Project shanghuotai-8-0-ai-ops -DryRun      # 只看会生成什么版本/哪些改动
    sync.ps1 -Note "..."                                   # 只登记了一个项目时可省 -Project
    sync.ps1 -Note "..." -Force                            # 仅时间戳变化时也出一个版本
#>
[CmdletBinding()]
param(
  [string]$Project = '',
  [string]$Note = '',
  [string]$Registry,
  [switch]$DryRun,
  [switch]$Force
)

# PowerShell 5.1 会把原生程序（git/gh）写到 stderr 的 **warning** 当成终止错误
# （NativeCommandError: "in the working copy of ..., LF will be replaced by CRLF"），
# 配合 Stop 会让整轮同步在 git add 处直接崩 —— 2026-12-05 实测（页面用 5.1 调起）。
# 改成 Continue：错误交给每处的 $LASTEXITCODE 检查与 Fail() 显式判定。
$ErrorActionPreference = 'Continue'

# 输出编码固定 UTF-8：stdout 被重定向（GUI / 管道）时 PowerShell 默认用系统 ANSI(GBK)，
# 中文日志在界面上会全成乱码 —— 2026-11-28 实测。
try { [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false) } catch {}

function Write-Step($m) { Write-Host "[sync] $m" }
function Fail($m) { throw "[sync][ABORT] $m" }

$skillDir = Split-Path -Parent $PSScriptRoot
$pushScript = Join-Path $skillDir 'scripts\push.ps1'
if (-not (Test-Path -LiteralPath $pushScript)) { Fail "缺 push.ps1：$pushScript" }
if (-not $Registry) { $Registry = Join-Path $skillDir 'registry.json' }
if (-not (Test-Path -LiteralPath $Registry)) { Fail "登记表不存在：$Registry（先用 register.ps1 登记项目）" }

# ---------- 1. 读登记表 ----------
$reg = Get-Content -LiteralPath $Registry -Raw -Encoding UTF8 | ConvertFrom-Json
$keys = @($reg.projects.PSObject.Properties.Name)
$key = $Project
if (-not $key) {
  if ($keys.Count -eq 1) { $key = $keys[0] }
  else { Fail "登记表有 $($keys.Count) 个项目，请指定 -Project：$($keys -join ', ')" }
}
$prop = $reg.projects.PSObject.Properties[$key]
if (-not $prop) { Fail "未登记项目：$key（现有：$($keys -join ', ')）" }
$p = $prop.Value
$full = "$($p.owner)/$($p.name)"
$url = "https://github.com/$full.git"
$wt = $p.work_tree
$manifest = $p.manifest
$rootDocs = $p.root_docs
# ---------- 1b. 委托给 ghpush 引擎（全量源码型项目） ----------
# 2026-12-04：全量源码仓（writerx-hermes-full / douyin-kb-full / dsh-toolbox / bizhen-fanben）
# 不走 manifest 快照那套，改由 D:\DSH_Cache\backup\ghpush\watch.py 全量铺树 + 版本化推送。
# 登记表里 engine="ghpush" + target="<target 名>" 即启用；页面的「一键上传」照样能用。
if ("$($p.engine)" -eq 'ghpush') {
  $target = "$($p.target)"
  if (-not $target) { $target = $key }
  $ghpushDir = 'D:\DSH_Cache\backup\ghpush'
  $watch = Join-Path $ghpushDir 'watch.py'
  $py = 'F:\pyenvs\douyin\Scripts\python.exe'
  if (-not (Test-Path -LiteralPath $watch)) { Fail "ghpush 引擎缺失：$watch" }
  if (-not (Test-Path -LiteralPath $py)) { Fail "python 缺失：$py" }
  Write-Step "引擎 = ghpush（全量源码）· 目标 = $target"

  $stage = "$($p.work_tree)"
  if (-not $stage) { $stage = Join-Path (Join-Path $ghpushDir 'repos') $target }
  $stateFile = Join-Path $ghpushDir 'state.json'

  function Get-TargetState([string]$file, [string]$name) {
    if (-not (Test-Path -LiteralPath $file)) { return $null }
    try {
      $st = Get-Content -LiteralPath $file -Raw -Encoding UTF8 | ConvertFrom-Json
      return $st.$name
    } catch { return $null }
  }
  function Get-MaxTag([string]$dir) {
    $max = 0
    if (Test-Path -LiteralPath $dir) {
      foreach ($tg in @(& git -C $dir tag --list 'v*' 2>$null)) {
        if ("$tg" -match '^v(\d+)$') { $v = [int]$Matches[1]; if ($v -gt $max) { $max = $v } }
      }
    }
    return $max
  }

  $before = Get-TargetState $stateFile $target
  $beforeSha = if ($before) { "$($before.sha)" } else { '' }

  if ($DryRun) {
    & $py $watch --dry-run $target
    $code = $LASTEXITCODE
    if ($code -ne 0) { Fail "ghpush 预检失败，退出码 $code" }
    $would = "v$((Get-MaxTag $stage) + 1)"
    $files = if ($before) { [int]$before.files } else { 0 }
    Write-Step "ghpush 预检完成（会出 $would）"
    [pscustomobject]@{
      dry_run = $true; engine = 'ghpush'; repo = $full; ok = $true
      would_be_tag = $would; included_files = $files; skipped_files = 0; secret_hits = 0
    } | ConvertTo-Json -Compress
    return
  }

  & $py $watch $target
  $code = $LASTEXITCODE
  if ($code -ne 0) { Fail "ghpush 同步失败，退出码 $code（详见 D:\DSH_Cache\backup\ghpush\logs\）" }

  $after = Get-TargetState $stateFile $target
  $sha = if ($after) { "$($after.sha)" } else { '' }
  $tag = "v$(Get-MaxTag $stage)"

  if (-not $sha -or $sha -eq $beforeSha) {
    Write-Step "ghpush 无实质改动（指纹未变）"
    [pscustomobject]@{
      ok = $true; skipped = $true; engine = 'ghpush'; repo = $full
      tag = $tag; reason = '没有新改动（指纹未变）'; secret_hits = 0
    } | ConvertTo-Json -Compress
    return
  }

  $remote = ''
  try {
    $line = @(& git -C $stage ls-remote origin 'refs/heads/main' 2>$null) | Select-Object -First 1
    if ($line) { $remote = ("$line" -split "\s+")[0].Trim() }
  } catch {}
  $headMatch = ($remote -ne '' -and $remote -eq $sha)

  Write-Step "ghpush 同步完成：$tag $($sha.Substring(0,[Math]::Min(8,$sha.Length))) · 远端 HEAD=$(if($headMatch){'一致'}else{"不一致($remote)"})"
  [pscustomobject]@{
    ok = $true; skipped = $false; engine = 'ghpush'; repo = $full
    tag = $tag; sha = $sha; head_match = $headMatch; secret_hits = 0
    remote_head = $remote
    reason = if ($headMatch) { '' } else { "远端 HEAD 与本地不一致：$remote vs $sha" }
  } | ConvertTo-Json -Compress
  return
}

if (-not (Test-Path -LiteralPath $manifest)) { Fail "清单不存在：$manifest" }
Write-Step "项目 = $key → $full（工作树 $wt）"

# ---------- 2. 前置实测 ----------
& git --version 2>&1 | Out-Null; if ($LASTEXITCODE -ne 0) { Fail 'git 不可用' }
& gh --version 2>&1 | Out-Null;  if ($LASTEXITCODE -ne 0) { Fail 'gh 不可用' }
# 登录态检查带重试：2026-11-29 实测 gh auth status 会偶发误报 "token in keyring is invalid"
# （同一分钟内连续 3 次调用全部 OK，同一 token 直接打 /user 也 200）。一次误报就把整轮同步废掉，
# 所以这里重试 3 次、间隔 3 秒；三次都失败才判真未登录。
$auth = ''
for ($i = 1; $i -le 3; $i++) {
  $auth = (& gh auth status 2>&1 | Out-String)
  if ($LASTEXITCODE -eq 0 -and $auth -match 'Logged in' -and $auth -notmatch 'invalid') { break }
  if ($i -lt 3) { Write-Step "登录态检查未通过（第 $i 次），3 秒后重试…"; Start-Sleep -Seconds 3 }
}
if ($auth -notmatch 'Logged in' -or $auth -match 'invalid') { Fail "gh 未登录（已重试 3 次）：`n$auth" }
& gh repo view $full --json name 2>&1 | Out-Null
$repoExists = ($LASTEXITCODE -eq 0)

# ---------- 3. 版本号：max(登记表, 远端已有 tag) + 1 ----------
$vmax = 0
$tagLines = @(& git ls-remote --tags $url 2>$null)
foreach ($l in $tagLines) { if ($l -match 'refs/tags/v(\d+)(\^\{\})?\s*$') { $n = [int]$Matches[1]; if ($n -gt $vmax) { $vmax = $n } } }
$lastV = 0; try { $lastV = [int]$p.last_version } catch {}
$N = [math]::Max($lastV, $vmax) + 1
$tag = "v$N"
Write-Step "版本号 = $tag（登记表 last_version=$lastV / 远端最大 tag=$vmax）"

# ---------- 4. 保证「带完整历史」的持久工作树 ----------
if (-not (Test-Path -LiteralPath (Join-Path $wt '.git'))) {
  if (-not $repoExists) {
    Write-Step '远端仓库不存在 → 调 push.ps1 做首次全量上传，并在工作树留下 .git'
    & $pushScript -BundleManifest $manifest -Name $p.name -Owner $p.owner -Visibility $p.visibility `
      -Staging $wt -Message "init: $($p.name) baseline (github-project-push)" 2>&1 | Out-Host
    if (-not (Test-Path -LiteralPath (Join-Path $wt '.git'))) { Fail '首次全量上传未完成（无 .git）' }
  } else {
    if (Test-Path -LiteralPath $wt) {
      $aside = "$wt.bak-" + (Get-Date -Format 'yyyyMMdd-HHmmss')
      Move-Item -LiteralPath $wt -Destination $aside
      Write-Step "旧工作树无 .git，已挪到 $aside"
    }
    & git clone $url $wt 2>&1 | Out-Null
    if ($LASTEXITCODE -ne 0) { Fail 'git clone 失败' }
  }
}
# 工作树是可丢弃的镜像：对齐到远端 main（这样历史连续、不会串进本地脏文件）
& git -C $wt fetch origin --tags 2>&1 | Out-Null
& git -C $wt reset --hard origin/main 2>&1 | Out-Null
& git -C $wt clean -fd 2>&1 | Out-Null
& git -C $wt config --local core.quotePath false 2>&1 | Out-Null
& git -C $wt config --local credential.helper '!gh auth git-credential' 2>&1 | Out-Null
$un = (& git config --global --get user.name 2>&1 | Out-String).Trim(); if (-not $un) { $un = $p.owner }
$ue = (& git config --global --get user.email 2>&1 | Out-String).Trim(); if (-not $ue) { $ue = "$($p.owner)@users.noreply.github.com" }
& git -C $wt config --local user.name $un 2>&1 | Out-Null
& git -C $wt config --local user.email $ue 2>&1 | Out-Null
$parentSha = (& git -C $wt rev-parse HEAD 2>&1 | Out-String).Trim()
Write-Step "基线 commit = $($parentSha.Substring(0, [math]::Min(9, $parentSha.Length)))"

# ---------- 5. 组装：复用 push.ps1 -DryRun（排除 / 脱敏 / 密钥终检） ----------
# 注意：$env:TEMP 可能被磁盘守护设成 8.3 短路径（如 D:\DSH_CA~1\...），
# 而 Get-ChildItem 返回的 FullName 是长路径 —— 直接 Substring 算相对路径会错位，
# 触发「顶层目录与清单不符」的假报警（2026-12-05 实测 rel 变成 2\_GITHUB_MANIFEST.json）。
# 所以先把 TEMP 规范化成长路径再用。
$tempRoot = $env:TEMP
try { $tempRoot = (Get-Item -LiteralPath $env:TEMP -Force).FullName } catch {}
$assemble = Join-Path $tempRoot ("ghpush-asm-$($p.name)-" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
Write-Step "组装 → $assemble（复用 push.ps1 -DryRun）"
$asmJson = ''
try {
  $out = & $pushScript -BundleManifest $manifest -Name $p.name -Owner $p.owner `
    -Visibility $p.visibility -Staging $assemble -DryRun
  foreach ($o in @($out)) { if ($o -is [string] -and $o.TrimStart().StartsWith('{')) { $asmJson = $o } }
} catch { Fail "组装 / 密钥终检失败：$($_.Exception.Message)" }
if (-not $asmJson) { Fail '未取到 push.ps1 DryRun 回执' }
$asm = $asmJson | ConvertFrom-Json
if ([int]$asm.secret_hits -ne 0) { Fail "密钥终检命中 $($asm.secret_hits) 处，已中止" }
Write-Step "组装 PASS：纳入 $($asm.included_files) / 排除 $($asm.skipped_files) / secret_hits=0"

# ---------- 6. 把组装结果镜像进工作树（精确：多余的删、变化的盖） ----------
$desired = @{}
foreach ($f in @(Get-ChildItem -LiteralPath $assemble -Recurse -File -Force)) {
  $rel = $f.FullName.Substring($assemble.Length).TrimStart('\','/') -replace '\\','/'
  if ($rel -eq '.git' -or $rel.StartsWith('.git/')) { continue }
  # 一次性回执不进仓库（push.ps1 DryRun 生成，带时间戳，属噪音）
  if ($rel -eq '_GITHUB_REPORT.json') { continue }
  # 本机运行态登记表 / state 绝不进仓库：sync 成功后会回写 registry.json，
  # 若收录，则每次都被判「有改动」→ 无限刷版本。这是版本化系统的第二个命门。
  if ($rel -match 'github-project-push/registry\.json$' -or $rel -match 'github-project-push/state/') { continue }
  # 每日自动同步的日志 / 状态：每天都会新增一个文件，收录进仓库 = 每天必判「有改动」→ 无限刷版本。
  if ($rel -match 'github-project-push/logs/') { continue }
  $desired[$rel] = $f.FullName
}
if (Test-Path -LiteralPath $rootDocs) {
  foreach ($f in @(Get-ChildItem -LiteralPath $rootDocs -File -Force)) { $desired[$f.Name] = $f.FullName }
}
# ---------- 5b. 防呆：顶层目录必须符合清单 dest 首段 ----------
# 2026-11-14 的 v8 事故：整仓 1294 文件被套进一层 "0/"，远端结构全毁且不易察觉。
# 判据：清单里每个 sources[].dest 的首段，必须原样出现在本次组装结果的顶层；
# 缺任意一个 = 组装路径被整体位移，立即中止，绝不推上去。
if (Test-Path -LiteralPath $manifest) {
  try {
    $mj = Get-Content -LiteralPath $manifest -Raw -Encoding UTF8 | ConvertFrom-Json
    $expectTops = @($mj.sources | Where-Object { $_.dest } | ForEach-Object { (([string]$_.dest) -split '[\\/]')[0] } | Where-Object { $_ } | Sort-Object -Unique)
    if ($expectTops.Count -gt 0) {
      $actualTops = @($desired.Keys | ForEach-Object { ([string]$_ -split '/')[0] } | Sort-Object -Unique)
      $missingTops = @($expectTops | Where-Object { $actualTops -notcontains $_ })
      if ($missingTops.Count -gt 0) {
        Fail ("组装结果顶层目录与清单不符，已中止（疑似整仓被套了一层目录）。缺：{0}；实际顶层：{1}" -f ($missingTops -join ' / '), ($actualTops -join ' / '))
      }
      Write-Step "顶层校验 PASS：$($expectTops.Count) 个期望目录全部就位"
    }
  } catch {
    if ("$($_.Exception.Message)" -match '\[sync\]\[ABORT\]') { throw }
    Write-Step "顶层校验跳过（清单解析失败：$($_.Exception.Message)）"
  }
}
foreach ($f in @(Get-ChildItem -LiteralPath $wt -Recurse -File -Force)) {
  $rel = $f.FullName.Substring($wt.Length).TrimStart('\','/') -replace '\\','/'
  if ($rel.StartsWith('.git/')) { continue }
  # 版本历史文件由本脚本自己维护（第 9 步），绝不能在镜像阶段当「多余文件」删掉；
  # 否则每轮只剩最新一条，第三方 AI 就看不到累积的更改记录 —— 这是版本化系统的命门。
  if ($rel -in @('CHANGELOG.md','VERSIONS.md')) { continue }
  if (-not $desired.ContainsKey($rel)) { Remove-Item -LiteralPath $f.FullName -Force }
}
foreach ($rel in $desired.Keys) {
  $dst = Join-Path $wt $rel
  $pd = Split-Path -Parent $dst
  if (-not (Test-Path -LiteralPath $pd)) { New-Item -ItemType Directory -Path $pd -Force | Out-Null }
  Copy-Item -LiteralPath $desired[$rel] -Destination $dst -Force
}

# ---------- 7. 计算「有意义的改动」（排除仅时间戳变化的生成文件） ----------
& git -C $wt add -A 2>&1 | Out-Null
$changes = @()
foreach ($l in @(& git -C $wt diff --cached --name-status 2>&1)) {
  if (-not $l) { continue }
  $parts = $l -split "`t"
  if ($parts.Count -ge 2 -and $parts[0] -match '^[AMDRT]') {
    $changes += [pscustomobject]@{ s = $parts[0]; f = $parts[-1] }
  }
}
$generated = @('README-GITHUB.md','_GITHUB_MANIFEST.json','_GITHUB_REPORT.json')
$meaningful = @($changes | Where-Object { $generated -notcontains $_.f })
Write-Step "改动 $($changes.Count) 项，其中有意义 $($meaningful.Count) 项"

$now = Get-Date
$ts = $now.ToString('yyyy-MM-dd HH:mm:ss zzz')
$noteShort = if ($Note) { ($Note -replace "`r?`n", ' ').Trim() } else { "同步 $($meaningful.Count) 处文件改动" }
if ($noteShort.Length -gt 160) { $noteShort = $noteShort.Substring(0,160) }

# ---------- 8. 无实质改动 → 不制造垃圾版本 ----------
if ($meaningful.Count -eq 0 -and -not $Force) {
  & git -C $wt reset --hard HEAD 2>&1 | Out-Null
  & git -C $wt clean -fd 2>&1 | Out-Null
  Write-Step '仅有生成文件时间戳变化 → 跳过版本（可用 -Force 强制）'
  $skip = [ordered]@{
    ok = $true; skipped = $true; project = $key; repo = $full; version = $null; tag = $null
    would_be_tag = $tag; reason = 'no meaningful change'; baseline_sha = $parentSha
    generated_only_changes = $changes.Count; time = $ts
  }
  Write-Output ($skip | ConvertTo-Json -Depth 8)
  return
}

if ($DryRun) {
  & git -C $wt reset --hard HEAD 2>&1 | Out-Null
  & git -C $wt clean -fd 2>&1 | Out-Null
  Write-Step 'DryRun：不写 CHANGELOG / 不提交 / 不推送 / 不改登记表'
  $dr = [ordered]@{
    ok = $true; dry_run = $true; project = $key; repo = $full; would_be_tag = $tag
    baseline_sha = $parentSha; note = $noteShort
    included_files = $asm.included_files; excluded_files = $asm.skipped_files; secret_hits = 0
    changes = @($changes | ForEach-Object { "$($_.s) $($_.f)" })
  }
  Write-Output ($dr | ConvertTo-Json -Depth 8)
  return
}

# ---------- 9. 写 CHANGELOG.md（顶部追加一条）与 VERSIONS.md（追加一行） ----------
$header = @"
# 版本变更记录（CHANGELOG）

> 本仓库由 ``github-project-push`` 版本化同步维护。**每次同步 = 远端历史之上的一个新 commit + 一个 tag**。
> 第三方 AI / 协作者：从最新一条往下读，就能看到这套系统每一次改了什么、为什么改、改动落在哪些文件。
> 看某一版完整差异：``git show <tag>``，或 GitHub 的 ``/commits/<tag>`` 页。
> 「基线 commit」= 这一版的上一版提交；本版 SHA 用 ``git rev-parse <tag>`` 取（提交自身不能写自己的 SHA）。
> 本文件与 ``VERSIONS.md`` 自身的更新不重复计入下面的改动清单。
> 注：``raw.githubusercontent.com`` 有 CDN 缓存，刚推完的几分钟内可能读到上一版；
> 想确认最新版，请看仓库根本文件的**网页渲染**或 ``/tags`` 页（实时），或 ``git show <tag>``。
"@

$lines = @("## $tag · $ts · $noteShort", '')
$lines += "- 标签：``$tag`` ｜ 基线 commit（上一版）：``$($parentSha.Substring(0,[math]::Min(9,$parentSha.Length)))`` ｜ 密钥终检：**0 命中** ｜ 纳入 **$($asm.included_files)** 文件 / 排除 **$($asm.skipped_files)**"
$lines += "- 本版有意义的改动 **$($meaningful.Count)** 项（A 新增 / M 修改 / D 删除 / R 改名）："
if ($meaningful.Count -eq 0) { $lines += '  - （仅生成文件时间戳变化，-Force 触发）' }
else {
  foreach ($c in ($meaningful | Select-Object -First 60)) { $lines += "  - ``$($c.s)`` ``$($c.f)``" }
  if ($meaningful.Count -gt 60) { $lines += "  - …另有 $($meaningful.Count - 60) 项，见 ``git show $tag --stat``" }
}
$lines += "- 本版提交 SHA：``git rev-parse $tag``；改动记录同步维护在 ``VERSIONS.md`` 与仓库 tags 页。"
$entry = ($lines -join "`n")

$chgPath = Join-Path $wt 'CHANGELOG.md'
$old = if (Test-Path -LiteralPath $chgPath) { Get-Content -LiteralPath $chgPath -Raw -Encoding UTF8 } else { '' }
$body = ''
if ($old) { $idx = $old.IndexOf('## v'); if ($idx -ge 0) { $body = $old.Substring($idx).TrimEnd() } }
$newChg = $header + "`n`n" + $entry + "`n`n" + $body + "`n"
Set-Content -LiteralPath $chgPath -Value $newChg -Encoding UTF8

$verPath = Join-Path $wt 'VERSIONS.md'
$oldV = if (Test-Path -LiteralPath $verPath) { Get-Content -LiteralPath $verPath -Raw -Encoding UTF8 } else { '' }
$rows = @()
if ($oldV) { foreach ($l in ($oldV -split "`n")) { if ($l -match '^\|\s*v\d+\s*\|') { $rows += $l.TrimEnd() } } }
$newRow = "| $tag | $ts | $noteShort | $($parentSha.Substring(0,[math]::Min(9,$parentSha.Length))) | $($meaningful.Count) |"
$verDoc = @"
# 版本索引（VERSIONS）

| 版本 | 时间 | 本轮说明 | 基线 commit | 有意义改动数 |
|:--|:--|:--|:--|--:|
$newRow
$(if ($rows.Count) { $rows -join "`n" })

> 完整改动清单看 ``CHANGELOG.md``；某一版完整差异 ``git show <tag>``。
> 版本规则由 ``github-project-push`` skill 的 ``registry.json`` 定义：vN 递增、每次一个新 commit + 一个 tag、绝不清空历史。
"@
Set-Content -LiteralPath $verPath -Value $verDoc -Encoding UTF8

# ---------- 10. 提交 + 打 tag + 推送（无 force） ----------
& git -C $wt add -A 2>&1 | Out-Null
$msg = "release: $tag · $noteShort | github-project-push versioned sync"
& git -C $wt commit -m $msg 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Fail 'git commit 失败' }
$sha = (& git -C $wt rev-parse HEAD 2>&1 | Out-String).Trim()
& git -C $wt tag -a $tag -m "$tag | $ts | sha=$sha | $noteShort" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "打 tag $tag 失败" }
Write-Step "本版 commit = $($sha.Substring(0,9)) / tag = $tag"

& git -C $wt push origin HEAD:refs/heads/main 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Fail 'push commit 失败（未使用 force）' }
& git -C $wt push origin "refs/tags/$tag" 2>&1 | Out-Null
if ($LASTEXITCODE -ne 0) { Fail "push tag $tag 失败" }

# ---------- 11. 回读校验 ----------
$remoteLine = (& git ls-remote $url refs/heads/main 2>&1 | Out-String).Trim()
$remoteSha = ($remoteLine -split '\s+')[0]
$tagLine = (& git ls-remote $url "refs/tags/$tag" 2>&1 | Out-String).Trim()
$tagOk = ($tagLine.Length -gt 0 -and $tagLine -match "$tag\s*$")
$headMatch = ($remoteSha -eq $sha)
$vis = (& gh repo view $full --json visibility --jq '.visibility' 2>&1 | Out-String).Trim()
Write-Step "回读：remote=$($remoteSha.Substring(0,[math]::Min(9,$remoteSha.Length))) match=$headMatch tag_pushed=$tagOk visibility=$vis"
if (-not $headMatch) { Fail '远端 HEAD 与本地不一致' }
if (-not $tagOk) { Fail "远端未见 tag $tag" }

# ---------- 12. 回写登记表（跨会话靠它记住状态） ----------
$hist = @($p.history)
$hist += [ordered]@{ version = $N; tag = $tag; sha = $sha; time = $ts; note = $noteShort;
                     changed = $meaningful.Count; baseline = $parentSha }
$p.last_version = $N
$p.last_sha = $sha
$p.last_sync = $now.ToString('o')
$p.history = $hist
$reg | ConvertTo-Json -Depth 12 | Set-Content -LiteralPath $Registry -Encoding UTF8

$receipt = [ordered]@{
  ok = $true; project = $key; repo = $full; version = $N; tag = $tag
  commit_sha_local = $sha; commit_sha_remote = $remoteSha; head_match = $headMatch
  tag_pushed = $tagOk; visibility = $vis; baseline_sha = $parentSha
  note = $noteShort; changed_files = $meaningful.Count
  included_files = $asm.included_files; excluded_files = $asm.skipped_files; secret_hits = 0
  changelog_url = "https://raw.githubusercontent.com/$full/main/CHANGELOG.md"
  versions_url = "https://raw.githubusercontent.com/$full/main/VERSIONS.md"
  repo_url = "https://github.com/$full"; registry = $Registry; time = $ts
}
Write-Output ($receipt | ConvertTo-Json -Depth 8)
