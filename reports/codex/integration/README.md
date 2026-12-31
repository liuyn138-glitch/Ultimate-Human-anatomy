# 本机集成复测

测试环境为 Windows、Blender 5.3.1、CPython 3.12.14、Node 24.24.0、Playwright 1.62.1 和 Chrome 159.0.8154.113。此目录为 Codex 运行的结果。即使 JSON 中的程序架构名带 claude 字样，其执行环境也属于构建方。独立云端的取证范围见[原报告](../../claude/STATUS.md)。

## 从候选版恢复

以下用 Windows PowerShell，假定已设置当前进程的 BLENDER_EXE，使用空的新输出目录。无需运行云端客户端或打开本地网络服务。发布包应先按 [SHA-256 表](../../../docs/STATUS.md)验证。示例中的发行目录可以移到其他机器。

~~~powershell
$release = (Resolve-Path 'build/receipt-public').Path
$adapter = (Resolve-Path 'tools/blender-python.cmd').Path
python -m unittest discover -s tests -v
python tools/smoke.py --out build/smoke-merged-01
python validation/reproduce.py --out build/integration-04 --candidate $release --bpy $adapter --experiments (Resolve-Path examples/experiments.json).Path
python tools/offline_demo.py --glb "$release/renal.glb" --out build/HealthHub-Renal-3D.html
~~~

Windows 适配器只接受项目内的两个场景测试入口，调用工厂设置、禁用自动脚本的后台 Blender。复测时传入上述候选和实验文件的绝对路径。主脚本单独执行时不会启动 Node 和 svZeroDSolver。查看器下文单独验证，svZeroDSolver 只引用原云端实验，不计作本机复算。

| 范围 | 实测 | 证据 |
|---|---|---|
| 工程测试 | 35 项通过，干净克隆再次通过 | [日志](tests.txt) |
| 合成场景 | 11 个目标与 1 个对照四面体通过，场景错误注入也由验证套件覆盖 | [验证汇总](reproduction.json) |
| 数学与几何验证程序 | 89 项单元测试，0 跳过。含 2 项实际 Blender 场景测试 | [验证汇总](reproduction.json) |
| 基准和跨实现 | 81 项通过，284 项比较无失败，最大差约 3.60×10⁻¹¹ | [数值审计](audit.json) · [交叉比较](cross_audit.json) |
| 故障检测 | 42 个注入故障全部检出，6 组正常对照均接受 | [原始输出](faults.json) |
| 模型实验 | 仅对合成数据计算，参数可辨识性另记 | [步长](convergence.json) · [实验](experiments.json) · [可辨识性](identifiability.json) |
| 肾区专项 | 59 项通过、2 项警告、1 项不适用，警告涉及管腔与原存储索引 | [局部审计](atlas_audit.json) |
| 全身专项 | 54 项通过、6 项警告、1 项不适用。G_DUPLICATE 仍为失败 | [全身审计](../local-atlas-audit.json) · [来源比对与命令](../RECHECK.md) |
| 真实场景回读 | 2,234 和 11 个对象。240 次播放检查最大偏差约 4.49×10⁻⁷ mL/s | [全身](../local-body-inspect.json) · [局部](../local-renal-inspect.json) |

全身专项对本地封装的候选目录执行。其 12 项摘要均与[两轮回下载](release.json)相同。复测时把草稿回下载的两个模型及生产输入放入新的 build/verify-merged-01，运行 python healthhub.py verify --out build/verify-merged-01。body_verified.json、renal_verified.json、frames.json 三份输出与原批次逐字节相同。再用公开回下载目录运行上表的验证套件。完整解剖形态与临床功能未做专业验证。

## 查看器复测

PR #2 最初在本机浏览器通过 27/28 项。播放点击时刻可能晚于传给首个刷新回调的时间戳，负小数取整把首帧退至 0。用可控时间戳稳定复现后，集成分支约束时间单调并取消上次待执行的回调。两轮完整复测均通过 28/28，另有 15/15 项 Node 测试通过。已核验锁定版本 three 0.188.0 和 esbuild 0.28.2 的官方包 SHA-512，生成页面与当前源码一致。上游生成的着色器字符串含特殊空白，Git 仅对 viewer/index.html 保留原样。

安装依赖见 [viewer](../../../viewer/README.md)。本机使用已有 Node、临时指定的 Python 解释器与 Chrome 可执行文件，Playwright 以新配置和软件渲染运行。需要系统 Chrome 时可为 check-viewer.cjs 设置 HH_CHROMIUM。完整浏览器套件本次通过本地启动适配器指定 Chrome 路径。没有测试移动设备实机、Firefox、Safari 或独显帧率。

~~~powershell
node viewer/build.mjs --check
node --test viewer/test/assets.test.mjs viewer/test/data.test.mjs
node viewer/test/browser.mjs --asset "$release/renal.glb" --out build/browser.json --shots build/screens
node tools/check-viewer.cjs viewer/index.html "$release/body.glb" build/body-view
~~~

[28 项浏览器记录](browser.json)中的全身规模测试使用合成节点。另一次[真实全身 GLB 检查](body-viewer.json)核实了 2,234 个独立编号、11 个肾区物体、左肾检索和肌肉层的 437 个对象。双肾一体化 HTML 由公开 renal.glb 和当前查看器离线组装，保留内容安全策略。干净克隆重建 SHA-256 同为 d733da10523ce3fd39b7e6da15dd9901a8c0eb5148f5c7f52c0d11f0b1b8a005。本机验证自动载入、首帧对应第 240 步、播放暂停和无外网请求。序列是合成支路流量，不能解读成表面速度。

![真实肾区网格与合成波形](renal-viewer.png)

![全身 GLB 与系统筛选](body-viewer.png)

BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International

[官方来源](https://dbarchive.biosciencedbc.jp/en/bodyparts3d/download.html) · [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/)。使用数据制作分层、中文说明、波形显示和工具界面截图。
