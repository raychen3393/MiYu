// 萌宠小农场 4.6.3 · 全 19 件软陶微缩装饰重做与四档情绪价值特效（纯代码建模，零外部资源，严禁真实光源与 pow 写法）
// 发光全部采用自发光材质（emissive + reg.night）+ K.halo 柔光晕 + InstancedMesh 实例化粒子，中低配流畅且零黑屏风险。
import * as THREE from 'three';
import { TAU, rand } from './kit.js';

const WOOD = 0xc98b56;
const WOOD_DARK = 0x8a5a3b;
const CREAM = 0xfff1d6;
const GOLD_HEX = 0xffcf52;

// ---------------------------------------------------------------- 奇观档共用：底座淡金稀有光环 + 落地冲击波 + 点击彩蛋驱动器
function attachWonderAura(K, reg, g, radius = 0.82, { yBase = 0.035, skipBaseRing = false } = {}) {
  const goldGlow = K.toon(0xffe680, { emissive: 0xffc933, emissiveIntensity: 0.55, noBrush: true }).clone();
  reg.night(goldGlow, 0.55, 2.35);

  let outerRing = null;
  let innerRing = null;
  const ringDots = [];
  if (!skipBaseRing) {
    outerRing = K.mesh(K.tor(radius, 0.024, 32), goldGlow, 0, yBase, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
    innerRing = K.mesh(K.tor(radius * 0.86, 0.013, 28), K.toon(0xfff5c0, { emissive: 0xffe066, emissiveIntensity: 0.4, noBrush: true }), 0, yBase + 0.01, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
    g.add(outerRing, innerRing);
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * TAU;
      const d = K.mesh(new THREE.OctahedronGeometry(0.036, 0), goldGlow, Math.cos(a) * radius, yBase + 0.05, Math.sin(a) * radius, { shadow: false });
      d.userData = { a };
      g.add(d);
      ringDots.push(d);
    }
  }

  // 落地 / 点击星环扩散冲击波（纤细双层星环）+ 12 颗飞升金星
  const waveMat = new THREE.MeshBasicMaterial({
    color: 0xffe066, transparent: true, opacity: 0.0, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  waveMat.userData.outlineParameters = { visible: false };
  const wave = new THREE.Group();
  const waveOuter = new THREE.Mesh(new THREE.RingGeometry(0.90, 0.96, 44), waveMat);
  const waveInner = new THREE.Mesh(new THREE.RingGeometry(0.70, 0.74, 40), waveMat);
  waveOuter.rotation.x = -Math.PI / 2;
  waveInner.rotation.x = -Math.PI / 2;
  wave.add(waveOuter, waveInner);
  wave.position.y = yBase + 0.05;
  wave.visible = false;
  g.add(wave);

  const N_BURST = 12;
  const burstMat = K.toon(0xfff5b8, { emissive: 0xffd43b, emissiveIntensity: 1.6, noBrush: true });
  const burst = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.058, 0), burstMat, N_BURST);
  burst.frustumCulled = false;
  burst.visible = false;
  g.add(burst);

  const state = { landT0: -99, eggT0: -99 };
  const dummy = new THREE.Object3D();

  g.userData.isWonder = true;
  g.userData.playLand = (t) => { state.landT0 = t; };
  g.userData.triggerEgg = (t) => { state.eggT0 = t; state.landT0 = t; };

  function update(t) {
    const eggAge = t - state.eggT0;
    const eggBoost = (eggAge >= 0 && eggAge < 3.2) ? Math.sin((eggAge / 3.2) * Math.PI) : 0;

    if (outerRing) {
      const pulse = 1 + Math.sin(t * 2.2) * 0.025 + eggBoost * 0.08;
      outerRing.scale.set(pulse, pulse, 1);
      innerRing.rotation.z = -t * 0.45;
      for (let i = 0; i < ringDots.length; i++) {
        const d = ringDots[i];
        const a = d.userData.a + t * (0.45 + eggBoost * 1.4);
        d.position.set(Math.cos(a) * radius, yBase + 0.06 + Math.sin(t * 2.8 + i) * 0.04 + eggBoost * 0.16, Math.sin(a) * radius);
        d.rotation.y = t * 2.2 + i;
        d.scale.setScalar(0.85 + Math.sin(t * 3.5 + i) * 0.25 + eggBoost * 0.65);
      }
    }

    const landAge = t - state.landT0;
    if (landAge >= 0 && landAge < 1.55) {
      const u = landAge / 1.55;
      const ease = 1 - (1 - u) * (1 - u);
      wave.visible = true;
      wave.scale.setScalar(0.62 + ease * (radius * 1.9 + 0.85));
      waveMat.opacity = (1 - u) * 0.66;
      burst.visible = true;
      for (let i = 0; i < N_BURST; i++) {
        const a = (i / N_BURST) * TAU + ease * 1.1;
        const rr = radius * 0.45 + ease * (radius * 1.1 + 0.45);
        dummy.position.set(Math.cos(a) * rr, yBase + Math.sin(u * Math.PI) * 1.35 + (i % 3) * 0.12, Math.sin(a) * rr);
        dummy.rotation.set(t * 4 + i, t * 3 + i, 0);
        dummy.scale.setScalar(Math.max(0.01, (1 - u) * 1.35));
        dummy.updateMatrix();
        burst.setMatrixAt(i, dummy.matrix);
      }
      burst.instanceMatrix.needsUpdate = true;
    } else {
      wave.visible = false;
      burst.visible = false;
    }
    return eggBoost;
  }

  return { update };
}

// =========================================================================
// 入门档（≤ 5 万）：造型干净，每件均有流畅小动效
// =========================================================================

// 1) 🚩 庆典三角彩旗（2.4 万：抬高灯杆避开 3 座展台，波浪彩旗 + 暖金灯珠）
export function buildBunting(K, reg, half = 2.38) {
  const g = new THREE.Group();
  const poleM = K.toon(WOOD_DARK);
  const knobM = K.toon(GOLD_HEX, { metalness: 0.6, roughness: 0.3 });
  for (const sx of [-1, 1]) {
    g.add(K.mesh(K.cyl(0.036, 0.048, 1.44, 8), poleM, sx * half, 0.72, 0));
    g.add(K.mesh(K.sph(0.065, 9, 7), knobM, sx * half, 1.46, 0));
    g.add(K.mesh(K.cyl(0.085, 0.10, 0.09, 8), K.toon(0xd9d2c5), sx * half, 0.045, 0));
  }
  const cols = [0xff6b8a, 0xffb347, 0xffe066, 0x69db7c, 0x74c0fc, 0xc7a4ff];
  const ropeM = K.toon(0xe6d3b3, { noBrush: true });
  const bulbM = K.toon(0xfff3bf, { emissive: 0xffd27a, emissiveIntensity: 0.08, noBrush: true }).clone();
  reg.night(bulbM, 0.08, 2.0);
  const flags = [];
  const N = 11;
  for (let i = 0; i < N; i++) {
    const u = (i + 0.5) / N;
    const x = -half + u * (half * 2);
    const sag = Math.sin(u * Math.PI) * 0.22;
    const y = 1.38 - sag;
    const piv = new THREE.Group();
    piv.position.set(x, y, 0);
    piv.add(K.mesh(K.cone(0.115, 0.24, 4), K.toon(cols[i % cols.length]), 0, -0.12, 0, { s: [1, 1, 0.26], r: [Math.PI, Math.PI / 4, 0] }));
    g.add(piv);
    flags.push(piv);
    if (i % 2 === 1) {
      g.add(K.mesh(K.sph(0.034, 6, 5), bulbM, x, y + 0.025, 0.02, { shadow: false }));
    }
  }
  for (let i = 0; i < 14; i++) {
    const u0 = i / 14, u1 = (i + 1) / 14;
    const x0 = -half + u0 * half * 2, x1 = -half + u1 * half * 2;
    const y0 = 1.38 - Math.sin(u0 * Math.PI) * 0.22, y1 = 1.38 - Math.sin(u1 * Math.PI) * 0.22;
    const len = Math.hypot(x1 - x0, y1 - y0);
    g.add(K.mesh(K.cyl(0.01, 0.01, len, 5), ropeM, (x0 + x1) / 2, (y0 + y1) / 2, 0, { r: [0, 0, Math.atan2(y1 - y0, x1 - x0) + Math.PI / 2], shadow: false }));
  }
  g.userData.anim = (t) => {
    flags.forEach((f, i) => { f.rotation.x = Math.sin(t * 2.3 + i * 0.55) * 0.24; });
  };
  return g;
}

// 2) 🌷 彩虹风车花圃（1.8 万：双层木框花槽 + 丰满小花 + 3 支不同转速彩虹风车）
export function buildPinwheelBed(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(0.84, 0.18, 0.44, 0.045), K.toon(WOOD), 0, 0.09, 0));
  g.add(K.mesh(K.box(0.88, 0.04, 0.48, 0.015), K.toon(WOOD_DARK), 0, 0.19, 0));
  g.add(K.mesh(K.box(0.76, 0.10, 0.36, 0.025), K.toon(0x7c5438), 0, 0.17, 0));
  const fCols = [0xff8fa3, 0xffe066, 0xffffff, 0xc7a4ff, 0xffb347, 0x74c0fc];
  for (let i = 0; i < 8; i++) {
    const x = -0.32 + (i / 7) * 0.64;
    const z = (i % 2 ? 0.08 : -0.08);
    g.add(K.mesh(K.sph(0.055, 7, 5), K.toon(0x5eb84c), x, 0.24, z));
    g.add(K.mesh(K.sph(0.04, 7, 5), K.toon(fCols[i % fCols.length]), x, 0.30, z + 0.015));
  }
  const wheels = [];
  const specs = [[-0.25, 0.50, 0], [0, 0.64, 0.03], [0.25, 0.48, -0.03]];
  const bladeCols = [0xff6b8a, 0xffd43b, 0x51cf66, 0x4dabf7];
  specs.forEach(([x, h, z], idx) => {
    g.add(K.mesh(K.cyl(0.014, 0.018, h, 6), K.toon(CREAM), x, 0.18 + h / 2, z));
    const hub = new THREE.Group();
    hub.position.set(x, 0.18 + h, z + 0.03);
    hub.add(K.mesh(K.sph(0.032, 7, 5), K.toon(0xfff3bf), 0, 0, 0.015));
    for (let k = 0; k < 4; k++) {
      const a = (k / 4) * TAU;
      const pv = new THREE.Group();
      pv.rotation.z = a;
      pv.add(K.mesh(K.box(0.085, 0.135, 0.018, 0.01), K.toon(bladeCols[(k + idx) % 4]), 0.04, 0.075, 0, { r: [0.18, 0, 0.18] }));
      hub.add(pv);
    }
    g.add(hub);
    wheels.push(hub);
  });
  g.add(K.contactShadow(0.56, 0.24));
  g.userData.anim = (t) => {
    wheels.forEach((w, i) => { w.rotation.z = -t * (1.9 + i * 0.5); });
  };
  return g;
}

// 3) 🐝 蜂蜜养蜂箱（3.5 万：叠层鹅黄蜂箱 + 旁放蜂蜜罐 + 4 只振翅小蜜蜂）
export function buildBeehive(K) {
  const g = new THREE.Group();
  const standM = K.toon(WOOD_DARK);
  for (const sx of [-0.18, 0.18]) for (const sz of [-0.16, 0.16]) g.add(K.mesh(K.cyl(0.025, 0.03, 0.16, 6), standM, sx, 0.08, sz));
  g.add(K.mesh(K.box(0.46, 0.18, 0.42, 0.04), K.toon(0xffd966), 0, 0.24, 0));
  g.add(K.mesh(K.box(0.46, 0.18, 0.42, 0.04), K.toon(0xf4c44e), 0, 0.42, 0));
  g.add(K.mesh(K.box(0.54, 0.09, 0.50, 0.04), K.toon(0xc95a43), 0, 0.56, 0, { r: [0.06, 0, 0] }));
  g.add(K.mesh(K.box(0.16, 0.04, 0.03, 0.01), K.toon(0x3b2d26), 0, 0.20, 0.21));
  const honeyM = K.toon(0xffa928, { roughness: 0.2, emissive: 0xd97706, emissiveIntensity: 0.15 });
  g.add(K.mesh(K.sph(0.035, 7, 5), honeyM, 0.07, 0.19, 0.22, { s: [0.9, 1.4, 0.7], shadow: false }));
  // 脚边圆润琥珀小蜜罐
  g.add(K.mesh(K.sph(0.10, 9, 7), honeyM, 0.28, 0.10, 0.16, { s: [1, 1.15, 1] }));
  g.add(K.mesh(K.cyl(0.07, 0.08, 0.05, 8), K.toon(CREAM), 0.28, 0.21, 0.16));

  const bees = [];
  const beeBody = K.toon(0xffd43b);
  const beeStripe = K.toon(0x2b2522, { noBrush: true });
  const wingM = K.flat(0xffffff, { transparent: true, opacity: 0.85 });
  for (let i = 0; i < 4; i++) {
    const b = new THREE.Group();
    b.add(K.mesh(K.sph(0.036, 7, 5), beeBody, 0, 0, 0, { s: [0.85, 0.85, 1.25], shadow: false }));
    b.add(K.mesh(K.tor(0.03, 0.008, 7), beeStripe, 0, 0, 0, { shadow: false }));
    const wL = K.mesh(K.sph(0.024, 6, 4), wingM, -0.03, 0.025, 0, { s: [1.15, 0.22, 0.75], shadow: false });
    const wR = K.mesh(K.sph(0.024, 6, 4), wingM, 0.03, 0.025, 0, { s: [1.15, 0.22, 0.75], shadow: false });
    b.add(wL, wR);
    b.userData = { wL, wR };
    g.add(b);
    bees.push(b);
  }
  g.add(K.contactShadow(0.45, 0.24));
  g.userData.anim = (t) => {
    bees.forEach((b, i) => {
      const a = t * (1.8 + i * 0.32) + i * 1.65;
      const r = 0.36 + Math.sin(t * 1.5 + i) * 0.09;
      b.position.set(Math.cos(a) * r, 0.55 + Math.sin(t * 2.8 + i * 1.7) * 0.14, Math.sin(a) * r);
      b.rotation.y = -a;
      const fl = Math.sin(t * 26 + i * 2) * 0.55;
      b.userData.wL.rotation.z = fl;
      b.userData.wR.rotation.z = -fl;
    });
  };
  return g;
}

