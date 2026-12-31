# GitHub 交接与完整发布

目标固定为 [liuyn138-glitch/Ultimate-Human-anatomy](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy)。这是公开仓库。项目名中的空格在仓库路径里写成连字符。所有公开项目成果都由同一仓库管理。

## 文件归属

| 载体 | 文件 |
|---|---|
| Git 版本历史 | 两份执行提示词、源码、测试、依赖锁、文档、合成样例、验收报告、轻量图片和来源索引 |
| GitHub Releases | 已核对许可的原始 IS-A 输入包、归属说明、body.blend、renal.blend、GLB、图集、批次数据、完整可公开报告和 SHA256SUMS |
| 仅本地 | 登录信息、未获再分发许可的数据、医疗资料、本机路径和设备日志、缓存、虚拟环境、临时几何、编辑器备份及 .git |

Release 的每个文件都要小于 2 GiB。较大资产按可重建的分卷或不同分系统拆分，给出重组步骤、每片及重组后哈希。常规 Git 不直接跟踪超过 100 MiB 的文件。不要把资产仅留在过期的 CI artifact 或外部网盘。

## 本地 Codex 与云端 Claude Code

本地 Codex 使用 HealthHub-Codex 目录和 codex/healthhub-v01 分支。先 fetch，首次从 origin/main 建立工作分支，已有远端工作则安全续用。仅本地 Codex 负责下面的 PowerShell、Blender 和发行流程。禁止在本机运行 Claude Code。

Claude Code 仅使用 Anthropic 托管云端工作区和平台授权的 GitHub 功能分支。保留托管 Git 代理配置与允许的分支名。云端只在 validation/、viewer/、reports/claude/ 提交成果，独立审查记录必须带上被测源提交和对应资产摘要。禁止访问本机目录、终端、服务或凭据。云端若无法打开 .blend，则单独标记此项未验证。

公开读取并不赋予推送权限。仅使用账号所有者授权的 GitHub 连接。若主仓库允许云端账号和应用推送分支，直接使用平台许可的独立分支。若没有写权限，可以由账号持有人先创建或同步本项目的 Fork，在云端选择该 Fork 并提交独立分支，向主仓库 main 发起 PR。记录来源仓库、分支、提交 SHA、目标仓库和 PR 状态。Fork 中的提交只有合并后才进入主仓库。所有正式发行仍在主仓库完成。只读会话应尽早报告交付风险，不能承诺云端未推送的内容永久保存。

