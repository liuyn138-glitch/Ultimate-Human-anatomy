// SVG is built only from finite, synthetic values. No live or archived animal traces.
const BLUE="#285480", TEAL="#00786f", AMBER="#c45022", SLATE="#778a93", GRID="#e4ebee";
const line=(x,y,u,v,color=GRID,dash="")=>`<path d="M${x} ${y}L${u} ${v}" stroke="${color}" stroke-dasharray="${dash}" fill="none"/>`;
const label=(x,y,s,anchor="start",cls="",color="")=>
  `<text class="${cls}" x="${x}" y="${y}" text-anchor="${anchor}"${color?' style="fill:'+color+'"':""}>${s}</text>`;
const rounded=(x,y,w,h,fill,r=4)=>`<rect x="${x}" y="${y}" width="${w}" height="${h}" rx="${r}" fill="${fill}"/>`;
const path=(d,c,width=2,dash="")=>`<path d="${d}" fill="none" stroke="${c}" stroke-width="${width}" stroke-dasharray="${dash}" stroke-linecap="round" stroke-linejoin="round"/>`;
const dot=(x,y,c,r)=>`<circle cx="${x}" cy="${y}" r="${r}" fill="${c}" stroke="white" stroke-width="1.4"/>`;

function drawRibbon(a,i) {
  const svg=el("timeline"), W=svg.clientWidth;
  if (!W) return;
  const col=W/a.P.length, peak=Math.max(...a.P.map(p=>Math.sqrt(abs2(p[1]))));
  const bars=a.P.map((p,j)=>{
    const h=3+24*Math.sqrt(abs2(p[1]))/peak,fill=j<a.train?"#9eafbe":"#59a99c";
    return rounded(j*col,32-h,Math.max(.8,col*.72),h,fill,.6);
  }).join("");
  const x=Math.min(W-2,Math.max(2,(i+.5)*col));
  svg.innerHTML=bars+line(W/2,0,W/2,36,"#637888")+rounded(x-2,0,4,36,"#103547",2)+
    `<path d="M${x-5} 0h10l-5 7Z" fill="#103547"/>`;
}
function screenRows(a,i) {
  const training=i<a.train, residual=el("residual").checked;
  const models=ui.model;
  const result=[{title:"腹主动脉压力",unit:"mmHg",curves:[a.P[i]],colors:[TEAL]}];
  for(const ch of D.channels) {
    const f=a.fit[ch], p=predict(a.P[i],f,models);
    const y=training?a.Q[ch][i]:sim.channels[ch].targets[i-a.train].y;
    const rows=[y,p,f.template].map(row=>residual?row.map((z,k)=>sub(z,f.template[k])):row);
    result.push({title:ch+(residual?"  偏差":"  流量"),unit:"mL/s",curves:rows,colors:[BLUE,AMBER,SLATE]});
  }
  return result;
}
function drawWave() {
  const a=D.cases[ui.scenario], i=+el("beat").value-1, training=i<a.train;
  const W=el("wave").clientWidth,H=el("wave").clientHeight;
  if(!W||!H) return;
  drawRibbon(a,i);
  el("nbeat").textContent="第 "+(i+1)+" 搏";
  el("stage").textContent=training?"训练段":"测试段";
  el("stage").classList.toggle("training",training);
  const hit=el("cursor"), t=+hit.value, residual=el("residual").checked;
  const ms=Math.round(1000*a.period_s), small=W<420;
  const left=small?39:44,right=W-(small?14:17),span=right-left;
  const col=j=>left+span*j/ms;
  const timeX=col(t), focus=Math.min(right-31,Math.max(left+29,timeX));
  hit.style.left=(left-7)+"px";hit.style.width=(span+14)+"px";
  hit.setAttribute("aria-valuetext",t+" 毫秒");
  const h=(H-46)/3;
  const ticks=small?[0,100,200,310]:[0,50,100,150,200,250,310];
  let shapes="", cursor="";
  const accessible=[];
  screenRows(a,i).forEach((s,index)=>{
    const head=index*h+15, y0=head+15, y1=head+h-26;
    const ys=s.curves.map(row=>Array.from({length:ms+1},(_,j)=>wave(row,j,a.period_s)));
    const low=Math.min(...ys.flat()),high=Math.max(...ys.flat());
    let min=index?.5:60,max=index?2.5:120;
    if(index&&residual) {
      const scale=Math.max(Math.abs(low),Math.abs(high),.0001);
      max=[.02,.05,.1,.25,.5,1,1.5,2,3,4].find(z=>z>=scale)||Math.ceil(scale);
      min=-max;
    } else {
      const step=index?.5:10;
      min=Math.min(min,Math.floor(low/step)*step);
      max=Math.max(max,Math.ceil(high/step)*step);
    }
    const fy=v=>y1-(y1-y0)*(v-min)/(max-min);
    const val=(v)=>index?v.toFixed(3):v.toFixed(1);
    shapes+=label(3,head,s.title,"start","channel");
    if(!small||!index) shapes+=label(index?112:90,head,s.unit);
    for(const v of [min,(min+max)/2,max]) {
      const y=fy(v);
      shapes+=line(left,y,right,y,v===0?"#a4b7bf":GRID)+label(left-6,y+4,String(+v.toFixed(3)),"end");
    }
    for(const j of ticks) shapes+=line(col(j),y0,col(j),y1,GRID,"2,4");
    const d=ys.map(curve=>curve.map((v,j)=>(j?"L":"M")+col(j).toFixed(2)+" "+fy(v).toFixed(2)).join(""));
    if(index===0) {
      shapes+=`<path d="${d[0]} L${right} ${y1} L${left} ${y1}Z" fill="url(#pressure)"/>`+path(d[0],TEAL,2.35);
    } else {
      shapes+=path(d[2],SLATE,2,"2,4")+path(d[0],BLUE,2.6)+path(d[1],AMBER,2.3,"7,5");
    }
    cursor+=line(timeX,y0-3,timeX,y1+2,"#77969c","4,3");
    const reading=ys.map((curve,c)=>val(curve[t]));
    accessible.push(s.title+" "+reading.join("、")+" "+s.unit);
    if (index&&small) {
      cursor+=label(W-4,head,reading[0]+" mL/s","end","readout",BLUE);
    } else {
      const dx=small?54:67;
      reading.forEach((txt,j)=>{
        cursor+=label(W-3-(reading.length-1-j)*dx,head,txt,"end","readout",s.colors[j]);
      });
    }
    ys.forEach((curve,j)=>{cursor+=dot(timeX,fy(curve[t]),s.colors[j],j===0?4.7:3.3);});
  });
  for(const j of ticks) shapes+=label(col(j),H-30,String(j),"middle");
  cursor+=rounded(focus-29,H-23,58,21,"#153b46",5)+label(focus,H-8,t+" ms","middle","time");
  const desc=accessible.join("；");
  el("wave").setAttribute("aria-label","第 "+(i+1)+" 搏，"+t+" ms。"+desc);
  el("wave").innerHTML='<defs><linearGradient id="pressure" x2="0" y2="1"><stop stop-color="#91d6c4" stop-opacity=".5"/><stop offset="1" stop-color="#a8dfd5" stop-opacity=".08"/></linearGradient></defs>'+shapes+cursor;
  el("readings").textContent=desc;
  const target=training?null:sim.channels[D.channels[0]].targets[i-a.train];
  const note=ui.pairing==="phase"?" · 相移 "+(D.pair.theta[i-a.train]*180/Math.PI).toFixed(1)+"°":"";
  el("pairInfo").textContent=training?"训练搏拟合 · 测试扰动不作用于此搏":
    "压力 #"+(i+1)+" → 流量 #"+(a.train+target.index+1)+note+" · "+signed(ui.delay)+" ms";
}
function perturbationChart(x,series) {
  const svg=el("experiment"),W=svg.clientWidth,H=svg.clientHeight;
  if(!W) return;
  const a=50,b=W-20,top=22,base=H-28;
  const lim=Math.max(...series.flat())*100;
  const step=[.5,1,2,2.5,5,10,15,20,25,30,40,50].find(k=>4*k>=lim)||Math.ceil(lim/4);
  const tx=i=>a+(b-a)*i/(x.length-1), ty=v=>base-(base-top)*100*v/(step*4);
  let lines="";
  for(let i=0;i<=4;i++) lines+=line(a,ty(step*i/100),b,ty(step*i/100))+
    label(a-8,ty(step*i/100)+4,(step*i)+"%","end");
  x.forEach((v,j)=>{lines+=label(tx(j),H-6,String(v),"middle");});
  series.forEach((values,i)=>{
    const c=i===0?BLUE:AMBER;
    lines+=path(values.map((v,j)=>(j?"L":"M")+tx(j)+" "+ty(v)).join(" "),c,2.4,i?"7,4":"");
    values.forEach((v,j)=>{lines+=dot(tx(j),ty(v),c,i?3.7:5);});
  });
  svg.innerHTML=lines;
}
