import * as T from "three";
import {OrbitControls} from "three/addons/controls/OrbitControls.js";
import {ids} from "./review.mjs";

const $=id=>document.getElementById(id);
const vec=a=>new T.Vector3(...a);
const avg=(a,b)=>vec(a).lerp(vec(b),.5);
const capColor={IN:0xf2ab30,OUT:0x15a692};
const ns="http://www.w3.org/2000/svg";
const labelColor={"IN":"#bd7314","OUT":"#087868"};
const stops=[0x143766,0x10809a,0x38c6ac,0xf1c64d,0xce422e].map(c=>new T.Color(c));
function svg(parent,name,values){
  const n=document.createElementNS(ns,name);
  for(const [k,v] of Object.entries(values))n.setAttribute(k,v);
  parent.append(n);
  return n;
}
function makeGeometry(d){
  const g=new T.BufferGeometry();
  g.setAttribute("position",new T.Float32BufferAttribute(d.x,3));
  g.setIndex(d.f);
  g.computeVertexNormals();
  return g;
}
function mesh(geometry,color,opacity=1){
  return new T.Mesh(geometry,new T.MeshStandardMaterial({color,metalness:0,roughness:.72,
    side:T.DoubleSide,opacity,transparent:opacity<1,depthWrite:opacity===1}));
}
function chain(points,color){
  const m=new T.LineBasicMaterial({color,transparent:true,depthTest:false,opacity:.98});
  const line=new T.LineLoop(new T.BufferGeometry().setFromPoints(points.map(vec)),m);
  line.renderOrder=8;
  return line;
}
export function buildView(batch,select){
  const stage=$("stage"),canvas=$("scene"),tags=$("pins"),leaders=$("leaders"),axes=$("axes");
  let selected,mode,proposed,renderer,controls,ready=false;
  let width=0,height=0,viewWidth=1;
  const {ports,segments,atlas}=batch;
  const world=new T.Scene();
  const camera=new T.OrthographicCamera(-1,1,1,-1,.1,1600);
  camera.up.set(0,0,1);
  const domain=new T.Group(),pins={},links={};
  const ray=new T.Raycaster();
  function fallback(){
    ready=false;
    if(controls)controls.enabled=false;
    canvas.hidden=tags.hidden=$("scale").hidden=true;
    leaders.setAttribute('hidden','');axes.setAttribute('hidden','');
    for(const q of [".tools",".orbit-help","#section-layers","#atlas-layers"])document.querySelector(q).hidden=true;
    $("still").hidden=$("fallback").hidden=false;
    if(selected)showStill();
  }
  function showStill(){
    $("still").src=batch.fallback[mode==="atlas"?"atlas":selected.id];
    $("tag").textContent=mode==="atlas"?"参考图谱 · 前视":"Blender 端面特写 · 静态";
    $("flow-key").hidden=true;
    $("fallback").textContent=mode==="flow"?"静态特写不显示模板颜色。通量曲线可正常回放。":"当前显示静态渲染，旋转和缩放需要 WebGL 2。";
    document.querySelector(".layers").hidden=true;
  }
  try{
    const context=canvas.getContext("webgl2",{antialias:true,alpha:true,premultipliedAlpha:true});
    if(!context)throw Error("WebGL2 unavailable");
    renderer=new T.WebGLRenderer({canvas,context,alpha:true,antialias:true});
    renderer.setPixelRatio(Math.min(window.devicePixelRatio||1,2));
    renderer.setClearColor(0xffffff,0);
    controls=new OrbitControls(camera,canvas);
    controls.enablePan=false;
    controls.minZoom=.55;
    controls.maxZoom=8;
    controls.rotateSpeed=.83;
    controls.zoomSpeed=.86;
    controls.addEventListener("change",draw);
    canvas.addEventListener("webglcontextlost",e=>{e.preventDefault();fallback()});
    ready=true;
  }catch{fallback()}
  if(!ready)return {display(p,m){selected=p;mode=m;showStill()},flow(){},reset(){}};
  const light=new T.DirectionalLight(0xfff7ed,2.0);
  light.position.set(170,-230,240);
  const fill=new T.DirectionalLight(0xdceaef,1.15);
  fill.position.set(-180,180,145);
  const headlight=new T.DirectionalLight(0xffffff,1.05);
  world.add(camera,domain,light,fill,headlight,new T.HemisphereLight(0xe6f7ff,0xfff1df,1.68));
  const backgrounds=[];
  for(const [fj,d] of Object.entries(atlas)){
    const kidney=d.role.includes("kidney");
    const vein=d.role.includes("vein")||d.role.includes("cava");
    const color=kidney?0xc39081:vein?0x497cb4:0xcb625b;
    const obj=mesh(makeGeometry(d),color);
    obj.userData={kidney,fj,color};
    backgrounds.push(obj);
    world.add(obj);
  }
  const parts={};
  for(const [name,s] of Object.entries(segments)){
    const w=mesh(makeGeometry(s.wall),name.endsWith("A")?0xd65c52:0x4278ae);
    const original=mesh(makeGeometry(s.original),0x617f92,.19);
    original.material.wireframe=true;
    const wire=mesh(w.geometry,0x142a4a,.29);
    wire.material.wireframe=true;
    wire.renderOrder=3;
    domain.add(w,original,wire);
    parts[name]={wall:w,original,wire};
  }
  const caps={},arrows={},fields={},lines={},pads={};
  for(const id of ids){
    const p=ports[id];
    const cap=mesh(makeGeometry(p.cap),capColor[p.role]);
    cap.userData.id=id;
    caps[id]=cap;
    const line=chain(p.ring,labelColor[p.role]);
    const n=vec(p.normal);
    const arrow=new T.ArrowHelper(n,vec(p.center).addScaledVector(n,.13),4.55,capColor[p.role],1.85,1.32);
    arrow.line.material.depthTest=true;
    arrow.cone.material.depthTest=true;
    arrow.line.material.transparent=arrow.cone.material.transparent=true;
    arrow.cone.renderOrder=12;
    arrow.line.renderOrder=11;
    const field=new T.Mesh(makeGeometry(p.field),new T.MeshBasicMaterial({vertexColors:true,side:T.DoubleSide}));
    const colors=new T.BufferAttribute(new Float32Array(p.field.speed.length*3),3);
    colors.setUsage(T.DynamicDrawUsage);
    field.geometry.setAttribute("color",colors);
    domain.add(cap,line,arrow,field);
    lines[id]=line;arrows[id]=arrow;fields[id]=field;
    pads[id]=p.trials.map(t=>chain(t.ring,t.mode==="base"?0x506a7c:0x9654c0));
    for(const q of pads[id])domain.add(q);
    const pin=document.createElement("button");
    pin.className="pin";
    pin.dataset.id=id;
    const bullet=document.createElement("i");
    bullet.className="disk "+(p.role==="IN"?"incoming":"outgoing");
    pin.append(bullet,id);
    pin.title="检查 "+id;
    pin.onclick=()=>select(id);
    tags.append(pin);
    pins[id]=pin;
    const link=svg(leaders,"g",{});
    const edge=svg(link,"path",{fill:"none",stroke:"#638192","stroke-width":1.1});
    const dot=svg(link,"circle",{r:4.4,stroke:"white","stroke-width":2,fill:labelColor[p.role]});
    links[id]={link,edge,dot};
  }
  const scaleBar=$("scale").querySelector("i");
  function updateProjection(){
    const ratio=width/height;
    if(mode==="atlas")viewWidth=Math.max(218,ratio*149);
    else{
      const length=segments[selected.sid].length;
      viewWidth=mode==="flow"?Math.max(16,ratio*13.5):Math.max(length+15,ratio*20);
    }
    const w=viewWidth/2,h=w/ratio;
    Object.assign(camera,{left:-w,right:w,top:h,bottom:-h});
    camera.updateProjectionMatrix();
  }
  function resize(){
    if(!ready||!selected)return;
    width=stage.clientWidth;height=stage.clientHeight;
    if(!width||!height)return;
    renderer.setSize(width,height,false);
    updateProjection();
    draw();
  }
  function reset(){
    if(!ready||!selected)return;
    const sid=selected.sid;
    const a=ports[sid+"_IN"],b=ports[sid+"_OUT"];
    const center=mode==="atlas"?vec([0,-95,1034]):mode==="flow"?
      vec(selected.center):avg(a.center,b.center);
    const n=vec(selected.normal);
    const start=vec([0,-1,.78]).normalize();
    const side=start.addScaledVector(n,-start.dot(n)).normalize();
    const dir=mode==="atlas"?vec([0,-1,0]):mode==="section"?
      side.addScaledVector(n,.71).normalize():n.addScaledVector(side,.13).normalize();
    camera.position.copy(center).addScaledVector(dir,340);
    camera.zoom=1;
    controls.target.copy(center);
    controls.update();
    resize();
  }
  function project(point){
    const a=vec(point).project(camera);
    return [(a.x+1)*width/2,(1-a.y)*height/2];
  }
  function labels(){
    const visible=mode==="atlas"&&$("labels").checked;
    tags.hidden=!visible;leaders.toggleAttribute('hidden',!visible);
    if(!visible)return;
    const flip=project([20,-102,1035])[0]<project([-20,-102,1035])[0];
    for(const left of [true,false]){
      const group=ids.filter(k=>(k[0]==="R")===(flip?!left:left));
      const at=id=>project(ports[id].center);
      group.sort((a,b)=>at(a)[1]-at(b)[1]);
      group.forEach((id,i)=>{
        const pin=pins[id];
        const ph=pin.offsetHeight,pw=pin.offsetWidth;
        const [x,y]=at(id);
        const lx=left?12:width-pw-12;
        const y0=Math.max(136,height*.285);
        const py=y0+i*((height-Math.max(axes.getBoundingClientRect().height+21,height*.21)-y0)/3);
        pin.style.transform="translate("+lx+"px,"+(py-ph/2)+"px)";
        const tx=left?lx+pw:lx,mid=tx+(x-tx)*.42;
        const {edge,dot}=links[id];
        edge.setAttribute("d","M"+tx+" "+py+"H"+mid+"L"+x+" "+y);
        dot.setAttribute("cx",x);dot.setAttribute("cy",y);
        const active=id===selected.id;
        dot.setAttribute("r",active?"6":"4");
        edge.setAttribute("stroke",active?"#0d6057":"#879ca6");
        edge.setAttribute("stroke-width",active?"1.9":"1.25");
      });
    }
  }
  function guides(){
    const size=width/viewWidth*camera.zoom;
    const step=[.2,.5,1,2,5,10,20,50,100].filter(x=>x*size<=Math.min(110,width*.24)).pop()||.1;
    scaleBar.style.width=(step*size)+"px";
    $("scale-text").textContent=step+" mm";
    axes.replaceChildren();
    const q=camera.quaternion.clone().invert();
    const ends=[["左","#b44d47",[1,0,0]],["后","#178475",[0,1,0]],["上","#386ab2",[0,0,1]]];
    const occupied=[];
    for(const [name,c,a] of ends){
      const {x,y,z}=vec(a).applyQuaternion(q);
      if(Math.abs(z)>.965)continue;
      svg(axes,"path",{d:"M50 50 l"+(x*26)+","+(-y*26),stroke:c,"stroke-width":2});
      const angle=Math.atan2(-y,x);
      for(const offset of [0,.45,-.45,.90,-.90]){
        const lx=50+38*Math.cos(angle+offset),ly=50+38*Math.sin(angle+offset);
        if(occupied.some(([u,v])=>Math.hypot(lx-u,ly-v)<16))continue;
        occupied.push([lx,ly]);
        svg(axes,"text",{x:lx,y:ly+4,fill:c,"text-anchor":"middle",
          "font-size":13,"font-weight":650}).textContent=name;
        break;
      }
    }
    svg(axes,"circle",{cx:50,cy:50,r:3,fill:"#456375"});
  }
  function draw(){
    if(!width||!selected||!ready)return;
    camera.updateMatrixWorld();
    headlight.position.copy(camera.position).sub(controls.target);
    renderer.render(world,camera);
    labels();guides();
  }
  const mix=new T.Color();
  function flow(q){
    if(!ready||mode!=="flow")return;
    const field=fields[selected.id],attr=field.geometry.getAttribute("color");
    const values=selected.field.speed;
    const norm=Math.abs(q)/1400;
    for(let i=0;i<values.length;i++){
      const t=Math.min(4,values[i]*norm*4),j=Math.min(3,Math.floor(t));
      mix.lerpColors(stops[j],stops[j+1],t-j);
      attr.setXYZ(i,mix.r,mix.g,mix.b);
    }
    attr.needsUpdate=true;
    renderer.render(world,camera);
  }
  function display(p,m,trial,resetCamera=true){
    selected=p;mode=m;proposed=trial;
    if(!ready){showStill();return}
    const all=m==="atlas",detail=m==="section";
    $("atlas-layers").hidden=!all;
    $("section-layers").hidden=!detail;
    $("flow-key").hidden=m!=="flow";
    $("tag").textContent=all?"11 件参考结构 · 投影标记":detail?p.id+" · 外法向标记":"二维模板 · 合成时序";
    domain.visible=!all;
    for(const obj of backgrounds){
      const {kidney,fj,color}=obj.userData;
      obj.visible=all&&$(kidney?"kidneys":"vessels").checked;
      obj.material.color.setHex(color);
      if(fj===p.fj)obj.material.color.multiplyScalar(1.2);
    }
    for(const [key,v] of Object.entries(parts)){
      v.wall.visible=key===p.sid;
      v.wall.material.opacity=detail?1:.14;
      v.wall.material.transparent=!detail;
      v.wall.material.depthWrite=detail;
      v.original.visible=detail&&key===p.sid&&$("shell").checked;
      v.wire.visible=detail&&key===p.sid&&$("wire").checked;
    }
    for(const id of ids){
      const same=ports[id].sid===p.sid;
      caps[id].visible=detail&&same;
      lines[id].visible=detail&&id===p.id;
      arrows[id].visible=detail&&same&&$("normals").checked;
      fields[id].visible=m==="flow"&&id===p.id;
      pads[id].forEach((l,j)=>{
        l.visible=detail&&id===p.id&&(j===0||p.trials[j]===trial);
      });
      pins[id].classList.toggle("active",id===p.id);
    }
    if(resetCamera||!width)reset();
    else draw();
  }
  function zoom(f){
    camera.zoom=T.MathUtils.clamp(camera.zoom*f,controls.minZoom,controls.maxZoom);
    camera.updateProjectionMatrix();
    draw();
  }
  let down=null;
  canvas.onpointerdown=e=>{down=[e.clientX,e.clientY]};
  canvas.addEventListener("pointerup",e=>{
    if(!down||Math.hypot(e.clientX-down[0],e.clientY-down[1])>4)return;
    const bounds=canvas.getBoundingClientRect();
    ray.setFromCamera(new T.Vector2((e.clientX-bounds.left)/width*2-1,1-2*(e.clientY-bounds.top)/height),camera);
    if(mode==="atlas"){
      const hit=ray.intersectObjects(backgrounds.filter(v=>v.visible),false)[0];
      if(!hit)return;
      const same=ids.filter(id=>ports[id].fj===hit.object.userData.fj);
      if(same.length)select(same.sort((a,b)=>vec(ports[a].center).distanceTo(hit.point)-
                                              vec(ports[b].center).distanceTo(hit.point))[0]);
    }else if(mode==="section"){
      const hit=ray.intersectObjects(Object.values(caps).filter(v=>v.visible),false)[0];
      if(hit)select(hit.object.userData.id);
    }
  });
  $("zin").onclick=()=>zoom(1.24);
  $("zout").onclick=()=>zoom(1/1.24);
  $("home").onclick=reset;
  canvas.addEventListener("keydown",e=>{
    if(["+","=","-","Home","0"].includes(e.key)){
      e.preventDefault();
      if(e.key==="0"||e.key==="Home")reset();else zoom(e.key==="-"?1/1.24:1.24);
    }
  });
  document.querySelectorAll(".layers input").forEach(node=>{
    node.onchange=()=>display(selected,mode,proposed,false);
  });
  new ResizeObserver(resize).observe(stage);
  return {display,flow,reset};
}
