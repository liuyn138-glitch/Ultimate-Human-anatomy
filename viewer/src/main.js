// Application shell: one state object, one render path, no network access.
import { AssetError, identify, inspectGlb, MAX_ASSET_BYTES, objIdentity, parseObj, sha256 } from './assets.js';
import { Charts } from './charts.js';
import { CASE_LABELS, FRAMES, frameStep, isClipped, SIDES, STRUCTURES, SYSTEMS } from './contract.js';
import { buildDataset, DataError, exportCsv, exportFrame, MAX_CSV_BYTES, steadyComparison } from './data.js';
import { $, download, h, num, s, scientific } from './dom.js';
import { Schematic2d } from './schematic2d.js';
import { Stage, webglAvailable } from './stage.js';

/* global BENCHMARK_CSV, BENCHMARK_SUMMARY, PROVENANCE */
const LIST_LIMIT = 150;
const state = {
  dataset: null, caseName: null, branch: 'both', color: 'flow', frame: 1, playing: false, speed: 0.25,
  selected: null, isolated: false, model: null, query: '',
};
let stage = null;
let diagram = null;
let charts = null;

const sides = () => (state.branch === 'both' ? ['L', 'R'] : [state.branch]);
const entry = () => state.dataset.cases.get(state.caseName);
const step = () => frameStep(state.frame, state.dataset.steps);
const caseLabel = (name) => CASE_LABELS[name] ?? name;

function notify(message) {
  $('notice').hidden = !message;
  $('notice').querySelector('p').textContent = message ?? '';
}

// -------------------------------------------------------------------- data

function useDataset(dataset) {
  state.dataset = dataset;
  if (!dataset.cases.has(state.caseName)) {
    state.caseName = dataset.cases.has('left_rp_x2') ? 'left_rp_x2' : dataset.cases.keys().next().value;
  }
  $('cases').replaceChildren(...[...dataset.cases.keys()].map((name) => h('button', {
    type: 'button', role: 'radio', 'data-value': name, onclick: () => { state.caseName = name; renderCase(); },
  }, caseLabel(name))));
  $('origin').textContent = dataset.source.label;
  $('origin').title = dataset.source.detail;
  $('provenance').textContent = `数据：${dataset.source.detail}`;
  renderCase();
}

function loadBundled() {
  const files = PROVENANCE.files;
  useDataset(buildDataset(BENCHMARK_CSV, BENCHMARK_SUMMARY, {
    label: `仓库示例 renal.csv，源提交 ${PROVENANCE.commit.slice(0, 7)}`,
    detail: `examples/renal.csv（SHA-256 ${files['examples/renal.csv']}）与 examples/summary.json（SHA-256 ${files['examples/summary.json']}），源提交 ${PROVENANCE.commit}，合成数据`,
    commit: PROVENANCE.commit, files,
  }));
}

async function openData(files) {
  const csv = files.find((f) => /\.csv$/i.test(f.name));
  const json = files.find((f) => /\.json$/i.test(f.name));
  try {
    if (!csv) throw new DataError('请选择 renal.csv，可同时选择对应的 summary.json');
    if (csv.size > MAX_CSV_BYTES || (json?.size ?? 0) > MAX_CSV_BYTES) throw new DataError('文件过大');
    const [table, summary] = await Promise.all([csv.text(), json?.text() ?? null]);
    const digest = await sha256(await csv.arrayBuffer());
    const dataset = buildDataset(table, summary, {
      label: `本机文件 ${csv.name}${json ? ` 与 ${json.name}` : ''}`,
      detail: `${csv.name}（SHA-256 ${digest ?? '此环境无法计算'}）${json ? `与 ${json.name}` : '，未载入汇总文件'}，只在浏览器内读取`,
      files: { [csv.name]: digest },
    });
    useDataset(dataset);
    notify(dataset.warnings.join('\n'));
  } catch (error) {
    if (!(error instanceof DataError)) throw error;
    notify(`未载入：${error.message}。仍显示原来的数据。`);
  }
}

// ----------------------------------------------------------- frame rendering

