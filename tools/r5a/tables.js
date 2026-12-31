const el=id=>document.getElementById(id);
const D=JSON.parse(el("study").textContent);
const names={R:"纯电阻 R",template:"固定模板",RCR:"合同 RCR",delay:"RCR + 时延",split:"阻力分离",inertia:"再加惯性",free:"自由传递函数",continuous:"连续递推",reset:"每搏重置"};
const signed=x=>x>0?"+"+x:String(x);
const fmt=(v,d=3)=>v==null?"不可评估":v.toFixed(d);
const pct=(v,d=2)=>v==null?"不可评估":Math.abs(v)>0&&Math.abs(v)<1e-11?"< 10⁻⁹%":fmt(100*v,d)+"%";
const per=(v,d=2)=>v==null?"不可评估":fmt(100*v,d)+"%";
const skill=x=>x===null?"不可评估":Math.abs(x)<1e-12?"≈ 0":fmt(x);
const table=(header,rows,chosen=-1)=>'<table><thead><tr>'+header.map(h=>"<th scope=col>"+h+"</th>").join("")+
  "</tr></thead><tbody>"+rows.map((row,i)=>'<tr'+(i===chosen?' class="highlight"':'')+'>'+
  row.map(v=>"<td>"+v+"</td>").join("")+"</tr>").join("")+"</tbody></table>";

function displayScores() {
  const m=ui.model, all=sim.equal, v=all[m], t=all.template;
  el("e").textContent=v.E!==null&&v.E>0&&v.E<1.e-11?"≈ 0%":pct(v.E);
  el("e").title=String(v.E);
  el("et").textContent=pct(t.E);
  el("sc").textContent=skill(v.S_c);
  el("sd").textContent=skill(v.S_delta);
  let text="";
  const weak=D.channels.some(ch=>sim.channels[ch].scores[m].variation<D.weak);
  const win=v.E<t.E&&v.S_c>0&&v.S_delta>0;
  if (m==="template") text="每搏输出相同。模板可还原共同搏形，无法追踪逐搏偏差。";
  else if (weak) text="变化太弱。即便整体误差很小，这组信号也难以检验逐搏追踪。";
  else if (v.E>=t.E) text="模型未胜过固定模板。观察流量真值和橙色预测线在哪些时刻分开。";
  else if (!win) text="整体误差较小，但至少一项逐搏技能没有改善。";
  else text="本次两列平均误差低于模板，中心化和相邻差技能均为正。";
  el("finding").textContent=text;
  el("finding").classList.toggle("warning",weak||!win||m==="template");
  el("comparison").innerHTML=table(["预测模型","column 3 · E","column 4 · E","等权 E","模板增益","S<sub>T</sub>","S<sub>c</sub>","S<sub>Δ</sub>"],
    D.models.map(k=>[`<button data-model="${k}">${names[k]}</button>`,
      ...D.channels.map(ch=>pct(sim.channels[ch].scores[k].E)),pct(all[k].E),per(all[k].gain),
      skill(all[k].S_T),skill(all[k].S_c),skill(all[k].S_delta)]),D.models.indexOf(m));
  const scenario={
    high:"压力与流量来自同一已知 RCR 驱动，逐搏变异较大。这是理想正对照。",
    low:"压力与流量满足同一 RCR，但搏间差异小。模板误差也能很低。",
    independent:"两列流量分别来自独立的合成压力，只有共同的典型搏形与实际输入相似。"}[ui.scenario];
  const pair={paired:"压力和流量按原行对应。",shuffle:"只重排测试流量，保留整搏形状。",
    block:"保留块内短时联系，换掉块顺序，接缝和慢趋势会改变。",phase:"每搏的第 k 次谐波乘以 exp(i k θ)，保留幅谱。"}[ui.pairing];
  el("explain").textContent=scenario+pair+" 当前逐搏变化占比 "+per(v.variation)+"。本页即时读数用于比较，不执行确认判定。";
}

