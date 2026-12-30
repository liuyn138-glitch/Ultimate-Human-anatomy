# HealthHub v0.1 · 候选构建交接

主仓库 liuyn138-glitch/Ultimate-Human-anatomy，工作分支 codex/healthhub-v01，基线 034306250338c8127a37b88898e805ab501b0a51。仅使用参考图谱和合成血流。

生产批次 release-03 已在本机完成，尚待独立复核。[研究与复现记录](../reports/codex/RUN.md) · [来源锁](../reports/codex/sources.lock.json) · [本机测试](../reports/codex/tests.txt) · [解剖索引](../reports/codex/organs.csv) · [逐帧读回](../reports/codex/frames.json)

- Blender 5.3.1 生产批次已核对 2,234 个全身网格和 11 个局部网格，两个 GLB 已另行导入核验。看图从 [双肾动画](../reports/codex/renal-cycle.webp) 开始。
- 本地 28 项单元测试和单独的四面体烟雾测试已通过。图谱原始表面不满足已验证的封闭流体域条件。计算限于合成双支路 RCR 模型。
- 生产构建提交 ed101c17550636174e1136ce1ccbcc661077cf7f，验收和打包代码随后提交。当前 PR #1 指向本工程分支。截至本次打包前，未见独立托管云端分支、Fork PR 或带被测提交和资产摘要的独立报告。
- 发布时将源提交、下载位置与 SHA-256 补入本页。独立复核只经 GitHub 交接，须核实来源、测试证据和候选版本后再决定集成与正式发行。
