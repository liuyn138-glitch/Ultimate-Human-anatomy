# 双肾端面研究预览的下载与复验

[预览版 healthhub-renal-ports-v0.2.0-alpha.1](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/tag/healthhub-renal-ports-v0.2.0-alpha.1) · [离线检查页](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Review.html) · [Blender](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/renal-ports.blend) · [GLB](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/renal-ports.glb) · [逐件回执](release.json) · [复验记录](replay.json)

2026 年 12 月 31 日 07:12:08 UTC 发布，GitHub Release 505028846。远端标签、发行目标和 batch.json 均对应 [b580d391ab565bf7a7b6cec24f7fd4386dce738c](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/commit/b580d391ab565bf7a7b6cec24f7fd4386dce738c)。GitHub 保持 [v0.1.0](../acceptance/RELEASE.md) 为最新稳定版。该预览仅记录四段独立的缩放几何、八个候选端面及合成通量。真实管腔、分叉、三维流场和双人解剖标注均未得到确认。

![端面复核页](port-review.png)

## 下载什么

建议先把 HTML 保存到电脑后打开。按[操作说明](REVIEW.md)尝试移动右肾静脉出口，比较原图谱与试切截面的面积。也可[看图版](renal-ports.png)或在 Blender 里分层检查[候选和原件](SCENE.md)。IN、OUT 取局部约定，箭头表示外法向，入口的箭头与约定流向相反。

[Surfaces](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Surfaces.zip) 保存原片裁剪、人工试样、切面、原始边与标注。[Profiles](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Profiles.zip) 保存截面速度模板和时序积分。[Views](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Views.zip) 保存十张静态图。[Evidence](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Evidence.zip) 保存检验和来源证据。归属及变更见 [ATTRIBUTION.txt](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/ATTRIBUTION.txt)。原始输入与 [v0.1.0 的 IS-A 归档](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-v0.1.0/BodyParts3D-IS-A-inputs.zip)相同。

## 复验了什么

| 环节 | 实际结果 |
|---|---|
| 两个打包目录 | 使用各自的几何、剖面和离线页，共用核准的场景与静态图。11 项逐件相同。核对证据包文件与指定提交的 Git 对象，避免检出换行差异。独立生成 Blender 内部文件的字节可能变化 |
| GitHub 草稿与正式公开的预览 | 分目录下载。公开后使用无认证请求。两次均匹配 11 个资产 ID、文件名、大小和 SHA-256，每组 42,239,833 字节。包括清单文件自身 |
| 两次回下载的内容检查 | 均核对 73 个 ZIP 成员、10 张图、8 个表面文件和 8 个单位通量模板。VTK 9.5.2 复切 100 个常规截面、112 个扰动截面。两次 replay.json 逐字节相同 |
| 模型复开 | Blender 5.3.1 禁用自动执行，复开 35 个网格，重新导出的 GLB 与下载件逐字节相同。新进程回导下载的 20 个网格，逐面核对 20,736 个三角形。最大坐标差 0.000167 mm 以内 |
| 公开 HTML | [浏览器记录](browser.json)与打包前逐字节一致。Chromium 159.0.8154.113，10 组检查，9 种窗口，3,840 个时序值、112 次试切、112 个通量读数。页面异常和外部请求均为零。导入导出只测了合成记录 |

以上均为本地工程核验。云端针对 v0.1.0 的审查不覆盖本预览。左肾静脉试样与原左肾动脉最小间距仅约 0.06416 mm，沿最近点方向平移 0.10 mm 会穿插。右肾静脉出口沿轴平移 ±2 mm，原截面面积变化为 −13.71% 至 +19.18%。[几何试验](PORTS.md)和[二维模板](PROFILES.md)给出量的定义与适用范围。

## 离线检查

使用可信的新版项目副本与其中的回执。在空目录下载全部 11 件，源码归档单独存放。下列命令只复核字节。进一步检查按[发行说明](../../../docs/PUBLISH.md)使用同批次工具与来源锁。

~~~powershell
$dest = 'build/ports-public-download'
gh release download healthhub-renal-ports-v0.2.0-alpha.1 --repo liuyn138-glitch/Ultimate-Human-anatomy --dir $dest
if ($LASTEXITCODE) {throw 'Check download'}
python tools/check_download.py $dest --trusted-receipt reports/codex/lumen/release.json
if ($LASTEXITCODE) {throw 'Do not open files before resolving the difference'}
~~~

SHA256SUMS 的 SHA-256 为 `eb1573ad4aaf0b06ecbe76eaa3613afed7ad2b364c22a625bcba74aa1d0c17dc`。清单登记其余十件。哈希用于与独立取得的可信副本比对，未作数字签名。

| 文件 | 字节 | SHA-256 |
|---|---:|---|
| [ATTRIBUTION.txt](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/ATTRIBUTION.txt) | 1,078 | `db21e1b77cc187804e1bcf78109401f38db7e48aba15960874bb4c8ed1874f8d` |
| [HealthHub-Port-Evidence.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Evidence.zip) | 1,444,680 | `f85b6443abac6ed19ede378041bc43bcd73be70169fbc5b4fcd9aa435ef11607` |
| [HealthHub-Port-Profiles.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Profiles.zip) | 24,825,400 | `7e95619119d6abe605257dfd8c29d8edb86b759f77e4b1e5bfb0292290f3318d` |
| [HealthHub-Port-Review.html](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Review.html) | 8,946,477 | `c7f4c7426ebbe9943a30a88bb8cdfd73539c529745bd46deb0b808523854ed84` |
| [HealthHub-Port-Surfaces.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Surfaces.zip) | 622,638 | `28415bd80b91aa91b7a7c1538650d9eff7dece54ab27ff77e739006b2bf540b5` |
| [HealthHub-Port-Views.zip](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/HealthHub-Port-Views.zip) | 4,320,993 | `014b19da5aed2c318c142928ac6263d2e277cc70b9cc0d237f771488f07c18f2` |
| [SHA256SUMS](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/SHA256SUMS) | 873 | `eb1573ad4aaf0b06ecbe76eaa3613afed7ad2b364c22a625bcba74aa1d0c17dc` |
| [batch.json](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/batch.json) | 1,170 | `088920eb2b5580b119ddf29c2122e506ddd1e4f1a24ecf1e07fb7169230f2ff2` |
| [renal-ports.blend](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/renal-ports.blend) | 846,859 | `5105dc200bf2391db36fea539a05be9aea329191b1336fe429067e8058e69532` |
| [renal-ports.glb](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/renal-ports.glb) | 442,656 | `07f8f6da76d1259c37700a0ec0958b3c68d318ddf62c02237f4594708553032d` |
| [renal-ports.png](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/releases/download/healthhub-renal-ports-v0.2.0-alpha.1/renal-ports.png) | 787,009 | `9fd3a876d78af876ceeaa4a3e662635a3e3232f702872a7de90d2dbed127c1bc` |
