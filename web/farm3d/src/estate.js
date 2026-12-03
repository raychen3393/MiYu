// 萌宠小农场 4.4 · 等级庄园与电影感周边环境
// 农场等级 1–40 分 5 档：房子本体、围栏、小路、路灯和摆件一步步变豪华；商店买的装饰作为额外摆件。
// 周边：低多边形起伏山丘、远山雪顶、外围树林与湖泊，配合远景雾气做出电影感纵深。
import * as THREE from 'three';
import { CAM_AZIMUTH, TAU, rand, lerpHex, bakeStatic } from './kit.js';
export { bakeStatic };
import {
  buildCottage,
  buildFountain, buildGoldMill, buildStarHouse, buildWaterwheel, buildScarecrow, buildPetHouse, buildSign, buildTree,
  buildBush, buildPond, buildLantern, buildHaystack, fieldHalf,
} from './props.js';
import { EXPAND_SX, EXPAND_SZ } from './island.js';
import {
  buildBunting, buildFireflyJars, buildPinwheelBed, buildMushroomLamps, buildLuckyCat,
  buildSakuraTea, buildOnsenPool, buildCarousel, buildBeehive, buildCampTent,
  buildHotBalloon, buildSkyLanterns, buildFerrisWheel,
  buildSakuraTree, buildRainbowArch, buildBubbleMachine, buildObservatory, buildFairyTreehouse,
} from './decor-extra.js';

export const TIERS = [
  { lv: 1, name: '开荒小院' },
  { lv: 6, name: '田园木屋' },
  { lv: 13, name: '红砖农舍' },
  { lv: 21, name: '花园洋房' },
  { lv: 31, name: '梦幻庄园' },
];
export function tierOf(level) {
  let t = 0;
  TIERS.forEach((x, i) => { if (level >= x.lv) t = i; });
  return t;
}

const FLAT = { x: 7.6, z: 6.6 };          // 农场平地范围（以外开始起伏）

function noise2(x, z) {
  return Math.sin(x * 0.21 + Math.sin(z * 0.13) * 1.7) * 0.5 + Math.sin(z * 0.17 + x * 0.07) * 0.5 + Math.sin((x + z) * 0.41) * 0.18;
}

// ---------------------------------------------------------------- 地形与远景
export function buildTerrain(K) {
  const g = new THREE.Group();
  const size = 150;
  const segs = K.LP ? 64 : 96;
  const geo = new THREE.PlaneGeometry(size, size, segs, segs);
  geo.rotateX(-Math.PI / 2);
  const p = geo.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i);
    const z = p.getZ(i);
    const ex = Math.max(0, Math.abs(x) - FLAT.x);
    const ez = Math.max(0, Math.abs(z) - FLAT.z);
    const d = Math.hypot(ex, ez);
    const rise = Math.min(1, d / 10) ** 1.6;
    const r = Math.hypot(x, z);
    const h = rise * (1.4 + noise2(x, z) * 1.3 + Math.max(0, r - 22) * 0.12) + (d > 0 ? (rand(i * 0.37) - 0.5) * 0.12 : 0);
    p.setY(i, h - (d > 0 ? 0 : 0.02));
  }
  const ng = geo.toNonIndexed();
  const q = ng.attributes.position;
  const col = new Float32Array(q.count * 3);
  const c = new THREE.Color();
  const grassA = new THREE.Color(0x92d071);
  const grassB = new THREE.Color(0x76b95c);
  const hill = new THREE.Color(0x9cbd74);
  for (let f = 0; f < q.count; f += 3) {
    const y = (q.getY(f) + q.getY(f + 1) + q.getY(f + 2)) / 3;
    const x = q.getX(f);
    const z = q.getZ(f);
    c.copy(grassA).lerp(grassB, rand(f * 0.013) * 0.6).lerp(hill, Math.min(1, y / 6));
    c.multiplyScalar(0.965 + rand(f * 0.71) * 0.06);
    if (Math.abs(x) < FLAT.x && Math.abs(z) < FLAT.z) c.lerp(grassA, 0.4);
    for (let k = 0; k < 3; k++) col.set([c.r, c.g, c.b], (f + k) * 3);
  }
  ng.setAttribute('color', new THREE.BufferAttribute(col, 3));
  ng.computeVertexNormals();
  const mat = K.toon(0xffffff).clone();
  mat.vertexColors = true;
  if (mat.map) {
    mat.map = mat.map.clone();
    mat.map.repeat.set(36, 36);
    mat.map.needsUpdate = true;
  }
  const ground = new THREE.Mesh(ng, mat);
  ground.receiveShadow = true;
  g.add(ground);

  // 远山（雪顶）
  const rockA = K.toon(0xa3b1c9);
  const snow = K.toon(0xf4f7ff);
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * TAU + rand(i) * 0.3;
    const r = 78 + rand(i * 3) * 22;
    const h = 22 + rand(i * 5) * 20;
    const rad = 14 + rand(i * 7) * 10;
    const m = new THREE.Group();
    m.add(K.mesh(K.cone(rad, h, 6), rockA, 0, h / 2, 0, { shadow: false }));
    m.add(K.mesh(K.cone(rad * 0.34, h * 0.34, 6), snow, 0, h * 0.84, 0, { shadow: false }));
    m.position.set(Math.cos(a) * r, -2, Math.sin(a) * r);
    m.rotation.y = rand(i * 11) * TAU;
    g.add(m);
  }
  // 外围树林（避开镜头前方，免得挡住农场）
  const pine = [K.toon(0x55a06a), K.toon(0x62ad73), K.toon(0x4a9461)];
  const trunk = K.toon(0x6b4a33);
  let placed = 0;
  for (let i = 0; i < 260 && placed < 120; i++) {
    const a = rand(i * 2.1) * TAU;
    const r = 13 + rand(i * 4.3) ** 0.8 * 40;
    const x = Math.cos(a) * r;
    const z = Math.sin(a) * r;
    if (Math.abs(x) < FLAT.x + 1.5 && Math.abs(z) < FLAT.z + 1.5) continue;
    let da = Math.abs(((Math.atan2(x, z) - CAM_AZIMUTH + Math.PI) % TAU + TAU) % TAU - Math.PI);
    if (da < 0.95 && r < 34) continue;
    const y = 1.4 * Math.min(1, Math.hypot(Math.max(0, Math.abs(x) - FLAT.x), Math.max(0, Math.abs(z) - FLAT.z)) / 10) ** 1.6 * (1 + noise2(x, z) * 0.9);
    const s = 0.8 + rand(i * 9) * 1.1;
    const t = new THREE.Group();
    t.add(K.mesh(K.cyl(0.12, 0.18, 0.8, 5), trunk, 0, 0.4, 0));
    const pm = pine[i % 3];
    t.add(K.mesh(K.cone(1.0, 1.6, 6), pm, 0, 1.4, 0));
    t.add(K.mesh(K.cone(0.78, 1.3, 6), pm, 0, 2.1, 0));
    t.add(K.mesh(K.cone(0.5, 1.0, 6), pm, 0, 2.7, 0));
    t.position.set(x, Math.max(0, y) - 0.1, z);
    t.scale.setScalar(s);
    t.rotation.y = rand(i) * TAU;
    g.add(t);
    placed++;
  }
  // 远处湖泊
  const lake = K.mesh(K.disc(9, 18), K.toon(0x5aa9d6, { roughness: 0.25, noBrush: true }), -26, 0.35, -18, { s: [1.4, 1, 0.8], shadow: false });
  g.add(lake);
  return bakeStatic(g);
}

