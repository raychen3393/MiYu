// 萌宠小农场 · 新增 13 件软陶微缩手办风农田可见装饰（纯代码建模，零外部资源，零 PointLight/SpotLight）
// 发光全部采用自发光材质（emissive + reg.night）+ K.halo 柔光晕，安全兼容泛光且零 GLSL pow 负数风险。
import * as THREE from 'three';
import { TAU, rand } from './kit.js';

const WOOD = 0xc98b56;
const WOOD_DARK = 0x8a5a3b;
const CREAM = 0xfff1d6;

// 1) 🚩 庆典三角彩旗（菜地正后方两根木杆拉起垂弧彩旗，默认近景一眼可见）
export function buildBunting(K, reg, half = 2.32) {
  const g = new THREE.Group();
  const poleM = K.toon(WOOD_DARK);
  const knobM = K.toon(0xffcf52, { roughness: 0.35 });
  for (const sx of [-1, 1]) {
    g.add(K.mesh(K.cyl(0.036, 0.045, 1.18, 8), poleM, sx * half, 0.59, 0));
    g.add(K.mesh(K.sph(0.058, 10, 8), knobM, sx * half, 1.2, 0));
    g.add(K.mesh(K.cyl(0.08, 0.09, 0.08, 8), K.toon(0xd9d2c5), sx * half, 0.04, 0));
  }
  const cols = [0xff6b8a, 0xffb347, 0xffe066, 0x69db7c, 0x74c0fc, 0xc7a4ff];
  const ropeM = K.toon(0xe6d3b3, { noBrush: true });
  const flags = [];
  const N = 11;
  for (let i = 0; i < N; i++) {
    const u = (i + 0.5) / N;
    const x = -half + u * (half * 2);
    const sag = Math.sin(u * Math.PI) * 0.24;
    const y = 1.12 - sag;
    const piv = new THREE.Group();
    piv.position.set(x, y, 0);
    piv.add(K.mesh(K.cone(0.115, 0.23, 4), K.toon(cols[i % cols.length]), 0, -0.115, 0, { s: [1, 1, 0.26], r: [Math.PI, Math.PI / 4, 0] }));
    g.add(piv);
    flags.push(piv);
    if (i % 2 === 1) {
      const bm = K.toon(0xfff3bf, { emissive: 0xffd27a, emissiveIntensity: 0, noBrush: true }).clone();
      reg.night(bm, 0.04, 1.8);
      g.add(K.mesh(K.sph(0.032, 6, 5), bm, x, y + 0.02, 0.02, { shadow: false }));
    }
  }
  for (let i = 0; i < 16; i++) {
    const u0 = i / 16, u1 = (i + 1) / 16;
    const x0 = -half + u0 * half * 2, x1 = -half + u1 * half * 2;
    const y0 = 1.12 - Math.sin(u0 * Math.PI) * 0.24, y1 = 1.12 - Math.sin(u1 * Math.PI) * 0.24;
    const len = Math.hypot(x1 - x0, y1 - y0);
    g.add(K.mesh(K.cyl(0.01, 0.01, len, 5), ropeM, (x0 + x1) / 2, (y0 + y1) / 2, 0, { r: [0, 0, Math.atan2(y1 - y0, x1 - x0) + Math.PI / 2], shadow: false }));
  }
  g.userData.anim = (t) => {
    flags.forEach((f, i) => { f.rotation.x = Math.sin(t * 2.2 + i * 0.55) * 0.22; });
  };
  return g;
}

// 2) ✨ 萤火玻璃罐灯（菜地四角外框 4 只圆润玻璃罐，夜里萤火自发光闪烁）
export function buildFireflyJars(K, reg, spanX = 2.68, zBack = -2.28, zFront = 2.86) {
  const g = new THREE.Group();
  const postM = K.toon(WOOD_DARK);
  const corkM = K.toon(0xd4a373);
  const glassM = new THREE.MeshPhysicalMaterial({
    color: 0xe6f8ff, roughness: 0.12, metalness: 0.05, transparent: true, opacity: 0.36, depthWrite: false,
  });
  glassM.userData.outlineParameters = { visible: false };
  const fireM = K.toon(0xfff59d, { emissive: 0xd9ff66, emissiveIntensity: 0.15, noBrush: true }).clone();
  reg.night(fireM, 0.15, 2.2);

  const corners = [[-spanX, zBack], [spanX, zBack], [-spanX, zFront], [spanX, zFront]];
  const bugs = [];
  const bills = [];
  corners.forEach(([x, z], ci) => {
    const j = new THREE.Group();
    j.position.set(x, 0, z);
    j.add(K.mesh(K.cyl(0.11, 0.13, 0.26, 8), postM, 0, 0.13, 0));
    const jar = new THREE.Mesh(K.cyl(0.11, 0.12, 0.24, 12), glassM);
    jar.position.y = 0.38;
    jar.renderOrder = 2;
    j.add(jar);
    j.add(K.mesh(K.cyl(0.085, 0.09, 0.05, 10), corkM, 0, 0.52, 0));
    j.add(K.mesh(K.tor(0.095, 0.015, 12), K.toon(0xb88652), 0, 0.49, 0, { r: [Math.PI / 2, 0, 0] }));
    for (let k = 0; k < 3; k++) {
      const b = K.mesh(K.sph(0.022, 6, 5), fireM, 0, 0.38, 0, { shadow: false });
      b.userData = { ci, k };
      j.add(b);
      bugs.push(b);
    }
    const h = K.halo(0xffe97a, 0.72, 0.0);
    h.position.y = 0.38;
    reg.haloNight(h, 0.04, 0.58);
    j.add(h);
    bills.push(h);
    j.add(K.contactShadow(0.22, 0.25));
    g.add(j);
  });
  g.userData.billboards = bills;
  g.userData.anim = (t) => {
    for (const b of bugs) {
      const { ci, k } = b.userData;
      const a = t * (1.2 + k * 0.35) + ci * 1.7 + k * 2.1;
      b.position.set(Math.cos(a) * 0.05, 0.37 + Math.sin(t * 2.1 + ci + k * 1.5) * 0.06, Math.sin(a) * 0.05);
      b.scale.setScalar(0.7 + 0.4 * (0.5 + 0.5 * Math.sin(t * 3.5 + ci + k)));
    }
  };
  return g;
}

// 3) 🌷 彩虹风车花圃（低矮花箱 + 3 支随风旋转的软陶小风车，前院不挡菜地）
export function buildPinwheelBed(K) {
  const g = new THREE.Group();
  g.add(K.mesh(K.box(0.96, 0.2, 0.46, 0.05), K.toon(WOOD), 0, 0.1, 0));
  g.add(K.mesh(K.box(0.86, 0.12, 0.36, 0.03), K.toon(0x7c5438), 0, 0.18, 0));
  const fCols = [0xff8fa3, 0xffe066, 0xffffff, 0xc7a4ff, 0xffb347, 0x74c0fc];
  for (let i = 0; i < 8; i++) {
    const x = -0.36 + (i / 7) * 0.72;
    const z = (i % 2 ? 0.09 : -0.09);
    g.add(K.mesh(K.sph(0.055, 8, 6), K.toon(0x5eb84c), x, 0.26, z));
    g.add(K.mesh(K.sph(0.038, 8, 6), K.toon(fCols[i % fCols.length]), x, 0.32, z + 0.02));
  }
  const wheels = [];
  const specs = [[-0.28, 0.54, 0], [0, 0.66, 0.04], [0.28, 0.52, -0.03]];
  const bladeCols = [0xff6b8a, 0xffd43b, 0x51cf66, 0x4dabf7];
  specs.forEach(([x, h, z], idx) => {
    g.add(K.mesh(K.cyl(0.015, 0.018, h, 6), K.toon(CREAM), x, 0.18 + h / 2, z));
    const hub = new THREE.Group();
    hub.position.set(x, 0.18 + h, z + 0.03);
    hub.add(K.mesh(K.sph(0.03, 8, 6), K.toon(0xfff3bf), 0, 0, 0.015));
    for (let k = 0; k < 4; k++) {
      const a = (k / 4) * TAU;
      const pv = new THREE.Group();
      pv.rotation.z = a;
      pv.add(K.mesh(K.box(0.09, 0.14, 0.02, 0.012), K.toon(bladeCols[(k + idx) % 4]), 0.04, 0.08, 0, { r: [0.18, 0, 0.18] }));
      hub.add(pv);
    }
    g.add(hub);
    wheels.push(hub);
  });
  g.add(K.contactShadow(0.65, 0.24));
  g.userData.anim = (t) => {
    wheels.forEach((w, i) => { w.rotation.z = -t * (1.8 + i * 0.45); });
  };
  return g;
}

