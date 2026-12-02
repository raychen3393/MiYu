// 萌宠小农场 4.4 · 浮空生态岛屿：农场收成一块漂浮在云海上的切面浮岛
// 岛面是圆角方形（超椭圆），侧面露出分层的草皮 / 黑土 / 黄土 / 岩石，底下收成岩石尖底；
// 根须和藤蔓从断面垂下，池塘的小溪从岛边流成瀑布；周围有几块小浮石，下面是会随天色变色的云海。
import * as THREE from 'three';
import { TAU, rand, bakeStatic } from './kit.js';

// 更方的切面浮岛；后边收近一点，默认镜头就能看到围墙后面的断崖和云海
// 4.5.0：两档浮岛——标准岛（3×3 / 4×4）与开垦第 17 块后扩建的 5×5 大浮岛
export const ISLAND = { cx: 0, cz: 0.3, rx: 6.85, rzBack: 5.5, rzFront: 6.5, p: 5 };
export const ISLAND_BIG = { cx: 0, cz: 0.3, rx: 8.6, rzBack: 7.0, rzFront: 7.8, p: 5 };
export const EXPAND_SX = ISLAND_BIG.rx / ISLAND.rx;
export const EXPAND_SZ = ISLAND_BIG.rzBack / ISLAND.rzBack;
const N = 84;

function edgeR(a) {
  // 岛边轻微起伏，避免死板的几何形
  return 1 + Math.sin(a * 3 + 0.7) * 0.022 + Math.sin(a * 7 + 1.9) * 0.014 + (rand(Math.round(a * 100)) - 0.5) * 0.01;
}
function outline(a, isl = ISLAND) {
  const c = Math.cos(a);
  const s = Math.sin(a);
  const k = 2 / isl.p;
  const e = edgeR(a);
  const rz = s < 0 ? isl.rzBack : isl.rzFront;
  return [isl.cx + isl.rx * e * Math.sign(c) * Math.abs(c) ** k, isl.cz + rz * e * Math.sign(s) * Math.abs(s) ** k];
}
const CREEK = { x1: -4.85, z1: 3.6 };
export function nearCreek(x, z, w = 0.42, isl = ISLAND) {
  const sx = isl.rx / ISLAND.rx;
  const sz = isl.rzBack / ISLAND.rzBack;
  const cx1 = CREEK.x1 * sx;
  const cz1 = CREEK.z1 * sz;
  const [fx, fz] = outline(Math.atan2(0.82, -1), isl);
  const vx = fx - cx1, vz = fz - cz1;
  const u = Math.max(0, Math.min(1, ((x - cx1) * vx + (z - cz1) * vz) / (vx * vx + vz * vz)));
  return Math.hypot(x - (cx1 + vx * u), z - (cz1 + vz * u)) < w;
}
export function insideIsland(x, z, margin = 0.45, isl = ISLAND) {
  const u = Math.abs((x - isl.cx) / (isl.rx - margin));
  const v = Math.abs((z - isl.cz) / ((z < isl.cz ? isl.rzBack : isl.rzFront) - margin));
  return u ** isl.p + v ** isl.p < 0.96;
}

const BANDS = [
  // s: 相对岛边的缩放；y: 高度；c: 这一层往下的颜色；j: 岩石的凹凸程度
  { s: 1.0, y: -0.16, c: 0x6fae55, j: 0.0 },
  { s: 1.012, y: -0.32, c: 0x5f9a4a, j: 0.01 },
  { s: 0.99, y: -0.44, c: 0x6a4630, j: 0.02 },
  { s: 0.97, y: -1.02, c: 0x87593a, j: 0.03 },
  { s: 0.94, y: -1.16, c: 0xb47c50, j: 0.04 },
  { s: 0.89, y: -1.86, c: 0xa16a45, j: 0.06 },
  { s: 0.84, y: -2.02, c: 0x9497a6, j: 0.08 },
  { s: 0.67, y: -3.2, c: 0x83879a, j: 0.14 },
  { s: 0.43, y: -4.6, c: 0x737789, j: 0.18 },
  { s: 0.19, y: -6.0, c: 0x63677a, j: 0.2 },
];

