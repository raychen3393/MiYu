// 萌宠小农场 3D 卡通资产 · 地台、土地、装饰与环境
import * as THREE from 'three';
import { CAM_DIR, TAU, hex, lerpHex, rand, bakeStatic } from './kit.js';

// 与 farm_config.SOILS 一致：顶面 / 侧面 / 高光
export const SOILS = {
  normal: { name: '普通土地', top: 0xd8b37b, side: 0xad8552, hi: 0x8f6a3b },
  fertile: { name: '沃土', top: 0xc4744f, side: 0x945033, hi: 0xe09a74 },
  black: { name: '黑土', top: 0x5b483e, side: 0x3b2d26, hi: 0x876f61 },
  gold: { name: '金壤', top: 0xe9b949, side: 0xb8861e, hi: 0xfff3bf },
  starlight: { name: '星辉土', top: 0x5e5ce6, side: 0x3b399e, hi: 0xd0bfff },
};

export const DECORS = {
  house: [
    ['cottage', '田园小屋'], ['fountain', '喷泉花坛'], ['gold_mill', '黄金风车'], ['star_house', '星空温室'],
  ],
  prop: [['waterwheel', '花园水车'], ['scarecrow', '呆萌稻草人']],
};

export const FIELD = { pitch: 1.12, pitch5: 1.06, z0: 0.3 };
export function pitchFor(dim = 4) { return dim >= 5 ? FIELD.pitch5 : FIELD.pitch; }
// 行列 → 地块中心；dim = 3（前 9 块）、4（16 块）或 5（扩建 25 块）
export function plotCenter(r, c, dim = 4) {
  const o = (dim - 1) / 2;
  const p = pitchFor(dim);
  return new THREE.Vector3((c - o) * p, 0, FIELD.z0 + (r - o) * p);
}
export function fieldHalf(dim = 4) { return (dim * pitchFor(dim)) / 2; }

const GRASS = 0x8ccb5e;
const GRASS_DARK = 0x6fb24a;
const WOOD = 0xc98b56;
const WOOD_DARK = 0x8a5a3b;
const CREAM = 0xfff1d6;

// ---------------------------------------------------------------- 地台
export function buildSlab(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(11.4, 0.36, 9.4, 0.18), K.toon(GRASS), 0, -0.18, 0));
  g.add(K.mesh(K.box(11.2, 0.74, 9.2, 0.16), K.toon(0xb07a4f), 0, -0.68, 0));
  g.add(K.mesh(K.box(10.8, 0.34, 8.8, 0.14), K.toon(0x8a5a3b), 0, -1.16, 0));
  const stone = K.toon(0xd9d2c5);
  for (let i = 0; i < 14; i++) {
    const side = i % 4;
    const u = rand(i * 3.7) * 2 - 1;
    const x = side < 2 ? u * 5.2 : (side === 2 ? 5.62 : -5.62);
    const z = side < 2 ? (side === 0 ? 4.62 : -4.62) : u * 4.2;
    g.add(K.mesh(K.sph(0.12 + rand(i) * 0.08, 10, 8), stone, x, -0.55 - rand(i * 2) * 0.4, z, { s: [1.2, 0.7, 1] }));
  }
  // 草丛与小花（避开农田与建筑）
  const tuftM = K.toon(GRASS_DARK);
  const flowerCols = [0xffffff, 0xffd43b, 0xff8fa3, 0xb197fc];
  for (let i = 0; i < 46; i++) {
    const x = (rand(i * 1.3) * 2 - 1) * 5.3;
    const z = (rand(i * 2.9) * 2 - 1) * 4.4;
    if (Math.abs(x) < 2.75 && z > -2.35 && z < 2.95) continue;
    if (x < -3.0 && z < -1.7) continue;
    if (x < -3.7 && z > -0.8 && z < 3.9) continue;
    const t = new THREE.Group();
    t.position.set(x, 0, z);
    for (let k = 0; k < 3; k++) t.add(K.mesh(K.cone(0.035, 0.16, 5), tuftM, (k - 1) * 0.04, 0.07, (k % 2) * 0.03, { r: [0, 0, (k - 1) * 0.3] }));
    if (i % 3 === 0) t.add(K.mesh(K.sph(0.035, 8, 6), K.toon(flowerCols[i % 4], { outline: false }), 0.02, 0.17, 0));
    g.add(t);
  }
  return g;
}