function branchState() {
  const k = step() - 1;
  return Object.fromEntries(['L', 'R'].map((side) => {
    const b = entry()[side];
    const row = b.rows[k];
    return [side, {
      qin: row.qin_ml_s, qout: row.qout_ml_s, x: row.pc_mmHg - row.pv_mmHg, pa: row.pa_mmHg, pv: row.pv_mmHg,
      pc: row.pc_mmHg, storage: b.storage[k], residual: b.residual[k], bed: b.bed,
    }];
  }));
}

function renderFrame() {
  const branches = branchState();
  const shown = sides();
  const k = step();
  (stage ?? diagram)?.update({ branches, colorMode: state.color, sides: shown });
  charts.setStep(k);
  $('frame').value = state.frame;
  const phase = `${state.frame - 1}/${FRAMES}`;
  $('frame').setAttribute('aria-valuetext', `第 ${state.frame} 帧，相位 ${phase}`);
  $('clock').replaceChildren(...[`第 ${state.frame} 帧`, `相位 ${phase}`, `样本 ${k}`, `t = ${num((k * state.dataset.period) / state.dataset.steps, 4)} s`]
    .map((text) => h('span', {}, text)));
  renderNow(branches, shown);
  const picked = selectedStructure();
  if (picked?.signal) {
    const value = $('detail').querySelector('[data-live]');
    if (value) value.textContent = signalText(picked, branches);
  }
}

function renderNow(branches, shown) {
  const rows = [
    ['流入', 'mL/s', 'qin', 3], ['流出', 'mL/s', 'qout', 3], ['储血速率', 'mL/s', 'storage', 3],
    ['压力 Pc', 'mmHg', 'pc', 2], ['守恒残差', 'mL/s', 'residual', null],
  ];
  const format = (value, digits) => (digits === null ? scientific(value) : num(value, digits));
  const head = h('tr', {}, h('th', {}), ...shown.map((side) => h('th', { scope: 'col' }, h('i', { class: `key key-${side}` }), `${SIDES[side]} ${side}`)),
    shown.length === 2 ? h('th', { scope: 'col' }, '左 − 右') : null);
  const body = rows.map(([label, unit, name, digits]) => h('tr', {}, h('th', { scope: 'row' }, label, h('small', {}, ` ${unit}`)),
    ...shown.map((side) => h('td', { 'data-now': `${name}-${side}` }, format(branches[side][name], digits),
      (name === 'qin' || name === 'qout') && isClipped(branches[side][name]) ? '（截断）' : null)),
    shown.length === 2 ? h('td', {}, digits === null || branches.L[name] === null ? '' : num(branches.L[name] - branches.R[name], digits)) : null));
  $('now').replaceChildren(h('caption', {}, '此刻数值'), h('thead', {}, head), h('tbody', {}, ...body));
}

function renderCase() {
  for (const button of $('cases').children) mark(button, button.dataset.value === state.caseName);
  for (const button of $('branch').children) mark(button, button.dataset.value === state.branch);
  for (const button of $('color').children) mark(button, button.dataset.value === state.color);
  $('scale').hidden = state.color !== 'flow';
  const shown = sides();
  charts.setData(entry(), shown, state.dataset.period);
  $('legend').replaceChildren(...shown.map((side) => h('span', {}, h('i', { class: `key key-${side}` }), `${SIDES[side]}侧 ${side}`)),
    h('span', {}, h('i', { class: 'key key-drive' }), '驱动压 Pa，两侧相同'));
  renderMeans();
  renderSteady();
  renderSamples();
  renderFrame();
}

const mark = (button, on) => {
  button.setAttribute('aria-checked', String(on));
  button.tabIndex = on ? 0 : -1;
};

function renderMeans() {
  const head = h('tr', {}, ...['工况 / 侧', '平均流入', '平均流出', 'ΔP̄ / R', '最大残差'].map((t) => h('th', { scope: 'col' }, t)));
  const body = [...state.dataset.cases].flatMap(([name, sidesOf]) => ['L', 'R'].map((side) => {
    const b = sidesOf[side];
    return h('tr', {}, h('th', { scope: 'row' }, `${caseLabel(name)} · ${SIDES[side]}`),
      h('td', { 'data-mean': `${name}-${side}` }, num(b.meanIn, 4)), h('td', {}, num(b.meanOut, 4)),
      h('td', {}, b.bed ? num(b.meanDp / (b.bed.rp + b.bed.rd), 4) : '—'), h('td', {}, scientific(b.maxResidual)));
  }));
  $('means').replaceChildren(h('thead', {}, head), h('tbody', {}, ...body));
}

