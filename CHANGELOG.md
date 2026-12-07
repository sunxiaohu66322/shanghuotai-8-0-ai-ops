# 版本变更记录（CHANGELOG）

> 本仓库由 `github-project-push` 版本化同步维护。**每次同步 = 远端历史之上的一个新 commit + 一个 tag**。
> 第三方 AI / 协作者：从最新一条往下读，就能看到这套系统每一次改了什么、为什么改、改动落在哪些文件。
> 看某一版完整差异：`git show <tag>`，或 GitHub 的 `/commits/<tag>` 页。
> 「基线 commit」= 这一版的上一版提交；本版 SHA 用 `git rev-parse <tag>` 取（提交自身不能写自己的 SHA）。
> 本文件与 `VERSIONS.md` 自身的更新不重复计入下面的改动清单。
> 注：`raw.githubusercontent.com` 有 CDN 缓存，刚推完的几分钟内可能读到上一版；
> 想确认最新版，请看仓库根本文件的**网页渲染**或 `/tags` 页（实时），或 `git show <tag>`。

## v26 · 2026-12-07 23:57:32 +08:00 · 筛选后包命名改为操作日期在前: 12-07 23:21 · 筛选后(11-14 第1批); 已规范化8个历史筛选后包并去重

- 标签：`v26` ｜ 基线 commit（上一版）：`7af91e3af` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **2** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/packlabel.py`
  - `M` `B-微信小店适配器/data/overview.json`
- 本版提交 SHA：`git rev-parse v26`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v25 · 2026-12-07 21:57:13 +08:00 · 按主人要求停用GPU: flow默认prefetch_gpu=0, ocr_hybrid加OCR_ALLOW_GPU硬闸, 界面GPU勾选框置灰已停用, 19301显示已停用, 删除2.8GB GPU运行时; CPU单独抽查300张0异常

- 标签：`v25` ｜ 基线 commit（上一版）：`ae40230fb` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **4** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/flow.py`
  - `M` `G-后端适配器/v3/ocr_hybrid.py`
- 本版提交 SHA：`git rev-parse v25`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v24 · 2026-12-07 20:58:40 +08:00 · 修复预读崩溃真因: 1000件时 IN() 超SQLite 999参数上限 -> too many SQL variables -> 预读抛异常退回串行(GPU全程0); 改400分批查询; 行转字典容错; 进度文字显示当前商品/图数/速率/预计剩余

- 标签：`v24` ｜ 基线 commit（上一版）：`89aa78948` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **4** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/ocr_batch.py`
  - `M` `G-后端适配器/v3/ocr_hybrid.py`
- 本版提交 SHA：`git rev-parse v24`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v23 · 2026-12-07 20:36:14 +08:00 · 第3步加「强制重读图」开关; 异构默认回到进程模式(线程8.44 vs 进程12.67张/秒), 线程仅作OCR_USE_THREADS=1兜底; spawn失败真因是子进程解释器缺cv2已修

- 标签：`v23` ｜ 基线 commit（上一版）：`6705be34d` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **3** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/ocr_hybrid.py`
- 本版提交 SHA：`git rev-parse v23`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v22 · 2026-12-07 19:26:37 +08:00 · 筛选后包每次新建+名称带操作时间(时:分)+重名自动#N; 五处数据包下拉放宽460px; 两个解释器均补齐cv2/pyclipper并实测引擎ok

- 标签：`v22` ｜ 基线 commit（上一版）：`6b1abef4d` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **1** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `B-微信小店适配器/data/overview.json`
- 本版提交 SHA：`git rev-parse v22`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v21 · 2026-12-07 19:16:27 +08:00 · 筛选后包: 每次新建不再幂等复用, 名称加操作时间(时:分)并自动去重; 各页数据包下拉统一放宽到460px

