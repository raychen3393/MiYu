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
  // 门、窗、遮阳雨棚、门口暖灯、花箱
  g.add(K.mesh(K.box(0.36, 0.58, 0.06, 0.04), K.toon(0xa0623a), 0.3, 0.42, 0.61));
  g.add(K.mesh(K.sph(0.03, 8, 6), K.toon(0xffd43b), 0.42, 0.42, 0.65));
  g.add(K.mesh(K.box(0.5, 0.06, 0.24, 0.03), K.toon(0xd9d2c5), 0.3, 0.13, 0.74));
  if (!thatch) {
    // 门廊条纹小雨棚 + 夜间暖黄门灯（入门顶配辨识度）
    g.add(K.mesh(K.box(0.56, 0.05, 0.28, 0.015), K.toon(0xe8735a), 0.3, 0.80, 0.72, { r: [0.32, 0, 0] }));
    g.add(K.mesh(K.box(0.54, 0.03, 0.08, 0.01), K.toon(0xfff4e0), 0.3, 0.75, 0.84));
    const doorLamp = K.toon(0xfff3bf, { emissive: 0xffc864, emissiveIntensity: 0.08, noBrush: true }).clone();
    reg.night(doorLamp, 0.08, 2.0);
    g.add(K.mesh(K.sph(0.045, 8, 6), doorLamp, 0.54, 0.66, 0.66, { shadow: false }));
  }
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

