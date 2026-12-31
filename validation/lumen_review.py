"""Offline page on which a person checks side, connection and outline of every vessel of R4.

    python validation/lumen_review.py --ct build/claude/ct --courses build/claude/r4-01/courses.json --out r4_review.html

The page needs no network. Answers stay in the browser until they are exported.
The program never fills in an answer. Needs NumPy and SciPy.
"""

from __future__ import annotations

import argparse
import base64
import html
import json
import math
import struct
import sys
import zlib
from pathlib import Path

import numpy as np

from lumen import Volume, frame

NAMES = {"right": "右肾动脉", "left": "左肾动脉", "left accessory": "左侧副肾动脉"}
QUESTIONS = (("artery", "红线所在的是肾动脉，不是静脉或其他分支"), ("side", "左右标注正确"), ("origin", "起点在腹主动脉"),
             ("end", "终点在第一次分支之前"), ("outline", "截面上的轮廓贴合管腔"), ("missing", "同侧没有遗漏的肾动脉"))


def png(gray: np.ndarray) -> str:
    """8-bit greyscale PNG as a data address."""
    h, w = gray.shape
    chunk = lambda kind, body: struct.pack(">I", len(body)) + kind + body + struct.pack(">I", zlib.crc32(kind + body))
    rows = np.concatenate([np.zeros((h, 1), np.uint8), gray], axis=1).tobytes()
    data = b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", w, h, 8, 0, 0, 0, 0)) + chunk(b"IDAT", zlib.compress(rows, 9)) + chunk(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(data).decode()


def gray(image: np.ndarray, blood: float) -> np.ndarray:
    """Window from fat to a little above blood, 64 levels."""
    return (np.clip((image + 120) / (blood * 1.25 + 120), 0, 1) * 63).astype(np.uint8) * 4


def picture(image: np.ndarray, blood: float, width: float, overlay: str, label: str) -> str:
    h, w = image.shape
    height = width * h / w
    return (f'<figure><svg viewBox="0 0 {w} {h}" width="{width:.0f}" height="{height:.0f}" role="img" aria-label="{html.escape(label)}">'
            f'<image href="{png(gray(image, blood))}" width="{w}" height="{h}" preserveAspectRatio="none"/><g class="mark">{overlay}</g></svg><figcaption>{html.escape(label)}</figcaption></figure>')


def line(points: np.ndarray, extra: str = "") -> str:
    return f'<polyline points="{" ".join(f"{x:.1f},{y:.1f}" for x, y in points)}" fill="none" {extra}/>'


