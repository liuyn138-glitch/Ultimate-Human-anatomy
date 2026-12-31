# 从干净检出复现 R5A

仅复现合成研究、数学对照与页面。原始归档记录访问已[暂停](../../../docs/r5/ACCESS.md)。全程不用动物文件，不要运行旧分支或历史提交的下载命令。本页列出的相对路径都从仓库根目录计算。

## 1. 三种入口

**直接看。** 在浏览器中打开 [HealthHub-Renal-Prediction.html](../../../examples/r5a/HealthHub-Renal-Prediction.html)。单文件，不启动服务。GitHub 提供 HTML 源文件，先下载再打开。所有曲线为合成信号。开发表只使用经审核的暂停前汇总。

**只核查。** 对本分支最终检出用 CPython 3.12 标准库执行下面命令。无需安装科学栈，无需 Git 元数据。清单覆盖本轮六个目录中的 R5A 文件，不包含清单本身、解释器缓存和临时输出。清单的真实性依赖从可信的受审提交取得它。校验成功只说明交付物与证据相符，输出中的 `observed_suites.validation.exit` 仍为 1。

~~~powershell
python -S -m tools.r5a.verify
~~~

**从零重算合成结果及网页。** 已有 NumPy 2.3.5 和 SciPy 1.16.3 的环境中，执行一条命令。选用尚不存在的输出目录，每次保留上次证据。

~~~powershell
python -m tools.r5a.replay --out build/r5a-new --workers 4
~~~

本轮复验平台为 Windows 11 x64、CPython 3.12.14。若起点只有该版本 Python、支持 `--python` 的 pip 和本地 `wheels` 目录，可用以下一条命令。受测 pip 26.2.2。所需的两个 wheel 及摘要见[依赖锁](../../../examples/r5a/windows-py312.lock)。安装到新的隔离目录，不修改系统 Python 或用户配置。

~~~powershell
python tools/r5a/offline.py --wheels wheels --out build/r5a-locked --workers 4
~~~

| 文件 | SHA-256 |
|---|---|
| `numpy-2.3.5-cp312-cp312-win_amd64.whl` | `86945f2ee6d10cdfd67bcb4069c1662dd711f7e2a4343db5cecec06b87cf31aa` |
| `scipy-1.16.3-cp312-cp312-win_amd64.whl` | `56edc65510d1331dae01ef9b658d428e33ed48b4f77b1d51caf479a0253f96dc` |

二进制依赖未提交 Git。`--no-index --no-deps --no-cache-dir --require-hashes` 限制安装源和内容。主研究及工作进程安装 Python 审计钩子拒绝网络请求。这是针对本程序的防误用措施，不能替代系统防火墙。科学计算使用 CPU 双精度，每个进程将 BLAS 线程数限制为 1。小型复最小二乘和批量独立起点无需显卡。没有占用 Blender 来求解 R5A。

### 读重建回执

直接命令的输出根为 `build/r5a-new`。隔离安装的输出根为 `build/r5a-locked/study`。两者都包含 `results/`、新 HTML 和 `receipt.json`。后者附有 `page_inputs.synthetic = this_run`、`page_inputs.development = frozen_aggregates`。程序依次做以下检查。

1. 生成主合成试验六件，包括夹具、逐种子起点、汇总、JSON/CSV 两张长表和索引。生成全频等价验证三件、相位对照三件。十二件缺失、多余或不合格不能通过。
2. 以**刚计算的**合成文件加预先锁定的开发汇总重新建页。对合成输入检查来源、配置与已审字节摘要。缺失或改动时不允许回退到旧页面。输出与检出参考分别比对 SHA-256。
3. 完全一致时为 `identical 13 changed []`。不同处理器、数学库或版本引起的字节差异也会保留。先看 `mismatched` 及优化终止原因，再作独立数值比较，不要把新文件覆盖到参考上。若流程因不完整提前中断，以非零退出和保留的部分输出定位异常。

只需主实验时可运行 `python -m hh.r5a synthetic --out build/main-only --workers 4`。只需宽频证明时可运行 `python -m tools.r5a.ambiguity --out build/wide-only`。只需相位对照时运行 `python -m tools.r5a.phase --out build/phase-only`。只核对已提交页面可用 `python -S -m tools.r5a.lab`。

