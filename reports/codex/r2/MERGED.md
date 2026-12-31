# 正式版合并验收与离线重建

2026-12-31 UTC。本文记录整合方在 Windows 上的检查。独立验收意见由云端在 [RELEASE_V010.md](../../claude/RELEASE_V010.md) 中给出。适用范围为 [v0.1.0](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-v0.1.0) 的 14 项工程交付物。人体形态的专业审核、患者数据与三维血流场都不在验收范围内。

## 合并决定

[PR 10](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/10) 在分支 claude/healthhub-r2 上的提交为 a78545595358cef1c79d854c5a2390e4b5611d5f。相对 322917e 的 16 个文件限于 validation 和 reports/claude。先审查源代码与试验，再单独重跑，见[独立复算和待修输入边界](README.md)。云端提出的 R2 接口需求已在 [PR 11](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/11) 落实。确认报告已提交并通过合并预演后，整合方将该草稿标为可审，按受审提交合并到 b580d39 上。没有代签云端结论。

[合并提交 f9943c3](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/f9943c37c39fc6e1f467b13fd3b33f01c5670e04) 的内容树为 `e1650e1f88684f4d4d787e8dd513509bf5763ca4`，与合并前通过检查的树相同。合并后另建工作树复测。未改变正式版标签 aca5ab77、模型、动画或已发布文件。

- 合并提交上的[项目测试](merged-project-tests.txt)通过 107 项。[验证套件](merged-suite.json)通过 132 项 Python 测试，0 跳过。svZeroDSolver 3.2、Blender 5.3.1、15 项 Node 测试、查看器构建及 [28 项浏览器测试](merged-browser.json)通过。浏览器采用下述单上下文调度。
- 生产包、匿名下载和云端证据仍匹配。合并前后都得到相同的[打包差异核对](r2-proof.json)和[正式验收对照](formal-comparison.json)，覆盖 14 个文件、130 条检查、场景和 2,234 条逐件记录。全身原始 G_PAIRS 为 FAIL，保留四对冲突警示。正式验收承认已知限制，不授权用图谱推断血管连通性。
- R2 的合成试验在本机重复产生相同的 r2.json，SHA-256 为 `c8a81f483094a69e1880eb75d52270b1d00974435b8a6b29146e56d769527ddf`。与云端浮点差异和参数可辨识性见[合成实验](README.md)。
- 本次增加 3 项离线恢复测试及 2 项浏览器证据测试后，项目回归为 112 项。R2 查看器复核还对照排序后的 28 个用例名、每项状态和 21,062 个三角形。替换、重复、遗漏或以总计掩盖失败都将被拒绝。对已有第 19 次输出重跑两种比较，结果与上面的两个 JSON 逐字节相同。

## 在浏览器读数前确认已绘制

[运行记录](integration-attempts.json)保留失败和成功。序号代表本地目录，表内各行均跑了 132 项 Python 测试。不能相加作为样本量。

| 本机序号 | 内容树 | 调度 | 浏览器 | 整体及原因 |
|---|---|---|---|---|
| 13 | 合并前 | 默认 | 28/28 | 失败。隔离树中缺少锁定的 esbuild，构建检查失败。恢复已核对的依赖 |
| 15 | 合并前 | 默认 | 27/28 | 失败。左视图仍读到「左、右」 |
| 16 | 合并前 | 默认 | 28/28 | 通过 |
| 17 | 合并后 | 默认 | 27/28 | 失败。左视图仍读到「左、右」 |
| 18 | 合并后 | 默认 | 27/28 | 失败。背视图两肾相对位置断言失败 |
| 19 | 合并后 | 一次一个浏览器上下文 | 28/28 | 通过。共创建与关闭 28 个上下文，结束时无排队和活动项 |

默认用例在点击后固定等待 150 ms。为区分画面方向错误和读取过早，另用[首帧测试](../../../tools/check-orientation.cjs)在真实点击的捕获阶段登记帧号。通过 DOM 更新记录帧号增加后的**第一帧**，先采样再断言，不以出现预期文字为等待条件。核对六种方向的四条边，正背两面另核对左右肾标注的屏幕顺序。三组分别使用合成夹具、正式 GLB 和独立发布的 HTML。后两件还按正式版回执验证摘要。

