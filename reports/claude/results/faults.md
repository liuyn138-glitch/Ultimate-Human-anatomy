# 错误注入报告

结论：**通过**。注入 42 种缺陷，检出 42 种。对照 6 组，正确接受 6 组。原始文件未被改动。

判定规则：缺陷须使 `check.py` 以状态 1 退出，并报告全部预期错误码；对照须以状态 0 退出且无错误码。

## 逐项结果

| 编号 | 科学依据 | 改动量 | 预期错误码 | 实际错误码 | 退出 | 结果 |
|---|---|---|---|---|---:|---|
| control_unchanged | 原始数据 | 无改动 | （应接受） | 无 | 0 | PASS |
| control_crlf | Windows 换行 | 行结束符 | （应接受） | 无 | 0 | PASS |
| control_reference | 由独立参考解生成的数据 | 全部数值 | （应接受） | 无 | 0 | PASS |
| control_tiny_noise | 低于阈值两个量级的扰动 | qin ±1e-11 | （应接受） | 无 | 0 | PASS |
| control_json_order | 汇总键的次序不同 | JSON 键序 | （应接受） | 无 | 0 | PASS |
| control_zero_balance | 正确数据的守恒列全为零，与真实残差相差 1e-13 | balance=0，应通过并给出警告 | （应接受） | 无 | 0 | PASS |
| swap_labels | 导出时左右标签互换 | 非对称工况的 side 列 | E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_MEAN_FLOW, E_CONTROL_SIDE | E_BALANCE_PRESSURE, E_CONTROL_SIDE, E_MEAN_FLOW, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| swap_labels_and_summary | 数据与汇总同时互换，两份文件彼此一致 | side 列与汇总参数 | E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_MEAN_FLOW, E_SUMMARY_BED | E_BALANCE_PRESSURE, E_CONTROL_SIDE, E_MEAN_FLOW, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_BED, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| missing_row | 写文件时丢失一行 | 删去 step 100 | E_MISSING_ROW, E_ROW_COUNT | E_MISSING_ROW, E_ROW_COUNT | 1 | PASS |
| missing_branch | 整条支路没有写出 | 删去对称工况右支 | E_MISSING_ROW, E_ROW_COUNT | E_MISSING_ROW, E_ROW_COUNT | 1 | PASS |
| duplicate_row | 重复写入一行 | 重复 step 57 | E_DUPLICATE_ROW, E_ROW_COUNT | E_DUPLICATE_ROW, E_ROW_COUNT | 1 | PASS |
| duplicate_hides_missing | 重复一行并覆盖下一行，总行数不变 | step 58 被 step 57 替换 | E_DUPLICATE_ROW, E_MISSING_ROW | E_DUPLICATE_ROW, E_MISSING_ROW | 1 | PASS |
| one_timestamp | 单个时间戳偏移 1 ms | step 31 的 time_s | E_TIME_GRID | E_TIME_GRID | 1 | PASS |
| timestamps_shifted | 把步末时间误写成步首时间 | 全部 time_s 前移一步 | E_TIME_GRID | E_TIME_GRID | 1 | PASS |
| swap_adjacent_rows | 相邻两行次序颠倒 | step 80 与 81 | E_ORDER | E_ORDER | 1 | PASS |
| time_reversed_values | 步号递增但数值按时间倒序 | 左支全部物理列 | E_PA_DRIVE, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_BALANCE_PRESSURE | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| pressure_kpa | kPa 数值标成 mmHg | 三个压力列 ×0.13332 | E_PV, E_PA_DRIVE, E_PC_DISCRETE, E_QIN_FORMULA | E_BALANCE_COLUMN, E_BALANCE_RECORDED, E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PV, E_QIN_FORMULA, E_QOUT_FORMULA, E_STORAGE_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| pressure_zero_shift | 只平移动脉压与储血压，静脉压没有同步 | pa、pc 加 5 mmHg | E_PA_DRIVE, E_PC_DISCRETE, E_QOUT_FORMULA | E_BALANCE_PRESSURE, E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QOUT_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| flow_l_min | L/min 数值标成 mL/s | 四个流量列 ×0.06 | E_QIN_FORMULA, E_QOUT_FORMULA, E_MEAN_FLOW, E_BALANCE_RECORDED | E_BALANCE_COLUMN, E_BALANCE_RECORDED, E_MEAN_FLOW, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_QOUT_FORMULA, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| corrupt_inlet | 单个流入值损坏 | step 120 的 qin 加 0.01 mL/s | E_QIN_FORMULA, E_QIN_DISCRETE, E_BALANCE_RECORDED, E_BALANCE_COLUMN, E_MEAN_FLOW | E_BALANCE_COLUMN, E_BALANCE_RECORDED, E_CYCLE_VOLUME, E_MEAN_FLOW, E_QIN_DISCRETE, E_QIN_FORMULA, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| corrupt_outlet | 单个流出值损坏 | step 120 的 qout 加 0.01 mL/s | E_QOUT_FORMULA, E_QOUT_DISCRETE, E_BALANCE_RECORDED, E_BALANCE_COLUMN, E_MEAN_FLOW | E_BALANCE_COLUMN, E_BALANCE_RECORDED, E_CYCLE_VOLUME, E_MEAN_FLOW, E_QOUT_DISCRETE, E_QOUT_FORMULA, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| wrong_compliance | 求解时用了 C=0.10，声明仍为 0.12 | 左支整体按错误 C 重解 | E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_BALANCE_RECORDED, E_STORAGE_FORMULA, E_PERIODIC | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| omitted_storage | 漏掉 C·dPc/dt，退化为纯阻力网络 | 全部支路按 qin=qout 重解 | E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_BALANCE_PRESSURE, E_STORAGE_FORMULA, E_PC_CONTINUOUS | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| storage_column_zero | 解正确但储血列没有写出 | storage=0，balance=qin-qout | E_STORAGE_FORMULA, E_BALANCE_COLUMN | E_BALANCE_COLUMN, E_STORAGE_DISCRETE, E_STORAGE_FORMULA | 1 | PASS |
| phase_cosine | 用余弦代替正弦驱动，其余自洽 | 驱动相位 +90° | E_PA_DRIVE, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_PC_CONTINUOUS | E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE | 1 | PASS |
| phase_1deg | 小相位误差，守恒与均值都正常 | 驱动相位 +1° | E_PA_DRIVE, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE | E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE | 1 | PASS |
| lag_pressure | Pc 比 Pa 滞后一个采样 | pc 循环移动一步 | E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_BALANCE_PRESSURE | E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_RESIDUAL | 1 | PASS |
| shift_all_one_step | 整个解移动一步，内部完全自洽 | 全部物理列循环移动一步 | E_PA_DRIVE, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE | E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE | 1 | PASS |
| nan_value | 出现 NaN | step 7 的 pc | E_NONFINITE | E_NONFINITE | 1 | PASS |
| inf_value | 出现无穷大 | step 7 的 qin | E_NONFINITE | E_NONFINITE | 1 | PASS |
| summary_nan | 汇总均值为 NaN | mean_in | E_NONFINITE, E_SUMMARY_MEAN | E_NONFINITE, E_SUMMARY_MEAN | 1 | PASS |
| negative_resistance | 负阻力 | 汇总中左支 rp=-4 | E_PARAMETER_DOMAIN | E_PARAMETER_DOMAIN | 1 | PASS |
| zero_compliance | 零顺应性使 τ=0，动态方程退化 | 汇总中左支 c=0 | E_PARAMETER_DOMAIN | E_PARAMETER_DOMAIN | 1 | PASS |
| start_from_rest | 从零压起步，只算一个周期 | 周期初值 x0=0 | E_PC_DISCRETE, E_PERIODIC, E_BALANCE_PRESSURE, E_CYCLE_VOLUME, E_MEAN_FLOW | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_CYCLE_VOLUME, E_MEAN_FLOW, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| start_from_steady | 以稳态均值作周期初值，偏差较小 | x0 取稳态值 | E_PC_DISCRETE, E_PERIODIC, E_BALANCE_PRESSURE | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_CYCLE_VOLUME, E_MEAN_FLOW, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| summary_statistics | 三个均值一起改成 8.0 | 汇总统计 | E_SUMMARY_MEAN | E_SUMMARY_MEAN | 1 | PASS |
| summary_residuals | 汇总中的两项残差一起改大 | 汇总残差 | E_SUMMARY_RESIDUAL | E_SUMMARY_RESIDUAL | 1 | PASS |
| coordinated_all | 数据、汇总、守恒列一起改，彼此吻合 | 流入流出各加 0.3 | E_QIN_FORMULA, E_QOUT_FORMULA, E_MEAN_FLOW, E_SUMMARY_MEAN | E_MEAN_FLOW, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_QOUT_FORMULA, E_SUMMARY_MEAN | 1 | PASS |
| coordinated_parameters | 换一组参数正确求解并如实声明 | 左支 Rp=5 | E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_SUMMARY_BED, E_SUMMARY_MEAN, E_MEAN_FLOW | E_BALANCE_PRESSURE, E_MEAN_FLOW, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_BED, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| masked_corruption | 流量损坏后把守恒列清零掩盖 | qin 加 0.5，balance=0 | E_QIN_FORMULA, E_BALANCE_RECORDED, E_BALANCE_COLUMN | E_BALANCE_COLUMN, E_BALANCE_RECORDED, E_CYCLE_VOLUME, E_MEAN_FLOW, E_QIN_DISCRETE, E_QIN_FORMULA, E_SUMMARY_MEAN, E_SUMMARY_RESIDUAL | 1 | PASS |
| balance_noise | 守恒列与数据无关 | balance=1e-3 | E_BALANCE_COLUMN | E_BALANCE_COLUMN | 1 | PASS |
| swapped_rp_rd | Rp 与 Rd 互换，总阻力、均值与流出波形都不变 | 左支按 (8, 4) 重解 | E_PC_DISCRETE, E_QIN_DISCRETE, E_BALANCE_PRESSURE | E_BALANCE_PRESSURE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_FORMULA, E_STORAGE_DISCRETE, E_SUMMARY_RESIDUAL | 1 | PASS |
| forward_euler | 改用显式欧拉，仍为一阶收敛 | 全部支路换格式 | E_PC_DISCRETE, E_BALANCE_PRESSURE | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_RESIDUAL | 1 | PASS |
| trapezoid_rule | 改用梯形格式，比规定格式更准 | 全部支路换格式 | E_PC_DISCRETE, E_BALANCE_PRESSURE | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_RESIDUAL | 1 | PASS |
| amplitude_changed | 幅值改为 14，数据与声明一致 | 驱动幅值 | E_PA_DRIVE, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_SUMMARY_METADATA | E_PA_DRIVE, E_PC_CONTINUOUS, E_PC_DISCRETE, E_QIN_DISCRETE, E_QOUT_DISCRETE, E_STORAGE_DISCRETE, E_SUMMARY_METADATA | 1 | PASS |
| exchange_flow_columns | 流入与流出列互换 | 两个流量列 | E_QIN_FORMULA, E_QOUT_FORMULA, E_BALANCE_RECORDED | E_BALANCE_COLUMN, E_BALANCE_RECORDED, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_QOUT_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| rounded | 输出只保留四位小数 | 五个数值列 | E_PC_DISCRETE, E_BALANCE_RECORDED | E_BALANCE_COLUMN, E_BALANCE_PRESSURE, E_BALANCE_RECORDED, E_PA_DRIVE, E_PC_DISCRETE, E_PERIODIC, E_QIN_DISCRETE, E_QIN_FORMULA, E_QOUT_DISCRETE, E_QOUT_FORMULA, E_STORAGE_DISCRETE, E_STORAGE_FORMULA, E_SUMMARY_RESIDUAL | 1 | PASS |
| not_synthetic | 合成标记被改为 false | summary.synthetic | E_SUMMARY_SCHEMA | E_SUMMARY_SCHEMA | 1 | PASS |

