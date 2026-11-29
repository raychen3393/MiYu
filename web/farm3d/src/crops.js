// 萌宠小农场 3D 卡通资产 · 29 种作物
// 8 种形态原型（root / leafy / berry / round / ear / cluster / star / flower）+ 按作物的特化细节；
// 4 个生长阶段（种子 → 发芽 → 长大 → 成熟）+ 枯萎 + 巨型 / 彩虹 / 双生 / 发光 四种形态。
import * as THREE from 'three';
import { CAM_DIR, TAU, hex, lerpHex, isGreenish, rand } from './kit.js';

// 与 miyu/farm/farm_config.py 一致：id, 名称, 图标, 主色, 叶色, 形态, 最低土地
export const CROPS = [
  ['radish', '脆白萝卜', '🌱', '#F8F9FA', '#51CF66', 'root', 'normal'],
  ['bokchoy', '嫩小白菜', '🥬', '#A9E34B', '#2F9E44', 'leafy', 'normal'],
  ['carrot', '甜脆胡萝卜', '🥕', '#FF922B', '#40C057', 'root', 'normal'],
  ['turnip', '蜜香洋葱', '🧅', '#E599F7', '#51CF66', 'round', 'normal'],
  ['tomato', '樱桃番茄', '🍅', '#FA5252', '#40C057', 'round', 'normal'],
  ['corn', '奶油甜玉米', '🌽', '#FFD43B', '#51CF66', 'ear', 'normal'],
  ['strawberry', '奶香草莓', '🍓', '#FF6B8A', '#40C057', 'berry', 'fertile'],
  ['blueberry', '雾蓝莓果', '🫐', '#4DABF7', '#2B8A3E', 'cluster', 'fertile'],
  ['cherry', '绯红车厘子', '🍒', '#E03131', '#40C057', 'cluster', 'fertile'],
  ['pumpkin', '蜜糖南瓜', '🎃', '#FD7E14', '#2F9E44', 'round', 'fertile'],
  ['grape', '紫晶葡萄', '🍇', '#9775FA', '#37B24D', 'cluster', 'black'],
  ['melon', '翡翠甜瓜', '🍈', '#63E6BE', '#2B8A3E', 'round', 'black'],
  ['fig', '琥珀无花果', '🫒', '#9C36B5', '#51CF66', 'berry', 'black'],
  ['dragonfruit', '霞光火龙果', '🐉', '#F06595', '#69DB7C', 'round', 'black'],
  ['peach', '琉璃仙桃', '🍑', '#FFA8A8', '#51CF66', 'round', 'gold'],
  ['starfruit', '星辉杨桃', '⭐', '#FFE066', '#74C0FC', 'star', 'gold'],
  ['moonbean', '月光魔豆', '🫘', '#74C0FC', '#38D9A9', 'cluster', 'fertile'],
  ['starbloom', '梦境星兰', '🌌', '#B197FC', '#FFE066', 'flower', 'fertile'],
  ['mint', '冰爽薄荷', '🌿', '#38D9A9', '#0CA678', 'leafy', 'normal'],
  ['sunflower', '蜜语向日葵', '🌻', '#FCC419', '#5C3D2E', 'flower', 'fertile'],
  ['lavender', '薰衣草束', '🪻', '#B197FC', '#40C057', 'flower', 'fertile'],
  ['rose', '绒光玫瑰', '🌹', '#F06595', '#2F9E44', 'flower', 'black'],
  ['truffle', '森林松露', '🍄', '#A67C52', '#5C3D2E', 'round', 'black'],
  ['lotus', '冰心雪莲', '🪷', '#E5DBFF', '#74C0FC', 'flower', 'gold'],
  ['kumquat', '年糕金桔', '🏮', '#FF922B', '#2F9E44', 'round', 'fertile'],
  ['tangyuan', '糯米汤圆果', '🍡', '#FFF0F6', '#FF8787', 'cluster', 'fertile'],
  ['zongzi', '粽香糯米', '🍙', '#40C057', '#2B8A3E', 'root', 'fertile'],
  ['moonmelon', '桂花月饼瓜', '🥮', '#F08C00', '#FFD43B', 'round', 'black'],
  ['pinecone', '糖霜松果', '🎄', '#2F9E44', '#FA5252', 'star', 'gold'],
].map(([id, name, ico, body, leaf, shape, soil]) => ({ id, name, ico, body: hex(body), leaf: hex(leaf), shape, soil }));

export const CROP_BY_ID = Object.fromEntries(CROPS.map(c => [c.id, c]));

export const FORM_NAMES = { normal: '普通', giant: '巨型', rainbow: '彩虹变异', twin: '双生变异', glow: '发光变异' };

const DEFAULT_LEAF = 0x40c057;
const WITHER_BODY = 0x8d7b68;
const WITHER_LEAF = 0x9a8f6a;
const BARK = 0x8a5a3b;

// ---------------------------------------------------------------- 主入口
export function buildCrop(K, spec, { stage = 3, form = 'normal', withered = false, soilTop = 0xc4744f } = {}) {
  const root = new THREE.Group();
  root.userData.kind = 'crop';
  const sway = new THREE.Group();          // 摇摆枢轴在土包表面
  root.add(sway);
  root.userData.sway = sway;
  root.userData.bodyMeshes = [];
  root.userData.billboards = [];
  root.userData.orbit = null;

  if (stage <= 0) {
    buildSeed(K, sway, spec, soilTop);
    return root;
  }
  if (stage === 1) {
    buildSprout(K, sway, spec);
    return root;
  }

  const ripe = stage >= 3 && !withered;
  const greenLeaf = isGreenish(spec.leaf) ? spec.leaf : DEFAULT_LEAF;
  const accent = isGreenish(spec.leaf) ? null : spec.leaf;
  let body = spec.body;
  let leafC = greenLeaf;
  let acc = accent;
  if (withered) {
    body = lerpHex(body, WITHER_BODY, 0.72);
    leafC = lerpHex(greenLeaf, WITHER_LEAF, 0.78);
    if (acc != null) acc = lerpHex(acc, WITHER_BODY, 0.6);
  } else if (!ripe) {
    body = lerpHex(body, greenLeaf, 0.55);
    if (acc != null) acc = lerpHex(acc, greenLeaf, 0.4);
  }

  const ctx = {
    K, spec, ripe, withered,
    body, leafC, acc,
    bodyM: K.toon(body),
    bodyS: K.toon(body, { stroke: 0.0016 }),   // 细小果粒用细描边，避免远景糊成黑点
    leafM: K.toon(leafC),
    leafDarkM: K.toon(lerpHex(leafC, 0x1b3d22, 0.28)),
    barkM: K.toon(withered ? lerpHex(BARK, 0x9a8f80, 0.4) : BARK),
    foliage: new THREE.Group(),
    fruit: new THREE.Group(),
    face: null,
    marks: [],
  };
  sway.add(ctx.foliage);
  sway.add(ctx.fruit);
  const builder = SPECIAL[spec.id] || SHAPES[spec.shape] || SHAPES.round;
  builder(ctx);

  // 标记主体网格（彩虹 / 发光形态逐帧改色）
  ctx.fruit.traverse(o => {
    if (o.isMesh && (o.material === ctx.bodyM || o.material === ctx.bodyS)) o.userData.body = true;
  });

  if (withered) {
    sway.scale.set(1, 0.74, 1);
    sway.rotation.z = 0.22;
    sway.rotation.x = -0.12;
    addFallenLeaves(K, root, leafC);
    return root;
  }
  if (!ripe) {
    sway.scale.setScalar(0.64);
    return root;
  }

  applyForm(ctx, root, form);
  return root;
}

