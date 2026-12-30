# 双肾 RCR 网络的独立数学推导

本文由云端 Claude Code 独立推导，写成时未阅读 `hh/renal.py`。只使用 docs/MODEL.md 给出的方程与参数。对应实现为 `validation/analytical_reference.py` 和 `validation/discrete_reference.py`，对应检验为 `validation/test_reference.py`。所有参数都是合成教学值。

## 1. 记号与单位

| 符号 | 含义 | 单位 |
|---|---|---|
| $P_a, P_v, P_c$ | 动脉、静脉、等效储血单元压力 | mmHg |
| $D=P_a-P_v$，$x=P_c-P_v$ | 驱动压差，相对静脉的储血单元压力 | mmHg |
| $R_p, R_d$，$R=R_p+R_d$ | 近端、下游、总阻力 | mmHg·s/mL |
| $C$ | 顺应性 | mL/mmHg |
| $q_{in}=(D-x)/R_p$，$q_{out}=x/R_d$ | 流入、流出 | mL/s |
| $\tau=C R_pR_d/R$ | 松弛时间 | s |

量纲检查：$[C R]=\frac{\mathrm{mL}}{\mathrm{mmHg}}\cdot\frac{\mathrm{mmHg\,s}}{\mathrm{mL}}=\mathrm{s}$，$[D/R]=\mathrm{mL/s}$，$[C\dot x]=\mathrm{mL/s}$。方程只含压力差，$P_a,P_v,P_c$ 同时平移任意常数时流量不变。

## 2. 稳态

令 $\dot x=0$，由 $(D-x)/R_p=x/R_d$ 得

$$x^*=\frac{R_d}{R}D,\qquad Q^*=\frac{D}{R},\qquad P_c^*=P_v+x^*.$$

稳态与 $C$ 无关。取 $D=90$，对称支 $R=10$，$Q^*=9$，$x^*=72$；左侧 $R_p$ 加倍后 $R=12$，$Q^*=7.5$，$x^*=60$。

**并联。** 两支共用 $D$，电导相加：$1/R_{eq}=1/R_L+1/R_R$，$Q_{tot}=D/R_{eq}$。

**边界条件 A（规定压差）。** $Q_i=D/R_i$，两支完全解耦，$\partial Q_R/\partial R_L=0$。

**边界条件 B（规定总流量 $Q$）。** $D=QR_{eq}$，因此
$$Q_L=Q\frac{R_R}{R_L+R_R},\qquad \frac{\partial Q_R}{\partial R_L}=\frac{QR_R}{(R_L+R_R)^2}>0.$$
取 $Q=18$，左侧 $R$ 由 10 变 12：$Q_L=8.1818$，$Q_R=9.8182$，$D$ 由 90 升至 98.18 mmHg。

> “右肾不变”（A）和“右肾上升”（B）都是所选边界条件的数学推论。两者都不是生理观察，也都没有包含心输出量调节、肾脏自身调节或反馈。

**灵敏度（条件 A）。**

| | $\partial/\partial R_p$ | $\partial/\partial R_d$ | $\partial/\partial C$ |
|---|---|---|---|
| $Q^*$ | $-D/R^2$ | $-D/R^2$ | 0 |
| $x^*$ | $-DR_d/R^2$ | $+DR_p/R^2$ | 0 |

$Q^*$ 对 $R_p$ 与 $R_d$ 的偏导数相等，所以只观测平均流量时无法区分两者，也完全看不到 $C$。这是参数可辨识性问题的起点。

**极限。**

| 极限 | 结果 |
|---|---|
| $R_p\to0$ | $x\to D$，$q_{out}\to D/R_d$；$q_{in}$ 含 $C\dot D$ 项，$\tau\to0$ |
| $R_p\to\infty$ | $q_{in}\to0$，$x\to0$，$\tau\to CR_d$ |
| $R_d\to\infty$ | 平均流量 $\to0$，$\bar x\to\bar D$，$\tau\to CR_p$，仍有往返的储血流量 |
| $C\to0$ | $\tau\to0$，退化为纯阻力网络，$q_{in}=q_{out}=D/R$ |
| $C\to\infty$ | $x$ 冻结在均值，$q_{out}$ 恒定，$q_{in}$ 的脉动幅值 $\to A/R_p$ |

## 3. 连续时间解

