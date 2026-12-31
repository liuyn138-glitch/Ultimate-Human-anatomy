# Ultimate-Human-anatomy

**Ultimate Human anatomy · HealthHub v0.1**　从全身解剖图谱出发，追踪一条可复算的血流路径。

左右肾接受同一条脉动压差曲线。如果只把左侧近端阻力加倍，左右肾的平均流量、瞬时流入和静脉回流分别怎么变？这个仓库为每一侧保留结构 ID、模型方程、参数、时间序列和检验结果。第一版使用参考解剖与合成工况，仅用于教学和研究。

[Codex 完整任务书](prompts/CODEX.md) · [Claude Code 完整任务书](prompts/CLAUDE.md) · [数学模型与文件约定](docs/MODEL.md) · [后续工具路线图](docs/TOOLS.md) · [提交与发布](docs/PUBLISH.md)

## R3 研究预览 · 脉搏波实验室

[下载中文离线实验台](https://raw.githubusercontent.com/liuyn138-glitch/Ultimate-Human-anatomy/ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781/examples/r3/HealthHub-Pulse-Wave.html) · [七页中文指南](reports/codex/r3/HealthHub-R3.pdf) · [研究报告](reports/codex/r3/README.md) · [方程与边界](docs/r3/MODEL.md) · [一条命令复算](reports/codex/r3/REPRODUCE.md) · [草稿 PR #19](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/19)

把 [HealthHub-Pulse-Wave.html](examples/r3/HealthHub-Pulse-Wave.html) 保存到本机后双击打开。点击「回波到中点」，在约 29 ms 处切换末端阻力。再给流量仪加 5 ms 延迟，比较物理波与观测曲线。模型对照页展示了两种均流相同、出口谐波却明显不同的情形。

单根一维弹性管与三元 Windkessel 双向耦合。页面使用预计算的合成场和公开数值基准。压力波、截面积和流量均来自计算。结果不涉及个体诊断或三维流场。研究分支保留[未复现项和首次失败](reports/codex/r3/failures/README.md)，原正式版和研究预览的资产保持不变。

## 打开三维模型

[正式版 14 项资产与校验清单](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-v0.1.0) · [状态与版本记录](docs/STATUS.md) · [双肾动画](reports/codex/renal-cycle.webp) · [本机复测](reports/codex/integration/README.md)

**直接体验**　下载 [HealthHub-Renal-3D.html](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/HealthHub-Renal-3D.html) 到本机，用浏览器打开即可离线查看 11 件参考网格和 30 帧合成周期。Blender 5.3.1 场景可分别下载 [双肾](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/renal.blend) 和 [全身](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/body.blend)。[下载与复验记录](reports/codex/acceptance/RELEASE.md)给出核对范围。

也可打开 viewer/index.html，选择「载入 GLB / OBJ」并选取 [renal.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/renal.glb) 或 [body.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/body.glb)。在「结构」面板切换系统，选择肾区和工况后播放。默认 1/4 倍速便于观察，选择 1 倍速对应 1 秒周期。未加载模型时显示示意图。也可在项目根目录运行下列命令，用已下载的肾区 GLB 生成打开即显示真实参考网格的离线页面。

~~~powershell
python tools/offline_demo.py --glb renal.glb --out build/HealthHub-Renal-3D.html
~~~

![双肾三维查看器与合成压力、流量和残差](reports/codex/integration/renal-viewer.png)

**验收范围**　[正式版独立复核](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/a78545595358cef1c79d854c5a2390e4b5611d5f/reports/claude/RELEASE_V010.md)已给出通过意见。[整合报告](reports/codex/acceptance/RUN.md)记录新批次的警示和自交筛查。全身四对原始侧别标注与位置冲突，原始检查仍失败。载入已登记的全身模型后，可在结构栏一键定位这八个对象。图谱保留五对同形结构，勿重复计量。肾区不受这几组问题影响。

[中文结构检索与警示](reports/codex/acceptance/organs.csv) · [R1 调节模型独立复算](reports/codex/acceptance/R1.md) · [整合测试](reports/codex/acceptance/integrated-tests.txt)。R1 使用另一组合成方程，查看器默认播放的 v1 参数和波形不变。

## 后续研究

[双肾端面研究预览](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-ports-v0.2.0-alpha.1) · [离线端面复核页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Review.html) · [Blender 试样](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/renal-ports.blend) · [逐件核验](reports/codex/lumen/RELEASE.md)

下载 HTML 后打开，选择右肾静脉的出口，将切面沿轴移动 2 mm，查看原截面面积怎样变化。八个进出口都在短段上，位置待独立标注。四段之间没有连接。

[体网格研究预览](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-mesh-v0.2.0-alpha.1) · [离线检查页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Mesh-Review.html) · [四段网格 ZIP](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Tetrahedra.zip) · [复验和干净重建](reports/codex/lumen/volume/RELEASE.md)

**从端面追到体单元**　[四面体与逐面通量](reports/codex/lumen/volume/README.md) · [字段与单位](reports/codex/lumen/volume/FORMAT.txt) · [5,952 个端面三角形的数据](reports/codex/lumen/volume/face-flux.csv)。两种分配方式都能保证总量守恒，右肾静脉入口仍有约 6.12% 的流量分配到不同的三角面。结果只针对合成试样。

**进出口一起移动**　下载[离线配对表](reports/codex/lumen/pairs/paired-ends.html)后在浏览器中打开，或直接看[截图](reports/codex/lumen/pairs/overview.png)和[数值复核](reports/codex/lumen/pairs/README.md)。将右肾静脉入口沿约定轴移 −2 mm，15 种出口选择都出现穿插。切换到左肾静脉，可以查看 165 个小间距组合。数据来自同一套人工试样。

[合成参数估计与时钟实验](reports/codex/r2/README.md)复核 10 组 R2 实验。只测流出无法分开识别两个阻力。对单频输入，流量通道的时间错位可能被解释成参数变化。

[管腔开口与流体端面](reports/codex/lumen/VMR.md)复核三个公开工程的 48 个开口。[截面重建](reports/codex/lumen/CONTOURS.md)逐个隐藏 102 处标注，记录插值误差。独立几何研究不改变 v0.1.0 的波形、阻力或场景。

[全身原始表面交叠](reports/codex/lumen/CROSS.md)解释为什么不能直接把图谱当成流体域。[双肾局部端面试验](reports/codex/lumen/PORTS.md)保留四段几何假设、八个候选标注、逐截面复核和失败样例。左肾静脉候选距原左肾动脉最近约 0.064 mm，需优先复核。

[Blender 场景与端面图版](reports/codex/lumen/SCENE.md) · [二维通量模板与守恒试验](reports/codex/lumen/PROFILES.md) · [离线复核页与双人比较](reports/codex/lumen/REVIEW.md)。八处端面均为待复核的研究假设。

## 从哪里开始

**本地只运行 Codex。Claude Code 仅在 Anthropic 托管的云端会话中工作。** Codex 使用中文任务书，Claude Code 使用英文任务书，两者可以并行启动。GitHub 负责交换版本、验收记录和经许可的模型文件。

| 负责人 | 执行环境及分支 | 交付物 |
|---|---|---|
| [Codex](prompts/CODEX.md) | 本机 HealthHub-Codex · codex/healthhub-v01 | 自动获取图谱、Blender 5.3 建模、血流求解、集成、核验和发布 |
| [Claude Code](prompts/CLAUDE.md) | [Claude Code 云端](https://claude.ai/code) · 平台授权的独立分支 | 独立推导和复算、错误注入、交互查看器、图谱核查和审查记录 |

### 启动本地 Codex

在本地 Codex 中发送以下中文指令。

~~~text
正式启动 HealthHub v0.1。请在本机将 https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git 克隆到 HealthHub-Codex，或核对远端后安全复用已有副本，保留现有修改。先读取 AGENTS.md 和主仓库最新版 prompts/CODEX.md，按中文任务书完整执行。

我授权你自动下载官方 BodyParts3D，调用本机 Blender 5.3，建立全身与双肾三维模型，完成双肾血流模拟、测试及公开成果发布。Claude Code 仅在云端运行，禁止在本机安装、启动或连接它。通过 GitHub 审查其独立分支或来自 Fork 的 PR，核对版本后集成。不要变更仓库权限。云端成果未就绪时继续本地工作。现在开始执行。
~~~

### 启动云端 Claude Code

在 Claude Code 网页端选择 Anthropic 托管的云环境，如果绑定账号与应用有主仓库写权限，选择本仓库的 main。若只有读权限，可在账号持有人授权下选择已同步的 Fork，从其 main 开始，最终通过 PR 交回主仓库。详见[跨账号交接流程](docs/PUBLISH.md)。请勿选择 Remote Control、连接本机文件夹或转移到本地终端。发送以下英文指令。

~~~text
Run HealthHub v0.1 exclusively in this Anthropic-hosted Claude Code cloud session for liuyn138-glitch/Ultimate-Human-anatomy. If hosting cannot be confirmed, stop before running commands. Never access my computer or use a local fallback. Read CLAUDE.md and AGENTS.md and execute prompts/CLAUDE.md in full. Start with the committed examples. Check delivery permissions first. Use an authorized upstream feature branch or the explicitly selected authorized fork and prepare a PR to upstream main. If read-only, report that limitation immediately. Do not change permissions. Report the actual repository, branch, commit and PR status. Start now.
~~~

云端可先用 [renal.csv](examples/renal.csv) 和 [summary.json](examples/summary.json) 开始。正式场景发布后，向云端 Claude Code 发送 “Review the published HealthHub candidate”。两方就绪后，向本地 Codex 发送 “继续集成 HealthHub”。没有常驻代理或自动定时任务。

## v0.1 构建方实测

[正式发行与下载校验](docs/STATUS.md) · [生产批次与研究记录](reports/codex/RUN.md) · [检索表](reports/codex/acceptance/organs.csv) · [波形](examples/renal.svg) · [测试记录](reports/codex/tests.txt)

![双肾血流一个合成周期](reports/codex/renal-cycle.webp)

2026-12-30 在 Blender 5.3.1 用官方 IS-A 4.0 构建并回读全身 2,234 个网格、双肾与血管 11 个网格。两份静态 GLB 已导出再导入。图版、原图、逐帧数据和 0D 实验随正式版提供。独立复核结果与当前批次的差异见 [整合记录](docs/STATUS.md)。

[全身正背面](reports/codex/body.png) · [肾区结构与血管](reports/codex/renal.png) · [系统与坐标约定](docs/MODEL.md)

完整性按这一版全部可用 OBJ 的 ID 计算。神经层主要覆盖头部，肺区可检索气管支气管树和肺血管。没有推补缺失结构。分类用于定位与浏览。已核对 2,234 个 FJ，其中 5 对在官方 OBJ 中共用相同几何，按原 ID 全部保留。肾区 11 个外表面按同坐标归并索引后均无边界边。[全身拓扑审计](reports/codex/RECHECK.md)列出残余问题。请勿由空间相邻性推断连通、阻力或血流方向。

## 复现第一个实验

Python 3.11 或更新版本。模拟和索引仅使用标准库。以下命令从仓库根目录运行，重复运行时请给输出目录换一个编号。

~~~powershell
python -m unittest discover -s tests -v
python healthhub.py demo --out build/demo-01
~~~

| 合成实验 | 左肾平均入口流量 | 右肾平均入口流量 |
|---|---:|---:|
| 左右对称 | 9.0 mL/s | 9.0 mL/s |
| 左侧近端阻力变为两倍 | 7.5 mL/s | 9.0 mL/s |

这里规定两侧的驱动压差。左侧总阻力从 10 变为 12，平均流量下降约 16.7%。右侧的驱动和阻力都没改，所以右侧结果不变。换成固定两侧总流量的约束时，右侧会有不同响应。用浏览器打开本地 [稳态实验页](web/HealthHub-Renal-Lab.html) 可对照这两种约束。

动态计算使用两支零维三元 Windkessel。每一时刻，流入减去流出等于暂存血量的变化率。样例最大离散守恒残差约 5.68 × 10⁻¹³ mL/s。残差用来核对方程实现，无法据此判断真实人体预测是否准确。血流信号通过解剖 ID 绑定到场景，场景颜色表示合成的整支流量。三维管腔速度和壁面切应力仍待后续模型计算。禁止将本项目用于诊断和治疗决策。

## 用 Blender 生成三维模型

程序自动寻找本机 Blender 5.3.x。若安装在自定义位置，可在当前 PowerShell 会话中按实际安装位置指定路径。

~~~powershell
$env:BLENDER_EXE = Join-Path $env:ProgramFiles "Blender Foundation\Blender 5.3\blender.exe"
python healthhub.py probe
python tools/smoke.py
~~~

首次在线运行时获取官方 IS-A 4.0 压缩包和三张元数据表。若已手动下载，在 run 命令后追加 --archive "D:\Downloads\isa_BP3D_4.0_obj_99.zip"。四项输入全部缓存后可加 --offline。首次计算的哈希只用于后续版本复核。

~~~powershell
python healthhub.py run --out build/release-01
python healthhub.py verify --out build/release-01
python tools/deliver.py --build build/release-01
python tools/plates.py --build build/release-01
python tools/privacy.py --build build/release-01
python tools/topology.py --build build/release-01 --out build/topology-01.csv
python tools/source_duplicates.py --build build/release-01 --out build/duplicates-01.json
~~~

- 图版使用外部 Python 的 Pillow 13.0.0 和系统中文字体。隐私复扫使用本地 Git for Windows 随附的 libzstd。重建与验收详见[批次记录](reports/codex/RUN.md)。
- 完整运行的核心产物包括 body.blend、renal.blend、atlas.json、sources.lock.json、renal.csv、summary.json 和构建与回读记录。只做肾区时，run 和 verify 都加 --scope renal。
- 在 renal.blend 中使用实体视图的材质颜色模式，播放 1–30 帧。肾动脉与肾脏显示入口流量，肾静脉显示出口流量，腹主动脉与下腔静脉提供空间参照。
- 缓存位于 data/raw。发现版本差异时另建 --raw 目录复核。运行被打断后可复用已验证输入，保留失败记录并换新输出目录。正式发布前必须检查覆盖、数值、坐标与许可。
- 公开源代码、测试和报告随 Git 提交。经过核查的大型原始数据和派生成果随[同仓库 Releases](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases)发布。不得上传个人医学资料、令牌、私钥、个人路径或工作区缓存。

## 来源与署名

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

[官方数据目录](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html) · [署名说明](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

本仓库的肾区映射选取了官方元数据中 8 个概念对应的 11 个 FJ 编号，新增中英文说明、侧别标识与分组。正式构建时保留来源标记，附加颜色和合成时间序列。上述许可适用于相应来源数据；代码和其他资产的权利须分别核对。
