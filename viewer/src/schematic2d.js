// Two-dimensional circuit diagram: the complete fallback when WebGL is missing.
import { flowCss, SIDES, STATIC_COLORS } from './contract.js';
import { num, s } from './dom.js';

const WIDTH = 640;
const HEIGHT = 470;
const COLUMN = { R: 170, L: 470 }; // front view: the anatomical right is on the reader's left

export class Schematic2d {
  constructor(host, onSelect) {
    this.host = host;
    this.nodes = {};
    const pipe = (role, d, extra = {}) => {
      const node = s('path', { d, class: 'pipe', 'data-role': role, stroke: '#c5ccce', ...extra });
      node.addEventListener('click', () => onSelect(role));
      (this.nodes[role] ??= []).push(node);
      return node;
    };
    const label = (x, y, text, extra = {}) => s('text', { x, y, 'text-anchor': 'middle', ...extra }, text);
    this.text = {};
    const sleeve = (name, side, x) => {
      this.nodes[`sleeve${name}${side}`] = s('rect', { x: x - 15, width: 30, rx: 4, class: 'resistor' });
      return this.nodes[`sleeve${name}${side}`];
    };
    const branches = ['R', 'L'].map((side) => {
      const x = COLUMN[side];
      const tank = s('rect', { x: x - 44, y: 176, width: 88, height: 104, rx: 6, class: 'tank', 'data-role': `kidney_${side}` });
      tank.addEventListener('click', () => onSelect(`kidney_${side}`));
      this.nodes[`kidney_${side}`] = [tank];
      const liquid = s('rect', { x: x - 41, width: 82, rx: 3, class: 'liquid' });
      const write = (name, node) => { this.text[`${name}${side}`] = node; return node; };
      const outer = side === 'R' ? x - 62 : x + 62;
      const anchor = side === 'R' ? 'end' : 'start';
      this.nodes[`liquid${side}`] = liquid;
      return s('g', {},
        label(x, 34, `${SIDES[side]}肾支路 ${side}`, { class: 'dia-title' }),
        pipe(`renal_artery_${side}`, `M${x} 66V176`),
        pipe(`renal_vein_${side}`, `M${x} 280V404`),
        sleeve('In', side, x), sleeve('Out', side, x),
        tank, liquid,
        write('rp', label(outer, 128, '', { 'text-anchor': anchor, class: 'dia-note' })),
        write('rd', label(outer, 349, '', { 'text-anchor': anchor, class: 'dia-note' })),
        write('volume', label(outer, 232, '', { 'text-anchor': anchor, class: 'dia-note' })),
        write('qin', label(outer, 90, '', { 'text-anchor': anchor, class: 'dia-value' })),
        write('qout', label(outer, 312, '', { 'text-anchor': anchor, class: 'dia-value' })));
    });
    this.text.pa = label(320, 56, '', { class: 'dia-note' });
    this.text.pv = label(320, 430, '', { class: 'dia-note' });
    this.svg = s('svg', { viewBox: `0 0 ${WIDTH} ${HEIGHT}`, class: 'schematic2d', role: 'img', 'aria-label': '双肾两支路 RCR 模型的二维示意图，不是人体解剖' },
      pipe('abdominal_aorta', 'M150 66H490', { stroke: STATIC_COLORS.artery }),
      pipe('inferior_vena_cava', 'M150 404H490', { stroke: STATIC_COLORS.vein }),
      ...branches, this.text.pa, this.text.pv);
    host.append(this.svg);
  }

  update({ branches, colorMode, sides }) {
    for (const side of ['L', 'R']) {
      const b = branches[side];
      const dim = sides.includes(side) ? 1 : 0.18;
      const colors = colorMode === 'flow'
        ? { artery: flowCss(b.qin), kidney: flowCss(b.qin), vein: flowCss(b.qout) } : STATIC_COLORS;
      for (const [role, color] of [['renal_artery', colors.artery], ['renal_vein', colors.vein]]) {
        this.nodes[`${role}_${side}`][0].setAttribute('stroke', color);
        this.nodes[`${role}_${side}`][0].setAttribute('opacity', dim);
      }
      this.nodes[`kidney_${side}`][0].setAttribute('stroke', colors.kidney);
      const height = 98 * Math.min(1, Math.max(0, b.x / 100));
      const liquid = this.nodes[`liquid${side}`];
      liquid.setAttribute('y', 277 - height);
      liquid.setAttribute('height', height);
      liquid.setAttribute('opacity', dim);
      // Sleeve length is proportional to resistance, as in the 3D schematic.
      for (const [name, middle, value, limit] of [['In', 121, b.bed?.rp ?? 2, 96], ['Out', 344, b.bed?.rd ?? 8, 108]]) {
        const size = Math.min(limit, 11 * value);
        this.nodes[`sleeve${name}${side}`].setAttribute('y', middle - size / 2);
        this.nodes[`sleeve${name}${side}`].setAttribute('height', size);
      }
      const text = {
        rp: b.bed ? `Rp ${num(b.bed.rp, 1)}` : 'Rp 未知', rd: b.bed ? `Rd ${num(b.bed.rd, 1)}` : 'Rd 未知',
        volume: b.bed ? `V = C·x = ${num(b.bed.c * b.x, 2)} mL` : `x = ${num(b.x, 1)} mmHg`,
        qin: `流入 ${num(b.qin)} mL/s`, qout: `流出 ${num(b.qout)} mL/s`,
      };
      for (const [name, value] of Object.entries(text)) this.text[name + side].textContent = value;
    }
    this.text.pa.textContent = `动脉侧 Pa ${num(branches.L.pa, 1)} mmHg`;
    this.text.pv.textContent = `静脉侧 Pv ${num(branches.L.pv, 1)} mmHg`;
  }

  select(role) {
    for (const node of this.svg.querySelectorAll('[data-role]')) node.classList.toggle('picked', node.dataset.role === role);
  }

  dispose() {
    this.svg.remove();
  }
}
