"""Generate the Chinese field guide on Windows with ReportLab 4.4.9. Read-only inputs."""
import argparse
import base64
import csv
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import struct

from reportlab.lib.colors import HexColor, Color
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]
URL = "https://github.com/liuyn138-glitch/Ultimate-Human-anatomy"
NUM = "ed9c3bc40fc8d1802b2714f2a7fe1d49b379f781"
AUDIT = "4262329acfd9b788e4cd4f7cab3a52fb7d79690c"
LINK = URL+"/blob/codex/healthhub-r3/reports/codex/r3/"
PR = URL+"/pull/19"
PAPER = "https://doi.org/10.1002/cnm.2732"
TABLE = "https://doi.org/10.6084/m9.figshare.1586944.v1"
W, H = A4
M, R = 40, W-40
S = R-M
BG, NAVY, INK, GREY = "#f3f7f7", "#0e2d40", "#103041", "#476374"
TEAL, GREEN, LIGHT = "#00796e", "#00675b", "#dff4ed"
GOLD, AMBER, SKY, BLUE = "#f8ba59", "#a3451a", "#abd6df", "#325ca4"
RULE, WHITE, MINT = "#d3e1e2", "#ffffff", "#68e3cc"


def read(name):
    return json.loads((HERE/name).read_bytes())


def rows(name):
    with (HERE/name).open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def rgb(color):
    return HexColor(color) if isinstance(color, str) else color


def init_fonts():
    folder = Path(os.environ["WINDIR"])/"Fonts"
    for face, file in (("C", "msyh.ttc"), ("B", "msyhbd.ttc"), ("L", "segoeui.ttf"),
                       ("D", "segoeuib.ttf"), ("K", "consola.ttf")):
        pdfmetrics.registerFont(TTFont(face, str(folder/file)))


def width(s, face="C", size=10):
    return pdfmetrics.stringWidth(s, face, size)


def line(x, y, x2, y2, color=RULE, weight=.6, dash=()):
    c.setStrokeColor(rgb(color))
    c.setLineWidth(weight)
    c.setDash(dash)
    c.line(x, H-y, x2, H-y2)
    c.setDash([])


def box(x, y, w, h, color, radius=0):
    c.setFillColor(rgb(color))
    c.roundRect(x, H-y-h, w, h, radius, stroke=0, fill=1)


def dot(x, y, r, color):
    c.setFillColor(rgb(color))
    c.circle(x, H-y, r, stroke=0, fill=1)


def t(x, y, txt, size=10, face="C", color=INK, align="left", maxw=None, link=None):
    label = str(txt)
    missing = {u for u in label if ord(u) not in pdfmetrics.getFont(face).face.charWidths}
    if missing:
        raise ValueError((face, missing, label))
    w = width(label, face, size)
    if maxw and w > maxw+.1:
        raise ValueError(("wide", round(w, 1), maxw, label))
    left = x-w if align == "right" else (x-w*.5 if align == "center" else x)
    if left < 12 or left+w > W-12 or not 14 < y < H-10:
        raise ValueError(("page", label))
    c.setFillColor(rgb(color))
    c.setFont(face, size)
    c.drawString(left, H-y, label)
    if link:
        c.linkURL(link, (left, H-y-3, left+w, H-y+size), relative=0, thickness=0)


def para(y, text, size=10.4, leading=17, x=M, limit=S, color=GREY):
    words = re.findall(r"[A-Za-z0-9_\.\+\-%,/]+|.", text)
    a = ""
    for word in words:
        if a and width(a+word, "C", size) > limit-10 and word not in "。；，、）%”》：":
            t(x, y, a.rstrip(), size, "C", color, maxw=limit+4)
            a = ""
            y += leading
        a = (a+word).lstrip()
    if a:
        t(x, y, a, size, "C", color, maxw=limit+4)
    return y