export function buildFieldBed(K, dim = 4) {
  const g = new THREE.Group();
  const half = fieldHalf(dim);
  const cx = 0;
  const cz = FIELD.z0;
  g.add(K.mesh(K.box(half * 2 + 0.14, 0.08, half * 2 + 0.14, 0.03), K.toon(0x9c6b43), cx, 0.03, cz));
  const plank = K.toon(WOOD);
  const L = half * 2 + 0.4;
  g.add(K.mesh(K.box(L, 0.13, 0.14, 0.04), plank, cx, 0.065, cz - half - 0.13));
  g.add(K.mesh(K.box(L, 0.13, 0.14, 0.04), plank, cx, 0.065, cz + half + 0.13));
  g.add(K.mesh(K.box(0.14, 0.13, L, 0.04), plank, cx - half - 0.13, 0.065, cz));
  g.add(K.mesh(K.box(0.14, 0.13, L, 0.04), plank, cx + half + 0.13, 0.065, cz));
  // 木板接缝和钉子
  const seam = K.toon(WOOD_DARK, { noBrush: true });
  for (const sz of [-1, 1]) {
    for (const u of [-0.5, 0, 0.5]) {
      g.add(K.mesh(K.box(0.012, 0.135, 0.145, 0.003), seam, cx + u * L * 0.66, 0.066, cz + sz * (half + 0.13), { shadow: false }));
      g.add(K.mesh(K.box(0.145, 0.135, 0.012, 0.003), seam, cx + sz * (half + 0.13), 0.066, cz + u * L * 0.66, { shadow: false }));
    }
  }
  const nail = K.toon(WOOD_DARK, { outline: false });
  for (const [x, z] of [[-1, -1], [1, -1], [-1, 1], [1, 1]]) {
    g.add(K.mesh(K.box(0.2, 0.16, 0.2, 0.05), K.toon(WOOD_DARK), cx + x * (half + 0.13), 0.08, cz + z * (half + 0.13)));
    g.add(K.mesh(K.sph(0.02, 6, 5), nail, cx + x * (half + 0.13), 0.17, cz + z * (half + 0.13), { shadow: false }));
  }
  return bakeStatic(g, 4);
}

// ---------------------------------------------------------------- 土包
export const MOUND_TOP = 0.215;

export function buildMound(K, soilId, { locked = false, lockLv = 25, watered = false, fert = '' } = {}) {
  const g = new THREE.Group();
  const s = SOILS[soilId] || SOILS.normal;
  if (locked) {
    g.add(K.mesh(K.box(1.0, 0.12, 1.0, 0.05), K.toon(0x7a6450), 0, 0.06, 0));
    g.add(K.mesh(K.box(0.96, 0.14, 0.96, 0.07), K.toon(GRASS), 0, 0.14, 0));
    const tm = K.toon(GRASS_DARK);
    for (let i = 0; i < 6; i++) g.add(K.mesh(K.cone(0.04, 0.15, 5), tm, (rand(i + lockLv) - 0.5) * 0.7, 0.27, (rand(i * 3 + lockLv) - 0.5) * 0.7));
    const sign = new THREE.Group();
    sign.position.set(0, MOUND_TOP, 0.05);
    sign.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
    sign.add(K.mesh(K.box(0.05, 0.36, 0.05, 0.015), K.toon(WOOD_DARK), 0, 0.18, 0));
    sign.add(K.mesh(K.box(0.34, 0.24, 0.05, 0.03), K.toon(WOOD), 0, 0.38, 0));
    const lock = K.toon(0xffc94d);
    sign.add(K.mesh(K.box(0.12, 0.1, 0.04, 0.02), lock, 0, 0.36, 0.04));
    sign.add(K.mesh(K.tor(0.035, 0.012, 12, Math.PI), K.toon(0xadb5bd), 0, 0.41, 0.04));
    g.add(sign);
    return g;
  }
  g.add(K.mesh(K.box(1.0, 0.12, 1.0, 0.05), K.toon(s.side), 0, 0.06, 0));
  const topCol = watered ? lerpHex(s.top, 0x2b1d14, 0.22) : s.top;
  const top = K.mesh(K.box(0.96, 0.14, 0.96, 0.07), K.toon(topCol), 0, 0.14, 0);
  g.add(top);
  if (watered) {
    const dm = K.toon(0x74c0fc, { outline: false });
    for (let i = 0; i < 3; i++) g.add(K.mesh(K.sph(0.05, 10, 8), dm, -0.32 + i * 0.07, MOUND_TOP + 0.005, 0.36 - (i % 2) * 0.05, { s: [1, 0.2, 1.3], shadow: false }));
  }
  if (fert) {
    const fm = K.toon(fert === 'super' ? 0xffd43b : 0xffffff, { outline: false });
    for (let i = 0; i < 7; i++) g.add(K.mesh(K.sph(0.018, 6, 5), fm, (rand(i * 2.3 + 1) - 0.5) * 0.8, MOUND_TOP + 0.008, (rand(i * 4.1 + 2) - 0.5) * 0.8, { shadow: false }));
  }
  // 垄沟：4 道细土垄 + 几颗小土块，看起来像真的翻过的地
  const ridge = K.toon(lerpHex(s.top, s.side, 0.3));
  const furrow = K.toon(lerpHex(topCol, 0x2b1d14, 0.16), { noBrush: true });
  for (const z of [-0.33, -0.11, 0.11, 0.33]) {
    g.add(K.mesh(K.caps(0.032, 0.74, 8), ridge, 0, MOUND_TOP - 0.004, z, { r: [0, 0, Math.PI / 2], s: [1, 1, 0.62] }));
  }
  for (const z of [-0.22, 0, 0.22]) g.add(K.mesh(K.box(0.8, 0.006, 0.05, 0.002), furrow, 0, MOUND_TOP - 0.012, z, { shadow: false }));
  const clod = K.toon(lerpHex(s.top, s.side, 0.55));
  for (let i = 0; i < 6; i++) g.add(K.mesh(K.sph(0.022 + rand(i * 1.7) * 0.012, 5, 3), clod, (rand(i * 2.9 + 3) - 0.5) * 0.82, MOUND_TOP + 0.004, (rand(i * 6.3 + 1) - 0.5) * 0.82, { s: [1, 0.7, 1], shadow: false }));
  if (soilId === 'starlight' || soilId === 'gold') {
    const sp = K.toon(s.hi, { emissive: s.hi, emissiveIntensity: soilId === 'starlight' ? 0.8 : 0.35, outline: false });
    for (let i = 0; i < 6; i++) {
      const o = K.mesh(K.octa(0.03), sp, (rand(i * 5.1) - 0.5) * 0.8, MOUND_TOP + 0.01, (rand(i * 7.7) - 0.5) * 0.8, { shadow: false });
      o.userData.twinkle = i;
      g.add(o);
    }
    g.userData.twinkle = true;
  }
  return bakeStatic(g, 4);
}