// ---------------------------------------------------------------- 房子
function prism(K, w, h, d) {
  return K.geo(`prism${w}|${h}|${d}`, () => {
    const s = new THREE.Shape();
    s.moveTo(-w / 2, 0); s.lineTo(w / 2, 0); s.lineTo(0, h); s.closePath();
    const geo = new THREE.ExtrudeGeometry(s, { depth: d, bevelEnabled: false });
    geo.translate(0, 0, -d / 2);
    return geo;
  });
}

function windowUnit(K, reg, w, h, frame = 0xffffff, shutter = null, sharedGlass = null) {
  const g = new THREE.Group();
  if (shutter != null) {
    const sm = K.toon(shutter);
    for (const sx of [-1, 1]) {
      const sh = K.mesh(K.box(w * 0.48, h + 0.06, 0.03, 0.01), sm, sx * (w * 0.78), 0, 0.01);
      g.add(sh);
      for (let k = 0; k < 3; k++) g.add(K.mesh(K.box(w * 0.4, 0.012, 0.035, 0.003), K.toon(0x000000, { transparent: true, opacity: 0.18, noBrush: true }), sx * (w * 0.78), -h / 3 + (k * h) / 3, 0.02, { shadow: false }));
    }
  }
  g.add(K.mesh(K.box(w + 0.07, h + 0.07, 0.05, 0.015), K.toon(frame), 0, 0, 0));
  let glass = sharedGlass;
  if (!glass) {
    glass = K.toon(0x9ad7f5, { emissive: 0xffc46b, emissiveIntensity: 0, roughness: 0.3 }).clone();
    reg.night(glass, 0, 1.6);
  }
  g.add(K.mesh(K.box(w, h, 0.06, 0.01), glass, 0, 0, 0.004));
  g.add(K.mesh(K.box(w, 0.02, 0.07, 0.004), K.toon(frame), 0, 0, 0.01, { shadow: false }));
  g.add(K.mesh(K.box(0.02, h, 0.07, 0.004), K.toon(frame), 0, 0, 0.01, { shadow: false }));
  g.add(K.mesh(K.box(w + 0.12, 0.04, 0.1, 0.01), K.toon(frame), 0, -h / 2 - 0.04, 0.03));
  return g;
}

function smoke(K, g, x, y, z) {
  const puffs = [];
  const m = K.toon(0xf1f3f5, { transparent: true, opacity: 0.85 });
  for (let i = 0; i < 5; i++) {
    const p = K.mesh(K.sph(0.11, 8, 6), m, x, y, z, { shadow: false });
    puffs.push(p);
    g.add(p);
  }
  return (t) => puffs.forEach((p, i) => {
    const u = (t * 0.2 + i / 5) % 1;
    p.position.set(x + u * 0.45 + Math.sin(t + i) * 0.05, y + u * 1.1, z - u * 0.2);
    p.scale.setScalar(0.6 + u * 1.5);
    p.visible = u < 0.94;
  });
}

const WALLS = {
  wood: { col: 0xc8986a, line: 0x9a6c4a, vertical: true },
  plaster: { col: 0xfff3dc, line: 0x8a5a3b, timber: true },
  brick: { col: 0xd27e62, line: 0xae5c46 },
  stone: { col: 0xe9e2d4, line: 0xc9bfac },
};

