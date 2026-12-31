"use strict";
(() => {
const $ = id => document.getElementById(id);
async function launch(){
const source=$("data");
if(window.crypto?.subtle){
  const h=await crypto.subtle.digest("SHA-256",new TextEncoder().encode(source.textContent));
  const hex=Array.from(new Uint8Array(h),b=>b.toString(16).padStart(2,"0")).join("");
  if(hex!==source.dataset.sha256)throw Error("内嵌数据摘要不符");
}
const data = JSON.parse(source.textContent);
const cfg = data.config, lab = cfg.lab;
const N = lab.samples, M = lab.locations, mid = (M-1)/2, end = M-1;
const stepMs = lab.pulse_separation_ms/(N-1), mmHg = cfg.units.Pa_per_mmHg;
const mint = "#42ddc6", aqua = "#008379", blue = "#3978ca", orange = "#ce612e";
const slate = "#6c8196", violet = "#7657b2", apricot = "#ffae68";
const fg = "#355362", muted = "#617b89", gridColor = "#e1e9eb";
const mono = '"Cascadia Mono",Consolas,monospace', sans = '"Segoe UI","Microsoft YaHei UI","Microsoft YaHei",sans-serif';
const labels = ["压力", "流量", "面积"], place = ["入口","中点","出口"], stations = [0,mid,end];
const pos = [0,.5,1], keys = ["in","mid","out"];
const hasLayout = () => $("main").clientWidth>0 && document.documentElement.clientWidth>1;
const state = {page:0, unit:0, frame:156, field:0, probe:mid, load:2, clock:false, lag:5, zero:true,
  playing:false, speed:1, freeC:1, jointRate:1, designMode:0, skew:2, skewAmp:1, where:2, what:1, cycleType:0, freq:0, length:80, hz:7, rp:4, bound:0,
  fitModel:0, fitLag:1, fitAmp:0, fitRate:1, near:true, velocity:9, viscosity:0, origins:1, benchField:0};
const axes = new Map(), sets = {}, plotData = [];
const number = (x,n=2) => Math.abs(x) < .5*10**-n ? (0).toFixed(n) : x.toFixed(n).replace("-","−");
const signed = (x,n=2) => (x>0 && Math.abs(x)>=.5*10**-n ? "+" : "")+number(x,n);
const sci = n => n.toExponential(2).replace("e-","e−");
const fmt = v => v==null ? "–" : Math.abs(v)>9999 || Math.abs(v)<.001 && v !== 0 ? sci(v) : number(v,3);
const percent = v => number(100*v,2)+"%";
const clamp = (n,a,b) => Math.max(a,Math.min(b,n));
const rng = n => Array.from({length:n},(_,i)=>i);
const lerp = (a,b,r) => a+(b-a)*r;
const values = (n,callback) => Float64Array.from({length:n},(_,i)=>callback(i));
const mean = a => a.reduce((v,x)=>v+x,0)/a.length;
const lin = (a,b,n) => Array.from({length:n},(_,i)=>a+(b-a)*i/(n-1));
const fitUnit = f => ["mmHg","mL/s","mm²"][f];
const unit = f => state.unit ? ["Pa","10⁻⁶ m³/s","10⁻⁶ m²"][f] : fitUnit(f);
const scale = f => f===0 ? (state.unit ? 1 : 1/mmHg) : 1e6;
const text = (id,t) => { $(id).textContent=t; };
const html = (id,t) => { $(id).innerHTML=t; };
const pair = (k,v,cls="") => `<div class="row lineItem"><span>${k}</span><strong class="${cls}">${v}</strong></div>`;
const line = (y,c,other={}) => ({y,c,...other});
const tag = (label,c,d="") => `<span><i class="${d}" style="--color:${c}"></i>${label}</span>`;
function table(id, cols, items, selected=-1){
  html(id,"<thead><tr>"+cols.map(s=>`<th scope="col">${s}</th>`).join("")+"</tr></thead><tbody>"+
    items.map((row,i)=>`<tr class="${i===selected ? "selected" : ""}">${row.map(v=>`<td>${v}</td>`).join("")}</tr>`).join("")+"</tbody>");
}
function segment(id, field, labels, after=render){
  const group=$(id);
  group.setAttribute("role","group");
  sets[id]=field;
  for (const [i,label] of labels.entries()){
    const b=document.createElement("button");
    b.textContent=label;
    b.type="button";
    b.onclick=()=>{
      state[field]=i;
      syncButtons();
      after();
    };
    group.appendChild(b);
  }
}
function syncButtons(){
  for(const [id,key] of Object.entries(sets)){
    Array.from($(id).children).forEach((b,i)=>b.setAttribute("aria-pressed", String(i===state[key])));
  }
}
function slider(id,n){
  const s=$(id);
  s.value=n;
  s.style.setProperty("--percent",100*(+s.value-s.min)/(s.max-s.min)+"%");
}
function fail(error){
  pause();
  $("fatal").hidden=false;
  text("fatal","数据或渲染检查失败，已停止演示。"+String(error.message||error));
  $("export").disabled=$("play").disabled=$("allFields").disabled=$("designExport").disabled=$("trialExport").disabled=true;
  document.body.dataset.ready="failed";
}
const flatten = o => o.shape.reduce((v,n)=>v*n,1);
function decode(o){
  const bytes=Uint8Array.from(atob(o.data),c=>c.charCodeAt(0));
  delete o.data;
  if(bytes.length!==flatten(o)*8) throw Error("数据长度异常");
  const view=new DataView(bytes.buffer);
  o.a = new Uint8Array(new Uint16Array([1]).buffer)[0]===1
    ? new Float64Array(bytes.buffer) : values(flatten(o),i=>view.getFloat64(8*i,true));
  if (!o.a.every(Number.isFinite)) throw Error("存在非有限值");
  plotData.push(o);
}
async function verify(o){
  if(!window.crypto?.subtle) return false;
  const h=await crypto.subtle.digest("SHA-256",o.a);
  const encoded=Array.from(new Uint8Array(h),b=>b.toString(16).padStart(2,"0")).join("");
  if(encoded!==o.sha256) throw Error("物理量摘要不符");
  return true;
}
const col = (src,k) => values(src.shape[0],i=>src.a[i*src.shape[1]+k]);
const choice = () => data.pulses[state.load];
const raw = (frame,x,f) => choice().field.a[(frame*M+x)*3+f];
const at = (frame,k) => choice().aux.a[frame*5+k];
const delayedIndex = t => t-(state.clock?state.lag/stepMs:0);
function observed(t,x){
  const i=delayedIndex(t);
  if(i<0||i>N-1) return null;
  return lerp(raw(Math.floor(i),x,1),raw(Math.ceil(i),x,1),i-Math.floor(i));
}
function paint(id){
  const el=$(id),w=el.clientWidth,h=el.clientHeight;
  const dpr=Math.min(3,window.devicePixelRatio||1);
  if(!w||!h) throw Error("空白画布 "+id);
  if(el.width!==Math.round(w*dpr)||el.height!==Math.round(h*dpr)){
    el.width=Math.round(w*dpr);el.height=Math.round(h*dpr);
  }
  const c=el.getContext("2d");
  c.setTransform(el.width/w,0,0,el.height/h,0,0);
  c.clearRect(0,0,w,h);
  c.lineJoin="round";c.lineCap="round";
  return {c,w,h};
}
function write(c,txt,x,y,color=muted,align="left",size=12,font=mono,bold="400"){
  c.fillStyle=color;
  c.font=bold+" "+size+"px "+font;
  c.textAlign=align;c.textBaseline="middle";c.fillText(txt,x,y);
}
function stroke(c,x,y,u,v,color,thickness=1,dash=[]){
  c.beginPath();c.moveTo(x,y);c.lineTo(u,v);
  c.strokeStyle=color;c.setLineDash(dash);c.lineWidth=thickness;c.stroke();c.setLineDash([]);
}
function dot(c,x,y,r,color,border){
  c.beginPath();c.arc(x,y,r,0,2*Math.PI);c.fillStyle=color;c.fill();
  if(border){c.strokeStyle=border;c.lineWidth=1.65;c.stroke();}
}
function rangeOf(series,extra=.08){
  let lo=Infinity, hi=-Infinity;
  for(const s of series) for(const y of s.y) if(Number.isFinite(y)){lo=Math.min(lo,y);hi=Math.max(hi,y);}
  if(!Number.isFinite(lo))throw Error("无可显示记录");
  const margin=(hi-lo||Math.abs(hi)||1)*extra;
  return [lo-margin,hi+margin];
}
function path(c,s,X,Y){
  c.beginPath();
  let down=false;
  for(let i=0;i<s.y.length;i++){
    const y=s.y[i];
    if(y===null||!Number.isFinite(y)){down=false;continue;}
    const x=s.x ? s.x[i] : i/(s.y.length-1);
    if(down)c.lineTo(X(x),Y(y));else c.moveTo(X(x),Y(y));
    down=true;
  }
  c.strokeStyle=s.c;c.lineWidth=s.width||2.1;c.setLineDash(s.dash||[]);
  c.stroke();c.setLineDash([]);
}
function tidy(v,d){
  if(Math.abs(v)<1e-11) return "0";
  if(Math.abs(v)>99999||Math.abs(v)<.001) return v.toExponential(1);
  return (+v.toFixed(d)).toString().replace("-","−");
}
function chart(id,series,opt={}){
  const {c,w,h}=paint(id);
  const mini=opt.mini, small=opt.small||w<415;
  const [a,b]=opt.range||rangeOf(series);
  const [xl,xr]=opt.domain||[0,1];
  const ticks=opt.ticks||lin(xl,xr,small?5:6);
  const decimals=clamp(1-Math.floor(Math.log10(Math.abs(b-a)||1)),0,6);
  const label=opt.yformat||((val)=>tidy(val,decimals));
  const levels=opt.levels||lin(a,b,opt.small?3:5);
  const left=mini?2:Math.max(30,Math.max(...levels.map(v=>String(label(v)).length))*7.5+11);
  const right=mini?w-2:w-(opt.right||18),top=opt.title?33:(mini?4:14),bot=mini?h-4:h-(opt.xlabel?39:24);
  const X=x=>left+(right-left)*x, Y=y=>bot-(bot-top)*(y-a)/(b-a);
  axes.set(id,{left,right});
  if(!mini){
    if(opt.title)write(c,opt.title,4,13,muted,"left",12,sans);
    if(opt.xlabel)write(c,opt.xlabel,(left+right)/2,h-6,muted,"center",12,sans);
    for (const z of levels){
      const y=Y(z);
      stroke(c,left,y,right,y,gridColor,1);
      write(c,label(z),left-8,y,muted,"right",11.75);
    }
    for(const tick of ticks){
      const x=X((tick-xl)/(xr-xl));
      stroke(c,x,top,x,bot,"#e6ecee",1,[2,4]);
      const txt=opt.xformat?opt.xformat(tick):tidy(tick,3);
      write(c,txt,clamp(x,16,w-Math.max(14,txt.length*3.8)),bot+14,muted,"center",11.75);
    }
  }
  if(a<=0&&b>=0) stroke(c,left,Y(0),right,Y(0),"#bdd0d6",1);
  c.save();c.beginPath();c.rect(left-2,top-3,right-left+4,bot-top+6);c.clip();
  for(const r of opt.rules||[]){
    if(r.at!=null)stroke(c,X(r.at),top,X(r.at),bot,r.c||slate,1.1,[3,4]);
    if(r.value!=null)stroke(c,left,Y(r.value),right,Y(r.value),r.c||slate,1.1,[3,4]);
  }
  for(const item of series){
    path(c,item,X,Y);
    if(item.points) for(let j=0;j<item.y.length;j+=item.stride||1){
      if(Number.isFinite(item.y[j]))dot(c,X(j/(item.y.length-1)),Y(item.y[j]),3.45,item.c,"white");
    }
  }
  c.restore();
  if(opt.cursor!=null){
    const f=opt.cursor,X0=X(f/(series[0].y.length-1));
    stroke(c,X0,top,X0,bot,"#7899a5",1.2,[3,3]);
    for(const item of series)if(Number.isFinite(item.y[f])&&!item.nodot)
      dot(c,X0,Y(item.y[f]),mini?3:4.15,item.c,"#fff");
  }
  if(opt.captions)for(const [val,caption,color] of opt.captions)write(c,caption,right-6,Y(val),color,"right",12,sans,"600");
}
function readFraction(id,event){
  const {left,right}=axes.get(id);
  const x=event.clientX-$(id).getBoundingClientRect().left;
  return clamp((x-left)/(right-left),0,1);
}
function bindDrag(id,choose){
  const el=$(id);
  el.addEventListener("pointerdown",e=>{
    if(e.button!==0)return;
    el.setPointerCapture(e.pointerId);choose(readFraction(id,e),e);
  });
  el.addEventListener("pointermove",e=>{
    if(el.hasPointerCapture(e.pointerId))choose(readFraction(id,e),e);
  });
}

// Geometry encodes only A(x,t). The colour scale is fixed across the three loads.
function rgb(x){
  const stops=[[-6,[70,130,255]],[-2.7,[50,186,229]],[0,[70,167,177]],
    [1.7,[115,224,185]],[3.8,[255,210,112]],[6,[253,137,79]],[8,[236,83,70]]];
  const v=clamp(x,-6,8);
  for(let i=1;i<stops.length;i++){
    const [a,A]=stops[i-1],[b,B]=stops[i];
    if(v<=b)return "rgb("+A.map((n,k)=>Math.round(lerp(n,B[k],(v-a)/(b-a)))).join(",")+")";
  }
}
function tube(c,w,left,right,axis,r,p,a){
  const u=choice(), X=f=>lerp(left,right,f);
  const radii=Array.from(a,y=>r*(1+15*(Math.sqrt(y/u.Ad)-1)));
  const fill=c.createLinearGradient(left,0,right,0);
  for(let j=0;j<M;j++)fill.addColorStop(j/end,rgb(p[j]/mmHg));
  const slice=(factor,back=false)=>{
    for(let j=0;j<M;j++){
      const k=back?end-j:j;
      c.lineTo(X(k/end),axis+radii[k]*factor);
    }
  };
  const half=.29;
  // Perspective caps are guides to the one-dimensional data, not measured geometry.
  c.beginPath();c.moveTo(left,axis-radii[0]);slice(-1);
  c.ellipse(right,axis,half*radii[end],radii[end],0,-Math.PI/2,Math.PI/2);
  slice(1,true);
  c.ellipse(left,axis,half*radii[0],radii[0],0,Math.PI/2,3*Math.PI/2);
  c.closePath();
  c.save();c.shadowColor="#010c15a8";c.shadowBlur=13;c.shadowOffsetY=8;c.fillStyle=fill;c.fill();
  c.restore();
  c.save();c.clip();
  const shade=c.createLinearGradient(0,axis-1.1*r,0,axis+1.12*r);
  for(const [f,color] of [[0,"#f8ffff57"],[.075,"#caffff1c"],[.155,"#feffff73"],[.23,"#ffffff29"],
                          [.41,"#feffff00"],[.67,"#07253431"],[.88,"#0520338a"],[1,"#071f3555"]])
    shade.addColorStop(f,color);
  c.fillStyle=shade;c.fillRect(left-r,axis-1.4*r,right-left+2*r,2.8*r);
  c.beginPath();c.moveTo(left,axis-.65*radii[0]);slice(-.65);
  c.lineWidth=1.3;c.strokeStyle="#ecffff38";c.stroke();
  c.beginPath();c.moveTo(left,axis+.88*radii[0]);slice(.88);
  c.lineWidth=.9;c.strokeStyle="#ceffff48";c.stroke();
  for(const s of [.125,.25,.375,.5,.625,.75,.875,1]){
    const radius=radii[Math.round(end*s)];
    c.beginPath();c.ellipse(X(s),axis,half*radius,radius,0,Math.PI/2,Math.PI*1.5);
    c.strokeStyle="#0c4c5f2e";c.lineWidth=1;c.stroke();
    c.beginPath();c.ellipse(X(s),axis,half*radius,radius,0,-Math.PI/2,Math.PI/2);
    c.strokeStyle=s===.5?"#eaffff88":"#e4ffff40";c.stroke();
  }
  c.restore();
  const edge=(k,dx)=>{
    const R=radii[k], x=X(k/end);
    c.beginPath();c.ellipse(x,axis,half*R,R,0,0,Math.PI*2);
    c.strokeStyle="#defdfdb7";c.lineWidth=1.4;c.stroke();
    if(dx){
      c.fillStyle=rgb(p[k]/mmHg);c.fill();
      c.beginPath();c.ellipse(x,axis,half*R*.81,R*.85,0,0,Math.PI*2);
      const inner=c.createLinearGradient(0,axis-R,0,axis+R);
      inner.addColorStop(0,"#052030ed");inner.addColorStop(.68,"#052338a6");inner.addColorStop(1,"#06243561");
      c.fillStyle=inner;c.fill();c.strokeStyle="#e1fff881";c.lineWidth=1;c.stroke();
    }
  };
  edge(0,true);edge(end,false);
  c.beginPath();c.moveTo(left,axis-radii[0]);slice(-1);
  c.strokeStyle="#ebffffab";c.lineWidth=1;c.stroke();
}
function spatial(){
  const {c,w,h}=paint("space"), t=state.frame, f=state.field, u=choice(), k=scale(f);
  const compact=w<550,left=compact?44:64,right=w-(compact?24:43),X=x=>lerp(left,right,x);
  const axis=h*.286,r=clamp((right-left)*.039,14,h*.109);
  const p=values(M,j=>raw(t,j,0)-u.p0),q=values(M,j=>raw(t,j,1)),a=values(M,j=>raw(t,j,2));
  const field=[p,q,a][f], base=f===2?u.Ad:0;
  const y=field.map(v=>(v-base)*k);
  const bounds=[[-6,8],[-3,5],[-.6,.8]][f];
  const [lo,hi]=f===0&&state.unit?bounds.map(v=>v*mmHg):bounds;
  const top=Math.round(h*.53), bottom=h-25;
  const Y=v=>bottom-(bottom-top)*(v-lo)/(hi-lo);
  axes.set("space",{left,right});
  // Different line styles and symbols keep the curves distinguishable in print.
  for(let i=0;i<=8;i++){
    const x=X(i/8);
    const primary=i%4===0;
    stroke(c,x,primary?30:top,x,bottom,primary?"#94cbdb55":"#92b9cb24",1,[3,5]);
    if(!compact||i%2===0)write(c,String(i*u.tube.length*1000/8),x,bottom+16,"#a7c0ce","center",12);
    if(primary){
      const j=i/4;
      write(c,place[j],x,16,"#e1f0f6","center",13,sans,"600");
      dot(c,x,axis-r*1.25-3,2.6,"#a2c7cf");
    }
  }
  if(!compact)write(c,"mm",w-10,bottom+16,"#91afbd","right",11);
  const width=compact?Math.min(60,w*.13):Math.min(113,w*.16);
  if(w>=345){
    const keyX=X(.75)-width/2;
    const grad=c.createLinearGradient(keyX,0,keyX+width,0);
    for(let j=0;j<=14;j++)grad.addColorStop(j/14,rgb(j-6));
    c.fillStyle=grad;c.beginPath();c.roundRect(keyX,13,width,6,3);c.fill();
    write(c,"−6",keyX-5,16,"#b9d6dc","right",10.5);
    write(c,"+8",keyX+width+5,16,"#b9d6dc","left",10.5);
  }
  tube(c,w,left,right,axis,r,p,a);
  const yTicks=(f===0&&state.unit?[-750,-375,0,375,750]:f===0?[-6,-3,0,3,6]:f===1?[-2,0,2,4]:[-.6,-.3,0,.3,.6]);
  for(const v of yTicks){
    stroke(c,left,Y(v),right,Y(v),v?"#bbddec24":"#bbddec6b",v?1:1.15);
    write(c,tidy(v,1),left-10,Y(v),"#abc5d1","right",11.5);
  }
  write(c,["Δp","Q","ΔA"][f]+"  /  "+unit(f),left,top-13,"#a7c6d4","left",12,sans);
  write(c,compact?"位置 x / mm":"距入口 x",right,top-13,"#a7c6d4","right",12,sans);
  const shade=c.createLinearGradient(0,top,0,bottom);
  shade.addColorStop(0,"#39dcc061");shade.addColorStop(.65,"#39dcc01f");shade.addColorStop(1,"#39dcc004");
  c.fillStyle=shade;c.beginPath();c.moveTo(left,Y(0));
  y.forEach((v,i)=>c.lineTo(X(i/end),Y(v)));
  c.lineTo(right,Y(0));c.closePath();c.fill();
  if(f===0){
    const plus=p.map((v,j)=>(v+u.Zc*q[j])*.5*k);
    const minus=p.map((v,j)=>(v-u.Zc*q[j])*.5*k);
    path(c,line(plus,"#8ebcff",{dash:[4,5],width:1.8}),X,Y);
    path(c,line(minus,apricot,{dash:[7,4],width:2.4}),X,Y);
  }
  path(c,line(y,mint,{width:2.85}),X,Y);
  if(f===0){
    const minus=p.map((v,j)=>(v-u.Zc*q[j])*.5*k);
    path(c,line(minus,apricot,{dash:[6,6],width:1.5}),X,Y);
  }
  if(f===1&&state.clock){
    const o=rng(M).map(j=>observed(t,j));
    if(o[0]!==null) path(c,line(o.map(n=>n*k),apricot,{dash:[5,5]}),X,Y);
  }
  const index=state.probe;
  const cursor=X(index/end);
  stroke(c,cursor,top,cursor,bottom,"#dcf5fcaa",1,[3,4]);
  dot(c,cursor,Y(y[index]),4.6,mint,"#0e3546");
  const realValue=f===0?raw(t,index,0)*k:field[index]*k;
  text("probeValue",`${Math.round(index*u.tube.length*1000/end)} mm  ·  ${["p","Q","A"][f]} ${number(realValue,f===0&&state.unit?1:3)} ${unit(f)}`);
  $("space").setAttribute("aria-valuenow",String(index));
  $("space").setAttribute("aria-valuetext",$("probeValue").textContent);
}
function traces(){
  const f=state.field, k=scale(f), t=state.frame;
  const zero=state.zero && f!==2, delay=state.clock && f===1;
  const lines=stations.map(j=>values(N,i=>raw(i,j,f)*k));
  const zeroSeries=values(N,i=>at(i,f)*k);
  const extra=delay?stations.map(j=>rng(N).map(i=>observed(i,j)==null?null:observed(i,j)*k)):[];
  const limits=rangeOf([...lines,...(zero?[zeroSeries]:[]),...extra].map(y=>line(y,"")),.085);
  stations.forEach((j,l)=>{
    const series=[line(lines[l],aqua,{width:2.25})];
    if(zero)series.push(line(zeroSeries,slate,{width:1.6,dash:[3,5],nodot:true}));
    if(delay)series.push(line(extra[l],orange,{width:1.95,dash:[6,4]}));
    text("now"+l,number(lines[l][t],f===0&&state.unit?1:3)+" "+unit(f));
    chart("trace"+l,series,{range:limits,cursor:t,domain:[0,50],ticks:[0,10,20,30,40,50],small:true});
  });
  const actual=values(N,i=>raw(i,mid,1)*1e6);
  const reported=rng(N).map(i=>observed(i,mid)==null?null:observed(i,mid)*1e6);
  chart("offsetChart",[line(actual,aqua),line(reported,orange,{dash:[5,4],width:1.65})],{mini:true,cursor:t});
}
// Every colour is sampled from the same immutable pressure field as the line plot.
const maps=new Map();
function travel(){
  const {c,w,h}=paint("travel"), t=state.frame, j=state.probe, u=choice();
  const left=38,right=w-16,top=31,bottom=h-40;
  const x=i=>lerp(left,right,i/(N-1)), y=k=>lerp(bottom,top,k/end);
  if(!maps.has(state.load)){
    const a=document.createElement("canvas");
    a.width=N;a.height=M;
    const ctx=a.getContext("2d");
    for(let i=0;i<N;i++)for(let k=0;k<M;k++){
      ctx.fillStyle=rgb((raw(i,k,0)-u.p0)/mmHg);
      ctx.fillRect(i,end-k,1,1);
    }
    maps.set(state.load,a);
  }
  axes.set("travel",{left,right,top,bottom});
  c.save();c.beginPath();c.rect(left,top,right-left,bottom-top);c.clip();
  c.drawImage(maps.get(state.load),.5,.5,N-1,M-1,left,top,right-left,bottom-top);
  const center=lab.gaussian_peak_s*1000/stepMs, flight=u.tube.length*1000/u.cd/stepMs;
  for(let k=0;k<=2;k++){
    const a=k%2?end:0;
    stroke(c,x(center+k*flight),y(a),x(center+(k+1)*flight),y(end-a),"#143b54c4",1.45,[4,5]);
  }
  stroke(c,x(t),top,x(t),bottom,"#fff",1.85);
  stroke(c,left,y(j),right,y(j),"#fff",1.25);
  c.restore();
  for(let k=0;k<=4;k++)write(c,String(k*20),left-8,y(end*k/4),muted,"right",11.5);
  for(let k=0;k<=5;k++)write(c,String(k*10),x((N-1)*k/5),bottom+15,muted,"center",11.5);
  write(c,"距入口 / mm",left,13,muted,"left",12,sans);
  write(c,"时间 / ms",(left+right)/2,h-6,muted,"center",12,sans);
  dot(c,x(t),y(j),5,fg,"white");
  const show=(v,f)=>number(v*scale(f),f===0&&state.unit?2:4)+" "+unit(f);
  const pc=at(t,3), q=raw(t,end,1), qd=at(t,4);
  text("mapValue",String(j)+" mm  ·  Δp "+show(raw(t,j,0)-u.p0,0));
  text("mapTime",number(t*stepMs,3)+" ms");
  $("travel").setAttribute("aria-label",$("mapTime").textContent+" · "+$("mapValue").textContent+"。左右调时间，上下调位置");
  html("terminal",pair("出口压力 pʟ",show(raw(t,end,0),0))+pair("近端压降 RₚQʟ",show(u.load.rp*q,0))+
       pair("储腔压力 p꜀",show(pc,0))+pair("出口流量 Qʟ",show(q,1))+
       pair("远端流出 Qd",show(qd,1))+pair("储腔净流入",show(q-qd,1)));
}
function frame(){
  if(!hasLayout())return;
  slider("time",state.frame);
  text("readTime",number(stepMs*state.frame,3)+" ms");
  $("time").setAttribute("aria-valuetext",$("readTime").textContent);
  $("prev").disabled=state.frame===0;
  $("next").disabled=state.frame===N-1;
  spatial();traces();travel();
}
function waves(){
  const f=state.field, u=choice(), ratio=u.load.rp/u.Zc;
  slider("delay",state.lag);
  $("switch").setAttribute("aria-checked",String(state.clock));
  text("readDelay",state.clock?signed(state.lag,2)+" ms":"预设 "+signed(state.lag,2)+" ms");
  $("delay").classList.toggle("inactive",!state.clock);
  $("delay").title="拖动可启用偏移。正值让观测变晚。";
  text("ratio",number(ratio,2));text("reflection",signed((ratio-1)/(ratio+1),2));
  text("loadCopy",["低阻使首个压力回波反相。中点流量在回波到达时仍可能为正。",
    "近端阻力匹配特征阻抗，高频回波很小。储压仍会随时间变化。",
    "高阻使首个压力回波同相。观察回波经过中点时的短暂逆流。"][state.load]);
  text("tubeNote","着色为 Δp（mmHg） · 半径变化放大 15 倍");
  html("spaceLegend",f===0?tag("静压变化",mint)+tag("前行近似","#8ebcff","dashed")+tag("回波近似",apricot,"dashed"):
    tag(f===1?"物理流量":"面积变化",mint)+(state.clock&&f===1?tag("观测流量",apricot,"dashed"):""));
  html("offsetLegend",tag("真值",aqua)+tag(state.clock?"观测":"同步观测",orange,"dashed"));
  text("stationAxis",unit(f));
  html("timeLegend",tag("1D "+labels[f],aqua)+(state.zero&&f!==2?tag(f===0?"0D 入口压力":"0D 流入量",slate,"dotted"):"")+
      (state.clock&&f===1?tag("观测流量",orange,"dashed"):""));
  $("showZero").checked=state.zero&&f!==2;
  $("showZero").disabled=f===2;
  text("historyNote","横轴为时间（ms），点击曲线可定位。"+
     (f===2?"0D 无截面，面积仅显示 1D。":"0D 为同一入口流量下的端部模型，无空间坐标。")+
     (state.clock?"观测越过记录窗口时留空。":""));
  frame();
}
let animation=0,last=0,part=0;
function playIcon(on){
  $("play").querySelector("use").setAttribute("href","#ic-"+(on?"pause":"play"));
  $("play").setAttribute("aria-label",on?"暂停":"播放");
}
function pause(){
  state.playing=false;
  cancelAnimationFrame(animation);playIcon(false);
}
function tick(now){
  if(!state.playing)return;
  if(!hasLayout()){last=now;animation=requestAnimationFrame(tick);return;}
  part+=Math.min(now-last,100)*(N-1)/10000*state.speed;
  last=now;
  if(part>=1){
    state.frame=Math.min(N-1,state.frame+Math.floor(part));
    part%=1;frame();
    if(state.frame===N-1){pause();return;}
  }
  animation=requestAnimationFrame(tick);
}
function play(){
  if(state.playing){pause();return;}
  if(state.frame===N-1)state.frame=0;
  state.playing=true;
  part=0;last=performance.now();playIcon(true);frame();
  animation=requestAnimationFrame(tick);
}
function seek(n){pause();state.frame=clamp(Math.round(n),0,N-1);frame();}

// The periodic comparison and the small-signal decision matrix use different drives.
function isolated(y,f){
  if(!f)return y;
  const n=y.length,theta=2*Math.PI*f/n,m=mean(y);
  let s=0,c=0;
  for(let i=0;i<n;i++){
    s+=(y[i]-m)*Math.sin(i*theta)*2/n;
    c+=(y[i]-m)*Math.cos(i*theta)*2/n;
  }
  return y.map((_,i)=>s*Math.sin(i*theta)+c*Math.cos(i*theta));
}
const toneHz=[0,1,2,7], caseKeys=["C-match","C-raw","C-pressure"];
function cycleSignals(){
  const curve=data.cycle[state.cycleType];
  const one=col(curve,1+3*state.where+state.what);
  const zero=col(curve,10+state.what);
  return [one,zero];
}
function cycles(){
  const c=state.cycleType,f=state.what,k=scale(f),hz=toneHz[state.freq];
  const [a,b]=cycleSignals(),model=data.models[c],metric=model.metrics[keys[state.where]+"_"+(f?"q":"p")];
  const prefix=hz?"去均值 · "+hz+" Hz 分量":"完整波形";
  const tone=metric.harmonics[String(hz||7)];
  html("cycleLegend",tag("1D "+place[state.where],aqua)+tag("0D 集总值",slate,"dashed"));
  chart("cyclePlot",[line(isolated(b,hz).map(v=>v*k),slate,{dash:[5,5]}),
    line(isolated(a,hz).map(v=>v*k),aqua,{width:2.6})],{domain:[0,(a.length-1)/a.length],ticks:[0,.2,.4,.6,.8,.999],
      xformat:t=>t>.99?"1":String(t),title:prefix+"  /  "+unit(f),xlabel:"周期时间 / s"});
  html("cycleRead",`<h3>${place[state.where]}${labels[f]} · 全周期</h3>`+
    pair("1D 均值",number(metric.one_mean_SI*k,3)+" "+unit(f))+
    pair("0D 均值",number(metric.zero_mean_SI*k,3)+" "+unit(f))+
    pair("均值相对差",percent(metric.mean_error),metric.mean_pass?"goodText":"badText"));
  html("tones",`<h3>${hz||7} Hz 的交流分量</h3><div id="freq" class="segment" aria-label="显示完整周期或单独频率"></div>`+
    pair("增益比 0D / 1D",number(tone.gain_ratio,4))+
    pair("相位差 0D − 1D",signed(tone.phase_deg,2)+"°"));
  segment("freq","freq",["完整","1 Hz","2 Hz","7 Hz"],cycles);syncButtons();
  const matched=data.properties.matched_Rp;
  const note=[
    `固定入口流量。原近端阻力 4 已计入管阻，按稳态方程减至 ${number(matched,4)} mmHg·s/mL。两者均值接近时，沿程交流分量仍会受反射和储量影响。`,
    `保持原 Rₚ = 4 mmHg·s/mL 后再加一段有黏管，管阻会重复计算。此时 1D 平均入口压为 ${number(model.mean_inlet_mmHg,3)} mmHg，匹配后为 ${number(data.models[0].mean_inlet_mmHg,3)} mmHg。`,
    `固定入口压力，使用静态匹配阻力。入口压力受驱动约束，流量由动态负载与弹性管共同决定。此时 1D 的平均入口流量为 ${number(model.mean_inlet_ml_s,4)} mL/s。`];
  text("cycleCopy",note[c]+(state.where===0&&((c!==2&&f===1)||(c===2&&f===0))?" 当前输出是给定边界，两条线应重合。":""));
  matrix();
}
function selectedDecision(){
  return data.decision.filter(r=>+r.rp_old===state.rp && +r.x_over_L===pos[state.where] &&
    +r.lag_bound_ms===state.bound && r.output===(state.what?"q":"p"));
}
function matrix(){
  const q=selectedDecision(),d=cfg.decision;
  const scheme={"0D":["good","0D","0D 够用"],"1D":["bad","1D","需要 1D"],ambiguous:["unknown","?","无法判别"]};
  const headings=d.frequencies_Hz.map(f=>`<th scope="col">${f}<span class="freqUnit"> Hz</span></th>`).join("");
  const rows=d.lengths_mm.map(length=>{
    const cells=d.frequencies_Hz.map(f=>{
      const r=q.find(row=>+row.L_mm===length&&+row.f_Hz===f);
      const [cl,mark,text]=scheme[r.decision];
      return `<td><button class="${cl}" aria-label="${length} 毫米 ${f} 赫兹 ${text}" data-length="${length}" data-frequency="${f}" aria-pressed="${length===state.length&&f===state.hz}">${mark}</button></td>`;
    });
    return `<tr><th scope="row">${length} mm</th>${cells.join("")}</tr>`;
  });
  html("grid",`<thead><tr><th>管长</th>${headings}</tr></thead><tbody>${rows.join("")}</tbody>`);
  text("mapLabel",place[state.where]+labels[state.what]+" · 增益 ≤ 3% 且相位 ≤ 3°");
  decisionRead(q,scheme);
}
function decisionRead(q,scheme){
  const r=q.find(row=>+row.L_mm===state.length&&+row.f_Hz===state.hz);
  const err=Math.abs(+r.gain_ratio_0D_over_1D-1);
  html("decisionRead",`<b>${r.L_mm} mm · ${r.f_Hz} Hz，${scheme[r.decision][2]}</b>　增益误差 ${percent(err)}，相位差 ${signed(+r.phase_0D_minus_1D_deg,2)}°，时钟引入 ±${number(+r.phase_uncertainty_deg,2)}°。已扣管阻的 Rₚ 为 ${number(+r.rp_matched,4)} mmHg·s/mL。`);
}
function commonSignals(){
  const cc=data.common.config, x=cc.x_m;
  const far=data.common.far_delay_ms/1000;
  const delta=far-x[1]/state.velocity;
  const t=values(401,i=>(30+i*.15)/1000);
  const wave=lag=>t.map(z=>Math.exp(-(((z-cc.pulse_t0_s-lag)/cc.gaussian_scale_s)**2)));
  return {delta,t,near0:wave(x[0]/cc.speed_m_s+cc.delta_ms/1000),near1:wave(x[0]/state.velocity+delta),
    far0:wave(far),far1:wave(x[1]/state.velocity+delta)};
}
function clocks(){
  const c=data.common, cc=c.config, s=commonSignals(), use=state.near;
  slider("velocity",state.velocity);
  text("trialV",number(state.velocity,1)+" m/s");
  const lift=x=>x.map(v=>v+1.35);
  const series=[line(s.far0,aqua,{width:3.6}),line(s.far1,apricot,{dash:[5,5],width:2.3})];
  if(use)series.push(line(lift(s.near0),blue,{width:2.8}),line(lift(s.near1),orange,{dash:[5,4]}));
  html("commonLegend",tag("80 mm 记录",aqua)+(use?tag("40 mm 记录",blue):"")+tag("替代假设",orange,"dashed"));
  chart("commonPlot",series,{range:use?[-.1,2.55]:[-.05,1.14],domain:[30,90],ticks:[30,40,50,60,70,80,90],
    levels:use?[0,1,1.35,2.35]:[0,.25,.5,.75,1],yformat:v=>v>1.1?tidy(v-1.35,1):tidy(v,2),
    captions:use?[[2.24,"40 mm",blue],[.85,"80 mm",aqua]]:[[.85,"80 mm",aqua]],
    xlabel:"时钟读数 / ms",title:"压力脉冲 · 归一幅值",rules:[{at:(cc.pulse_t0_s*1000+c.far_delay_ms-30)/60}]});
  const dx=(cc.x_m[1]-cc.x_m[0])*1000;
  const nearDelta=(cc.x_m[0]/state.velocity+s.delta-cc.x_m[0]/cc.speed_m_s-cc.delta_ms/1000)*1000;
  html("commonRead",pair("为保持远端重合，δ 取",signed(s.delta*1000,3)+" ms")+
    pair("80 mm 总滞后",number(c.far_delay_ms,3)+" ms")+
    (use?pair("40 mm 峰时差",signed(nearDelta,3)+" ms",Math.abs(nearDelta)<1e-8?"goodText":"badText")+
       pair("两点实测时差",number(c.physical_transit_ms,3)+" ms"):
       pair("可行时差范围",number(c.feasible_ms[0],2)+" 至 "+number(c.feasible_ms[1],2)+" ms")));
  text("commonCopy",use?
    `替代波速预言两点相差 ${number(dx/state.velocity,3)} ms。两点共钟时，实测时差等于间距除以波速，从而得到 ${number(dx/c.physical_transit_ms,2)} m/s 及 ${signed(cc.delta_ms,1)} ms。若时钟独立，还需校准两台仪器的相对偏移。`:
    "完全匹配的无黏线性管，单点曲线只含 x/c + δ。拖动波速时，80 mm 的两条曲线始终重合。再加一个共钟测点，检查同样的假设能否解释两处数据。");
  const wrap=c.trials[0].cross_spectrum.at(-1);
  text("timeWrap",`互谱相位有整周歧义。${wrap.Hz} Hz 的周期为 ${wrap.period_ms} ms，真实 ${number(wrap.true_ms,3)} ms 可读成 ${signed(wrap.signed_apparent_ms,3)} ms。上图是解析反例的压力波形，时间从激励前 20 ms 开始截取。`);
  fit(); phase(); design(); skewPlot();
}
const selectFit=()=>data.fit.find(r=>r.model===["0D","1D"][state.fitModel] &&
  r.rate===cfg.clock.rates_Hz[state.fitRate] && r.lag===cfg.clock.delays_ms[state.fitLag] &&
  r.amp===cfg.clock.second_mmHg[state.fitAmp]);
function fit(){
  const r=selectFit(), c=r.fixed, free=r.free;
  const score=r.profile.map(row=>row[2]===null?null:Math.log10(1+row[2]));
  const loss=r.profile.map(row=>row[3]===null?null:100*row[3]);
  const level=Math.log10(1+3.841458820694124);
  // Both panels keep their own physical axis. The profile uses log(1 + score).
  const {w,h}=paint("profilePlot"), el=$("profilePlot");
  const left=47, right=w-14;
  const ctx=el.getContext("2d");
  const X=x=>lerp(left,right,x);
  function panel(values,top,bottom,caption,color,target){
    const limit=Math.max(...values.filter(Number.isFinite),target||0,.015)*1.11;
    const Y=y=>bottom-(bottom-top)*y/limit;
    for(const k of [0,.5,1]){
      stroke(ctx,left,Y(limit*k),right,Y(limit*k),gridColor);
      write(ctx,tidy(limit*k,limit<10?2:1),left-8,Y(limit*k),muted,"right",11);
    }
    write(ctx,caption,2,top-17,fg,"left",12,sans);
    if(target)stroke(ctx,left,Y(target),right,Y(target),"#838e95",1.1,[3,3]);
    for(let i=0;i<=6;i++){
      stroke(ctx,X(i/6),top,X(i/6),bottom,"#dbe5e7",1,[2,4]);
      if(!target)write(ctx,String(i*10-30),X(i/6),bottom+14,muted,"center",11.5);
    }
    stroke(ctx,X((r.lag+30)/60),top,X((r.lag+30)/60),bottom,violet,1.2,[4,3]);
    path(ctx,line(values,color,{width:2.35}),X,Y);
    if(values[60]!=null)dot(ctx,X(.5),Y(values[60]),4.4,color,"white");
  }
  panel(score,33,h*.43,"无噪加权代价  log₁₀(1 + χ²)",aqua,level);
  panel(loss,h*.43+43,h-38,"7 Hz 预测误差 / %",orange,null);
  write(ctx,"假设时差 δ / ms",(left+right)/2,h-6,muted,"center",12,sans);
  html("profileLegend",tag("流量拟合",aqua)+tag("保留频率",orange)+tag("实际时差",violet,"dashed"));
  const bias=100*(c.estimate[2]/r.truth[2]-1);
  html("fitRead",`<h3>强制同步反演</h3>`+
    pair("顺应性偏差",signed(bias,2)+"%",Math.abs(bias)>1?"badText":"")+
    pair("无噪加权代价",fmt(c.score))+
    pair("7 Hz 预测误差",percent(c.holdout_relative))+
    '<div class="rule"></div><h3>放开时差参数</h3>'+
    pair("灵敏度矩阵秩",r.rank+" / 4")+
    pair("局部标准差下界",r.bound==null?"欠定":number(r.bound,2)+" ms")+
    (free?pair("含噪估计标准差",number(free.sd,2)+" ms")+
      pair("触边 / 失败",free.edge+" / "+free.failed):pair("唯一解","无法给出","badText")));
  text("fitCopy",(!free?"仅有直流与单频，多个时差和 RCR 参数能解释同一观测。近零残差也可能伴随很大的外推误差。":
    `第二频率使局部秩达到 4。${r.bound>cfg.clock.max_sd_ms?"时差精度仍超出 2 ms 预算。":"局部时差标准差下界在 2 ms 预算内，仍需看重复试验。"}含噪时差中间 95% 落在 ${number(free.interval[0],2)} 至 ${number(free.interval[1],2)} ms。`)+
    " 图中圆点对应假设同步，上图灰色虚线是代价增量 3.84 的参考。");
}
function phase(){
  const p=data.phase;
  text("phaseRead","全幅非线性压力驱动 · 出口流量 7 Hz · 相位差转换为等效时差，负值表示超前。");
  const rows=data.budget.filter(r=>r.model==="C-pressure"&&r.station==="out"&&r.field==="Q"&&+r.Hz===7);
  const obs=p.nonlinear_device.find(v=>v.delta_ms===5&&v.hz===240);
  table("phaseTable",["网格","时间步 / μs","相对细网 / ms","细网相对线性 / ms","相对线性总差 / ms"],
    rows.map(r=>[r.n+" 格",number(+r.dt_s*1e6,3),sci(+r.relative_to_fine_ms),number(+r.fine_minus_linear_ms,4),
      number(+r.net_minus_linear_ms,4)]));
  text("deviceRead","另做一次仪器试验。对 400 格原步长结果以 240 Hz 取样。仅将流量观测延后 5 ms，出口 7 Hz 观测相对真值滞后 "+
       number(obs.shifts.out_7Hz.q_instrument.lag_ms,4)+" ms。用入口压力与入口流量按线性模型反演，估得 "+
       number(obs.estimate[3],4)+" ms，入口 7 Hz 保留预测误差为 "+percent(obs.forecast_rel)+"。");
}
function design(){
  const hz=cfg.clock.rates_Hz[state.jointRate];
  const selected=data.design.rows.filter(r=>r.hz===hz&&r.unknown_speed===Boolean(state.freeC));
  const layouts=["inlet","duplicate_inlet","inlet_terminal"];
  const names=["一个入口测点","入口同址双测","入口与出口各一"];
  const extract=(l,a)=>selected.find(r=>r.layout===l&&r.second_mmHg===a);
  const observed=state.designMode===1;
  const runs=data.sensors.table.filter(r=>r.hz===hz&&r.unknown_speed===Boolean(state.freeC)&&!r.separate&&r.extra_ms===0);
  const trial=r=>runs.find(t=>r.layout===t.layout&&r.second_mmHg===t.second_mmHg);
  const sd=r=>observed?trial(r).lag1_sd_ms:r.delay_sd_ms;
  const show=r=>{
    const t=trial(r),v=sd(r);
    const body=r.rank<r.n?"欠秩":v==null?"无有效估计":number(v,3)+" ms";
    const style=v==null?"rankDef":v<=cfg.clock.max_sd_ms?"ok":"wideBound";
    const label=observed&&t.trials?"触边 "+t.edge_count+" · 失败 "+(t.trials-t.successful):r.rank+" / "+r.n;
    return '<b class="'+style+'">'+body+'</b><small>'+label+'</small>';
  };
  table("designTable",["流量通道","无二次谐波","0.25 mmHg","4 mmHg"],layouts.map((l,i)=>
    [names[i],...cfg.clock.second_mmHg.map(a=>show(extract(l,a)))]));
  const estimates=layouts.map(l=>sd(extract(l,4))).map(v=>v==null?"无有效估计":number(v,3)+" ms");
  text("designRead",(state.freeC?"同时估计波速，未知量有五个。":"固定波速 6 m/s，未知量有四个。")+
    (observed?data.sensors.samples+" 次含噪估计的样本标准差。":"局部标准差下界，旁列矩阵秩与未知数个数。")+
    "在 "+hz+" Hz 采样、4 mmHg 二次谐波下，单个入口测点为 "+estimates[0]+"。再加一个独立通道，同址时为 "+
    estimates[1]+"，放在出口时为 "+estimates[2]+"。后两项的样本总数相同。"+
    (observed?"触边可能压缩标准差，需同时考察偏差。":"下界只反映模型内的信息量。"));
}

function skewPlot(){
  const s=data.sensors, amp=cfg.clock.second_mmHg[state.skewAmp+1], skew=state.skew-1;
  const all=s.table.filter(r=>r.layout==="inlet_terminal"&&r.unknown_speed&&r.hz===240&&r.second_mmHg===amp);
  const pair=[false,true].map(mode=>all.find(r=>r.extra_ms===skew&&r.separate===mode));
  const names=["强制共钟","分别估计"];
  const base=data.design.delay_ms;
  text("skewInfo","探索试验 · 入口流量计晚 "+base+" ms，出口晚 "+(base+skew)+" ms，压力已知。两端各放一台流量计，均按 240 Hz 采一周期，同时估计波速。各设置共用 "+s.samples+" 组配对噪声，2 Hz 幅值 "+amp+" mmHg。");
  text("skewFailures","全表 "+s.total.toLocaleString("en-US")+" 次含噪反演 · "+s.edges.toLocaleString("en-US")+" 次触边 · "+s.failed_starts+" 个初值未收敛 · "+s.failures+" 次反演全部初值失败");
  if(pair.some(r=>r.lag1_sd_ms==null)){
    text("skewPlot","没有足够的有效试验。");text("skewTable","");text("skewRead","请检查导出的失败记录。");return;
  }
  const span=Math.max(1,Math.ceil(Math.max(...all.flatMap(r=>[Math.abs(r.lag1_p025_ms-base),Math.abs(r.lag1_p975_ms-base),Math.abs(r.lag1_bias_ms)]))));
  const toPercent=t=>50+50*t/span;
  const tracks=pair.map((r,i)=>{
    const left=toPercent(r.lag1_p025_ms-base), right=toPercent(r.lag1_p975_ms-base);
    const avg=toPercent(r.lag1_bias_ms);
    return '<div class="errRow"><span>'+names[i]+'</span><div class="errTrack"><div style="left:'+left+'%;width:'+(right-left)+'%"></div><i style="left:'+avg+'%"></i></div><strong>'+signed(r.lag1_bias_ms,3)+' ms</strong></div>';
  }).join("");
  html("skewPlot",tracks+'<div class="errRow"><div class="ticks"><span>−'+span+' ms</span><span>0</span><span>+'+span+' ms</span></div></div>');
  table("skewTable",["时钟假设","入口时差均值","中间 95% 区间 / ms","标准差 / ms","波速均值","7 Hz 误差中位数","触边 / 失败"],
    pair.map((r,i)=>[names[i],number(r.lag1_bias_ms+base,3)+" ms",number(r.lag1_p025_ms,2)+" 至 "+number(r.lag1_p975_ms,2),
      number(r.lag1_sd_ms,3),number(cfg.renal.c_d_m_s+r.c_bias_m_s,3)+" m/s",number(100*r.holdout_median,2)+"%",r.edge_count+" / "+(r.trials-r.successful)]));
  const [u,v]=pair;
  text("skewRead","真实钟差 "+signed(skew,1)+" ms。分别估计后，出口减入口的平均估计为 "+signed(v.estimated_separation_ms,3)+
    " ms，标准差 "+number(v.separation_sd_ms,3)+" ms。入口时差的均方根误差从 "+number(u.lag1_rmse_ms,3)+" 变为 "+
    number(v.lag1_rmse_ms,3)+" ms。横条给出重复试验的分位区间。7 Hz 全程留作预测。");
}

const fieldNames=["中点压力","中点流量","半径变化","全段压降"];
const fieldUnits=["kPa","mL/s","mm","kPa"];
const originKeys=["control","registered","exploratory"];
const aRows=()=>data.a[state.viscosity?"A-wet":"A-dry"];
function verifyBench(){
  const s=data.summary, max=s.maxima;
  html("totals",[[s.jobs,"主计算工况"],[s.steps.toLocaleString("en-US"),"累计时间步"],
    [sci(max.prefix_rel),"最大前缀守恒残差"],[number(max.max_cfl,4),"最大实际 CFL"]]
    .map(([val,label])=>`<div><strong>${val}</strong><small>${label}</small></div>`).join(""));
  const a=aRows(), dx=a.filter(r=>r.div===1), wet=state.viscosity===1;
  const selected=dx.at(-1), series=[line(dx.map(r=>Math.log10(100*r.p)),aqua,{points:true})];
  if(!wet)series.push(line(dx.map(r=>Math.log10(100*r.p_exact)),orange,{points:true}));
  const lo=Math.floor(Math.min(...series.flatMap(q=>q.y))),hi=Math.ceil(Math.max(...series.flatMap(q=>q.y)));
  html("gridLegend",tag(wet?"线性有黏参考":"线性平移参考",aqua)+(wet?"":tag("非线性特征解",orange)));
  chart("converge",series,{domain:[0,dx.length-1],ticks:rng(dx.length),xformat:t=>String(dx[t].n),
    range:[lo-.15,hi+.12],levels:lin(lo,hi,hi-lo+1),yformat:y=>String(10**y)+"%",
    title:"出口压力去均值 L₂ 误差 · 对数轴",xlabel:"空间单元数"});
  html("convergeRead","<h3>最细空间网格 · 原时间步</h3>"+
    pair("峰间到时",number(selected.time,6)+" s")+
    pair("相对 L/c 偏差",signed(selected.err*100,4)+"%")+
    pair("出口峰值损失",percent(selected.loss))+
    pair(wet?"后向 / 前向分量":"表观伪反射",number(selected.reflect*100,4)+"%")+
    `<p>${wet?"黏性会产生尾迹和物理后向分量，不能把全部后向压力算作数值反射。":
    "微小但有限的振幅会使波形变陡。线性误差出现平台时，非线性特征参考仍显示收敛。"}</p>`);
  table("convergeTable",["单元","步长倍数","步数","到时 / s","峰值损失","线性 L₂","非线性 L₂"],
    a.map(r=>[r.n,"1 / "+r.div,r.steps,number(r.time,6),percent(r.loss),percent(r.p),r.p_exact==null?"不适用":percent(r.p_exact)]),dx.length-1);
  text("convergeCopy","10 m 直管，入口高斯流量峰值 1 mL/s。误差按原时间轴计算。最后两行仅缩短时间步，用于区分空间与时间离散。");
  benchmarkB();
  html("receipt",`<p>主分析采用 ${s.jobs} 个工况、${s.windows} 个时间窗口。逐步、前缀、终值守恒残差最大值分别为 ${sci(max.step_rel)}、${sci(max.prefix_rel)}、${sci(max.final_rel)}。各管段、储腔及总量分别以当窗绝对入口体积为分母。验收上限 10⁻⁶。最大边界归一化失配 ${sci(max.max_bc)}。</p>
    <p>合成支路的管长、半径与材料参数是研究设定，与参考人体图谱及端面网格没有对应关系。这是数值与基准核验，尚无临床验证。相位差不能直接诊断设备误差。</p>
    <p>预注册版本 abc2dc8 · 求解器版本 2e4fcb6 · 探索性登记 94eaa5a<br>配置 SHA-256　<code>${data.config_sha256}</code><br>求解模块清单 SHA-256　<code>${data.solver_sha256}</code></p>`);
}
function benchmarkB(){
  const f=state.benchField,j=state.origins;
  const key=originKeys[j], ref=col(data.b,1+3*f);
  const i=[3+3*f,2+3*f,13+f][j],y=col(data.b,i),x=col(data.b,0);
  const meta=data.origin[key], error=meta.errors_pct;
  const vals=["p","q","dr","dp"];
  const field=vals[f], label=fieldNames[f];
  const strict=cfg.carotid.printed_summary_percent,local=cfg.carotid.local_RMS_percent;
  const v=error[field].RMS;
  html("refLegend",tag("作者 3D 参考",slate,"dashed")+tag("本地 1D",aqua));
  chart("refPlot",[line(y,aqua,{width:2.4}),line(ref,slate,{dash:[3.5,4.5],width:1.85})],
    {domain:[0,x.at(-1)],ticks:[0,.2,.4,.6,.8,1],title:label+" / "+fieldUnits[f],xlabel:"周期内时间 / s"});
  html("refRead",`<h3>${label} · ${Math.round(meta.add_s*1000)} ms</h3>`+
    pair("RMS 误差",number(v,4)+"%")+
    pair("局部方案 < "+local[field]+"%",v<local[field]?"通过":"超限",v<local[field]?"goodText":"badText")+
    pair("正文概括 < "+strict[field]+"%",v<strict[field]?"通过":"超限",v<strict[field]?"goodText":"badText")+
    `<p>${["零偏移保留为负对照。3D 的周期零点与未移相输入有差异。","55 ms 来自作者入流文件，属于主分析。半径变化未达到正文概括的 1% 要求。","56 ms 是云端对照表格后提出的探索值。已从初态重算，主结果仍为 55 ms。"][j]}</p>`);
  table("refTable",["输出","RMS / %","最大 / %","收缩峰 / %","舒张谷 / %","局部门槛"],
    vals.map((k,i)=>[fieldNames[i],...["RMS","MAX","SYS","DIAS"].map(x=>number(error[k][x],4)),
       `<span class="${error[k].RMS<local[k]?"goodText":"badText"}">${error[k].RMS<local[k]?"通过":"超限"}</span>`]),f);
}
function render(){
  if(document.body.dataset.ready==="failed" || !hasLayout())return;
  [waves,cycles,clocks,verifyBench][state.page]();
}
function navigate(page){
  pause();state.page=page;
  document.querySelectorAll(".page").forEach((e,i)=>e.hidden=i!==page);
  document.querySelectorAll("[data-page]").forEach((b,i)=>{
    b.classList.toggle("active",i===page);
    if(i===page)b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  });
  $("units").hidden=page>=2;
  $("export").title=["导出 3 个测点的全部原始量和观测值","导出当前工况的完整周期与测点","导出当前反演的时差轮廓","导出颈总动脉四条参考与对照曲线"][page];
  window.scrollTo(0,0);render();
}
function guide(){
  pause();
  const r=choice();
  html("guideText",`<h3>01　传播与反射</h3>
    <p>时间条为 0–50 ms，1× 用 10 秒播放。空格播放或暂停，← → 逐帧，Home / End 到首尾。点击血管或剖面选择位置，点击三点曲线跳到相应时刻。</p>
    <p>本页是预计算结果。时空图用同一批 401 × 81 个压力样本，斜虚线按静息波速标示路径，不能代替实测峰值。每个负载独立运行 ${r.native_steps.toLocaleString("en-US")} 步，原生步长 ${number(r.dt_s*1e6,3)} μs。三站使用原生端点和重构中点，其他位置在单元中心与端点间线性插值。A、Q 在时间上线性插值至 401 帧，p 由壁律重算。Δp、ΔA 相对静息态。半径变化只在管形示意中放大，色标固定为 −6 至 +8 mmHg。</p>
    <p>入口给定高斯流量，峰值 3 mL/s，中心 9 ms。无黏、参考压力与远端压力均为 95 mmHg。近端阻力 ${number(r.load.rp*1e-6/mmHg,4)}、远端阻力 ${number(r.load.rd*1e-6/mmHg,2)} mmHg·s/mL，顺应性 ${number(r.load.cap*mmHg*1e6,3)} mL/mmHg。</p>
    <p>界面静压 p(L) = p꜀ + RₚQ(L)，储腔 C dp꜀/dt = Q(L) − (p꜀ − pᵥ)/Rᵈ。高频压力反射系数近似为 (Rₚ − Zc)/(Rₚ + Zc)。前行与回波取 (Δp ± Zc Q)/2。有限振幅与储腔效应会使实测波形偏离此近似。</p>
    <p>出口与储腔读数来自帧间插值。压力按插值面积重算，因此显示值相加存在微小差异。边界残差在原生 Runge–Kutta 各级独立检验。</p>\n    <p>启用时差后仅改 Q 观测。计算 Q(t − δ) 时在帧间线性插值，窗口外显示缺测，压力、面积及原始流率保持不变。0D 入口压由同一高斯输入与负载的解析卷积得到。</p>
    <h3>02　模型对照</h3><p>有黏的周期工况使用静脉压 5 mmHg，与孤立波的静息设置分开。下方决策表独立采用线性化管阻，给定入口流量；选择不同的测点、物理量、阻力和时钟不确定性可查看结论如何变化。</p>
    <h3>03　时钟与辨识</h3><p>先关闭近端测点，拖动假定波速，再打开近端。流量反演部分依次对比单频、弱双频和强双频，用同一模型下的保留频率检验拟合。测点设计部分为主分析后增加的局部信息分析，可切换是否将波速也视为未知量。</p>
    <h3>04　复核与导出</h3><p>内嵌原始量采用小端 Float64。导出按钮随页面切换，依次导出三站全部时刻、周期波形、反演轮廓、颈动脉参考与各时间原点的对照。传播页另可导出全部空间位置。CSV 以 # 开头的行记录来源、单位、工况与摘要。</p>
    <p class="code">当前物理场 SHA-256<br>${r.field.sha256}</p>`);
  $("help").showModal();
}

// CSV carries the underlying values, not values rounded to the plotting scale.
function exportTable(all){
  const meta={schema:data.schema,protocol_sha256:data.config_sha256,solver_index_sha256:data.solver_sha256,
    scope:"reference_and_synthetic_only",source:"precomputed",display:state.unit?"SI_scaled":"conventional"};
  const rows=[];
  let name;
  if(state.page===0){
    const u=choice(), idx=all?rng(M):stations;
    name=u.label+(all?"-field":"-stations");
    Object.assign(meta,{case:u.label,field_sha256:u.field.sha256,aux_sha256:u.aux.sha256,
      native_trace_sha256:u.native_sha256,native_steps:u.native_steps,dt_s:u.dt_s,
      length_m:u.tube.length,Ad_m2:u.Ad,reference_Pa:u.p0,wave_speed_m_s:u.cd,
      Rp_Pa_s_m3:u.load.rp,Rd_Pa_s_m3:u.load.rd,C_m3_Pa:u.load.cap,pv_Pa:u.load.pv,
      clock_enabled:state.clock,Q_delay_ms:state.clock?state.lag:0,selected_frame:state.frame,
      selected_x_m:state.probe*u.tube.length/end,positions:idx.length,
      sample:"linear_A_Q_then_wall_pressure;high_order_mid_face;Q_observed(t)=Q(t-delay);blank_outside_window"});
    rows.push(["frame","t_s","x_m","p_Pa","Q_m3_s","A_m2","Q_observed_m3_s","p_mmHg","Q_mL_s","A_mm2",
               "Q_observed_mL_s","p0D_in_Pa","Q0D_in_m3_s","pc0D_Pa","pc1D_Pa","Qd1D_m3_s"]);
    for(let t=0;t<N;t++)for(const j of idx){
      const p=raw(t,j,0), q=raw(t,j,1), a=raw(t,j,2), o=observed(t,j);
      rows.push([t,t*stepMs*.001,j*u.tube.length/end,p,q,a,o,p/mmHg,q*1e6,a*1e6,
        o==null?null:o*1e6,at(t,0),at(t,1),at(t,2),at(t,3),at(t,4)]);
    }
  }else if(state.page===1){
    const i=state.cycleType,src=data.cycle[i];
    name=caseKeys[i];
    Object.assign(meta,{case:name,cycle_sha256:src.sha256,drive:i===2?"p":"Q",space_fraction:pos[state.where],
      series:"full_cycle_without_harmonic_filter",selected_Hz:toneHz[state.freq]});
    rows.push(["t_s",...keys.flatMap(k=>["p_Pa","Q_m3_s","A_m2"].map(t=>k+"_"+t)),"zero_p_Pa","zero_Q_m3_s"]);
    for(let j=0;j<src.shape[0];j++)rows.push(src.a.slice(j*12,j*12+12));
  }else if(state.page===2&&all==="trials"){
    name="paired-trials";
    const s=data.sensors, keys=Object.keys(s.table[0]);
    Object.assign(meta,{source:"exploratory_paired_repeated_fits",seed:s.seed,samples:s.samples,
      plan_sha256:s.plan_sha256,table_sha256:s.csv_sha256,heldout_Hz:cfg.clock.holdout_Hz,
      noise_sd_mL_s:cfg.clock.noise_q_ml_s,inlet_flow_lag_ms:data.design.delay_ms,
      starts:s.starts,failed_starts:s.failed_starts,failed_trials:s.failures,exits_at_bound:s.edges,
      missing:"rank_deficient_fixed_parameter_misspecified_bound_or_unavailable",holdout:"relative_L2_fraction"});
    rows.push(keys,...s.table.map(r=>keys.map(k=>r[k])));
  }else if(state.page===2&&all){
    name="sensor-design";
    Object.assign(meta,{design_sha256:data.design_sha256,source:"exploratory_spatial_ODE",
      noise_sd_mL_s:cfg.clock.noise_q_ml_s,common_flow_lag_ms:data.design.delay_ms,
      model:"linear_1D_known_inlet_pressure",precision_threshold_ms:cfg.clock.max_sd_ms,
      missing:"rank_deficient_or_fixed_parameter"});
    rows.push(["rate_Hz","second_mmHg","layout","unknown_speed","rank","n","delay_sd_ms","speed_sd_m_s"]);
    for(const r of data.design.rows)
      rows.push([r.hz,r.second_mmHg,r.layout,r.unknown_speed,r.rank,r.n,r.delay_sd_ms,r.speed_sd_m_s]);
  }else if(state.page===2){
    const r=selectFit();
    name="timing-"+r.name;
    Object.assign(meta,{model:r.model,Hz:r.rate,actual_delay_ms:r.lag,second_mmHg:r.amp,rank:r.rank,
      profile:"noise_free_data_weighted_by_specified_SD",heldout_Hz:cfg.clock.holdout_Hz,seed:cfg.clock.seed,
      repeated:cfg.clock.repeat,noise_sd_mL_s:cfg.clock.noise_q_ml_s});
    rows.push(["assumed_delta_ms","fit_status","weighted_cost","holdout_relative_error"],...r.profile);
  }else{
    name="B-origins";
    Object.assign(meta,{case:"common_carotid",doi:"10.1002/cnm.2732",dataset:"10.6084/m9.figshare.1586944.v1",
      license:"CC0_1.0_data",cycle:cfg.carotid.reported_cycle,registered_ms:cfg.carotid.add_s*1000,
      exploratory_ms:data.origin.exploratory.add_s*1000,columns_sha256:data.b.sha256});
    const fields=["p_kPa","Q_mL_s","dr_mm","dp_kPa"];
    rows.push(["t_s",...fields.flatMap(f=>["3D","registered","control"].map(r=>r+"_"+f)),
      ...fields.map(f=>"exploratory_"+f)]);
    for(let i=0;i<data.b.shape[0];i++)rows.push(data.b.a.slice(i*17,i*17+17));
  }
  const lines=Object.entries(meta).map(([k,v])=>"# "+k+"="+v);
  for(const row of rows)lines.push(row.join(","));
  return {name,text:"\uFEFF"+lines.join("\r\n")+"\r\n",n:rows.length-1};
}
let toastTimer;
async function exportFile(all=false){
  pause();
  try{
    await Promise.all(plotData.map(verify));
    const item=exportTable(all), a=document.createElement("a");
    const url=URL.createObjectURL(new Blob([item.text],{type:"text/csv;charset=utf-8"}));
    a.href=url;a.download="HealthHub-"+item.name+".csv";
    document.body.append(a);a.click();a.remove();
    setTimeout(()=>URL.revokeObjectURL(url),30000);
    text("toast","CSV 已生成，含 "+item.n.toLocaleString("en-US")+" 行记录和工况信息");
    $("toast").hidden=false;clearTimeout(toastTimer);
    toastTimer=setTimeout(()=>$("toast").hidden=true,2600);
  }catch(e){ fail(e); }
}
function bind(){
  const groups=[
    ["units","unit",["常用","SI"]],
    ["freeC","freeC",["已知波速","估计波速"],design],
    ["jointRate","jointRate",["60 Hz","240 Hz"],design],
    ["designMode","designMode",["理论下界","含噪标准差"],design],
    ["skewAmp","skewAmp",["0.25 mmHg","4 mmHg"],skewPlot],
    ["skew","skew",["出口早 1 ms","共钟","出口晚 1 ms"],skewPlot],
    ["load","load",["低阻","匹配","高阻"]],
    ["field","field",["压力 p","流量 Q","面积 A"]],
    ["cycleType","cycleType",["静态匹配","重复计阻","压力驱动"]],
    ["where","where",place],
    ["what","what",["压力","流量"]],
    ["fitModel","fitModel",["0D","1D"],fit],
    ["fitLag","fitLag",["同步","+5 ms"],fit],
    ["fitAmp","fitAmp",["无","0.25 mmHg","4 mmHg"],fit],
    ["fitRate","fitRate",["60 Hz","240 Hz"],fit],
    ["viscosity","viscosity",["无黏","有黏"],verifyBench],
    ["origins","origins",["0 ms 对照","55 ms 主分析","56 ms 探索"],benchmarkB],
    ["benchField","benchField",["压力","流量","半径变化","压降"],benchmarkB]];
  groups.forEach(g=>segment(...g));
  syncButtons();
  html("stations",place.map((label,i)=>`<div><div class="row"><h3>${label}<small>${pos[i]*80} mm</small></h3>
    <span class="num" id="now${i}"></span></div><canvas id="trace${i}" aria-label="${label}时序，点击定位"></canvas></div>`).join(""));
  document.querySelectorAll("[data-page]").forEach(b=>b.onclick=()=>navigate(+b.dataset.page));
  document.querySelectorAll("[data-go]").forEach(b=>b.onclick=()=>navigate(+b.dataset.go));
  $("time").oninput=e=>seek(+e.target.value);
  for(const el of document.querySelectorAll("[data-fraction]")){
    const ms=1000*(lab.gaussian_peak_s+Number(el.dataset.fraction)*choice().tube.length/choice().cd);
    el.title="按参考波速估计，约 "+number(ms,2)+" ms";
    el.onclick=()=>seek(ms/stepMs);
  }
  $("play").onclick=play;
  $("prev").onclick=()=>seek(state.frame-1);
  $("next").onclick=()=>seek(state.frame+1);
  $("speed").onchange=e=>state.speed=+e.target.value;
  $("showZero").onchange=e=>{state.zero=e.target.checked;waves();};
  $("switch").onclick=()=>{state.clock=!state.clock;waves();};
  $("delay").oninput=e=>{state.lag=+e.target.value;state.clock=true;waves();};
  $("delay").onchange=()=>waves();
  $("reset").onclick=()=>{
    pause();Object.assign(state,{frame:156,probe:mid,field:0,load:2,clock:false,lag:5,zero:true,speed:1,unit:0});
    $("speed").value="1";syncButtons();waves();
  };
  $("space").setAttribute("role","slider");
  for(const [k,v] of [["min",0],["max",end]])$("space").setAttribute("aria-value"+k,v);
  bindDrag("space",x=>{state.probe=Math.round(end*x);spatial();travel();});
  bindDrag("travel",(x,e)=>{
    const {top,bottom}=axes.get("travel");
    const y=e.clientY-$("travel").getBoundingClientRect().top;
    state.probe=Math.round(end*clamp((bottom-y)/(bottom-top),0,1));
    seek(x*(N-1));
  });
  stations.forEach((_,i)=>bindDrag("trace"+i,x=>seek(x*(N-1))));
  $("near").onchange=e=>{state.near=e.target.checked;clocks();};
  $("velocity").oninput=e=>{state.velocity=+e.target.value;clocks();};
  $("known").onclick=()=>{state.velocity=data.common.config.speed_m_s;clocks();};
  html("decisionR",cfg.decision.Rp.map(r=>`<option value="${r}">${r}</option>`).join(""));
  $("decisionR").value=String(state.rp);
  $("decisionR").onchange=e=>{state.rp=+e.target.value;matrix();};
  $("clockBound").onchange=e=>{state.bound=+e.target.value;matrix();};
  $("grid").onclick=e=>{
    const b=e.target.closest("[data-frequency]");
    if(!b)return;
    state.length=+b.dataset.length;state.hz=+b.dataset.frequency;matrix();
    $("grid").querySelector('[aria-pressed="true"]').focus({preventScroll:true});
  };
  $("guide").onclick=guide;$("close").onclick=()=>$("help").close();
  $("export").onclick=()=>exportFile(false);$("allFields").onclick=()=>exportFile(true);
  $("designExport").onclick=()=>exportFile(true);
  $("trialExport").onclick=()=>exportFile("trials");
  document.addEventListener("keydown",e=>{
    if(e.altKey||e.ctrlKey||e.metaKey||$("help").open||state.page!==0)return;
    if(e.target.matches("input:not(#time),select,textarea,[contenteditable]"))return;
    const dir={ArrowLeft:-1,ArrowRight:1,Home:-Infinity,End:Infinity}[e.key];
    if(e.target===$("travel")&&["ArrowDown","ArrowUp"].includes(e.key)){
      e.preventDefault();pause();
      state.probe=clamp(state.probe+(e.key==="ArrowUp"?1:-1),0,end);
      spatial();travel();return;
    }
    if(dir!==undefined){
      e.preventDefault();
      if(e.target===$("space")){state.probe=clamp(state.probe+dir,0,end);spatial();travel();}
      else seek(state.frame+dir);
    }else if(e.code==="Space"&&!e.target.closest("button")){
      e.preventDefault();if(!e.repeat)play();
    }
  });
  document.addEventListener("visibilitychange",()=>{if(document.hidden)pause();});
  let redraw;
  const refit=()=>{cancelAnimationFrame(redraw);redraw=requestAnimationFrame(render);};
  window.addEventListener("resize",refit);
  if(window.ResizeObserver)new ResizeObserver(refit).observe($("main"));
}
async function init(){
  if(data.schema!=="HealthHub.pulse.lab.v1")throw Error("不支持的数据格式");
  for(const u of data.pulses){
    if(u.field.shape.join(",")!==[N,M,3].join(",")||u.aux.shape.join(",")!==[N,5].join(","))
      throw Error("工况维度错误");
    decode(u.field);decode(u.aux);
  }
  data.cycle.forEach(decode);decode(data.b);
  const checks=await Promise.all(plotData.map(verify));
  bind();
  if(hasLayout())waves();
  text("status",checks.every(Boolean)?"离线预计算 · 摘要已核对":"离线预计算 · 仅核对数据维度");
  $("export").disabled=false;
  document.body.dataset.ready="true";
}
window.addEventListener("error",e=>fail(e.error||e.message));
window.addEventListener("unhandledrejection",e=>fail(e.reason));
await init().catch(fail);
}
launch().catch(err=>{
  $("fatal").hidden=false;
  $("fatal").textContent="数据读取失败，已停止演示。"+String(err.message||err);
  $("export").disabled=$("play").disabled=$("allFields").disabled=$("designExport").disabled=$("trialExport").disabled=true;
  document.body.dataset.ready="failed";
});
})();