## 2. 怎样独立复核

- [协议字节](../../../examples/r5a/protocol.json) SHA-256 为 `b17fa049318c95df3a433625bfb5e67989e5be056cf9c3a38cc622d14fab251e`。固定版 [6be98c8](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/6be98c8947d38fef7f037e004b6ce06c8efcb4c5) 先于本轮拟合与获取开发样本。起草前已见历史摘要。协议待审。
- 独立实现者先用[夹具](data/fixtures.json)中的 `cases` 和 `pairing`，用自己的实现重算正确、整搏乱序、单搏相移和分块错配。复数以实、虚数对存储。各搏第 0 项为 DC，第 1–10 项为正频幅。按训练段选频、估参，禁止用测试流量决定参数或掩码。若只核对评分，使用夹具已有锁定系数，另列同参比较和独立重拟合。
- 优先比较逐列 E、模板增益、$S_T$、$S_c$、$S_\Delta$、掩码及原因，再算等权 D。对照 [数学推导](../../../docs/r5/MATHEMATICS.md)和[合成参考](SYNTHETIC.md)。将配置 SHA、代码版本、单位、分段、收敛状态以及差异同时输出。零附近的判定保留解析平局。不要把相同数据的独立实现算作独立动物。
- 长表按[交换合同](../../../docs/r5/FORMAT.md)读写。合成主表 [JSON](data/synthetic-metrics.json) / [CSV](data/synthetic-metrics.csv) 4,628 行。全频等价 [JSON](data/ambiguity-metrics.json) / [CSV](data/ambiguity-metrics.csv) 137 行。相位对照 [JSON](data/phase-control-metrics.json) / [CSV](data/phase-control-metrics.csv) 4,736 行。冻结开发 [JSON](data/development-metrics.json) / [CSV](data/development-metrics.csv) 2,400 行。共 11,901 个指标行，不能解释为 11,901 个独立样本。相位实验同时核对[补充配置](../../../examples/r5a/phase-control.json)摘要。
- 开发汇总仅做一致性核查。访问暂停后，未复算原始记录。旧许可字段与新政策见[变更记录](../../../docs/r5/ACCESS.md)。若后来具备条件，仍需独立决定是否另开版本。

## 3. 测试及日志

仅 R5A 的 65 项可在上述科学环境运行。标准仓库还须保留原有的公开来源元数据清单。该清单的校验测试不打开任何动物记录。

~~~powershell
python -m unittest discover -s tests -p "test_r5a*.py" -v
~~~

完整工程使用[版本记录](evidence/final-suite.json)所列的数值栈、VTK 9.5.2、pydicom 3.0.1、Node 24.24.0、Blender 5.3.1 和仓库其余文件。运行前先核对入口和 Git 状态。Blender 的两个环境变量只在验证进程中提供，`BLENDER_EXE` 指向已安装程序，`HEALTHHUB_BPY` 指向**受测检出**内 `tools/blender-python.cmd`。默认与带适配器的基线结果分列。