// 4) 🫧 迷你泡泡机（4 万 · 4.6.3 彻底拆分全新轻巧模型！圆木桩小肥皂桶 + 旋转泡泡棒 + 10 颗彩光小泡）
export function buildMiniBubble(K, reg) {
  const g = new THREE.Group();
  const woodM = K.toon(WOOD);
  const darkM = K.toon(WOOD_DARK);
  const pastelM = K.toon(0x9ce3cf);
  const pinkM = K.toon(0xff8fa3);

  // 圆润小木桩 + 蓝绿小肥皂水桶 + 铁箍
  g.add(K.mesh(K.cyl(0.24, 0.28, 0.22, 10), darkM, 0, 0.11, 0));
  g.add(K.mesh(K.cyl(0.22, 0.22, 0.03, 10), woodM, 0, 0.225, 0));
  g.add(K.mesh(K.cyl(0.18, 0.15, 0.26, 12), pastelM, 0, 0.36, 0));
  g.add(K.mesh(K.tor(0.175, 0.015, 14), K.toon(0xffe066), 0, 0.44, 0, { r: [Math.PI / 2, 0, 0] }));
  const foamM = K.toon(0xffe8f6, { emissive: 0xffc4e8, emissiveIntensity: 0.12, noBrush: true }).clone();
  if (reg) reg.night(foamM, 0.12, 0.85);
  g.add(K.mesh(K.cyl(0.16, 0.16, 0.04, 12), foamM, 0, 0.48, 0, { shadow: false }));

  // 旋转彩色手摇泡泡棒转盘
  const wand = new THREE.Group();
  wand.position.set(0, 0.62, 0);
  wand.add(K.mesh(K.cyl(0.018, 0.022, 0.24, 6), pinkM, 0, -0.06, 0));
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * TAU;
    const arm = new THREE.Group();
    arm.rotation.y = a;
    arm.add(K.mesh(K.cyl(0.012, 0.012, 0.16, 5), K.toon(0xffd43b), 0.08, 0.04, 0, { r: [0, 0, Math.PI / 2] }));
    arm.add(K.mesh(K.tor(0.068, 0.014, 12), K.toon(i === 0 ? 0xff6b8a : i === 1 ? 0x74c0fc : 0xffe066), 0.20, 0.04, 0));
    wand.add(arm);
  }
  g.add(wand);

  // 10 颗实例化小肥皂泡（1 DrawCall，清新入门特效）
  const NB = 10;
  const bubMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff, roughness: 0.08, clearcoat: 1.0, transparent: true, opacity: 0.45, depthWrite: false,
    emissive: new THREE.Color(0xcceeff), emissiveIntensity: 0.12,
  });
  bubMat.userData.outlineParameters = { visible: false };
  if (reg) reg.night(bubMat, 0.12, 0.55);
  const bubbles = new THREE.InstancedMesh(K.sph(0.065, 8, 6), bubMat, NB);
  bubbles.frustumCulled = false;
  const bCols = [0xffc4e1, 0xb8f2ff, 0xfff0a6, 0xd4c4ff];
  const tmpC = new THREE.Color();
  for (let i = 0; i < NB; i++) {
    tmpC.setHex(bCols[i % bCols.length]);
    bubbles.setColorAt(i, tmpC);
  }
  if (bubbles.instanceColor) bubbles.instanceColor.needsUpdate = true;
  g.add(bubbles);

  g.add(K.contactShadow(0.36, 0.24));
  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    wand.rotation.y = t * 1.4;
    for (let i = 0; i < NB; i++) {
      const u = (t * (0.20 + (i % 3) * 0.03) + i / NB) % 1;
      const a = t * 0.9 + i * 1.7;
      dummy.position.set(Math.cos(a) * (0.12 + u * 0.28), 0.68 + u * 1.15, Math.sin(a) * (0.12 + u * 0.28));
      dummy.scale.setScalar(0.5 + Math.sin(u * Math.PI) * 0.7);
      dummy.rotation.set(0, 0, 0);
      dummy.updateMatrix();
      bubbles.setMatrixAt(i, dummy.matrix);
    }
    bubbles.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// =========================================================================
// 进阶档（5～15 万）：夜间自发光/呼吸光 + 粒子/火星/花瓣氛围
// =========================================================================

// 5) 🍵 樱花茶亭桌（5.5 万：粉白层叠油纸伞 + 伞下暖光灯笼 + 榻榻米抹茶团子 + 10 片飘落樱瓣）
export function buildSakuraTea(K, reg) {
  const g = new THREE.Group();
  // 编织圆垫底座 + 矮木茶桌 + 两只和风坐垫
  g.add(K.mesh(K.cyl(0.60, 0.62, 0.035, 16), K.toon(0xe6d5b8), 0, 0.018, 0));
  g.add(K.mesh(K.cyl(0.35, 0.35, 0.06, 14), K.toon(WOOD), 0, 0.28, 0));
  for (let i = 0; i < 4; i++) {
    const a = i * (Math.PI / 2) + 0.4;
    g.add(K.mesh(K.cyl(0.026, 0.03, 0.28, 6), K.toon(WOOD_DARK), Math.cos(a) * 0.22, 0.14, Math.sin(a) * 0.22));
  }
  const cushCols = [0xffb3c6, 0xffe066];
  for (let i = 0; i < 2; i++) {
    const a = i * Math.PI + 0.45;
    g.add(K.mesh(K.cyl(0.15, 0.16, 0.06, 10), K.toon(cushCols[i]), Math.cos(a) * 0.45, 0.05, Math.sin(a) * 0.45));
  }
  // 抹茶壶 + 茶杯 + 三色团子
  g.add(K.mesh(K.sph(0.065, 9, 7), K.toon(0x5fa65b), -0.06, 0.35, -0.04, { s: [1, 0.85, 1] }));
  g.add(K.mesh(K.cyl(0.025, 0.022, 0.04, 7), K.toon(CREAM), 0.11, 0.33, 0.06));
  g.add(K.mesh(K.cyl(0.025, 0.022, 0.04, 7), K.toon(CREAM), -0.1, 0.33, 0.12));
  g.add(K.mesh(K.cyl(0.08, 0.075, 0.015, 10), K.toon(0xf8f4ec), 0.09, 0.32, -0.08));
  [0xffb3c6, 0xffffff, 0x8ce99a].forEach((c, i) => g.add(K.mesh(K.sph(0.024, 7, 5), K.toon(c), 0.06 + i * 0.03, 0.345, -0.08)));

  // 粉色和伞 + 伞下暖光吊灯笼（夜间柔和发亮！）
  const umb = new THREE.Group();
  umb.position.set(-0.20, 0, -0.20);
  umb.rotation.set(0.08, 0.3, -0.1);
  umb.add(K.mesh(K.cyl(0.026, 0.032, 1.22, 8), K.toon(WOOD_DARK), 0, 0.61, 0));
  umb.add(K.mesh(K.cone(0.72, 0.30, 12), K.toon(0xff9eb9), 0, 1.20, 0));
  umb.add(K.mesh(K.cone(0.56, 0.24, 12), K.toon(0xffd0df), 0, 1.24, 0));
  umb.add(K.mesh(K.sph(0.048, 8, 6), K.toon(GOLD_HEX), 0, 1.38, 0));
  const lampM = K.toon(0xfff1c1, { emissive: 0xffb86c, emissiveIntensity: 0.15, noBrush: true }).clone();
  if (reg) reg.night(lampM, 0.15, 2.1);
  const lantern = K.mesh(K.sph(0.078, 8, 6), lampM, 0.26, 0.94, 0.18, { s: [0.9, 1.2, 0.9], shadow: false });
  umb.add(K.mesh(K.cyl(0.008, 0.008, 0.18, 4), K.toon(0xe85d75), 0.26, 1.06, 0.18, { shadow: false }));
  umb.add(lantern);
  g.add(umb);

  // 10 片飘落樱瓣
  const petals = [];
  const pm = K.flat(0xffc2d4);
  for (let i = 0; i < 10; i++) {
    const p = K.mesh(K.sph(0.026, 6, 4), pm, 0, 0.8, 0, { s: [1.35, 0.24, 0.82], shadow: false });
    g.add(p);
    petals.push(p);
  }
  const hl = K.halo(0xffc8a8, 1.45, 0.0);
  hl.position.set(0.05, 0.85, 0);
  if (reg) reg.haloNight(hl, 0.04, 0.52);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.70, 0.25));
  g.userData.anim = (t) => {
    lantern.rotation.z = Math.sin(t * 1.8) * 0.12;
    petals.forEach((p, i) => {
      const u = (t * 0.22 + i / 10) % 1;
      const a = t * 0.95 + i * 0.95;
      p.position.set(Math.cos(a) * (0.24 + u * 0.34), 1.15 - u * 1.05, Math.sin(a) * (0.24 + u * 0.34));
      p.rotation.set(t * 2 + i, t + i, 0);
    });
  };
  return g;
}

// 6) 🍄 发光蘑菇灯阵（6.8 万：6 朵精灵软陶蘑菇 + 呼吸荧光 + 8 颗漂浮孢子光点）
export function buildMushroomLamps(K, reg) {
  const g = new THREE.Group();
  const stemM = K.toon(0xfaf0df);
  const redCap = K.toon(0xff6b81, { emissive: 0xff7a65, emissiveIntensity: 0.08 }).clone();
  const blueCap = K.toon(0x66d9ff, { emissive: 0x38bdf8, emissiveIntensity: 0.12 }).clone();
  const purpCap = K.toon(0xc7a4ff, { emissive: 0xa855f7, emissiveIntensity: 0.12 }).clone();
  const dotM = K.toon(0xfff9e6, { emissive: 0xffeaa7, emissiveIntensity: 0.16, noBrush: true }).clone();
  reg.night(redCap, 0.08, 1.45);
  reg.night(blueCap, 0.12, 1.65);
  reg.night(purpCap, 0.12, 1.65);
  reg.night(dotM, 0.16, 2.2);

  // 苔藓小丘底座
  g.add(K.mesh(K.cyl(0.40, 0.46, 0.06, 12), K.toon(0x5eb84c), 0, 0.03, 0));

  const spots = [
    [0, 0, 0.38, 0.21, redCap, 0.04],
    [-0.25, 0.12, 0.26, 0.145, blueCap, -0.15],
    [0.25, 0.08, 0.24, 0.135, purpCap, 0.16],
    [-0.10, -0.20, 0.20, 0.115, blueCap, -0.09],
    [0.14, 0.22, 0.17, 0.10, redCap, 0.12],
    [-0.22, -0.10, 0.14, 0.085, purpCap, -0.18],
  ];
  spots.forEach(([x, z, h, r, capM, tilt], i) => {
    const m = new THREE.Group();
    m.position.set(x, 0.04, z);
    m.rotation.z = tilt;
    m.add(K.mesh(K.cyl(r * 0.42, r * 0.54, h, 9), stemM, 0, h / 2, 0));
    m.add(K.mesh(K.hemi(r, 12), capM, 0, h - 0.02, 0, { s: [1.12, 0.86, 1.12] }));
    m.add(K.mesh(K.disc(r * 1.06, 12), dotM, 0, h - 0.015, 0, { r: [Math.PI, 0, 0], shadow: false }));
    for (let k = 0; k < 4; k++) {
      const a = k * 1.57 + i;
      m.add(K.mesh(K.sph(r * 0.16, 6, 4), dotM, Math.cos(a) * r * 0.62, h + r * 0.42, Math.sin(a) * r * 0.62, { s: [1, 0.5, 1], shadow: false }));
    }
    g.add(m);
  });

  // 8 颗漂浮呼吸孢子光点
  const spores = [];
  for (let i = 0; i < 8; i++) {
    const sp = K.mesh(K.sph(0.024, 6, 4), dotM, 0, 0.35, 0, { shadow: false });
    g.add(sp);
    spores.push(sp);
  }
  const h = K.halo(0xa8e6ff, 1.25, 0.0);
  h.position.set(0, 0.38, 0);
  reg.haloNight(h, 0.05, 0.58);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(0.55, 0.24));
  g.userData.anim = (t) => {
    spores.forEach((sp, i) => {
      const u = (t * 0.22 + i / 8) % 1;
      const a = t * 0.75 + i * 0.9;
      sp.position.set(Math.cos(a) * (0.16 + u * 0.26), 0.24 + u * 0.62, Math.sin(a) * (0.16 + u * 0.26));
      sp.scale.setScalar(0.55 + Math.sin(u * Math.PI) * 0.75);
    });
  };
  return g;
}