// 4) 🍄 发光蘑菇灯阵（5 朵胖嘟嘟软陶大蘑菇，夜里伞盖与菌褶温柔自发光）
export function buildMushroomLamps(K, reg) {
  const g = new THREE.Group();
  const stemM = K.toon(0xfaf0df);
  const redCap = K.toon(0xff6b6b, { emissive: 0xff8a65, emissiveIntensity: 0.05 }).clone();
  const blueCap = K.toon(0x74c0fc, { emissive: 0x56ccf2, emissiveIntensity: 0.08 }).clone();
  const dotM = K.toon(0xfff9e6, { emissive: 0xffeaa7, emissiveIntensity: 0.1, noBrush: true }).clone();
  reg.night(redCap, 0.05, 1.15);
  reg.night(blueCap, 0.08, 1.35);
  reg.night(dotM, 0.1, 1.8);

  const spots = [
    [0, 0, 0.34, 0.2, true, 0.05],
    [-0.24, 0.12, 0.24, 0.14, false, -0.14],
    [0.24, 0.08, 0.22, 0.13, true, 0.16],
    [-0.1, -0.18, 0.18, 0.11, false, -0.08],
    [0.14, 0.22, 0.15, 0.095, true, 0.12],
  ];
  const bills = [];
  spots.forEach(([x, z, h, r, isRed, tilt], i) => {
    const m = new THREE.Group();
    m.position.set(x, 0, z);
    m.rotation.z = tilt;
    m.add(K.mesh(K.cyl(r * 0.42, r * 0.54, h, 10), stemM, 0, h / 2, 0));
    m.add(K.mesh(K.hemi(r, 14), isRed ? redCap : blueCap, 0, h - 0.02, 0, { s: [1.1, 0.85, 1.1] }));
    m.add(K.mesh(K.disc(r * 1.05, 14), dotM, 0, h - 0.015, 0, { r: [Math.PI, 0, 0], shadow: false }));
    for (let k = 0; k < 4; k++) {
      const a = k * 1.57 + i;
      m.add(K.mesh(K.sph(r * 0.16, 6, 5), dotM, Math.cos(a) * r * 0.62, h + r * 0.42, Math.sin(a) * r * 0.62, { s: [1, 0.5, 1], shadow: false }));
    }
    g.add(m);
  });
  const h = K.halo(0xa8e6ff, 1.05, 0.0);
  h.position.set(0, 0.36, 0);
  reg.haloNight(h, 0.02, 0.48);
  g.add(h);
  bills.push(h);
  g.add(K.contactShadow(0.55, 0.24));
  g.userData.billboards = bills;
  return g;
}

// 5) 🐱 招财猫摆件（软陶圆润招财猫 + 自动上下摆动招财右爪）
export function buildLuckyCat(K) {
  const g = new THREE.Group();
  // 红金软垫
  g.add(K.mesh(K.box(0.58, 0.1, 0.56, 0.045), K.toon(0xe03131), 0, 0.05, 0));
  g.add(K.mesh(K.box(0.62, 0.03, 0.6, 0.015), K.toon(0xffcf52, { roughness: 0.35 }), 0, 0.03, 0));
  // 胖墩身体 + 圆头
  const whiteM = K.toon(0xfffaf2);
  const orangeM = K.toon(0xffa94d);
  const redM = K.toon(0xe03131);
  const goldM = K.toon(0xffcf52, { metalness: 0.55, roughness: 0.28 });
  g.add(K.mesh(K.sph(0.21, 16, 12), whiteM, 0, 0.25, 0, { s: [1.02, 1.08, 0.96] }));
  g.add(K.mesh(K.sph(0.18, 16, 12), whiteM, 0, 0.5, 0.02, { s: [1.06, 0.92, 0.96] }));
  // 头顶橘色花纹 + 双耳
  g.add(K.mesh(K.sph(0.085, 10, 8), orangeM, -0.07, 0.61, 0.04, { s: [1.1, 0.55, 0.9] }));
  for (const s of [-1, 1]) {
    g.add(K.mesh(K.cone(0.068, 0.12, 8), s < 0 ? orangeM : whiteM, s * 0.12, 0.66, 0.01, { r: [0, 0, -s * 0.28] }));
    g.add(K.mesh(K.cone(0.038, 0.075, 6), K.toon(0xffb3c6), s * 0.12, 0.65, 0.035, { r: [0, 0, -s * 0.28], shadow: false }));
  }
  // 笑眼 + 红腮红 + 小鼻
  const ink = K.toon(0x2b2522, { noBrush: true });
  for (const s of [-1, 1]) {
    g.add(K.mesh(K.tor(0.026, 0.008, 8, Math.PI), ink, s * 0.068, 0.51, 0.185, { shadow: false }));
    g.add(K.mesh(K.sph(0.026, 8, 6), K.flat(0xff8fa3, { transparent: true, opacity: 0.78 }), s * 0.105, 0.47, 0.172, { s: [1.2, 0.6, 0.4], shadow: false }));
  }
  g.add(K.mesh(K.sph(0.016, 8, 6), K.toon(0xff6b8a), 0, 0.485, 0.196, { shadow: false }));
  // 红围兜 + 金铃铛
  g.add(K.mesh(K.tor(0.155, 0.024, 18), redM, 0, 0.37, 0.02, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.sph(0.042, 10, 8), goldM, 0, 0.34, 0.185));
  // 左爪抱大金币
  g.add(K.mesh(K.caps(0.045, 0.08, 8), whiteM, -0.14, 0.26, 0.13, { r: [0.4, 0, 0.5] }));
  g.add(K.mesh(K.cyl(0.075, 0.075, 0.024, 14), goldM, -0.05, 0.23, 0.2, { r: [Math.PI / 2, 0, 0.15], s: [0.85, 1, 1.25] }));
  // 自动招财右爪（枢轴在肩膀）
  const arm = new THREE.Group();
  arm.position.set(0.16, 0.33, 0.07);
  arm.add(K.mesh(K.caps(0.048, 0.12, 10), whiteM, 0.02, 0.08, 0.03, { r: [-0.3, 0, -0.2] }));
  arm.add(K.mesh(K.sph(0.052, 10, 8), whiteM, 0.03, 0.17, 0.06));
  g.add(arm);
  g.add(K.contactShadow(0.42, 0.26));
  g.userData.anim = (t) => {
    arm.rotation.x = -0.22 + Math.sin(t * 3.4) * 0.46;
  };
  return g;
}

