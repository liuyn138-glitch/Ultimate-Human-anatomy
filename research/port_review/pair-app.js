'use strict';
(() => {
  const byId = id => document.getElementById(id);
  const study = JSON.parse(byId('study').textContent);
  const names = {RRV:'右肾静脉', LRV:'左肾静脉', RRA:'右肾动脉', LRA:'左肾动脉'};
  const other = {RRV:'同侧另一支静脉', LRV:'原左肾动脉', RRA:'原右肾静脉', LRA:'原左肾静脉'};
  const digits = v => (v > 0 ? '+' : v < 0 ? '−' : '') + Math.abs(v);
  const delta = (v, places = 1) => (v > 0 ? '+' : v < 0 ? '−' : '') + (Math.abs(v) * 100).toFixed(places) + '%';
  const short = study.menu.map(([m, v]) =>
    (m === 'tilt_u_deg' ? 'U' : m === 'tilt_v_deg' ? 'V' : '') + digits(v));
  const full = study.menu.map(([m, v]) => m === 'base' ? '原位' : m === 'shift_mm' ?
    '平移 ' + digits(v) + ' mm' : '向 ' + (m === 'tilt_u_deg' ? 'U' : 'V') + ' 偏转 ' + digits(v) + '°');
  const gaps = [
    ['#ffda98','< 0.10 mm','•'], ['#c2e7e5','0.10 至 < 0.50 mm'], ['#77c6bf','0.50 至 < 1 mm'],
    ['#33928e','1 至 < 2 mm'], ['#155665','≥ 2 mm']
  ];
  const volume = [
    ['#234e80','< −20%'], ['#6495bd','−20% 至 < −5%'], ['#abcce0','−5% 至 < −1%'],
    ['#e2e9ec','±1% 内'], ['#afdcd1','> 1% 至 5%'], ['#509f91','> 5% 至 20%'], ['#0d6863','> 20%']
  ];
  const cross = ['#b33c36','穿插','×'];
  const reference = ['#fff','原位','◇'];
  const at = (node, label, key) => {
    const el = document.createElement(key || 'span');
    el.textContent = label;
    node.appendChild(el);
    return el;
  };
  function color(c, metric) {
    if (c[5][1][1]) return cross;
    const v = c[1], gap = c[5][1][0];
    if (metric === 'gap') return gaps[gap < .1 ? 0 : gap < .5 ? 1 : gap < 1 ? 2 : gap < 2 ? 3 : 4];
    return volume[v < -.2 ? 0 : v < -.05 ? 1 : v < -.01 ? 2 : v <= .01 ? 3 : v <= .05 ? 4 : v <= .2 ? 5 : 6];
  }
  function paint(el, name, symbol) {
    el.style.backgroundColor = name;
    el.style.color = ['#b33c36','#155665','#234e80','#0d6863','#33928e'].includes(name) ? '#fff' : '#152e3d';
    el.textContent = symbol || '';
  }
  let segment = 'RRV', inlet = 1, outlet = 0, mode = 'volume';
  const tabs = {}, grid = byId('matrix'), cells = [], ys = [], xs = [];
  for (const [k, name] of Object.entries(names)) {
    const tab = tabs[k] = at(byId('segments'), name + ' ' + k, 'button');
    const cases = study.data[k].cells;
    const hits = cases.filter(c => c[5][1][1] > 0).length;
    const near = cases.filter(c => !c[5][1][1] && c[5][1][0] < .1).length;
    at(tab, hits ? hits + ' 组穿插' : near ? near + ' 组小间距' : '225 组分离', 'small');
    tab.onclick = () => choose(k, 0, 0);
  }
  for (const id of ['inlet', 'outlet']) {
    full.forEach((v, i) => byId(id).add(new Option(v, String(i))));
    byId(id).onchange = () => choose(segment, +byId('inlet').value, +byId('outlet').value);
  }
  for (const el of byId('modes').querySelectorAll('button')) {
    el.onclick = () => { mode = el.dataset.metric; repaint(); };
  }
  at(grid, 'IN / OUT').className = 'corner';
  for (const text of short) {
    const x = at(grid, text); x.className = 'x'; xs.push(x);
  }
  for (let i = 0; i < 15; i++) {
    const y = at(grid, short[i]); y.className = 'y'; ys.push(y);
    for (let j = 0; j < 15; j++) {
      const b = at(grid, '', 'button');
      cells.push(b);
      b.className = 'cell';
      b.onclick = () => choose(segment, i, j);
      b.onkeydown = e => {
        const step = {ArrowLeft:[0,-1], ArrowRight:[0,1], ArrowDown:[1,0], ArrowUp:[-1,0]}[e.key];
        if (!step) return;
        e.preventDefault();
        const index = z => Math.max(0, Math.min(14, z));
        choose(segment, index(i + step[0]), index(j + step[1]));
        cells[inlet * 15 + outlet].focus();
      };
    }
  }
  function repaint() {
    for (const el of byId('modes').querySelectorAll('button')) {
      el.setAttribute('aria-pressed', String(el.dataset.metric === mode));
    }
    const legend = byId('legend');
    legend.replaceChildren();
    for (const [rgb, label, icon] of [...(mode === 'gap' ? gaps : volume), cross, reference]) {
      const key = at(legend, ''); key.className = 'key';
      const chip = at(key, '', 'i');
      paint(chip, rgb, icon);
      at(key, label);
    }
    study.data[segment].cells.forEach((c, n) => {
      const b = cells[n];
      const [rgb, , icon] = color(c, mode);
      const [gap, hits] = c[5][1];
      paint(b, rgb, n === 0 ? '◇' : icon);
      const label = '入口' + full[Math.floor(n / 15)] + '，出口' + full[n % 15] +
        (hits ? '，穿插 ' + hits + ' 对面片' : '，间距 ' + gap.toFixed(4) + ' mm') +
        '，体积变化 ' + delta(c[1], 2);
      b.title = label;
      b.setAttribute('aria-label', label);
    });
  }
  function choose(k, i, j) {
    if (segment !== k) { segment = k; repaint(); }
    inlet = i; outlet = j;
    for (const [name, b] of Object.entries(tabs)) b.setAttribute('aria-pressed', String(name === k));
    cells.forEach((b, n) => {
      const selected = n === i * 15 + j;
      b.setAttribute('aria-pressed', String(selected));
      b.tabIndex = selected ? 0 : -1;
    });
    ys.forEach((el, n) => el.classList.toggle('lit', n === i));
    xs.forEach((el, n) => el.classList.toggle('lit', n === j));
    const group = study.data[k];
    const [vol, change, native, a, b, levels] = group.cells[i * 15 + j];
    const [gap, hits] = levels[1];
    byId('chosen').textContent = names[k] + ' · ' + group.fj;
    byId('inlet').value = i; byId('outlet').value = j;
    byId('indicator').className = hits ? 'cross' : gap < .1 ? 'near' : 'ok';
    byId('verdict').textContent = hits ? '发生穿插 · 排除此组合' : gap < .1 ?
      '已分离 · 间距低于 0.10 mm' : '已分离 · 仍需解剖复核';
    byId('big').textContent = hits ? String(hits) : gap.toFixed(4);
    at(byId('big'), hits ? ' 对相交三角面' : ' mm', 'small');
    byId('against').textContent = '试样与' + other[k] + ' ' + group.watch + ' · 标准网格';
    const info = byId('numbers'); info.replaceChildren();
    for (const [name, value] of [
      ['入口 / 出口面积', a.toFixed(2) + ' / ' + b.toFixed(2) + ' mm²'],
      ['原表面裁剪体积', native.toFixed(2) + ' mm³'],
      ['缩放试样体积', vol.toFixed(2) + ' mm³'],
      ['试样体积相对原位', delta(change, 2)]
    ]) { at(info, name, 'dt'); at(info, value, 'dd'); }
    byId('measure').textContent = hits ? '相交面片对' : '指定间距 mm';
    byId('levels').replaceChildren();
    levels.forEach(([g, count, error], level) => {
      const row = at(byId('levels'), '', 'tr');
      for (const v of [['13 × 48', '25 × 96', '49 × 192'][level],
        count ? String(count) : g.toFixed(5), delta(error, 4)]) at(row, v, 'td');
    });
    const [threshold, vertex] = study.support[i < 7 ? 0 : i];
    const note = {
      RRV:'把出口固定在原位，按这个入口方向沿原轴平移 ' +
          '−' + Math.abs(threshold).toFixed(4) + ' mm 时，封口触及 FJ3578 的顶点 ' + vertex + '。',
      LRV:'原位试样与原左肾动脉只隔约 0.064 mm。沿最近点连线平移 0.10 mm，原位试样会发生穿插。',
      LRA:'读数只针对原左肾静脉。两段试样各自独立，不能用表面间距推断连接或壁厚。',
      RRA:'读数只针对原右肾静脉。表面分离不能确定真实内径、分支或流体方向。'
    };
    byId('note').textContent = note[k];
  }
  byId('reset').onclick = () => choose(segment, 0, 0);
  byId('close').onclick = () => { mode = 'gap'; choose('LRV', 0, 0); repaint(); };
  byId('collision').onclick = () => { mode = 'volume'; choose('RRV', 1, 0); repaint(); };
  for (const [samples, area, capArea, ratio] of study.overlay) {
    const row = at(byId('overlap'), '', 'tr');
    for (const v of [String(samples), capArea.toFixed(4), area.toFixed(4),
      (ratio * 100).toFixed(3) + '%']) at(row, v, 'td');
  }
  byId('batch').textContent = study.tag;
  byId('replay').textContent = '标准网格共独立核对 ' + study.pairs.toLocaleString('zh-CN') +
    ' 组试样与原表面的关系。VTK 用两种求积阶次复切 ' +
    study.cuts.toLocaleString('zh-CN') + ' 个截面，复算原表面的裁剪体积。';
  repaint();
  choose(segment, inlet, outlet);
})();