// 7) ⛺ 露营小帐篷（8.5 万 · 4.6.3 全面重做！双色野奢钟形帐篷 + 暖光内帐串灯 + 折叠椅背包 + 跃动篝火 + 10 颗上升火星）
export function buildCampTent(K, reg) {
  const g = new THREE.Group();
  const canvasM = K.toon(0xfff5e4);
  const coralM = K.toon(0xe07a5f);
  const sageM = K.toon(0x6ba37a);
  const woodD = K.toon(WOOD_DARK);

  // 圆形营地木栈板底座
  g.add(K.mesh(K.cyl(0.68, 0.72, 0.06, 14), K.toon(0xb88652), -0.05, 0.03, -0.05));

  // 野奢双层尖顶钟形帐篷（主体 + 条纹下摆 + 暖光透出内帐）
  g.add(K.mesh(K.cyl(0.58, 0.62, 0.22, 12), coralM, -0.08, 0.17, -0.08));
  g.add(K.mesh(K.cone(0.64, 0.86, 12), canvasM, -0.08, 0.70, -0.08));
  g.add(K.mesh(K.cone(0.65, 0.85, 6), coralM, -0.08, 0.70, -0.08, { r: [0, Math.PI / 6, 0], s: [0.985, 0.99, 0.985] }));
  g.add(K.mesh(K.cyl(0.025, 0.025, 0.22, 6), woodD, -0.08, 1.18, -0.08));
  g.add(K.mesh(K.cone(0.075, 0.16, 4), K.toon(0xffd43b), -0.01, 1.24, -0.08, { r: [0, 0, -Math.PI / 2], s: [0.6, 1, 0.3] }));

  // 帐篷门厅与夜间暖黄透光内帐 + 门檐串灯
  const innerGlow = K.toon(0xffdf99, { emissive: 0xffae42, emissiveIntensity: 0.14, noBrush: true }).clone();
  reg.night(innerGlow, 0.14, 1.9);
  g.add(K.mesh(K.cone(0.24, 0.52, 4), innerGlow, -0.08, 0.32, 0.34, { s: [1, 1, 0.55], shadow: false }));
  for (const s of [-1, 1]) {
    g.add(K.mesh(K.caps(0.045, 0.36, 6), coralM, -0.08 + s * 0.22, 0.30, 0.38, { r: [0.34, 0, s * 0.30] }));
  }
  const bulbM = K.toon(0xfff3bf, { emissive: 0xffd43b, emissiveIntensity: 0.15, noBrush: true }).clone();
  reg.night(bulbM, 0.15, 2.3);
  for (let i = 0; i < 5; i++) {
    const u = (i / 4) - 0.5;
    g.add(K.mesh(K.sph(0.028, 6, 4), bulbM, -0.08 + u * 0.44, 0.56 - Math.abs(u) * 0.10, 0.44, { shadow: false }));
  }

  // 门口便携折叠露营椅 + 小登山包
  const chair = new THREE.Group();
  chair.position.set(-0.56, 0.06, 0.38);
  chair.rotation.y = 0.65;
  chair.add(K.mesh(K.box(0.24, 0.03, 0.22, 0.01), sageM, 0, 0.15, 0));
  chair.add(K.mesh(K.box(0.24, 0.22, 0.03, 0.01), sageM, 0, 0.26, -0.10, { r: [-0.18, 0, 0] }));
  for (const sx of [-0.10, 0.10]) chair.add(K.mesh(K.cyl(0.014, 0.014, 0.20, 5), woodD, sx, 0.08, 0, { r: [0.25, 0, 0] }));
  g.add(chair);
  g.add(K.mesh(K.box(0.16, 0.20, 0.12, 0.04), K.toon(0x4dabf7), -0.58, 0.16, 0.02, { r: [0, 0.4, 0] }));

  // 门口圆石篝火 + 双层焰心 + 10 颗上升火星粒子
  const fireG = new THREE.Group();
  fireG.position.set(0.46, 0, 0.44);
  const stoneM = K.toon(0x9ea5b0);
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    fireG.add(K.mesh(K.sph(0.056, 7, 5), stoneM, Math.cos(a) * 0.20, 0.035, Math.sin(a) * 0.20, { s: [1.15, 0.65, 1] }));
  }
  for (let i = 0; i < 3; i++) fireG.add(K.mesh(K.cyl(0.024, 0.026, 0.28, 6), woodD, 0, 0.05, 0, { r: [0.3, i * 1.05, Math.PI / 2] }));
  const flameA = K.toon(0xff6b2b, { emissive: 0xff5a1f, emissiveIntensity: 0.75, noBrush: true }).clone();
  const flameB = K.toon(0xffe066, { emissive: 0xffd43b, emissiveIntensity: 0.95, noBrush: true }).clone();
  reg.night(flameA, 0.65, 2.3);
  reg.night(flameB, 0.85, 2.6);
  const f1 = K.mesh(K.cone(0.095, 0.26, 6), flameA, 0, 0.17, 0, { shadow: false });
  const f2 = K.mesh(K.cone(0.055, 0.18, 6), flameB, 0.01, 0.15, 0.01, { shadow: false });
  fireG.add(f1, f2);

  const sparks = [];
  for (let i = 0; i < 10; i++) {
    const sp = K.mesh(K.sph(0.018, 5, 4), flameB, 0, 0.22, 0, { shadow: false });
    fireG.add(sp);
    sporesOrPush(sparks, sp);
  }
  const h = K.halo(0xff9c4a, 1.35, 0.0);
  h.position.set(0, 0.22, 0);
  reg.haloNight(h, 0.10, 0.75);
  fireG.add(h);
  g.add(fireG);
  g.add(K.contactShadow(0.84, 0.26));
  g.userData.billboards = [h];
  g.userData.anim = (t) => {
    f1.scale.set(1 + Math.sin(t * 8) * 0.13, 0.88 + Math.sin(t * 11) * 0.24, 1 + Math.cos(t * 7) * 0.13);
    f2.scale.set(1, 0.85 + Math.cos(t * 13) * 0.26, 1);
    sparks.forEach((sp, i) => {
      const u = (t * (0.42 + (i % 3) * 0.08) + i / 10) % 1;
      const a = t * 2.1 + i * 1.4;
      sp.position.set(Math.cos(a) * (0.04 + u * 0.16), 0.18 + u * 0.65, Math.sin(a) * (0.04 + u * 0.16));
      sp.scale.setScalar((1 - u) * 1.15);
    });
  };
  return g;
}
function sporesOrPush(arr, item) { arr.push(item); }

// 8) ✨ 萤火玻璃罐灯（11 万：田边四角花铁钩灯柱 + 悬吊玻璃罐 + 4 只闪烁萤火虫）
export function buildFireflyJars(K, reg, spanX = 2.54, zBack = -1.66, zFront = 2.30) {
  const g = new THREE.Group();
  const ironM = K.toon(0x3a3e48, { metalness: 0.55, roughness: 0.4 });
  const corkM = K.toon(0xd4a373);
  const glassM = new THREE.MeshPhysicalMaterial({
    color: 0xe6f8ff, roughness: 0.12, metalness: 0.05, transparent: true, opacity: 0.36, depthWrite: false,
  });
  glassM.userData.outlineParameters = { visible: false };
  const fireM = K.toon(0xfff59d, { emissive: 0xd9ff66, emissiveIntensity: 0.22, noBrush: true }).clone();
  reg.night(fireM, 0.22, 2.5);

  const corners = [[-spanX, zBack], [spanX, zBack], [-spanX, zFront], [spanX, zFront]];
  const bugs = [];
  const bills = [];
  corners.forEach(([x, z], ci) => {
    const j = new THREE.Group();
    j.position.set(x, 0, z);
    // 雕花小铁柱 + 底座石盘
    j.add(K.mesh(K.cyl(0.11, 0.13, 0.08, 8), K.toon(0xd6cfc2), 0, 0.04, 0));
    j.add(K.mesh(K.cyl(0.025, 0.035, 0.54, 7), ironM, 0, 0.30, 0));
    const jar = new THREE.Mesh(K.cyl(0.11, 0.12, 0.24, 12), glassM);
    jar.position.y = 0.44;
    jar.renderOrder = 2;
    j.add(jar);
    j.add(K.mesh(K.cyl(0.085, 0.09, 0.05, 9), corkM, 0, 0.58, 0));
    j.add(K.mesh(K.tor(0.095, 0.015, 10), K.toon(GOLD_HEX), 0, 0.55, 0, { r: [Math.PI / 2, 0, 0] }));
    for (let k = 0; k < 4; k++) {
      const b = K.mesh(K.sph(0.022, 6, 4), fireM, 0, 0.44, 0, { shadow: false });
      b.userData = { ci, k };
      j.add(b);
      bugs.push(b);
    }
    const h = K.halo(0xeaff7a, 0.88, 0.0);
    h.position.y = 0.44;
    reg.haloNight(h, 0.06, 0.68);
    j.add(h);
    bills.push(h);
    j.add(K.contactShadow(0.22, 0.24));
    g.add(j);
  });
  g.userData.billboards = bills;
  g.userData.anim = (t) => {
    for (const b of bugs) {
      const { ci, k } = b.userData;
      const a = t * (1.2 + k * 0.32) + ci * 1.7 + k * 1.6;
      b.position.set(Math.cos(a) * 0.055, 0.43 + Math.sin(t * 2.2 + ci + k * 1.5) * 0.065, Math.sin(a) * 0.055);
      b.scale.setScalar(0.7 + 0.45 * (0.5 + 0.5 * Math.sin(t * 3.8 + ci + k)));
    }
  };
  return g;
}

// 9) 🐱 招财猫摆件（14 万：金边流苏红垫 + 发光金铃大金币 + 招财摆爪 + 冒出金色财运星粒）
export function buildLuckyCat(K, reg) {
  const g = new THREE.Group();
  const goldM = K.toon(GOLD_HEX, { metalness: 0.65, roughness: 0.25 });
  const redM = K.toon(0xe03131);
  // 锦缎软垫 + 四角金流苏
  g.add(K.mesh(K.box(0.62, 0.11, 0.60, 0.045), redM, 0, 0.055, 0));
  g.add(K.mesh(K.box(0.66, 0.032, 0.64, 0.015), goldM, 0, 0.032, 0));
  for (const sx of [-0.30, 0.30]) for (const sz of [-0.29, 0.29]) {
    g.add(K.mesh(K.sph(0.036, 7, 5), goldM, sx, 0.05, sz));
  }

  const whiteM = K.toon(0xfffaf2);
  const orangeM = K.toon(0xffa94d);
  g.add(K.mesh(K.sph(0.22, 14, 10), whiteM, 0, 0.26, 0, { s: [1.02, 1.08, 0.96] }));
  g.add(K.mesh(K.sph(0.185, 14, 10), whiteM, 0, 0.52, 0.02, { s: [1.06, 0.92, 0.96] }));
  g.add(K.mesh(K.sph(0.088, 9, 7), orangeM, -0.07, 0.63, 0.04, { s: [1.1, 0.55, 0.9] }));
  for (const s of [-1, 1]) {
    g.add(K.mesh(K.cone(0.07, 0.13, 8), s < 0 ? orangeM : whiteM, s * 0.125, 0.68, 0.01, { r: [0, 0, -s * 0.28] }));
    g.add(K.mesh(K.cone(0.04, 0.08, 6), K.toon(0xffb3c6), s * 0.125, 0.67, 0.035, { r: [0, 0, -s * 0.28], shadow: false }));
  }
  const ink = K.toon(0x2b2522, { noBrush: true });
  for (const s of [-1, 1]) {
    g.add(K.mesh(K.tor(0.027, 0.008, 8, Math.PI), ink, s * 0.068, 0.53, 0.19, { shadow: false }));
    g.add(K.mesh(K.sph(0.028, 7, 5), K.flat(0xff8fa3, { transparent: true, opacity: 0.78 }), s * 0.105, 0.49, 0.175, { s: [1.2, 0.6, 0.4], shadow: false }));
  }
  g.add(K.mesh(K.sph(0.017, 7, 5), K.toon(0xff6b8a), 0, 0.505, 0.20, { shadow: false }));

  // 夜间自发光金铃 + 大金币
  const bellGlow = K.toon(0xffe066, { emissive: 0xffc933, emissiveIntensity: 0.25, noBrush: true }).clone();
  if (reg) reg.night(bellGlow, 0.25, 2.0);
  g.add(K.mesh(K.tor(0.16, 0.025, 16), redM, 0, 0.38, 0.02, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.sph(0.046, 9, 7), bellGlow, 0, 0.35, 0.195, { shadow: false }));
  g.add(K.mesh(K.caps(0.045, 0.08, 7), whiteM, -0.14, 0.27, 0.13, { r: [0.4, 0, 0.5] }));
  g.add(K.mesh(K.cyl(0.082, 0.082, 0.026, 12), bellGlow, -0.05, 0.24, 0.21, { r: [Math.PI / 2, 0, 0.15], s: [0.85, 1, 1.25] }));

  // 招财右爪
  const arm = new THREE.Group();
  arm.position.set(0.16, 0.34, 0.07);
  arm.add(K.mesh(K.caps(0.05, 0.125, 9), whiteM, 0.02, 0.08, 0.03, { r: [-0.3, 0, -0.2] }));
  arm.add(K.mesh(K.sph(0.055, 9, 7), whiteM, 0.03, 0.175, 0.06));
  g.add(arm);

  // 6 颗上升金色财运小星粒
  const luckStars = [];
  for (let i = 0; i < 6; i++) {
    const st = K.mesh(new THREE.OctahedronGeometry(0.034, 0), bellGlow, 0, 0.6, 0, { shadow: false });
    g.add(st);
    luckStars.push(st);
  }
  const hl = K.halo(0xffdc70, 1.2, 0.0);
  hl.position.set(0, 0.45, 0.08);
  if (reg) reg.haloNight(hl, 0.05, 0.52);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.45, 0.26));
  g.userData.anim = (t) => {
    arm.rotation.x = -0.22 + Math.sin(t * 3.5) * 0.48;
    luckStars.forEach((st, i) => {
      const u = (t * 0.32 + i / 6) % 1;
      const a = t * 1.1 + i * 1.1;
      st.position.set(Math.cos(a) * (0.22 + u * 0.18), 0.35 + u * 0.65, Math.sin(a) * (0.22 + u * 0.18));
      st.rotation.y = t * 2.5 + i;
      st.scale.setScalar(0.45 + Math.sin(u * Math.PI) * 0.75);
    });
  };
  return g;
}

