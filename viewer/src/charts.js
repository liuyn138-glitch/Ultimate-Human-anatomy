// Five small multiples on one time axis. Colour identifies the side everywhere;
// the flow panels also carry the 0-18 mL/s colour scale used by the 3D view.
import { FLOW_RANGE, flowCss, SIDE_COLORS, SIDES } from './contract.js';
import { h, num, power, s, scientific } from './dom.js';

const MARGIN = { left: 46, right: 58, top: 4, bottom: 26 };
const TITLE = 19;
const GAP = 5;

function niceStep(span, count) {
  const raw = span / count;
  const base = 10 ** Math.floor(Math.log10(raw));
  return [1, 2, 5, 10].map((m) => m * base).find((v) => v >= raw * 0.999);
}

function domainOf(values, { include = [], symmetric = false, ticks = 3 } = {}) {
  let lo = Math.min(...values, ...include);
  let hi = Math.max(...values, ...include);
  if (symmetric) hi = Math.max(Math.abs(lo), Math.abs(hi)) || 1;
  if (symmetric) lo = -hi;
  if (hi - lo < 1e-300) hi = lo + 1;
  const step = niceStep(hi - lo, ticks);
  const from = Math.floor(lo / step + 1e-9) * step;
  const to = Math.ceil(hi / step - 1e-9) * step;
  const marks = [];
  for (let v = from; v <= to + step / 2; v += step) marks.push(Math.abs(v) < step / 1e6 ? 0 : v);
  return { from, to, marks };
}

export class Charts {
  /** onSeek(step) is called when the reader clicks a time. */
  constructor(host, onSeek) {
    this.host = host;
    this.onSeek = onSeek;
    this.svg = s('svg', { class: 'waves-svg', role: 'img' });
    this.tip = h('div', { class: 'tip', hidden: true });
    host.append(this.svg, this.tip);
    new ResizeObserver(() => this.draw()).observe(host);
    this.svg.addEventListener('pointermove', (e) => this.hover(e));
    this.svg.addEventListener('pointerleave', () => this.hover(null));
    this.svg.addEventListener('click', (e) => {
      const step = this.stepAt(e);
      if (step) this.onSeek(step);
    });
  }

  setData(entry, sides, period) {
    // The old step may lie outside a batch with fewer samples; the caller sets a new one.
    Object.assign(this, { entry, sides, period, step: null });
    this.draw();
  }

  setStep(step) {
    this.step = step;
    this.moveCursor();
  }

  panels() {
    const { entry, sides } = this;
    const read = (column) => sides.map((side) => ({ side, values: entry[side].rows.map((r) => r[column]) }));
    const built = (name) => sides.map((side) => ({ side, values: entry[side][name] })).filter((x) => x.values[0] !== null);
    const pressure = read('pc_mmHg');
    const drive = { drive: true, values: entry[sides[0]].rows.map((r) => r.pa_mmHg) };
    const residual = built('residual');
    const largest = Math.max(0, ...residual.flatMap((r) => r.values.map(Math.abs)));
    const exponent = largest > 0 ? Math.floor(Math.log10(largest)) : 0;
    return [
      { key: 'qin', title: '流入', symbol: 'qin', unit: 'mL/s', height: 92, flow: true, series: read('qin_ml_s') },
      { key: 'qout', title: '流出', symbol: 'qout', unit: 'mL/s', height: 62, flow: true, series: read('qout_ml_s') },
      { key: 'storage', title: '储血速率', symbol: 'C·dPc/dt', unit: 'mL/s', height: 62, symmetric: true, ticks: 4, series: built('storage') },
      { key: 'pc', title: '压力', symbol: 'Pc 与驱动压 Pa', unit: 'mmHg', height: 84, series: [drive, ...pressure] },
      {
        key: 'residual', title: '守恒残差', symbol: `单位 ${power(exponent)}`, unit: 'mL/s', height: 34, symmetric: true, ticks: 2,
        scale: 10 ** exponent, series: residual,
      },
    ];
  }