def title(n, name, headline, sub):
    c.bookmarkPage("section"+str(n))
    c.addOutlineEntry(name+"    "+headline, "section"+str(n))
    box(M, 25, 16, 16, TEAL, 4)
    for a, b in zip(((43, 33), (46, 33), (48, 29), (50, 37)), ((46, 33), (48, 29), (50, 37), (53, 33))):
        line(*a, *b, WHITE, 1.1)
    t(63, 38, "HealthHub", 12, "D")
    t(132, 38, "R3     /     2026.12.31", 8.8, "D", TEAL)
    t(R, 38, f"{n:02d}     {name}", 9.5, "B", TEAL, "right")
    line(M, 53, R, 53)
    t(M, 95, headline, 23, "B", maxw=S)
    t(M, 120, sub, 10.4, "C", GREY, maxw=S)


def footer(n, note, link):
    line(M, 789, R, 789)
    t(M, 808, note, 8.5, "C", TEAL, link=link, maxw=320)
    t(R, 808, f"HEALTHHUB    /    R3          {n:02d}    /    07", 8.2, "D", GREY, "right")
    c.showPage()


def section(y, text, extra=""):
    box(M, y-10, 3, 11, TEAL)
    t(M+10, y, text, 12.6, "B")
    if extra:
        t(R, y, extra, 8.8, "C", GREY, "right")


def table(top, sizes, values, heights=26, marks=None, warning=None, font=9.4):
    if abs(sum(sizes)-S) > .05:
        raise ValueError("layout width")
    for j, row in enumerate(values):
        y = top+j*heights
        mark = j in (marks or ())
        warn = j in (warning or ())
        color = WHITE if j == 0 else (GREEN if mark else (AMBER if warn else INK))
        fill = NAVY if j == 0 else (LIGHT if mark else ("#fff1e2" if warn else (BG if j % 2 else WHITE)))
        box(M, y, S, heights, fill)
        x = M
        for i, (w, v) in enumerate(zip(sizes, row, strict=True)):
            sz = font-.4 if j == 0 else font
            face = "B" if j == 0 or mark or warn else "C"
            t(x+(w-9 if i else 9), y+heights/2+sz*.35, v, sz, face, color,
              "right" if i else "left", maxw=w-14)
            x += w
    end = top+heights*len(values)
    line(M, end, R, end)
    return end


def inset(y, lead, msg, h=67):
    box(M, y, S, h, LIGHT, 6)
    t(M+13, y+20, lead, 10.6, "B", GREEN)
    bottom = para(y+39, msg, 9.6, 15, M+13, S-26, INK)
    if bottom+5 > y+h:
        raise ValueError(("inset", msg))


def legend(x, y, names, colors):
    for i, (label, color) in enumerate(zip(names, colors, strict=True)):
        line(x, y-3, x+16, y-3, color, 1.8, (3, 2) if i else ())
        t(x+22, y, label, 9, "C", GREY)
        x += 39+width(label, "C", 9)


def series(y, h, values, xs, k, xticks, yticks, unit, colors=(TEAL, BLUE)):
    x, w = M+36, S-53
    X = lambda a: x+w*(a-xticks[0])/(xticks[-1]-xticks[0])
    Y = lambda a: y+h-h*(a-yticks[0])/(yticks[-1]-yticks[0])
    t(M, y-15, unit, 8.8, "L", GREY)
    for b in yticks:
        line(x, Y(b), x+w, Y(b))
        t(x-7, Y(b)+2.6, f"{b:g}", 8.4, "L", GREY, "right")
    for a in xticks:
        t(X(a), y+h+15, f"{a:g}", 8.3, "L", GREY, "center")
    for i, (ys, color) in enumerate(zip(values, colors, strict=True)):
        c.setLineWidth(1.45 if not i else 1.3)
        c.setStrokeColor(rgb(color))
        c.setDash([4, 2.5] if i else [])
        p = c.beginPath()
        for j, (xx, yy) in enumerate(zip(xs, ys, strict=True)):
            if not yticks[0] <= yy <= yticks[-1]:
                raise ValueError(("y clipping", yy))
            (p.moveTo if j == 0 else p.lineTo)(X(xx), H-Y(yy))
        c.drawPath(p)
        c.setDash([])
    t(R, y+h+15, k, 8, "L", GREY, "right")