// ---------------------------------------------------------------- 阶段
function buildSeed(K, g, spec, soilTop) {
  const dirt = K.toon(lerpHex(soilTop, 0x2b1d14, 0.25));
  g.add(K.mesh(K.sph(0.1, 14, 10), dirt, 0, 0.0, 0, { s: [1, 0.42, 1] }));
  const seedM = K.toon(lerpHex(spec.body, 0x6b4b2e, 0.35), { outline: false });
  for (let i = 0; i < 3; i++) {
    const a = i * 2.1 + 0.4;
    g.add(K.mesh(K.sph(0.022, 8, 6), seedM, Math.cos(a) * 0.045, 0.04, Math.sin(a) * 0.045, { s: [1, 0.7, 1.3] }));
  }
  // 小木签名牌
  const stick = K.toon(0xd9a066);
  g.add(K.mesh(K.box(0.018, 0.2, 0.018, 0.006), stick, 0.12, 0.09, -0.1));
  g.add(K.mesh(K.box(0.11, 0.07, 0.016, 0.01), K.toon(0xf3d9a4), 0.12, 0.2, -0.1, { r: [0, 0.4, 0] }));
}

function buildSprout(K, g, spec) {
  const stemM = K.toon(0x8ce99a);
  const leafM = K.toon(isGreenish(spec.leaf) ? lerpHex(spec.leaf, 0xb2f2bb, 0.35) : 0x8ce99a);
  g.add(K.mesh(K.cyl(0.012, 0.016, 0.12, 8), stemM, 0, 0.06, 0));
  K.leaf(g, leafM, 0.12, 0.08, CAM_DIR.x > 0 ? 0.6 : 0, 1.05, 0.11);
  K.leaf(g, leafM, 0.11, 0.075, 0.6 + Math.PI, 1.1, 0.11);
  g.add(K.mesh(K.sph(0.06, 12, 8), K.toon(0x7b5a3c), 0, 0, 0, { s: [1, 0.35, 1] }));
}

function addFallenLeaves(K, root, leafC) {
  const m = K.toon(lerpHex(leafC, 0x6b4b2e, 0.3));
  for (let i = 0; i < 3; i++) {
    const a = i * 2.3 + 0.7;
    root.add(K.mesh(K.sph(0.05, 10, 8), m, Math.cos(a) * 0.24, 0.01, Math.sin(a) * 0.24, { s: [1, 0.15, 1.6], r: [0, a, 0] }));
  }
}

// ---------------------------------------------------------------- 形态
function applyForm(ctx, root, form) {
  const { K } = ctx;
  if (form === 'twin') {
    const twin = ctx.fruit.clone(true);
    twin.position.set(0.13, 0, -0.06);
    twin.scale.setScalar(0.86);
    ctx.fruit.position.x -= 0.07;
    ctx.fruit.parent.add(twin);
    if (ctx.face) {
      const f = ctx.face;
      K.face(ctx.fruit, f.x, f.y, f.z, f.r);
      K.face(twin, f.x, f.y, f.z, f.r);
    }
  }
  if (form === 'giant') {
    root.userData.sway.scale.setScalar(1.6);
    if (ctx.face) K.face(ctx.fruit, ctx.face.x, ctx.face.y, ctx.face.z, ctx.face.r);
    const ring = K.mesh(K.tor(0.44, 0.022, 40), K.flat(0xffd43b), 0, 0.03, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
    root.add(ring);
    const orbit = new THREE.Group();
    const sm = K.flat(0xfff3bf);
    for (let i = 0; i < 3; i++) {
      const a = (i / 3) * TAU;
      orbit.add(K.mesh(K.octa(0.035), sm, Math.cos(a) * 0.5, 0.55 + i * 0.08, Math.sin(a) * 0.5, { shadow: false }));
    }
    root.add(orbit);
    root.userData.orbit = orbit;
  }
  const bodies = [];
  root.traverse(o => { if (o.isMesh && o.userData.body) bodies.push(o); });
  if (form === 'rainbow' || form === 'glow') {
    for (const m of bodies) {
      m.material = m.material.clone();
      if (form === 'glow') {
        m.material.emissive = new THREE.Color(ctx.spec.body);
        m.material.emissiveIntensity = 0.55;
      }
    }
    root.userData.bodyMeshes = bodies;
    root.userData.form = form;
  }
  if (form === 'glow') {
    const box = new THREE.Box3().setFromObject(ctx.fruit);
    const c = box.getCenter(new THREE.Vector3());
    const h = K.halo(ctx.spec.body, 0.9, 0.55);
    h.position.copy(c);
    root.add(h);
    root.userData.billboards.push(h);
    const motes = new THREE.Group();
    const mm = K.flat(lerpHex(ctx.spec.body, 0xffffff, 0.5));
    for (let i = 0; i < 4; i++) motes.add(K.mesh(K.sph(0.018, 6, 5), mm, 0, 0, 0, { shadow: false }));
    motes.userData.center = c;
    root.add(motes);
    root.userData.motes = motes;
  }
}

// 逐帧动画（纯 t 函数）
export function animateCrop(group, t, seed, camera) {
  const ud = group.userData;
  if (ud.sway) {
    ud.sway.rotation.z = (ud.sway.userData.baseZ ??= ud.sway.rotation.z) + Math.sin(t * 1.7 + seed * 1.9) * 0.035;
    ud.sway.rotation.x = (ud.sway.userData.baseX ??= ud.sway.rotation.x) + Math.sin(t * 1.3 + seed) * 0.025;
  }
  if (ud.form === 'rainbow') {
    ud.bodyMeshes.forEach((m, i) => m.material.color.setHSL((t * 0.12 + i * 0.11 + seed * 0.07) % 1, 0.78, 0.62));
  } else if (ud.form === 'glow') {
    const k = 0.45 + 0.35 * (0.5 + 0.5 * Math.sin(t * 2.6 + seed));
    ud.bodyMeshes.forEach(m => { m.material.emissiveIntensity = k; });
  }
  if (ud.orbit) ud.orbit.rotation.y = t * 0.9 + seed;
  if (ud.motes) {
    const c = ud.motes.userData.center;
    ud.motes.children.forEach((m, i) => {
      const a = t * 0.8 + i * 1.7 + seed;
      m.position.set(c.x + Math.cos(a) * 0.28, c.y + ((t * 0.25 + i * 0.27) % 1) * 0.5 - 0.15, c.z + Math.sin(a) * 0.28);
    });
  }
  if (camera) for (const b of ud.billboards) b.quaternion.copy(camera.quaternion);
}

// ---------------------------------------------------------------- 通用部件
function tuft(ctx, n, len, wid, tilt, y, m = ctx.leafM, yaw0 = 0) {
  for (let i = 0; i < n; i++) {
    const yaw = yaw0 + (i / n) * TAU + rand(i + len * 10) * 0.4;
    ctx.K.leaf(ctx.foliage, i % 2 ? m : ctx.leafDarkM, len * (0.85 + rand(i * 3.1) * 0.3), wid, yaw, tilt + rand(i * 7.3) * 0.15, y);
  }
}

function canopy(ctx, x, y, z, r, n = 3) {
  const { K } = ctx;
  for (let i = 0; i < n; i++) {
    const a = (i / n) * TAU + 0.5;
    ctx.foliage.add(K.mesh(K.sph(r * (0.78 + rand(i + r) * 0.25), 16, 12), i % 2 ? ctx.leafM : ctx.leafDarkM,
      x + Math.cos(a) * r * 0.55, y + (i % 2) * r * 0.25, z + Math.sin(a) * r * 0.55));
  }
  ctx.foliage.add(K.mesh(K.sph(r, 16, 12), ctx.leafM, x, y + r * 0.45, z));
}

function trunk(ctx, x, z, h, r = 0.03) {
  ctx.foliage.add(ctx.K.mesh(ctx.K.cyl(r * 0.75, r, h, 10), ctx.barkM, x, h / 2, z));
}

function lyingLeaves(ctx, n = 4, len = 0.3, wid = 0.22) {
  for (let i = 0; i < n; i++) {
    const yaw = (i / n) * TAU + 0.3;
    ctx.K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, len, wid, yaw, 1.32, 0.02);
  }
}