function renderSteady() {
  const result = steadyComparison(entry());
  if (!result) {
    $('steady').replaceChildren(h('tbody', {}, h('tr', {}, h('td', {}, '载入 summary.json 后可计算'))));
    return;
  }
  const { fixedPressure: a, fixedTotal: b } = result;
  const row = (label, x) => h('tr', {}, h('th', { scope: 'row' }, label), h('td', {}, num(x.L, 3)), h('td', {}, num(x.R, 3)), h('td', {}, num(x.L + x.R, 3)), h('td', {}, num(x.dp, 2)));
  $('steady').replaceChildren(
    h('thead', {}, h('tr', {}, ...['规定的量', '左 mL/s', '右 mL/s', '合计', '压差 mmHg'].map((t) => h('th', { scope: 'col' }, t)))),
    h('tbody', {}, row('压差固定', a), row('总流量固定为 18', b)));
}

function renderSamples() {
  if (!$('samples').closest('details').open) {
    $('samples').replaceChildren();
    return;
  }
  const shown = sides();
  const cols = [['流入', (b, k) => num(b.rows[k].qin_ml_s, 4)], ['流出', (b, k) => num(b.rows[k].qout_ml_s, 4)], ['储血', (b, k) => num(b.storage[k], 4)], ['Pc', (b, k) => num(b.rows[k].pc_mmHg, 3)]];
  const head = h('tr', {}, h('th', {}, '样本'), h('th', {}, 't (s)'), ...shown.flatMap((side) => cols.map(([t]) => h('th', {}, `${SIDES[side]} ${t}`))));
  const body = entry().L.rows.map((row, k) => h('tr', {}, h('th', { scope: 'row' }, row.step), h('td', {}, num(row.time_s, 4)),
    ...shown.flatMap((side) => cols.map(([, read]) => h('td', {}, read(entry()[side], k))))));
  $('samples').replaceChildren(h('thead', {}, head), h('tbody', {}, ...body));
}

// ------------------------------------------------------------------ timeline

let last = 0;
let carried = 0;
let pendingTick = null;
function tick(now) {
  if (!state.playing) return;
  // A refresh timestamp may predate the click that scheduled this callback.
  now = Math.max(now, last);
  carried += ((now - last) / 1000) * FRAMES * state.speed;
  last = now;
  const whole = Math.floor(carried);
  if (whole) {
    carried -= whole;
    state.frame = ((state.frame - 1 + whole) % FRAMES) + 1;
    renderFrame();
  }
  pendingTick = requestAnimationFrame(tick);
}

function play(on) {
  if (pendingTick !== null) cancelAnimationFrame(pendingTick);
  pendingTick = null;
  state.playing = on;
  $('play').textContent = on ? '暂停' : '播放';
  $('play').setAttribute('aria-pressed', String(on));
  if (on) {
    last = performance.now();
    carried = 0;
    pendingTick = requestAnimationFrame(tick);
  }
}

function goTo(frame) {
  play(false);
  state.frame = ((((frame - 1) % FRAMES) + FRAMES) % FRAMES) + 1;
  renderFrame();
}

// ---------------------------------------------------------------- structures

/** Uniform list entries: loaded parts, or the eight documented structures. */
function entries() {
  if (stage?.mode === 'asset') return stage.parts;
  return STRUCTURES.map((known) => ({ id: known.role, known, label: known.zh, english: known.en, fj: known.fj.join('、'), fma: [known.fma], part: stage?.parts.find((p) => p.id === known.role) }));
}

const selectedEntry = () => entries().find((e) => e.id === state.selected) ?? null;
const selectedStructure = () => selectedEntry()?.known ?? null;