// =========================================================================
// 高级档（15～50 万）：多段联动动画 + 夜间灯带/流光 + 丰富底座细节
// =========================================================================

// 10) ♨️ 露天温泉石池（18 万：竹篱笆挡风屏 + 石灯笼 + 漂浮晃动小黄鸭 + 阶梯石板 + 袅袅热气 + 夜间青蓝汤光）
export function buildOnsenPool(K, reg) {
  const g = new THREE.Group();
  const rockA = K.toon(0x9ea5b0);
  const rockB = K.toon(0x888f9b);
  const bamboo = K.toon(0x6eb856);
  // 石板入口阶梯
  g.add(K.mesh(K.box(0.46, 0.06, 0.26, 0.02), K.toon(0xcfc8ba), 0, 0.03, 0.64));

  for (let i = 0; i < 14; i++) {
    const a = (i / 14) * TAU;
    const rr = 0.64 + (i % 2) * 0.04;
    const sz = 0.145 + (i % 3) * 0.032;
    g.add(K.mesh(K.sph(sz, 9, 7), i % 2 ? rockA : rockB, Math.cos(a) * rr, 0.09 + (i % 2) * 0.03, Math.sin(a) * rr * 0.85, { s: [1.2, 0.72, 1.05] }));
  }
  const waterM = K.toon(0x68dcf8, { roughness: 0.14, emissive: 0x2ec8f0, emissiveIntensity: 0.22, noBrush: true }).clone();
  reg.night(waterM, 0.22, 1.15);
  g.add(K.mesh(K.cyl(0.60, 0.60, 0.08, 20), waterM, 0, 0.10, 0, { s: [1, 1, 0.82], shadow: false }));

  // 后侧日式竹篱笆挡风屏
  for (let i = 0; i < 9; i++) {
    const bx = -0.48 + i * 0.12;
    g.add(K.mesh(K.cyl(0.026, 0.028, 0.68, 6), bamboo, bx, 0.34, -0.62));
  }
  for (const hy of [0.22, 0.54]) g.add(K.mesh(K.box(1.06, 0.035, 0.035, 0.01), K.toon(WOOD_DARK), 0, hy, -0.59));

  // 日式石灯笼（夜亮暖灯！）
  const toro = new THREE.Group();
  toro.position.set(0.58, 0, -0.45);
  toro.add(K.mesh(K.cyl(0.07, 0.11, 0.28, 6), rockA, 0, 0.14, 0));
  const toroGlow = K.toon(0xfff1c1, { emissive: 0xffc864, emissiveIntensity: 0.15, noBrush: true }).clone();
  reg.night(toroGlow, 0.15, 2.3);
  toro.add(K.mesh(K.box(0.14, 0.14, 0.14, 0.02), toroGlow, 0, 0.35, 0, { shadow: false }));
  toro.add(K.mesh(K.cone(0.18, 0.12, 6), rockB, 0, 0.48, 0));
  g.add(toro);

  // 竹筒进水口 + 小木桶毛巾 + 池内晃动小黄鸭！
  g.add(K.mesh(K.cyl(0.035, 0.04, 0.40, 7), bamboo, -0.56, 0.22, -0.25));
  g.add(K.mesh(K.cyl(0.028, 0.028, 0.36, 7), bamboo, -0.42, 0.36, -0.2, { r: [0, 0, -1.2] }));
  g.add(K.mesh(K.cyl(0.1, 0.085, 0.12, 9), K.toon(0xd9a066), 0.56, 0.08, 0.36));
  g.add(K.mesh(K.box(0.11, 0.025, 0.09, 0.01), K.toon(0xffffff), 0.56, 0.155, 0.36));

  const duck = new THREE.Group();
  duck.add(K.mesh(K.sph(0.068, 8, 6), K.toon(0xffd43b), 0, 0.04, 0, { s: [1, 0.82, 1.25] }));
  duck.add(K.mesh(K.sph(0.048, 8, 6), K.toon(0xffd43b), 0, 0.10, 0.055));
  duck.add(K.mesh(K.cone(0.022, 0.045, 5), K.toon(0xff7b29), 0, 0.095, 0.105, { r: [Math.PI / 2, 0, 0] }));
  g.add(duck);

  // 8 团袅袅白雾热气
  const steamM = new THREE.MeshBasicMaterial({ color: 0xf4fbff, transparent: true, opacity: 0.56, depthWrite: false });
  steamM.userData.outlineParameters = { visible: false };
  const puffs = [];
  for (let i = 0; i < 8; i++) {
    const p = new THREE.Mesh(K.sph(0.11, 9, 7), steamM);
    g.add(p);
    puffs.push(p);
  }
  const h = K.halo(0x7ae6ff, 1.65, 0.0);
  h.position.set(0, 0.30, 0);
  reg.haloNight(h, 0.06, 0.55);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(0.84, 0.24));
  g.userData.anim = (t) => {
    const da = t * 0.55;
    duck.position.set(Math.cos(da) * 0.24, 0.13 + Math.sin(t * 3.0) * 0.015, Math.sin(da) * 0.18);
    duck.rotation.y = -da;
    duck.rotation.z = Math.sin(t * 2.8) * 0.08;
    puffs.forEach((p, i) => {
      const u = (t * 0.25 + i / 8) % 1;
      const a = i * 0.95;
      p.position.set(Math.cos(a) * 0.28 + Math.sin(t + i) * 0.07, 0.20 + u * 0.72, Math.sin(a) * 0.22);
      p.scale.setScalar((0.55 + u * 1.15) * Math.sin(u * Math.PI));
    });
  };
  return g;
}

// 11) 🎈 彩虹热气球（24 万：8 瓣彩球 + 庆典彩旗环 + 呼吸喷火同步微升 + 飘落彩星）
export function buildHotBalloon(K, reg) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const cols = [0xff6b8a, 0xff9f43, 0xffe066, 0x51cf66, 0x4dabf7, 0xb197fc, 0xff8fa3, 0x63e6be];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    body.add(K.mesh(K.sph(0.54, 10, 8), K.toon(cols[i]), Math.cos(a) * 0.16, 0.96, Math.sin(a) * 0.16, { s: [0.74, 1.22, 0.74], shadow: false }));
  }
  // 球身腰部庆典金环与 8 面小彩旗
  const goldM = K.toon(GOLD_HEX, { metalness: 0.65, roughness: 0.28 });
  body.add(K.mesh(K.tor(0.54, 0.022, 20), goldM, 0, 0.72, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    body.add(K.mesh(K.cone(0.065, 0.14, 4), K.toon(cols[(i + 2) % 8]), Math.cos(a) * 0.56, 0.64, Math.sin(a) * 0.56, { r: [Math.PI, -a, 0], s: [1, 1, 0.3], shadow: false }));
  }
  body.add(K.mesh(K.cyl(0.25, 0.17, 0.18, 10), K.toon(CREAM), 0, 0.28, 0, { shadow: false }));

  const burnerM = K.toon(0xffe066, { emissive: 0xff922b, emissiveIntensity: 0.45, noBrush: true }).clone();
  reg.night(burnerM, 0.45, 2.8);
  const flame = K.mesh(K.cone(0.10, 0.22, 7), burnerM, 0, 0.18, 0, { shadow: false });
  body.add(flame);

  const ropeM = K.toon(0xd9c39a, { noBrush: true });
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    body.add(K.mesh(K.cyl(0.008, 0.008, 0.46, 4), ropeM, sx * 0.13, 0.0, sz * 0.13, { shadow: false }));
  }
  body.add(K.mesh(K.box(0.34, 0.26, 0.34, 0.04), K.toon(0xb07a4c), 0, -0.26, 0, { shadow: false }));
  body.add(K.mesh(K.box(0.38, 0.045, 0.38, 0.015), goldM, 0, -0.13, 0, { shadow: false }));

  // 8 颗漂浮庆典小彩星
  const stars = [];
  for (let i = 0; i < 8; i++) {
    const st = K.mesh(new THREE.OctahedronGeometry(0.045, 0), burnerM, 0, 0, 0, { shadow: false });
    g.add(st);
    stars.push(st);
  }
  const h = K.halo(0xffb866, 2.0, 0.0);
  h.position.set(0, 0.35, 0);
  reg.haloNight(h, 0.08, 0.68);
  body.add(h);
  g.userData.billboards = [h];
  g.userData.anim = (t) => {
    const lift = Math.sin(t * 0.78);
    body.position.y = lift * 0.26;
    body.rotation.y = Math.sin(t * 0.28) * 0.30;
    body.rotation.z = Math.sin(t * 0.55) * 0.045;
    const burn = 0.75 + 0.55 * (0.5 + 0.5 * Math.sin(t * 2.2));
    flame.scale.set(1, burn, 1);
    stars.forEach((st, i) => {
      const u = (t * 0.22 + i / 8) % 1;
      const a = t * 0.8 + i * 0.9;
      st.position.set(Math.cos(a) * (0.55 + u * 0.45), 1.2 - u * 1.4, Math.sin(a) * (0.55 + u * 0.45));
      st.rotation.set(t * 2 + i, t + i, 0);
      st.scale.setScalar(0.45 + Math.sin(u * Math.PI) * 0.75);
    });
  };
  return g;
}

