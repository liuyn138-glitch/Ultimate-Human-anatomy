# R5A v1 结果交换

[协议](PROTOCOL.md)与[配置](../../examples/r5a/protocol.json)是入口。UTF-8 无 BOM，LF。JSON 严格有限数，禁止重复键、NaN、Infinity 或把缺失记为零。长表 JSON 中每行为一对象，CSV 同列，空数值对应 null。CSV 中布尔值写为 true / false。配置哈希是原文件字节的 SHA-256。汇总按下表保留身份。

| 字段 | 含义 |
|---|---|
| schema | healthhub.r5a.metric.v1 |
| source_kind | synthetic 或 development |
| subject | 合成夹具名或 716 |
| channel | column 3、column 4、equal 或 system |
| split | 标记分段、压力分段、合成方案或交叉检查场景 |
| model | R、template、RCR、delay、split、inertia、free，或注明为诊断的计算名称 |
| metric | 明确的指标 ID，包含频带与试验语境 |
| value | 有限数、布尔或 null |
| unit | 1 表示无量纲，误差以比值为主，百分数用 %，时差用 ms |
| status | OK、INVALID、UNAVAILABLE、FAILED、WEAK 或 NOT_APPLICABLE |
| reason | OK 可留空，非 OK 必须具体说明原因 |
| config_sha256 | 64 位小写十六进制字符串 |

另附带版本的汇总 JSON，保留分段依据、掩码明细、优化各起点、对照分布、质控、确定性输入与状态。跨实现比较按同一组 seed、分段、频带、方向与单位，另列训练与测试。探索性曲线只能来自合成信号。不发布逐搏动物的时标、系数、残差、图像或逆变换所需的数据。主体数不是试验数。命令失败时有非零退出或明确的不可评估项，禁止把外围脚本完成解释为科学问题通过。