function signalText(known, branches) {
  const name = known.signal === 'qout_ml_s' ? 'qout' : 'qin';
  return `${known.signal === 'qout_ml_s' ? '流出' : '流入'} ${num(branches[known.side][name], 3)} mL/s`;
}

function renderList() {
  const query = state.query.trim().toLowerCase();
  const all = entries();
  const found = all.filter((e) => !query || [e.label, e.english, e.fj, ...(e.fma ?? [])].some((v) => String(v ?? '').toLowerCase().includes(query)));
  const interactive = Boolean(stage);
  $('list').replaceChildren(...found.slice(0, LIST_LIMIT).map((e) => {
    const part = e.part ?? e;
    return h('li', { class: e.id === state.selected ? 'picked' : null, 'data-id': e.id },
      h('button', { type: 'button', class: e.sourceCaution ? 'name source-caution' : 'name', onclick: () => select(e.id) }, e.label, h('small', {}, [e.fj ?? '无 FJ 编号', e.known?.fma ?? e.fma?.[0]].filter(Boolean).join(' · '))),
      interactive ? h('button', {
        type: 'button', class: 'eye', 'aria-pressed': String(part.visible), 'aria-label': `显示 ${e.label}`,
        onclick: () => { part.visible = !part.visible; stage.refresh(); renderList(); },
      }, part.visible ? '显示' : '隐藏') : null);
  }));
  $('count').textContent = !found.length ? '没有匹配的结构' : found.length > LIST_LIMIT ? `共 ${found.length} 项，列出前 ${LIST_LIMIT} 项，可输入关键词缩小范围` : query ? `${found.length} 项` : '';
}

function select(id) {
  state.selected = id;
  stage?.select(id);
  diagram?.select(id);
  if (state.isolated && id) stage?.isolate([id]);
  renderDetail();
  renderList();
}

function renderDetail() {
  const item = selectedEntry();
  $('detail').hidden = !item;
  if (!item) return;
  const { known } = item;
  const part = item.part ?? (stage?.mode === 'asset' ? item : null);
  const row = (term, value, extra = {}) => [h('dt', {}, term), h('dd', extra, value)];
  $('detail').replaceChildren(
    h('h3', {}, item.label),
    h('dl', {}, ...row('英文', item.english || '—'), ...row('FMA', item.fma?.join('、') || '—'), ...row('FJ', item.fj || '—'),
      ...row('侧别', known ? (known.side ? `${SIDES[known.side]} ${known.side}` : '中线，不分侧') : '未绑定'),
      ...row('信号', known?.signal ? signalText(known, branchState()) : '无模型流量', known?.signal ? { 'data-live': true } : {}),
      ...(item.conflicts?.length ? row('标识冲突', item.conflicts.join('；')) : [])),
    ...(part ? [
      h('label', {}, '不透明度', h('input', { type: 'range', min: 0.05, max: 1, step: 0.05, value: part.opacity, oninput: (e) => { part.opacity = Number(e.target.value); stage.refresh(); } })),
      h('button', { type: 'button', id: 'isolate', 'aria-pressed': String(state.isolated), onclick: () => {
        state.isolated = !state.isolated;
        stage.isolate(state.isolated ? [state.selected] : null);
        renderDetail();
      } }, state.isolated ? '取消隔离' : '只看此结构'),
    ] : []),
  );
}

function renderLayers() {
  const systems = stage?.mode === 'asset' ? [...new Set(stage.parts.map((p) => p.system))] : [];
  $('layers').hidden = systems.length < 2;
  $('layers').replaceChildren(...systems.map((name) => {
    const parts = stage.parts.filter((p) => p.system === name);
    return h('label', {}, h('input', { type: 'checkbox', checked: parts.some((p) => p.visible), onchange: (e) => {
      for (const p of parts) p.visible = e.target.checked;
      stage.refresh();
      renderList();
    } }), ` ${SYSTEMS[name] ?? name} ${parts.length}`);
  }));
}

// -------------------------------------------------------------------- models