const factors={
  delay_ms:["固定时延","ms","加时延模型允许正负时间偏差。合同 RCR 固定零时延，可能用参数补偿错误的时钟。"],
  pressure_zero_mmHg:["压力零点","mmHg","测得的压力包含固定偏置。静态总阻力根据带偏置的直流量估计，误差会传入交流参数。"],
  lowpass_hz:["流量计低通","Hz","一阶低通同时削弱高频并引入相位滞后。加时延模型会把部分仪器效应解释为流体参数。"],
  clock_ppm:["时钟漂移","ppm","时差随时间累积。训练段拟合出的常数时延无法消除后半段继续累积的漂移。"],
  noise_fraction:["相关噪声","比例","复噪声幅度按标称流量幅谱缩放，搏间自相关系数为 0.8。相邻心搏不能当作独立重复。"],
  hr_fraction:["心率变化","周期振幅比","合成周期每 27 搏完成一次正弦变化，模型仍只用训练中位周期。这里扰动的是周期，心率与周期互为倒数。"]
};
function showSweep() {
  const factor=ui.factor, [title,unit,description]=factors[factor];
  const sets=["RCR","delay"].map(m=>D.sweep.filter(r=>r.model===m&&r.factor===factor));
  el("factors").innerHTML=Object.entries(factors).map(([key,v])=>
    `<button data-factor="${key}" aria-pressed="${key===factor}">${v[0]}</button>`).join("");
  el("factorName").textContent=title+" · "+unit;
  el("factorText").textContent=description;
  const labels=sets[0].map(r=>r.level);
  perturbationChart(labels,sets.map(s=>s.map(r=>r.E_median)));
  el("perturbations").innerHTML=table([title+" / "+unit,"合同 E","加时延 E","拟合时延 / ms","R<sub>p</sub> 偏差","R<sub>d</sub> 偏差","C 偏差","有效组","失败起点"],
    sets[1].map((r,i)=>[r.level,pct(sets[0][i].E_median),pct(r.E_median),fmt(r.fitted_delay_ms_median,2),
      per(r.Rp_bias_median,1),per(r.Rd_bias_median,1),per(r.C_bias_median,1),
      r.valid+" / "+r.trials,r.failed_starts+" / "+r.total_starts]));
  const sum=k=>D.sweep.reduce((b,a)=>b+a[k],0);
  el("startCount").textContent=`总计 ${sum("trials")/2} 组（含无扰动），两种拟合共 ${sum("total_starts")} 个起点。${sum("failed_starts")} 个起点达到迭代上限，保留失败并从同组已收敛起点择优。每组只改变一个因素。导出含当前因素、相位反例所选噪声档和下方解析例。`;
}
function showTone() {
  ui.tone=equalTone(+el("rp").value,D.truth[0],D.cases.high.period_s);
  const s=ui.tone;
  el("rpValue").textContent=s.Rp+" mmHg·s/mL";
  el("equivalent").textContent=`基频相对误差 ${pct(s.E)}，第二谐波相对误差 ${pct(s.E_second_tone)}。`;
  const base=D.truth[0];
  el("solution").innerHTML=table(["量","合成真值","等价解"],[
    ["R<sub>p</sub>",base.rp,s.Rp],["R<sub>d</sub>",base.rd,s.Rd],["C",fmt(base.c,7),fmt(s.C,7)],["时差 / ms",0,fmt(s.delay_ms)]]);
}
function cards() {
  el("permutation").innerHTML="<h2>错配也可能很准</h2><p>规定的 200 搏纯电阻夹具，波动仅约 1%。每行都是同一组后 100 搏。整搏乱序仍能保留共性形状。</p>"+
    table(["计分条件","预计算 E"],[["正确配对",pct(D.row.paired,3)],["整搏乱序",pct(D.row.shuffle,3)],
      ["随机相移",pct(D.row.phase,3)],["固定模板",pct(D.row.template,3)]]);
  el("memory").innerHTML="<h2>何时需要保留状态</h2><p>参考解用增广矩阵指数。比较已知真值下 300 ms 固定窗口的去均值误差，不重新拟合参数。</p>"+
    table(["预测","有储存真值","无记忆真值"],["continuous","reset","R"].map(k=>[names[k],
      pct(D.state.storage[k].within),pct(D.state.instantaneous[k].within)]));
  el("jitter").innerHTML=`<h2>高技能也可能来自分段</h2><p>每搏的物理波形完全相同，只把压力和流量一起平移，时刻抖动标准差 8 ms。模型可得到 S<sub>c</sub> = 1。仅用压力基频相位旋转模板，column 3 和 column 4 的中心化技能也达到 ${D.channels.map(c=>fmt(D.noise[c])).join(" 和 ")}。评分捕捉了共享时间参考，不能据此推断生理状态改变。</p>`;
  el("clock").innerHTML="<h2>单点时差和波速</h2><p>R3 匹配管合成反例。远点到达时间相同，共钟双点的时间差却不同。若两点的时钟各自未知，问题仍欠定。</p>"+
    table(["波速 m/s","偏移 ms","远点 ms","两点差 ms"],D.clock.map(r=>[r.speed,fmt(r.delay_ms),fmt(r.arrival_ms[1]),fmt(r.difference_ms)]))+
    '<p class="note">没有在归档数据中虚构第二个压力测点。</p>';
}
