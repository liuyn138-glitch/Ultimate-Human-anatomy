// Supplemental orientation regression for v0.1.0 and the reviewed viewer.
// Read all four edges on the first completed render after a real button click.
// Do not wait for a desired label, change the page code, or assume a frame rate.
'use strict';
const {chromium} = require('playwright');
const {resolve, join} = require('node:path');
const {readFileSync, writeFileSync, existsSync} = require('node:fs');
const {createHash} = require('node:crypto');
const {pathToFileURL} = require('node:url');
const assert = require('node:assert/strict');

const root = resolve(__dirname, '..');
const digest = path => createHash('sha256').update(readFileSync(path)).digest('hex');
const expected = {
  back: '左右上下', left: '前后上下', right: '后前上下', top: '右左后前',
  oblique: '右左上下', front: '右左上下',
};

async function check(browser, source, model, repeats) {
  const errors = [];
  const page = await browser.newPage({viewport: {width: 1440, height: 900}, deviceScaleFactor: 2});
  page.on('pageerror', e => errors.push(e.name));
  await page.route(/^https?:/, route => { errors.push('network'); return route.abort(); });
  await page.goto(pathToFileURL(source).href);
  await page.waitForFunction(() => window.healthhub);
  if (model) await page.setInputFiles('#model-input', model);
  await page.waitForFunction(() => {
    const s = window.healthhub.snapshot();
    return s.renderer.mode === 'asset' && s.parts.length === 11 &&
      document.querySelector('.callout[data-role="kidney_L"]') &&
      document.querySelector('.callout[data-role="kidney_R"]');
  });
  const sides = await page.evaluate(() => window.healthhub.snapshot().parts
    .filter(p => p.role.startsWith('kidney_')).map(p => [p.role, Math.sign(p.center[0])]).sort());
  assert.deepEqual(sides, [['kidney_L', 1], ['kidney_R', -1]]);
  const rows = [];
  for (let cycle = 0; cycle < repeats; ++cycle) {
    for (const [view, labels] of Object.entries(expected)) {
      const button = page.locator('[data-view="' + view + '"]');
      await button.evaluate(node => {
        node.addEventListener('click', () => {
          const frames = () => window.healthhub.snapshot().renderer.frames;
          const read = () => ['left', 'right', 'top', 'bottom']
            .map(edge => document.getElementById('edge-' + edge).textContent).join('');
          const first = frames();
          const start = performance.now();
          const before = read();
          window.hhViewResult = null;
          // MutationObserver runs at a microtask checkpoint, after drawCallouts()
          // has updated all edges and callout positions in one render callback.
          const observer = new MutationObserver(() => {
            if (frames() <= first) return;
            observer.disconnect();
            const x = role => document.querySelector('.callout[data-role="' + role + '"]')
              .getBoundingClientRect().left;
            window.hhViewResult = {before, edges: read(), frames: frames() - first,
              laterality: Math.sign(x('kidney_L') - x('kidney_R')),
              ms: Math.round((performance.now() - start) * 10) / 10};
          });
          observer.observe(document.querySelector('#edge-left'), {childList: true, subtree: true, characterData: true});
        }, {capture: true, once: true});
      });
      await button.click();
      const handle = await page.waitForFunction(() => window.hhViewResult,
        undefined, {timeout: 10000, polling: 25});
      const row = await handle.jsonValue();
      await handle.dispose();
      assert.equal(row.frames, 1, view);
      assert.equal(row.edges, labels, view);
      if (view === 'front') assert.equal(row.laterality, 1, view);
      if (view === 'back') assert.equal(row.laterality, -1, view);
      rows.push({cycle, view, ...row});
    }
  }
  const kind = await page.textContent('#kind');
  const synthetic = kind.includes('合成测试几何');
  await page.close();
  assert.deepEqual(errors, []);
  return {html: digest(source), glb: model ? digest(model) : 'embedded', synthetic, rows,
    maxMs: Math.max(...rows.map(r => r.ms)), over150ms: rows.filter(r => r.ms > 150).length, errors};
}

async function run(download, fixture, output, count = 4, mode = 'serial') {
  assert.ok(download && fixture && output && !existsSync(output), 'provide inputs and a new output file');
  assert.ok(['serial', 'concurrent'].includes(mode));
  const repeats = Number(count);
  assert.ok(Number.isInteger(repeats) && repeats >= 1 && repeats <= 12);
  const repoPage = join(root, 'viewer/index.html');
  const standalone = join(resolve(download), 'HealthHub-Renal-3D.html');
  const reference = join(resolve(download), 'renal.glb');
  const receipt = JSON.parse(readFileSync(join(root, 'reports/codex/acceptance/release.json'))).files;
  for (const name of ['HealthHub-Renal-3D.html', 'renal.glb']) {
    assert.equal(digest(join(download, name)), receipt[name].sha256);
  }
  const browser = await chromium.launch({executablePath: process.env.HH_CHROMIUM || undefined,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
  try {
    const report = {browser: browser.version(), mode: 'software, DPR 2', scheduling: mode,
      read_order: 'left right top bottom', expected, repeats, cases: {}};
    const cases = [['fixture', repoPage, resolve(fixture)],
      ['published_glb', repoPage, reference], ['published_html', standalone, null]];
    async function trial([key, html, model]) {
      const c = await check(browser, html, model, repeats);
      assert.equal(c.synthetic, key === 'fixture');
      report.cases[key] = c;
      console.log(key, c.rows.length, 'events', c.over150ms, 'over 150 ms, max', c.maxMs);
    }
    if (mode === 'concurrent') await Promise.all(cases.map(trial));
    else for (const one of cases) await trial(one);
    writeFileSync(output, JSON.stringify(report, null, 2) + '\n', {flag: 'wx'});
  } finally {
    await browser.close();
  }
}

run(...process.argv.slice(2)).catch(err => { console.error(err); process.exitCode = 1; });