// 6) 🍵 樱花茶亭桌（粉色大油纸伞 + 矮木茶桌 + 抹茶壶团子 + 飘落樱花瓣）
export function buildSakuraTea(K) {
  const g = new THREE.Group();
  // 圆木茶桌 + 两只坐垫
  g.add(K.mesh(K.cyl(0.36, 0.36, 0.06, 16), K.toon(WOOD), 0, 0.28, 0));
  for (let i = 0; i < 4; i++) {
    const a = i * (Math.PI / 2) + 0.4;
    g.add(K.mesh(K.cyl(0.028, 0.032, 0.28, 6), K.toon(WOOD_DARK), Math.cos(a) * 0.22, 0.14, Math.sin(a) * 0.22));
  }
  const cushCols = [0xffb3c6, 0xffe066];
  for (let i = 0; i < 2; i++) {
    const a = i * Math.PI + 0.45;
    g.add(K.mesh(K.cyl(0.15, 0.16, 0.06, 12), K.toon(cushCols[i]), Math.cos(a) * 0.48, 0.03, Math.sin(a) * 0.48));
  }
  // 抹茶壶 + 茶杯 + 团子盘
  g.add(K.mesh(K.sph(0.065, 10, 8), K.toon(0x5fa65b), -0.06, 0.35, -0.04, { s: [1, 0.85, 1] }));
  g.add(K.mesh(K.cyl(0.025, 0.022, 0.04, 8), K.toon(CREAM), 0.11, 0.33, 0.06));
  g.add(K.mesh(K.cyl(0.025, 0.022, 0.04, 8), K.toon(CREAM), -0.1, 0.33, 0.12));
  g.add(K.mesh(K.cyl(0.08, 0.075, 0.015, 12), K.toon(0xf8f4ec), 0.09, 0.32, -0.08));
  [0xffb3c6, 0xffffff, 0x8ce99a].forEach((c, i) => g.add(K.mesh(K.sph(0.024, 8, 6), K.toon(c), 0.06 + i * 0.03, 0.345, -0.08)));

  // 倾斜粉色樱花油纸伞
  const umb = new THREE.Group();
  umb.position.set(-0.22, 0, -0.22);
  umb.rotation.set(0.08, 0.3, -0.1);
  umb.add(K.mesh(K.cyl(0.026, 0.032, 1.15, 8), K.toon(WOOD_DARK), 0, 0.57, 0));
  umb.add(K.mesh(K.cone(0.68, 0.28, 10), K.toon(0xffa6c1), 0, 1.14, 0));
  umb.add(K.mesh(K.cone(0.54, 0.22, 10), K.toon(0xffccd9), 0, 1.18, 0));
  umb.add(K.mesh(K.sph(0.045, 8, 6), K.toon(0xffd43b), 0, 1.3, 0));
  g.add(umb);

  // 飘落樱花瓣
  const petals = [];
  const pm = K.flat(0xffc2d4);
  for (let i = 0; i < 6; i++) {
    const p = K.mesh(K.sph(0.025, 6, 4), pm, 0, 0.8, 0, { s: [1.3, 0.25, 0.8], shadow: false });
    g.add(p);
    petals.push(p);
  }
  g.add(K.contactShadow(0.72, 0.25));
  g.userData.anim = (t) => {
    petals.forEach((p, i) => {
      const u = (t * 0.22 + i / 6) % 1;
      const a = t * 0.9 + i * 1.1;
      p.position.set(Math.cos(a) * (0.28 + u * 0.24), 1.05 - u * 0.92, Math.sin(a) * (0.28 + u * 0.24));
      p.rotation.set(t * 2 + i, t + i, 0);
    });
  };
  return g;
}

// 7) ♨️ 露天温泉石池（圆润鹅卵石汤池 + 暖青温泉水 + 袅袅热气 + 小木桶）
export function buildOnsenPool(K, reg) {
  const g = new THREE.Group();
  const rockA = K.toon(0x9ea5b0);
  const rockB = K.toon(0x888f9b);
  for (let i = 0; i < 14; i++) {
    const a = (i / 14) * TAU;
    const rr = 0.62 + (i % 2) * 0.04;
    const sz = 0.14 + (i % 3) * 0.035;
    g.add(K.mesh(K.sph(sz, 10, 8), i % 2 ? rockA : rockB, Math.cos(a) * rr, 0.08 + (i % 2) * 0.03, Math.sin(a) * rr * 0.84, { s: [1.2, 0.72, 1.05] }));
  }
  const waterM = K.toon(0x74d4f0, { roughness: 0.16, emissive: 0x3ec6e8, emissiveIntensity: 0.16, noBrush: true }).clone();
  reg.night(waterM, 0.16, 0.85);
  g.add(K.mesh(K.cyl(0.58, 0.58, 0.08, 22), waterM, 0, 0.09, 0, { s: [1, 1, 0.82], shadow: false }));

  // 竹筒进水口 + 小木桶毛巾
  const bamboo = K.toon(0x74b85e);
  g.add(K.mesh(K.cyl(0.035, 0.04, 0.36, 8), bamboo, -0.58, 0.2, -0.25));
  g.add(K.mesh(K.cyl(0.028, 0.028, 0.32, 8), bamboo, -0.45, 0.34, -0.2, { r: [0, 0, -1.2] }));
  g.add(K.mesh(K.cyl(0.1, 0.085, 0.12, 10), K.toon(0xd9a066), 0.56, 0.08, 0.36));
  g.add(K.mesh(K.box(0.11, 0.025, 0.09, 0.01), K.toon(0xffffff), 0.56, 0.155, 0.36));

  // 袅袅白雾气球
  const steamM = new THREE.MeshBasicMaterial({ color: 0xf4fbff, transparent: true, opacity: 0.52, depthWrite: false });
  steamM.userData.outlineParameters = { visible: false };
  const puffs = [];
  for (let i = 0; i < 6; i++) {
    const p = new THREE.Mesh(K.sph(0.1, 10, 8), steamM);
    g.add(p);
    puffs.push(p);
  }
  const h = K.halo(0x88e6ff, 1.35, 0.0);
  h.position.set(0, 0.25, 0);
  reg.haloNight(h, 0.02, 0.42);
  g.add(h);
  g.userData.billboards = [h];
  g.add(K.contactShadow(0.82, 0.24));
  g.userData.anim = (t) => {
    puffs.forEach((p, i) => {
      const u = (t * 0.24 + i / 6) % 1;
      const a = i * 1.15;
      p.position.set(Math.cos(a) * 0.26 + Math.sin(t + i) * 0.06, 0.18 + u * 0.62, Math.sin(a) * 0.2);
      p.scale.setScalar((0.55 + u * 1.1) * Math.sin(u * Math.PI));
    });
  };
  return g;
}

// 8) 🎠 旋转木马音乐盒（红白条纹尖顶棚 + 4 匹软陶小木马旋转起伏 + 夜景彩灯）
export function buildCarousel(K, reg) {
  const g = new THREE.Group();
  const goldM = K.toon(0xffcf52, { metalness: 0.5, roughness: 0.28 });
  const creamM = K.toon(CREAM);
  const redM = K.toon(0xff6b8a);
  g.add(K.mesh(K.cyl(0.68, 0.74, 0.14, 16), creamM, 0, 0.07, 0));
  g.add(K.mesh(K.tor(0.69, 0.025, 20), goldM, 0, 0.14, 0, { r: [Math.PI / 2, 0, 0] }));
  g.add(K.mesh(K.cyl(0.1, 0.13, 1.02, 12), creamM, 0, 0.65, 0));

  const spin = new THREE.Group();
  g.add(spin);
  // 8 瓣条纹顶棚
  spin.add(K.mesh(K.cone(0.76, 0.42, 8), redM, 0, 1.32, 0));
  spin.add(K.mesh(K.cone(0.77, 0.41, 4), creamM, 0, 1.32, 0, { r: [0, Math.PI / 4, 0], s: [0.98, 0.99, 0.98] }));
  spin.add(K.mesh(K.tor(0.74, 0.032, 20), goldM, 0, 1.12, 0, { r: [Math.PI / 2, 0, 0] }));
  spin.add(K.mesh(K.sph(0.08, 10, 8), goldM, 0, 1.56, 0));

  // 檐边 8 颗夜景自发光彩灯珠
  const lampCols = [0xfff3bf, 0xffb3c6, 0xa5d8ff, 0xffe066];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    const lm = K.toon(lampCols[i % 4], { emissive: lampCols[i % 4], emissiveIntensity: 0.05, noBrush: true }).clone();
    reg.night(lm, 0.05, 2.0);
    spin.add(K.mesh(K.sph(0.035, 6, 5), lm, Math.cos(a) * 0.72, 1.09, Math.sin(a) * 0.72, { shadow: false }));
  }

  // 4 匹软陶小木马
  const horseCols = [0xffffff, 0xffd6e7, 0xc5e6ff, 0xfff0b3];
  const horses = [];
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU;
    const r = 0.46;
    spin.add(K.mesh(K.cyl(0.015, 0.015, 0.96, 6), goldM, Math.cos(a) * r, 0.62, Math.sin(a) * r));
    const h = new THREE.Group();
    h.position.set(Math.cos(a) * r, 0.48, Math.sin(a) * r);
    h.rotation.y = -a;
    const hm = K.toon(horseCols[i]);
    h.add(K.mesh(K.caps(0.068, 0.14, 10), hm, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
    h.add(K.mesh(K.sph(0.062, 10, 8), hm, 0, 0.09, 0.1));
    h.add(K.mesh(K.box(0.075, 0.035, 0.09, 0.012), redM, 0, 0.055, -0.01));
    spin.add(h);
    horses.push(h);
  }
  const hl = K.halo(0xffe09a, 1.45, 0.0);
  hl.position.set(0, 0.88, 0);
  reg.haloNight(hl, 0.02, 0.42);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.85, 0.28));
  g.userData.anim = (t) => {
    spin.rotation.y = t * 0.48;
    horses.forEach((h, i) => { h.position.y = 0.5 + Math.sin(t * 2.2 + i * 1.57) * 0.1; });
  };
  return g;
}

