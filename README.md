# Ultimate-Human-anatomy

**Ultimate Human anatomy · HealthHub v0.1**　从全身解剖图谱出发，追踪一条可复算的血流路径。

左右肾接受同一条脉动压差曲线。如果只把左侧近端阻力加倍，左右肾的平均流量、瞬时流入和静脉回流分别怎么变？这个仓库为每一侧保留结构 ID、模型方程、参数、时间序列和检验结果。第一版使用参考解剖与合成工况，仅用于教学和研究。

[Codex 完整任务书](prompts/CODEX.md) · [Claude Code 完整任务书](prompts/CLAUDE.md) · [数学模型与文件约定](docs/MODEL.md) · [后续工具路线图](docs/TOOLS.md) · [提交与发布](docs/PUBLISH.md)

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

## 初始版本实际验证了什么

| 模块 | 已有证据 | 还需在目标电脑上完成 |
|---|---|---|
| 双肾数值实验 | 已生成 2 工况 × 2 侧 × 240 步，共 960 行。14 项单元测试通过，包括守恒、步长收敛、几何缺件及发布门槛 | 独立求解、误差审计与故障注入 |
| 三维场景 | 在 Blender 4.3.2 用 11 个目标测试网格和 1 个对照测试网格完成保存、回读与 6 组信号各 30 帧核对 | 用本机 Blender 5.3.x 导入官方图谱，检查实际覆盖、侧别、单位和坐标，导出 .blend、GLB 及静帧 |
| 数据与发布 | 下载与索引程序、来源锁定、打包程序和发布流程已提供 | 实际下载与版本比对、发布模型、回下载验算、确认 GitHub 资产清单 |

测试网格是四面体，不含人体几何。全身完整性的判据是选定版本中所有可用 OBJ 的覆盖率。该判据不保证有人体中的每条微血管、全部人群变异或可用于计算的管腔内表面。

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
$env:BLENDER_EXE = 'C:\Program Files\Blender Foundation\Blender 5.3\blender.exe'
python healthhub.py probe
python tools/smoke.py
~~~

首次在线运行时获取官方 IS-A 4.0 压缩包和三张元数据表。若已手动下载，在 run 命令后追加 --archive "D:\Downloads\isa_BP3D_4.0_obj_99.zip"。四项输入全部缓存后可加 --offline。首次计算的哈希只用于后续版本复核。

~~~powershell
python healthhub.py run --out build/release-01
python healthhub.py verify --out build/release-01
~~~

- 完整运行的核心产物包括 body.blend、renal.blend、atlas.json、sources.lock.json、renal.csv、summary.json 和构建与回读记录。只做肾区时，run 和 verify 都加 --scope renal。
- 在 renal.blend 中使用实体视图的材质颜色模式，播放 1–30 帧。肾动脉与肾脏显示入口流量，肾静脉显示出口流量，腹主动脉与下腔静脉提供空间参照。
- 缓存位于 data/raw。发现版本差异时另建 --raw 目录复核。运行被打断后可复用已验证输入，保留失败记录并换新输出目录。正式发布前必须检查覆盖、数值、坐标与许可。
- 公开源代码、测试和报告随 Git 提交。经过核查的大型原始数据和派生成果随[同仓库 Releases](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases)发布。不得上传个人医学资料、令牌、私钥、个人路径或工作区缓存。

## 来源与署名

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

[官方数据目录](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html) · [署名说明](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)

本仓库的肾区映射选取了官方元数据中 8 个概念对应的 11 个 FJ 编号，新增中英文说明、侧别标识与分组。正式构建时保留来源标记，附加颜色和合成时间序列。上述许可适用于相应来源数据；代码和其他资产的权利须分别核对。