// 12) 🎠 旋转木马音乐盒（29 万：双层阶梯护栏底座 + 金顶雕花棚 + 12 颗夜间追逐跑马彩灯 + 4 匹起伏小马 + 飘浮星光音符）
export function buildCarousel(K, reg) {
  const g = new THREE.Group();
  const goldM = K.toon(GOLD_HEX, { metalness: 0.72, roughness: 0.24 });
  const creamM = K.toon(CREAM);
  const pinkM = K.toon(0xff6b9d);
  // 双层阶梯音乐盒底座 + 周围雕花小柱
  g.add(K.mesh(K.cyl(0.76, 0.82, 0.10, 16), K.toon(0xe6dfd3), 0, 0.05, 0));
  g.add(K.mesh(K.cyl(0.68, 0.72, 0.10, 16), creamM, 0, 0.14, 0));
  g.add(K.mesh(K.tor(0.70, 0.028, 22), goldM, 0, 0.19, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.cyl(0.11, 0.14, 1.06, 12), creamM, 0, 0.70, 0));
  g.add(K.mesh(K.tor(0.14, 0.022, 12), goldM, 0, 0.70, 0, { r: [Math.PI / 2, 0, 0] }));

  const spin = new THREE.Group();
  g.add(spin);
  // 双层条纹尖顶 + 皇冠金球
  spin.add(K.mesh(K.cone(0.78, 0.42, 10), pinkM, 0, 1.38, 0));
  spin.add(K.mesh(K.cone(0.79, 0.41, 5), creamM, 0, 1.38, 0, { r: [0, Math.PI / 5, 0], s: [0.985, 0.99, 0.985] }));
  spin.add(K.mesh(K.cone(0.32, 0.22, 8), goldM, 0, 1.62, 0));
  spin.add(K.mesh(K.tor(0.76, 0.036, 22), goldM, 0, 1.18, 0, { r: [Math.PI / 2, 0, 0] }));
  spin.add(K.mesh(K.sph(0.085, 9, 7), goldM, 0, 1.76, 0));

  // 檐边 12 颗夜间追逐流光彩灯
  const lampCols = [0xfff3bf, 0xff85a8, 0x74d8ff, 0xffe066];
  const bulbs = [];
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * TAU;
    const lm = K.toon(lampCols[i % 4], { emissive: lampCols[i % 4], emissiveIntensity: 0.12, noBrush: true }).clone();
    reg.night(lm, 0.12, 2.3);
    const bm = K.mesh(K.sph(0.036, 6, 5), lm, Math.cos(a) * 0.74, 1.14, Math.sin(a) * 0.74, { shadow: false });
    spin.add(bm);
    bulbs.push(bm);
  }

  // 4 匹带马鞍鬃毛的软陶小木马
  const horseCols = [0xffffff, 0xffd6e7, 0xc5e6ff, 0xfff0b3];
  const horses = [];
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU;
    const r = 0.48;
    spin.add(K.mesh(K.cyl(0.016, 0.016, 0.98, 6), goldM, Math.cos(a) * r, 0.68, Math.sin(a) * r));
    const h = new THREE.Group();
    h.position.set(Math.cos(a) * r, 0.54, Math.sin(a) * r);
    h.rotation.y = -a;
    const hm = K.toon(horseCols[i]);
    h.add(K.mesh(K.caps(0.072, 0.15, 9), hm, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
    h.add(K.mesh(K.sph(0.065, 9, 7), hm, 0, 0.095, 0.105));
    h.add(K.mesh(K.box(0.08, 0.04, 0.10, 0.012), pinkM, 0, 0.06, -0.01));
    h.add(K.mesh(K.cone(0.032, 0.08, 5), goldM, 0, 0.14, 0.08, { r: [-0.4, 0, 0] }));
    spin.add(h);
    horses.push(h);
  }

  // 10 颗环绕升腾的音乐星光粒子
  const noteMat = K.toon(0xfff0b8, { emissive: 0xffd452, emissiveIntensity: 0.4, noBrush: true }).clone();
  reg.night(noteMat, 0.4, 2.3);
  const notes = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.04, 0), noteMat, 10);
  notes.frustumCulled = false;
  g.add(notes);

  const hl = K.halo(0xffe09a, 1.85, 0.0);
  hl.position.set(0, 0.96, 0);
  reg.haloNight(hl, 0.06, 0.56);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.88, 0.28));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    spin.rotation.y = t * 0.52;
    horses.forEach((h, i) => { h.position.y = 0.54 + Math.sin(t * 2.4 + i * 1.57) * 0.11; });
    bulbs.forEach((bm, i) => {
      const wave = 0.8 + 0.45 * (0.5 + 0.5 * Math.sin(t * 5.2 - i * 0.7));
      bm.scale.setScalar(wave);
    });
    for (let i = 0; i < 10; i++) {
      const u = (t * 0.22 + i / 10) % 1;
      const a = t * 0.85 + i * 0.65;
      dummy.position.set(Math.cos(a) * (0.62 + u * 0.3), 0.75 + u * 1.15, Math.sin(a) * (0.62 + u * 0.3));
      dummy.rotation.set(t * 2 + i, t + i, 0);
      dummy.scale.setScalar(0.45 + Math.sin(u * Math.PI) * 0.75);
      dummy.updateMatrix();
      notes.setMatrixAt(i, dummy.matrix);
    }
    notes.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 13) 🏮 祈福孔明灯阵（36 万：9 盏精致竹骨流苏暖金孔明灯 + 内焰呼吸 + 金色火星余烬升空）
export function buildSkyLanterns(K, reg) {
  const g = new THREE.Group();
  const paperA = K.toon(0xffb86c, { emissive: 0xff8c38, emissiveIntensity: 0.45, noBrush: true }).clone();
  const paperB = K.toon(0xffe082, { emissive: 0xffb74d, emissiveIntensity: 0.5, noBrush: true }).clone();
  const flameM = K.toon(0xfff7cc, { emissive: 0xffd43b, emissiveIntensity: 0.9, noBrush: true }).clone();
  reg.night(paperA, 0.45, 2.2);
  reg.night(paperB, 0.5, 2.4);
  reg.night(flameM, 0.9, 2.9);
  const rimM = K.toon(WOOD_DARK);
  const tasselM = K.toon(0xe03131);
  const items = [];
  const bills = [];
  for (let i = 0; i < 9; i++) {
    const l = new THREE.Group();
    const s = 0.78 + rand(i * 3.1) * 0.56;
    l.add(K.mesh(K.cyl(0.15, 0.10, 0.26, 8), i % 2 ? paperA : paperB, 0, 0, 0, { shadow: false }));
    l.add(K.mesh(K.tor(0.10, 0.013, 8), rimM, 0, -0.13, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    l.add(K.mesh(K.sph(0.036, 6, 5), flameM, 0, -0.09, 0, { shadow: false }));
    l.add(K.mesh(K.cyl(0.01, 0.018, 0.11, 5), tasselM, 0, -0.20, 0, { shadow: false }));
    const h = K.halo(0xffb866, 1.05, 0.0);
    reg.haloNight(h, 0.10, 0.68);
    l.add(h);
    bills.push(h);
    l.scale.setScalar(s);
    l.userData = {
      bx: (rand(i * 5.7) - 0.5) * 5.8,
      bz: (rand(i * 7.3) - 0.5) * 2.0,
      ph: i / 9,
      sp: 0.044 + rand(i * 2.9) * 0.025,
    };
    g.add(l);
    items.push(l);
  }
  // 16 颗伴随飘升的暖金余烬星火
  const embers = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.038, 0), flameM, 16);
  embers.frustumCulled = false;
  g.add(embers);

  g.userData.billboards = bills;
  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    for (const l of items) {
      const u = (t * l.userData.sp + l.userData.ph) % 1;
      l.position.set(
        l.userData.bx + Math.sin(t * 0.65 + l.userData.ph * TAU) * 0.42,
        1.35 + u * 3.1,
        l.userData.bz + Math.cos(t * 0.5 + l.userData.ph * TAU) * 0.28,
      );
      const fade = Math.sin(u * Math.PI);
      l.visible = fade > 0.04;
      l.rotation.y = t * 0.35 + l.userData.ph * 6;
    }
    for (let i = 0; i < 16; i++) {
      const u = (t * 0.09 + i / 16) % 1;
      dummy.position.set((rand(i * 9.1) - 0.5) * 5.5 + Math.sin(t + i) * 0.3, 1.2 + u * 3.4, (rand(i * 4.3) - 0.5) * 1.8);
      dummy.rotation.set(t + i, t * 1.4, 0);
      dummy.scale.setScalar(0.35 + Math.sin(u * Math.PI) * 0.9);
      dummy.updateMatrix();
      embers.setMatrixAt(i, dummy.matrix);
    }
    embers.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 14) 🎡 迷你摩天轮（48 万高级压轴地标：石砖花坛入口小拱门 + 双环轮辐 + 24 颗追逐流光星灯 + 8 座双色自平衡座舱 + 中心发光星徽）
export function buildFerrisWheel(K, reg) {
  const g = new THREE.Group();
  const baseM = K.toon(0xe6dfd3);
  const frameM = K.toon(0xfff6e8);
  const goldM = K.toon(GOLD_HEX, { metalness: 0.72, roughness: 0.24 });
  g.add(K.mesh(K.box(1.36, 0.16, 0.80, 0.045), baseM, 0, 0.08, 0));
  g.add(K.mesh(K.box(1.42, 0.04, 0.86, 0.015), goldM, 0, 0.16, 0));

  // 入口检票小拱门与花丛（高级档底座精致感）
  for (const sx of [-0.36, 0.36]) {
    g.add(K.mesh(K.cyl(0.032, 0.038, 0.42, 7), frameM, sx, 0.35, 0.36));
    g.add(K.mesh(K.sph(0.065, 7, 5), K.toon(0x5eb84c), sx * 1.55, 0.20, 0.32));
    g.add(K.mesh(K.sph(0.042, 6, 5), K.toon(sx < 0 ? 0xff8fa3 : 0xffe066), sx * 1.55, 0.26, 0.34));
  }
  g.add(K.mesh(K.tor(0.36, 0.025, 14, Math.PI), goldM, 0, 0.56, 0.36));

  for (const sz of [-0.22, 0.22]) {
    for (const sx of [-1, 1]) {
      g.add(K.mesh(K.cyl(0.038, 0.050, 1.42, 8), frameM, sx * 0.34, 0.78, sz, { r: [0, 0, sx * 0.36] }));
    }
  }
  g.add(K.mesh(K.cyl(0.085, 0.085, 0.62, 12), goldM, 0, 1.42, 0, { r: [Math.PI / 2, 0, 0] }));
  const centerStarM = K.toon(0xfff3b0, { emissive: 0xffcf40, emissiveIntensity: 0.4, noBrush: true }).clone();
  reg.night(centerStarM, 0.4, 2.5);
  const centerStar = K.mesh(K.star(0.22, 0.10, 0.04), centerStarM, 0, 1.42, 0.32, { shadow: false });
  g.add(centerStar);

  const wheel = new THREE.Group();
  wheel.position.set(0, 1.42, 0);
  g.add(wheel);
  const R = 0.94;
  for (const sz of [-0.11, 0.11]) {
    wheel.add(K.mesh(K.tor(R, 0.030, 26), frameM, 0, 0, sz));
    wheel.add(K.mesh(K.tor(R * 0.58, 0.020, 20), goldM, 0, 0, sz));
  }
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    wheel.add(K.mesh(K.cyl(0.015, 0.015, R * 2, 5), goldM, 0, 0, 0, { r: [0, 0, a] }));
  }

  // 24 颗追逐流光彩灯（跑马脉冲感）
  const bulbCols = [0xff6b8a, 0xffe066, 0x69db7c, 0x74c0fc, 0xc7a4ff, 0xffa94d];
  const bulbs = [];
  for (let i = 0; i < 24; i++) {
    const a = (i / 24) * TAU;
    const bm = K.toon(bulbCols[i % 6], { emissive: bulbCols[i % 6], emissiveIntensity: 0.15, noBrush: true }).clone();
    reg.night(bm, 0.15, 2.4);
    const m = K.mesh(K.sph(0.030, 6, 4), bm, Math.cos(a) * R, Math.sin(a) * R, 0.14, { shadow: false });
    wheel.add(m);
    bulbs.push(m);
  }

  const cabCols = [0xff6b8a, 0xffa94d, 0xffe066, 0x69db7c, 0x74c0fc, 0xb197fc, 0xff8fa3, 0x63e6be];
  const cabins = [];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    const piv = new THREE.Group();
    piv.position.set(Math.cos(a) * R, Math.sin(a) * R, 0);
    piv.add(K.mesh(K.cyl(0.013, 0.013, 0.09, 5), goldM, 0, -0.045, 0, { shadow: false }));
    piv.add(K.mesh(K.box(0.22, 0.20, 0.19, 0.05), K.toon(cabCols[i]), 0, -0.16, 0));
    piv.add(K.mesh(K.box(0.24, 0.045, 0.21, 0.015), K.toon(CREAM), 0, -0.075, 0));
    // 座舱内夜间暖光小窗
    piv.add(K.mesh(K.box(0.14, 0.07, 0.205, 0.01), centerStarM, 0, -0.15, 0, { shadow: false }));
    wheel.add(piv);
    cabins.push(piv);
  }
  const hl = K.halo(0xffdc8a, 2.35, 0.0);
  hl.position.set(0, 1.42, 0.16);
  reg.haloNight(hl, 0.06, 0.52);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(1.05, 0.28));
  g.userData.anim = (t) => {
    const ang = t * 0.28;
    wheel.rotation.z = ang;
    centerStar.rotation.z = -ang * 1.5;
    for (const c of cabins) c.rotation.z = -ang;
    bulbs.forEach((b, i) => { b.scale.setScalar(0.8 + 0.45 * (0.5 + 0.5 * Math.sin(t * 6.0 - i * 0.55))); });
  };
  return g;
}

// =========================================================================
// 奇观档（≥ 50 万 · 5 件镇园奇观 · 给足情绪价值！！）
// 标配：独特地标造型 + 白天即醒目标志特效 + 底座淡金稀有光环 + 落地星环特效 + 点击华丽彩蛋
// =========================================================================

