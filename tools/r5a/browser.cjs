"use strict";
// Offline smoke, geometry, CSV and numeric capture. Run from the repository root.
// Playwright is a test dependency only. Never opens an existing user profile.
const assert=require("node:assert/strict"),fs=require("node:fs"),path=require("node:path");
const {pathToFileURL}=require("node:url"),{createHash}=require("node:crypto");
const {chromium}=require("playwright");
const pagePath=path.resolve(process.argv[3]||"examples/r5a/HealthHub-Renal-Prediction.html");
const dir=path.resolve(process.argv[2]||"build/r5a-browser");
const url=pathToFileURL(pagePath).href;
const hex=bytes=>createHash("sha256").update(bytes).digest("hex");
const put=(name,obj)=>fs.writeFileSync(path.join(dir,name),JSON.stringify(obj)+"\n",{flag:"wx"});
const go=(p,key)=>p.locator('[data-view="'+key+'"]').click();
const frame=async p=>p.evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))));

async function layout(p,view) {
  await frame(p);
  const result=await p.evaluate(()=>{
    const width=document.documentElement.scrollWidth, pairs=[], clipped=[];
    for(const id of ["wave","experiment","frequency"]) {
      const root=document.getElementById(id);
      const bounds=root.getBoundingClientRect();
      if(!bounds.width) continue;
      const all=[...root.querySelectorAll("text")].map(t=>({text:t.textContent,b:t.getBoundingClientRect()}));
      for(let i=0;i<all.length;i++) {
        const a=all[i].b;
        if(a.left<bounds.left-.5||a.right>bounds.right+.5||a.top<bounds.top-.5||a.bottom>bounds.bottom+.5)
          clipped.push([id,all[i].text]);
        for(const {text,b} of all.slice(i+1)) {
          const overlapX=Math.min(a.right,b.right)-Math.max(a.left,b.left);
          const overlapY=Math.min(a.bottom,b.bottom)-Math.max(a.top,b.top);
          if(overlapX>1&&overlapY>1) pairs.push([id,all[i].text,text,+overlapX.toFixed(1),+overlapY.toFixed(1)]);
        }
      }
    }
    return {viewport:innerWidth,width,overlaps:pairs,clipped};
  });
  assert.equal(result.width,result.viewport,view+" overflow");
  assert.deepEqual(result.clipped,[],view+" clipped SVG text");
  assert.deepEqual(result.overlaps,[],view+" overlapping SVG labels");
  return {...result,view};
}
async function run() {
  const exe=process.env.R5A_BROWSER||process.env.HH_CHROMIUM;
  if(!exe||!fs.existsSync(exe)) throw Error("set R5A_BROWSER to an installed Chromium browser executable");
  fs.mkdirSync(dir,{recursive:false});
  const browser=await chromium.launch({executablePath:exe,headless:true});
  const files=[],errors=[],external=[],screens=[],geometry=[];
  const root={schema:"healthhub.r5a.browser.v1",html_sha256:hex(fs.readFileSync(pagePath)),
    browser:browser.version(),node:process.version,playwright:require("playwright/package.json").version,
    offline:true,serviceWorkers:"block",files,errors,external,screens,geometry};
  try {
    const ctx=await browser.newContext({offline:true,acceptDownloads:true,serviceWorkers:"block",
      viewport:{width:1440,height:1000},locale:"zh-CN",reducedMotion:"reduce"});
    await ctx.route("**/*",route=>{
      if(route.request().url()===url) return route.continue();
      external.push("route "+route.request().resourceType());
      return route.abort();
    });
    const p=await ctx.newPage();
    p.setDefaultTimeout(6500);
    p.on("pageerror",e=>errors.push(e.message));
    p.on("console",msg=>{if(["warning","error"].includes(msg.type())) errors.push(msg.text().slice(0,200));});
    p.on("request",r=>{if(r.url()!==url&&!r.url().startsWith("blob:")) external.push(r.resourceType());});
    await p.goto(url);
    assert.equal(await p.evaluate(()=>navigator.onLine),false);
    assert.equal(await p.locator("h1").first().textContent(),"逐搏流量实验台");
    const capture=async (name,node=p)=>{
      const png=await node.screenshot({path:path.join(dir,name+".png")});
      screens.push({name,sha256:hex(png)});
    };
    const csv=async (name,params)=>{
      const [download]=await Promise.all([p.waitForEvent("download"),p.locator("#download").click()]);
      assert.equal(await download.failure(),null);
      const file=name+".csv";
      await download.saveAs(path.join(dir,file));
      const bytes=fs.readFileSync(path.join(dir,file));
      assert(bytes.length>220&&bytes.includes("config_sha256")&&bytes.includes("healthhub.r5a.metric.v1"));
      files.push({file,sha256:hex(bytes),...params});
      await p.evaluate(()=>{document.getElementById("toast").textContent="";});
    };
    geometry.push(await layout(p,"lab"));
    await capture("lab");
    await csv("default",{page:"lab",scenario:"high",method:"paired",delay:0});
    const control=p.locator("#beat");
    await control.press("ArrowLeft");
    assert.equal(await control.inputValue(),"100");
    assert.equal(await p.locator("#stage").textContent(),"训练段");
    await p.locator("#next").click();
    assert.equal(await control.inputValue(),"101");
    await p.locator("#prev").click();
    await p.locator("#test").click();
    await p.locator("#play").click();
    await p.waitForFunction(()=>+document.getElementById("beat").value>101);
    await p.keyboard.press("Escape");
    assert.equal(await p.locator("#play").getAttribute("aria-label"),"播放");
    await control.press("End");await p.locator("#next").click();assert.equal(await control.inputValue(),"1");
    await p.locator("#prev").click();assert.equal(await control.inputValue(),"200");
    await p.locator("#reset").click();
    await p.locator("#cursor").press("ArrowRight");
    assert.equal(await p.locator("#cursor").inputValue(),"47");
    await p.locator("#delay").press("ArrowRight");assert.equal(await p.locator("#lag").textContent(),"+1 ms");
    await p.locator("#zero").click();
    await p.locator("[data-preset=late]").click();
    await p.evaluate(()=>window.scrollTo(0,0));await frame(p);
    await capture("offset");
    const before=await p.locator("#comparison").textContent(), trace=await p.locator("#wave").innerHTML();
    await p.locator("#residual").check();
    assert.equal(await p.locator("#comparison").textContent(),before);
    assert.notEqual(await p.locator("#wave").innerHTML(),trace);
    geometry.push(await layout(p,"residual"));
    await p.locator("#reset").click();
    await p.locator("[data-model=free]").click();
    assert.equal(await p.locator("#model").inputValue(),"free");
    const chosen=[];
    for(const m of ["R","template","RCR","delay","split","inertia","free"]) {
      await p.selectOption("#model",m);
      chosen.push(await p.locator("#comparison tr.highlight button").getAttribute("data-model"));
      assert.equal(chosen.at(-1),m);
    }
    root.models=chosen;
    const waveSamples=[];
    let n=0;
    for(const scenario of ["high","low","independent"]) {
      await p.locator("[data-case="+scenario+"]").click();
      for(const method of ["paired","shuffle","phase","block"]) {
        const delay=[-12,8,0,23][n%4];
        await p.selectOption("#pairing",method);
        await p.locator("#delay").fill(String(delay));
        await p.locator("#beat").fill(String(107+n));
        await p.locator("#cursor").fill(String(17+n*9));
        const model=chosen[n%chosen.length];
        await p.selectOption("#model",model);
        assert.equal(await p.locator("#lag").textContent(),(delay>0?"+":"")+delay+" ms");
        await csv("trial-"+n,{page:"lab",scenario,method,delay});
        const sample=await p.evaluate(()=>({
          values:[...document.querySelectorAll("#wave .readout")].map(x=>Number(x.textContent)),
          beat:+document.querySelector("#beat").value,t:+document.querySelector("#cursor").value,
          anchor:document.querySelector("#pairInfo").textContent
        }));
        waveSamples.push({scenario,method,delay,model,...sample});
        n++;
      }
    }
    root.wave_samples=waveSamples;
    await p.locator("#reset").click();
    await go(p,"contrast");
    geometry.push(await layout(p,"contrast"));
    await capture("contrast");
    root.factors=[];
    for(const key of ["delay_ms","pressure_zero_mmHg","lowpass_hz","clock_ppm","noise_fraction","hr_fraction"]) {
      await p.locator("[data-factor="+key+"]").click();
      assert.equal(await p.locator("[data-factor="+key+"]").getAttribute("aria-pressed"),"true");
      root.factors.push(key);
    }
    await p.locator("[data-factor=lowpass_hz]").click();
    for(const [rp,fc,noise] of [[4.5,5,0],[9,10,.02],[18,20,.1],[36,40,.3],[40,100,.1]]) {
      const btn=p.locator('[data-noise="'+noise+'"]');
      await btn.click();
      assert.equal(await btn.getAttribute("aria-pressed"),"true");
      const skills=await p.locator(".phase-meter b").allTextContents();
      assert.equal(skills.length,4);
      assert.equal(skills[1],noise===0?"不可评估":"≈ 0");
      assert(Number(skills[3])>0);
      if(fc===20) {
        await p.locator("#phaseStudy").evaluate(e=>e.scrollIntoView({block:"center"}));
        await frame(p);await capture("phase",p.locator("#phaseStudy"));
      }
      await p.locator("#rp").fill(String(rp));
      await p.locator("#cutoff").fill(String(fc));
      await csv("tone"+rp,{page:"contrast",rp,fc,noise,skills});
    }
    await p.locator("#fcReset").click();assert.equal(await p.locator("#cutoff").inputValue(),"20");
    await p.locator("#truth").click();assert.equal(await p.locator("#rp").inputValue(),"18");
    await go(p,"record");
    assert.equal(await p.locator("#record svg, #record canvas, #record img").count(),0);
    for(const split of ["archive","pressure"]) {
      await p.locator("[data-split="+split+"]").click();
      assert((await p.locator("#record").textContent()).includes("单只开发动物"));
      await csv(split,{page:"record",split});
    }
    await go(p,"method");
    assert((await p.locator("#status").textContent()).includes("PENDING"));
    assert((await p.locator("#status").textContent()).includes("PASS"));
    await csv("invalid",{page:"method"});
    for(const [w,h] of [[1280,720],[960,780],[768,1024],[390,844],[320,812]]) {
      await p.setViewportSize({width:w,height:h});
      for(const name of ["lab","contrast","record","method"]) {
        await go(p,name);geometry.push(await layout(p,name));
        if (name==="lab"&&w===390) await capture("narrow");
        if (name==="contrast") {
          assert.equal(await p.locator("#phaseBars").evaluate(el=>[...el.querySelectorAll("div,b,small")]
            .filter(n=>n.scrollWidth>n.clientWidth+1&&n.clientWidth).length),0);
          if(w===390) {
            // A larger-than-viewport clip can capture fixed content at negative
            // screen coordinates. Fit the entire panel within a taller viewport.
            assert.equal(await p.locator(".skip").evaluate(e=>e.getBoundingClientRect().bottom<0),true);
            await p.setViewportSize({width:w,height:1380});
            await p.locator("#phaseStudy").evaluate(e=>e.scrollIntoView({block:"center"}));
            await frame(p);await capture("phasephone",p.locator("#phaseStudy"));
            await p.setViewportSize({width:w,height:h});
          }
        }
        if (name==="lab"&&w<=390) {
          await p.locator("[data-preset=shuffle]").click();
          await p.locator("#residual").check();
          geometry.push(await layout(p,"weak-residual"));
          await p.locator("#reset").click();
        }
      }
    }
    await go(p,"lab");await p.locator("[data-preset=break]").click();
    await csv("phone",{page:"lab",scenario:"independent",method:"paired",delay:0});
    assert.deepEqual(errors,[]);assert.deepEqual(external,[]);
    put("browser.json",root);
    console.log("PASS",root.browser,"layouts",geometry.length,"exports",files.length);
  } catch(e) {
    put("failed.json",{...root,status:"FAILED"});
    throw e;
  } finally {await browser.close();}
}
run().catch(e=>{console.error(e);process.exitCode=1;});
