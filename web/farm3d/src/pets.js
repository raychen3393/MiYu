// 萌宠小农场 3D 卡通资产 · 7 种看家萌宠 + 偷菜小浣熊
// 局部坐标：+Z 为正前方，原点在脚底。动画按 diorama 五层：待机 / 移动 / 动作 / 反应 / 退场。
import * as THREE from 'three';
import { TAU } from './kit.js';

// 与 miyu/fun.py SPECIES 一致
export const SPECIES = {
  cat: { label: '小猫', body: 0xffe2c4, inner: 0xffb8a8, ears: 'tri', tail: 'thin' },
  bunny: { label: '小兔', body: 0xffffff, inner: 0xffc2cf, ears: 'long', tail: 'pom' },
  bear: { label: '小熊', body: 0xe2bc94, inner: 0xc99a70, ears: 'round', tail: 'stub' },
  capy: { label: '卡皮巴拉', body: 0xc89568, inner: 0x9c6b43, ears: 'tiny', tail: 'none' },
  shiba: { label: '柴犬', body: 0xf2aa5b, inner: 0xfff4e4, ears: 'pointed', tail: 'curl' },
  fox: { label: '小狐狸', body: 0xeb6e3e, inner: 0xfff5eb, ears: 'tall', tail: 'bushy' },
  penguin: { label: '小企鹅', body: 0x3b4e70, inner: 0xf8fafc, ears: 'none', tail: 'none' },
  raccoon: { label: '偷菜小浣熊', body: 0x9aa0a6, inner: 0xe9ecef, ears: 'round', tail: 'ringed' },
};

const INK = 0x2b2522;

