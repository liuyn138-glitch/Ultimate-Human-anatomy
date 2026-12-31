'use strict';
(()=>{
  const by=id=>document.getElementById(id);
  const input=JSON.parse(by('payload').textContent);
  const path=(svg,name,attrs,content)=>{
    const el=document.createElementNS('http://www.w3.org/2000/svg',name);
    for(const [k,v] of Object.entries(attrs)) el.setAttribute(k,v);
    if(content!==undefined) el.textContent=content;
    svg.append(el);return el;
  };
  let segment='RRV',end=0,choice=0,extreme=0;
  const data=()=>input.data[segment], port=()=>data().ports[end];
  const phase=()=>Number(by('phase').value);
  const scenario=()=>Number(by('mode').value);
  const asNumber=v=>v.toLocaleString('en-US');
  const signed=(v,k=6)=>(v<0?'−':v>0?'+':'')+Math.abs(v).toFixed(k);
  const mix=(a,b,weight)=>'rgb('+a.map((x,i)=>Math.round(x*(1-weight)+b[i]*weight)).join(',')+')';
  function color(x,isDiff) {
    if(isDiff){
      const f=Math.min(1,2*Math.abs(x));
      return mix([244,244,233],x<0?[38,89,150]:[188,72,30],f);
    }
    return x<1 ? mix([227,244,237],[118,198,179],x)
      : mix([118,198,179],[0,70,91],Math.min(1,(x-1)/1.1));
  }
  function draw(id,change) {
    const p=port(),svg=by(id);
    svg.replaceChildren();
    const max=(axis)=>Math.max(...p.uv.map(point=>Math.abs(point[axis])));
    const k=Math.min(163/max(0),138/max(1));
    const pos=p.uv.map(([x,y])=>[(186+x*k).toFixed(3),(149-y*k).toFixed(3)].join(','));
    p.triangles.forEach((t,i)=>{
      const [face,,,area,q,r]=p.rows[i];
      const value=(change?Math.abs(r)-Math.abs(q):Math.abs(q))*p.area/area;
      path(svg,'polygon',{points:t.map(j=>pos[j]).join(' '),fill:color(value,change),'data-i':i,'data-face':face});
    });
    path(svg,'path',{d:'M16 302v8m0 -4h'+k+'m0 -4v8',stroke:'#415e70','stroke-width':1.5,fill:'none'});
    path(svg,'text',{x:23+k,y:310},'1 mm');
    path(svg,'text',{x:358,y:310,'text-anchor':'end'},asNumber(p.rows.length)+' 个面');
    path(svg,'polygon',{class:'mark outer'});
    path(svg,'polygon',{class:'mark inner'});
    const locator=path(svg,'g',{class:'locator'});
    path(locator,'circle',{r:15,class:'halo'});
    path(locator,'circle',{r:15,class:'bound'});
    path(svg,'text',{class:'face-label',x:9,y:20});
  }
  function line(target,label,value,special=false) {
    const row=document.createElement('div');
    const key=document.createElement('span'), val=document.createElement('b');
    key.textContent=label;val.textContent=value;
    row.className=special?'readout em':'readout';row.append(key,val);target.append(row);
  }
  function read() {
    const p=port(),r=p.rows[choice];
    const mode=scenario(),i=phase();
    const factor=mode<0?1:data().waves[mode][i];
    by('instant').textContent=mode<0?'整面外向通量':'第 '+(i||240)+' 步　·　'+(i/240).toFixed(3)+' s';
    by('flowout').textContent=signed(factor*p.sign,4)+' mL/s';
    const cursor=by('cursor');
    if(cursor) cursor.setAttribute('transform','translate('+(479*i/239+.5)+' 0)');
    const f=by('facevals'),c=by('cellvals');
    f.replaceChildren();c.replaceChildren();
    line(f,'面面积',r[3].toFixed(5)+' mm²');
    line(f,'交叠积分',signed(r[4]*factor,7)+' mL/s');
    line(f,'质心法',signed(r[5]*factor,7)+' mL/s');
    line(f,'外向通量差',signed((r[5]-r[4])*factor,7)+' mL/s',true);
    line(c,'相邻四面体 ID',String(r[1]));
    line(c,'局部对顶点',String(r[2]));
    line(c,'单元体积',r[7].toFixed(6)+' mm³');
    line(c,'单元形状 Q',r[6].toFixed(5));
  }
  function pick(index) {
    const p=port();
    choice=Math.min(p.rows.length-1,Math.max(0,index));
    by('id').value=p.rows[choice][0];
    by('prev').disabled=choice===0;
    by('next').disabled=choice===p.rows.length-1;
    for(const id of ['exact','delta']){
      const svg=by(id);
      const points=svg.children[choice].getAttribute('points');
      svg.querySelectorAll('.mark').forEach(m=>m.setAttribute('points',points));
      const center=points.split(' ').map(v=>v.split(',').map(Number)).reduce((a,b)=>[a[0]+b[0]/3,a[1]+b[1]/3],[0,0]);
      svg.querySelector('.locator').setAttribute('transform','translate('+center.join(' ')+')');
      const label=svg.querySelector('.face-label');
      label.setAttribute('x',center[0]<186?363:9);
      label.setAttribute('text-anchor',center[0]<186?'end':'start');
      label.textContent='面 '+p.rows[choice][0];
    }
    read();
  }
  function signal() {
    const svg=by('trace'),mode=scenario();
    svg.replaceChildren();
    by('phase').disabled=mode<0;
    const wave=mode<0?Array(240).fill(1):data().waves[mode];
    const pts=wave.map((v,i)=>[i*479/239+.5,40-v*2].join(','));
    [4,22,40].forEach(y=>path(svg,'line',{x1:0,x2:480,y1:y,y2:y,stroke:'#d4e3e3','stroke-dasharray':'4 5'}));
    path(svg,'path',{d:'M'+pts.join('L')+'L479.5,42L.5,42Z',fill:'#e2f2f0'});
    path(svg,'polyline',{points:pts.join(' '),stroke:'#087673','stroke-width':2,fill:'none'});
    if(mode>=0) path(svg,'line',{id:'cursor',x1:0,x2:0,y1:0,y2:42,stroke:'#b84813','stroke-width':2.4});
    read();
  }
  function show() {
    const d=data(),p=port();
    document.querySelectorAll('[data-s]').forEach(b=>b.setAttribute('aria-pressed',b.dataset.s===segment));
    document.querySelectorAll('[data-e]').forEach(b=>b.setAttribute('aria-pressed',Number(b.dataset.e)===end));
    by('ref').textContent=p.label+'  /  '+d.fj;
    by('half').textContent=(p.half*100).toFixed(2)+'%';
    by('summary').textContent='两种算法的整面总量一致。若要从质心法还原交叠积分，需将这个比例的流量移到其他三角面。';
    by('id').min=p.rows[0][0];by('id').max=p.rows.at(-1)[0];
    by('range').textContent=by('id').min+' 至 '+by('id').max;
    by('geometry').textContent=d.best+' 层　·　'+asNumber(d.cells)+' 个四面体　·　'+d.body.toFixed(2)+' mm³';
    by('minq').textContent=d.scores[d.best-1].toFixed(4);
    by('angle').textContent=d.angle.toFixed(2)+'°';
    by('levels').replaceChildren();
    d.scores.forEach((q,i)=>{
      const bar=document.createElement('span');
      bar.style.height=100*q/.6+'%';
      bar.title=(i+1)+' 层　最小 Q '+q.toFixed(5);
      if(i+1===d.best) bar.className='best';
      by('levels').append(bar);
    });
    by('origin').textContent='端面中心 mm　'+p.center.map(x=>x.toFixed(4)).join(', ')+
      '　｜　外法向　'+p.normal.map(x=>x.toFixed(5)).join(', ')+
      '　｜　体网格报告 SHA-256　'+input.summary+'　｜　波形 SHA-256　'+input.flow;
    const diff=r=>Math.abs(r[4]-r[5]);
    extreme=p.rows.reduce((best,r,i)=>diff(r)>diff(p.rows[best])?i:best,0);
    draw('exact',false);draw('delta',true);
    pick(extreme);signal();
  }
  document.querySelectorAll('[data-s]').forEach(b=>b.onclick=()=>{segment=b.dataset.s;show()});
  document.querySelectorAll('[data-e]').forEach(b=>b.onclick=()=>{end=Number(b.dataset.e);show()});
  by('mode').onchange=signal;
  by('phase').oninput=read;
  by('prev').onclick=()=>pick(choice-1);
  by('next').onclick=()=>pick(choice+1);
  by('worst').onclick=()=>pick(extreme);
  by('id').onchange=()=>{
    const val=by('id').valueAsNumber;
    const idx=port().rows.findIndex(r=>r[0]===val);
    pick(idx<0?choice:idx);
  };
  for(const id of ['exact','delta']){
    by(id).onclick=e=>{if(e.target.hasAttribute('data-i')) pick(Number(e.target.getAttribute('data-i')))};
  }
  show();
})();
