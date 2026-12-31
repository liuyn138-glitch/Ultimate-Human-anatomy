# 双肾端面的通量怎样传到四面体网格

**研究预览，2026-12-31 UTC。** 在[四个独立人工短段](../PORTS.md)上保留原壁，生成体网格，并将八个端面的合成通量分配到对应的外表面。这项试验能检出某片通量错配，不能确认真实管腔、分支连接、边界条件或患者血流。全身与肾区正式版均未改变。

[体网格研究预览](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-mesh-v0.2.0-alpha.1) · [离线检查页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Mesh-Review.html) · [四段网格 ZIP](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Tetrahedra.zip) · [下载核验和复现](RELEASE.md)

[逐面 CSV](face-flux.csv) · [字段说明](FORMAT.txt) · [原始计算](volumes.json) · [第二套算法](audit.json) · [浏览器实测](browser.json) · [本机项目回归](tests.txt) · [输入包与回执](../RELEASE.md) · [两端试切](../pairs/README.md)

![右肾静脉入口的相同通量在不同三角面上分配](map.png)

## 怎样复查第 4687 号面

打开同批次的 HealthHub-Mesh-Review.html。默认选择右肾静脉入口。点「跳到流量差最大处」会定位到边界面 4687，对应 RRV.vtu 中第 237 号四面体的局部顶点 3 的对面。编号从 0 起。外法向流入为负。单位输入下，交叠积分约为 −0.0016862 mL/s，质心法约为 −0.0021451 mL/s。符号由局部名义方向约定，不能据此推断影像中的血流方向。

两张图使用同一个平面坐标系，由该段出口向入口观察。图 A 的色标为该三角面的平均法向速率与整面平均速率之比。图 B 以质心法速率减去图 A 的速率，除以整面平均速率。橙色代表质心法给该面分得更多，蓝色为更少。点击任一图或输入面号，两图同步定位。选择合成工况后拖动滑块，图中比值不变，右侧流量按波形缩放。

## 四段网格与验收结果

所有几何均使用 [BodyParts3D IS-A 4.0](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html) 统一坐标，单位 mm。每段采用 25 处平行截面、每圈 96 个外缘点，沿用前一批按截面质心缩放 0.85 倍的人工几何。本次只处理原位两端，未把 900 组试切全部做成体网格。

| 短段 / 原 FJ | 入选层数 | 四面体数 | 体积 mm³ | 一层时最小 Q | 入选最小 Q | 最小内二面角 |
|---|---:|---:|---:|---:|---:|---:|
| 左肾动脉 LRA / FJ2046 | 8 | 55,296 | 577.8166 | 0.07165 | 0.48124 | 16.23° |
| 右肾动脉 RRA / FJ2038 | 4 | 27,648 | 516.4444 | 0.10047 | 0.30205 | 8.08° |
| 左肾静脉 LRV / FJ3477 | 7 | 48,384 | 357.2822 | 0.07573 | 0.33732 | 10.89° |
| 右肾静脉 RRV / FJ3577 | 12 | 82,944 | 130.6114 | 0.04868 | 0.51032 | 20.11° |

合计 42,100 个点、214,272 个四面体、416,352 个内部共享面、18,432 个壁面三角形与 5,952 个端面三角形。右肾动脉有较小的内二面角。分层数只在本题的有限集合中选择，不能将此处的 Q 或内二面角作为流体求解器的通用合格门槛。