- 标签：`v21` ｜ 基线 commit（上一版）：`01b97ed99` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **8** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/packlabel.py`
  - `M` `A-桌面主程序/app/ui/tab_detect.py`
  - `M` `A-桌面主程序/app/ui/tab_dlmon.py`
  - `M` `A-桌面主程序/app/ui/tab_export.py`
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `A-桌面主程序/app/ui/tab_publish.py`
  - `M` `B-微信小店适配器/data/overview.json`
- 本版提交 SHA：`git rev-parse v21`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v20 · 2026-12-07 18:58:50 +08:00 · 预读0张文案区分两种原因(已全部读过 vs 真异常并带原因); 修复误替换造成的语法损坏并py_compile通过

- 标签：`v20` ｜ 基线 commit（上一版）：`93ba28e8a` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **2** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/flow.py`
- 本版提交 SHA：`git rev-parse v20`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v19 · 2026-12-07 18:47:21 +08:00 · 修复核心故障: 上货台曾用错解释器(Python313缺cv2/pyclipper)导致引擎整层SKIP、CPU18%、GPU不动; run.pyw加自纠正+启动依赖检查+env落盘; 19301显示解释器与依赖

- 标签：`v19` ｜ 基线 commit（上一版）：`7d964bc61` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **5** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/boot.py`
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/ui/buildstamp.py`
  - `M` `A-桌面主程序/run.pyw`
  - `M` `B-微信小店适配器/data/overview.json`
- 本版提交 SHA：`git rev-parse v19`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v18 · 2026-12-07 17:33:24 +08:00 · 修复预读空转: 排序改库宽高/getsize(57.87s->1.48s)、plan去掉逐条isfile(14.5s->1.36s)、worker全员退出/60s零产出/180s无进展三种显式判死、begin事件补发、tab_fine预读四态进度；清理重复死代码

- 标签：`v18` ｜ 基线 commit（上一版）：`657ebf5c2` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **2** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `G-后端适配器/v3/ocr_batch.py`
- 本版提交 SHA：`git rev-parse v18`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v17 · 2026-12-07 17:02:33 +08:00 · OCR: 显存闸(整卡上限6800MB,超限自动降批次/暂停GPU)+2GPU worker上限+CPU12最优配比; 预读进度映射到进度条; 实测显存峰4.3GB(原7.6)、15.9张/秒、CPU47%

- 标签：`v17` ｜ 基线 commit（上一版）：`3499ca5ba` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **6** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/flow.py`
  - `M` `G-后端适配器/v3/ocr_batch.py`
  - `M` `G-后端适配器/v3/ocr_hybrid.py`
- 本版提交 SHA：`git rev-parse v17`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v16 · 2026-12-07 13:19:38 +08:00 · OCR异构调优: 2个GPU worker+12 CPU(共享队列), 10000张口径实测 20.32张/秒 vs CPU单独10.87 = 1.87倍; 批次降为det8/rec32使显存峰值7.5GB->4.2GB; 召回98.4%

- 标签：`v16` ｜ 基线 commit（上一版）：`a6dc58ff1` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **3** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `G-后端适配器/v3/flow.py`
  - `M` `G-后端适配器/v3/ocr_hybrid.py`
- 本版提交 SHA：`git rev-parse v16`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v15 · 2026-12-07 13:01:19 +08:00 · OCR加速: 新增批量引擎ocr_fast+异构调度ocr_hybrid(CPU12+GPU共享队列), 实测1.64倍(10.05->16.52张/秒), real_gpu=true, 召回98.4%, 界面加GPU开关

- 标签：`v15` ｜ 基线 commit（上一版）：`4930429c7` ｜ 密钥终检：**0 命中** ｜ 纳入 **1301** 文件 / 排除 **1325**
- 本版有意义的改动 **6** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/flow.py`
  - `A` `G-后端适配器/v3/ocr_fast.py`
  - `A` `G-后端适配器/v3/ocr_hybrid.py`
- 本版提交 SHA：`git rev-parse v15`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v14 · 2026-12-07 07:39:10 +08:00 · 3.0 OCR: 新增并行读图(16x1实测4.2倍,判定一致)+sha去重; 修force_ocr重复OCR/terminate卡26s/词表内层重建; 实测DirectML慢2.5倍故不用GPU