/** 4.6.3 商店豪华版「⛲ 喷泉花坛」（13.5 万进阶顶配：三层金边大理石 + 金莲顶冠 + 双层 28 水柱 + 夜景流光彩池） */
export function buildDeluxeFountain(K, reg) {
  const g = new THREE.Group();
  const marble = K.toon(0xf8f5ef, { roughness: 0.45 });
  const marbleDark = K.toon(0xded6c8, { roughness: 0.55 });
  const gold = K.toon(0xffcf52, { metalness: 0.72, roughness: 0.24 });

  // 八角阶梯石基 + 主水池 + 金边饰圈
  g.add(K.mesh(K.cyl(1.06, 1.12, 0.10, 8), marbleDark, 0, 0.05, 0));
  g.add(K.mesh(K.lathe('dfbowl', [[0, 0], [0.96, 0], [1.02, 0.08], [1.02, 0.34], [0.92, 0.36], [0.88, 0.14], [0, 0.14]]), marble, 0, 0.08, 0));
  g.add(K.mesh(K.tor(0.98, 0.03, 24), gold, 0, 0.43, 0, { r: [Math.PI / 2, 0, 0] }));

  // 夜景流转彩光水面（零真实光源，全自发光 + reg.night）
  const waterM = K.toon(0x74d8ff, { outline: false, roughness: 0.12, emissive: 0x38c9ff, emissiveIntensity: 0.18, noBrush: true }).clone();
  reg.night(waterM, 0.18, 1.45);
  g.add(K.mesh(K.cyl(0.88, 0.88, 0.04, 24), waterM, 0, 0.34, 0, { shadow: false }));

  // 二层、三层雕花水盘与金边
  g.add(K.mesh(K.cyl(0.14, 0.22, 0.58, 12), marble, 0, 0.56, 0));
  g.add(K.mesh(K.lathe('dfmid', [[0, 0], [0.56, 0], [0.60, 0.11], [0.52, 0.14], [0.46, 0.05], [0, 0.05]]), marble, 0, 0.80, 0));
  g.add(K.mesh(K.tor(0.56, 0.022, 20), gold, 0, 0.93, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.cyl(0.48, 0.48, 0.03, 18), waterM, 0, 0.90, 0, { shadow: false }));

  g.add(K.mesh(K.cyl(0.09, 0.13, 0.42, 10), marble, 0, 1.08, 0));
  g.add(K.mesh(K.lathe('dftop', [[0, 0], [0.30, 0], [0.33, 0.08], [0.27, 0.10], [0.23, 0.04], [0, 0.04]]), marble, 0, 1.24, 0));
  g.add(K.mesh(K.tor(0.30, 0.018, 16), gold, 0, 1.33, 0, { r: [Math.PI / 2, 0, 0] }));

  // 顶冠金莲喷嘴 + 4 座池沿金狮/锦鲤喷水口
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU;
    g.add(K.mesh(K.cone(0.05, 0.14, 5), gold, Math.cos(a) * 0.07, 1.38, Math.sin(a) * 0.07, { r: [0.45, -a, 0] }));
  }
  const orbM = K.toon(0xfff0b8, { emissive: 0xffe066, emissiveIntensity: 0.25, noBrush: true }).clone();
  reg.night(orbM, 0.25, 1.9);
  g.add(K.mesh(K.sph(0.075, 10, 8), orbM, 0, 1.48, 0, { shadow: false }));

  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU + Math.PI / 4;
    g.add(K.mesh(K.box(0.14, 0.18, 0.14, 0.03), gold, Math.cos(a) * 0.94, 0.46, Math.sin(a) * 0.94, { r: [0, -a, 0] }));
  }

  // 外圈繁花锦簇
  const fCols = [0xff8fa3, 0xffd43b, 0xffffff, 0xc7a4ff, 0x74c0fc];
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * TAU;
    g.add(K.mesh(K.sph(0.07, 8, 6), K.toon(GRASS_DARK), Math.cos(a) * 1.12, 0.07, Math.sin(a) * 1.12));
    g.add(K.mesh(K.sph(0.048, 7, 5), K.toon(fCols[i % fCols.length]), Math.cos(a) * 1.12, 0.15, Math.sin(a) * 1.12));
  }

  // 28 颗实例化双层水柱水珠（1 个 DrawCall + 夜间变色流光）
  const ND = 28;
  const dropMat = K.toon(0xe0f7ff, { emissive: 0x74e0ff, emissiveIntensity: 0.22, noBrush: true }).clone();
  reg.night(dropMat, 0.22, 1.85);
  const drops = new THREE.InstancedMesh(K.sph(0.038, 7, 5), dropMat, ND);
  drops.frustumCulled = false;
  g.add(drops);

  const h = K.halo(0x88e6ff, 2.2, 0.0);
  h.position.set(0, 0.85, 0);
  reg.haloNight(h, 0.06, 0.62);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(1.18, 0.26));

  const dummy = new THREE.Object3D();
  const cA = new THREE.Color(0x38c9ff);
  const cB = new THREE.Color(0xff7eb6);
  const cC = new THREE.Color(0xffd452);
  const tmpC = new THREE.Color();
  g.userData.anim = (t) => {
    // 夜间水光在冰蓝 / 樱粉 / 暖金间柔和渐变循环
    const cyc = (t * 0.16) % 3;
    if (cyc < 1) tmpC.copy(cA).lerp(cB, cyc);
    else if (cyc < 2) tmpC.copy(cB).lerp(cC, cyc - 1);
    else tmpC.copy(cC).lerp(cA, cyc - 2);
    waterM.emissive.copy(tmpC);
    dropMat.emissive.copy(tmpC);
    h.material.color.copy(tmpC);

    for (let i = 0; i < ND; i++) {
      if (i < 16) {
        // 顶冠高抛水幕
        const a = (i / 16) * TAU + t * 0.25;
        const u = (t * 0.78 + (i % 4) / 4) % 1;
        const r = 0.08 + u * 0.72;
        dummy.position.set(Math.cos(a) * r, 1.50 + u * 0.56 - u * u * 1.65, Math.sin(a) * r);
        dummy.scale.setScalar(0.8 + Math.sin(u * Math.PI) * 0.45);
      } else {
        // 外圈 4 座喷口向心拱形水柱
        const j = i - 16;
        const nozzle = j % 4;
        const a = (nozzle / 4) * TAU + Math.PI / 4;
        const u = (t * 0.92 + Math.floor(j / 4) / 3) % 1;
        const r = 0.88 - u * 0.52;
        dummy.position.set(Math.cos(a) * r, 0.50 + Math.sin(u * Math.PI) * 0.56, Math.sin(a) * r);
        dummy.scale.setScalar(0.7 + Math.sin(u * Math.PI) * 0.45);
      }
      dummy.rotation.set(0, 0, 0);
      dummy.updateMatrix();
      drops.setMatrixAt(i, dummy.matrix);
    }
    drops.instanceMatrix.needsUpdate = true;
  };
  return g;
}