参考 [Claude 云端会话](https://code.claude.com/docs/en/web-quickstart) · [GitHub 个人仓库权限](https://docs.github.com/en/repositories/managing-your-repositorys-settings-and-features/repository-access-and-collaboration/permission-levels-for-a-personal-account-repository) · [从 Fork 发起 PR](https://docs.github.com/en/pull-requests/how-tos/create-pull-requests/creating-a-pull-request-from-a-fork)

双方每轮检查工作树、逐项暂存、核对差异，在各自分支提交并验证远端提交。缺少权限时保留进度并报告原因。通过本仓库交接，禁止强推。Codex 在 docs/STATUS.md 记录候选发行版本、输入清单、校验和及小型证据包，云端在 reports/claude/STATUS.md 记录实际分支和被测版本。Codex 审查并集成，若有分支保护则走正常 PR 流程。变更了输入或主程序时明确需要复核的范围。

## 本地构建、核验和发布

命令示例在仓库根目录运行。为每次构建选择全新的输出目录和标签。先 gh auth status，再 gh repo view --json nameWithOwner,visibility。确认目标，不要将认证输出写进仓库。

~~~powershell
python healthhub.py run --offline --out build/release-01
python healthhub.py verify --out build/release-01
python tools/bundle.py --build build/release-01 --dest dist/v0.1-01
~~~

在已有构建时直接从 verify 开始。bundle.py 只打包核心产物，不发网络请求。人工检查场景中 Text、外部依赖、渲染图、位置、脚本、路径和每项授权，不可直接上传整个工作目录。将另行验收的 GLB、渲染图集与其他项目交付物放入同一干净目录；更新 SHA256SUMS，确保每个文件都在清单中且包括 ATTRIBUTION.txt，不把清单自身加入哈希。保留发行说明，至少写清输入来源、提交 SHA、应用版本、合成声明、已验证与未验证范围。

在 CPython 3.11 以上可这样重算发行目录。发布前再次检查清单，任何未知文件都停止该项发布并清理到非发布位置。

~~~powershell
$repo = 'liuyn138-glitch/Ultimate-Human-anatomy'
$dir = 'dist/v0.1-01'
$sha = (git rev-parse HEAD).Trim()
$tag = 'healthhub-v0.1-rc-' + $sha.Substring(0,10)
$lines = Get-ChildItem -LiteralPath $dir -File | Where-Object Name -ne 'SHA256SUMS' | Sort-Object Name | ForEach-Object { (Get-FileHash -Algorithm SHA256 -LiteralPath $_.FullName).Hash.ToLowerInvariant() + '  ' + $_.Name }
[IO.File]::WriteAllLines((Join-Path (Resolve-Path $dir).Path 'SHA256SUMS'), [string[]]$lines, [Text.UTF8Encoding]::new($false))
Get-Content (Join-Path $dir 'SHA256SUMS')
~~~

核对 $sha 已推送且对应本次构建。使用 gh release view 与 git ls-remote --tags 检查是否已有同标签，存在时先核对资产，绝不盲目覆盖。云端验收资料由 Codex 审阅后纳入对应发行版本。不要重复发布同一模型。

~~~powershell
$files = @(Get-ChildItem -LiteralPath $dir -File | ForEach-Object { $_.FullName })
gh release create $tag @files --repo $repo --target $sha --draft --prerelease --title "HealthHub v0.1 candidate" --notes "Reference atlas and synthetic renal flow. Not for clinical use. Source commit $sha. See ATTRIBUTION.txt and SHA256SUMS."
if ($LASTEXITCODE -ne 0) { throw 'Draft upload failed' }
gh release view $tag --repo $repo --json url,assets,isDraft,tagName
$check = Join-Path 'build' ('verify-' + $tag)
if (Test-Path -LiteralPath $check) { throw 'Choose a fresh verification directory' }
gh release download $tag --repo $repo --dir $check
if ($LASTEXITCODE -ne 0) { throw 'Download verification failed' }
if (@(Get-ChildItem -LiteralPath $check -File).Count -ne $files.Count) { throw 'Asset count differs' }
foreach ($f in $files) {
  $got = Join-Path $check (Split-Path $f -Leaf)
  if (!(Test-Path -LiteralPath $got) -or (Get-FileHash -LiteralPath $f).Hash -ne (Get-FileHash -LiteralPath $got).Hash) { throw "Asset mismatch $f" }
}
~~~

以上是单次成功路径。断网或上传遗漏时对照本地和远端的现有文件，使用 gh release upload 补缺，不用 --clobber。核验该批次数据来源、再分发许可、文件清单、摘要和基本测试通过后，使用 gh release edit $tag --repo $repo --draft=false --prerelease=true 公开候选版。独立审查未完成要如实标注。再次查看 URL 与文件清单、确认 isDraft 为 false。若当前 CLI 不支持草稿下载，使用授权的 GitHub Releases API 按草稿发行 ID 拉取校验，不可靠空目录判通过。候选版和正式版分别管理，双方验收通过、版本已集成后再从集成提交生成正式版并复核。

[GitHub 文件限制](https://docs.github.com/en/repositories/working-with-files/managing-large-files/about-large-files-on-github) · [Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases) · [CLI](https://cli.github.com/manual/gh_release_create)

## v0.1 候选包的完整验收路径

完成 README 中的 run、verify、deliver、plates 和 privacy 后，检查 41 张原始投影、11 张图版、动画、两个场景及其交换件。批次说明和本机测试摘要应随生产源码提交，目录为 reports/codex。原始四项输入的字节摘要须匹配已审阅的来源锁。以下命令为原核心打包流程增加同一提交的证据、图版和模型。仅在干净的发布提交上使用。

~~~powershell
$sha = (git rev-parse HEAD).Trim()
$tag = 'healthhub-v0.1-rc-' + $sha.Substring(0,10)
$dir = 'dist/' + $tag
python tools/bundle.py --build build/release-03 --dest $dir --source $sha
~~~

复用上文的草稿上传流程，指明尚待独立复核。草稿与公开候选版分别回下载到不同的新目录。为每个目录执行以下比较，将目录名称替换为实际批次。

~~~powershell
python tools/receipt.py $dir $check --out build/download-receipt.json
~~~

SHA256SUMS 只登记其他文件。receipt.py 另比较清单本身，拒绝空清单、重复文件、缺失文件和额外文件。首次下载官方来源时算得的 SHA-256 是项目复现基线，不代表上游签名。

## v0.1.0 的整合与复验

[验收批次](../reports/codex/acceptance/RUN.md)给出 release-04 的实测值。[云端复核](../reports/claude/RECHECK.md)对应公开候选与集成基线。原始侧别审计的失败保留在报告和查看器中。正式包的发布范围是参考图谱与合成教学软件，不能宣称原数据无误。

上文 release-03 示例仅适用于其候选提交。正式版的打包仅适用于独立干净的标签提交 aca5ab771d13e4b262ff5c427ba51c3d805af4c8。较新的 main 已包含不同的验证代码，打包保护会拒绝混用。新的 Blender 序列化可能改变字节摘要。独立复现几何可直接 run、verify 和 deliver。新发行须重新检查、更新批次记录及查看器登记，不能借用旧回执。

在新版 main 中，拿到可信的 Git 副本后可对任意一次完整下载离线核验。GitHub 自动生成的源码归档放在单独目录。

~~~powershell
$assets = 'build/official-public'
gh release download healthhub-v0.1.0 --repo liuyn138-glitch/Ultimate-Human-anatomy --dir $assets
if ($LASTEXITCODE) {throw 'Check the download'}
python tools/check_download.py $assets
if ($LASTEXITCODE) {throw 'Stop before opening'}
~~~

以下是 0.1.0 受审批次的复核步骤。先按上文获取完整公开候选版，各次下载使用独立空目录。用本机可信 Blender 设置当前进程的 BLENDER_EXE。将变量指定为相应目录。工作树需要包含已审查的云端提交和本机集成，保持干净。已下载正式包的复核者可以直接从 receipt 步骤开始，不必重新打包。

~~~powershell
$rc = 'build/receipt-public'
$b = 'build/release-04'
$sha = (git rev-parse HEAD).Trim()
$dest = 'dist/healthhub-v0.1.0'
python tools/bundle.py --build $b --dest $dest --source $sha --reviewed-rc $rc
if ($LASTEXITCODE) {throw 'Review batch and packaging evidence'}
~~~

先检查全部 14 个文件和压缩包成员，再按本仓库流程创建草稿。正式版以 healthhub-v0.1.0 为标签，保持草稿直至逐文件下载对比和测试达标。公开后重新匿名下载。不要执行下载包内的脚本。脚本来自已审阅的 Git 提交，Blender 批处理禁用自动执行。下面以 $assets 为回下载目录。

~~~powershell
$assets = 'build/download-formal'
python tools/receipt.py $dest $assets --out build/verified-formal.json
if ($LASTEXITCODE) {throw 'Mismatch'}
python validation/reproduce.py --out build/formal-suite --candidate (Resolve-Path $assets).Path --bpy (Resolve-Path tools/blender-python.cmd).Path --experiments (Resolve-Path examples/experiments.json).Path
if ($LASTEXITCODE) {throw 'Review integrated suite'}
& $env:BLENDER_EXE --background --factory-startup --disable-autoexec --python-exit-code 1 --python validation/blend_inspect.py -- --blend "$assets/body.blend" --scope body --csv examples/renal.csv --out build/formal-body.json
if ($LASTEXITCODE) {throw 'Body inspection failed'}
python tools/review_body.py --candidate $assets --scene-report build/formal-body.json --out build/formal-audit
if ($LASTEXITCODE -ne 1) {throw 'Check the source discrepancy and the complete audit'}
python tools/compare_release.py --rc $rc --build $b --packaged $assets --body build/formal-audit --renal build/formal-suite --body-scene build/formal-body.json --out build/formal-comparison.json
if ($LASTEXITCODE) {throw 'Unexpected difference'}
~~~

compare_release 逐条匹配所有检查，要求唯一失败为原始 G_PAIRS，项目、范围、对象、计数、哈希和证据都一致。退出码 1 本身不能作为验收依据。若本地没有生产批次，可用正式包中 HealthHub-reports.zip 的顶层证据和四个同批场景文件组成 $b，不要混入其他版本。CLI 对已核验输入读写，使用新的输出目录。无需网络的查看器测试参照 viewer/README.md，安装的 Playwright 与 Chrome 可分别通过 NODE_PATH 和 HH_CHROMIUM 指定给 tools/check-viewer.cjs。

R1 独立复算不改变 v0.1 的流量合同。数值与反例见 [R1 复核](../reports/codex/acceptance/R1.md)。

## 主线合入 PR 6 后的额外复验

使用新主线的 compare_release 时，--suite pr6 对应 119 项。读取正式标签的历史报告时显式用 --suite v0.1.0 对应 111 项。原云端候选固定 95 项。--suite r2 对应 a785455 的 132 项和 R2 实验。当前工作树检测到 test_bayes.py 时默认 r2，否则默认 pr6。更换源提交时显式选择对应的已审配置。每组按模块核对测试数、跳过、退出码、必要阶段和输入摘要。--complete 还要求 svZeroDSolver 与全部查看器阶段。历史标签本身没有这两个新参数。

下列程序只读已核验的公开发行目录，不重打包。$b、$rc、$assets、BLENDER_EXE 和两个全身审计路径同上。使用独立的 svzerod 3.2 环境，将其 Python 路径赋给 $sv。按 viewer/README.md 配置锁定版本、npm 和 Playwright，使用可用的 Chromium。版本和适用范围见[本机记录](../reports/codex/acceptance/RELEASE.md)。

~~~powershell
python validation/reproduce.py --out build/pr6-suite --candidate (Resolve-Path $assets).Path --bpy (Resolve-Path tools/blender-python.cmd).Path --experiments (Resolve-Path examples/experiments.json).Path --svzerod $sv --viewer
if ($LASTEXITCODE) {throw 'Review validator output'}
python tools/compare_release.py --rc $rc --build $b --packaged $assets --body build/formal-audit --renal build/pr6-suite --body-scene build/formal-body.json --suite pr6 --complete --out build/pr6-proof.json
if ($LASTEXITCODE) {throw 'Unexpected suite or audit discrepancy'}
~~~

通过检出的独立复核源码核对正式版时，按[固定提交与步骤](../reports/codex/r2/README.md)运行 tools/review_formal.py。该工具额外检查正式版的云端场景与两份审计，也检查详细拓扑表。复验报告已随源码推送，原有大文件不变。

## 双肾端面研究预览

该批次独立于 v0.1.0，标签为 healthhub-renal-ports-v0.2.0-alpha.1。只允许在主仓库作为预发行单独打包。不得覆盖正式包或将预览设为最新稳定发行。原始 BodyParts3D 输入使用 v0.1.0 同一来源锁。保留原始图谱、合成控制、几何候选、已知交叠、验证结果和未知项的区分。不得添加真实读者的复核单。

用 [局部试样](../reports/codex/lumen/PORTS.md)、[剖面](../reports/codex/lumen/PROFILES.md)、[场景](../reports/codex/lumen/SCENE.md)与[复核页](../reports/codex/lumen/REVIEW.md)说明分别生成四类产物。在受信任的 Blender 5.3.1、Python 与 VTK 环境操作。预览发行按已核查的固定资产摘要打包，独立重建的二进制字节可能不同。工具会拒绝混批。制作新版本时另建批次与新版本号，并重新审查。

~~~powershell
$sha = (git rev-parse HEAD).Trim()
$tag = 'healthhub-renal-ports-v0.2.0-alpha.1'
$dir = 'dist/' + $tag
python tools/bundle_ports.py --ports build/ports --fields build/flux --studio build/studio-gpu --app build/HealthHub-Port-Review.html --dest $dir --source $sha
~~~

检查来源提交与实际标签、逐件授权和 SHA256SUMS，自查上文流程后再创建独立草稿。打包器读取 4 份固定清单，拒绝归档中多余文件、符号链接、个人路径与未清理的 PNG。渲染原件保留在本地 views，公开图像只读 public-views。草稿和公开回下载分别使用全新目录。以独立可信来源取得清单本身的 SHA-256 为 $digest，源提交为 $sha。$assets 指下载目录。

~~~powershell
python tools/receipt.py $dir $assets --out build/port-receipt.json
python tools/verify_port_download.py --assets $assets --manifest $digest --source $sha --out build/port-replay --blender-check
node tools/check-ports.cjs "$assets/HealthHub-Port-Review.html" build/port-browser
~~~

verify_port_download 仅用于锁定的受审版本与其相同数值环境。先核验清单及每个文件，再打开模型，重新读取 VTP、复切原图谱、重开 Blender 并比较重新导出的 GLB。浏览器测试应在字节比对通过之后单独执行。跨平台复现如末位不同，记录差异并另做数值对比，不用验收工具的错误结果声称通过。