  draw() {
    if (!this.entry) return;
    const width = Math.max(280, Math.floor(this.host.clientWidth));
    const inner = width - MARGIN.left - MARGIN.right;
    this.width = width;
    this.inner = inner;
    this.layout = [];
    const nodes = [];
    const steps = this.entry.L.rows.length;
    const x = (k) => MARGIN.left + (k / steps) * inner;
    let top = MARGIN.top;
    for (const panel of this.panels()) {
      const y0 = top + TITLE;
      const y1 = y0 + panel.height;
      const values = panel.series.flatMap((r) => r.values).map((v) => v / (panel.scale ?? 1));
      nodes.push(s('text', { x: MARGIN.left, y: top + 14, class: 'panel-title' }, panel.title,
        s('tspan', { class: 'panel-symbol', dx: 6 }, panel.symbol)));
      nodes.push(s('text', { x: width - MARGIN.right, y: top + 14, class: 'panel-unit', 'text-anchor': 'end' }, panel.unit));
      if (!values.length) {
        nodes.push(s('text', { x: MARGIN.left, y: (y0 + y1) / 2, class: 'panel-empty' }, '需要汇总文件中的 C 才能重算'));
        top = y1 + GAP;
        continue;
      }
      const inScale = panel.flow && values.every((v) => v >= FLOW_RANGE[0] && v <= FLOW_RANGE[1]);
      const domain = inScale ? { from: 0, to: 18, marks: panel.height > 80 ? [0, 6, 12, 18] : [0, 9, 18] } : domainOf(values, { include: panel.flow ? FLOW_RANGE : [], symmetric: panel.symmetric, ticks: panel.ticks });
      const y = (v) => y1 - ((v / (panel.scale ?? 1) - domain.from) / (domain.to - domain.from)) * panel.height;
      const digits = Math.max(0, -Math.floor(Math.log10(Math.abs((domain.marks[1] ?? 1) - domain.marks[0])) + 1e-9));
      for (const mark of domain.marks) {
        const at = y(mark * (panel.scale ?? 1));
        nodes.push(s('line', { x1: MARGIN.left, x2: width - MARGIN.right, y1: at, y2: at, class: mark === 0 ? 'zero' : 'grid' }));
        nodes.push(s('text', { x: MARGIN.left - (panel.flow ? 14 : 8), y: at + 4, class: 'tick', 'text-anchor': 'end' }, num(mark, digits)));
      }
      if (panel.flow) this.colorScale(nodes, y);
      this.lines(nodes, panel, x, y, steps);
      this.layout.push({ ...panel, y, y0, y1 });
      top = y1 + GAP;
    }
    const bottom = top - GAP;
    for (let i = 0; i <= 4; i += 1) {
      nodes.push(s('text', { x: x((i * steps) / 4), y: bottom + 18, class: 'tick', 'text-anchor': i === 0 ? 'start' : i === 4 ? 'end' : 'middle' },
        `${num((i * this.period) / 4, 2)}${i === 4 ? ' s' : ''}`));
    }
    this.cursor = s('path', { class: 'cursor' });
    this.cross = s('path', { class: 'cross' });
    this.dots = s('g', {});
    this.hoverDots = s('g', {});
    this.svg.replaceChildren(...nodes, this.cross, this.cursor, this.dots, this.hoverDots);
    this.svg.setAttribute('width', width);
    this.svg.setAttribute('height', bottom + MARGIN.bottom);
    this.svg.setAttribute('viewBox', `0 0 ${width} ${bottom + MARGIN.bottom}`);
    this.svg.setAttribute('aria-label', this.describe());
    this.hover(null);
    this.moveCursor();
  }

  describe() {
    const parts = this.sides.map((side) => {
      const b = this.entry[side];
      return `${SIDES[side]}侧平均流入 ${num(b.meanIn, 3)}，平均流出 ${num(b.meanOut, 3)} mL/s`;
    });
    return `一个周期内的流入、流出、储血速率、压力与守恒残差曲线。${parts.join('；')}。逐点数值见数据表。`;
  }

  colorScale(nodes, y) {
    const [lo, hi] = FLOW_RANGE;
    const count = 18;
    for (let i = 0; i < count; i += 1) {
      const a = lo + ((hi - lo) * i) / count;
      const b = lo + ((hi - lo) * (i + 1)) / count;
      nodes.push(s('rect', { x: MARGIN.left - 9, width: 5, y: y(b), height: y(a) - y(b) + 0.4, fill: flowCss((a + b) / 2) }));
    }
  }

