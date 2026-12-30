"""End-to-end Blender smoke test on explicitly non-anatomical tetrahedra."""
import argparse
import sys
import tempfile
import zipfile
from pathlib import Path

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from healthhub import locate, scenes, new_folder
from hh.atlas import ARCHIVE, ELEMENTS, PARTS, RELATIONS, RENAL, index, write_json
from hh.renal import simulate


def fixture(raw):
    raw.mkdir()
    el=["concept id\tname\telement file id"]
    labels=["concept id\trepresentation id\ten"]
    links=["parent id\tparent name\tchild id\tchild name"]
    data={**RENAL,"FMA9999999":("extra_control",["FJ9999999"])}
    i=0
    with zipfile.ZipFile(raw/ARCHIVE,"w",zipfile.ZIP_DEFLATED) as z:
        for fma,(name,ids) in data.items():
            labels.append(f"{fma}\tBP{i}\t{name}")
            for fj in ids:
                el.append(f"{fma}\t{name}\t{fj}")
                x,y=i%4,i//4
                z.writestr("toy/"+fj+".obj",f"v {x} 0 {y}\nv {x+.7} 0 {y}\nv {x} 0 {y+.7}\nv {x} .7 {y}\nf 1 2 3\nf 1 4 2\nf 1 3 4\nf 2 4 3\n")
                i+=1
    for key,rows in [(ELEMENTS,el),(PARTS,labels),(RELATIONS,links)]:
        (raw/key).write_text("\n".join(rows)+"\n",encoding="utf-8")


def test(tmp,exe):
    raw,out=tmp/"raw",tmp/"out"
    fixture(raw);out.mkdir()
    atlas=index(raw,fixture=True)
    write_json(out/"atlas.json",atlas)
    simulate(out)
    scenes(exe,raw,out,atlas,"all")
    print("PASS: 11 renal + 1 control synthetic tetrahedra. Not an atlas build.")


if __name__=="__main__":
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument("--blender")
    p.add_argument("--out",type=Path)
    args=p.parse_args()
    exe=locate(args.blender,fixture=True)
    if args.out:test(new_folder(args.out),exe)
    else:
        with tempfile.TemporaryDirectory() as t:test(Path(t),exe)