~~~powershell
python -m unittest discover -s tests -v
python -m unittest discover -s validation -v
node --test viewer/test/*.test.mjs
~~~

| 干净版本 | tests | validation | viewer | 回执 |
|---|---|---|---|---|
| 17032bc，默认 | 201 通过，退出 0 | 156 通过、2 跳过、1 类错误，退出 1 | 15 通过，退出 0 | [原始主线](evidence/baseline.json) |
| 17032bc，适配器 | 见上 | 158 通过、0 跳过、1 类错误，退出 1 | 见上 | [适配器补跑](evidence/baseline.json) |
| 009f439，适配器 | 252 通过，退出 0 | 158 通过、0 跳过、1 类错误，退出 1 | 15 通过，退出 0 | [早期实验台](evidence/earlier-suite.json) |
| 8b1a4a2，适配器 | 259 通过，退出 0 | 158 通过、0 跳过、1 类错误，退出 1 | 15 通过，退出 0 | [补充实验](evidence/suite.json) |
| 51c60d5，适配器 | 261 通过，退出 0 | 158 通过、0 跳过、1 类错误，退出 1 | 15 通过，退出 0 | [直接重建版](evidence/direct-suite.json) · [测试标识](evidence/case-inventory.json) |
| 4acaf16，适配器 | 266 通过，退出 0 | 158 通过、0 跳过、1 类错误，退出 1 | 15 通过，退出 0 | [相位补充版](evidence/final-suite.json) · [逐项清单](evidence/final-inventory.json) |

每次验证都有 9 项因 `Campaign.setUpClass` 未执行。其余两套均无跳过。末次从 158 个不同的验证 ID 分块核对，154 条同一行成功，4 条成功信息单独一行。以 unittest 异常块和结尾状态判定进程结果，故障夹具自身输出的 FAIL 不是新失败。原始机内日志不入库。公开日志摘要包含退出码、耗时、异常与 SHA-256。[故障明细](FAILURES.md)

## 4. 页面与 PDF 检查

浏览器检查使用 Playwright 1.63.0 和本机已有的 Chrome 或 Edge。让 Node 能解析本地已安装的 Playwright，`R5A_BROWSER` 指向相应浏览器可执行文件。父目录 `build` 需已存在，目标目录必须全新。换浏览器时换一个输出路径。以下例子直接验证上述合成重建得到的 HTML。

~~~powershell
node tools/r5a/browser.cjs build/chrome-new build/r5a-new/HealthHub-Renal-Prediction.html
python -m tools.r5a.check_browser build/chrome-new --html build/r5a-new/HealthHub-Renal-Prediction.html
~~~

- Chrome 159.0.8154.113 和 Edge 159.0.4402.78 分别使用无用户资料的独立会话、断网模式、拦截外部请求及禁用服务工作线程。检查 320 至 1,440 px 的 25 组布局、训练切点、控制、播放、四页切换、图轴边界和标签重叠。两端都无外部请求、脚本异常或控制台警告错误。
- **每个浏览器** 22 次 CSV 下载、5,352 行。2,352 个实时指标独立计算最大绝对差约 $7.99\times10^{-15}$。740 个历史汇总查表项。100 个相位对照值从逐种子结果重新计算，包括四档噪声、无变异时的空值与当前标签。另核对 84 个合成波形读数，最大显示舍入差 0.04963 mmHg、0.000487 mL/s。详见 [Chrome](evidence/final-chrome.json) / [数值](evidence/final-chrome-check.json)、[Edge](evidence/final-edge.json) / [数值](evidence/final-edge-check.json)。截图仅为检查佐证，不能替代数值核对。
- PDF 可选重建使用 ReportLab 4.4.9、fontTools 4.62.1 和已安装的 NotoSansSC-VF.ttf。pypdf 6.21.4 检查九页、九个书签和嵌入字体，Poppler 渲染逐页目检。[回执及字体摘要](evidence/final-print.json)

~~~powershell
python -m tools.r5a.print_report --font "$env:WINDIR/Fonts/NotoSansSC-VF.ttf" --out build/report-new.pdf
~~~

## 5. 版本和复算边界

从唯一上游 GitHub 重新克隆，核对完整 SHA 后分离检出，每份开始与结束均无跟踪差异。早期 [009f439](evidence/earlier-replay.json) 复现主六件及当时页面。扩展 [8b1a4a2](evidence/full-replay.json) 以四进程、全新虚拟环境用时 93.732 s，核对九个合成文件及页面。第三份 [51c60d5](evidence/direct-replay.json) 以三进程、全新虚拟环境用时 106.562 s，页面直接使用本次运算结果，十件字节均相同。时间含离线安装，不能用来评价纯求解器速度。

加入相位对照后第四份 [4acaf16](evidence/final-replay.json) 使用四进程和全新虚拟环境，耗时 127.825 s。十二个合成输出和新版 HTML 共 13 件与仓库逐字节一致。前九个数值文件与此前两轮相同。旧版网页与报告可在相应历史提交取得，旧浏览器、PDF 和测试回执没有改写成新版结果。

[代码与证据版本表](HANDOFF.md)列出分支和受测对象。后续报告与核查程序使用明确的受测 SHA。R3 大型基准与旧正式资产另见[基线复核](BASELINE.md)，不包含在十三件合成重算中。