export function buildGoldMill(K, reg) {
  const g = new THREE.Group();
  const stone = K.toon(0xe6dfd3);
  const cream = K.toon(CREAM);
  const gold = K.toon(0xffcf52, { metalness: 0.72, roughness: 0.24 });
  const woodD = K.toon(WOOD_DARK);

  // 阶梯石砌花坛基座 + 围绕小花丛（高级档底座细节）
  g.add(K.mesh(K.cyl(0.84, 0.92, 0.14, 12), stone, 0, 0.07, 0));
  g.add(K.mesh(K.cyl(0.72, 0.76, 0.10, 12), K.toon(0xd6cbb8), 0, 0.18, 0));
  const fCols = [0xffd43b, 0xff8fa3, 0xffffff, 0xffa94d];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU + 0.35;
    g.add(K.mesh(K.sph(0.065, 7, 5), K.toon(GRASS_DARK), Math.cos(a) * 0.84, 0.14, Math.sin(a) * 0.84));
    g.add(K.mesh(K.sph(0.042, 6, 5), K.toon(fCols[i % 4]), Math.cos(a) * 0.84, 0.21, Math.sin(a) * 0.84));
  }

  // 主塔身 + 双金腰环 + 华丽穹顶金冠
  g.add(K.mesh(K.cyl(0.38, 0.62, 1.92, 12), cream, 0, 1.18, 0));
  g.add(K.mesh(K.tor(0.54, 0.042, 16), gold, 0, 0.68, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.tor(0.43, 0.042, 16), gold, 0, 1.62, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.cone(0.54, 0.68, 12), gold, 0, 2.46, 0));
  const crownOrb = K.toon(0xfff5c0, { emissive: 0xffd43b, emissiveIntensity: 0.28, noBrush: true }).clone();
  reg.night(crownOrb, 0.28, 2.2);
  g.add(K.mesh(K.octa(0.11), crownOrb, 0, 2.88, 0, { shadow: false }));

  // 拱门 + 门口暖灯 + 二楼暖光窗
  g.add(K.mesh(K.box(0.34, 0.52, 0.08, 0.05), K.toon(0xa0623a), 0, 0.48, 0.60));
  g.add(K.mesh(K.sph(0.045, 7, 5), crownOrb, 0.24, 0.68, 0.62, { shadow: false }));
  const w = windowPane(K, reg, 0.22, 0.24);
  w.position.set(0, 1.32, 0.49);
  w.rotation.x = -0.1;
  g.add(w);

  // 侧面外露联动黄铜齿轮（多段联动动画）
  const gear = new THREE.Group();
  gear.position.set(0.52, 1.05, 0.06);
  gear.rotation.y = Math.PI / 2;
  gear.add(K.mesh(K.tor(0.16, 0.028, 12), gold, 0, 0, 0));
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU;
    gear.add(K.mesh(K.box(0.045, 0.36, 0.03, 0.008), gold, 0, 0, 0, { r: [0, 0, a] }));
  }
  g.add(gear);

  // 4 翼流光黄金大风帆（翼梢自发光灯珠，夜转流光星轨！）
  const hub = new THREE.Group();
  hub.position.set(0, 1.94, 0.52);
  hub.add(K.mesh(K.cyl(0.11, 0.11, 0.20, 12), gold, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
  const blades = new THREE.Group();
  const lattice = woodD;
  const sail = K.toon(0xfff3bf);
  const tipGlow = K.toon(0xffe885, { emissive: 0xffc83b, emissiveIntensity: 0.32, noBrush: true }).clone();
  reg.night(tipGlow, 0.32, 2.5);
  for (let i = 0; i < 4; i++) {
    const b = new THREE.Group();
    b.rotation.z = (i / 4) * TAU;
    b.add(K.mesh(K.box(0.065, 1.15, 0.045, 0.015), lattice, 0, 0.62, 0.06));
    b.add(K.mesh(K.box(0.32, 0.86, 0.025, 0.01), sail, 0.17, 0.68, 0.08));
    b.add(K.mesh(K.box(0.34, 0.04, 0.035, 0.008), gold, 0.17, 1.10, 0.085));
    b.add(K.mesh(K.sph(0.055, 8, 6), tipGlow, 0.02, 1.18, 0.09, { shadow: false }));
    blades.add(b);
  }
  hub.add(blades);
  g.add(hub);

  // 14 颗漂浮金色麦芒星尘（InstancedMesh，1 DrawCall）
  const NM = 14;
  const motes = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.042, 0), tipGlow, NM);
  motes.frustumCulled = false;
  g.add(motes);

  const hl = K.halo(0xffd870, 2.2, 0.0);
  hl.position.set(0, 1.94, 0.45);
  reg.haloNight(hl, 0.06, 0.48);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(1.15, 0.25));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    blades.rotation.z = -t * 0.92;
    gear.rotation.x = t * 1.84;
    for (let i = 0; i < NM; i++) {
      const a = t * (0.55 + (i % 3) * 0.15) + (i / NM) * TAU;
      const u = (t * 0.2 + i / NM) % 1;
      const rad = 0.65 + Math.sin(t + i) * 0.22;
      dummy.position.set(Math.cos(a) * rad, 0.55 + u * 2.15, Math.sin(a) * rad);
      dummy.rotation.set(t + i, t * 1.4, 0);
      dummy.scale.setScalar(0.45 + Math.sin(u * Math.PI) * 0.8);
      dummy.updateMatrix();
      motes.setMatrixAt(i, dummy.matrix);
    }
    motes.instanceMatrix.needsUpdate = true;
  };
  return g;
}