def pulse():
    page = (ROOT/"examples/r3/HealthHub-Pulse-Wave.html").read_bytes()
    if sha256(page).hexdigest() != read("platform/lab.json")["html_sha256"]:
        raise ValueError("invalid page")
    a = json.loads(re.search(rb'<script id="data"[^>]*>(.*?)</script>', page, re.S)[1])["pulses"][2]
    b = base64.b64decode(a["field"]["data"], validate=True)
    if sha256(b).hexdigest() != a["field"]["sha256"] or a["field"]["shape"] != [401, 81, 3]:
        raise ValueError("pressure field")
    return [(p-a["p0"])/133.322387415 for p, q, area in struct.iter_unpack("<ddd", b)]


def palette(p):
    ramp = [(-6, "#375ad6"), (-3, "#1385bc"), (0, "#247e87"), (2, "#5ae1c0"),
            (4, "#e1ec91"), (6, "#ffc660"), (8, "#fb7757")]
    p = min(8., max(-6., p))
    for (a, v), (b, u) in zip(ramp, ramp[1:]):
        if a <= p <= b:
            return Color(*[(x+(p-a)/(b-a)*(y-x)) for x, y in zip(rgb(v).rgb(), rgb(u).rgb())])


def field():
    sample = pulse()
    x, y, w, h = M+49, 194, S-69, 147
    box(M, 145, S, 247, NAVY, 9)
    t(M+16, 169, "高阻负载下的压力波", 11, "B", WHITE)
    t(R-15, 169, "距入口的距离  /  mm", 8.8, "C", SKY, "right")
    c.saveState()
    p = c.beginPath()
    p.rect(x, H-y-h, w, h)
    c.clipPath(p, stroke=0)
    for i in range(401):
        for j in range(81):
            color = palette(sample[i*81+j])
            c.setFillColor(color)
            c.rect(x+w*(i-.5)/400, H-y-h+h*(j-.5)/80, w/400+.18, h/80+.18, stroke=0, fill=1)
    c.restoreState()
    for v in (0, 40, 80):
        t(x-9, y+h-v*h/80+3, v, 8.8, "D", WHITE, "right")
    for v in range(0, 51, 10):
        t(x+w*v/50, y+h+15, v, 8.6, "L", WHITE, "center")
    line(x+w*29/50, y, x+w*29/50, y+h, WHITE, .7, (3, 3))
    dot(x+w*29/50, y+h/2, 3.6, NAVY)
    dot(x+w*29/50, y+h/2, 2.2, WHITE)
    t(x, 379, "相对静压", 8.3, "C", SKY)
    t(x+52, 379, "-6", 8.2, "L", WHITE, "right")
    for j in range(101):
        box(x+58+j, 373, 1.15, 5, palette(-6+14*j/100))
    t(x+165, 379, "+8 mmHg", 8.3, "L", WHITE)
    t(R-14, 379, "时间  /  ms", 8.6, "C", SKY, "right")


def one():
    title(1, "离线实验指南", "脉搏波的延迟来自哪里？", "一根合成弹性管，三种末端负载。改变血管或改变仪器，留下的证据不同。")
    field()
    para(415, "亮色带从入口向出口移动，到达 80 mm 后折返。白点按静息波速标出回波抵达中点的预计时刻。图中每个色格来自实验台的预计算压力场，纵向 81 个位置、横向 401 个时刻。", 10.3)
    section(470, "在 29 ms 暂停", "帧索引 232，距入口 40 mm")
    demo = [["近端阻力与仪器", "压力 mmHg", "实际流量 mL/s", "观测流量 mL/s"]]
    for name, row in zip(("低阻，同步", "匹配，同步", "高阻，同步", "高阻，流量晚 5 ms"),
                         rows("platform/demonstration.csv"), strict=True):
        demo.append([name, *[f"{float(row[k]):.3f}" for k in ("p_mmHg", "Q_mL_s", "Q_observed_mL_s")]])
    table(487, (156, 106, 125, S-387), demo, 25, marks=(4,))
    para(636, "打开 HealthHub-Pulse-Wave.html，点“回波到中点”。切换低阻与高阻，压力回波改变方向。保持高阻，打开流量时钟偏移，仪器会显示 24 ms 时的流量。此时管内压力、流量和面积保持原值。", 10.2)
    inset(701, "怎样使用这份报告", "第 2 页看计算与守恒，第 3 至 4 页看模型和时差，第 5 至 6 页看论文对照。第 7 页给出复算入口。全部案例限公开数值基准或合成研究，不能用于个体诊断。")
    footer(1, "查看中文实验台与研究记录  /  草稿 PR #19", PR)


