# 双肾分流模型与数据合同 v1

## 1. 可复现的科学问题

当两侧共用同一条规定的压差曲线时，单独增加左侧近端阻力会改变哪一侧的流量？若改成固定两支总流量，答案是否相同？这里可以精确复算两个边界条件引起的差异。它是合成的数值实验，不提供个人生理参数。

对纯阻力网络，给定压差时 $Q_i=\Delta P/R_i$。给定两侧总流量 $Q$ 时，先解 $\Delta P=Q/(1/R_L+1/R_R)$。取相对阻力 $(2,1)$，固定单位压差的结果是 $(1/2,1)$，改为固定总流量 2 则为 $(2/3,4/3)$。试验入口为 web/HealthHub-Renal-Lab.html，两个约束不得同时强加。

## 2. 具有暂存效应的动态模型

每侧一个三元 Windkessel。近端阻力 $R_p$、下游等效阻力 $R_d$ 单位 mmHg·s/mL，顺应性 $C$ 单位 mL/mmHg。恒定静脉压 $P_v=5$ mmHg，周期 $T=1$ s，$P_a(t)-P_v=90+15\sin(2\pi t/T)$ mmHg。两侧使用同一给定驱动，不反算心输出量。$x(t)=P_c(t)-P_v$ 代表等效储血单元的相对压力。

$$
q_{\rm in}=\frac{P_a-P_v-x}{R_p},\qquad q_{\rm out}=\frac{x}{R_d},\qquad C\dot x=q_{\rm in}-q_{\rm out}.
$$

| 工况 | 左侧 (Rp, Rd, C) | 右侧 (Rp, Rd, C) | 平均入口流量 L / R（mL/s） |
|---|---|---|---|
| symmetric | 2, 8, 0.12 | 2, 8, 0.12 | 9 / 9 |
| left_rp_x2 | 4, 8, 0.12 | 2, 8, 0.12 | 7.5 / 9 |

所有参数用于教学，不是测量值。近端阻力翻倍使左侧总阻力从 10 增至 12。右侧保持不变来自外加压差这一假设，不能外推到具有心肾反馈的人体。参数倍数不等于血管狭窄率。模型不包含肾单位、尿液形成、肾脏自身调节、侧支、药物、组织灌注分布或三维流速场。静态解剖和合成信号通过侧别与 ID 连接，当前没有由网格反推参数。

令 $h=T/n$，$a=[1+(h/C)(1/R_p+1/R_d)]^{-1}$，每步作后向欧拉更新

$$
x_k=a\left(x_{k-1}+\frac{h}{C R_p}\Delta P(t_k)\right).
$$

从零状态扫一个周期得偏移 $b$，周期初值为 $x_0=b/(1-a^n)$。解满足离散周期边界，避免任意预热和首帧跳变。周期平均暂存为零，因此 $\overline{q}_{\rm in}=\overline{q}_{\rm out}=90/(R_p+R_d)$。以 $\omega=2\pi/T$，连续周期解的正弦响应可用 $H=R_d/(R_p+R_d+\mathrm{i}\omega C R_p R_d)$ 验证。

## 3. 文件与精度

- examples/renal.csv 含 2 工况 × 2 侧 × 240 个步末。主键 (case,side,step)。UTF-8，逗号分隔。列顺序为 case, side, step, time_s, pa_mmHg, pv_mmHg, pc_mmHg, qin_ml_s, qout_ml_s, storage_ml_s, balance_ml_s。入口和出口以正向为正。storage 是 C 乘相邻压力差再除以时间步。balance 是入口减出口再减 storage。
- examples/summary.json 的 schema 为 healthhub.rcr.v1，synthetic 必须为 true。时间点为 $t_k=kT/n$，$k=1,\ldots,n$。时间原点与末步相同。第 f 帧的相位为 (f−1)/30，0 相位取第 n 步。第 31 帧只是闭环键，不参与播放。30 fps，采样数为 30 的倍数。
- 最大单步守恒残差低于 1e-9 mL/s，离散周期误差低于 1e-9 mmHg。默认样例在 240 步的连续解析解压力最大误差低于 0.08 mmHg。检查步长减半的误差比 1.9–2.1。它们是软件回归阈值，不是临床精度。
- renal.blend 的材质自定义属性 hh_flow_ml_s 取当前分支流量。肾与动脉使用 qin，静脉使用 qout。WorkBench/Solid、Material 颜色由 0 至 18 mL/s 截断线性映射，冷暖代表流量大小，不代表疾病风险。body.blend 使用静态结构色。按空格播放，帧间的平滑插值不可当作额外观测。

## 4. 图谱连接表

| 角色 | FMA 概念 | FJ 几何部件 | 时间信号 |
|---|---|---|---|
| 腹主动脉 | 3789 | 1932 | 无 |
| 下腔静脉 | 10951 | 3441、3659 | 无 |
| 左肾 | 7205 | 3145 | L 入口 |
| 右肾 | 7204 | 3147 | R 入口 |
| 左肾动脉 | 14753 | 2046 | L 入口 |
| 右肾动脉 | 14752 | 2038 | R 入口 |
| 左肾静脉 | 14336 | 3477、3478 | L 出口 |
| 右肾静脉 | 14335 | 3577、3578 | R 出口 |

同一静脉的两个网格着同一信号，不能把两个数相加。FMA 前缀和 FJ 前缀保留在 JSON。atlas.json 的 items 字段包含 fj、member、name、fma、role、focus。每个唯一 FJ 只生成一个物体，概念树不能当作血流连接图。FMA 名称初分仅供检索，未核验轴向和尺度前不进行长度、管径或体积推断。

## 5. 原始资料

- [LSDB 官方说明及各表含义](https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/README_e.html) · [IS-A 原子网格映射](https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/isa_element_parts.txt)
- [SimVascular 的 RCR 边界条件](https://simvascular.github.io/documentation/multi_physics.html) · [生理学中的流量与阻力](https://www.ncbi.nlm.nih.gov/books/NBK470310/)
- [Pulse 肾脏模型的假设、边界与验证记录](https://pulse.kitware.com/_renal_methodology.html)。此工程尚未运行 Pulse、SimVascular 或患者模型。
