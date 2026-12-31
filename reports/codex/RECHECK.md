# release-03 的源几何与数值复核

2026-12-31，构建方本机，基于候选提交 e1b9cd577dc1201eae2b95ef1598a7884b789ba5 和 [PR #2](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/2) 的 eed8c99756cf4bf8ccf99f26556bf9199e20f6af。本文补正原批次对存储边界的解释，不改发行资产或云端报告。

## 结论与复现

使用候选资产目录作为输入。完整图谱检查退出码为 **1**，54 项通过、6 项警告、1 项失败、1 项不适用、0 项阻塞。失败项 G_DUPLICATE 有 5 对，原始输入逐对可复现。保留失败状态，暂不放行正式版。肾区和全身场景的单独 Blender 回读均通过。构建方在 Windows 运行已审阅代码，不能据此推定云端已审完整图谱。

~~~powershell
$assets = 'dist/healthhub-v0.1-rc-e1b9cd577d'
python tools/topology.py --build build/release-03 --out build/topology-02.csv
python tools/source_duplicates.py --build build/release-03 --out build/duplicates-02.json
foreach ($part in 'renal','body') {
    & $env:BLENDER_EXE --background --factory-startup --disable-autoexec --python-exit-code 1 --python validation/blend_inspect.py -- --blend "$assets/$part.blend" --scope $part --csv examples/renal.csv --out "build/local-$part-inspect.json"
}
python validation/atlas_check.py --candidate $assets --scope body --scene-report build/local-renal-inspect.json --csv examples/renal.csv --out build/local-audit-body-01
~~~

## 一对多的编号与几何

[源文件追溯](source_duplicates.json)记录官方压缩包摘要、不同 OBJ 字节的各自摘要以及相同的 Blender 网格签名。每一对的顶点和面索引序列完全一致，主 FMA 也相同。2,234 个 FJ 对应 2,229 种有序几何签名，不等于 2,229 个器官。两个场景都遵守每个 FJ 一个物体。几何重合应在汇总体积、质量或表面积前单独处置。

| FJ 一 | FJ 二 | 主概念 | 源名称 |
|---|---|---|---|
| FJ1846 | FJ2013 | FMA50737 | celiac artery |
| FJ1916 | FJ2386 | FMA70447 | caudate lobe branch of right hepatic artery |
| FJ1924 | FJ2394 | FMA71708 | right lobe branch of right hepatic artery |
| FJ2440 | FJ2769 | FMA9615 | cricoid cartilage |
| FJ2772 | FJ3201 | FMA52749 | hyoid bone |

## 表面统计

[逐 FJ 表](topology.csv)对比原始索引和每个 OBJ 内的精确同坐标归并。折叠面与其留下的未引用点单列。云端代码和本机另写的实现均对原始 ZIP 计算。第一轮计入 FJ1287 的 4 个与 FJ1371 的 2 个孤立点，造成连通分量和欧拉数差异。统一为仅统计面引用的顶点后，所有 2,234 个 FJ 的 8 项指标逐一相符。见[本机检查记录](local-atlas-audit.json)、[肾区回读](local-renal-inspect.json)和[全身回读](local-body-inspect.json)。

| 统计 | 全身 | 肾区 |
|---|---:|---:|
| 按原索引计算的边界边 | 1,562,184 | 6,656 |
| 按原索引计算的分量 | 147,785 | 316 |
| 每个 FJ 内的坐标去重后合计 | 3,348,222 | 10,553 |
| 折叠面 | 98 | 0 |
| 未引用坐标 | 6 | 0 |
| 按坐标归并后的分量 | 7,290 | 11 |
| 单面边 | 12 | 0 |
| 超过两面共用的边 | 126 | 0 |

12 条单面边都属于 FJ3553，126 条多面边分布于 18 个 FJ。独立程序还标记 306 个 FJ 的 3,099 个重复面、12 个 FJ 的 49 个零面积三角形，以及 196 个 FJ 中的 901 个负向分量。内表面方向可能有其几何含义，未自动翻转。上述数值按 FJ 汇总，保留重复对。肾区每个外表面各有一个分量，欧拉数均为 2，无上述警告涉及的重复面、零面积三角形或朝向异常。未验证自交、壁厚、管腔和流体端面。原始网格不作任何焊接或修补。

## 慢支路压力测试

在恒压差 90 mmHg、静脉压 5 mmHg、阻力 2 和 8 mmHg·s/mL 下，解析腔压为 77 mmHg。把合成顺应性依次设为 10⁴、10⁷、10¹⁰、10¹³ mL/mmHg。原算法的最大压力偏差约为 2.53×10⁻⁹、2.47×10⁻⁵、0.0115、12.44 mmHg。采用[模型说明](../../docs/MODEL.md)的偏差形式后，四次恒压试验返回的压力均为 77，正弦工况的最大平衡残差低于 10⁻¹² mL/s。该测试考察舍入误差，不表明这些参数有生理意义。

运行 python -m unittest discover -s tests -v 通过 33 项。运行 python healthhub.py demo --out build/demo-follow01，逐字节对比原构建 release-03 的 renal.csv、summary.json、experiments.json、bindings.json 和 renal.svg，全部一致。仓库示例 summary.json 使用 LF，Windows 生产文件使用 CRLF，文本和数值相同。候选源码仍指向原提交，极端参数修正与拓扑复核程序需要单独复核。

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

[来源](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html) · [许可](https://creativecommons.org/licenses/by/4.0/)。新增统计及解释，未改原网格。
