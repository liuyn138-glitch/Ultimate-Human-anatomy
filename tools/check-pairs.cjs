// Verify the standalone pair matrix against the published numerical records, offline.
'use strict';
const {strict: assert} = require('node:assert');
const {chromium} = require('playwright');
const {readFileSync, writeFileSync, mkdirSync} = require('node:fs');
const {resolve, join} = require('node:path');
const {pathToFileURL} = require('node:url');
const {createHash} = require('node:crypto');

const hash = p => createHash('sha256').update(readFileSync(p)).digest('hex');
const read = p => JSON.parse(readFileSync(p));
async function verify(browser, output, dir, sources) {
  const page = await browser.newPage({viewport: {width:1280, height:920}});
  const problems = [];
  page.on('pageerror', e => problems.push(e.name));
  page.on('console', m => { if (m.type() === 'error') problems.push(m.text()); });
  page.on('request', r => { if (!r.url().startsWith('file:')) problems.push('network'); });
  await page.route(/^https?:/, r => r.abort());
  const html = join(dir, 'paired-ends.html');
  const metrics = read(join(dir, 'metrics.json'));
  assert.equal(hash(html), metrics.html_sha256);
  await page.goto(pathToFileURL(html).href);
  await page.waitForSelector('#matrix .cell');
  assert.equal(await page.locator('.cell').count(), 225);
  assert.match(await page.textContent('#note'), /1\.3591.*2325/);
  assert.match(await page.textContent('#big'), /128/);
  const traces = read(join(sources, 'caps.json')).overlay.levels;
  assert.equal(await page.locator('#counterexample circle').count(), 2);
  const figures = await page.locator('#overlap tr').evaluateAll(rows =>
    rows.map(tr => [...tr.cells].map(td => td.textContent)));
  assert.deepEqual(figures, traces.map(r => [String(r.samples), r.cap_area_mm2.toFixed(4),
    r.area_mm2.toFixed(4), (100*r.fraction_cap).toFixed(3)+'%']));
  assert.equal(hash(join(dir, 'cut.svg')), metrics.svg_sha256);
  assert.ok(readFileSync(html, 'utf8').includes(readFileSync(join(dir, 'cut.svg'), 'utf8').trim()));
  await page.screenshot({path:join(output, 'overview.png'), fullPage:true});
  const widths = [320,360,390,490,600,640,820,850,855,920,1024,1120,1280,1440];
  for (const width of widths) {
    await page.setViewportSize({width, height:900});
    const bad = await page.evaluate(() => {
      const boxes = sel => [...document.querySelectorAll(sel)].map(e => e.getBoundingClientRect());
      const a = boxes('#matrix .cell');
      const spills = document.documentElement.scrollWidth > innerWidth;
      const clash = boxes('main,section,#matrix,#legend,button,table,select')
        .filter(r => r.x < -1 || r.right > innerWidth + 1).length;
      const columns = boxes('#matrix .x');
      const overlap = columns.some((r, i) => r.bottom > a[i].top + 2);
      return {spills, clash, overlap, target:Math.min(...a.map(r => r.width)) < 14};
    });
    assert.deepEqual(bad, {spills:false,clash:0,overlap:false,target:false}, 'layout at '+width);
    if (width === 390) await page.screenshot({path:join(output, 'small.png'), fullPage:true});
  }
  await page.setViewportSize({width:1280, height:920});
  await page.click('#close');
  assert.match(await page.textContent('#big'), /0\.0642/);
  assert.match(await page.textContent('#verdict'), /0\.10/);
  await page.locator('.layout').screenshot({path:join(output, 'left.png')});
  await page.click('#collision');
  await page.locator('.cell[aria-pressed="true"]').focus();
  await page.keyboard.press('ArrowRight');
  assert.equal(await page.inputValue('#outlet'), '1');
  await page.keyboard.press('ArrowDown');
  assert.equal(await page.inputValue('#inlet'), '2');
  await page.click('#reset');
  assert.equal(await page.inputValue('#inlet'), '0');
  assert.match(await page.textContent('#big'), /1\.3591/);
  await page.selectOption('#inlet', '7');
  assert.match(await page.textContent('#note'), /0\.9819.*2342/);
  await page.selectOption('#outlet', '6');
  assert.equal(await page.inputValue('#outlet'), '6');
  const all = ['coarse', 'standard', 'fine'].map(k => {
    const data = join(sources, k+'.json');
    assert.equal(hash(data), metrics.sources[k]);
    return read(data).rows;
  });
  const obs = await page.evaluate(() => {
    const $ = id => document.getElementById(id);
    const results = [];
    for (const tab of $('segments').children) {
      tab.click();
      const key = tab.textContent.match(/LRV|RRV|LRA|RRA/)[0];
      for (const cell of document.querySelectorAll('#matrix .cell')) {
        cell.click();
        results.push([key, +$('inlet').value, +$('outlet').value, $('indicator').className,
          $('big').firstChild.nodeValue, [...$('numbers').querySelectorAll('dd')].map(el => el.textContent),
          [...$('levels').rows].map(r => [r.cells[1].textContent, r.cells[2].textContent])]);
      }
    }
    return results;
  });
  const key = (k, i, j) => k + '-' + i + '-' + j;
  const entries = new Map(obs.map(r => [key(...r), r]));
  assert.equal(entries.size, 900);
  assert.equal(obs.length, 900);
  const diff = (v, d) => (v > 0 ? '+' : v < 0 ? '−' : '') + (Math.abs(v)*100).toFixed(d)+'%';
  for (const [idx, r] of all[1].entries()) {
    const result = entries.get(key(r.segment, r.inlet, r.outlet));
    const crossing = r.separated ? 0 : Object.values(r.conflicts)[0].hits.crossing;
    const gap = r.watch_gap_mm;
    assert.equal(result[3], crossing ? 'cross' : gap < .1 ? 'near' : 'ok');
    assert.equal(result[4], crossing ? String(crossing) : gap.toFixed(4));
    const base = all[1][idx-idx%225].volume_mm3;
    assert.deepEqual(result[5], [r.cap_mm2.map(n => n.toFixed(2)).join(' / ')+' mm²',
      r.reference_mm3.toFixed(2)+' mm³',r.volume_mm3.toFixed(2)+' mm³',diff(r.volume_mm3 / base - 1, 2)]);
    all.forEach((rows, j) => {
      const s = rows[idx];
      const val = s.separated ? s.watch_gap_mm.toFixed(5) : String(Object.values(s.conflicts)[0].hits.crossing);
      assert.deepEqual(result[6][j], [val, diff(s.relative_volume_change_from_scaled_source, 4)]);
    });
  }
  await page.click('#methods summary');
  assert.match(await page.textContent('#batch'), /^[a-f0-9]{64}$/);
  assert.deepEqual(problems, []);
  const evidence = {chromium:browser.version(), html_sha256:hash(html), simulated_widths:widths,
    pairs_selected:obs.length, checked_levels:obs.length*3, errors_or_network_requests:problems,
    checked:['contact','small gap','cursor keys','reset','selects','detail values','integrity','cross section and three overlap areas']};
  writeFileSync(join(output, 'browser.json'), JSON.stringify(evidence, null, 2)+'\n', {flag:'wx'});
  console.log(evidence);
}
async function run(input, output, raw = input) {
  mkdirSync(output);
  const browser = await chromium.launch({executablePath:process.env.HH_CHROMIUM || undefined});
  try {await verify(browser, output, resolve(input), resolve(raw));}
  finally {await browser.close();}
}
run(...process.argv.slice(2)).catch(e => {console.error(e); process.exitCode = 1;});
