# 正式版与 R2 的本机独立复算

2026-12-31 UTC。[PR 10](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/10) 的被测提交为 [a78545595358cef1c79d854c5a2390e4b5611d5f](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/a78545595358cef1c79d854c5a2390e4b5611d5f)。基线 322917e。只涉及 validation 和 reports/claude 下的 16 个文件。按提交和文件检查差异后，本机在隔离工作树运行验证代码。本文是整合方记录，云端独立判断见[正式版复核](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/a78545595358cef1c79d854c5a2390e4b5611d5f/reports/claude/RELEASE_V010.md)与 [R2 原报告](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/a78545595358cef1c79d854c5a2390e4b5611d5f/reports/claude/R2.md)。

## 正式验收

- **云端已通过正式版工程复核。** 报告说明下载时为草稿，正式公开后又核对了 14 件摘要和标签。本机逐项核对独立报告与匿名回下载，14 个文件、130 条检查及全身场景报告一致。正式云端全身审计省略 geometry 大表，另对照其先前逐件表。2,234 行的 9 个结构字段全部相同，源体积字段相同，带符号体积按 cm³ 和表格的 6 位有效数字比较相同。仅验证表格一致性，存在拓扑缺陷的对象不可据此定量。见[对照记录](formal-comparison.json)。
- 本机按实际提交执行 [132 项验证](r2-suite.json)，0 跳过，未省略可选阶段。包括 Blender 5.3.1、svZeroDSolver 3.2、Node 和 [28 项 Chromium](r2-browser.json)。原始 G_PAIRS 仍失败，四对源标签冲突的警示不变。[差异比较](r2-proof.json)要求全部 132 项，包括 13 项贝叶斯测试和 R2 实验。各次验收的测试数不可相加。
- 审核范围不含解剖形态专业签字。发行包仍固定在 aca5ab7。后续研究代码和检查结果不改变既有动画。

## 合成研究复现

[独立数值记录](bayes-independent.json)来自四个工况的观测组合和 10 组研究问题。R2 独立脚本与完整回归生成的本机 r2.json 摘要相同。对照云端时，1,818 个浮点字段中 1,616 个不逐位相同，最大绝对差 5.79×10⁻⁷ 以内，出现在有效抽样数。排除该项的最大差低于 2.10×10⁻⁹。90 个经验覆盖率完全相同，Markdown 与 SVG 统一换行后相同。以下复算不导入 validation。

1. 对 R2-2 四组固定种子的合成观测用 FFT 求直流及一次谐波。以已知生成参数为中心、解析雅可比和 QR 确定坐标轴，采用每轴 48、72 点 Gauss–Legendre 张量求积。12 个边际均值与云端求积结果的差不超过 4.76×10⁻¹¹ 个标准差，相对标准差差异不超过 1.73×10⁻¹⁰。两档求积最大标准差相对变化为 3.03×10⁻⁹ 以内。原报告中的两种方法还共用了局部中心和曲率。本复算没有使用其众数搜索。已知真值确定窗口只适合此项核验。
2. 直接对输入阻抗求导，对 240 个时间点的加权雅可比做 SVD。对流入、流入和流出、流出和内部压差三种组合，信息秩均为 3。只用流出时为 2。九个 100 × 对数标准差下界同原报告最大差小于 3.78×10⁻¹¹。只测流出时，固定总阻力和时间常数仍有整族解，单独的参数范围取决于先验。
3. 用 24 和 36 阶 Gauss–Hermite 积分复核 Sobol 指数。四项输出、三个参数的一阶和总效应指数与原报告最大绝对差小于 1.71×10⁻¹⁰。均值对 C 不敏感。该结果依赖合成先验。
4. 原始覆盖率研究按先验取样，正确假设下四组共 8,000 份合成数据的 95% 区间覆盖率为 93.7% 至 95.5%。忽略设定的 2% 压力刻度不确定性时，Rp 和 Rd 覆盖率为 24.6% 和 15.2%。只有流量和相对尺度时，对任意正数 g，驱动乘 g 等价于将两阻力除以 g、顺应性乘 g。该结论不涉及真实仪器。

## 用生产数据独立反演

