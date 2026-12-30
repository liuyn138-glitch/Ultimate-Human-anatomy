# 解剖资产独立核验

**结论：未完成（有前置条件缺失）**　BLOCKED_ASSET 20，BLOCKED_TOOL 0，FAIL 0，NOT_APPLICABLE 1，NOT_RUN 0，PASS 40，WARN 2。

| 检查 | 内容（未通过时的含义） | 状态 | 范围 | 证据 | 说明 |
|---|---|---|---|---|---|
| A_CONTRACT | 合同自身不是 8 结构 / 11 部件 | PASS | docs/MODEL.md | 独立 |  |
| A_UBERON | 合同中的 FMA 编号、名称、侧别与 UBERON 不符 | PASS | UBERON edc9de0759 | 独立 |  |
| C_CONNECTIVITY | 血流连接关系 | NOT_APPLICABLE | geometry | 独立 | 血流连接只引用本体中的陈述，不由网格距离推断；BodyParts3D 网格不含拓扑；left renal artery vessel_supplies_blood_to left kidney；right renal artery vessel_supplies_blood_to right kidney；left renal vein vessel_drains_blood_from left kidney |
| A_SCHEMA | atlas.json 结构不符 | PASS | atlas.json | 独立 |  |
| A_FIXTURE | 资产是合成夹具，不是参考解剖 | PASS | atlas.json | 独立 |  |
| A_COUNT | 网格数量不符 | PASS | atlas.json | 独立 |  |
| A_DUPLICATE_ID | FJ 编号或成员路径重复 | PASS | atlas.json | 独立 |  |
| A_MISSING_PART | 缺少肾区部件 | PASS | renal | 独立 |  |
| A_UNEXPECTED_PART | 合同外的部件带有肾区角色 | PASS | renal | 独立 |  |
| A_MAPPING | FJ、FMA、角色对应关系不符 | PASS | renal | 独立 |  |
| A_LATERALITY_NAME | 名称中的侧别与角色不符 | PASS | renal | 独立 |  |
| A_AMBIGUOUS | 同一部件映射到多个目标概念 | PASS | renal | 独立 |  |
| A_COMPOSITE | 上级概念被当作额外几何 | PASS | renal | 独立 |  |
| A_UNMAPPED | 存在未映射的几何 | PASS | atlas.json | 独立 |  |
| A_ISA_GRAPH | IS-A 关系有环或悬空 | PASS | atlas.json | 独立 |  |
| T_MAPPING | 官方表中的 FMA→FJ 与合同不符 | PASS | isa_element_parts.txt | 独立 |  |
| T_ATLAS | atlas.json 的别名与官方表不符 | PASS | atlas.json | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_element_parts.txt | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_parts_list_e.txt | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_inclusion_relation_list.txt | 独立 |  |
| R_CHECKSUM | SHA256SUMS 不符 | PASS | available files | 独立 |  |
| R_CHECKSUM | SHA256SUMS 不符 | BLOCKED_ASSET | missing files | 独立 | body.blend is listed but not available；body.glb is listed but not available；BodyParts3D-IS-A-inputs.zip is listed but not available；HealthHub-atlas.zip is listed but not available |
| G_COVERAGE | 压缩包缺少目标网格 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_PARSE | 网格无法解析 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_HEADER | OBJ 头中的编号与合同不符 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_QUALITY | 退化面、重复面、零面积或孤立顶点 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_NONMANIFOLD | 非流形边 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_ORIENTATION | 面朝向不一致或整体朝内 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_CLOSED | 表面不封闭 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_DUPLICATE | 两个部件几何完全相同 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_SIDE | 左右部件的几何位置与标签矛盾 | BLOCKED_ASSET | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| L_PARSE | GLB 无法解析 | PASS | renal.glb | 独立 |  |
| L_COVERAGE | GLB 部件集合不符 | PASS | renal.glb | 独立 |  |
| L_IDENTITY | 节点名、FJ、FMA、角色不一致 | PASS | renal.glb | 独立 |  |
| L_TRANSFORM | 节点变换含镜像或退化 | PASS | renal.glb | 独立 |  |
| L_BOUNDS | GLB 坐标与源网格不符 | BLOCKED_ASSET | renal.glb | 独立 | needs isa_BP3D_4.0_obj_99.zip |
| L_SIDE | GLB 中左右位置与标签矛盾 | PASS | renal.glb | 独立 |  |
| L_SURFACE | GLB 表面的开口、连通块与非流形边 | PASS | renal.glb | 独立 | FJ3659 inferior_vena_cava: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented；FJ3578 renal_vein_R: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented；FJ3577 renal_vein_R: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented；FJ3478 renal_vein_L: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented |
| L_INVENTORY | GLB 的面数或包围盒与生产方几何清单不符 | PASS | renal.glb | 独立 |  |
| G_LUMEN | 外表面不能作为血管管腔 | WARN | vessels in renal.glb | 独立 | FJ1932: closed outer surface, no inlet or outlet, 1 component(s)；FJ3441: closed outer surface, no inlet or outlet, 1 component(s)；FJ3659: closed outer surface, no inlet or outlet, 1 component(s)；FJ2046: closed outer surface, no inlet or outlet, 1 component(s) |
| L_PARSE | GLB 无法解析 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_COVERAGE | GLB 部件集合不符 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_IDENTITY | 节点名、FJ、FMA、角色不一致 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_TRANSFORM | 节点变换含镜像或退化 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_BOUNDS | GLB 坐标与源网格不符 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_SIDE | GLB 中左右位置与标签矛盾 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_INVENTORY | GLB 的面数或包围盒与生产方几何清单不符 | BLOCKED_ASSET | body.glb | 独立 |  |
| L_SURFACE | GLB 表面的开口、连通块与非流形边 | BLOCKED_ASSET | body.glb | 独立 |  |
| B_MAPPING | 信号绑定的部件或概念不符 | PASS | bindings.json | 独立 |  |
| B_FIELD | 流入 / 流出字段或侧别绑定错误 | PASS | bindings.json | 独立 |  |
| B_CONTEXT | 腹主动脉或下腔静脉被赋予流量 | PASS | bindings.json | 独立 |  |
| B_FRAMES | 30 帧与采样步的映射错误 | PASS | bindings.json | 独立 |  |
| F_FRAMES | 导出的逐帧数值与 CSV 不符 | PASS | frames.json | 独立 |  |
| F_COLOR | 逐帧颜色不等于规定色标 | PASS | frames.json | 独立 |  |
| P_BOUNDS | 生产方几何清单中的左右位置与标签矛盾 | PASS | renal_geometry.json | 生产方 |  |
| P_GEOMETRY | 生产方几何清单的开口与连通性统计 | WARN | renal_geometry.json | 生产方 | FJ1932 abdominal_aorta: 186 boundary edges, 4 vertex components；FJ2038 renal_artery_R: 54 boundary edges, 1 vertex components；FJ2046 renal_artery_L: 36 boundary edges, 5 vertex components；FJ3145 kidney_L: 10 boundary edges, 1 vertex components |
| P_INDEX | 全身检索表的编号、侧别或肾区映射不符 | PASS | organs.csv | 生产方 |  |
| R_RECORD | 构建或回读记录不合要求 | PASS | renal_build.json | 生产方 |  |
| R_RECORD | 构建或回读记录不合要求 | PASS | renal_verified.json | 生产方 |  |
| R_RECORD | 构建或回读记录不合要求 | PASS | body_build.json | 生产方 |  |
| R_RECORD | 构建或回读记录不合要求 | PASS | body_verified.json | 生产方 |  |
| S_BLEND | 独立检查 .blend 场景 | PASS | renal.blend | 独立 |  |