// 9) 🐝 蜂蜜养蜂箱（叠层鹅黄软陶蜂箱 + 琥珀蜂蜜滴 + 3 只绕飞小蜜蜂）
export function buildBeehive(K) {
  const g = new THREE.Group();
  const standM = K.toon(WOOD_DARK);
  for (const sx of [-0.18, 0.18]) for (const sz of [-0.16, 0.16]) g.add(K.mesh(K.cyl(0.025, 0.03, 0.16, 6), standM, sx, 0.08, sz));
  const boxA = K.toon(0xffd966);
  const boxB = K.toon(0xf4c44e);
  g.add(K.mesh(K.box(0.46, 0.18, 0.42, 0.04), boxA, 0, 0.24, 0));
  g.add(K.mesh(K.box(0.46, 0.18, 0.42, 0.04), boxB, 0, 0.42, 0));
  g.add(K.mesh(K.box(0.54, 0.09, 0.5, 0.04), K.toon(0xc95a43), 0, 0.56, 0, { r: [0.06, 0, 0] }));
  // 入口 + 滴落蜂蜜
  g.add(K.mesh(K.box(0.16, 0.04, 0.03, 0.01), K.toon(0x3b2d26), 0, 0.2, 0.21));
  const honeyM = K.toon(0xffa928, { roughness: 0.2, emissive: 0xd97706, emissiveIntensity: 0.12 });
  g.add(K.mesh(K.sph(0.035, 8, 6), honeyM, 0.07, 0.19, 0.22, { s: [0.9, 1.4, 0.7], shadow: false }));

  // 3 只小蜜蜂
  const bees = [];
  const beeBody = K.toon(0xffd43b);
  const beeStripe = K.toon(0x2b2522, { noBrush: true });
  const wingM = K.flat(0xffffff, { transparent: true, opacity: 0.85 });
  for (let i = 0; i < 3; i++) {
    const b = new THREE.Group();
    b.add(K.mesh(K.sph(0.036, 8, 6), beeBody, 0, 0, 0, { s: [0.85, 0.85, 1.25], shadow: false }));
    b.add(K.mesh(K.tor(0.03, 0.008, 8), beeStripe, 0, 0, 0, { shadow: false }));
    for (const s of [-1, 1]) b.add(K.mesh(K.sph(0.022, 6, 4), wingM, s * 0.03, 0.025, 0, { s: [1.1, 0.25, 0.7], shadow: false }));
    g.add(b);
    bees.push(b);
  }
  g.add(K.contactShadow(0.45, 0.24));
  g.userData.anim = (t) => {
    bees.forEach((b, i) => {
      const a = t * (1.8 + i * 0.35) + i * 2.1;
      const r = 0.38 + Math.sin(t * 1.4 + i) * 0.08;
      b.position.set(Math.cos(a) * r, 0.56 + Math.sin(t * 2.8 + i * 1.7) * 0.12, Math.sin(a) * r);
      b.rotation.y = -a;
    });
  };
  return g;
}

// 10) ⛺ 露营小帐篷（奶油尖顶软陶帐篷 + 门口圆石小篝火，夜里暖光跳动）
export function buildCampTent(K, reg) {
  const g = new THREE.Group();
  const tentM = K.toon(0xfff5e4);
  const stripeM = K.toon(0xe07a5f);
  g.add(K.mesh(K.cone(0.62, 0.92, 8), tentM, 0, 0.46, 0));
  g.add(K.mesh(K.cyl(0.62, 0.64, 0.14, 8), stripeM, 0, 0.07, 0));
  g.add(K.mesh(K.sph(0.055, 8, 6), stripeM, 0, 0.94, 0));
  // 帐篷门洞 + 卷起帘子
  g.add(K.mesh(K.cone(0.22, 0.46, 4), K.toon(0x3d302a), 0, 0.24, 0.38, { s: [1, 1, 0.5] }));
  for (const s of [-1, 1]) g.add(K.mesh(K.caps(0.04, 0.34, 6), stripeM, s * 0.2, 0.26, 0.42, { r: [0.35, 0, s * 0.32] }));

  // 门口圆石小篝火（全自发光，零 PointLight）
  const fireG = new THREE.Group();
  fireG.position.set(0.45, 0, 0.52);
  const stoneM = K.toon(0x9ea5b0);
  for (let i = 0; i < 7; i++) {
    const a = (i / 7) * TAU;
    fireG.add(K.mesh(K.sph(0.055, 7, 5), stoneM, Math.cos(a) * 0.18, 0.03, Math.sin(a) * 0.18, { s: [1.1, 0.65, 1] }));
  }
  for (let i = 0; i < 3; i++) fireG.add(K.mesh(K.cyl(0.022, 0.024, 0.24, 6), K.toon(WOOD_DARK), 0, 0.04, 0, { r: [0.3, i * 1.05, Math.PI / 2] }));
  const flameA = K.toon(0xff6b2b, { emissive: 0xff5a1f, emissiveIntensity: 0.7, noBrush: true }).clone();
  const flameB = K.toon(0xffe066, { emissive: 0xffd43b, emissiveIntensity: 0.9, noBrush: true }).clone();
  reg.night(flameA, 0.6, 2.2);
  reg.night(flameB, 0.8, 2.4);
  const f1 = K.mesh(K.cone(0.085, 0.22, 6), flameA, 0, 0.15, 0, { shadow: false });
  const f2 = K.mesh(K.cone(0.05, 0.16, 6), flameB, 0.01, 0.14, 0.01, { shadow: false });
  fireG.add(f1, f2);
  const h = K.halo(0xff9c4a, 0.95, 0.0);
  h.position.set(0, 0.18, 0);
  reg.haloNight(h, 0.08, 0.68);
  fireG.add(h);
  g.add(fireG);
  g.add(K.contactShadow(0.75, 0.26));
  g.userData.billboards = [h];
  g.userData.anim = (t) => {
    f1.scale.set(1 + Math.sin(t * 8) * 0.12, 0.88 + Math.sin(t * 11) * 0.22, 1 + Math.cos(t * 7) * 0.12);
    f2.scale.set(1, 0.85 + Math.cos(t * 13) * 0.25, 1);
  };
  return g;
}

// 11) 🎈 彩虹热气球（悬浮在浮岛左后云海低空，零占地零穿模，拉远超惊艳）
export function buildHotBalloon(K, reg) {
  const g = new THREE.Group();
  const body = new THREE.Group();
  g.add(body);
  const cols = [0xff6b8a, 0xffb347, 0xffe066, 0x69db7c, 0x74c0fc, 0xc7a4ff];
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU;
    body.add(K.mesh(K.sph(0.56, 12, 10), K.toon(cols[i]), Math.cos(a) * 0.14, 0.9, Math.sin(a) * 0.14, { s: [0.76, 1.18, 0.76], shadow: false }));
  }
  body.add(K.mesh(K.cyl(0.24, 0.16, 0.16, 10), K.toon(CREAM), 0, 0.28, 0, { shadow: false }));
  // 喷火口自发光
  const burnerM = K.toon(0xffe066, { emissive: 0xff922b, emissiveIntensity: 0.35, noBrush: true }).clone();
  reg.night(burnerM, 0.35, 2.4);
  body.add(K.mesh(K.sph(0.085, 8, 6), burnerM, 0, 0.16, 0, { shadow: false }));
  // 4 根细绳 + 藤篮
  const ropeM = K.toon(0xd9c39a, { noBrush: true });
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) {
    body.add(K.mesh(K.cyl(0.008, 0.008, 0.44, 4), ropeM, sx * 0.12, 0.0, sz * 0.12, { shadow: false }));
  }
  body.add(K.mesh(K.box(0.32, 0.24, 0.32, 0.04), K.toon(0xb07a4c), 0, -0.26, 0, { shadow: false }));
  body.add(K.mesh(K.box(0.36, 0.04, 0.36, 0.015), K.toon(0x8a5a3b), 0, -0.14, 0, { shadow: false }));
  const h = K.halo(0xffb866, 1.6, 0.0);
  h.position.set(0, 0.22, 0);
  reg.haloNight(h, 0.04, 0.58);
  body.add(h);
  g.userData.billboards = [h];
  g.userData.anim = (t) => {
    body.position.y = Math.sin(t * 0.75) * 0.22;
    body.rotation.y = Math.sin(t * 0.25) * 0.25;
    body.rotation.z = Math.sin(t * 0.55) * 0.04;
  };
  return g;
}