def equation(x, y, src, size=12.6):
    for token in re.split(r"(_.)", src):
        if not token:
            continue
        sub = token.startswith("_")
        label = token[1:] if sub else token
        fs = size*(.7 if sub else 1)
        t(x, y+(3 if sub else 0), label, fs, "L")
        x += width(label, "L", fs)


def two():
    title(2, "模型与验证", "同一股流量如何连接管段与末梢", "均匀薄弹性壁，亚临界平滑流，管内采用 SI 单位。正流方向从入口指向远端。")
    box(M, 145, S, 159, BG, 7)
    t(M+14, 167, "管内截面平均量", 10.7, "B", TEAL)
    t(338, 167, "三元 Windkessel", 10.7, "B", TEAL)
    line(308, 161, 308, 289, RULE, .8)
    t(56, 199, "∂A/∂t + ∂Q/∂x = 0", 12.8, "L")
    t(56, 225, "∂Q/∂t + ∂(Q²/A)/∂x + (A/ρ) ∂p/∂x = -KQ/A", 11.3, "L", maxw=245)
    equation(56, 251, "p = p_* + 2ρ(c_d)² [√(A/A_d) - 1]")
    t(56, 278, "面积 A、流量 Q、静压 p、摩擦系数 K", 9, "C", GREY)
    equation(338, 199, "p_L = p_c + R_p Q_L")
    equation(338, 225, "C dp_c/dt = Q_L - Q_d")
    equation(338, 251, "Q_d = (p_c - p_v) / R_d")
    t(338, 278, "接口 QL 同时进入储腔，Qd 流出", 9, "C", GREY)
    para(327, "入口只给流量或压力之一。每个时间推进阶段由管端出射特征和近端阻力求得接口流量，再用该流量推进储腔压力。储压反过来改变下一阶段的管端状态。", 10.2)
    para(376, "Ad 和 cd 分别表示舒张面积和波速，p* 是舒张表压。壁律给出 c² = A (dp/dA) / ρ，特征速度为 u ± c。计算用有限体积法、Rusanov 通量和四阶 Runge-Kutta，遇非正面积、失稳或边界失配即停。", 10.2)
    section(440, "检验整个时间窗，也检验窗内每一步", "40 个工况  /  210 个时间窗")
    ledger = read("results/manifest.json")
    m = ledger["max_abs"]
    vals = [["收支误差", "最坏值", "预设上限", "检查方式"]]
    for name, k, why in (("单步", "step", "定位孤立突变"), ("前缀累计", "prefix", "避免正负抵消"),
                         ("窗末", "final", "检查完整时间窗")):
        vals.append([name, f"{m[k+'_rel']:.4g}", "1e-6", why])
    table(459, [105, 126, 95, S-326], vals, 27, marks=[2])
    para(592, f"总储量等于管内容积加 C(pc - pv)。以每窗绝对入流积分为分母，在管、储腔及合计三条收支中取最大值。主批次共 {ledger['total_steps']:,} 步，实际最大 CFL 为 {m['max_cfl']:.4f}。", 10.1)
    para(638, "纯电阻小脉冲的理论回波系数为 -1/3、0、1/2。数值结果依次为 "
         + "、".join(f"{v['observed']:+.6f}" for v in read("results/C.json")["echoes"])+"。页面使用随频率改变响应的三元负载，两者需分开解释。", 10.1)
    inset(701, "采样积分有自己的误差", "上述检查使用实际时间推进通量。只读瞬时端口数据再作梯形积分，即使使用原生端点，最大归一化前缀差仍可达 4.52e-4。稀疏采样更容易漏掉窄峰。")
    footer(2, "查看守恒推导、边界条件与量纲  /  docs/r3/MODEL.md", URL+"/blob/"+NUM+"/docs/r3/MODEL.md")