export function buildHouse(K, reg, spec) {
  const g = new THREE.Group();
  const anims = [];
  const sharedGlass = K.toon(0x9ad7f5, { emissive: 0xffc46b, emissiveIntensity: 0, roughness: 0.3 }).clone();
  reg.night(sharedGlass, 0, 1.6);
  const { w, d, floors = 1, wall = 'wood', roof = 'gable', roofCol = 0xc95a43, trim = 0xffffff } = spec;
  const W = WALLS[wall];
  const fh = 0.95;
  g.add(K.mesh(K.box(w + 0.3, 0.16, d + 0.3, 0.04), K.toon(0xbdb4a3), 0, 0.08, 0));
  for (let f = 0; f < floors; f++) {
    const y0 = 0.16 + f * fh;
    const ww = w - f * 0.06;
    g.add(K.mesh(K.box(ww, fh, d, 0.04), K.toon(W.col), 0, y0 + fh / 2, 0));
    const lm = K.toon(W.line, { noBrush: true });
    if (W.vertical) for (let i = 1; i < 8; i++) g.add(K.mesh(K.box(0.02, fh * 0.96, 0.02, 0.005), lm, -ww / 2 + (ww * i) / 8, y0 + fh / 2, d / 2 + 0.005, { shadow: false }));
    else if (W.timber) {
      for (const x of [-ww / 2 + 0.06, ww / 2 - 0.06]) g.add(K.mesh(K.box(0.08, fh, 0.06, 0.01), lm, x, y0 + fh / 2, d / 2 + 0.01));
      g.add(K.mesh(K.box(ww, 0.07, 0.06, 0.01), lm, 0, y0 + fh - 0.04, d / 2 + 0.01));
    } else for (let r = 1; r < 6; r++) g.add(K.mesh(K.box(ww * 0.98, 0.012, 0.012, 0.004), lm, 0, y0 + r * (fh / 6), d / 2 + 0.006, { shadow: false }));
    if (f > 0) g.add(K.mesh(K.box(ww + 0.08, 0.06, d + 0.08, 0.02), K.toon(trim), 0, y0, 0));
    const nWin = spec.windows ?? Math.max(2, Math.round(ww / 0.75));
    for (let i = 0; i < nWin; i++) {
      const x = -ww / 2 + ((i + 0.5) * ww) / nWin;
      if (f === 0 && Math.abs(x - (spec.doorX ?? 0)) < 0.35) continue;
      const wu = windowUnit(K, reg, 0.3, 0.34, trim, spec.shutter ?? null, sharedGlass);
      wu.position.set(x, y0 + fh * 0.55, d / 2 + 0.02);
      g.add(wu);
    }
    const sideW = windowUnit(K, reg, 0.28, 0.3, trim, null, sharedGlass);
    sideW.position.set(ww / 2 + 0.02, y0 + fh * 0.55, 0);
    sideW.rotation.y = Math.PI / 2;
    g.add(sideW);
  }
  const topY = 0.16 + floors * fh;
  // 门 + 门廊灯
  const dx = spec.doorX ?? 0;
  g.add(K.mesh(K.box(0.38, 0.62, 0.06, 0.04), K.toon(spec.doorCol ?? 0x8a4f2c), dx, 0.47, d / 2 + 0.03));
  g.add(K.mesh(K.sph(0.028, 6, 4), K.toon(0xffd43b, { metalness: 0.8, roughness: 0.3 }), dx + 0.12, 0.47, d / 2 + 0.07));
  g.add(K.mesh(K.box(0.6, 0.06, 0.32, 0.02), K.toon(0xbdb4a3), dx, 0.19, d / 2 + 0.22));
  // 屋顶
  const rc = K.toon(roofCol);
  if (roof === 'hip') {
    const r = K.mesh(K.cone(Math.max(w, d) * 0.78, 0.9, 4), rc, 0, topY + 0.45, 0, { s: [w / Math.max(w, d), 1, d / Math.max(w, d)], r: [0, Math.PI / 4, 0] });
    g.add(r);
  } else {
    const rh = roof === 'thatch' ? 0.85 : 0.75;
    g.add(K.mesh(prism(K, w + 0.34, rh, d + 0.3), rc, 0, topY, 0));
    g.add(K.mesh(K.box(0.1, 0.08, d + 0.4, 0.03), K.toon(lerpHex(roofCol, 0x000000, 0.2)), 0, topY + rh, 0));
    if (roof === 'thatch') {
      const fr = K.toon(lerpHex(roofCol, 0x7a5a20, 0.3));
      for (let i = 0; i < 9; i++) g.add(K.mesh(K.cone(0.06, 0.16, 4), fr, -w / 2 - 0.1 + (i * (w + 0.2)) / 8, topY - 0.03, d / 2 + 0.16, { r: [Math.PI, 0, 0] }));
    }
  }
  if (spec.dormer) {
    const dm = new THREE.Group();
    dm.add(K.mesh(K.box(0.5, 0.42, 0.4, 0.02), K.toon(W.col), 0, 0.21, 0));
    dm.add(K.mesh(prism(K, 0.62, 0.3, 0.46), rc, 0, 0.42, 0));
    const wu = windowUnit(K, reg, 0.24, 0.22, trim, null, sharedGlass);
    wu.position.set(0, 0.22, 0.21);
    dm.add(wu);
    dm.position.set(-w * 0.2, topY + 0.12, d * 0.18);
    g.add(dm);
  }
  if (spec.chimney !== false) {
    const cx = -w * 0.32;
    const cz = -d * 0.15;
    g.add(K.mesh(K.box(0.24, 0.7, 0.24, 0.03), K.toon(spec.chimneyCol ?? 0xa85a40), cx, topY + 0.5, cz));
    g.add(K.mesh(K.box(0.3, 0.07, 0.3, 0.02), K.toon(0x6b3a2a), cx, topY + 0.86, cz));
    anims.push(smoke(K, g, cx, topY + 0.95, cz));
  }
  if (spec.porch) {
    const py = 0.16;
    g.add(K.mesh(K.box(w * 0.7, 0.08, 0.55, 0.02), K.toon(0xa8774c), 0, py, d / 2 + 0.3));
    for (const x of [-w * 0.33, w * 0.33]) g.add(K.mesh(K.cyl(0.035, 0.035, 0.82, 6), K.toon(trim), x, py + 0.41, d / 2 + 0.52));
    g.add(K.mesh(K.box(w * 0.74, 0.06, 0.6, 0.02), rc, 0, py + 0.84, d / 2 + 0.32, { r: [0.22, 0, 0] }));
    for (let i = 0; i < 7; i++) g.add(K.mesh(K.box(0.03, 0.22, 0.03, 0.006), K.toon(trim), -w * 0.33 + (i * w * 0.66) / 6, py + 0.15, d / 2 + 0.56));
    g.add(K.mesh(K.box(w * 0.66, 0.03, 0.03, 0.006), K.toon(trim), 0, py + 0.27, d / 2 + 0.56));
  }
  if (spec.balcony && floors > 1) {
    const by = 0.16 + fh;
    g.add(K.mesh(K.box(w * 0.5, 0.07, 0.42, 0.02), K.toon(0xe9e2d4), 0, by, d / 2 + 0.21));
    for (let i = 0; i < 9; i++) g.add(K.mesh(K.cyl(0.015, 0.015, 0.26, 5), K.toon(0x343a40, { metalness: 0.6, roughness: 0.4 }), -w * 0.24 + (i * w * 0.48) / 8, by + 0.16, d / 2 + 0.41));
    g.add(K.mesh(K.box(w * 0.5, 0.03, 0.04, 0.008), K.toon(0x343a40, { metalness: 0.6, roughness: 0.4 }), 0, by + 0.3, d / 2 + 0.41));
    const fb = new THREE.Group();
    for (let i = 0; i < 6; i++) fb.add(K.mesh(K.sph(0.05, 6, 4), K.toon([0xff8fa3, 0xffd43b, 0xffffff][i % 3]), -w * 0.2 + i * w * 0.08, by + 0.36, d / 2 + 0.43));
    g.add(fb);
  }
  if (spec.towers) {
    for (const sx of spec.towers) {
      const tg = new THREE.Group();
      const th = topY + 0.7;
      tg.add(K.mesh(K.cyl(0.42, 0.46, th, 8), K.toon(W.col), 0, th / 2, 0));
      for (let i = 0; i < 4; i++) {
        const a = (i / 4) * TAU + 0.4;
        const wu = windowUnit(K, reg, 0.18, 0.28, trim, null, sharedGlass);
        wu.position.set(Math.sin(a) * 0.44, th - 0.45, Math.cos(a) * 0.44);
        wu.rotation.y = a;
        tg.add(wu);
      }
      tg.add(K.mesh(K.cone(0.56, 1.1, 8), rc, 0, th + 0.55, 0));
      tg.add(K.mesh(K.sph(0.07, 6, 4), K.toon(0xffd43b, { metalness: 0.9, roughness: 0.25 }), 0, th + 1.15, 0));
      tg.add(K.mesh(K.cyl(0.012, 0.012, 0.3, 4), K.toon(0xffd43b, { metalness: 0.9, roughness: 0.25 }), 0, th + 1.3, 0));
      tg.position.set(sx * (w / 2 + 0.25), 0, d * 0.1);
      g.add(tg);
    }
  }
  // 屋顶瓦片纹路
  if (roof !== 'hip') {
    const rh = roof === 'thatch' ? 0.85 : 0.75;
    const RW = (w + 0.34) / 2;
    const ang = Math.atan2(rh, RW);
    const tileM = K.toon(lerpHex(roofCol, roof === 'thatch' ? 0x7a5a20 : 0x000000, 0.16), { noBrush: true });
    for (let k = 1; k <= 4; k++) {
      const u = k / 5;
      for (const sx of [-1, 1]) {
        g.add(K.mesh(K.box(0.03, 0.022, d + 0.32, 0.006), tileM, sx * RW * (1 - u) + sx * 0.012, topY + rh * u + 0.012, 0, { r: [0, 0, -sx * ang], shadow: false }));
      }
    }
  } else {
    const tileM = K.toon(lerpHex(roofCol, 0x000000, 0.16), { noBrush: true });
    for (let k = 1; k <= 3; k++) g.add(K.mesh(K.box(w * (1 - k * 0.24) + 0.2, 0.025, d * (1 - k * 0.24) + 0.2, 0.01), tileM, 0, topY + k * 0.22, 0, { shadow: false }));
  }
  // 门口壁灯 + 花盆
  const lampM = K.toon(0xfff3bf, { emissive: 0xffd08a, emissiveIntensity: 0, noBrush: true }).clone();
  reg.night(lampM, 0.04, 2.0);
  g.add(K.mesh(K.box(0.05, 0.08, 0.05, 0.01), K.toon(0x343a40), dx - 0.32, 0.86, d / 2 + 0.04));
  g.add(K.mesh(K.box(0.09, 0.12, 0.09, 0.02), lampM, dx - 0.32, 0.76, d / 2 + 0.07, { shadow: false }));
  const pot = K.toon(0xd9825b);
  for (const sx of [-1, 1]) {
    const px = dx + sx * 0.36;
    g.add(K.mesh(K.cyl(0.09, 0.07, 0.14, 8), pot, px, 0.23, d / 2 + 0.3));
    g.add(K.mesh(K.sph(0.1, 7, 5), K.toon(0x5fa855), px, 0.36, d / 2 + 0.3));
    for (let k = 0; k < 3; k++) g.add(K.mesh(K.sph(0.032, 5, 3), K.toon([0xff9fb8, 0xffe680, 0xffffff][k]), px + (k - 1) * 0.05, 0.43, d / 2 + 0.35 + (k % 2) * 0.02, { shadow: false }));
  }
  // 常春藤
  if (spec.ivy) {
    const ivyA = K.toon(0x5c9e57);
    const ivyB = K.toon(0x4a8c4a);
    for (let k = 0; k < 26; k++) {
      const side = k % 2 ? 1 : -1;
      const yy = 0.25 + rand(k * 3.1) * (topY - 0.35);
      g.add(K.mesh(K.sph(0.07 + rand(k) * 0.04, 6, 4), k % 3 ? ivyA : ivyB, side * (w / 2 - 0.05 + rand(k * 2) * 0.06), yy, d / 2 + 0.03, { s: [1, 1, 0.45], shadow: false }));
    }
  }
  // 花箱
  const fbx = new THREE.Group();
  fbx.add(K.mesh(K.box(0.5, 0.1, 0.12, 0.02), K.toon(0xa8774c), 0, 0, 0));
  for (let i = 0; i < 5; i++) fbx.add(K.mesh(K.sph(0.04, 6, 4), K.toon([0xff8fa3, 0xffd43b, 0xb197fc][i % 3]), -0.2 + i * 0.1, 0.07, 0.02));
  fbx.position.set(dx + 0.55, 0.42, d / 2 + 0.08);
  g.add(fbx);
  g.add(K.contactShadow(Math.max(w, d) * 0.85, 0.3));
  g.userData.anim = (t) => anims.forEach(fn => fn(t));
  return g;
}