// 12) 🏮 祈福孔明灯阵（7 盏暖金软陶孔明灯绕浮岛后空缓缓飘升闪烁）
export function buildSkyLanterns(K, reg) {
  const g = new THREE.Group();
  const paperA = K.toon(0xffb86c, { emissive: 0xff8c38, emissiveIntensity: 0.35, noBrush: true }).clone();
  const paperB = K.toon(0xffe082, { emissive: 0xffb74d, emissiveIntensity: 0.4, noBrush: true }).clone();
  reg.night(paperA, 0.35, 1.9);
  reg.night(paperB, 0.4, 2.1);
  const rimM = K.toon(0x8a5a3b);
  const items = [];
  const bills = [];
  for (let i = 0; i < 7; i++) {
    const l = new THREE.Group();
    const s = 0.75 + rand(i * 3.1) * 0.55;
    l.add(K.mesh(K.cyl(0.14, 0.095, 0.24, 10), i % 2 ? paperA : paperB, 0, 0, 0, { shadow: false }));
    l.add(K.mesh(K.tor(0.095, 0.012, 10), rimM, 0, -0.12, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    const h = K.halo(0xffb866, 0.85, 0.0);
    reg.haloNight(h, 0.06, 0.55);
    l.add(h);
    bills.push(h);
    l.scale.setScalar(s);
    l.userData = {
      bx: (rand(i * 5.7) - 0.5) * 5.4,
      bz: (rand(i * 7.3) - 0.5) * 1.8,
      ph: i / 7,
      sp: 0.045 + rand(i * 2.9) * 0.025,
    };
    g.add(l);
    items.push(l);
  }
  g.userData.billboards = bills;
  g.userData.anim = (t) => {
    for (const l of items) {
      const u = (t * l.userData.sp + l.userData.ph) % 1;
      l.position.set(
        l.userData.bx + Math.sin(t * 0.6 + l.userData.ph * TAU) * 0.38,
        1.45 + u * 2.9,
        l.userData.bz + Math.cos(t * 0.5 + l.userData.ph * TAU) * 0.25,
      );
      const fade = Math.sin(u * Math.PI);
      l.visible = fade > 0.04;
    }
  };
  return g;
}

// 13) 🎡 迷你摩天轮（满级镇园奇观：软陶人字支架 + 8 彩色自平衡座舱 + 16 颗夜景彩灯）
export function buildFerrisWheel(K, reg) {
  const g = new THREE.Group();
  const baseM = K.toon(0xd9d2c5);
  const frameM = K.toon(0xfff6e8);
  const goldM = K.toon(0xffcf52, { metalness: 0.5, roughness: 0.28 });
  g.add(K.mesh(K.box(1.24, 0.14, 0.72, 0.04), baseM, 0, 0.07, 0));
  // 软陶 A 字支架
  for (const sz of [-0.22, 0.22]) {
    for (const sx of [-1, 1]) {
      g.add(K.mesh(K.cyl(0.036, 0.048, 1.38, 8), frameM, sx * 0.32, 0.74, sz, { r: [0, 0, sx * 0.36] }));
    }
  }
  g.add(K.mesh(K.cyl(0.075, 0.075, 0.58, 12), goldM, 0, 1.36, 0, { r: [Math.PI / 2, 0, 0] }));

  // 旋转大轮盘
  const wheel = new THREE.Group();
  wheel.position.set(0, 1.36, 0);
  g.add(wheel);
  const R = 0.88;
  for (const sz of [-0.1, 0.1]) {
    wheel.add(K.mesh(K.tor(R, 0.028, 28), frameM, 0, 0, sz));
    wheel.add(K.mesh(K.tor(R * 0.58, 0.018, 22), goldM, 0, 0, sz));
  }
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    wheel.add(K.mesh(K.cyl(0.014, 0.014, R * 2, 5), goldM, 0, 0, 0, { r: [0, 0, a] }));
  }
  // 轮缘 16 颗夜景自发光彩灯
  const bulbCols = [0xff6b8a, 0xffe066, 0x69db7c, 0x74c0fc];
  for (let i = 0; i < 16; i++) {
    const a = (i / 16) * TAU;
    const bm = K.toon(bulbCols[i % 4], { emissive: bulbCols[i % 4], emissiveIntensity: 0.06, noBrush: true }).clone();
    reg.night(bm, 0.06, 2.0);
    wheel.add(K.mesh(K.sph(0.028, 6, 5), bm, Math.cos(a) * R, Math.sin(a) * R, 0.13, { shadow: false }));
  }

  // 8 个彩色圆润座舱（反向自平衡，始终保持垂直向下！）
  const cabCols = [0xff6b8a, 0xffa94d, 0xffe066, 0x69db7c, 0x74c0fc, 0xb197fc, 0xff8fa3, 0x63e6be];
  const cabins = [];
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    const piv = new THREE.Group();
    piv.position.set(Math.cos(a) * R, Math.sin(a) * R, 0);
    piv.add(K.mesh(K.cyl(0.012, 0.012, 0.08, 5), goldM, 0, -0.04, 0, { shadow: false }));
    piv.add(K.mesh(K.box(0.2, 0.18, 0.18, 0.05), K.toon(cabCols[i]), 0, -0.15, 0));
    piv.add(K.mesh(K.box(0.22, 0.04, 0.2, 0.015), K.toon(CREAM), 0, -0.07, 0));
    wheel.add(piv);
    cabins.push(piv);
  }
  const hl = K.halo(0xffdc8a, 1.8, 0.0);
  hl.position.set(0, 1.36, 0.15);
  reg.haloNight(hl, 0.02, 0.36);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.95, 0.28));
  g.userData.anim = (t) => {
    const ang = t * 0.28;
    wheel.rotation.z = ang;
    for (const c of cabins) c.rotation.z = -ang;
  };
  return g;
}

// =========================================================================
// 4.5.0 新增 5 件高阶温馨特效装饰（全部零真光源、实例化粒子低 DrawCall）
// =========================================================================

