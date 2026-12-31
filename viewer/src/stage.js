// Three-dimensional stage. Two contents share one set of controls:
//  - a hydraulic schematic of the RCR equations (default, explicitly not anatomy)
//  - reference surfaces that the reader loads from GLB or OBJ files.
// Frames are drawn on demand only; nothing runs while the view is idle.
import {
  Box3, BufferAttribute, BufferGeometry, Color, ConeGeometry, CylinderGeometry, DirectionalLight, DoubleSide,
  Group, HemisphereLight, Mesh, MeshStandardMaterial, PerspectiveCamera, Raycaster, Scene, Vector2, Vector3,
  WebGLRenderer,
} from 'three';
import { OrbitControls } from 'three/examples/jsm/controls/OrbitControls.js';
import { GLTFLoader } from 'three/examples/jsm/loaders/GLTFLoader.js';
import { identify, nativeToGltf } from './assets.js';
import { BY_ROLE, flowRamp, STATIC_COLORS } from './contract.js';

const VIEWS = {
  front: [0, 0, 1], back: [0, 0, -1], left: [1, 0, 0], right: [-1, 0, 0], top: [0, 1, 0.0001], oblique: [0.55, 0.32, 0.8],
};
const AXES = [ // glTF frame of the upstream exporter: +X left, +Y superior, +Z anterior
  [new Vector3(1, 0, 0), '左', '右'], [new Vector3(0, 1, 0), '上', '下'], [new Vector3(0, 0, 1), '前', '后'],
];

export function webglAvailable() {
  try {
    const canvas = document.createElement('canvas');
    const context = canvas.getContext('webgl2');
    context?.getExtension('WEBGL_lose_context')?.loseContext();
    return Boolean(context);
  } catch {
    return false;
  }
}

export class Stage {
  constructor(host, { onPick, onView, onLost }) {
    this.host = host;
    this.onView = onView;
    this.renderer = new WebGLRenderer({ antialias: true, alpha: true });
    this.renderer.setPixelRatio(Math.min(2, window.devicePixelRatio || 1));
    this.canvas = this.renderer.domElement;
    this.canvas.setAttribute('role', 'img');
    this.canvas.tabIndex = 0;
    host.prepend(this.canvas);
    this.scene = new Scene();
    this.camera = new PerspectiveCamera(26, 1, 0.001, 100);
    this.scene.add(this.camera, new HemisphereLight('#ffffff', '#d9e0e2', 1.75));
    const key = new DirectionalLight('#ffffff', 1.7);
    key.position.set(-0.5, 0.9, 1);
    this.camera.add(key);
    this.controls = new OrbitControls(this.camera, this.canvas);
    this.controls.addEventListener('change', () => this.invalidate());
    this.controls.addEventListener('start', () => { this.fitted = null; }); // keep the reader's own view on resize
    this.parts = [];
    this.root = new Group();
    this.scene.add(this.root);
    this.frames = 0;
    this.gutter = 150;
    this.listen(onPick, onLost);
    this.showSchematic();
  }

  listen(onPick, onLost) {
    let down = null;
    this.canvas.addEventListener('pointerdown', (e) => { down = [e.clientX, e.clientY]; });
    this.canvas.addEventListener('pointerup', (e) => {
      if (down && Math.hypot(e.clientX - down[0], e.clientY - down[1]) < 5) onPick(this.pick(e));
      down = null;
    });
    this.canvas.addEventListener('keydown', (e) => {
      const turn = { ArrowLeft: [-0.1, 0], ArrowRight: [0.1, 0], ArrowUp: [0, -0.1], ArrowDown: [0, 0.1] }[e.key];
      const zoom = { '+': 0.9, '=': 0.9, '-': 1.1 }[e.key];
      if (!turn && !zoom) return;
      e.preventDefault();
      const offset = this.camera.position.clone().sub(this.controls.target);
      if (zoom) offset.multiplyScalar(zoom);
      else {
        offset.applyAxisAngle(this.camera.up, turn[0]);
        const polar = Math.acos(offset.y / offset.length());
        if (polar + turn[1] > 0.05 && polar + turn[1] < Math.PI - 0.05) {
          offset.applyAxisAngle(new Vector3().crossVectors(this.camera.up, offset).normalize(), turn[1]);
        }
      }
      this.camera.position.copy(this.controls.target).add(offset);
      this.controls.update();
      this.invalidate();
    });
    this.canvas.addEventListener('webglcontextlost', (e) => { e.preventDefault(); onLost(); });
    this.observer = new ResizeObserver(() => this.resize());
    this.observer.observe(this.host);
  }