def three():
    title(3, "模型选择", "均流相同，为什么波形还会不同？", "合成单支长 80 mm，参考半径 3 mm，静息波速 6 m/s。同一入口波形的均流为 7.5 mL/s。")
    d = read("results/C.json")["nonlinear"]
    m = d["C-match"]
    section(156, "同一周期的流量对照", "静态总阻力已匹配")
    legend(285, 187, ["1D 管末流入 RCR", "0D 支路流入"], (TEAL, BLUE))
    samples = rows("results/C-match.csv")
    series(202, 129, [[1e6*float(r[f]) for r in samples] for f in ("out_Q_m3_s", "zero_Q_m3_s")],
           [float(r["t_s"]) for r in samples], "s", (0, .2, .4, .6, .8, 1), (4, 6, 8, 10, 12), "Q  /  mL/s")
    para(375, "0D 没有管内位置坐标。图中用支路流入近似管末流入，未使用静脉侧流出。1D 的管内储量与反射让瞬时流入和流出不同，整周期净储量近零时两者的均值仍相同。", 10.2)
    section(439, "把波形拆成三个频率", "振幅比为 0D 除以 1D，相位为 0D 减 1D")
    vals = [["频率", "流量振幅比", "振幅偏差", "相位差"]]
    for f in ("1", "2", "7"):
        v = m["metrics"]["out_q"]["harmonics"][f]
        vals.append([f+" Hz", f"{v['gain_ratio']:.5f}", f"{100*(v['gain_ratio']-1):+.2f}%", f"{v['phase_deg']:+.3f}°"])
    table(458, (100, 140, 140, S-380), vals, 27, warning=(3,))
    para(590, f"假设原近端阻力已含这段管阻。直接再加管段会把入口均压从 95 抬至 {d['C-raw']['mean_inlet_mmHg']:.4f} mmHg。先按稳态压降扣去管阻后，均压为 {m['mean_inlet_mmHg']:.4f} mmHg，仍不能保证 7 Hz 振幅与相位合格。", 10.2)
    para(637, "独立的静息线性表设增益预算 3%、相位预算 3°。同一原近端阻力 4 mmHg·s/mL，管长 5 mm、1 Hz 时，出口流量可用 0D。频率改为 7 Hz 时，相位差 4.95°，同步条件下已超限。", 10.2)
    inset(701, "先确定要预测的量，再决定模型", "1,260 行判断由空间常微分方程独立复核。允许 ±5 ms 时差后，630 项中 175 项可用、319 项超限、136 项无法区分。表中包括给定的入口流量，不能解释为人群比例。")
    footer(3, "查阅 1,260 行模型适用性表  /  results/decision.csv", LINK+"results/decision.csv")


def four():
    title(4, "时钟与辨识", "同样的 18.333 ms 对应两种波速", "已知入口压力波，匹配负载，无黏、均匀、线性。单点只测得物理传播与设备时差之和。")
    box(M, 144, S, 163, BG, 8)
    t(M+15, 169, "单点观测延迟    τ = x/c + δ", 11.5, "B")
    t(R-15, 169, "到达 80 mm 处", 9.5, "C", GREY, "right")
    for i, (v, a, b) in enumerate(((6, 80/6, 5), (12, 80/12, 5+80/12))):
        y = 186+i*42
        t(M+15, y+18, str(v)+" m/s", 10.5, "D")
        x = M+76
        scale = (S-163)/(a+b)
        for value, bg, fg in ((a, TEAL, WHITE), (b, "#f8ce89", INK)):
            box(x, y, scale*value, 27, bg)
            t(x+scale*value/2, y+17.7, f"{value:.3f}", 10.3, "D", fg, "center")
            x += scale*value
        t(R-14, y+18, f"{a+b:.3f} ms", 10, "D", INK, "right")
    box(M+78, 279, 8, 8, TEAL)
    t(M+93, 286, "传播时间 x/c", 8.8)
    box(M+192, 279, 8, 8, "#f8ce89")
    t(M+207, 286, "公共时差 δ", 8.8)
    para(331, "两种假设会给出相同的整条远端压力曲线。再在 40 mm 处放一个共钟测点，两处到达时间差分别为 6.667 与 3.333 ms。相减消去了公共偏移。若时钟独立，相减后仍有两台仪器的钟差。", 10.2)
    section(395, "改为已知压力，只延后流量", "0D 对照  /  1 Hz")
    clock = rows("results/timing.csv")
    row = next(v for v in clock if v["name"]=="0D-240-0-5")
    para(418, f"取 Rp、Rd 为 4、8 mmHg·s/mL，C 为 0.12 mL/mmHg。流量仪晚 5 ms，强制同步反演使 C 偏高 {float(row['fixed_noiseless_C_pct']):.3f}%。单频残差近零，留出的 7 Hz 预测误差却有 {float(row['fixed_holdout_relative'])*100:.2f}%。", 10.2)
    section(483, "两台仪器放在哪里更有用", "波速也未知，240 Hz，合成噪声")
    data = {v["key"]:v for v in rows("sensors/sensors.csv")}
    vals = [["测量位置", "时差标准差下界", "实算标准差", "7 Hz 误差中位数"]]
    for key, label in (("inlet", "一台入口"), ("duplicate_inlet", "两台同址入口"), ("inlet_terminal", "入口与出口各一台")):
        v = data["240-4-"+key+"-1-0-0"]
        vals.append([label, f"{float(v['bound_ms']):.3f} ms", f"{float(v['lag1_sd_ms']):.3f} ms",
                     f"{float(v['holdout_median'])*100:.2f}%"])
    table(502, (150, 125, 110, S-385), vals, 26, marks=(3,))
    para(633, "每组 512 次，2 Hz 分量为 4 mmHg，时差均为 +5 ms。流量独立白噪声标准差 0.1 mL/s。若两端时钟另差 1 ms，却强制共钟，平均估计波速降至 5.923 m/s。分开估计为 6.007 m/s，时差估计的方差增大。", 10.1)
    inset(701, "先排除数值相位，再反演设备时差", "旧版 0D 每周期 60 步的数值滞后约 1.43 ms。提高到 480 步后约 0.18 ms。采样、网格和时钟要分别变化，低残差不能单独证明同步。")
    footer(4, "查看等价参数族、灵敏度、噪声与预测  /  CLOCKS.md", LINK+"CLOCKS.md")