## 只用一类检查能发现多少缺陷

| 检查类别 | 发现数 / 总数 |
|---|---:|
| 只看提交的守恒列 | 3 / 42 |
| 重建守恒与周期性 | 22 / 42 |
| 平均流量 | 10 / 42 |
| 连续解阈值 0.08 | 16 / 42 |
| 离散参考解 | 26 / 42 |
| 结构检查 | 10 / 42 |
| 汇总检查 | 28 / 42 |

| 编号 | 只看提交的守恒列 | 重建守恒与周期性 | 平均流量 | 连续解阈值 0.08 | 离散参考解 | 结构检查 | 汇总检查 |
|---|:-:|:-:|:-:|:-:|:-:|:-:|:-:|
| swap_labels |  | ● | ● | ● | ● |  | ● |
| swap_labels_and_summary |  | ● | ● | ● | ● |  | ● |
| missing_row |  |  |  |  |  | ● |  |
| missing_branch |  |  |  |  |  | ● |  |
| duplicate_row |  |  |  |  |  | ● |  |
| duplicate_hides_missing |  |  |  |  |  | ● |  |
| one_timestamp |  |  |  |  |  | ● |  |
| timestamps_shifted |  |  |  |  |  | ● |  |
| swap_adjacent_rows |  |  |  |  |  | ● |  |
| time_reversed_values |  | ● |  | ● | ● |  | ● |
| pressure_kpa |  | ● |  | ● | ● |  | ● |
| pressure_zero_shift |  | ● |  | ● | ● |  | ● |
| flow_l_min |  | ● | ● |  | ● |  | ● |
| corrupt_inlet |  | ● | ● |  | ● |  | ● |
| corrupt_outlet |  | ● | ● |  | ● |  | ● |
| wrong_compliance |  | ● |  | ● | ● |  | ● |
| omitted_storage |  | ● |  | ● | ● |  | ● |
| storage_column_zero | ● | ● |  |  | ● |  |  |
| phase_cosine |  |  |  | ● | ● |  |  |
| phase_1deg |  |  |  | ● | ● |  |  |
| lag_pressure | ● | ● |  | ● | ● |  | ● |
| shift_all_one_step |  |  |  | ● | ● |  |  |
| nan_value |  |  |  |  |  | ● |  |
| inf_value |  |  |  |  |  | ● |  |
| summary_nan |  |  |  |  |  | ● | ● |
| negative_resistance |  |  |  |  |  |  | ● |
| zero_compliance |  |  |  |  |  |  | ● |
| start_from_rest |  | ● | ● | ● | ● |  | ● |
| start_from_steady |  | ● | ● | ● | ● |  | ● |
| summary_statistics |  |  |  |  |  |  | ● |
| summary_residuals |  |  |  |  |  |  | ● |
| coordinated_all |  |  | ● |  | ● |  | ● |
| coordinated_parameters |  | ● | ● | ● | ● |  | ● |
| masked_corruption |  | ● | ● |  | ● |  | ● |
| balance_noise | ● | ● |  |  |  |  |  |
| swapped_rp_rd |  | ● |  | ● | ● |  | ● |
| forward_euler |  | ● |  |  | ● |  | ● |
| trapezoid_rule |  | ● |  |  | ● |  | ● |
| amplitude_changed |  |  |  | ● | ● |  | ● |
| exchange_flow_columns |  | ● |  |  | ● |  | ● |
| rounded |  | ● |  |  | ● |  | ● |
| not_synthetic |  |  |  |  |  |  | ● |

## 检出下限

按数量级递增扫描。阈值为 1e-9。

| 扰动 | 仍被接受的最大值 | 被拒绝的最小值 | 单调 |
|---|---:|---:|---|
| 单点 qin 偏差 (mL/s) | 1e-10 | 1e-09 | 是 |
| 左支 C 的相对误差 | 1e-10 | 1e-09 | 是 |
| 驱动相位误差 (°) | 1e-09 | 1e-08 | 是 |