// ---------------------------------------------------------------- 通用小件
function roofGeo(K, w, h, d) {
  return K.geo(`roof${w}|${h}|${d}`, () => {
    const shape = new THREE.Shape();
    shape.moveTo(-w / 2, 0);
    shape.lineTo(w / 2, 0);
    shape.lineTo(0, h);
    shape.closePath();
    const geo = new THREE.ExtrudeGeometry(shape, { depth: d, bevelEnabled: true, bevelThickness: 0.03, bevelSize: 0.03, bevelSegments: 2 });
    geo.translate(0, 0, -d / 2);
    return geo;
  });
}

function windowPane(K, reg, w, h) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(w + 0.08, h + 0.08, 0.05, 0.02), K.toon(0xffffff), 0, 0, 0));
  const glass = K.toon(0x9ad7f5, { emissive: 0xffc46b, emissiveIntensity: 0 }).clone();
  reg.night(glass, 0, 1.25);
  g.add(K.mesh(K.box(w, h, 0.06, 0.015), glass, 0, 0, 0.005));
  const bar = K.toon(0xffffff, { outline: false });
  g.add(K.mesh(K.box(w, 0.025, 0.07, 0.005), bar, 0, 0, 0.01, { shadow: false }));
  g.add(K.mesh(K.box(0.025, h, 0.07, 0.005), bar, 0, 0, 0.01, { shadow: false }));
  return g;
}

function flowerBox(K, w) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(w, 0.1, 0.12, 0.03), K.toon(WOOD), 0, 0, 0));
  const cols = [0xff8fa3, 0xffd43b, 0xffffff, 0xb197fc];
  const n = Math.round(w / 0.08);
  for (let i = 0; i < n; i++) {
    const x = -w / 2 + 0.05 + (i * (w - 0.1)) / Math.max(1, n - 1);
    g.add(K.mesh(K.sph(0.035, 8, 6), K.toon(GRASS_DARK), x, 0.07, 0));
    g.add(K.mesh(K.sph(0.028, 8, 6), K.toon(cols[i % 4]), x, 0.11, 0.02));
  }
  return g;
}

// ---------------------------------------------------------------- 房屋槽
export function buildCottage(K, reg, { thatch = false } = {}) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(1.7, 0.12, 1.4, 0.05), K.toon(0xd9d2c5), 0, 0.06, 0));
  g.add(K.mesh(K.box(1.5, 0.95, 1.2, 0.06), K.toon(CREAM), 0, 0.59, 0));
  const beam = K.toon(WOOD_DARK);
  for (const x of [-0.74, 0.74]) for (const z of [-0.59, 0.59]) g.add(K.mesh(K.box(0.09, 0.95, 0.09, 0.025), beam, x, 0.59, z));
  // 未装备「田园小屋」时为茅草屋顶，装备后升级为暖红瓦屋顶（与 2D 版一致）
  const roof = K.mesh(roofGeo(K, 1.86, 0.78, 1.5), K.toon(thatch ? 0xe9c46a : 0xe8735a), 0, 1.06, 0);
  g.add(roof);
  g.add(K.mesh(K.box(0.12, 0.1, 1.6, 0.04), K.toon(thatch ? 0xc9a23f : 0xc95a43), 0, 1.84, 0));
  if (thatch) {
    const straw = K.toon(0xd4a937, { outline: false });
    for (let i = 0; i < 6; i++) g.add(K.mesh(K.box(0.02, 0.5, 0.02, 0.008), straw, -0.75 + i * 0.3, 1.25, 0.76, { r: [0.4, 0, (i % 2 ? 0.6 : -0.6)], shadow: false }));
  }
  const chimney = K.toon(0xc95a43);
  g.add(K.mesh(K.box(0.22, 0.55, 0.22, 0.04), chimney, -0.42, 1.62, -0.25));
  g.add(K.mesh(K.box(0.28, 0.08, 0.28, 0.03), K.toon(0x9c3f2e), -0.42, 1.92, -0.25));
  // 门、窗、花箱
  g.add(K.mesh(K.box(0.36, 0.58, 0.06, 0.04), K.toon(0xa0623a), 0.3, 0.42, 0.61));
  g.add(K.mesh(K.sph(0.03, 8, 6), K.toon(0xffd43b), 0.42, 0.42, 0.65));
  g.add(K.mesh(K.box(0.5, 0.06, 0.24, 0.03), K.toon(0xd9d2c5), 0.3, 0.13, 0.74));
  const w1 = windowPane(K, reg, 0.32, 0.28);
  w1.position.set(-0.32, 0.66, 0.61);
  g.add(w1);
  const fb = flowerBox(K, 0.42);
  fb.position.set(-0.32, 0.47, 0.68);
  g.add(fb);
  const w2 = windowPane(K, reg, 0.28, 0.26);
  w2.position.set(0.76, 0.64, -0.1);
  w2.rotation.y = Math.PI / 2;
  g.add(w2);
  g.add(K.contactShadow(1.3, 0.25));
  // 炊烟（纯 t 循环）
  const smoke = [];
  const sm = K.toon(0xf8f9fa);
  for (let i = 0; i < 4; i++) {
    const p = K.mesh(K.sph(0.09, 12, 10), sm, -0.42, 2.0, -0.25, { shadow: false });
    smoke.push(p);
    g.add(p);
  }
  g.userData.anim = (t) => {
    smoke.forEach((p, i) => {
      const u = (t * 0.22 + i / 4) % 1;
      p.position.set(-0.42 + u * 0.35 + Math.sin(t + i) * 0.04, 2.0 + u * 0.9, -0.25 - u * 0.15);
      p.scale.setScalar(0.6 + u * 1.3);
      p.visible = u < 0.92;
    });
  };
  return g;
}

