# 离线双肾端面复核页

[几何假设](PORTS.md) · [二维通量试验](PROFILES.md) · [场景与静态特写](SCENE.md) · [Chrome 核对记录](browser.json)

![离线端面检查界面](port-review.png)

## 用法

下载同批次的 HealthHub-Port-Review.html，整份保存在本机再打开。无需安装服务器、上传模型或提供身份信息。加载 11 个参考网格，显示四段候选的八个位置。前视时画面左侧是人体右侧，旋转后以方向标为准。选择列表中的 IN 或 OUT，或直接点击图中标签。定位标记透过其他结构显示，不能据此判断深度关系。

- **端面检查**　拖动旋转，滚轮缩放，打开「原壁」和「三角网格」对照。箭头标记外法向。右侧的平移与倾角控件显示已计算的 112 个单面试切结果。平移是沿预设轴，倾斜是朝 U 或 V。试切仅改变参考截面，不能据此重写候选几何。二维轮廓在各自平面展开比较。
- **通量试验**　可切换对称、左肾近端阻力加倍两套合成时序，调节播放倍速或拖动到指定相位。相位 0 对应第 240 步。负数为流入该短段。颜色表示归一化二维剖面速度的大小，固定量程 0 至 1400 mm/s。颜色取自最细有限元模板在第三级嵌套网格节点上的值，显示用 6,144 个面，数值积分用 98,304 个面。仅端面着色。未计算三维动量方程。
- **记录**　选择「保留当前候选」「需要调整」或「证据不足」，可填写预设因素。记录亦保存当前试切方式与位置。待判项保持待判。记录保存在内存，离开前请导出。若浏览器拦截下载，应先在本地确认文件已落盘。「读取记录」接受同批次本页导出的 JSON。不得在文件中添加个人或医疗内容。导入不会改动源场景或几何数据。
- 无 WebGL 2 时，页面可用同批次的 Blender 静态图。此时三维交互和速度颜色不可用，试切轮廓、表格与波形仍可查阅。

## 两名阅读者的独立记录

两名阅读者应各自从空白页面开始，在看不到对方结果时完成记录。使用同一份几何批次。把两份 JSON 放在本机忽略的 private 目录，保留原样。工具也可使用 --labels 指定另一个可信副本中的同批次 ports.json。

~~~powershell
python tools/compare_port_reviews.py private/a.json private/b.json --out private/comparison.json
~~~

比较每个候选的判断、原因和试切位置。只对双方都已判断的条目计算一致率和未加权 Cohen κ。双方均选「证据不足」算类别一致，仍需复核。待判条目不作负例。κ 分母为零时记 null。输入不能证明阅读者身份、独立性或正确性。不同的试切选择也不是独立的截面定位精度测量。八个端面相互关联，不据此做总体推断。**当前没有实际双人标注结果**。测试中仅使用合成记录，未将它们当作独立意见发布。

## 构建与本地核验

依赖锁来自 viewer/package-lock.json，使用审核过的 Three.js 0.188.0 和 esbuild 0.28.2，不改动 viewer/。按 [PORTS](PORTS.md)、[PROFILES](PROFILES.md) 与 [SCENE](SCENE.md) 建好三批输入后运行。必须用 public-views，含额外元数据的原始 PNG 会被拒绝。部署不需 npm、Python 或外部网络。

~~~powershell
$env:PYTHONPATH=(Resolve-Path build/ports-wheels).Path
python tools/pack_port_ui.py --input build/ports --fields build/flux --views build/studio-gpu/public-views --out build/ui.json
npm ci --prefix viewer --ignore-scripts --no-audit --no-fund
node research/port_review/build.mjs build/ui.json build/HealthHub-Port-Review.html
node tools/check-ports.cjs build/HealthHub-Port-Review.html build/browser
python -m unittest tests.test_port_reviews -v
~~~

浏览器测试需要可解析的 Playwright 1.63.0 和指向可信 Chrome 的 HH_CHROMIUM。可将 NODE_PATH 指向 Playwright 的上级 node_modules。构建所用已审核依赖若单独安装，设置 HH_VIEWER_DEPS 指向其 node_modules。保持版本及锁一致。浏览器测试以新目录保存截图与临时合成表单。

## 实测

本机 Node.js 24.24.0，Chrome 159.0.8154.113，Playwright 1.63.0，使用隔离的无头进程。首次发现右侧入口标签与方向标重叠，修正后补测 1120 px 发现侧栏宽度也会影响可用高度，改按实际图例尺寸留白。最终 320 至 1440 px 的 9 个视口未检出标签与控制区重叠。小尺寸为桌面浏览器模拟视口，未做移动端实机验收。

页面内 3,840 个波形值逐个核对 CSV，112 个偏移和 112 个实际读数通过。验证播放、导出与回读、错误批次、重复键、重复端口、陌生值、超长记录与越界试切。禁用 WebGL 后逐端面解码静态图并核对回放。没有页面脚本异常或外部网络请求。独立重建的两套几何、剖面输入配同批静态图在本机生成相同的 HTML 摘要。
