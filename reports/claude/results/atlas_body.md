# 解剖资产独立核验

**结论：未通过**　BLOCKED_ASSET 9，BLOCKED_TOOL 0，FAIL 1，NOT_APPLICABLE 1，NOT_RUN 0，PASS 47，WARN 9。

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
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_element_parts.txt | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_parts_list_e.txt | 独立 |  |
| T_CHECKSUM | 官方输入的摘要与锁文件不符 | PASS | isa_inclusion_relation_list.txt | 独立 |  |
| R_CHECKSUM | SHA256SUMS 不符 | PASS | available files | 独立 |  |
| R_CHECKSUM | SHA256SUMS 不符 | BLOCKED_ASSET | missing files | 独立 | body.blend is listed but not available；body.glb is listed but not available；BodyParts3D-IS-A-inputs.zip is listed but not available |
| G_COVERAGE | 压缩包缺少目标网格 | PASS | isa_BP3D_4.0_obj_99.zip | 独立 |  |
| G_PARSE | 网格无法解析 | PASS | body | 独立 |  |
| G_HEADER | OBJ 头中的编号与合同不符 | PASS | body | 独立 |  |
| G_QUALITY | 退化面、重复面、零面积或孤立顶点 | WARN | body | 独立 | FJ1252: duplicate_faces=1；FJ1275: zero_area_triangles=2；FJ1287: degenerate_faces=52, duplicate_faces=9, zero_area_triangles=9, unreferenced_vertices=4；FJ1320: degenerate_faces=4, duplicate_faces=2 |
| G_NONMANIFOLD | 非流形边 | WARN | body | 独立 | FJ1287: 6 edges；FJ1320: 1 edges；FJ1338: 3 edges；FJ1340: 4 edges |
| G_CLOSED | 表面不封闭 | WARN | body | 独立 | FJ3553: 12 boundary edges |
| G_ORIENTATION | 面朝向不一致或整体朝内 | WARN | body | 独立 | FJ1252: 3 of 4 components face inwards；FJ1263: 1 of 2 components face inwards；FJ1275: 1 of 2 components face inwards；FJ1368: 1 of 11 components face inwards |
| G_SEAMS | 重复顶点造成的接缝与真实开口的区分 | PASS | body | 独立 | 2081 meshes with 1562184 boundary edges as stored; 1 meshes with 12 after merging identical coordinates |
| G_VOLUME | 网格体积与官方文件头所列体积相差超过 5% | WARN | body | 独立 | FJ3066: 4156.2%；FJ3045: 2026.2%；FJ3072: 1824.2%；FJ2634: 1454.2% |
| G_DUPLICATE | 两个部件几何完全相同 | WARN | body | 独立 | FJ2013 equals FJ1846；FJ2386 equals FJ1916；FJ2394 equals FJ1924；FJ2769 equals FJ2440 |
| G_PAIRS | 全身左右成对结构的位置与标签矛盾 | FAIL | isa_element_parts.txt | 独立 | ascending lumbar vein: left FJ3493 at X=-17.4, right FJ3589 at X=18.5；brachium of superior colliculus: left FJ1735 at X=-10.9, right FJ1736 at X=9.5；flexor pollicis brevis: left FJ1469 at X=-278.6, right FJ1469M at X=278.6；middle pharyngeal constrictor: left FJ2754 at X=-9.8, right FJ2742 at X=8.5 |
| G_MIRROR | 左右网格互为镜像，不是独立的解剖观察 | WARN | 237 FJ/FJ-M pairs | 独立 | 237 of 237 FJ/FJ-M pairs have equal face counts and bounds mirrored about X=0 within 0.1 mm |
| G_SIDE | 左右部件的几何位置与标签矛盾 | PASS | renal | 独立 |  |
| L_PARSE | GLB 无法解析 | PASS | renal.glb | 独立 |  |
| L_COVERAGE | GLB 部件集合不符 | PASS | renal.glb | 独立 |  |
| L_IDENTITY | 节点名、FJ、FMA、角色不一致 | PASS | renal.glb | 独立 |  |
| L_TRANSFORM | 节点变换含镜像或退化 | PASS | renal.glb | 独立 |  |
| L_BOUNDS | GLB 坐标与源网格不符 | PASS | renal.glb | 独立 |  |
| L_SIDE | GLB 中左右位置与标签矛盾 | PASS | renal.glb | 独立 |  |
| L_SURFACE | GLB 表面的开口、连通块与非流形边 | PASS | renal.glb | 独立 | FJ3659 inferior_vena_cava: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented；FJ3578 renal_vein_R: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented；FJ3577 renal_vein_R: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented；FJ3478 renal_vein_L: 0 boundary edges, 1 components, 0 non-manifold, 0 misoriented |
| L_INVENTORY | GLB 的面数或包围盒与生产方几何清单不符 | PASS | renal.glb | 独立 |  |
| G_LUMEN | 外表面不能作为血管管腔 | WARN | vessels in isa_BP3D_4.0_obj_99.zip | 独立 | FJ1932: closed outer surface, no inlet or outlet, 1 component(s)；FJ3441: closed outer surface, no inlet or outlet, 1 component(s)；FJ3659: closed outer surface, no inlet or outlet, 1 component(s)；FJ2046: closed outer surface, no inlet or outlet, 1 component(s) |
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

