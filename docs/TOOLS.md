# HealthHub 工具路线图

选择顺序取决于问题。先用同一个可复算的双肾例子测出瓶颈，再添软件。下面是候选工具与阅读入口，不代表已安装、已集成、能够互相直接连接或都可免费商用。不同领域的工具各自管理环境，保留版本、许可、转换器和使用证据。

## 第一阶段　立即使用

| 工作 | 首选工具 | 用到什么程度 |
|---|---|---|
| 代码与任务 | Codex、Claude Code、[Git](https://git-scm.com/)、[GitHub CLI](https://cli.github.com/) | Codex 在本地，Claude Code 仅在 Anthropic 托管云端。通过 GitHub 分支、报告和同版本发布资产交接。 |
| 基础运行 | [Python 3.11+](https://www.python.org/downloads/)、venv、unittest、csv、zipfile、hashlib | 当前模拟与数据处理只用标准库。PowerShell 仅用于调度。 |
| 图谱 | [BodyParts3D](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html)、FMA | 下载第 8 项 IS-A 包和三张元数据表。记录元素级来源与多对多别名。 |
| 建模 | [Blender 5.3](https://docs.blender.org/manual/en/latest/advanced/command_line/)、bpy、mathutils、Workbench | 批处理与 .blend 回读；Eevee 用于预览，Cycles 用于少量出版质量静帧。 |
| 本地查看 | Chrome 或 Edge、WebGL、浏览器开发者工具 | 先试 web/ 的稳态页，再用动态 CSV 校对时间轴。 |
| 交换 | Wavefront OBJ、[glTF 2.0 / GLB](https://www.khronos.org/gltf/)、JSON、CSV | 原始结构保留 OBJ，.blend 为编辑件，GLB 用于分发，数值单独版本化。 |
| 发布 | GitHub Releases、SHA-256、可选 [Git LFS](https://git-lfs.com/) | 代码进 Git，较大的正式交付物分版本发布。LFS 有存储与带宽成本，先核对额度。 |

本阶段不需要单独安装 pip 版 bpy，不向 Blender 内置解释器安装项目依赖，不用 GPU 训练。生产构建前记录 blender --version、可用内存、磁盘、GPU 实际显存与驱动。第一次用低分辨率、Solid 材质和 CPU 后台导入，先双肾再全身。原始网格序列化、复制和树遍历会占用主存，单凭显卡型号无法推断运行时间。

## 第二阶段　几何质量、解剖语义和个人影像

| 要解决的问题 | 建议候选 | 应保留的结果或限制 |
|---|---|---|
| 不同参考人体 | [Human Reference Atlas](https://humanatlas.io/3d-reference-library)、[血管坐标框架](https://humanatlas.io/vccf)、[Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy)、Visible Human | 校对变异、器官位置与性别差异，避免直接拼接不同坐标系。每套源单独管理许可。 |
| 语义与别名 | FMA、UBERON、OBO、[BioPortal](https://bioportal.bioontology.org/)、[ROBOT](https://robot.obolibrary.org/)、RDFLib、OWL、SHACL | 维护版本化概念表。记录一对多、部分重叠和无匹配，明确 IS-A、PART-OF、供血和引流四种关系。 |
| 医学影像读取 | [3D Slicer](https://www.slicer.org/)、DICOM、pydicom、[SimpleITK](https://simpleitk.org/)、NiBabel、dcm2niix、ITK-SNAP | 从公开且可合法处理的影像开始。核对体素间距、方向、序列、左右标识和 LPS/RAS 变换。 |
| 器官分割 | [TotalSegmentator](https://github.com/wasserth/TotalSegmentator)、[MONAI](https://monai.io/)、nnU-Net、MONAI Label、VISTA3D | 先核对目标标签再运行。按任务检查模型权重许可。评价 Dice、表面距离和 HD95，细长血管还应做分支召回和连通性检查。 |
| 血管与中心线 | [SlicerVMTK](https://github.com/vmtk/SlicerExtension-VMTK)、VMTK、[SeqSeg / SlicerSimVascular](https://github.com/SimVascular/SlicerSimVascular)、SlicerHeart | 分辨实体外形和管腔。核对端点、分支方向、半径、截面以及钙化等偏差。某些扩展需要源码构建。 |
| 配准 | ANTs、Elastix、ITK、SimpleITK、SciPy | 保留配准变换、标志点误差、重采样方法与形变雅可比，防止左右反射。 |
| 表面质控 | [VTK](https://vtk.org/)、[PyVista](https://pyvista.org/)、trimesh、Open3D、MeshLab、CGAL | 检查退化面、法向、孔洞、自交、连通分量和三角片质量。开口可能正是入口或出口。 |
| 体网格与修复 | Gmsh、TetGen、Meshio、MMG、SimVascular Mesh Prep、ParaView | 原始面、修复面和用于计算的体网格分开。记录边界 ID、最小角和网格独立性。 |
| 数据试验 | [Vascular Model Repository](https://www.vascularmodel.com/)、[TCIA](https://www.cancerimagingarchive.net/)、KiTS、AMOS、公开医学影像挑战数据 | 逐例判断许可、模态、造影时相与标签是否覆盖目标。能下载不代表可以再次公开。 |

## 第三阶段　可验证的动力学

| 层次 | 工具选择 | 下一项研究问题 |
|---|---|---|
| 独立数值基线 | NumPy、SciPy solve_ivp、SymPy、mpmath、JupyterLab、Matplotlib | 用高精度参考解、单位量纲和收敛性测试区分数值误差与生理假设错误。 |
| 刚性与代数约束 | [SUNDIALS](https://sundials.readthedocs.io/)、[SciML](https://sciml.ai/) / DifferentialEquations.jl、ModelingToolkit、OpenModelica | 何时需要 DAE、自适应步长或隐式耦合？先比较解和守恒再比较速度。 |
| 血流网络 | [svZeroDSolver](https://github.com/SimVascular/svZeroDSolver)、svOneDSolver、[SimVascular](https://simvascular.github.io/) | 对齐单位和出口条件，在同一 RCR 基准上交叉复算。引入 1D 后研究压力波传播与反射。 |
| 3D 流场 | svMultiPhysics、OpenFOAM、FEniCSx、PETSc、ParaView | 从理想直管 Poiseuille 解、Y 形分叉开始。再研究局部速度、压降与壁面切应力，非全身同时三维 CFD。 |
| 远端补全 | [svVascularize](https://simvascular.github.io/svVascularize/) | 生成未解析血管树的多种假设。标注 synthetic，保留随机种子和不确定性，禁止冒充观察值。 |
| 心肾与全身反馈 | [Pulse Physiology Engine](https://pulse.kitware.com/)、Pulse Explorer、BioGears、CircAdapt | 一个边界量只有一个权威来源。先离线交换，再试双向耦合。若替换肾模型，避免并联重复计入原有肾床。 |
| 多物理耦合 | [FMI / FMU](https://fmi-standard.org/)、FMPy、preCICE、OpenCOR、CellML、SBML、BioModels | 记录每次交换的量、单位、方向和仿真时钟。检查步长、代数环、反馈不稳定与回滚。 |
| 组织与肌肉 | [OpenSim](https://opensim.stanford.edu/)、Moco、MuJoCo、FEBio、SOFA、OpenCARP | 分别研究关节与肌腱、软组织和心电机械。匹配肌肉附着点、材料参数与激活信号，外形不能替代力学属性。 |
| 参数反演 | SciPy least_squares、[CasADi](https://web.casadi.org/)、JAX、PyMC、Stan、ArviZ、SALib | 先检验可识别性。仅靠平均压差和平均流量，无法分别辨认两个阻力与顺应性。增加脉动观测再研究参数反演。 |
| 状态同化 | 卡尔曼滤波、集合卡尔曼滤波、粒子滤波、FilterPy、NumPyro | 区分状态、观测、延迟与缺失。保留原始数据、版本、置信区间及校准记录。 |
| 代理模型 | [PyTorch](https://pytorch.org/)、PyTorch Geometric、[PhysicsNeMo](https://docs.nvidia.com/physicsnemo/)、DeepXDE、ONNX Runtime | 先有可信求解器及基准。按人体和几何划分数据，测试分布外误差、守恒、延迟和回退机制。 |

## 第四阶段　工程化与多人协作

| 模块 | 工具候选 | 采用时机 |
|---|---|---|
| Web 3D | Three.js、React Three Fiber、Babylon.js、VTK.js、WebGPU、TypeScript、Vite | 网页交互优先选一个渲染体系。保留 GLB 节点 ID 与信号连接，提供无 WebGL 的图表降级。 |
| 影像工作站 | OHIF、Cornerstone3D、Orthanc、DICOMweb | 有独立授权和隔离环境后再接入。匿名化含标签、像素烧录信息与可识别几何。 |
| 出版与实时展示 | Blender Geometry Nodes、Eevee、Cycles、Unreal Engine 5、USD、MaterialX、FFmpeg | 先保证控制、数据和可复现性，再做高质量交互与录屏。视频加时间、色标和来源。 |
| 应用接口 | FastAPI、Pydantic、OpenAPI、gRPC、Protobuf、WebSockets、MessagePack | 从本地文件升级到独立求解服务时采用。发送稀疏状态更新，不重复发送全部网格。 |
| 存储与版本 | SQLite、DuckDB、Parquet、HDF5、Zarr、PostgreSQL、TimescaleDB、对象存储、DVC、DataLad | 小规模先 JSON/CSV，跨版本用 manifest、哈希与稳定 ID。观测时间和入库时间分别保存。 |
| 图谱和证据 | NetworkX、Neo4j、RDFLib、W3C PROV、JSON Schema、UCUM、Pint | 明确拓扑、单位、证据出处、模型版本与重复测量。图数据库在关系查询确实复杂后再采用。 |
| 临床交换与授权 | [HL7 FHIR](https://hl7.org/fhir/)、SMART on FHIR、IPS、LOINC、SNOMED CT、OAuth 2.0、OpenID Connect | 做模拟接口时先用合成档案。实际部署需专业隐私、临床和合规评审，单独核查术语许可。 |
| 可重复实验 | uv、conda/micromamba、Docker、WSL2、CMake、Ninja、Conan、vcpkg、GitHub Actions、MLflow | 原生 Windows 先跑 Blender，独立 Linux 环境用于特定求解器。由实际需要决定是否容器化。 |
| 质量与研究审计 | pytest、Hypothesis、Ruff、mypy、Playwright、Gitleaks、pip-audit、Syft、CycloneDX、CITATION.cff、Zenodo | 固定基准、故障注入、软件物料清单、许可审查。CI 禁止接触私人资料。 |
| 性能测量 | cProfile、py-spy、Scalene、Nsight Systems、Nsight Compute、RenderDoc、VTune | 按阶段记录峰值主存、显存、加载时间、求解延迟与帧率。先测再优化，网络和 GPU 不是默认依赖。 |

## 哪些工具先不要装

当第一个问题只涉及两个 RCR 支路时，Blender 和 Python 就够了。下一步优先选 svZeroDSolver 核对数字，再让 3D Slicer / VMTK 检查真实管腔。直到能公开复现边界条件和参数来源，才考虑 3D CFD、GPU 代理训练或病历连接。不要在一个环境里混装 Blender、Slicer 和深度学习库。

## 工具之间交换什么

- 原始层保存不可变输入、许可、哈希和坐标约定。派生层保存修复路线、中心线、映射和几何误差。计算层保存网络、初值、单位、参数与求解器版本。显示层保存网格 ID 与时间信号，不反推医学量。
- 数值接口优先统一到一套内部单位，边界转换有测试。1 mL/s 等于 60 mL/min，1 mmHg 约为 133.322 Pa。不可把任意 OBJ 单位直接送入物理公式。
- 给每个新增工具安排一个对照例、一个失败例和一个替代方案。如果不同工具算出的结果不一致，先比较边界条件、方向、量纲、采样时刻及初始化方式。
