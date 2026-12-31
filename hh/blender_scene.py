"""Run only via Blender --background --factory-startup --python-exit-code 1."""
import json
import math
import sys
import zipfile
from collections import Counter
from pathlib import Path

import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.source_flags import object_label, source_props
from hh.experiments import validate_wave, discrete_step, flow_color
from hh.mesh_audit import stats, check_axes, signature
from hh.atlas import ARCHIVE, ROI, read_obj, write_json, sha

# UI classes are a triage aid, not a substitute for the FMA or a vessel graph.
PALETTE = {
    "Arterial": (0.77,0.052,0.044,1), "Venous": (0.032,0.17,0.49,1),
    "Renal": (0.48,0.12,0.14,1), "Muscle": (0.58,0.175,0.115,1),
    "Skeletal": (0.84,0.75,0.56,1), "Neural": (0.97,0.64,0.21,1),
    "Viscera": (0.39,0.59,0.56,1), "Other": (0.52,0.58,0.61,1),
    "Surface": (0.65,0.63,0.61,1),
}
def category(item):
    if "system" in item:
        return item["system"]
    role = item["role"] or ""
    if "artery" in role or "aorta" in role:
        return "Arterial"
    if "vein" in role or "vena" in role:
        return "Venous"
    return "Viscera" if "kidney" in role else "Other"


def static_color(item):
    if (item["role"] or "").startswith("kidney"):
        return PALETTE["Renal"]
    return PALETTE[category(item)]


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
        step=discrete_step(frame,len(rows))-1
        q=float(rows[step][key])
        mat.diffuse_color=flow_color(q)
        mat.keyframe_insert(data_path="diffuse_color",frame=frame)
        mat["hh_flow_ml_s"]=q
        mat.keyframe_insert(data_path='["hh_flow_ml_s"]',frame=frame)