  resize() {
    const { clientWidth: width, clientHeight: height } = this.host;
    if (!width || !height) return;
    this.gutter = width < 520 ? 90 : 150;
    this.renderer.setSize(width, height, false);
    this.camera.aspect = width / height;
    this.camera.updateProjectionMatrix();
    if (this.fitted) this.setView(...this.fitted);
    this.invalidate();
  }

  invalidate() {
    if (this.pending || this.disposed) return;
    this.pending = requestAnimationFrame(() => {
      this.pending = 0;
      const start = performance.now();
      this.renderer.render(this.scene, this.camera);
      this.frames += 1;
      this.lastRenderMs = performance.now() - start;
      this.onView(this.edges(), this.anchors());
    });
  }

  // ------------------------------------------------------------------ content

  clear() {
    this.root.traverse((node) => {
      if (!node.isMesh) return;
      node.geometry.dispose();
      node.material.dispose();
    });
    this.root.clear();
    this.parts = [];
  }

  material(color, extra = {}) {
    return new MeshStandardMaterial({ color, roughness: 0.72, metalness: 0, side: DoubleSide, ...extra });
  }

  part(data, meshes) {
    const part = { visible: true, opacity: 1, meshes, anchor: new Vector3(), ...data };
    for (const mesh of meshes) mesh.userData.part = part;
    const box = new Box3();
    for (const mesh of meshes) box.expandByObject(mesh);
    box.getCenter(part.anchor);
    part.box = box;
    this.parts.push(part);
    return part;
  }

  /** Straight pipes, sleeves whose length is proportional to resistance, and one tank per branch. */
  showSchematic() {
    this.clear();
    this.mode = 'schematic';
    const structure = (role) => {
      const known = BY_ROLE.get(role);
      return { id: role, known, label: known.zh, english: known.en, fj: null, fma: [known.fma], system: 'Schematic' };
    };
    const add = (geometry, color, x, y, z = 0, extra = {}) => {
      const mesh = new Mesh(geometry, this.material(color, extra));
      mesh.position.set(x, y, z);
      this.root.add(mesh);
      return mesh;
    };
    const tube = (radius, length, sides = 40) => new CylinderGeometry(radius, radius, length, sides);
    for (const [role, y] of [['abdominal_aorta', 2.1], ['inferior_vena_cava', -2.35]]) {
      const bar = add(tube(0.13, 3.5), STATIC_COLORS[BY_ROLE.get(role).kind], 0, y);
      bar.rotation.z = Math.PI / 2;
      const stub = add(tube(0.17, 0.5), STATIC_COLORS[BY_ROLE.get(role).kind], 0, y + Math.sign(y) * 0.3);
      bar.updateMatrixWorld();
      stub.updateMatrixWorld();
      this.part(structure(role), [bar, stub]);
    }
    this.branches = {};
    for (const [side, x] of [['L', 1.55], ['R', -1.55]]) {
      const inlet = add(tube(0.085, 1.25), '#cccccc', x, 1.475);
      const inArrow = add(new ConeGeometry(0.17, 0.3, 32), '#cccccc', x, 1.05);
      const outlet = add(tube(0.085, 1.9), '#cccccc', x, -1.4);
      const outArrow = add(new ConeGeometry(0.17, 0.3, 32), '#cccccc', x, -2.02);
      inArrow.rotation.x = outArrow.rotation.x = Math.PI;
      const sleeveIn = add(tube(0.2, 1, 6), '#6b797f', x, 1.55);
      const sleeveOut = add(tube(0.2, 1, 6), '#6b797f', x, -1.2);
      const glass = add(tube(0.52, 1.3, 64), '#cccccc', x, 0.2, 0, { transparent: true, opacity: 0.22, depthWrite: false });
      const rims = [0.85, -0.45].map((y) => add(tube(0.55, 0.045, 64), '#cccccc', x, y));
      const liquid = add(tube(0.485, 1, 64), '#c98f8b', x, 0.2);
      this.root.updateMatrixWorld(true);
      this.part(structure(`renal_artery_${side}`), [inlet, inArrow]);
      this.part(structure(`kidney_${side}`), [glass, ...rims, liquid, sleeveIn, sleeveOut]);
      this.part(structure(`renal_vein_${side}`), [outlet, outArrow]);
      this.branches[side] = { liquid, sleeveIn, sleeveOut, glass };
      for (const mesh of [liquid, sleeveIn, sleeveOut]) mesh.userData.neutral = true;
    }
    this.parts.find((p) => p.id === 'renal_artery_L').anchor.set(1.55, 1.1, 0);
    this.parts.find((p) => p.id === 'renal_artery_R').anchor.set(-1.55, 1.1, 0);
    this.canvas.setAttribute('aria-label', '双肾两支路模型的三维水力示意图，不是人体解剖。方向键旋转，加减键缩放。');
    this.setView('front', 'all');
  }

