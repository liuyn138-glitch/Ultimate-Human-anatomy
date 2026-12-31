"""Render isolated background-only views. Do not save preferences or change the source blend."""
from pathlib import Path
import sys
import bpy
import numpy as np
from mathutils import Vector
from bpy_extras.object_utils import world_to_camera_view

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from tools.ports_scene import CAMERA, CENTER, WIDTH, check_scene, setup_camera
from research.renal_lumen.ports import read, record
from research.renal_lumen.surfaces import require, unit
from hh.atlas import sha


def configure(engine):
    scene=bpy.context.scene
    scene.render.threads_mode="FIXED"
    scene.render.threads=6
    scene.cycles.samples=32
    scene.cycles.use_adaptive_sampling=True
    scene.cycles.adaptive_threshold=.02
    if engine=="cpu":
        scene.cycles.device="CPU"
        return "CPU"
    require(engine=="optix","choose cpu or optix")
    prefs=bpy.context.preferences.addons["cycles"].preferences
    prefs.compute_device_type="OPTIX"
    prefs.refresh_devices()
    gpu=[d for d in prefs.devices if d.type=="OPTIX"]
    require(gpu,"OptiX not available")
    for d in prefs.devices:
        d.use=d==gpu[0]
    scene.cycles.device="GPU"
    return "OPTIX"


def views(ports):
    yield "overview",CENTER,CAMERA,WIDTH,1800,900,"all"
    yield "atlas",np.array([0.,-99.,1040.]),np.array([0.,-1.,0.]),202,1380,1160,"atlas"
    for s in ports["segments"]:
        a,b=(np.asarray(p["centroid_mm"]) for p in s["ports"])
        w=unit(np.array(s["axis"]))
        front=unit(np.array([0.,-1.,.78]))
        side=unit(front-(front@w)*w)
        for sign,k in [(-1,"IN"),(1,"OUT")]:
            yield s["id"]+"_"+k,(a+b)/2,unit(side+.63*sign*w),s["length_mm"]+15.,1050,740,s["id"]


def main(scene_path,folder,raw,dest,engine):
    require(bpy.app.background and bpy.app.version[:2]==(5,3),"Blender 5.3.x")
    out=Path(dest)
    out.mkdir(parents=True,exist_ok=False)
    parts,_=check_scene(Path(scene_path),Path(folder),Path(raw))
    ports=read(Path(folder)/"ports.json")
    scene=bpy.context.scene
    cam=scene.camera
    device=configure(engine)
    report=dict(engine=scene.render.engine,device=device,blender=bpy.app.version_string,views=[])
    for col in bpy.data.collections:
        col.hide_viewport=col.hide_render=False
    for name,center,view,width,nx,ny,layer in views(ports):
        for p in parts:
            obj=scene.objects[p.name]
            obj.hide_render=not (p.group==3 if layer=="atlas" else
                                 p.group<=2 and (layer=="all" or p.name.startswith(layer+"_")))
        setup_camera(cam,center,view,width)
        scene.render.resolution_x=nx
        scene.render.resolution_y=ny
        path=out/(name+".png")
        scene.render.filepath=str(path.resolve())
        bpy.context.view_layer.update()
        projections={}
        for s in ports["segments"]:
            for p in s["ports"]:
                q=world_to_camera_view(scene,cam,Vector(p["centroid_mm"]))
                projections[p["port_id"]]=[q.x*nx,(1-q.y)*ny]
        require("FINISHED" in bpy.ops.render.render(write_still=True) and path.stat().st_size>2048,
                "render failed "+name)
        report["views"].append(dict(image=path.name,camera_direction=unit(view).tolist(),
                              width_mm=width,pixels=[nx,ny],sha256=sha(path),ports_px=projections))
        print("Wrote",path.name,device,flush=True)
    record(out/"views.json",report)


if __name__=="__main__":
    main(*sys.argv[sys.argv.index("--")+1:])