// 14) 🌸 千年樱花许愿树（粉白蓬松软陶树冠 + 许愿绘马灯笼 + 实例化漫天飘落樱花雨）
export function buildSakuraTree(K, reg) {
  const g = new THREE.Group();
  const barkM = K.toon(0x7c533c);
  const stoneM = K.toon(0xd6cfc2);
  const mossM = K.toon(0x6db85a);

  // 石砌树池底座
  g.add(K.mesh(K.cyl(0.68, 0.74, 0.16, 12), stoneM, 0, 0.08, 0));
  g.add(K.mesh(K.cyl(0.56, 0.6, 0.06, 12), mossM, 0, 0.17, 0));

  // 粗壮微弯古树干 + 三岔枝干
  g.add(K.mesh(K.cyl(0.18, 0.28, 1.35, 10), barkM, 0, 0.82, 0, { r: [0.04, 0, -0.06] }));
  g.add(K.mesh(K.cyl(0.09, 0.15, 0.85, 8), barkM, -0.36, 1.56, 0.1, { r: [0.18, 0, 0.62] }));
  g.add(K.mesh(K.cyl(0.09, 0.14, 0.82, 8), barkM, 0.34, 1.54, -0.08, { r: [-0.14, 0, -0.58] }));
  g.add(K.mesh(K.cyl(0.08, 0.13, 0.75, 8), barkM, 0.04, 1.62, 0.28, { r: [0.55, 0, 0.08] }));

  // 树冠（整体随风轻晃）
  const crown = new THREE.Group();
  crown.position.set(0, 1.95, 0);
  g.add(crown);
  const pinkA = K.toon(0xffb7cc);
  const pinkB = K.toon(0xffd6e4);
  const pinkC = K.toon(0xff9bb8);
  const puffs = [
    [0, 0.42, 0, 0.76, pinkA],
    [-0.68, 0.14, 0.18, 0.6, pinkB],
    [0.64, 0.16, -0.14, 0.58, pinkA],
    [-0.22, 0.1, 0.62, 0.54, pinkB],
    [0.24, 0.14, -0.58, 0.54, pinkC],
    [-0.48, 0.52, -0.35, 0.5, pinkB],
    [0.45, 0.54, 0.32, 0.48, pinkC],
    [0.05, 0.78, 0.08, 0.44, pinkB],
  ];
  puffs.forEach(([x, y, z, r, m]) => {
    crown.add(K.mesh(K.sph(r, 12, 9), m, x, y, z, { s: [1.14, 0.82, 1.1] }));
  });

  // 垂挂许愿木牌 + 4 盏暖金自发光小纸灯
  const emaM = K.toon(0xf4d39e);
  const cordM = K.toon(0xe85d75, { noBrush: true });
  const lampM = K.toon(0xfff1c1, { emissive: 0xffc864, emissiveIntensity: 0.12, noBrush: true }).clone();
  reg.night(lampM, 0.12, 2.3);
  const lanterns = [];
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU + 0.5;
    const lx = Math.cos(a) * 0.72;
    const lz = Math.sin(a) * 0.72;
    const piv = new THREE.Group();
    piv.position.set(lx, -0.15, lz);
    piv.add(K.mesh(K.cyl(0.008, 0.008, 0.24, 4), cordM, 0, -0.12, 0, { shadow: false }));
    piv.add(K.mesh(K.sph(0.075, 8, 6), lampM, 0, -0.26, 0, { s: [0.9, 1.15, 0.9], shadow: false }));
    piv.add(K.mesh(K.box(0.08, 0.11, 0.02, 0.005), emaM, 0.11, -0.22, 0, { r: [0, 0, 0.08], shadow: false }));
    crown.add(piv);
    lanterns.push(piv);
  }

  // 实例化飘落樱花瓣（1 个 DrawCall 撑起 36 片柔粉花雨）
  const NP = 36;
  const petalGeo = new THREE.PlaneGeometry(0.085, 0.06);
  const petalMat = new THREE.MeshBasicMaterial({
    color: 0xffd1e0, side: THREE.DoubleSide, transparent: true, opacity: 0.92,
  });
  petalMat.userData.outlineParameters = { visible: false };
  const petals = new THREE.InstancedMesh(petalGeo, petalMat, NP);
  petals.frustumCulled = false;
  const pCols = [0xffc4d6, 0xffe0eb, 0xffa6c4, 0xffffff];
  const tmpC = new THREE.Color();
  for (let i = 0; i < NP; i++) {
    tmpC.setHex(pCols[i % pCols.length]);
    petals.setColorAt(i, tmpC);
  }
  if (petals.instanceColor) petals.instanceColor.needsUpdate = true;
  g.add(petals);

  const hl = K.halo(0xffc9de, 2.2, 0.0);
  hl.position.set(0, 1.8, 0.2);
  reg.haloNight(hl, 0.03, 0.34);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(1.15, 0.28));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    crown.rotation.z = Math.sin(t * 0.85) * 0.025;
    crown.rotation.x = Math.cos(t * 0.65) * 0.018;
    lanterns.forEach((p, i) => { p.rotation.z = Math.sin(t * 1.6 + i * 1.5) * 0.14; });
    for (let i = 0; i < NP; i++) {
      const u = (t * (0.12 + rand(i * 3.1) * 0.08) + rand(i * 7.3)) % 1;
      const a = rand(i * 5.7) * TAU;
      const r0 = 0.25 + rand(i * 2.3) * 1.05;
      // 略微往内院飘散，营造满院花雨
      const driftX = -u * 1.35 + Math.sin(t * 1.5 + i * 1.9) * 0.28;
      const driftZ = u * 0.45 + Math.cos(t * 1.2 + i * 2.1) * 0.24;
      dummy.position.set(
        Math.cos(a) * r0 + driftX,
        2.35 - u * 2.25,
        Math.sin(a) * r0 + driftZ,
      );
      dummy.rotation.set(t * 1.8 + i, t * 1.2 + i * 0.7, t * 2.1 + i * 1.3);
      const fade = Math.sin(u * Math.PI);
      dummy.scale.setScalar(0.55 + fade * 0.65);
      dummy.updateMatrix();
      petals.setMatrixAt(i, dummy.matrix);
    }
    petals.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 15) 🌈 彩虹云桥光拱（低矮柔彩六色彩虹拱门 + 蓬松棉花云墩 + 环绕闪烁星点，52° 默认视角清晰可见）
export function buildRainbowArch(K, reg, span = 1.92) {
  const g = new THREE.Group();
  const cloudM = K.toon(0xfff9f4, { emissive: 0xffe8f2, emissiveIntensity: 0.06 }).clone();
  reg.night(cloudM, 0.06, 0.35);

  // 左右两侧蓬松棉花云墩（中间完全镂空不挡后景）
  const cloudPuffs = [
    [0, 0.24, 0, 0.36], [-0.26, 0.18, 0.06, 0.25], [0.26, 0.2, -0.04, 0.26],
    [0.06, 0.44, 0.02, 0.24], [-0.14, 0.36, -0.1, 0.2],
  ];
  for (const sx of [-1, 1]) {
    const cg = new THREE.Group();
    cg.position.set(sx * span, 0, 0);
    cloudPuffs.forEach(([x, y, z, r]) => {
      cg.add(K.mesh(K.sph(r, 10, 8), cloudM, x, y, z, { s: [1.18, 0.85, 1.05] }));
    });
    cg.add(K.contactShadow(0.55, 0.22));
    g.add(cg);
  }

  // 6 道柔彩软陶彩虹弧（白昼饱满明快，夜晚自发光柔和泛光）
  const bandCols = [0xff7b9c, 0xffb36b, 0xffe46b, 0x7ce69b, 0x7ac7ff, 0xc9a3ff];
  const archGroup = new THREE.Group();
  archGroup.position.set(0, 0.26, 0);
  // 压低拱高，让整条彩虹自然横跨在 52° 默认视角上方视野中
  archGroup.scale.set(1, 0.82, 1);
  g.add(archGroup);
  bandCols.forEach((col, bi) => {
    const r = span - bi * 0.068;
    const bm = K.toon(col, { emissive: col, emissiveIntensity: 0.18, noBrush: true }).clone();
    reg.night(bm, 0.18, 1.35);
    const arc = K.mesh(K.tor(r, 0.038, 36, Math.PI), bm, 0, 0, 0, { shadow: false });
    archGroup.add(arc);
  });

  // 18 颗沿彩虹闪烁的实例化星芒（1 个 DrawCall）
  const NS = 18;
  const starM = K.toon(0xfff5b8, { emissive: 0xffe27a, emissiveIntensity: 0.45, noBrush: true }).clone();
  reg.night(starM, 0.45, 2.2);
  const stars = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.065, 0), starM, NS);
  stars.frustumCulled = false;
  g.add(stars);

  const hl = K.halo(0xffe4b8, 2.6, 0.0);
  hl.position.set(0, 1.25, 0.1);
  reg.haloNight(hl, 0.04, 0.34);
  g.add(hl);
  g.userData.billboards = [hl];

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    for (let i = 0; i < NS; i++) {
      const u = ((i / NS) + t * 0.035) % 1;
      const a = 0.12 + u * (Math.PI - 0.24);
      const rad = span - 0.16 + Math.sin(i * 2.7 + t * 1.4) * 0.2;
      const tw = 0.45 + 0.75 * (0.5 + 0.5 * Math.sin(t * 3.4 + i * 1.9));
      dummy.position.set(
        Math.cos(a) * rad,
        0.26 + Math.sin(a) * rad * 0.82,
        Math.sin(i * 3.1 + t) * 0.16,
      );
      dummy.rotation.set(t * 1.1 + i, t * 1.6 + i, 0);
      dummy.scale.setScalar(tw);
      dummy.updateMatrix();
      stars.setMatrixAt(i, dummy.matrix);
    }
    stars.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 16) 🫧 复古泡泡花园机（黄铜奶油软陶推车 + 旋转风叶发条 + 实例化彩虹半透明肥皂泡）