function bandColor(i) { return new THREE.Color(BANDS[Math.min(i, BANDS.length - 1)].c); }

export function buildIsland(K, { high = true, expanded = false } = {}) {
  const isl = expanded ? ISLAND_BIG : ISLAND;
  const sx = isl.rx / ISLAND.rx;
  const sz = isl.rzBack / ISLAND.rzBack;
  const group = new THREE.Group();
  const anims = [];
  const ring = [];
  for (let k = 0; k < N; k++) ring.push(outline((k / N) * TAU, isl));

  // ---- 岛面：从中心往外一圈圈三角面，边缘往下圆一点
  {
    const fr = [0, 0.18, 0.36, 0.54, 0.7, 0.82, 0.9, 0.955, 1.0];
    const pos = [];
    const colA = [];
    const cA = new THREE.Color(0x92d071);
    const cB = new THREE.Color(0x7cbd5f);
    const cEdge = new THREE.Color(0x77b65a);
    const yAt = (f) => (f < 0.9 ? -0.02 : -0.02 - ((f - 0.9) / 0.1) ** 2 * 0.14);
    const P = (ri, k) => {
      const [ex, ez] = ring[k % N];
      const f = fr[ri];
      return [isl.cx + (ex - isl.cx) * f, yAt(f), isl.cz + (ez - isl.cz) * f];
    };
    const c = new THREE.Color();
    for (let ri = 0; ri < fr.length - 1; ri++) {
      for (let k = 0; k < N; k++) {
        const a = P(ri, k), b = P(ri, k + 1), cc = P(ri + 1, k + 1), d = P(ri + 1, k);
        const tris = ri === 0 ? [[a, cc, d]] : [[a, b, cc], [a, cc, d]];
        for (const t of tris) {
          c.copy(cA).lerp(cB, rand(ri * 131 + k * 7.1) * 0.7);
          if (fr[ri] > 0.85) c.lerp(cEdge, 0.5);
          c.multiplyScalar(0.97 + rand(k * 3.3 + ri) * 0.05);
          for (const v of t) { pos.push(...v); colA.push(c.r, c.g, c.b); }
        }
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(colA, 3));
    const uv = new Float32Array((pos.length / 3) * 2);
    for (let i = 0; i < pos.length / 3; i++) { uv[i * 2] = pos[i * 3] * 0.35; uv[i * 2 + 1] = pos[i * 3 + 2] * 0.35; }
    geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
    geo.computeVertexNormals();
    const mat = K.toon(0xffffff).clone();
    mat.vertexColors = true;
    if (mat.map) { mat.map = mat.map.clone(); mat.map.repeat.set(1, 1); mat.map.needsUpdate = true; }
    const top = new THREE.Mesh(geo, mat);
    top.receiveShadow = true;
    group.add(top);
  }

  // ---- 侧面断层：一圈圈往下收，分层上色，最后收成尖底
  {
    const rings = BANDS.map((b, bi) => ring.map(([ex, ez], k) => {
      const a = (k / N) * TAU;
      const jit = 1 + (rand(bi * 977 + k * 13.7) - 0.5) * 2 * b.j;
      const s = b.s * jit;
      const y = b.y + (bi > 5 ? (rand(bi * 31 + k * 5.3) - 0.5) * 0.22 : 0);
      return [isl.cx + (ex - isl.cx) * s + Math.cos(a) * 0.0, y, isl.cz + (ez - isl.cz) * s];
    }));
    const tip = [isl.cx + 0.35, expanded ? -8.5 : -7.7, isl.cz + 0.4];
    const pos = [];
    const colA = [];
    const c = new THREE.Color();
    const push = (v, col) => { pos.push(...v); colA.push(col.r, col.g, col.b); };
    for (let bi = 0; bi < rings.length - 1; bi++) {
      for (let k = 0; k < N; k++) {
        const a = rings[bi][k], b = rings[bi][(k + 1) % N], cc = rings[bi + 1][(k + 1) % N], d = rings[bi + 1][k];
        c.copy(bandColor(bi + (bi === 0 ? 0 : 0))).multiplyScalar(0.92 + rand(bi * 71 + k * 2.9) * 0.14);
        push(a, c); push(b, c); push(cc, c);
        push(a, c); push(cc, c); push(d, c);
      }
    }
    const last = rings[rings.length - 1];
    for (let k = 0; k < N; k++) {
      c.copy(bandColor(BANDS.length - 1)).multiplyScalar(0.9 + rand(k * 4.4) * 0.12);
      push(last[k], c); push(last[(k + 1) % N], c); push(tip, c);
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(colA, 3));
    const uv = new Float32Array((pos.length / 3) * 2);
    for (let i = 0; i < pos.length / 3; i++) { uv[i * 2] = (pos[i * 3] + pos[i * 3 + 2]) * 0.4; uv[i * 2 + 1] = pos[i * 3 + 1] * 0.5; }
    geo.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
    geo.computeVertexNormals();
    const mat = K.toon(0xffffff).clone();
    mat.vertexColors = true;
    mat.flatShading = true;
    const sides = new THREE.Mesh(geo, mat);
    sides.castShadow = false;
    sides.receiveShadow = true;
    group.add(sides);

    // 几根副尖岩，让底部更有层次
    const rock = K.toon(0x767a8c);
    const rockG = new THREE.Group();
    for (let i = 0; i < 6; i++) {
      const a = i * 1.05 + 0.4;
      const r = (1.6 + rand(i * 3.1) * 1.4) * sx;
      const h = 1.6 + rand(i * 5.7) * 1.8;
      rockG.add(K.mesh(K.cone(0.5 + rand(i) * 0.35, h, 5), rock, isl.cx + Math.cos(a) * r, -3.6 - rand(i * 2) * 0.9 - h / 2, isl.cz + Math.sin(a) * r * 0.8, { r: [Math.PI, a, 0], shadow: false }));
    }
    group.add(bakeStatic(rockG, 2));
  }

  // ---- 垂下来的根须和藤蔓（合批降 DrawCall）
  {
    const root = K.toon(0x5a3d29);
    const vine = K.toon(0x5c9e57);
    const leaf = K.toon(0x6fb35e);
    const hangG = new THREE.Group();
    for (let i = 0; i < 26; i++) {
      const k = Math.floor(rand(i * 7.7) * N);
      const [ex, ez] = ring[k];
      const a = (k / N) * TAU;
      const inx = isl.cx + (ex - isl.cx) * 0.965;
      const inz = isl.cz + (ez - isl.cz) * 0.965;
      const len = 0.4 + rand(i * 3.3) * 0.9;
      hangG.add(K.mesh(K.cone(0.035, len, 4), root, inx + Math.cos(a) * 0.02, -1.0 - len / 2, inz + Math.sin(a) * 0.02, { r: [Math.PI + (rand(i) - 0.5) * 0.3, 0, (rand(i * 2) - 0.5) * 0.3], shadow: false }));
    }
    for (let i = 0; i < 14; i++) {
      const k = Math.floor(rand(i * 11.3 + 2) * N);
      const [ex, ez] = ring[k];
      const a = (k / N) * TAU;
      const len = 0.5 + rand(i * 2.9) * 0.9;
      const vx = ex + Math.cos(a) * 0.08;
      const vz = ez + Math.sin(a) * 0.08;
      hangG.add(K.mesh(K.caps(0.018, len, 4), vine, vx, -0.2 - len / 2, vz, { shadow: false }));
      for (let j = 0; j < 4; j++) hangG.add(K.mesh(K.sph(0.05, 5, 3), leaf, vx + Math.cos(a + j) * 0.04, -0.3 - (j / 4) * len, vz + Math.sin(a + j) * 0.04, { s: [1, 0.5, 1], shadow: false }));
    }
    group.add(bakeStatic(hangG, 2));
  }

  // ---- 小溪 + 瀑布（升级版：连续弯曲流动水带 + 双层交错水帘 + 随天色变光）
  let fallMatA = null;
  let fallMatB = null;
  let creekMat = null;
  {
    const aFall = Math.atan2(0.82, -1);            // 左前角
    const [fx, fz] = outline(aFall, isl);
    const dir = new THREE.Vector2(fx - isl.cx, fz - isl.cz).normalize();
    const start = new THREE.Vector2(CREEK.x1 * sx, CREEK.z1 * sz);
    const end = new THREE.Vector2(fx - dir.x * 0.06, fz - dir.y * 0.06);

    // 连续弯曲小溪网格 + 流动水波贴图
    const cvW = document.createElement('canvas');
    cvW.width = 64; cvW.height = 128;
    const ctxW = cvW.getContext('2d');
    ctxW.fillStyle = '#5bb8e8';
    ctxW.fillRect(0, 0, 64, 128);
    for (let i = 0; i < 42; i++) {
      const x = rand(i * 4.1) * 64;
      const y = rand(i * 6.7) * 128;
      ctxW.strokeStyle = `rgba(235,250,255,${0.28 + rand(i) * 0.42})`;
      ctxW.lineWidth = 1.5 + rand(i * 2) * 2.5;
      ctxW.beginPath();
      ctxW.moveTo(x, y);
      ctxW.lineTo(x + (rand(i * 3) - 0.5) * 6, y + 18 + rand(i * 5) * 26);
      ctxW.stroke();
    }
    const creekTex = new THREE.CanvasTexture(cvW);
    creekTex.wrapS = creekTex.wrapT = THREE.RepeatWrapping;
    creekTex.colorSpace = THREE.SRGBColorSpace;
    creekTex.repeat.set(1, 2.2);

    creekMat = new THREE.MeshPhysicalMaterial({
      map: creekTex,
      color: 0x9ce0ff,
      roughness: 0.12,
      metalness: 0.08,
      clearcoat: 1.0,
      clearcoatRoughness: 0.08,
      emissive: new THREE.Color(0x2d7ab0),
      emissiveIntensity: 0.14,
      envMapIntensity: 1.6,
    });
    const segs = 14;
    const cPos = [];
    const cUv = [];
    const cIdx = [];
    const perp = new THREE.Vector2(-dir.y, dir.x);
    const stone = K.toon(0xd6cfc2);
    const stoneB = K.toon(0xb8b2a6);
    for (let i = 0; i <= segs; i++) {
      const u = i / segs;
      const sway = Math.sin(u * Math.PI * 1.6) * 0.12;
      const cx = start.x + (end.x - start.x) * u + perp.x * sway;
      const cz = start.y + (end.y - start.y) * u + perp.y * sway;
      const halfW = 0.24 + Math.sin(u * Math.PI) * 0.06 + u * 0.04;
      const y = 0.012 - (u > 0.85 ? ((u - 0.85) / 0.15) * 0.06 : 0);
      cPos.push(cx - perp.x * halfW, y, cz - perp.y * halfW);
      cPos.push(cx + perp.x * halfW, y, cz + perp.y * halfW);
      cUv.push(0, u * 2.5, 1, u * 2.5);
      if (i < segs) {
        const b = i * 2;
        cIdx.push(b, b + 1, b + 2, b + 1, b + 3, b + 2);
      }
      if (i % 2 === 0 && i < segs) {
        for (const sd of [-1, 1]) {
          const sr = 0.065 + rand(i * 3.1 + sd) * 0.045;
          group.add(K.mesh(K.sph(sr, 6, 4), (i + (sd > 0 ? 1 : 0)) % 2 ? stone : stoneB,
            cx + perp.x * sd * (halfW + 0.04), 0.025, cz + perp.y * sd * (halfW + 0.04),
            { s: [1.25, 0.58, 0.95], r: [0, rand(i * 7 + sd) * TAU, 0], shadow: false }));
        }
      }
    }
    const cGeo = new THREE.BufferGeometry();
    cGeo.setAttribute('position', new THREE.Float32BufferAttribute(cPos, 3));
    cGeo.setAttribute('uv', new THREE.Float32BufferAttribute(cUv, 2));
    cGeo.setIndex(cIdx);
    cGeo.computeVertexNormals();
    const creekMesh = new THREE.Mesh(cGeo, creekMat);
    creekMesh.receiveShadow = true;
    group.add(creekMesh);
    group.add(K.mesh(K.sph(0.22, 7, 5), stone, start.x - 0.18, 0.06, start.y - 0.12, { s: [1.3, 0.7, 1] }));

    // 双层瀑布纹理（主水幕 + 表层飞沫）
    const makeFallTex = (seedOff, bgAlpha, strokes) => {
      const cv = document.createElement('canvas');
      cv.width = 64; cv.height = 256;
      const ctx = cv.getContext('2d');
      ctx.fillStyle = `rgba(190,234,255,${bgAlpha})`;
      ctx.fillRect(0, 0, 64, 256);
      for (let i = 0; i < strokes; i++) {
        const x = rand(i * 2.1 + seedOff) * 64;
        ctx.strokeStyle = `rgba(255,255,255,${0.32 + rand(i * 3.7 + seedOff) * 0.58})`;
        ctx.lineWidth = 1.4 + rand(i + seedOff) * 3.2;
        const y0 = rand(i * 5.3 + seedOff) * 256;
        ctx.beginPath(); ctx.moveTo(x, y0); ctx.lineTo(x + (rand(i * 7 + seedOff) - 0.5) * 3, y0 + 28 + rand(i * 9 + seedOff) * 62); ctx.stroke();
      }
      const tx = new THREE.CanvasTexture(cv);
      tx.wrapS = tx.wrapT = THREE.RepeatWrapping;
      tx.repeat.set(1, 2.4);
      return tx;
    };
    const texA = makeFallTex(0, 0.58, 75);
    const texB = makeFallTex(50, 0.12, 48);
    fallMatA = new THREE.MeshBasicMaterial({ map: texA, color: 0xdff5ff, transparent: true, opacity: 0.88, depthWrite: false, side: THREE.DoubleSide, fog: true });
    fallMatB = new THREE.MeshBasicMaterial({ map: texB, color: 0xffffff, transparent: true, opacity: 0.65, depthWrite: false, side: THREE.DoubleSide, blending: THREE.AdditiveBlending, fog: true });
    fallMatA.userData.outlineParameters = { visible: false };
    fallMatB.userData.outlineParameters = { visible: false };

    const fallH = 6.4;
    const makeCurtain = (w, zOff, mat) => {
      const mesh = new THREE.Mesh(new THREE.PlaneGeometry(w, fallH, 2, 10), mat);
      const fp = mesh.geometry.attributes.position;
      for (let i = 0; i < fp.count; i++) {
        const y = fp.getY(i);
        const u = Math.max(0, (fallH / 2 - y) / fallH);
        fp.setZ(i, Math.sqrt(u) * 0.58 + zOff);
        fp.setX(i, fp.getX(i) * (1 + u * 0.85));
      }
      mesh.geometry.computeVertexNormals();
      mesh.position.set(fx + dir.x * 0.04, -0.08 - fallH / 2, fz + dir.y * 0.04);
      mesh.rotation.y = Math.atan2(dir.x, dir.y);
      return mesh;
    };
    group.add(makeCurtain(0.46, 0, fallMatA));
    group.add(makeCurtain(0.42, 0.05, fallMatB));

    const foamM = K.toon(0xffffff, { noBrush: true, emissive: 0xdff5ff, emissiveIntensity: 0.2 });
    const foams = [];
    for (let i = 0; i < 5; i++) {
      const fm = K.mesh(K.sph(0.085, 6, 4), foamM, fx + (rand(i) - 0.5) * 0.34, -0.02, fz + (rand(i * 3) - 0.5) * 0.24, { s: [1.1, 0.55, 1], shadow: false });
      group.add(fm);
      foams.push(fm);
    }
    const mistM = new THREE.MeshBasicMaterial({ color: 0xeef8ff, transparent: true, opacity: 0.34, depthWrite: false });
    const mist = [];
    for (let i = 0; i < 8; i++) {
      const m = new THREE.Mesh(K.sph(0.42, 8, 6), mistM);
      m.position.set(fx + dir.x * 0.65 + (rand(i) - 0.5) * 0.95, -fallH - 0.2, fz + dir.y * 0.65 + (rand(i * 2) - 0.5) * 0.95);
      group.add(m);
      mist.push(m);
    }
    anims.push((t) => {
      creekTex.offset.y = -(t * 0.55) % 1;
      texA.offset.y = (t * 0.95) % 1;
      texB.offset.y = (t * 1.45) % 1;
      foams.forEach((f, i) => { f.scale.setScalar(0.85 + Math.sin(t * 5 + i * 1.7) * 0.22); });
      mist.forEach((m, i) => {
        const k = (t * 0.24 + i / 8) % 1;
        m.scale.setScalar(0.55 + k * 1.35);
        m.position.y = -fallH - 0.35 + k * 0.75;
      });
    });
  }

  // ---- 周围的小浮石 + 远方悬浮副岛群（拉出电影纵深）
  {
    const rock = K.toon(0xa9adbd);
    const rockFar = K.toon(0xb4bccd);
    const soil = K.toon(0x8f6140);
    const turf = K.toon(0x86c565);
    const spots = [
      [-10.8, -1.5, -1.6, 0.95], [10.6, -3.2, -1.2, 0.85], [11.8, 3.4, -2.4, 0.65], [-11.6, 4.2, -2.8, 0.6],
      // 远景副岛都压低到岛面以下、浮在云海里；不再放在正后方高处（默认镜头里会露出一个深色倒三角）
      [-19.5, -12.5, -3.2, 1.5], [20.5, -11.0, -3.6, 1.4], [-24.0, 6.5, -3.8, 1.2],
    ];
    spots.forEach(([x, z, y, s], i) => {
      const far = i >= 4;
      const g = new THREE.Group();
      g.add(K.mesh(K.cone(0.95, 2.0, 6), far ? rockFar : rock, 0, -1.18, 0, { r: [Math.PI, i, 0], shadow: false }));
      g.add(K.mesh(K.cyl(0.98, 0.92, 0.28, 7), soil, 0, -0.16, 0, { shadow: false }));
      g.add(K.mesh(K.cyl(1.02, 0.98, 0.13, 7), turf, 0, 0.02, 0, { shadow: !far }));
      if (far) {
        // 远景浮岛剪影：两三棵迷你低多边形松树
        for (let k = 0; k < 3; k++) {
          const px = (k - 1) * 0.36;
          const pz = (k % 2 - 0.5) * 0.28;
          g.add(K.mesh(K.cyl(0.05, 0.07, 0.32, 5), K.toon(0x6e4f37), px, 0.22, pz, { shadow: false }));
          g.add(K.mesh(K.cone(0.32, 0.72, 6), K.toon(k % 2 ? 0x55a066 : 0x64b370), px, 0.68, pz, { shadow: false }));
        }
      } else if (i % 2 === 0) {
        g.add(K.mesh(K.cyl(0.07, 0.1, 0.5, 5), K.toon(0x7a5a3c), 0.15, 0.3, 0));
        g.add(K.mesh(K.sph(0.38, 7, 5), K.toon(0x5fae63), 0.15, 0.7, 0));
      } else {
        g.add(K.mesh(K.sph(0.22, 6, 4), K.toon(0x6cb85e), -0.25, 0.15, 0.1));
        g.add(K.mesh(K.sph(0.05, 5, 3), K.toon(0xffb3c6), -0.2, 0.33, 0.15));
      }
      const px = expanded && !far ? x * 1.18 : x;
      const pz = expanded && !far ? z * 1.14 : z;
      g.position.set(px, y, pz);
      g.scale.setScalar(s);
      group.add(g);
      anims.push((t) => {
        g.position.y = y + Math.sin(t * (far ? 0.28 : 0.45) + i * 1.7) * (far ? 0.28 : 0.18);
        g.rotation.y = Math.sin(t * 0.08 + i) * 0.14;
      });
    });
  }

  // ---- 云海：一大片缓慢漂移的云团 + 云海底色，随天色变色
  const sea = new THREE.Group();
  {
    const ico = new THREE.IcosahedronGeometry(1, high ? 2 : 1);
    const cloudM = K.toon(0xffffff, { noBrush: true, roughness: 1 }).clone();
    cloudM.vertexColors = false;
    cloudM.flatShading = !K.CLAY;
    cloudM.emissive = new THREE.Color(0xffffff);
    cloudM.emissiveIntensity = 0.18;
    const NC = high ? 320 : 150;
    const clouds = new THREE.InstancedMesh(ico, cloudM, NC);
    clouds.castShadow = false;
    clouds.receiveShadow = false;
    clouds.frustumCulled = false;
    const d = new THREE.Object3D();
    let ci = 0;
    for (let c = 0; ci < NC; c++) {
      const a = rand(c * 3.7) * TAU;
      const r = 19 + rand(c * 5.1) ** 0.72 * 64;
      const cx = Math.cos(a) * r;
      const cz = Math.sin(a) * r;
      const cy = -8.6 - rand(c * 2.3) * 2.2 + Math.min(1, r / 68) * 1.4;
      const big = 1.0 + rand(c * 7.9) * 1.25 + r * 0.028;
      const puffs = 3 + Math.floor(rand(c * 1.3) * 3);
      for (let p = 0; p < puffs && ci < NC; p++, ci++) {
        const pa = rand(c * 11 + p) * TAU;
        const pr = big * (0.4 + rand(c * 13 + p) * 0.7);
        d.position.set(cx + Math.cos(pa) * pr, cy + rand(c * 17 + p) * big * 0.35, cz + Math.sin(pa) * pr * 0.7);
        const sc = big * (0.55 + rand(c * 19 + p) * 0.5);
        d.scale.set(sc, sc * 0.62, sc);
        d.rotation.set(0, pa, 0);
        d.updateMatrix();
        clouds.setMatrixAt(ci, d.matrix);
      }
    }
    sea.add(clouds);
    const baseM = new THREE.MeshBasicMaterial({ color: 0xeef4fb, fog: true });
    const base = new THREE.Mesh(new THREE.CircleGeometry(170, 48), baseM);
    base.rotation.x = -Math.PI / 2;
    base.position.y = -9.2;
    sea.add(base);
    sea.userData = { cloudM, baseM };
  }
  group.add(sea);

  const cHor = new THREE.Color();
  const cKey = new THREE.Color();
  function update(t, S) {
    anims.forEach(fn => fn(t));
    sea.rotation.y = t * 0.004;
    if (S) {
      cHor.set(S.hor);
      cKey.set(S.keyCol);
      const { cloudM, baseM } = sea.userData;
      cloudM.emissive.copy(cHor).lerp(cKey, 0.22).lerp(new THREE.Color(0xffffff), 0.18 * (1 - S.star));
      cloudM.emissiveIntensity = 0.02 + 0.08 * (1 - S.star);
      cloudM.color.setHex(0xf4f8ff).lerp(cHor, 0.28 + 0.45 * S.star);
      baseM.color.copy(cHor).lerp(new THREE.Color(0x7cb8e8), 0.25 * (1 - S.star)).multiplyScalar(0.62 + 0.3 * (1 - S.star));
      if (fallMatA) fallMatA.color.setHex(0xdff5ff).lerp(cHor, 0.32);
      if (fallMatB) fallMatB.color.setHex(0xffffff).lerp(cKey, 0.25);
      if (creekMat) creekMat.emissive.setHex(0x2d7ab0).lerp(cHor, 0.35);
    }
  }

  return { group, inside: (x, z) => insideIsland(x, z, 0.45, isl) && !nearCreek(x, z, 0.42, isl), update };
}