def build(raw,out,atlas,scope):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name="FIXTURE ONLY" if atlas["fixture"] else "HealthHub "+scope
    if not atlas["fixture"]:
        scene.unit_settings.system="METRIC"
        scene.unit_settings.scale_length=.001
        scene.unit_settings.length_unit="MILLIMETERS"
    scene.render.filepath="//"
    scene.render.engine="BLENDER_WORKBENCH"
    scene.display.shading.color_type="MATERIAL"
    scene.display.shading.show_specular_highlight=False
    scene.view_settings.view_transform="Standard"
    scene["hh_scope"]=scope
    scene["hh_fixture"]=atlas["fixture"]
    scene["hh_native_units"]="fixture" if atlas["fixture"] else "mm, +X left, +Y posterior, +Z superior"
    scene.frame_start=1
    scene.frame_end=30
    scene.render.fps=30
    scene.render.fps_base=1
    note=bpy.data.texts.new("READ_ME")
    note.write(("SYNTHETIC FIXTURE ONLY. NO BODY GEOMETRY.\n" if atlas["fixture"] else atlas["credit"]+"\n"+atlas["licence"]+"\n")+
               "HealthHub. Grouped reference surfaces, original coordinates, material labels added.\n"
               "1 unit = 1 mm in the atlas. +X left, +Y posterior, +Z superior. Front view from -Y.\n"
               "See organs.csv for FJ, FMA and system hints. Surface is hidden in body overview.\n"
               "Renal scene only: solid material color encodes synthetic left_rp_x2 flow (mL/s),\n"
               "inlet on arteries and kidneys, outlet on veins. Blue=0, amber=18; scale clipped.\n"
               "Aorta and vena cava are static context. One cycle = 30 frames. No diagnosis.\n")
    if scope == "body" and atlas.get("audit", {}).get("source_exceptions"):
        note.write("Bracketed names indicate source cautions. Never infer side from conflicting labels.\n"
                   "Original ID, labels and coordinates kept. Exclude flagged objects from quantitative sums.\n")
    cols={}
    materials={}
    corrected=[]
    wave=validate_wave(out)
    bounds_min=[math.inf]*3
    bounds_max=[-math.inf]*3
    counts=Counter()
    inventory={}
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
            if mesh.validate(verbose=False):
                raise ValueError("Blender would modify source mesh "+fj)
            mesh.update()
            if not mesh.polygons: raise ValueError("empty mesh after validation: "+fj)
            mesh.polygons.foreach_set("use_smooth", [True]*len(mesh.polygons))
            mesh.materials.append(materials[group])
            inventory[fj]=stats(mesh)
            obj=bpy.data.objects.new(object_label(item),mesh)
            for prop, value in source_props(item).items():
                obj[prop]=value
            cols[group].objects.link(obj)
            obj["hh_fj"]=fj
            obj["hh_fma"]=",".join(item["fma"])
            obj["hh_role"]=role or ""
            obj["hh_name"]=item["name"]
            obj["hh_system"]=cat
            obj["hh_zh"]=item.get("zh","")
            obj["hh_primary"]=item.get("primary","")
            counts[cat]+=1
            for i in range(3):
                bounds_min[i]=min(bounds_min[i],min(v[i] for v in verts))
                bounds_max[i]=max(bounds_max[i],max(v[i] for v in verts))
            if len(bpy.data.objects)%200==0: print("Loaded",len(bpy.data.objects),flush=True)
    if "Surface" in cols:
        cols["Surface"].hide_viewport=True
        cols["Surface"].hide_render=True
    landmarks={} if atlas["fixture"] else check_axes(inventory)
    write_json(out/(scope+"_geometry.json"),inventory)
    scene.frame_set(1)
    bpy.context.view_layer.update()
    center=(Vector(bounds_max)+Vector(bounds_min))*0.5
    radius=max(1e-4,(Vector(bounds_max)-Vector(bounds_min)).length)
    for screen in bpy.data.screens:
        for area in screen.areas:
            for panel in area.spaces:
                if panel.type=="FILE_BROWSER" and panel.params:
                    # Clear even the unused tail of Blender's saved directory buffer.
                    panel.params.directory=b"."*600
                    panel.params.directory=b"//"
            if area.type=="VIEW_3D":
                space=area.spaces.active
                space.shading.type='SOLID'
                space.shading.color_type='MATERIAL'
                space.shading.show_specular_highlight=False
                space.shading.show_cavity=True
                space.shading.cavity_type="SCREEN"
                space.overlay.show_overlays=False
                space.clip_end=max(100.,radius*20)
                space.clip_start=max(0.0001,radius/50000)
                space.region_3d.view_location=center
                space.region_3d.view_distance=radius*1.18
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
               bounds_raw=[bounds_min,bounds_max],units_verified=not atlas["fixture"],
               landmarks_mm=landmarks,geometry_sha256=sha(out/(scope+"_geometry.json"))))


