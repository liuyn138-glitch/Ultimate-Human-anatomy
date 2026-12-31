"""Blender 5.3.x. Local hypotheses in native millimetres. Run in a fresh background process."""
from dataclasses import dataclass
from pathlib import Path
import sys
from zipfile import ZipFile

import bpy
from mathutils import Matrix, Vector
import numpy as np

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT))
from hh.atlas import ARCHIVE, CREDIT, LICENCE, ROI, sha, members, read_obj
from research.renal_lumen.ports import load, record
from research.renal_lumen.surfaces import require, unit, measure_closed
from research.renal_lumen.rings import transport

GROUPS=["01   Trial walls","02   IN and OUT","03   Outward normals","04   Native atlas",
        "05   Clipped references","06   Studio"]
COLORS=dict(artery="#d95f58",vein="#4179bc",IN="#ffb43a",OUT="#23b4a1",
            kidney="#c5948a",aorta="#ba625d",cava="#678bb1",reference="#a3aabe")
CAMERA=np.array([.14,-1.,.78])
CENTER=np.array([-2.,-107.,1033.])
WIDTH=94.


@dataclass
class Part:
    name:str
    group:int
    x:np.ndarray
    f:np.ndarray
    color:str
    props:dict


def arrow(center,normal):
    # Lathe about the outward normal. This geometry is for orientation only.
    c,n=np.asarray(center,float),unit(np.asarray(normal,float))
    b=transport(n[None])[0]
    k=24
    theta=np.arange(k)*2*np.pi/k
    radial=np.column_stack((np.cos(theta),np.sin(theta)))@b
    levels=[(.22,.22),(3.20,.22),(3.20,.82),(4.98,.05)]
    x=np.vstack([c+h*n+r*radial for h,r in levels]+[c+levels[0][0]*n,c+levels[-1][0]*n])
    from research.renal_lumen.rings import triangles
    f=np.vstack(triangles(len(levels),k))
    measure_closed(x,f)
    return x,f


def compact(x,f):
    ids,indices=np.unique(f,return_inverse=True)
    return x[ids],indices.reshape(-1,3)


def descriptions(folder,raw):
    data,meshes=load(folder)
    parts=[]
    for s in data["segments"]:
        key=s["id"]
        fj=s["fj"]
        p=dict(hh_source_fj=fj,hh_renal_fma=ROI[fj][0],hh_segment=key,
               hh_side=key[0],hh_evidence="hypothesis",hh_scale_linear=data["scale"])
        x,f,z,_=meshes[key,"proxy"]
        color="artery" if key[-1]=="A" else "vein"
        parts.append(Part(key+"_WALL",0,*compact(x,f[z==0]),color,dict(p,hh_zone=0,hh_kind="wall")))
        for port in s["ports"]:
            name=port["port_id"]
            role=port["role"]
            sign=port["nominal_flux_sign"]
            n=port["outward_normal"]
            prop=dict(p,hh_kind="cap",hh_port=name,hh_zone=port["zone"],hh_role=role,
                      hh_flux_sign=sign,hh_area_mm2=port["area_mm2"],
                      hh_outward_bp3d=",".join(format(v,".12g") for v in n))
            parts.append(Part(name,1,*compact(x,f[z==port["zone"]]),role,prop))
            parts.append(Part(name+"_NORMAL",2,*arrow(port["centroid_mm"],n),role,
                              dict(prop,hh_kind="outward_normal",hh_zone=-1)))
        a,b,_,_=meshes[key,"reference"]
        parts.append(Part(key+"_CLIP",4,a,b,"reference",dict(hh_source_fj=fj,hh_kind="clip",
                          hh_segment=key,hh_evidence="source_subdivision_with_new_caps")))
    require(sha(raw/ARCHIVE)==data["source"]["sha256"],"atlas drift")
    with ZipFile(raw/ARCHIVE) as z:
        entries=members(z)
        for fj,(concept,role) in ROI.items():
            with z.open(entries[fj]) as stream:
                xyz,tri=read_obj(stream)
            kind=("kidney" if role.startswith("kidney") else "artery" if "artery" in role
                  else "vein" if "vein" in role else "aorta" if "aorta" in role else "cava")
            parts.append(Part(fj+" "+role,3,np.asarray(xyz),np.asarray(tri),kind,
                              dict(hh_fj=fj,hh_renal_fma=concept,hh_role=role,hh_kind="reference",
                                   hh_evidence="BodyParts3D IS-A 4.0")))
    require(len(set(p.name for p in parts))==len(parts)==35,"scene count")
    return parts