  async addGlb(buffer) {
    const gltf = await new GLTFLoader().parseAsync(buffer, '');
    const added = [];
    gltf.scene.updateMatrixWorld(true);
    const nodes = [];
    gltf.scene.traverse((node) => { if (node.isMesh) nodes.push(node); });
    for (const mesh of nodes) {
      // A node with several primitives becomes a group; the identity sits on the parent.
      const holder = mesh.userData.hh_fj || !mesh.parent?.userData.hh_fj ? mesh : mesh.parent;
      const identity = identify(holder.userData.name ?? holder.name, holder.userData);
      const geometry = mesh.geometry.clone().applyMatrix4(mesh.matrixWorld);
      const source = mesh.material.color?.clone() ?? new Color(STATIC_COLORS.other);
      added.push({ identity, geometry, source, opacity: mesh.material.opacity ?? 1, mirrored: mesh.matrixWorld.determinant() < 0 });
      mesh.geometry.dispose();
      mesh.material.dispose();
    }
    return this.addSurfaces(added);
  }

  addObj(identity, parsed) {
    const geometry = new BufferGeometry();
    geometry.setAttribute('position', new BufferAttribute(nativeToGltf(parsed.vertices), 3));
    geometry.setIndex(parsed.triangles);
    geometry.computeVertexNormals();
    return this.addSurfaces([{ identity, geometry, source: null, opacity: 1, mirrored: false }]);
  }

  addSurfaces(surfaces) {
    if (this.mode !== 'asset') {
      this.clear();
      this.mode = 'asset';
    }
    for (const { identity, geometry, source, opacity } of surfaces) {
      const base = identity.known ? new Color(STATIC_COLORS[identity.known.kind]) : source ?? new Color(STATIC_COLORS.other);
      const mesh = new Mesh(geometry, this.material(base));
      const id = `${identity.fj ?? identity.label}#${this.parts.length}`;
      this.root.add(mesh);
      const part = this.part({ id, ...identity, base }, [mesh]);
      if (identity.system === 'Surface') part.visible = false;
      part.opacity = identity.system === 'Surface' ? opacity : 1;
      this.applyVisibility(part);
    }
    this.canvas.setAttribute('aria-label', '已载入的参考表面模型。方向键旋转，加减键缩放。');
    return this.parts;
  }

  // ------------------------------------------------------------- appearance

  /** branches: {L, R} with qin, qout, x, bed; sides: branches in focus. */
  update({ branches, colorMode, sides }) {
    this.state = { branches, colorMode, sides };
    for (const part of this.parts) {
      const { known } = part;
      const color = new Color();
      if (known?.signal && colorMode === 'flow') {
        const b = branches[known.side];
        color.setRGB(...flowRamp(known.signal === 'qout_ml_s' ? b.qout : b.qin)); // linear working space
      } else color.set(known ? STATIC_COLORS[known.kind] : part.base);
      for (const mesh of part.meshes) if (!mesh.userData.neutral) mesh.material.color.copy(color);
      this.applyVisibility(part);
    }
    if (this.mode === 'schematic') {
      for (const side of ['L', 'R']) {
        const b = branches[side];
        const items = this.branches[side];
        const level = Math.max(0.01, Math.min(1, b.x / 100)) * 1.24;
        items.liquid.scale.y = level;
        items.liquid.position.y = -0.42 + level / 2;
        items.sleeveIn.scale.y = Math.min(0.85, 0.14 * (b.bed?.rp ?? 2));
        items.sleeveOut.scale.y = Math.min(1.2, 0.14 * (b.bed?.rd ?? 8));
      }
    }
    this.invalidate();
  }

  applyVisibility(part) {
    const { selected, isolated, state } = this;
    const offBranch = part.known?.side && state && !state.sides.includes(part.known.side);
    const shown = isolated ? isolated.has(part.id) : part.visible;
    const opacity = part.opacity * (offBranch ? 0.12 : 1);
    for (const mesh of part.meshes) {
      const { material } = mesh;
      const glass = mesh === this.branches?.[part.known?.side]?.glass && this.mode === 'schematic';
      const target = glass ? 0.22 * opacity : opacity;
      mesh.visible = shown && target > 0.01;
      const transparent = target < 0.999;
      if (material.transparent !== transparent) material.needsUpdate = true;
      material.transparent = transparent;
      material.opacity = target;
      material.depthWrite = !transparent;
      material.emissive.set(selected === part.id ? '#2a3a40' : '#000000');
    }
  }

