// 萌宠花园岛 · 岛屿与布景（「感谢花园」那样的画面）
// 一座圆角方形的厚草地岛，斜 45° 看下去就是菱形；米色小路把岛切成 4×4 个街区，
// 中间是圆形石板广场和挂着小灯笼的大树；8 个街区留给大家的花圃，其余是池塘、树林、小房子、果园、野餐地……
// 布景完全固定（用固定种子摆放），所以局域网里每个人看到的是同一座岛。
import * as THREE from 'three';
import { TAU } from '../kit.js';

const UP = new THREE.Vector3(0, 1, 0);

export const HALF = 26;                 // 岛半边长（世界单位）
export const CORNER = 8;                // 圆角半径
export const BLOCK = 13;                // 街区间距
export const PATH_W = 1.8;              // 小路宽
export const PLAZA_R = 4.7;             // 中央广场半径
export const SLAB = 2.6;                // 岛的厚度
export const TREE_R = 1.75;             // 大树 + 环形长椅挡路的半径

// 街区中心：下标 0..3 → -19.5, -6.5, 6.5, 19.5
export const blockC = (i) => -HALF + BLOCK * (i + 0.5);

// 8 块花圃的位置：先是广场四周的 4 块，再是外圈 4 块（风车状对称）
export const SLOTS = [
  { x: 7.0, z: 7.0 }, { x: -7.0, z: -7.0 }, { x: 7.0, z: -7.0 }, { x: -7.0, z: 7.0 },
  { x: blockC(1), z: blockC(0) }, { x: blockC(3), z: blockC(1) }, { x: blockC(2), z: blockC(3) }, { x: blockC(0), z: blockC(2) },
];

function mulberry(seed) {
  let a = seed >>> 0;
  return () => {
    a = (a + 0x6D2B79F5) >>> 0;
    let t = a;
    t = Math.imul(t ^ (t >>> 15), t | 1);
    t ^= t + Math.imul(t ^ (t >>> 7), t | 61);
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296;
  };
}

// 圆角方形里面吗（inset：往里缩多少）
export function insideIsland(x, z, inset = 0) {
  const h = HALF - inset;
  const r = Math.max(0.1, CORNER - inset);
  const ax = Math.abs(x);
  const az = Math.abs(z);
  if (ax > h || az > h) return false;
  if (ax > h - r && az > h - r) return Math.hypot(ax - (h - r), az - (h - r)) <= r;
  return true;
}

function onPath(x, z, pad = 0) {
  const w = PATH_W / 2 + pad;
  for (const k of [-BLOCK, 0, BLOCK]) if (Math.abs(x - k) < w || Math.abs(z - k) < w) return true;
  return Math.hypot(x, z) < PLAZA_R + pad;
}

function islandShape(inset = 0) {
  const h = HALF - inset;
  const r = CORNER - inset;
  const s = new THREE.Shape();
  s.moveTo(-h + r, -h);
  s.lineTo(h - r, -h);
  s.absarc(h - r, -h + r, r, -Math.PI / 2, 0, false);
  s.lineTo(h, h - r);
  s.absarc(h - r, h - r, r, 0, Math.PI / 2, false);
  s.lineTo(-h + r, h);
  s.absarc(-h + r, h - r, r, Math.PI / 2, Math.PI, false);
  s.lineTo(-h, -h + r);
  s.absarc(-h + r, -h + r, r, Math.PI, Math.PI * 1.5, false);
  return s;
}

// 不规则的池塘轮廓（x, z 平面上的点）
function blobPoints(cx, cz, rx, rz, seed, n = 28) {
  const rnd = mulberry(seed);
  const ph = [rnd() * TAU, rnd() * TAU, rnd() * TAU];
  const pts = [];
  for (let i = 0; i < n; i++) {
    const a = (i / n) * TAU;
    const k = 1 + 0.12 * Math.sin(a * 2 + ph[0]) + 0.08 * Math.sin(a * 3 + ph[1]) + 0.05 * Math.sin(a * 5 + ph[2]);
    pts.push([cx + Math.cos(a) * rx * k, cz + Math.sin(a) * rz * k]);
  }
  return pts;
}