function frontPoint(r, spread, i, n, y) {
  // 在朝向镜头的半圈上均匀分布
  const base = Math.atan2(CAM_DIR.x, CAM_DIR.z);
  const a = base + (n === 1 ? 0 : (i / (n - 1) - 0.5) * spread);
  return new THREE.Vector3(Math.sin(a) * r, y, Math.cos(a) * r);
}

// ---------------------------------------------------------------- 8 种形态原型
const SHAPES = {
  root(ctx) {
    const { K } = ctx;
    tuft(ctx, 5, 0.3, 0.09, 0.32, 0.12);
    ctx.fruit.add(K.mesh(K.sph(0.13, 18, 14), ctx.bodyM, 0, 0.07, 0, { s: [1, 1.15, 1] }));
    ctx.fruit.add(K.mesh(K.cone(0.02, 0.08, 8), ctx.bodyM, 0, -0.08, 0, { r: [Math.PI, 0, 0] }));
    ctx.face = { x: 0, y: 0.07, z: 0, r: 0.13 };
  },
  leafy(ctx) {
    const { K } = ctx;
    tuft(ctx, 6, 0.32, 0.16, 0.6, 0.02);
    for (let i = 0; i < 4; i++) K.leaf(ctx.fruit, ctx.bodyM, 0.26, 0.13, i * 1.57 + 0.4, 0.22, 0.02);
    ctx.fruit.add(K.mesh(K.sph(0.07, 12, 10), ctx.bodyM, 0, 0.06, 0));
  },
  berry(ctx) {
    const { K } = ctx;
    tuft(ctx, 6, 0.26, 0.15, 1.0, 0.03);
    tuft(ctx, 3, 0.2, 0.12, 0.35, 0.05);
    const seedM = K.flat(0xfff3bf);
    const calyx = K.toon(lerpHex(ctx.leafC, 0x1b3d22, 0.1));
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.16, 2.2, i, 3, 0.07 + (i === 1 ? 0.02 : 0));
      const f = new THREE.Group();
      f.position.copy(p);
      f.add(K.mesh(K.cone(0.068, 0.13, 14), ctx.bodyM, 0, 0, 0, { r: [Math.PI, 0, 0] }));
      f.add(K.mesh(K.cone(0.055, 0.025, 6), calyx, 0, 0.07, 0));
      for (let j = 0; j < 3; j++) {
        const a = j * 2.1;
        f.add(K.mesh(K.sph(0.011, 6, 5), seedM, Math.cos(a) * 0.04, -0.005 - j * 0.012, Math.sin(a) * 0.04, { shadow: false }));
      }
      ctx.fruit.add(f);
    }
    const fp = frontPoint(0.16, 2.2, 1, 3, 0.09);
    ctx.face = { x: fp.x, y: fp.y - 0.01, z: fp.z, r: 0.07 };
  },
  round(ctx) {
    const { K } = ctx;
    lyingLeaves(ctx);
    ctx.fruit.add(K.mesh(K.sph(0.17, 22, 16), ctx.bodyM, 0, 0.14, 0));
    ctx.face = { x: 0, y: 0.14, z: 0, r: 0.17 };
  },
  ear(ctx) {
    const { K } = ctx;
    ctx.foliage.add(K.mesh(K.cyl(0.024, 0.034, 0.86, 10), ctx.leafM, 0, 0.43, 0));
    for (let i = 0; i < 6; i++) K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.42, 0.075, i * 2.4, 0.95 + (i % 3) * 0.12, 0.12 + i * 0.09);
    const tasselM = K.toon(ctx.withered ? 0xb5a58a : 0xe9c46a);
    for (let i = 0; i < 5; i++) K.leaf(ctx.foliage, tasselM, 0.15, 0.025, i * 1.26, 0.45, 0.86);
    const huskM = K.toon(lerpHex(ctx.leafC, 0xd8f5a2, 0.35));
    const ears = [[0.45, CAM_DIR.x > 0 ? 0.55 : 0], [0.6, 2.6]];
    for (const [y, yaw] of ears) {
      const pv = new THREE.Group();
      pv.position.y = y;
      pv.rotation.order = 'YXZ';
      pv.rotation.y = yaw;
      pv.rotation.x = 0.5;
      pv.add(K.mesh(K.caps(0.055, 0.15, 14), ctx.bodyM, 0, 0.13, 0));
      K.leaf(pv, huskM, 0.22, 0.075, 0.6, 0.22, 0.02);
      K.leaf(pv, huskM, 0.2, 0.07, 3.6, 0.22, 0.02);
      ctx.fruit.add(pv);
    }
    const a = ears[0][1];
    ctx.face = { x: Math.sin(a) * 0.065, y: 0.56, z: Math.cos(a) * 0.065, r: 0.06 };
  },
  cluster(ctx) {
    // 默认：蓝莓式灌木 + 小果串
    const { K } = ctx;
    canopy(ctx, 0, 0.18, 0, 0.15);
    for (let c = 0; c < 4; c++) {
      const p = frontPoint(0.17, 2.4, c, 4, 0.16 + (c % 2) * 0.1);
      for (let j = 0; j < 3; j++) {
        const a = j * 2.1 + c;
        ctx.fruit.add(K.mesh(K.sph(0.038, 12, 10), ctx.bodyS, p.x + Math.cos(a) * 0.035, p.y + (j === 2 ? 0.035 : 0), p.z + Math.sin(a) * 0.035));
      }
    }
    const crown = K.toon(lerpHex(ctx.body, 0x1c2a4a, 0.35), { outline: false });
    ctx.fruit.children.forEach((m, i) => { if (i % 3 === 0) ctx.fruit.add(K.mesh(K.cone(0.012, 0.015, 5), crown, m.position.x, m.position.y + 0.036, m.position.z, { shadow: false })); });
  },
  star(ctx) {
    const { K } = ctx;
    canopy(ctx, 0, 0.24, -0.04, 0.15);
    trunk(ctx, 0, -0.04, 0.2);
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.2, 2.0, i, 3, 0.16 + (i === 1 ? 0.1 : 0));
      const s = K.mesh(K.star(0.085, 0.042, 0.06), ctx.bodyM, p.x, p.y, p.z);
      s.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z) + (i - 1) * 0.5;
      s.rotation.z = i * 0.4;
      ctx.fruit.add(s);
    }
    if (ctx.acc != null && ctx.ripe) {
      const am = K.flat(ctx.acc);
      for (let i = 0; i < 3; i++) ctx.foliage.add(K.mesh(K.octa(0.022), am, Math.cos(i * 2.1) * 0.24, 0.42 + i * 0.05, Math.sin(i * 2.1) * 0.24, { shadow: false }));
    }
    const fp = frontPoint(0.2, 2.0, 1, 3, 0.26);
    ctx.face = { x: fp.x, y: fp.y, z: fp.z, r: 0.07 };
  },
  flower(ctx) {
    // 默认：梦境星兰（拱形茎 + 星形花瓣 + 发光花心）
    const { K } = ctx;
    for (let i = 0; i < 4; i++) K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.3, 0.06, i * 1.57 + 0.3, 0.8, 0.02);
    const coreM = K.toon(ctx.acc ?? 0xffe066, { emissive: ctx.acc ?? 0xffe066, emissiveIntensity: ctx.ripe ? 0.6 : 0.1, outline: false });
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.15, 2.2, i, 3, 0.32 + (i === 1 ? 0.1 : 0));
      ctx.foliage.add(K.mesh(K.cyl(0.008, 0.01, p.y, 6), ctx.leafM, p.x * 0.5, p.y / 2, p.z * 0.5, { r: [p.z * 0.9, 0, -p.x * 0.9] }));
      const bloom = new THREE.Group();
      bloom.position.copy(p);
      bloom.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
      for (let k = 0; k < 5; k++) {
        const pv = new THREE.Group();
        pv.rotation.z = (k / 5) * TAU;
        pv.add(K.mesh(K.sph(0.5, 12, 8), ctx.bodyM, 0, 0.045, 0, { s: [0.045, 0.085, 0.02] }));
        bloom.add(pv);
      }
      bloom.add(K.mesh(K.sph(0.02, 10, 8), coreM, 0, 0, 0.012, { shadow: false }));
      ctx.fruit.add(bloom);
    }
  },
};

