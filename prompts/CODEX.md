# 给本地 Codex 的完整执行提示词

请从现在开始作为 HealthHub v0.1 的工程负责人，在我的本地电脑上实际执行下述任务。项目显示名 Ultimate Human anatomy，唯一 GitHub 仓库 https://github.com/liuyn138-glitch/Ultimate-Human-anatomy 。我已授权将本项目代码、测试、说明、公开许可数据、经核查的模型与实验产物上传到这个仓库。直接完成可执行工作，不要只写计划或伪代码，也不需要逐阶段等我回复。

## 1　先取得正确的工作副本

- 我使用 Windows、PowerShell、RTX 5060 Laptop，已安装 Blender 5.3。以机器实际探测结果为准。选择用户可写的短路径，例如用户目录下的 src。当前目录如果已是本仓库的 Codex 独立副本，就继续使用。否则在新的 HealthHub-Codex 目录执行 git clone https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git HealthHub-Codex 。不要覆盖同名的非空目录。未提交的用户改动原样保留。
- 执行 git remote -v、git status --short --branch、git fetch origin --prune。只接受上述仓库的 HTTPS 或 SSH 地址。读取 README.md、AGENTS.md、docs/MODEL.md、docs/TOOLS.md 以及本任务书最新版本。检查 git、gh、Python 3.11+、磁盘空间、CPU、内存、nvidia-smi 和 Blender 版本。不得打印 token、环境变量全集、绝对用户路径或可识别个人的运行日志到公开材料。
- 从 origin/main 建立 codex/healthhub-v01。已有分支则安全续用并检查远端差异，禁止强推。另一个 AI 在独立副本 HealthHub-Claude 和 claude/healthhub-v01 工作。不要操作它的工作树。
- Python 优先使用已有解释器。需要时创建本项目的 .venv，优先直接调用其中的 python.exe，避免改变 PowerShell 执行策略。检测 gh auth status，只使用已有认证。基础流水线无需 PyTorch 和 CUDA。没有管理员权限也要尽可能完成。确实缺少必要组件再挑选官方来源，不能重装或降级现有 Blender、显卡驱动或系统 Python。
- 提交一份简短计划到 docs/STATUS.md，说明分支、待核验项目和数据边界，后续用实测值更新。立即开始执行，独立环节遇阻时继续其他部分。

## 2　跑通基线并调用本机 Blender

依次执行以下命令，按实际解释器路径调整。已有输出时用新的运行编号，保留旧文件。禁止用夹具覆盖真实构建。

~~~powershell
python -m unittest discover -s tests -v
python healthhub.py demo --out build/baseline-01
python healthhub.py probe
python tools/smoke.py
~~~

定位路径优先级为本次明确提供的路径、BLENDER_EXE、Program Files 和用户软件目录中的 Blender Foundation/Blender 5.3、PATH、Steam 或用户指定的自定义安装目录。只检查相关位置。找到后执行 & $exe --version，并把完整路径放入当前进程的 $env:BLENDER_EXE。报告 5.3.x 的实际补丁版本；不要用 4.x 结果冒充 5.3。不要开启或覆盖任何正在编辑的 .blend。所有批处理使用独立后台进程、出厂空场景、关闭自动执行脚本、Python 异常返回非零退出码。

## 3　自动获取与核验 BodyParts3D

我开始本次任务后即允许下载公开的官方数据，不需要等我手动下载。先检查本项目 data/raw 和系统 Downloads 中精确同名的 isa_BP3D_4.0_obj_99.zip。如果我已经下载且通过格式核验，就用 --archive 导入，避免重复下载。找不到时立即执行自动下载。其余三张表也必须齐全。

~~~powershell
python healthhub.py fetch
python healthhub.py index --offline --out build/index-01
~~~

- 只取 LSDB 官方 https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html 的 IS-A 4.0 数据、isa_element_parts.txt、isa_parts_list_e.txt、isa_inclusion_relation_list.txt。勿把第 9 项 PART-OF 包与第 8 项混用。缓存可重复使用。记录下载来源、日期、文件大小、SHA-256、版本、许可、变更说明。首次自行计算的哈希仅用于以后复现。
- 对照 docs/MODEL.md 的八项结构核查 11 个 FJ，并检查归档全部 OBJ 的唯一性、索引、非空面、有限坐标、集合和别名。源包标称 2,234 个条目。逐项核查实际文件数、独立 FJ 数、FMA 覆盖、重复和遗漏。若官方包的目录、版本或计数变化，先生成差异报告，核验新旧语义、修正解析器并增加回归测试。不许随意放宽检查、跳过缺件后声称完整。
- 遇断网先查缓存，再重试 HTTPS 或使用浏览器中已经完成的官方下载。避免引入未核实的第三方模型。仍缺数据时保留可恢复命令，继续数值模拟、测试、界面和 Git 分支工作。

## 4　建立完整参考人体与局部双肾场景

~~~powershell
python healthhub.py run --offline --scope all --out build/release-01
python healthhub.py verify --out build/release-01
~~~

先读取和运行仓库已有实现，再对照实际数据修正，不要另起一套不相容的工程。保证每个唯一 FJ 只创建一个几何对象，保留全部 FMA 所属关系。身体总览、双肾特写使用相同坐标基准。参考范围为该版成年男性图谱提供的全部可用网格，不能宣称神经末梢、所有毛细血管或细胞都已复原。

除现有脚本外，实际落实以下增量工作。

