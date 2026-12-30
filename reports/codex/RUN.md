# HealthHub v0.1 · 本机构建与双肾实验

2026-12-30，生产批次 release-03，构建方 Codex。源文件来自主仓库 codex/healthhub-v01。完整候选提交和标签随 build.json、docs/STATUS.md 交接。云端独立审查待完成。

本次用官方参考表面检查几何，用人工指定的阻力、顺应性与压差检查数学实现。两者仅在显示时以侧别和 ID 连接。未使用个人影像、诊疗数据或由图谱推算的血流参数。不得用于诊断、治疗或药物预测。

## 复现环境与命令

Windows，AMD Ryzen 9 8945HX，32 个逻辑处理器。实测可见内存约 31.8 GiB，启动时空闲约 18.7 GiB，工作盘可用约 174 GiB。RTX 5060 Laptop 报告总显存 8,151 MiB，探测时约 5,844 MiB 空闲，驱动 621.40。Blender 5.3.1，构建 6dba84d904e6，内置 Python 3.13.13 与 NumPy 2.3.4。外部 CPython 3.12.14，Pillow 13.0.0，Git 2.54.0.windows.1，GitHub CLI 2.108.0。几何和求解在 CPU 完成。投影使用后台 Workbench，未开展 CUDA 训练或三维 CFD。单独打开 Blender 批处理进程，出厂设置、关闭脚本自动执行、脚本异常返回非零。

以下 python 表示本项目外部解释器。自定义 Blender 安装位置通过当前进程的 BLENDER_EXE 指定。核心测试、索引与求解只需标准库。图版排版另用 Pillow 与系统微软雅黑，也可通过 HH_FONT 和 HH_FONT_BOLD 指定中文字体。隐私扫描使用本机 Git for Windows 的 libzstd.dll 或通过 --zstd 指定本机可信库。

~~~powershell
python -m unittest discover -s tests -v
python healthhub.py demo --out build/baseline-01
python healthhub.py probe
python tools/smoke.py --out build/smoke-04
python healthhub.py fetch
python healthhub.py index --offline --out build/index-01
python healthhub.py run --offline --scope all --out build/release-03
python healthhub.py verify --out build/release-03
python tools/deliver.py --build build/release-03 --scope renal --phase glb
python tools/deliver.py --build build/release-03 --scope body --phase glb
python tools/deliver.py --build build/release-03 --phase render
python tools/plates.py --build build/release-03
python tools/privacy.py --build build/release-03
~~~

这是重建顺序。已运行过的目录须换名。实测首次 fetch 保留了完整但未被旧 ID 解析器接受的压缩包。经全包 CRC 和跨表差异核查后，复用已下载的官方三张表，以 fetch --archive 导入相同字节，随后离线运行。也可把发行包 BodyParts3D-IS-A-inputs.zip 中四个输入和 sources.lock.json 放在 data/raw 下，保留内部 OBJ 压缩包原状，执行 fetch --offline。来源逐项日期、大小、SHA-256 见 sources.lock.json。首次摘要由本项目计算。重新保存 .blend、系统字体排版和 ZIP 时间信息可导致不同字节，重建时另核对几何签名、坐标、波形和测试，发行文件则严格逐字节比较。

## 参考解剖与图谱审计

[LSDB 下载目录](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html)第 8 项 IS-A 4.0 及第 2、5、6 项表格。未混用 PART-OF。ZIP 共 2,235 项，其中 1 个目录、2,234 个 OBJ、2,234 个唯一 FJ。FMA 概念 2,905 个、IS-A 边 2,904 条、元素映射 29,549 条。文件和映射两侧均无遗漏、重复 ID 或重复关联。模型保留所有 FMA 别名，肾区 8 个概念和 11 个 FJ 均与三表和文件头相符。

- 241 个 ID 以 M 结尾，其中 237 个存在同数字的无后缀对象。首轮原解析规则在 FJ1383M 停止。对照元素表后保留每个完整 ID，拒绝未知后缀和重复网格。见 archive-diff.json。
- 17 个 OBJ 未填写版本和概念等字段，另有 11 个 OBJ 的 BP 表示编号与名称表不同。详见 source_audit.json 的 empty_headers 和 bp_header_vs_table。后者顺序为文件头、名称表。这些差异均在肾区之外，不把 BP 作为几何主键。归类依据见 organs.csv。
- 骨骼与软骨 285、肌肉与肌腱 437、动脉 639、静脉 395、神经 145、内脏 250、表层 4、其他 79。201 项采用名称辅助，仍需专业复核。初稿的静脉图错误纳入 9 个肝段，按 FMA15737 修正并重新构建。583 个网格有中文器官检索词，全部网格有中英文系统索引或对应英文名。神经层只覆盖本批次可用区域，主要在头部。
- 全身 4,209,773 顶点、6,681,030 面。肾区 13,965 顶点、21,062 面。两份 .blend 重新打开后逐对象复算几何签名与别名，局部 11 项与全身逐项一致。Blender 网格校验未改写任何对象。
- 以一条边相邻面数不等于 2 为统计口径，全身 2,081 个网格含边界，共 1,562,184 条边界边。肾区 11 个网格合计 6,656 条边界边和 316 个顶点连通分量。FJ3478 与 FJ3578 各有 139 个分量。开口可能来自原图谱表达、切口或分段，不能直接判定为解剖缺陷。未作焊接、封口、体网格化、自交检查或流体边界识别。