const HOUSE_SPECS = [
  { w: 1.5, d: 1.2, floors: 1, wall: 'plaster', roof: 'thatch', roofCol: 0xe8c66e, trim: 0xf8f0e3, windows: 2, doorX: 0.3, shutter: 0x9bbf7a },
  { w: 1.9, d: 1.35, floors: 1, wall: 'wood', roof: 'gable', roofCol: 0x86a866, trim: 0xffffff, porch: true, doorX: 0, shutter: 0x7fb0d6 },
  { w: 2.0, d: 1.45, floors: 1, wall: 'brick', roof: 'gable', roofCol: 0xc0624a, trim: 0xfff4e0, dormer: true, porch: true, doorX: 0.35, chimneyCol: 0x9a4a38, shutter: 0x6f9a7a, ivy: true },
  { w: 2.2, d: 1.5, floors: 2, wall: 'plaster', roof: 'hip', roofCol: 0x6f8fae, trim: 0xffffff, balcony: true, doorX: 0, shutter: 0xa9c4d8, ivy: true },
  { w: 2.5, d: 1.6, floors: 2, wall: 'stone', roof: 'hip', roofCol: 0x5f6f9c, trim: 0xffffff, balcony: true, towers: [-1, 1], doorX: 0, doorCol: 0x7a3f3f, ivy: true },
];

// ---------------------------------------------------------------- 围栏
const FENCE_LINES = [
  [[-5.35, -4.35], [5.35, -4.35]],
  [[-5.35, -4.35], [-5.35, 3.55]],
  [[5.35, -4.35], [5.35, 3.55]],
];