def verify(out,atlas,scope):
    scene=bpy.context.scene
    expected=set(ROI) if scope=="renal" else {item["fj"] for item in atlas["items"]}
    meshes=[o for o in scene.objects if o.type=="MESH"]
    ids=[o.get("hh_fj") for o in meshes]
    if set(ids)!=expected or len(ids)!=len(expected):
        raise RuntimeError("wrong FJ coverage")
    if bool(scene["hh_fixture"])!=atlas["fixture"]: raise RuntimeError("source mismatch")
    wave=validate_wave(out)
    if bpy.utils.blend_paths() or bpy.data.libraries or set(bpy.data.texts.keys())!={"READ_ME"}:
        raise RuntimeError("external paths or unexpected text")
    if bpy.data.texts["READ_ME"].use_module or bpy.data.texts["READ_ME"].filepath:
        raise RuntimeError("unexpected embedded script")
    for screen in bpy.data.screens:
        for area in screen.areas:
            for panel in area.spaces:
                if panel.type=="FILE_BROWSER" and panel.params and panel.params.directory!=b"//":
                    raise RuntimeError("unsanitized file browser")
    if (scene.frame_start,scene.frame_end,scene.render.fps,scene.render.fps_base)!=(1,30,30,1):
        raise RuntimeError("playback schedule")
    if not atlas["fixture"] and (scene.unit_settings.system!="METRIC" or
            abs(scene.unit_settings.scale_length-.001)>1e-9):
        raise RuntimeError("unit mismatch")
    checked=set()
    inventory=json.loads((out/(scope+"_geometry.json")).read_text())
    index={i["fj"]:i for i in atlas["items"]}
    rows=[]
    for obj in sorted(meshes,key=lambda o:o["hh_fj"]):
        fj=obj["hh_fj"]
        item=index[fj]
        role=item["role"] or ""
        mat=obj.active_material
        group=role if scope=="renal" else category(item)
        if (not obj.data.polygons or not obj.data.vertices or not obj.matrix_world.is_identity
                or signature(obj.data)!=inventory[fj]["signature"] or mat.name!=group
                or obj["hh_role"]!=role or obj["hh_fma"]!=",".join(item["fma"])
                or [c.name for c in obj.users_collection]!=[group]):
            raise RuntimeError("geometry, ID or collection mismatch "+fj)
        if source_props(item) and (obj.name != object_label(item) or
                any(obj.get(k) != v for k, v in source_props(item).items()) or
                obj.get("hh_zh") != item["zh"] or obj.get("hh_name") != item["name"]):
            raise RuntimeError("source caution not preserved "+fj)
        if scope=="renal" and role.endswith(("_L","_R")):
            seq=wave[role[-1]]
            field="qout_ml_s" if "vein" in role else "qin_ml_s"
            if (mat["hh_side"],mat["hh_signal"],mat["hh_case"])!=(role[-1],field,"left_rp_x2"):
                raise RuntimeError("signal mismatch")
            for frame in range(1,32):
                scene.frame_set(frame)
                step=discrete_step(frame,len(seq))
                q=float(seq[step-1][field])
                actual=float(mat["hh_flow_ml_s"])
                rgb=list(mat.diffuse_color)
                if not (abs(actual-q)<1e-5 and max(abs(a-b) for a,b in zip(rgb,flow_color(q)))<1e-5):
                    raise RuntimeError(f"binding mismatch {role} at {frame}")
                rows.append(dict(fj=fj,role=role,frame=frame,step=step,field=field,
                                 expected=q,actual=actual,linear_rgba=rgb,clipped=not 0<=q<=18))
            checked.add(role)
        elif mat.animation_data or "hh_flow_ml_s" in mat:
            raise RuntimeError("unexpected animation "+fj)
    if scope=="renal":
        if len(checked)!=6 or len(rows)!=8*31:
            raise RuntimeError("missing animated roles")
        write_json(out/"frames.json",rows)
    write_json(out/(scope+"_verified.json"),dict(scope=scope,fixture=atlas["fixture"],
       blender=bpy.app.version_string,count=len(ids),blend_sha256=sha(out/(scope+".blend")),
       frames_checked=30 if checked else 0,closing_key_checked=bool(rows),signal_samples=len(rows),
       max_flow_error_ml_s=max((abs(r["actual"]-r["expected"]) for r in rows),default=0),
       geometry_checked=len(inventory),external_paths=[],texts=["READ_ME"],
       animated_roles=sorted(checked),faces=sum(len(o.data.polygons) for o in meshes)))


if __name__=="__main__":
    mode,src,dst,scope=sys.argv[sys.argv.index("--")+1:]
    raw,out=Path(src),Path(dst)
    atlas=json.loads((out/"atlas.json").read_text(encoding="utf-8"))
    if mode=="build":build(raw,out,atlas,scope)
    elif mode=="verify":verify(out,atlas,scope)
    else:raise ValueError(mode)