export function buildBubbleMachine(K, reg) {
  const g = new THREE.Group();
  const mintM = K.toon(0x9ce3cf);
  const creamM = K.toon(CREAM);
  const brassM = K.toon(0xf5c451, { metalness: 0.65, roughness: 0.28 });
  const copperM = K.toon(0xd98a5b, { metalness: 0.45, roughness: 0.32 });
  const wheelM = K.toon(0x8a5a3b);

  // 复古小推车底座与双木轮
  g.add(K.mesh(K.box(0.68, 0.24, 0.46, 0.06), mintM, 0, 0.24, 0));
  g.add(K.mesh(K.box(0.72, 0.05, 0.5, 0.02), creamM, 0, 0.37, 0));
  for (const sx of [-0.28, 0.28]) {
    for (const sz of [-0.24, 0.24]) {
      g.add(K.mesh(K.cyl(0.11, 0.11, 0.05, 12), wheelM, sx, 0.11, sz, { r: [Math.PI / 2, 0, 0] }));
      g.add(K.mesh(K.cyl(0.04, 0.04, 0.06, 8), brassM, sx, 0.11, sz, { r: [Math.PI / 2, 0, 0] }));
    }
  }
  // 肥皂液玻璃瓶 + 复古喇叭泡泡喷口
  const bottleM = new THREE.MeshPhysicalMaterial({
    color: 0xffd6ee, roughness: 0.12, metalness: 0.05, transparent: true, opacity: 0.58,
  });
  bottleM.userData.outlineParameters = { visible: false };
  const bottle = new THREE.Mesh(K.cyl(0.11, 0.12, 0.26, 12), bottleM);
  bottle.position.set(-0.14, 0.52, 0);
  g.add(bottle);
  g.add(K.mesh(K.cyl(0.08, 0.1, 0.06, 10), brassM, -0.14, 0.67, 0));

  g.add(K.mesh(K.cyl(0.09, 0.12, 0.28, 12), brassM, 0.12, 0.52, 0));
  g.add(K.mesh(K.cone(0.18, 0.26, 14), copperM, 0.18, 0.72, -0.02, { r: [0.35, 0, -0.45] }));
  const rimLamp = K.toon(0xfff0c4, { emissive: 0xffd880, emissiveIntensity: 0.1, noBrush: true }).clone();
  reg.night(rimLamp, 0.1, 1.8);
  g.add(K.mesh(K.tor(0.14, 0.022, 16), rimLamp, 0.24, 0.8, -0.04, { r: [0.35, 0, -0.45], shadow: false }));

  // 侧面旋转发条风叶
  const crank = new THREE.Group();
  crank.position.set(0, 0.25, 0.26);
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU;
    crank.add(K.mesh(K.box(0.045, 0.18, 0.015, 0.008), brassM, Math.cos(a) * 0.08, Math.sin(a) * 0.08, 0, { r: [0, 0, a + Math.PI / 2] }));
  }
  crank.add(K.mesh(K.sph(0.045, 8, 6), copperM, 0, 0, 0.01));
  g.add(crank);

  // 24 颗实例化半透明彩虹肥皂泡（1 个 DrawCall）
  const NB = 24;
  const bubMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff, roughness: 0.06, metalness: 0.05, clearcoat: 1.0, clearcoatRoughness: 0.05,
    transparent: true, opacity: 0.46, depthWrite: false,
    emissive: new THREE.Color(0xcceeff), emissiveIntensity: 0.12,
  });
  bubMat.userData.outlineParameters = { visible: false };
  reg.night(bubMat, 0.12, 0.55);
  const bubbles = new THREE.InstancedMesh(K.sph(0.1, 12, 10), bubMat, NB);
  bubbles.frustumCulled = false;
  const bCols = [0xffc4e1, 0xb8f2ff, 0xfff0a6, 0xd4c4ff, 0xa8f5d8];
  const tmpC = new THREE.Color();
  for (let i = 0; i < NB; i++) {
    tmpC.setHex(bCols[i % bCols.length]);
    bubbles.setColorAt(i, tmpC);
  }
  if (bubbles.instanceColor) bubbles.instanceColor.needsUpdate = true;
  g.add(bubbles);

  g.add(K.contactShadow(0.58, 0.25));
  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    crank.rotation.z = -t * 2.4;
    for (let i = 0; i < NB; i++) {
      const u = (t * (0.16 + rand(i * 2.7) * 0.08) + i / NB) % 1;
      const swayX = Math.sin(t * 2.1 + i * 1.7) * (0.14 + u * 0.36);
      const swayZ = Math.cos(t * 1.7 + i * 2.3) * (0.12 + u * 0.3);
      dummy.position.set(
        0.24 + u * 0.45 + swayX,
        0.84 + u * 1.95,
        -0.04 - u * 0.35 + swayZ,
      );
      const sc = (0.45 + Math.sin(u * Math.PI) * 0.85) * (0.75 + rand(i * 4.1) * 0.55);
      const wob = 1 + Math.sin(t * 5.0 + i) * 0.07;
      dummy.scale.set(sc * wob, sc / wob, sc * wob);
      dummy.rotation.set(0, 0, 0);
      dummy.updateMatrix();
      bubbles.setMatrixAt(i, dummy.matrix);
    }
    bubbles.instanceMatrix.needsUpdate = true;
  };
  return g;
}