// 15) 🌸 千年樱花许愿树（68 万：盘根神木 + 祈愿绘马架 + 6 盏暖金灯笼 + 60 片漫天粉白樱瓣雨 + 点击樱花旋风彩蛋）
export function buildSakuraTree(K, reg) {
  const g = new THREE.Group();
  const aura = attachWonderAura(K, reg, g, 0.82);
  const barkM = K.toon(0x744b34);
  const stoneM = K.toon(0xe6dfd3);
  const mossM = K.toon(0x6db85a);
  const goldM = K.toon(GOLD_HEX, { metalness: 0.72, roughness: 0.24 });

  // 双层雕花石砌树池 + 苔藓 + 迷你祈愿绘马木架
  g.add(K.mesh(K.cyl(0.70, 0.76, 0.16, 14), stoneM, 0, 0.08, 0));
  g.add(K.mesh(K.tor(0.71, 0.022, 20), goldM, 0, 0.16, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.cyl(0.58, 0.62, 0.06, 14), mossM, 0, 0.17, 0));

  // 树前迷你红漆祈愿绘马架
  const rack = new THREE.Group();
  rack.position.set(0.42, 0.16, 0.46);
  rack.rotation.y = -0.55;
  const vermil = K.toon(0xd94848);
  for (const sx of [-0.16, 0.16]) rack.add(K.mesh(K.cyl(0.018, 0.02, 0.36, 6), vermil, sx, 0.18, 0));
  rack.add(K.mesh(K.box(0.42, 0.04, 0.08, 0.01), vermil, 0, 0.36, 0));
  for (let i = 0; i < 4; i++) {
    rack.add(K.mesh(K.box(0.06, 0.08, 0.016, 0.004), K.toon(0xf4d39e), -0.105 + i * 0.07, 0.24, 0.01));
  }
  g.add(rack);

  // 盘根古树干 + 四岔神木枝干
  g.add(K.mesh(K.cyl(0.20, 0.32, 1.42, 10), barkM, 0, 0.86, 0, { r: [0.04, 0, -0.06] }));
  g.add(K.mesh(K.cyl(0.10, 0.16, 0.90, 8), barkM, -0.38, 1.62, 0.10, { r: [0.18, 0, 0.64] }));
  g.add(K.mesh(K.cyl(0.10, 0.15, 0.88, 8), barkM, 0.36, 1.60, -0.08, { r: [-0.14, 0, -0.60] }));
  g.add(K.mesh(K.cyl(0.09, 0.14, 0.78, 8), barkM, 0.05, 1.68, 0.30, { r: [0.55, 0, 0.08] }));
  g.add(K.mesh(K.cyl(0.08, 0.13, 0.74, 8), barkM, -0.10, 1.66, -0.28, { r: [-0.52, 0, -0.12] }));

  // 超丰满柔粉发光樱花大树冠
  const crown = new THREE.Group();
  crown.position.set(0, 2.02, 0);
  g.add(crown);
  const pinkA = K.toon(0xffb3c9, { emissive: 0xff85ad, emissiveIntensity: 0.06 }).clone();
  const pinkB = K.toon(0xffd6e6, { emissive: 0xffa6c4, emissiveIntensity: 0.08 }).clone();
  const pinkC = K.toon(0xff92b4, { emissive: 0xff6b9d, emissiveIntensity: 0.06 }).clone();
  reg.night(pinkA, 0.06, 0.28);
  reg.night(pinkB, 0.08, 0.34);
  reg.night(pinkC, 0.06, 0.25);
  const puffs = [
    [0, 0.44, 0, 0.80, pinkA],
    [-0.72, 0.15, 0.18, 0.64, pinkB],
    [0.68, 0.16, -0.16, 0.62, pinkA],
    [-0.24, 0.10, 0.66, 0.58, pinkB],
    [0.26, 0.14, -0.62, 0.56, pinkC],
    [-0.50, 0.56, -0.36, 0.52, pinkB],
    [0.48, 0.56, 0.34, 0.50, pinkC],
    [0.06, 0.84, 0.08, 0.48, pinkB],
  ];
  puffs.forEach(([x, y, z, r, m]) => crown.add(K.mesh(K.sph(r, 11, 8), m, x, y, z, { s: [1.14, 0.82, 1.1] })));

  // 6 盏垂挂暖金神木灯笼与绘马
  const emaM = K.toon(0xf4d39e);
  const cordM = K.toon(0xe85d75, { noBrush: true });
  const lampM = K.toon(0xfff1c1, { emissive: 0xffc864, emissiveIntensity: 0.22, noBrush: true }).clone();
  reg.night(lampM, 0.22, 2.5);
  const lanterns = [];
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU + 0.35;
    const piv = new THREE.Group();
    piv.position.set(Math.cos(a) * 0.78, -0.16, Math.sin(a) * 0.78);
    piv.add(K.mesh(K.cyl(0.008, 0.008, 0.28, 4), cordM, 0, -0.14, 0, { shadow: false }));
    piv.add(K.mesh(K.sph(0.082, 8, 6), lampM, 0, -0.30, 0, { s: [0.9, 1.18, 0.9], shadow: false }));
    piv.add(K.mesh(K.box(0.08, 0.11, 0.02, 0.005), emaM, 0.11, -0.24, 0, { r: [0, 0, 0.08], shadow: false }));
    crown.add(piv);
    lanterns.push(piv);
  }

  // 60 片漫天飘洒樱花雨（InstancedMesh 1 DrawCall，白天极其醒目，点击彩蛋化作樱花旋风！）
  const NP = 60;
  const petalGeo = new THREE.PlaneGeometry(0.105, 0.075);
  const petalMat = new THREE.MeshBasicMaterial({
    color: 0xffcfe0, side: THREE.DoubleSide, transparent: true, opacity: 0.94,
  });
  petalMat.userData.outlineParameters = { visible: false };
  const petals = new THREE.InstancedMesh(petalGeo, petalMat, NP);
  petals.frustumCulled = false;
  const pCols = [0xffb7ce, 0xffe0eb, 0xff8fb8, 0xffffff, 0xffd1e0];
  const tmpC = new THREE.Color();
  for (let i = 0; i < NP; i++) {
    tmpC.setHex(pCols[i % pCols.length]);
    petals.setColorAt(i, tmpC);
  }
  if (petals.instanceColor) petals.instanceColor.needsUpdate = true;
  g.add(petals);

  const hl = K.halo(0xffc0d8, 2.8, 0.14);
  hl.position.set(0, 1.85, 0.15);
  reg.haloNight(hl, 0.14, 0.55);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(1.20, 0.28));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    const egg = aura.update(t);
    crown.rotation.z = Math.sin(t * (0.9 + egg * 4.5)) * (0.025 + egg * 0.075);
    crown.rotation.x = Math.cos(t * 0.7) * 0.02;
    lanterns.forEach((p, i) => { p.rotation.z = Math.sin(t * (1.7 + egg * 3.5) + i * 1.1) * (0.14 + egg * 0.25); });
    for (let i = 0; i < NP; i++) {
      const u = (t * (0.13 + rand(i * 3.1) * 0.09 + egg * 0.25) + rand(i * 7.3)) % 1;
      const a = rand(i * 5.7) * TAU + egg * t * 2.2;
      const r0 = 0.25 + rand(i * 2.3) * (1.25 + egg * 0.85);
      const driftX = -u * 1.45 + Math.sin(t * 1.6 + i * 1.9) * (0.30 + egg * 0.45);
      const driftZ = u * 0.55 + Math.cos(t * 1.3 + i * 2.1) * (0.26 + egg * 0.40);
      dummy.position.set(Math.cos(a) * r0 + driftX, 2.55 - u * 2.45 + egg * 0.35, Math.sin(a) * r0 + driftZ);
      dummy.rotation.set(t * 2.0 + i, t * 1.4 + i * 0.7, t * 2.4 + i * 1.3);
      const fade = Math.sin(u * Math.PI);
      dummy.scale.setScalar((0.65 + fade * 0.75) * (1 + egg * 0.55));
      dummy.updateMatrix();
      petals.setMatrixAt(i, dummy.matrix);
    }
    petals.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 16) 🌈 彩虹云桥光拱（95 万：双云墩金星石柱 + 6 色流光极光彩虹弧 + 36 颗炫彩星芒 + 淡金稀有环 + 点击虹光扫弧彩蛋）
export function buildRainbowArch(K, reg, span = 1.98) {
  const g = new THREE.Group();
  const aura = attachWonderAura(K, reg, g, 0.72, { skipBaseRing: true });
  const cloudM = K.toon(0xfff9f4, { emissive: 0xffe4f2, emissiveIntensity: 0.12 }).clone();
  const goldM = K.toon(GOLD_HEX, { metalness: 0.75, roughness: 0.24 });
  const goldGlow = K.toon(0xffe680, { emissive: 0xffc933, emissiveIntensity: 0.55, noBrush: true }).clone();
  reg.night(cloudM, 0.12, 0.52);
  reg.night(goldGlow, 0.55, 2.4);

  const cloudPuffs = [
    [0, 0.24, 0, 0.35], [-0.24, 0.18, 0.06, 0.24], [0.24, 0.20, -0.04, 0.25],
    [0.06, 0.44, 0.02, 0.24], [-0.14, 0.36, -0.08, 0.20],
  ];
  for (const sx of [-1, 1]) {
    const cg = new THREE.Group();
    cg.position.set(sx * span, 0, 0);
    // 云墩底部淡金稀有光环
    cg.add(K.mesh(K.tor(0.46, 0.020, 22), goldGlow, 0, 0.035, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    cloudPuffs.forEach(([x, y, z, r]) => cg.add(K.mesh(K.sph(r, 9, 7), cloudM, x, y, z, { s: [1.14, 0.85, 1.02] })));
    // 云顶小金星石柱
    cg.add(K.mesh(K.cyl(0.045, 0.06, 0.30, 8), goldM, 0, 0.58, 0));
    cg.add(K.mesh(K.star(0.11, 0.05, 0.03), goldGlow, 0, 0.82, 0, { shadow: false }));
    cg.add(K.contactShadow(0.55, 0.22));
    g.add(cg);
  }

  // 6 道流光彩虹主弧 + 外侧柔白极光光带
  const bandCols = [0xff6b94, 0xffa64d, 0xffe45e, 0x69e68e, 0x66c7ff, 0xc792ff];
  const archGroup = new THREE.Group();
  archGroup.position.set(0, 0.28, 0);
  archGroup.scale.set(1, 0.86, 1);
  g.add(archGroup);
  const bandMats = [];
  bandCols.forEach((col, bi) => {
    const r = span - bi * 0.066;
    const bm = K.toon(col, { emissive: col, emissiveIntensity: 0.34, noBrush: true }).clone();
    reg.night(bm, 0.34, 1.75);
    bandMats.push(bm);
    archGroup.add(K.mesh(K.tor(r, 0.044, 34, Math.PI), bm, 0, 0, 0, { shadow: false }));
  });
  const shimmerMat = new THREE.MeshBasicMaterial({
    color: 0xfff8e6, transparent: true, opacity: 0.26, depthWrite: false, blending: THREE.AdditiveBlending,
  });
  shimmerMat.userData.outlineParameters = { visible: false };
  archGroup.add(K.mesh(K.tor(span + 0.055, 0.022, 32, Math.PI), shimmerMat, 0, 0, 0, { shadow: false }));

  // 36 颗沿彩虹环绕飞舞的实例化七彩星芒（白天清晰夺目，点击彩蛋爆发出彩虹流星雨！）
  const NS = 36;
  const starM = K.toon(0xfff5b8, { emissive: 0xffe27a, emissiveIntensity: 0.65, noBrush: true }).clone();
  reg.night(starM, 0.65, 2.6);
  const stars = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.072, 0), starM, NS);
  stars.frustumCulled = false;
  const tmpC = new THREE.Color();
  for (let i = 0; i < NS; i++) {
    tmpC.setHex(bandCols[i % bandCols.length]);
    stars.setColorAt(i, tmpC);
  }
  if (stars.instanceColor) stars.instanceColor.needsUpdate = true;
  g.add(stars);

  const hl = K.halo(0xffe4c8, 3.2, 0.14);
  hl.position.set(0, 1.35, 0.12);
  reg.haloNight(hl, 0.14, 0.56);
  g.add(hl);
  g.userData.billboards = [hl];

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    const egg = aura.update(t);
    shimmerMat.opacity = 0.22 + 0.12 * Math.sin(t * 2.4) + egg * 0.45;
    for (let i = 0; i < NS; i++) {
      const u = ((i / NS) + t * (0.045 + egg * 0.16)) % 1;
      const a = 0.08 + u * (Math.PI - 0.16);
      const rad = span - 0.16 + Math.sin(i * 2.7 + t * 1.8) * (0.24 + egg * 0.32);
      const tw = (0.55 + 0.75 * (0.5 + 0.5 * Math.sin(t * 3.8 + i * 1.7))) * (1 + egg * 0.65);
      dummy.position.set(Math.cos(a) * rad, 0.28 + Math.sin(a) * rad * 0.86 + egg * 0.15, Math.sin(i * 3.1 + t * 1.6) * (0.20 + egg * 0.28));
      dummy.rotation.set(t * 1.4 + i, t * 2.0 + i, 0);
      dummy.scale.setScalar(tw);
      dummy.updateMatrix();
      stars.setMatrixAt(i, dummy.matrix);
    }
    stars.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 17) 🫧 复古泡泡花园机（120 万奇观 · 4.6.3 全面重做维多利亚奇观亭车：双侧反向联动黄铜齿轮风车 + 发光七彩皂液坩埚 + 三联黄铜号角 + 44 颗七彩大泡泡 + 点击狂喷彩蛋）