Chromium 159.0.8154.113、SwiftShader、DPR 2。[串行](orientation-serial.json) 36 次均符合，最慢 69.2 ms。[并行](orientation-concurrent.json) 90 次均符合，其中 6 次超过 150 ms，最慢 234 ms。它们支持固定等待过短这一解释，无法确认每次失败的唯一原因。软件渲染耗时不用于判断显卡速度。

第 19 次在 Node 进程中显式预载[调度脚本](../../../tools/limit-viewer-contexts.cjs)，仅匹配指定路径、受审脚本摘要和 Playwright 1.63.0。指定本机 Chromium，在创建上下文前排队。未改动页面、测试选择、断言、等待时间或源文件。默认并发的间歇失败仍作为待修事项保留。

**给查看器维护方的变更请求**　请在已就绪的场景中记录切换前帧号，确认新视点的绘制已完成，再在同一帧采集方向文字与双肾位置。保留超时失败和内容断言。在默认并发下同时覆盖真实图谱与夹具。合并后需重跑独立浏览器套件，若代码或用例清单改变，整合方将重新审查摘要与覆盖。R2 的无效输入请按[复算报告](README.md)单独处理。

## 从发行包离线恢复

[恢复记录](offline-drill.json)基于匿名回下载。首尾均验证 14 件共 520,637,382 字节。按项目锁文件逐件检查输入包，限四个原始输入及锁文件落盘，在全新目录调用离线生产、场景校验、GLB 导出与回读。没有执行归档中的程序。

| 结果 | 全身 | 肾区 |
|---|---:|---:|
| 图谱对象 | 2,234 | 11 |
| 三角形 | 6,681,030 | 21,062 |
| 核实动画帧 | 静态 | 30 |
| GLB 与发行版字节相同 | 是 | 是 |
| BLEND 与发行版字节相同 | 否 | 否 |

另外 14 份清单、信号与相关文件完全相同。两份 BLEND 重新保存后摘要不同。分别核对原文件和新文件与各自报告中绑定的摘要，再逐项比较场景与 GLB 回读报告的其余字段，均一致。该试验不声称二进制 BLEND 可逐字节重建，也没有重渲染宣传图或重发资产。

## 重现步骤

使用[发行说明](../../../docs/PUBLISH.md)中的路径变量、输入回执、全身审计和受审依赖。以下为便于复跑而统一的目录名。使用新的 PowerShell 进程，设置好 BLENDER_EXE、NODE_PATH、HH_CHROMIUM 与独立解释器 $sv。运行工具的整合树包括本次提交。历史合并树的验证源码和查看器均未改动。无预载时先按查看器说明运行默认调度作对照。每次换用新的输出路径。

~~~powershell
python -m unittest discover -s tests -v
python tools/check_download.py $assets
python tools/rebuild_formal.py --assets $assets --out build/restore
python validation/fixtures.py --out build/view-fixture
node tools/check-orientation.cjs $assets build/view-fixture/renal.glb build/serial.json 2 serial
node tools/check-orientation.cjs $assets build/view-fixture/renal.glb build/concurrent.json 5 concurrent
$env:HH_VIEWER_TEST=(Resolve-Path viewer/test/browser.mjs).Path
$env:HH_VIEWER_CONTEXTS='1'
$env:HH_VIEWER_CONTEXT_LOG=Join-Path $PWD 'build/context-counts.json'
$env:NODE_OPTIONS='--require="'+(Resolve-Path tools/limit-viewer-contexts.cjs).Path.Replace('\','/')+'"'
python validation/reproduce.py --out build/r2-suite --candidate (Resolve-Path $assets).Path --bpy (Resolve-Path tools/blender-python.cmd).Path --experiments (Resolve-Path examples/experiments.json).Path --svzerod $sv --viewer
if ($LASTEXITCODE) { throw 'R2 suite failed' }
python tools/compare_release.py --rc $rc --build $b --packaged $assets --body build/formal-audit --renal build/r2-suite --body-scene build/formal-body.json --suite r2 --complete --out build/r2-proof.json
if ($LASTEXITCODE) { throw 'Asset comparison failed' }
python tools/review_formal.py --cloud reports/claude --download $assets --body build/formal-audit --renal build/r2-suite --scene build/formal-body.json --out build/formal-comparison.json
~~~
