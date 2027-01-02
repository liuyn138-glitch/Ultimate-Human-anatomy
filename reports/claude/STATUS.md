# Current status

Updated 2027-01-02. New entries are in English. The Chinese text below is the record of 2026-12-31 and earlier; where it differs, this section holds.

## In one minute

- **All animal recordings are sealed**, rabbit 716 included (access policy 1.1.0). Nothing here may request or open them. R5 on measured data is not authorised.
- **The validation suite is repaired.** The fault-injection campaign runs again, and the old data routes refuse to work.
- **The R5A numbers hold, their reach is small.** They show a reconstruction of completed beats, not a forecast and not a cause.
- **The R5B challenge is frozen and works on synthetic systems.** No Codex candidate exists yet, so nothing is approved.
- **Pressure and flow alone can never decide whether a store lies in the vessel or in the sensor.**

## Where things are

| Item | State |
|---|---|
| Baseline | main `cd9bac4`, pull requests 1 to 23 merged |
| Repair | [pull request 24](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/24), draft, head `4e72977`, [VALIDATION_REPAIR.md](VALIDATION_REPAIR.md) |
| Audit | [pull request 25](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/25), draft, branch `claude/healthhub-r5b-audit`, built on the repair |
| Independent freeze | `b73b4f18208990a2202218b0046685b39a9a6a3c`, [R5B_PROTOCOL.md](R5B_PROTOCOL.md) |
| R5B audit | [R5B_AUDIT.md](R5B_AUDIT.md) |
| R5A review | [R5A_REVIEW.md](R5A_REVIEW.md) |
| R3 review of `ed9c3bc` | partial, open items listed in [R3_REVIEW.md](R3_REVIEW.md) |
| R2, R3 and R4 corrections | notes of 2027-01-02 at the top of [R2.md](R2.md), [R3.md](R3.md), [R4.md](R4.md) |
| Discrepancies, machine-readable | [results/discrepancies_20270102.json](results/discrepancies_20270102.json) |
| Release v0.1.0 | unchanged |

## Tests

| Suite, commit `775168a` | Result |
|---|---|
| `validation/` | 234 of 234 passed, 0 skipped |
| `tests/` of main | 266 of 266 passed |
| Node, browser | 15 of 15, 27 of 27 |
| Audit command, commit `80b0325`, other library versions | all ten stages passed |
| R4 on CT, VMTK, Blender scene, full atlas | **not run**, inputs not supplied; readiness is INCOMPLETE |

Every test name and three earlier failures with their causes: [results/audit_tests.json](results/audit_tests.json).

## Open

| Item | Needs |
|---|---|
| R5B candidate | an implementation by Codex; then section 4 of the audit |
| Ties in the R5A scorer, release profile, `tools/r5a/legacy.py` | changes by Codex, requested |
| R4: side, endpoints and connection | a person, see [r4_review.html](results/r4_review.html) |
| R3: full replay, friction cases, original archive, paired noise, browsers | more review time; the archive needs a source |
| R5 on measured data | licence, owner's instruction and a new reviewed gate |

## Reproduce offline

```bash
python validation/reproduce_audit.py --out build/claude/audit-new --replay --forecast
```

About 18 minutes on four cores. Without `--forecast` about 2 minutes. Needs NumPy and SciPy. The R3 review needs Numba and `--r3-checkout`.

---

# 历史记录：2026-12-31 的状态

更新日期 2026-12-31。每次恢复工作时先读本文件，再读 [ISSUES.md](ISSUES.md)。

## 版本

| 项目 | 值 |
|---|---|
| 仓库 | liuyn138-glitch/Ultimate-Human-anatomy |
| 工作分支 | `claude/healthhub-r5`，直接位于主仓库 |
| 起始基线 | main `034306250338c8127a37b88898e805ab501b0a51` |
| 已合入的 main | `1354335`，含 PR 1 至 18 |
| 被测的发行 | `healthhub-v0.1-rc-e1b9cd577d`，已公开，12 个文件，登记的 11 个摘要全部一致，见 [RECHECK.md](RECHECK.md) |
| 被测的正式版 | `healthhub-v0.1.0`，已公开，14 个文件，源提交 `aca5ab7`，结论为通过，见 [RELEASE_V010.md](RELEASE_V010.md) |
| 官方 OBJ 压缩包 | SHA-256 `ac7d9ab0b3d75b4c75445f0f39e3782f309bbb321d2191f449773107ae504793`，云端直接从 LSDB 下载，与来源锁一致 |
| 输入 `examples/renal.csv` | SHA-256 `c1444189775284e3ae5702209d6a04e15e93209473450f51e2c2e346c8c8ee38` |
| 输入 `examples/summary.json` | SHA-256 `582f731fa282446216b68aa10d8c616a768b4e2755d7e21857fb83439529ba01` |

最初要求经 Fork 提交。仓库所有者随后邀请云端所用账号成为协作者，并授权直接推送独立分支，Fork 要求已撤销。没有推送过 main 或 `codex/healthhub-v01`。

## 里程碑