$$C\dot x=\frac{D-x}{R_p}-\frac{x}{R_d}\iff \tau\dot x+x=\frac{R_d}{R}D(t).$$

**齐次解** $x_h=Be^{-t/\tau}$。对称支 $\tau=0.192$ s，$R_p$ 加倍支 $\tau=0.32$ s。

**受迫解（积分因子）。** 乘以 $e^{t/\tau}$ 后积分，$f=D/(CR_p)$：
$$x(t)=x(0)e^{-t/\tau}+\int_0^t e^{-(t-s)/\tau}f(s)\,ds.$$
要求 $x(T)=x(0)$ 得唯一周期初值
$$x(0)=\frac{\int_0^Te^{-(T-s)/\tau}f(s)\,ds}{1-e^{-T/\tau}}.$$
分母恒正，所以周期解存在且唯一，任意初值都以 $e^{-t/\tau}$ 收敛到它。

**频率响应。** 相位约定：$D(t)=\bar D+A\sin\omega t=\bar D+\mathrm{Im}(Ae^{i\omega t})$，$t=0$ 处正弦相位为零。代入得
$$H_x=\frac{R_d}{R+i\omega CR_pR_d}=\frac{R_d/R}{1+i\omega\tau},\quad
Y_{in}=\frac{1-H_x}{R_p}=\frac{1+i\omega CR_d}{R(1+i\omega\tau)},\quad
Y_{out}=\frac{H_x}{R_d}=\frac{1}{R(1+i\omega\tau)}.$$
储血 $C\dot x$ 的传递函数为 $i\omega CH_x=Y_{in}-Y_{out}$，即连续性方程在每个频率上成立。

幅值与相位：$|H_x|=\dfrac{R_d/R}{\sqrt{1+\omega^2\tau^2}}$，$\angle H_x=-\arctan\omega\tau$，$\angle Y_{in}=\arctan\omega CR_d-\arctan\omega\tau>0$。流入超前驱动，流出滞后驱动。

**精确周期解** $x(t)=\bar D\dfrac{R_d}{R}+A|H_x|\sin(\omega t+\angle H_x)$，流量同理。数值（$A=15$ mmHg，$T=1$ s）：

| 支路 | 量 | 幅值 | 相位 | 相对驱动 |
|---|---|---:|---:|---:|
| 对称支，$\omega\tau=1.2064$ | $x$ | 7.6582 mmHg | −50.344° | 滞后 139.8 ms |
| | $q_{in}$ | 5.8530 mL/s | +30.243° | 超前 84.0 ms |
| | $q_{out}$ | 0.9573 mL/s | −50.344° | 滞后 139.8 ms |
| $R_p$ 加倍支，$\omega\tau=2.0106$ | $x$ | 4.4532 mmHg | −63.556° | 滞后 176.5 ms |
| | $q_{in}$ | 3.4035 mL/s | +17.031° | 超前 47.3 ms |
| | $q_{out}$ | 0.5567 mL/s | −63.556° | 滞后 176.5 ms |

瞬时流入与流出相差最多约 5.8 mL/s。顺应性腔室中两者本来就不相等，只有周期平均相等。

**规定总流量的动态情形。** 各谐波上 $\hat D=\hat Q/\sum_iY_{in,i}$，$\hat Q_i=Y_{in,i}\hat D$。两支在每个频率上耦合。示例数据没有使用这个条件。

## 4. 后向欧拉的离散周期解

$h=T/n$，$\mu=h/\tau$，$a=1/(1+\mu)$，$g_k=hD_k/(CR_p)$：
$$(1+\mu)x_k-x_{k-1}=g_k,\quad x_0=x_n.$$
这是 $n$ 元循环线性方程组。

**路线一：循环矩阵的逆。** 沿历史展开并求等比和，
$$x_k=\frac{1}{1-a^n}\sum_{j=0}^{n-1}a^{j+1}g_{k-j}.$$
适用于任意周期驱动。$1-a^n$ 用 `expm1/log1p` 计算，避免 $\tau\gg T$ 时相消。

**路线二：离散传递函数。** 代入 $x_k=\mathrm{Im}(Xe^{i\omega kh})$，
$$G=\frac{R_d}{R}\cdot\frac{\mu}{1+\mu-e^{-i\omega h}},\qquad x_k=\bar D\frac{R_d}{R}+\mathrm{Im}\!\left(AGe^{i\omega t_k}\right).$$