export function buildFountain(K, reg) {
  const g = new THREE.Group();
  const stone = K.toon(0xe9ecef);
  g.add(K.mesh(K.lathe('fbowl', [[0, 0], [0.95, 0], [1.0, 0.08], [1.0, 0.3], [0.9, 0.32], [0.86, 0.12], [0, 0.12]]), stone, 0, 0, 0));
  const water = K.toon(0x74c0fc, { outline: false });
  g.add(K.mesh(K.cyl(0.86, 0.86, 0.04, 32), water, 0, 0.24, 0, { shadow: false }));
  g.add(K.mesh(K.cyl(0.12, 0.18, 0.7, 14), stone, 0, 0.5, 0));
  g.add(K.mesh(K.lathe('ftop', [[0, 0], [0.42, 0], [0.45, 0.12], [0.38, 0.14], [0.34, 0.05], [0, 0.05]]), stone, 0, 0.82, 0));
  g.add(K.mesh(K.cyl(0.34, 0.34, 0.03, 24), water, 0, 0.92, 0, { shadow: false }));
  g.add(K.mesh(K.sph(0.08, 12, 10), K.toon(0xa5d8ff), 0, 1.08, 0));
  // 花坛环
  const cols = [0xff8fa3, 0xffd43b, 0xffffff, 0xb197fc];
  for (let i = 0; i < 14; i++) {
    const a = (i / 14) * TAU;
    g.add(K.mesh(K.sph(0.07, 10, 8), K.toon(GRASS_DARK), Math.cos(a) * 1.15, 0.06, Math.sin(a) * 1.15));
    g.add(K.mesh(K.sph(0.045, 8, 6), K.toon(cols[i % 4]), Math.cos(a) * 1.15, 0.14, Math.sin(a) * 1.15));
  }
  const drops = [];
  const dm = K.flat(0xd0ebff);
  for (let i = 0; i < 14; i++) {
    const d = K.mesh(K.sph(0.035, 8, 6), dm, 0, 1, 0, { shadow: false });
    drops.push(d);
    g.add(d);
  }
  g.userData.anim = (t) => {
    drops.forEach((d, i) => {
      const a = (i / drops.length) * TAU;
      const u = (t * 0.7 + (i % 3) / 3) % 1;
      const r = 0.12 + u * 0.62;
      d.position.set(Math.cos(a) * r, 1.1 + u * 0.35 - u * u * 0.95, Math.sin(a) * r);
    });
  };
  return g;
}

