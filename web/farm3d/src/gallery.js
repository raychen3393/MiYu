// 萌宠小农场 4.4 · 个人展览馆（最多 24 个展位）
// 木地板 + 护墙板 + 拱窗光柱 + 聚光灯；巨型和双词条标本放进玻璃展柜，每个展位有铭牌。
// 串门时好友看到的是同一个场景，展品数据来自对方快照（软件端逐项白名单校验）。
import * as THREE from 'three';
import { CROP_BY_ID, buildCrop, animateCrop, variantName } from './crops.js';
import { TAU } from './kit.js';

export const GALLERY_SLOTS = 24;
const COLS = 8;
const ROWS = 3;
const DX = 1.2;
const DZ = 1.75;

export function slotPos(i) {
  const r = Math.floor(i / COLS);
  const c = i % COLS;
  return new THREE.Vector3((c - (COLS - 1) / 2) * DX, 0, (r - (ROWS - 1) / 2) * DZ - 0.2 + r * 0.05);
}

export function createGallery(K) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x2a211c);
  scene.fog = new THREE.Fog(0x2a211c, 26, 48);
  const W = 11.2;
  const D = 7.6;
  const H = 3.4;
  // 地板（两色木条）
  const wA = K.toon(0xb07a4c);
  const wB = K.toon(0x9a6840);
  for (let i = 0; i < 16; i++) scene.add(K.mesh(K.box(W, 0.1, D / 16 - 0.01, 0.005), i % 2 ? wA : wB, 0, -0.05, -D / 2 + (i + 0.5) * (D / 16)));
  // 后墙 + 侧墙（前方敞开给镜头）
  const wall = K.toon(0xf3e6cf);
  const wains = K.toon(0x6b4a33);
  scene.add(K.mesh(K.box(W, H, 0.2, 0.02), wall, 0, H / 2, -D / 2));
  scene.add(K.mesh(K.box(W, 0.9, 0.24, 0.02), wains, 0, 0.45, -D / 2 + 0.02));
  for (const s of [-1, 1]) {
    scene.add(K.mesh(K.box(0.2, H, D, 0.02), wall, s * W / 2, H / 2, 0));
    scene.add(K.mesh(K.box(0.24, 0.9, D, 0.02), wains, s * (W / 2 - 0.02), 0.45, 0));
  }
  scene.add(K.mesh(K.box(W, 0.12, 0.3, 0.02), K.toon(0xd9c39a), 0, H, -D / 2 + 0.05));
  // 拱窗 + 光柱
  const glass = K.toon(0xbfe6ff, { emissive: 0xfff2d6, emissiveIntensity: 1.1, noBrush: true });
  const frame = K.toon(0xffffff);
  const shaftM = new THREE.MeshBasicMaterial({ color: 0xfff1d0, transparent: true, opacity: 0.09, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide });
  for (const x of [-3.6, 0, 3.6]) {
    scene.add(K.mesh(K.box(1.1, 1.3, 0.05, 0.02), frame, x, 2.05, -D / 2 + 0.12));
    scene.add(K.mesh(K.box(0.96, 1.16, 0.06, 0.01), glass, x, 2.05, -D / 2 + 0.13, { shadow: false }));
    scene.add(K.mesh(K.cyl(0.55, 0.55, 0.06, 12, ), frame, x, 2.7, -D / 2 + 0.12, { r: [Math.PI / 2, 0, 0], s: [1, 1, 0.5] }));
    const shaft = new THREE.Mesh(new THREE.BoxGeometry(1.0, 3.6, 0.9), shaftM);
    shaft.position.set(x + 0.3, 1.2, -D / 2 + 1.6);
    shaft.rotation.set(-0.75, 0, 0.12);
    scene.add(shaft);
  }
  // 标题牌
  const title = K.textPlane('我的展览馆', { w: 3.2, h: 0.5, color: '#5C3D2E', bg: '#F8E7C2', font: 'bold 64px "Microsoft YaHei","PingFang SC",sans-serif' });
  title.position.set(0, 3.0, -D / 2 + 0.12);
  scene.add(title);
  // 灯光：室内暖光 + 3 盏聚光灯
  scene.add(new THREE.HemisphereLight(0xfff1dc, 0x4a3426, 1.25));
  const sun = new THREE.DirectionalLight(0xfff0d6, 1.4);
  sun.position.set(3, 8, 6);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  Object.assign(sun.shadow.camera, { left: -7, right: 7, top: 6, bottom: -6, near: 1, far: 30 });
  scene.add(sun, sun.target);
  for (const x of [-3.2, 0, 3.2]) {
    const sp = new THREE.SpotLight(0xfff4e0, 18, 9, 0.6, 0.6, 1.4);
    sp.position.set(x, 4.6, 2.2);
    sp.target.position.set(x, 0, -0.4);
    scene.add(sp, sp.target);
  }
  // 展台
  const marble = K.toon(0xf1ece4, { roughness: 0.35 });
  const goldRim = K.toon(0xffc94d, { metalness: 0.9, roughness: 0.25 });
  const plaqueM = K.toon(0x3b2d26);
  const caseM = new THREE.MeshStandardMaterial({ color: 0xdff4ff, roughness: 0.05, metalness: 0.1, transparent: true, opacity: 0.18, depthWrite: false });
  caseM.userData.outlineParameters = { visible: false };
  const slots = [];
  for (let i = 0; i < GALLERY_SLOTS; i++) {
    const g = new THREE.Group();
    g.position.copy(slotPos(i));
    g.add(K.mesh(K.box(0.66, 0.5, 0.66, 0.04), marble, 0, 0.25, 0));
    g.add(K.mesh(K.box(0.72, 0.05, 0.72, 0.015), goldRim, 0, 0.52, 0));
    g.add(K.mesh(K.box(0.72, 0.06, 0.72, 0.015), K.toon(0xd9d2c5), 0, 0.03, 0));
    const plate = K.textPlane('空展位', { w: 0.62, h: 0.16, color: '#FFE8A3', bg: '#3B2D26', font: 'bold 34px "Microsoft YaHei","PingFang SC",sans-serif' });
    plate.position.set(0, 0.25, 0.335);
    g.add(K.mesh(K.box(0.64, 0.18, 0.02, 0.005), plaqueM, 0, 0.25, 0.33));
    g.add(plate);
    scene.add(g);
    slots.push({ g, plate, crop: null, glass: null, key: '' });
  }
  slots.caseM = caseM;

  function setExhibits(list, owner = '我') {
    title.userData.setText(`${String(owner).slice(0, 8)}的展览馆`);
    slots.forEach((s, i) => {
      const e = list[i];
      const key = e ? `${e.crop}|${e.size}|${(e.traits || []).join(',')}` : '';
      if (key === s.key) return;
      s.key = key;
      if (s.crop) { s.g.remove(s.crop); s.crop = null; }
      if (s.glass) { s.g.remove(s.glass); s.glass = null; }
      const spec = e && CROP_BY_ID[e.crop];
      s.label = '';
      if (!spec) { s.plate.userData.setText('空展位'); return; }
      const traits = (e.traits || []).slice(0, 2);
      const crop = buildCrop(K, spec, { stage: 3, size: e.size, traits, soilTop: 0x8a6a48 });
      crop.position.y = 0.55;
      crop.scale.setScalar(e.size === 'giant' ? 0.62 : 1.05);
      s.g.add(crop);
      s.crop = crop;
      if (e.size === 'giant' || traits.length >= 2) {
        const gl = new THREE.Mesh(K.box(0.62, 0.9, 0.62, 0.02), caseM);
        gl.position.y = 1.0;
        gl.renderOrder = 3;
        s.g.add(gl);
        s.glass = gl;
      }
      const vn = variantName(e.size, traits);
      s.label = vn && vn !== '普通' ? vn : '';
      s.plate.userData.setText(`${spec.name} · ${vn}`.slice(0, 16));
    });
  }

  function update(t, camera) {
    slots.forEach((s, i) => {
      if (s.crop) {
        animateCrop(s.crop, t, i * 0.9, camera);
        s.crop.rotation.y = Math.sin(t * 0.4 + i) * 0.4;
      }
    });
  }

  // 展品头顶标签的锚点（世界坐标）：只给有变异 / 巨型的展品，跟着镜头缩放旋转实时对齐
  const tmp = new THREE.Vector3();
  function labelAnchors() {
    const out = [];
    slots.forEach((s) => {
      if (!s.crop || !s.label) return;
      tmp.set(0, s.glass ? 1.52 : 1.3, 0);
      out.push({ text: s.label, pos: s.g.localToWorld(tmp.clone()) });
    });
    return out;
  }

  return { scene, setExhibits, update, slots, labelAnchors, focus: new THREE.Vector3(0, 0.9, 0.2), TAU };
}