export function buildPet(K, speciesId) {
  const sp = SPECIES[speciesId] || SPECIES.cat;
  if (speciesId === 'penguin') return buildPenguin(K, sp);
  const bodyM = K.toon(sp.body);
  const innerM = K.toon(sp.inner);
  const darkM = K.toon(speciesId === 'fox' ? 0x5c3a2e : speciesId === 'raccoon' ? 0x495057 : sp.inner);
  const root = new THREE.Group();
  const rig = new THREE.Group();            // 整体起伏 / 跳跃
  root.add(rig);
  const torso = new THREE.Group();          // 俯仰（坐下时抬胸）
  torso.position.set(0, 0.2, 0);
  rig.add(torso);
  const capy = speciesId === 'capy';
  torso.add(K.mesh(K.sph(0.14, 20, 16), bodyM, 0, 0, 0, { s: capy ? [1.05, 0.95, 1.45] : [0.95, 0.85, 1.2] }));
  torso.add(K.mesh(K.sph(0.09, 14, 10), innerM, 0, -0.02, 0.09, { s: [0.9, 0.85, 0.7] }));

  // 头
  const head = new THREE.Group();
  head.position.set(0, 0.17, 0.12);
  torso.add(head);
  head.add(K.mesh(K.sph(0.16, 22, 18), bodyM, 0, 0, 0, { s: capy ? [0.92, 0.85, 1.12] : [1, 0.94, 0.96] }));
  const muzzleY = capy ? -0.03 : -0.045;
  head.add(K.mesh(K.sph(0.065, 14, 10), innerM, 0, muzzleY, 0.12, { s: capy ? [1.5, 1, 1.1] : [1.25, 0.82, 0.85] }));
  head.add(K.mesh(K.sph(0.02, 10, 8), K.toon(capy ? 0x3b2d26 : 0x4a3b36), 0, muzzleY + 0.03, capy ? 0.2 : 0.175, { s: [1.3, 1, 1] }));
  const eyes = [];
  const eyeM = K.toon(INK, { outline: false });
  const hiM = K.flat(0xffffff);
  for (const s of [-1, 1]) {
    const e = new THREE.Group();
    e.position.set(s * 0.062, 0.02, 0.138);
    e.add(K.mesh(K.sph(0.026, 12, 10), eyeM, 0, 0, 0, { s: [1, 1.2, 0.6], shadow: false }));
    e.add(K.mesh(K.sph(0.009, 6, 5), hiM, s * -0.007, 0.01, 0.014, { shadow: false }));
    head.add(e);
    eyes.push(e);
    head.add(K.mesh(K.sph(0.026, 10, 8), K.flat(0xff8fa3, { transparent: true, opacity: 0.7 }), s * 0.098, -0.04, 0.115, { s: [1.2, 0.6, 0.4], shadow: false }));
  }
  if (speciesId === 'raccoon') {
    head.add(K.mesh(K.sph(0.1, 16, 10), K.toon(0x343a40), 0, 0.015, 0.075, { s: [1.5, 0.48, 0.75] }));
  }
  if (capy) {
    // 卡皮巴拉顶柚子
    head.add(K.mesh(K.sph(0.055, 14, 10), K.toon(0xffc94d), 0.01, 0.15, 0.01));
    head.add(K.mesh(K.sph(0.022, 8, 6), K.toon(0x51cf66), 0.025, 0.205, 0.0, { s: [1.4, 0.5, 0.8] }));
  }
  const ears = [];
  for (const s of [-1, 1]) {
    const ear = new THREE.Group();
    ear.position.set(s * 0.09, 0.11, -0.01);
    ear.rotation.z = -s * 0.25;
    const t = sp.ears;
    if (t === 'tri' || t === 'pointed' || t === 'tall') {
      const h = t === 'tall' ? 0.13 : 0.1;
      ear.add(K.mesh(K.cone(0.052, h, 4), t === 'tall' ? bodyM : bodyM, 0, h / 2, 0, { r: [0, Math.PI / 4, 0] }));
      ear.add(K.mesh(K.cone(0.03, h * 0.65, 4), t === 'tall' ? darkM : innerM, 0, h * 0.42, 0.016, { r: [0, Math.PI / 4, 0] }));
    } else if (t === 'long') {
      ear.rotation.z = -s * 0.12;
      ear.add(K.mesh(K.caps(0.038, 0.16, 10), bodyM, 0, 0.11, 0, { s: [1, 1, 0.6] }));
      ear.add(K.mesh(K.caps(0.02, 0.12, 8), innerM, 0, 0.11, 0.02, { s: [1, 1, 0.4] }));
    } else if (t === 'round') {
      ear.add(K.mesh(K.sph(0.048, 12, 10), speciesId === 'raccoon' ? K.toon(0x6c757d) : bodyM, 0, 0.02, 0, { s: [1, 1, 0.6] }));
      ear.add(K.mesh(K.sph(0.026, 10, 8), innerM, 0, 0.02, 0.022, { s: [1, 1, 0.4] }));
    } else if (t === 'tiny') {
      ear.position.set(s * 0.1, 0.08, -0.04);
      ear.add(K.mesh(K.sph(0.026, 10, 8), darkM, 0, 0.01, 0, { s: [1, 1.1, 0.6] }));
    }
    head.add(ear);
    ears.push(ear);
  }

  // 腿（四条链：前腿较直，后腿带跗关节感）
  const legs = [];
  const footM = speciesId === 'fox' || speciesId === 'raccoon' ? darkM : innerM;
  const legPos = [[-0.075, 0.08], [0.075, 0.08], [-0.075, -0.09], [0.075, -0.09]];
  legPos.forEach(([x, z], i) => {
    const pv = new THREE.Group();
    pv.position.set(x, 0.13, z);
    pv.add(K.mesh(K.caps(0.042, 0.055, 10), bodyM, 0, -0.055, 0));
    pv.add(K.mesh(K.sph(0.046, 12, 10), footM, 0, -0.112, 0.012, { s: [1, 0.7, 1.15] }));
    pv.userData.front = i < 2;
    rig.add(pv);
    legs.push(pv);
  });

  // 尾巴（分段链，逐段反向摆动）
  const tail = [];
  const tailRoot = new THREE.Group();
  tailRoot.position.set(0, 0.04, -0.15);
  torso.add(tailRoot);
  const tt = sp.tail;
  if (tt !== 'none') {
    let parent = tailRoot;
    const n = tt === 'thin' ? 5 : tt === 'bushy' ? 4 : tt === 'curl' ? 4 : tt === 'ringed' ? 5 : 1;
    for (let i = 0; i < n; i++) {
      const seg = new THREE.Group();
      seg.position.set(0, i === 0 ? 0 : (tt === 'curl' ? 0.04 : 0.025), i === 0 ? 0 : -0.035);
      seg.rotation.x = tt === 'curl' ? -0.55 : tt === 'thin' ? -0.28 : -0.18;
      let r = 0.03;
      let m = bodyM;
      if (tt === 'bushy') { r = 0.055 - i * 0.004; if (i === n - 1) m = innerM; }
      if (tt === 'thin') r = 0.022;
      if (tt === 'curl') r = 0.04;
      if (tt === 'ringed') { r = 0.04; m = i % 2 ? K.toon(0x343a40) : bodyM; }
      if (tt === 'pom') { r = 0.06; m = bodyM; }
      if (tt === 'stub') r = 0.035;
      seg.add(K.mesh(K.sph(r, 12, 10), m, 0, 0, 0, { s: tt === 'bushy' ? [1, 1, 1.5] : [1, 1, 1.25] }));
      parent.add(seg);
      tail.push(seg);
      parent = seg;
    }
  }
  root.add(K.contactShadow(0.26, 0.3));
  root.userData.rig = { rig, torso, head, ears, eyes, legs, tail, species: speciesId, sack: null };
  if (speciesId === 'raccoon') {
    const sack = new THREE.Group();
    sack.position.set(0, 0.15, -0.1);
    sack.add(K.mesh(K.sph(0.1, 14, 12), K.toon(0xc9a27a), 0, 0, 0, { s: [1, 0.9, 1] }));
    sack.add(K.mesh(K.cone(0.04, 0.06, 8), K.toon(0xc9a27a), 0, 0.1, 0));
    sack.add(K.mesh(K.tor(0.03, 0.01, 10), K.toon(0x8a5a3b), 0, 0.08, 0, { r: [Math.PI / 2, 0, 0] }));
    torso.add(sack);
    root.userData.rig.sack = sack;
  }
  root.scale.setScalar(1.25);
  return root;
}

