# HealthHub v0.1.0 发布后复验

[正式版](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-v0.1.0)在 2026-12-31 05:42:16 UTC 公开。[标签提交](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/aca5ab771d13e4b262ff5c427ba51c3d805af4c8)与构建清单的 source_commit、远端标签和 GitHub 发行目标一致。批次 release-04。**工程发布条件满足，原始解剖来源仍有 G_PAIRS 失败。** 详见[生产验收](RUN.md)。只用于参考和合成实验。

## 文件与测试分别对照

| 受测对象 | 实际核验 | 记录 |
|---|---|---|
| 正式标签 aca5ab7 | 14 件，共 520,637,382 字节。草稿按发行 ID 下载，公开后在另一个空目录匿名重新下载。两次 ID、文件名、长度、SHA-256 全部匹配，含清单自身 | [逐件回执](release.json) |
| 打包目录、回下载草稿和公开下载 | 都用 Blender 5.3.1 重新开两个场景。三次比较报告逐字节相同。验证套件 111 项全过，0 跳过。全身原始审计 55 通过、9 警告、1 失败、1 不适用。肾区 60 通过、3 警告、1 不适用。两组共 130 条，无缺件或未运行 | [正式版差异报告](release-proof.json) |
| 公开 HTML 与 GLB | 单个 HTML 从文件系统离线打开，自动显示 11 个肾区部件，第 1 帧对应第 240 步，播放暂停后实测第 6 帧，无外部请求或页面错误。另以全身 GLB 确认 2,234 个部件、437 个肌肉层对象、全部 21 个警示和肾区切换 | [实模浏览器检查](body-public.json) |
| 合并 PR 6 的 dd88223 | 在同一组公开下载上，复用未改的全身审计和同 SHA 场景。重跑肾区、数值、R1、Node、浏览器、svZeroDSolver 和故障注入。119 项验证全过，无跳过或省略。15 个 Node 测试和 28 个 Chromium 测试另计 | [执行记录](pr6-suite.json) · [全部阶段比较](pr6-proof.json) · [浏览器明细](pr6-browser.json) |
| 后续验收工具 | e49632c 基础上增加按模块绑定的验收和独立回执校验，项目测试 69 项通过，其中包含合成输入与失败测试 | [项目测试清单](post-tests.txt) |

正式发行的 111 项执行中，svZeroDSolver 和浏览器没有随同一个命令启动。上表后续运行已带齐两项，明确用的是合并 PR 6 的代码。三组计数对应不同版本和重叠范围，不能相加。浏览器为 Chromium 159.0.8154.113 软件光栅化。没有在物理手机、Safari 或 Firefox 上验证。

## 合并后的云端复核

[PR 6](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/6)已由主仓库合并。取证 SHA 为 e2b5e1dda4b8b559b896f43e4b363acc765b8a76，基线 aca5ab7。完整差异限于 validation、reports/claude。云端[复核报告](../../claude/REVIEW_PR3.md)记录了另一次官方输入重建。两个 GLB 和检索表摘要一致。报告没有宣称对最后上传的 14 项做过独立下载。上述回下载由本机整合方完成。

本机以 6 个进程运行已审阅的独立三角形算法。2,234 行与[云端表](../../claude/results/self_intersection.csv)逐项一致。对不共顶点的 21,637,147 对候选，5,453 对命中，涉及 248 个 FJ。其中肾区 25,020 对均未命中。与生产方穿插、共面、点线接触合计相符。此项不包括共顶点三角形、重合面或不同 FJ 之间的关系。

PR 6 的 20 项 R1 测试通过，包括原先漏检的小根、切根和非正步数。11 组实验通过，本机再次用独立实现复算的 JSON 与 [PR 5 记录](r1-independent.json)逐字节相同。此处仅说明这 11 组实验的结果不受修订影响。过窄转折仍可能漏检。v0.1.0 的 RCR 动画不调用研究用 R1 求解器。

## 本机第三方数值对照

使用 [SimVascular 官方求解器](https://github.com/SimVascular/svZeroDSolver)的 [svzerod 3.2](https://pypi.org/project/svzerod/3.2/) Windows CPython 3.12 轮包。SHA-256 为 6fb927a5d3edf8938bf0fb876822bf86a18ef90828529c154a3c846552d2c159。复核了来源、发布摘要、打包内容和 Python 绑定，使用本项目隔离环境，NumPy 2.3.5、pandas 3.0.1。没有把求解器加入基础流水线。

固定压差对称、固定压差左侧近端阻力翻倍、给定两侧总流量且左侧近端阻力翻倍，各跑 25 个周期。每周期分别取 60、120、240、480 步。8 组曲线的 [32 个最大绝对误差](svzerod-local.json)与[云端](../../claude/results/svzerod.json)对应值相差最多 1.43×10⁻¹⁴。最细一档的压力误差上界 1.123×10⁻⁴ mmHg，流量误差上界 5.613×10⁻⁵ mL/s。最后一次加密的观测阶在 1.99988 至 2.00004 之间。该阶数对应第三方时间积分。v1 生产求解器采用后向欧拉，实测接近一阶。全过程没有真实灌流测量。

## 复算与适用范围

[发布指南](../../../docs/PUBLISH.md)包含下载、摘要、脚本、Blender 回读与已知原始失败的处理。项目测试使用 Python 3.12.14。Node 24.24.0、npm 11.11.1、Playwright 1.63.0、Three.js 0.188.0、esbuild 0.28.2。前一次分开跑浏览器时使用本机已有 Playwright 1.62.1。完整运行采用官方登记版本，仅指定安装好的 Chrome 可执行程序及隔离的临时目录，未改测试断言。全身原始审计进程退出码保持为 1。逐条比较时只有预期的文件摘要和清单计数变化，未豁免其他失败。

演示模型、合成参数、数字验证、外部血管研究应分开解释。[后续几何研究](../lumen/CONTOURS.md)不属于 v0.1.0 发行包。
