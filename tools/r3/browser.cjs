/* Offline acceptance against the generated local file. External network is blocked. */
"use strict";
const {chromium} = require("playwright");
const assert = require("node:assert/strict");
const path = require("node:path");
const fs = require("node:fs");
const {pathToFileURL} = require("node:url");
const {createHash} = require("node:crypto");

const [file, directory]=process.argv.slice(2);
if (!file || !directory) throw Error("node tools/r3/browser.cjs HTML NEW_DIRECTORY");
const root=path.resolve(directory);
fs.mkdirSync(root);
const dest=name=>path.join(root,name);
const sha=file=>createHash("sha256").update(fs.readFileSync(file)).digest("hex");
const report={schema:"healthhub.pulse.offline.v1",status:"INCOMPLETE",page:sha(file),
  node:process.version,playwright:require("playwright/package.json").version,
  tests:[],screenshots:{},downloads:{},errors:[],external_requests:[],layouts:[]};
function ok(label){report.tests.push(label);console.log("PASS",label);}
function output(){
  fs.writeFileSync(dest("browser.json"), JSON.stringify(report,null,2)+"\n",{flag:"wx"});
}
async function main(){
  const browser=await chromium.launch({headless:true,executablePath:process.env.HH_CHROMIUM||undefined});
  try{
    report.chromium=browser.version();
    const context=await browser.newContext({offline:true,serviceWorkers:"block",acceptDownloads:true,
      locale:"zh-CN",viewport:{width:1440,height:980},deviceScaleFactor:1});
    await context.route(/^(https?|wss?):/i,async route=>{
      report.external_requests.push(new URL(route.request().url()).protocol);
      await route.abort("internetdisconnected");
    });
    const p=await context.newPage();
    p.setDefaultTimeout(10000);
    p.on("pageerror",e=>report.errors.push(e.name+": "+e.message.slice(0,150)));
    p.on("console",m=>{if(m.type()==="error")report.errors.push(m.text().slice(0,150));});
    const at=s=>p.locator(s);
    const click=s=>at(s).click();
    const value=s=>at(s).inputValue();
    const text=s=>at(s).innerText();
    const group=(id,n)=>at("#"+id+" button").nth(n).click();
    const nav=n=>click('[data-page="'+n+'"]');
    const rendered=()=>p.evaluate(()=>new Promise(resolve=>requestAnimationFrame(()=>requestAnimationFrame(()=>resolve()))));
    const active=async()=>{
      await rendered();
      assert.equal(await p.locator("body").getAttribute("data-ready"),"true");
      assert.equal(await at("#fatal").isVisible(),false);
      assert.deepEqual(report.errors,[]);
      assert.deepEqual(report.external_requests,[]);
    };
    const shot=async(name)=>{
      await active();
      await at("#toast").waitFor({state:"hidden"});
      const pic=dest(name+".png");
      await p.screenshot({path:pic,fullPage:true,animations:"disabled"});
      report.screenshots[path.basename(pic)]=sha(pic);
    };
    const download=async(name,selector="#export")=>{
      await active();
      const [download]=await Promise.all([p.waitForEvent("download"),click(selector)]);
      assert.match(download.suggestedFilename(),/^HealthHub-[-.a-zA-Z0-9]+\.csv$/);
      const save=dest(name+".csv");
      await download.saveAs(save);
      const data=fs.readFileSync(save,"utf8");
      assert.ok(data.startsWith("\uFEFF# schema=HealthHub.pulse.lab.v1\r\n# protocol_sha256="));
      assert.ok(!/NaN|Infinity|undefined|\[object Object\]/.test(data));
      report.downloads[path.basename(save)]={bytes:fs.statSync(save).size,sha256:sha(save),
        rows:data.trim().split("\r\n").filter(row=>!row.trim().startsWith("#")).length-1};
    };
    const digestCanvas=async selector=>at(selector).evaluate(el=>el.toDataURL()).then(v=>createHash("sha256").update(v).digest("hex"));
    await p.goto(pathToFileURL(path.resolve(file)).href,{waitUntil:"load"});
    await p.waitForFunction(()=>document.body.dataset.ready);
    await active();
    assert.equal(await p.evaluate(()=>navigator.onLine),false);
    assert.match(await text("#status"),/摘要已核对/);
    assert.equal(await p.evaluate(()=>performance.getEntriesByType("resource").length),0);
    ok("file protocol, offline, no resource fetch, Float64 digest verification");
    await shot("propagation");
    await download("high-sync");
    const map=await digestCanvas("#travel");
    const terminal=await text("#terminal");
    const reference=await digestCanvas("#space");
    const initialFlow=await digestCanvas("#offsetChart");
    await click("#switch");
    assert.equal(await at("#switch").getAttribute("aria-checked"),"true");
    assert.equal(await digestCanvas("#space"),reference);
    assert.equal(await digestCanvas("#travel"),map);
    assert.equal(await text("#terminal"),terminal);
    assert.notEqual(await digestCanvas("#offsetChart"),initialFlow);
    assert.match(await text("#readDelay"),/[+]5.00/);
    await download("high-plus5");
    ok("clock affects only observed flow, fixed frame identical pressure canvas");
    await click("#switch");
    await at("#time").press("Home");assert.equal(await value("#time"),"0");
    assert.equal(await at("#prev").isDisabled(),true);assert.match(await text("#readTime"),/^0\.000/);
    await click("#next");assert.equal(await value("#time"),"1");
    await click("#prev");assert.equal(await value("#time"),"0");
    await at("#time").press("End");assert.equal(await value("#time"),"400");
    assert.equal(await at("#next").isDisabled(),true);assert.match(await text("#readTime"),/^50\.000/);
    await at("#time").press("ArrowLeft");assert.equal(await value("#time"),"399");
    await p.keyboard.press("ArrowRight");assert.equal(await value("#time"),"400");
    await p.keyboard.press("Home");await p.keyboard.press("Space");
    await p.waitForFunction(()=>+document.querySelector("#time").value>=4);
    await p.keyboard.press("Space");
    assert.equal(await at("#play").getAttribute("aria-label"),"播放");
    const saved=await value("#time");await rendered();assert.equal(await value("#time"),saved);
    await at("#speed").selectOption("4");
    await at("#time").press("End");await at("#time").press("ArrowLeft");await click("#play");
    await p.waitForFunction(()=>document.querySelector("#play").getAttribute("aria-label")==="播放");
    assert.equal(await value("#time"),"400");
    await click("#play");
    await p.waitForFunction(()=>+document.querySelector("#time").value<400);
    await click("#play");
    ok("first and last frame, native slider, pointer steps, keyboard, pause, speed, end and replay");
    await click('[data-fraction="1.5"]');assert.equal(await value("#time"),"232");
    const high=parseFloat(await text("#now1"));assert.ok(high>95);
    const highMap=await digestCanvas("#travel");
    await group("load",0);const low=parseFloat(await text("#now1"));assert.ok(low<95);
    assert.notEqual(await digestCanvas("#travel"),highMap);
    await download("low-sync");
    await group("load",1);const matched=parseFloat(await text("#now1"));assert.ok(low<matched&&matched<high);
    await download("matched-sync");
    assert.equal(await text("#reflection"),"0.00");
    ok("three separately computed loads and signs of the first pressure echo");
    await group("load",2);
    assert.equal(await digestCanvas("#travel"),highMap);
    await at("#travel").scrollIntoViewIfNeeded();
    const dist=await at("#travel").boundingBox();
    await p.mouse.click(dist.x+38+(dist.width-54)*.4,dist.y+31+(dist.height-71)*.25);
    assert.equal(await value("#time"),"160");
    assert.equal(await at("#space").getAttribute("aria-valuenow"),"60");
    await at("#travel").press("ArrowUp");
    assert.match(await text("#mapValue"),/^61 mm/);
    await at("#travel").press("ArrowLeft");
    assert.equal(await value("#time"),"159");
    assert.match(await text("#mapTime"),/^19.875 ms/);
    assert.match(await text("#terminal"),/储腔净流入/);
    ok("time-position crosshair, terminal readouts, propagation map isolated from clock");
    await at("#space").scrollIntoViewIfNeeded();
    const check=await at("#space").boundingBox();
    await p.mouse.click(check.x+check.width*.22,check.y+check.height*.55);
    const x=+await at("#space").getAttribute("aria-valuenow");
    assert.ok(x>0&&x<40);
    await at("#space").press("ArrowRight");
    assert.equal(+await at("#space").getAttribute("aria-valuenow"),x+1);
    await at("#trace2").scrollIntoViewIfNeeded();
    const trace=await at("#trace2").boundingBox();
    await p.mouse.click(trace.x+.6*trace.width,trace.y+.3*trace.height);
    assert.ok(+await value("#time")>160&&+await value("#time")<280);
    await group("field",2);assert.equal(await at("#showZero").isDisabled(),true);
    assert.match(await text("#now1"),/mm²/);
    await group("field",1);assert.match(await text("#now1"),/mL\/s/);
    await click("#showZero");assert.doesNotMatch(await text("#timeLegend"),/0D/);
    await click("#showZero");assert.match(await text("#timeLegend"),/0D/);
    await group("units",1);assert.match(await text("#now1"),/m³\/s/);
    await group("field",0);assert.match(await text("#now0"),/Pa/);
    await group("field",1);await group("units",0);
    ok("spatial probe, time selection, p Q A and SI, 0D overlay contract");
    await at("#delay").press("Home");
    assert.equal(await value("#delay"),"-10");
    await at("#delay").press("ArrowRight");
    assert.equal(await value("#delay"),"-9.95");
    await download("high-fractional");
    await download("high-field","#allFields");
    await click("#reset");await click("#switch");await group("field",1);
    await click('[data-fraction="1.5"]');await shot("clock-flow");
    ok("negative fractional offset, full field CSV, reset and return-time control");
    await click("#guide");assert.equal(await at("#help").isVisible(),true);
    await p.keyboard.press("Escape");assert.equal(await at("#help").isVisible(),false);
    await nav(1);await active();
    assert.equal(await at("#grid button").count(),35);
    await group("freq",3);assert.match(await text("#tones"),/7 Hz/);await download("matched-cycle");
    await group("cycleType",1);await group("where",0);await group("what",0);
    assert.match(await text("#cycleCopy"),/重复/);await download("raw-cycle");
    await group("cycleType",2);await download("pressure-cycle");
    await group("cycleType",0);await group("where",2);await group("what",1);
    await at("#clockBound").selectOption("5");await at("#decisionR").selectOption("1");
    await at("#decisionR").selectOption("4");
    await click('[data-length="80"][data-frequency="7"]');
    assert.match(await text("#decisionRead"),/80 mm · 7 Hz/);
    await shot("models");
    ok("guide, 3 cycles, harmonic isolation and length / frequency / load / clock matrix");
    await nav(2);await active();
    assert.match(await text("#fitRead"),/3 \/ 4/);
    assert.match(await text("#fitRead"),/12\.05%/);
    await download("single");
    await click("#near");assert.match(await text("#commonRead"),/可行时差/);
    await at("#velocity").press("Home");assert.match(await text("#trialV"),/^3.0/);
    await at("#velocity").press("End");assert.match(await text("#trialV"),/^12.0/);
    await click("#near");await click("#known");assert.match(await text("#trialV"),/^6.0/);
    await at("#velocity").press("End");
    await group("fitModel",1);await group("fitRate",0);await group("fitLag",0);await group("fitAmp",1);
    assert.match(await text("#fitRead"),/4 \/ 4/);
    await group("fitRate",1);await group("fitLag",1);await group("fitAmp",2);
    await download("two");
    ok("one or two pressure stations, independent flow offset, ranks, weak and strong harmonics");
    assert.match(await text("#deviceRead"),/入口压力与入口流量/);
    assert.match(await text("#deviceRead"),/4\.9662 ms/);
    assert.equal(await at("#phaseTable tbody tr").count(),6);
    assert.match(await text("#designRead"),/2\.660 ms/);
    await group("freeC",0);
    assert.match(await text("#designTable"),/0\.813 ms/);
    await group("jointRate",0);
    assert.match(await text("#designRead"),/60 Hz/);
    await group("freeC",1);await group("jointRate",1);
    assert.match(await text("#designTable"),/0\.633 ms/);
    await download("design","#designExport");
    ok("estimated or known speed, collocated and distributed sensors, separate grid and delay checks");
    await group("designMode",1);
    assert.match(await text("#designTable"),/触边/);
    await group("jointRate",0);assert.match(await text("#designRead"),/60 Hz/);
    await group("jointRate",1);
    const seen=new Set();
    for(let a=0;a<2;a++){
      await group("skewAmp",a);
      for(let d=0;d<3;d++){
        await group("skew",d);await active();
        const detail=await text("#skewRead");
        assert.match(detail,/真实钟差/);
        assert.ok(!/NaN|undefined|Infinity/.test(detail));
        seen.add(detail);
        assert.equal(await at("#skewTable tbody tr").count(),2);
        const correct=await at("#skewPlot").evaluate(node=>Array.from(node.querySelectorAll(".errTrack")).every(t=>{
          const segment=t.firstElementChild.getBoundingClientRect(), box=t.getBoundingClientRect();
          return segment.width>0&&segment.left>=box.left-.1&&segment.right<=box.right+.1;
        }));
        assert.ok(correct);
      }
    }
    assert.equal(seen.size,6);
    await download("trials","#trialExport");await shot("identifiability");
    ok("paired noise estimates, six clock stress settings, two timing models and a reserved frequency");
    await nav(3);await group("viscosity",1);
    assert.match(await text("#convergeCopy"),/直管/);
    await group("viscosity",0);
    for(let i=0;i<4;i++)await group("benchField",i);
    await group("benchField",2);
    await group("origins",0);assert.match(await text("#refRead"),/超限/);
    await group("origins",2);assert.match(await text("#refRead"),/探索/);
    await group("origins",1);assert.match(await text("#refRead"),/超限/);
    await download("benchmark");await shot("validation");
    ok("both pulse references, four carotid variables, negative control and published-limit failure");
    for(const width of [900,390,340,1440]){
      await p.setViewportSize({width,height:855});
      for(let i=0;i<4;i++){
        await nav(i);await active();
        const layout=await p.evaluate(()=>{
          const canvases=Array.from(document.querySelectorAll(".page:not([hidden]) canvas"));
          return {viewport:innerWidth,scrollWidth:document.documentElement.scrollWidth,
            canvases:canvases.length,painted:canvases.every(c=>{
              const data=c.getContext("2d").getImageData(0,0,c.width,c.height).data;
              return Math.abs(c.clientWidth-c.width)<2&&data.some((v,i)=>i%4===3&&v>0);
            })};
        });
        assert.equal(layout.viewport,width);assert.equal(layout.scrollWidth,width);
        assert.ok(layout.painted&&layout.canvases>0);
        report.layouts.push({...layout,tab:i});
        if(width===390&&i===0)await shot("mobile");
      }
    }
    ok("all four tabs at 340 / 390 / 900 / 1440 CSS px without overflow or unpainted canvases");
    await active();
    assert.equal(report.downloads["high-field.csv"].rows,401*81);
    assert.equal(report.downloads["high-sync.csv"].rows,401*3);
    const bad=dest("negative.html");
    const html=fs.readFileSync(file,"utf8");
    const changed=html.replace('"config_sha256":"','"config_sha256":"a');
    assert.notEqual(changed,html);
    fs.writeFileSync(bad,changed,{flag:"wx"});
    await p.goto(pathToFileURL(bad).href);
    await p.waitForFunction(()=>document.body.dataset.ready);
    assert.equal(await p.locator("body").getAttribute("data-ready"),"failed");
    assert.match(await text("#fatal"),/数据摘要不符/);
    for(const el of ["#export","#allFields","#play","#designExport","#trialExport"])assert.equal(await at(el).isDisabled(),true);
    assert.deepEqual(report.errors,[]);assert.deepEqual(report.external_requests,[]);
    // Remove only our own deliberately invalid scratch artifact.
    fs.unlinkSync(bad);
    ok("changed embedded metadata stops playback and export before use");
    report.status="PASS";
  }finally{await browser.close();}
}
main().catch(e=>{
  report.status="FAIL";
  report.failure=e.name+" after "+report.tests.length+" completed groups";
  console.error(e);
  process.exitCode=1;
}).finally(output);
