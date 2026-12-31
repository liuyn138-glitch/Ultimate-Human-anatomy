# 第三方求解器的分解失败和独立回代

[范围](../CLOUD.md) · [构建、波形差值和矩阵残差](skyline.json) · [捕获的矩阵](../failures/skyline-matrix.csv) · [诊断日志末段](../failures/skyline-trace.txt)

这项补充检查针对 [PR20 固定版本的比较脚本](https://github.com/liuyn138-glitch/Ultimate-Human-anatomy/blob/97da092f48a77b826f2794b58d3b10685c11a30f/validation/crosscheck_svoned.py)，其中管段 126 个有限元、4 个周期、抛物线动量修正 $4/3$，输入为 CGS。每档取最后周期的公共采样时刻，波形差按对方峰值归一。与 R3 本地主方程的动量系数 1、B 的第九周期有区别。这里既没有改动上游仓库，也没有将本地诊断补丁当成上游修复。

## 复现到哪一步

| 构建标识 | 来源与区别 | 本地结果 |
|---|---|---|
| 04 | 上游 Skyline，原浮点设置 | 三档并行中的 0.5 ms 在完成 2.351 s 后出现 NaN。相同输入独立重跑三次，均在同一位置失败 |
| 09 | 04 的诊断副本 | 记录分解前矩阵、拒绝主元、返回值、增量和非有限项 |
| 06 | 同一原始源码，编译时加 `-ffp-contract=off` | 2、1、0.5 ms 三档完成 |
| 11 | 06 设置，副本遇拒绝或非有限主元即中止 | 三档均完成，输出 p、Q 与 06 所有打印值相等 |
| 10 | 原始源码的 CSparse 选项，原浮点设置 | 三档均完成，可独立比较两个线性求解器 |

[最初失败](../failures/skyline-cloud-svone-01.txt) · [重复一](../failures/skyline-sv-repeat-04-1-solver.txt) · [重复二](../failures/skyline-sv-repeat-04-2-solver.txt) · [重复三](../failures/skyline-sv-repeat-04-3-solver.txt)。0.5 ms 输入文件的 Windows 字节 SHA-256 为 `ed55a6f1bc76499f08780d00aedb8d409d6db0b4e7ffa9cc381e528a952ce3b3`。04 的跨步长比较脚本因此非零退出，该批不计通过。

上游[分解与回代的调用位置](https://github.com/SimVascular/svOneDSolver/blob/0fe54f74826632571f4eb98c2132426c5245084d/Code/Source/cvOneDSkylineLinearSolver.cxx#L80-L81)没有检查[主元拒绝时的返回值](https://github.com/SimVascular/svOneDSolver/blob/0fe54f74826632571f4eb98c2132426c5245084d/Code/Source/cvOneDSkylineLinearSolver.cxx#L238-L240)。本机诊断构建在步 4703、首次迭代时，解和边界处理后的右端仍有限。零起始主元 131 为 $7.84931009079\times10^{-11}$，小于源码门槛 $10^{-10}$，返回 0 后继续使用未完成的分解。打印的最大增量为 $2.45441\times10^{21}$，下一次迭代有 90 个非有限右端元素。没有降低主元阈值。

### 无需编译即可检查该线性系统

~~~powershell
python -m tools.r3.skyline
python -m unittest tests.test_r3_skyline -v
~~~

矩阵 CSV 无表头。每行 `i,j,u,l`，零起始且 $i\le j$。对角行给 $A_{jj}=u,b_j=l$，其余行给 $A_{ij}=u,A_{ji}=l$。保留原上游混合量纲的 CGS 线性化系统，该增量不应整体解读为一种物理单位。原始 CRLF 字节哈希 `9a59bb5535bbe615112ac7870c01f9a0b5898cbd4c80ee4d9ed142018073c5d1`，入库统一 LF 后为 `c1110f81cd7cc5ee7fa4a76c6dd05f9572dc284f16f990bcd3b82c16a39cc592`。共 254 阶、885 行、半带宽 3，原始标度下二范数条件数约 $9.64\times10^5$。

- 独立的非融合无选主元 Doolittle 逐列重算，在同一索引 131 首次低于门槛，主元 $5.88898\times10^{-11}$。两种计算的舍入路径不同。
- 带选主元的稠密 LU 进行了 126 次行交换。最大增量 0.046113。另用带状存储求解，两个答案的相对无穷范数差 $1.66\times10^{-15}$ 以内。两者 $\|Ax-b\|_\infty/\|b\|_\infty$ 都约 $7.44\times10^{-16}$。该系统可以求解。风险是失败状态未传播和对数值路径敏感。一次禁用浮点收缩后通过，不能保证其他输入、编译器、架构都能通过。

### 跨构建结果

每个变量每次构建比较 279,527、558,927、1,117,727 个打印位置与时刻的组合（含初始列），合计 1,956,181 个。06 与 10 全场最大绝对差分别约 $4.34\times10^{-5}$ Pa 和 $1.65\times10^{-13}$ m³/s。对云端有限体积比较，以下为 10 的最大差除以比较波形峰值，外推取 $2y_{0.5}-y_1$。仅该脚本所定义的比较通过。外推也可能放大舍入误差。

| 量 | 2 ms | 1 ms | 0.5 ms | 外推 |
|---|---:|---:|---:|---:|
| 入口压力 | 0.3153% | 0.1557% | 0.0760% | 0.0076% |
| 中点压力 | 0.3158% | 0.1579% | 0.0833% | 0.0165% |
| 出口压力 | 0.3132% | 0.1590% | 0.0872% | 0.0245% |
| 中点流量 | 0.3575% | 0.2503% | 0.1746% | 0.0989% |
| 出口流量 | 0.6583% | 0.4318% | 0.2913% | 0.1505% |

## 可选的上游重建

本节与主研究的单命令复算分开。不含预编译可执行文件。原始输入由上述受审脚本生成。以下固定版本用于核对，任何变动先重新查阅差异。遵照各自源仓库的许可证。

1. [SimVascular/svOneDSolver](https://github.com/SimVascular/svOneDSolver/tree/0fe54f74826632571f4eb98c2132426c5245084d) 的 `Code/Source`，提交 `0fe54f74826632571f4eb98c2132426c5245084d`。审阅的比较器 SHA-256 为 `6ebe693cc3d6fd82e4f853256dc48e0c97f7cc511ce7cba4a30e8fd351e1eb96`。
2. [nlohmann/json](https://github.com/nlohmann/json/tree/55f93686c01528224f448c19128836e7df245f72) 的单头文件，SHA-256 `5f09d1eebe9b3557f21df155869af13bcde79b74a0748f82ca946e8cc088aaa0`。无系统级安装。
3. Windows x64 [ziglang 0.14.1](https://pypi.org/project/ziglang/0.14.1/) wheel SHA-256 `e4f7e089a44d5ce34181853a90cdb8456e63c6640f5d44b844a117055326c375`。本机 zig.exe SHA-256 `1ddf230367e07738c4a769eae66c1db7469e37bd520e81c86356453d0db2b9fd`。本地 EXE 哈希按构建见 JSON，重编译的二进制可能因嵌入路径等原因不同。

按文件名排序，逐个编译顶层 30 个 cxx，以 `zig c++ -O2` 链接。设置 04 每个翻译单元采用如下参数。06 在编译时另加 `-ffp-contract=off`。10 更换为 `-DUSE_CSPARSE`，再加入 `sparse` 和 `sparse/csparse` 内的 cxx 和 c 文件，共 34 个翻译单元。C 文件用 `zig cc -std=c11`，其余用 C++20。日志有宏重复和上游输出格式 `%ld` 与 size_t 不匹配的警告。未修改原件。

~~~powershell
& $zig c++ -std=c++20 -O2 -DUSE_SKYLINE -D_USE_MATH_DEFINES -DM_PI=3.14159265358979323846 "-I$headers" "-I$src" -c $unit -o $object
& $zig c++ -O2 @objects -o $solver
python "$review20/validation/crosscheck_svoned.py" --solver $solver --out $newRun
python -m tools.r3.skyline_capture --source $src --out build/new-diagnostics
~~~

`$headers` 指向 single_include，`$src` 指向固定源码的 Code/Source。最后一步只在新目录写出三个校验过的临时源文件。用 trace 的两个同名文件单独替换 04 对应的对象文件得到 09。用 guard 的一个文件替换 06 对应的对象得到 11。诊断程序需在新目录调用 `OneDSolver-09.exe cca.in`，选用相同的 0.5 ms 文件，记录 stderr 和 linear.csv。重建失败前的浮点路径依赖平台。未复现时必须照实报告，不能把本次原始失败替换为其他运行的成功结果。
