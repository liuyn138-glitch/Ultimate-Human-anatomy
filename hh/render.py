"""Orthographic views from verified atlas surfaces only, never resave the .blend."""
import json
import math
import sys
from pathlib import Path

import bpy

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from hh.atlas import write_json, sha
from hh.blender_scene import static_color


def plates(folder, scope):
    scene = bpy.context.scene
    items = {i["fj"]:i for i in json.loads((folder/"atlas.json").read_text(encoding="utf8"))["items"]}
    objects = list(scene.objects)
    folder = folder/"raw_views"
    folder.mkdir(exist_ok=True)
    cam = bpy.data.cameras.new("Orthographic")
    cam.type = "ORTHO"
    cam.clip_start, cam.clip_end = .1, 8000.
    camera = bpy.data.objects.new("Projection", cam)
    scene.collection.objects.link(camera)
    scene.camera = camera
    r = scene.render
    r.engine = "BLENDER_WORKBENCH"
    r.film_transparent = True
    r.resolution_percentage = 100
    r.image_settings.file_format = "PNG"
    r.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.display.render_aa = "16"
    sh = scene.display.shading
    sh.light = "STUDIO"
    sh.studio_light = "paint.sl"
    sh.color_type = "MATERIAL"
    sh.show_specular_highlight = False
    sh.show_cavity = True
    sh.cavity_type = "SCREEN"
    sh.curvature_ridge_factor = .7
    sh.curvature_valley_factor = 1.15
    sh.show_object_outline = False
    shots = []

    def shoot(name, *, size, scale, center, back=False, groups=None, frame=None):
        if frame:
            scene.frame_set(frame)
        cx, cz = center
        camera.location = (cx, 3100 if back else -3100, cz)
        camera.rotation_euler = (math.pi/2, 0, math.pi if back else 0.)
        cam.ortho_scale = scale
        r.resolution_x, r.resolution_y = size
        visible = []
        for obj in objects:
            system = obj["hh_system"]
            hide = system == "Surface" or (groups is not None and system not in groups)
            obj.hide_render = hide
            if not hide:
                visible.append(obj)
        bpy.context.view_layer.update()
        target = folder/(name+".png")
        if target.exists():
            raise FileExistsError(target)
        r.filepath = str(target)
        if "FINISHED" not in bpy.ops.render.render(write_still=True):
            raise RuntimeError(name)
        shots.append(dict(name=name, projection="back" if back else "front",
                          scale_mm=scale, center_xz_mm=center, size=size, count=len(visible),
                          frame=frame, raw_sha256=sha(target),
                          signals={o["hh_fj"]:o.active_material["hh_flow_ml_s"] for o in visible
                                   if frame and "hh_flow_ml_s" in o.active_material}))

    if scope == "body":
        body = dict(size=(1000,2250),scale=1790,center=(0,787))
        shoot("front", **body)
        shoot("back", back=True, **body)
        for name, groups in [("skeleton",["Skeletal"]),("muscle",["Muscle"]),
                             ("arteries",["Arterial"]),("veins",["Venous"]),
                             ("neural",["Neural"]),("organs",["Viscera"])]:
            view = body
            if name == "neural":
                view = dict(size=(1250,1450),scale=204,center=(0,1545))
            elif name == "organs":
                view = dict(size=(1000,2250),scale=920,center=(0,1113))
            shoot(name, groups=groups, **view)
    else:
        detail = dict(size=(1740,1200),scale=218,center=(1,1029))
        # Force a dependency-graph transition before sampling the already-open first frame.
        scene.frame_set(30)
        for f in range(1,31):
            shoot(f"f{f:02d}", frame=f, **detail)
        for obj in objects:
            mat = obj.active_material
            mat.animation_data_clear()
            mat.diffuse_color = static_color(items[obj["hh_fj"]])
        shoot("kidneys", **detail)
        shoot("vessels", groups=["Arterial","Venous"], **detail)
        shoot("region", size=(1200,1440),scale=264,center=(1,1070))
    write_json(folder.parent/(scope+"_renders.json"), shots)


if __name__ == "__main__":
    _, dst, scope = sys.argv[sys.argv.index("--")+1:]
    plates(Path(dst), scope)
