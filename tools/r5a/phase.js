// Exploratory timing control. Paired summaries only, never re-fit from a browser.
let phaseLevel=0.1;
function phaseRows() {
  return D.phase_control.filter(r=>r.noise_fraction===phaseLevel);
}
function phaseValues(r) {
  return {E_RCR:r.E.RCR.median,E_base:r.E.template.median,E_phase:r.E.phase_reference.median,
          E_free:r.E.free.median,S_c:r.S_c.median,aligned_S_c:r.aligned_S_c.median,
          S_delta:r.S_delta.median,D:r.D.median,joint:r.joint,scored:r.scored};
}
function showPhaseControl() {
  const data=phaseRows();
  buttons("[data-noise]",b=>b.setAttribute("aria-pressed",+b.dataset.noise===phaseLevel));
  function bar(x,after) {
    const label=after?"相位对齐":"原始技能";
    const w=x==null?0:Math.max(0,Math.min(1,x))*100;
    return `<div class="phase-meter ${after?"after":""}"><span>${label}</span><span class="rail ${x==null?"missing":""}" aria-hidden="true"><i style="width:${w}%"></i></span><b>${skill(x)}</b></div>`;
  }
  function box(r) {
    const only=r.condition==="clock_only", v=phaseValues(r);
    const fields=[["合同误差 E",pct(v.E_RCR)],["相位模板 E",pct(v.E_phase)],
                  ["固定模板 E",pct(v.E_base)],["联合满足",v.joint+" / "+v.scored+" 组"]];
    return `<div class="phase-box"><h3>${only?"A　物理搏形恒定":"B　压力幅值也在变"}</h3>`+
      `<div class="subtle">${only?"信号只受时标和测量噪声影响":"压力振幅还提供了相位以外的信息"}</div>`+
      bar(v.S_c,false)+bar(v.aligned_S_c,true)+
      '<div class="phase-stats">'+fields.map(([t,x])=>`<div><small>${t}</small><b>${x}</b></div>`).join("")+
      "</div></div>";
  }
  el("phaseBars").innerHTML=data.map(box).join("");
  const [a,b]=data.map(phaseValues);
  el("phaseConclusion").textContent=phaseLevel===0?
    "A 组对齐后没有任何逐搏差异，分母为零。B 组仍能完整重建振幅变化。无噪声使自由模型与合同都达到解析零误差。":
    `A 组没有生理变化，仍有 ${a.joint} / ${a.scored} 组联合满足条件。对齐后，A 组技能约为零，B 组仍有 ${skill(b.aligned_S_c)}。共享时间原点足以制造高技能。`;
}
