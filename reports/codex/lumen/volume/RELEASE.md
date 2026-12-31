# 双肾人工体网格的发行核对

[体网格研究预览](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-mesh-v0.2.0-alpha.1) · [离线检查页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Mesh-Review.html) · [四段网格 ZIP](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Tetrahedra.zip) · [逐件回执](release.json) · [试验报告](README.md) · [字段与单位](FORMAT.txt)

GitHub Release 505100711 于 2026-12-31 08:33:32 UTC 公开，标记为预发行。标签 `healthhub-renal-mesh-v0.2.0-alpha.1` 和目标提交均指向 [63b6e16405806f1638a758cbb7ffdf31220d1d9a](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/63b6e16405806f1638a758cbb7ffdf31220d1d9a)。来自 [PR 17](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/pull/17)。GitHub 的最新稳定版仍为 [v0.1.0](../../acceptance/RELEASE.md)。

![离线复核页，右肾静脉入口](map.png)

用户只需下载 HTML 并在浏览器打开。带编号的单元数据在 ZIP 中，保留同一段的两个文件及 FORMAT.txt。入口为负，出口为正，ID 以同段文件为准。四段之间未连接。端面标量来自二维剖面及零维合成波形。尚无影像管腔、实测进出口或三维流动结果。

## 下载和重建证据

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| [ATTRIBUTION.txt](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/ATTRIBUTION.txt) | 726 | `e7036b51be77334cbf7ce435af3fb0b005d88f5a0824a5e0e1add0be2d709073` |
| [batch.json](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/batch.json) | 2,252 | `63eeeceaf87eca3540362d98bf5554e01abfb3581163771c4585551102b0113f` |
| [HealthHub-Mesh-Review.html](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Mesh-Review.html) | 933,831 | `4368964a57927263053c54230111a612a7c466002cca9e39f9e074707e0054e9` |
| [HealthHub-Tetrahedra.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/HealthHub-Tetrahedra.zip) | 6,820,049 | `39bc65b343ce1f8252976c92431af10f7c9ba522a4f6bf083e31c59af476ef28` |
| [SHA256SUMS](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-mesh-v0.2.0-alpha.1/SHA256SUMS) | 343 | `25ae638cb2a94504aa66bc7883f6bda0fc5fd7acedb0d35a81e4d4d137124d55` |

1. 5 件合计 7,757,201 字节。GitHub 草稿经认证下载，公开后另走匿名 HTTPS 下载。对照本机打包、GitHub 端摘要、大小、ID、原标签和两个独立下载目录，全部相符。清单的摘要在上表和 Git 回执中单独核验。
2. ZIP 内 14 个成员均按精确清单校验后才读取。两次下载和本机打包的[回读结果](replay.json)相同，覆盖 214,272 个单元与 5,952 个端面三角形。复算新旧两种网格间的合成通量，使用前期[公开端面包](../RELEASE.md)中的相同输入。
3. 在本机用匿名浅克隆取标签，先确认提交与内容树，再使用新目录、新虚拟环境和锁定的四个轮包，重新构建网格、页面、CSV、ZIP 和清单。[干净重建](clean-check.json)的五件资产与公开下载逐字节相同，数值回读也相同。这是同一台 Windows 电脑上的另一次重建，未验证跨操作系统一致性。
4. [浏览器读数](browser.json)与所有操作均重复通过。[截图逐次比较](screenshot-comparison.json)保留一次非逐字节相同的结果。第一次草稿复查中，wave.png 的 1,344,000 个像素里有 4 个不同，位置在差异图内，每个颜色通道最大相差 1 级。文件、逐面数值与事件记录一致。另开进程复查草稿，再复查公开版，均与原两图逐字节一致。该异常涉及测试截图，不能据此认定具体渲染原因。
5. [纯标准库运行](clean-core.txt)发现 151 项，执行通过 67 项，另 84 项明确跳过。独立虚拟环境下的[完整项目测试](clean-project.txt)为 151 项全过。仅标准库的 demo 产生 5 个文件，逐字节等于同机正式构建中的对应输出。summary.json 对照仓库示例时有 64 处 CRLF 与 LF 的差别，统一行尾后字节相同，JSON 数据相同。未改示例或被测输入。

## 正式版的合并后回归

