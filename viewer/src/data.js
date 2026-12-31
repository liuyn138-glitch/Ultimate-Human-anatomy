// Strict CSV / summary adapters. Imported text is data: nothing is evaluated.
import { BALANCE_LIMIT, COLUMNS, FRAMES } from './contract.js';

export class DataError extends Error {}

const NUMERIC = COLUMNS.slice(3);
const NUMBER = /^[+-]?(\d+\.?\d*|\.\d+)([eE][+-]?\d+)?$/;
const NAME = /^[A-Za-z0-9_.-]{1,40}$/;
export const MAX_CSV_BYTES = 32 * 1024 * 1024;

/** Parse one benchmark table. Throws DataError on the first structural problem. */
export function parseCsv(text) {
  if (text.length > MAX_CSV_BYTES) throw new DataError('CSV 超过 32 MB');
  const lines = text.replace(/^\uFEFF/, '').split(/\r?\n/);
  while (lines.length && lines.at(-1) === '') lines.pop();
  if (!lines.length) throw new DataError('CSV 是空文件');
  if (lines[0] !== COLUMNS.join(',')) throw new DataError(`表头不符。需要：${COLUMNS.join(', ')}`);
  const cases = new Map();
  for (let i = 1; i < lines.length; i += 1) {
    const cells = lines[i].split(',');
    const at = `第 ${i + 1} 行`;
    if (cells.length !== COLUMNS.length) throw new DataError(`${at}：应有 ${COLUMNS.length} 列，实有 ${cells.length} 列`);
    const [name, side, step] = cells;
    if (!NAME.test(name)) throw new DataError(`${at}：工况名只能含字母、数字和 _ . -`);
    if (side !== 'L' && side !== 'R') throw new DataError(`${at}：侧别只能是 L 或 R`);
    if (!/^\d+$/.test(step)) throw new DataError(`${at}：步号不是正整数`);
    const row = { step: Number(step) };
    for (let c = 3; c < COLUMNS.length; c += 1) {
      const value = NUMBER.test(cells[c]) ? Number(cells[c]) : NaN;
      if (!Number.isFinite(value)) throw new DataError(`${at}：${COLUMNS[c]} 不是有限数值`);
      row[COLUMNS[c]] = value;
    }
    if (!cases.has(name)) cases.set(name, { L: [], R: [] });
    const branch = cases.get(name)[side];
    if (row.step !== branch.length + 1) {
      throw new DataError(`${at}：${name}/${side} 的步号应为 ${branch.length + 1}，实为 ${row.step}（缺行、重复或次序错误）`);
    }
    branch.push(row);
  }
  if (!cases.size) throw new DataError('CSV 没有数据行');
  let steps = 0;
  for (const [name, { L, R }] of cases) {
    steps ||= L.length;
    if (L.length !== steps || R.length !== steps) throw new DataError(`${name}：左右两侧或各工况的步数不一致`);
  }
  if (steps % FRAMES) throw new DataError(`步数 ${steps} 不是 ${FRAMES} 的倍数`);
  const period = cases.values().next().value.L.at(-1).time_s;
  if (!(period > 0)) throw new DataError('周期必须为正');
  for (const [name, sides] of cases) {
    for (const side of ['L', 'R']) {
      for (const row of sides[side]) {
        if (Math.abs(row.time_s - (row.step * period) / steps) > 1e-9 * period) {
          throw new DataError(`${name}/${side} 第 ${row.step} 步：时间戳不等于 步号 × T / n`);
        }
      }
    }
  }
  return { cases, steps, period };
}

/** Parse summary.json; returns only the fields the viewer uses. */
export function parseSummary(text) {
  let data;
  try {
    data = JSON.parse(text);
  } catch {
    throw new DataError('汇总文件不是有效的 JSON');
  }
  if (data === null || typeof data !== 'object' || data.schema !== 'healthhub.rcr.v1') {
    throw new DataError('汇总文件的 schema 不是 healthhub.rcr.v1');
  }
  if (data.synthetic !== true) throw new DataError('只接受标记为 synthetic: true 的数据');
  const beds = new Map();
  for (const [name, sides] of Object.entries(data.cases ?? {})) {
    if (!NAME.test(name)) throw new DataError('汇总文件含无效的工况名');
    const entry = {};
    for (const side of ['L', 'R']) {
      const bed = sides?.[side]?.bed ?? {};
      const values = [bed.rp, bed.rd, bed.c];
      if (!values.every((v) => typeof v === 'number' && Number.isFinite(v) && v > 0)) {
        throw new DataError(`${name}/${side}：Rp、Rd、C 必须是有限正数`);
      }
      entry[side] = { rp: bed.rp, rd: bed.rd, c: bed.c };
    }
    beds.set(name, entry);
  }
  return { beds, steps: data.steps, period: data.period_s };
}

const sum = (values) => {
  // Neumaier summation keeps the cycle mean at round-off level.
  let total = 0;
  let carry = 0;
  for (const v of values) {
    const next = total + v;
    carry += Math.abs(total) >= Math.abs(v) ? total - next + v : v - next + total;
    total = next;
  }
  return total + carry;
};

