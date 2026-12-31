"use strict";
// Browser implementation. Complex values are [Re,Im]. Each beat has DC + ten phasors.
const PI2=2*Math.PI;
const add=(a,b)=>[a[0]+b[0],a[1]+b[1]];
const sub=(a,b)=>[a[0]-b[0],a[1]-b[1]];
const mul=(a,b)=>[a[0]*b[0]-a[1]*b[1],a[1]*b[0]+a[0]*b[1]];
const abs2=z=>z[0]*z[0]+z[1]*z[1];
const polar=t=>[Math.cos(t),Math.sin(t)];
const average=values=>values.includes(null)?null:values.reduce((x,y)=>x+y,0)/values.length;
const keyMean=rows=>Object.fromEntries(Object.keys(rows[0]).map(k=>[k,average(rows.map(r=>r[k]))]));

function predict(p,fit,name) {
  if (name==="template") return fit.template;
  return p.map((z,k)=>k?mul(z,fit.H[name][k-1]):[z[0]/fit.R,0]);
}
function transform(test,i,method,delayMs,period,pair) {
  const index=method==="shuffle"?pair.shuffle[i]:method==="block"?pair.first_block[i]:i;
  const phase=(method==="phase"?pair.theta[i]:0)-PI2*delayMs/(1000*period);
  // Reordering Y-T and adding the same T is exactly reordering Y.
  return {index,phase,y:test[index].map((z,k)=>k?mul(z,polar(k*phase)):z)};
}
function wave(a,tMs,period) {
  const phi=PI2*tMs/(period*1000);
  return a.reduce((v,z,k)=>v+z[0]*Math.cos(k*phi)-z[1]*Math.sin(k*phi),0);
}
function centeredEnergy(rows) {
  const mu=[average(rows.map(z=>z[0])),average(rows.map(z=>z[1]))];
  return rows.reduce((b,z)=>b+abs2(sub(z,mu)),0);
}
function diffEnergy(a) {
  let s=0;
  for (let i=1;i<a.length;i++) s+=abs2(sub(a[i],a[i-1]));
  return s;
}
function evaluate(pred,y,fit,eps) {
  let power=0,err=0,resid=0,cy=0,ce=0,dy=0,de=0,dc=0,deDC=0,all=0,allErr=0;
  for (let k=0;k<=fit.keep.length;k++) {
    const b=y.map(q=>q[k]), dif=b.map((v,i)=>sub(pred[i][k],v));
    const energy=a=>a.reduce((x,z)=>x+abs2(z),0);
    if (k===0) {dc=energy(b); deDC=energy(dif); continue;}
    all+=energy(b); allErr+=energy(dif);
    if (!fit.keep[k-1]) continue;
    power+=energy(b);
    err+=energy(dif);
    resid+=energy(b.map(z=>sub(z,fit.template[k])));
    cy+=centeredEnergy(b); ce+=centeredEnergy(dif);
    dy+=diffEnergy(b); de+=diffEnergy(dif);
  }
  function ratio(a,b,scale=1) {
    return b>eps*eps*Math.max(1,scale)?Math.sqrt(a/b):null;
  }
  const skill=(a,b)=>b>eps*eps*Math.max(1,power)?1-a/b:null;
  const rel=ratio(err,resid,power);
  return {E:ratio(err,power,all),E_all10:ratio(allErr,all),E_DC:ratio(deDC,dc),
    gain:rel===null?null:1-rel,S_T:skill(err,resid),S_c:skill(ce,cy),
    S_delta:skill(de,dy),variation:ratio(cy,power)};
}
function simulate(data,key,method,delayMs) {
  const a=data.cases[key], n=a.train;
  const result={channels:{},equal:{}};
  for(const ch of data.channels) {
    const f=a.fit[ch], test=a.Q[ch].slice(n);
    const targets=test.map((_,i)=>transform(test,i,method,delayMs,a.period_s,data.pair));
    const y=targets.map(row=>row.y);
    const scores={};
    for(const model of data.models) {
      scores[model]=evaluate(a.P.slice(n).map(p=>predict(p,f,model)),y,f,data.eps);
    }
    result.channels[ch]={scores,targets};
  }
  for(const model of data.models) {
    result.equal[model]=keyMean(data.channels.map(ch=>result.channels[ch].scores[model]));
  }
  return result;
}
function equalTone(rp,truth,period) {
  const w=PI2/period, R=truth.rp+truth.rd, rd=R-rp;
  function response(r,c,t,k) {
    const z=w*k*r*(R-r)*c/R;
    const magnitude=Math.hypot(1,R/r*z)/Math.hypot(1,z);
    const phi=Math.atan(R/r*z)-Math.atan(z)-w*k*t;
    return polar(phi).map(x=>x*magnitude);
  }
  const h=response(truth.rp,truth.c,0,1), m2=abs2(h), b=R/rp;
  const z=Math.sqrt((m2-1)/(b*b-m2)), C=z*R/(w*rp*rd);
  const t=(Math.atan(b*z)-Math.atan(z)-Math.atan2(h[1],h[0]))/w;
  function error(k) {
    const trueH=response(truth.rp,truth.c,0,k);
    return Math.sqrt(abs2(sub(response(rp,C,t,k),trueH))/abs2(trueH));
  }
  return {Rp:rp,Rd:rd,C,delay_ms:t*1000,E:error(1),E_second_tone:error(2)};
}
