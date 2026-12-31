# 时间步长收敛研究

结论：**通过**。步数 60, 120, 240, 480。误差取步末与连续解析解的最大差。阶数 p = log2(E_N / E_2N)。

## 独立参考实现（验证本包自身）

| 工况 / 侧 | 量 | N | 最大误差 | 闭式预测 | 误差比 | 阶数 | 状态 |
|---|---|---:|---:|---:|---:|---:|---|
| symmetric / L | pc (mmHg) | 60 | 0.300999 | 0.301055 |  |  | PASS |
| symmetric / L | pc (mmHg) | 120 | 0.152372 | 0.152406 | 1.9754 | 0.9822 | PASS |
| symmetric / L | pc (mmHg) | 240 | 0.076685 | 0.076686 | 1.9870 | 0.9906 | PASS |
| symmetric / L | pc (mmHg) | 480 | 0.038465 | 0.038465 | 1.9936 | 0.9954 | PASS |
| symmetric / L | qin (mL/s) | 60 | 0.150500 | 0.150527 |  |  | PASS |
| symmetric / L | qin (mL/s) | 120 | 0.076186 | 0.076203 | 1.9754 | 0.9822 | PASS |
| symmetric / L | qin (mL/s) | 240 | 0.038343 | 0.038343 | 1.9870 | 0.9906 | PASS |
| symmetric / L | qin (mL/s) | 480 | 0.019232 | 0.019233 | 1.9936 | 0.9954 | PASS |
| symmetric / L | qout (mL/s) | 60 | 0.037625 | 0.037632 |  |  | PASS |
| symmetric / L | qout (mL/s) | 120 | 0.019047 | 0.019051 | 1.9754 | 0.9822 | PASS |
| symmetric / L | qout (mL/s) | 240 | 0.009586 | 0.009586 | 1.9870 | 0.9906 | PASS |
| symmetric / L | qout (mL/s) | 480 | 0.004808 | 0.004808 | 1.9936 | 0.9954 | PASS |
| symmetric / R | pc (mmHg) | 60 | 0.300999 | 0.301055 |  |  | PASS |
| symmetric / R | pc (mmHg) | 120 | 0.152372 | 0.152406 | 1.9754 | 0.9822 | PASS |
| symmetric / R | pc (mmHg) | 240 | 0.076685 | 0.076686 | 1.9870 | 0.9906 | PASS |
| symmetric / R | pc (mmHg) | 480 | 0.038465 | 0.038465 | 1.9936 | 0.9954 | PASS |
| symmetric / R | qin (mL/s) | 60 | 0.150500 | 0.150527 |  |  | PASS |
| symmetric / R | qin (mL/s) | 120 | 0.076186 | 0.076203 | 1.9754 | 0.9822 | PASS |
| symmetric / R | qin (mL/s) | 240 | 0.038343 | 0.038343 | 1.9870 | 0.9906 | PASS |
| symmetric / R | qin (mL/s) | 480 | 0.019232 | 0.019233 | 1.9936 | 0.9954 | PASS |
| symmetric / R | qout (mL/s) | 60 | 0.037625 | 0.037632 |  |  | PASS |
| symmetric / R | qout (mL/s) | 120 | 0.019047 | 0.019051 | 1.9754 | 0.9822 | PASS |
| symmetric / R | qout (mL/s) | 240 | 0.009586 | 0.009586 | 1.9870 | 0.9906 | PASS |
| symmetric / R | qout (mL/s) | 480 | 0.004808 | 0.004808 | 1.9936 | 0.9954 | PASS |
| left_rp_x2 / L | pc (mmHg) | 60 | 0.204544 | 0.204560 |  |  | PASS |
| left_rp_x2 / L | pc (mmHg) | 120 | 0.103302 | 0.103315 | 1.9801 | 0.9855 | PASS |
| left_rp_x2 / L | pc (mmHg) | 240 | 0.051921 | 0.051923 | 1.9896 | 0.9925 | PASS |
| left_rp_x2 / L | pc (mmHg) | 480 | 0.026028 | 0.026029 | 1.9948 | 0.9962 | PASS |
| left_rp_x2 / L | qin (mL/s) | 60 | 0.051136 | 0.051140 |  |  | PASS |
| left_rp_x2 / L | qin (mL/s) | 120 | 0.025826 | 0.025829 | 1.9801 | 0.9855 | PASS |
| left_rp_x2 / L | qin (mL/s) | 240 | 0.012980 | 0.012981 | 1.9896 | 0.9925 | PASS |
| left_rp_x2 / L | qin (mL/s) | 480 | 0.006507 | 0.006507 | 1.9948 | 0.9962 | PASS |
| left_rp_x2 / L | qout (mL/s) | 60 | 0.025568 | 0.025570 |  |  | PASS |
| left_rp_x2 / L | qout (mL/s) | 120 | 0.012913 | 0.012914 | 1.9801 | 0.9855 | PASS |
| left_rp_x2 / L | qout (mL/s) | 240 | 0.006490 | 0.006490 | 1.9896 | 0.9925 | PASS |
| left_rp_x2 / L | qout (mL/s) | 480 | 0.003254 | 0.003254 | 1.9948 | 0.9962 | PASS |
| left_rp_x2 / R | pc (mmHg) | 60 | 0.300999 | 0.301055 |  |  | PASS |
| left_rp_x2 / R | pc (mmHg) | 120 | 0.152372 | 0.152406 | 1.9754 | 0.9822 | PASS |
| left_rp_x2 / R | pc (mmHg) | 240 | 0.076685 | 0.076686 | 1.9870 | 0.9906 | PASS |
| left_rp_x2 / R | pc (mmHg) | 480 | 0.038465 | 0.038465 | 1.9936 | 0.9954 | PASS |
| left_rp_x2 / R | qin (mL/s) | 60 | 0.150500 | 0.150527 |  |  | PASS |
| left_rp_x2 / R | qin (mL/s) | 120 | 0.076186 | 0.076203 | 1.9754 | 0.9822 | PASS |
| left_rp_x2 / R | qin (mL/s) | 240 | 0.038343 | 0.038343 | 1.9870 | 0.9906 | PASS |
| left_rp_x2 / R | qin (mL/s) | 480 | 0.019232 | 0.019233 | 1.9936 | 0.9954 | PASS |
| left_rp_x2 / R | qout (mL/s) | 60 | 0.037625 | 0.037632 |  |  | PASS |
| left_rp_x2 / R | qout (mL/s) | 120 | 0.019047 | 0.019051 | 1.9754 | 0.9822 | PASS |
| left_rp_x2 / R | qout (mL/s) | 240 | 0.009586 | 0.009586 | 1.9870 | 0.9906 | PASS |
| left_rp_x2 / R | qout (mL/s) | 480 | 0.004808 | 0.004808 | 1.9936 | 0.9954 | PASS |