async function openModels(files) {
  if (!stage) return;
  const failures = [];
  const loaded = [];
  for (const file of files) {
    try {
      if (file.size > MAX_ASSET_BYTES) throw new AssetError('文件超过 512 MB');
      const buffer = await file.arrayBuffer();
      const digest = await sha256(buffer);
      if (/\.glb$/i.test(file.name)) {
        const document = inspectGlb(buffer);
        await stage.addGlb(buffer);
        // The independently checked release-03 predates the source annotations.
        // Only an exact match to a registered whole-body file enables the overlay.
        if (PROVENANCE.assets.some((a) => a.sha256 === digest && a.name === 'body.glb')) {
          for (const part of stage.parts) {
            if (Object.hasOwn(PROVENANCE.sourceWarnings, part.fj)) {
              part.label = PROVENANCE.sourceWarnings[part.fj];
              part.sourceCaution = true;
            }
          }
        }
        loaded.push({ name: file.name, digest, credit: String(document.asset?.copyright ?? '') });
      } else if (/\.obj$/i.test(file.name)) {
        const parsed = parseObj(new TextDecoder().decode(buffer));
        const fj = objIdentity(file.name, parsed.header);
        if (!fj) throw new AssetError('无法确定 FJ 编号。请用 FJ 编号命名文件，例如 FJ3145.obj');
        stage.addObj(identify(fj), parsed);
        loaded.push({ name: file.name, digest, credit: Object.values(parsed.header).join(' ') });
      } else throw new AssetError('只支持 .glb 和 .obj');
    } catch (error) {
      failures.push(`${file.name}：${error instanceof AssetError ? error.message : `无法读取（${error.message}）`}`);
    }
  }
  if (loaded.length) {
    state.model = { files: [...(state.model?.files ?? []), ...loaded] };
    state.selected = null;
    state.isolated = false;
    stage.isolate(null);
    stage.setView('front', stage.parts.some((p) => p.known) ? 'renal' : 'all');
  }
  const conflicts = stage.mode === 'asset' ? stage.parts.flatMap((p) => p.conflicts ?? []) : [];
  notify([...failures.map((f) => `未载入 ${f}`), ...conflicts.map((c) => `标识冲突，已取消信号绑定：${c}`)].join('\n'));
  renderModel();
}

function removeModel() {
  state.model = null;
  state.selected = null;
  state.isolated = false;
  stage.isolate(null);
  stage.showSchematic();
  renderModel();
}

function renderModel() {
  const asset = stage?.mode === 'asset';
  $('drop-model').hidden = !asset;
  $('open-model').disabled = !stage;
  $('region-renal').hidden = $('region-all').hidden = !asset;
  const kind = $('kind');
  const note = $('model-note');
  kind.classList.toggle('mark', !asset);
  if (!asset) {
    kind.textContent = '数学示意图，不是人体解剖';
    note.textContent = stage
      ? '尚未载入解剖模型。请从主仓库 GitHub Releases 下载 renal.glb 后在此打开，文件只在浏览器内读取。示意图中，深色套筒越长阻力越大，液面高度与 Pc − Pv 成正比。'
      : '当前浏览器没有可用的 WebGL，无法显示三维模型。二维示意图、曲线、数值与导出不受影响。';
  } else {
    const fixture = state.model.files.some((f) => /SYNTHETIC|FIXTURE/i.test(f.credit));
    const registered = state.model.files.map((f) => PROVENANCE.assets.find((a) => a.sha256 === f.digest)).filter(Boolean);
    kind.textContent = fixture ? '合成测试几何，不是人体解剖' : '已载入的参考表面';
    kind.classList.toggle('mark', fixture);
    const missing = STRUCTURES.flatMap((k) => k.fj).filter((fj) => !stage.parts.some((p) => p.fj === fj));
    note.textContent = [
      state.model.files.map((f) => f.name).join('、'),
      registered.length === state.model.files.length && registered.length
        ? `摘要与 ${registered.map((a) => a.build).join('、')} 的登记值一致` : fixture ? '测试夹具' : '来源未核验，摘要不在登记清单中',
      missing.length ? `缺少肾区部件 ${missing.join('、')}` : '肾区 11 个部件齐全',
    ].join('。') + '。';
    if (registered.some((a) => a.name === 'body.glb')) {
      note.append(h('button', { type: 'button', class: 'source-alert', onclick: () => {
        const search = $('search');
        search.value = '侧别冲突';
        search.dispatchEvent(new Event('input'));
        search.focus();
        search.select();
      } }, '查看 4 对侧别冲突 · 保留源标注，位置待核'));
    }
  }
  // Attribution travels with the picture, not only with the page footer.
  const credit = asset ? [...new Set(state.model.files.map((f) => f.credit.split('|')[0].trim().slice(0, 120)))].filter(Boolean).join('；') : '';
  $('credit').hidden = !credit;
  $('credit').textContent = credit;
  renderLayers();
  renderList();
  renderDetail();
  renderFrame();
}

