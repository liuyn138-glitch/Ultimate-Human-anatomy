// Reopen a pinned local page. Verify rendered face IDs, ownership, signs and time samples.
'use strict';
const {strict: assert} = require('node:assert');
const {chromium} = require('playwright');
const {readFileSync, writeFileSync, mkdirSync} = require('node:fs');
const {resolve, join} = require('node:path');
const {pathToFileURL} = require('node:url');
const {createHash} = require('node:crypto');
const digest=p=>createHash('sha256').update(readFileSync(p)).digest('hex');
const table=p=>readFileSync(p,'utf8').trim().split(/\r?\n/).map(row=>row.split(','));
const root=resolve(__dirname,'..');
const num=s=>Number(s.split(' ')[0].replace('−','-'));
const close=(x,y,tol)=>assert.ok(Math.abs(x-y)<=tol,[x,y,tol].join(' '));
const examples=join(root,'examples/renal.csv');
const result=join(root,'reports/codex/lumen/volume/volumes.json');
const widths=[320,360,375,430,580,581,640,770,771,850,960,961,1070,1071,1280,1440];
async function run(input,dest) {
  mkdirSync(dest);
  const html=resolve(input,'HealthHub-Mesh-Review.html');
  const csv=resolve(input,'face-flux.csv');
  const problems=[];
  const browser=await chromium.launch({executablePath:process.env.HH_CHROMIUM||undefined});
  try {
    const page=await browser.newPage({viewport:{width:1280,height:1050}});
    page.on('pageerror',e=>problems.push(e.name));
    page.on('console',m=>{if(m.type()==='error')problems.push(m.text())});
    page.on('request',r=>{if(!r.url().startsWith('file:'))problems.push('network')});
    await page.route(/^https?:/,r=>r.abort());
    await page.goto(pathToFileURL(html).href);
    await page.waitForSelector('#delta polygon[data-face]');
    const data=JSON.parse(await page.locator('#payload').textContent());
    assert.equal(data.summary,digest(result));
    const trusted=JSON.parse(readFileSync(result));
    assert.equal(data.flow, trusted.waveform_sha256);
    const source=table(csv), samples=table(examples).slice(1);
    assert.deepEqual(source.shift(),data.columns);
    assert.equal(source.length,5952);
    assert.equal(samples.length,960);
    assert.equal(await page.inputValue('#id'),'4687');
    assert.equal(await page.innerText('#half'),'6.12%');
    await page.screenshot({path:join(dest,'map.png'),fullPage:true});
    for(const width of widths){
      await page.setViewportSize({width,height:960});
      const issues=await page.evaluate(()=>{
        const all=sel=>[...document.querySelectorAll(sel)];
        const checks=all('button,select,.map,.readout,.score,.top,.badge,.metric,.current,nav,.finder,.range');
        const bad=checks.filter(e=>e.scrollWidth>e.clientWidth+2).map(e=>e.id||e.className);
        if(document.documentElement.scrollWidth>innerWidth) bad.push('scroll');
        const a=all('.map').map(e=>e.getBoundingClientRect());
        if(a[0].right>a[1].left && a[0].bottom>a[1].top) bad.push('overlap');
        for(const chart of all('.map')){
          const r=chart.getBoundingClientRect();
          for(const el of chart.querySelectorAll('polygon,text,circle,path')){
            const c=el.getBoundingClientRect();
            if(c.left<r.left-1||c.top<r.top-1||c.right>r.right+1||c.bottom>r.bottom+1){
              bad.push(el.nodeName);break;
            }
          }
        }
        return bad;
      });
      assert.deepEqual(issues,[],'layout at '+width+' '+issues);
    }
    await page.setViewportSize({width:1280,height:1050});
    let cells=0, times=0, gestures=0;
    for(const s of trusted.segments) {
      const d=data.data[s.id];
      assert.equal(d.cells,s.cells);
      assert.equal(d.best,s.layers);
      assert.equal(d.angle,s.vtk.min_interior_deg);
      assert.deepEqual(d.scores,s.trials.map(row=>row.min_mean_ratio));
      await page.click('[data-s="'+s.id+'"]');
      for(const [e,p] of d.ports.entries()){
        await page.click('[data-e="'+e+'"]');
        await page.selectOption('#mode','-1');
        assert.equal(p.label,s.id+(e?'_OUT':'_IN'));
        close(p.half,s.projection[p.label].centroid_half_l1_relative,1e-10);
        assert.equal(p.rows.length,s.projection[p.label].target_triangles);
        assert.equal(p.sign,e?1:-1);
        const original=source.filter(r=>r[0]===p.label).map(r=>r.slice(1).map(Number));
        assert.deepEqual(p.rows,original);
        for(const r of p.rows){
          assert.ok(Number.isInteger(r[1])&&r[1]>=0&&r[1]<s.cells);
          assert.ok([0,1,2,3].includes(r[2]) && r[3]>0 && p.sign*r[4]>0);
          assert.ok(Math.abs(r[4])*p.area/r[3]<2.1);
          assert.ok(Math.abs(r[5]-r[4])*p.area/r[3]<=.5);
        }
        close(p.rows.reduce((u,r)=>u+r[4],0),p.sign,1e-10);
        close(p.rows.reduce((u,r)=>u+r[5],0),p.sign,1e-10);
        const readings=await page.evaluate(()=>{
          const a=[...document.querySelectorAll('#exact [data-i]')];
          const b=[...document.querySelectorAll('#delta [data-i]')];
          if(a.length!==b.length)throw Error('triangle mismatch');
          return a.map((el,i)=>{
            const target=i%2?el:b[i];
            if(el.dataset.face!==b[i].dataset.face||el.getAttribute('points')!==b[i].getAttribute('points'))
              throw Error('different plots');
            target.dispatchEvent(new MouseEvent('click',{bubbles:true}));
            for(const m of document.querySelectorAll('polygon.inner')){
              if(m.getAttribute('points')!==el.getAttribute('points')) throw Error('marker mismatch');
            }
            return [Number(document.querySelector('#id').value),
              ...[...document.querySelectorAll('.readout b')].map(v=>v.textContent)];
          });
        });
        assert.equal(readings.length,p.rows.length);
        readings.forEach(([id,...txt],j)=>{
          const [fid,owner,vertex,area,q,c,qm,vol]=p.rows[j];
          const vals=txt.map(num);
          assert.equal(id,fid);
          for(const [k,v] of [area,q,c,c-q,owner,vertex,vol,qm].entries()){
            close(vals[k],v,[5.01e-6,5.01e-8,5.01e-8,5.01e-8,0,0,5.01e-7,5.01e-6][k]);
          }
        });
        cells+=readings.length;
        // Exercise real point picking in addition to dispatching every event.
        for(const plot of ['#exact','#delta']){
          const i=Math.floor(p.rows.length*.37);
          const pt=await page.locator(plot+' [data-i="'+i+'"]').evaluate(el=>{
            const p=el.getAttribute('points').split(' ').map(t=>t.split(',').map(Number));
            const c=p.reduce((s,a)=>[s[0]+a[0]/3,s[1]+a[1]/3],[0,0]);
            const o=new DOMPoint(c[0],c[1]).matrixTransform(el.getScreenCTM());
            return {x:o.x,y:o.y};
          });
          await page.mouse.click(pt.x,pt.y);
          assert.equal(Number(await page.inputValue('#id')),p.rows[i][0]);
          gestures++;
        }
        await page.fill('#id',String(p.rows[0][0]));await page.press('#id','Enter');
        assert.ok(await page.isDisabled('#prev'));
        await page.click('#next');
        assert.equal(Number(await page.inputValue('#id')),p.rows[1][0]);
        await page.click('#prev');await page.click('#worst');
        const row=p.rows.reduce((a,b)=>Math.abs(a[5]-a[4])>=Math.abs(b[5]-b[4])?a:b);
        assert.equal(Number(await page.inputValue('#id')),row[0]);
        for(const [mode,scenario] of data.cases.entries()){
          await page.selectOption('#mode',String(mode));
          const list=samples.filter(t=>t[0]===scenario&&t[1]===s.id[0]);
          assert.equal(list.length,240);
          const cycle=await page.evaluate(()=>{
            const phase=document.querySelector('#phase');
            return Array.from({length:240},(_,j)=>{
              phase.value=String(j);
              phase.dispatchEvent(new Event('input'));
              return [document.querySelector('#instant').textContent,
                      document.querySelector('#flowout').textContent,
                      ...[...document.querySelectorAll('#facevals b')].slice(1).map(v=>v.textContent)];
            });
          });
          cycle.forEach(([timing,total,a,b,diff],j)=>{
            const source=list[(j+239)%240];
            const q=Number(source[s.id[2]==='A'?7:8]);
            assert.ok(q>0 && q<18);
            assert.ok(timing.startsWith('第 '+source[2]+' 步'));
            close(num(total),p.sign*q,5.01e-5);
            close(num(a),row[4]*q,5.01e-8);
            close(num(b),row[5]*q,5.01e-8);
            close(num(diff),(row[5]-row[4])*q,5.01e-8);
          });
          times+=cycle.length;
        }
        if(p.label==='LRA_IN'){
          await page.fill('#phase','36');
          await page.screenshot({path:join(dest,'wave.png'),fullPage:true});
        }
      }
    }
    assert.equal(cells,5952);assert.equal(times,3840);
    await page.click('summary');
    assert.ok((await page.innerText('#origin')).includes(data.summary));
    assert.deepEqual(problems,[]);
    const report={chromium:browser.version(),page_sha256:digest(html),csv_sha256:digest(csv),
      volume_report_sha256:data.summary,simulated_widths:widths,faces_activated:cells,
      pointer_clicks:gestures,phase_samples:times,errors_or_network_requests:problems};
    writeFileSync(join(dest,'browser.json'),JSON.stringify(report,null,2)+'\n',{flag:'wx'});
    console.log(report);
  }finally{await browser.close()}
}
run(...process.argv.slice(2)).catch(e=>{console.error(e);process.exitCode=1;});
