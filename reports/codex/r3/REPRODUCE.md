# R3 离线体验、校验与完整重算

[研究结果](README.md) · [协议原件](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/abc2dc87491026c412d38fe1e932c75e0463056d/docs/r3/PROTOCOL.md) · [首次失败记录](failures/README.md) · [跨平台交接](../../../docs/r3/HANDOFF.md)

## 只看结果

[下载单文件](https://raw.githubusercontent.com/liuyn138-glitch/Ultimate-Human-anatomy/ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781/examples/r3/HealthHub-Pulse-Wave.html)，保留 `.html` 后缀，用浏览器从磁盘打开。仓库中的路径为 [examples/r3/HealthHub-Pulse-Wave.html](../../../examples/r3/HealthHub-Pulse-Wave.html)。打开后页面上方的核对状态和实验说明可帮助识别数据完整性。切换三种负载、观察回波、施加观测时差、下载 CSV 都不需要网络。SHA-256 为 `1a95f8afc2608fddeabbc2f1df4aed372f7e52e4c0620650c6475ecfaaffeda4`。

## 一条命令重建全部本地 R3 试验

在当前研究分支的干净检出目录运行。需要 Windows x64、标准 CPython 3.12 和支持 `--python` 的 pip、Node.js、Chrome 及 Git。先把 Node.js 和 Python 放在当前终端可用的路径。`build/my-r3` 必须是新目录，建议留出 2 GB 以容纳依赖、过程记录和缓存。不需要管理员、Blender、CUDA、云端账户或私有数据。

~~~powershell
python reports/codex/r3/review.py --out build/my-r3 --workers 5
~~~

- [统一入口](review.py)调用原有 12 个阶段，并核对数据归档、执行 8 个记录负对照、7 个时间窗测试、5 个归一化测试，复算两个补充研究。最外层回执为 `build/my-r3/review.json`。见[相邻周期和分母](WINDOWS.md)。
- [准备程序](../../../tools/r3/bootstrap.py)只在新目录创建虚拟环境并解包经 SHA-256 检查的 Playwright 和 playwright-core，版本 1.63.0。Python 只取[锁定轮包和哈希](../../../examples/r3/windows-py312.lock)，其中引用[原体网格锁](../../../research/renal_lumen/windows-py312-volume.lock)。采用 `--no-deps --only-binary=:all: --require-hashes`。自动检查常见 Chrome 安装位置，非默认位置追加 `--chrome "D:\Apps\Chrome\Application\chrome.exe"` 并按实际路径修改。
- 准备阶段需要 PyPI、npm 和 Figshare。输入为[原始说明、A 和 B](../../../examples/r3/inputs.json)及[补充登记的胸主动脉包](../../../examples/r3/origins.json)。用 HTTPS 下载并核对长度和 SHA-256。输入不可得时完整流程不能声明通过。也可预先提供这四个文件、七个 wheel 及两个 tgz，分别指定 `--data build/inputs --wheelhouse build/wheels --node-archives build/node-archives`。这里的离线浏览器实验无须这些开发依赖。
- [运行程序](../../../tools/r3/reproduce.py)依次执行最小环境、完整单测、有限体积求解、波形比较、时差研究、文献取样原点、独立收支与空间 ODE、双传感器反演、独立反演检查、生成中文页、离线浏览器和导出核对。浏览器使用独立的 offline 上下文，拦截外部请求并禁止 Service Worker。没有改变系统联网设置。
- 主研究输出在 `build/my-r3/study/replay`。先看 `replay.json` 及各阶段的 `.stage.json` 和 `.log`。受测平台启用 `--exact` 检查生成页与随分支提交的文件是否逐字节一致。错误退出后保留原目录，不在旧结果上续写。其他系统的浮点、字体、浏览器可能导致差异。请保留原始差值和环境，分开判断数值与字节相等。
- 主命令只复算本地研究。历史正式验收、跨 VTK 版本回归、第三方构建和其他作者的提交需要各自的输入与审查，见[旧版](regression/README.md)、[云端](CLOUD.md)、[第三方](cloud/SKYLINE.md)。它们不作为本地重算的隐式前提。

## 快速校验这份记录

在带这份报告的分支或完整源代码快照根目录，使用 Python 3.12 标准库。第一条不需要重算。第二条测试记录损坏时能否被发现。第三条逐文件比对新计算。文件名区分大小写，Git 按 `.gitattributes` 保存 LF。哈希覆盖本次报告、图表、求解器、计算与测试代码、实验输入配置和必要依赖锁。清单本身以 Git 提交为准。

~~~powershell
python -S reports/codex/r3/verify.py
python -S reports/codex/r3/verify_controls.py
python -S reports/codex/r3/verify.py --replay build/my-r3/study/replay
~~~

[校验器](verify.py)先查 [SHA256SUMS](SHA256SUMS)，然后核对受测版本、单测 ID 与跳过、阶段退出、导出摘要和失败计数。它另用 CSV 对每个窗重算归一化关系和全局最大值，从幅相预算复判 1,260 行，再核对探索性试验的执行数。`--replay` 额外检查 40 份归档、38 份估计、40 份轻量文件和 14 份 CSV 下载。新机器上即使数值非常接近，逐字节检查也可能失败。该程序核对的是一份特定版本的记录，不能替代重新求解、外部验证或发行验收。

另有[八种内存负对照](verify_controls.py)及[实际拒绝结果](evidence/record-controls.json)。在不修改原件的条件下，逐一删除阶段、跳过完整测试、篡改时差下的物理摘要、替换下载、隐瞒一次未成功的启动、漏掉收支、清零前缀或把无法判别项改成可用。原件通过，八种篡改均被拒绝。

若只想复现原先的数值和网页，可在另一个目录精确检出以下版本。该提交之后增加了资料核查脚本和报告。要复算相邻周期、RMS 及全套证据，请使用上述统一入口所在的 [4262329acfd9b788e4cd4f7cab3a52fb7d79690c](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4262329acfd9b788e4cd4f7cab3a52fb7d79690c) 或本报告所在的研究提交。受测数值程序和 HTML 内容保持一致。

~~~powershell
git clone --single-branch --branch codex/healthhub-r3 --no-tags https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git hh-r3-study
Set-Location hh-r3-study
git switch --detach ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781
python -m tools.r3.bootstrap --out build/check --workers 5
~~~

### 已有受审环境的局部重跑

下列命令在已安装锁定依赖的解释器下运行。完整入口还需配置好 Playwright 的 `NODE_PATH` 与 Chrome。单独运行求解器不依赖浏览器。每条命令各用新目录。`--only C-match` 只求解静态匹配工况，便于快速检查，不构成完整研究。

~~~powershell
python -m unittest discover -s tests -v
python -S -m tools.r3.test_run build/minimal-new.json
python -m hh.pulse solve --only C-match --out build/one-branch --workers 1
python -m hh.pulse solve --workers 5 --data build/inputs --fetch --out build/new-pulses
python -m tools.r3.reproduce --workers 5 --out build/full-study --data build/inputs --fetch --exact
~~~

## 最终数值实现的实跑记录

2026-12-31 UTC，从 origin 的 `codex/healthhub-r3` 新克隆，起止均无工作树改动。[受测提交](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781) `ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781`。Windows 11 x64，系统版本 10.0.26300，AMD Ryzen 9 8945HX，16 核 32 线程，系统报告 33,341,980 KiB 物理内存。使用 5 个 CPU 工作进程，BLAS 和 OpenMP 各限 1 线程。求解器没有使用 RTX 显卡。下列依赖为本批实际版本。

| 组件 | 版本 |
|---|---|
| Python / pip | CPython 3.12.14 / 26.2.2 |
| NumPy / SciPy / Pillow | 2.3.5 / 1.16.3 / 13.0.0 |
| Numba / llvmlite / psutil | 0.63.1 / 0.46.0 / 7.2.2 |
| VTK | 主环境 9.5.2，兼容性复跑 9.3.1 |
| Node / Playwright / Chrome | v24.24.0 / 1.63.0 / 159.0.8154.113 |

| 阶段 | 耗时 s | 证据 |
|---|---:|---|
| 最小环境 `-S` | 2.765 | [83 通过，118 跳过](evidence/minimal.json)。NumPy、SciPy、VTK 或 Pillow 不可见，各测试列出原因 |
| 完整单测 | 36.216 | [201 通过，零跳过](evidence/tests.json)。另执行标准 [unittest discover](evidence/direct.txt) |
| 主要求解 | 516.406 | [40 项与输入哈希](results/manifest.json) |
| 波形与时差 | 47.015 + 44.419 | [结果检查](results/checks.json) · [反演](results/timing.json) |
| 探索性时间原点 | 63.214 | [额外 400 格 B 组的九周期](results/exploratory_ledger.json)，不在前述 40 项内 |
| 独立空间求解与收支 | 5.774 | [独立重算](results/independent.json) |
| 双传感器估计和核对 | 57.011 + 0.966 | [估计](sensors/sensors.json) · [复核](sensors/verification.json) |
| 生成、浏览器、导出 | 4.762 + 23.005 + 4.150 | [HTML](platform/lab.json) · [浏览器](platform/browser.json) · [CSV](platform/exports.json) |

[12 个阶段及输入准备](evidence/replay.json)耗时 819.188 s，子进程树抽样峰值 RSS 为 906,801,152 字节。[含环境准备的总过程](evidence/wall.json)耗时 839.400 s，含父进程的抽样峰值为 999,915,520 字节。分别约每 0.45 和 0.5 s 采样，可能漏掉短峰，同一共享页也可能被多计。不能作为精确物理峰值或性能承诺。输入约 5.3 MB，输出目录约 206 MB，含环境的整个新目录约 750 MB。

相同检出另用 VTK 9.3.1 的隔离解释器，无 Numba。按[兼容性记录](regression/README.md)替换原锁中 VTK 的一个 wheel，其余 NumPy、SciPy、Pillow 保持不变，执行 `python -m tools.r3.test_run build/vtk931-new.json`。[201 项均通过](evidence/full931.json)，[耗时](evidence/all931.json) 29.139 s，抽样峰值 147,267,584 字节。该项是单测和独立网格复验，未用旧环境重跑全部波动试验。

## 逐字节比较和保留范围

- [本批比较清单](evidence/comparison.json)逐份核对首次修正批与最新干净检出。40 份 NPZ 共 174,829,419 字节，哈希全部相同。38 份带噪估计归档和 40 份轻量结果均相同。运行时间、硬件信息等记录分开管理。体积较大的估计、原始轨迹和外部 ZIP 由命令重建。
- [工作批浏览器](platform/browser.json)与[ed9c3bc 干净检出](evidence/clean-browser.json)的 14 组测试、14 份 CSV、6 张 PNG 均相同。4 种视口宽度、4 个标签页无横向溢出，外部请求和记录的脚本异常均为零。篡改元数据时阻止使用。43,520 行下载包括 32,481 行全场。全场与独立读取原生记录的最大绝对差为压力 $3.46\times10^{-11}$ Pa、流量 $5.25\times10^{-21}$ m³/s 以内。0、+5、−9.95 ms 三种观测下真实量的 CSV 哈希相同。
- [第一版干净检出](evidence/earlier-replay.json) 68a1875 为 193 项、12 组浏览器操作。[第二版](evidence/second-replay.json) e2bb5b2 为 196 项、13 组，原界面和截图放在 [web](web/browser.json)。第二版一张移动截图曾出现[像素差异](evidence/second-comparison.json)。当前页面以 [platform](platform/browser.json) 为准。各版没有加总计分。
- 主求解输出的每项 `trace.npz` 含最后一个窗的端点时序、RK 体积凭据、末态和选定时刻的单元场。`trace` 的 9 列是入口、中点、出口各一对面积和体积流量，接储压、管内容积和远端流出。`receipts` 每行是一个时间步的入口、接口、远端、入口绝对流量的 RK 积分，单位 m³。前面周期仅保留逐窗摘要，需要完整过程时重新运行。重算此前的逐步明细需在该窗进入下一周期前读取内存中的记录。

## 含档案补充的完整复算

为验证统一入口，又从远端新克隆 [4262329acfd9b788e4cd4f7cab3a52fb7d79690c](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4262329acfd9b788e4cd4f7cab3a52fb7d79690c)。使用本地已有的带哈希 wheel、两个 npm 包和四个输入，参数为前述 `--wheelhouse`、`--node-archives`、`--data`，仍在新的虚拟环境安装。仅浏览器隔离运行时断网，未更改机器联网设置。起止版本相同且检出干净。[整套回执](evidence/combined.json)含 7 个外层步骤，其中第一步包含原 [12 个阶段](evidence/combined-replay.json)。全部退出码为零。主研究输出目录层级为 `study/replay`。

外层用时 840.105 s，[包含监测封装](evidence/combined-wall.json)为 840.813 s、抽样峰值 1,005,953,024 字节。[当时的 194 个文件](evidence/combined-verify.json)通过核验。40 份主归档、38 份估计、40 份轻量产物、14 个下载和 6 份补充文件均逐件相同。7 个[时间窗测试](evidence/window-controls.txt)、5 个[分母对照](evidence/rms-controls.txt)及 8 个[记录负对照](evidence/record-controls.json)均通过。文档、第二浏览器记录与 PDF 在此提交之后加入，所以当前清单文件数更大。标准输出保存时由 CRLF 统一为 LF。计算文件按原始字节核对。

与 [ed9c3bc 的浏览器回执](evidence/clean-browser.json)相比，[本次 Chrome 回执](evidence/combined-browser.json)只有截图哈希不同。6 张中 5 张一致。在 1,440 × 1,674 的[传播图](evidence/combined-propagation.png)中，从左上角零起始坐标 (964, 741) 处恰有一个颜色通道相差一个量化级。[差值和哈希](evidence/combined-difference.json)保留，未重拍覆盖。

## 单文件在第二个浏览器上的独立检查

在 Windows Edge 159.0.4402.78，用 [browser.cjs](../../../tools/r3/browser.cjs) 加载本地交付文件，复跑相同 14 组交互，并由 [exports.py](../../../tools/r3/exports.py) 从前一次干净检出的原始归档独立核对。测试使用临时离线上下文。[Edge 日志](platform/edge.json)的 16 个布局检查和 14 个下载与 Chrome 完全相同，导出核对 JSON 的 SHA-256 都是 `8f7e8db209c4281ef74ad0cacd49747084e10cae6a1160213a9967bf85185e32`。

[跨浏览器比较](platform/edge-comparison.json)显示 6 张截图中 5 张字节一致，窄屏截图为 390 × 2,988。相对当前 Chrome 的窄屏图，有 33,098 个像素不同。单个颜色通道最大绝对差 2/255。Edge 这张图与[较早一次 Chrome 窄屏截图](evidence/second-mobile.png)字节相同。差异不足以归因于某种浏览器内核。没有改写差异图。

下面的路径采用统一命令生成的目录结构。浏览器测试另选新目录，先确认实际安装的浏览器路径。命令只在当前终端设置测试进程所需变量。

~~~powershell
$study = 'build/my-r3/study'
$r = "$study/replay"
$env:NODE_PATH = (Resolve-Path "$study/node_modules").Path
$env:HH_CHROMIUM = Join-Path ${env:ProgramFiles(x86)} 'Microsoft/Edge/Application/msedge.exe'
node tools/r3/browser.cjs examples/r3/HealthHub-Pulse-Wave.html build/edge-check
& "$study/venv/Scripts/python.exe" -m tools.r3.exports --raw "$r/solve" --waves "$r/waves" --clocks "$r/timing" --origins "$r/origins" --independent "$r/independent" --sensors "$r/sensors" --web build/edge-check --lab "$r/lab" --out build/edge-exports.json
~~~

[总览的四行读数](platform/demonstration.csv)取自上述下载，按文件名和 SHA-256 定位。在忽略以井号开头的元数据行后按 `t_s=0.029`、`x_m=0.04` 选取唯一行。时差 +5 ms 的高阻流量观测还用 `t_s=0.024` 的物理流量复核过。

## 图文指南

[七页 PDF](HealthHub-R3.pdf)可单独阅读。第一页直接解码网页内经摘要核对的高阻计算场，第三、五页从已发布的 CSV 生成曲线。表格、向量图与文字均由[本地生成程序](brief.py)排版。需要 Windows 自带的微软雅黑、Segoe UI 和 Consolas，以及含 ReportLab 4.4.9 的独立 Python。主研究与交互页无需 ReportLab。输出文件须为新路径。

~~~powershell
python reports/codex/r3/brief.py --out build/HealthHub-R3.pdf
~~~

[文件复查](evidence/guide.json)记录文档哈希、字体子集、7 页、7 书签与 13 项资源链接。已用 Poppler 逐页渲染，用 pypdf 核对文本、书签和链接，用 PDFium 复检两张曲线图区。时间元数据固定到扩展复核程序的提交时间以便复算。Windows 字体版本和排版依赖会影响逐字节结果。