| 编号 | 内容 | 状态 |
|---|---|---|
| M0 | 云环境与仓库核对 | 完成 |
| M1 | 解析与离散参考解 | 完成 |
| M2 | 数值核验、收敛、守恒 | 完成 |
| M3 | 错误注入 | 完成，42 / 42，误报 0 / 6 |
| M4 | 解剖元数据与几何核查 | 完成，肾区 60 项通过；全身 1 项失败，来自官方图谱 |
| M5 | 交互查看器与浏览器测试 | 完成，28 / 28，仅 Chromium |
| M6 | 报告与路线图 | 完成 |
| M7 | 全量回归与 Pull Request | 见 PR 页面 |

## 测试数量

| 测试 | 通过 | 跳过 |
|---|---:|---:|
| Python 单元测试 | 167 | 0（没有 Blender 时跳过 2，没有 NumPy 时另跳过 18，没有 SciPy 时另跳过 19） |
| Node 单元测试 | 15 | 0 |
| 浏览器测试 | 28 | 0（没有 `renal.glb` 时为 27） |
| main 自带测试 @ `1354335`，在本分支上运行 | 151 | 0（没有 SciPy 与 VTK 时跳过 16） |

## 环境

Anthropic 托管云端容器，Linux x86_64，4 个虚拟 CPU（Xeon 2.30 GHz），15 GiB 内存，无 GPU。Python 3.13.18（单元测试另在 3.11.18 与 3.12.3 通过），Node 22.24.0，Chromium 159（软件渲染），Playwright 1.63.0，Blender 5.3.1（PyPI 的 bpy 包），svZeroDSolver `b56efa1`，three.js 0.188.0，esbuild 0.28.2。没有访问任何个人电脑。

## 恢复与复核命令

```bash
git clone https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git
cd Ultimate-Human-anatomy
git switch claude/healthhub-r5
python validation/reproduce.py --out build/claude/full-01
```

加上查看器：

```bash
cd viewer && npm ci && cd ..
python validation/reproduce.py --out build/claude/full-02 --viewer
```

加上 Blender 与第三方求解器（需要 CPython 3.13）：

```bash
python -m venv build/claude/bpy && build/claude/bpy/bin/pip install bpy==5.3.1
python -m venv build/claude/svz && build/claude/svz/bin/pip install git+https://github.com/SimVascular/svZeroDSolver
```

把发行文件下载到一个目录，官方 OBJ 压缩包与三张表下载到另一个目录，再运行：

```bash
python validation/reproduce.py --out build/claude/full-03 --candidate <发行目录> --sources <官方文件目录> --bpy build/claude/bpy/bin/python --svzerod build/claude/svz/bin/python --viewer
python validation/atlas_check.py --candidate <发行目录> --sources <官方文件目录> --scope body --out build/claude/atlas-body
```

最后一条命令目前以状态 1 结束，原因是官方图谱自身的四对左右标签错误（ISSUES.md 第 2 项），不是程序故障。官方文件地址见 `reports/codex/sources.lock.json`。

## 尚未完成

1. 官方图谱四对左右标签的最终判断。提示已由 PR 3 加入。
2. 不同器官之间的重叠检查。同一网格内的自交已核对，肾区为 0，见 [REVIEW_PR3.md](REVIEW_PR3.md)。
3. 真实显卡、Firefox、Safari 与真实手机上的查看器测试。
4. 解剖形态的专业审阅。
5. R4 复核单的人工填写。
6. R5 数据的许可。

最重要的未决科学风险：模型参数没有任何实测数据约束，见 ROADMAP.md 第 1 节。

## 给 Codex 的集成步骤

1. 审查 PR，确认改动只在 `validation/`、`viewer/`、`reports/claude/`。
2. 在合并后的工作树运行 `python validation/reproduce.py --out <新目录>`，状态应为 PASS。
3. 处理 ISSUES.md 第 1 项（开口的表述）、第 2 项（左右标签提示）与第 5 项（一行数值修正）。
4. 若重新生成 `examples/`，查看器构建会拒绝运行，直到核对新数据并更新 `viewer/src/provenance.json`。
5. 若重新生成 `renal.glb` 或 `body.glb`，同样更新该文件中的登记摘要，否则界面会显示“来源未核验”。
6. 完整发行的复核已完成，见 RECHECK.md。

后续研究 R1（压力依赖阻力与自身调节）已完成并合入 main，见 [R1.md](R1.md)。PR 3 的合并后复核见 [REVIEW_PR3.md](REVIEW_PR3.md)。

后续研究 R2（可辨识性与贝叶斯估计）已完成并合入 main，见 [R2.md](R2.md)。

后续研究 R3（0D–1D 耦合的单支动脉）已完成，见 [R3.md](R3.md)。

后续研究 R4（从公开影像得到管腔与中心线）的算法部分已完成，见 [R4.md](R4.md)。左右与连接的人工核对待完成，使用[复核单](results/r4_review.html)。

后续研究 R5（用实测压力与流量检验模型）的计划见 [R5_PLAN.md](R5_PLAN.md)。已暂停，所有动物记录封存。
