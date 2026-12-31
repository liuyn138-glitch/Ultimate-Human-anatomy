import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';
import test from 'node:test';
import { BY_FJ, COLUMNS, flowCss, flowRamp, frameStep, isClipped, STRUCTURES } from '../src/contract.js';
import { analyse, buildDataset, DataError, exportCsv, exportFrame, parseCsv, parseSummary, steadyComparison } from '../src/data.js';

const csv = readFileSync(new URL('../../examples/renal.csv', import.meta.url), 'utf8');
const summary = readFileSync(new URL('../../examples/summary.json', import.meta.url), 'utf8');
const dataset = buildDataset(csv, summary, { label: 'test' });

test('committed benchmark reproduces the expected mean flows', () => {
  const expected = { symmetric: { L: 9, R: 9 }, left_rp_x2: { L: 7.5, R: 9 } };
  for (const [name, sides] of Object.entries(expected)) {
    for (const [side, mean] of Object.entries(sides)) {
      const branch = dataset.cases.get(name)[side];
      assert.ok(Math.abs(branch.meanIn - mean) < 1e-9);
      assert.ok(Math.abs(branch.meanOut - mean) < 1e-9);
      assert.ok(branch.maxResidual < 1e-9 && branch.formulaError < 1e-9);
    }
  }
  assert.deepEqual(dataset.warnings, []);
  assert.equal(dataset.steps, 240);
});

test('inflow and outflow differ instantaneously and storage closes the balance', () => {
  const { rows, storage } = dataset.cases.get('symmetric').L;
  assert.ok(Math.max(...rows.map((r) => Math.abs(r.qin_ml_s - r.qout_ml_s))) > 5);
  rows.forEach((r, k) => assert.ok(Math.abs(r.qin_ml_s - r.qout_ml_s - storage[k]) < 1e-9));
});

test('frame mapping follows docs/MODEL.md', () => {
  assert.equal(frameStep(1, 240), 240);
  assert.equal(frameStep(2, 240), 8);
  assert.equal(frameStep(30, 240), 232);
  assert.equal(new Set(Array.from({ length: 30 }, (_, i) => frameStep(i + 1, 240))).size, 30);
  for (const bad of [[0, 240], [31, 240], [1.5, 240], [1, 100]]) assert.throws(() => frameStep(...bad), RangeError);
});

test('colour ramp matches the Blender contract and flags clipping', () => {
  const near = (got, want) => got.forEach((v, i) => assert.ok(Math.abs(v - want[i]) < 1e-12));
  near(flowRamp(0), [0.04, 0.3, 0.68]);
  near(flowRamp(18), [0.92, 0.65, 0.17]);
  near(flowRamp(99), flowRamp(18));
  assert.ok(isClipped(-0.1) && isClipped(18.1) && !isClipped(18));
  assert.match(flowCss(9), /^rgb\(\d+ \d+ \d+\)$/);
});

test('identity table has eight structures and eleven components', () => {
  assert.equal(STRUCTURES.length, 8);
  assert.equal(BY_FJ.size, 11);
  for (const s of STRUCTURES) {
    assert.equal(s.signal, s.side === null ? null : s.kind === 'vein' ? 'qout_ml_s' : 'qin_ml_s');
    if (s.side) assert.ok(s.en.startsWith(s.side === 'L' ? 'left' : 'right') && s.role.endsWith(`_${s.side}`));
  }
});

test('malformed CSV files are rejected with a location', () => {
  const lines = csv.trimEnd().split('\n');
  const swap = (i, change) => lines.map((l, k) => (k === i ? change(l) : l)).join('\n');
  const cases = [
    ['', /空文件/], ['a,b\n', /表头/], [lines[0], /没有数据行/],
    [lines.toSpliced(100, 1).join('\n'), /第 101 行.*步号/],
    [lines.toSpliced(100, 0, lines[100]).join('\n'), /步号/],
    [swap(5, (l) => l.replace(/,[^,]*$/, ',NaN')), /第 6 行.*有限/],
    [swap(5, (l) => l.replace(/,[^,]*$/, ',Infinity')), /有限/],
    [swap(5, (l) => l.replace(/,[^,]*$/, ',')), /有限/],
    [swap(5, (l) => l.replace('symmetric,L', 'symmetric,X')), /侧别/],
    [swap(5, (l) => l.replace('symmetric', '<img src=x>')), /工况名/],
    [swap(5, (l) => `${l},1`), /列/],
    [swap(5, (l) => l.replace(/^(symmetric,L,5,)[^,]*/, '$10.5')), /时间戳/],
    [lines.slice(0, 1 + 240).join('\n'), /步数不一致/],
  ];
  for (const [text, pattern] of cases) assert.throws(() => parseCsv(text), (e) => e instanceof DataError && pattern.test(e.message), String(pattern));
});

test('summary validation', () => {
  const edit = (change) => { const d = JSON.parse(summary); change(d); return JSON.stringify(d); };
  assert.throws(() => parseSummary('{'), DataError);
  assert.throws(() => parseSummary('null'), DataError);
  assert.throws(() => parseSummary(edit((d) => { d.synthetic = false; })), /synthetic/);
  assert.throws(() => parseSummary(edit((d) => { d.cases.symmetric.L.bed.rp = -2; })), /有限正数/);
  assert.throws(() => parseSummary(edit((d) => { d.cases.symmetric.L.bed.c = 0; })), /有限正数/);
  assert.throws(() => buildDataset(csv, edit((d) => { d.steps = 480; }), {}), /不是同一批/);
  assert.throws(() => buildDataset(csv, edit((d) => { delete d.cases.symmetric; }), {}), /缺少工况/);
});

test('physical inconsistencies raise visible warnings', () => {
  const wrong = JSON.parse(summary);
  wrong.cases.left_rp_x2.L.bed.c = 0.1;
  assert.match(buildDataset(csv, JSON.stringify(wrong), {}).warnings.join(), /left_rp_x2\/L：重算的守恒残差/);
  const bumped = csv.replace(/^(symmetric,R,10,.*?,.*?,.*?,.*?,)([^,]*)/m, (_, head) => `${head}25`);
  assert.match(buildDataset(bumped, summary, {}).warnings.join(), /截断/);
  assert.match(buildDataset(csv, null, {}).warnings.join(), /未载入汇总文件/);
  assert.equal(analyse(dataset.cases.get('symmetric').L.rows, null, 1).maxResidual, null);
});

test('steady comparison separates the two boundary conditions', () => {
  const s = steadyComparison(dataset.cases.get('left_rp_x2'));
  assert.ok(Math.abs(s.fixedPressure.L - 7.5) < 1e-9 && Math.abs(s.fixedPressure.R - 9) < 1e-9);
  assert.ok(Math.abs(s.fixedTotal.L - 18 * 10 / 22) < 1e-9 && Math.abs(s.fixedTotal.R - 18 * 12 / 22) < 1e-9);
});

test('exports round-trip without loss', () => {
  const text = exportCsv(dataset, 'left_rp_x2', ['L', 'R']);
  assert.equal(text.split('\n')[0], COLUMNS.join(','));
  const again = parseCsv(text).cases.get('left_rp_x2');
  assert.deepEqual(again.L, dataset.cases.get('left_rp_x2').L.rows);
  const frame = exportFrame(dataset, 'left_rp_x2', ['L'], 1, 240);
  assert.equal(frame.branches.L.step, 240);
  assert.equal(frame.synthetic, true);
  assert.equal('R' in frame.branches, false);
});
