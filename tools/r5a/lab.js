const ui={view:"lab",model:"RCR",pairing:"paired",delay:0,scenario:"high",factor:"lowpass_hz",split:"archive"};
let sim, timer, toastTimer;
const buttons=(selector,fn)=>document.querySelectorAll(selector).forEach(fn);
function refresh() {
  ui.model=el("model").value;ui.pairing=el("pairing").value;ui.delay=+el("delay").value;
  el("lag").textContent=signed(ui.delay)+" ms";
  buttons("[data-case]",b=>b.setAttribute("aria-pressed",b.dataset.case===ui.scenario));
  sim=simulate(D,ui.scenario,ui.pairing,ui.delay);
  displayScores();
  drawWave();
}
function stop() {
  clearInterval(timer);timer=undefined;
  el("play").setAttribute("aria-label","播放");
  el("play").querySelector("path").setAttribute("d","M6 4L19 12L6 20Z");
}
function setBeat(n) {
  el("beat").value=(n+199)%200+1;
  drawWave();
}
function preset(key) {
  stop();
  ui.scenario=key==="shuffle"?"low":key==="break"?"independent":"high";
  el("pairing").value=key==="shuffle"?"shuffle":"paired";
  el("model").value="RCR";
  el("delay").value=key==="late"?8:0;
  el("beat").value=101;
  el("cursor").value=46;
  el("residual").checked=false;
  refresh();
}
function switchPage(name) {
  stop();ui.view=name;
  buttons("[data-view]",b=>{
    const on=b.dataset.view===name;
    el(b.dataset.view).hidden=!on;
    if (on) b.setAttribute("aria-current","page");else b.removeAttribute("aria-current");
  });
  if(name==="lab") drawWave();
  if(name==="contrast") { showSweep();showPhaseControl();showTone();showInstrument(); }
  if(name==="record") showRecord();
  window.scrollTo(0,0);
}
function csvRows() {
  const rows=[];
  function put(subject,channel,split,model,metric,value,unit="1",status="OK",reason="") {
    if(value!==null&&!Number.isFinite(value)) throw Error("invalid export");
    if(value===null&&status==="OK") {status="UNAVAILABLE";reason="degenerate denominator";}
    rows.push(["healthhub.r5a.metric.v1",subject==="716"?"development":"synthetic",subject,channel,
      split,model,metric,value===null?"":value,unit,status,reason,D.sha]);
  }
  if(ui.view==="lab") {
    const split=ui.pairing+"_delay_"+ui.delay+"ms";
    for(const ch of [...D.channels,"equal"]) {
      const source=ch==="equal"?sim.equal:sim.channels[ch].scores;
      for(const [model,values] of Object.entries(source)) {
        for(const [metric,v] of Object.entries(values)) put(ui.scenario,ch,split,model,metric,v);
      }
    }
    put(ui.scenario,"system",split,"display","beat",+el("beat").value);
    put(ui.scenario,"system",split,"display","cursor",+el("cursor").value,"ms");
    put(ui.scenario,"system",split,"display","test_delay",ui.delay,"ms");
  } else if(ui.view==="record") {
    const z=D.development[ui.split];
    for (const ch of [...D.channels,"equal"]) {
      const models=ch==="equal"?z.equal.values:z.channels[ch].scores;
      for(const [m,values] of Object.entries(models)) {
        for(const [metric,v] of Object.entries(values)) put("716",ch,ui.split,m,metric,v);
      }
      const post=ch==="equal"?z.anchored:z.channels[ch].anchored;
      for(const [m,v] of Object.entries(post)) put("716",ch,ui.split+".post.beats",m,"E",v);
    }
    put("716","equal",ui.split,"RCR","D",z.equal.direction.D);
  } else if(ui.view==="contrast") {
    for(const r of phaseRows()) {
      for(const [metric,value] of Object.entries(phaseValues(r))) {
        put("phase_"+r.condition,"equal","median_noise_"+String(r.noise_fraction),"phase_comparison",metric,value);
      }
    }
    for(const r of D.sweep.filter(r=>r.factor===ui.factor)) {
      for(const [k,v] of Object.entries(r)) {
        if(!["factor","level","model"].includes(k)) {
          const unit=k.startsWith("fitted_delay_ms_")&&!k.endsWith("_n")?"ms":"1";
          put("sweep","column 3",ui.factor+"="+r.level,r.model,k,v,unit);
        }
      }
    }
    const units={Rp:"mmHg s/mL",Rd:"mmHg s/mL",C:"mL/mmHg",delay_ms:"ms"};
    for(const [k,v] of Object.entries(ui.tone)) put("one_tone","column 3","analytic","delay",k,v,units[k]||"1");
    Object.assign(units,{L:"mmHg s^2/mL",frequency_hz:"Hz"});
    for(const [k,v] of Object.entries(ui.instrument)) put("instrument","column 3","analytic","inertia",k,v,units[k]||"1");
  } else {
    for(const [k,v] of Object.entries(D.failures)) put("invalid","system",k,"diagnostic","E",null,"1",v.status,v.reason);
  }
  return rows;
}
function download() {
  function quote(x) { const s=String(x);return /[",\r\n]/.test(s)?'"'+s.replaceAll('"','""')+'"':s; }
  const rows=csvRows();
  const csv=[D.columns,...rows].map(row=>row.map(quote).join(",")).join("\n")+"\n";
  const url=URL.createObjectURL(new Blob([csv],{type:"text/csv;charset=utf-8"}));
  const a=document.createElement("a");
  const name=ui.view==="lab"?[ui.scenario,ui.pairing,ui.delay+"ms"].join("-"):
    ui.view==="record"?"716-summary-"+ui.split:ui.view==="contrast"?ui.factor:"failures";
  a.href=url;a.download="HealthHub-R5A-"+name+".csv";
  document.body.append(a);a.click();a.remove();
  setTimeout(()=>URL.revokeObjectURL(url),3000);
  clearTimeout(toastTimer);
  el("toast").textContent="已生成 "+rows.length+" 行 CSV 指标";
  toastTimer=setTimeout(()=>{el("toast").textContent="";},2200);
}
buttons("[data-view]",b=>b.addEventListener("click",()=>switchPage(b.dataset.view)));
buttons("[data-case]",b=>b.addEventListener("click",()=>{stop();ui.scenario=b.dataset.case;refresh();}));
buttons("[data-split]",b=>b.addEventListener("click",()=>{
  ui.split=b.dataset.split;buttons("[data-split]",a=>a.setAttribute("aria-pressed",a===b));showRecord();
}));
buttons("[data-preset]",b=>b.addEventListener("click",()=>preset(b.dataset.preset)));
el("factors").addEventListener("click",e=>{
  if(!e.target.dataset.factor) return;
  ui.factor=e.target.dataset.factor;showSweep();
  document.querySelector('[data-factor="'+ui.factor+'"]').focus({preventScroll:true});
});
el("comparison").addEventListener("click",e=>{
  if(!e.target.dataset.model) return;
  el("model").value=e.target.dataset.model;refresh();
  document.querySelector('[data-model="'+ui.model+'"]').focus({preventScroll:true});
});
el("beat").oninput=()=>{stop();drawWave();};
el("cursor").oninput=drawWave;
el("residual").onchange=drawWave;
el("delay").oninput=refresh;
el("zero").onclick=()=>{el("delay").value=0;refresh();};
el("model").onchange=refresh;
el("pairing").onchange=refresh;
el("reset").onclick=()=>preset("baseline");
el("prev").onclick=()=>{stop();setBeat(+el("beat").value-1);};
el("next").onclick=()=>{stop();setBeat(+el("beat").value+1);};
el("train").onclick=()=>{stop();setBeat(100);};
el("test").onclick=()=>{stop();setBeat(101);};
el("play").onclick=()=>{
  if(timer) {stop();return;}
  el("play").setAttribute("aria-label","暂停");
  el("play").querySelector("path").setAttribute("d","M6 4H9V20H6ZM15 4H18V20H15Z");
  timer=setInterval(()=>setBeat(+el("beat").value+1),700);
};
el("truth").onclick=()=>{el("rp").value=D.truth[0].rp;showTone();};
el("rp").oninput=showTone;
el("fcReset").onclick=()=>{el("cutoff").value=20;showInstrument();};
el("cutoff").oninput=showInstrument;
buttons("[data-noise]",btn=>btn.addEventListener("click",()=>{
  phaseLevel=+btn.dataset.noise;showPhaseControl();
}));
el("download").onclick=download;
document.addEventListener("visibilitychange",()=>{if(document.hidden)stop();});
document.addEventListener("keydown",e=>{if(e.key==="Escape")stop();});
const observer=new ResizeObserver(()=>{
  if(ui.view==="lab") drawWave();
  if(ui.view==="contrast") { showSweep();showInstrument(); }
});
observer.observe(el("scope"));observer.observe(el("experiment"));
const horizontal=new ResizeObserver(entries=>{
  for(const {target} of entries) target.classList.toggle("has-scroll",target.scrollWidth>target.clientWidth+1);
});
buttons(".scroll",box=>{
  box.tabIndex=0;
  const hint=document.createElement("span");
  hint.className="sidehint";hint.textContent="左右滑动查看更多列 →";
  box.after(hint);
  horizontal.observe(box);
});
cards();showMethod();refresh();