- 标签：`v14` ｜ 基线 commit（上一版）：`95560480b` ｜ 密钥终检：**0 命中** ｜ 纳入 **1299** 文件 / 排除 **1323**
- 本版有意义的改动 **6** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/flow.py`
  - `M` `G-后端适配器/v3/images.py`
  - `A` `G-后端适配器/v3/ocr_batch.py`
- 本版提交 SHA：`git rev-parse v14`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v13 · 2026-12-06 20:24:16 +08:00 · 3.0精筛：新增停止按钮与协作式停止；图片层无有效证据改判pending；AI放行前校验证据；OCR异常写进note；作废36件零证据判定

- 标签：`v13` ｜ 基线 commit（上一版）：`ad6d8cef6` ｜ 密钥终检：**0 命中** ｜ 纳入 **1298** 文件 / 排除 **1322**
- 本版有意义的改动 **5** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `G-后端适配器/v3/flow.py`
  - `M` `G-后端适配器/v3/images.py`
- 本版提交 SHA：`git rev-parse v13`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v12 · 2026-12-06 17:44:27 +08:00 · 启动修复：窗口强制回主屏 + 商品库/4.9首屏查询延后(89.75s->8.54s) + v3.db 补 ix_v3_image_ocr_iid 索引 + 启动提示窗

- 标签：`v12` ｜ 基线 commit（上一版）：`27c214bf4` ｜ 密钥终检：**0 命中** ｜ 纳入 **1298** 文件 / 排除 **1322**
- 本版有意义的改动 **7** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/boot.py`
  - `M` `A-桌面主程序/app/ui/tab_lab.py`
  - `M` `A-桌面主程序/app/ui/wall.py`
  - `M` `F-工具链/github-project-push/scripts/daily_sync.ps1`
  - `M` `F-工具链/github-project-push/scripts/push.ps1`
  - `M` `F-工具链/github-project-push/scripts/register.ps1`
  - `M` `F-工具链/github-project-push/scripts/sync.ps1`
- 本版提交 SHA：`git rev-parse v12`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v11 · 2026-11-28 23:19:03 +08:00 · 每日自动同步 2026-11-28

- 标签：`v11` ｜ 基线 commit（上一版）：`0d9b97fb8` ｜ 密钥终检：**0 命中** ｜ 纳入 **1296** 文件 / 排除 **1306**
- 本版有意义的改动 **4** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `D` `F-工具链/github-project-push/logs/daily-20261128.jsonl`
  - `D` `F-工具链/github-project-push/logs/daily-20261128.log`
  - `M` `F-工具链/github-project-push/scripts/daily_sync.ps1`
  - `M` `F-工具链/github-project-push/scripts/sync.ps1`
- 本版提交 SHA：`git rev-parse v11`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v10 · 2026-11-28 23:15:47 +08:00 · 每日自动同步 2026-11-28

- 标签：`v10` ｜ 基线 commit（上一版）：`f5299c091` ｜ 密钥终检：**0 命中** ｜ 纳入 **1295** 文件 / 排除 **1306**
- 本版有意义的改动 **4** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `A` `F-工具链/github-project-push/logs/daily-20261128.jsonl`
  - `A` `F-工具链/github-project-push/logs/daily-20261128.log`
  - `A` `F-工具链/github-project-push/scripts/daily_sync.ps1`
  - `A` `F-工具链/github-project-push/scripts/daily_sync.vbs`
- 本版提交 SHA：`git rev-parse v10`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v9 · 2026-11-28 23:12:26 +08:00 · 修复 v8 结构事故：整仓 1294 文件曾被套进一层 0/ 目录，本次恢复 A~G 正确顶层并补上 11-14 之后全部改动