// ---------------------------------------------------------------- 按作物特化
const SPECIAL = {
  carrot(ctx) {
    const { K } = ctx;
    tuft(ctx, 6, 0.32, 0.07, 0.3, 0.16);
    ctx.fruit.add(K.mesh(K.cone(0.11, 0.32, 16), ctx.bodyM, 0, 0.02, 0, { r: [Math.PI, 0, 0] }));
    const ring = K.toon(lerpHex(ctx.body, 0x8a3c00, 0.25), { outline: false });
    for (let i = 0; i < 2; i++) ctx.fruit.add(K.mesh(K.tor(0.085 - i * 0.025, 0.006, 16), ring, 0, 0.08 - i * 0.07, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    ctx.face = { x: 0, y: 0.09, z: 0, r: 0.1 };
  },
  zongzi(ctx) {
    const { K } = ctx;
    for (let i = 0; i < 2; i++) K.leaf(ctx.foliage, ctx.leafDarkM, 0.36, 0.09, i * Math.PI + 0.9, 1.05, 0.03);
    const p = K.mesh(K.cone(0.17, 0.27, 4), ctx.bodyM, 0, 0.12, 0, { r: [0, Math.PI / 4, 0] });
    ctx.fruit.add(p);
    const string = K.toon(ctx.withered ? 0xc0b090 : 0xf1e3c2, { outline: false });
    ctx.fruit.add(K.mesh(K.tor(0.095, 0.012, 4), string, 0, 0.1, 0, { r: [Math.PI / 2, 0, Math.PI / 4], shadow: false }));
    ctx.fruit.add(K.mesh(K.sph(0.02, 8, 6), string, 0, 0.27, 0));
    ctx.face = { x: 0, y: 0.1, z: 0, r: 0.1 };
  },
  bokchoy(ctx) { SHAPES.leafy(ctx); },
  mint(ctx) {
    const { K } = ctx;
    for (let s = 0; s < 3; s++) {
      const a = s * 2.1 + 0.3;
      const x = Math.cos(a) * 0.07;
      const z = Math.sin(a) * 0.07;
      ctx.foliage.add(K.mesh(K.cyl(0.01, 0.013, 0.3, 6), ctx.leafDarkM, x, 0.15, z));
      for (let k = 0; k < 3; k++) {
        const y = 0.1 + k * 0.09;
        for (const side of [0, Math.PI]) K.leaf(ctx.fruit, ctx.bodyM, 0.11 - k * 0.015, 0.075, a + side + k * 0.8, 1.05, y, x, z);
      }
      K.leaf(ctx.fruit, ctx.bodyM, 0.07, 0.05, a, 0.1, 0.3, x, z);
    }
  },
  fig(ctx) {
    const { K } = ctx;
    tuft(ctx, 5, 0.28, 0.18, 0.95, 0.03);
    trunk(ctx, -0.04, -0.04, 0.16, 0.02);
    const top = K.toon(lerpHex(ctx.body, 0x3a1446, 0.3));
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.15, 2.0, i, 3, 0.1 + (i === 1 ? 0.04 : 0));
      ctx.fruit.add(K.mesh(K.sph(0.075, 16, 12), ctx.bodyM, p.x, p.y, p.z, { s: [1, 1.18, 1] }));
      ctx.fruit.add(K.mesh(K.cone(0.03, 0.06, 8), top, p.x, p.y + 0.1, p.z));
    }
    const fp = frontPoint(0.15, 2.0, 1, 3, 0.14);
    ctx.face = { x: fp.x, y: fp.y, z: fp.z, r: 0.075 };
  },
  tomato(ctx) {
    const { K } = ctx;
    ctx.foliage.add(K.mesh(K.cyl(0.012, 0.012, 0.52, 6), ctx.barkM, -0.08, 0.26, -0.08));
    ctx.foliage.add(K.mesh(K.cyl(0.014, 0.018, 0.34, 8), ctx.leafDarkM, 0, 0.17, 0));
    tuft(ctx, 7, 0.22, 0.12, 0.75, 0.12);
    tuft(ctx, 4, 0.17, 0.1, 0.45, 0.3);
    const calyx = K.toon(lerpHex(ctx.leafC, 0x1b3d22, 0.15), { outline: false });
    const pts = [[0.11, 0.2, 0.06], [0.03, 0.25, 0.13], [0.13, 0.31, -0.02], [-0.06, 0.18, 0.11]];
    for (const [x, y, z] of pts) {
      ctx.fruit.add(K.mesh(K.sph(0.06, 16, 12), ctx.bodyM, x, y, z));
      ctx.fruit.add(K.mesh(K.cone(0.03, 0.015, 5), calyx, x, y + 0.06, z, { shadow: false }));
    }
    ctx.face = { x: 0.03, y: 0.25, z: 0.13, r: 0.06 };
  },
  pumpkin(ctx) {
    const { K } = ctx;
    lyingLeaves(ctx, 4, 0.32, 0.24);
    ctx.foliage.add(K.mesh(K.tor(0.07, 0.01, 16, Math.PI * 1.4), ctx.leafDarkM, -0.2, 0.05, -0.12, { r: [Math.PI / 2, 0, 0] }));
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * TAU;
      const lobe = K.mesh(K.sph(0.13, 16, 12), ctx.bodyM, Math.cos(a) * 0.075, 0.13, Math.sin(a) * 0.075, { s: [0.62, 0.8, 1] });
      lobe.rotation.y = -a;
      ctx.fruit.add(lobe);
    }
    ctx.fruit.add(K.mesh(K.sph(0.13, 16, 12), ctx.bodyM, 0, 0.13, 0, { s: [1, 0.8, 1] }));
    ctx.fruit.add(K.mesh(K.cyl(0.018, 0.026, 0.09, 8), K.toon(ctx.withered ? 0x8a7a60 : 0x5c7c2e), 0.01, 0.27, 0, { r: [0, 0, -0.3] }));
    ctx.face = { x: 0, y: 0.13, z: 0, r: 0.19 };
  },
  melon(ctx) {
    const { K } = ctx;
    lyingLeaves(ctx);
    ctx.fruit.add(K.mesh(K.sph(0.17, 22, 16), ctx.bodyM, 0, 0.14, 0, { s: [1.12, 0.92, 1] }));
    const net = K.toon(lerpHex(ctx.body, 0x0b3d2b, 0.35), { outline: false });
    ctx.fruit.add(K.mesh(K.tor(0.172, 0.007, 32), net, 0, 0.14, 0, { s: [1.12, 0.92, 1], r: [Math.PI / 2, 0, 0], shadow: false }));
    ctx.fruit.add(K.mesh(K.tor(0.158, 0.007, 32), net, 0, 0.14, 0, { s: [1, 0.92, 1.12], r: [0, Math.PI / 2, 0], shadow: false }));
    ctx.fruit.add(K.mesh(K.tor(0.158, 0.007, 32), net, 0, 0.14, 0, { s: [1.12, 0.92, 1], r: [0, 0, 0], shadow: false }));
    ctx.face = { x: 0, y: 0.14, z: 0, r: 0.17 };
  },
  turnip(ctx) {
    const { K } = ctx;
    ctx.fruit.add(K.mesh(K.sph(0.13, 18, 14), ctx.bodyM, 0, 0.1, 0, { s: [1, 0.95, 1] }));
    ctx.fruit.add(K.mesh(K.cone(0.065, 0.12, 14), ctx.bodyM, 0, 0.24, 0));
    for (let i = 0; i < 3; i++) {
      const a = i * 2.1;
      const pv = new THREE.Group();
      pv.position.y = 0.28;
      pv.rotation.set(Math.sin(a) * 0.25, 0, Math.cos(a) * 0.25);
      pv.add(K.mesh(K.cyl(0.012, 0.018, 0.34, 8), ctx.leafM, 0, 0.17, 0));
      ctx.foliage.add(pv);
    }
    ctx.face = { x: 0, y: 0.1, z: 0, r: 0.13 };
  },
  dragonfruit(ctx) {
    const { K } = ctx;
    const cactus = K.toon(ctx.withered ? WITHER_LEAF : 0x2f9e44);
    ctx.foliage.add(K.mesh(K.caps(0.06, 0.3, 12), cactus, -0.1, 0.21, -0.1));
    const arm = K.mesh(K.caps(0.045, 0.12, 10), cactus, -0.17, 0.24, -0.06, { r: [0.3, 0, 0.9] });
    ctx.foliage.add(arm);
    const fx = 0.06, fy = 0.13, fz = 0.07;
    ctx.fruit.add(K.mesh(K.sph(0.12, 18, 14), ctx.bodyM, fx, fy, fz, { s: [1, 1.18, 1] }));
    const scaleM = K.toon(ctx.withered ? WITHER_LEAF : lerpHex(ctx.spec.leaf, 0x2b8a3e, 0.2));
    for (let i = 0; i < 9; i++) {
      const a = (i / 9) * TAU;
      const yy = (i % 3) * 0.06 - 0.04;
      const sc = K.mesh(K.cone(0.026, 0.07, 6), scaleM, fx + Math.cos(a) * 0.105, fy + yy, fz + Math.sin(a) * 0.105);
      sc.lookAt(fx + Math.cos(a) * 0.4, fy + yy + 0.35, fz + Math.sin(a) * 0.4);
      sc.rotateX(Math.PI / 2);
      ctx.foliage.add(sc);
    }
    ctx.face = { x: fx, y: fy, z: fz, r: 0.12 };
  },
  peach(ctx) {
    const { K } = ctx;
    trunk(ctx, -0.06, -0.06, 0.36, 0.035);
    canopy(ctx, -0.04, 0.42, -0.04, 0.15);
    const crease = K.toon(lerpHex(ctx.body, 0xd6336c, 0.25));
    const small = K.toon(lerpHex(ctx.leafC, 0x1b3d22, 0.1));
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.17, 2.0, i, 3, 0.28 + (i === 1 ? -0.04 : 0.04));
      ctx.fruit.add(K.mesh(K.sph(0.075, 16, 12), ctx.bodyM, p.x, p.y, p.z));
      ctx.fruit.add(K.mesh(K.sph(0.07, 14, 10), crease, p.x - 0.015, p.y + 0.004, p.z - 0.015, { s: [0.9, 1, 0.9] }));
      K.leaf(ctx.fruit, small, 0.07, 0.04, i * 2, 0.9, p.y + 0.06, p.x, p.z);
    }
    const fp = frontPoint(0.17, 2.0, 1, 3, 0.24);
    ctx.face = { x: fp.x, y: fp.y, z: fp.z, r: 0.075 };
  },
  truffle(ctx) {
    const { K } = ctx;
    ctx.foliage.add(K.mesh(K.sph(0.22, 18, 10), K.toon(ctx.withered ? WITHER_LEAF : 0x2b8a3e), 0, 0, 0, { s: [1, 0.32, 1] }));
    const stemM = K.toon(ctx.withered ? 0xc8bba8 : 0xfff4e0);
    const dotM = K.flat(0xfff9ef);
    const caps = [[0, 0.24, 0.09, 0], [-0.13, 0.17, 0.065, -0.1], [0.12, 0.14, 0.055, -0.06]];
    for (const [x, h, r, z] of caps) {
      ctx.fruit.add(K.mesh(K.cyl(r * 0.38, r * 0.45, h, 10), stemM, x, h / 2, z));
      ctx.fruit.add(K.mesh(K.hemi(r, 18), ctx.bodyM, x, h - 0.01, z, { s: [1, 0.85, 1] }));
      for (let k = 0; k < 3; k++) {
        const a = k * 2.1 + x * 10;
        ctx.fruit.add(K.mesh(K.sph(r * 0.16, 6, 5), dotM, x + Math.cos(a) * r * 0.55, h + r * 0.5, z + Math.sin(a) * r * 0.55, { s: [1, 0.4, 1], shadow: false }));
      }
    }
    ctx.face = { x: 0, y: 0.25, z: 0, r: 0.08 };
  },
  kumquat(ctx) {
    const { K } = ctx;
    trunk(ctx, 0, 0, 0.18, 0.025);
    canopy(ctx, 0, 0.26, 0, 0.14);
    for (let i = 0; i < 6; i++) {
      const p = frontPoint(0.17, 2.6, i, 6, 0.2 + (i % 3) * 0.08);
      ctx.fruit.add(K.mesh(K.sph(0.045, 14, 10), ctx.bodyS, p.x, p.y, p.z));
    }
    if (ctx.ripe) {
      const lantern = new THREE.Group();
      lantern.position.set(-0.17, 0.22, 0.05);
      lantern.add(K.mesh(K.sph(0.05, 14, 10), K.toon(0xe03131, { emissive: 0xe03131, emissiveIntensity: 0.25 }), 0, 0, 0, { s: [1, 0.85, 1] }));
      lantern.add(K.mesh(K.cyl(0.03, 0.03, 0.015, 10), K.toon(0xffd43b), 0, 0.045, 0));
      lantern.add(K.mesh(K.cyl(0.03, 0.03, 0.015, 10), K.toon(0xffd43b), 0, -0.045, 0));
      lantern.add(K.mesh(K.cyl(0.006, 0.006, 0.05, 6), K.toon(0xffd43b), 0, -0.075, 0));
      ctx.foliage.add(lantern);
    }
    const fp = frontPoint(0.17, 2.6, 2, 6, 0.36);
    ctx.face = { x: fp.x, y: fp.y, z: fp.z, r: 0.045 };
  },
  moonmelon(ctx) {
    const { K } = ctx;
    ctx.leafM = K.toon(ctx.withered ? WITHER_LEAF : 0x2f9e44);
    ctx.leafDarkM = K.toon(ctx.withered ? WITHER_LEAF : 0x237a35);
    lyingLeaves(ctx);
    ctx.fruit.add(K.mesh(K.cyl(0.17, 0.17, 0.12, 28), ctx.bodyM, 0, 0.07, 0));
    ctx.fruit.add(K.mesh(K.tor(0.155, 0.03, 28), ctx.bodyM, 0, 0.13, 0, { r: [Math.PI / 2, 0, 0] }));
    const emb = K.toon(lerpHex(ctx.body, 0xfff3bf, 0.35));
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * TAU;
      ctx.fruit.add(K.mesh(K.sph(0.035, 10, 8), emb, Math.cos(a) * 0.065, 0.135, Math.sin(a) * 0.065, { s: [1, 0.35, 1.5], r: [0, -a, 0] }));
    }
    ctx.fruit.add(K.mesh(K.sph(0.035, 10, 8), emb, 0, 0.14, 0, { s: [1, 0.4, 1] }));
    if (ctx.ripe) {
      const osm = K.flat(ctx.acc ?? 0xffd43b);
      for (let c = 0; c < 3; c++) {
        const a = c * 2.1 + 0.6;
        for (let k = 0; k < 4; k++) ctx.foliage.add(K.mesh(K.sph(0.018, 6, 5), osm, Math.cos(a) * 0.26 + (k % 2) * 0.025, 0.05 + (k > 1 ? 0.02 : 0), Math.sin(a) * 0.26 + (k % 3) * 0.02, { shadow: false }));
      }
    }
    ctx.face = { x: 0, y: 0.07, z: 0, r: 0.17 };
  },
  grape(ctx) {
    const { K } = ctx;
    for (const x of [-0.32, 0.32]) ctx.foliage.add(K.mesh(K.cyl(0.02, 0.024, 0.64, 8), ctx.barkM, x, 0.32, -0.12));
    ctx.foliage.add(K.mesh(K.cyl(0.016, 0.016, 0.72, 8), ctx.barkM, 0, 0.62, -0.12, { r: [0, 0, Math.PI / 2] }));
    for (let i = 0; i < 6; i++) K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.17, 0.15, (i % 2) * 0.6 - 0.3, Math.PI - 0.7, 0.63, -0.3 + i * 0.12, -0.1);
    for (const bx of [-0.14, 0.14]) {
      const rows = [4, 3, 3, 2, 1];
      let y = 0.52;
      rows.forEach((n, ri) => {
        for (let k = 0; k < n; k++) {
          const a = (k / n) * TAU + ri;
          const rr = n === 1 ? 0 : 0.012 * n + 0.01;
          ctx.fruit.add(K.mesh(K.sph(0.042, 12, 10), ctx.bodyS, bx + Math.cos(a) * rr, y, -0.06 + Math.sin(a) * rr));
        }
        y -= 0.055;
      });
      ctx.foliage.add(K.mesh(K.cyl(0.006, 0.006, 0.08, 5), ctx.barkM, bx, 0.58, -0.08));
    }
  },
  cherry(ctx) {
    const { K } = ctx;
    trunk(ctx, -0.05, -0.05, 0.3, 0.03);
    canopy(ctx, -0.04, 0.4, -0.05, 0.14);
    const stemM = K.toon(ctx.withered ? 0x8a7a60 : 0x5c7c2e, { outline: false });
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.17, 2.0, i, 3, 0.3 + (i === 1 ? -0.05 : 0.02));
      for (const s of [-1, 1]) {
        const x = p.x + s * 0.04 * CAM_DIR.z;
        const z = p.z - s * 0.04 * CAM_DIR.x;
        ctx.fruit.add(K.mesh(K.sph(0.05, 14, 10), ctx.bodyM, x, p.y - 0.08, z));
        const st = K.mesh(K.cyl(0.004, 0.004, 0.1, 4), stemM, (x + p.x) / 2, p.y - 0.03, (z + p.z) / 2, { shadow: false });
        st.rotation.set(0, 0, s * 0.35);
        st.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
        ctx.foliage.add(st);
      }
    }
    const fp = frontPoint(0.17, 2.0, 1, 3, 0.17);
    ctx.face = { x: fp.x + 0.04 * CAM_DIR.z, y: fp.y, z: fp.z - 0.04 * CAM_DIR.x, r: 0.05 };
  },
  moonbean(ctx) {
    const { K } = ctx;
    ctx.foliage.add(K.mesh(K.cyl(0.012, 0.014, 0.72, 6), ctx.barkM, 0, 0.36, 0));
    for (let i = 0; i < 14; i++) {
      const a = i * 0.9;
      const y = 0.06 + i * 0.045;
      K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.09, 0.07, a, 1.2, y, Math.cos(a) * 0.025, Math.sin(a) * 0.025);
    }
    const podM = ctx.ripe ? K.toon(ctx.body, { emissive: ctx.body, emissiveIntensity: 0.35 }) : ctx.bodyM;
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.07, 2.4, i, 3, 0.24 + i * 0.13);
      const pod = K.mesh(K.caps(0.03, 0.1, 10), podM, p.x, p.y, p.z, { r: [0.4, 0, (i - 1) * 0.7] });
      pod.userData.body = true;
      ctx.fruit.add(pod);
    }
    if (ctx.ripe) ctx.bodyM = podM;
  },
  tangyuan(ctx) {
    const { K } = ctx;
    ctx.leafM = K.toon(ctx.withered ? WITHER_LEAF : 0x2f9e44);
    ctx.leafDarkM = K.toon(ctx.withered ? WITHER_LEAF : 0x237a35);
    lyingLeaves(ctx, 5, 0.28, 0.2);
    const pos = [[0, 0.08, 0], [0.11, 0.07, 0.05], [-0.1, 0.07, 0.06], [0.03, 0.07, -0.11], [0.02, 0.18, 0.02]];
    const dotM = K.flat(ctx.acc ?? 0xff8787);
    pos.forEach(([x, y, z], i) => {
      ctx.fruit.add(K.mesh(K.sph(0.07, 18, 14), ctx.bodyM, x, y, z, { s: [1, 0.9, 1] }));
      if (ctx.ripe && i % 2 === 1) ctx.fruit.add(K.mesh(K.sph(0.018, 8, 6), dotM, x + CAM_DIR.x * 0.06, y + 0.03, z + CAM_DIR.z * 0.06, { shadow: false }));
    });
    ctx.face = { x: 0.02, y: 0.18, z: 0.02, r: 0.07 };
  },
  blueberry(ctx) { SHAPES.cluster(ctx); },
  starfruit(ctx) { SHAPES.star(ctx); },
  pinecone(ctx) {
    const { K } = ctx;
    ctx.foliage.add(K.mesh(K.cyl(0.03, 0.04, 0.1, 8), ctx.barkM, 0, 0.05, 0));
    const tiers = [[0.27, 0.24, 0.18], [0.21, 0.22, 0.33], [0.14, 0.2, 0.47]];
    const snow = K.toon(ctx.withered ? 0xd8d2c4 : 0xffffff);
    for (const [r, h, y] of tiers) {
      ctx.fruit.add(K.mesh(K.cone(r, h, 18), ctx.bodyM, 0, y, 0));
      ctx.foliage.add(K.mesh(K.tor(r * 0.86, 0.022, 24), snow, 0, y - h / 2 + 0.02, 0, { r: [Math.PI / 2, 0, 0] }));
    }
    if (ctx.ripe) {
      const orn = K.toon(ctx.acc ?? 0xfa5252);
      const pts = [[0.16, 0.14, 0.12], [-0.12, 0.17, 0.14], [0.12, 0.3, 0.06], [-0.04, 0.32, 0.15], [0.06, 0.44, 0.08], [0.18, 0.12, -0.08]];
      for (const [x, y, z] of pts) ctx.fruit.add(K.mesh(K.sph(0.03, 10, 8), orn, x, y, z));
      const st = K.mesh(K.star(0.065, 0.03, 0.03), K.toon(0xffd43b, { emissive: 0xffd43b, emissiveIntensity: 0.3 }), 0, 0.62, 0);
      st.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
      ctx.fruit.add(st);
    }
    ctx.face = { x: 0, y: 0.3, z: 0, r: 0.15 };
  },
  sunflower(ctx) {
    const { K } = ctx;
    ctx.foliage.add(K.mesh(K.cyl(0.018, 0.026, 0.82, 8), ctx.leafM, 0, 0.41, 0));
    for (let i = 0; i < 4; i++) K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.2, 0.15, i * 1.9 + 0.4, 1.1, 0.2 + i * 0.13);
    const head = new THREE.Group();
    head.position.set(CAM_DIR.x * 0.04, 0.84, CAM_DIR.z * 0.04);
    head.rotation.order = 'YXZ';
    head.rotation.y = Math.atan2(CAM_DIR.x, CAM_DIR.z);
    head.rotation.x = -0.28;
    const discM = K.toon(ctx.acc ?? 0x5c3d2e);
    head.add(K.mesh(K.cyl(0.11, 0.11, 0.05, 22), discM, 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
    for (let i = 0; i < 14; i++) {
      const pv = new THREE.Group();
      pv.rotation.z = (i / 14) * TAU;
      pv.add(K.mesh(K.sph(0.5, 12, 8), ctx.bodyM, 0, 0.16, -0.005 * (i % 2), { s: [0.06, 0.13, 0.025] }));
      head.add(pv);
    }
    const seed = K.toon(lerpHex(ctx.acc ?? 0x5c3d2e, 0x000000, 0.25), { outline: false });
    for (let i = 0; i < 6; i++) head.add(K.mesh(K.sph(0.012, 6, 5), seed, Math.cos(i) * 0.06, Math.sin(i) * 0.06, 0.026, { shadow: false }));
    ctx.fruit.add(head);
    const fp = new THREE.Vector3(0, 0, 0.02).applyEuler(head.rotation).add(head.position);
    ctx.face = { x: fp.x - CAM_DIR.x * 0.08, y: fp.y, z: fp.z - CAM_DIR.z * 0.08, r: 0.1 };
  },
  lavender(ctx) {
    const { K } = ctx;
    const grey = K.toon(ctx.withered ? WITHER_LEAF : lerpHex(ctx.leafC, 0x9aa89a, 0.4));
    for (let i = 0; i < 6; i++) K.leaf(ctx.foliage, grey, 0.2, 0.04, i * 1.05, 0.35, 0.02);
    for (let s = 0; s < 7; s++) {
      const a = (s / 7) * TAU;
      const tilt = 0.12 + rand(s) * 0.18;
      const pv = new THREE.Group();
      pv.rotation.order = 'YXZ';
      pv.rotation.y = a;
      pv.rotation.x = tilt;
      const h = 0.36 + rand(s * 2.7) * 0.12;
      pv.add(K.mesh(K.cyl(0.006, 0.008, h, 5), grey, 0, h / 2, 0));
      ctx.foliage.add(pv);
      const spike = new THREE.Group();
      spike.rotation.copy(pv.rotation);
      for (let k = 0; k < 6; k++) spike.add(K.mesh(K.sph(0.026 - k * 0.002, 8, 6), ctx.bodyS, 0, h - 0.13 + k * 0.03, 0, { s: [1, 1.3, 1] }));
      ctx.fruit.add(spike);
    }
  },
  rose(ctx) {
    const { K } = ctx;
    tuft(ctx, 8, 0.18, 0.12, 0.75, 0.04);
    tuft(ctx, 4, 0.15, 0.1, 0.4, 0.14);
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.12, 2.0, i, 3, 0.3 + (i === 1 ? 0.06 : 0));
      ctx.foliage.add(K.mesh(K.cyl(0.007, 0.009, p.y, 6), ctx.leafDarkM, p.x * 0.5, p.y / 2, p.z * 0.5, { r: [p.z * 1.2, 0, -p.x * 1.2] }));
      const rose = new THREE.Group();
      rose.position.copy(p);
      rose.add(K.mesh(K.sph(0.032, 12, 10), ctx.bodyM, 0, 0.012, 0));
      for (let k = 0; k < 5; k++) {
        const a = (k / 5) * TAU;
        const pt = K.mesh(K.sph(0.042, 12, 10), ctx.bodyM, Math.cos(a) * 0.03, 0, Math.sin(a) * 0.03, { s: [1, 0.85, 0.5] });
        pt.rotation.set(0, -a + Math.PI / 2, 0);
        pt.rotateX(-0.45);
        rose.add(pt);
      }
      ctx.fruit.add(rose);
    }
  },
  lotus(ctx) {
    const { K } = ctx;
    const water = K.toon(ctx.withered ? 0x9fb2b8 : (ctx.acc ?? 0x74c0fc), { outline: false });
    ctx.foliage.add(K.mesh(K.cyl(0.36, 0.36, 0.03, 28), water, 0, 0.015, 0, { shadow: false }));
    const padM = K.toon(ctx.withered ? WITHER_LEAF : 0x40c057);
    ctx.foliage.add(K.mesh(K.disc(0.13, 20, 0.3, 5.7), padM, -0.17, 0.035, -0.08));
    ctx.foliage.add(K.mesh(K.disc(0.1, 20, 2.0, 5.6), padM, 0.18, 0.035, -0.12));
    const fl = new THREE.Group();
    fl.position.set(0.03, 0.05, 0.05);
    const inner = K.toon(lerpHex(ctx.body, 0xffffff, 0.45));
    for (let k = 0; k < 8; k++) K.leaf(fl, ctx.bodyM, 0.14, 0.075, (k / 8) * TAU, 0.95, 0);
    for (let k = 0; k < 6; k++) K.leaf(fl, inner, 0.12, 0.065, (k / 6) * TAU + 0.3, 0.42, 0.01);
    fl.add(K.mesh(K.cyl(0.03, 0.035, 0.03, 12), K.toon(0xffd43b), 0, 0.05, 0));
    ctx.fruit.add(fl);
  },
  starbloom(ctx) { SHAPES.flower(ctx); },
};
