# 端面研究场景

[八个端面的原始边证据与局限](PORTS.md) · [二维通量试验](PROFILES.md) · [发布批次场景回读](scene-check.json) · [CPU 与 OptiX 比较](render-comparison.json)

![双肾血管试样及八个有向端面](renal-ports.png)

## 打开模型

**renal-ports.blend** 在 Blender 5.3.1 中制作。打开时只展示四个候选壁面、八个封口、八支外法向箭头。橙为入口，青绿为出口。箭头均指向域外，入口箭头与约定流向相反。它们只是标记，不参与三角形计算。未添加血流动画或脚本。四段为线性缩放试样。不能从它们推断真实管腔、静脉汇合、滤过、壁剪切或支路连通。

| 集合 | 内容 | 初始状态 |
|---|---|---|
| 01 Trial walls | 四段候选壁面 | 显示 |
| 02 IN and OUT | 八个端面，可按端口名选取 | 显示 |
| 03 Outward normals | 外法向箭头 | 显示 |
| 04 Native atlas | 11 件原始肾区网格，保留原顶点和面顺序 | 暂藏 |
| 05 Clipped references | 原面裁剪及人工封口的四段线框 | 暂藏 |
| 06 Studio | 正交相机和三盏面灯 | 启用 |

通过大纲视图的筛选菜单显示「在视图中禁用」和「在渲染中禁用」两列。按需切换显示器和相机图标，查看 04 或 05 时可隐藏 01 至 03。原生坐标中 1 单位为 1 mm。+X 向解剖左，+Y 向后，+Z 向上。选择对象查看自定义属性。hh_source_fj 引用来源，hh_port 引用端面，hh_flux_sign 为名义外向通量符号。箭头的 hh_zone 为 −1。所有数值分析使用有区标记的原精度 VTP。

**renal-ports.glb** 为便于交换，只写入前三个集合的 20 个网格，20,736 个三角形。源坐标 (x,y,z) 转为 0.001(x,z,−y) 米。hh_outward_bp3d 属性仍指图谱坐标系方向。两种读取方式分别核验二进制数据和导回 Blender 的对象。允许拆分法线导致的重顶点和保向循环置换，逐面核验连接与绕序。外法向和面积另算。最大坐标绝对差 0.000167 mm 以内，端面面积最大相对差 2.79×10⁻⁶ 以内。按储存精度重新装配后，自交、四段对 11 件原结构的 44 项检查、六项两两分离检查通过。

## 复现

先按 [PORTS](PORTS.md) 恢复 data/raw 与 build/ports。指定本机真实 Blender 5.3.x 的 BLENDER_EXE，使用独立新目录。脚本从空场景开始，后台禁用自动执行，Python 异常均返回失败。图版依赖 Pillow、微软雅黑和 Segoe UI，字体不随包分发。可用 --fonts 指定现有字体目录。压缩场景的检查默认使用 Git for Windows 里的 libzstd.dll，其他安装可用 --zstd 指向受信任的本地库。--render off 可只建模和复核。

~~~powershell
python tools/smoke.py
python tools/build_port_scene.py --input build/ports --out build/studio-gpu --render optix
python tools/build_port_scene.py --input build/ports --out build/studio-cpu --render cpu
python tools/compare_port_renders.py build/studio-gpu build/studio-cpu --out build/render-check.json
python -m unittest tests.test_port_views -v
~~~

## 批次记录

- 本机 Blender 5.3.1，NumPy 2.3.4 内置，外部 Python 3.12.14，NumPy 2.3.5。场景打开时比对所有 35 个网格、42,364 个三角形。坐标逐项匹配输入的 float32 转换，最大差 0.0000611 mm 以内。没有外部引用或自动执行模块。另用 12 个合成四面体测试 v0.1 构建通道，夹具不作为本研究的解剖证据。
- Cycles 32 采样上限，RTX 5060 Laptop 使用独立后台进程的 OptiX 设置。另以 6 线程 CPU 复建、重开和渲染。两次 GLB 摘要一致。Blender 序列化文件的字节会变化。两个设备上的原始渲染也存在微小差异。按 8 位通道在白色上合成后比较，不额外取整。9,436,800 个像素中 258 个像素的最大通道差超过 1，峰值为 8.502 以内。
- 首轮原始 PNG 带有本机文件名等渲染元数据，全部留在本地。公开文件只保留 PNG 结构、像素数据和必要色彩块，验证 CRC 与解码后像素相等，并检查私人标记。10 张清理后的图另存 public-views，离线应用和发行流程拒绝读取带额外字段的图片。最终图版由相同几何数据与渲染合成，没有修改原网格。
- BodyParts3D, © The Database Center for Life Science licensed under [CC Attribution 4.0 International](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html)。本研究添加截取、标注、缩放、着色与法向。
