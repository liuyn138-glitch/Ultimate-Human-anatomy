// Identity table and display contract, transcribed from docs/MODEL.md section 4.
// Units: pressure mmHg, flow mL/s, resistance mmHg*s/mL, compliance mL/mmHg.

export const COLUMNS = [
  'case', 'side', 'step', 'time_s', 'pa_mmHg', 'pv_mmHg', 'pc_mmHg',
  'qin_ml_s', 'qout_ml_s', 'storage_ml_s', 'balance_ml_s',
];

export const FRAMES = 30;
export const FLOW_RANGE = [0, 18];
export const BALANCE_LIMIT = 1e-9;

export const SIDES = { L: '左', R: '右' };
export const SIDE_COLORS = { L: '#6a4ce2', R: '#0b8f7d' };

export const CASE_LABELS = {
  symmetric: '左右对称',
  left_rp_x2: '左侧 Rp 加倍',
};

/** signal: CSV column bound to the structure; null for vessels without a model flow. */
export const STRUCTURES = [
  { role: 'abdominal_aorta', zh: '腹主动脉', en: 'abdominal aorta', fma: 'FMA3789', fj: ['FJ1932'], side: null, signal: null, kind: 'artery' },
  { role: 'inferior_vena_cava', zh: '下腔静脉', en: 'inferior vena cava', fma: 'FMA10951', fj: ['FJ3441', 'FJ3659'], side: null, signal: null, kind: 'vein' },
  { role: 'kidney_L', zh: '左肾', en: 'left kidney', fma: 'FMA7205', fj: ['FJ3145'], side: 'L', signal: 'qin_ml_s', kind: 'kidney' },
  { role: 'kidney_R', zh: '右肾', en: 'right kidney', fma: 'FMA7204', fj: ['FJ3147'], side: 'R', signal: 'qin_ml_s', kind: 'kidney' },
  { role: 'renal_artery_L', zh: '左肾动脉', en: 'left renal artery', fma: 'FMA14753', fj: ['FJ2046'], side: 'L', signal: 'qin_ml_s', kind: 'artery' },
  { role: 'renal_artery_R', zh: '右肾动脉', en: 'right renal artery', fma: 'FMA14752', fj: ['FJ2038'], side: 'R', signal: 'qin_ml_s', kind: 'artery' },
  { role: 'renal_vein_L', zh: '左肾静脉', en: 'left renal vein', fma: 'FMA14336', fj: ['FJ3477', 'FJ3478'], side: 'L', signal: 'qout_ml_s', kind: 'vein' },
  { role: 'renal_vein_R', zh: '右肾静脉', en: 'right renal vein', fma: 'FMA14335', fj: ['FJ3577', 'FJ3578'], side: 'R', signal: 'qout_ml_s', kind: 'vein' },
];

export const BY_ROLE = new Map(STRUCTURES.map((s) => [s.role, s]));
export const BY_FJ = new Map(STRUCTURES.flatMap((s) => s.fj.map((fj) => [fj, s])));

export const STATIC_COLORS = { artery: '#b5453c', vein: '#35608f', kidney: '#9c5b60', other: '#a9b2b5' };

export const SYSTEMS = {
  Arterial: '动脉', Venous: '静脉', Neural: '神经', Skeletal: '骨骼与软骨', Muscle: '肌肉与肌腱',
  Viscera: '内脏', Surface: '皮肤与毛发', Other: '其他',
};

/** Frame f (1..30) shows phase (f-1)/30; phase zero is the last sample of the cycle. */
export function frameStep(frame, steps) {
  if (!Number.isInteger(frame) || frame < 1 || frame > FRAMES || steps % FRAMES) {
    throw new RangeError('frame 1..30 and a step count divisible by 30 required');
  }
  return ((frame - 1) * steps) / FRAMES || steps;
}

/** Documented linear-light ramp shared with the Blender scenes, clipped to 0..18 mL/s. */
export function flowRamp(flow) {
  const u = Math.min(1, Math.max(0, flow / FLOW_RANGE[1]));
  return [0.04 + 0.88 * u, 0.30 + 0.35 * u, 0.68 - 0.51 * u];
}

const encode = (c) => (c <= 0.0031308 ? 12.92 * c : 1.055 * c ** (1 / 2.4) - 0.055);

export function flowCss(flow) {
  return `rgb(${flowRamp(flow).map((c) => Math.round(255 * encode(c))).join(' ')})`;
}

export const isClipped = (flow) => flow < FLOW_RANGE[0] || flow > FLOW_RANGE[1];
