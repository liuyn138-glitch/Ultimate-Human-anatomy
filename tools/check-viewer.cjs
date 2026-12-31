// Runs against the offline viewer, a real candidate GLB and a fresh Chromium profile.
// node tools/check-viewer.cjs viewer/index.html dist/<tag>/body.glb build/viewer-check
const {chromium} = require('playwright');
const {pathToFileURL} = require('node:url');
const {resolve, join} = require('node:path');
const {mkdirSync, writeFileSync} = require('node:fs');
const assert = require('node:assert/strict');

async function test(browser, html, model, out) {
  const page = await browser.newPage({viewport: {width: 1440, height: 900}});
  const problems = [];
  page.on('pageerror', error => problems.push(error.message));
  await page.route(/^https?:/, route => {
    problems.push('unexpected network request');
    return route.abort();
  });
  await page.goto(pathToFileURL(resolve(html)).href);
  await page.waitForFunction(() => window.healthhub);
  // A frame timestamp can precede a click handler on the same refresh cycle.
  // Drive just the timeline, including a rapid pause/resume before the next refresh.
  const frames = await page.evaluate(() => {
    const pending = new Map();
    let id = 0;
    const play = () => document.getElementById('play').click();
    const raf = window.requestAnimationFrame;
    const cancel = window.cancelAnimationFrame;
    let timeline;
    window.requestAnimationFrame = f => {
      timeline ??= f;
      if (f !== timeline) return raf.call(window, f);
      pending.set(--id, f);
      return id;
    };
    window.cancelAnimationFrame = i => i < 0 ? pending.delete(i) : cancel.call(window, i);
    const flush = t => {
      const callbacks = Array.from(pending.values());
      pending.clear();
      for (const f of callbacks) f(t);
      return window.healthhub.snapshot().frame;
    };
    const speed = document.getElementById('speed');
    speed.value = '1';
    speed.dispatchEvent(new Event('change'));
    play();
    play();
    play();
    const t = performance.now();
    const first = flush(t - 12);
    const next = flush(t + 40);
    const outstanding = pending.size;
    play();
    const paused = flush(t + 100);
    window.requestAnimationFrame = raf;
    window.cancelAnimationFrame = cancel;
    return {first, next, outstanding, paused};
  });
  assert.deepEqual(frames, {first: 1, next: 2, outstanding: 1, paused: 2});
  console.log('Playback timing passed', frames);
  if (!model) return;
  mkdirSync(out);
  await page.setInputFiles('#model-input', resolve(model));
  await page.waitForFunction(() => window.healthhub.snapshot().renderer.parts === 2234, null, {timeout: 120000});
  await page.click('#region-all');
  await page.waitForTimeout(700);
  const state = await page.evaluate(() => window.healthhub.snapshot());
  assert.equal(state.renderer.mode, 'asset');
  assert.equal(new Set(state.parts.map(p => p.fj)).size, 2234);
  assert.equal(state.parts.filter(p => p.role).length, 11);
  const provenance = await page.textContent('#model-note');
  const version = /摘要与 (release-0[34]) 的登记值一致/.exec(provenance)?.[1];
  assert.ok(version, 'body GLB is not registered');
  const warnings = {};
  {
    await page.click('.source-alert');
    assert.equal(await page.locator('#list li .source-caution').count(), 8);
    assert.equal(await page.inputValue('#search'), '侧别冲突');
    for (const [label, n] of Object.entries({'侧别冲突': 8, '跨中线待核': 2, '同形重复': 10, '表面有边界': 1})) {
      await page.fill('#search', label);
      warnings[label] = await page.locator('#list li').count();
      assert.equal(warnings[label], n, label);
    }
    for (const query of ['FJ1469', 'flexor pollicis brevis']) {
      await page.fill('#search', query);
      const list = await page.textContent('#list');
      assert.match(list, /【侧别冲突】源标左侧拇短屈肌/);
      assert.match(list, /【侧别冲突】源标右侧拇短屈肌/);
    }
    await page.screenshot({path: join(out, 'cautions.png')});
    await page.fill('#search', '');
    assert.ok(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth));
  }
  await page.screenshot({path: join(out, 'body.png')});
  await page.fill('#search', 'FJ3145');
  assert.equal(await page.locator('#list li').count(), 1);
  assert.match(await page.textContent('#list'), /左肾/);
  const layer = page.locator('#layers label', {hasText: '肌肉'}).locator('input');
  await layer.uncheck();
  const count = await page.evaluate(() => window.healthhub.snapshot().parts.filter(p => p.visible).length);
  const hidden = state.parts.filter(p => p.visible).length - count;
  assert.equal(hidden, 437);
  await layer.check();
  assert.deepEqual(problems, []);
  const result = {browser: browser.version(), frames, version, warnings, meshes: state.parts.length, muscleToggle: hidden,
    regionMeshes: state.parts.filter(p => p.role).length, problems};
  writeFileSync(join(out, 'result.json'), JSON.stringify(result, null, 2) + '\n', {flag: 'wx'});
  console.log(result);
}

(async () => {
  const browser = await chromium.launch({executablePath: process.env.HH_CHROMIUM || undefined,
    args: ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader']});
  try { await test(browser, ...process.argv.slice(2)); }
  finally { await browser.close(); }
})().catch(e => { console.error(e); process.exitCode = 1; });