1. [生成算法](../../../../research/renal_lumen/volume.py)在每个截面内从质心到外圈设 K 层。第 k 层半径为沿对应射线的 k/K，点数取 96 k/K 的最近整数，半整数向上。按边的角向参数中点相对次序连接相邻圈。固定环向边和外向辐条的方向，每个三棱柱剖分为三个四面体。绕回首点时也遵循这一方向。没有根据行列式事后翻转单元掩盖倒置。
2. 对 K 从 1 到 16 逐个比较。令 V 为正体积，l 为六条棱长，**Q = 12 (3V)^(2/3) / Σl²**。正四面体 Q 等于 1。以最小 Q 最大为准，并列时取较少的层数。64 次构造均为正体积。入选网格的总体积相对代理表面有向体积的差小于 9×10⁻¹⁶。
3. 逐边界节点和有向三元组核对原壁，逐端口核对边缘点序、法向、质心和面积。内部每个面有且仅有两个反向相邻单元，每个外面只有一个体单元。检查连通性、欧拉数与单元局部对顶点。用 VTK 9.5.2 [提取外表面](https://vtk.org/doc/nightly/html/classvtkDataSetSurfaceFilter.html)，再检查全部 24,384 对应关系。第二个程序从文件独立回读，按互逆单元号检查共享面的三个顶点。
4. 用三个常向量和九个仿射场检查有向面积闭合与散度定理。每个单元各面的面积向量与面心位置的外积求和，除以单元体积应为单位矩阵。单元分量最大绝对差 9.64×10⁻¹⁴ 以内。额外使用所有外表面复验，最大差 4.45×10⁻¹⁵ 以内。仿射场是制造测试，不表示实际体内速度。

### 保留两种角度定义

初次把 Q 与 VTK 的 MeanRatio 直接相减，在左肾动脉发现约 0.1474 的最大差。检查 [VTK 9.5.2 的四节点公式](https://github.com/Kitware/VTK/blob/v9.5.2/ThirdParty/verdict/vtkverdict/V_TetMetric.cpp#L1554-L1584)后，按 Q 的 3/2 次幂对照。四段逐单元最大绝对差小于 10⁻¹⁵。逐单元体积与 VTK 的最大相对差小于 1.78×10⁻¹⁵。

VTK 的 [MinAngle 计算](https://github.com/Kitware/VTK/blob/v9.5.2/ThirdParty/verdict/vtkverdict/V_TetMetric.cpp#L515-L557)使用特定顶点顺序的面法向。按其约定另算，最大差小于 1.51×10⁻¹³ 度。用统一外法向计算实际**内二面角**，再以棱的正交平面内两条投影射线的夹角复核，每个单元的六个角逐项核对，最大差小于 1.30×10⁻¹³ 度。

这两个最小角指标在 65,422 个单元上的差异大于 10⁻⁸ 度，单元最大差约 74.60 度。每段全局最小值恰好相近，单凭全局最小值会漏掉这个差异。表和离线页使用内二面角。原始定义和转换都保存在程序及 [VTK 对照记录](volumes.json)中。

## 端面换网格时什么会丢失

每个端面的[二维 Poisson 模板](../PROFILES.md)有 98,304 个三角形，速度为分片线性。目标端面保持同一边缘多边形，内部三角剖分已改变。法向速度单位 mm/s，乘面积后除以 1,000 得 mL/s。壁面标量置零。只给边界面写入积分通量，不给体内节点赋予速度或压力。

- [第一条路线](../../../../research/renal_lumen/trace_transfer.py)投到正交平面坐标，按包围盒筛候选。逐半平面裁剪时一同插值法向速度，沿相交多边形的三角扇逐片积分。没有事后按总量归一化。校验每个源面和目标面的面积覆盖，最大相对差分别小于 2.28×10⁻¹² 和 2.71×10⁻¹³。
- [第二条路线](../../../../research/renal_lumen/trace_audit.py)读取落盘的 8 个网格文件。去掉法向绝对分量最大的坐标，按投影面积比例还原，对每片目标面直接扫描源面包围盒。枚举内部顶点与两两边交点，环向排序后用面积质心处的仿射函数值积分。两条算法共享输入和端面定义，分别实现积分。这是整合方复算，不具备第三方独立性。
- 1 mL/s 输入下，5,952 个目标面的两条路线最大逐面差为 9.99×10⁻¹⁶ mL/s 以内。报告数字限于此次双精度输入和阈值，不是数学误差上界。回读第一条路线的外向通量，重放两工况、两侧各 240 步。四个刚性短段的最大进出残差 2.31×10⁻¹⁴ mL/s。动脉流出加静脉流入再减去原模型储量变化率，最大绝对差 5.61×10⁻¹³ mL/s。
- 对照法直接把源三角形全部通量交给包含其质心的目标面。重边时取较小的目标序号。对照法总量也守恒。对同向流量，逐面差的绝对值之和除以两倍总量绝对值，表示要使两种分配一致至少需要改分到其他面上的比例。其数值依赖两套网格、对照方法和剖面，不能解释为生理误差、狭窄或真实流速变化。

| 试样 | 每个端面目标三角形 | 入口重新分配比例 | 出口重新分配比例 |
|---|---:|---:|---:|
| LRA | 768 | 1.2942% | 1.3008% |
| RRA | 384 | 0.6568% | 0.6219% |
| LRV | 672 | 3.5807% | 3.4701% |
| RRV | 1,152 | 6.1157% | 5.9808% |

![左肾动脉入口与合成阻力扰动下的端面通量](wave.png)

**故障注入发现的漏洞**　单位方形沿两条不同对角线各分成两片。把一个目标三角形重复一次，并漏掉另一个，均匀速度下的逐源面积、总流量与每个目标面积仍可能吻合。旧检查曾错误放行。现先检查反向半边、连通性、顶点扇、圆盘拓扑与单一简单边缘。重复面与五角星绕两圈的反例均被拒绝。[测试](../../../../tests/test_volume.py)还覆盖正四面体、翻转、缺面、相邻表故障、斜投影、错配通量、线性场和随机扇区。修复后从原包重建，8 个 VTK 文件和 volumes.json 相较前两次均逐字节一致。

## 如何复算

使用 Windows、Python 3.12.14、NumPy 2.3.5、SciPy 1.16.3、VTK 9.5.2，环境锁与准备步骤见[端面研究](../PORTS.md)。将已核验的同批次 [Surfaces](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Surfaces.zip) 和 [Profiles](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Profiles.zip) 放在同一目录。脚本先对照主仓库的 [Git 回执](../release.json)，只读取清单内文件。每次用新输出路径。页面构建不需要服务端。浏览器验证使用 Node.js 24.24.0、Playwright 1.63.0 与 Chromium 159.0.8154.113，NODE_PATH、HH_CHROMIUM 见[端面复核页](../REVIEW.md)。

~~~powershell
$inputs='build/port-download'
$env:PYTHONPATH=(Resolve-Path build/ports-wheels).Path
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
$env:VTK_SMP_MAX_THREADS='1'
python tools/volume_study.py --assets $inputs --out build/solid
python tools/audit_volume.py --assets $inputs --meshes build/solid/meshes --out build/cross-check
python tools/pack_volume_page.py --build build/solid --out build/mesh-page
node tools/check-mesh-page.cjs build/mesh-page build/ui-check
python -m unittest discover -s tests -v
~~~

audit_volume 和 pack_volume_page 要求与本批次 Git 清单的字节哈希匹配。跨版本有浮点或压缩差异时用已发布网格复验，并独立报告新构建差异。不要修改受信清单来通过检查。本机两次构建页面与 CSV 均逐字节一致。浏览器对两张 SVG 交替派发 5,952 次面选择事件，16 次指针点选，核对 8 × 2 × 240 个波形读数。检查了 320 至 1440 px 的 16 种桌面模拟宽度，未测移动设备实机。测试进程不发外部请求。

[VTK XML 格式](https://docs.vtk.org/en/latest/vtk_file_formats/vtkxml_file_format.html)下的 ID 以单段文件为作用域。若用其他软件合并网格或重新编号，应先保存对应表。此次没有验证特定流体求解器的网格质量、三维动量守恒、边界条件、影像或独立解剖标注。

BodyParts3D, © The Database Center for Life Science licensed under [CC Attribution 4.0 International](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html)。变更包括人工截取、缩放、重采样、四面体剖分、局部标注、数值积分与可视化。