/** Rebuild storage and residual from pressure and compliance; never trust the columns. */
export function analyse(rows, bed, period) {
  const h = period / rows.length;
  const storage = [];
  const residual = [];
  let formula = 0;
  rows.forEach((row, k) => {
    const previous = rows[(k + rows.length - 1) % rows.length];
    const stored = bed ? (bed.c * (row.pc_mmHg - previous.pc_mmHg)) / h : null;
    storage.push(stored);
    residual.push(bed ? row.qin_ml_s - row.qout_ml_s - stored : null);
    if (bed) {
      formula = Math.max(
        formula,
        Math.abs(row.qin_ml_s - (row.pa_mmHg - row.pc_mmHg) / bed.rp),
        Math.abs(row.qout_ml_s - (row.pc_mmHg - row.pv_mmHg) / bed.rd),
      );
    }
  });
  const flows = rows.flatMap((r) => [r.qin_ml_s, r.qout_ml_s]);
  return {
    storage,
    residual,
    meanIn: sum(rows.map((r) => r.qin_ml_s)) / rows.length,
    meanOut: sum(rows.map((r) => r.qout_ml_s)) / rows.length,
    meanDp: sum(rows.map((r) => r.pa_mmHg - r.pv_mmHg)) / rows.length,
    maxResidual: bed ? Math.max(...residual.map(Math.abs)) : null,
    formulaError: bed ? formula : null,
    minFlow: Math.min(...flows),
    maxFlow: Math.max(...flows),
  };
}

/** Combine both files into the immutable model used by every view. */
export function buildDataset(csvText, summaryText, source) {
  const table = parseCsv(csvText);
  const summary = summaryText ? parseSummary(summaryText) : null;
  const warnings = [];
  if (!summary) warnings.push('未载入汇总文件，缺少 Rp、Rd、C，无法重算储血与守恒残差');
  else if (summary.steps !== table.steps || summary.period !== table.period) {
    throw new DataError('汇总文件的步数或周期与 CSV 不一致，两个文件不是同一批数据');
  }
  const cases = new Map();
  for (const [name, sides] of table.cases) {
    const beds = summary?.beds.get(name) ?? null;
    if (summary && !beds) throw new DataError(`汇总文件缺少工况 ${name}`);
    const entry = {};
    for (const side of ['L', 'R']) {
      const bed = beds?.[side] ?? null;
      const metrics = analyse(sides[side], bed, table.period);
      entry[side] = { rows: sides[side], bed, ...metrics };
      const where = `${name}/${side}`;
      if (bed && metrics.maxResidual > BALANCE_LIMIT) {
        warnings.push(`${where}：重算的守恒残差最大 ${metrics.maxResidual.toExponential(2)} mL/s，超过 1e-9`);
      }
      if (bed && metrics.formulaError > BALANCE_LIMIT) {
        warnings.push(`${where}：流量与压差、阻力不符，最大偏差 ${metrics.formulaError.toExponential(2)} mL/s`);
      }
      if (metrics.minFlow < 0 || metrics.maxFlow > 18) warnings.push(`${where}：流量超出 0–18 mL/s 色标，颜色被截断`);
    }
    cases.set(name, entry);
  }
  return { cases, steps: table.steps, period: table.period, warnings, source };
}

/** Steady split of the mean drive under two alternative boundary conditions. */
export function steadyComparison(entry) {
  if (!entry.L.bed || !entry.R.bed) return null;
  const rl = entry.L.bed.rp + entry.L.bed.rd;
  const rr = entry.R.bed.rp + entry.R.bed.rd;
  const dp = entry.L.meanDp;
  const total = 18;
  const dpForTotal = total / (1 / rl + 1 / rr);
  return {
    fixedPressure: { dp, L: dp / rl, R: dp / rr },
    fixedTotal: { dp: dpForTotal, total, L: dpForTotal / rl, R: dpForTotal / rr },
  };
}

/** CSV of the chosen case and branches, in the original column contract. */
export function exportCsv(dataset, caseName, sides) {
  const lines = [COLUMNS.join(',')];
  for (const side of sides) {
    for (const row of dataset.cases.get(caseName)[side].rows) {
      lines.push([caseName, side, row.step, ...NUMERIC.map((c) => row[c])].join(','));
    }
  }
  return `${lines.join('\n')}\n`;
}

/** Everything visible at one frame, with provenance, as plain JSON. */
export function exportFrame(dataset, caseName, sides, frame, step) {
  const entry = dataset.cases.get(caseName);
  return {
    schema: 'healthhub.viewer.frame.v1',
    synthetic: true,
    source: dataset.source,
    case: caseName,
    frame,
    phase: (frame - 1) / FRAMES,
    step,
    units: { pressure: 'mmHg', flow: 'mL/s', time: 's' },
    branches: Object.fromEntries(sides.map((side) => [side, {
      bed: entry[side].bed,
      ...entry[side].rows[step - 1],
      storage_recomputed_ml_s: entry[side].storage[step - 1],
      residual_recomputed_ml_s: entry[side].residual[step - 1],
    }])),
    note: 'Synthetic 0D branch flow. Not a measurement, not a 3D velocity field, not for clinical use.',
  };
}