## 网格指标（来自 isa_BP3D_4.0_obj_99.zip，坐标相同的顶点已合并）

| FJ | 角色 | 顶点 | 面 | 连通块 | 边界边 | 非流形边 | 欧拉数 | 封闭 | 体积 (cm³) | X 范围 (mm) |
|---|---|---:|---:|---:|---:|---:|---:|---|---:|---|
| FJ1932 | abdominal_aorta | 1137 | 2270 | 1 | 0 | 0 | 2 | 是 | 38.87 | -0.9 … 20.1 |
| FJ3441 | inferior_vena_cava | 707 | 1410 | 1 | 0 | 0 | 2 | 是 | 33.72 | -26.8 … -4.0 |
| FJ3659 | inferior_vena_cava | 837 | 1670 | 1 | 0 | 0 | 2 | 是 | 31.55 | -23.8 … -2.1 |
| FJ3145 | kidney_L | 1493 | 2982 | 1 | 0 | 0 | 2 | 是 | 103.74 | 32.8 … 90.4 |
| FJ3147 | kidney_R | 1157 | 2310 | 1 | 0 | 0 | 2 | 是 | 106.88 | -87.6 … -30.4 |
| FJ2046 | renal_artery_L | 146 | 288 | 1 | 0 | 0 | 2 | 是 | 2.29 | 3.7 … 39.5 |
| FJ2038 | renal_artery_R | 105 | 206 | 1 | 0 | 0 | 2 | 是 | 2.57 | -42.3 … 12.7 |
| FJ3477 | renal_vein_L | 328 | 652 | 1 | 0 | 0 | 2 | 是 | 3.01 | -15.8 … 31.7 |
| FJ3478 | renal_vein_L | 2132 | 4260 | 1 | 0 | 0 | 2 | 是 | 0.65 | 24.6 … 81.0 |
| FJ3577 | renal_vein_R | 168 | 332 | 1 | 0 | 0 | 2 | 是 | 1.04 | -31.4 … -9.0 |
| FJ3578 | renal_vein_R | 2343 | 4682 | 1 | 0 | 0 | 2 | 是 | 0.54 | -73.4 … -23.7 |
| FJ1287 |  | 8895 | 17858 | 50 | 0 | 6 | -6 | 否 | — | 21.2 … 38.1 |
| FJ1320 |  | 3628 | 7256 | 2 | 0 | 1 | 3 | 否 | — | 21.5 … 37.8 |
| FJ1338 |  | 11133 | 22692 | 53 | 0 | 3 | -205 | 否 | — | -39.5 … -22.5 |
| FJ1340 |  | 2337 | 4606 | 18 | 0 | 4 | 39 | 否 | — | -38.2 … 30.9 |
| FJ1371 |  | 3748 | 7376 | 48 | 0 | 8 | 68 | 否 | — | -39.1 … 37.4 |
| FJ1462 |  | 3093 | 6050 | 44 | 0 | 8 | 76 | 否 | — | -70.9 … -20.8 |
| FJ1462M |  | 3093 | 6050 | 44 | 0 | 8 | 76 | 否 | — | 20.8 … 70.9 |
| FJ1521 |  | 3561 | 7108 | 6 | 0 | 4 | 11 | 否 | — | -130.8 … 3.5 |
| FJ1521M |  | 3561 | 7108 | 6 | 0 | 4 | 11 | 否 | — | -3.5 … 130.8 |
| FJ1588 |  | 411 | 804 | 6 | 0 | 4 | 13 | 否 | — | -28.9 … 20.0 |
| FJ2428 |  | 18706 | 37442 | 8 | 0 | 7 | -8 | 否 | — | -23.0 … 79.1 |
| FJ2749 |  | 6506 | 12968 | 20 | 0 | 1 | 24 | 否 | — | -1.7 … 0.6 |
| FJ2787 |  | 884 | 1858 | 2 | 0 | 47 | 11 | 否 | — | 0.1 … 2.3 |
| FJ2791 |  | 2200 | 4366 | 35 | 0 | 4 | 21 | 否 | — | -9.2 … 7.5 |
| FJ2794 |  | 2104 | 4366 | 1 | 0 | 1 | -77 | 否 | — | -9.5 … -2.1 |
| FJ2812 |  | 4759 | 7912 | 563 | 0 | 8 | 812 | 否 | — | -56.8 … 55.6 |
| FJ2820 |  | 8991 | 17942 | 20 | 0 | 4 | 25 | 否 | — | -46.3 … 11.5 |
| FJ3131 |  | 34266 | 68522 | 6 | 0 | 4 | 9 | 否 | — | -122.3 … 120.9 |
| FJ3553 |  | 52 | 90 | 1 | 12 | 0 | 1 | 否 | — | -69.2 … -58.3 |

共分析 2234 个网格，上表列出肾区部件和不封闭或含非流形边的网格。

体积由外表面计算，不是管腔容积，不能换算为血容量。

## 三种结论要分开

- 文件完整性：见 G_COVERAGE、A_COUNT、L_COVERAGE
- 解剖正确性：只核对编号、名称与左右关系；形态是否正确需要解剖专业审阅
- 能否用于计算流体力学：不成立：缺少管腔、壁厚与进出口标注
