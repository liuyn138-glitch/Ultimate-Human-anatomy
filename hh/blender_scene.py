"""Run only via Blender --background --factory-startup --python-exit-code 1."""
import csv
import json
import math
import sys
import zipfile
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.atlas import ARCHIVE, ROI, read_obj, write_json, sha

# UI classes are a triage aid, not a substitute for the FMA or a vessel graph.
PALETTE = {
    "Arterial": (0.71,0.13,0.07,1), "Venous": (0.08,0.31,0.64,1),
    "Renal": (0.46,0.16,0.22,1), "Muscle": (0.59,0.28,0.19,1),
    "Skeletal": (0.84,0.75,0.56,1), "Neural": (0.97,0.64,0.21,1),
    "Viscera": (0.39,0.59,0.56,1), "Other": (0.52,0.58,0.61,1),
}
def category(item):
    role=item["role"] or ""
    if "artery" in role or "aorta" in role: return "Arterial"
    if "vein" in role or "vena" in role: return "Venous"
    if "kidney" in role: return "Renal"
    name=item["name"].lower()
    for cat, words in [
        ("Arterial","artery|arterial|aorta|arterioles"),
        ("Venous","vein|venous|vena cava"),
        ("Neural","nerve|plexus|cerebr|brain|ganglion|spinal cord"),
        ("Muscle","muscle|tendon|psoas|biceps|triceps|deltoid|gluteus|rectus|flexor|extensor"),
        ("Skeletal","bone|vertebra|rib |femur|tibia|humerus|fibula|radius|ulna|phalange|cartilage|sacrum|skull"),
        ("Viscera","liver|heart|kidney|lung|stomach|pancrea|spleen|bladder|trachea|gut|intestine|colon|duodenum")]:
        if any(w in name for w in words.split("|")): return cat
    return "Other"


def load_wave(out):
    with (out/"renal.csv").open(encoding="utf-8",newline="") as stream:
        rows=[r for r in csv.DictReader(stream) if r["case"]=="left_rp_x2"]
    return {side:[r for r in rows if r["side"]==side] for side in "LR"}


