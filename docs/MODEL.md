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

## 6. 生产图谱与交换文件

本批次使用 [4.0 发布说明](https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/release_4.0_e.html)所附的[坐标图](https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/coordinate_system.png)和 OBJ 文件头的 Bounds(mm)。Blender 世界坐标逐点保留，1 BU 对应 1 mm。+X 指向人体左侧，+Y 向后，+Z 向上。正面从 −Y 观察，画面右边为人体左侧。图示的全正 Z 范围与本批网格不一致，保留实测负坐标。glTF 使用米制右手坐标，$(X,Y,Z)_{glTF}=10^{-3}(x,z,-y)_{OBJ}$，未平移。两个视图的中心仅改变相机。

v1 原字段不变。atlas.json 的每个 item 增加 primary、header_fma、representation_id、system、system_basis 和 zh。FJ 数字后可能存在大写 M，属于 ID 本身。primary 优先采信经三表验证的文件头概念，缺失时在元素表关联中选 IS-A 路径最深者。别名仍完整保存。标有 name_hint 的系统来自名称辅助筛选，unresolved 在 Other 中列明。GLB 的节点名以完整 FJ 加空格开头，extras 保留 hh_fj、hh_fma、hh_primary、hh_role、hh_name、hh_system 和 hh_zh。Surface 层在全身场景默认关闭，在静态 GLB 中为低透明度表层，alpha 为 0.065。动态波形另读 renal.csv 和 bindings.json，两个主干均无合成流量。

每个几何报告的 bounds 为原坐标逐轴最小与最大值，vertex_components 按共享顶点的边图计数，nonmanifold_edges 在此专指关联面数不等于 2 的边，包含边界、孤边和多面边，不检查自交、法向一致性或非流形顶点。没有焊接、平滑顶点、修补、减面或体网格化。曲面明暗使用平滑着色。

experiments.json 中 steady_LR_ml_s 按左、右排列。压力与流量的误差对照解析稳周期解，入口误差为压力误差除以 Rp，出口误差为压力误差除以 Rd。observed_order 为相邻两级最大压力误差比的以 2 为底对数。cyclic_balance_ml_s 用末步回绕重算第一步，区别于求解时用初值直接计算的 max_abs_balance_ml_s。frames.json 保存 8 个着色网格各 31 个样本，含 linear_rgba 和 clipped。着色前的线性 RGB 为 (0.04+0.88u, 0.30+0.35u, 0.68−0.51u)，u 为 q/18 截到 [0,1]。图版受光照和色彩变换影响，勿由截图反算流量。

## 7. 候选版复核补充

几何报告保留原顶点索引统计。[拓扑表](../reports/codex/topology.csv)在每个 FJ 内按原始 OBJ 坐标的双精度数值相等重新编号，距离容差为零，绝不跨 FJ 合并。折叠面单列，不计入面邻接。components 与 euler 只计算仍被面引用的顶点，孤立点另列。boundary_edges 仅一面相邻，multi_face_edges 超过两面，misoriented_pairs 表示恰好两面却以相同方向经过的边。边统计不能判定自交、非流形顶点、壁厚、端面或管腔。逐 FJ 追溯的[源重复清单](../reports/codex/source_duplicates.json)保留全部别名和原物体。禁止直接把重合物体的体积或计数相加。

对非常慢的合成支路，设 $\mu=\Delta t(1/R_p+1/R_d)/C$。当 $n\mu<1$ 时，时间常数超过周期。用 $-\operatorname{expm1}(-n\operatorname{log1p}(\mu))$ 计算周期分母，以稳态压力为原点推进小偏差。先舍入 $a$ 再取对数会损失有效位，直接相减两个很接近的绝对压力也会使储量差失真。压力输出仍恢复原来的参考压，储量用偏差之差计算。演示工况沿用原路径，240 步的误差门槛仅适用于登记参数。若双精度下单步系数已舍入至 1，仍拒绝该组参数。极端顺应性只用于数值压力测试。

v0.1 保留双方约定的线性色标。7.5 和 9 mL/s 的视觉差异较小，比较时应同时查阅数值和曲线。
