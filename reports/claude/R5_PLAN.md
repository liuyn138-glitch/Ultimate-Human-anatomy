# R5: test the renal model on measured pressure and flow

> **Correction of 2027-01-02, in force. It overrides everything below.**
>
> **All animal recordings are sealed**, rabbit 716 included, under access policy 1.1.0 ([docs/r5/ACCESS.md](../../docs/r5/ACCESS.md), [examples/r5a/access.json](../../examples/r5a/access.json)). Nothing in this repository may request, open, list, hash or process a recording or its beat marks. The record operations of `validation/renal_pulse.py` refuse before they look at any argument (`validation/record_access.py`).
>
> Three permissions are separate. None is granted, and one does not imply another.
>
> | Permission | Meaning | State |
> |---|---|---|
> | Development read | open the recording of rabbit 716 | closed, licence not clarified |
> | Confirmation | open rabbits 816, 916, 3715, 4115, 4215 | closed, never opened |
> | Scientific readiness | a frozen protocol whose checks have all passed | not reached |
>
> **Scientific correction.** Sections 2 and 3 call the unstructured transfer the best possible result of any linear model, an upper limit of 16 to 17 %. That is wrong. It is the best fit of one class on the **training** beats only. On held-out beats a constrained model can be better. Derivation and counterexample: [R5A_REVIEW.md](R5A_REVIEW.md), section 2. The resistance ratio of 0.47 to 0.53 in section 3 is equally compatible with a constant pressure offset (section 3 there) and is no finding about the kidney.
>
> Network access that was once allowed for Figshare is not permission to use the data. Opening anything needs an explicit licence, an instruction from the repository owner and a new reviewed version of the gate.
>
> **Provenance.** On 2026-12-31 this plan was written after one segment of rabbit 716 (the ten-minute baseline and its beat marks, with the readme and one analysis script of the record) had been downloaded and analysed in the cloud session. The downloaded copies were deleted in that session the same day, when the owner decided to wait for the licence. The numbers in section 3 and `results/r5_pilot.json` come from that time. They stay as historical summaries and are not evidence.
>
> The text below is the historical plan. Its commands to obtain data have been removed.

## Historical plan of 2026-12-31 (Chinese)

状态：**暂停，等待数据许可**，2026-12-31。分支 `claude/healthhub-r5`。只打开过一只开发用动物的基线数据，其余数据尚未打开。结果不用于诊疗。

## 要回答的问题

R1 至 R4 确认了方程解得对，参数怎样估计才可信，以及主干几何的影响很小。剩下的最大风险是：**模型从未与真实的肾压力、流量比较过。** R5 回答三件事：

1. 合同中的三元件 RCR 能否由实测压力预测实测流量？
2. 平均阻力与心跳尺度上的阻力是否相同？合同假设相同。
3. 血压下降时，左右肾是像固定阻力那样被动减少流量，还是像 R1 那样自身调节？

## 1. 数据