/** 4.6.3 全面重做「🌌 星空温室」（32 万高级档顶配：八角大理石星阶 + 金蓝穹顶星带 + 内部旋转黄金浑天仪 + 7 朵发光星花 + 上升紫金星尘） */
export function buildStarHouse(K, reg) {
  const g = new THREE.Group();
  const marble = K.toon(0xf4efe6);
  const indigo = K.toon(0x4c48b8, { roughness: 0.42 });
  const gold = K.toon(0xffcf52, { metalness: 0.78, roughness: 0.22 });

  // 双层八角大理石星阶底座 + 4 角小星柱 + 阶梯花草
  g.add(K.mesh(K.cyl(0.92, 0.98, 0.12, 8), marble, 0, 0.06, 0));
  g.add(K.mesh(K.cyl(0.82, 0.86, 0.12, 8), indigo, 0, 0.16, 0));
  g.add(K.mesh(K.tor(0.84, 0.028, 24), gold, 0, 0.23, 0, { r: [Math.PI / 2, 0, 0] }));
  const rimLed = K.toon(0xd8b4fe, { emissive: 0xb197fc, emissiveIntensity: 0.35, noBrush: true }).clone();
  reg.night(rimLed, 0.35, 2.2);
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU + Math.PI / 8;
    g.add(K.mesh(K.cyl(0.032, 0.038, 0.22, 6), gold, Math.cos(a) * 0.88, 0.20, Math.sin(a) * 0.88));
    g.add(K.mesh(K.sph(0.042, 7, 5), rimLed, Math.cos(a) * 0.88, 0.33, Math.sin(a) * 0.88, { shadow: false }));
  }

  // 半透明璀璨冰蓝玻璃穹顶 + 6 道金蓝双色拱形肋骨 + 穹顶星冠尖顶
  const glass = new THREE.MeshPhysicalMaterial({
    color: 0xc5f0ff, roughness: 0.08, metalness: 0.08, clearcoat: 1.0,
    transparent: true, opacity: 0.30, depthWrite: false,
    emissive: new THREE.Color(0x5b4ce8), emissiveIntensity: 0.12,
  });
  glass.userData.outlineParameters = { visible: false };
  reg.night(glass, 0.12, 0.42);
  const dome = K.mesh(K.hemi(0.78, 22), glass, 0, 0.22, 0, { s: [1, 1.18, 1], shadow: false });
  dome.renderOrder = 2;
  g.add(dome);
  for (let i = 0; i < 6; i++) {
    g.add(K.mesh(K.tor(0.79, 0.022, 20, Math.PI), i % 2 ? gold : indigo, 0, 0.22, 0, { r: [0, (i / 6) * Math.PI, 0], s: [1, 1.18, 1] }));
  }
  g.add(K.mesh(K.tor(0.56, 0.018, 20), gold, 0, 0.86, 0, { r: [Math.PI / 2, 0, 0] }));

  // 穹顶黄金星冠尖塔
  const spire = new THREE.Group();
  spire.position.set(0, 1.18, 0);
  spire.add(K.mesh(K.cyl(0.03, 0.08, 0.22, 8), gold, 0, 0.08, 0));
  const crownStarM = K.toon(0xffe885, { emissive: 0xffd43b, emissiveIntensity: 0.55, noBrush: true }).clone();
  reg.night(crownStarM, 0.55, 2.6);
  spire.add(K.mesh(K.star(0.12, 0.055, 0.035), crownStarM, 0, 0.28, 0, { shadow: false }));
  g.add(spire);

  // 温室内部悬浮双环黄金星象仪（多段联动旋转！）
  const armillary = new THREE.Group();
  armillary.position.set(0, 0.68, 0);
  const ringA = K.mesh(K.tor(0.32, 0.015, 20), gold, 0, 0, 0, { shadow: false });
  const ringB = K.mesh(K.tor(0.24, 0.014, 18), rimLed, 0, 0, 0, { r: [Math.PI / 3, 0.5, 0], shadow: false });
  const coreSun = K.mesh(K.octa(0.085), crownStarM, 0, 0, 0, { shadow: false });
  armillary.add(ringA, ringB, coreSun);
  g.add(armillary);

  // 内部 7 朵发光星花
  const starCols = [0xc7a4ff, 0xffe066, 0x74d8ff];
  const stars = [];
  for (let i = 0; i < 7; i++) {
    const a = (i / 7) * TAU;
    const m = K.toon(starCols[i % 3], { emissive: starCols[i % 3], emissiveIntensity: 0.55, noBrush: true }).clone();
    reg.night(m, 0.55, 2.1);
    const rr = i % 2 === 0 ? 0.50 : 0.34;
    const baseY = 0.44 + (i % 3) * 0.14;
    const s = K.mesh(K.star(0.072, 0.035, 0.025), m, Math.cos(a) * rr, baseY, Math.sin(a) * rr, { shadow: false });
    s.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
    s.userData = { baseY };
    stars.push(s);
    g.add(s);
    g.add(K.mesh(K.cyl(0.01, 0.012, baseY - 0.20, 5), K.toon(GRASS_DARK), s.position.x, 0.20 + (baseY - 0.20) * 0.5, s.position.z));
  }

  // 18 颗紫金上升星尘粒子（InstancedMesh，白天也可隐约见光点，夜晚璀璨溢出穹顶）
  const NP = 18;
  const dustMat = K.toon(0xf3d9ff, { emissive: 0xc792ff, emissiveIntensity: 0.5, noBrush: true }).clone();
  reg.night(dustMat, 0.5, 2.5);
  const dust = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.04, 0), dustMat, NP);
  dust.frustumCulled = false;
  g.add(dust);

  const h = K.halo(0xb197fc, 2.35, 0.25);
  h.position.set(0, 0.72, 0);
  reg.haloNight(h, 0.22, 0.76);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(1.15, 0.25));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    spire.rotation.y = t * 0.55;
    ringA.rotation.y = t * 0.85;
    ringA.rotation.x = Math.sin(t * 0.6) * 0.45;
    ringB.rotation.z = -t * 1.1;
    ringB.rotation.y = t * 0.5;
    coreSun.rotation.y = t * 1.5;
    stars.forEach((s, i) => {
      s.position.y = s.userData.baseY + Math.sin(t * 1.8 + i) * 0.045;
      s.rotation.z = t * 0.7 + i;
    });
    for (let i = 0; i < NP; i++) {
      const u = (t * (0.18 + (i % 3) * 0.04) + i / NP) % 1;
      const a = t * 0.7 + (i / NP) * TAU;
      const rad = 0.28 + u * 0.68;
      dummy.position.set(Math.cos(a) * rad, 0.35 + u * 1.45, Math.sin(a) * rad);
      dummy.rotation.set(t * 1.5 + i, t + i, 0);
      dummy.scale.setScalar(0.35 + Math.sin(u * Math.PI) * 0.9);
      dummy.updateMatrix();
      dust.setMatrixAt(i, dummy.matrix);
    }
    dust.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// ---------------------------------------------------------------- 道具槽