def material(color):
    h=COLORS[color][1:]
    rgb=[int(h[k:k+2],16)/255 for k in (0,2,4)]
    rgb=[x/12.92 if x<=.04045 else ((x+.055)/1.055)**2.4 for x in rgb]
    mat=bpy.data.materials.new("HealthHub "+color)
    mat.diffuse_color=(*rgb,1)
    mat.roughness=.53
    shader=next(n for n in mat.node_tree.nodes if n.type=="BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value=(*rgb,1.)
    shader.inputs["Roughness"].default_value=.53
    shader.inputs["Specular IOR Level"].default_value=.29
    return mat


def setup_camera(cam,center,direction,width):
    d=Vector(unit(direction))
    cam.data.type="ORTHO"
    cam.data.ortho_scale=width
    cam.data.clip_start=.1
    cam.data.clip_end=1500
    cam.location=Vector(center)+d*350.
    cam.rotation_euler=(-d).to_track_quat("-Z","Y").to_euler()


def studio(scene,group):
    camera=bpy.data.objects.new("Inspection",bpy.data.cameras.new("Inspection"))
    group.objects.link(camera)
    scene.camera=camera
    setup_camera(camera,CENTER,CAMERA,WIDTH)
    for name,where,size,power,tint in [
            ("Key",[-45,-68,90],75,77000,(1.,.94,.88)),
            ("Fill",[72,-70,22],100,35000,(.78,.9,1.)),
            ("Rim",[0,50,52],55,64000,(.91,.97,1.))]:
        light=bpy.data.lights.new(name,"AREA")
        light.shape="DISK"
        light.energy=power
        light.color=tint
        light.size=size
        o=bpy.data.objects.new(name,light)
        o.location=CENTER+np.array(where)
        o.rotation_euler=Vector(-np.array(where)).to_track_quat("-Z","Y").to_euler()
        group.objects.link(o)
    scene.world=bpy.data.worlds.new("Neutral")
    scene.world.color=(.38,.42,.5)
    scene.render.engine="CYCLES"
    scene.cycles.device="CPU"
    scene.cycles.samples=24
    scene.cycles.max_bounces=3
    scene.cycles.use_denoising=True
    scene.render.resolution_x=1800
    scene.render.resolution_y=900
    scene.render.resolution_percentage=100
    scene.render.film_transparent=True
    scene.view_settings.view_transform="AgX"
    scene.render.image_settings.file_format="PNG"
    scene.render.image_settings.color_mode="RGBA"
    scene.render.filepath="//"


def viewport():
    for screen in bpy.data.screens:
        for area in screen.areas:
            for panel in area.spaces:
                if panel.type=="FILE_BROWSER" and panel.params:
                    panel.params.directory=b"."*600
                    panel.params.directory=b"//"
            if area.type!="VIEW_3D":
                continue
            space=area.spaces.active
            space.shading.type="SOLID"
            space.shading.color_type="MATERIAL"
            space.shading.show_cavity=True
            space.shading.cavity_type="SCREEN"
            space.shading.show_specular_highlight=False
            space.overlay.show_overlays=False
            space.clip_start=.05
            space.clip_end=5000
            space.region_3d.view_location=Vector(CENTER)
            space.region_3d.view_distance=83.
            space.region_3d.view_rotation=Vector(-CAMERA).to_track_quat("-Z","Y")
            space.region_3d.view_perspective="ORTHO"

def build(out,folder,raw):
    out.mkdir(parents=True,exist_ok=False)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene=bpy.context.scene
    scene.name="HealthHub  |  Renal port hypotheses"
    scene.unit_settings.system="METRIC"
    scene.unit_settings.scale_length=.001
    scene.unit_settings.length_unit="MILLIMETERS"
    scene["hh_input"]=sha(folder/"ports.json")
    scene["hh_frame"]="1 unit = 1 mm. X left, Y posterior, Z superior"
    scene["hh_status"]="Four separate trial surfaces. Synthetic scale .85. No clinical use."
    note=bpy.data.texts.new("READ_ME")
    note.write(CREDIT+"\n"+LICENCE+"\n"
               "HealthHub. Atlas coordinates in mm, X left, Y posterior, Z superior.\n"
               "01 walls and 02 caps are four short disconnected hypotheses. Scale 0.85 about section centroids.\n"
               "Amber IN, nominal flux negative. Teal OUT, nominal flux positive.\n"
               "03 arrows mark OUTWARD NORMALS on both caps, not flow velocities.\n"
               "04 native reference objects and 05 clipped source with synthetic caps are hidden initially.\n"
               "Use the Outliner monitor and camera toggles to review each collection separately.\n"
               "L/R = anatomical side, RA = renal artery, RV = renal vein. No inferred connections.\n"
               "See ports.json for source trace. These are not clinical or fluid simulation results.\n")
    groups=[]
    for k,name in enumerate(GROUPS):
        group=bpy.data.collections.new(name)
        scene.collection.children.link(group)
        group.hide_render=k in (3,4)
        group.hide_viewport=k in (3,4)
        groups.append(group)
    mats={c:material(c) for c in COLORS}
    parts=descriptions(folder,raw)
    for p in parts:
        m=bpy.data.meshes.new(p.name)
        m.from_pydata(p.x.tolist(),[],p.f.tolist())
        require(not m.validate(verbose=False),"invalid mesh "+p.name)
        m.update()
        if p.group in (0,3):
            m.polygons.foreach_set("use_smooth",[True]*len(m.polygons))
        m.materials.append(mats[p.color])
        o=bpy.data.objects.new(p.name,m)
        for key,v in p.props.items():
            o[key]=v
        if p.group==4:
            o.display_type="WIRE"
        groups[p.group].objects.link(o)
    studio(scene,groups[5])
    viewport()
    bpy.context.view_layer.update()
    path=out/"renal-ports.blend"
    require(not path.exists() and "FINISHED" in bpy.ops.wm.save_as_mainfile(filepath=str(path),compress=True),
            "Blender save failed")
    record(out/"build.json",dict(blender=bpy.app.version_string,ports_sha256=scene["hh_input"],
           mesh_count=len(parts),native=sum(p.group==3 for p in parts),proxy_parts=12,arrows=8,
           clips=4,blend_sha256=sha(path)))


def check_scene(out,folder,raw):
    scene=bpy.context.scene
    require(Path(bpy.data.filepath).resolve()==(out/"renal-ports.blend").resolve() and
            scene["hh_input"]==sha(folder/"ports.json"),"scene or input mismatch")
    require(abs(scene.unit_settings.scale_length-.001)<1e-9 and
            scene.unit_settings.length_unit=="MILLIMETERS" and scene.render.filepath=="//","units or path")
    require(len(bpy.data.texts)==1 and CREDIT in bpy.data.texts["READ_ME"].as_string() and
            not bpy.data.texts[0].use_module and not bpy.data.libraries and not bpy.data.actions and
            not bpy.utils.blend_paths(absolute=False,packed=True,local=False),"external files or scripts")
    desired=descriptions(folder,raw)
    require(len(scene.objects)==len(desired)+4 and len(bpy.data.meshes)==len(desired) and
            set(bpy.data.collections.keys())==set(GROUPS),"unexpected objects")
    worst=0.
    for p in desired:
        o=scene.objects[p.name]
        g=bpy.data.collections[GROUPS[p.group]]
        require(o.type=="MESH" and o.users_collection[:]==(g,) and
                g.hide_viewport==g.hide_render==(p.group in (3,4)) and
                np.array_equal(o.matrix_world,np.eye(4)) and not o.modifiers and
                not o.animation_data and all(o.get(k)==v for k,v in p.props.items()),"object drift "+p.name)
        x=np.array([u.co[:] for u in o.data.vertices])
        f=np.array([t.vertices[:] for t in o.data.polygons])
        require(np.array_equal(f,p.f) and np.array_equal(x,p.x.astype(np.float32)),"scene drift "+p.name)
        worst=max(worst,float(np.max(abs(p.x-x))))
    require(worst<.001,"stored mm drift")
    return desired,worst


def exchange(out,folder,raw):
    parts,worst=check_scene(out,folder,raw)
    bpy.ops.object.select_all(action="DESELECT")
    scene=bpy.context.scene
    scene.unit_settings.system="NONE"
    scene.unit_settings.scale_length=1.
    for p in parts:
        if p.group>2:
            continue
        o=scene.objects[p.name]
        o.select_set(True)
        o.data.transform(Matrix.Scale(.001,4))
        o.data.update()
    bpy.context.view_layer.update()
    glb=out/"renal-ports.glb"
    require(not glb.exists() and "FINISHED" in bpy.ops.export_scene.gltf(
        filepath=str(glb),export_format="GLB",export_yup=True,use_selection=True,
        export_extras=True,export_animations=False,export_lights=False,export_cameras=False,
        export_materials="EXPORT",export_texcoords=False,export_normals=True,
        export_copyright=CREDIT+" | https://creativecommons.org/licenses/by/4.0/ | HealthHub: "
                         "local hypotheses, scale .85; arrows = outward normals. Y up, m."),"GLB export")
    record(out/"reopened.json",dict(blender=bpy.app.version_string,meshes=len(parts),
           faces=sum(len(p.f) for p in parts),exact_float32_and_indices=True,max_native_error_mm=worst,
           no_external_files=True,glb_sha256=sha(glb)))


if __name__=="__main__":
    mode,output,ports,source=sys.argv[sys.argv.index("--")+1:]
    require(bpy.app.background and bpy.app.version[:2]==(5,3),"requires Blender 5.3 background")
    {"build":build,"export":exchange}[mode](*[Path(s).resolve() for s in (output,ports,source)])
