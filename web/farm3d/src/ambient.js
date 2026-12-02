// 萌宠小农场 4.4 · 环境细节与小生命（全部实例化绘制：几千根草只占几次绘制）
// 随风摆动的草丛、小野花、小石子；白天蝴蝶与远处飞鸟，傍晚到夜里萤火虫，空中飘落的花瓣。
import * as THREE from 'three';
import { TAU, rand } from './kit.js';

const AVOID = [
  { x: 0, z: 0.3, hx: 2.75, hz: 2.6 },          // 农田
  { x: -3.7, z: -2.9, hx: 1.5, hz: 1.2 },       // 房子
  { x: -4.15, z: 2.95, hx: 1.0, hz: 0.8 },      // 池塘
  { x: 3.85, z: -0.85, hx: 0.6, hz: 0.6 },      // 看家小屋
];
const avoid = (x, z) => AVOID.some(a => Math.abs(x - a.x) < a.hx && Math.abs(z - a.z) < a.hz);

function instanced(geo, mat, n) {
  const m = new THREE.InstancedMesh(geo, mat, n);
  m.castShadow = false;
  m.receiveShadow = true;
  m.frustumCulled = false;
  return m;
}

let blocked = avoid;
export function createAmbient(K, { high = true, inside = null, grass: withGrass = false } = {}) {
  const out = inside ? (x, z) => !inside(x, z) : () => false;
  blocked = (x, z) => avoid(x, z) || out(x, z);
  const root = new THREE.Group();
  const dummy = new THREE.Object3D();
  const col = new THREE.Color();

  // 草丛：每簇 5 片细叶，根部深、叶尖浅（顶点色渐变），法线朝上让草和地面受光一致，看起来更柔
  const bladeGeo = (() => {
    const pos = [];
    const colA = [];
    const nrm = [];
    for (let k = 0; k < 5; k++) {
      const a = k * 1.26 + 0.4;
      const lean = 0.18 + (k % 3) * 0.08;
      const h = 0.15 + (k % 2) * 0.06 + (k === 2 ? 0.05 : 0);
      const w = 0.016;
      const ox = Math.cos(a) * 0.035;
      const oz = Math.sin(a) * 0.035;
      const tx = ox + Math.cos(a) * lean * h;
      const tz = oz + Math.sin(a) * lean * h;
      const px = -Math.sin(a) * w;
      const pz = Math.cos(a) * w;
      // 两段：下宽上尖，中间略弯
      const mx = ox + (tx - ox) * 0.45;
      const mz = oz + (tz - oz) * 0.45;
      const my = h * 0.55;
      const quad = [
        [ox - px, 0, oz - pz], [ox + px, 0, oz + pz], [mx + px * 0.7, my, mz + pz * 0.7],
        [ox - px, 0, oz - pz], [mx + px * 0.7, my, mz + pz * 0.7], [mx - px * 0.7, my, mz - pz * 0.7],
        [mx - px * 0.7, my, mz - pz * 0.7], [mx + px * 0.7, my, mz + pz * 0.7], [tx, h, tz],
      ];
      const shade = [0.62, 0.62, 0.9, 0.62, 0.9, 0.9, 0.9, 0.9, 1.18];
      quad.forEach((v, i) => { pos.push(...v); colA.push(shade[i], shade[i], shade[i] * 0.92); nrm.push(0, 1, 0); });
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pos, 3));
    geo.setAttribute('normal', new THREE.Float32BufferAttribute(nrm, 3));
    geo.setAttribute('color', new THREE.Float32BufferAttribute(colA, 3));
    geo.setAttribute('uv', new THREE.Float32BufferAttribute(new Float32Array((pos.length / 3) * 2), 2));
    return geo;
  })();
  const grassMat = K.toon(0xffffff, { noBrush: true, roughness: 0.94, envMapIntensity: 0.28 }).clone();
  grassMat.flatShading = false;
  grassMat.vertexColors = true;
  grassMat.side = THREE.DoubleSide;
  const NG = high ? 3400 : 1400;
  const grass = instanced(bladeGeo, grassMat, NG);
  const tufts = [];
  let gi = 0;
  for (let i = 0; gi < NG && i < NG * 3; i++) {
    // 靠近农田、小路和墙根的地方更密
    const r = Math.pow(rand(i * 1.31), 0.8) * (inside ? 8.4 : 15);
    const a = rand(i * 2.77) * TAU;
    const x = Math.cos(a) * r * 1.15;
    const z = Math.sin(a) * r;
    if (blocked(x, z)) continue;
    const s = K.CLAY ? 0.5 + rand(i * 5.1) * 0.45 : 0.75 + rand(i * 5.1) * 0.85;
    tufts.push({ x, z, s, ph: rand(i * 7.3) * TAU });
    col.setHSL(0.255 + rand(i * 3.3) * 0.06, 0.44 + rand(i) * 0.14, (K.CLAY ? 0.58 : K.STYLIZED ? 0.42 : 0.5) + rand(i * 9.1) * 0.1);
    grass.setColorAt(gi, col);
    gi++;
  }
  grass.count = gi;
  if (withGrass) root.add(grass);   // 4.4.4 默认不要高草丛：太乱、抢菜地视线，还是锯齿的重灾区

  // 地面柔和色块：一张手绘感的贴花（浅黄绿的阳光斑、深一点的苜蓿丛、小路旁的泥土），边缘渐隐
  {
    const cv = document.createElement('canvas');
    cv.width = cv.height = 512;
    const ctx = cv.getContext('2d');
    const blob = (x, y, r, c) => {
      const gr = ctx.createRadialGradient(x, y, 0, x, y, r);
      gr.addColorStop(0, c);
      gr.addColorStop(1, c.replace(/[\d.]+\)$/, '0)'));
      ctx.fillStyle = gr;
      ctx.beginPath(); ctx.arc(x, y, r, 0, TAU); ctx.fill();
    };
    for (let i = 0; i < 70; i++) blob(rand(i * 1.9) * 512, rand(i * 2.3) * 512, 18 + rand(i * 3.1) * 46, `rgba(246,250,196,${0.16 + rand(i) * 0.14})`);
    for (let i = 0; i < 55; i++) blob(rand(i * 4.7) * 512, rand(i * 5.9) * 512, 10 + rand(i * 6.1) * 30, `rgba(58,112,52,${0.12 + rand(i * 2) * 0.12})`);
    for (let i = 0; i < 26; i++) blob(150 + rand(i * 7.7) * 220, 380 + rand(i * 8.3) * 90, 6 + rand(i * 9.9) * 16, `rgba(190,150,104,${0.14 + rand(i * 3) * 0.12})`);
    ctx.globalCompositeOperation = 'destination-in';
    const fade = ctx.createRadialGradient(256, 256, 120, 256, 256, 256);
    fade.addColorStop(0, 'rgba(0,0,0,1)');
    fade.addColorStop(1, 'rgba(0,0,0,0)');
    ctx.fillStyle = fade;
    ctx.fillRect(0, 0, 512, 512);
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    const decal = new THREE.Mesh(
      new THREE.PlaneGeometry(inside ? 13 : 17, inside ? 11.5 : 15),
      new THREE.MeshStandardMaterial({ map: tex, transparent: true, depthWrite: false, roughness: 1, polygonOffset: true, polygonOffsetFactor: -2, polygonOffsetUnits: -2 }),
    );
    decal.material.userData.outlineParameters = { visible: false };
    decal.rotation.x = -Math.PI / 2;
    decal.position.set(0, 0.004, 0.4);
    decal.receiveShadow = true;
    decal.renderOrder = -1;
    root.add(decal);
  }

  // 苜蓿小丛、树下的落叶、小蘑菇
  {
    const clover = instanced(K.sph(0.05, 6, 4), K.toon(0xffffff, { noBrush: true }), high ? 260 : 110);
    let ci = 0;
    for (let i = 0; ci < clover.count && i < 1200; i++) {
      const cx = (rand(i * 3.7) - 0.5) * 22;
      const cz = (rand(i * 4.9) - 0.5) * 17;
      if (blocked(cx, cz)) continue;
      for (let k = 0; k < 3 && ci < clover.count; k++, ci++) {
        const a = k * 2.09 + i;
        dummy.position.set(cx + Math.cos(a) * 0.05, 0.03, cz + Math.sin(a) * 0.05);
        dummy.scale.set(1, 0.3, 1);
        dummy.rotation.set(0, a, 0);
        dummy.updateMatrix();
        clover.setMatrixAt(ci, dummy.matrix);
        clover.setColorAt(ci, col.setHSL(0.3, 0.42, 0.42 + rand(i + k) * 0.08));
      }
    }
    clover.count = ci;
    root.add(clover);

    const trees = [[4.55, -3.35], [-4.9, -3.9], [4.85, 3.0]];
    const leaves = instanced(K.sph(0.045, 5, 3), K.toon(0xffffff, { noBrush: true }), 60);
    const lcols = [0xf2a65a, 0xe8c25a, 0xd9774a, 0xc9a85a];
    for (let i = 0; i < 60; i++) {
      const [tx, tz] = trees[i % 3];
      const a = rand(i * 2.2) * TAU;
      const r = 0.35 + rand(i * 3.3) * 0.9;
      dummy.position.set(tx + Math.cos(a) * r, 0.012, tz + Math.sin(a) * r);
      dummy.scale.set(1.2, 0.12, 0.7);
      dummy.rotation.set(0, a, 0);
      dummy.updateMatrix();
      leaves.setMatrixAt(i, dummy.matrix);
      leaves.setColorAt(i, col.set(lcols[i % 4]));
    }
    root.add(leaves);

    const capM = K.toon(0xff8a7a);
    const dotM = K.toon(0xfff8f0, { noBrush: true });
    const stemM = K.toon(0xf4ead8);
    const spots = [[-5.3, 1.9], [5.2, -1.9], [3.9, 3.7], [-5.6, -2.6]];
    spots.forEach(([mx, mz], j) => {
      for (let k = 0; k < 3; k++) {
        const s = 0.7 + rand(j * 5 + k) * 0.6;
        const m = new THREE.Group();
        m.add(K.mesh(K.cyl(0.025, 0.03, 0.08, 6), stemM, 0, 0.04, 0));
        m.add(K.mesh(K.hemi(0.065, 8), capM, 0, 0.075, 0));
        for (let d = 0; d < 3; d++) m.add(K.mesh(K.sph(0.012, 4, 3), dotM, Math.cos(d * 2.1) * 0.035, 0.12, Math.sin(d * 2.1) * 0.035, { shadow: false }));
        m.position.set(mx + (k - 1) * 0.12, 0, mz + (k % 2) * 0.1);
        m.scale.setScalar(s);
        root.add(m);
      }
    });
  }

  // 小野花（白 / 黄 / 粉 / 淡紫）
  const flowerGeo = K.sph(0.035, 6, 4);
  const NF = high ? 420 : 200;
  const flowers = instanced(flowerGeo, K.toon(0xffffff, { noBrush: true }), NF);
  const fcols = [0xffffff, 0xffe680, 0xffb3c6, 0xd0bfff, 0xfff0d6];
  let fi = 0;
  for (let i = 0; fi < NF && i < NF * 4; i++) {
    const r = 3 + Math.sqrt(rand(i * 4.7)) * 13;
    const a = rand(i * 6.1) * TAU;
    const x = Math.cos(a) * r * 1.1;
    const z = Math.sin(a) * r;
    if (blocked(x, z)) continue;
    dummy.position.set(x, 0.17 + rand(i) * 0.05, z);
    dummy.scale.set(1, 0.6, 1);
    dummy.rotation.set(0, 0, 0);
    dummy.updateMatrix();
    flowers.setMatrixAt(fi, dummy.matrix);
    flowers.setColorAt(fi, col.set(fcols[i % fcols.length]));
    fi++;
  }
  flowers.count = fi;
  root.add(flowers);

  // 小石子
  const NP = high ? 160 : 70;
  const pebbles = instanced(K.sph(0.06, 6, 4), K.toon(0xd9d2c5), NP);
  let pi = 0;
  for (let i = 0; pi < NP && i < NP * 4; i++) {
    const r = 2.5 + rand(i * 8.3) * 12;
    const a = rand(i * 3.9) * TAU;
    const x = Math.cos(a) * r;
    const z = Math.sin(a) * r * 0.85;
    if (blocked(x, z)) continue;
    const s = 0.5 + rand(i * 2) * 1.2;
    dummy.position.set(x, 0.01, z);
    dummy.scale.set(s, s * 0.45, s * 0.8);
    dummy.rotation.set(0, rand(i) * TAU, 0);
    dummy.updateMatrix();
    pebbles.setMatrixAt(pi, dummy.matrix);
    pebbles.setColorAt(pi, col.setHSL(0.08, 0.08, 0.72 + rand(i * 5) * 0.14));
    pi++;
  }
  pebbles.count = pi;
  root.add(pebbles);

  // 蝴蝶（白天）
  const wingM = [K.toon(0xffd6e7, { noBrush: true }), K.toon(0xfff1a8, { noBrush: true }), K.toon(0xd6e9ff, { noBrush: true })];
  const butterflies = [];
  for (let i = 0; i < 7; i++) {
    const b = new THREE.Group();
    const wl = new THREE.Group();
    const wr = new THREE.Group();
    const w = K.mesh(K.sph(0.06, 6, 4), wingM[i % 3], 0.055, 0, 0, { s: [1, 0.12, 0.75], shadow: false });
    wl.add(w);
    wr.add(w.clone());
    wr.scale.x = -1;
    b.add(wl, wr, K.mesh(K.caps(0.008, 0.05, 4), K.toon(0x3b2d26), 0, 0, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    b.userData = { wl, wr, cx: (rand(i * 3) - 0.5) * 9, cz: (rand(i * 5) - 0.5) * 7, r: 0.6 + rand(i) * 1.2, sp: 0.35 + rand(i * 2) * 0.3 };
    butterflies.push(b);
    root.add(b);
  }

  // 远处飞鸟（V 字小剪影绕圈）
  const birdM = K.toon(0x4a5068, { noBrush: true });
  const birds = [];
  for (let i = 0; i < 6; i++) {
    const b = new THREE.Group();
    for (const s of [-1, 1]) b.add(K.mesh(K.box(0.36, 0.02, 0.08, 0.005), birdM, s * 0.16, 0, 0, { r: [0, 0, s * 0.35], shadow: false }));
    b.userData = { r: 22 + i * 2.2, y: 15 + rand(i) * 4, ph: i * 0.45, sp: 0.05 + rand(i * 3) * 0.015 };   // 远远地绕圈，不再从镜头前飞过
    birds.push(b);
    root.add(b);
  }

  // 萤火虫 + 花瓣（共用一个实例化网格，按时段分配）
  const NM = 90;
  const motes = instanced(K.sph(0.035, 5, 3), new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.9, depthWrite: false }), NM);
  motes.material.userData.outlineParameters = { visible: false };
  root.add(motes);

  function update(t, S) {
    const wind = Math.sin(t * 0.6) * 0.5 + 0.5;
    // 草：按簇整体轻轻摆动（每 2 帧更新一半，节省 CPU）
    if (!withGrass) tufts.length = 0;
    const half = Math.abs(Math.floor(t * 30)) % 2;
    for (let i = half; i < tufts.length; i += 2) {
      const g = tufts[i];
      dummy.position.set(g.x, 0, g.z);
      dummy.rotation.set(Math.sin(t * 1.6 + g.ph + g.x * 0.3) * 0.12 * (0.6 + wind), g.ph, Math.cos(t * 1.3 + g.ph) * 0.06);
      dummy.scale.setScalar(g.s);
      dummy.updateMatrix();
      grass.setMatrixAt(i, dummy.matrix);
    }
    grass.instanceMatrix.needsUpdate = true;

    const day = S ? Math.max(0, 1 - S.star * 1.6) : 1;
    const night = S ? Math.min(1, S.star * 1.2 + S.lamp * 0.3) : 0;
    butterflies.forEach((b, i) => {
      const u = b.userData;
      b.visible = day > 0.2;
      const a = t * u.sp + i;
      b.position.set(u.cx + Math.cos(a) * u.r + Math.sin(a * 2.3) * 0.3, 0.55 + Math.sin(t * 1.7 + i) * 0.25, u.cz + Math.sin(a) * u.r);
      b.rotation.y = -a;
      const flap = Math.sin(t * 18 + i) * 0.9;
      u.wl.rotation.z = flap;
      u.wr.rotation.z = -flap;
    });
    birds.forEach((b) => {
      const u = b.userData;
      b.visible = day > 0.3;
      const a = t * u.sp + u.ph;
      b.position.set(Math.cos(a) * u.r, u.y + Math.sin(t * 0.8 + u.ph) * 0.4, Math.sin(a) * u.r * 0.6 - 30);
      b.rotation.y = -a;
      b.children.forEach((w, k) => { w.rotation.z = (k ? 1 : -1) * (0.35 + Math.sin(t * 6 + u.ph) * 0.3); });
    });
    let n = 0;
    const nFire = Math.round(55 * night);
    for (let k = 0; k < nFire && n < NM; k++, n++) {
      const x = (rand(k * 4.1) - 0.5) * 12 + Math.sin(t * 0.5 + k) * 0.4;
      const z = (rand(k * 6.3) - 0.5) * 10 + Math.cos(t * 0.43 + k * 2) * 0.4;
      const y = 0.4 + rand(k * 8.8) * 1.5 + Math.sin(t * 0.9 + k) * 0.15;
      const g = 0.35 + 0.65 * (0.5 + 0.5 * Math.sin(t * 3 + k * 1.3));
      dummy.position.set(x, y, z);
      dummy.scale.setScalar(g);
      dummy.rotation.set(0, 0, 0);
      dummy.updateMatrix();
      motes.setMatrixAt(n, dummy.matrix);
      motes.setColorAt(n, col.setRGB(0.85 * g + 0.15, 1.0 * g, 0.55 * g));
    }
    const nPetal = Math.round(26 * day);
    for (let k = 0; k < nPetal && n < NM; k++, n++) {
      const u = (t * 0.06 + rand(k * 2.9)) % 1;
      const x = (rand(k * 1.7) - 0.5) * 14 + Math.sin(t * 0.7 + k) * 0.6 + u * 2;
      const z = (rand(k * 3.3) - 0.5) * 10 + Math.cos(t * 0.5 + k) * 0.4;
      dummy.position.set(x, 4.2 - u * 4.1, z);
      dummy.scale.set(0.9, 0.25, 0.7);
      dummy.rotation.set(t * 2 + k, t + k, 0);
      dummy.updateMatrix();
      motes.setMatrixAt(n, dummy.matrix);
      motes.setColorAt(n, col.set(k % 3 ? 0xffd1e0 : 0xfff4f8));
    }
    motes.count = n;
    motes.instanceMatrix.needsUpdate = true;
    if (motes.instanceColor) motes.instanceColor.needsUpdate = true;
  }

  return { root, update };
}