**首选：** Pellegrino 等，2025，[doi:10.6084/m9.figshare.29737739](https://doi.org/10.6084/m9.figshare.29737739)，对应论文 [doi:10.3389/fphys.2025.1712566](https://doi.org/10.3389/fphys.2025.1712566)。

- 6 只清醒兔子。腹主动脉压由遥测测得，左右肾动脉各有一个容积流量探头，1 kHz 同步采样。
- 每只有 10 分钟基线、20 分钟匀速失血（共 20% 血容量）和 10 分钟恢复，另有一段鼻咽反射。
- 一侧肾事先去神经，另一侧保留，正好区分自身调节与交感神经的作用。
- 双肾、同一压力驱动，与本项目的模型结构一致。

**查过但不用的：**

| 数据 | 原因 |
|---|---|
| 同一研究组的兔与猪阻抗数据，figshare 33335151 | 文件禁运到 2037-12-31 |
| VitalDB 1.0.0，CC BY 4.0，人 | 有动脉压与食管多普勒主动脉血流，但不是肾血流。留作备选 |
| 人的肾动脉压力—流速导丝研究 | 没有找到公开的原始数据 |

### 许可：先等作者答复

**仓库所有者的决定（2026-12-31）：在作者写明许可之前，不下载、不打开、不分析这份数据。** 云端已下载的副本已删除。下面第 3 节的数字是在这一决定之前得到的。

作者公开了文件，论文也声明数据可获取，但 Figshare 记录的**许可栏是空的**。没有声明许可，不等于允许再分发。拿到许可后仍按以下方式处理，除非许可另有规定：

- 原始波形不进入 Git，也不进入发行包；
- 只发表我们自己的计算结果，并注明出处；
- 由仓库所有者写信请通讯作者补上许可。

## 2. 防止自己骗自己

- **开发与确认分开。** 兔 716 用于开发，已打开基线。816、916、3715、4115、4215 用于确认，许可明确后才打开，只按本计划分析一次。
- **先过闭环检验。** 用已知参数生成记录，程序必须还原参数。已完成：$R_p$ 与时延的误差小于 1%，动态与静态阻力之比的误差小于 1%。
- **有上限，也有下限。** 每个模型都与两个参照比较：纯电阻，以及不假设结构的传递函数。后者是任何线性模型在这份数据上的最好成绩。
- **拟合与评价用同一目标。** 用前半段的心跳拟合，预测后半段的流量。
- **时延是未知量。** 压力在主动脉由遥测测得，流量在肾动脉测得，两者有未知的时间差。在闭环检验中，忽略 6 ms 的时延会使 C 偏高约 41%，$R_p$ 偏高约 44%。

## 3. 开发动物上看到的

兔 716，基线，1,924 次心跳，平均压力 72 mmHg。流量波形的预测误差：

| 模型 | 肾 A | 肾 B |
|---|---:|---:|
| 纯电阻 | 56% | 60% |
| RCR（合同结构） | 22% | 24% |
| RCR，加时延 | 22% | 24% |
| 再允许动态阻力与静态阻力不同 | 20% | 19% |
| 再加惯性 | 18% | 17% |
| 不假设结构（上限） | 17% | 16% |

- RCR 远好于纯电阻，但离上限还有差距。
- 最好的模型要求心跳尺度上的阻力只有平均阻力的约一半（0.47–0.53）。合同假设为 1。
- 每个数字只来自一只动物，**不是证据**，只用来确定下面的判据。

## 4. 实验与判据

判据在看到开发动物之后、打开确认动物之前写定。以兔为单位，先对左右肾取平均。5 只全部同向时，单侧符号检验 p = 0.031。

| 编号 | 内容 | 判据 |
|---|---|---|
| R5-1 | 数据核对：采样、心跳标记、量程、相干性 | 不合格的片段按规则剔除并列出。相干性低于 0.5 的谐波不使用 |
| R5-2 | RCR 能否预测流量 | 5 只全部满足：误差不超过上限的 1.6 倍，且不超过纯电阻的一半 |
| R5-3 | 动态阻力是否低于静态阻力 | 5 只全部满足：两者之比小于 0.8，且允许不同后结构误差下降至少 20% |
| R5-4 | 原因：零流量压力，还是自身调节 | 用失血时的平均压力与平均流量区分。前者预测流量随压力直线下降，后者预测流量基本不变。只用去神经侧下结论 |
| R5-5 | R1 的调节模型能否预测失血时的流量 | 参数只由基线确定，预测失血段。误差须小于固定阻力模型 |
| R5-6 | 两侧肾是否只通过压力相互联系 | 报告去除压力影响后左右流量的相关系数与区间，不设阈值 |
| R5-7 | R2 的不确定度区间是否可信 | 把基线分成 10 段分别拟合。分段之间的离散应与声称的区间相符，否则给出放大系数 |
| R5-8 | 合同参数的形状是否合理 | 比较无量纲量：$R_p/R$ 与心率处的 $\lvert Z\rvert/R$。只报告，因为兔不是人 |

**反向对照：** 把甲兔的压力配给乙兔的流量，或把流量按心跳打乱，所有模型都必须失败。

**去神经侧的判定：** 记录没有写明哪一列是去神经侧。用鼻咽反射判定：保留神经的一侧，流量会短暂接近零。判定在分析失血数据之前完成。

## 5. 什么结果会改变项目

| 若发现 | 则 |
|---|---|
| R5-2 不通过 | RCR 不能用于肾的脉动流量，界面与文档应说明只能看平均值 |
| R5-3 通过 | 合同只能用一组 R 同时描述平均与脉动，需要新的合同版本。v0.1 不改，只补充限制说明 |
| 失血时流量基本不变 | R1 的自身调节应成为默认模型，固定阻力只用于教学 |
| 失血时流量按比例下降 | 固定阻力在这一时间尺度上够用，R1 的参数需要重新考虑 |

## 6. 停止条件

- 作者不同意使用：放弃这份数据，删除第 3 节与 `r5_pilot.json`，改找其他数据。
- 确认动物中有 2 只以上不能通过 R5-1：结论降为描述性，不作确认。
- 反向对照没有失败：说明方法有误，先修方法，不看结果。

## 7. 已知的限制

- 兔不是人。能检验的是结构与假设，不是人体参数值。
- 只有 6 只，全部是雄性，全部健康。
- 压力在腹主动脉测得，不是肾动脉。遥测的绝对值会漂移，作者按平均值做过校正。
- 流量计可能带有低通滤波，会使高次谐波变小并产生时延。
- 失血时的结果同时受激素和心输出量影响，不能只归因于肾。

## 8. 产出

`validation/renal_pulse.py` 与测试，`reports/claude/R5.md`，一张结果图，汇总数据，以及对合同的具体修改建议。不改动主求解器。

## 复现

2027-01-02 起，本节原有的下载与运行命令已删除。记录读取功能已关闭。只有合成信号的测试可以运行：

```bash
cd validation && python -m unittest test_record_access test_renal_pulse
```
