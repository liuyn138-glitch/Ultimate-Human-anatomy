// Geometry import helpers. Files are read as bytes; no script, texture URL or
// material library is ever followed, and nothing leaves the browser.
import { BY_FJ } from './contract.js';

export class AssetError extends Error {}

export const MAX_ASSET_BYTES = 512 * 1024 * 1024;
const FJ_PREFIX = /^(FJ[0-9]+M?)(?![0-9A-Za-z])/;

/** Check a GLB container before any loader sees it; returns the glTF document. */
export function inspectGlb(buffer) {
  const view = new DataView(buffer);
  if (buffer.byteLength > MAX_ASSET_BYTES) throw new AssetError('文件超过 512 MB');
  if (buffer.byteLength < 20 || view.getUint32(0, true) !== 0x46546c67) throw new AssetError('不是 GLB 文件');
  if (view.getUint32(4, true) !== 2) throw new AssetError('只支持 glTF 2.0');
  if (view.getUint32(8, true) !== buffer.byteLength) throw new AssetError('GLB 长度与文件头不符，文件可能不完整');
  const size = view.getUint32(12, true);
  if (view.getUint32(16, true) !== 0x4e4f534a || 20 + size > buffer.byteLength) throw new AssetError('GLB 缺少 JSON 数据块');
  let document;
  try {
    document = JSON.parse(new TextDecoder('utf-8', { fatal: true }).decode(new Uint8Array(buffer, 20, size)));
  } catch {
    throw new AssetError('GLB 的 JSON 数据块无法解析');
  }
  for (const group of ['buffers', 'images']) {
    for (const entry of document[group] ?? []) {
      if ('uri' in entry) throw new AssetError('GLB 引用了外部文件，已拒绝载入');
    }
  }
  if (document.extensionsRequired?.length) {
    throw new AssetError(`GLB 需要不支持的扩展：${document.extensionsRequired.join(', ')}`);
  }
  if (!(document.nodes ?? []).some((node) => 'mesh' in node)) throw new AssetError('GLB 中没有网格');
  return document;
}

/** Identity comes from metadata or the documented name prefix, never from shape. */
export function identify(name, extras = {}) {
  const stated = typeof extras.hh_fj === 'string' ? extras.hh_fj : null;
  const fj = stated ?? FJ_PREFIX.exec(name ?? '')?.[1] ?? null;
  const known = fj ? BY_FJ.get(fj) ?? null : null;
  const fma = typeof extras.hh_fma === 'string' ? extras.hh_fma.split(',').filter(Boolean) : known ? [known.fma] : [];
  const conflicts = [];
  if (known && extras.hh_role && extras.hh_role !== known.role) conflicts.push(`${fj} 的角色写成 ${extras.hh_role}，应为 ${known.role}`);
  if (known && fma.length && !fma.includes(known.fma)) conflicts.push(`${fj} 的概念不含 ${known.fma}`);
  if (stated && name && FJ_PREFIX.exec(name)?.[1] && FJ_PREFIX.exec(name)[1] !== stated) conflicts.push(`节点名与 hh_fj=${stated} 不一致`);
  return {
    fj,
    known: conflicts.length ? null : known,
    fma,
    label: known?.zh ?? (extras.hh_zh || extras.hh_name || name || '未命名'),
    english: known?.en ?? extras.hh_name ?? '',
    system: typeof extras.hh_system === 'string' ? extras.hh_system : known ? { artery: 'Arterial', vein: 'Venous', kidney: 'Viscera' }[known.kind] : 'Other',
    conflicts,
  };
}

/** Minimal OBJ reader: vertices and polygons, fan-triangulated, header comments kept. */
export function parseObj(text) {
  const vertices = [];
  const triangles = [];
  const header = {};
  const lines = text.split(/\r?\n/);
  for (let n = 0; n < lines.length; n += 1) {
    const line = lines[n].trim();
    if (line.startsWith('#')) {
      const colon = line.indexOf(':');
      if (colon > 0 && !vertices.length) header[line.slice(1, colon).trim()] = line.slice(colon + 1).trim();
      continue;
    }
    const parts = line.split(/\s+/);
    if (parts[0] === 'v') {
      const point = parts.slice(1, 4).map(Number);
      if (point.length !== 3 || !point.every(Number.isFinite)) throw new AssetError(`OBJ 第 ${n + 1} 行：顶点坐标无效`);
      vertices.push(...point);
    } else if (parts[0] === 'f') {
      const count = vertices.length / 3;
      const face = parts.slice(1).map((token) => {
        const index = Number.parseInt(token, 10);
        const resolved = index > 0 ? index - 1 : count + index;
        if (!Number.isInteger(index) || index === 0 || resolved < 0 || resolved >= count) {
          throw new AssetError(`OBJ 第 ${n + 1} 行：面索引无效`);
        }
        return resolved;
      });
      if (face.length < 3) throw new AssetError(`OBJ 第 ${n + 1} 行：面少于三个顶点`);
      for (let i = 1; i < face.length - 1; i += 1) triangles.push(face[0], face[i], face[i + 1]);
    }
  }
  if (!vertices.length || !triangles.length) throw new AssetError('OBJ 没有几何');
  return { vertices, triangles, header };
}

/** BodyParts3D native millimetres (x left, y posterior, z superior) to glTF metres. */
export function nativeToGltf(vertices) {
  const out = new Float32Array(vertices.length);
  for (let i = 0; i < vertices.length; i += 3) {
    out[i] = vertices[i] / 1000;
    out[i + 1] = vertices[i + 2] / 1000;
    out[i + 2] = -vertices[i + 1] / 1000;
  }
  return out;
}

/** FJ identity of an OBJ from its header and file name; both must agree when present. */
export function objIdentity(fileName, header) {
  const fromHeader = /^FJ[0-9]+M?$/.test(header['File ID'] ?? '') ? header['File ID'] : null;
  const fromName = /^(FJ[0-9]+M?)\.obj$/i.exec(fileName)?.[1] ?? null;
  if (fromHeader && fromName && fromHeader !== fromName) {
    throw new AssetError(`${fileName}：文件名与文件头编号 ${fromHeader} 不一致`);
  }
  return fromHeader ?? fromName;
}

export async function sha256(buffer) {
  if (!globalThis.crypto?.subtle) return null; // reported as unavailable, never guessed
  const digest = await crypto.subtle.digest('SHA-256', buffer);
  return [...new Uint8Array(digest)].map((b) => b.toString(16).padStart(2, '0')).join('');
}