export function buildGoldMill(K, reg) {
  const g = new THREE.Group();
  g.add(K.mesh(K.cyl(0.72, 0.78, 0.14, 10), K.toon(0xd9d2c5), 0, 0.07, 0));
  g.add(K.mesh(K.cyl(0.36, 0.6, 1.9, 10), K.toon(CREAM), 0, 1.09, 0));
  const gold = K.toon(0xffc94d);
  g.add(K.mesh(K.tor(0.5, 0.04, 10), gold, 0, 0.6, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.tor(0.4, 0.04, 10), gold, 0, 1.55, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.cone(0.5, 0.6, 10), gold, 0, 2.33, 0));
  g.add(K.mesh(K.sph(0.07, 10, 8), K.toon(0xfff3bf), 0, 2.66, 0));
  g.add(K.mesh(K.box(0.34, 0.5, 0.08, 0.05), K.toon(0xa0623a), 0, 0.36, 0.6));
  const w = windowPane(K, reg, 0.2, 0.22);
  w.position.set(0, 1.25, 0.47);
  w.rotation.x = -0.1;
  g.add(w);
  const hub = new THREE.Group();
  hub.position.set(0, 1.85, 0.5);
  hub.add(K.mesh(K.cyl(0.09, 0.09, 0.18, 12), gold, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
  const blades = new THREE.Group();
  const lattice = K.toon(WOOD);
  const sail = K.toon(0xfff3bf);
  for (let i = 0; i < 4; i++) {
    const b = new THREE.Group();
    b.rotation.z = (i / 4) * TAU;
    b.add(K.mesh(K.box(0.06, 1.05, 0.04, 0.015), lattice, 0, 0.58, 0.06));
    b.add(K.mesh(K.box(0.28, 0.8, 0.025, 0.01), sail, 0.15, 0.66, 0.08));
    blades.add(b);
  }
  hub.add(blades);
  g.add(hub);
  g.add(K.contactShadow(1.1, 0.25));
  g.userData.anim = (t) => { blades.rotation.z = -t * 0.9; };
  return g;
}

export function buildStarHouse(K, reg) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(1.6, 0.14, 1.3, 0.05), K.toon(0xd9d2c5), 0, 0.07, 0));
  const glass = new THREE.MeshToonMaterial({ color: 0xc5f6fa, transparent: true, opacity: 0.32, depthWrite: false });
  glass.userData.outlineParameters = { visible: false };
  const dome = K.mesh(K.hemi(0.75, 28), glass, 0, 0.14, 0, { s: [1, 1.05, 0.82], shadow: false });
  dome.renderOrder = 2;
  g.add(dome);
  const frame = K.toon(0x5e5ce6);
  for (let i = 0; i < 4; i++) g.add(K.mesh(K.tor(0.75, 0.022, 24, Math.PI), frame, 0, 0.14, 0, { r: [0, (i / 4) * Math.PI, 0], s: [1, 1.05, 0.82] }));
  g.add(K.mesh(K.tor(0.75, 0.03, 32), frame, 0, 0.15, 0, { r: [Math.PI / 2, 0, 0], s: [1, 0.82, 1] }));
  const starCols = [0xb197fc, 0xffe066, 0x74c0fc];
  const stars = [];
  for (let i = 0; i < 5; i++) {
    const a = (i / 5) * TAU;
    const m = K.toon(starCols[i % 3], { emissive: starCols[i % 3], emissiveIntensity: 0.5 }).clone();
    reg.night(m, 0.5, 1.4);
    const s = K.mesh(K.star(0.07, 0.035, 0.03), m, Math.cos(a) * 0.36, 0.42 + (i % 2) * 0.18, Math.sin(a) * 0.28, { shadow: false });
    s.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
    stars.push(s);
    g.add(s);
    g.add(K.mesh(K.cyl(0.01, 0.012, 0.3, 5), K.toon(GRASS_DARK), s.position.x, 0.28, s.position.z));
  }
  const h = K.halo(0xb197fc, 1.6, 0.35);
  h.position.set(0, 0.55, 0);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(1.2, 0.22));
  g.userData.anim = (t) => {
    stars.forEach((s, i) => { s.position.y = 0.42 + (i % 2) * 0.18 + Math.sin(t * 1.6 + i) * 0.04; s.rotation.z = t * 0.6 + i; });
  };
  return g;
}