- 标签：`v9` ｜ 基线 commit（上一版）：`8171015d0` ｜ 密钥终检：**0 命中** ｜ 纳入 **1291** 文件 / 排除 **1306**
- 本版有意义的改动 **1292** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `R100` `.gitignore`
  - `D` `0/_GITHUB_REPORT.json`
  - `R100` `A-桌面主程序/app/__init__.py`
  - `R100` `A-桌面主程序/app/assets/上货台.ico`
  - `R100` `A-桌面主程序/app/boot.py`
  - `R100` `A-桌面主程序/app/bridge.py`
  - `R100` `A-桌面主程序/app/crashguard.py`
  - `R100` `A-桌面主程序/app/dirbook.py`
  - `R100` `A-桌面主程序/app/excel_route.py`
  - `R100` `A-桌面主程序/app/imgcap.py`
  - `R100` `A-桌面主程序/app/lama_ipc.py`
  - `R100` `A-桌面主程序/app/lama_worker.py`
  - `R100` `A-桌面主程序/app/ops/__init__.py`
  - `R100` `A-桌面主程序/app/ops/browser_ops.py`
  - `R100` `A-桌面主程序/app/ops/business.py`
  - `R100` `A-桌面主程序/app/ops/config.py`
  - `R100` `A-桌面主程序/app/ops/dy_daily_patrol.mjs`
  - `R100` `A-桌面主程序/app/ops/dy_timed_capture.mjs`
  - `R100` `A-桌面主程序/app/ops/engine.py`
  - `R100` `A-桌面主程序/app/ops/migrate.py`
  - `R100` `A-桌面主程序/app/ops/platform.py`
  - `R100` `A-桌面主程序/app/ops/queue.py`
  - `R100` `A-桌面主程序/app/ops/schema.sql`
  - `R100` `A-桌面主程序/app/ops/store.py`
  - `R100` `A-桌面主程序/app/ops/sync_freshness.py`
  - `R100` `A-桌面主程序/app/ops/worker.py`
  - `R100` `A-桌面主程序/app/packlabel.py`
  - `R100` `A-桌面主程序/app/paths.py`
  - `R100` `A-桌面主程序/app/theme.py`
  - `R100` `A-桌面主程序/app/ui/__init__.py`
  - `R100` `A-桌面主程序/app/ui/buildstamp.py`
  - `R100` `A-桌面主程序/app/ui/cat_map_dialog.py`
  - `R100` `A-桌面主程序/app/ui/criteria_dialog.py`
  - `R100` `A-桌面主程序/app/ui/dlcenter_win.py`
  - `R100` `A-桌面主程序/app/ui/editor.py`
  - `R100` `A-桌面主程序/app/ui/fine_detail.py`
  - `R100` `A-桌面主程序/app/ui/logwin.py`
  - `R100` `A-桌面主程序/app/ui/main_window.py`
  - `R100` `A-桌面主程序/app/ui/settings_panel.py`
  - `R100` `A-桌面主程序/app/ui/tab_detect.py`
  - `R100` `A-桌面主程序/app/ui/tab_dlmon.py`
  - `R100` `A-桌面主程序/app/ui/tab_export.py`
  - `R100` `A-桌面主程序/app/ui/tab_fine.py`
  - `R100` `A-桌面主程序/app/ui/tab_flow.py`
  - `R100` `A-桌面主程序/app/ui/tab_lab.py`
  - `R100` `A-桌面主程序/app/ui/tab_ops.py`
  - `R100` `A-桌面主程序/app/ui/tab_publish.py`
  - `R100` `A-桌面主程序/app/ui/tab_wall.py`
  - `R100` `A-桌面主程序/app/ui/tab_wall_main.py`
  - `R100` `A-桌面主程序/app/ui/tab_wx.py`
  - `R100` `A-桌面主程序/app/ui/tabs.py`
  - `R100` `A-桌面主程序/app/ui/wall.py`
  - `R100` `A-桌面主程序/app/ui/wall_main.py`
  - `R100` `A-桌面主程序/app/ui/widgets.py`
  - `R100` `A-桌面主程序/app/ui/word_manager.py`
  - `R100` `A-桌面主程序/app/ui/workbench.py`
  - `R100` `A-桌面主程序/app/v3img.py`
  - `R100` `A-桌面主程序/app/wxserve.py`
  - `R100` `A-桌面主程序/docs/4.1主图人工审核-阶段A审计.md`
  - `R100` `A-桌面主程序/docs/4.1主图人工审核-阶段C1第二批.md`
  - …另有 1232 项，见 `git show v9 --stat`