## 主求解器输出（黑箱驱动生成）

| 工况 / 侧 | 量 | N | 最大误差 | 闭式预测 | 误差比 | 阶数 | 状态 |
|---|---|---:|---:|---:|---:|---:|---|
| symmetric / L | pc (mmHg) | 60 | 0.300999 | 0.301055 |  |  | PASS |
| symmetric / L | pc (mmHg) | 120 | 0.152372 | 0.152406 | 1.9754 | 0.9822 | PASS |
| symmetric / L | pc (mmHg) | 240 | 0.076685 | 0.076686 | 1.9870 | 0.9906 | PASS |
| symmetric / L | pc (mmHg) | 480 | 0.038465 | 0.038465 | 1.9936 | 0.9954 | PASS |
| symmetric / L | qin (mL/s) | 60 | 0.150500 | 0.150527 |  |  | PASS |
| symmetric / L | qin (mL/s) | 120 | 0.076186 | 0.076203 | 1.9754 | 0.9822 | PASS |
| symmetric / L | qin (mL/s) | 240 | 0.038343 | 0.038343 | 1.9870 | 0.9906 | PASS |
| symmetric / L | qin (mL/s) | 480 | 0.019232 | 0.019233 | 1.9936 | 0.9954 | PASS |
| symmetric / L | qout (mL/s) | 60 | 0.037625 | 0.037632 |  |  | PASS |
| symmetric / L | qout (mL/s) | 120 | 0.019047 | 0.019051 | 1.9754 | 0.9822 | PASS |
| symmetric / L | qout (mL/s) | 240 | 0.009586 | 0.009586 | 1.9870 | 0.9906 | PASS |
| symmetric / L | qout (mL/s) | 480 | 0.004808 | 0.004808 | 1.9936 | 0.9954 | PASS |
| symmetric / R | pc (mmHg) | 60 | 0.300999 | 0.301055 |  |  | PASS |
| symmetric / R | pc (mmHg) | 120 | 0.152372 | 0.152406 | 1.9754 | 0.9822 | PASS |
| symmetric / R | pc (mmHg) | 240 | 0.076685 | 0.076686 | 1.9870 | 0.9906 | PASS |
| symmetric / R | pc (mmHg) | 480 | 0.038465 | 0.038465 | 1.9936 | 0.9954 | PASS |
| symmetric / R | qin (mL/s) | 60 | 0.150500 | 0.150527 |  |  | PASS |
| symmetric / R | qin (mL/s) | 120 | 0.076186 | 0.076203 | 1.9754 | 0.9822 | PASS |
| symmetric / R | qin (mL/s) | 240 | 0.038343 | 0.038343 | 1.9870 | 0.9906 | PASS |
| symmetric / R | qin (mL/s) | 480 | 0.019232 | 0.019233 | 1.9936 | 0.9954 | PASS |
| symmetric / R | qout (mL/s) | 60 | 0.037625 | 0.037632 |  |  | PASS |
| symmetric / R | qout (mL/s) | 120 | 0.019047 | 0.019051 | 1.9754 | 0.9822 | PASS |
| symmetric / R | qout (mL/s) | 240 | 0.009586 | 0.009586 | 1.9870 | 0.9906 | PASS |
| symmetric / R | qout (mL/s) | 480 | 0.004808 | 0.004808 | 1.9936 | 0.9954 | PASS |
| left_rp_x2 / L | pc (mmHg) | 60 | 0.204544 | 0.204560 |  |  | PASS |
| left_rp_x2 / L | pc (mmHg) | 120 | 0.103302 | 0.103315 | 1.9801 | 0.9855 | PASS |
| left_rp_x2 / L | pc (mmHg) | 240 | 0.051921 | 0.051923 | 1.9896 | 0.9925 | PASS |
| left_rp_x2 / L | pc (mmHg) | 480 | 0.026028 | 0.026029 | 1.9948 | 0.9962 | PASS |
| left_rp_x2 / L | qin (mL/s) | 60 | 0.051136 | 0.051140 |  |  | PASS |
| left_rp_x2 / L | qin (mL/s) | 120 | 0.025826 | 0.025829 | 1.9801 | 0.9855 | PASS |
| left_rp_x2 / L | qin (mL/s) | 240 | 0.012980 | 0.012981 | 1.9896 | 0.9925 | PASS |
| left_rp_x2 / L | qin (mL/s) | 480 | 0.006507 | 0.006507 | 1.9948 | 0.9962 | PASS |
| left_rp_x2 / L | qout (mL/s) | 60 | 0.025568 | 0.025570 |  |  | PASS |
| left_rp_x2 / L | qout (mL/s) | 120 | 0.012913 | 0.012914 | 1.9801 | 0.9855 | PASS |
| left_rp_x2 / L | qout (mL/s) | 240 | 0.006490 | 0.006490 | 1.9896 | 0.9925 | PASS |
| left_rp_x2 / L | qout (mL/s) | 480 | 0.003254 | 0.003254 | 1.9948 | 0.9962 | PASS |
| left_rp_x2 / R | pc (mmHg) | 60 | 0.300999 | 0.301055 |  |  | PASS |
| left_rp_x2 / R | pc (mmHg) | 120 | 0.152372 | 0.152406 | 1.9754 | 0.9822 | PASS |
| left_rp_x2 / R | pc (mmHg) | 240 | 0.076685 | 0.076686 | 1.9870 | 0.9906 | PASS |
| left_rp_x2 / R | pc (mmHg) | 480 | 0.038465 | 0.038465 | 1.9936 | 0.9954 | PASS |
| left_rp_x2 / R | qin (mL/s) | 60 | 0.150500 | 0.150527 |  |  | PASS |
| left_rp_x2 / R | qin (mL/s) | 120 | 0.076186 | 0.076203 | 1.9754 | 0.9822 | PASS |
| left_rp_x2 / R | qin (mL/s) | 240 | 0.038343 | 0.038343 | 1.9870 | 0.9906 | PASS |
| left_rp_x2 / R | qin (mL/s) | 480 | 0.019232 | 0.019233 | 1.9936 | 0.9954 | PASS |
| left_rp_x2 / R | qout (mL/s) | 60 | 0.037625 | 0.037632 |  |  | PASS |
| left_rp_x2 / R | qout (mL/s) | 120 | 0.019047 | 0.019051 | 1.9754 | 0.9822 | PASS |
| left_rp_x2 / R | qout (mL/s) | 240 | 0.009586 | 0.009586 | 1.9870 | 0.9906 | PASS |
| left_rp_x2 / R | qout (mL/s) | 480 | 0.004808 | 0.004808 | 1.9936 | 0.9954 | PASS |

## Richardson 外推

外推消去一阶项，误差应按二阶下降。

| 工况 / 侧 | N | 误差 (mmHg) | 阶数 |
|---|---|---|---:|
| symmetric / L | 60 → 120 | 3.796e-03 → 9.763e-04 | 1.959 |
| symmetric / R | 60 → 120 | 3.796e-03 → 9.763e-04 | 1.959 |
| left_rp_x2 / L | 60 → 120 | 2.187e-03 → 5.607e-04 | 1.963 |
| left_rp_x2 / R | 60 → 120 | 3.796e-03 → 9.763e-04 | 1.959 |

240 步的压力阈值为 0.08 mmHg。收敛只说明数值解趋近方程的解，不说明方程符合真实生理。