// ---------------------------------------------------------------- 道具槽
export function buildWaterwheel(K) {
  const g = new THREE.Group();
  const wood = K.toon(WOOD);
  const dark = K.toon(WOOD_DARK);
  for (const z of [-0.26, 0.26]) {
    g.add(K.mesh(K.box(0.1, 0.9, 0.1, 0.03), dark, -0.15, 0.45, z));
    g.add(K.mesh(K.box(0.1, 0.9, 0.1, 0.03), dark, 0.15, 0.45, z));
    g.add(K.mesh(K.box(0.42, 0.08, 0.1, 0.03), dark, 0, 0.85, z));
  }
  const wheel = new THREE.Group();
  wheel.position.set(0, 0.62, 0);
  wheel.rotation.order = 'ZYX';
  for (const z of [-0.12, 0.12]) wheel.add(K.mesh(K.tor(0.52, 0.035, 28), wood, 0, 0, z));
  wheel.add(K.mesh(K.cyl(0.05, 0.05, 0.62, 10), dark, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
  for (let i = 0; i < 6; i++) wheel.add(K.mesh(K.box(0.035, 1.0, 0.035, 0.01), wood, 0, 0, 0, { r: [0, 0, (i / 6) * Math.PI] }));
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * TAU;
    const p = K.mesh(K.box(0.2, 0.04, 0.3, 0.01), wood, Math.cos(a) * 0.55, Math.sin(a) * 0.55, 0);
    p.rotation.z = a;
    wheel.add(p);
  }
  g.add(wheel);
  const drops = [];
  const dm = K.flat(0xd0ebff);
  for (let i = 0; i < 6; i++) {
    const d = K.mesh(K.sph(0.03, 8, 6), dm, 0, 0, 0, { shadow: false });
    drops.push(d);
    g.add(d);
  }
  g.userData.anim = (t) => {
    wheel.rotation.z = -t * 0.9;
    drops.forEach((d, i) => {
      const u = (t * 0.9 + i / 6) % 1;
      d.position.set(0.5 - u * 0.15, 0.62 + 0.3 - u * u * 0.9, (i % 2 ? 0.08 : -0.08));
    });
  };
  return g;
}

export function buildScarecrow(K) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const wood = K.toon(WOOD_DARK);
  body.add(K.mesh(K.cyl(0.035, 0.04, 1.2, 8), wood, 0, 0.6, 0));
  body.add(K.mesh(K.cyl(0.03, 0.03, 0.9, 8), wood, 0, 0.92, 0, { r: [0, 0, Math.PI / 2] }));
  body.add(K.mesh(K.box(0.4, 0.42, 0.2, 0.06), K.toon(0x4dabf7), 0, 0.78, 0));
  body.add(K.mesh(K.box(0.12, 0.12, 0.03, 0.02), K.toon(0xff8fa3), 0.09, 0.72, 0.105, { r: [0, 0, 0.2] }));
  for (const s of [-1, 1]) {
    body.add(K.mesh(K.caps(0.07, 0.22, 10), K.toon(0x4dabf7), s * 0.3, 0.92, 0, { r: [0, 0, Math.PI / 2] }));
    for (let k = 0; k < 3; k++) body.add(K.mesh(K.cone(0.025, 0.12, 5), K.toon(0xe9c46a), s * (0.48 + 0.02), 0.92 + (k - 1) * 0.03, 0, { r: [0, 0, -s * Math.PI / 2 + (k - 1) * 0.3] }));
  }
  const head = new THREE.Group();
  head.position.y = 1.18;
  head.add(K.mesh(K.sph(0.17, 18, 14), K.toon(0xf3d9a4), 0, 0, 0));
  const stitch = K.toon(0x5c3d2e, { outline: false });
  const d = new THREE.Vector3(0, 0, 1);
  for (const s of [-1, 1]) head.add(K.mesh(K.sph(0.025, 8, 6), stitch, s * 0.06, 0.03, 0.155, { shadow: false }));
  head.add(K.mesh(K.tor(0.05, 0.01, 10, Math.PI), stitch, 0, -0.04, 0.158, { r: [0, 0, Math.PI], shadow: false }));
  head.add(K.mesh(K.sph(0.035, 8, 6), K.toon(0xff8787), 0, -0.005, 0.17));
  head.add(K.mesh(K.cyl(0.3, 0.3, 0.03, 22), K.toon(0xe9c46a), 0, 0.12, 0));
  head.add(K.mesh(K.cyl(0.12, 0.15, 0.16, 16), K.toon(0xe9c46a), 0, 0.21, 0));
  head.add(K.mesh(K.cyl(0.152, 0.152, 0.04, 16), K.toon(0xe03131), 0, 0.15, 0));
  body.add(head);
  g.add(K.contactShadow(0.35, 0.3));
  void d;
  g.userData.anim = (t) => { body.rotation.z = Math.sin(t * 1.1) * 0.05; head.rotation.y = Math.sin(t * 0.7) * 0.25; };
  return g;
}

// ---------------------------------------------------------------- 栅栏、小路、木牌、看家小屋
export function buildFence(K) {
  const g = new THREE.Group();
  const post = K.toon(0xf8f0e3);
  const rail = K.toon(0xefe4d2);
  const lines = [
    [[-5.25, -4.25], [5.25, -4.25]],
    [[-5.25, -4.25], [-5.25, 3.4]],
    [[5.25, -4.25], [5.25, 3.4]],
  ];
  for (const [[x1, z1], [x2, z2]] of lines) {
    const len = Math.hypot(x2 - x1, z2 - z1);
    const n = Math.round(len / 0.85);
    for (let i = 0; i <= n; i++) {
      const u = i / n;
      const x = x1 + (x2 - x1) * u;
      const z = z1 + (z2 - z1) * u;
      g.add(K.mesh(K.box(0.11, 0.52, 0.11, 0.035), post, x, 0.26, z));
      g.add(K.mesh(K.cone(0.075, 0.1, 4), post, x, 0.57, z, { r: [0, Math.PI / 4, 0] }));
    }
    const mx = (x1 + x2) / 2;
    const mz = (z1 + z2) / 2;
    const ang = Math.atan2(x2 - x1, z2 - z1);
    for (const y of [0.18, 0.38]) {
      const r = K.mesh(K.box(0.05, 0.07, len, 0.02), rail, mx, y, mz);
      r.rotation.y = ang;
      g.add(r);
    }
  }
  return g;
}

export function buildPath(K) {
  const g = new THREE.Group();
  const m = K.toon(0xd9d2c5);
  const m2 = K.toon(0xc9c0b0);
  const pts = [[-3.4, -1.95], [-3.25, -1.35], [-3.05, -0.75], [-2.95, -0.1], [-2.98, 0.55], [-2.95, 1.2], [-2.9, 1.85], [-2.75, 2.5], [-2.35, 3.0], [-1.7, 3.25], [-1.0, 3.35]];
  pts.forEach(([x, z], i) => {
    g.add(K.mesh(K.sph(0.5, 14, 8), i % 2 ? m : m2, x + (rand(i) - 0.5) * 0.08, 0.01, z, { s: [0.42, 0.07, 0.34], r: [0, rand(i * 3) * 3, 0] }));
  });
  return g;
}

