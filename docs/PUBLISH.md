# GitHub 交接与完整发布

目标固定为 [liuyn138-glitch/Ultimate-Human-anatomy](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy)。这是公开仓库。项目名中的空格在仓库路径里写成连字符。所有公开项目成果都由同一仓库管理。

## 文件归属

| 载体 | 文件 |
|---|---|
| Git 版本历史 | 两份执行提示词、源码、测试、依赖锁、文档、合成样例、验收报告、轻量图片和来源索引 |
| GitHub Releases | 已核对许可的原始 IS-A 输入包、归属说明、body.blend、renal.blend、GLB、图集、批次数据、完整可公开报告和 SHA256SUMS |
| 仅本地 | 登录信息、未获再分发许可的数据、医疗资料、本机路径和设备日志、缓存、虚拟环境、临时几何、编辑器备份及 .git |

Release 的每个文件都要小于 2 GiB。较大资产按可重建的分卷或不同分系统拆分，给出重组步骤、每片及重组后哈希。常规 Git 不直接跟踪超过 100 MiB 的文件。不要把资产仅留在过期的 CI artifact 或外部网盘。

## 两个独立工作目录

两方都先 fetch。首次使用 git switch -c 分支名 origin/main，有同名远端工作分支就跟踪并续用，不重设已有历史。一个目录只运行一个代理。分工见 AGENTS.md。

每轮先 git status --short，逐项 git add，执行 git diff --cached --check、git diff --cached --stat 并审查实际改动。确认无密钥或本机信息后按里程碑提交和推送，使用 git ls-remote origin refs/heads/分支名 对照 git rev-parse HEAD。远端已有用户新提交时先审阅，不强推。若分支受保护则走 PR，由 Codex 负责集成两个分支。独立报告写入被测代码 SHA，不得用提交报告之前的结果描述后续改版。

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

核对 $sha 已推送且对应本次构建。使用 gh release view 与 git ls-remote --tags 检查是否已有同标签，存在时先核对资产，绝不盲目覆盖。Claude 若另发大型验收资料使用 healthhub-validation- 前缀。不要重复发布同一模型。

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
