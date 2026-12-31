function equivalentInstrument(fc,source,t) {
  const {rp,rd,c}=source, R=rp+rd, tau=rd*c, lam=1/(2*Math.PI*fc);
  const Rp=rp+lam/c,Rd=R-Rp,C=tau/Rd,L=rp*lam;
  if(!(Rd>0)) throw Error("nonpositive distal resistance");
  const inv=z=>[z[0]/abs2(z),-z[1]/abs2(z)];
  const measured=[],fitted=[];
  const errors=[];
  for(let k=0;k<=10;k++) {
    const w=PI2*k/t;
    const Z0=add([rp,0],mul([rd,0],inv([1,w*tau])));
    const Z1=add([Rp,w*L],mul([Rd,0],inv([1,w*Rd*C])));
    const before=mul([R,0],inv(mul(Z0,[1,w*lam])));
    const after=mul([R,0],inv(Z1));
    errors.push(Math.sqrt(abs2(sub(before,after))/abs2(before)));
    measured.push(Math.sqrt(abs2(before)));fitted.push(Math.sqrt(abs2(after)));
  }
  return {measured,fitted,parameters:{frequency_hz:fc,Rp,Rd,C,L,relative_max:Math.max(...errors)}};
}
function showInstrument() {
  const fc=+el("cutoff").value, source=D.truth[0];
  const {measured,fitted,parameters}=equivalentInstrument(fc,source,D.cases.high.period_s);
  const {Rp,Rd,C,L,relative_max}=parameters;
  ui.instrument=parameters;
  el("fc").textContent=fc+" Hz";
  el("inertial").innerHTML=table(["参数","有仪器","无仪器"],[
    ["R<sub>p</sub>",source.rp,fmt(Rp)],["R<sub>d</sub>",source.rd,fmt(Rd)],
    ["C",fmt(source.c,7),fmt(C,7)],["L","0",fmt(L,7)]]);
  el("maximum").textContent="直流与十次谐波的复导纳最大相对差为 "+relative_max.toExponential(2)+"。两条曲线重合，同时只画幅值。";
  const worst=Math.max(...D.wideband.map(r=>r.max_relative_equations));
  el("aliasText").textContent=`横轴为谐波次数，纵轴为无量纲幅值 |RH|。实时图用 0–10 次，单独的 Python 预计算在 5 档、每档 ${D.transfer_points} 个频点核对，最大相对差 ${worst.toExponential(3)}。等价要求低通时间常数小于 Rd × C 且输入历史一致。下一步需要独立测量仪器频响。`;
  const svg=el("frequency"), W=svg.clientWidth, H=svg.clientHeight;
  if(!W) return;
  const peak=Math.ceil(Math.max(...measured));
  const X=j=>32+(W-50)*j/10,Y=v=>H-26-(H-46)*v/peak;
  let html="";
  for(let j=0;j<=peak;j++) html+=line(X(0),Y(j),X(10),Y(j))+label(X(0)-10,Y(j)+4,j,"end");
  for(let j=0;j<=10;j++) html+=label(X(j),H-6,j,"middle");
  for (const [i,values] of [measured,fitted].entries()) {
    const col=i?AMBER:BLUE;
    html+=path(values.map((v,j)=>(j?"L":"M")+X(j)+" "+Y(v)).join(" "),col,i?2:3.5,i?"7,5":"");
    values.forEach((v,j)=>{html+=dot(X(j),Y(v),col,i?2.6:5);});
  }
  svg.innerHTML=html;
}
