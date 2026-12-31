# 旧版回归与适用范围

基线 13543359d8a6a542e168f71dfe03ff4abfd4b856。两套独立 Windows x64 CPython 3.12.14 环境，均用 NumPy 2.3.5、SciPy 1.16.3 和 Pillow 13.0.0。用项目原锁 research/renal_lumen/windows-py312-volume.lock，在第二个环境仅替换 VTK 为 9.3.1，Windows CPython 3.12 wheel 的 SHA-256 为 685988e09070e06c8605886591698fd42d8225489509b6537a5046cd034cc93e。未在 Linux 实跑。

| VTK | 旧 21 项 | 扩展 27 项 | 四节点 MeanRatio | 216 单元夹具最大差 | 全部 214,272 单元最大差 |
|---|---|---|---|---:|---:|
| [9.3.1](https://github.com/Kitware/VTK/blob/v9.3.1/ThirdParty/verdict/vtkverdict/V_TetMetric.cpp#L1659-L1695) | [1 错误](baseline-931.txt) | [全通过](fix-931.txt) | [Q](vtk-931.json) | 3.33e−16 | 6.66e−16 |
| [9.5.2](https://github.com/Kitware/VTK/blob/v9.5.2/ThirdParty/verdict/vtkverdict/V_TetMetric.cpp#L1683-L1711) | [全通过](baseline-952.txt) | [全通过](fix-952.txt) | [Q 的 3/2 次幂](vtk-952.json) | 3.33e−16 | 9.99e−16 |

令 S 为六条边长平方之和。Q = 12(3V)^(2/3)/S。新公式 6√2 V/(S/6)^(3/2) 与 Q^(3/2) 相等，仅针对 V>0。旧代码在 9.3.1 上的夹具最大偏差 0.148125，而两版体积相对差 2.22e−16，角度差 8.53e−14 度。先用固定的非正则四面体 (V,S)=(1/6,15.75) 确定约定，另一例 (0.5,22.1875) 必须一致。不会按单元挑最小差。无匹配、混合约定、翻转、重复点和数据被改均拒绝。探测原值和两种差值留在 JSON。未知约定写 UNSUPPORTED 并非零退出。体积相对差与质量绝对差仍须小于 1e−10，角度仍小于 1e−8 度。不改既有发布字段或回执。

~~~powershell
python -m unittest tests.test_volume tests.test_acceptance tests.test_r3_regression -v
python tools/vtk_regression.py --archive HealthHub-Tetrahedra.zip --out build/probes.json
~~~

输入来自[原研究预览](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-mesh-v0.2.0-alpha.1)。已复用原回下载与第 21 次运行的证据按 docs/PUBLISH.md 和 reports/codex/r2/README.md 重新执行 compare_release.py --suite r2 --complete 与 review_formal.py。输出 SHA-256 分别为 402961bd12303a44f0c79e941f2f4141944dd43e23081b1fc36f422c25f7fa3a 和 ac4c5e2ec90868625efe1a76db75c485e5fc024058c756287453f84c0a607fb7，与原证据逐字节相同。14 件、130 条检查和 2,234 行匹配。没有改变或重新发布场景。

原全身 G_PAIRS 仍 FAIL，4 对侧别冲突已警示。现有严格检查只接受完全相同的已知例外。错场景、错摘要、替换失败项、即使顶层仍 PASS 但漏掉 r2 或可选阶段、跳过 1 项等负对照均被拒绝。独立工具的基础运行只描述已执行的阶段，不代表完整验收或 R3 通过。未替云端更改检查或作结论。