**路线三：50 位十进制算术。** 用来区分算法误差和双精度舍入误差。三条路线逐点相差小于 5e-13 mmHg。

三条路线都不使用“零初值扫一周期再加偏移”的做法，因此与主求解器文档描述的算法相互独立。它们与主求解器共享的只有离散格式的定义。

**均值无截断误差。** 对周期求和，$\sum_k(x_k-x_{k-1})=0$，所以 $\sum q_{in}=\sum q_{out}$ 且 $\bar q=\bar D/R$，对任何 $n$ 都精确成立。平均流量正确不能说明波形正确。

## 5. 截断误差、收敛与稳定性

离散与连续的差是单一谐波，相量恰为 $A(G-H_x)$。展开 $(1-e^{-i\omega h})/h=i\omega+\tfrac12\omega^2h+O(h^2)$ 得
$$G=H_x\left[1-\frac{\omega^2h\tau/2}{1+i\omega\tau}+O(h^2)\right],\qquad
\max_k|e_k|\approx\frac{A|H_x|\,\omega^2\tau}{2\sqrt{1+\omega^2\tau^2}}\,h.$$
所以误差为一阶，步长减半误差比趋于 2。流量误差由同一相量除以 $R_p$ 或 $R_d$ 得到，三个量的收敛阶相同。

| $n$ | 对称支压力最大误差 (mmHg) | $R_p$ 加倍支 (mmHg) |
|---:|---:|---:|
| 60 | 0.300999 | 0.204544 |
| 120 | 0.152372 | 0.103302 |
| 240 | **0.076685** | 0.051921 |
| 480 | 0.038465 | 0.026028 |

**阈值余量。** 240 步的验收阈值为 0.08 mmHg，对称支的理论截断误差为 0.076685 mmHg，余量约 4.1%。这个误差来自格式本身，不是实现缺陷。改变幅值、周期、顺应性或步数时，固定阈值会失去意义，应改用上式给出的预测值。

**稳定性。** 放大因子 $a=1/(1+h/\tau)\in(0,1)$ 对任意 $h>0$ 成立，所以格式 A 稳定、L 稳定、单调。相容且稳定，故收敛。显式欧拉则要求 $h<2\tau$。

## 6. 各项检验能证明什么

| 检验 | 能发现 | 不能发现 |
|---|---|---|
| 离散守恒残差 | 漏写储血项、个别流量被改、顺应性与数据不符 | 驱动相位错误、整体换用另一组自洽参数、截断误差、边界条件选错 |
| 平均流量 | 总阻力错误、单位错误、有偏的损坏 | 相位、顺应性、时间错位、左右同时出现的相消错误 |
| 离散参考 | 上述所有与规定方程和参数的偏离 | 方程或参数本身是否符合真实生理 |
| 连续参考 | 格式精度与收敛阶 | 同上 |

守恒残差是后向欧拉方程的代数恒等式。残差约 1e-13 只说明方程被正确求解，不说明解准确，更不说明模型符合人体。

## 7. 流出波形对 $R_p\leftrightarrow R_d$ 不变

$Y_{out}=\dfrac{1}{R(1+i\omega\tau)}$，而 $R=R_p+R_d$ 与 $\tau=CR_pR_d/R$ 都对 $R_p,R_d$ 对称。所以把两个阻力互换，流出在每个频率上都不变，离散格式中同样成立。流入 $Y_{in}$ 的零点 $-1/(CR_d)$ 不对称，因此流入会变。

推论：即使有完整、无噪声的静脉回流波形，也无法判断哪一个是近端阻力。更一般地，流出只依赖 $(R,\tau)$ 两个组合，三个参数中有一个方向始终不可见。例如 $(R_p,R_d,C)=(4,8,0.12)$ 与 $(2.7751,9.2249,0.15)$ 的流出逐点相同。储血单元压力单独也只确定 $(R_d/R,\tau)$。流入波形可以单独确定三个参数，流出与储血单元压力联合也可以。计算见 `validation/identifiability.py`。这个结论先由错误注入实验 `swapped_rp_rd` 暴露：原先预期流出检查会报错，实际没有报错，推导后确认是预期有误，见 EXPERIMENTS.md。