- 本版提交 SHA：`git rev-parse v9`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v8 · 2026-11-14 18:16:35 +08:00 · 本地服务控制中心一键上传 · 2026-11-14 18:15:33

- 标签：`v8` ｜ 基线 commit（上一版）：`a60b870b5` ｜ 密钥终检：**0 命中** ｜ 纳入 **1291** 文件 / 排除 **1305**
- 本版有意义的改动 **1294** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `R100` `0/.gitignore`
  - `R100` `0/A-桌面主程序/app/__init__.py`
  - `R100` `0/A-桌面主程序/app/assets/上货台.ico`
  - `R100` `0/A-桌面主程序/app/boot.py`
  - `R100` `0/A-桌面主程序/app/bridge.py`
  - `R100` `0/A-桌面主程序/app/crashguard.py`
  - `R100` `0/A-桌面主程序/app/dirbook.py`
  - `R100` `0/A-桌面主程序/app/excel_route.py`
  - `R100` `0/A-桌面主程序/app/imgcap.py`
  - `R100` `0/A-桌面主程序/app/lama_ipc.py`
  - `R100` `0/A-桌面主程序/app/lama_worker.py`
  - `R100` `0/A-桌面主程序/app/ops/__init__.py`
  - `R100` `0/A-桌面主程序/app/ops/browser_ops.py`
  - `R100` `0/A-桌面主程序/app/ops/business.py`
  - `R100` `0/A-桌面主程序/app/ops/config.py`
  - `R100` `0/A-桌面主程序/app/ops/dy_daily_patrol.mjs`
  - `R100` `0/A-桌面主程序/app/ops/dy_timed_capture.mjs`
  - `R100` `0/A-桌面主程序/app/ops/engine.py`
  - `R100` `0/A-桌面主程序/app/ops/migrate.py`
  - `R100` `0/A-桌面主程序/app/ops/platform.py`
  - `R100` `0/A-桌面主程序/app/ops/queue.py`
  - `R100` `0/A-桌面主程序/app/ops/schema.sql`
  - `R100` `0/A-桌面主程序/app/ops/store.py`
  - `R100` `0/A-桌面主程序/app/ops/sync_freshness.py`
  - `R100` `0/A-桌面主程序/app/ops/worker.py`
  - `R100` `0/A-桌面主程序/app/packlabel.py`
  - `R100` `0/A-桌面主程序/app/paths.py`
  - `R100` `0/A-桌面主程序/app/theme.py`
  - `R100` `0/A-桌面主程序/app/ui/__init__.py`
  - `R100` `0/A-桌面主程序/app/ui/buildstamp.py`
  - `R100` `0/A-桌面主程序/app/ui/cat_map_dialog.py`
  - `R100` `0/A-桌面主程序/app/ui/criteria_dialog.py`
  - `R100` `0/A-桌面主程序/app/ui/dlcenter_win.py`
  - `R100` `0/A-桌面主程序/app/ui/editor.py`
  - `R100` `0/A-桌面主程序/app/ui/fine_detail.py`
  - `R100` `0/A-桌面主程序/app/ui/logwin.py`
  - `R100` `0/A-桌面主程序/app/ui/main_window.py`
  - `R100` `0/A-桌面主程序/app/ui/settings_panel.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_detect.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_dlmon.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_export.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_fine.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_flow.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_lab.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_ops.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_publish.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_wall.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_wall_main.py`
  - `R100` `0/A-桌面主程序/app/ui/tab_wx.py`
  - `R100` `0/A-桌面主程序/app/ui/tabs.py`
  - `R100` `0/A-桌面主程序/app/ui/wall.py`
  - `R100` `0/A-桌面主程序/app/ui/wall_main.py`
  - `R100` `0/A-桌面主程序/app/ui/widgets.py`
  - `R100` `0/A-桌面主程序/app/ui/word_manager.py`
  - `R100` `0/A-桌面主程序/app/ui/workbench.py`
  - `R100` `0/A-桌面主程序/app/v3img.py`
  - `R100` `0/A-桌面主程序/app/wxserve.py`
  - `R100` `0/A-桌面主程序/docs/4.1主图人工审核-阶段A审计.md`
  - `R100` `0/A-桌面主程序/docs/4.1主图人工审核-阶段C1第二批.md`
  - `R100` `0/A-桌面主程序/docs/4.1主图人工审核-阶段C交付.md`
  - …另有 1234 项，见 `git show v8 --stat`