// ---------------------------------------------------------------- 地面贴图（手绘感：草地斑驳、小路边缘不齐）
const TEX = 2048;
function paintGround(ponds, high) {
  const S = high ? TEX : 1024;
  const cv = document.createElement('canvas');
  cv.width = cv.height = S;
  const g = cv.getContext('2d');
  const px = (x) => ((x + HALF) / (2 * HALF)) * S;
  const ps = (d) => (d / (2 * HALF)) * S;
  const rnd = mulberry(77);
  g.fillStyle = '#b8d68c';
  g.fillRect(0, 0, S, S);
  // 草地的大块明暗
  for (let i = 0; i < 260; i++) {
    const x = rnd() * S;
    const y = rnd() * S;
    const r = ps(1.5 + rnd() * 4.5);
    const grd = g.createRadialGradient(x, y, 0, x, y, r);
    const c = rnd() < 0.5 ? '170,206,122' : '198,224,152';
    grd.addColorStop(0, `rgba(${c},0.55)`);
    grd.addColorStop(1, `rgba(${c},0)`);
    g.fillStyle = grd;
    g.fillRect(x - r, y - r, r * 2, r * 2);
  }
  // 草叶笔触
  g.lineCap = 'round';
  for (let i = 0; i < (high ? 9000 : 3500); i++) {
    const x = rnd() * S;
    const y = rnd() * S;
    const l = ps(0.18 + rnd() * 0.22);
    const a = -Math.PI / 2 + (rnd() - 0.5) * 0.9;
    g.strokeStyle = rnd() < 0.6 ? 'rgba(140,186,96,0.45)' : 'rgba(212,232,170,0.5)';
    g.lineWidth = ps(0.05);
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x + Math.cos(a) * l, y + Math.sin(a) * l);
    g.stroke();
  }
  // 池塘周围的深色湿草
  for (const p of ponds) {
    g.fillStyle = 'rgba(132,178,96,0.55)';
    g.beginPath();
    p.pts.forEach(([x, z], i) => {
      const cx = p.cx + (x - p.cx) * 1.16;
      const cz = p.cz + (z - p.cz) * 1.16;
      if (i) g.lineTo(px(cx), px(cz)); else g.moveTo(px(cx), px(cz));
    });
    g.closePath();
    g.fill();
  }
  // 小路：先画稍深的边，再画路面；边缘用小圆点抖一抖
  const pathPass = (w, color, jitter) => {
    g.fillStyle = color;
    for (const k of [-BLOCK, 0, BLOCK]) {
      for (let t = -HALF; t <= HALF; t += 0.35) {
        const j1 = (rnd() - 0.5) * jitter;
        const j2 = (rnd() - 0.5) * jitter;
        const r = ps(w / 2 + j1);
        g.beginPath(); g.arc(px(k + j2 * 0.3), px(t), r, 0, TAU); g.fill();
        g.beginPath(); g.arc(px(t), px(k + j2 * 0.3), r, 0, TAU); g.fill();
      }
    }
  };
  pathPass(PATH_W + 0.3, '#dcc690', 0.25);
  pathPass(PATH_W, '#efdcab', 0.18);
  // 路面颗粒
  for (let i = 0; i < (high ? 5000 : 2000); i++) {
    const k = [-BLOCK, 0, BLOCK][(rnd() * 3) | 0];
    const t = (rnd() * 2 - 1) * HALF;
    const o = (rnd() - 0.5) * PATH_W * 0.9;
    const [x, z] = rnd() < 0.5 ? [k + o, t] : [t, k + o];
    g.fillStyle = rnd() < 0.5 ? 'rgba(214,190,140,0.55)' : 'rgba(255,244,214,0.6)';
    g.beginPath(); g.arc(px(x), px(z), ps(0.04 + rnd() * 0.05), 0, TAU); g.fill();
  }
  // 中央广场：浅灰石板，外圈一道深一点的边
  g.fillStyle = '#cfc9bd';
  g.beginPath(); g.arc(px(0), px(0), ps(PLAZA_R + 0.25), 0, TAU); g.fill();
  g.fillStyle = '#e7e3db';
  g.beginPath(); g.arc(px(0), px(0), ps(PLAZA_R), 0, TAU); g.fill();
  g.strokeStyle = 'rgba(190,182,168,0.45)';
  g.lineWidth = ps(0.05);
  for (let r = 1.6; r < PLAZA_R; r += 1.0) { g.beginPath(); g.arc(px(0), px(0), ps(r), 0, TAU); g.stroke(); }
  for (let a = 0; a < 16; a++) {
    const t = (a / 16) * TAU;
    g.beginPath();
    g.moveTo(px(Math.cos(t) * 1.6), px(Math.sin(t) * 1.6));
    g.lineTo(px(Math.cos(t) * PLAZA_R), px(Math.sin(t) * PLAZA_R));
    g.stroke();
  }
  const tex = new THREE.CanvasTexture(cv);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 8;
  tex.generateMipmaps = true;
  tex.minFilter = THREE.LinearMipmapLinearFilter;
  return tex;
}

