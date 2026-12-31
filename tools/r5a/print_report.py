"""Typeset the frozen Chinese research brief using synthetic traces and vetted scalars."""
import argparse
from datetime import datetime, timezone
from io import BytesIO
import math
import os
from pathlib import Path
import re

from fontTools import subset
from fontTools.ttLib import TTFont as Face
from fontTools.varLib.instancer import instantiateVariableFont
from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

from hh.r5a import require, strict_load
from .lab import DATA, reviewed

W, H = A4
X = 43
R = W-X
SPAN = R-X
INK, DARK = "#162f40", "#0e3440"
TEAL, GREEN, PALE = "#00695e", "#27bca1", "#e4f4ef"
BLUE, GRAY, LINE = "#265583", "#496575", "#d7e5e8"
ORANGE, WARN, PAPER = "#af461b", "#fff1e7", "#f2f6f8"
FONT = "R5Sans"
BOLD = "R5Bold"


def fonts(font_path):
    from . import report_pages
    text = "".join(Path(p).read_text(encoding="utf8") for p in (__file__, report_pages.__file__))
    glyphs = set(range(32, 127)) | {ord(c) for c in text if ord(c) > 127}
    raw = Face(font_path, recalcTimestamp=False)
    require("glyf" in raw and "fvar" in raw, "supply NotoSansSC-VF.ttf")
    available = set(raw.getBestCmap())
    require(not glyphs-available, "unavailable glyphs "+repr([chr(k) for k in glyphs-available]))
    sub = subset.Subsetter()
    sub.populate(unicodes=glyphs)
    sub.subset(raw)
    for family, weight in ((FONT, 400), (BOLD, 700)):
        face = instantiateVariableFont(raw, {"wght": weight}, inplace=False)
        for record in face["name"].names:
            if record.nameID in (1, 4, 6):
                record.string = family.encode(record.getEncoding())
        buf = BytesIO()
        face.save(buf)
        buf.seek(0)
        pdfmetrics.registerFont(TTFont(family, buf))


def width(s, size, typ=FONT):
    return pdfmetrics.stringWidth(str(s), typ, size)


def pct(v):
    return f"{100*v:.2f}%"


class Book:
    def __init__(self, out):
        self.c = Canvas(out, pagesize=A4, invariant=1, pageCompression=1, lang="zh-CN", initialFontName=FONT)
        self.c.setTitle("HealthHub R5A | 逐搏流量预测的证据与边界")
        self.c.setAuthor("HealthHub | Ultimate Human anatomy")
        self.c.setCreator("HealthHub R5A")
        self.c.setSubject("条件重建、反例与独立数值核对")
        self.page = 0
        self.boxes = []

    def rect(self, x, y, w, h, color, rad=0):
        self.c.setFillColor(HexColor(color))
        self.c.roundRect(x, H-y-h, w, h, rad, fill=1, stroke=0)

    def stroke(self, data, col=LINE, weight=1, dash=None):
        self.c.setStrokeColor(HexColor(col))
        self.c.setLineWidth(weight)
        self.c.setLineCap(1)
        self.c.setDash(dash or [])
        p = self.c.beginPath()
        for i, (x, y) in enumerate(data):
            (p.lineTo if i else p.moveTo)(x, H-y)
        self.c.drawPath(p, stroke=1, fill=0)
        self.c.setDash([])

    def text(self, x, y, s, size=10.5, color=INK, font=FONT, right=False, maxw=None):
        s = str(s)
        w = width(s, size, font)
        if maxw is not None:
            require(w <= maxw+.2, f"{self.page} too wide {s} ({w:.2f} > {maxw})")
        left = x-w if right else x
        require(0 <= left and left+w <= W and size <= y < H, "outside page "+s)
        # Detect colliding lines and cells before making a PDF.
        box = (left, y-size*.79, left+w, y+size*.14)
        for prev, title in self.boxes:
            if min(box[2], prev[2])-max(box[0], prev[0]) > .7 and \
                    min(box[3], prev[3])-max(box[1], prev[1]) > .7:
                raise ValueError(f"page {self.page}: {title} / {s}")
        self.boxes.append((box, s))
        self.c.setFillColor(HexColor(color))
        self.c.setFont(font, size)
        self.c.drawString(left, H-y, s)

    def para(self, y, text, x=X, w=SPAN, size=10.6, color=INK, lead=18, font=FONT):
        line = ""
        for token in re.findall(r"[a-zA-Z0-9.‰%/+_-]+|.", text):
            closing = token in "）。、，！？】》"
            if width(line+token, size, font) > w-(0 if closing else size) and line:
                self.text(x, y, line.rstrip(), size, color, font)
                y += lead
                line = ""
            if token != " " or line:
                line += token
        self.text(x, y, line.rstrip(), size, color, font)
        return y+lead

    def table(self, y, headings, rows, weights, selected=(), h=27, size=10, x=X, w=SPAN):
        widths = [k*w/sum(weights) for k in weights]
        for i, row in enumerate([headings, *rows]):
            active = i-1 in selected
            self.rect(x, y, w, h, DARK if i == 0 else PALE if active else PAPER if i%2 == 0 else "#ffffff")
            start = x
            for j, (label, col) in enumerate(zip(row, widths, strict=True)):
                font = BOLD if (active or i == 0) else FONT
                fs = size-.4 if i == 0 else size
                color = "#ffffff" if i == 0 else TEAL if active else INK
                self.text(start+8 if not j else start+col-8, y+.5*h+fs*.36, label,
                          fs, color, font, j > 0, col-15)
                start += col
            y += h
        self.stroke([(x, y), (x+w, y)])
        return y

    def head(self, subject, title, deck):
        if self.page:
            self.c.showPage()
        self.page += 1
        self.boxes = []
        self.text(X, 36, "HealthHub", 14, TEAL, BOLD)
        self.text(X+86, 36, "R5A", 10, GRAY, BOLD)
        self.text(R, 35, subject, 9.5, GRAY, BOLD, True)
        self.stroke([(X, 48), (R, 48)])
        self.stroke([(X, 792), (R, 792)])
        self.text(X, 811, "Ultimate Human anatomy     /     2026-12-31 UTC     /     候选协议，待审", 8.4, GRAY)
        self.text(R, 811, f"{self.page:02d}    /    09", 9, TEAL, BOLD, True)
        self.c.bookmarkPage("p"+str(self.page))
        self.c.addOutlineEntry(title, "p"+str(self.page))
        self.text(X, 96, title, 23, INK, BOLD, maxw=SPAN)
        last = self.para(123, deck, color=GRAY)
        require(last < 166, "long page heading")

    def h2(self, y, title):
        self.rect(X, y-12, 3, 14, TEAL)
        self.text(X+11, y, title, 13, INK, BOLD)

    def box(self, y, title, text, warn=False, h=94):
        self.rect(X, y, SPAN, h, WARN if warn else PALE, 7)
        self.text(X+15, y+24, title, 11.5, ORANGE if warn else TEAL, BOLD)
        end = self.para(y+46, text, x=X+15, w=SPAN-29, lead=16.4, size=10.1)
        require(end < y+h+9, f"box {self.page} overflow")

    def equation(self, y, lines):
        self.rect(X, y, SPAN, 22*len(lines)+16, PAPER, 6)
        for i, text in enumerate(lines):
            self.text(X+16, y+21+22*i, text, 11.6, TEAL, BOLD, maxw=SPAN-28)

    def source(self, caption):
        self.text(X, 774, caption, 8.2, GRAY, maxw=SPAN)

    def finish(self):
        require(self.page == 9, "wrong number of report pages")
        self.c.save()


