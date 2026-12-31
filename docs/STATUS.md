# HealthHub v0.1 · 工程验收与发行记录

## 下一阶段研究，独立于 v0.1.0

### R3 单根弹性管与时钟偏差研究

2026-12-31 UTC。[草稿 PR #19](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/19) 基于 13543359d8a6a542e168f71dfe03ff4abfd4b856。实际数值、浏览器和双传感器复算使用 [ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781)。仅提交研究增量，没有合并、发行、调整权限或改动正式场景。

[完整复算入口和补充核对](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4262329acfd9b788e4cd4f7cab3a52fb7d79690c)另在干净检出中执行。[七步回执](../reports/codex/r3/evidence/combined.json)含 12 个核心阶段、8 个负对照和 12 个补充测试。Chrome 与 Edge 各 14 组，数据下载相同，像素差异保留。

[中文实验台](../examples/r3/HealthHub-Pulse-Wave.html) · [七页图文指南](../reports/codex/r3/HealthHub-R3.pdf) · [R3 结果](../reports/codex/r3/README.md) · [数学模型](r3/MODEL.md) · [复算与环境](../reports/codex/r3/REPRODUCE.md) · [失败保留](../reports/codex/r3/failures/README.md) · [英文交接](r3/HANDOFF.md)

- 两套 Windows VTK 9.3.1、9.5.2 环境各通过 201 项单测，无跳过。最小环境 83 通过、118 跳过。两版分别识别 Q 与 Q 的 3/2 次幂，沿用原阈值。旧 G_PAIRS 四对冲突仍在。
- [全新检出的 12 个阶段](../reports/codex/r3/evidence/replay.json)全部执行。40 个主批工况加一项独立探索，14 组离线浏览器检查。相同环境的 40 份原始归档、38 份估计和 14 份下载均与工作批次相同。
- 颈总动脉半径变化 RMS 1.1089%，未达到论文正文所述 1%。按原时间戳复算表 IV 为 45/96。未用其他起点替换。[另行登记的探索](../reports/codex/r3/WINDOWS.md)在作者第八周期 +56 行的取样方式下还原表中 96/96 项。选取周期仍需作者或独立材料确认。未知波速与分立时钟的结果只适用于合成研究。
- [云端复核记录](../reports/codex/r3/CLOUD.md)分别列出草稿 #20、#21 和 R5 计划分支的代码范围、测试结果和待处理问题。对本地受测提交的外部签署尚未取得。

### 体网格与端面标记

[体网格研究预览](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-mesh-v0.2.0-alpha.1) · [离线检查页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Mesh-Review.html) · [四段网格 ZIP](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Tetrahedra.zip) · [下载复验](../reports/codex/lumen/volume/RELEASE.md) · [逐件回执](../reports/codex/lumen/volume/release.json)

2026-12-31 08:33:32 UTC，主仓库预发行 505100711 已公开，标签指向 [63b6e16](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/63b6e16405806f1638a758cbb7ffdf31220d1d9a)。5 件共 7,757,201 字节。SHA256SUMS 的 SHA-256 为 `25ae638cb2a94504aa66bc7883f6bda0fc5fd7acedb0d35a81e4d4d137124d55`。草稿下载、公开匿名下载和[独立目录重建](../reports/codex/lumen/volume/clean-check.json)均逐件一致。浏览器首轮另有[四个像素的截图差异](../reports/codex/lumen/volume/screenshot-comparison.json)，复测与公开版相同。完整项目 151 项、[独立套件](../reports/codex/lumen/volume/formal-suite.json) 132 项均通过，零跳过，浏览器采用单上下文。保留 v0.1.0 为最新正式版。

研究分支 codex/renal-ports 的 320557c、2019e19 引入[带边界标记的四面体网格](../reports/codex/lumen/volume/README.md)和[逐面查看器](../reports/codex/lumen/volume/map.png)。四段共 214,272 个正向四面体、18,432 个原壁面和 5,952 个端面三角形。回读时独立检查邻接与[合成通量投影](../reports/codex/lumen/volume/audit.json)。项目回归通过 [151 项](../reports/codex/lumen/volume/tests.txt)。未赋予体内速度、压力或实际流体边界条件。

### 两端联动的几何筛查

2026-12-31，研究分支 codex/renal-ports 的 c116b32、28281f9 提供[复算程序和结论](../reports/codex/lumen/pairs/README.md)、[表格数据](../reports/codex/lumen/pairs/trials.csv)与[单文件交互表](../reports/codex/lumen/pairs/paired-ends.html)。下载原始 HTML 后离线打开，SHA-256 为 `940cf464bd66a894e77d507979d6f95df6d4ac8de58f5df229eed48f326b3fb3`。共 900 组端面、三档 2,700 次重建。每档 15 组右肾静脉与 FJ3578 穿插，另有 165 组左肾静脉距指定参照小于 0.10 mm。小间距只用于算例筛选。两种相交判定、238,680 次 VTK 积分切面、[浏览器逐格复核](../reports/codex/lumen/pairs/browser.json)和[合并主线后的 133 项项目测试](../reports/codex/lumen/pairs/project-tests.txt)均已执行。研究依旧缺少独立管腔分割和双人标注。该增量随源码分发，未更改已有发行物。

### 端面预览下载

[研究预览 healthhub-renal-ports-v0.2.0-alpha.1](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-ports-v0.2.0-alpha.1) · [下载离线端面复核页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Review.html) · [操作与限制](../reports/codex/lumen/REVIEW.md) · [逐件回执](../reports/codex/lumen/release.json) · [模型复验](../reports/codex/lumen/RELEASE.md)

2026-12-31 07:12:08 UTC，GitHub Release 505028846 已公开，保留为预发行。[PR 13](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/13) 引入场景、端面通量和离线页。[PR 14](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/14) 固定打包证据，标签指向 [b580d391ab565bf7a7b6cec24f7fd4386dce738c](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/b580d391ab565bf7a7b6cec24f7fd4386dce738c)。SHA256SUMS 的 SHA-256 为 `eb1573ad4aaf0b06ecbe76eaa3613afed7ad2b364c22a625bcba74aa1d0c17dc`。本机 107 项项目测试通过。11 件、42,239,833 字节，草稿和匿名公开回下载均逐件相同。两轮 VTK 复切、Blender 重新导出和 GLB 回导通过。公开 HTML 另经 10 组浏览器检查。复核单只使用合成测试，真实端面与双人复标结果未知。

2026-12-31，codex/renal-trunks 的 79e64fa 完成两种算法的[跨结构检查](../reports/codex/lumen/CROSS.md)。77651e8 完成[局部截取与入口、出口候选](../reports/codex/lumen/PORTS.md)。本机 92 项测试通过，VTK 复核 8 个 PolyData、100 个常规截面和 112 个扰动截面。ports.json 的 SHA-256 为 `44e544a342a56ef2258d036257b896156ecdd7fcdd8e458e6127b2fc0f17de38`。假设缩放比例 0.85，四段之间未自动连接。需要独立标注者复核端面选择，尚无真实管腔内径或流体边界测量。

## 已发布 HealthHub v0.1.0

[正式版下载](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-v0.1.0) · [离线双肾 3D](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-Renal-3D.html) · [工程验收与数值核对](../reports/codex/acceptance/RELEASE.md) · [逐件回执](../reports/codex/acceptance/release.json)

2026-12-31 05:42:16 UTC，GitHub Release 504946621 已公开，非预发行。远端标签 healthhub-v0.1.0 指向 [aca5ab771d13e4b262ff5c427ba51c3d805af4c8](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/aca5ab771d13e4b262ff5c427ba51c3d805af4c8)。生产批次 release-04，Blender 5.3.1。两轮独立下载共核查每轮 14 项、520,637,382 字节。打包目录、草稿回下载、匿名回下载的[比较报告](../reports/codex/acceptance/release-proof.json)相同。全身 4 对源标注冲突已警示，G_PAIRS 保持失败。

[PR 6](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/6) 在打包后由主仓库合入 dd88223，报告与 R1 修订见[云端复核](../reports/claude/REVIEW_PR3.md)。本机对照 2,234 行、重跑 11 个调节实验、[119 项验证与全部可选阶段](../reports/codex/acceptance/pr6-suite.json)。此轮没有跳过项。正式包内容和原标签未改。主线另已合入 [PR 7](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/7) 与 [PR 8](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/8) 的[管腔参照](../reports/codex/lumen/VMR.md)与[轮廓误差](../reports/codex/lumen/CONTOURS.md)。两项独立于正式版。

### 正式版的独立通过意见

云端[正式复核](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/a78545595358cef1c79d854c5a2390e4b5611d5f/reports/claude/RELEASE_V010.md)覆盖 14 件文件，结论通过。原始 G_PAIRS 的失败保留。整合方对照 130 条审计、场景和 2,234 行拓扑表。[PR 10](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/10) 提交 a785455 在本机完成 132 项测试及所有可选阶段，无跳过。这一版的结果单独记录，不改变历史计数。[R2 复算与时钟实验](../reports/codex/r2/README.md)列出合成条件、观察结果和未解决的输入边界。

[PR 10 合并与重建记录](../reports/codex/r2/MERGED.md) · [含失败的复测记录](../reports/codex/r2/integration-attempts.json) · [离线恢复](../reports/codex/r2/offline-drill.json)

主线 f9943c3 已合入云端 a785455。整合前同一内容树通过默认浏览器调度。合并后 107 项项目测试、132 项验证、15 项 Node 和单上下文下 28 项浏览器测试通过，保留默认并发出现的切换视图读数失败。新增复核测试后项目测试为 112 项。从正式包重建的两份 GLB 和 14 份数据逐字节一致。两份 BLEND 哈希改变，绑定各自哈希后回读受检字段一致。正式发布物保持原样。

### 正式资产与 SHA-256

SHA256SUMS 登记其余 13 件。清单自身的摘要也列在下表。下载后可运行 `python tools/check_download.py 下载目录`，以可信的 Git 回执为准，无需本机重新生成原始发行件。

| 资产 | 字节 | SHA-256 |
|---|---:|---|
| [ATTRIBUTION.txt](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/ATTRIBUTION.txt) | 774 | `1676e189bc22695f55f7f92b183db990a0fe5f03ca65a418c96d443cf6349d7b` |
| [BodyParts3D-IS-A-inputs.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/BodyParts3D-IS-A-inputs.zip) | 144,197,883 | `52b1c70fcad5d7cfe65a993ca1131742b24b74dc30502299d20b3e45ae113a1b` |
| [HealthHub-Renal-3D.html](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-Renal-3D.html) | 1,502,479 | `92edd32ae5467e55b31afeeb1250ddf236685f180bf5d0a2d5965c0c17e10a10` |
| [HealthHub-atlas.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-atlas.zip) | 71,937,847 | `fdbceed44ec485387d81ceaa3e367bacabb43c5dd3e7243cc068e1b37543801f` |
| [HealthHub-evidence.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-evidence.zip) | 1,338,833 | `4081122693e90c2b61e3057a5c1312df99918a44ca036b0a9d039d26edc80f15` |
| [HealthHub-independent-review.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-independent-review.zip) | 1,747,398 | `39c8b2294aa0b214de95571040ad43de9f1557518bd4daaad9747259f06a0955` |
| [HealthHub-reports.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-reports.zip) | 805,488 | `23dee481a0305ddefcc0099e1aa8b260615d5f6b0190177dbe92de925b6c7599` |
| [SHA256SUMS](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/SHA256SUMS) | 1,107 | `20331c6c48d225bab524c1d1481478f632113c0e6a04a08b16c8e6270755202c` |
| [body.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/body.blend) | 149,405,290 | `87ed60395cb7cb5bc0936540f546afe905d8650f7d9dc68608194d90bcc5f8b5` |
| [body.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/body.glb) | 147,830,256 | `3ce4807b479eb36dbf214de5dfe18969c92cd27e0b0f7c96c439a4c33882f156` |
| [build.json](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/build.json) | 2,344 | `6da5aeefb69d776e75d57a6584c18866661b11a233c77e09a996943937e4363c` |
| [renal-cycle.webp](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/renal-cycle.webp) | 821,118 | `78bc5d30c9f275f8528f8e3149ca1d5215fc91522b84a1434e667350c4a30285` |
| [renal.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/renal.blend) | 573,273 | `2df9fa063dca16d9596a81345bc72f9bd6faac71699d8895f7122a98c1ca5b94` |
| [renal.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/renal.glb) | 473,292 | `328eaeee3e7ed6b7c1364839b98f6e6395b2174973ca7e02bd43568f43bffd54` |

## 2026-12-31 整合

云端 [PR #2](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/2) 的完整公开候选复核为 f9120139895d579c43e167a93b0e49e343232a4f，已随 [PR #4](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/4) 的 5382bd7a2a01b680b9788a8e6ee3e1b8eccd99e3 合入 main 的 caa470d。Codex 在 [PR #3](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/3) 集成对应主线，未改动独立核验程序或云端报告。集成提交 1615d6a，几何构建 8e24a15，查看器 a4b9916。正式发行上传和回下载由单独记录确认。

- [独立结论](../reports/claude/RECHECK.md)与[生产复核](../reports/codex/acceptance/RUN.md)。软件、数值、资产完整性和提示符合本次工程范围。所有 2,234 个网格和 FMA 关系保留，原始 G_PAIRS 仍失败。四对源标注冲突已在 [中文检索表](../reports/codex/acceptance/organs.csv)、Blender、GLB 与查看器中提示。原始网格的[自交筛查](../reports/codex/acceptance/self-overlap.csv)按各 FJ 统计，肾区 11 件均无检出的异常接触。
- [构建方测试](../reports/codex/acceptance/integrated-tests.txt) 52 项，含新增 5 项 R1 独立检验。集成验证套件 111 项、零跳过，含 16 项调节模型测试。Node 15 项、Chromium 28 项另行通过。云端原始复核覆盖候选版与 0b437f7。本机复核新序列化和警示层。见 [预检差异](../reports/codex/acceptance/preflight.json)与[发行步骤](PUBLISH.md)。
- [R1 独立复算](../reports/codex/acceptance/R1.md)覆盖两种边界、延迟、临界增益、300 s 脉动和反例。未经人体数据校准。正式双肾动画仍使用 v1 的原始无调节 RCR 合成信号。

## 早期候选的历史记录

下文保留初次交接时的检查数量与阻塞。后续独立复核已补齐所有候选文件，旧的 G_DUPLICATE 判断由明确的同形来源追溯和警示取代。请以上面的复核结论为准。

**以下为当时的交接记录。已发布[候选版 healthhub-v0.1-rc-e1b9cd577d](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-v0.1-rc-e1b9cd577d)，当时尚待完整独立复核。** 全身专项有一项未通过，保留原始记录。当时未发布正式版。

[本批次数字与复现命令](../reports/codex/RUN.md) · [拓扑勘误与重复源追溯](../reports/codex/RECHECK.md) · [本机集成复测](../reports/codex/integration/README.md) · [中文器官索引](../reports/codex/acceptance/organs.csv) · [双肾动画](../reports/codex/renal-cycle.webp)

### 版本和交接边界

- 主仓库 [liuyn138-glitch/Ultimate-Human-anatomy](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy)，初始 main 为 034306250338c8127a37b88898e805ab501b0a51。[PR #1](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/1) 已合入 main，合并提交 18cbc97072e8821492605f2e6995369368896422。
- Blender 5.3.1 的生产批次为 release-03。几何构建代码 ed101c17550636174e1136ce1ccbcc661077cf7f，候选源码与远端标签均锁定 [e1b9cd577dc1201eae2b95ef1598a7884b789ba5](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/e1b9cd577dc1201eae2b95ef1598a7884b789ba5)。发布后未改原资产。
- 云端 [PR #2](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/2) 来自主仓库 claude/healthhub-v01，审查版本 eed8c99756cf4bf8ccf99f26556bf9199e20f6af。其[原始状态](../reports/claude/STATUS.md)覆盖候选提交及当时可得的 7 项登记资产，另有 SHA256SUMS。肾区 GLB、场景和示例数据的摘要已与相应记录比对。其余四项大型资产当时缺失。保留云端原文和草稿状态，不能把后来的本机复测计为云端通过。
- 集成分支 codex/healthhub-v01，[PR #3](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/3) 暂存待复核。5a03187 记录源重复、拓扑与慢支路修正，3f72ec8 同步 main，60368ef 集成已审查的 78 个文件，b460565 修正播放启动时的负帧差并提供离线演示构建和 Windows 验证入口。验证代码和独立原报告与云端提交逐字节相同。查看器变化只涉及时间控制及相应的可重建 HTML。既有波形和静态模型未改。
- 正式版仍需托管云端按完整发行摘要复测，独立确认 5 对源几何重合、全身警告、极长时间常数修正和浏览器回放。保留所有 FJ，禁止为使测试转绿而删除几何或放宽独立规则。双方验收完成后再从同一集成提交制作正式版。

### 发行文件与回下载

2026-12-31 核验 GitHub Release 504537831，isDraft 为 false，isPrerelease 为 true。补传时仅上传缺件，没有覆盖或删除已有文件。首次整包下载中断后改用官方 Releases API 分段重试。草稿与无登录公开入口各自下载到独立目录，分别以 tools/receipt.py 验证名称集合、长度和 SHA-256。每轮均为 **12 项，516,795,651 字节**，全部一致。[逐项回执与资产 ID](../reports/codex/integration/release.json) · [原始来源锁](../reports/codex/sources.lock.json)。

HealthHub-evidence.zip 是供快速复核的证据包。完整全身复核须取齐全部文件。SHA256SUMS 登记其余 11 项，最后一行给出清单自身的独立摘要。

| 下载 | 字节 | SHA-256 |
|---|---:|---|
| [renal.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/renal.blend) | 573,273 | `19a63227f3de533be4ff0a4c1bca92ef612109802d24342c97ca63c973f1075a` |
| [body.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/body.blend) | 149,401,715 | `3bf67d16259b99ba0ed52846f80d6fcdc292af0b54b5bfa61893a638de4f725c` |
| [renal.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/renal.glb) | 473,292 | `328eaeee3e7ed6b7c1364839b98f6e6395b2174973ca7e02bd43568f43bffd54` |
| [body.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/body.glb) | 147,826,360 | `54b5658b4ef0661f374097f2b922ea4e3dddf00033571db8a8aeec69af3ce169` |
| [renal-cycle.webp](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/renal-cycle.webp) | 821,118 | `78bc5d30c9f275f8528f8e3149ca1d5215fc91522b84a1434e667350c4a30285` |
| [HealthHub-evidence.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/HealthHub-evidence.zip) | 1,047,221 | `017ccfad09bf4b76bc74d336ccd896b18eddbe34c92b3746e37972a4e66a4bad` |
| [HealthHub-atlas.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/HealthHub-atlas.zip) | 71,937,745 | `5ddef4e99289dd8569f25e99dbaf719cb7342fa1c9b3ecda5fbc2fad9927d014` |
| [HealthHub-reports.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/HealthHub-reports.zip) | 513,876 | `2ba703ef366bd5ee687a4eaf300beb545a3e72c59ae66e34999160c37af1811f` |
| [BodyParts3D-IS-A-inputs.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/BodyParts3D-IS-A-inputs.zip) | 144,197,788 | `d175ee73256c0db3fb48a857d727b455b302090ae38b7a616f7a65989617ff58` |
| [build.json](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/build.json) | 1,669 | `687373631dc6e781d79a0e19de408c9bc769244df07bc0d1877cf27cd8ea6553` |
| [ATTRIBUTION.txt](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/ATTRIBUTION.txt) | 678 | `cc3af3b0eb6fd8b785e5c180deaffb13e58d6ba33d58e8f3341608e419ecfb9d` |
| [SHA256SUMS](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/SHA256SUMS) | 916 | `1f5ba5bc67d614e7edb8c76d1b389e4bc46a3e798a71ac167299c04ab7b491ad` |

### 结果摘要

- 全身 2,234 个 FJ、2,229 种有序几何签名，肾区 8 项结构共 11 个 FJ，缺件 0。肾区逐 FJ 同坐标归并后，全部单分量且无边界边。原始索引统计和复核值并存。全身 G_DUPLICATE 失败来自 5 对上游同几何 OBJ。查阅[完整检查项目](../reports/codex/local-atlas-audit.json)。
- 压差固定的合成 0D 周期模型，平均入口和出口流量相同。对称组左右 9 / 9 mL/s，左近端阻力翻倍组为 7.5 / 9 mL/s。联合最大瞬时残差低于 6×10⁻¹³ mL/s。不能据此推断实际个体、滤过率或三维流速。
- 集成版项目单元测试 35 项、验证套件 89 项、Node 15 项、Chromium 28 项均通过。肾区资产审查有 59 项通过、2 项警告、1 项不适用。全身另有 54 项通过、6 项警告、1 项不适用、1 项失败。各套件有重叠，数字不相加。
