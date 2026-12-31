"""Compose an annotated Chinese plate from the saved Cycles views and measured contours."""
from pathlib import Path
import argparse
import os
import sys
import numpy as np
from PIL import Image,ImageDraw,ImageFont

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import sha
from research.renal_lumen.ports import read,load
from research.renal_lumen.surfaces import require
from research.renal_lumen.rings import transport

INK="#142d43"
SLATE="#486176"
MUTED="#607989"
PALE="#eef3f5"
WHITE="#ffffff"
TEAL="#007c74"
GOLD="#a96000"
GRAY="#758396"
RED="#b6473b"
BLUE="#24619e"
NAMES={"RRA":"右肾动脉","RRV":"右肾静脉","LRA":"左肾动脉","LRV":"左肾静脉"}


def plate(folder,views,fonts,target):
    data,meshes=load(folder)
    files=read(views/"views.json")["views"]
    require(len(files)==10,"render inventory")
    rasters={}
    for r in files:
        path=views/r["image"]
        require(path.parent==views and sha(path)==r["sha256"],"render drift")
        im=Image.open(path)
        require(im.mode=="RGBA" and list(im.size)==r["pixels"] and im.getbbox(),"render format")
        rasters[path.stem]=im
    frame=Image.new("RGB",(2160,2440),"#f7f9fa")
    g=ImageDraw.Draw(frame)
    library={}
    def text(x,y,s,size,col=INK,bold=False,anchor="la",latin=False):
        k=(size,bold,latin)
        if k not in library:
            library[k]=ImageFont.truetype(str(fonts/(("segoeuib.ttf" if bold else "segoeui.ttf")
                      if latin else ("msyhbd.ttc" if bold else "msyh.ttc"))),size)
        box=g.textbbox((x,y),s,font=library[k],anchor=anchor)
        require(0<=box[0] and box[2]<frame.width and box[1]>=0 and box[3]<frame.height,"text outside plate")
        g.text((x,y),s,col,font=library[k],anchor=anchor)
    def rect(x,y,w,h,fill,r=0,line=None):
        g.rounded_rectangle((x,y,x+w,y+h),radius=r,fill=fill,outline=line,width=2)
    def place(src,x,y,w,h):
        img=src.copy()
        img.thumbnail((w,h),Image.Resampling.LANCZOS)
        pos=(x+(w-img.width)//2,y+(h-img.height)//2)
        frame.paste(img,pos,img)
        return pos,img.width/src.width
    def dot(x,y,r,fill):
        g.ellipse((x-r,y-r,x+r,y+r),fill=fill)
    def line(a,b,color=PALE,w=2):
        g.line((a,b),fill=color,width=w)
    rect(0,0,2160,14,TEAL)
    text(76,52,"HEALTHHUB    /    RENAL GEOMETRY",28,TEAL,True,latin=True)
    text(2082,52,"02    /    RESEARCH PREVIEW",28,SLATE,True,"ra",True)
    text(72,107,"双肾血管的八个候选端面",76,INK,True)
    text(79,224,"基于 BodyParts3D 的局部几何试验   ·   四段独立截取   ·   未经独立解剖标注确认",35,SLATE)
    rect(74,319,984,592,"#e5eff3",28)
    rect(1080,319,1006,592,WHITE,28,"#dce6eb")
    # Projected candidate locations. The source atlas itself is unchanged.
    (ax,ay),scale=place(rasters["atlas"],95,319,942,592)
    atlas=next(r for r in files if r["image"]=="atlas.png")
    for name in NAMES:
        ends=[]
        for role in ("IN","OUT"):
            x,y=atlas["ports_px"][name+"_"+role]
            ends.append((int(ax+x*scale),int(ay+y*scale)))
        line(*ends,WHITE,6)
        for j,(x,y) in enumerate(ends):
            dot(x,y,10,WHITE)
            dot(x,y,7,["#f8aa27",TEAL][j])
    text(111,351,"前视投影",31,INK,True)
    text(111,836,"人体右  R",30,SLATE,True)
    text(1021,836,"L  人体左",30,SLATE,True,"ra")
    text(1127,358,"如何读图",44,INK,True)
    text(1128,438,"图上的点投影到参考图谱，未表示真实分支连接。",32,SLATE)
    for i,(fill,col,key,desc) in enumerate([("#f6af35",GOLD,"IN   入口","名义外向通量为负，箭头逆着约定流向"),
                                         ("#23ac99",TEAL,"OUT   出口","名义外向通量为正，箭头顺着约定流向")]):
        y=532+i*75
        dot(1148,y,16,fill)
        text(1185,y,key,32,col,True,"lm")
        text(1410,y,desc,30,INK,False,"lm")
    line((1127,664),(2038,664),"#dce6eb")
    text(1128,692,"箭头只标端面外法向，长度与流量无关。",32,INK,True)
    text(1128,755,"截面图按相同比例绘制。灰线为原图谱切面，",30,SLATE)
    text(1128,806,"彩色为线性缩放至 85% 后的假设管腔。",30,SLATE)
    text(76,957,"端面特写",44,INK,True)
    text(2081,971,"各特写独立取景    /    面积单位 mm²",29,SLATE,False,"ra")
    items={s["id"]:s for s in data["segments"]}
    for col,(key,label) in enumerate(NAMES.items()):
        x=74+col*508
        s=items[key]
        accent=RED if key[-1]=="A" else BLUE
        rect(x,1041,488,1100,WHITE,22,"#dde6eb")
        rect(x+22,1072,9,72,accent,4)
        text(x+50,1064,label,38,INK,True)
        text(x+459,1073,key,32,accent,True,"ra",True)
        text(x+51,1120,f"{s['fj']}    /    长 {s['length_mm']:.2f} mm",25,SLATE)
        for j,port in enumerate(s["ports"]):
            y=1180+477*j
            pid=port["port_id"]
            col2=TEAL if j else GOLD
            line((x+25,y),(x+463,y),"#e2eaed")
            text(x+28,y+13,pid,27,col2,True,latin=True)
            text(x+462,y+12,"出口  +" if j else "入口  −",27,col2,True,"ra")
            src=rasters[pid]
            a,b,c,d=src.getbbox()
            require(a>0 and b>0 and c<src.width and d<src.height,"view clipped")
            place(src.crop((a-1,b-1,c+1,d+1)),x+32,y+67,425,213)
            origin=np.array(port["source"]["centroid_mm"])
            basis=transport(np.array([s["axis"]]))[0]
            rgb=("#23ac99","#d6f1eb") if j else ("#dd9417","#fff0cc")
            for kind in ("source","proxy"):
                points=(np.array(port["source"]["coordinates_mm"]) if kind=="source"
                        else meshes[key,"proxy"][0][port["ring_indices"]])
                xy=(points-origin)@basis.T*np.array([14.,-14.])+[x+113,y+376]
                outline=[tuple(a) for a in xy]
                if kind=="source":
                    g.line(outline+outline[:1],fill=GRAY,width=3,joint="curve")
                else:
                    g.polygon(outline,fill=rgb[1],outline=rgb[0],width=2)
            text(x+214,y+313,"候选",26,SLATE)
            text(x+456,y+295,f"{port['area_mm2']:.2f}",45,INK,True,"ra",True)
            text(x+214,y+381,"原面",26,SLATE)
            text(x+456,y+371,f"{port['source']['area_mm2']:.2f}",33,GRAY,False,"ra",True)
    rect(74,2189,2012,129,"#e6f2f0",17)
    text(106,2210,"优先复核",31,TEAL,True)
    text(317,2209,"左肾静脉试样距原左肾动脉仅 0.064 mm。右肾静脉出口沿轴移动 ±2 mm，",31,INK)
    text(317,2258,"原截面面积变化 −13.7% 至 +19.2%。这些位置仍需复核，不能用作临床或个体预测。",31,INK)
    text(76,2357,"BodyParts3D, © The Database Center for Life Science  ·  CC BY 4.0  ·  HealthHub  /  裁剪、缩放与标注",24,SLATE)
    text(2083,2357,"BLENDER 5.3   /   CYCLES",24,SLATE,True,"ra",True)
    with target.open("xb") as fp:
        frame.save(fp,"PNG",optimize=True)


if __name__=="__main__":
    cli=argparse.ArgumentParser(description=__doc__)
    cli.add_argument("--input",type=Path,required=True)
    cli.add_argument("--views",type=Path,required=True)
    cli.add_argument("--fonts",type=Path,default=Path(os.getenv("WINDIR","."))/"Fonts")
    cli.add_argument("--out",type=Path,required=True)
    a=cli.parse_args()
    plate(a.input,a.views,a.fonts,a.out)
