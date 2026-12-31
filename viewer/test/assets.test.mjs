import assert from 'node:assert/strict';
import test from 'node:test';
import { AssetError, identify, inspectGlb, nativeToGltf, objIdentity, parseObj, sha256 } from '../src/assets.js';

export function glb(document, { version = 2, trim = 0, magic = 'glTF' } = {}) {
  let text = JSON.stringify(document);
  text += ' '.repeat((4 - (text.length % 4)) % 4);
  const bytes = Buffer.alloc(20 + text.length);
  bytes.write(magic, 0);
  bytes.writeUInt32LE(version, 4);
  bytes.writeUInt32LE(20 + text.length, 8);
  bytes.writeUInt32LE(text.length, 12);
  bytes.write('JSON', 16);
  bytes.write(text, 20);
  const view = bytes.subarray(0, bytes.length - trim);
  return view.buffer.slice(view.byteOffset, view.byteOffset + view.length);
}

test('GLB preflight rejects anything that could load external data', () => {
  const ok = { asset: { version: '2.0' }, nodes: [{ mesh: 0 }], meshes: [{}] };
  assert.equal(inspectGlb(glb(ok)).nodes.length, 1);
  const bad = [
    [glb(ok, { magic: 'XXXX' }), /不是 GLB/], [glb(ok, { version: 1 }), /2\.0/], [glb(ok, { trim: 4 }), /不完整/],
    [new ArrayBuffer(4), /不是 GLB/],
    [glb({ ...ok, buffers: [{ uri: 'https://example.org/a.bin' }] }), /外部文件/],
    [glb({ ...ok, images: [{ uri: 'data:image/png;base64,' }] }), /外部文件/],
    [glb({ ...ok, extensionsRequired: ['KHR_draco_mesh_compression'] }), /扩展/],
    [glb({ asset: { version: '2.0' }, nodes: [] }), /没有网格/],
  ];
  for (const [buffer, pattern] of bad) assert.throws(() => inspectGlb(buffer), (e) => e instanceof AssetError && pattern.test(e.message));
});

test('identity uses metadata or the FJ prefix, including the M suffix', () => {
  assert.equal(identify('FJ3145 kidney_L').known.role, 'kidney_L');
  assert.equal(identify('anything', { hh_fj: 'FJ2038' }).known.side, 'R');
  assert.equal(identify('FJ1383M muscle').fj, 'FJ1383M');
  assert.equal(identify('FJ1383M muscle').known, null);
  assert.equal(identify('FJ31450').known, null);
  assert.equal(identify('kidney left').fj, null);
});

test('conflicting identity loses its signal binding', () => {
  for (const extras of [{ hh_role: 'kidney_R' }, { hh_fma: 'FMA7204' }, { hh_fj: 'FJ3147' }]) {
    const result = identify('FJ3145 kidney_L', extras);
    assert.equal(result.known, null);
    assert.ok(result.conflicts.length);
  }
});

test('OBJ parsing, axis conversion and identity', () => {
  const mesh = parseObj('# File ID: FJ1932\nmtllib x.mtl\nv 10 20 1000\nv 11 20 1000\nv 11 21 1000\nv 10 21 1000\nf 1/1/1 2 3 -1\n');
  assert.deepEqual(mesh.triangles, [0, 1, 2, 0, 2, 3]);
  assert.deepEqual([...nativeToGltf(mesh.vertices.slice(0, 3))].map((v) => Math.round(v * 1e6) / 1e6), [0.01, 1, -0.02]);
  assert.equal(objIdentity('FJ1932.obj', mesh.header), 'FJ1932');
  assert.equal(objIdentity('kidney.obj', {}), null);
  assert.throws(() => objIdentity('FJ1.obj', { 'File ID': 'FJ2' }), AssetError);
  for (const bad of ['', 'v 0 0\n', 'v 0 0 x\n', 'v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 9\n', 'v 0 0 0\nv 1 0 0\nf 1 2\n', 'v 0 0 0\nf 0 0 0\n']) {
    assert.throws(() => parseObj(bad), AssetError);
  }
});

test('digest', async () => {
  assert.equal(await sha256(new TextEncoder().encode('abc').buffer), 'ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad');
});