- 本版提交 SHA：`git rev-parse v8`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v7 · 2026-11-14 18:02:07 +08:00 · P0.3.2 老版拼多多详情卡接入：新增 store.initDataObj 方言适配器，2.0 按后端识别放行，SKU/主图/详情图/SKU图绑定；8拒收样本+195跨批次抽样全过

- 标签：`v7` ｜ 基线 commit（上一版）：`7ae5ed63a` ｜ 密钥终检：**0 命中** ｜ 纳入 **1291** 文件 / 排除 **1305**
- 本版有意义的改动 **55** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `M` `A-桌面主程序/app/ui/tabs.py`
  - `M` `B-微信小店适配器/data/logs/wx60-std.log`
  - `M` `B-微信小店适配器/data/overview.json`
  - `A` `G-后端适配器/v3/__init__.py`
  - `A` `G-后端适配器/v3/adapters/__init__.py`
  - `A` `G-后端适配器/v3/adapters/pdd.py`
  - `A` `G-后端适配器/v3/adapters/pdd_legacy.py`
  - `A` `G-后端适配器/v3/adapters/wechat.py`
  - `A` `G-后端适配器/v3/adapters/weidian.py`
  - `A` `G-后端适配器/v3/ai_fine.py`
  - `A` `G-后端适配器/v3/api.py`
  - `A` `G-后端适配器/v3/batches.py`
  - `A` `G-后端适配器/v3/bundle.py`
  - `A` `G-后端适配器/v3/cards.py`
  - `A` `G-后端适配器/v3/catmap.py`
  - `A` `G-后端适配器/v3/criteria.py`
  - `A` `G-后端适配器/v3/detail_ingest.py`
  - `A` `G-后端适配器/v3/detect_slim.py`
  - `A` `G-后端适配器/v3/dlcenter.py`
  - `A` `G-后端适配器/v3/doudian.py`
  - `A` `G-后端适配器/v3/edits.py`
  - `A` `G-后端适配器/v3/enrich.py`
  - `A` `G-后端适配器/v3/fieldaudit.py`
  - `A` `G-后端适配器/v3/finelog.py`
  - `A` `G-后端适配器/v3/flow.py`
  - `A` `G-后端适配器/v3/grade.py`
  - `A` `G-后端适配器/v3/images.py`
  - `A` `G-后端适配器/v3/importer.py`
  - `A` `G-后端适配器/v3/inpaint_lama.py`
  - `A` `G-后端适配器/v3/keywords.py`
  - `A` `G-后端适配器/v3/mask.py`
  - `A` `G-后端适配器/v3/maskgen.py`
  - `A` `G-后端适配器/v3/media.py`
  - `A` `G-后端适配器/v3/pack.py`
  - `A` `G-后端适配器/v3/pack_merge.py`
  - `A` `G-后端适配器/v3/packaging.py`
  - `A` `G-后端适配器/v3/packsrc.py`
  - `A` `G-后端适配器/v3/positioning.py`
  - `A` `G-后端适配器/v3/profile.py`
  - `A` `G-后端适配器/v3/publish_guard.py`
  - `A` `G-后端适配器/v3/purge.py`
  - `A` `G-后端适配器/v3/related.py`
  - `A` `G-后端适配器/v3/repair.py`
  - `A` `G-后端适配器/v3/restore_pack.py`
  - `A` `G-后端适配器/v3/safedelete.py`
  - `A` `G-后端适配器/v3/sku.py`
  - `A` `G-后端适配器/v3/status.py`
  - `A` `G-后端适配器/v3/store.py`
  - `A` `G-后端适配器/v3/taskcenter.py`
  - `A` `G-后端适配器/v3/titles.py`
  - `A` `G-后端适配器/v3/trash.py`
  - `A` `G-后端适配器/v3/upload.py`
  - `A` `G-后端适配器/v3/words.py`
  - `A` `G-后端适配器/v3/wxshop.py`