export function buildBubbleMachine(K, reg) {
  const g = new THREE.Group();
  const aura = attachWonderAura(K, reg, g, 0.72);
  const mintM = K.toon(0x7adbc5);
  const creamM = K.toon(CREAM);
  const brassM = K.toon(0xf5c451, { metalness: 0.75, roughness: 0.24 });
  const copperM = K.toon(0xd97d4c, { metalness: 0.58, roughness: 0.28 });
  const wheelM = K.toon(WOOD_DARK);

  // 八角复古华丽花车底盘 + 雕花金边 + 四只大黄铜轮
  g.add(K.mesh(K.box(0.82, 0.28, 0.58, 0.06), mintM, 0, 0.26, 0));
  g.add(K.mesh(K.box(0.88, 0.06, 0.64, 0.025), creamM, 0, 0.42, 0));
  g.add(K.mesh(K.box(0.90, 0.03, 0.66, 0.01), brassM, 0, 0.39, 0));
  for (const sx of [-0.34, 0.34]) {
    for (const sz of [-0.30, 0.30]) {
      g.add(K.mesh(K.cyl(0.135, 0.135, 0.055, 12), wheelM, sx, 0.135, sz, { r: [Math.PI / 2, 0, 0] }));
      g.add(K.mesh(K.tor(0.13, 0.016, 12), brassM, sx, 0.135, sz, { r: [Math.PI / 2, 0, 0] }));
      g.add(K.mesh(K.cyl(0.045, 0.045, 0.07, 8), brassM, sx, 0.135, sz, { r: [Math.PI / 2, 0, 0] }));
    }
  }

  // 四根铜柱撑起华丽复古尖顶泡泡亭盖
  for (const sx of [-0.34, 0.34]) for (const sz of [-0.22, 0.22]) {
    g.add(K.mesh(K.cyl(0.024, 0.028, 0.68, 7), brassM, sx, 0.78, sz));
  }
  g.add(K.mesh(K.cone(0.56, 0.30, 8), copperM, 0, 1.24, 0));
  g.add(K.mesh(K.tor(0.54, 0.024, 18), brassM, 0, 1.11, 0, { r: [Math.PI / 2, 0, 0] }));

  // 居中发光彩虹肥皂液玻璃坩埚（白天即散粉青流光！）
  const potGlow = K.toon(0xffd6f4, { emissive: 0xff80d5, emissiveIntensity: 0.42, noBrush: true }).clone();
  reg.night(potGlow, 0.42, 2.2);
  g.add(K.mesh(K.sph(0.22, 12, 9), potGlow, 0, 0.66, 0, { shadow: false }));
  g.add(K.mesh(K.tor(0.23, 0.025, 16), brassM, 0, 0.66, 0, { r: [Math.PI / 2, 0, 0] }));

  // 顶部三联黄铜号角泡泡喷口（带发光灯圈）
  const rimLamp = K.toon(0xfff0c4, { emissive: 0xffd880, emissiveIntensity: 0.32, noBrush: true }).clone();
  reg.night(rimLamp, 0.32, 2.3);
  const horns = [
    [0, 1.48, 0, 0, 0],
    [-0.22, 1.38, 0.08, 0.25, 0.38],
    [0.22, 1.38, -0.06, -0.22, -0.38],
  ];
  for (const [hx, hy, hz, rx, rz] of horns) {
    const hg = new THREE.Group();
    hg.position.set(hx, hy, hz);
    hg.rotation.set(rx, 0, rz);
    hg.add(K.mesh(K.cone(0.14, 0.24, 12), copperM, 0, 0, 0, { r: [Math.PI, 0, 0] }));
    hg.add(K.mesh(K.tor(0.135, 0.018, 14), rimLamp, 0, 0.11, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    g.add(hg);
  }

  // 双侧反向联动大黄铜齿轮风车
  const gearL = new THREE.Group();
  gearL.position.set(0, 0.28, 0.32);
  const gearR = new THREE.Group();
  gearR.position.set(0, 0.28, -0.32);
  for (const gg of [gearL, gearR]) {
    gg.add(K.mesh(K.tor(0.17, 0.022, 14), brassM, 0, 0, 0));
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * TAU;
      gg.add(K.mesh(K.box(0.04, 0.36, 0.018, 0.008), brassM, 0, 0, 0, { r: [0, 0, a] }));
    }
    gg.add(K.mesh(K.sph(0.05, 8, 6), copperM, 0, 0, 0.015));
  }
  g.add(gearL, gearR);

  // 44 颗实例化七彩反光大肥皂泡（白天极其华丽，点击彩蛋狂飙超大泡泡雨！）
  const NB = 44;
  const bubMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff, roughness: 0.04, metalness: 0.08, clearcoat: 1.0, clearcoatRoughness: 0.04,
    transparent: true, opacity: 0.56, depthWrite: false,
    emissive: new THREE.Color(0xcceeff), emissiveIntensity: 0.24,
  });
  bubMat.userData.outlineParameters = { visible: false };
  reg.night(bubMat, 0.24, 0.85);
  const bubbles = new THREE.InstancedMesh(K.sph(0.115, 10, 8), bubMat, NB);
  bubbles.frustumCulled = false;
  const bCols = [0xffa6dc, 0x8ef0ff, 0xffe885, 0xc7a4ff, 0x8ef5c8, 0xffc4a6];
  const tmpC = new THREE.Color();
  for (let i = 0; i < NB; i++) {
    tmpC.setHex(bCols[i % bCols.length]);
    bubbles.setColorAt(i, tmpC);
  }
  if (bubbles.instanceColor) bubbles.instanceColor.needsUpdate = true;
  g.add(bubbles);

  const hl = K.halo(0xc8f0ff, 2.4, 0.16);
  hl.position.set(0, 1.15, 0);
  reg.haloNight(hl, 0.16, 0.64);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.74, 0.26));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    const egg = aura.update(t);
    const spd = 2.4 + egg * 7.5;
    gearL.rotation.z = -t * spd;
    gearR.rotation.z = t * spd;
    for (let i = 0; i < NB; i++) {
      const u = (t * (0.16 + rand(i * 2.7) * 0.09 + egg * 0.22) + i / NB) % 1;
      const swayX = Math.sin(t * 2.2 + i * 1.7) * (0.18 + u * 0.65);
      const swayZ = Math.cos(t * 1.8 + i * 2.3) * (0.16 + u * 0.55);
      const dirX = ((i % 3) - 1) * 0.24;
      dummy.position.set(dirX + u * 0.35 + swayX, 1.48 + u * (2.45 + egg * 0.75), -u * 0.25 + swayZ);
      const big = (i % 7 === 0) ? 1.55 : 0.95;
      const sc = (0.48 + Math.sin(u * Math.PI) * 0.92) * big * (1 + egg * 0.55);
      const wob = 1 + Math.sin(t * 5.2 + i) * 0.08;
      dummy.scale.set(sc * wob, sc / wob, sc * wob);
      dummy.rotation.set(0, 0, 0);
      dummy.updateMatrix();
      bubbles.setMatrixAt(i, dummy.matrix);
    }
    bubbles.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 18) 🔭 星愿流星观测台（160 万奇观 · 4.6.3 全面重做皇家三层天文奇观：星象阶梯回廊 + 三环黄金浑天仪 + 双镜筒主望远镜 + 任意落点朝岛心划过金尾流星雨 + 点击召唤 7 颗流星雨彩蛋）
export function buildObservatory(K, reg) {
  const g = new THREE.Group();
  const aura = attachWonderAura(K, reg, g, 0.86);
  const wallM = K.toon(0xf8f3ea);
  const stoneM = K.toon(0xd6cfc2);
  const domeM = K.toon(0x2e4484, { roughness: 0.38 });
  const goldM = K.toon(GOLD_HEX, { metalness: 0.78, roughness: 0.22 });
  const starGlow = K.toon(0xfff4b8, { emissive: 0xffd43b, emissiveIntensity: 0.58, noBrush: true }).clone();
  const blueGlow = K.toon(0xb8ecff, { emissive: 0x56c8ff, emissiveIntensity: 0.45, noBrush: true }).clone();
  reg.night(starGlow, 0.58, 2.7);
  reg.night(blueGlow, 0.45, 2.2);

  // 一层：双层八角大理石星象露台 + 前阶梯 + 6 根拱廊立柱与彩窗
  g.add(K.mesh(K.cyl(0.84, 0.90, 0.14, 12), stoneM, 0, 0.07, 0));
  g.add(K.mesh(K.cyl(0.72, 0.76, 0.14, 12), wallM, 0, 0.19, 0));
  g.add(K.mesh(K.tor(0.75, 0.026, 24), goldM, 0, 0.26, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.box(0.42, 0.10, 0.28, 0.02), stoneM, 0, 0.06, 0.84));
  g.add(K.mesh(K.box(0.36, 0.10, 0.18, 0.02), wallM, 0, 0.14, 0.74));

  // 主塔身 + 6 根外围雕花金顶回廊柱 + 发光彩窗
  g.add(K.mesh(K.cyl(0.56, 0.62, 0.98, 14), wallM, 0, 0.72, 0));
  g.add(K.mesh(K.tor(0.60, 0.036, 22), goldM, 0, 1.22, 0, { r: [Math.PI / 2, 0, 0] }));
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU;
    g.add(K.mesh(K.cyl(0.042, 0.048, 0.94, 7), stoneM, Math.cos(a) * 0.68, 0.72, Math.sin(a) * 0.68));
    g.add(K.mesh(K.sph(0.055, 7, 5), goldM, Math.cos(a) * 0.68, 1.22, Math.sin(a) * 0.68));
    // 塔身发光暖窗
    const wa = a + Math.PI / 6;
    g.add(K.mesh(K.cyl(0.095, 0.095, 0.06, 10), i % 2 ? starGlow : blueGlow, Math.cos(wa) * 0.59, 0.76, Math.sin(wa) * 0.59, { r: [0, -wa, Math.PI / 2], shadow: false }));
  }

  // 二层：旋转深海星空蓝穹顶 + 金框观星天窗 + 双镜筒巨型黄铜望远镜
  const turret = new THREE.Group();
  turret.position.set(0, 1.23, 0);
  g.add(turret);
  const domeGeo = new THREE.SphereGeometry(0.60, 16, 12, 0, TAU, 0, Math.PI * 0.54);
  const domeMesh = new THREE.Mesh(domeGeo, domeM);
  domeMesh.castShadow = true;
  domeMesh.receiveShadow = true;
  turret.add(domeMesh);
  for (let i = 0; i < 4; i++) {
    turret.add(K.mesh(K.tor(0.605, 0.018, 20, Math.PI), goldM, 0, 0, 0, { r: [0, (i / 4) * Math.PI, 0] }));
  }
  for (let i = 0; i < 10; i++) {
    const a = (i / 10) * TAU;
    turret.add(K.mesh(K.sph(0.036, 6, 4), starGlow, Math.cos(a) * 0.50, 0.28 + (i % 2) * 0.14, Math.sin(a) * 0.50, { shadow: false }));
  }

  // 双镜筒豪华黄铜天文望远镜
  const scope = new THREE.Group();
  scope.position.set(0.32, 0.36, 0);
  scope.add(K.mesh(K.cyl(0.095, 0.072, 0.86, 10), goldM, 0.28, 0.20, 0, { r: [0, 0, -0.92] }));
  scope.add(K.mesh(K.cyl(0.042, 0.036, 0.58, 8), goldM, 0.22, 0.32, 0.08, { r: [0, 0, -0.92] }));
  scope.add(K.mesh(K.cyl(0.115, 0.105, 0.11, 10), blueGlow, 0.62, 0.44, 0, { r: [0, 0, -0.92], shadow: false }));
  turret.add(scope);

  // 三层：穹顶上方悬浮三环旋转黄金浑天仪（白天即极其醒目的奇观标志！）
  const armillary = new THREE.Group();
  armillary.position.set(0, 1.98, 0);
  const armA = K.mesh(K.tor(0.36, 0.020, 22), goldM, 0, 0, 0, { shadow: false });
  const armB = K.mesh(K.tor(0.28, 0.016, 18), starGlow, 0, 0, 0, { r: [Math.PI / 3, 0.4, 0], shadow: false });
  const armC = K.mesh(K.tor(0.20, 0.014, 16), blueGlow, 0, 0, 0, { r: [-Math.PI / 4, 0.8, 0], shadow: false });
  const armCore = K.mesh(K.star(0.11, 0.052, 0.035), starGlow, 0, 0, 0, { shadow: false });
  armillary.add(armA, armB, armC, armCore);
  g.add(armillary);

  // 7 颗自适应方向金尾流星雨（InstancedMesh 1 DrawCall，自动朝岛心方向在穹顶上空划过，拖到哪都完美入镜！）
  const N_MET = 7;
  const TRAIL = 6;
  const metMat = K.toon(0xfff6c4, { emissive: 0xffd859, emissiveIntensity: 0.85, noBrush: true }).clone();
  reg.night(metMat, 0.85, 3.2);
  const meteors = new THREE.InstancedMesh(K.sph(0.082, 7, 5), metMat, N_MET * TRAIL);
  meteors.frustumCulled = false;
  g.add(meteors);

  const hl = K.halo(0x9fc8ff, 2.5, 0.16);
  hl.position.set(0, 1.85, 0);
  reg.haloNight(hl, 0.16, 0.65);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.95, 0.28));

  const dummy = new THREE.Object3D();
  const toCenter = new THREE.Vector3();
  const perp = new THREE.Vector3();
  g.userData.anim = (t) => {
    const egg = aura.update(t);
    turret.rotation.y = -0.35 + Math.sin(t * (0.28 + egg * 0.9)) * 0.48;
    scope.rotation.z = Math.sin(t * 0.45) * 0.10 + egg * 0.32;
    armA.rotation.y = t * (0.85 + egg * 2.4);
    armA.rotation.x = Math.sin(t * 0.5) * 0.35;
    armB.rotation.z = -t * (1.15 + egg * 3.0);
    armC.rotation.x = t * (1.45 + egg * 3.5);
    armCore.rotation.y = t * 1.8;

    // 实时算世界坐标「从观测台指向岛心 (0, 0)」并转回局部方向，无论玩家把观测台拖到哪、怎么旋转，流星始终优雅掠过穹顶与农场上空！
    const wx = -g.position.x;
    const wz = -g.position.z;
    const wLen = Math.hypot(wx, wz);
    const dirWx = wLen > 0.2 ? wx / wLen : 0.85;
    const dirWz = wLen > 0.2 ? wz / wLen : -0.52;
    const cosR = Math.cos(-g.rotation.y);
    const sinR = Math.sin(-g.rotation.y);
    toCenter.set(dirWx * cosR + dirWz * sinR, 0, -dirWx * sinR + dirWz * cosR);
    perp.set(-toCenter.z, 0, toCenter.x);

    const activeCount = egg > 0.05 ? N_MET : 4;
    let idx = 0;
    for (let m = 0; m < N_MET; m++) {
      const enabled = m < activeCount;
      const cyc = (t * (0.34 + egg * 0.28) + m / activeCount) % 1;
      const active = enabled && cyc < 0.78;
      const u = Math.min(1, cyc / 0.78);
      const lateral = ((m % 5) - 2) * 0.62;
      const sy0 = 3.15 + (m % 3) * 0.32;
      for (let k = 0; k < TRAIL; k++) {
        const uk = Math.max(0, u - k * 0.048);
        const fade = active ? Math.sin(uk * Math.PI) : 0;
        const sc = fade * (1.25 - k * 0.17) * (1 + egg * 0.4);
        const along = -0.6 + uk * 4.2;
        dummy.position.set(
          toCenter.x * along + perp.x * lateral,
          sy0 - uk * 1.05,
          toCenter.z * along + perp.z * lateral,
        );
        dummy.scale.setScalar(Math.max(0.001, sc));
        dummy.rotation.set(0, 0, 0);
        dummy.updateMatrix();
        meteors.setMatrixAt(idx++, dummy.matrix);
      }
    }
    meteors.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 19) ✨ 浮空精灵树屋岛（220 万全游压轴镇园奇观 · 4.6.3 彻底重做！双层水晶尖底浮岛 + 发光精灵瀑布 + 吊桥灯笼 + 两层童话树屋 + 双倾角黄金星轨环 + 44 颗星光音符 + 点击银河音符爆发彩蛋）