  lines(nodes, panel, x, y, steps) {
    const path = (values) => [values[steps - 1], ...values].map((v, k) => `${k ? 'L' : 'M'}${x(k).toFixed(2)} ${y(v).toFixed(2)}`).join('');
    const sideSeries = panel.series.filter((r) => r.side);
    const coincide = panel.key !== 'residual' && sideSeries.length === 2
      && sideSeries[0].values.every((v, k) => Math.abs(v - sideSeries[1].values[k]) < 1e-9);
    const labels = [];
    // Right first, left on top; when both coincide the left one is dashed so both show.
    for (const row of [...panel.series].reverse()) {
      nodes.push(s('path', {
        d: path(row.values),
        class: row.drive ? 'series drive' : 'series',
        stroke: row.side ? SIDE_COLORS[row.side] : null,
        'stroke-dasharray': coincide && row.side === 'L' ? '7 7' : null,
        'data-series': `${panel.key}-${row.side ?? 'drive'}`,
      }));
      labels.push({ at: y(row.values[steps - 1]), row });
    }
    if (panel.key === 'residual') return;
    const right = this.width - MARGIN.right + 8;
    if (coincide) {
      const at = labels.find((l) => l.row.side).at;
      nodes.push(s('text', { x: right, y: at + 4, class: 'end-label' }, '左右重合'));
      labels.splice(0, labels.length, ...labels.filter((l) => !l.row.side));
    }
    labels.sort((a, b) => a.at - b.at);
    if (labels.some((l, i) => i && l.at - labels[i - 1].at < 13)) return; // legend and tooltip carry identity
    for (const { at, row } of labels) {
      nodes.push(s('text', { x: right, y: at + 4, class: 'end-label' }, row.drive ? 'Pa' : SIDES[row.side]));
    }
  }

  stepAt(event) {
    if (!this.entry) return null;
    const box = this.svg.getBoundingClientRect();
    const position = (event.clientX - box.left - MARGIN.left) / this.inner;
    if (position < -0.02 || position > 1.02) return null;
    const steps = this.entry.L.rows.length;
    return Math.round(Math.min(1, Math.max(0, position)) * steps) || steps;
  }

  marks(group, step, at, radius) {
    group.replaceChildren(...this.layout.flatMap((panel) => (panel.key === 'residual' ? [] : panel.series.filter((r) => r.side).map((row) => (
      s('circle', { cx: at, cy: panel.y(row.values[step - 1]), r: radius, class: 'dot', fill: SIDE_COLORS[row.side] }))))));
  }

  xOf(step) {
    const steps = this.entry.L.rows.length;
    return MARGIN.left + ((step % steps) / steps) * this.inner; // sample n is phase zero
  }

  /** One segment per panel, so the line never crosses the panel titles. */
  vertical(at) {
    return this.layout.map((p) => `M${at} ${p.y0}V${p.y1}`).join('');
  }

  moveCursor() {
    if (!this.cursor || !this.step) return;
    const at = this.xOf(this.step);
    this.cursor.setAttribute('d', this.vertical(at));
    this.marks(this.dots, this.step, at, 4);
  }

  hover(event) {
    const step = event ? this.stepAt(event) : null;
    if (!step) {
      this.tip.hidden = true;
      this.cross?.setAttribute('visibility', 'hidden');
      this.hoverDots?.replaceChildren();
      return;
    }
    const steps = this.entry.L.rows.length;
    const at = MARGIN.left + (step / steps) * this.inner;
    this.cross.setAttribute('visibility', 'visible');
    this.cross.setAttribute('d', this.vertical(at));
    this.marks(this.hoverDots, step, at, 4);
    const rows = [
      ['流入', (b) => num(b.rows[step - 1].qin_ml_s, 3)], ['流出', (b) => num(b.rows[step - 1].qout_ml_s, 3)],
      ['储血', (b) => num(b.storage[step - 1], 3)], ['Pc', (b) => num(b.rows[step - 1].pc_mmHg, 2)],
      ['残差', (b) => scientific(b.residual[step - 1])],
    ];
    const head = h('tr', {}, h('th', {}), ...this.sides.map((side) => h('th', {},
      h('i', { class: `key key-${side}` }), `${SIDES[side]} ${side}`)));
    const body = rows.map(([label, read]) => h('tr', {}, h('th', {}, label),
      ...this.sides.map((side) => h('td', {}, read(this.entry[side])))));
    this.tip.replaceChildren(
      h('p', {}, `t = ${num((step * this.period) / steps, 4)} s · 样本 ${step} · Pa ${num(this.entry.L.rows[step - 1].pa_mmHg, 2)} mmHg`),
      h('table', {}, head, ...body),
    );
    this.tip.hidden = false;
    const host = this.host.getBoundingClientRect();
    const size = this.tip.getBoundingClientRect();
    const left = at + 14 + size.width > this.width ? at - 14 - size.width : at + 14;
    const top = Math.min(Math.max(0, event.clientY - host.top - size.height / 2), Math.max(0, host.height - size.height));
    this.tip.style.left = `${Math.max(0, left)}px`;
    this.tip.style.top = `${top}px`;
  }
}