- 本版提交 SHA：`git rev-parse v7`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v6 · 2026-11-13 17:43:46 +08:00 · 8.0 数据包统一命名：新增 app/packlabel.py（日期+第N批+筛选前/后，历史包诚实短名，只写 display_name 不动 pack_code）；导入与精筛收口自动命名；v3_packs 统一 default 最新口径，3.0/4.0/5.5/发布/2.0/商品库/本地链路下拉全部显示友好名并默认选

- 标签：`v6` ｜ 基线 commit（上一版）：`e1362ca8e` ｜ 密钥终检：**0 命中** ｜ 纳入 **1240** 文件 / 排除 **1208**
- 本版有意义的改动 **12** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/bridge.py`
  - `A` `A-桌面主程序/app/packlabel.py`
  - `M` `A-桌面主程序/app/ui/tab_detect.py`
  - `M` `A-桌面主程序/app/ui/tab_dlmon.py`
  - `M` `A-桌面主程序/app/ui/tab_export.py`
  - `M` `A-桌面主程序/app/ui/tab_fine.py`
  - `M` `A-桌面主程序/app/ui/tab_publish.py`
  - `M` `A-桌面主程序/app/ui/tabs.py`
  - `M` `A-桌面主程序/app/ui/wall_main.py`
  - `M` `A-桌面主程序/app/v3img.py`
  - `M` `B-微信小店适配器/data/logs/wx60-std.log`
  - `M` `B-微信小店适配器/data/overview.json`
- 本版提交 SHA：`git rev-parse v6`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v5 · 2026-11-12 21:32:48 +08:00 · P0.3.6 新手可用：8.0 首页顶部新增『今天照着做』店主操作层（4行：货状态/报活动/视频挂链/卖了多少，可勾选记忆），系统自检7字段折叠下移并标注『你不用管』；新增独立自包含 HTML 说明页；engine.py py_compile + 真起9192 HTTP回读7断言全绿 + 首页/模块2 双截图验收

- 标签：`v5` ｜ 基线 commit（上一版）：`a2b6038c4` ｜ 密钥终检：**0 命中** ｜ 纳入 **1239** 文件 / 排除 **1207**
- 本版有意义的改动 **20** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ops/engine.py`
  - `M` `B-微信小店适配器/app.py`
  - `M` `B-微信小店适配器/data/logs/wx60-std.log`
  - `M` `B-微信小店适配器/data/overview.json`
  - `A` `B-微信小店适配器/data/xf9_catalog.json`
  - `A` `B-微信小店适配器/data/xf9_ledger.jsonl`
  - `A` `B-微信小店适配器/data/xf9_state.json`
  - `M` `B-微信小店适配器/web/index.html`
  - `M` `B-微信小店适配器/web/menu.js`
  - `A` `B-微信小店适配器/web/pages9.js`
  - `A` `B-微信小店适配器/web/vendor9/crypto-browserify-DuEXuEwu.js`
  - `A` `B-微信小店适配器/web/vendor9/dist-CGwuciAw.js`
  - `A` `B-微信小店适配器/web/vendor9/naive-ui-BLRq4YLq.js`
  - `A` `B-微信小店适配器/web/vendor9/preload-helper-DYl5dUZ5.js`
  - `A` `B-微信小店适配器/web/vendor9/rolldown-runtime-DAXXjFlN.js`
  - `A` `B-微信小店适配器/web/vendor9/tos.esm-D9GlSBMx.js`
  - `A` `B-微信小店适配器/web/vendor9/useLocalShortVideo-Drins-0G.js`
  - `A` `B-微信小店适配器/web/vendor9/utils-libs-CxrTFSuI.js`
  - `A` `B-微信小店适配器/xf9.py`
  - `A` `D-调查报告与交付证据/新手运营-今天照着做.html`