def card(v: Volume, case: str, vessel: dict) -> str:
    main = vessel["main"]
    rows, blood = main["rows"][main["first"]:main["last"]], main["blood"]
    path = np.array([r["position"] for r in main["rows"]])
    p = np.array([r["position"] for r in rows])
    step = 0.6

    # Projection from the front: the patient's right is on the left of the picture.
    low, high = path.min(0) - [22, 0, 22], path.max(0) + [22, 0, 22]
    z, x = np.arange(high[0], low[0], -step), np.arange(low[2], high[2], step)
    y = np.arange(path[:, 1].min() - 5, path[:, 1].max() + 5, 0.8)
    grid = np.stack(np.meshgrid(z, y, x, indexing="ij"), axis=-1)
    front = v.at(grid).max(1)
    dots = np.stack([(p[:, 2] - low[2]) / step, (high[0] - p[:, 0]) / step], axis=1)
    images = [picture(front, blood, 430, line(dots, 'class="path"'), "从前方看的最大值投影，画面左侧为人体右侧")]

    # Straightened vessel in two perpendicular directions.
    tangent = np.gradient(path, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    across = np.arange(-10, 10.01, 0.4)
    radius = np.array([r["fit"] for r in rows])
    for k, name in enumerate(("垂直方向", "水平方向")):
        lines = np.array([v.at(q + across[:, None] * frame(t)[k]) for q, t in zip(path, tangent)])
        fine = np.repeat(lines.T, 3, axis=1)
        s = 3 * (np.arange(len(rows)) + main["first"]) + 1.5
        marks = "".join(line(np.stack([s, (sign * radius + 10) / 0.4 + 0.5], axis=1), 'class="path"') for sign in (-1, 1))
        images.append(picture(fine, blood, 430 * fine.shape[1] / 180, marks, f"拉直的血管，{name}，左端为主动脉"))

    for share in (0.15, 0.5, 0.85):
        i = int(share * (len(rows) - 1))
        a, b = frame(tangent[i + main["first"]])
        g = np.arange(-9, 9.01, 0.4)
        image = v.at(p[i] + g[:, None, None] * a + g[None, :, None] * b)
        middle = len(g) / 2
        r = rows[i]
        ring = f'<circle cx="{middle:.2f}" cy="{middle:.2f}" r="{r["fit"] / 0.4:.2f}" class="path" fill="none"/>'
        images.append(picture(image, blood, 150, ring, f"距起点 {i} mm，半径 {r['fit']:.2f} mm"))

    key = f"{case}|{vessel['vessel']}"
    asks = "".join(f'<div class="ask"><span>{html.escape(text)}</span>' + "".join(f'<label><input type="radio" name="{html.escape(key)}|{code}" value="{value}">{word}</label>' for value, word in (("yes", "是"), ("no", "否"), ("unsure", "不确定"))) + "</div>" for code, text in QUESTIONS)
    return (f'<section><h2>{html.escape(case)} · {NAMES[vessel["vessel"]]}</h2><p>主干 {len(rows)} mm，平均半径 {radius.mean():.2f} mm</p><div class="row">{"".join(images[:3])}</div>'
            f'<div class="row">{"".join(images[3:])}<div class="asks">{asks}<label class="note">备注 <input type="text" data-note="{html.escape(key)}"></label></div></div></section>')


PAGE = """<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><title>R4 肾动脉管腔人工复核单</title>
<style>
body{font:15px/1.6 "PingFang SC","Microsoft YaHei","Noto Sans CJK SC",sans-serif;color:#16252b;background:#fff;margin:0 auto;max-width:1240px;padding:20px}
h1{font-size:22px;margin:0 0 6px}h2{font-size:17px;margin:0}section{border-top:1px solid #cfd8da;padding:16px 0}p{margin:2px 0 10px;color:#40535b}
.row{display:flex;flex-wrap:wrap;gap:14px;align-items:flex-start;margin-bottom:10px}figure{margin:0}figcaption{font-size:12.5px;color:#40535b}svg{display:block;background:#000;max-width:100%;height:auto}
li{overflow-wrap:anywhere}
.path{stroke:#ff5a36;stroke-width:1.1;vector-effect:non-scaling-stroke}body.bare .mark{display:none}
.asks{flex:1;min-width:min(300px,100%)}.ask{display:flex;flex-wrap:wrap;gap:4px 14px;padding:3px 0;border-bottom:1px solid #edf0f1}.ask span{flex:1;min-width:210px}label{white-space:nowrap}.note input{width:70%}
.bar{position:sticky;top:0;background:#fff;padding:10px 0;border-bottom:1px solid #cfd8da;display:flex;flex-wrap:wrap;gap:12px;align-items:center;z-index:2}
button{font:inherit;padding:5px 14px;border:1px solid #16252b;background:#fff;border-radius:6px;cursor:pointer}button:focus-visible,input:focus-visible{outline:3px solid #257de0;outline-offset:1px}
</style></head><body>
<h1>R4 肾动脉管腔人工复核单</h1>
<p>图像为公开、去标识的 CT，来自 NCI Imaging Data Commons。红线由程序画出，尚未经人确认。请逐条判断。答案只保存在本页，导出后才会成为文件。复核结果只用于检验算法，不用于诊疗。</p>
<div class="bar"><label>复核人代号 <input id="who" type="text" size="10" autocomplete="off"></label><label><input id="marks" type="checkbox" checked> 显示红线</label><span id="count" role="status"></span><button id="save" type="button">导出结果</button></div>
CARDS
<h2>图像来源与许可</h2><ul>SOURCES</ul>
<script>
const radios=[...document.querySelectorAll('input[type=radio]')],total=new Set(radios.map(r=>r.name)).size,count=document.getElementById('count');
const answered=()=>radios.filter(r=>r.checked);
const show=()=>{count.textContent=`已回答 ${answered().length} / ${total}`};
document.addEventListener('change',show);show();
document.getElementById('marks').addEventListener('change',e=>document.body.classList.toggle('bare',!e.target.checked));
document.getElementById('save').addEventListener('click',()=>{
 const answers={};for(const r of answered()){const [c,v,q]=r.name.split('|');((answers[c]??={})[v]??={})[q]=r.value}
 for(const n of document.querySelectorAll('[data-note]'))if(n.value){const [c,v]=n.dataset.note.split('|');((answers[c]??={})[v]??={}).note=n.value}
 const data={schema:'healthhub.claude.lumen-review.v1',input:'DIGEST',reviewer:document.getElementById('who').value,complete:answered().length===total,answers};
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,1)],{type:'application/json'}));a.download='r4-review.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)});
</script></body></html>
"""


def build(folder: Path, people: list[dict], manifest: dict, digest: str) -> str:
    cards, sources = [], []
    known = {c["patient"]: c for c in manifest["cases"]}
    for person in people:
        name, case = person["case"], known[person["case"]]
        v = Volume.load(folder / f"{name}_arterial.npy")
        cards += [card(v, name, vessel) for vessel in person["vessels"]]
        sources.append(f'<li>{html.escape(name)}，{html.escape(case["collection"])}，{html.escape(case["license"])}，doi:{html.escape(case["doi"])}，序列 {html.escape(case["arterial"]["series_uid"])}</li>')
    return PAGE.replace("CARDS", "\n".join(cards)).replace("SOURCES", "\n".join(sources)).replace("DIGEST", digest)


def main(argv: list[str] | None = None) -> int:
    from dataset import sha256
    from lumen_study import MANIFEST

    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    for name in ("--ct", "--courses", "--out"):
        parser.add_argument(name, type=Path, required=True)
    args = parser.parse_args(argv)
    if not args.courses.is_file():
        print("BLOCKED_ASSET: courses.json not found", file=sys.stderr)
        return 3
    people = json.loads(args.courses.read_text(encoding="utf-8"))
    args.out.write_text(build(args.ct, people, MANIFEST, sha256(args.courses)), encoding="utf-8")
    print(f"{args.out} {args.out.stat().st_size / 1e6:.1f} MB")
    return 0


if __name__ == "__main__":
    sys.exit(main())
