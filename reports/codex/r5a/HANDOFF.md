# 版本与审阅交接

上游为 [Ultimate Human anatomy](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy)，本地归属分支 [codex/healthhub-r5a](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/tree/codex/healthhub-r5a)。起点为已合入 #19–#22 的 [17032bc](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/17032bc505f6c038b93f0eb26a30e89f5bce9eb8)。原工作树保持原状。本分支只新增或编辑 R5A 的构建方文件，未替其他作者修改源代码、验证用例、历史采样或资产。

## 从哪里开始复核

1. 先读[访问限制](../../../docs/r5/ACCESS.md)，再比对候选协议的原始提交与当前版本。只复算合成数据。独立审阅无需任何原始动物记录或本地机器访问。
2. 在[重算指南](REPRODUCE.md)中核对输入、波形约定、百分数及种子。用自己的实现检查规定的 200 搏夹具，再在相同频带分别核对七种预测、D 与模板比较。优先尝试推翻[相位反例](PHASE.md)中的有限样本恒等式和[仪器反例](../../../docs/r5/AMBIGUITY.md)中的全频等价。
3. 把同一作者不同算法的交叉计算与外部独立签字分开。请把差异、固定 SHA 和测试证据放在独立 GitHub 分支或 Fork PR。不要传递原始记录、缓存或机器访问方式。提交的审阅意见本身不授权解封或合并。
4. 故障注入仍由原验证方维护。若后续提交递归遍历补丁，应检查相对路径键是否保留子目录身份、是否只处理文件及是否覆盖全部原任务。先审差异，再在新隔离检出复测，单独报告主线、云端与组合结果。

## 已核对的云端状态

2026-12-31 16:08 UTC 复查时主线仍为上述起点。云端 [claude/healthhub-r5 的 5b0deb8](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/5b0deb87259871c03dfd3b43008bea4cf06ec20f) 与主线的共同祖先为 `5a3c58b968555063b94d55c3038428cd03426f3e`。相对共同祖先只有 `reports/claude/R5_PLAN.md`、`ROADMAP.md`、`STATUS.md` 三份文档，说明许可暂停。没有主线目录错误的补丁，也未发现相关开放 PR。没有把较早分支作为新的主线或借用其签字。

## 版本账本

| 次序 | 提交 | 作用 |
|---:|---|---|
| 1 | [6be98c8](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/6be98c8947d38fef7f037e004b6ce06c8efcb4c5) | 先锁定待审协议 1.0.0、配置及交换格式 |
| 2 | [7c39ebe](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/7c39ebe870a4b58bfeb8959e6fb288aa3cdb45ec) | 七模型、因果状态、锁定接口和合成反例 |
| 3 | [6ae4294](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/6ae42947ea43536a96ed124958da359dc206b61b) | 冻结开发主分析，单列探索提案 |
| 4 | [f6cba01](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/f6cba01f2859d9361a74bbd96643d640c0de9ed5) | 主线状态、原验证错误、R3 对照 |
| 5 | [c6575ea](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/c6575ea2d530de7fc64b8ee3ec39040f41be2971) | 严格表格、剖面反演、状态和旧口径对照 |
| 6 | [c375c46](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/c375c4628e8b7b6b67c819ebbc7790568ed009ef) | 归档合成夹具、232 次扰动及暂停前最后汇总 |
| 7 | [de8869f](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/de8869f22ebb41b7d4c2efc8317955aeecf217cb) | 获知许可暂停后封闭全部记录访问 |
| 8 | [009f439](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/009f43908dec6b262a4c3921f230fc9bd95e6801) | 中文单文件实验台第一版 |
| 9 | [2a562ee](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/2a562ee7b39ed78ee2f910b5fa25973ca2d085a0) | 先说明追加的仪器等价问题 |
| 10 | [386ba03](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/386ba034a6a748e588a081b279233f3540457884) | 独立验证全频等价与边界零方向 |
| 11 | [57495ff](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/57495ff45734ad5997c79e793970e7dc0c3f5f79) | 宽频等价实验数据 |
| 12 | [c488196](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/c488196936c5907148b644069048d843ae3edf5e) | 频率控制及浏览器数值检查修复 |
| 13 | [8b1a4a2](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/8b1a4a2b2792fb69ca886d8d1ebe57b201ea6614) | 严格离线重建、双格式和覆盖检查 |
| 14 | [0afd534](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/0afd534ad02023c021e1f1a48e578bb9c9c4471c) | 保存两份干净检出与浏览器证据 |
| 15 | [51c60d5](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/51c60d58d472f521f9146ad7e86f911c33aeecc1) | 改用当次计算数据建页，检查禁止回退 |
| 16 | [d9b36b1](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/d9b36b185514dc92fc06e42e47bde50dbf76fd45) | 核对测试标识，打包初版八页 PDF |
| 17 | [08276e8](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/08276e8ff920bbc24cdf57657080a0f311823115) | 推导、合成及冻结结果、失败记录 |
| 18 | [52e1599](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/52e1599ed63669bfd0ea6ab937227db706661f97) | 先锁定共同时标与测量噪声补充方案 |
| 19 | [47bc03a](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/47bc03a5ce0571b33912a6703b8ba307545d166d) | 去相位模板与五项额外测试 |
| 20 | [4876f16](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4876f1670d3cdba6ae62ecebf839af137e053bab) | 64 次双列结果及反例说明 |
| 21 | [4acaf16](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/4acaf16088060cae1ff871cd18a5f03d463907b0) | 整合相位页面、导出核对与 13 件重建 |
| 22 | [1f4cb52](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/1f4cb5272b46ed1c7a18b20fa007bf9ac82b3d98) | 四次检出中的最终回执、新长图检查、9 页 PDF 和证据核对程序 |

后续提交仅整理上述受测版本的交付物、核查器、报告及摘要。最终提交号取自草稿 PR 的 head，并以下列方式核对。仓库内的清单不对自身或未来的提交号作循环引用。

~~~powershell
git status --short --branch
git rev-parse HEAD
git ls-remote origin refs/heads/main refs/heads/codex/healthhub-r5a
git log --reverse --format="%H %s" 17032bc505f6c038b93f0eb26a30e89f5bce9eb8..HEAD
git diff --stat 17032bc505f6c038b93f0eb26a30e89f5bce9eb8..HEAD
~~~

**终点为待审提交。** 没有执行合并、发布、权限调整、外部作者联系或确认研究。授权、独立复核和人工验收均需另行完成。