def five():
    title(5, "基准与误差", "峰时接近理论值，幅度仍可能错得很大", "依据 Boileau 等 2015 年的直管单脉冲与颈总动脉基准。参考 3D 列来自已发表的数值解。")
    a = read("results/A.json")["A-dry"]["matrix"]
    section(156, "A 组  /  10 米无黏直管", "到时相对 L/c，未平移或缩放")
    vals = [["单元数", "两秒内步数", "到时相对差", "峰值损失", "出口峰压 Pa"]]
    for v in a:
        if v["divisor"] == 1:
            vals.append([f"{v['cells']:,}", f"{v['steps']:,}", f"{100*v['travel_error_relative']:+.4f}%",
                         f"{100*v['signed_loss']:.3f}%", f"{v['outlet_peak_Pa']:.4f}"])
    table(173, (84, 101, 108, 103, S-396), vals, 23, warning=[1], marks=[4])
    para(311, "粗网格使波峰大幅衰减，也减弱了有限振幅波本应出现的提前。只按到时选网格，反而会选错。最细网格中点反向压力分量约为入射的 0.02252%。", 10.1)
    section(372, "B 组  /  颈总动脉第九周期", "26 个入流谐波，1,100 个时刻")
    s = rows("results/B-vs-published.csv")
    legend(286, 403, ["本地 1D，+55 ms", "公开 3D 参考列"], (TEAL, BLUE))
    series(417, 106, [[float(r[f]) for r in s] for f in ("1D_dp_kPa", "3D_dp_kPa")],
           [float(r["t_s"]) for r in s], "s", (0, .2, .4, .6, .8, 1, 1.1), (-.1, .1, .3, .5, .7), "Δp  /  kPa")
    b = read("results/B.json")["primary"]
    vals = [["观测量", "RMS", "本地上限", "正文概括", "按正文判定"]]
    for k, label, limit, strict in [("p", "中点压力", 1, 1), ("q", "中点流量", 1, 1),
                                  ("dr", "中点半径变化", 1.25, 1), ("dp", "全管压降", 5, 5)]:
        v = b[k]["RMS"]
        vals.append([label, f"{v:.4f}%", f"{limit}%", f"{strict}%", "通过" if v < strict else "未通过"])
    table(560, (135, 98, 93, 92, S-418), vals, 22, warning=[3])
    inset(695, "预先登记与文献要求分开判断", "表 IV 自身含 1.07% 的半径项，故计算前已另列本地上限。正文 1% 未过。压降 RMS 虽合格，最大逐点差仍达参考峰值的 15.49%。本例不能替代肾动脉实测。", 74)
    footer(5, "原文与公式  /  Boileau et al. 2015    DOI 10.1002/cnm.2732", PAPER)


