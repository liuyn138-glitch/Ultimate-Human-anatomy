# 公开血管模型的开口与端面复核

本研究分支从 HealthHub v0.1.0 的 aca5ab7 开始。模型、数据清单和检验与 v1 的 RCR 解耦。只验证数字几何和标注接口。无患者输入，无临床用途。

## 参照与许可

[SimVascular Vascular Model Repository](https://www.vascularmodel.com/) 提供研究模型。[模型制作说明](https://simvascular.github.io/documentation/modeling.html)区分壁面和封口。使用公开目录的三个项目 [0028](https://doi.org/10.25740/yf229sh3846)、[0029](https://doi.org/10.25740/ff136vw5791)、[0030](https://doi.org/10.25740/ph191xd6718) 作为血管表面和边界标签的外部参照。引用 Wilson、Ortiz 与 Johnson，[The Vascular Model Repository](https://doi.org/10.1115/1.4025983)，2013。原始项目许可随每个本地目录保存，亦见 [LICENSE.vmr](../../../research/renal_lumen/LICENSE.vmr)。

只把许可、筛选规则、公开路径与字节锁、算法和汇总误差放入 Git。研究用的原始端面、路径、轮廓、坐标、个体模型均保留在被忽略的本地 build 目录。没有获取或处理医学影像体数据或人口学表格。ZIP 只按目录与明确的成员范围读取。每轮先校验许可，核验 ZIP 大小、成员路径、解压界限、CRC 与 SHA-256。[字节锁](../../../research/renal_lumen/vmr.lock.json)是本项目首次采集后独立重取的基线，上游未提供签名。取数程序没有执行归档脚本。

## 从开放壁面独立找出边界

按 [VTK XML 格式](https://docs.vtk.org/en/v9.7.1/vtk_file_formats/vtkxml_file_format.html)读取指定三角面片。先仅使用 wall 文件，按点索引构建有向半边，取只出现一次的边。每个边界点的入度和出度都必须为 1，逐条遍历出环。对内部边方向、点邻接扇区、面连通分量单独检查。再读外表面及 .mdl 中的 face、id、type 和名称，确认带盖的表面为单一闭合定向结构且有符号体积为正。

用 GlobalNodeID 严格匹配端面边界与墙面边界，要求整个环方向相反。再将八个单独导出的肾动脉端面逐一对照带盖表面。要求每个节点的三维坐标都相等，三顶点循环置换可等价，翻转顺序不等价。检查单个端面只有一个环，欧拉示性数 1，每个三角形的方向与合面积向量点积为正。第三个项目的 GlobalElementID 多出 427 次重复记录，未将体单元编号误作唯一面键。

| 项目 | 壁面三角形 | 外表面三角形 | 独立提取环 / 官方端面 | 明确标名入口 | 肾动脉端面 | 肾端面三角形 |
|---|---:|---:|---:|---:|---:|---:|
| 0028 | 116,998 | 121,070 | 18 / 18 | 1 | 2 | 471 |
| 0029 | 221,081 | 233,492 | 10 / 10 | 1 | 2 | 4,656 |
| 0030 | 51,301 | 60,708 | 20 / 20 | 1 | 4 | 2,394 |

共 48 个环一一匹配，含三个模型的总入口和八个肾动脉端面。第三个模型左右分别有两个肾动脉端面。方向按闭合域的外法向定义。总入口在流入时通量取负，动脉树通向肾区的截断端在流出时取正。如果另建仅含肾区的域，接口法向和通量符号都要重新定义。以上角色由原始名称与模型域给出。没有从几何判断侧别或流向，也没有把这些编号移植到 BodyParts3D。

[汇总输出](vmr-ports.json)中，三角形面积之和为 A，等效半径仅作无量纲归一化，取 √(A/π)。八处肾端面相对面积加权平面的最大距离与该半径之比不超过 2.60×10⁻⁴。将合面积向量模与 A 相比，最大相对差 8.39×10⁻⁷。合面积向量与边界向量面积的最大相对残差 6.04×10⁻¹⁶。未用此量纲去推断真实管径。以上是既有数字标注的一致性检查。尚未验证侧别自动识别、静脉真实管腔、临床边界或真实灌流。

## 复现

Python 3.12.14、NumPy 2.3.5。首次从官方目录读取允许的 36 个成员，约 30.4 MB。后续只做离线检查。实测两个独立目录的汇总文件 SHA-256 均为 b2f856a6a0b92c4d662d287f154a97e2c92bb542b0d28052879b28d68aa0e7f2。拒绝已有输出和未登记的变化。

~~~powershell
python tools/vmr_geometry.py --out build/vmr
python tools/vmr_geometry.py --offline --out build/vmr
python tools/vmr_ports.py --input build/vmr --out build/vmr-ports.json
python -m unittest discover -s tests -p test_vmr.py -v
~~~