令 R = Rp + Rd，Z = Rp + Rd / (1 + z Rd C)。由流入的直流分量求 R，压力和流入的复振幅之比给出 Z。则 1 / (R − Z) = A + B / z，其中 A = 1 / Rd，B = 1 / (Rd² C)。用虚部求 B，用实部求 A，再算 Rd = 1/A、Rp = R − Rd、C = A²/B。要求非零频率、可分辨的复阻抗和正参数。

从 hh.renal.cycle 直接取合成流入，以每周期 60、120、240、480 步试验。连续解释使用 z = iω，匹配离散解释使用 z = (1 − exp(−iωΔt)) / Δt。240 步时，连续解释的 100 × ln(估计值 / 真值) 为 +0.43215、−0.21678、+0.43927。它们接近百分比，准确的百分比另存于 JSON。离散解释在四档上最大绝对对数偏差小于 5×10⁻¹⁴。时间步误差不应被解释成受试者差异。

## 新实验　流入与压力不同步

[时钟实验](clock-offset.json)仅使用连续阻抗。设 Rp = 4、Rd = 8、C = 0.12，压力均值 90 mmHg，1 Hz 振幅 15 mmHg。令观测流量延迟 δ，则测得的阻抗为 Z exp(iωδ)。直流加一次谐波只提供三个实数。把延迟误设为零，仍可用另一组三个参数完全复现这三个数。此例中 +1 ms 会使 C 偏高约 2.20%，+5 ms 偏高约 12.05%。

加入已知 2 Hz、4 mmHg 的二次谐波后，四参数的局部信息秩从 3 升到 4。若二次谐波只有 0.25 mmHg，虽仍满秩，延迟的局部标准差下界约为 16.46 ms。秩无法替代误差分析。

以预设延迟 +5 ms 和 240 个独立同方差高斯流量误差（标准差 0.1 mL/s）为例，正交投影后直接生成等价的 5 个带噪统计量。独立重复 4,096 次，以单频闭式逆为初值，QR 解 Gauss–Newton 步。延迟误差均值 −0.011 ms，标准差 1.045 ms。强制 δ = 0 的双频拟合使 C 的中位偏差约 +12.86%。允许估计延迟后，三个对数参数的标准差乘 100 分别约为 0.51、0.28、2.57。JSON 的固定宽度覆盖率用真值处局部信息下界计算，只检查重复取样的一致性。没有验证全局唯一、相关噪声、未知压力标定或非线性调节。此实验不能用于推断真实血管时延。

## 输入边界与回归建议

a785455 的固定实验合格，尚不宜用作通用反演服务。下列结果仅针对该提交，在 validation 目录中按示例复现。建议先检查正整数步数、信号名、有限性、噪声正值和分位点范围。对需要估计噪声的完全无残差数据，还要处理方差尺度退化。

| 参考调用 | 本机观察 |
|---|---|
| bayes.reduce_samples("qin", [7.,8.,9.,8.], 0, .1) | 先取模触发 ZeroDivisionError |
| bayes.reduce_samples("qin", [7.,8.,9.,8.], 4, -.1) | 保存负标准差 |
| bayes.Problem((), gain_sd=float("nan")) | 接受非有限尺度 |
| bayes.expected((1,2,3), ("qin",), steps=0) | 返回负的残差平方和 |
| bayes.Weighted([(1,), (2,)], [.4,.6]).quantiles(lambda r: r[0], (-1,)) | 返回下端点 |

## 复现

Python 3.12.14、NumPy 2.3.5。报告中使用的云端代码和报告均取自上述固定提交，不需要连接托管会话。先在独立目录检出已核对的 a785455，再以最新整合版本的 tools 运行以下检查。完整集成的命令与[发布指南](../../../docs/PUBLISH.md)一致，对该提交改用 --suite r2 --complete。目录均需使用新名称。

~~~powershell
git worktree add --detach build/r2-source a78545595358cef1c79d854c5a2390e4b5611d5f
python build/r2-source/validation/bayes_study.py --workers 4 --out build/r2-run
python tools/recheck_bayes.py --reference build/r2-source/reports/claude/results/r2.json --replay build/r2-run/r2.json --out build/r2-recheck.json
python tools/clock_offset.py --out build/offset-study.json
python tools/review_formal.py --cloud build/r2-source/reports/claude --download $assets --body build/formal-audit --renal build/pr6-suite --scene build/formal-body.json --out build/r2-release.json
python -m unittest tests.test_rcr_inverse -v
~~~
