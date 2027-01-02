// Real-browser tests of the built index.html (Chromium through Playwright).
//   node test/browser.mjs [--out results.json] [--shots DIR] [--only TEXT] [--asset renal.glb]
// Expected values are read straight from examples/renal.csv, not from the viewer.
import assert from 'node:assert/strict';
import { execFileSync, execSync } from 'node:child_process';
import { mkdirSync, mkdtempSync, readFileSync, rmSync, writeFileSync } from 'node:fs';
import { createRequire } from 'node:module';
import { tmpdir } from 'node:os';
import { join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { flowRamp } from '../src/contract.js';

const require = createRequire(import.meta.url);
let playwright;
try {
  playwright = require('playwright');
} catch {
  playwright = require(join(execSync('npm root -g').toString().trim(), 'playwright'));
}
const option = (name) => (process.argv.includes(name) ? resolve(process.argv[process.argv.indexOf(name) + 1]) : null);
const root = resolve(fileURLToPath(new URL('../..', import.meta.url)));
const page0 = pathToFileURL(join(root, 'viewer/index.html')).href;
const shots = option('--shots');
if (shots) mkdirSync(shots, { recursive: true });
const python = process.env.PYTHON ?? (process.platform === 'win32' ? 'python' : 'python3');
const temp = mkdtempSync(join(tmpdir(), 'healthhub-'));
execFileSync(python, [join(root, 'validation/fixtures.py'), '--out', join(temp, 'fixture')]);

const csvText = readFileSync(join(root, 'examples/renal.csv'), 'utf8');
const summaryText = readFileSync(join(root, 'examples/summary.json'), 'utf8');
const truth = new Map();
for (const line of csvText.trim().split('\n').slice(1)) {
  const [name, side, step, , pa, pv, pc, qin, qout] = line.split(',');
  truth.set(`${name}/${side}/${step}`, { pa: +pa, pv: +pv, pc: +pc, qin: +qin, qout: +qout });
}
const stepOf = (frame) => ((frame - 1) * 240) / 30 || 240;
const fixture = readFileSync(join(temp, 'fixture/renal.glb'));
const file = (name, content) => ({ name, mimeType: 'application/octet-stream', buffer: Buffer.from(content) });

/** Edit the JSON chunk of a GLB. */
function editGlb(source, change) {
  const size = source.readUInt32LE(12);
  const document = JSON.parse(source.subarray(20, 20 + size).toString());
  change(document);
  let text = Buffer.from(JSON.stringify(document));
  text = Buffer.concat([text, Buffer.alloc((4 - (text.length % 4)) % 4, ' ')]);
  const head = Buffer.alloc(20);
  head.write('glTF', 0);
  head.writeUInt32LE(2, 4);
  head.writeUInt32LE(20 + text.length + source.length - 20 - size, 8);
  head.writeUInt32LE(text.length, 12);
  head.write('JSON', 16);
  return Buffer.concat([head, text, source.subarray(20 + size)]);
}

const flags = ['--use-gl=angle', '--use-angle=swiftshader', '--enable-unsafe-swiftshader', '--enable-precise-memory-info', '--js-flags=--expose-gc'];
const browser = await playwright.chromium.launch({ args: flags });
const tests = [];
const metrics = {};
const test = (name, run, options = {}) => tests.push({ name, run, options });
const snap = (page) => page.evaluate(() => window.healthhub.snapshot());
const shot = (page, name, extra = {}) => (shots ? page.screenshot({ path: join(shots, `${name}.png`), ...extra }) : null);
// The page empties the input when it has finished with the files, so this does not depend on the speed of the machine.
const choose = async (page, input, files) => {
  await page.setInputFiles(input, files);
  await page.waitForFunction((q) => document.querySelector(q).files.length === 0, input);
  await page.waitForTimeout(100);
};
const loadModel = (page, ...files) => choose(page, '#model-input', files);
const loadData = (page, ...files) => choose(page, '#data-input', files);
const notice = (page) => page.locator('#notice p').textContent();
const near = (a, b, tolerance = 1e-9) => assert.ok(Math.abs(a - b) <= tolerance, `${a} vs ${b}`);

test('desktop layout: one screen, no overflow, timeline does not cover charts', async (page) => {
  const m = await page.evaluate(() => {
    const r = (q) => document.querySelector(q).getBoundingClientRect();
    return { doc: document.documentElement.scrollWidth, stage: r('#stage'), waves: r('.waves'), charts: r('.waves-svg'), timeline: r('.timeline') };
  });
  assert.ok(m.doc <= 1440);
  assert.ok(m.stage.right <= m.waves.left);
  assert.ok(m.charts.bottom <= m.timeline.top, 'charts hidden behind the timeline');
  assert.ok(m.timeline.bottom <= 901);
  await shot(page, 'desktop-schematic');
});

for (const [width, height] of [[390, 844], [320, 640], [820, 1100]]) {
  test(`narrow layout ${width}px: stacked, no horizontal overflow`, async (page) => {
    const m = await page.evaluate(() => {
      const r = (q) => document.querySelector(q).getBoundingClientRect();
      return { doc: document.documentElement.scrollWidth, stage: r('#stage'), waves: r('.waves'), clipped: [...document.querySelectorAll('.callout')].filter((c) => c.getBoundingClientRect().right > innerWidth).length };
    });
    assert.ok(m.doc <= width, `document is ${m.doc}px wide`);
    assert.ok(m.waves.top >= m.stage.bottom, 'panels must stack');
    assert.equal(m.clipped, 0);
    if (width === 390) await shot(page, 'narrow-390', { fullPage: true });
  }, { viewport: { width, height }, hasTouch: true });
}

test('cycle means match the benchmark expectation', async (page) => {
  for (const [key, mean] of Object.entries({ 'symmetric-L': 9, 'symmetric-R': 9, 'left_rp_x2-L': 7.5, 'left_rp_x2-R': 9 })) {
    near(Number(await page.locator(`[data-mean="${key}"]`).textContent()), mean, 5e-5);
  }
});

test('all 30 frames: values, table, colours and cursor follow the CSV', async (page) => {
  await loadModel(page, file('renal.glb', fixture));
  for (const name of ['symmetric', 'left_rp_x2']) {
    await page.click(`#cases [data-value="${name}"]`);
    for (let frame = 1; frame <= 30; frame += 1) {
      await page.locator('#frame').fill(String(frame));
      const s = await snap(page);
      assert.equal(s.step, stepOf(frame));
      for (const side of ['L', 'R']) {
        const expected = truth.get(`${name}/${side}/${stepOf(frame)}`);
        assert.equal(s.branches[side].qin, expected.qin);
        assert.equal(s.branches[side].qout, expected.qout);
        const shown = (await page.locator(`[data-now="qin-${side}"]`).textContent()).replace('\u2212', '-');
        near(Number(shown), expected.qin, 5.1e-4);
        for (const part of s.parts.filter((p) => p.role?.endsWith(`_${side}`))) {
          const want = flowRamp(part.role.includes('vein') ? expected.qout : expected.qin);
          part.color.forEach((c, i) => near(c, want[i], 1e-6));
        }
      }
      const cursor = await page.evaluate(() => {
        const svg = document.querySelector('.waves-svg');
        const x = Number(/^M([\d.]+)/.exec(svg.querySelector('.cursor').getAttribute('d'))[1]);
        return (x - 46) / (svg.clientWidth - 46 - 58);
      });
      near(cursor, (frame - 1) / 30, 1e-6);
    }
  }
});

test('context vessels keep a static colour and show no flow', async (page) => {
  await loadModel(page, file('renal.glb', fixture));
  const before = await snap(page);
  await page.locator('#frame').fill('12');
  const after = await snap(page);
  for (const role of ['abdominal_aorta', 'inferior_vena_cava']) {
    const pick = (s) => s.parts.filter((p) => p.role === role).map((p) => p.color);
    assert.deepEqual(pick(before), pick(after));
  }
  await page.fill('#search', '腹主动脉');
  await page.click('#list .name');
  assert.match(await page.locator('#detail').textContent(), /无模型流量/);
});

test('play, pause, single steps and wrap-around', async (page) => {
  await page.selectOption('#speed', '1');
  await page.click('#play');
  await page.waitForTimeout(350);
  const moving = await snap(page);
  assert.ok(moving.playing && moving.frame > 1);
  await page.click('#play');
  const stopped = await snap(page);
  await page.waitForTimeout(200);
  assert.equal((await snap(page)).frame, stopped.frame);
  await page.locator('#frame').fill('30');
  await page.click('#next');
  assert.equal((await snap(page)).step, 240);
  await page.click('#prev');
  assert.equal((await snap(page)).frame, 30);
});

test('case and side switching', async (page) => {
  await page.click('#cases [data-value="symmetric"]');
  let s = await snap(page);
  assert.equal(s.branches.L.qin, s.branches.R.qin);
  assert.ok(await page.getByText('左右重合').count() >= 3, 'coinciding lines must be announced');
  await shot(page, 'symmetric');
  await page.click('#cases [data-value="left_rp_x2"]');
  s = await snap(page);
  assert.ok(s.branches.L.qin < s.branches.R.qin);
  await page.click('#branch [data-value="L"]');
  assert.equal(await page.locator('[data-series="qin-L"]').count(), 1);
  assert.equal(await page.locator('[data-series="qin-R"]').count(), 0);
  assert.equal(await page.locator('[data-now="qin-R"]').count(), 0);
  await page.click('#branch [data-value="R"]');
  assert.equal(await page.locator('[data-series="qin-L"]').count(), 0);
  assert.equal(await page.locator('[data-series="qin-R"]').getAttribute('stroke'), '#0b8f7d', 'colour follows the side');
});

test('anatomical left is on the reader\'s right in front view and flips from behind', async (page) => {
  await loadModel(page, file('renal.glb', fixture));
  const left = async (role) => page.locator(`.callout[data-role="${role}"]`).evaluate((n) => n.getBoundingClientRect().left);
  const center = (s, role) => s.parts.find((p) => p.role === role).center[0];
  const s = await snap(page);
  assert.ok(center(s, 'kidney_L') > 0 && center(s, 'kidney_R') < 0);
  assert.ok(await left('kidney_L') > await left('kidney_R'));
  assert.deepEqual([await page.textContent('#edge-left'), await page.textContent('#edge-right')], ['右', '左']);
  await page.click('[data-view="back"]');
  await page.waitForTimeout(150);
  assert.ok(await left('kidney_L') < await left('kidney_R'));
  assert.deepEqual([await page.textContent('#edge-left'), await page.textContent('#edge-right')], ['左', '右']);
  await page.click('[data-view="left"]');
  await page.waitForTimeout(150);
  assert.deepEqual([await page.textContent('#edge-left'), await page.textContent('#edge-right')], ['前', '后']);
});

test('GLB loading: eleven parts, provenance and fixture label', async (page) => {
  assert.match(await page.textContent('#kind'), /数学示意图，不是人体解剖/);
  await loadModel(page, file('renal.glb', fixture));
  const s = await snap(page);
  assert.equal(s.renderer.mode, 'asset');
  assert.equal(s.parts.length, 11);
  assert.match(await page.textContent('#kind'), /合成测试几何，不是人体解剖/);
  assert.match(await page.textContent('#model-note'), /11 个部件齐全/);
  await page.locator('#frame').fill('8');
  await shot(page, 'fixture-glb');
  await page.click('#drop-model');
  assert.equal((await snap(page)).renderer.mode, 'schematic');
});

test('missing component and conflicting identity are reported, never filled', async (page) => {
  await loadModel(page, file('partial.glb', editGlb(fixture, (d) => { d.scenes[0].nodes = d.scenes[0].nodes.filter((i) => !d.nodes[i].name.startsWith('FJ3478')); })));
  assert.match(await page.textContent('#model-note'), /缺少肾区部件 FJ3478/);
  await page.click('#drop-model');
  await loadModel(page, file('swapped.glb', editGlb(fixture, (d) => { d.nodes.find((n) => n.name.startsWith('FJ3145')).extras.hh_role = 'kidney_R'; })));
  assert.match(await notice(page), /标识冲突，已取消信号绑定：FJ3145/);
  const part = (await snap(page)).parts.find((p) => p.fj === 'FJ3145');
  assert.equal(part.role, null);
});

test('OBJ needs an explicit identity', async (page) => {
  const obj = '# SYNTHETIC FIXTURE\n# File ID: FJ3145\nv 50 0 1000\nv 90 0 1000\nv 70 30 1000\nv 70 10 1060\nf 1 3 2\nf 1 2 4\nf 2 3 4\nf 3 1 4\n';
  await loadModel(page, file('kidney.obj', obj.replace('# File ID: FJ3145\n', '')));
  assert.match(await notice(page), /无法确定 FJ 编号/);
  assert.equal((await snap(page)).renderer.mode, 'schematic');
  await loadModel(page, file('FJ3147.obj', obj));
  assert.match(await notice(page), /不一致/);
  await loadModel(page, file('FJ3145.obj', obj));
  const s = await snap(page);
  assert.deepEqual(s.parts.map((p) => p.role), ['kidney_L']);
  near(s.parts[0].center[0], 0.07, 1e-6);
});

test('invalid files keep the previous state and explain why', async (page) => {
  const before = (await snap(page)).branches;
  const lines = csvText.trim().split('\n');
  for (const [name, content, pattern] of [
    ['a.csv', 'x', /表头/], ['a.csv', lines.toSpliced(50, 1).join('\n'), /步号/],
    ['a.csv', csvText.replace('12.04146741766008', 'NaN'), /有限数值/],
    ['a.csv', csvText.replaceAll('symmetric,', '<img src=x onerror=alert(1)>,'), /工况名/],
    ['a.json', summaryText, /请选择 renal.csv/],
  ]) {
    await loadData(page, file(name, content));
    assert.match(await notice(page), pattern);
    assert.deepEqual((await snap(page)).branches, before);
  }
  await loadData(page, file('a.csv', csvText), file('a.json', summaryText.replace('"rp": 4', '"rp": -4')));
  assert.match(await notice(page), /有限正数/);
  await shot(page, 'invalid-input');
  for (const [name, content, pattern] of [
    ['a.glb', 'junk', /不是 GLB/], ['a.glb', fixture.subarray(0, 4000), /不完整/], ['a.txt', 'x', /只支持/],
    ['a.glb', editGlb(fixture, (d) => { d.buffers[0].uri = 'https://example.org/x.bin'; }), /外部文件/],
  ]) {
    await loadModel(page, file(name, content));
    assert.match(await notice(page), pattern);
  }
  assert.equal((await snap(page)).renderer.mode, 'schematic');
}, { quiet: false });

test('import of a different valid batch and of an inconsistent one', async (page) => {
  execFileSync(python, ['-c', `
import sys, json; sys.path.insert(0, sys.argv[1] + '/validation')
from dataset import reference_dataset, write_csv
rows, summary = reference_dataset(480); write_csv(sys.argv[2] + '/r480.csv', rows); open(sys.argv[2] + '/r480.json', 'w').write(json.dumps(summary))`, root, temp]);
  await loadData(page, join(temp, 'r480.csv'), join(temp, 'r480.json'));
  assert.equal((await snap(page)).step, 480);
  assert.match(await page.textContent('#origin'), /r480\.csv/);
  assert.ok(await page.locator('#notice').isHidden());
  await loadData(page, file('renal.csv', csvText), file('summary.json', summaryText.replace('"rp": 4,\n          "rd": 8.0,\n          "c": 0.12', '"rp": 4,\n          "rd": 8.0,\n          "c": 0.1')));
  assert.match(await notice(page), /left_rp_x2\/L：重算的守恒残差最大/);
  await loadData(page, file('renal.csv', csvText));
  assert.match(await notice(page), /未载入汇总文件/);
  assert.equal(await page.locator('[data-now="residual-L"]').textContent(), '—');
});

test('exports reproduce the source values', async (page) => {
  await page.click('#branch [data-value="L"]');
  const [csv] = await Promise.all([page.waitForEvent('download'), page.click('#export-csv')]);
  const rows = readFileSync(await csv.path(), 'utf8').trim().split('\n');
  assert.equal(rows.length, 241);
  assert.deepEqual(rows.slice(1).map((r) => r.split(',').slice(0, 3).join()), csvText.trim().split('\n').filter((r) => r.startsWith('left_rp_x2,L,')).map((r) => r.split(',').slice(0, 3).join()));
  assert.equal(Number(rows[1].split(',')[7]), truth.get('left_rp_x2/L/1').qin);
  await page.locator('#frame').fill('2');
  const [json] = await Promise.all([page.waitForEvent('download'), page.click('#export-json')]);
  const frame = JSON.parse(readFileSync(await json.path(), 'utf8'));
  assert.equal(frame.branches.L.qin_ml_s, truth.get('left_rp_x2/L/8').qin);
  assert.equal(frame.source.commit.length, 40);
});

test('search by Chinese, English, FJ and FMA, with an empty state', async (page) => {
  for (const [query, count] of [['左肾', 3], ['renal vein', 2], ['fj3478', 1], ['FMA7204', 1], ['肝', 0]]) {
    await page.fill('#search', query);
    assert.equal(await page.locator('#list li').count(), count, query);
  }
  assert.match(await page.textContent('#count'), /没有匹配/);
});

test('visibility, isolation and transparency', async (page) => {
  await loadModel(page, file('renal.glb', fixture));
  await page.locator('#list li', { hasText: 'FJ3145' }).locator('.eye').click();
  assert.equal((await snap(page)).parts.find((p) => p.fj === 'FJ3145').visible, false);
  await page.locator('#list li', { hasText: 'FJ3147' }).locator('.name').click();
  assert.match(await page.textContent('#detail'), /右肾.*FMA7204.*右 R.*流入/s);
  await page.locator('#detail input').fill('0.3');
  await page.click('#isolate');
  assert.deepEqual((await snap(page)).parts.filter((p) => p.visible).map((p) => p.fj), ['FJ3147']);
  await page.click('#isolate');
  assert.equal((await snap(page)).parts.filter((p) => p.visible).length, 10);
});

test('picking a surface selects its structure', async (page) => {
  await loadModel(page, file('renal.glb', fixture));
  const anchor = await page.evaluate(() => { const c = document.querySelectorAll('#leaders circle'); const b = document.querySelector('#stage').getBoundingClientRect(); return [...c].map((n) => [Number(n.getAttribute('cx')) + b.left, Number(n.getAttribute('cy')) + b.top]).sort((p, q) => p[0] - q[0]); });
  await page.mouse.click(...anchor.at(0));
  assert.match((await snap(page)).selected ?? '', /^FJ3147#/);
});

test('rotation, zoom and keyboard control', async (page) => {
  const image = () => page.locator('#stage canvas').screenshot();
  const start = await image();
  const box = await page.locator('#stage canvas').boundingBox();
  await page.mouse.move(box.x + 280, box.y + 330);
  await page.mouse.down();
  await page.mouse.move(box.x + 380, box.y + 300, { steps: 5 });
  await page.mouse.up();
  const turned = await image();
  assert.ok(!start.equals(turned), 'dragging must rotate');
  await page.mouse.wheel(0, -400);
  await page.waitForTimeout(100);
  assert.ok(!turned.equals(await image()), 'wheel must zoom');
  await page.locator('#stage canvas').focus();
  const zoomed = await image();
  await page.keyboard.press('ArrowLeft');
  await page.waitForTimeout(100);
  assert.ok(!zoomed.equals(await image()), 'arrow keys must rotate');
  await page.click('[data-view="oblique"]');
  await page.waitForTimeout(100);
  await shot(page, 'oblique');
  await page.locator('#branch [data-value="both"]').focus();
  await page.keyboard.press('ArrowRight');
  assert.equal((await snap(page)).branch, 'R');
});

test('hover readout lists both sides and clicking moves the timeline', async (page) => {
  const box = await page.locator('.waves-svg').boundingBox();
  const x = box.x + 46 + (box.width - 46 - 58) / 2;
  await page.mouse.move(x, box.y + 60);
  const text = await page.textContent('.tip');
  assert.match(text, /样本 120/);
  assert.ok(text.includes(truth.get('left_rp_x2/L/120').qin.toFixed(3)) && text.includes(truth.get('left_rp_x2/R/120').qin.toFixed(3)));
  await shot(page, 'hover');
  await page.mouse.click(x, box.y + 60);
  assert.equal((await snap(page)).frame, 16);
});

test('whole-body scale load (synthetic 2,234 nodes), layers and region view', async (page) => {
  const systems = ['Arterial', 'Venous', 'Muscle', 'Skeletal', 'Surface'];
  const big = editGlb(fixture, (d) => {
    const extra = 2234 - d.nodes.length;
    for (let i = 0; i < extra; i += 1) {
      d.scenes[0].nodes.push(d.nodes.length);
      d.nodes.push({ name: `FJ${900000 + i} test`, mesh: i % 11, translation: [((i % 40) - 20) * 0.02, Math.floor(i / 400) * 0.25, (Math.floor(i / 40) % 10) * 0.03], extras: { hh_fj: `FJ${900000 + i}`, hh_name: 'fixture', hh_system: systems[i % 5] } });
    }
  });
  const started = Date.now();
  await page.setInputFiles('#model-input', [file('body.glb', big)]);
  await page.waitForFunction(() => window.healthhub.snapshot().renderer.parts === 2234, null, { timeout: 30000 });
  metrics.syntheticBodyLoadMs = Date.now() - started;
  let s = await snap(page);
  assert.ok(s.parts.filter((p) => /^FJ9/.test(p.fj)).some((p) => !p.visible), 'surface layer starts hidden');
  assert.match(await page.textContent('#count'), /共 2234 项/);
  await page.click('#region-all');
  await page.locator('#layers label', { hasText: '肌肉' }).locator('input').uncheck();
  s = await snap(page);
  metrics.syntheticBodyDrawCalls = s.renderer.calls;
  await page.waitForTimeout(400);
  await page.fill('#search', 'FJ900010');
  assert.equal(await page.locator('#list li').count(), 1);
});

test('no leak over 15 load/remove cycles; frame update time', async (page) => {
  const heap = () => page.evaluate(() => { window.gc?.(); return performance.memory.usedJSHeapSize / 1048576; });
  await loadModel(page, file('renal.glb', fixture));
  await page.click('#drop-model');
  await page.waitForTimeout(100);
  const base = (await snap(page)).renderer.geometries;
  const before = await heap();
  for (let i = 0; i < 15; i += 1) {
    await page.setInputFiles('#model-input', [file('renal.glb', fixture)]);
    await page.waitForFunction(() => window.healthhub.snapshot().renderer.mode === 'asset');
    await page.click('#drop-model');
  }
  await page.waitForTimeout(200);
  const after = await heap();
  Object.assign(metrics, { geometriesBaseline: base, geometriesAfter: (await snap(page)).renderer.geometries, heapBeforeMiB: +before.toFixed(1), heapAfterMiB: +after.toFixed(1) });
  assert.equal(metrics.geometriesAfter, base);
  assert.ok(after - before < 12, `heap grew by ${(after - before).toFixed(1)} MiB`);
  metrics.frameUpdateMs = +(await page.evaluate(async () => {
    const slider = document.getElementById('frame');
    const start = performance.now();
    for (let i = 0; i < 120; i += 1) { slider.value = (i % 30) + 1; slider.dispatchEvent(new Event('input')); }
    return (performance.now() - start) / 120;
  })).toFixed(2);
  assert.ok(metrics.frameUpdateMs < 16, `${metrics.frameUpdateMs} ms per frame update`);
});

test('losing the graphics context falls back to the 2D diagram', async (page) => {
  await page.evaluate(() => document.querySelector('#stage canvas').getContext('webgl2').getExtension('WEBGL_lose_context').loseContext());
  await page.waitForSelector('.schematic2d');
  assert.match(await notice(page), /已改用二维示意图/);
  await page.click('#next');
  assert.equal((await snap(page)).renderer.mode, 'diagram');
}, { allow: /Context Lost|CONTEXT_LOST/i });

test('content security policy blocks injected scripts and all network use', async (page) => {
  const outcome = await page.evaluate(async () => {
    const node = document.createElement('script');
    node.textContent = 'window.injected = true';
    document.head.append(node);
    const fetched = await fetch('https://example.org/').then(() => 'allowed', () => 'blocked');
    return { injected: Boolean(window.injected), fetched };
  });
  assert.deepEqual(outcome, { injected: false, fetched: 'blocked' });
}, { allow: /Content Security Policy|violates/i });

test('existing steady-state page agrees with the analytical split', async (page) => {
  await page.goto(pathToFileURL(join(root, 'web/HealthHub-Renal-Lab.html')).href);
  const read = () => page.evaluate(() => ['ql', 'qr', 'dp'].map((id) => Number(document.getElementById(id).textContent.match(/[\d.]+/)[0])));
  for (const [rl, rr] of [[2, 1], [1, 1], [0.5, 4], [3.35, 1.2]]) {
    await page.evaluate(([l, r]) => { for (const [id, v] of [['rl', l], ['rr', r]]) { const n = document.getElementById(id); n.value = v; n.dispatchEvent(new Event('input')); } }, [rl, rr]);
    await page.click('#bp');
    (await read()).forEach((v, i) => near(v, [1 / rl, 1 / rr, 1][i], 6e-4));
    await page.click('#bf');
    const dp = 2 / (1 / rl + 1 / rr);
    (await read()).forEach((v, i) => near(v, [dp / rl, dp / rr, dp][i], 6e-4));
  }
}, { external: true });

test('no WebGL: complete 2D fallback', async (page) => {
  await page.waitForSelector('.schematic2d');
  assert.equal(await page.locator('#stage canvas').count(), 0);
  assert.ok(await page.locator('#open-model').isDisabled());
  assert.match(await page.textContent('#model-note'), /没有可用的 WebGL/);
  for (const frame of [1, 8, 23]) {
    await page.locator('#frame').fill(String(frame));
    const expected = truth.get(`left_rp_x2/L/${stepOf(frame)}`);
    assert.match(await page.textContent('.schematic2d'), new RegExp(`流入 ${expected.qin.toFixed(2)}`));
  }
  await shot(page, 'no-webgl');
}, { noWebgl: true });

// Published reference geometry, only when a release asset is supplied.
const asset = option('--asset');
if (asset) {
  test('published renal.glb: identity, side, colours and attribution', async (page) => {
    await page.setInputFiles('#model-input', asset);
    await page.waitForFunction(() => window.healthhub.snapshot().renderer.mode === 'asset');
    let s = await snap(page);
    assert.deepEqual([...new Set(s.parts.map((p) => p.role))].sort(), ['abdominal_aorta', 'inferior_vena_cava', 'kidney_L', 'kidney_R', 'renal_artery_L', 'renal_artery_R', 'renal_vein_L', 'renal_vein_R']);
    assert.equal(s.parts.length, 11);
    for (const p of s.parts.filter((q) => /kidney|artery/.test(q.role) && /_[LR]$/.test(q.role))) assert.ok(p.role.endsWith('_L') ? p.center[0] > 0 : p.center[0] < 0, p.role);
    assert.match(await page.textContent('#model-note'), /摘要与 release-03 的登记值一致.*11 个部件齐全/);
    assert.match(await page.textContent('#credit'), /BodyParts3D.*CC Attribution 4.0/);
    for (let frame = 1; frame <= 30; frame += 1) {
      await page.locator('#frame').fill(String(frame));
      s = await snap(page);
      for (const p of s.parts.filter((q) => /_[LR]$/.test(q.role))) {
        const expected = truth.get(`left_rp_x2/${p.role.at(-1)}/${stepOf(frame)}`);
        flowRamp(p.role.includes('vein') ? expected.qout : expected.qin).forEach((c, i) => near(p.color[i], c, 1e-6));
      }
    }
    metrics.assetTriangles = s.renderer.triangles;
    await page.locator('#frame').fill('8');
    await page.locator('#play').focus();
    await page.waitForTimeout(150);
    await shot(page, 'reference-flow');
    await page.click('#color [data-value="tissue"]');
    await page.click('[data-view="back"]');
    await page.waitForTimeout(150);
    await shot(page, 'reference-back');
  }, { deviceScaleFactor: 2 });
}

// ------------------------------------------------------------------- runner

const results = [];
let plain = null;
async function execute({ name, run, options }) {
  const host = options.noWebgl ? (plain ??= await playwright.chromium.launch({ args: ['--disable-3d-apis'] })) : browser;
  const context = await host.newContext({ viewport: { width: 1440, height: 900 }, deviceScaleFactor: shots ? 2 : 1, acceptDownloads: true, ...options });
  const page = await context.newPage();
  const problems = [];
  const requests = [];
  page.on('console', (m) => { if (['error', 'warning'].includes(m.type()) && !/GPU stall due to ReadPixels/.test(m.text()) && !options.allow?.test(m.text())) problems.push(m.text()); });
  page.on('pageerror', (e) => problems.push(String(e)));
  page.on('request', (r) => { if (!/^(file|blob|data):/.test(r.url()) && !options.allow) requests.push(r.url()); });
  const started = Date.now();
  let error = null;
  try {
    await page.goto(page0);
    await page.waitForFunction(() => window.healthhub);
    await page.waitForTimeout(150);
    await run(page);
    assert.deepEqual(problems, [], 'console must stay clean');
    assert.deepEqual(requests, [], 'no network access');
  } catch (e) {
    error = e;
    await shot(page, `FAILED-${name.slice(0, 40).replace(/\W+/g, '-')}`);
  }
  await context.close();
  results.push({ name, status: error ? 'FAIL' : 'PASS', ms: Date.now() - started, ...(error ? { error: String(error.message).replace(/\s+/g, ' ').slice(0, 600) } : {}) });
  console.log(`${error ? 'FAIL' : 'ok  '} ${name}${error ? `\n     ${results.at(-1).error}` : ''}`);
}

// Timing-sensitive tests run alone; the rest share the browser in small batches.
const only = process.argv.includes('--only') ? process.argv[process.argv.indexOf('--only') + 1] : '';
const selected = tests.filter((t) => t.name.includes(only));
const alone = selected.filter((t) => /leak|play, pause|scale load/.test(t.name));
const shared = selected.filter((t) => !alone.includes(t));
await Promise.all(Array.from({ length: 3 }, async () => { while (shared.length) await execute(shared.shift()); }));
for (const t of alone) await execute(t);
const version = browser.version();
await browser.close();
await plain?.close();
rmSync(temp, { recursive: true, force: true });
const failed = results.filter((r) => r.status === 'FAIL').length;
console.log(`${results.length - failed}/${results.length} browser tests passed (Chromium ${version}, software rendering)`, JSON.stringify(metrics));
const out = option('--out');
if (out) {
  writeFileSync(out, `${JSON.stringify({ schema: 'healthhub.claude.browser.v1', browser: `Chromium ${version}`, renderer: 'SwiftShader software rendering; timings are not GPU performance', passed: results.length - failed, failed, metrics, results: results.sort((a, b) => a.name.localeCompare(b.name)) }, null, 2)}\n`);
}
process.exit(failed ? 1 : 0);