此次主线保留 f9943c3 的验证代码、查看器、求解器和输入。整合方再次运行[132 项独立验证套件](formal-suite.json)，0 跳过，未省略任何阶段。含 Blender 5.3.1、svZeroDSolver 3.2、Node、查看器构建与 [28 项浏览器测试](formal-browser.json)，浏览器仍以[单上下文方式](formal-contexts.json)调度。[默认并发的历史失败与调度说明](../../r2/MERGED.md)保留。工具 smoke 的 11 个肾区夹具和 1 个对照通过，只说明合成场景流程可用。

重新执行 --suite r2 --complete 和正式资产核对后，得到相同的[发行比较](../../r2/r2-proof.json)与[云端对照](../../r2/formal-comparison.json)，R2 本机合成结果也逐字节相同。正式版的 14 件以及端面预览的 11 件公开资产再次核对了 GitHub 文件编号、字节数、摘要与本机回下载。现有正式独立通过意见只适用于 v0.1.0。原始 G_PAIRS 保留 FAIL。两批新研究结果无独立解剖确认。

## 最小复跑方法

在含本页、[依赖锁](../../../../research/renal_lumen/windows-py312-volume.lock)和[回执](release.json)的受信整合树根目录运行。使用 CPython 3.12 x64 的 Windows 环境，以下脚本只为本研究用到的模块准备精确版本。每次用新的空目录。将本版全部五个下载件单独放入 build/mesh-download，前一期研究版的 Surfaces 与 Profiles 两个 ZIP 放入 build/port-download。

~~~powershell
$here=$PWD.Path
$tag='healthhub-renal-mesh-v0.2.0-alpha.1'
$sha='63b6e16405806f1638a758cbb7ffdf31220d1d9a'
$manifest='25ae638cb2a94504aa66bc7883f6bda0fc5fd7acedb0d35a81e4d4d137124d55'
$lock=(Resolve-Path research/renal_lumen/windows-py312-volume.lock).Path
$receipt=(Resolve-Path reports/codex/lumen/volume/release.json).Path
$assets=(Resolve-Path build/port-download).Path
$download=(Resolve-Path build/mesh-download).Path
python tools/check_download.py $download --trusted-receipt $receipt
if ($LASTEXITCODE) {throw 'Check the download'}
git -c credential.helper= clone --no-checkout --depth 1 --single-branch --branch $tag https://github.com/liuyn138-glitch/Ultimate-Human-anatomy.git build/clean-volume
if ($LASTEXITCODE) {throw 'Clone failed'}
Set-Location build/clean-volume
if ((git rev-parse HEAD) -ne $sha) {throw 'Unexpected source'}
git checkout --detach $sha
if ($LASTEXITCODE) {throw 'Checkout failed'}
$env:PYTHONPATH=''
$env:PYTHONNOUSERSITE='1'
$env:OPENBLAS_NUM_THREADS='1'
$env:OMP_NUM_THREADS='1'
$env:MKL_NUM_THREADS='1'
$env:VTK_SMP_MAX_THREADS='1'
python -S healthhub.py demo --out build/minimal
python -S -m unittest discover -s tests -v
python -m venv --without-pip build/mesh-venv
$vp='build/mesh-venv/Scripts/python.exe'
python -m pip --isolated --python $vp install --index-url https://pypi.org/simple --disable-pip-version-check --only-binary=:all: --no-deps --require-hashes -r $lock
if ($LASTEXITCODE) {throw 'Check the locked wheels'}
& $vp -m unittest discover -s tests -v
if ($LASTEXITCODE) {throw 'Project regression failed'}
& $vp tools/volume_study.py --assets $assets --out build/rebuild
& $vp tools/pack_volume_page.py --build build/rebuild --out build/page
& $vp tools/bundle_volume.py pack --source $sha --meshes build/rebuild/meshes --app build/page/HealthHub-Mesh-Review.html --out dist/rebuilt
& $vp tools/receipt.py dist/rebuilt $download
if ($LASTEXITCODE) {throw 'Rebuilt bytes differ'}
& $vp tools/bundle_volume.py check --source $sha --download $download --manifest $manifest --assets $assets --out build/review
if ($LASTEXITCODE) {throw 'Mesh verification failed'}
Set-Location -LiteralPath $here
~~~

如只核验下载，在整合树使用上面的 check_download.py 即可。完整核验还需相同依赖和输入，且数值报告会作严格比较。浏览器另按[试验方法](README.md)用 tools/check-mesh-page.cjs 复查 build/review 目录。
