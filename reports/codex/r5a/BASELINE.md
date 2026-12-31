# R5A 起点和验收边界

> 这里记录启动时的范围。[当前访问规则](../../../docs/r5/ACCESS.md)自收到许可暂停消息后生效。所有归档原始记录和标记均暂停访问，包括 716 段 1。只保留此前的统计汇总。

2026-12-31 UTC。[原始主线](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/17032bc505f6c038b93f0eb26a30e89f5bce9eb8)与[逐命令记录](evidence/baseline.json)。远端核对 #19、#20、#21、#22 均已合入。起始检查没有开放的 PR。原本地 v0.1 与 R3 工作树均保留。新本地分支 `codex/healthhub-r5a` 和只读复算工作树分别从相同基线建立。相比 37064c6 增量为 39 文件，均在云端归属范围。与已审查的 5a3c58b 比较，validation、viewer 和 reports/claude 无变化。未启动本地 Claude Code。

## 状态矩阵

| 对象 | 实际检查 | 结论边界 |
|---|---|---|
| 构建方 tests | Python 3.12.14 干净环境 201/201，退出 0 | 仅指合并基线 |
| 验证方 validation | 默认 156 通过、2 跳过、1 类初始化异常。配置同工作树 Blender 适配器后 158 通过、0 跳过、同一异常。两次均退出 1 | 167 项中的 9 项因初始化失败未运行，不能计为通过或普通跳过 |
| 查看器 | Node 24.24.0，15/15，退出 0 | 仅指单元测试 |
| R3 本地资产 | [全新复算](evidence/r3-replay.json)和[统一条件重跑](evidence/r3-matched.json)已完成 | 公开数值与合成研究。云端方案意见不能代替对本地实现的独立签字 |
| R4 | [原报告](../../claude/R4.md)的数值状态 PASS，人工状态 PENDING | 未开展新的 CT 测量。左右、连接、端点及分支遗漏仍待人工复核，旧文件非标准 NaN 见[原核查](../r3/CLOUD.md) |
| 原全身 G_PAIRS | 原始 FAIL，4 对已警示 | 只接受历史逐项一致的已知例外 |
| Blender 5.3.1 正式资产 | [旧签署批次严格复验](evidence/legacy.json)，14 件、130 检查、2,234 行，正式版 SHA 与回执对应 | 复用已核实的回下载和真实场景检查，仅用适配器新跑合成夹具。没有新场景或本轮发行 |
| R5 试点 | [计划](../../claude/R5_PLAN.md)的 716 摘要已见。只允许读段 1 和该段时标 | 其余五只始终封存。无确认研究和人工批准。许可字段分歧见[协议](../../../docs/r5/PROTOCOL.md)，仅发布汇总 |

## 保留主线错误

Windows 上 [test_fault_injection.py 第 21 行](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/17032bc505f6c038b93f0eb26a30e89f5bce9eb8/validation/test_fault_injection.py#L21) 将目录 examples/r3 交给二进制 open，实际为 `PermissionError [Errno 13]`。同一问题在第 44 行。其他平台可能是 IsADirectoryError。Campaign 未进入 9 个测试，Harness 的 3 项照常执行。默认跳过项为两个需要 HEALTHHUB_BPY 的合成场景检查。没有挪动目录、替作者改测试或宣布临时修复已合入。任务书所述临时副本 12 项通过属于先前观察，未并入本地计数。

首次本地日志汇总用同一行匹配 test ID 和 ok，只计到 152，并把带预期坏资产的标准输出误判为整套错误。已从原始日志末尾的 unittest 计数、逐项 ok、跳过与异常块复核并保留原日志 SHA。第二个本地临时汇总脚本曾因生成字符串换行而未运行，修正后从头跑了带适配器的批次。已确认原工作树在两批前后均干净。

在干净的上述主线复跑以下命令。两个 Python 环境依赖均为 R3 Windows 轮包锁加 pydicom 3.0.1，后者 wheel 的 SHA-256 为 `db32f78b2641bd7972096b8289111ddab01fb221610de8d7afa835eb938adb41`。补跑设置 `HEALTHHUB_BPY` 指向**同一检出**的 tools/blender-python.cmd，BLENDER_EXE 指向可信 Blender，未更改系统配置。

~~~powershell
python -m unittest discover -s tests -v
python -m unittest discover -s validation -v
node --test viewer/test/*.test.mjs
~~~

按[历史发布流程](../../../docs/PUBLISH.md)对原回执重跑 `compare_release.py --suite r2 --complete` 和 `review_formal.py`，输出与[前次验收](../r3/regression/README.md)的两个 SHA 一致。用 `check_suite(..., "r5-pilot", complete=True)` 验证前期不完整的云端套件，因缺场景、查看器、CT 与 VMTK 正确拒绝。未用基础 PASS 替代完整验收。

## R3 两种离散方案的等条件复算

在 17032bc 上按 [R3 重现指南](../r3/REPRODUCE.md)新建虚拟环境并使用核对过的四个基准输入、七个 wheel 和两个 Playwright 归档。5 个工作进程，所有 12 阶段及后续证据核验、分母和周期补充完成。含安装及复核 891.819 s。210 个文件、40 个计算工况、17,676,813 步、浏览器 14 组 43,520 行。HTML 与随附版本逐字节相同。210 个时间窗的离散收支最大归一化前缀残差约 $1.2693\times10^{-8}$。

- B 组本地预设 4/4。+55 ms 论文正文概括口径 3/4。**另一个问题**是原始时间戳取数对照表 IV，舍入吻合 45/96。[第八周期探索](../r3/WINDOWS.md)不更改任一主结论。
- [等条件复算器](../../../tools/r5a/audit_r3.py)只显式载入固定干净副本中已核对的独立 HLL 与隐式中点程序，传入相同的零压起始面积、零流量、零储压和 26 项入流。原始云端参考面积为 2.8274×10⁻⁵ m²，等条件取 π(0.003 m)²。固定 400 格，每周期 57,143 步，1.1 s，第九周期 1,100 个原始参考时刻，均采用 1 kHz 物理时间线性插值。两种离散在单元界面和时间采样点的定义仍有差异。对照的 3D 数表逐点完全相同。中点压力按瞬时参照归一，流量、半径变化与压降用各自参照峰值。两种入口公式最大绝对差小于 10⁻¹⁶ m³/s。
- 下表单位为 RMS 百分比。+56 ms 单独自初值重算。对云端算法的匹配条件复算由本地执行，原作者的提交与结果不变。

| 入口、实现 | p | Q | Δr | Δp |
|---|---:|---:|---:|---:|
| +55 ms 主方案，本地 | 0.31261734 | 0.34924971 | 1.10887635 | 4.16560254 |
| +55 ms，匹配条件 HLL | 0.31261727 | 0.34924971 | 1.10887616 | 4.16560269 |
| +56 ms 敏感性，本地 | 0.23725619 | 0.28318403 | 0.99942342 | 4.26836231 |
| +56 ms，匹配条件 HLL | 0.23725607 | 0.28318402 | 0.99942321 | 4.26836243 |

从当前分支调用下面命令，`$base` 为独立干净主线副本，`$data` 为预核实的 R3 Figshare 目录。R5A 的合成命令不依赖这一步。

~~~powershell
python -m tools.r5a.audit_r3 --checkout $base --data $data --out build/matched-r3.json
~~~