export function buildFence(K, tier, sx = 1, sz = 1) {
  const g = new THREE.Group();
  const anims = [];
  for (const [[bx1, bz1], [bx2, bz2]] of FENCE_LINES) {
    const x1 = bx1 * sx, z1 = bz1 * sz, x2 = bx2 * sx, z2 = bz2 * sz;
    const len = Math.hypot(x2 - x1, z2 - z1);
    const ang = Math.atan2(x2 - x1, z2 - z1);
    const mx = (x1 + x2) / 2;
    const mz = (z1 + z2) / 2;
    const seg = new THREE.Group();
    seg.position.set(mx, 0, mz);
    seg.rotation.y = ang;
    g.add(seg);
    const at = (u) => (u - 0.5) * len;
    if (tier === 0) {
      const wood = K.toon(0x8a6a48);
      const n = Math.round(len / 1.2);
      for (let i = 0; i <= n; i++) seg.add(K.mesh(K.cyl(0.05, 0.06, 0.5 + rand(i + len) * 0.15, 5), wood, 0, 0.27, at(i / n), { r: [rand(i) * 0.1 - 0.05, 0, rand(i * 3) * 0.1 - 0.05] }));
      seg.add(K.mesh(K.cyl(0.012, 0.012, len, 4), K.toon(0xd9c39a), 0, 0.38, 0, { r: [Math.PI / 2, 0, 0] }));
    } else if (tier === 1) {
      const white = K.toon(0xf8f4ec);
      const n = Math.round(len / 0.22);
      for (let i = 0; i <= n; i++) {
        seg.add(K.mesh(K.box(0.07, 0.48, 0.03, 0.01), white, 0, 0.24, at(i / n)));
        seg.add(K.mesh(K.cone(0.05, 0.08, 4), white, 0, 0.52, at(i / n)));
      }
      for (const y of [0.14, 0.36]) seg.add(K.mesh(K.box(0.03, 0.05, len, 0.01), white, -0.03, y, 0));
    } else if (tier === 2) {
      seg.add(K.mesh(K.box(0.26, 0.24, len, 0.04), K.toon(0xbdb4a3), 0, 0.12, 0));
      const wood = K.toon(0xa8774c);
      const n = Math.round(len / 1.1);
      for (let i = 0; i <= n; i++) seg.add(K.mesh(K.box(0.1, 0.42, 0.1, 0.02), wood, 0, 0.42, at(i / n)));
      for (const y of [0.42, 0.58]) seg.add(K.mesh(K.box(0.05, 0.06, len, 0.015), wood, 0, y, 0));
    } else if (tier === 3) {
      seg.add(K.mesh(K.box(0.3, 0.56, len, 0.05), K.toon(0xe0d6c2), 0, 0.28, 0));
      seg.add(K.mesh(K.box(0.36, 0.06, len, 0.02), K.toon(0xc9bfac), 0, 0.59, 0));
      const n = Math.round(len / 1.6);
      for (let i = 0; i <= n; i++) {
        seg.add(K.mesh(K.box(0.42, 0.76, 0.42, 0.04), K.toon(0xd2c7b2), 0, 0.38, at(i / n)));
        seg.add(K.mesh(K.cone(0.28, 0.2, 4), K.toon(0x7a8a9c), 0, 0.86, at(i / n), { r: [0, Math.PI / 4, 0] }));
      }
      const hedge = K.toon(0x3f8c42);
      for (let i = 0; i < n * 3; i++) seg.add(K.mesh(K.sph(0.2, 7, 5), hedge, 0.3, 0.22, at((i + 0.5) / (n * 3))));
    } else {
      const iron = K.toon(0x2b2f36, { metalness: 0.7, roughness: 0.35 });
      const gold = K.toon(0xffc94d, { metalness: 0.9, roughness: 0.25 });
      seg.add(K.mesh(K.box(0.28, 0.2, len, 0.04), K.toon(0xe9e2d4), 0, 0.1, 0));
      const n = Math.round(len / 0.16);
      for (let i = 0; i <= n; i++) {
        seg.add(K.mesh(K.cyl(0.012, 0.012, 0.62, 4), iron, 0, 0.5, at(i / n)));
        seg.add(K.mesh(K.cone(0.025, 0.06, 4), gold, 0, 0.84, at(i / n)));
      }
      for (const y of [0.3, 0.72]) seg.add(K.mesh(K.box(0.03, 0.03, len, 0.008), iron, 0, y, 0));
      const np = Math.round(len / 2.2);
      for (let i = 0; i <= np; i++) {
        seg.add(K.mesh(K.box(0.36, 1.0, 0.36, 0.04), K.toon(0xe9e2d4), 0, 0.5, at(i / np)));
        seg.add(K.mesh(K.sph(0.1, 6, 4), gold, 0, 1.08, at(i / np)));
      }
    }
  }
  g.userData.anim = (t) => anims.forEach(fn => fn(t));
  return g;
}

// ---------------------------------------------------------------- 小路
const PATH_PTS = [[-3.35, -1.85], [-3.2, -1.25], [-3.05, -0.65], [-2.98, 0.0], [-2.98, 0.65], [-2.95, 1.3], [-2.88, 1.95], [-2.7, 2.55], [-2.3, 3.05], [-1.65, 3.3], [-0.95, 3.4], [-0.2, 3.45], [0.6, 3.45]];
export function buildPath(K, tier, sx = 1, sz = 1) {
  const g = new THREE.Group();
  const pts = PATH_PTS.map(([x, z]) => [x * sx, z * sz]);
  if (tier === 0) {
    const dirt = K.toon(0xb08a5e);
    pts.forEach(([x, z], i) => g.add(K.mesh(K.sph(0.5, 8, 4), dirt, x, 0.0, z, { s: [0.55, 0.03, 0.45], r: [0, rand(i) * 3, 0] })));
  } else if (tier === 1) {
    const st = [K.toon(0xd9d2c5), K.toon(0xc9c0b0)];
    pts.forEach(([x, z], i) => g.add(K.mesh(K.sph(0.5, 7, 4), st[i % 2], x + (rand(i) - 0.5) * 0.08, 0.01, z, { s: [0.42, 0.07, 0.34], r: [0, rand(i * 3) * 3, 0] })));
  } else {
    const paver = [K.toon(tier >= 4 ? 0xf1ece2 : 0xd6cdbd), K.toon(tier >= 4 ? 0xe2d9c8 : 0xc4b9a6)];
    for (let i = 0; i < pts.length - 1; i++) {
      const [x1, z1] = pts[i];
      const [x2, z2] = pts[i + 1];
      const len = Math.hypot(x2 - x1, z2 - z1);
      const a = Math.atan2(x2 - x1, z2 - z1);
      for (let k = 0; k < 3; k++) {
        const u = (k + 0.5) / 3;
        g.add(K.mesh(K.box(0.62, 0.05, len / 3 - 0.03, 0.015), paver[(i + k) % 2], x1 + (x2 - x1) * u, 0.025, z1 + (z2 - z1) * u, { r: [0, a, 0] }));
      }
      if (tier >= 3) for (const s of [-1, 1]) g.add(K.mesh(K.box(0.06, 0.08, len, 0.015), K.toon(0xa8a092), (x1 + x2) / 2 + Math.cos(a) * s * 0.34, 0.04, (z1 + z2) / 2 - Math.sin(a) * s * 0.34, { r: [0, a, 0] }));
    }
  }
  return g;
}