## 网格指标（来自 renal.glb，坐标相同的顶点已合并）

| FJ | 角色 | 顶点 | 面 | 连通块 | 边界边 | 非流形边 | 欧拉数 | 封闭 | 体积 (cm³) | X 范围 (mm) |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|
| FJ3659 | inferior_vena_cava | 837 | 1670 | 1 | 0 | 0 | 2 | 是 | 31.55 | -23.8 … -2.1 |
| FJ3578 | renal_vein_R | 2343 | 4682 | 1 | 0 | 0 | 2 | 是 | 0.54 | -73.4 … -23.7 |
| FJ3577 | renal_vein_R | 168 | 332 | 1 | 0 | 0 | 2 | 是 | 1.04 | -31.4 … -9.0 |
| FJ3478 | renal_vein_L | 2132 | 4260 | 1 | 0 | 0 | 2 | 是 | 0.65 | 24.6 … 81.0 |
| FJ3477 | renal_vein_L | 328 | 652 | 1 | 0 | 0 | 2 | 是 | 3.01 | -15.8 … 31.7 |
| FJ3441 | inferior_vena_cava | 707 | 1410 | 1 | 0 | 0 | 2 | 是 | 33.72 | -26.8 … -4.0 |
| FJ3147 | kidney_R | 1157 | 2310 | 1 | 0 | 0 | 2 | 是 | 106.88 | -87.6 … -30.4 |
| FJ3145 | kidney_L | 1493 | 2982 | 1 | 0 | 0 | 2 | 是 | 103.74 | 32.8 … 90.4 |
| FJ2046 | renal_artery_L | 146 | 288 | 1 | 0 | 0 | 2 | 是 | 2.29 | 3.7 … 39.5 |
| FJ2038 | renal_artery_R | 105 | 206 | 1 | 0 | 0 | 2 | 是 | 2.57 | -42.3 … 12.7 |
| FJ1932 | abdominal_aorta | 1137 | 2270 | 1 | 0 | 0 | 2 | 是 | 38.87 | -0.9 … 20.1 |

体积由外表面计算，不是管腔容积，不能换算为血容量。

## 三种结论要分开

- 文件完整性：见 G_COVERAGE、A_COUNT、L_COVERAGE
- 解剖正确性：只核对编号、名称与左右关系；形态是否正确需要解剖专业审阅
- 能否用于计算流体力学：不成立：缺少管腔、壁厚与进出口标注