function buildPenguin(K, sp) {
  const root = new THREE.Group();
  const rig = new THREE.Group();
  root.add(rig);
  const torso = new THREE.Group();
  torso.position.set(0, 0.06, 0);
  rig.add(torso);
  const bodyM = K.toon(sp.body);
  const bellyM = K.toon(sp.inner);
  const orange = K.toon(0xffa94d);
  torso.add(K.mesh(K.sph(0.16, 22, 18), bodyM, 0, 0.2, 0, { s: [1, 1.25, 0.95] }));
  torso.add(K.mesh(K.sph(0.13, 18, 14), bellyM, 0, 0.18, 0.05, { s: [0.95, 1.15, 0.85] }));
  const head = new THREE.Group();
  head.position.set(0, 0.38, 0.01);
  torso.add(head);
  head.add(K.mesh(K.sph(0.13, 20, 16), bodyM, 0, 0, 0));
  head.add(K.mesh(K.sph(0.1, 16, 12), bellyM, 0, -0.02, 0.05, { s: [1.05, 0.85, 0.8] }));
  head.add(K.mesh(K.cone(0.03, 0.06, 10), orange, 0, -0.02, 0.15, { r: [Math.PI / 2, 0, 0] }));
  const eyes = [];
  const eyeM = K.toon(INK, { outline: false });
  for (const s of [-1, 1]) {
    const e = new THREE.Group();
    e.position.set(s * 0.05, 0.02, 0.118);
    e.add(K.mesh(K.sph(0.022, 10, 8), eyeM, 0, 0, 0, { s: [1, 1.2, 0.6], shadow: false }));
    e.add(K.mesh(K.sph(0.008, 6, 5), K.flat(0xffffff), s * -0.006, 0.009, 0.012, { shadow: false }));
    head.add(e);
    eyes.push(e);
    head.add(K.mesh(K.sph(0.022, 10, 8), K.flat(0xff8fa3, { transparent: true, opacity: 0.7 }), s * 0.085, -0.04, 0.09, { s: [1.2, 0.6, 0.4], shadow: false }));
  }
  const legs = [];
  for (const s of [-1, 1]) {
    const fl = new THREE.Group();
    fl.position.set(s * 0.155, 0.27, 0);
    fl.add(K.mesh(K.sph(0.05, 12, 10), bodyM, 0, -0.07, 0, { s: [0.35, 1.4, 0.8] }));
    fl.rotation.z = s * 0.25;
    torso.add(fl);
    legs.push(fl);
  }
  for (const s of [-1, 1]) {
    const ft = new THREE.Group();
    ft.position.set(s * 0.06, 0.02, 0.02);
    ft.add(K.mesh(K.sph(0.045, 10, 8), orange, 0, 0, 0.03, { s: [1, 0.35, 1.4] }));
    rig.add(ft);
    legs.push(ft);
  }
  root.add(K.contactShadow(0.24, 0.3));
  root.userData.rig = { rig, torso, head, ears: [], eyes, legs, tail: [], species: 'penguin', sack: null };
  root.scale.setScalar(1.25);
  return root;
}