export function buildSign(K) {
  const g = new THREE.Group();
  const wood = K.toon(WOOD);
  const dark = K.toon(WOOD_DARK);
  for (const x of [-0.46, 0.46]) g.add(K.mesh(K.box(0.08, 0.72, 0.08, 0.025), dark, x, 0.36, 0));
  g.add(K.mesh(K.box(1.16, 0.44, 0.08, 0.06), wood, 0, 0.6, 0));
  const txt = K.textPlane('勤劳致富', { w: 1.0, h: 0.34, color: '#5C3D2E', font: 'bold 76px "PingFang SC","Microsoft YaHei",sans-serif' });
  txt.position.set(0, 0.6, 0.045);
  g.add(txt);
  g.userData.setText = txt.userData.setText;
  g.add(K.contactShadow(0.6, 0.22));
  return g;
}

export function buildPetHouse(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(0.8, 0.08, 0.8, 0.03), K.toon(0xd9d2c5), 0, 0.04, 0));
  g.add(K.mesh(K.box(0.66, 0.5, 0.66, 0.05), K.toon(0xa5d8ff), 0, 0.33, 0));
  g.add(K.mesh(roofGeo(K, 0.86, 0.42, 0.8), K.toon(0xff8787), 0, 0.58, 0));
  g.add(K.mesh(K.cyl(0.15, 0.15, 0.06, 18, ), K.toon(0x3b2d26), 0, 0.33, 0.315, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.box(0.3, 0.18, 0.06, 0.02), K.toon(0x3b2d26), 0, 0.2, 0.315));
  const plate = K.textPlane('看家', { w: 0.3, h: 0.12, color: '#5C3D2E', bg: '#FFF1D6', font: 'bold 120px "PingFang SC","Microsoft YaHei",sans-serif' });
  plate.position.set(0, 0.68, 0.33);
  g.add(plate);
  const bowl = K.lathe('bowl', [[0, 0], [0.11, 0], [0.13, 0.06], [0.11, 0.065], [0.09, 0.02], [0, 0.02]]);
  g.add(K.mesh(bowl, K.toon(0xff8fa3), 0.42, 0, 0.42));
  g.add(K.mesh(K.sph(0.09, 10, 8), K.toon(0xc98b56, { outline: false }), 0.42, 0.04, 0.42, { s: [1, 0.3, 1] }));
  g.add(K.contactShadow(0.6, 0.25));
  return g;
}

// ---------------------------------------------------------------- 环境：树、灌木、池塘、路灯、干草堆
export function buildTree(K, scale = 1, seed = 1, fruit = null) {
  const g = new THREE.Group();
  const crown = new THREE.Group();
  g.add(K.mesh(K.cyl(0.09, 0.14, 0.9, 10), K.toon(WOOD_DARK), 0, 0.45, 0));
  const leafA = K.toon(0x69c34d);
  const leafB = K.toon(0x51a83c);
  const lobes = [[0, 1.25, 0, 0.55], [0.38, 1.05, 0.1, 0.4], [-0.35, 1.08, -0.05, 0.42], [0.05, 1.08, 0.38, 0.38], [0, 1.6, -0.05, 0.38]];
  lobes.forEach(([x, y, z, r], i) => crown.add(K.mesh(K.sph(r, 18, 14), i % 2 ? leafB : leafA, x, y, z)));
  if (fruit != null) {
    const fm = K.toon(fruit);
    for (let i = 0; i < 6; i++) {
      const a = i * 1.1 + seed;
      crown.add(K.mesh(K.sph(0.06, 10, 8), fm, Math.cos(a) * 0.5, 1.0 + (i % 3) * 0.2, Math.sin(a) * 0.5 + 0.1));
    }
  }
  g.add(crown);
  g.add(K.contactShadow(0.75, 0.3));
  g.scale.setScalar(scale);
  g.userData.anim = (t) => { crown.rotation.z = Math.sin(t * 0.9 + seed) * 0.03; crown.rotation.x = Math.sin(t * 0.7 + seed * 2) * 0.02; };
  return g;
}

export function buildBush(K, seed = 1, flowers = 0xff8fa3) {
  const g = new THREE.Group();
  const a = K.toon(0x5fb847);
  const b = K.toon(0x4c9e3a);
  for (let i = 0; i < 3; i++) g.add(K.mesh(K.sph(0.24 - i * 0.03, 14, 10), i % 2 ? b : a, (i - 1) * 0.22, 0.18, (i % 2) * 0.08));
  const fm = K.toon(flowers);
  for (let i = 0; i < 5; i++) g.add(K.mesh(K.sph(0.04, 8, 6), fm, (rand(i + seed) - 0.5) * 0.6, 0.3 + rand(i * 2 + seed) * 0.1, 0.12 + rand(i * 3) * 0.08));
  g.add(K.contactShadow(0.5, 0.22));
  return g;
}