export function buildWaterwheel(K, reg) {
  const g = new THREE.Group();
  const wood = K.toon(WOOD);
  const dark = K.toon(WOOD_DARK);
  const gold = K.toon(0xffcf52, { metalness: 0.6, roughness: 0.3 });
  // 鹅卵石水槽底座 + 夜间微蓝流水池（进阶档氛围升级）
  g.add(K.mesh(K.box(0.86, 0.14, 0.82, 0.04), K.toon(0xa6adb8), 0, 0.07, 0));
  const poolM = K.toon(0x66d9ff, { outline: false, roughness: 0.15, emissive: 0x2ec4f1, emissiveIntensity: 0.14, noBrush: true }).clone();
  if (reg) reg.night(poolM, 0.14, 1.15);
  g.add(K.mesh(K.box(0.72, 0.06, 0.68, 0.02), poolM, 0, 0.13, 0, { shadow: false }));

  for (const z of [-0.28, 0.28]) {
    g.add(K.mesh(K.box(0.1, 0.92, 0.1, 0.03), dark, -0.18, 0.50, z));
    g.add(K.mesh(K.box(0.1, 0.92, 0.1, 0.03), dark, 0.18, 0.50, z));
    g.add(K.mesh(K.box(0.46, 0.08, 0.1, 0.03), dark, 0, 0.92, z));
  }
  // 顶部引水木槽
  g.add(K.mesh(K.box(0.55, 0.06, 0.22, 0.015), wood, -0.45, 1.05, 0, { r: [0, 0, -0.18] }));

  const wheel = new THREE.Group();
  wheel.position.set(0, 0.68, 0);
  wheel.rotation.order = 'ZYX';
  for (const z of [-0.13, 0.13]) wheel.add(K.mesh(K.tor(0.54, 0.036, 22), wood, 0, 0, z));
  wheel.add(K.mesh(K.cyl(0.065, 0.065, 0.66, 10), gold, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
  for (let i = 0; i < 6; i++) wheel.add(K.mesh(K.box(0.035, 1.04, 0.035, 0.01), wood, 0, 0, 0, { r: [0, 0, (i / 6) * Math.PI] }));
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * TAU;
    const p = K.mesh(K.box(0.22, 0.045, 0.30, 0.01), wood, Math.cos(a) * 0.56, Math.sin(a) * 0.56, 0);
    p.rotation.z = a;
    wheel.add(p);
  }
  g.add(wheel);

  // 12 颗循环飞溅水珠（夜间微蓝自发光）
  const drops = [];
  const dm = K.toon(0xd8f5ff, { emissive: 0x74d8ff, emissiveIntensity: 0.15, noBrush: true }).clone();
  if (reg) reg.night(dm, 0.15, 1.4);
  for (let i = 0; i < 12; i++) {
    const d = K.mesh(K.sph(0.034, 7, 5), dm, 0, 0, 0, { shadow: false });
    drops.push(d);
    g.add(d);
  }
  const h = K.halo(0x74d8ff, 1.35, 0.0);
  h.position.set(0, 0.45, 0);
  if (reg) reg.haloNight(h, 0.02, 0.45);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(0.68, 0.24));
  g.userData.anim = (t) => {
    wheel.rotation.z = -t * 0.95;
    drops.forEach((d, i) => {
      const u = (t * 0.95 + i / 12) % 1;
      const side = (i % 2 ? 0.10 : -0.10);
      d.position.set(0.52 - u * 0.24 + Math.sin(t * 4 + i) * 0.03, 0.98 - u * u * 0.88, side);
      d.scale.setScalar(0.7 + Math.sin(u * Math.PI) * 0.55);
    });
  };
  return g;
}