def six():
    title(6, "档案核对", "同一张表，改变取样周期会怎样？", "探索性复核。取作者原始数表，分别比较时间戳、行号、周期与是否跨周期取样。")
    section(158, "表 IV  /  每个数的差不得超过 0.005 个百分点", "每种方案 16 项，共 96 项")
    record = rows("windows/slices.csv")
    data = []
    for method, earlier, delay, label in (("timestamp", 0, 0, "第九周期，8.800 s"),
            ("timestamp", 0, 56, "第九周期，8.856 s"),
            ("row", 0, 56, "第九周期，+56 行"),
            ("timestamp", 1, 56, "第八周期，7.756 s"),
            ("row", 1, 56, "第八周期，+56 行")):
        r, = [i for i in record if i["benchmark"]=="carotid" and i["mode"]=="contiguous"
              and (i["method"], int(i["cycles_back"]), int(i["offset_ms"]))==(method, earlier, delay)]
        data.append((label, int(r["within_half_digit"])))
    for j, (label, score) in enumerate(data):
        at = 194+28*j
        t(M, at, label, 9.5, "B" if j==4 else "C", GREEN if j==4 else INK)
        box(M+150, at-8, 303, 9, "#e8eeee", 2)
        box(M+150, at-8, 303*score/96, 9, TEAL if j==4 else "#74a6b1", 2)
        t(R, at, f"{score} / 96", 10, "D", GREEN if j==4 else INK, "right")
    para(345, "DCG 第一行从 1 ms 起，另五种格式从 0 ms 起。以第八周期 +56 行取连续 1,100 行，DCG 从 7.757 s 开始，其余从 7.756 s 开始。全部落在印刷舍入范围内。固定一周期循环取样也成立。", 10.15)
    section(414, "第九周期仍有四项超出舍入区间", "均为 FVM 格式，单位 %")
    v = rows("windows/values.csv")
    vals = [["指标", "印刷值", "第九周期", "第八周期"]]
    for key, metric, label in [("p", "SYS", "压力峰值误差"), ("q", "DIAS", "流量谷值误差"),
                                ("dr", "DIAS", "半径变化谷值误差"), ("dp", "MAX", "压降最大点差")]:
        selected = {r["cycles_back"]:r for r in v if r["benchmark"] == "carotid" and r["scheme"] == "FVM"
                    and r["quantity"] == key and r["metric"] == metric and r["method"] == "row"
                    and r["offset_ms"] == "56" and r["mode"] == "contiguous"}
        vals.append([label, f"{float(selected['0']['printed_pct']):.2f}",
                     *[f"{float(selected[z]['computed_pct']):.6f}" for z in ("0", "1")]])
    table(431, (169, 95, 124, S-388), vals, 24)
    para(575, "第九周期这四项的差异，无法仅以原始档案字符串的末位舍入解释。两条算法复核了 4,256 个有效指标和 22 个不足整段的组合，舍入判定相同。数据兼容某种取法，不能证明作者实际采用了它。", 10.1)
    para(637, "胸主动脉表 VI 的补充结果仍为 91/96。固定早一周期、+57 行，满足全部 24 个 RMS 的共同分母区间约为 [954.3721, 954.3881]，没有整数。保留原式的 955 个时刻，不用替代分母。", 10.1)
    inset(701, "对本地结果的影响", "这项复算核对的是已发表的 1D 数表与 3D 数表。第 5 页仍使用本地求解的第九周期，遵循入流文件的 +55 ms 说明。没有用其他周期或平移后的结果替换。")
    footer(6, "原始数表  /  Wiley Figshare v1    DOI 10.6084/m9.figshare.1586944.v1", TABLE)


