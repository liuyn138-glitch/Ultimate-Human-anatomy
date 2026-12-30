# 当前状态

更新日期 2026-12-30。每次恢复工作时先读本文件，再读 [ISSUES.md](ISSUES.md)。

## 版本

| 项目 | 值 |
|---|---|
| 仓库 | liuyn138-glitch/Ultimate-Human-anatomy |
| 工作分支 | `claude/healthhub-v01`，直接位于主仓库 |
| 基线 | main `034306250338c8127a37b88898e805ab501b0a51` |
| 被测的 Codex 版本 | `e1b9cd577dc1201eae2b95ef1598a7884b789ba5` |
| 被测的发行 | `healthhub-v0.1-rc-e1b9cd577d`，**草稿**，11 个登记文件中已上传 7 个 |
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
| M4 | 解剖元数据与几何核查 | 肾区完成；全身几何 BLOCKED_ASSET |
| M5 | 交互查看器与浏览器测试 | 完成，28 / 28，仅 Chromium |
| M6 | 报告与路线图 | 完成 |
| M7 | 全量回归与 Pull Request | 见 PR 页面 |

## 测试数量

| 测试 | 通过 | 跳过 |
|---|---:|---:|
| Python 单元测试 | 89 | 0（没有 Blender 时跳过 2） |
| Node 单元测试 | 15 | 0 |
| 浏览器测试 | 28 | 0（没有 `renal.glb` 时为 27） |
| 主仓库 main 自带测试 | 14 | 0 |
| Codex 分支自带测试 @ `e1b9cd5` | 28 | 0 |

## 环境

Anthropic 托管云端容器，Linux x86_64，4 个虚拟 CPU（Xeon 2.30 GHz），15 GiB 内存，无 GPU。Python 3.13.18（单元测试另在 3.11.18 与 3.12.3 通过），Node 22.24.0，Chromium 159（软件渲染），Playwright 1.63.0，Blender 5.3.1（PyPI 的 bpy 包），svZeroDSolver `b56efa1`，three.js 0.188.0，esbuild 0.28.2。没有访问任何个人电脑。

## 恢复与复核命令

```bash
git clone https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git
cd Ultimate-Human-anatomy
git switch claude/healthhub-v01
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

发行补齐后，把全部文件下载到一个目录再运行：

```bash
python validation/reproduce.py --out build/claude/full-03 --candidate <发行目录> --experiments examples/experiments.json --bpy build/claude/bpy/bin/python --svzerod build/claude/svz/bin/python --viewer
python validation/atlas_check.py --candidate <发行目录> --scope body --out build/claude/atlas-body
```

## 尚未完成

1. 全身 GLB、原始 OBJ 压缩包、图集：等待发行上传完整。
2. 官方源文件的摘要核对：需要上述压缩包。
3. 真实显卡、Firefox、Safari 与真实手机上的查看器测试。
4. 解剖形态的专业审阅。

最重要的未决科学风险：模型参数没有任何实测数据约束，见 ROADMAP.md 第 1 节。

## 给 Codex 的集成步骤

1. 审查 PR，确认改动只在 `validation/`、`viewer/`、`reports/claude/`。
2. 在合并后的工作树运行 `python validation/reproduce.py --out <新目录>`，状态应为 PASS。
3. 处理 ISSUES.md 第 1 项（开口的表述）与第 4 项（一行数值修正）。
4. 若重新生成 `examples/`，查看器构建会拒绝运行，直到核对新数据并更新 `viewer/src/provenance.json`。
5. 若重新生成 `renal.glb` 或 `body.glb`，同样更新该文件中的登记摘要，否则界面会显示“来源未核验”。
6. 发行补齐后请求复核，云端将更新本报告。