// ---------------------------------------------------------------- 灯串（4 色共享材质 + 静态合批）
function stringLights(K, reg, from, to, n = 14) {
  const g = new THREE.Group();
  const cols = [0xfff3bf, 0xffc9de, 0xc5f6fa, 0xffe066];
  const bulbMats = cols.map(c => {
    const m = K.toon(c, { emissive: c, emissiveIntensity: 0, noBrush: true }).clone();
    reg.night(m, 0.05, 2.4);
    return m;
  });
  const wire = K.toon(0x343a40);
  const a = new THREE.Vector3(...from);
  const b = new THREE.Vector3(...to);
  for (let i = 0; i <= n; i++) {
    const u = i / n;
    const p = a.clone().lerp(b, u);
    p.y -= Math.sin(u * Math.PI) * 0.35;
    g.add(K.mesh(K.sph(0.045, 6, 4), bulbMats[i % 4], p.x, p.y, p.z, { shadow: false }));
    if (i < n) {
      const q = a.clone().lerp(b, (i + 0.5) / n);
      q.y -= Math.sin(((i + 0.5) / n) * Math.PI) * 0.35;
      g.add(K.mesh(K.box(0.01, 0.01, a.distanceTo(b) / n, 0.003), wire, q.x, q.y + 0.03, q.z, { r: [0, Math.atan2(b.x - a.x, b.z - a.z), 0], shadow: false }));
    }
  }
  return g;
}

// ---------------------------------------------------------------- 小摆件
function bench(K) {
  const g = new THREE.Group();
  const wood = K.toon(0xa8774c);
  const iron = K.toon(0x343a40, { metalness: 0.6, roughness: 0.4 });
  for (let i = 0; i < 3; i++) g.add(K.mesh(K.box(0.9, 0.04, 0.08, 0.01), wood, 0, 0.32, -0.1 + i * 0.1));
  for (let i = 0; i < 2; i++) g.add(K.mesh(K.box(0.9, 0.08, 0.03, 0.01), wood, 0, 0.5 + i * 0.12, -0.17));
  for (const x of [-0.38, 0.38]) g.add(K.mesh(K.box(0.04, 0.6, 0.3, 0.01), iron, x, 0.3, -0.05));
  return g;
}
function well(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.cyl(0.36, 0.38, 0.42, 10), K.toon(0xbdb4a3), 0, 0.21, 0));
  g.add(K.mesh(K.cyl(0.29, 0.29, 0.05, 10), K.toon(0x3b6e8f, { roughness: 0.2, noBrush: true }), 0, 0.38, 0));
  for (const x of [-0.32, 0.32]) g.add(K.mesh(K.box(0.06, 0.8, 0.06, 0.01), K.toon(0x8a5a3b), x, 0.62, 0));
  g.add(K.mesh(prism(K, 0.9, 0.3, 0.6), K.toon(0xb5452f), 0, 1.0, 0));
  g.add(K.mesh(K.cyl(0.04, 0.04, 0.6, 6), K.toon(0x8a5a3b), 0, 0.82, 0, { r: [0, 0, Math.PI / 2] }));
  g.add(K.mesh(K.cyl(0.07, 0.06, 0.1, 8), K.toon(0x8a6a48), 0, 0.62, 0));
  return g;
}
function arch(K) {
  const g = new THREE.Group();
  const white = K.toon(0xf8f4ec);
  for (const x of [-0.42, 0.42]) g.add(K.mesh(K.box(0.06, 1.05, 0.06, 0.01), white, x, 0.52, 0));
  g.add(K.mesh(K.tor(0.42, 0.03, 12, Math.PI), white, 0, 1.05, 0));
  const leaf = K.toon(0x3f8c42);
  const rose = [K.toon(0xff6b8a), K.toon(0xffffff), K.toon(0xffd43b)];
  for (let i = 0; i < 16; i++) {
    const a = (i / 15) * Math.PI;
    g.add(K.mesh(K.sph(0.08, 6, 4), leaf, Math.cos(a) * 0.42, 1.05 + Math.sin(a) * 0.42, 0));
    if (i % 2) g.add(K.mesh(K.sph(0.045, 6, 4), rose[i % 3], Math.cos(a) * 0.44, 1.07 + Math.sin(a) * 0.44, 0.05));
  }
  for (let i = 0; i < 6; i++) for (const x of [-0.42, 0.42]) g.add(K.mesh(K.sph(0.07, 6, 4), leaf, x + (i % 2 ? 0.04 : -0.04), 0.2 + i * 0.15, 0.03));
  return g;
}
function gazebo(K, reg) {
  const g = new THREE.Group();
  const white = K.toon(0xf8f4ec);
  g.add(K.mesh(K.cyl(0.95, 1.0, 0.14, 8), K.toon(0xe9e2d4), 0, 0.07, 0));
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    g.add(K.mesh(K.cyl(0.04, 0.05, 1.2, 6), white, Math.cos(a) * 0.85, 0.74, Math.sin(a) * 0.85));
  }
  g.add(K.mesh(K.cone(1.15, 0.7, 8), K.toon(0x3f4f7a), 0, 1.68, 0));
  g.add(K.mesh(K.sph(0.08, 6, 4), K.toon(0xffd43b, { metalness: 0.9, roughness: 0.25 }), 0, 2.08, 0));
  const lamp = K.toon(0xfff3bf, { emissive: 0xffd8a8, emissiveIntensity: 0, noBrush: true }).clone();
  reg.night(lamp, 0.05, 2.2);
  g.add(K.mesh(K.sph(0.1, 8, 6), lamp, 0, 1.2, 0, { shadow: false }));
  g.add(bench(K).translateZ(0.3));
  g.add(K.contactShadow(1.1, 0.25));
  return g;
}
function statue(K) {
  const g = new THREE.Group();
  const gold = K.toon(0xffc94d, { metalness: 0.95, roughness: 0.22 });
  g.add(K.mesh(K.box(0.5, 0.5, 0.5, 0.04), K.toon(0xe9e2d4), 0, 0.25, 0));
  g.add(K.mesh(K.box(0.58, 0.06, 0.58, 0.02), K.toon(0xd2c7b2), 0, 0.53, 0));
  g.add(K.mesh(K.sph(0.2, 8, 6), gold, 0, 0.75, 0, { s: [1, 0.85, 1.2] }));
  g.add(K.mesh(K.sph(0.17, 8, 6), gold, 0, 1.0, 0.12));
  for (const s of [-1, 1]) g.add(K.mesh(K.cone(0.06, 0.12, 4), gold, s * 0.09, 1.18, 0.1, { r: [0, 0, -s * 0.25] }));
  return g;
}
function mailbox(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(0.06, 0.7, 0.06, 0.01), K.toon(0x8a5a3b), 0, 0.35, 0));
  g.add(K.mesh(K.caps(0.11, 0.22, 8), K.toon(0x4dabf7), 0, 0.78, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.box(0.02, 0.12, 0.08, 0.005), K.toon(0xfa5252), 0.12, 0.86, -0.05));
  return g;
}
function bridgePond(K) {
  const g = buildPond(K);
  const wood = K.toon(0xa8774c);
  const b = new THREE.Group();
  for (let i = 0; i < 9; i++) {
    const u = i / 8;
    b.add(K.mesh(K.box(0.18, 0.05, 0.5, 0.01), wood, -0.75 + u * 1.5, 0.08 + Math.sin(u * Math.PI) * 0.22, 0));
  }
  for (const z of [-0.24, 0.24]) b.add(K.mesh(K.tor(0.75, 0.02, 12, Math.PI), K.toon(0xf8f4ec), 0, 0.02, z, { s: [1, 0.42, 1] }));
  b.rotation.y = 0.5;
  g.add(b);
  return g;
}