// ------------------------------------------------------------------ callouts

/** In the schematic the labels name model elements, never organs. */
function calloutText(known, branches) {
  const b = branches[known.side ?? 'L'];
  if (stage.mode === 'asset') {
    if (!known.signal) return [known.zh, '无模型流量'];
    return [known.zh, known.signal === 'qout_ml_s' ? `流出 ${num(b.qout)} mL/s` : `流入 ${num(b.qin)} mL/s`];
  }
  if (known.role === 'abdominal_aorta') return ['动脉侧', `Pa ${num(b.pa, 1)} mmHg`];
  if (known.role === 'inferior_vena_cava') return ['静脉侧', `Pv ${num(b.pv, 1)} mmHg`];
  const side = SIDES[known.side];
  const resistance = (name, value) => (b.bed ? [`${name} = ${num(value, value % 1 ? 2 : 0)}`] : []);
  if (known.kind === 'artery') return [`${side}支流入`, `${num(b.qin)} mL/s`, ...resistance('Rp', b.bed?.rp)];
  if (known.kind === 'vein') return [`${side}支流出`, `${num(b.qout)} mL/s`, ...resistance('Rd', b.bed?.rd)];
  return [`${side}支储血`, b.bed ? `${num(b.bed.c * b.x)} mL` : `x ${num(b.x, 1)}`];
}

function drawCallouts(edges, anchors) {
  for (const name of ['left', 'right', 'top', 'bottom']) $(`edge-${name}`).textContent = edges[name];
  const width = $('stage').clientWidth;
  const height = $('stage').clientHeight;
  const narrow = width < 520;
  const branches = branchState();
  const columns = { start: [], end: [] };
  for (const a of anchors) {
    if (!a.inside || (a.known.side && !sides().includes(a.known.side))) continue;
    (a.x < width / 2 ? columns.start : columns.end).push(a);
  }
  const lines = [];
  const labels = [];
  const top = narrow ? 96 : 62;
  const gap = stage.mode === 'schematic' ? 54 : 42;
  for (const [side, list] of Object.entries(columns)) {
    list.sort((a, b) => a.y - b.y);
    let floor = top;
    const placed = list.map((a) => { const y = Math.max(floor, a.y - 18); floor = y + gap; return { ...a, at: y }; });
    let ceiling = height - (narrow ? 84 : 92);
    for (let i = placed.length - 1; i >= 0; i -= 1) {
      placed[i].at = Math.min(placed[i].at, ceiling);
      ceiling = placed[i].at - gap;
    }
    for (const a of placed) {
      const box = narrow ? 68 : 96;
      const inset = narrow ? 8 : 36;
      const edge = side === 'start' ? inset : width - inset - box;
      const from = side === 'start' ? edge + box : edge - 6;
      const [title, ...facts] = calloutText(a.known, branches);
      labels.push(h('div', { class: 'callout', 'data-role': a.known.role }, h('b', {}, title), ...facts.map((f) => h('span', {}, f))));
      labels.at(-1).style.left = `${edge}px`;
      labels.at(-1).style.top = `${a.at}px`;
      const elbow = side === 'start' ? from + 8 : from - 8;
      lines.push(s('path', { d: `M${from} ${a.at + 9}H${elbow}L${a.x.toFixed(1)} ${a.y.toFixed(1)}` }), s('circle', { cx: a.x, cy: a.y, r: 2.5 }));
    }
  }
  $('leaders').replaceChildren(...lines);
  $('callouts').replaceChildren(...labels);
}