export function buildPond(K) {
  const g = new THREE.Group();
  const stone = K.toon(0xd9d2c5);
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * TAU;
    g.add(K.mesh(K.sph(0.14, 10, 8), stone, Math.cos(a) * 0.82, 0.03, Math.sin(a) * 0.62, { s: [1.2, 0.55, 1], r: [0, a, 0] }));
  }
  const water = K.toon(0x7cc6f2, { outline: false, roughness: 0.15, emissive: 0x2a7ab0, emissiveIntensity: 0.1, noBrush: true }).clone();
  g.add(K.mesh(K.disc(0.8, 32), water, 0, 0.02, 0, { s: [1, 1, 0.78], shadow: false }));
  const glints = [];
  for (let i = 0; i < 6; i++) {
    const gl = K.mesh(K.octa(0.025), K.flat(0xffffff), (rand(i * 3.3) - 0.5) * 1.0, 0.035, (rand(i * 5.1) - 0.5) * 0.7, { s: [1.6, 0.3, 0.6], shadow: false });
    glints.push(gl);
    g.add(gl);
  }
  const pad = K.toon(0x51cf66);
  g.add(K.mesh(K.disc(0.16, 20, 0.3, 5.7), pad, -0.3, 0.03, 0.1));
  g.add(K.mesh(K.disc(0.12, 20, 2, 5.6), pad, 0.32, 0.03, -0.18));
  g.add(K.mesh(K.sph(0.05, 10, 8), K.toon(0xff8fa3), -0.3, 0.07, 0.1));
  const reed = K.toon(0x2f9e44);
  for (let i = 0; i < 5; i++) g.add(K.mesh(K.cyl(0.012, 0.016, 0.45, 5), reed, -0.7 + i * 0.05, 0.22, -0.4 + (i % 2) * 0.06, { r: [0, 0, (i - 2) * 0.08] }));
  for (let i = 0; i < 2; i++) g.add(K.mesh(K.caps(0.025, 0.08, 8), K.toon(0x8a5a3b), -0.68 + i * 0.1, 0.46, -0.38));
  const fish = [];
  const fm = K.toon(0xff922b, { outline: false });
  for (let i = 0; i < 2; i++) {
    const f = new THREE.Group();
    f.add(K.mesh(K.sph(0.05, 10, 8), fm, 0, 0, 0, { s: [0.7, 0.5, 1.4], shadow: false }));
    f.add(K.mesh(K.cone(0.04, 0.06, 6), fm, 0, 0, -0.08, { r: [-Math.PI / 2, 0, 0], shadow: false }));
    fish.push(f);
    g.add(f);
  }
  g.userData.anim = (t) => {
    water.emissiveIntensity = 0.08 + 0.05 * Math.sin(t * 1.3);
    glints.forEach((gl, i) => gl.scale.setScalar(Math.max(0, Math.sin(t * 2.2 + i * 1.7)) * 1.2));
    fish.forEach((f, i) => {
      const a = t * (0.6 + i * 0.2) + i * 3;
      const r = 0.42 - i * 0.12;
      f.position.set(Math.cos(a) * r, 0.0, Math.sin(a) * r * 0.75);
      f.rotation.y = -a;
    });
  };
  return g;
}

export function buildLantern(K, reg, { light: withLight = true } = {}) {
  const g = new THREE.Group();
  const dark = K.toon(0x495057);
  g.add(K.mesh(K.cyl(0.035, 0.05, 1.0, 8), dark, 0, 0.5, 0));
  g.add(K.mesh(K.box(0.2, 0.04, 0.2, 0.015), dark, 0, 1.02, 0));
  const lamp = K.toon(0xfff3bf, { emissive: 0xffd8a8, emissiveIntensity: 0 }).clone();
  reg.night(lamp, 0.05, 1.6);
  g.add(K.mesh(K.box(0.16, 0.2, 0.16, 0.04), lamp, 0, 1.14, 0));
  g.add(K.mesh(K.cone(0.15, 0.1, 4), dark, 0, 1.29, 0, { r: [0, Math.PI / 4, 0] }));
  if (withLight) {
    const light = new THREE.PointLight(0xffc078, 0, 4.2, 1.6);
    light.position.set(0, 1.14, 0);
    reg.light(light, 0, 3.2);
    g.add(light);
  }
  const h = K.halo(0xffc078, 0.9, 0.0);
  h.position.set(0, 1.14, 0);
  reg.haloNight(h, 0, 0.55);
  g.add(h);
  g.userData.billboards = [h];
  return g;
}

export function buildHaystack(K) {
  const g = new THREE.Group();
  const hay = K.toon(0xf2c94c);
  const hay2 = K.toon(0xe0b03a);
  g.add(K.mesh(K.cyl(0.32, 0.32, 0.5, 18), hay, 0, 0.25, 0, { r: [Math.PI / 2, 0, 0.1] }));
  g.add(K.mesh(K.cyl(0.3, 0.3, 0.5, 18), hay2, 0.42, 0.24, 0.2, { r: [Math.PI / 2, 0, -0.2] }));
  g.add(K.mesh(K.cyl(0.28, 0.28, 0.45, 18), hay, 0.2, 0.66, 0.1, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.box(0.42, 0.34, 0.36, 0.04), K.toon(WOOD), -0.55, 0.17, 0.25));
  g.add(K.mesh(K.box(0.3, 0.26, 0.3, 0.04), K.toon(0xd9a066), -0.5, 0.47, 0.25));
  g.add(K.contactShadow(0.8, 0.25));
  return g;
}