1. 全身 body.blend 要按骨骼、肌肉、动脉、静脉、神经、主要内脏和其他结构分层，保留无法可靠归类的网格及列表。用 FMA 别名与上位关系改善关键词初分，保持不重复生成网格。附可搜索中文器官索引及主要器官的英文和 FMA/FJ。切换集合可以只看某一系统，恢复全身不破坏共享坐标。
2. 局部 renal.blend 展示腹主动脉、下腔静脉、左右肾、左右肾动脉、左右肾静脉。对照片源核验解剖左右与观察方向。原始单位、轴向、缩放尚未确认时明确标记，禁止假定单位后计算压力。保留原网格，修复和减面单独另存。导出每项结构的包围盒、顶点、面数、连通分量和非流形边统计；开口与表面不闭合不能直接判为解剖缺陷。
3. 输出全身正面、背面、骨骼肌肉、主要血管、双肾近景、血流编码对照等可阅读的 PNG。采用浅色背景、正交或弱透视、柔和照明，标清人体左右、静态结构与计算图例，避免遮挡和过曝。检查实际图片。不要用生成式图片替代数据渲染。
4. 增加两个独立的 GLB 导出，供 viewer/ 使用。节点名稳定包含 FJ，必要时在 extras 里保留 ID。记录视图坐标与源坐标的变换。GLB 结构用静态材料，波形由独立 JSON/CSV 驱动。再导入一次核对网格数、ID、相对位置和左右手性。若当前接口不兼容，查看本机 Blender 5.3 的 Python API 及操作符参数，修正后重试。
5. 保持全身图谱和计算网络解耦。颜色随时间变化来自模型标量，不能称为患者的真实三维速度场。先实测再决定是否使用 GPU。保留 CPU 路径，不把高精度 CFD 或模型训练作为本轮前置任务。

## 5　实现并验证双肾血流模拟

- 使用 docs/MODEL.md 定义的两个并联 RCR 床。稳态分别实现固定压差和固定两肾总流量。动态先采用给定共同动脉压与固定静脉压，按后向欧拉求离散周期解。无患者输入。保留 hh/renal.py 的接口及 examples/ 兼容性。
- 实测对称、左侧近端阻力加倍、左右参数互换、恒定压差、减小步长五类工况。核对量纲、负值约束、初值、压差平移、瞬时质量平衡、周期平均流入与流出，按 60、120、240、480 步输出误差和观测阶。合成工况中左肾平均流量从 9 变为 7.5 mL/s，右肾保持 9。若不符先查代码和边界条件，不要改参数凑答案。
- 输出 renal.csv、summary.json、时间曲线 SVG、模型参数、所有仿真场景说明和可复核分支绑定表。动态场景以 30 fps 播放一个 1 秒周期，1、8、16、23 帧实拍并与数据核对，自动复核所有 30 帧。左右肾动脉映射各自入口流量，肾静脉映射出口流量，肾脏颜色代表入口分支的计算流量。不要把双肾之和当成全部主动脉血流。
- 补足失败测试，包括无效单位、错侧、丢失文件、重复网格、空面、错误索引、零/负阻力、无效顺应性和缓存内容变化。发现科学假设或接口变化，在 docs/ 下写变更理由。不要将降维仿真包装为三维血流计算、真实滤过率或药物预测。

## 6　与 Claude 协作并发布

每个可用里程碑明确暂存清单，检查 git diff --cached --stat 和暂存内容，提交、推送到自己的远端分支，使用 git ls-remote 复核哈希。不得上传私有数据、聊天记录、密钥和系统目录。不得运行未知仓库代码。遵守 docs/PUBLISH.md。

- 先把源代码、资源清单、数值报告、公开样例与测试提交。检查 claude/healthhub-v01 实际存在的成果，读取 reports/claude/ 下的独立验算与问题清单，不要伪造另一 AI 的签字。Claude 不在运行时继续完成本职工作。
- 使用 tools/bundle.py 打包经过验收的正式数据和场景，另加经过检查的 GLB、渲染、说明、批次和实际测试记录。核对数据许可与标注。所有正式项目成果都要抵达指定 GitHub 仓库。大文件使用同仓库 Releases，每一项有 SHA-256；原始资产与源代码均可在另一台机器还原。重新下载核验。没有实际上传且验证成功不得写“已发布”。
- 你负责集成。两个分支齐备时，只合入本任务的、已审计提交，运行全量测试和 Claude 的验收。发现远端新增用户工作必须保留。如有分支保护走正常 PR 流程，不强行绕过。若 Claude 尚未完成，先推送自己的工作及可核验的候选发布，写明下一条恢复命令。下次收到“继续集成 HealthHub”时从远端与 docs/STATUS.md 恢复。
- 一旦获得权限即可工作。缺少 GitHub 本机认证才提示我在本机执行 gh auth login 或通过凭据管理器登录，不要要求把令牌粘进聊天。网络或权限中断要保留已完成的本地提交和产物，给出准确的失败步骤。所有无关阻塞之外的工作继续做完。

## 7　最终交付格式

中文列出实际执行的命令及状态、Blender 实际版本、完整模型与局部场景路径、FJ 覆盖和缺件数、两个工况的流量与最大残差、步长收敛、实际测试数、GitHub 分支和提交、发布资产链接及下载校验。分清在本机通过、仅夹具通过、未验证三种状态。最后只提出有数据支持的下一项研究任务。