def synthetic_trace(b, fixture, y):
    a = fixture["cases"]["high"]
    channel = "column 3"
    coeffs = a["Q"][channel][100]
    fit = a["fit"][channel]
    template = fit["template"]
    pressure = a["P"][100]
    model = [(pressure[0][0]/fit["R"], 0.)]
    for p, h in zip(pressure[1:], fit["H"]["RCR"], strict=True):
        z = complex(*p)*complex(*h)
        model.append((z.real, z.imag))
    period = a["period_s"]*1000
    def sample(vector, j):
        return sum(r*math.cos(2*math.pi*k*j/period)-im*math.sin(2*math.pi*k*j/period)
                   for k, (r, im) in enumerate(vector))
    left, right = X+36, R-12
    tx = lambda j: left+(right-left)*j/period
    ty = lambda v: y+117-80*(v-.6)
    for v in (.75, 1.25, 1.75, 2.):
        b.stroke([(left, ty(v)), (right, ty(v))])
        b.text(left-6, ty(v)+3, f"{v:.2f}", 8, GRAY, right=True)
    for j in (0, 50, 100, 150, 200, 250, 310):
        b.text(tx(j)-width(str(j), 8)/2, y+133, j, 8, GRAY)
    for v, delta, color, weight, dash in [(template, 0, GRAY, 1.2, [1, 3]), (coeffs, 8, BLUE, 2, []),
                                          (model, 0, ORANGE, 1.7, [5, 3])]:
        b.stroke([(tx(j), ty(sample(v, j-delta))) for j in range(311)], color, weight, dash)
    for j, (title, col, dash) in enumerate([("目标晚 8 ms", BLUE, []), ("锁定模型", ORANGE, [5, 3]),
                                             ("训练模板", GRAY, [1, 3])]):
        x = X+38+115*j
        b.stroke([(x, y-19), (x+20, y-19)], col, 2, dash)
        b.text(x+26, y-16, title, 9.3, col, BOLD)
    b.text(R, y-16, "mL/s     /     ms", 9, GRAY, right=True)


def main():
    from .report_pages import compose
    cli = argparse.ArgumentParser()
    cli.add_argument("--font", type=Path, required=True)
    cli.add_argument("--out", type=Path, required=True)
    args = cli.parse_args()
    # Stable publication date, no author account or local clock in the metadata.
    os.environ["SOURCE_DATE_EPOCH"] = str(int(datetime(2026, 12, 31, tzinfo=timezone.utc).timestamp()))
    fonts(args.font)
    buffer = BytesIO()
    book = Book(buffer)
    receipt = strict_load((DATA.parent/"evidence/final-replay.json").read_bytes())
    suite = strict_load((DATA.parent/"evidence/final-suite.json").read_bytes())
    require(receipt["checkout"] == suite["checkout"] and receipt["receipt"]["complete"], "inconsistent versions")
    compose(book, synthetic_trace, pct, reviewed("fixtures", "synthetic"),
            reviewed("synthetic", "synthetic"), reviewed("ambiguity", "synthetic"),
            reviewed("development", "development"), reviewed("development-metrics", "development"),
            suite, reviewed("phase-control", "synthetic"), len(receipt["receipt"]["identical"]))
    book.finish()
    with args.out.open("xb") as fp:
        fp.write(buffer.getvalue())


if __name__ == "__main__":
    main()