- 本版提交 SHA：`git rev-parse v5`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v4 · 2026-11-12 20:45:01 +08:00 · P0.3.1 真实同步：微信两店全量分页(700/143) + ops_sync_state 新鲜度(抖店3846标历史14.2天) + 首页/卡片/桌面三店7字段 + 10项测试14/14

- 标签：`v4` ｜ 基线 commit（上一版）：`196e0c6b5` ｜ 密钥终检：**0 命中** ｜ 纳入 **1225** 文件 / 排除 **1202**
- 本版有意义的改动 **10** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `A-桌面主程序/app/ops/business.py`
  - `M` `A-桌面主程序/app/ops/config.py`
  - `M` `A-桌面主程序/app/ops/engine.py`
  - `M` `A-桌面主程序/app/ops/platform.py`
  - `M` `A-桌面主程序/app/ops/schema.sql`
  - `A` `A-桌面主程序/app/ops/sync_freshness.py`
  - `M` `A-桌面主程序/app/ui/tab_ops.py`
  - `A` `A-桌面主程序/tests_ops_sync.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `A` `D-调查报告与交付证据/8.0-P0.3.1-真实同步交付报告-20261112.md`
- 本版提交 SHA：`git rev-parse v4`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v3 · 2026-11-11 15:57:06 +08:00 · 第三方入口定稿：README §0 与 llms.txt 顶部加入 CHANGELOG/VERSIONS 版本记录入口；CHANGELOG 头部加 raw CDN 缓存提示；SKILL 补入口常驻与权威读法

- 标签：`v3` ｜ 基线 commit（上一版）：`df6490adf` ｜ 密钥终检：**0 命中** ｜ 纳入 **1222** 文件 / 排除 **1201**
- 本版有意义的改动 **4** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `F-工具链/github-project-push/SKILL.md`
  - `M` `F-工具链/github-project-push/scripts/sync.ps1`
  - `M` `README.md`
  - `M` `llms.txt`
- 本版提交 SHA：`git rev-parse v3`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v2 · 2026-11-11 15:52:29 +08:00 · 版本化系统收尾：CHANGELOG/VERSIONS 累积保护、运行态登记表排除防无限刷版、_bak 备份目录硬排除、note 放宽

- 标签：`v2` ｜ 基线 commit（上一版）：`b5ab36398` ｜ 密钥终检：**0 命中** ｜ 纳入 **1222** 文件 / 排除 **1201**
- 本版有意义的改动 **2** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `D` `F-工具链/github-project-push/registry.json`
  - `M` `F-工具链/github-project-push/scripts/sync.ps1`
- 本版提交 SHA：`git rev-parse v2`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

## v1 · 2026-11-11 15:49:14 +08:00 · 8.0 每日自动运营：browser_ops/dy_daily_patrol 真实巡店、engine/schema/config/tab_ops 升级；新增 github-project-push 版本化同步系统（reg

- 标签：`v1` ｜ 基线 commit（上一版）：`35efb6d05` ｜ 密钥终检：**0 命中** ｜ 纳入 **1222** 文件 / 排除 **1201**
- 本版有意义的改动 **13** 项（A 新增 / M 修改 / D 删除 / R 改名）：
  - `M` `.gitignore`
  - `A` `A-桌面主程序/app/ops/browser_ops.py`
  - `M` `A-桌面主程序/app/ops/config.py`
  - `A` `A-桌面主程序/app/ops/dy_daily_patrol.mjs`
  - `M` `A-桌面主程序/app/ops/engine.py`
  - `M` `A-桌面主程序/app/ops/schema.sql`
  - `M` `A-桌面主程序/app/ui/tab_ops.py`
  - `M` `B-微信小店适配器/data/overview.json`
  - `M` `F-工具链/github-project-push/SKILL.md`
  - `A` `F-工具链/github-project-push/registry.json`
  - `M` `F-工具链/github-project-push/scripts/push.ps1`
  - `A` `F-工具链/github-project-push/scripts/register.ps1`
  - `A` `F-工具链/github-project-push/scripts/sync.ps1`
- 本版提交 SHA：`git rev-parse v1`；改动记录同步维护在 `VERSIONS.md` 与仓库 tags 页。

