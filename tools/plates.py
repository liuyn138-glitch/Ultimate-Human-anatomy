"""Typeset verified Workbench projections, a flow timeline and the 30-frame WebP."""
import argparse
import json
import os
import sys
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont, __version__

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.atlas import CREDIT, sha, write_json
from hh.experiments import flow_color, validate_wave, discrete_step
from healthhub import new_folder

PAPER = "#F5F7F5"
INK = "#112F3F"
SOFT = "#425E69"
TEAL = "#006E71"
RULE = "#B6CACB"
RUST = "#B34432"
BLUE = "#245B91"
FONTS = Path(os.environ.get("WINDIR", "C:/Windows"))/"Fonts"


@lru_cache(None)
def font(n, bold):
    filename = os.environ.get("HH_FONT_BOLD" if bold else "HH_FONT")
    return ImageFont.truetype(filename or str(FONTS/("msyhbd.ttc" if bold else "msyh.ttc")), n)


def label(draw, x, y, msg, size=26, color=INK, bold=False, align="lm"):
    draw.text((x,y), msg, font=font(size,bold), fill=color, anchor=align)


def base(w, h, title, subtitle, no):
    page = Image.new("RGB", (w,h), PAPER)
    d = ImageDraw.Draw(page)
    d.rectangle((0,0,w,10),TEAL)
    label(d,55,52,"HEALTHHUB    /    0.1     +     ULTIMATE HUMAN ANATOMY",21,TEAL,True)
    label(d,w-55,52,no,21,TEAL,True,"rm")
    label(d,52,117,title,47,INK,True)
    label(d,55,179,subtitle,24,SOFT)
    d.line((55,219,w-55,219),RULE,2)
    d.line((55,h-80,w-55,h-80),RULE,2)
    label(d,55,h-46,CREDIT,16,SOFT)
    label(d,w-55,h-46,"IS-A 4.0    /    BLENDER 5.3.1",16,SOFT,False,"rm")
    return page, d


