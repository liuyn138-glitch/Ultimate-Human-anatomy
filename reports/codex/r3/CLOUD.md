# 云端增量的本地复核记录

2026-12-31 UTC。[本地工作分支草稿 #19](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/19) · [英文交接与复核请求](../../../docs/r3/HANDOFF.md) · [执行覆盖与原摘要](cloud/coverage.json)

按提交固定审查对象。先读差异、依赖、数据处理、调用路径和证据，再在隔离工作树复跑已审查的测试。当前分支以 main 的 13543359d8a6a542e168f71dfe03ff4abfd4b856 为基线。没有合并云端分支，没有更改权限，也没有在本机安装或启动 Claude Code。本地复核与云端作者的判断分别保留。

| 独立版本 | 本机单测 | 本地复跑的范围 | 完整验收 |
|---|---:|---|---|
| [#20](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/20) 97da092 | [148 通过，0 跳过](cloud/r3-local.json) | 合成夹具、R3-1 至 R3-9、svZeroD 等。svOneD 另跑 | 拒绝缺阶段汇总 |
| [#21](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/21) c13bb07 | [162 通过，0 跳过](cloud/r4-local.json) | 新增 14 项、已提交数表的数值复核 | 拒绝缺阶段汇总 |
| [R5 计划分支](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/5a3c58b968555063b94d55c3038428cd03426f3e) | [167 通过，0 跳过](cloud/r5-pilot-local.json) | 新增 5 个合成试验，另含 svOneD | 拒绝缺阶段汇总 |

各行是不同版本的嵌套清单，不能加总。三次都未提供正式候选资产，atlas 为 INCOMPLETE，真实场景及对应的独立查看器没有重跑。真场景未改变，只使用 Blender 5.3.1 适配器跑独立套件中的**合成故障夹具**。未重新开展 CT、VMTK 或动物波形研究。独立基础程序仍可给出总体 PASS。为此在 [compare_release.py](../../../tools/compare_release.py) 中保留历史配置，并新增 r3、r4、r5-pilot 三种清单和[拒绝用例](../../../tests/test_r3_regression.py)。`--complete` 在任何必需阶段或完整模式所需阶段缺失时拒绝。复用旧正式验收证据的 [R2 回归](regression/README.md)仍通过，原始 G_PAIRS 仍失败。

## #20 的可复算部分和保留意见

- 来源 [97da092f48a77b826f2794b58d3b10685c11a30f](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/97da092f48a77b826f2794b58d3b10685c11a30f)。云端二阶 HLL 有限体积和隐式中点负载独立于本地算法。Windows 复跑三次的 R3 结果文件哈希相同。与作者提交的异平台汇总对比，九项状态全部相同。9,363 个数值条目中 601 个非逐位相等，最大绝对差 $7.98\times10^{-5}$ 约出现在一次收敛阶估计。不同物理量不能用这个统一绝对差评价物理误差。[代码与证据的读取程序](../../../tools/r3/cloud.py) · [差异记录](cloud/independent-r3.json)
- 分别对照 Figshare 的颈总动脉与胸主动脉 3D 参考列，四个物理量各自最大绝对差均为零。采用对方提出的 +56 ms 起点做**额外**本地 400 格求解，对其 64 格解的最大差为中点压力 0.04034 Pa、流量 0.00002339 mL/s、半径变化 0.000006226 mm、压降 0.01392 Pa 以内。主检验采用 +55 ms。不能拿本项对齐后的差值取代主检验。
- 对[云端指出的第九周期取样问题](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/19#issuecomment-8251487178)，以作者原始压缩包复算。+56 行对应 DCG 8.857 s、其他格式 8.856 s，全部 24 项 RMS 在半位内，96 项的平均差 0.00277049 个百分点。改为相邻第八周期，同偏移、同指标，96 项全在半位内。见[两条路径的完整比较](WINDOWS.md)。不能把零偏移引起的差异归于算法优劣。
- [作者稿第 20 页](https://pure.tue.nl/ws/files/7992398/446840234316664.pdf#page=20)表 VI 中 STM 舒张流量误差在渲染页和文字层均读为 2.95%。[云端报告](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/97da092f48a77b826f2794b58d3b10685c11a30f/reports/claude/R3.md)引用 12.95%。请作者核对具体版次、截图位置和录入值。现有证据不足以确认出版社勘误。可复查 [192 个指标的逐项差异](results/printed.csv)，保留按时间和按行号两种取法。
- R3-3 代码的单步标度为步长乘**平均**入流，与按各步自身入流归一化并不相同。本地以本窗入流绝对积分为公分母。R3-6 的短管结论只在其设定的输出、负载、频带和误差定义内解释。建议同时给出多位置的幅相预算。R3-7 的阈值在初看结果后设定。R3-9 先出现主动脉压力 0.194% 超过 0.192% 的失败，改为均值匹配后的比较属补充分析。该报告披露了修订，本地保留两种解释的区分。
- 第三方 svOneDSolver 复算使用 $\alpha=4/3$ 的专门工况。一个构建重复出现 NaN，另两个原始源码构建跑通。见[可重建的故障与数值证据](cloud/SKYLINE.md)。这个交叉检查不能替代对本地 $\alpha=1$ 求解器的复核。

## #21 的管腔数据

逐项读取 [c13bb0775bc8a62d8fbc103c99d6efd1945ce75d](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/c13bb0775bc8a62d8fbc103c99d6efd1945ce75d) 中提交的汇总与截面行。只输出[汇总和哈希](cloud/aggregate-r4.json)，不复制图像或个案标识。没有把这些数据用作 C 组边界或壁性。

- 12 组 24 段包括 12 个右主、11 个左主及 1 个左侧副支。879 个候选站点中有 665 个在所选范围。以 1 mm 箱宽对长度、均值与最小半径、Poiseuille 阻力、惯性及均半径替代阻力复算，144 个数与其表最大相对差 $1.0\times10^{-15}$ 以内。由已提交的 24 行参照值另算 Pearson 相关系数 0.992807。相关性不能证实测量无系统偏差。
- 若 N 个中心各计 1 mm 宽，积分端比首末中心各外延 0.5 mm。若改为首末中心间 N−1 个间隔并用梯形积分，阻力相对减小的中位数为 3.20%，范围 1.38%–13.91%。只有说明入口与出口具体位置，才知道该用哪种约定。两种口径的差不是分割误差测量。
- **严格 JSON 解析失败。** 所审版本的 r4.json 有 2 个裸 NaN，r4_courses.json 有 17 个，涉及 16 个 rays 和 1 个 threshold。所选段内仍有一个 threshold 缺测，所用半径列全为正有限数。[本地程序](../../../tools/r3/remote_geometry.py)专门统计非法标记并将缺测视作缺测，未把它们作为零或修改云端数据。建议云端输出 null 及原因字段。
- 还需检查缓存命中时是否重算数组摘要、对象多段 ETag 的含义、拟合器退出状态以及独立人工复阅。当前人工状态为 PENDING。没有足够依据宣称影像级几何通过或确定个体真实内径。

## R5 计划增量与旧问题

仅审查表内固定提交。新测试覆盖合成信号，未取外部测量做确认。对 [renal_pulse.py](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/5a3c58b968555063b94d55c3038428cd03426f3e/validation/renal_pulse.py) 的建议是分列纯波形训练残差、总阻力软约束惩罚和后半段逐搏预测误差。最小二乘最优结果要先确认成功及有限性。按时间分半只检验同一记录内的外推。需要独立记录、授权和冻结的确认集才能扩大结论。`r5-pilot` 配置只标记这五个测试的增加。

[R2 的五个边界问题](../r2/README.md)包括零步数、负噪声尺度、非有限先验、非法期望步数与越界分位点。保留给原作者修复。[交接文件](../../../docs/r3/HANDOFF.md)要求另行独立推导、冻结、提交、再比较。到本次检查时没有云端对本地最终实现的独立签署。

## 如何重做这一部分

先核对远端 SHA 和上述提交的代码差异。使用独立工作树，安装所审版本需要的依赖。以下命令的目录均指新批次或只读检出，主研究命令见[复算说明](REPRODUCE.md)。Windows 复跑使用主研究依赖，再为 R4 与 R5 隔离加入 pydicom 3.0.1，纯 Python wheel SHA-256 为 `db32f78b2641bd7972096b8289111ddab01fb221610de8d7afa835eb938adb41`。按所审工作树自身的适配器调用已配置的 Blender，另供原有的 svZeroDSolver 3.2 解释器。任何未审查的 PR 不直接运行。

~~~powershell
python "$review/validation/reproduce.py" --out $run --bpy "$review/tools/blender-python.cmd" --svzerod $svzero
python -m tools.r3.cloud --checkout $review20 --replay $run20 --origins $origins --data $inputs --out build/cross20.json
python -m tools.r3.remote_geometry --checkout $review21 --replay $run21 --out build/cross21.json
~~~

R5 这次额外给出 `--svoned $solver06`。不传入真实图像和正式场景。复算材料要从相应 SHA 获取，不能用目录名称猜测来源。云端报告的完整配置检查只核对该配置声明的执行记录，本地复跑始终按实际范围另列。
