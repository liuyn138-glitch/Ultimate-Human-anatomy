/* Offline browser tests for the public artifact. No remote navigation or network access. */
const assert=require("node:assert/strict");
const {chromium}=require("playwright");
const {resolve,join}=require("node:path");
const {readFileSync,writeFileSync,mkdirSync}=require("node:fs");
const {pathToFileURL}=require("node:url");
const {createHash}=require("node:crypto");
const root=resolve(__dirname,"..");
const [html,dir]=process.argv.slice(2);
if(!html||!dir||!process.env.HH_CHROMIUM)throw Error("Set HH_CHROMIUM and supply app.html and a fresh output directory");
mkdirSync(dir);
const file=pathToFileURL(resolve(html)).href;
const read=p=>readFileSync(join(root,p),"utf8");
const sha=p=>createHash("sha256").update(readFileSync(p)).digest("hex");
const label=JSON.parse(read("reports/codex/lumen/ports.json"));
const digest=sha(join(root,"reports/codex/lumen/ports.json"));
const ports=Object.fromEntries(label.segments.flatMap(s=>s.ports.map(p=>[p.port_id,p])));
const series=read("examples/renal.csv").trim().split(/\r?\n/).slice(1).map(r=>r.split(","));
const tests=[],external=[],errors=[];
const report={html_sha256:sha(html),ports_sha256:digest,tests,viewports:[]};
const approx=(a,b,tol=.00051)=>assert.ok(Math.abs(a-b)<=tol,a+" vs "+b);
const checked=name=>{tests.push(name);console.log("ok",name)};
async function open(noGL=false){
  const browser=await chromium.launch({executablePath:process.env.HH_CHROMIUM,
    args:noGL?["--disable-webgl"]:["--use-gl=angle","--use-angle=swiftshader","--enable-unsafe-swiftshader"]});
  const tab=await browser.newPage({viewport:{width:1440,height:945},acceptDownloads:true,deviceScaleFactor:1});
  report.chromium=browser.version();
  tab.setDefaultTimeout(9500);
  tab.on("request",r=>{if(r.url()!==file&&!/^(data:|blob:)/.test(r.url()))external.push("unexpected request")});
  tab.on("console",m=>{if(m.type()==="error"&&!/WebGL.*(disabled|context)/i.test(m.text()))errors.push(m.text().slice(0,130))});
  tab.on("pageerror",e=>errors.push(e.message.slice(0,120)));
  await tab.route(/^(http|https|wss?):/,r=>{external.push("blocked outbound navigation");return r.abort()});
  try{
    await tab.goto(file);
    await tab.locator(".pick.active").waitFor();
    return [browser,tab];
  }catch(e){await browser.close();throw e}
}
async function testReal(){
  const [browser,p]=await open();
  const click=s=>p.locator(s).click();
  const get=s=>p.locator(s).textContent();
  const frame=()=>p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))));
  async function screenshot(name){
    await frame();
    await p.screenshot({path:join(dir,name+".png"),fullPage:true});
  }
  try{
    const app=await p.evaluate(()=>({
      webgl:document.getElementById("fallback").hidden&&document.querySelector("canvas").width>0,
      picks:document.querySelectorAll(".pick").length,atlas:Object.keys(DATA.atlas).length,
      digest:DATA.digest,stills:Object.keys(DATA.fallback).length,
      waves:Object.fromEntries(Object.values(DATA.ports).map(p=>[p.id,p.wave]))
    }));
    assert.ok(app.webgl);assert.equal(app.picks,8);assert.equal(app.atlas,11);assert.equal(app.stills,9);
    assert.equal(app.digest,digest);
    checked("standalone_webgl2_and_batch");
    let count=0;
    for(const [id,v] of Object.entries(ports)){
      for(const [name,w] of Object.entries(app.waves[id])){
        const rows=series.filter(x=>x[0]===name&&x[1]===v.side);
        assert.equal(rows.length,240);assert.equal(w.length,240);
        w.forEach((q,k)=>{approx(q,v.nominal_flux_sign*Number(rows[k][id[2]==="A"?7:8]),1e-9);count++});
      }
    }
    assert.equal(count,3840);
    report.wave_values=count;
    checked("all_signed_waveforms");
    for(const [width,height] of [[1440,945],[1366,768],[1120,710],[1024,768],[820,820],[768,1024],[390,844],[360,745],[320,690]]){
      await p.setViewportSize({width,height});await frame();
      const issues=await p.evaluate(()=>{
        const box=x=>x.getBoundingClientRect(),issues=[];
        const labels=[...document.querySelectorAll(".pin")],scene=box(document.getElementById("stage"));
        if(document.documentElement.scrollWidth>innerWidth+1)issues.push("page overflow");
        const places=[...labels,...document.querySelectorAll(".tools,#axes,#scale,.model-tag")];
        for(const pin of labels){
          const a=box(pin);
          if(a.left<scene.left||a.right>scene.right||!a.width)issues.push(pin.textContent+" clipped");
          for(const other of places){
            if(other===pin)continue;
            const b=box(other);
            if(Math.min(a.right,b.right)-Math.max(a.left,b.left)>1&&Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top)>1)
              issues.push(pin.textContent+" vs "+(other.id||other.className));
          }
        }
        return issues;
      });
      assert.deepEqual(issues,[],width+"px "+issues.join(","));
      report.viewports.push([width,height]);
      if(width===1440||width===390)await screenshot("atlas-"+width);
    }
    checked("desktop_tablet_phone_layout");
    await p.setViewportSize({width:1440,height:945});await frame();
    await click("#labels");
    assert.equal(await p.locator(".pin").first().isVisible(),false);
    await click("#labels");await click("#vessels");await click("#kidneys");
    await click("#vessels");await click("#kidneys");
    await click("#zin");await click("#zout");await click("#home");
    await click('.pin[data-id="RRV_OUT"]');
    assert.equal(await get("#port-id"),"RRV_OUT");
    assert.equal(await p.locator('[data-mode="section"]').getAttribute("aria-pressed"),"true");
    await click("#shell");await click("#wire");await click("#normals");
    await click("#shell");await click("#wire");await click("#normals");
    const bounds=await p.locator("canvas").boundingBox();
    const x=bounds.x+bounds.width*.5,y=bounds.y+bounds.height*.4;
    const before=await p.locator("#axes").innerHTML();
    await p.mouse.move(x,y);await p.mouse.down();await p.mouse.move(x+75,y+30,{steps:3});await p.mouse.up();
    await frame();
    assert.notEqual(before,await p.locator("#axes").innerHTML());
    await click("#home");
    checked("layers_rotation_pins_and_zoom");
    const tested=await p.evaluate(()=>{
      let count=0;
      const $=id=>document.getElementById(id);
      const val=(id,key,event)=>{$(id).value=key;$(id).dispatchEvent(new Event(event))};
      for(const [key,port] of Object.entries(DATA.ports)){
        document.querySelector('[data-port="'+key+'"]').click();
        if(!$("area").textContent.startsWith(port.area.toFixed(2)))throw Error("area");
        for(const mode of ["shift_mm","tilt_u_deg","tilt_v_deg"]){
          val("how",mode,"change");
          const variants=port.trials.filter(t=>t.mode===mode||t.value===0).sort((a,b)=>a.value-b.value);
          for(let i=0;i<variants.length;i++){
            const t=variants[i];
            val("amount",i-Math.floor(variants.length/2),"input");
            if(!$("trial-area").textContent.includes(t.area.toFixed(2)))throw Error("wrong area");
            const delta=parseFloat($("delta").textContent.replace("−","-"));
            if(Math.abs(delta-100*(t.area/port.trials[0].area-1))>.050001)throw Error("wrong delta");
            if(t.value!==0)count++;
          }
        }
      }
      return count;
    });
    assert.equal(tested,112);report.perturbed_planes=tested;
    checked("all_trial_controls");
    await click('[data-port="RRV_OUT"]');
    await p.selectOption("#how","shift_mm");
    await p.locator("#amount").focus();await p.keyboard.press("End");
    assert.equal(await get("#delta"),"+19.2%");
    await p.selectOption("#verdict","revise");await p.selectOption("#reason","area");
    await screenshot("trial");
    await click('[data-mode="flow"]');
    let total=0;
    for(const id of Object.keys(ports)){
      await click('[data-port="'+id+'"]');
      for(const scenario of ["symmetric","left_rp_x2"]){
        await p.selectOption("#scenario",scenario);
        const points=await p.evaluate(()=>{
          return [0,1,8,60,120,180,239].map(k=>{
            const input=document.getElementById("time");
            input.value=k;input.dispatchEvent(new Event("input"));
            return [k,Number(document.getElementById("signed").textContent.replace("−","-"))];
          });
        });
        for(const [k,q] of points){
          approx(q,app.waves[id][scenario][(k+239)%240]);total++;
        }
      }
    }
    report.displayed_flux_values=total;
    assert.equal(total,112);
    await p.selectOption("#speed","1");const t0=await get("#moment");
    await click("#play");
    await p.waitForFunction(t=>document.getElementById("moment").textContent!==t,t0);
    await click("#play");assert.equal(await get("#play"),"播放");
    await click('[data-port="LRA_IN"]');
    await p.locator("#time").focus();await p.keyboard.press("Home");
    await screenshot("flux");
    checked("phase_mapping_sign_units_and_playback");
    await click("#help");assert.equal(await p.locator("#modal").isVisible(),true);
    await p.keyboard.press("Escape");
    await click("#next");assert.equal(await get("#port-id"),"LRA_OUT");
    const [dl]=await Promise.all([p.waitForEvent("download"),click("#save")]);
    const file=join(dir,"synthetic-test-only.json");
    await dl.saveAs(file);
    const raw=readFileSync(file,"utf8"),doc=JSON.parse(raw);
    assert.equal(doc.ports_sha256,digest);
    assert.deepEqual(doc.choices.find(e=>e.port_id==="RRV_OUT"),
      {port_id:"RRV_OUT",decision:"revise",reason:"area",mode:"shift_mm",value:2});
    await p.reload();await p.locator(".pick.active").waitFor();
    await p.locator("#upload").setInputFiles(file);
    await p.waitForFunction(()=>document.getElementById("counter").textContent.startsWith("1 /"));
    await click('[data-port="RRV_OUT"]');
    assert.equal(await p.inputValue("#verdict"),"revise");
    assert.equal(await get("#delta"),"+19.2%");
    checked("help_next_export_and_read");
    for(const [k,bad] of [
      ["hash",raw.replace(digest,"0".repeat(64))],
      ["field",raw.replace('"scale": 0.85','"scale": 0.7, "scale": 0.85')],
      ["port",raw.replace("RRA_IN","RRA_OUT")],["script",raw.replace("revise","<script>")],
      ["large"," ".repeat(17000)],["offset",raw.replace('"value": 2\n','"value": 25\n')]
    ]){
      assert.notEqual(raw,bad,k);
      await p.evaluate(()=>document.getElementById("toast").textContent="");
      await p.locator("#upload").setInputFiles({name:"fixture.json",mimeType:"application/json",buffer:Buffer.from(bad)});
      await p.waitForFunction(()=>document.getElementById("toast").textContent.startsWith("未读取"));
      assert.equal(await p.inputValue("#verdict"),"revise");
    }
    checked("six_invalid_forms_rejected_without_data_loss");
  }finally{await browser.close()}
}
async function testFallback(){
  const [browser,p]=await open(true);
  try{
    assert.equal(await p.locator("#fallback").isVisible(),true);
    for(const id of Object.keys(ports)){
      await p.locator('[data-port="'+id+'"]').click();
      await p.locator('[data-mode="section"]').click();
      await p.locator("#still").evaluate(img=>img.decode());
      assert.equal(await p.locator("#still").evaluate(img=>img.naturalWidth),1050);
    }
    await p.locator('[data-mode="flow"]').click();
    assert.ok(await p.locator("#signed").textContent());
    assert.equal(await p.locator("#flow-key").isVisible(),false);
    checked("software_fallback_all_stills_and_wave");
  }finally{await browser.close()}
}
(async()=>{
  await testReal();
  await testFallback();
  assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
  checked("zero_errors_and_no_external_requests");
  report.external_requests=external.length;
  report.browser_errors=errors.length;
  writeFileSync(join(dir,"checks.json"),JSON.stringify(report,null,2)+"\n",{flag:"wx"});
})().catch(e=>{console.error(e.message.slice(0,500),errors.slice(0,2));process.exitCode=1});