def bind(mat,role,wave):
    # One cycle, 30 distinct samples. Color is a scalar, never a 3D flow field.
    if not role or role[-2:] not in ("_L","_R"): return
    side=role[-1]
    key="qout_ml_s" if "vein" in role else "qin_ml_s"
    rows=wave[side]
    if len(rows)%30: raise ValueError("choose a sample count divisible by 30")
    mat["hh_signal"]=key
    mat["hh_side"]=side
    mat["hh_case"]="left_rp_x2"
    for frame in range(1,32):
        step=((frame-1)*len(rows)//30-1)%len(rows)
        q=float(rows[step][key])
        u=min(1.,max(0.,q/18))
        mat.diffuse_color=(0.04+0.88*u,0.30+0.35*u,0.68-0.51*u,1.)
        mat.keyframe_insert(data_path="diffuse_color",frame=frame)
        mat["hh_flow_ml_s"]=q
        mat.keyframe_insert(data_path='["hh_flow_ml_s"]',frame=frame)


def build(raw,out,atlas,scope):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name="FIXTURE ONLY" if atlas["fixture"] else "HealthHub "+scope
    scene.unit_settings.system='NONE'
    scene["hh_scope"]=scope
    scene["hh_fixture"]=atlas["fixture"]
    scene["hh_native_units"]="Unverified. Reference surfaces, not a flow mesh."
    scene.frame_start=1
    scene.frame_end=30
    scene.render.fps=30
    scene.render.fps_base=1
    note=bpy.data.texts.new("READ_ME")
    note.write(("SYNTHETIC FIXTURE ONLY. NO BODY GEOMETRY.\n" if atlas["fixture"] else atlas["credit"]+"\n"+atlas["licence"]+"\n")+
               "HealthHub. Grouped reference surfaces, original coordinates, material labels added.\n"
               "The English names and collections are search hints. See the FMA/FJ index.\n"
               "Renal scene only: solid material color encodes synthetic left_rp_x2 flow (mL/s),\n"
               "inlet on arteries and kidneys, outlet on veins. Blue=0, amber=18; scale clipped.\n"
               "Aorta and vena cava are static context. One cycle = 30 frames. No diagnosis.\n")
    cols={}
    materials={}
    corrected=[]
    wave=load_wave(out)
    bounds_min=[math.inf]*3
    bounds_max=[-math.inf]*3
    counts=Counter()
    with zipfile.ZipFile(raw/ARCHIVE) as z:
        for item in atlas["items"]:
            fj,role=item["fj"],item["role"]
            if scope=="renal" and fj not in ROI: continue
            with z.open(item["member"]) as f:
                verts,faces=read_obj(f)
            cat=category(item)
            group=role if scope=="renal" else cat
            if group not in cols:
                cols[group]=bpy.data.collections.new(group)
                scene.collection.children.link(cols[group])
            if group not in materials:
                mat=bpy.data.materials.new(group)
                mat.diffuse_color=PALETTE[cat]
                if scope=="renal": bind(mat,role,wave)
                materials[group]=mat
            mesh=bpy.data.meshes.new(fj)
            mesh.from_pydata(verts,[],faces)
            if mesh.validate(verbose=False): corrected.append(fj)
            mesh.update()
            if not mesh.polygons: raise ValueError("empty mesh after validation: "+fj)
            mesh.materials.append(materials[group])
            obj=bpy.data.objects.new(fj+" "+(role or item["name"])[:45],mesh)
            cols[group].objects.link(obj)
            obj["hh_fj"]=fj
            obj["hh_fma"]=",".join(item["fma"])
            obj["hh_role"]=role or ""
            obj["hh_name"]=item["name"]
            counts[cat]+=1
            for i in range(3):
                bounds_min[i]=min(bounds_min[i],min(v[i] for v in verts))
                bounds_max[i]=max(bounds_max[i],max(v[i] for v in verts))
            if len(bpy.data.objects)%200==0: print("Loaded",len(bpy.data.objects),flush=True)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    center=(Vector(bounds_max)+Vector(bounds_min))*0.5
    radius=max(1e-4,(Vector(bounds_max)-Vector(bounds_min)).length)
    for screen in bpy.data.screens:
        for area in screen.areas:
            if area.type=="VIEW_3D":
                space=area.spaces.active
                space.shading.type='SOLID'
                space.shading.color_type='MATERIAL'
                space.clip_end=max(100.,radius*20)
                space.clip_start=max(0.0001,radius/50000)
                space.region_3d.view_location=center
                space.region_3d.view_distance=radius*1.45
                space.region_3d.view_rotation=(math.sqrt(0.5),math.sqrt(0.5),0,0)
                space.region_3d.view_perspective='ORTHO'
                space.overlay.show_floor=False
                space.overlay.show_axis_x=False
                space.overlay.show_axis_y=False
    target=out/(scope+".blend")
    if target.exists():raise FileExistsError(target)
    if 'FINISHED' not in bpy.ops.wm.save_as_mainfile(filepath=str(target),compress=True):
        raise RuntimeError("save failed")
    write_json(out/(scope+"_build.json"),dict(scope=scope,fixture=atlas["fixture"],
               blender=bpy.app.version_string,groups=dict(counts),mesh_validation_changed=corrected,
               bounds_raw=[bounds_min,bounds_max],units_verified=False))


def verify(out,atlas,scope):
    scene=bpy.context.scene
    expected=set(ROI) if scope=="renal" else {item["fj"] for item in atlas["items"]}
    meshes=[o for o in scene.objects if o.type=="MESH"]
    ids=[o.get("hh_fj") for o in meshes]
    if set(ids)!=expected or len(ids)!=len(expected):
        raise RuntimeError("wrong FJ coverage")
    if bool(scene["hh_fixture"])!=atlas["fixture"]: raise RuntimeError("source mismatch")
    wave=load_wave(out)
    checked=set()
    for obj in meshes:
        fj=obj["hh_fj"]
        if not obj.data.polygons or not obj.data.vertices:
            raise RuntimeError("empty mesh "+fj)
        if fj in ROI and obj.get("hh_role")!=ROI[fj][1]:
            raise RuntimeError("wrong side or organ "+fj)
        if scope=="renal" and obj["hh_role"].endswith(("_L","_R")):
            role=obj["hh_role"]
            if role in checked: continue
            mat=obj.active_material
            seq=wave[role[-1]]
            for frame in range(1,31):
                scene.frame_set(frame)
                sample=seq[(frame-1)*len(seq)//30-1]
                field="qout_ml_s" if "vein" in role else "qin_ml_s"
                if abs(float(mat["hh_flow_ml_s"])-float(sample[field]))>1e-5:
                    raise RuntimeError(f"binding mismatch {role} at {frame}")
            checked.add(role)
    if scope=="renal" and len(checked)!=6: raise RuntimeError("missing animated roles")
    write_json(out/(scope+"_verified.json"),dict(scope=scope,fixture=atlas["fixture"],
       blender=bpy.app.version_string,count=len(ids),blend_sha256=sha(out/(scope+".blend")),frames_checked=30 if checked else 0,
       animated_roles=sorted(checked),faces=sum(len(o.data.polygons) for o in meshes)))


if __name__=="__main__":
    mode,src,dst,scope=sys.argv[sys.argv.index("--")+1:]
    raw,out=Path(src),Path(dst)
    atlas=json.loads((out/"atlas.json").read_text(encoding="utf-8"))
    if mode=="build":build(raw,out,atlas,scope)
    elif mode=="verify":verify(out,atlas,scope)
    else:raise ValueError(mode)
