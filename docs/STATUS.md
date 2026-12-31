# HealthHub v0.1 · 工程验收与发行记录

## 2026-12-31 整合

云端 [PR #2](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/2) 的完整公开候选复核为 f9120139895d579c43e167a93b0e49e343232a4f，已随 [PR #4](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/4) 的 5382bd7a2a01b680b9788a8e6ee3e1b8eccd99e3 合入 main 的 caa470d。Codex 在 [PR #3](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/3) 集成对应主线，未改动独立核验程序或云端报告。集成提交 1615d6a，几何构建 8e24a15，查看器 a4b9916。正式发行上传和回下载由单独记录确认。

- [独立结论](../reports/claude/RECHECK.md)与[生产复核](../reports/codex/acceptance/RUN.md)。软件、数值、资产完整性和提示符合本次工程范围。所有 2,234 个网格和 FMA 关系保留，原始 G_PAIRS 仍失败。四对源标注冲突已在 [中文检索表](../reports/codex/acceptance/organs.csv)、Blender、GLB 与查看器中提示。原始网格的[自交筛查](../reports/codex/acceptance/self-overlap.csv)按各 FJ 统计，肾区 11 件均无检出的异常接触。
- [构建方测试](../reports/codex/acceptance/integrated-tests.txt) 52 项，含新增 5 项 R1 独立检验。集成验证套件 111 项、零跳过，含 16 项调节模型测试。Node 15 项、Chromium 28 项另行通过。云端原始复核覆盖候选版与 0b437f7。本机复核新序列化和警示层。见 [预检差异](../reports/codex/acceptance/preflight.json)与[发行步骤](PUBLISH.md)。
- [R1 独立复算](../reports/codex/acceptance/R1.md)覆盖两种边界、延迟、临界增益、300 s 脉动和反例。未经人体数据校准。正式双肾动画仍使用 v1 的原始无调节 RCR 合成信号。

## 早期候选的历史记录

下文保留初次交接时的检查数量与阻塞。后续独立复核已补齐所有候选文件，旧的 G_DUPLICATE 判断由明确的同形来源追溯和警示取代。请以上面的复核结论为准。

**已发布[候选版 healthhub-v0.1-rc-e1b9cd577d](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-v0.1-rc-e1b9cd577d)，尚待完整独立复核。** 全身专项有一项未通过，保留原始记录。未发布正式版。

[本批次数字与复现命令](../reports/codex/RUN.md) · [拓扑勘误与重复源追溯](../reports/codex/RECHECK.md) · [本机集成复测](../reports/codex/integration/README.md) · [中文器官索引](../reports/codex/organs.csv) · [双肾动画](../reports/codex/renal-cycle.webp)

### 版本和交接边界

- 主仓库 [liuyn138-glitch/Ultimate-Human-anatomy](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy)，初始 main 为 034306250338c8127a37b88898e805ab501b0a51。[PR #1](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/1) 已合入 main，合并提交 18cbc97072e8821492605f2e6995369368896422。
- Blender 5.3.1 的生产批次为 release-03。几何构建代码 ed101c17550636174e1136ce1ccbcc661077cf7f，候选源码与远端标签均锁定 [e1b9cd577dc1201eae2b95ef1598a7884b789ba5](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/e1b9cd577dc1201eae2b95ef1598a7884b789ba5)。发布后未改原资产。
- 云端 [PR #2](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/2) 来自主仓库 claude/healthhub-v01，审查版本 eed8c99756cf4bf8ccf99f26556bf9199e20f6af。其[原始状态](../reports/claude/STATUS.md)覆盖候选提交及当时可得的 7 项登记资产，另有 SHA256SUMS。肾区 GLB、场景和示例数据的摘要已与相应记录比对。其余四项大型资产当时缺失。保留云端原文和草稿状态，不能把后来的本机复测计为云端通过。
- 集成分支 codex/healthhub-v01，[PR #3](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/3) 暂存待复核。5a03187 记录源重复、拓扑与慢支路修正，3f72ec8 同步 main，60368ef 集成已审查的 78 个文件，b460565 修正播放启动时的负帧差并提供离线演示构建和 Windows 验证入口。验证代码和独立原报告与云端提交逐字节相同。查看器变化只涉及时间控制及相应的可重建 HTML。既有波形和静态模型未改。
- 正式版仍需托管云端按完整发行摘要复测，独立确认 5 对源几何重合、全身警告、极长时间常数修正和浏览器回放。保留所有 FJ，禁止为使测试转绿而删除几何或放宽独立规则。双方验收完成后再从同一集成提交制作正式版。

### 发行文件与回下载

2026-12-31 核验 GitHub Release 504537831，isDraft 为 false，isPrerelease 为 true。补传时仅上传缺件，没有覆盖或删除已有文件。首次整包下载中断后改用官方 Releases API 分段重试。草稿与无登录公开入口各自下载到独立目录，分别以 tools/receipt.py 验证名称集合、长度和 SHA-256。每轮均为 **12 项，516,795,651 字节**，全部一致。[逐项回执与资产 ID](../reports/codex/integration/release.json) · [原始来源锁](../reports/codex/sources.lock.json)。

HealthHub-evidence.zip 是供快速复核的证据包。完整全身复核须取齐全部文件。SHA256SUMS 登记其余 11 项，最后一行给出清单自身的独立摘要。

| 下载 | 字节 | SHA-256 |
|---|---:|---|
| [renal.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/renal.blend) | 573,273 | `19a63227f3de533be4ff0a4c1bca92ef612109802d24342c97ca63c973f1075a` |
| [body.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/body.blend) | 149,401,715 | `3bf67d16259b99ba0ed52846f80d6fcdc292af0b54b5bfa61893a638de4f725c` |
| [renal.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/renal.glb) | 473,292 | `328eaeee3e7ed6b7c1364839b98f6e6395b2174973ca7e02bd43568f43bffd54` |
| [body.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/body.glb) | 147,826,360 | `54b5658b4ef0661f374097f2b922ea4e3dddf00033571db8a8aeec69af3ce169` |
| [renal-cycle.webp](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/renal-cycle.webp) | 821,118 | `78bc5d30c9f275f8528f8e3149ca1d5215fc91522b84a1434e667350c4a30285` |
| [HealthHub-evidence.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/HealthHub-evidence.zip) | 1,047,221 | `017ccfad09bf4b76bc74d336ccd896b18eddbe34c92b3746e37972a4e66a4bad` |
| [HealthHub-atlas.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/HealthHub-atlas.zip) | 71,937,745 | `5ddef4e99289dd8569f25e99dbaf719cb7342fa1c9b3ecda5fbc2fad9927d014` |
| [HealthHub-reports.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/HealthHub-reports.zip) | 513,876 | `2ba703ef366bd5ee687a4eaf300beb545a3e72c59ae66e34999160c37af1811f` |
| [BodyParts3D-IS-A-inputs.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/BodyParts3D-IS-A-inputs.zip) | 144,197,788 | `d175ee73256c0db3fb48a857d727b455b302090ae38b7a616f7a65989617ff58` |
| [build.json](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/build.json) | 1,669 | `687373631dc6e781d79a0e19de408c9bc769244df07bc0d1877cf27cd8ea6553` |
| [ATTRIBUTION.txt](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/ATTRIBUTION.txt) | 678 | `cc3af3b0eb6fd8b785e5c180deaffb13e58d6ba33d58e8f3341608e419ecfb9d` |
| [SHA256SUMS](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1-rc-e1b9cd577d/SHA256SUMS) | 916 | `1f5ba5bc67d614e7edb8c76d1b389e4bc46a3e798a71ac167299c04ab7b491ad` |

### 结果摘要

- 全身 2,234 个 FJ、2,229 种有序几何签名，肾区 8 项结构共 11 个 FJ，缺件 0。肾区逐 FJ 同坐标归并后，全部单分量且无边界边。原始索引统计和复核值并存。全身 G_DUPLICATE 失败来自 5 对上游同几何 OBJ。查阅[完整检查项目](../reports/codex/local-atlas-audit.json)。
- 压差固定的合成 0D 周期模型，平均入口和出口流量相同。对称组左右 9 / 9 mL/s，左近端阻力翻倍组为 7.5 / 9 mL/s。联合最大瞬时残差低于 6×10⁻¹³ mL/s。不能据此推断实际个体、滤过率或三维流速。
- 集成版项目单元测试 35 项、验证套件 89 项、Node 15 项、Chromium 28 项均通过。肾区资产审查有 59 项通过、2 项警告、1 项不适用。全身另有 54 项通过、6 项警告、1 项不适用、1 项失败。各套件有重叠，数字不相加。