// ---------------------------------------------------------------- 装配
// 位置都在农场平地内，单套坐标；扩建大浮岛（5×5）时外围坐标按 (EXPAND_SX, EXPAND_SZ) 等比外扩
export function buildEstate(K, reg, tier, decor = {}, { expanded = false, dim = 4 } = {}) {
  const sx = expanded ? EXPAND_SX : 1;
  const sz = expanded ? EXPAND_SZ : 1;
  const g = new THREE.Group();
  const staticBatch = new THREE.Group();
  g.add(staticBatch);
  const anim = [];
  const bill = [];
  const lamps = [];
  const add = (o, x, z, ry = 0, s = 1, bake = false) => {
    o.position.set(x, o.position.y, z);
    o.rotation.y = ry;
    if (s !== 1) o.scale.multiplyScalar(s);
    (bake ? staticBatch : g).add(o);
    if (o.userData.anim) anim.push(o.userData.anim);
    if (o.userData.billboards) bill.push(...o.userData.billboards);
    return o;
  };
  const addS = (o, x, z, ry = 0, s = 1) => add(o, x * sx, z * sz, ry, s, !o.userData.anim);
  const hs = HOUSE_SPECS[tier];
  // 房子只有透明烟雾球参与动画，不透明墙瓦窗框安全合批
  add(buildHouse(K, reg, hs), (tier >= 4 ? -3.55 : -3.7) * sx, (tier >= 3 ? -3.05 : -2.85) * sz, 0.5, 1, true);
  // 原木栅栏 / 石板小路：3D 里提前启用下一档围栏/小路样式；满档（Lv.31+）额外点缀花藤/金边
  const fenceTier = decor.fence_wood ? Math.min(4, tier + 1) : tier;
  const pathTier = decor.path_stone ? Math.min(4, tier + 1) : tier;
  add(buildFence(K, fenceTier, sx, sz), 0, 0, 0, 1, true);
  add(buildPath(K, pathTier, sx, sz), 0, 0, 0, 1, true);
  if (decor.fence_wood && tier >= 4) {
    const vineM = K.toon(0x52a854);
    const flCols = [0xff8fa3, 0xffe066, 0xffffff, 0xc7a4ff];
    const garlands = new THREE.Group();
    const nG = expanded ? 20 : 16;
    for (let i = 0; i < nG; i++) {
      const x = (-4.8 + (i / (nG - 1)) * 9.6) * sx;
      garlands.add(K.mesh(K.sph(0.085, 7, 5), vineM, x, 0.78 + Math.sin(i * 1.4) * 0.06, -4.28 * sz));
      if (i % 2 === 0) garlands.add(K.mesh(K.sph(0.05, 6, 4), K.toon(flCols[(i / 2) % 4]), x, 0.84, -4.24 * sz, { shadow: false }));
    }
    add(garlands, 0, 0, 0, 1, true);
  }
  if (decor.path_stone && tier >= 4) {
    const goldEdge = K.toon(0xffcf52, { roughness: 0.32 });
    const trim = new THREE.Group();
    for (let i = 0; i < PATH_PTS.length; i += 2) {
      const [px, pz] = PATH_PTS[i];
      trim.add(K.mesh(K.sph(0.055, 6, 4), goldEdge, px * sx + 0.36, 0.05, pz * sz, { s: [1, 0.65, 1] }));
      trim.add(K.mesh(K.sph(0.055, 6, 4), goldEdge, px * sx - 0.36, 0.05, pz * sz, { s: [1, 0.65, 1] }));
    }
    add(trim, 0, 0, 0, 1, true);
  }
  const sign = add(buildSign(K), -2.55 * sx, 3.8 * sz, 0.62, 1, false);
  addS(buildPetHouse(K), 3.85, -0.85, -0.64);
  // 树木与花丛：低档更野，高档修剪整齐
  addS(buildTree(K, 1, 1, 0xff6b6b), 4.55, -3.35);
  addS(buildTree(K, 0.8, 2), -4.9, -3.9);
  addS(buildTree(K, 0.72, 3, 0xffa94d), 4.85, 3.0);
  addS(buildBush(K, 1, 0xff8fa3), 2.35, 4.45);
  addS(buildBush(K, 2, 0xffd43b), 3.75, 4.1, 0.4);
  if (tier === 0) {
    addS(buildHaystack(K), 2.1, -3.25, 0.3);
    const stump = new THREE.Group();
    stump.add(K.mesh(K.cyl(0.18, 0.22, 0.22, 7), K.toon(0x8a6a48), 0, 0.11, 0));
    stump.add(K.mesh(K.cyl(0.17, 0.17, 0.02, 7), K.toon(0xd9b98a), 0, 0.23, 0));
    addS(stump, -4.6, 1.6);
    addS(buildScarecrow(K), -3.7, 1.0, 0.6, 0.9);
  }
  if (tier >= 1 && tier < 4) addS(buildPond(K), -4.15, 2.95);
  if (tier >= 1) {
    addS(mailbox(K), -2.1, 4.25, 0.4);
    // 干草堆随档位智能挪位，避免与水井 / 凉亭 / 旋转木马重叠穿模
    if (tier === 1) addS(buildHaystack(K), 2.1, -3.25, 0.3);
    else addS(buildHaystack(K), 4.88, -2.72, -0.45, 0.78);
  }
  if (tier >= 2) {
    addS(arch(K), -2.97, -0.3, 0);   // 跨在通往房子的小路上，不挡菜地
    // 水井在 Lv.31+ 避开凉亭与摩天轮位置，绝不重叠
    addS(well(K), tier >= 4 ? 0.48 : 2.15, tier >= 4 ? -3.08 : -3.3, 0.3);
    // 院子长椅挪到池塘旁小路边，彻底避开花园水车 (-4.85, 0.55)
    addS(bench(K), -3.85, 1.62, Math.PI / 2 + 0.15);
  }
  if (tier >= 3) {
    addS(buildFountain(K, reg), -1.45, -3.3, 0, 0.85);
    staticBatch.add(stringLights(K, reg, [-5.3 * sx, 1.05, -4.3 * sz], [5.3 * sx, 1.05, -4.3 * sz], 22));
    addS(buildBush(K, 4, 0xffffff), -0.4, 4.45, -0.2);
  }
  if (tier >= 4) {
    addS(bridgePond(K), -4.15, 2.95);
    addS(gazebo(K, reg), 2.35, -3.45, 0, 0.9);
    addS(statue(K), 0.7, 4.55, 0.6);
    staticBatch.add(stringLights(K, reg, [-5.3 * sx, 1.1, -4.3 * sz], [-5.3 * sx, 1.1, 3.4 * sz], 18));
    staticBatch.add(stringLights(K, reg, [5.3 * sx, 1.1, -4.3 * sz], [5.3 * sx, 1.1, 3.4 * sz], 18));
  }
  // 路灯：数量随等级增加；只有前 4 盏带真实点光源（照亮周围），其余只发光，控制性能
  const lampSpots = [[-3.55, -1.5], [-2.95, 3.35], [3.05, 3.2], [-2.9, 0.6], [3.2, -2.3], [-5.0, -1.8], [0.2, -3.6], [4.8, 1.2]];
  const nLamps = [0, 2, 4, 6, 8][tier];
  for (let i = 0; i < nLamps; i++) {
    const L = addS(buildLantern(K, reg, { light: i < 4 }), lampSpots[i][0], lampSpots[i][1]);
    lamps.push(L);
  }
  // 商店装饰 → 全部按件独立摆放（26 件全开互不重叠、全等级可见、零真光源）
  if (decor.fountain) {
    if (tier < 3) addS(buildFountain(K, reg), -1.45, -3.3, 0, 0.8);
    else addS(buildFountain(K, reg), -3.82, 0.62, 0, 0.56);   // Lv.21+ 挪到左院草坪（水车与小路之间），彻底避开右后凉亭
  }
  if (decor.gold_mill) addS(buildGoldMill(K, reg), 1.25, -3.72, 0.32, 0.78);
  if (decor.star_house) addS(buildStarHouse(K, reg), 4.52, 1.25, -0.5, 0.58);
  if (decor.cottage) addS(buildCottage(K, reg, { thatch: false }), 4.68, 0.05, -0.45, 0.48);
  if (decor.waterwheel) addS(buildWaterwheel(K), -4.85, 0.55, 0.66);
  if (decor.scarecrow) addS(buildScarecrow(K), 3.08, 1.05, -0.45, 0.78);

  // 4.4.6 新增 13 件软陶可见装饰（紧贴田边的彩旗和萤火罐随 4×4 / 5×5 自适应宽度）
  const fh = fieldHalf(dim);
  if (decor.bunting) {
    if (dim >= 5) add(buildBunting(K, reg, fh + 0.08), 0, 0.3 - fh - 0.36, 0, 1);
    else add(buildBunting(K, reg), 0, -2.42, 0, 1);
  }
  if (decor.firefly_jars) {
    if (dim >= 5) add(buildFireflyJars(K, reg, fh + 0.42, 0.3 - fh - 0.32, 0.3 + fh + 0.32), 0, 0, 0, 1);
    else add(buildFireflyJars(K, reg), 0, 0, 0, 1);
  }
  if (decor.pinwheel_bed) addS(buildPinwheelBed(K), -1.35, 3.82, 0.22, 0.9);
  if (decor.mushroom_lamps) addS(buildMushroomLamps(K, reg), 2.65, 3.12, -0.25, 0.92);
  if (decor.lucky_cat) addS(buildLuckyCat(K), -0.18, 3.62, 0.28, 0.9);
  if (decor.sakura_tea) addS(buildSakuraTea(K), 3.55, 2.22, -0.35, 0.84);
  if (decor.onsen_pool) addS(buildOnsenPool(K, reg), -4.72, -0.78, 0.3, 0.92);
  if (decor.carousel) addS(buildCarousel(K, reg), 3.95, -2.05, -0.2, 0.78);
  if (decor.beehive) addS(buildBeehive(K), -3.78, 3.88, 0.42, 0.95);
  if (decor.camp_tent) addS(buildCampTent(K, reg), 1.38, 3.55, -0.35, 0.82);
  if (decor.hot_balloon) {
    const hb = buildHotBalloon(K, reg);
    hb.position.y = 1.35;
    addS(hb, 3.55, -4.65, -0.35, 0.95);
  }
  if (decor.sky_lanterns) addS(buildSkyLanterns(K, reg), 2.2, -5.0, 0, 1.0);
  if (decor.ferris_wheel) addS(buildFerrisWheel(K, reg), -0.45, -4.08, 0.18, 0.88);

  // 4.5.0 / 4.5.1 新增高阶温馨特效装饰 + Lv.8 入门迷你泡泡机（全部零真光源）
  if (decor.mini_bubble) addS(buildBubbleMachine(K, reg), -2.25, 3.15, 0.35, 0.62);
  if (decor.sakura_tree) addS(buildSakuraTree(K, reg), 5.05, -1.55, -0.35, 0.9);
  if (decor.rainbow_arch) add(buildRainbowArch(K, reg, expanded ? 2.38 : 1.92), 0, expanded ? -3.28 : -2.62, 0, 1);
  if (decor.bubble_machine) addS(buildBubbleMachine(K, reg), 0.62, 3.72, -0.28, 0.9);
  if (decor.observatory) addS(buildObservatory(K, reg), -5.82, -0.25, 0.12, 0.92);
  if (decor.fairy_treehouse) addS(buildFairyTreehouse(K, reg), 5.05, -4.95, 2.25, 0.92);
  bakeStatic(staticBatch, 4);
  g.userData.anim = (t) => anim.forEach(fn => fn(t));
  g.userData.billboards = bill;
  g.userData.sign = sign;
  return g;
}