// --------------------------------------------------------------------- start

function useDiagram(reason) {
  stage?.dispose();
  stage = null;
  state.model = null;
  $('leaders').replaceChildren();
  $('callouts').replaceChildren();
  for (const edge of document.querySelectorAll('.edge')) edge.textContent = '';
  diagram ??= new Schematic2d($('stage'), (role) => select(role));
  $('views').hidden = true;
  if (reason) notify(reason);
}

function startStage() {
  try {
    if (!webglAvailable()) throw new Error('no context');
    stage = new Stage($('stage'), {
      onPick: (part) => select(part?.id ?? null),
      onView: drawCallouts,
      onLost: () => { useDiagram('图形上下文丢失，已改用二维示意图。重新载入页面可恢复三维视图。'); renderModel(); },
    });
  } catch {
    useDiagram(null);
  }
}

function radios(id, key, after) {
  $(id).addEventListener('click', (e) => {
    const value = e.target.closest('button')?.dataset.value;
    if (!value) return;
    state[key] = value;
    after();
  });
}

function wire() {
  for (const group of document.querySelectorAll('[role="radiogroup"]')) {
    group.addEventListener('keydown', (e) => {
      const move = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key];
      if (!move) return;
      e.preventDefault();
      const buttons = [...group.children];
      const next = buttons[(buttons.indexOf(document.activeElement) + move + buttons.length) % buttons.length];
      next.focus();
      next.click();
    });
  }
  radios('branch', 'branch', renderCase);
  radios('color', 'color', renderCase);
  $('play').onclick = () => play(!state.playing);
  $('prev').onclick = () => goTo(state.frame - 1);
  $('next').onclick = () => goTo(state.frame + 1);
  $('frame').oninput = (e) => goTo(Number(e.target.value));
  $('speed').onchange = (e) => { state.speed = Number(e.target.value); };
  $('views').onclick = (e) => {
    const { view, region } = e.target.closest('button')?.dataset ?? {};
    if (view) stage.setView(view);
    if (region) stage.setView('front', region);
  };
  $('search').oninput = (e) => { state.query = e.target.value; renderList(); };
  $('notice').querySelector('button').onclick = () => notify(null);
  $('open-data').onclick = () => $('data-input').click();
  $('open-model').onclick = () => $('model-input').click();
  $('drop-model').onclick = removeModel;
  $('data-input').onchange = async (e) => { await openData([...e.target.files]); e.target.value = ''; };
  $('model-input').onchange = async (e) => { await openModels([...e.target.files]); e.target.value = ''; };
  $('export-csv').onclick = () => download(`healthhub-${state.caseName}-${state.branch}.csv`, exportCsv(state.dataset, state.caseName, sides()), 'text/csv');
  $('export-json').onclick = () => download(`healthhub-${state.caseName}-frame${String(state.frame).padStart(2, '0')}.json`,
    `${JSON.stringify(exportFrame(state.dataset, state.caseName, sides(), state.frame, step()), null, 2)}\n`, 'application/json');
  $('samples').closest('details').addEventListener('toggle', renderSamples);
  $('stage').addEventListener('dragover', (e) => e.preventDefault());
  $('stage').addEventListener('drop', (e) => { e.preventDefault(); openModels([...e.dataTransfer.files]); });
}

charts = new Charts($('charts'), (k) => goTo(Math.round((k / state.dataset.steps) * FRAMES) + 1));
startStage();
wire();
loadBundled();
renderModel();
// Read-only probe for automated tests and support questions.
window.healthhub = {
  snapshot: () => ({
    case: state.caseName, branch: state.branch, frame: state.frame, step: step(), playing: state.playing, selected: state.selected,
    branches: branchState(), renderer: stage ? stage.stats() : { mode: 'diagram' },
    parts: stage?.parts.map((p) => ({ id: p.id, fj: p.fj, role: p.known?.role ?? null, visible: p.meshes[0].visible, color: p.meshes[0].material.color.toArray(), center: p.anchor.toArray() })) ?? [],
  }),
};