// 姿态输入：phase（按行走距离推进的步相位）、move 0..1、sit 0..1、alert 0..1、hop 跳起高度、look 头部偏转
export function animatePet(pet, t, { phase = 0, move = 0, sit = 0, alert = 0, hop = 0, look = 0, seed = 0, run = 0 } = {}) {
  const R = pet.userData.rig;
  const sp = R.species;
  const breathe = Math.sin(t * 2.4 + seed) * 0.012;
  const swing = Math.sin(phase);
  if (sp === 'penguin') {
    R.rig.position.y = hop + Math.abs(swing) * 0.015 * move;
    R.rig.rotation.z = swing * 0.16 * move;
    R.torso.scale.set(1, 1 + breathe, 1);
    R.legs[0].rotation.z = 0.25 + (0.4 + Math.sin(t * 3) * 0.1) * (alert + move * 0.5);
    R.legs[1].rotation.z = -0.25 - (0.4 + Math.sin(t * 3 + 1) * 0.1) * (alert + move * 0.5);
    R.legs[2].position.z = 0.02 + swing * 0.04 * move;
    R.legs[3].position.z = 0.02 - swing * 0.04 * move;
  } else {
    const bunny = sp === 'bunny';
    const stride = (run ? 0.85 : 0.6) * move * (1 - sit);
    let bob = Math.abs(Math.cos(phase)) * 0.018 * move;
    if (bunny && move > 0.01) {
      bob = Math.abs(Math.sin(phase * 0.5)) * 0.1 * move;
    }
    R.rig.position.y = hop + bob - sit * 0.05;
    R.torso.rotation.x = -sit * 0.42 + (bunny ? -Math.sin(phase * 0.5) * 0.12 * move : 0);
    R.torso.scale.set(1, 1 + breathe, 1);
    const offs = [0, Math.PI, Math.PI * 0.5, Math.PI * 1.5];
    R.legs.forEach((lg, i) => {
      if (bunny && move > 0.01) {
        lg.rotation.x = (lg.userData.front ? 1 : -1) * Math.sin(phase * 0.5) * 0.6 * move;
      } else {
        lg.rotation.x = Math.sin(phase + offs[i]) * stride;
      }
      if (!lg.userData.front) {
        lg.rotation.x += sit * -1.15;
        lg.position.y = 0.13 - sit * 0.03;
      } else {
        lg.rotation.x += sit * 0.15;
        lg.position.z = 0.08 + sit * 0.02;
      }
    });
  }
  // 头：扫视 + 警觉抬头
  R.head.rotation.y = look + Math.sin(t * 0.6 + seed) * 0.25 * (1 - move) * (1 - alert);
  R.head.rotation.x = -alert * 0.25 + Math.sin(t * 1.3 + seed) * 0.03 + sit * 0.3;
  R.head.rotation.z = Math.sin(t * 0.8 + seed * 2) * 0.06 * (1 - move);
  // 眨眼
  const blink = ((t + seed * 1.7) % 3.6) < 0.12 ? 0.12 : 1;
  R.eyes.forEach(e => { e.scale.y = blink * (1 + alert * 0.25); });
  // 耳朵抖动 / 竖起
  R.ears.forEach((e, i) => {
    const s = i === 0 ? -1 : 1;
    const twitch = ((t * 0.7 + seed + i * 0.3) % 4) < 0.15 ? 0.25 : 0;
    e.rotation.x = -alert * 0.3 + twitch;
    e.rotation.z = -s * (R.species === 'bunny' ? 0.12 : 0.25) * (1 - alert * 0.6) + (R.species === 'bunny' ? -s * Math.sin(t * 2 + i) * 0.06 : 0);
  });
  // 尾巴：S 形反向摆动，跑动时翘高
  const wag = R.species === 'shiba' || R.species === 'bear' ? 5.5 : 2.2;
  R.tail.forEach((seg, i) => {
    seg.rotation.y = Math.sin(t * wag * (1 + alert) - i * 0.6 + seed) * (0.25 + 0.15 * move);
    if (i === 0) seg.rotation.x = (seg.userData.baseX ??= seg.rotation.x) - move * 0.35 - alert * 0.3 + sit * 0.4;
  });
  if (R.sack) R.sack.scale.setScalar(R.sack.userData.fill ?? 1);
}

export function petLabel(id) { return (SPECIES[id] || SPECIES.cat).label; }
export const PET_IDS = ['cat', 'bunny', 'bear', 'capy', 'shiba', 'fox', 'penguin'];
void TAU;