def seven():
    title(7, "工程复核", "能复算到哪一步，还有什么未解决", "Windows x64  /  CPython 3.12.14  /  Ryzen 9 8945HX  /  5 个 CPU 工作进程")
    section(158, "检查按范围分列", "不同环境和嵌套套件不累加")
    records = [["范围", "通过", "失败", "跳过"]]
    for name, label in (("tests", "完整环境，VTK 9.5.2"), ("full931", "第二环境，VTK 9.3.1"),
                        ("minimal", "最小 Python 环境，-S")):
        r = read("evidence/"+name+".json")
        records.append([label, r["passed"], len(r["failed"]), len(r["skipped"])])
    for name, label in (("browser", "Chrome 断网浏览器"), ("edge", "Edge 断网浏览器")):
        r = read("platform/"+name+".json")
        if r["status"] != "PASS" or r["errors"] or r["external_requests"]:
            raise ValueError("browser")
        records.append([label, len(r["tests"]), 0, 0])
    checks = read("results/checks.json")
    for key, label in (("local", "本地登记的数值检查"), ("carotid_printed", "颈总动脉正文 RMS 口径")):
        passed = sum(v is True for v in checks[key].values())
        records.append([label, passed, len(checks[key])-passed, 0])
    table(175, (253, 87, 87, S-427), records, 22, warning=[7])
    para(376, "正向四节点单元的 MeanRatio 在 VTK 9.3.1 为 Q，在 9.5.2 为 Q 的 3/2 次幂。用两个非正则样本识别约定，核验 214,272 个四面体。原阈值不变。旧图谱四对侧别冲突仍保留失败标记。", 10)
    section(431, "公开证据与限制")
    para(454, "零流静息漂移和边界求根超限已修正。第三方求解器某个构建的主元分解失败可重复触发，其他构建的成功另列。双仪器带噪研究有 1 次优化启动超限，19,456 组均有可用解，1,474 组触边。", 10)
    para(509, "云端草稿 #20、#21 分别复跑 148、162 项，R5 计划分支 167 项。缺少实际资产或阶段时，完整验收拒绝通过。几何人工复核和本地实现的外部签署仍待完成。", 10)
    section(564, "在研究分支的根目录重算", "Windows  /  Python 3.12、Node、Chrome、Git")
    box(M, 581, S, 48, NAVY, 6)
    t(M+13, 610, "python reports/codex/r3/review.py --out build/my-r3 --workers 5", 10.5, "K", WHITE, maxw=S-20)
    t(M, 653, "数值及页面", 9.1, "B", GREY)
    t(M+74, 653, NUM, 9.4, "K", TEAL, link=URL+"/commit/"+NUM)
    t(M, 674, "扩展核验", 9.1, "B", GREY)
    t(M+74, 674, AUDIT, 9.4, "K", TEAL, link=URL+"/commit/"+AUDIT)
    line(M, 692, R, 692)
    for i, (name, link) in enumerate((("完整报告", LINK+"README.md"), ("失败记录", LINK+"failures/README.md"),
            ("复算说明", LINK+"REPRODUCE.md"), ("独立复核交接", URL+"/blob/codex/healthhub-r3/docs/r3/HANDOFF.md"))):
        t(M+i*132, 715, name+"  /", 10, "B", TEAL, link=link)
    para(744, "建议先做共钟两点盲测、分离设备延迟与采样带宽，再用独立材料确认时间约定。当前没有患者数据、临床验证或三维速度场。草稿不改变正式版资产。", 9.5, 15)
    footer(7, "GitHub  /  liuyn138-glitch/Ultimate-Human-anatomy    PR #19", PR)


def generate(path):
    global c
    init_fonts()
    os.environ["SOURCE_DATE_EPOCH"] = "1798723797"  # commit time of the audit program
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as stream:
        c = Canvas(stream, pagesize=A4, invariant=1, pageCompression=1)
        c.setTitle("HealthHub R3 | 脉搏波的延迟来自哪里")
        c.setAuthor("HealthHub Codex")
        c.setSubject("单支动脉波传播、时钟与模型辨识的可复算合成实验")
        c.setCreator("HealthHub R3 field guide")
        for page in (one, two, three, four, five, six, seven):
            page()
        c.save()
    print(path.name, path.stat().st_size, sha256(path.read_bytes()).hexdigest())


if __name__ == "__main__":
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument("--out", required=True, type=Path)
    generate(args.parse_args().out)