按[坐标说明](https://dbarchive.biosciencedbc.jp/data/bodyparts3d/LATEST/coordinate_system.png)和网格头毫米单位，正面看向 +Y，左肾与右肾包围盒中心 X 为 +61.611 和 −59.002 mm。以肱骨、股骨、肾动脉左右对和胸骨柄、腰椎等地标交叉核对。实测 Z 范围 −78.1112 至 1,651.63 mm，与图示全正 Z 的描述有差异。未人为平移。GLB 按 (x,z,−y)/1000 转为米。两份 GLB 另起 Blender 进程重新导入，逐项核对 ID、面数、包围盒、手性与静态材质。最大包围盒分量偏差全身 0.00013638 mm，局部 0.00009918 mm，反映浮点转换误差。没有验证人体测量精度。

## 双肾合成实验

模型与量纲见 docs/MODEL.md。周期 1 s，静脉压 5 mmHg，给定动静脉压差为 90 + 15 sin(2πt) mmHg。Rp、Rd 分别为 2 与 8 mmHg·s/mL，顺应性 0.12 mL/mmHg。扰动只把左侧 Rp 改为 4。后向欧拉用离散周期映射求初值。默认 240 步、两侧、两个工况，CSV 共 960 行，和仓库原样例逐字节相同。

| 240 步工况 | 平均入口 L / R (mL/s) | 平均出口 L / R (mL/s) | 最大单步残差 (mL/s) |
|---|---|---|---|
| 对称 | 9 / 9 | 9 / 9 | 4.2100 × 10⁻¹³ |
| 左 Rp 加倍 | 7.5 / 9 | 7.5 / 9 | 5.6799 × 10⁻¹³ |
| 交换左右 | 9 / 7.5 | 9 / 7.5 | 5.6799 × 10⁻¹³ |
| 扰动床、恒定压差 90 | 7.5 / 9 | 7.5 / 9 | 1.6521 × 10⁻¹³ |
| 扰动床、两端同升 11 mmHg | 7.5 / 9 | 7.5 / 9 | 5.6799 × 10⁻¹³ |

扰动左侧入口变化 −16.67%，右侧不变由规定驱动决定。入口瞬时范围左 4.1071–10.8929、右 3.1721–14.8279 mL/s。出口范围左 6.9462–8.0538、右 8.0488–9.9512 mL/s。入口减回流进入暂存项。默认两例周期闭合偏差至多 1.42 × 10⁻¹⁴ mmHg，净暂存绝对值至多 1.67 × 10⁻¹³ mL。若另解稳态固定双肾总流量 18 mL/s，原对称 9 / 9，扰动后为 8.1818 / 9.8182。这个约束没有与动态压差同时施加。

| 每周期步数 | 左侧最大压力误差 (mmHg) | 阶 | 右侧最大压力误差 (mmHg) | 阶 |
|---|---:|---:|---:|---:|
| 60 | 0.204544 | — | 0.300999 | — |
| 120 | 0.103302 | 0.9855 | 0.152372 | 0.9822 |
| 240 | 0.051921 | 0.9925 | 0.076685 | 0.9906 |
| 480 | 0.026028 | 0.9962 | 0.038465 | 0.9954 |

误差对照连续正弦稳周期解。最细步长下的最大单步守恒残差约 1.05 × 10⁻¹² mL/s。时间步减半观察到约一阶收敛。守恒和收敛只验证本模型的离散实现。

## 渲染与验收

| 帧 | 步 | 左入口 / 出口 (mL/s) | 右入口 / 出口 (mL/s) |
|---|---:|---|---|
| 1 | 240 | 8.48645 / 7.00677 | 11.91029 / 8.27243 |
| 8 | 56 | 10.83174 / 7.69886 | 14.32574 / 9.53329 |
| 16 | 120 | 6.51355 / 7.99323 | 6.08971 / 9.72757 |
| 23 | 176 | 4.16826 / 7.30114 | 3.67426 / 8.46671 |

6 个角色、8 个着色网格 × 30 播放帧及 1 个闭环键，248 次属性与颜色核对，最大流量偏差 4.493 × 10⁻⁷ mL/s 以内，截断次数 0。两段肾静脉同用一条出口信号，不能相加。主干保持结构色。另比对 240 个实际渲染帧上的网格信号。首帧渲染属性和动画读回的数值精度略有不同，最大差约 3.67 × 10⁻⁷ mL/s，低于既有 10⁻⁵ 门槛。41 个原始投影、11 张带中文说明的 PNG 和 30 帧共 1,000 ms 的 WebP 已检查。信号为整支 0D 流量，无个人生理含义，未计算滤过率、三维速度或壁面切应力。

初始 14 项测试通过。新增测试曾错误定位 SVG 层级并选用不存在的浮点文本进行故障注入，已修正测试。场景开发中按 5.3.1 枚举改用 SCREEN，GLB 材质改写 Principled 节点，避免导出全灰。清除了出厂界面文件选择器保存的本机路径。发布批次解压复扫两个 .blend、扫描两个 GLB，检查唯一 READ_ME 文本、外部依赖和材质绑定。早期试件均未列入发行清单。最终 28 项本地单元测试通过，详见 tests.txt。另行运行的 Blender smoke 是 11 个目标与 1 个对照四面体，只检验流程。上述全部是构建方证据，不代签云端独立验证。

## 下一项可验证研究

优先审计两侧肾静脉的开放边界。以 FJ3477、FJ3478、FJ3577、FJ3578 为基准，在独立副本中区分几何接缝、真实开口和未解析段。逐步报告连通分量、边界环、坐标偏差和保留的入口出口 ID。未经解剖核对不闭合开口，不由相邻位置建立血流连接。

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

[来源许可](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。新增分层、中英文检索、色彩、合成波形、投影和单位转换。