def panel(page, src, box):
    x,y,w,h = box
    im = Image.open(src).convert("RGBA")
    im.thumbnail((w,h), Image.Resampling.LANCZOS)
    pos = (x+(w-im.width)//2, y+(h-im.height)//2)
    page.paste(im,pos,im)
    return im.width, im.height


def scale(d,x,y,pixels,mm):
    d.line((x,y,x+pixels,y),INK,4)
    for a in (x,x+pixels):
        d.line((a,y-6,a,y+6),INK,3)
    label(d,x+pixels+12,y,f"{mm} mm",18,SOFT)


def orientation(d,x,y,w,back=False):
    for i,t in enumerate(["左 L","右 R"] if back else ["右 R","左 L"]):
        label(d,x+w*(.10+.80*i),y,t,23,TEAL,True,"mm")


def body(out, folder):
    raw = out/"raw_views"
    groups = json.loads((out/"body_build.json").read_text())["groups"]
    info = {"front":("正面","前方观察"),"back":("背面","后方观察"),
            "skeleton":("骨骼与软骨","Skeletal"),"muscle":("肌肉与肌腱","Muscle"),
            "arteries":("动脉","Arterial"),"veins":("静脉","Venous"),
            "neural":("神经","Neural"),"organs":("内脏","Viscera")}
    for i,(a,b,title,desc) in enumerate([
        ("front","back","全身参考图谱","表层 4 件已隐藏，保留内部结构。左右标记遵循人体自身方向。"),
        ("skeleton","muscle","骨骼与肌肉","分层正投影，左右两图使用同一尺度。肌腱归入肌肉层。"),
        ("arteries","veins","全身血管","静态结构色。红色表示动脉，蓝色表示静脉。细小分支受原图谱分辨率限制。"),
        ("neural","organs","神经与内脏","两图比例不同。该版神经层集中在头部，未覆盖全身末梢。")]):
        page,d = base(1600,2070,title,desc,f"ATLAS    /    0{i+1}")
        d.line((800,251,800,1932),RULE,2)
        for j,key in enumerate([a,b]):
            cx = 420+760*j
            name,group = info[key]
            label(d,cx,278,name,34,INK,True,"mm")
            sub = f"{groups[group]} 个网格" if group in groups else group+"  ·  2,230 个网格"
            label(d,cx,328,sub,21,SOFT,False,"mm")
            orientation(d,cx-333,375,666,key=="back")
            _,height = panel(page,raw/(key+".png"),(cx-343,405,686,1480))
            mm = 20 if key=="neural" else 100
            span = {"neural":204,"organs":920}.get(key,1790)
            scale(d,cx-302,1930,round(height*mm/span),mm)
        page.save(folder/(["body","locomotor","vascular","systems"][i]+".png"))
    for name in ("front","back"):
        page,d = base(1130,2250,"全身图谱  /  "+info[name][0],
                      "静态结构色，隐藏皮肤与毛发。标记为人体自身左右。","ATLAS    /    01")
        orientation(d,114,292,902,name=="back")
        _,height = panel(page,raw/(name+".png"),(140,250,850,1860))
        scale(d,96,2110,round(height*100/1790),100)
        page.save(folder/(name+".png"))


def kidneys(out, folder):
    raw = out/"raw_views"
    page,d = base(1800,1360,"双肾与肾门血管","前方观察   ·   静态结构色   ·   8 个解剖概念，11 个原始网格","ATLAS    /    05")
    panel(page, raw/"region.png", (56,244,818,982))
    orientation(d,66,314,798)
    scale(d,103,1208,round(982*20/264),20)
    d.line((878,254,878,1230),RULE,2)
    label(d,938,299,"去除双肾后的血管分支",32,INK,True)
    label(d,938,354,"同一坐标系，局部放大。上下端按视野裁切。",22,SOFT)
    panel(page,raw/"vessels.png",(912,402,845,567))
    for i,(color,t) in enumerate([(RUST,"腹主动脉与双侧肾动脉"),(BLUE,"下腔静脉与双侧肾静脉")]):
        y=1038+i*57
        d.rectangle((945,y-9,978,y+9),color)
        label(d,1000,y,t,25,INK,True)
    label(d,942,1170,"左、右肾静脉各由两个网格表示。",22,SOFT)
    label(d,942,1212,"网格间的开口和相邻位置无法证明血流连通。",22,SOFT)
    page.save(folder/"renal.png")


def srgb(u):
    return round(255*(12.92*u if u<=.0031308 else 1.055*u**(1/2.4)-.055))


def flow(out, folder):
    wave = validate_wave(out)
    frames = []
    for f in range(1,31):
        step = discrete_step(f,len(wave["L"]))
        page,d = base(1680,1110,"双肾血流  /  左侧近端阻力加倍",
                      "合成 RCR 模型   ·   两侧共用规定压差   ·   颜色表示分支流量，单位 mL/s",
                      f"FLOW    /    {f:02d}  OF  30")
        panel(page,out/"raw_views"/f"f{f:02d}.png",(41,268,982,677))
        orientation(d,45,282,974)
        d.line((1043,258,1043,980),RULE,2)
        label(d,1096,284,f"相位  {(f-1)/30:0.3f} s",28,TEAL,True)
        label(d,1610,284,f"第 {step} 步",22,SOFT,False,"rm")
        d.line((1096,330,1610,330),RULE,5)
        x=1096+int(514*(f-1)/30)
        d.ellipse((x-9,321,x+9,339),fill=TEAL)
        for i,(text,x) in enumerate([("入口",1445),("回流",1605)]):
            label(d,x,402,text,25,SOFT,True,"rm")
        for j,side in enumerate("RL"):
            row=wave[side][step-1]
            y=482+85*j
            label(d,1096,y,["右肾 R","左肾 L"][j],29,INK,True)
            for k,x in [("qin_ml_s",1445),("qout_ml_s",1605)]:
                label(d,x,y,f"{float(row[k]):.2f}",38,INK,True,"rm")
        d.line((1096,630,1610,630),RULE,2)
        label(d,1096,686,"流量色标",24,INK,True)
        for j in range(515):
            color=tuple(map(srgb,flow_color(18*j/514)[:3]))
            d.line((1096+j,733,1096+j,760),color)
        for k in range(4):
            label(d,1096+514*k/3,791,str(k*6),20,SOFT,False,"mm")
        label(d,1096,863,"肾脏与肾动脉显示入口，静脉显示回流。",22,INK)
        label(d,1096,907,"主干保持结构色。色标在两端截断。",22,SOFT)
        label(d,1096,951,"光照影响明暗，读数以表中数值为准。",22,SOFT)
        label(d,65,984,"前方观察  /  0D 计算值，无三维速度信息",21,SOFT)
        if f in (1,8,16,23):
            page.save(folder/f"flow-{f:02d}.png")
        frames.append(page.resize((1120,740),Image.Resampling.LANCZOS))
    motion = folder/"renal-cycle.webp"
    frames[0].save(motion, save_all=True, append_images=frames[1:],
                   duration=[33,34,33]*10, loop=0, quality=92, method=4)
    with Image.open(motion) as im:
        if im.n_frames!=30:
            raise RuntimeError("incomplete animation")
        duration = 0
        for i in range(30):
            im.seek(i)
            im.load()
            duration += im.info["duration"]
        if duration!=1000:
            raise RuntimeError("wrong playback duration")


def check_shots(out):
    samples = json.loads((out/"frames.json").read_text())
    files = set()
    for scope in ("renal","body"):
        shots = json.loads((out/(scope+"_renders.json")).read_text())
        for shot in shots:
            name = shot["name"]
            if sha(out/"raw_views"/(name+".png"))!=shot["raw_sha256"]:
                raise ValueError("render changed")
            if shot["frame"]:
                expected = {x["fj"]:x["actual"] for x in samples if x["frame"]==shot["frame"]}
                if (len(expected)!=8 or shot["signals"].keys()!=expected.keys() or
                        not all(abs(shot["signals"][k]-v)<1.e-5 for k,v in expected.items())):
                    raise ValueError("wrong rendered signals")
            files.add(name)
    if len(files)!=41 or not all(f"f{i:02d}" in files for i in range(1,31)):
        raise RuntimeError("missing shot")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", type=Path, required=True)
    parser.add_argument("--dest", type=Path)
    args = parser.parse_args()
    out = args.build
    check_shots(out)
    folder = new_folder(args.dest or out/"plates")
    body(out,folder)
    kidneys(out,folder)
    flow(out,folder)
    write_json(folder/"plates.json",dict(pillow=__version__,frames=30,period_ms=1000,
               rendered_samples=240,credit=CREDIT,
               checksums={p.name:sha(p) for p in folder.iterdir()}))
