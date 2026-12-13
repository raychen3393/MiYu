// 萌宠小农场 4.4 · 等级庄园与电影感周边环境
// 农场等级 1–40 分 5 档：房子本体、围栏、小路、路灯和摆件一步步变豪华；商店买的装饰作为额外摆件。
// 周边：低多边形起伏山丘、远山雪顶、外围树林与湖泊，配合远景雾气做出电影感纵深。
import * as THREE from 'three';
import { CAM_AZIMUTH, TAU, rand, lerpHex, bakeStatic } from './kit.js';
export { bakeStatic };
import {
  buildCottage,
  buildFountain, buildDeluxeFountain, buildGoldMill, buildStarHouse, buildWaterwheel,
  buildScarecrow, buildDeluxeScarecrow, buildPetHouse, buildSign, buildTree,
  buildBush, buildPond, buildLantern, buildHaystack, fieldHalf,
} from './props.js';
import { EXPAND_SX, EXPAND_SZ } from './island.js';
import {
  buildBunting, buildFireflyJars, buildPinwheelBed, buildMushroomLamps, buildLuckyCat,
  buildSakuraTea, buildOnsenPool, buildCarousel, buildBeehive, buildCampTent, buildMiniBubble,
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
export const FENCE_LINES = [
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
export const PATH_PTS = [[-3.35, -1.85], [-3.2, -1.25], [-3.05, -0.65], [-2.98, 0.0], [-2.98, 0.65], [-2.95, 1.3], [-2.88, 1.95], [-2.7, 2.55], [-2.3, 3.05], [-1.65, 3.3], [-0.95, 3.4], [-0.2, 3.45], [0.6, 3.45]];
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
// 4.6.4：长椅、水井、玫瑰拱门、金像、邮箱、路灯补上贴地柔影（K.contactShadow），不再像浮在草上
function bench(K, { shadow = true } = {}) {
  const g = new THREE.Group();
  const wood = K.toon(0xa8774c);
  const iron = K.toon(0x343a40, { metalness: 0.6, roughness: 0.4 });
  for (let i = 0; i < 3; i++) g.add(K.mesh(K.box(0.9, 0.04, 0.08, 0.01), wood, 0, 0.32, -0.1 + i * 0.1));
  for (let i = 0; i < 2; i++) g.add(K.mesh(K.box(0.9, 0.08, 0.03, 0.01), wood, 0, 0.5 + i * 0.12, -0.17));
  for (const x of [-0.38, 0.38]) g.add(K.mesh(K.box(0.04, 0.6, 0.3, 0.01), iron, x, 0.3, -0.05));
  if (shadow) g.add(K.contactShadow(0.56, 0.24));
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
  g.add(K.contactShadow(0.58, 0.28));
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
  for (const x of [-0.42, 0.42]) {
    const s = K.contactShadow(0.17, 0.26);
    s.position.x = x;
    g.add(s);
  }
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
  g.add(bench(K, { shadow: false }).translateZ(0.3));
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
  g.add(K.contactShadow(0.46, 0.28));
  return g;
}
function mailbox(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(0.06, 0.7, 0.06, 0.01), K.toon(0x8a5a3b), 0, 0.35, 0));
  g.add(K.mesh(K.caps(0.11, 0.22, 8), K.toon(0x4dabf7), 0, 0.78, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.box(0.02, 0.12, 0.08, 0.005), K.toon(0xfa5252), 0.12, 0.86, -0.05));
  g.add(K.contactShadow(0.2, 0.24));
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

// ---------------------------------------------------------------- 4.6.3 装饰单源默认兜底（供独立预览工作台使用；内嵌模式直接吃 Python farm_config.effective_decor_layout）
const DEG2RAD = Math.PI / 180;
const LAMP_SPOTS = [
  [-3.45, -1.30], [-3.15, 3.35], [2.88, 3.25], [-2.88, 0.62],
  [2.85, -1.25], [-5.02, -1.65], [1.35, -3.95], [5.05, 0.92],
];

const DEFAULT_DECOR_SPECS = {
  fence_wood:      { name: '原木栅栏',       x: 0,     z: 0,     rot: 0,   scale: 1.0,  r: 0,    movable: false, kind: 'upgrade',  grade: 1 },
  path_stone:      { name: '石板小路',       x: 0,     z: 0,     rot: 0,   scale: 1.0,  r: 0,    movable: false, kind: 'upgrade',  grade: 1 },
  bunting:         { name: '田园三角彩旗',   x: 0,     z: -2.22, rot: 0,   scale: 1.0,  r: 0.10, movable: false, kind: 'adaptive', grade: 1 },
  firefly_jars:    { name: '萤火玻璃罐灯',   x: 0,     z: 0,     rot: 0,   scale: 1.0,  r: 0.12, movable: false, kind: 'adaptive', grade: 2 },
  rainbow_arch:    { name: '彩虹云桥光拱',   x: 0,     z: -2.84, rot: 0,   scale: 1.0,  r: 0.36, movable: false, kind: 'adaptive', grade: 4 },
  hot_balloon:     { name: '田园热气球',     x: 3.55,  z: -4.75, y: 1.35, rot: 340, scale: 0.96, r: 0, movable: false, kind: 'sky', grade: 3 },
  sky_lanterns:    { name: '祈福孔明灯阵',   x: 1.65,  z: -5.05, y: 0,    rot: 0,   scale: 1.0,  r: 0, movable: false, kind: 'sky', grade: 3 },
  fairy_treehouse: { name: '浮空精灵树屋岛', x: 5.65,  z: -5.15, y: 0.65, rot: 129, scale: 0.96, r: 0, movable: false, kind: 'sky', grade: 4 },
  pinwheel_bed:    { name: '七彩小风车花圃', x: -0.92, z: 4.14,  rot: 6,   scale: 0.85, r: 0.34, movable: true,  kind: 'ground',   grade: 1 },
  scarecrow:       { name: '呆萌稻草人',     x: 3.22,  z: 1.05,  rot: 336, scale: 0.82, r: 0.36, movable: true,  kind: 'ground',   grade: 1 },
  beehive:         { name: '甜蜜小蜂箱',     x: -3.28, z: 4.45,  rot: 20,  scale: 0.95, r: 0.36, movable: true,  kind: 'ground',   grade: 1 },
  mini_bubble:     { name: '迷你泡泡机',     x: -3.02, z: 5.55,  rot: 17,  scale: 0.92, r: 0.34, movable: true,  kind: 'ground',   grade: 1 },
  cottage:         { name: '田园小屋',       x: 4.46,  z: 0.18,  rot: 334, scale: 0.48, r: 0.52, movable: true,  kind: 'ground',   grade: 1 },
  sakura_tea:      { name: '樱花野餐茶席',   x: 3.45,  z: 2.42,  rot: 343, scale: 0.84, r: 0.48, movable: true,  kind: 'ground',   grade: 2 },
  mushroom_lamps:  { name: '发光蘑菇小灯',   x: 2.28,  z: 3.68,  rot: 346, scale: 0.90, r: 0.38, movable: true,  kind: 'ground',   grade: 2 },
  waterwheel:      { name: '花园水车',       x: -4.62, z: 0.42,  rot: 38,  scale: 0.90, r: 0.44, movable: true,  kind: 'ground',   grade: 2 },
  camp_tent:       { name: '露营小帐篷',     x: 3.05,  z: 4.85,  rot: 340, scale: 0.85, r: 0.56, movable: true,  kind: 'ground',   grade: 2 },
  fountain:        { name: '喷泉花坛',       x: -0.52, z: 5.12,  rot: 0,   scale: 0.68, r: 0.54, movable: true,  kind: 'ground',   grade: 2 },
  lucky_cat:       { name: '招财猫摆件',     x: 0.55,  z: 4.25,  rot: 7,   scale: 0.92, r: 0.34, movable: true,  kind: 'ground',   grade: 2 },
  onsen_pool:      { name: '露天温泉石池',   x: -4.48, z: -0.92, rot: 16,  scale: 0.84, r: 0.56, movable: true,  kind: 'ground',   grade: 3 },
  gold_mill:       { name: '黄金风车',       x: 0.62,  z: -3.64, rot: 13,  scale: 0.72, r: 0.48, movable: true,  kind: 'ground',   grade: 3 },
  carousel:        { name: '旋转木马音乐盒', x: 3.15,  z: -2.28, rot: 347, scale: 0.74, r: 0.54, movable: true,  kind: 'ground',   grade: 3 },
  star_house:      { name: '星空温室',       x: 4.42,  z: 1.52,  rot: 332, scale: 0.62, r: 0.52, movable: true,  kind: 'ground',   grade: 3 },
  ferris_wheel:    { name: '迷你摩天轮',     x: -0.55, z: -3.65, rot: 6,   scale: 0.80, r: 0.48, movable: true,  kind: 'ground',   grade: 3 },
  sakura_tree:     { name: '千年樱花许愿树', x: 4.42,  z: -1.42, rot: 340, scale: 0.86, r: 0.60, movable: true,  kind: 'ground',   grade: 4 },
  bubble_machine:  { name: '复古泡泡花园机', x: 1.68,  z: 4.95,  rot: 349, scale: 0.96, r: 0.54, movable: true,  kind: 'ground',   grade: 4 },
  observatory:     { name: '星愿流星观测台', x: -4.25, z: 5.25,  rot: 16,  scale: 0.94, r: 0.62, movable: true,  kind: 'ground',   grade: 4 },
};

function defaultAdaptiveParams(did, expanded, dim) {
  const fh = fieldHalf(dim >= 5 ? 5 : 4);
  if (did === 'bunting') return { half: fh + 0.14, z: 0.3 - fh - 0.28 };
  if (did === 'rainbow_arch') return { span: expanded ? 2.52 : 1.98, z: expanded ? -3.44 : -2.84 };
  if (did === 'firefly_jars') return { span_x: fh + 0.30, z_back: 0.3 - fh + 0.28, z_front: 0.3 + fh - 0.24 };
  return {};
}

function defaultFixedLayout(tier, expanded, decor) {
  const sx = expanded ? EXPAND_SX : 1;
  const sz = expanded ? EXPAND_SZ : 1;
  const t = Math.max(0, Math.min(4, tier | 0));
  const out = [];
  const push = (id, kind, bx, bz, r, { rot = 0, scale = 1, extra = null } = {}) => {
    out.push({ id, kind, x: bx * sx, z: bz * sz, rot, scale, r, ...(extra || {}) });
  };
  const hr = [0.92, 1.05, 1.12, 1.22, 1.32][t];
  push('main_house', 'main_house', -3.82, t >= 3 ? -2.86 : -2.82, hr, { rot: 0.5 });
  push('sign', 'sign', -2.55, 3.92, 0.44, { rot: 0.62 });
  if (t >= 1) push('mailbox', 'mailbox', -1.85, 4.18, 0.22, { rot: 0.4 });
  push('pet_house', 'pet_house', 3.25, -0.15, 0.50, { rot: -0.64 });
  push('tree_ne', 'tree', 5.82, -2.65, 0.50, { extra: { seed: 1, treeScale: 1.0, fruit: 0xff6b6b } });
  push('tree_nw', 'tree', -5.85, -2.45, 0.48, { extra: { seed: 2, treeScale: 0.8 } });
  push('tree_se', 'tree', 5.82, 2.55, 0.48, { extra: { seed: 3, treeScale: 0.72, fruit: 0xffa94d } });
  push('bush_1', 'bush', 4.55, 4.85, 0.34, { extra: { seed: 1, flowers: 0xff8fa3 } });
  push('bush_2', 'bush', 5.45, 4.05, 0.34, { rot: 0.4, extra: { seed: 2, flowers: 0xffd43b } });
  if (t === 0) {
    push('haystack', 'haystack', 4.45, -2.72, 0.48, { rot: -0.45, scale: 0.78 });
    push('stump', 'stump', -4.48, 1.68, 0.25);
    if (!decor.scarecrow) push('free_scarecrow', 'free_scarecrow', -3.88, 0.85, 0.28, { rot: 0.6, scale: 0.9 });
  }
  if (t >= 1) {
    push('pond', t >= 4 ? 'bridge_pond' : 'pond', -4.25, 2.75, 0.80);
    push('haystack', 'haystack', 4.45, -2.72, 0.48, { rot: -0.45, scale: 0.78 });
  }
  if (t >= 2) {
    push('arch', 'arch', -2.97, -0.30, 0.44);
    push('well', 'well', 2.24, -3.70, 0.44, { rot: 0.3 });
    push('bench', 'bench', -3.90, 1.48, 0.40, { rot: Math.PI / 2 + 0.15 });
  }
  if (t >= 3) {
    if (!decor.fountain) push('free_fountain', 'free_fountain', -1.92, 5.18, 0.54, { scale: 0.74 });
    push('bush_3', 'bush', 2.38, 5.72, 0.32, { rot: -0.2, extra: { seed: 4, flowers: 0xffffff } });
  }
  if (t >= 4) {
    push('gazebo', 'gazebo', 3.45, -3.55, 0.62, { scale: 0.72 });
    push('statue', 'statue', 0.35, 5.78, 0.34, { rot: 0.6 });
  }
  const nLamps = [0, 2, 4, 6, 8][t];
  for (let i = 0; i < nLamps; i++) {
    push(`lamp_${i}`, 'lamp', LAMP_SPOTS[i][0], LAMP_SPOTS[i][1], 0.13, { extra: { withLight: i < 4 } });
  }
  return out;
}

function defaultDecorLayout(decor, expanded, dim) {
  const sx = expanded ? EXPAND_SX : 1;
  const sz = expanded ? EXPAND_SZ : 1;
  const out = [];
  for (const [id, sp] of Object.entries(DEFAULT_DECOR_SPECS)) {
    if (!decor[id]) continue;
    const row = {
      id, name: sp.name, kind: sp.kind, movable: sp.movable, grade: sp.grade, scale: sp.scale, r: sp.r,
    };
    if (sp.kind === 'ground') {
      row.bx = sp.x; row.bz = sp.z; row.x = sp.x * sx; row.z = sp.z * sz; row.deg = sp.rot;
      row.defBx = sp.x; row.defBz = sp.z; row.defDeg = sp.rot;
    } else if (sp.kind === 'sky') {
      row.x = sp.x * sx; row.z = sp.z * sz; row.y = sp.y || 0; row.deg = sp.rot;
    } else if (sp.kind === 'adaptive') {
      row.params = defaultAdaptiveParams(id, expanded, dim);
    }
    out.push(row);
  }
  return out;
}

const DECOR_BUILDERS = {
  fence_wood: null,
  path_stone: null,
  bunting: (K, reg, row, expanded, dim) => {
    const p = row.params || defaultAdaptiveParams('bunting', expanded, dim);
    const o = buildBunting(K, reg, p.half);
    return { o, x: 0, y: 0, z: p.z, ry: 0, s: 1 };
  },
  firefly_jars: (K, reg, row, expanded, dim) => {
    const p = row.params || defaultAdaptiveParams('firefly_jars', expanded, dim);
    const o = buildFireflyJars(K, reg, p.span_x, p.z_back, p.z_front);
    return { o, x: 0, y: 0, z: 0, ry: 0, s: 1 };
  },
  rainbow_arch: (K, reg, row, expanded, dim) => {
    const p = row.params || defaultAdaptiveParams('rainbow_arch', expanded, dim);
    const o = buildRainbowArch(K, reg, p.span);
    return { o, x: 0, y: 0, z: p.z, ry: 0, s: 1, span: p.span };
  },
  hot_balloon: (K, reg) => ({ o: buildHotBalloon(K, reg) }),
  sky_lanterns: (K, reg) => ({ o: buildSkyLanterns(K, reg) }),
  fairy_treehouse: (K, reg) => ({ o: buildFairyTreehouse(K, reg) }),
  pinwheel_bed: (K) => ({ o: buildPinwheelBed(K) }),
  scarecrow: (K, reg) => ({ o: buildDeluxeScarecrow(K, reg) }),
  beehive: (K) => ({ o: buildBeehive(K) }),
  mini_bubble: (K, reg) => ({ o: buildMiniBubble(K, reg) }),
  cottage: (K, reg) => ({ o: buildCottage(K, reg, { thatch: false }) }),
  sakura_tea: (K, reg) => ({ o: buildSakuraTea(K, reg) }),
  mushroom_lamps: (K, reg) => ({ o: buildMushroomLamps(K, reg) }),
  waterwheel: (K, reg) => ({ o: buildWaterwheel(K, reg) }),
  camp_tent: (K, reg) => ({ o: buildCampTent(K, reg) }),
  fountain: (K, reg) => ({ o: buildDeluxeFountain(K, reg) }),
  lucky_cat: (K, reg) => ({ o: buildLuckyCat(K, reg) }),
  onsen_pool: (K, reg) => ({ o: buildOnsenPool(K, reg) }),
  gold_mill: (K, reg) => ({ o: buildGoldMill(K, reg) }),
  carousel: (K, reg) => ({ o: buildCarousel(K, reg) }),
  star_house: (K, reg) => ({ o: buildStarHouse(K, reg) }),
  ferris_wheel: (K, reg) => ({ o: buildFerrisWheel(K, reg) }),
  sakura_tree: (K, reg) => ({ o: buildSakuraTree(K, reg) }),
  bubble_machine: (K, reg) => ({ o: buildBubbleMachine(K, reg) }),
  observatory: (K, reg) => ({ o: buildObservatory(K, reg) }),
};

// ---------------------------------------------------------------- 装配
// 4.6.3：所有固定物件与 27 件商店装饰均由单源布局数据（fixedLayout / decorLayout）直接摆放；
// 装修模式下可拖摆件不进入 staticBatch，支持 30 FPS 丝滑拖拽、旋转与红绿占地圈实时校验。
export function buildEstate(K, reg, tier, decor = {}, {
  expanded = false, dim = 4, decorLayout = null, fixedLayout = null, editMode = false,
} = {}) {
  const sx = expanded ? EXPAND_SX : 1;
  const sz = expanded ? EXPAND_SZ : 1;
  const g = new THREE.Group();
  const staticBatch = new THREE.Group();
  g.add(staticBatch);
  const anim = [];
  const bill = [];
  const lamps = [];
  const decorEntries = new Map();
  const decorHitboxes = [];
  const wonderEntries = new Map();
  const wonderHitboxes = [];
  const hitMat = new THREE.MeshBasicMaterial({ visible: false });
  hitMat.userData.outlineParameters = { visible: false };

  const add = (o, x, z, ry = 0, s = 1, bake = false, y = null) => {
    o.position.set(x, y != null ? y : o.position.y, z);
    o.rotation.y = ry;
    if (s !== 1) o.scale.multiplyScalar(s);
    (bake ? staticBatch : g).add(o);
    if (o.userData.anim) anim.push(o.userData.anim);
    if (o.userData.billboards) bill.push(...o.userData.billboards);
    return o;
  };

  // 围栏与小路（含原木栅栏 / 石板小路提前升档与满档花藤金边）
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
  if (tier >= 3) {
    staticBatch.add(stringLights(K, reg, [-5.3 * sx, 1.05, -4.3 * sz], [5.3 * sx, 1.05, -4.3 * sz], 22));
  }
  if (tier >= 4) {
    staticBatch.add(stringLights(K, reg, [-5.3 * sx, 1.1, -4.3 * sz], [-5.3 * sx, 1.1, 3.4 * sz], 18));
    staticBatch.add(stringLights(K, reg, [5.3 * sx, 1.1, -4.3 * sz], [5.3 * sx, 1.1, 3.4 * sz], 18));
  }

  // 庄园各档固定物件（单源 fixedLayout；商店版豪华喷泉 / 稻草人摆出时自动隐藏免费素款）
  const fList = Array.isArray(fixedLayout) && fixedLayout.length ? fixedLayout : defaultFixedLayout(tier, expanded, decor);
  let sign = null;
  let petHousePos = new THREE.Vector3(3.25 * sx, 0, -0.15 * sz);
  for (const fo of fList) {
    const kind = fo.kind;
    let obj = null;
    let bake = true;
    if (kind === 'main_house') {
      obj = buildHouse(K, reg, HOUSE_SPECS[tier]);
      bake = true;
    } else if (kind === 'sign') {
      obj = buildSign(K);
      bake = false;
      sign = obj;
    } else if (kind === 'mailbox') {
      obj = mailbox(K);
    } else if (kind === 'pet_house') {
      obj = buildPetHouse(K);
      petHousePos = new THREE.Vector3(fo.x, 0, fo.z);
    } else if (kind === 'tree') {
      obj = buildTree(K, fo.treeScale ?? 1, fo.seed ?? 1, fo.fruit ?? null);
    } else if (kind === 'bush') {
      obj = buildBush(K, fo.seed ?? 1, fo.flowers ?? 0xff8fa3);
    } else if (kind === 'haystack') {
      obj = buildHaystack(K);
    } else if (kind === 'stump') {
      obj = new THREE.Group();
      obj.add(K.mesh(K.cyl(0.18, 0.22, 0.22, 7), K.toon(0x8a6a48), 0, 0.11, 0));
      obj.add(K.mesh(K.cyl(0.17, 0.17, 0.02, 7), K.toon(0xd9b98a), 0, 0.23, 0));
    } else if (kind === 'free_scarecrow') {
      obj = buildScarecrow(K);
    } else if (kind === 'pond') {
      obj = buildPond(K);
    } else if (kind === 'bridge_pond') {
      obj = bridgePond(K);
    } else if (kind === 'arch') {
      obj = arch(K);
    } else if (kind === 'well') {
      obj = well(K);
    } else if (kind === 'bench') {
      obj = bench(K);
    } else if (kind === 'free_fountain') {
      obj = buildFountain(K, reg);
      bake = false;
    } else if (kind === 'gazebo') {
      obj = gazebo(K, reg);
    } else if (kind === 'statue') {
      obj = statue(K);
    } else if (kind === 'lamp') {
      obj = buildLantern(K, reg, { light: !!fo.withLight });
      bake = false;
      lamps.push(obj);
    }
    if (obj) add(obj, fo.x, fo.z, fo.rot || 0, fo.scale || 1, bake && !obj.userData.anim);
  }

  // 商店 27 件装饰（单源 decorLayout；装修模式下可拖件独立挂载并附带拾取圆柱，正常模式 5 件奇观附带彩蛋点击区）
  const dList = Array.isArray(decorLayout) ? decorLayout : defaultDecorLayout(decor, expanded, dim);
  for (const row of dList) {
    const id = row.id;
    const fn = DECOR_BUILDERS[id];
    if (!fn) continue;
    const built = fn(K, reg, row, expanded, dim);
    if (!built || !built.o) continue;
    const o = built.o;
    const s = built.s != null ? built.s : (row.scale || 1);
    const x = built.x != null ? built.x : (row.x || 0);
    const z = built.z != null ? built.z : (row.z || 0);
    const y = built.y != null ? built.y : (row.y != null ? row.y : null);
    const ry = built.ry != null ? built.ry : ((row.deg || 0) * DEG2RAD);
    const isMovable = !!row.movable;
    const isWonder = !!o.userData.isWonder || (row.grade || 0) >= 4;
    const shouldBake = !editMode && !isWonder && !o.userData.anim;
    add(o, x, z, ry, s, shouldBake, y);

    if (editMode && isMovable) {
      const invS = 1 / Math.max(0.25, s);
      const hr = Math.max(0.46, (row.r || 0.45) * 1.15);
      const hb = new THREE.Mesh(new THREE.CylinderGeometry(hr * invS, hr * invS, 1.7 * invS, 10), hitMat);
      hb.position.y = 0.85 * invS;
      hb.userData.decorId = id;
      o.add(hb);
      decorHitboxes.push(hb);
      const bx = row.bx != null ? row.bx : (x / sx);
      const bz = row.bz != null ? row.bz : (z / sz);
      const deg = ((Math.round(row.deg || 0) % 360) + 360) % 360;
      decorEntries.set(id, {
        id,
        name: row.name || (DEFAULT_DECOR_SPECS[id] && DEFAULT_DECOR_SPECS[id].name) || id,
        group: o,
        hit: hb,
        r: row.r || 0.45,
        bx, bz, deg,
        defBx: row.defBx != null ? row.defBx : bx,
        defBz: row.defBz != null ? row.defBz : bz,
        defDeg: row.defDeg != null ? row.defDeg : deg,
        origBx: bx, origBz: bz, origDeg: deg,
        grade: row.grade || 1,
        isWonder,
      });
    }

    if (isWonder) {
      const wName = row.name || (DEFAULT_DECOR_SPECS[id] && DEFAULT_DECOR_SPECS[id].name) || id;
      wonderEntries.set(id, {
        id,
        name: wName,
        group: o,
        playLand: o.userData.playLand || (() => {}),
        triggerEgg: o.userData.triggerEgg || (() => {}),
      });
      if (!editMode) {
        const invS = 1 / Math.max(0.25, s);
        if (id === 'rainbow_arch') {
          const sp = built.span || (expanded ? 2.52 : 1.98);
          for (const [hx, hy, hr] of [[-sp, 0.75, 0.72], [0, 2.15, 0.85], [sp, 0.75, 0.72]]) {
            const wh = new THREE.Mesh(new THREE.SphereGeometry(hr, 8, 6), hitMat);
            wh.position.set(hx, hy, 0);
            wh.userData.wonderId = id;
            o.add(wh);
            wonderHitboxes.push(wh);
          }
        } else if (id === 'fairy_treehouse') {
          const wh = new THREE.Mesh(new THREE.CylinderGeometry(1.4 * invS, 1.3 * invS, 2.9 * invS, 10), hitMat);
          wh.position.y = 2.65 * invS;
          wh.userData.wonderId = id;
          o.add(wh);
          wonderHitboxes.push(wh);
        } else {
          const wr = Math.max(0.68, (row.r || 0.58) * 1.25);
          const wh = new THREE.Mesh(new THREE.CylinderGeometry(wr * invS, wr * invS, 2.25 * invS, 10), hitMat);
          wh.position.y = 1.12 * invS;
          wh.userData.wonderId = id;
          o.add(wh);
          wonderHitboxes.push(wh);
        }
      }
    }
  }

  bakeStatic(staticBatch, 4);
  g.userData.anim = (t) => anim.forEach(fn => fn(t));
  g.userData.billboards = bill;
  g.userData.sign = sign;
  g.userData.petHousePos = petHousePos;
  g.userData.decorEntries = decorEntries;
  g.userData.decorHitboxes = decorHitboxes;
  g.userData.wonderEntries = wonderEntries;
  g.userData.wonderHitboxes = wonderHitboxes;
  return g;
}