  refresh() {
    for (const part of this.parts) this.applyVisibility(part);
    this.invalidate();
  }

  select(id) {
    this.selected = id;
    this.refresh();
  }

  isolate(ids) {
    this.isolated = ids ? new Set(ids) : null;
    this.refresh();
  }

  // ----------------------------------------------------------------- camera

  /** Fit a named direction to all visible parts or to the renal structures only. */
  setView(name, region = this.region ?? 'all') {
    this.region = region;
    this.fitted = [name, region];
    const box = new Box3();
    for (const part of this.parts) {
      if ((region === 'renal' && !part.known) || (this.isolated ? !this.isolated.has(part.id) : !part.visible)) continue;
      box.union(part.box);
    }
    if (box.isEmpty()) return;
    const center = box.getCenter(new Vector3());
    const direction = new Vector3(...VIEWS[name]).normalize();
    const half = box.getSize(new Vector3()).multiplyScalar(0.5);
    // Extent of the box in screen axes, plus depth so that near faces stay inside.
    const up = Math.abs(direction.y) > 0.9 ? new Vector3(0, 0, -1) : new Vector3(0, 1, 0);
    const right = new Vector3().crossVectors(up, direction).normalize();
    const vertical = new Vector3().crossVectors(direction, right);
    const reach = (axis) => Math.abs(axis.x) * half.x + Math.abs(axis.y) * half.y + Math.abs(axis.z) * half.z;
    const tangent = Math.tan((this.camera.fov * Math.PI) / 360);
    // Leave room for the callout columns on both sides.
    const width = this.host.clientWidth || 1;
    const margin = width / Math.max(width * 0.35, width - 2 * this.gutter);
    const distance = Math.max((reach(vertical) * 1.24) / tangent, (reach(right) * margin) / (tangent * this.camera.aspect)) + reach(direction);
    this.camera.position.copy(center).addScaledVector(direction, distance);
    this.camera.near = distance / 100;
    this.camera.far = distance * 20;
    this.camera.updateProjectionMatrix();
    this.controls.target.copy(center);
    this.controls.minDistance = distance / 40;
    this.controls.maxDistance = distance * 5;
    this.controls.update();
    this.fitted = [name, region];
    this.invalidate();
  }

  pick(event) {
    const box = this.canvas.getBoundingClientRect();
    const pointer = new Vector2(((event.clientX - box.left) / box.width) * 2 - 1, 1 - ((event.clientY - box.top) / box.height) * 2);
    const ray = new Raycaster();
    ray.setFromCamera(pointer, this.camera);
    const hit = ray.intersectObjects(this.root.children.filter((m) => m.visible && m.material.opacity > 0.15), false)[0];
    return hit?.object.userData.part ?? null;
  }

  /** Anatomical direction shown at each edge, as on a radiology viewer. */
  edges() {
    const right = new Vector3();
    const up = new Vector3();
    this.camera.matrixWorld.extractBasis(right, up, new Vector3());
    const name = (direction) => {
      let best = ['', 0];
      for (const [axis, positive, negative] of AXES) {
        const d = direction.dot(axis);
        if (Math.abs(d) > Math.abs(best[1])) best = [d > 0 ? positive : negative, d];
      }
      return best[0];
    };
    return { right: name(right), left: name(right.clone().negate()), top: name(up), bottom: name(up.clone().negate()) };
  }

  /** Screen positions of the labelled structures. */
  anchors() {
    const { clientWidth: width, clientHeight: height } = this.host;
    const seen = new Map();
    for (const part of this.parts) {
      if (!part.known || !part.meshes[0].visible) continue;
      const group = seen.get(part.known.role) ?? { known: part.known, point: new Vector3(), count: 0 };
      group.point.add(part.anchor);
      group.count += 1;
      seen.set(part.known.role, group);
    }
    return [...seen.values()].map(({ known, point, count }) => {
      const p = point.divideScalar(count).project(this.camera);
      return { known, x: ((p.x + 1) / 2) * width, y: ((1 - p.y) / 2) * height, inside: Math.abs(p.x) < 1 && Math.abs(p.y) < 1 && p.z < 1 };
    });
  }

  stats() {
    const { memory, render } = this.renderer.info;
    return { mode: this.mode, parts: this.parts.length, geometries: memory.geometries, triangles: render.triangles, calls: render.calls, frames: this.frames, lastRenderMs: this.lastRenderMs };
  }

  dispose() {
    this.disposed = true;
    cancelAnimationFrame(this.pending);
    this.observer.disconnect();
    this.clear();
    this.controls.dispose();
    this.renderer.dispose();
    this.canvas.remove();
  }
}
