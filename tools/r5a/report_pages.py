"""Chinese research brief, intended to accompany the complete Markdown derivations."""
from hh.r5a import CHANNELS
from .print_report import BLUE, BOLD, GRAY, INK, LINE, PALE, SPAN, TEAL, X


def compose(b, trace, pct, fixture, synth, extra, dev, frozen, suite, phase, replay_files):
    a = dev["splits"]["archive"]
    p = dev["splits"]["pressure"]
    v = a["equal"]["values"]
    h = p["equal"]["values"]
    r = v["RCR"]
    joint = a["equal"]["direction"]
    b.head("研究摘要    /    单只开发动物与合成检验", "压力能预测每一搏的流量变化吗？",
           "给定已完成的一搏腹主动脉压力和时序，预测两列肾动脉流量。先用前半段训练，再只用压力驱动锁定模型。这里评估条件重建，不预报未来未知的压力。")
    b.rect(X, 165, SPAN, 113, PALE, 8)
    b.text(X+16, 190, "单只开发动物 716    /    暂停前归档汇总    /    测试段两列等权误差", 10.4, TEAL, BOLD)
    for i, (k, name) in enumerate([("R", "纯电阻"), ("RCR", "三元件 RCR"), ("template", "训练平均模板")]):
        x = X+16+165*i
        b.text(x, 230, pct(v[k]["E"]), 24, TEAL if i == 1 else INK, BOLD)
        b.text(x, 254, name, 10, GRAY)
    b.h2(312, "模型跟上了部分变化，但总误差没有胜过固定模板")
    b.para(338, f"合同 RCR 的中心化技能为 {r['S_c']:.3f}，相邻差技能为 {r['S_delta']:.3f}。它减少了逐搏偏差，却增加了共同搏形误差。仅看整体曲线或只比较纯电阻，都会漏掉问题的一半。")
    b.h2(407, "合成示例    /    时差会让正确模型显得不准")
    trace(b, fixture, 465)
    b.para(624, "图中只移动测试流量，模型和训练模板保持不变。高变异合成组，第 101 搏，column 3。横轴为搏内时间，纵轴为流量。全报告不绘制归档动物曲线。", color=GRAY, size=9.5, lead=16)
    b.box(665, "当前不进入独立确认", "许可待澄清，原始记录访问已暂停。其余五只继续封存。模板比较未通过，参数的物理归属也未确定。协议尚待审阅，没有确认性统计或诊疗结论。", True)
    b.source("证据索引    reports/codex/r5a/README.md      |      受测实现    "+suite["checkout"][:7]+"      |      分析协议    6be98c8")

    b.head("方法    /    输入与冻结边界", "把拟合、预测和评分分开",
           "同一压力输入，两列流量各自估参。分段、时间可用性与参照模型共同决定实验能回答的问题。")
    b.h2(171, "时间顺序和训练边界")
    b.table(190, ["暂停前汇总", "标记数", "完整搏", "训练搏", "测试搏", "训练周期"],
            [[name, f"{row['partition']['beats']+1:,}", f"{row['partition']['beats']:,}",
              row["partition"]["train"], row["partition"]["test"],
              f"{1000*row['partition']['training_period_s']:.0f} ms"]
             for name, row in [("归档标记", a), ("仅压力", p)]], [1.3, 1, 1, 1, 1, 1.2], [0])
    b.para(295, "前 floor(N/2) 个完整搏训练。每搏左闭右开，不借下一搏首点，不跨界滤波。压力峰分段只利用 8 ms 压力上升量。归档标记的生成尚未证明完全独立于流量，因此两种分段分开报告。")
    b.h2(364, "主模型约束和参照")
    b.equation(383, ["Q = (P - Pc) / Rp                 C dPc/dt = Q - Pc / Rd",
                     "Z = Rp + Rd / (1 + iωRd C)                 H = 1 / Z",
                     "R = Rp + Rd = Pmean / Qmean                 u = Rp Rd C / R"])
    b.para(493, "Rp、Rd 和 C 严格为正。P 和 Pc 用 mmHg，Q 用 mL/s，阻力用 mmHg·s/mL，顺应性用 mL/mmHg。压力驱动时的状态时间常数是 u。主模型使用零时差，实际下游压力未知。")
    b.para(556, "纯电阻与每搏重复训练均值的模板是两个基本参照。另拟合时延、分离交流与直流阻力、再加惯性以及逐频自由复增益。自由模型仅保证在训练段的同一目标上最优。")
    b.para(602, "若真值为 Y，预测为 F，则 E = ‖F - Y‖ / ‖Y‖。范数取筛选后全部测试搏的复系数，排除直流。", size=9.8, color=TEAL)
    b.box(634, "防止目标污染", "先锁定参数、训练频带与全部预测，再交给评分器。替换切分样本起的所有测试流量，四组摘要均不变。旧方法引入共享端点，首个测试流量加 1 mL/s 会改变最后一个训练搏。", h=106)
    b.source("流程和单位    docs/r5/PROTOCOL.md      |      推导与独立剖面求解    docs/r5/MATHEMATICS.md")

    b.head("开发观察    /    716 归档基线", "工程界与模板比较回答不同问题",
           "每列先在训练选定的谐波上计算交流误差 E，再对两列取等权平均。数值越小越好。中心化技能以常量预测为零，满分为 1。这里的全部数值均为暂停前汇总。")
    m = [("纯电阻", "R"), ("固定模板", "template"), ("合同 RCR", "RCR"), ("加时延", "delay"),
         ("再分离阻力", "split"), ("再加惯性", "inertia"), ("自由传递", "free")]
    b.table(166, ["模型", "column 3", "column 4", "等权 E", "全十次 E", "中心化技能"],
            [[title]+[pct(a["channels"][c]["scores"][k]["values"]["E"]) for c in CHANNELS]+
             [pct(v[k]["E"]), pct(v[k]["E_all10"]), "0" if k == "template" else f"{v[k]['S_c']:.3f}"]
             for title, k in m], [1.5, 1.1, 1.1, 1, 1.15, 1.25], [2], h=26)
    b.para(400, "两列的训练压力第十谐波功率占比都不足 0.01%，因此保留 1 到 9 次。全十次评分仍支持相同的模板比较方向。固定训练预测不随测试集变化。", color=GRAY, size=9.8)
    b.h2(459, "相对工程界与同一记录内波动")
    b.equation(479, [f"D = max(E(RCR) - 1.6 E(free), E(RCR) - 0.5 E(R)) = {joint['D']:.5f}"])
    q = a["paired_resampling"]["durations_beats"]
    b.table(534, ["块长", "D 的分位范围", "RCR 减模板的 E 差", "中心化技能"],
            [[k+" 搏"]+[f"[{q[k][v]['q025']:.4f}, {q[k][v]['q975']:.4f}]"
                         for v in ("D", "E_RCR_minus_template", "S_c")] for k in ("10", "30", "60")],
            [.65, 1.4, 1.45, 1.3], [1], h=23, size=9.6)
    b.para(653, "999 次配对循环移动块重抽样。D 为负满足候选工程方向，但 30 和 60 搏范围跨零。所有块长下，合同减模板的 E 差范围均在零以上。这些分位数只描述一条记录的波动。")
    b.para(713, f"仅压力分段的合同误差为 {pct(h['RCR']['E'])}，固定模板为 {pct(h['template']['E'])}。两个分段均没有同时战胜纯电阻和固定模板。")
    b.source("单只开发动物    data/development.json      |      直接核对    data/reference.json      |      旧试点    data/pilot.json")

    b.head("合成实验    /    对照与反例", "低误差可以掩盖错配",
           "先检验实验能否区分共性搏形与逐搏变化。以下数值只来自合成信号，都不能作为真实记录的验收门槛。")
    b.h2(166, "规定夹具    /    200 搏，种子 20261231")
    f = synth["row_fixture"]["errors"]
    b.table(188, ["评分方式", "正确配对", "整搏乱序", "随机相移", "训练模板"],
            [["纯电阻 E"]+[f"{100*f[k]:.3f}%" for k in ("paired", "shuffle", "phase", "template")]],
            [1.35, 1, 1, 1.2, 1.15], h=30)
    b.para(275, "压力直流为 80，非零谐波随 1/k 衰减并共享 1% 的随机幅度，流量等于压力除以 80。若预测原本准确，整搏随机重排的期望平方相对误差，恰为逐搏变异比平方的两倍。")
    b.h2(340, "三种已知真值")
    case = synth["cases"]
    rows = []
    for key, title, state in (("high", "高变异", "能够区分"), ("low", "低变异", "变化太弱"),
                              ("independent", "独立扰动", "没有增益")):
        sub = case[key]["equal"]["values"]
        q0 = sub["RCR"]
        rows.append([title, pct(q0["variation"]), "约 0%" if q0["E"] < 1.e-10 else pct(q0["E"]),
                     pct(sub["template"]["E"]), f"{q0['S_c']:.3f}", state])
    b.table(362, ["情景", "变异比", "合同 E", "模板 E", "中心化技能", "联合解释"],
            rows, [1, 1, 1, 1, 1.2, 1.1], [0])
    b.para(499, "高、低两组都是理想 RCR，解析上自由模型也能精确拟合。接近机器舍入的负 D 不能视作严格成功。独立扰动组保留共同形状，却切断了输入与逐搏扰动的联系。")
    b.h2(569, "相位抖动也可以制造完美技能")
    noise = synth["phase_only"]["column 3"]
    b.para(595, f"物理波形每搏完全相同。只对压力、流量同时施加标准差 8 ms 的相位抖动，合同的中心化技能仍为 {noise['RCR']['S_c']:.3f}。仅按压力基频相位旋转模板也可达到 {noise['rotate_template']['S_c']:.3f}。")
    b.box(654, "解释限制", "整搏乱序保留搏形，随机相移保留幅谱，分块错配保留块内部分时间关系。三者破坏的信息不同。没有哪一种单独足以证明或排除生理变化。", h=90)
    b.source("固定夹具    data/fixtures.json      |      合成判定和错配分布    data/synthetic.json")

    b.head("合成实验    /    参数敏感性", "相同误差不等于相同参数",
           "六类扰动，每档八个配对种子。表中选取代表档位展示中位数，完整 232 组与每个拟合起点都在机器可读结果内。真值只对应 column 3 的合成系统。")
    b.h2(172, "单因素扰动    /    加时延与不加时延")
    def select(factor, level, model):
        return next(x for x in synth["sweep"] if x["factor"] == factor and
                    x["level"] == level and x["model"] == model)

    settings = [("delay_ms", 12, "固定时差 12 ms"), ("pressure_zero_mmHg", 20, "零点 +20 mmHg"),
                ("lowpass_hz", 20, "低通 20 Hz"), ("clock_ppm", 200, "时钟 200 ppm"),
                ("noise_fraction", .1, "相关噪声 10%"), ("hr_fraction", .2, "周期幅度 20%")]
    trials = []
    for factor, level, title in settings:
        d = select(factor, level, "delay")
        trials.append([title, pct(select(factor, level, "RCR")["E_median"]), pct(d["E_median"]),
                       pct(d["Rp_bias_median"]), pct(d["C_bias_median"]), f"{d['fitted_delay_ms_median']:.2f}"])
    b.table(195, ["扰动条件", "合同 E", "加时延 E", "Rp 偏差", "C 偏差", "时延 ms"],
            trials, [1.85, 1, 1.05, 1.01, 1, 1], [2], h=26, size=9.8)
    b.para(400, "最后三列属于加时延模型。正时差使流量晚于压力。固定时差可被拟合恢复，但时钟漂移会随时间积累。训练段拟合一个常数，不能阻止测试段继续偏离。", color=GRAY, size=9.8)
    b.h2(465, "单个压力位置不能分开波速与时钟")
    b.table(486, ["R3 匹配管", "时钟偏移", "远点到时", "共钟两点差"],
            [[f"{r['speed']} m/s", f"{r['delay_ms']:.3f} ms", f"{r['arrival_ms'][1]:.3f} ms",
              f"{r['difference_ms']:.3f} ms"] for r in synth["common_clock"]["rows"]], [1, 1, 1, 1.2])
    b.para(595, "单点到时为 x/c + δ。共钟两点相减可消去公共偏移。若两个时钟各自未知，又会欠定。这里的第二压力点只存在于合成系统。")
    b.box(654, "优化失败没有计入成功", "六因素与空白对照共 5,568 个优化起点，其中 2 个达到 500 次函数评价上限。另有高、低变异夹具的惯性扩展 43 个起点失败。完整保留原代价和终止状态。", True)
    b.source("逐次起点    data/sweep.json      |      中位数、有效数与参数偏差    data/synthetic-metrics.csv")

    b.head("数学反例    /    精确等价", "有些多解不能靠加测频率解决",
           "两种不可辨识性需要不同的实验。第一种缺少独立频率约束，第二种需要来自仪器之外的信息。")
    b.h2(165, "例一    /    已知直流，未知时差，仅有基频")
    b.table(185, ["近端阻力 Rp", "远端阻力 Rd", "C", "时差 ms", "第二谐波 E"],
            [[f"{r['Rp']:.1f}", f"{r['Rd']:.1f}", f"{r['C']:.7f}", f"{r['delay_ms']:.3f}",
              pct(r["E_second_tone"])] for r in synth["one_tone"]["examples"]], [1.3, 1.2, 1, 1, 1.2], [2], h=23)
    b.para(325, "四个解的基频误差均低于 2e-15。近端阻力由 18 变成 4.5，基频仍无法区分。增加第二谐波后，二者在该谐波的误差达到 11.61%。")
    b.h2(389, "例二    /    一阶低通与血管惯性在全部频率上等价")
    b.para(416, "设流量计低通时间常数为 λ，0 < λ < Rd C。对无惯性的 RCR 和该仪器的串联，构造另一个无仪器低通、带惯性 L 的模型。")
    b.equation(456, ["Rp' = Rp + λ/C               Rd' = Rd - λ/C",
                     "C' = Rd C / Rd'                L' = Rp λ",
                     "H'(s) = H(s) / (1 + s λ)          s = iω"])
    alt = next(row for row in extra["lowpass"] if row["frequency_hz"] == 20)
    b.para(562, f"例如 20 Hz 低通与原始 Rp = 18 的系统，和 Rp' = {alt['Rp']:.4f}、L' = {alt['L']:.5f} mmHg·s²/mL 的构造给出相同的输入输出关系。直接复线性方程与独立低通计算在五档各 1,002 个频点上的最大相对差小于 1.8e-15。")
    b.box(646, "归属需要外部信息", "等价基于线性元件和一致的输入历史。独立测量流量计的频率响应和时钟偏差，比继续增加同类的压力与流量样本更能回答参数属于谁。", h=100)
    b.source("解析证明    docs/r5/AMBIGUITY.md      |      分母分解、零方向与实测收敛阶    data/ambiguity.json")

    b.head("事后探索    /    单只开发动物", "逐搏技能从哪里来？",
           "主结果冻结后另做的比较。仅用训练段估计截距与滤波参数。它们用于找竞争解释，不替换原来的 RCR 或重写主要判据。")
    def frozen_value(family, key, metric, split):
        return next(row["value"] for row in frozen if row["split"] == split+".post."+family
                    and row["channel"] == "equal" and row["model"] == key and row["metric"] == metric)

    def comparison(kind, fields, metric):
        return [[name]+[pct(frozen_value(kind, m, metric, k)) for k in ("archive", "pressure")]
                for name, m in fields]
    b.h2(162, "校正共同偏差    /    谐波测试误差")
    b.table(184, ["条件重建", "归档标记", "仅压力分段"],
            comparison("beats", [("合同 RCR", "RCR"), ("固定模板", "template"),
                                  ("截距 + 合同 RCR", "anchor_RCR"), ("截距 + 即时实标量", "anchor_scalar"),
                                  ("截距 + 自由增益", "anchor_free")], "E"), [1.8, 1, 1], [2], h=24)
    b.para(354, "截距校正只加一条不随搏号变化的波形，所以不能提升中心化或相邻差技能。即时标量也有接近的误差。不能把这种改善归功于跨搏记忆。")
    b.h2(420, "考察状态连续性    /    300 ms 固定窗口误差")
    b.table(442, ["因果输出", "归档切点", "压力切点"],
            comparison("models", [("连续 RCR", "continuous"), ("每搏重置", "reset"),
                                   ("即时实增益", "instant"), ("121 点 FIR", "FIR")], "within"),
            [1.8, 1, 1], [0], h=24)
    b.para(588, "预测和真值在固定窗内分别减均值。连续 RCR 优于每搏重置，但在仅压力分段下差距缩小。含当前与过去 120 ms 压力的 FIR 是需要保留的强参照。两张表用不同分母，不能混排。")
    b.box(655, "合成正反对照", "已知有储存的系统用增广矩阵指数给出独立参考。连续递推误差接近机器舍入，逐搏重置误差约 19.84%。无记忆真值下纯电阻误差为零。")
    b.source("补充设计    docs/r5/EXPLORATION.md      |      仅展示暂停前汇总    data/supplement.json")

    b.head("追加反例    /    合成相位对照", "通过严格判据，也可能只学到了时钟",
           "A 组重复同一物理搏形。B 组还改变了压力与流量的幅值。两组的时间原点和流量噪声完全配对。每组只需要一次参考搏形，不需要跨搏内部状态。")
    sub = phase["summary"]
    selected = [r for r in sub if r["noise_fraction"] == .1]
    b.h2(170, "同为 10% 噪声，按压力基频对齐后，判断改变了")
    for j, row in enumerate(selected):
        x = X+263*j
        b.rect(x, 193, 246, 119, "#f2f6f8", 7)
        b.text(x+13, 215, ("A    物理搏形恒定", "B    压力幅值也变化")[j], 11, INK, BOLD)
        for h, (key, label, col) in enumerate((("S_c", "原技能", BLUE), ("aligned_S_c", "对齐后", TEAL))):
            val = row[key]["median"]
            y = 241+22*h
            b.text(x+13, y, label, 9.5, GRAY)
            b.rect(x+55, y-8, 132, 9, LINE, 2)
            if val > 1.e-12:
                b.rect(x+55, y-8, 132*val, 9, col, 2)
            b.text(x+232, y, f"{val:.3f}" if abs(val) > 1.e-12 else "≈ 0", 10.5, col, BOLD, True)
        b.text(x+13, 293, f"严格 D 和逐搏条件同时满足    {row['joint']} / {row['scored']} 组", 9, GRAY)
    b.para(335, "先用每搏的压力基频把预测和真值旋转到共同时间原点，再评分。总误差 E 严格不变，中心化技能却能分开这两种情况。表内先对两列等权，再取八个种子的中位数。")
    rows = []
    for r in sub:
        if not r["noise_fraction"]:
            continue
        rows.append(["恒定" if r["condition"] == "clock_only" else "幅值变",
                     f"{100*r['noise_fraction']:.0f}%", pct(r["E"]["RCR"]["median"]),
                     pct(r["E"]["phase_reference"]["median"]), f"{r['D']['median']:.4f}",
                     f"{r['S_c']['median']:.3f}", "≈ 0" if abs(r["aligned_S_c"]["median"]) < 1.e-12
                     else f"{r['aligned_S_c']['median']:.3f}"])
    b.table(381, ["搏形", "噪声", "合同 E", "相位模板 E", "D", "原技能", "对齐后"], rows,
            [1, .8, 1, 1.3, 1.1, 1, 1], [1, 4], h=25, size=9.5)
    block = [r for r in sub if r["condition"] == "clock_only" and r["noise_fraction"]]
    b.para(580, f"A 组有噪声的 {sum(r['scored'] for r in block)} 个组合中，{sum(r['joint'] for r in block)} 个同时过关。即使改变比较对象，只用压力相位的模板也与自由传递函数严格等价。无噪声时解析平局，对齐后没有变异的技能不可评估。")
    b.box(649, "不能把这个比例推广到动物", "这项设计在看过主结果后提出，只能作为反例。若相位本身就是有用信号，对齐也可能把它消掉。需要独立同步、仪器校准和历史压力增量的对照。没有在 716 上补跑这项分析。", True, h=102)
    b.source("补充设计    docs/r5/PHASE_CONTROL.md      |      推导与 64 次试验    reports/codex/r5a/PHASE.md")

    b.head("工程复核    /    交付与边界", "可以复核的成果与尚未通过的条件",
           "留存失败、区分作者和受测版本。独立算法核对由同一工程负责人完成，不能代替外部复核或人工解剖审阅。")
    c = suite["commands"]
    b.table(160, ["受测对象", "结果", "说明"], [
        ["工程测试", f"{c['tests']['passed']} / {c['tests']['ran']}", "无跳过，退出 0"],
        ["验证方测试", f"{c['validation']['passed']} 项通过", "类初始化失败，9 项未运行，退出 1"],
        ["查看器测试", "15 / 15", "无跳过，退出 0"],
        ["离线重建", f"{replay_files} / 13", "合成文件和实验台逐字节一致"],
        ["Chrome 和 Edge", "各 22 份 CSV", "各 25 组布局，外部请求为 0"],
        ["R4 数值 / 人工", "通过 / 待审", "左右、连接与端点仍需人工核验"]],
        [1.15, 1.05, 2.35], [3], h=26)
    b.para(368, "验证方 Campaign 遍历目录时报错，原样保留。旧 G_PAIRS 的四对冲突仍为失败。R3 预设门槛为 4/4，论文概括口径为 3/4，原始时间戳与表 IV 的舍入吻合为 45/96。")
    b.h2(434, "下一步按证据顺序推进")
    b.para(460, "1. 等待来源许可澄清和所有者决定。在这之前保持原始记录访问关闭，五只确认动物继续封存。")
    b.para(505, "2. 独立核对时标生成、压力零点和设备频响。保留模板、带截距即时增益、因果 FIR 与重置状态对照。先用合成信号检验方案能否拒绝错误解释。")
    b.para(550, "3. 在独立审阅后锁定主要检验、模板比较与缺失规则。如果事先单侧、动物独立且每只严格成功的零假设概率至多为一半，5/5 上界为 1/32，4/4 为 1/16。")
    b.h2(615, "来源与复核入口")
    b.para(640, "Pellegrino 等，数据归档 v1，DOI 10.6084/m9.figshare.29737739.v1。论文方法，DOI 10.3389/fphys.2025.1712566。许可元数据有分歧，仅留此前计算汇总。", size=9.7)
    b.para(687, "实验台在 examples/r5a/HealthHub-Renal-Prediction.html。复现命令、失败详情与哈希清单见 reports/codex/r5a/。报告未纳入未开放动物的信息，不提供诊疗建议。", size=9.7)
    b.source("受测提交    "+suite["checkout"]+"      |      Ultimate Human anatomy")