// ---------------------------------------------------------------- 主体
export function buildWorld(K, look, { high = true } = {}) {
  const root = new THREE.Group();
  const rnd = mulberry(20261213);
  const colliders = [];                       // {x, z, r} 圆形障碍
  const rects = [];                           // {x0, x1, z0, z1}
  const lamps = [];                           // 夜里发光的东西
  const swayers = [];                         // 会轻轻晃的树冠
  const ducks = [];
  const flutter = [];
  const basicMats = [];                       // 不受光照的材质（地面、水），昼夜时直接调颜色
  const keepOut = [];                         // 撒草时要避开的地方：{x, z, r} 或 {x0..}

  const M = {
    trunk: K.toon(0x8d6648), trunkDark: K.toon(0x76533a),
    leafA: K.toon(0x95c86f), leafB: K.toon(0x7db45c), leafC: K.toon(0xa7d27f),
    pine: K.toon(0x6aa95a), pine2: K.toon(0x5c9a4f),
    blossom: K.toon(0xf6b9cb), blossom2: K.toon(0xf9cdd9),
    rock: K.toon(0xe6e3dc), rock2: K.toon(0xd6d2c8),
    wood: K.toon(0xc08b58), woodDark: K.toon(0x8f6340), woodLight: K.toon(0xd4a46f),
    iron: K.toon(0x4b4541), red: K.toon(0xd9583f), white: K.toon(0xf6f1e6), cream: K.toon(0xf3e8d2),
    roof: K.toon(0xd9623b), roofDark: K.toon(0xb44c2d), glass: K.toon(0xbfe3f2), yellow: K.toon(0xf2c14e),
    purple: K.toon(0x8f6ad8), duck: K.toon(0xffffff), beak: K.toon(0xf59f3a), lily: K.toon(0x7cb85a),
    reed: K.toon(0x7f9f4f), cattail: K.toon(0x8a5a36), cloth: K.toon(0xe25b4f), clothW: K.toon(0xfff5ea),
    bush: K.toon(0x84bb61), bush2: K.toon(0x9acb71),
  };
  const lampGlass = K.toon(0xfff1c4, { emissive: 0xffd77a, emissiveIntensity: 0 });
  const windowM = K.toon(0xbfe3f2, { emissive: 0xffc96b, emissiveIntensity: 0 });
  const lanternMs = [0x8f6ad8, 0xf2c14e, 0xe86a92].map((c) => K.toon(c, { emissive: c, emissiveIntensity: 0 }));
  lamps.push(lampGlass, windowM, ...lanternMs);

  const add = (o) => { root.add(o); return o; };
  const shadow = (x, z, rx, rz = rx, op = 0.22) => {
    const s = K.contactShadow(1, op);
    s.scale.set(rx, 1, rz);
    s.position.set(x, 0.012, z);
    return add(s);
  };

  // ---- 草地岛：顶面（贴手绘地面）+ 厚厚的岛边
  const ponds = [
    { cx: blockC(3) - 0.6, cz: blockC(3) - 0.8, rx: 3.6, rz: 2.7, seed: 5 },
    { cx: blockC(2) + 1.2, cz: blockC(0) - 2.4, rx: 2.0, rz: 1.5, seed: 9 },
    { cx: blockC(0) + 2.2, cz: blockC(3) - 2.6, rx: 1.6, rz: 1.25, seed: 13 },
  ];
  for (const p of ponds) p.pts = blobPoints(p.cx, p.cz, p.rx, p.rz, p.seed);
  const groundTex = paintGround(ponds, high);
  const topGeo = new THREE.ShapeGeometry(islandShape(0), 24);
  topGeo.rotateX(Math.PI / 2);                       // 形状的 y → 世界 z（正向）
  {
    const pos = topGeo.attributes.position;
    const uv = topGeo.attributes.uv;
    for (let i = 0; i < pos.count; i++) {
      const x = pos.getX(i);
      const z = pos.getZ(i);
      pos.setY(i, 0);
      uv.setXY(i, (x + HALF) / (2 * HALF), 1 - (z + HALF) / (2 * HALF));
    }
    topGeo.computeVertexNormals();
  }
  const groundM = new THREE.MeshBasicMaterial({ map: groundTex, side: THREE.DoubleSide });
  basicMats.push({ m: groundM, base: new THREE.Color(0xffffff) });
  const top = new THREE.Mesh(topGeo, groundM);
  top.userData.ground = true;
  add(top);

  const sideGeo = new THREE.ExtrudeGeometry(islandShape(0), { depth: SLAB, bevelEnabled: false, curveSegments: 24 });
  sideGeo.rotateX(Math.PI / 2);                      // 往下挤出
  sideGeo.translate(0, -0.012, 0);
  {
    const pos = sideGeo.attributes.position;
    const col = new Float32Array(pos.count * 3);
    const soil = new THREE.Color(0xcdbb9a);
    const hi = new THREE.Color(0xf1eadb);
    const lo = new THREE.Color(0xdcd3c1);
    const c = new THREE.Color();
    for (let i = 0; i < pos.count; i++) {
      const t = Math.min(1, Math.max(0, -pos.getY(i) / SLAB));
      if (t < 0.09) c.copy(soil).lerp(hi, t / 0.09);
      else c.copy(hi).lerp(lo, (t - 0.09) / 0.91);
      col.set([c.r, c.g, c.b], i * 3);
    }
    sideGeo.setAttribute('color', new THREE.BufferAttribute(col, 3));
  }
  const sideM = new THREE.MeshBasicMaterial({ vertexColors: true });
  basicMats.push({ m: sideM, base: new THREE.Color(0xffffff) });
  add(new THREE.Mesh(sideGeo, sideM));

  // ---- 树
  function roundTree(x, z, s = 1, m1 = M.leafA, m2 = M.leafB) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.add(K.mesh(K.cyl(0.13 * s, 0.2 * s, 1.5 * s, 10), M.trunk, 0, 0.75 * s, 0));
    const crown = new THREE.Group();
    crown.position.y = 1.85 * s;
    const blobs = [[0, 0.15, 0, 0.92], [0.55, -0.12, 0.2, 0.68], [-0.5, -0.1, 0.25, 0.66], [0.1, -0.05, -0.55, 0.7], [-0.1, 0.62, 0.05, 0.6]];
    blobs.forEach(([bx, by, bz, r], i) => crown.add(K.mesh(K.sph(r * s, 16, 12), i % 2 ? m2 : m1, bx * s, by * s, bz * s)));
    g.add(crown);
    swayers.push({ o: crown, ph: rnd() * TAU, amp: 0.02 });
    add(g);
    shadow(x + 0.9 * s, z + 0.2 * s, 1.25 * s, 0.9 * s);
    colliders.push({ x, z, r: 0.4 * s });
    keepOut.push({ x, z, r: 0.8 * s });
    return g;
  }
  function pineTree(x, z, s = 1) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.add(K.mesh(K.cyl(0.12 * s, 0.16 * s, 0.7 * s, 8), M.trunkDark, 0, 0.35 * s, 0));
    [[0.95, 1.2, 0.95], [0.75, 1.05, 1.6], [0.52, 0.9, 2.2]].forEach(([r, h, y], i) => {
      g.add(K.mesh(K.cone(r * s, h * s, 12), i % 2 ? M.pine2 : M.pine, 0, y * s, 0));
    });
    add(g);
    shadow(x + 0.7 * s, z + 0.15 * s, 1.0 * s, 0.7 * s);
    colliders.push({ x, z, r: 0.45 * s });
    keepOut.push({ x, z, r: 0.9 * s });
  }
  function blossomTree(x, z, s = 1) { roundTree(x, z, s, M.blossom, M.blossom2); }
  function poplar(x, z, s = 1) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.add(K.mesh(K.cyl(0.1 * s, 0.14 * s, 1.0 * s, 8), M.trunk, 0, 0.5 * s, 0));
    const c = K.mesh(K.sph(0.62 * s, 16, 14), M.leafC, 0, 2.0 * s, 0, { s: [1, 1.75, 1] });
    g.add(c);
    swayers.push({ o: c, ph: rnd() * TAU, amp: 0.015 });
    add(g);
    shadow(x + 0.8 * s, z + 0.1 * s, 0.9 * s, 0.6 * s);
    colliders.push({ x, z, r: 0.35 * s });
    keepOut.push({ x, z, r: 0.7 * s });
  }
  function bush(x, z, s = 1) {
    add(K.mesh(K.sph(0.42 * s, 12, 10), M.bush, x, 0.3 * s, z, { s: [1, 0.82, 1] }));
    add(K.mesh(K.sph(0.3 * s, 12, 10), M.bush2, x + 0.32 * s, 0.22 * s, z + 0.12 * s, { s: [1, 0.85, 1] }));
    shadow(x + 0.35 * s, z + 0.1 * s, 0.7 * s, 0.5 * s, 0.18);
    colliders.push({ x, z, r: 0.45 * s });
    keepOut.push({ x, z, r: 0.6 * s });
  }
  const rockGeo = new THREE.IcosahedronGeometry(1, 1);
  function rock(x, z, s = 1, m = M.rock) {
    const o = new THREE.Mesh(rockGeo, m);
    o.position.set(x, 0.18 * s, z);
    o.scale.set(0.5 * s, 0.34 * s, 0.42 * s);
    o.rotation.y = rnd() * TAU;
    add(o);
    shadow(x + 0.25 * s, z, 0.6 * s, 0.45 * s, 0.18);
    if (s > 0.6) colliders.push({ x, z, r: 0.42 * s });
    keepOut.push({ x, z, r: 0.5 * s });
  }

  // ---- 小物件
  function bench(x, z, rot = 0) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.rotation.y = rot;
    for (let i = 0; i < 3; i++) g.add(K.mesh(K.box(1.5, 0.06, 0.13, 0.015), M.wood, 0, 0.42, -0.16 + i * 0.16));
    for (let i = 0; i < 2; i++) g.add(K.mesh(K.box(1.5, 0.12, 0.05, 0.015), M.wood, 0, 0.72 + i * 0.16, -0.27));
    for (const sx of [-0.62, 0.62]) {
      g.add(K.mesh(K.box(0.07, 0.42, 0.07, 0.01), M.iron, sx, 0.21, 0.14));
      g.add(K.mesh(K.box(0.07, 0.9, 0.07, 0.01), M.iron, sx, 0.45, -0.25));
    }
    add(g);
    shadow(x + 0.3, z, 0.95, 0.45, 0.16);
    colliders.push({ x, z, r: 0.75 });
    keepOut.push({ x, z, r: 1.0 });
  }
  function lampPost(x, z) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.add(K.mesh(K.cyl(0.06, 0.09, 2.6, 8), M.iron, 0, 1.3, 0));
    g.add(K.mesh(K.cyl(0.16, 0.16, 0.08, 8), M.iron, 0, 2.62, 0));
    g.add(K.mesh(K.cyl(0.13, 0.1, 0.32, 8), lampGlass, 0, 2.82, 0));
    g.add(K.mesh(K.cone(0.2, 0.18, 8), M.iron, 0, 3.07, 0));
    const h = K.halo(0xffd98a, 2.2, 0.55);
    h.position.set(0, 2.82, 0);
    h.visible = false;
    g.add(h);
    lamps.push({ halo: h });
    add(g);
    colliders.push({ x, z, r: 0.22 });
    keepOut.push({ x, z, r: 0.35 });
  }
  function mailbox(x, z, rot = 0) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.rotation.y = rot;
    g.add(K.mesh(K.cyl(0.05, 0.05, 0.8, 6), M.woodDark, 0, 0.4, 0));
    g.add(K.mesh(K.box(0.36, 0.3, 0.5, 0.06), M.red, 0, 0.92, 0));
    g.add(K.mesh(K.box(0.04, 0.2, 0.06, 0.01), M.yellow, 0.2, 1.05, -0.1));
    add(g);
    colliders.push({ x, z, r: 0.28 });
  }
  function beehive(x, z) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.add(K.mesh(K.box(0.62, 0.12, 0.62, 0.02), M.woodDark, 0, 0.06, 0));
    [M.white, M.yellow, M.white, M.yellow].forEach((m, i) => g.add(K.mesh(K.box(0.56, 0.18, 0.56, 0.02), m, 0, 0.21 + i * 0.18, 0)));
    g.add(K.mesh(K.box(0.66, 0.08, 0.66, 0.02), M.cream, 0, 0.92, 0));
    g.add(K.mesh(K.box(0.18, 0.05, 0.03, 0.005), M.iron, 0, 0.18, 0.29));
    add(g);
    shadow(x + 0.3, z, 0.55, 0.45, 0.18);
    colliders.push({ x, z, r: 0.42 });
    keepOut.push({ x, z, r: 0.55 });
    for (let i = 0; i < 2; i++) flutter.push(makeBug(x, z, 0.9, 0xf2c14e, 0.09));
  }
  function house(x, z, rot = 0) {
    const g = new THREE.Group();
    g.position.set(x, 0, z);
    g.rotation.y = rot;
    g.add(K.mesh(K.box(3.0, 1.8, 2.4, 0.04), M.cream, 0, 0.9, 0));
    // 两坡屋顶
    for (const s of [-1, 1]) {
      const r = K.mesh(K.box(3.4, 0.14, 1.62, 0.03), M.roof, 0, 2.28, s * 0.64);
      r.rotation.x = s * 0.62;
      g.add(r);
    }
    const gable = new THREE.Shape();
    gable.moveTo(-1.2, 0); gable.lineTo(1.2, 0); gable.lineTo(0, 0.95); gable.closePath();
    const gg = new THREE.ShapeGeometry(gable);
    for (const s of [-1, 1]) {
      const gm = new THREE.Mesh(gg, M.cream);
      gm.position.set(s * 1.5, 1.8, 0);
      gm.rotation.y = s * Math.PI / 2;
      g.add(gm);
    }
    g.add(K.mesh(K.box(0.36, 0.7, 0.36, 0.02), M.roofDark, 0.8, 2.5, -0.5));
    g.add(K.mesh(K.box(0.62, 1.05, 0.06, 0.02), M.woodDark, -0.6, 0.53, 1.21));
    g.add(K.mesh(K.box(0.62, 0.5, 0.06, 0.02), windowM, 0.65, 1.05, 1.21));
    g.add(K.mesh(K.box(0.06, 0.5, 0.5, 0.02), windowM, 1.51, 1.05, 0.2));
    g.add(K.mesh(K.box(0.7, 0.06, 0.12, 0.01), M.white, 0.65, 0.78, 1.25));
    add(g);
    shadow(x + 1.6, z + 0.3, 2.4, 1.6, 0.2);
    const c = Math.cos(rot);
    const sn = Math.sin(rot);
    const hw = Math.abs(c) * 1.6 + Math.abs(sn) * 1.3;
    const hd = Math.abs(sn) * 1.6 + Math.abs(c) * 1.3;
    rects.push({ x0: x - hw, x1: x + hw, z0: z - hd, z1: z + hd });
    keepOut.push({ x0: x - hw - 0.4, x1: x + hw + 0.4, z0: z - hd - 0.4, z1: z + hd + 0.4 });
  }
  function fence(x0, z0, x1, z1) {
    const len = Math.hypot(x1 - x0, z1 - z0);
    const n = Math.max(2, Math.round(len / 0.42));
    const rot = Math.atan2(x1 - x0, z1 - z0);
    for (let i = 0; i <= n; i++) {
      const t = i / n;
      const p = K.mesh(K.box(0.08, 0.55, 0.06, 0.01), M.white, x0 + (x1 - x0) * t, 0.28, z0 + (z1 - z0) * t);
      p.rotation.y = rot;
      add(p);
    }
    for (const y of [0.18, 0.42]) {
      const r = K.mesh(K.box(0.04, 0.06, len, 0.01), M.white, (x0 + x1) / 2, y, (z0 + z1) / 2);
      r.rotation.y = rot;
      add(r);
    }
  }
  function picnic(x, z) {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 64;
    const g2 = cv.getContext('2d');
    for (let i = 0; i < 8; i++) for (let j = 0; j < 8; j++) { g2.fillStyle = (i + j) % 2 ? '#e25b4f' : '#fff3e6'; g2.fillRect(i * 8, j * 8, 8, 8); }
    const t = new THREE.CanvasTexture(cv);
    t.colorSpace = THREE.SRGBColorSpace;
    t.magFilter = THREE.NearestFilter;
    const m = new THREE.MeshBasicMaterial({ map: t });
    basicMats.push({ m, base: new THREE.Color(0xffffff) });
    const blanket = new THREE.Mesh(new THREE.PlaneGeometry(2.0, 1.6), m);
    blanket.rotation.x = -Math.PI / 2;
    blanket.rotation.z = 0.3;
    blanket.position.set(x, 0.02, z);
    add(blanket);
    add(K.mesh(K.box(0.5, 0.32, 0.36, 0.05), M.woodLight, x + 0.3, 0.18, z - 0.2));
    add(K.mesh(K.tor(0.18, 0.03, 12, Math.PI), M.woodDark, x + 0.3, 0.34, z - 0.2));
    add(K.mesh(K.sph(0.12, 10, 8), M.red, x - 0.4, 0.1, z + 0.25));
    add(K.mesh(K.cyl(0.07, 0.07, 0.22, 8), M.white, x - 0.1, 0.11, z + 0.35));
    keepOut.push({ x, z, r: 1.3 });
  }
  function stump(x, z) {
    add(K.mesh(K.cyl(0.3, 0.36, 0.32, 10), M.trunk, x, 0.16, z));
    add(K.mesh(K.cyl(0.27, 0.27, 0.02, 10), M.woodLight, x, 0.33, z));
    colliders.push({ x, z, r: 0.35 });
    keepOut.push({ x, z, r: 0.45 });
  }
  function birdbath(x, z) {
    add(K.mesh(K.cyl(0.08, 0.14, 0.7, 10), M.rock, x, 0.35, z));
    add(K.mesh(K.cyl(0.38, 0.2, 0.12, 14), M.rock, x, 0.74, z));
    const w = new THREE.Mesh(K.disc(0.3, 18), new THREE.MeshBasicMaterial({ color: 0xa9ddf3 }));
    basicMats.push({ m: w.material, base: new THREE.Color(0xa9ddf3) });
    w.position.set(x, 0.805, z);
    add(w);
    colliders.push({ x, z, r: 0.38 });
    keepOut.push({ x, z, r: 0.5 });
  }
  function makeBug(cx, cz, rad, color, size) {
    const m = K.flat(color);
    const g = new THREE.Group();
    for (const s of [-1, 1]) {
      const w = new THREE.Mesh(new THREE.CircleGeometry(size, 8), m);
      w.position.x = s * size * 0.8;
      w.userData.side = s;
      g.add(w);
    }
    add(g);
    return { g, cx, cz, rad, ph: rnd() * TAU, sp: 0.4 + rnd() * 0.5, h: 0.6 + rnd() * 0.6 };
  }

  // ---- 池塘：水面、白石头、荷叶、芦苇、小鸭子
  const waterMs = [];
  function pond(p, { lilies = 4, ducksN = 0, reeds = 3 } = {}) {
    const shape = new THREE.Shape();
    p.pts.forEach(([x, z], i) => (i ? shape.lineTo(x, z) : shape.moveTo(x, z)));
    const geo = new THREE.ShapeGeometry(shape);
    geo.rotateX(Math.PI / 2);
    const pos = geo.attributes.position;
    for (let i = 0; i < pos.count; i++) pos.setY(i, 0.03);
    const wm = new THREE.MeshBasicMaterial({ color: 0x9fd6ef, side: THREE.DoubleSide });
    basicMats.push({ m: wm, base: new THREE.Color(0x9fd6ef) });
    waterMs.push(wm);
    add(new THREE.Mesh(geo, wm));
    // 水面上的浅色波纹
    const rip = new THREE.MeshBasicMaterial({ color: 0xd8f1fb, transparent: true, opacity: 0.85 });
    basicMats.push({ m: rip, base: new THREE.Color(0xd8f1fb) });
    for (let i = 0; i < 3; i++) {
      const r = new THREE.Mesh(new THREE.PlaneGeometry(p.rx * 0.5, 0.07), rip);
      r.rotation.x = -Math.PI / 2;
      r.rotation.z = 0.5;
      r.position.set(p.cx + (rnd() - 0.5) * p.rx, 0.04, p.cz + (rnd() - 0.5) * p.rz);
      add(r);
      flutter.push({ ripple: r, ph: rnd() * TAU });
    }
    // 岸边石头
    const per = p.pts.length;
    for (let i = 0; i < per; i++) {
      if (rnd() < 0.18) continue;
      const [x, z] = p.pts[i];
      const s = 0.32 + rnd() * 0.22;
      const o = new THREE.Mesh(rockGeo, rnd() < 0.5 ? M.rock : M.rock2);
      o.position.set(x, 0.07, z);
      o.scale.set(s * 0.6, s * 0.36, s * 0.5);
      o.rotation.y = rnd() * TAU;
      add(o);
    }
    for (let i = 0; i < lilies; i++) {
      const a = rnd() * TAU;
      const rr = 0.25 + rnd() * 0.45;
      const lx = p.cx + Math.cos(a) * p.rx * rr;
      const lz = p.cz + Math.sin(a) * p.rz * rr;
      const l = new THREE.Mesh(new THREE.CircleGeometry(0.28 + rnd() * 0.12, 14, 0.4, TAU - 0.6), M.lily);
      l.rotation.x = -Math.PI / 2;
      l.rotation.z = rnd() * TAU;
      l.position.set(lx, 0.045, lz);
      add(l);
      if (rnd() < 0.4) add(K.mesh(K.sph(0.07, 8, 6), K.toon(0xf7c6d6), lx + 0.05, 0.09, lz));
    }
    for (let i = 0; i < reeds; i++) {
      const [x, z] = p.pts[(rnd() * per) | 0];
      for (let k = 0; k < 3; k++) {
        const h = 0.6 + rnd() * 0.5;
        const rx = x + (rnd() - 0.5) * 0.4;
        const rz = z + (rnd() - 0.5) * 0.4;
        const r = K.mesh(K.cyl(0.015, 0.02, h, 5), M.reed, rx, h / 2, rz);
        r.rotation.z = (rnd() - 0.5) * 0.25;
        add(r);
        add(K.mesh(K.caps(0.04, 0.14, 6), M.cattail, rx + r.rotation.z * -h * 0.5, h + 0.02, rz));
      }
    }
    for (let i = 0; i < ducksN; i++) {
      const d = new THREE.Group();
      d.add(K.mesh(K.sph(0.2, 12, 10), M.duck, 0, 0.12, 0, { s: [1, 0.75, 1.3] }));
      d.add(K.mesh(K.sph(0.12, 12, 10), M.duck, 0, 0.32, 0.18));
      d.add(K.mesh(K.cone(0.05, 0.12, 6), M.beak, 0, 0.3, 0.33, { r: [Math.PI / 2, 0, 0] }));
      d.add(K.mesh(K.box(0.12, 0.05, 0.1, 0.02), M.duck, 0, 0.22, -0.26));
      d.position.y = 0.03;
      add(d);
      ducks.push({ g: d, p, ph: rnd() * TAU, sp: 0.12 + rnd() * 0.08, k: 0.45 + rnd() * 0.2 });
    }
    colliders.push({ x: p.cx, z: p.cz, r: 0, ell: [p.rx * 1.02, p.rz * 1.02] });
    keepOut.push({ x: p.cx, z: p.cz, r: Math.max(p.rx, p.rz) * 1.25 });
  }

  // ---- 中央广场：大树、环形长椅、小灯笼、路灯、长椅、信箱
  {
    const g = new THREE.Group();
    g.add(K.mesh(K.cyl(0.42, 0.58, 2.8, 12), M.trunk, 0, 1.4, 0));
    for (let i = 0; i < 3; i++) {
      const a = i * 2.1 + 0.5;
      const br = K.mesh(K.cyl(0.12, 0.2, 1.4, 8), M.trunk, Math.cos(a) * 0.45, 2.6, Math.sin(a) * 0.45);
      br.rotation.set(Math.sin(a) * 0.65, 0, -Math.cos(a) * 0.65);
      g.add(br);
    }
    const crown = new THREE.Group();
    crown.position.y = 3.7;
    [[0, 0.3, 0, 1.9], [1.3, -0.25, 0.4, 1.35], [-1.25, -0.2, 0.5, 1.3], [0.2, -0.15, -1.3, 1.4], [-0.6, 1.2, -0.2, 1.2], [0.7, 0.9, 0.7, 1.1]]
      .forEach(([x, y, z, r], i) => crown.add(K.mesh(K.sph(r, 20, 16), [M.leafA, M.leafB, M.leafC][i % 3], x, y, z)));
    g.add(crown);
    swayers.push({ o: crown, ph: 0.3, amp: 0.012 });
    // 挂在树冠下的小灯笼
    for (let i = 0; i < 10; i++) {
      const a = (i / 10) * TAU + 0.2;
      const r = 1.55 + (i % 2) * 0.4;
      const x = Math.cos(a) * r;
      const z = Math.sin(a) * r;
      const len = 0.35 + (i % 3) * 0.15;
      g.add(K.mesh(K.cyl(0.008, 0.008, len, 4), M.iron, x, 2.6 - len / 2 + 0.25, z));
      g.add(K.mesh(K.sph(0.13, 10, 8), lanternMs[i % 3], x, 2.6 - len + 0.2, z, { s: [1, 1.2, 1] }));
    }
    // 八角环形长椅
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * TAU;
      const seat = K.mesh(K.box(0.86, 0.1, 0.42, 0.02), M.woodLight, Math.cos(a) * 1.1, 0.42, Math.sin(a) * 1.1);
      seat.rotation.y = -a + Math.PI / 2;
      g.add(seat);
      const front = K.mesh(K.box(0.86, 0.36, 0.06, 0.02), M.wood, Math.cos(a) * 1.3, 0.2, Math.sin(a) * 1.3);
      front.rotation.y = -a + Math.PI / 2;
      g.add(front);
    }
    add(g);
    shadow(0.9, 0.3, 3.2, 2.4, 0.2);
    colliders.push({ x: 0, z: 0, r: TREE_R });
    for (const [x, z] of [[3.6, 3.6], [-3.6, -3.6], [3.6, -3.6], [-3.6, 3.6]]) lampPost(x * 0.82, z * 0.82);
    bench(0, 3.5, Math.PI);
    bench(-3.5, 0, Math.PI / 2);
    mailbox(2.0, -3.6, 0);
    stump(-2.2, -3.3);
  }

  // ---- 各个街区的布景
  // 左上角（远处）：松树林 + 石头
  {
    const cx = blockC(0);
    const cz = blockC(0);
    for (const [dx, dz, s] of [[-2.5, -1, 1.25], [0.5, -3, 1.1], [3, 0, 1.3], [-1, 2.5, 1.0], [2.5, 3.5, 0.95], [-3.5, 3, 1.15], [1, 0.5, 0.9]]) pineTree(cx + dx, cz + dz, s);
    rock(cx + 4.3, cz - 2.6, 1.2); rock(cx + 4.9, cz - 1.6, 0.8); rock(cx - 0.8, cz + 4.5, 1.0);
    bush(cx + 3.8, cz + 4.6, 1.0);
  }
  // 外圈左侧边：松树 + 树桩 + 石头
  {
    const cx = blockC(0);
    const cz = blockC(1);
    pineTree(cx - 3.5, cz - 3.2, 1.2); pineTree(cx - 1.5, cz - 4.2, 1.0); roundTree(cx + 2.8, cz - 3.6, 1.1);
    stump(cx + 1.2, cz + 1.0); rock(cx - 3.8, cz + 2.8, 1.1); rock(cx - 2.9, cz + 3.6, 0.7);
    roundTree(cx - 1.2, cz + 3.5, 1.0); bush(cx + 3.6, cz + 3.6, 0.9);
    bench(cx + 4.6, cz + 0.5, -Math.PI / 2);
  }
  // 右上外圈：石头花园 + 小池塘 + 长椅
  {
    const cx = blockC(2);
    const cz = blockC(0);
    pond(ponds[1], { lilies: 3, ducksN: 0, reeds: 2 });
    rock(cx - 3.6, cz + 2.4, 1.3); rock(cx - 2.6, cz + 3.2, 0.8); rock(cx + 3.8, cz + 3.4, 1.0);
    roundTree(cx - 3.4, cz - 3.0, 1.15); bush(cx + 3.6, cz - 3.8, 1.0); bush(cx - 0.8, cz + 4.0, 0.8);
    bench(cx + 1.6, cz + 3.7, Math.PI);
  }
  // 右角：红顶小房子 + 白栅栏 + 小菜园 + 信箱
  {
    const cx = blockC(3);
    const cz = blockC(0);
    house(cx - 0.8, cz + 0.2, 0);
    fence(cx - 3.6, cz + 2.6, cx + 2.2, cz + 2.6);
    fence(cx + 2.2, cz + 2.6, cx + 2.2, cz - 2.2);
    mailbox(cx - 3.0, cz + 3.4, 0);
    roundTree(cx + 3.4, cz + 3.6, 1.0); bush(cx - 4.0, cz - 1.0, 0.9); bush(cx + 3.6, cz - 3.0, 0.8);
  }
  // 右侧外圈：野餐 + 大树 + 长椅
  {
    const cx = blockC(3);
    const cz = blockC(2);
    picnic(cx - 1.0, cz + 0.3);
    roundTree(cx + 2.4, cz - 2.4, 1.35); blossomTree(cx - 3.5, cz - 3.4, 1.0);
    bench(cx - 1.2, cz + 3.8, Math.PI); bush(cx + 3.6, cz + 3.4, 1.0);
  }
  // 下角（最近处）：大池塘 + 鸭子 + 芦苇
  {
    const cx = blockC(3);
    const cz = blockC(3);
    pond(ponds[0], { lilies: 6, ducksN: 2, reeds: 4 });
    roundTree(cx - 4.2, cz + 2.6, 1.0); rock(cx + 3.0, cz - 3.9, 0.9); bush(cx - 3.8, cz - 4.0, 0.9);
    bench(cx - 1.0, cz - 4.6, 0);
  }
  // 下方外圈：野花草地 + 白杨 + 鸟浴盆
  {
    const cx = blockC(1);
    const cz = blockC(3);
    for (const [dx, dz] of [[-3.8, -3.5], [-2.2, -3.9], [3.6, 2.0], [2.6, 3.4]]) poplar(cx + dx, cz + dz, 1.0 + rnd() * 0.2);
    birdbath(cx + 0.4, cz + 0.2);
    bush(cx - 3.6, cz + 3.0, 1.0); rock(cx + 3.8, cz - 3.2, 0.8);
    for (let i = 0; i < 4; i++) flutter.push(makeBug(cx + (rnd() - 0.5) * 6, cz + (rnd() - 0.5) * 6, 1.4, [0xfff3a0, 0xf7c6d6, 0xc9b6ff, 0xffffff][i], 0.11));
  }
  // 左角：粉色果园 + 蜂箱 + 小池塘
  {
    const cx = blockC(0);
    const cz = blockC(3);
    pond(ponds[2], { lilies: 2, ducksN: 1, reeds: 1 });
    for (const [dx, dz, s] of [[-2.0, -3.2, 1.0], [1.8, -3.6, 1.1], [-3.6, 0.4, 0.95], [3.4, 0.2, 1.0]]) blossomTree(cx + dx, cz + dz, s);
    beehive(cx - 0.6, cz + 1.2); beehive(cx + 0.4, cz + 1.4); beehive(cx + 1.4, cz + 1.2);
    for (let i = 0; i < 3; i++) flutter.push(makeBug(cx + (rnd() - 0.5) * 6, cz + (rnd() - 0.5) * 4, 1.2, [0xf7c6d6, 0xfff3a0, 0xffffff][i], 0.11));
  }
  // 花圃街区里的小点缀（不挡花圃）：每块地角上一盏小灯或一丛灌木
  SLOTS.forEach((s, i) => {
    const sx = Math.sign(s.x) || 1;
    const sz = Math.sign(s.z) || 1;
    if (i < 4) bush(s.x + sx * 4.4, s.z + sz * 3.9, 0.85);
    else rock(s.x - 4.6, s.z + 3.9, 0.7);
  });
  // 岛边的小木栈桥（通往岛外）
  {
    const g = new THREE.Group();
    g.position.set(HALF, 0, 0);
    for (let i = 0; i < 9; i++) g.add(K.mesh(K.box(0.42, 0.08, 1.5, 0.015), i % 2 ? M.wood : M.woodLight, 0.25 + i * 0.5, -0.06 - Math.sin((i / 8) * Math.PI) * 0.25, 0));
    for (const sz of [-0.8, 0.8]) {
      for (const px of [0.1, 4.4]) g.add(K.mesh(K.cyl(0.06, 0.06, 1.1, 6), M.woodDark, px, 0.4, sz));
      const rope = K.mesh(K.cyl(0.015, 0.015, 4.4, 4), M.woodDark, 2.25, 0.62, sz);
      rope.rotation.z = Math.PI / 2;
      g.add(rope);
    }
    add(g);
  }

  // ---- 撒草丛、野花、路上小石子（实例化，一次画完）
  function free(x, z, pad = 0) {
    if (!insideIsland(x, z, 0.8)) return false;
    if (onPath(x, z, 0.15 + pad)) return false;
    for (const s of SLOTS) if (Math.abs(x - s.x) < 4.3 + pad && Math.abs(z - s.z) < 3.2 + pad) return false;
    for (const k of keepOut) {
      if (k.x0 != null) { if (x > k.x0 && x < k.x1 && z > k.z0 && z < k.z1) return false; } else if (Math.hypot(x - k.x, z - k.z) < k.r + pad) return false;
    }
    return true;
  }
  {
    const blade = new THREE.ConeGeometry(0.045, 0.34, 4);
    blade.translate(0, 0.17, 0);
    const parts = [];
    for (let i = 0; i < 4; i++) {
      const b = blade.clone();
      b.rotateZ((i - 1.5) * 0.28);
      b.rotateY(i * 1.3);
      b.translate((i - 1.5) * 0.05, 0, (i % 2) * 0.04);
      parts.push(b);
    }
    const tuft = mergeGeos(parts);
    const n = high ? 560 : 300;
    const im = new THREE.InstancedMesh(tuft, K.toon(0x93c268), n);
    const m4 = new THREE.Matrix4();
    const q = new THREE.Quaternion();
    const v = new THREE.Vector3();
    const sc = new THREE.Vector3();
    let k = 0;
    for (let tries = 0; k < n && tries < n * 6; tries++) {
      const x = (rnd() * 2 - 1) * HALF;
      const z = (rnd() * 2 - 1) * HALF;
      if (!free(x, z)) continue;
      q.setFromAxisAngle(UP, rnd() * TAU);
      const s = 0.7 + rnd() * 0.7;
      m4.compose(v.set(x, 0, z), q, sc.set(s, s * (0.8 + rnd() * 0.5), s));
      im.setMatrixAt(k++, m4);
    }
    im.count = k;
    add(im);
    // 野花：细茎 + 小圆花头
    const nf = high ? 520 : 260;
    const headGeo = new THREE.SphereGeometry(0.075, 8, 6);
    headGeo.translate(0, 0.32, 0);
    const stemGeo = new THREE.CylinderGeometry(0.012, 0.012, 0.32, 4);
    stemGeo.translate(0, 0.16, 0);
    const heads = new THREE.InstancedMesh(headGeo, K.toon(0xffffff), nf);
    const stems = new THREE.InstancedMesh(stemGeo, K.toon(0x6fa64e), nf);
    const cols = [0xffffff, 0xfff1a8, 0xf7b6c9, 0xc9b3ff, 0xffd08a, 0x9fd0ff].map((c) => new THREE.Color(c));
    let f = 0;
    for (let tries = 0; f < nf && tries < nf * 8; tries++) {
      // 野花一簇一簇长
      const x0 = (rnd() * 2 - 1) * HALF;
      const z0 = (rnd() * 2 - 1) * HALF;
      const col = cols[(rnd() * cols.length) | 0];
      for (let j = 0; j < 5 && f < nf; j++) {
        const x = x0 + (rnd() - 0.5) * 0.8;
        const z = z0 + (rnd() - 0.5) * 0.8;
        if (!free(x, z)) continue;
        const s = 0.8 + rnd() * 0.6;
        m4.compose(v.set(x, 0, z), q.identity(), sc.set(s, s, s));
        heads.setMatrixAt(f, m4);
        stems.setMatrixAt(f, m4);
        heads.setColorAt(f, col);
        f++;
      }
    }
    heads.count = f;
    stems.count = f;
    add(heads);
    add(stems);
    // 路上的小石子
    const np = high ? 420 : 200;
    const peb = new THREE.InstancedMesh(new THREE.SphereGeometry(0.09, 6, 4), K.toon(0xe9dcc0), np);
    for (let i = 0; i < np; i++) {
      const kk = [-BLOCK, 0, BLOCK][(rnd() * 3) | 0];
      const t = (rnd() * 2 - 1) * (HALF - 1);
      const o = (rnd() - 0.5) * PATH_W * 0.8;
      const [x, z] = rnd() < 0.5 ? [kk + o, t] : [t, kk + o];
      if (Math.hypot(x, z) < PLAZA_R + 0.3 || !insideIsland(x, z, 0.5)) { m4.makeScale(0, 0, 0); peb.setMatrixAt(i, m4); continue; }
      const s = 0.6 + rnd() * 0.9;
      q.setFromAxisAngle(UP, rnd() * TAU);
      m4.compose(v.set(x, 0.02, z), q, sc.set(s, s * 0.45, s * 0.8));
      peb.setMatrixAt(i, m4);
    }
    add(peb);
  }

  // ---------------------------------------------------------------- 接口
  function blocked(x, z, extra = 0) {
    if (!insideIsland(x, z, 0.6)) return true;
    for (const c of colliders) {
      if (c.ell) {
        const dx = (x - c.x) / c.ell[0];
        const dz = (z - c.z) / c.ell[1];
        if (dx * dx + dz * dz < 1) return true;
      } else if (Math.hypot(x - c.x, z - c.z) < c.r + extra) return true;
    }
    for (const r of rects) if (x > r.x0 - extra && x < r.x1 + extra && z > r.z0 - extra && z < r.z1 + extra) return true;
    return false;
  }

  let lastNight = -1;
  function update(t, light, camera) {
    const night = light.night;
    if (night > 0.35 && camera) for (const l of lamps) if (l.halo) l.halo.quaternion.copy(camera.quaternion);
    for (const s of swayers) {
      s.o.rotation.z = Math.sin(t * 0.9 + s.ph) * s.amp;
      s.o.rotation.x = Math.cos(t * 0.7 + s.ph) * s.amp * 0.6;
    }
    for (const d of ducks) {
      const a = d.ph + t * d.sp;
      const x = d.p.cx + Math.cos(a) * d.p.rx * d.k;
      const z = d.p.cz + Math.sin(a) * d.p.rz * d.k;
      d.g.position.set(x, 0.03 + Math.sin(t * 2 + d.ph) * 0.01, z);
      d.g.rotation.y = Math.atan2(-Math.sin(a) * d.p.rx, Math.cos(a) * d.p.rz);
    }
    for (const b of flutter) {
      if (b.ripple) { const k = 0.8 + Math.sin(t * 1.3 + b.ph) * 0.25; b.ripple.scale.set(k, 1, 1); continue; }
      const a = b.ph + t * b.sp;
      b.g.position.set(b.cx + Math.cos(a) * b.rad, b.h + Math.sin(t * 3 + b.ph) * 0.15, b.cz + Math.sin(a * 1.3) * b.rad);
      b.g.lookAt(b.g.position.x + 10, b.g.position.y + 14, b.g.position.z + 10);
      const fl = Math.abs(Math.sin(t * 14 + b.ph));
      b.g.children.forEach((w) => { w.scale.x = 0.25 + fl * 0.75; });
    }
    const nk = Math.round(night * 20) / 20;
    if (nk !== lastNight) {
      lastNight = nk;
      for (const l of lamps) {
        if (l.halo) { l.halo.visible = night > 0.35; l.halo.material.opacity = 0.55 * night; } else l.emissiveIntensity = night > 0.3 ? 0.95 * night : 0;
      }
    }
    for (const b of basicMats) b.m.color.copy(b.base).multiply(light.basic);
  }

  // 镜头用来「看整座岛」的几个点
  const fitPoints = [[-HALF, 0, -HALF], [HALF, 0, HALF], [HALF, 0, -HALF], [-HALF, 0, HALF], [-HALF, -SLAB, HALF], [HALF, -SLAB, HALF], [HALF, -SLAB, -HALF], [0, 6, -HALF], [-HALF, 6, 0]];

  return { root, blocked, update, fitPoints, ground: top, insideIsland };
}

// 简单的几何合并（只合并位置和法线，用于草丛）
function mergeGeos(list) {
  let n = 0;
  const geos = list.map((g) => (g.index ? g.toNonIndexed() : g));
  for (const g of geos) n += g.attributes.position.count;
  const pos = new Float32Array(n * 3);
  const nor = new Float32Array(n * 3);
  let o = 0;
  for (const g of geos) {
    pos.set(g.attributes.position.array, o * 3);
    nor.set(g.attributes.normal.array, o * 3);
    o += g.attributes.position.count;
  }
  const out = new THREE.BufferGeometry();
  out.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  out.setAttribute('normal', new THREE.BufferAttribute(nor, 3));
  return out;
}