// 17) 🔭 星愿流星观测台（星空蓝圆顶天文台 + 慢速扫天黄铜望远镜 + 52° 默认视角可见的暖金流星雨）
export function buildObservatory(K, reg) {
  const g = new THREE.Group();
  const wallM = K.toon(0xf5efe4);
  const stoneM = K.toon(0xcfc8ba);
  const domeM = K.toon(0x3f548c);
  const goldM = K.toon(0xffcf52, { metalness: 0.72, roughness: 0.25 });

  // 圆形石阶台基 + 白墙筒身
  g.add(K.mesh(K.cyl(0.68, 0.74, 0.16, 14), stoneM, 0, 0.08, 0));
  g.add(K.mesh(K.cyl(0.56, 0.6, 0.82, 14), wallM, 0, 0.56, 0));
  g.add(K.mesh(K.tor(0.59, 0.04, 18), goldM, 0, 0.97, 0, { r: [Math.PI / 2, 0, 0] }));
  // 暖光圆窗
  const winM = K.toon(0xfff0b8, { emissive: 0xffc864, emissiveIntensity: 0.1, noBrush: true }).clone();
  reg.night(winM, 0.1, 2.2);
  g.add(K.mesh(K.cyl(0.12, 0.12, 0.06, 12), goldM, 0.55, 0.6, 0.12, { r: [0, 0, Math.PI / 2] }));
  g.add(K.mesh(K.cyl(0.09, 0.09, 0.07, 12), winM, 0.56, 0.6, 0.12, { r: [0, 0, Math.PI / 2], shadow: false }));

  // 旋转星空圆顶 + 黄铜望远镜
  const turret = new THREE.Group();
  turret.position.set(0, 0.98, 0);
  g.add(turret);
  const domeGeo = new THREE.SphereGeometry(0.57, 16, 12, 0, TAU, 0, Math.PI * 0.54);
  const domeMesh = new THREE.Mesh(domeGeo, domeM);
  domeMesh.castShadow = true;
  domeMesh.receiveShadow = true;
  turret.add(domeMesh);
  // 圆顶星纹贴点
  const dotM = K.toon(0xffe885, { emissive: 0xffe066, emissiveIntensity: 0.2, noBrush: true }).clone();
  reg.night(dotM, 0.2, 2.0);
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * TAU;
    turret.add(K.mesh(K.sph(0.032, 6, 4), dotM, Math.cos(a) * 0.48, 0.28 + (i % 2) * 0.1, Math.sin(a) * 0.48, { shadow: false }));
  }
  // 望远镜筒（朝向田地夜空轻缓俯仰扫掠）
  const scope = new THREE.Group();
  scope.position.set(0.32, 0.34, 0);
  scope.add(K.mesh(K.cyl(0.085, 0.065, 0.72, 10), goldM, 0.22, 0.16, 0, { r: [0, 0, -0.92] }));
  scope.add(K.mesh(K.cyl(0.1, 0.09, 0.1, 10), K.toon(0xffe699, { emissive: 0xffe066, emissiveIntensity: 0.15 }), 0.5, 0.36, 0, { r: [0, 0, -0.92], shadow: false }));
  turret.add(scope);

  // 3 颗周期划过农场上空的暖金流星（1 个 InstancedMesh 共 18 颗渐变尾迹珠，52° 默认视角清晰可见！）
  const N_MET = 3;
  const TRAIL = 6;
  const metMat = K.toon(0xfff6c4, { emissive: 0xffdc73, emissiveIntensity: 0.65, noBrush: true }).clone();
  reg.night(metMat, 0.65, 3.0);
  const meteors = new THREE.InstancedMesh(K.sph(0.075, 8, 6), metMat, N_MET * TRAIL);
  meteors.frustumCulled = false;
  g.add(meteors);

  const hl = K.halo(0x9fc8ff, 1.5, 0.0);
  hl.position.set(0, 1.35, 0);
  reg.haloNight(hl, 0.03, 0.42);
  g.add(hl);
  g.userData.billboards = [hl];
  g.add(K.contactShadow(0.76, 0.28));

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    turret.rotation.y = -0.35 + Math.sin(t * 0.25) * 0.42;
    scope.rotation.z = Math.sin(t * 0.42) * 0.08;
    // 流星在本地空间偏右上前方（对应世界坐标农田上方后沿 x∈[-1.5,+3.0], z∈[-3.2,-1.6], y∈[1.7,2.8]）
    // 注意：buildObservatory 放在左院 (-5.82, -0.25)，所以 local +x 指向农场中心！
    let idx = 0;
    for (let m = 0; m < N_MET; m++) {
      // 每 3.6 秒划过一颗，3 颗交错使任意时刻（含静态截图）总有一颗流星清晰划过天际！
      const cyc = (t * 0.32 + m / N_MET) % 1;
      const active = cyc < 0.72;
      const u = Math.min(1, cyc / 0.72);
      const sx0 = 2.8 + m * 1.45;
      const sz0 = -2.65 + (m - 1) * 0.48;
      const sy0 = 2.75 - m * 0.18;
      for (let k = 0; k < TRAIL; k++) {
        const uk = Math.max(0, u - k * 0.048);
        const fade = active ? Math.sin(uk * Math.PI) : 0;
        const sc = fade * (1.15 - k * 0.16);
        dummy.position.set(
          sx0 + uk * 3.85,
          sy0 - uk * 0.88,
          sz0 + uk * 0.95,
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

// 18) 🧚 浮空精灵树屋岛（右侧边低悬微缩浮岛 + 拱形木绳吊桥 + 发光蘑菇屋顶精灵树屋 + 飘动星尘）
export function buildFairyTreehouse(K, reg) {
  const g = new THREE.Group();
  const woodM = K.toon(WOOD);
  const ropeM = K.toon(0xd9c39a);

  // 连接主岛草坪的弧形绳索木板小桥（从本地 x = -1.35 连到浮岛边缘 x = -0.42）
  const bridge = new THREE.Group();
  for (let i = 0; i < 7; i++) {
    const u = i / 6;
    const bx = -1.38 + u * 0.96;
    const by = 0.08 + Math.sin(u * Math.PI) * 0.16;
    bridge.add(K.mesh(K.box(0.11, 0.03, 0.34, 0.008), woodM, bx, by, 0));
  }
  for (const sz of [-0.17, 0.17]) {
    bridge.add(K.mesh(K.cyl(0.012, 0.012, 1.0, 5), ropeM, -0.9, 0.3, sz, { r: [0, 0, Math.PI / 2], shadow: false }));
    bridge.add(K.mesh(K.cyl(0.025, 0.03, 0.36, 6), K.toon(WOOD_DARK), -1.38, 0.18, sz));
    bridge.add(K.mesh(K.cyl(0.025, 0.03, 0.36, 6), K.toon(WOOD_DARK), -0.44, 0.24, sz));
  }
  g.add(bridge);

  // 微微上下漂浮的精灵小浮岛本体（低悬在主岛边缘，绝不抢戏也不漏深色底）
  const isle = new THREE.Group();
  isle.position.set(0.15, 0.16, 0);
  g.add(isle);
  isle.add(K.mesh(K.cone(0.76, 1.15, 8), K.toon(0x888ea0), 0, -0.68, 0, { r: [Math.PI, 0.3, 0], shadow: false }));
  isle.add(K.mesh(K.cyl(0.8, 0.74, 0.22, 10), K.toon(0x8f6140), 0, -0.06, 0));
  isle.add(K.mesh(K.cyl(0.84, 0.8, 0.12, 10), K.toon(0x83c763), 0, 0.09, 0));

  // 精灵古树 + 发光树洞小屋 + 红粉波点蘑菇屋顶
  isle.add(K.mesh(K.cyl(0.32, 0.42, 0.92, 10), K.toon(0x7d553a), 0.06, 0.58, 0));
  isle.add(K.mesh(K.cyl(0.28, 0.34, 0.42, 10), K.toon(0xfff4df), 0.06, 0.92, 0));
  // 暖金精灵圆窗与拱门
  const glowM = K.toon(0xfff3b8, { emissive: 0xffd166, emissiveIntensity: 0.22, noBrush: true }).clone();
  reg.night(glowM, 0.22, 2.5);
  isle.add(K.mesh(K.sph(0.11, 8, 6), glowM, -0.22, 0.52, 0.18, { s: [0.6, 1.2, 0.6], shadow: false }));
  isle.add(K.mesh(K.sph(0.08, 8, 6), glowM, -0.2, 0.94, 0.14, { shadow: false }));
  isle.add(K.mesh(K.sph(0.08, 8, 6), glowM, 0.08, 0.94, 0.29, { shadow: false }));

  // 蓬松绿叶 + 珊瑚粉蘑菇屋顶
  const capM = K.toon(0xff7d9b);
  const spotM = K.toon(0xfff7e8);
  isle.add(K.mesh(K.sph(0.56, 14, 10), capM, 0.06, 1.22, 0, { s: [1.15, 0.68, 1.15] }));
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * TAU;
    isle.add(K.mesh(K.sph(0.085, 8, 6), spotM, 0.06 + Math.cos(a) * 0.42, 1.32 + (i % 2) * 0.08, Math.sin(a) * 0.42, { s: [1, 0.65, 1] }));
  }
  // 树顶嫩绿簇叶
  isle.add(K.mesh(K.sph(0.32, 10, 8), K.toon(0x65c166), 0.36, 1.56, -0.15));
  isle.add(K.mesh(K.sph(0.26, 10, 8), K.toon(0x7fd472), -0.18, 1.62, 0.12));

  // 18 颗围绕精灵岛飘浮旋转的暖金星尘（1 个 DrawCall）
  const NM = 18;
  const moteM = K.toon(0xfff6b8, { emissive: 0xffe066, emissiveIntensity: 0.35, noBrush: true }).clone();
  reg.night(moteM, 0.35, 2.4);
  const motes = new THREE.InstancedMesh(new THREE.OctahedronGeometry(0.048, 0), moteM, NM);
  motes.frustumCulled = false;
  isle.add(motes);

  const hl = K.halo(0xffe099, 1.9, 0.0);
  hl.position.set(0.06, 1.0, 0.2);
  reg.haloNight(hl, 0.05, 0.48);
  isle.add(hl);
  g.userData.billboards = [hl];

  const dummy = new THREE.Object3D();
  g.userData.anim = (t) => {
    isle.position.y = 0.16 + Math.sin(t * 1.1) * 0.08;
    isle.rotation.y = Math.sin(t * 0.35) * 0.05;
    for (let i = 0; i < NM; i++) {
      const a = t * (0.45 + (i % 3) * 0.15) + (i / NM) * TAU;
      const u = (t * 0.18 + i / NM) % 1;
      const rad = 0.72 + Math.sin(t * 1.2 + i) * 0.18;
      dummy.position.set(Math.cos(a) * rad, 0.25 + u * 1.7, Math.sin(a) * rad);
      dummy.rotation.set(t + i, t * 1.5, 0);
      dummy.scale.setScalar(0.45 + Math.sin(u * Math.PI) * 0.85);
      dummy.updateMatrix();
      motes.setMatrixAt(i, dummy.matrix);
    }
    motes.instanceMatrix.needsUpdate = true;
  };
  return g;
}
