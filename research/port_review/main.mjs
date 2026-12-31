import {ids,labels,choices,fresh,decode,encode,trial,localPoint} from "./review.mjs";
import {buildView} from "./scene.mjs";

const $=id=>document.getElementById(id);
const buttons=new Map();
const NS="http://www.w3.org/2000/svg";
let records=fresh(),selected="LRV_IN",mode="atlas",step=0,playing=false,epoch=0;
let modified=false,toastFrame=0,playFrame=0;
const port=()=>DATA.ports[selected],entry=()=>records[selected];
const fmt=(n,d=2)=>n.toFixed(d).replace("-","−");
const signed=(n,d=2)=>(n>0?"+":"")+fmt(n,d);
const text=(id,s)=>$(id).textContent=s;
const make=(name,attrs,parent)=>{
  const el=document.createElementNS(NS,name);
  for(const [k,v] of Object.entries(attrs))el.setAttribute(k,v);
  parent.append(el);
  return el;
};
const path=pts=>"M"+pts.map(a=>a.join(" ")).join("L");
const svgLabel=(svg,x,y,s,anchor="middle",color="#546b7a",size=11)=>{
  make("text",{x,y,"text-anchor":anchor,fill:color,"font-size":size},svg).textContent=s;
};
function toast(msg){
  clearTimeout(toastFrame);
  text("toast",msg);
  $("toast").hidden=false;
  toastFrame=setTimeout(()=>{$("toast").hidden=true},4700);
}
function populate(){
  for(const key of ["RRA","RRV","LRA","LRV"]){
    const section=document.createElement("section");
    section.className="vessel";
    section.style.setProperty("--tone",key.endsWith("A")?"var(--red)":"var(--blue)");
    const title=document.createElement("div");
    title.className="vessel-title";
    const code=document.createElement("small");
    code.textContent=key;
    title.append(document.createElement("i"),labels[key],code);
    section.append(title);
    for(const role of ["IN","OUT"]){
      const id=key+"_"+role;
      const button=document.createElement("button");
      const dot=document.createElement("i");
      dot.className="disk "+(role==="IN"?"incoming":"outgoing");
      const mark=document.createElement("code");
      mark.textContent=id;
      const noun=role==="IN"?"入口":"出口";
      button.setAttribute("aria-label",labels[key]+noun+" "+id);
      button.append(dot,noun,mark,document.createElement("em"));
      button.className="pick";button.dataset.port=id;
      button.onclick=()=>select(id,mode);
      section.append(button);buttons.set(id,button);
    }
    $("choices").append(section);
  }
}
function status(){
  let count=0;
  for(const [id,b] of buttons){
    const d=records[id].decision;
    if(d!=="pending")count++;
    b.classList.toggle("active",id===selected);
    b.setAttribute("aria-pressed",String(id===selected));
    const mark=b.querySelector("em");
    mark.classList.toggle("warn",d==="revise"||d==="unknown");
    mark.textContent=({pending:"",retain:"✓",revise:"!",unknown:"?"})[d];
    b.title=({pending:"尚未判断",retain:"保留当前候选",revise:"需要调整",unknown:"证据不足"})[d];
  }
  text("counter",count+" / 8 已记录");
  text("storage",count+"/8 已记录 · "+(modified?"仅在内存中，关闭前请导出。":"本地处理，无联网或自动上传。"));
}
function graph(p,t){
  const g=$("slice");
  const source=p.trials[0];
  const base=source.origin;
  const px=12.5;
  function flatten(ring,origin=base,axis=source.axis){
    return ring.map(x=>{
      const [u,v]=localPoint(p,x,origin,axis);
      return [143+u*px,84-v*px];
    });
  }
  g.replaceChildren();
  for(let i=-5;i<=5;i++){
    const k=i*px*2;
    make("line",{x1:143+k,x2:143+k,y1:0,y2:171,stroke:i?"#e3edf0":"#cbdde3"},g);
    if(Math.abs(k)<85)make("line",{x1:0,x2:286,y1:84+k,y2:84+k,stroke:i?"#e3edf0":"#cbdde3"},g);
  }
  make("path",{d:path(flatten(source.ring))+"Z",fill:"#ffffff9b",stroke:"#647a88","stroke-width":1.7},g);
  make("path",{d:path(flatten(p.ring))+"Z",fill:"#209b842b",stroke:"#108379","stroke-width":2},g);
  if(t.value!==0){
    make("path",{d:path(flatten(t.ring,t.origin,t.axis))+"Z",fill:"none",stroke:"#9149bf",
      "stroke-width":2.2,"stroke-dasharray":"4 3"},g);
  }
  make("circle",{cx:143,cy:84,r:2.2,fill:"#425b70"},g);
  make("path",{d:"M16 149v5h25v-5",stroke:"#617684",fill:"none","stroke-width":1.4},g);
  svgLabel(g,28,143,"2 mm");
  svgLabel(g,267,79,"U");svgLabel(g,154,15,"V");
  $("trial-key").hidden=t.value===0;
}
function measurement(id,v){
  const small=document.createElement("small");
  small.textContent=" mm²";
  $(id).replaceChildren(fmt(v),small);
}
function inspect(reset){
  const p=port(),s=DATA.segments[p.sid],r=entry(),t=trial(p,r);
  text("port-id",selected);
  text("ref",p.fj+" · "+p.fma);
  text("caption",labels[p.sid]+(p.role==="IN"?"入口":"出口"));
  $("verdict").value=r.decision;
  $("reason").value=r.reason;
  $("how").value=r.mode;
  const list=choices[r.mode],mid=Math.floor(list.length/2);
  $("amount").max=mid;$("amount").min=-mid;$("amount").value=list.indexOf(r.value)-mid;
  text("shift",signed(r.value,r.mode==="shift_mm"?1:0)+(r.mode==="shift_mm"?" mm":"°"));
  text("trial-area","试切 "+fmt(t.area)+" mm²");
  text("delta",signed((t.area/p.trials[0].area-1)*100,1)+"%");
  measurement("area",p.area);measurement("source-area",p.trials[0].area);
  graph(p,t);
  if(mode==="atlas"){
    text("explain","初始视角为前视，画面左侧为人体右侧");
    text("detail","点选标记进入特写。标记透过参考结构显示。当前候选距最近的其他结构 "+s.near+" 约 "+fmt(s.gap,3)+" mm。");
  }else{
    text("explain",p.role==="IN"?"入口外法向与约定流向相反":"出口外法向与约定流向相同");
    const warn=p.sid==="LRV"?"左肾静脉沿最近方向平移 0.10 mm 即与原左肾动脉相交。":
      p.id==="RRV_OUT"?"此处轴向平移 ±2 mm，原面积变化 −13.7% 至 +19.2%。":"灰色是原切面轮廓，紫色是试切轮廓。";
    text("detail","短段长 "+fmt(s.length)+" mm。"+warn+" 试切不更改现有端面。");
  }
  view.display(p,mode,t,reset);
  if(mode==="flow"){plot();tick()}
  status();
}
function select(id,target){
  stop();
  selected=id;mode=target;
  document.querySelectorAll("[data-mode]").forEach(b=>{
    b.classList.toggle("active",b.dataset.mode===mode);
    b.setAttribute("aria-pressed",String(b.dataset.mode===mode));
  });
  $("slice-panel").hidden=$("note").hidden=mode==="flow";
  $("flow-panel").hidden=$("player").hidden=mode!=="flow";
  inspect(true);
}
function changed(){
  modified=true;
  if(mode==="atlas")select(selected,"section");else inspect(false);
}
const wave=()=>port().wave[$("scenario").value];
const index=()=>((step+239)%240);
let cursor,dot,point;
function plot(){
  const g=$("wave"),w=wave(),a=[w[239],...w];
  const min=Math.min(...w),max=Math.max(...w);
  const color=port().role==="IN"?"#a65b08":"#08786d";
  point=i=>[64+i*439/240,70-(a[i]-min)/(max-min)*58];
  g.replaceChildren();
  for(const [y,m] of [[12,max],[41,(min+max)/2],[70,min]]){
    make("line",{x1:64,x2:503,y1:y,y2:y,stroke:"#d7e5e9"},g);
    svgLabel(g,54,y+4,signed(m),"end",undefined,12);
  }
  for(const t of [0,.25,.5,.75,1]){
    const x=64+t*439;
    svgLabel(g,x,93,String(t)+(t===1?" s":""),"middle",undefined,12);
  }
  const pts=a.map((_,i)=>point(i));
  make("path",{d:path(pts)+"L503 72 L64 72Z",fill:color,"fill-opacity":.07},g);
  make("path",{d:path(pts),fill:"none",stroke:color,"stroke-width":2.4},g);
  cursor=make("line",{y1:5,y2:77,stroke:color,"stroke-dasharray":"4 2"},g);
  dot=make("circle",{r:4.5,fill:color,stroke:"white","stroke-width":1.5},g);
  text("mean","周期均值 "+signed(w.reduce((a,b)=>a+b,0)/240)+" mL/s");
  text("flux-note",(port().role==="IN"?"入口为负。":"出口为正。")+
    (port().sid.endsWith("A")?"动脉短段两端都用流入肾脏的流量。":"静脉短段两端都用流出肾脏的流量。")+
    " 两者之差由等效床暂存。");
}
function tick(){
  const q=wave()[index()];
  text("signed",signed(q,3));
  text("peak","模板峰值 "+fmt(Math.abs(q)*port().field.peak,1)+" mm/s");
  text("moment",fmt(step/240,3)+" s");
  $("moment").title="周期相位 "+step+"/240，对应 CSV 第 "+(index()+1)+" 步";
  const [x,y]=point(step);
  cursor.setAttribute("x1",x);cursor.setAttribute("x2",x);
  dot.setAttribute("cx",x);dot.setAttribute("cy",y);
  $("time").value=step;
  view.flow(q);
}
function stop(){
  playing=false;
  text("play","播放");
  cancelAnimationFrame(playFrame);
}
function start(){
  playing=true;
  text("play","暂停");
  const rate=Number($("speed").value)*.24;
  const initial=step;
  epoch=performance.now();
  function advance(now){
    if(!playing)return;
    const next=(initial+Math.floor(Math.max(0,now-epoch)*rate))%240;
    if(next!==step){step=next;tick()}
    playFrame=requestAnimationFrame(advance);
  }
  playFrame=requestAnimationFrame(advance);
}
$("play").onclick=()=>playing?stop():start();
$("speed").onchange=()=>{if(playing){stop();start()}};
$("time").oninput=()=>{stop();step=Number($("time").value);tick()};
$("scenario").onchange=()=>{plot();tick()};
document.addEventListener("visibilitychange",()=>{if(document.hidden)stop()});
$("help").onclick=()=>{stop();$("modal").showModal()};
$("close").onclick=()=>$("modal").close();
$("verdict").onchange=()=>{entry().decision=$("verdict").value;modified=true;status()};
$("reason").onchange=()=>{entry().reason=$("reason").value;modified=true;status()};
$("how").onchange=()=>{entry().mode=$("how").value;entry().value=0;changed()};
$("amount").oninput=()=>{
  const r=entry(),list=choices[r.mode];
  r.value=list[Number($("amount").value)+Math.floor(list.length/2)];
  changed();
};
$("next").onclick=()=>select(ids[(ids.indexOf(selected)+1)%ids.length],mode);
$("save").onclick=()=>{
  const blob=new Blob([encode(records,DATA.digest)],{type:"application/json"});
  const a=document.createElement("a");
  const url=URL.createObjectURL(blob);
  a.download="HealthHub-port-review-"+DATA.digest.slice(0,8)+".json";
  a.href=url;document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),8000);
  modified=false;
  status();
  toast("已请求导出。请检查浏览器下载记录。");
};
$("open").onclick=()=>{stop();$("upload").click()};
$("upload").onchange=async e=>{
  const file=e.target.files[0];
  e.target.value="";
  if(!file)return;
  try{
    if(file.size>16384)throw Error("复核单超过 16 KiB");
    const incoming=decode(await file.text(),DATA.digest);
    if(modified&&!confirm("读取这份复核单将替换本页尚未导出的记录。是否继续？"))return;
    records=incoming;modified=false;
    inspect(false);
    toast("已读取同批次复核单");
  }catch(err){toast("未读取文件。"+err.message)}
};
document.querySelectorAll("[data-mode]").forEach(b=>b.onclick=()=>select(selected,b.dataset.mode));
text("digest","端面批次 SHA-256   "+DATA.digest);
populate();
const view=buildView(DATA,id=>select(id,"section"));
select(selected,mode);