export function buildFairyTreehouse(K, reg) {
  const g = new THREE.Group();
  const aura = attachWonderAura(K, reg, g, 1.05, { yBase: 0.22, skipBaseRing: true });
  const woodM = K.toon(WOOD);
  const woodD = K.toon(WOOD_DARK);
  const ropeM = K.toon(0xd9c39a);
  const goldM = K.toon(GOLD_HEX, { metalness: 0.78, roughness: 0.22 });
  const glowM = K.toon(0xfff3b8, { emissive: 0xffd166, emissiveIntensity: 0.48, noBrush: true }).clone();
  const aquaGlow = K.toon(0x9ceeff, { emissive: 0x38d0ff, emissiveIntensity: 0.45, noBrush: true }).clone();
  const pinkGlow = K.toon(0xffb8e6, { emissive: 0xff6bd6, emissiveIntensity: 0.42, noBrush: true }).clone();
  reg.night(glowM, 0.48, 2.8);
  reg.night(aquaGlow, 0.45, 2.3);
  reg.night(pinkGlow, 0.42, 2.2);

  // 弧形木绳吊桥 + 两侧暖金灯笼柱
  const bridge = new THREE.Group();
  for (let i = 0; i < 8; i++) {
    const u = i / 7;
    const bx = -1.48 + u * 1.02;
    const by = 0.08 + Math.sin(u * Math.PI) * 0.20;
    bridge.add(K.mesh(K.box(0.11, 0.032, 0.36, 0.008), woodM, bx, by, 0));
  }
  for (const sz of [-0.18, 0.18]) {
    bridge.add(K.mesh(K.cyl(0.012, 0.012, 1.06, 5), ropeM, -0.96, 0.34, sz, { r: [0, 0, Math.PI / 2], shadow: false }));
    for (const px of [-1.48, -0.46]) {
      bridge.add(K.mesh(K.cyl(0.026, 0.032, 0.42, 6), woodD, px, 0.21, sz));
      bridge.add(K.mesh(K.sph(0.042, 7, 5), glowM, px, 0.44, sz, { shadow: false }));
    }
  }
  g.add(bridge);

  // 微微上下浮动的双层水晶尖底精灵浮岛
  const isle = new THREE.Group();
  isle.position.set(0.22, 0.18, 0);
  g.add(isle);
  // 浮岛岩底 + 底部发光魔法蓝水晶簇
  isle.add(K.mesh(K.cone(0.88, 1.32, 9), K.toon(0x7c849c), 0, -0.78, 0, { r: [Math.PI, 0.3, 0], shadow: false }));
  isle.add(K.mesh(K.cone(0.24, 0.62, 6), aquaGlow, 0, -1.45, 0, { r: [Math.PI, 0, 0], shadow: false }));
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU + 0.4;
    isle.add(K.mesh(K.cone(0.12, 0.38, 5), i % 2 ? pinkGlow : aquaGlow, Math.cos(a) * 0.42, -0.92, Math.sin(a) * 0.42, { r: [Math.PI + 0.2, a, 0.18], shadow: false }));
  }
  // 土层 + 双层翡翠草坪 + 垂落花藤
  isle.add(K.mesh(K.cyl(0.92, 0.84, 0.24, 12), K.toon(0x8f6140), 0, -0.06, 0));
  isle.add(K.mesh(K.cyl(0.98, 0.92, 0.14, 12), K.toon(0x7cc85a), 0, 0.10, 0));
  isle.add(K.mesh(K.cyl(0.56, 0.62, 0.14, 10), K.toon(0x8bd668), 0.10, 0.22, -0.06));
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU + 0.7;
    isle.add(K.mesh(K.cyl(0.025, 0.012, 0.55 + (i % 2) * 0.22, 5), K.toon(0x4ea84e), Math.cos(a) * 0.92, -0.18, Math.sin(a) * 0.92, { shadow: false }));
  }

  // 精灵瀑布（从岛边倾泻而下的发光流瀑 + 雾气珠！）
  const fallM = new THREE.MeshBasicMaterial({ color: 0x9cf0ff, transparent: true, opacity: 0.76, depthWrite: false });
  fallM.userData.outlineParameters = { visible: false };
  isle.add(K.mesh(K.cyl(0.18, 0.18, 0.04, 10), aquaGlow, -0.35, 0.17, 0.58, { shadow: false }));
  isle.add(K.mesh(K.box(0.24, 1.38, 0.07, 0.02), fallM, -0.48, -0.52, 0.74, { r: [0.16, -0.52, 0], shadow: false }));
  const fallDrops = [];
  for (let i = 0; i < 8; i++) {
    const fd = K.mesh(K.sph(0.048, 6, 4), aquaGlow, -0.48, -0.2, 0.74, { shadow: false });
    isle.add(fd);
    fallDrops.push(fd);
  }

  // 两层童话神木蘑菇树屋（树洞拱门 + 二层木阳台 + 发光暖窗 + 双重珊瑚粉波点蘑菇屋顶 + 花冠）
  isle.add(K.mesh(K.cyl(0.36, 0.48, 1.10, 12), K.toon(0x785038), 0.10, 0.72, -0.04));
  isle.add(K.mesh(K.cyl(0.34, 0.40, 0.54, 12), K.toon(0xfff4df), 0.10, 1.18, -0.04));
  // 二层环绕小阳台 + 护栏
  isle.add(K.mesh(K.tor(0.45, 0.038, 16), woodM, 0.10, 0.96, -0.04, { r: [Math.PI / 2, 0, 0] }));
  isle.add(K.mesh(K.tor(0.45, 0.018, 16), goldM, 0.10, 1.08, -0.04, { r: [Math.PI / 2, 0, 0] }));
  // 树洞暖光拱门 + 4 扇圆窗
  isle.add(K.mesh(K.sph(0.13, 8, 6), glowM, -0.24, 0.56, 0.22, { s: [0.65, 1.25, 0.65], shadow: false }));
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU + 0.4;
    isle.add(K.mesh(K.sph(0.088, 7, 5), glowM, 0.10 + Math.cos(a) * 0.36, 1.20, -0.04 + Math.sin(a) * 0.36, { shadow: false }));
  }

  // 双层精灵波点蘑菇大屋顶 + 金星尖顶 + 嫩绿神木繁叶 + 垂挂小风铃灯
  const capM = K.toon(0xff6b9d);
  const spotM = K.toon(0xfff7e8);
  isle.add(K.mesh(K.sph(0.68, 14, 10), capM, 0.10, 1.54, -0.04, { s: [1.18, 0.66, 1.18] }));
  isle.add(K.mesh(K.cone(0.34, 0.42, 10), K.toon(0xff8fab), 0.10, 1.98, -0.04));
  isle.add(K.mesh(K.star(0.13, 0.06, 0.035), glowM, 0.10, 2.28, -0.04, { shadow: false }));
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    isle.add(K.mesh(K.sph(0.09, 7, 5), spotM, 0.10 + Math.cos(a) * 0.50, 1.66 + (i % 2) * 0.08, -0.04 + Math.sin(a) * 0.50, { s: [1, 0.65, 1] }));
  }
  isle.add(K.mesh(K.sph(0.38, 10, 8), K.toon(0x5ec962), 0.54, 1.88, -0.22));
  isle.add(K.mesh(K.sph(0.32, 10, 8), K.toon(0x80db72), -0.32, 1.96, 0.18));
  isle.add(K.mesh(K.sph(0.26, 9, 7), K.toon(0xffb3c9), 0.42, 2.08, 0.22));

  // 双倾角黄金与极光星轨环（绕整座浮空岛缓缓进动，白天夜晚皆王者气场！）
  const orbitA = K.mesh(K.tor(1.26, 0.022, 32), glowM, 0.10, 0.92, 0, { r: [Math.PI / 2 + 0.34, 0.2, 0], shadow: false });
  const orbitB = K.mesh(K.tor(1.42, 0.016, 32), aquaGlow, 0.10, 0.92, 0, { r: [Math.PI / 2 - 0.38, -0.3, 0], shadow: false });
  isle.add(orbitA, orbitB);

  // 44 颗环绕浮空精灵岛旋转飞升的炫彩星光与音符粒子（InstancedMesh 1 DrawCall）
  const NM = 44;
  const moteM = K.toon(0xffffff, { emissive: 0xffe066, emissiveIntensity: 0.72, noBrush: true }).clone();
  reg.night(moteM, 0.72, 2.8);
  const motes = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.060, 0), moteM, NM);
  motes.frustumCulled = false;
  const mCols = [0xffe066, 0xff85c0, 0x74e0ff, 0xc7a4ff, 0x8ef5b8];
  const tmpC = new THREE.Color();
  for (let i = 0; i < NM; i++) {
    tmpC.setHex(mCols[i % mCols.length]);
    motes.setColorAt(i, tmpC);
  }
  if (motes.instanceColor) motes.instanceColor.needsUpdate = true;
  isle.add(motes);

  const hl = K.halo(0xffe099, 3.0, 0.18);
  hl.position.set(0.10, 1.15, 0.18);
  reg.haloNight(hl, 0.18, 0.72);
  isle.add(hl);
  g.userData.billboards = [hl];

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    const egg = aura.update(t);
    isle.position.y = 0.18 + Math.sin(t * 1.15) * 0.10 + egg * 0.16;
    isle.rotation.y = Math.sin(t * 0.38) * 0.06;
    orbitA.rotation.z = t * (0.45 + egg * 2.2);
    orbitB.rotation.z = -t * (0.35 + egg * 1.8);
    // 精灵瀑布流动水珠
    fallDrops.forEach((fd, i) => {
      const u = (t * 0.85 + i / 8) % 1;
      fd.position.set(-0.48 - u * 0.10 + Math.sin(t * 5 + i) * 0.04, 0.12 - u * 1.32, 0.74 + u * 0.18);
      fd.scale.setScalar(0.55 + Math.sin(u * Math.PI) * 0.85);
    });
    for (let i = 0; i < NM; i++) {
      const a = t * (0.52 + (i % 3) * 0.16 + egg * 1.4) + (i / NM) * TAU;
      const u = (t * (0.18 + egg * 0.25) + i / NM) % 1;
      const rad = 0.82 + Math.sin(t * 1.3 + i) * 0.28 + egg * 0.45;
      dummy.position.set(0.10 + Math.cos(a) * rad, 0.15 + u * (2.35 + egg * 0.85), Math.sin(a) * rad);
      dummy.rotation.set(t * 1.6 + i, t * 2.0 + i, 0);
      dummy.scale.setScalar((0.50 + Math.sin(u * Math.PI) * 0.90) * (1 + egg * 0.6));
      dummy.updateMatrix();
      motes.setMatrixAt(i, dummy.matrix);
    }
    motes.instanceMatrix.needsUpdate = true;
  };
  return g;
}