/** 4.6.3 商店豪华版「🧸 呆萌稻草人」（2 万入门档：向日葵格子背带裤 + 丝带大草帽 + 南瓜小底座 + 栖息右臂会扑棱翅膀的小乌鸦） */
export function buildDeluxeScarecrow(K, reg) {
  const g = new THREE.Group();
  // 石块与发光小南瓜底座
  g.add(K.mesh(K.cyl(0.32, 0.36, 0.08, 10), K.toon(0xd6cfc2), 0, 0.04, 0));
  const pumpM = K.toon(0xff8c2b, { emissive: 0xff6b1a, emissiveIntensity: 0.08 }).clone();
  if (reg) reg.night(pumpM, 0.08, 0.85);
  g.add(K.mesh(K.sph(0.14, 10, 8), pumpM, 0.20, 0.16, 0.16, { s: [1.15, 0.82, 1.15] }));
  g.add(K.mesh(K.cyl(0.02, 0.03, 0.08, 6), K.toon(GRASS_DARK), 0.20, 0.28, 0.16));

  const body = new THREE.Group();
  g.add(body);
  const wood = K.toon(WOOD_DARK);
  body.add(K.mesh(K.cyl(0.036, 0.045, 1.24, 8), wood, 0, 0.62, 0));
  body.add(K.mesh(K.cyl(0.032, 0.032, 0.96, 8), wood, 0, 0.95, 0, { r: [0, 0, Math.PI / 2] }));
  // 向日葵格子背带裤 + 红领巾
  body.add(K.mesh(K.box(0.42, 0.44, 0.22, 0.06), K.toon(0xffc94d), 0, 0.80, 0));
  body.add(K.mesh(K.box(0.44, 0.24, 0.23, 0.05), K.toon(0x3b82f6), 0, 0.68, 0));
  body.add(K.mesh(K.box(0.11, 0.11, 0.03, 0.015), K.toon(0xff6b8a), -0.09, 0.72, 0.12, { r: [0, 0, -0.18] }));
  body.add(K.mesh(K.cone(0.15, 0.18, 4), K.toon(0xe03131), 0, 0.98, 0.12, { r: [Math.PI, Math.PI / 4, 0], s: [1.2, 1, 0.35] }));
  for (const s of [-1, 1]) {
    body.add(K.mesh(K.caps(0.07, 0.22, 8), K.toon(0xffc94d), s * 0.32, 0.95, 0, { r: [0, 0, Math.PI / 2] }));
    for (let k = 0; k < 3; k++) {
      body.add(K.mesh(K.cone(0.025, 0.12, 5), K.toon(0xe9c46a), s * 0.50, 0.95 + (k - 1) * 0.03, 0, { r: [0, 0, -s * Math.PI / 2 + (k - 1) * 0.3] }));
    }
  }

  // 圆润萌脸 + 向日葵丝带大草帽
  const head = new THREE.Group();
  head.position.y = 1.22;
  head.add(K.mesh(K.sph(0.18, 14, 12), K.toon(0xf8e2b2), 0, 0, 0));
  const stitch = K.toon(0x4a3126, { outline: false });
  for (const s of [-1, 1]) {
    head.add(K.mesh(K.sph(0.026, 7, 5), stitch, s * 0.062, 0.03, 0.165, { shadow: false }));
    head.add(K.mesh(K.sph(0.032, 6, 5), K.flat(0xff8fa3, { transparent: true, opacity: 0.78 }), s * 0.105, -0.015, 0.155, { s: [1.1, 0.65, 0.4], shadow: false }));
  }
  head.add(K.mesh(K.tor(0.055, 0.01, 10, Math.PI), stitch, 0, -0.04, 0.168, { r: [0, 0, Math.PI], shadow: false }));
  head.add(K.mesh(K.cyl(0.34, 0.34, 0.032, 18), K.toon(0xf2cc6d), 0, 0.13, 0));
  head.add(K.mesh(K.cyl(0.13, 0.16, 0.18, 14), K.toon(0xf2cc6d), 0, 0.22, 0));
  head.add(K.mesh(K.cyl(0.162, 0.162, 0.045, 14), K.toon(0x2fb344), 0, 0.16, 0));
  // 帽檐向日葵徽章
  head.add(K.mesh(K.sph(0.045, 7, 5), K.toon(0xffd43b), 0.16, 0.18, 0.12));
  head.add(K.mesh(K.sph(0.024, 6, 5), K.toon(0x5c3d2e), 0.17, 0.18, 0.155));
  body.add(head);

  // 栖息在右臂上的呆萌小乌鸦（会点头 + 间歇扑棱双翅！）
  const crow = new THREE.Group();
  crow.position.set(0.40, 1.07, 0.02);
  const crowM = K.toon(0x282c36);
  crow.add(K.mesh(K.sph(0.075, 10, 8), crowM, 0, 0.06, 0, { s: [0.85, 0.85, 1.25] }));
  crow.add(K.mesh(K.sph(0.055, 10, 8), crowM, 0, 0.13, 0.065));
  crow.add(K.mesh(K.cone(0.024, 0.07, 6), K.toon(0xffb703), 0, 0.125, 0.13, { r: [Math.PI / 2, 0, 0] }));
  const wingL = K.mesh(K.box(0.09, 0.02, 0.08, 0.008), crowM, -0.075, 0.07, -0.01);
  const wingR = K.mesh(K.box(0.09, 0.02, 0.08, 0.008), crowM, 0.075, 0.07, -0.01);
  crow.add(wingL, wingR);
  body.add(crow);

  g.add(K.contactShadow(0.40, 0.28));
  g.userData.anim = (t) => {
    body.rotation.z = Math.sin(t * 1.15) * 0.045;
    head.rotation.y = Math.sin(t * 0.72) * 0.24;
    const flap = Math.max(0, Math.sin(t * 1.4)) > 0.78 ? Math.sin(t * 22) * 0.65 : 0.12;
    wingL.rotation.z = flap;
    wingR.rotation.z = -flap;
    crow.rotation.x = Math.sin(t * 2.4) * 0.14;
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
  g.add(K.contactShadow(0.26, 0.26));   // 4.6.4：路灯底座贴地柔影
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
