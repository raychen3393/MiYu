// 萌宠花园岛 3D · 植物模型
// 品种与 miyu/garden/garden_config.py 一一对应。农场已有的作物（玫瑰、薰衣草、向日葵、果蔬、几种魔法植物）直接复用 crops.js，
// 其余的花（雏菊、郁金香、虞美人……）在这里用同一套软陶工具建模；颜色由杂交决定，所以花瓣颜色一律从参数传入。
// 阶段：0 种子、1 嫩芽、2 幼苗、3 花苞、4 盛开。稀有特性：glow 发光、rainbow 彩虹、frost 水晶。
import * as THREE from 'three';
import { TAU, CAM_DIR, lerpHex, rand } from '../kit.js';
import { CROP_BY_ID, buildCrop, animateCrop } from '../crops.js';

export const PALETTE = {
  coral: 0xff7f6e, rose: 0xe8456b, blush: 0xffb3c6, magenta: 0xd6336c, plum: 0x9c36b5, lilac: 0xc5a3ff,
  violet: 0x7950f2, cornflower: 0x4c6ef5, sky: 0x74c0fc, mint: 0x63e6be, butter: 0xffe066, marigold: 0xfcc419,
  tangerine: 0xff922b, poppy: 0xfa5252, peach: 0xffc9a8, cream: 0xfff4d6, white: 0xffffff,
};

const LEAF = 0x5fae4a;
const LEAF_DARK = 0x3f8a3a;
const YOLK = 0xffd43b;
const FACE = Math.atan2(CAM_DIR.x, CAM_DIR.z);

// 复用农场作物模型的品种：花园品种 → crops.js 里的作物 id
const REUSE = {
  rose: 'rose', lavender: 'lavender', sunflower: 'sunflower',
  strawberry: 'strawberry', carrot: 'carrot', tomato: 'tomato', blueberry: 'blueberry',
  pumpkin: 'pumpkin', watermelon: 'melon', corn: 'corn', cabbage: 'bokchoy', pineapple: 'pineapple',
  moonflower: 'moon_lotus', crystal: 'crystal_cherry', lantern: 'kumquat',
};
// 复用时花瓣颜色可变的品种
const RECOLOR = new Set(['rose', 'lavender', 'sunflower']);
const VEG_COLOR = { watermelon: 0x40c057, cabbage: 0x9bd36a };

// ---------------------------------------------------------------- 小部件
function stem(ctx, x, z, h, lean = 0) {
  const { K } = ctx;
  const m = K.mesh(K.cyl(0.007, 0.01, h, 6), ctx.leafM, x, h / 2, z);
  m.rotation.set(lean * Math.cos(FACE), 0, -lean * Math.sin(FACE));
  ctx.foliage.add(m);
}

function leaves(ctx, n = 4, len = 0.2, wid = 0.06, tilt = 0.95, y = 0.02) {
  for (let i = 0; i < n; i++) ctx.K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, len, wid, (i / n) * TAU + 0.4, tilt, y);
}

function front(r, spread, i, n, y) {
  const a = FACE + (n === 1 ? 0 : (i / (n - 1) - 0.5) * spread);
  return new THREE.Vector3(Math.sin(a) * r, y, Math.cos(a) * r);
}

// 一朵平展的花：n 片花瓣绕花心一圈，朝镜头微仰
function disc(ctx, p, { n = 8, len = 0.05, wid = 0.022, core = YOLK, coreR = 0.02, cup = 0.15, m = ctx.bodyM } = {}) {
  const { K } = ctx;
  const g = new THREE.Group();
  g.position.copy(p);
  g.rotation.set(-0.55, FACE, 0, 'YXZ');
  for (let k = 0; k < n; k++) {
    const pv = new THREE.Group();
    pv.rotation.z = (k / n) * TAU;
    const pe = K.mesh(K.sph(0.5, 10, 8), m, 0, len * 0.55, 0.004, { s: [wid, len, 0.012] });
    pe.rotation.x = cup;
    pv.add(pe);
    g.add(pv);
  }
  g.add(K.mesh(K.sph(coreR, 10, 8), K.toon(core), 0, 0, 0.01, { shadow: false }));
  ctx.fruit.add(g);
  ctx.blooms.push(g);
  return g;
}

// ---------------------------------------------------------------- 各品种
const BUILD = {
  daisy(ctx) {
    leaves(ctx, 5, 0.18, 0.05);
    for (let i = 0; i < 3; i++) {
      const p = front(0.08, 2.0, i, 3, 0.22 + (i === 1 ? 0.07 : 0));
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y, 0.1);
      disc(ctx, p, { n: 12, len: 0.05, wid: 0.016 });
    }
  },
  forgetmenot(ctx) {
    leaves(ctx, 6, 0.14, 0.05, 1.1);
    for (let i = 0; i < 9; i++) {
      const a = i * 2.4;
      const r = 0.03 + (i % 3) * 0.035;
      const p = new THREE.Vector3(Math.cos(a) * r, 0.13 + (i % 4) * 0.03, Math.sin(a) * r);
      if (i % 3 === 0) stem(ctx, p.x * 0.6, p.z * 0.6, p.y);
      disc(ctx, p, { n: 5, len: 0.026, wid: 0.02, coreR: 0.009, cup: 0.05 });
    }
  },
  marigold(ctx) {
    leaves(ctx, 6, 0.16, 0.06, 1.0);
    const { K } = ctx;
    for (let i = 0; i < 3; i++) {
      const p = front(0.08, 2.0, i, 3, 0.2 + (i === 1 ? 0.06 : 0));
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y);
      const g = new THREE.Group();
      g.position.copy(p);
      for (let k = 0; k < 14; k++) {
        const a = k * 2.399;
        const r = 0.012 + (k / 14) * 0.035;
        g.add(K.mesh(K.sph(0.022, 8, 6), k % 2 ? ctx.bodyM : ctx.bodyDarkM, Math.cos(a) * r, 0.02 - r * 0.4, Math.sin(a) * r, { s: [1, 0.7, 1] }));
      }
      ctx.fruit.add(g);
      ctx.blooms.push(g);
    }
  },
  tulip(ctx) {
    const { K } = ctx;
    for (let i = 0; i < 2; i++) K.leaf(ctx.foliage, ctx.leafM, 0.24, 0.07, i * Math.PI + 0.6, 0.35, 0.02);
    for (let i = 0; i < 2; i++) {
      const p = front(0.05, 1.6, i, 2, 0.3 + i * 0.05);
      stem(ctx, p.x * 0.4, p.z * 0.4, p.y, 0.06);
      const g = new THREE.Group();
      g.position.copy(p);
      for (let k = 0; k < 6; k++) {
        const pv = new THREE.Group();
        pv.rotation.y = (k / 6) * TAU;
        const pe = K.mesh(K.sph(0.5, 10, 8), k < 3 ? ctx.bodyM : ctx.bodyDarkM, 0, 0.045, 0.024 + (k < 3 ? 0 : -0.006), { s: [0.05, 0.1, 0.03] });
        pe.rotation.x = -0.18;
        pv.add(pe);
        g.add(pv);
      }
      ctx.fruit.add(g);
      ctx.blooms.push(g);
    }
  },
  aster(ctx) {
    leaves(ctx, 6, 0.16, 0.04, 0.9);
    for (let i = 0; i < 4; i++) {
      const p = front(0.1, 2.4, i, 4, 0.22 + (i % 2) * 0.06);
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y, 0.12);
      disc(ctx, p, { n: 18, len: 0.042, wid: 0.009, coreR: 0.014 });
    }
  },
  poppy(ctx) {
    leaves(ctx, 4, 0.16, 0.07, 1.1);
    for (let i = 0; i < 3; i++) {
      const p = front(0.09, 2.0, i, 3, 0.28 + (i === 1 ? 0.06 : 0));
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y, 0.14);
      disc(ctx, p, { n: 4, len: 0.06, wid: 0.06, core: 0x2b2522, coreR: 0.016, cup: 0.35 });
    }
  },
  peony(ctx) {
    leaves(ctx, 7, 0.18, 0.08, 1.0, 0.04);
    const { K } = ctx;
    for (let i = 0; i < 2; i++) {
      const p = front(0.07, 1.6, i, 2, 0.24 + i * 0.04);
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y);
      const g = new THREE.Group();
      g.position.copy(p);
      for (let layer = 0; layer < 3; layer++) {
        const n = 7 - layer * 2;
        for (let k = 0; k < n; k++) {
          const a = (k / n) * TAU + layer * 0.5;
          const r = 0.045 - layer * 0.014;
          g.add(K.mesh(K.sph(0.035 - layer * 0.006, 10, 8), layer === 1 ? ctx.bodyDarkM : ctx.bodyM,
            Math.cos(a) * r, layer * 0.018, Math.sin(a) * r, { s: [1, 0.75, 1] }));
        }
      }
      ctx.fruit.add(g);
      ctx.blooms.push(g);
    }
  },
  hydrangea(ctx) {
    const { K } = ctx;
    for (let i = 0; i < 5; i++) ctx.foliage.add(K.mesh(K.sph(0.07, 12, 10), i % 2 ? ctx.leafM : ctx.leafDarkM, Math.cos(i * 1.3) * 0.08, 0.08, Math.sin(i * 1.3) * 0.08));
    for (let i = 0; i < 3; i++) {
      const p = front(0.07, 2.2, i, 3, 0.2 + (i === 1 ? 0.05 : 0));
      const g = new THREE.Group();
      g.position.copy(p);
      for (let k = 0; k < 13; k++) {
        const a = k * 2.399;
        const y = 1 - (k / 12) * 2;
        const r = Math.sqrt(1 - y * y) * 0.06;
        g.add(K.mesh(K.octa(0.024), k % 3 ? ctx.bodyM : ctx.bodyDarkM, Math.cos(a) * r, y * 0.05, Math.sin(a) * r));
      }
      ctx.fruit.add(g);
      ctx.blooms.push(g);
    }
  },
  cosmos(ctx) {
    leaves(ctx, 5, 0.14, 0.025, 0.7);
    for (let i = 0; i < 3; i++) {
      const p = front(0.1, 2.2, i, 3, 0.36 + (i === 1 ? 0.08 : 0));
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y, 0.16);
      disc(ctx, p, { n: 8, len: 0.06, wid: 0.03, core: 0xfab005, coreR: 0.015, cup: 0.1 });
    }
  },
  lily(ctx) {
    const { K } = ctx;
    for (let i = 0; i < 6; i++) K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.15, 0.035, i * 1.05, 0.7, 0.05 + i * 0.04);
    for (let i = 0; i < 2; i++) {
      const p = front(0.06, 1.6, i, 2, 0.38 + i * 0.05);
      stem(ctx, p.x * 0.4, p.z * 0.4, p.y);
      const g = new THREE.Group();
      g.position.copy(p);
      g.rotation.set(-0.7, FACE, 0, 'YXZ');
      for (let k = 0; k < 6; k++) {
        const pv = new THREE.Group();
        pv.rotation.z = (k / 6) * TAU;
        const pe = K.mesh(K.cone(0.02, 0.085, 6), ctx.bodyM, 0, 0.045, 0.02);
        pe.rotation.x = 0.55;
        pv.add(pe);
        g.add(pv);
      }
      const stamenM = K.toon(0xc2552b, { outline: false });
      for (let k = 0; k < 3; k++) g.add(K.mesh(K.sph(0.007, 6, 5), stamenM, Math.cos(k * 2.1) * 0.012, Math.sin(k * 2.1) * 0.012, 0.045, { shadow: false }));
      ctx.fruit.add(g);
      ctx.blooms.push(g);
    }
  },
  allium(ctx) {
    const { K } = ctx;
    for (let i = 0; i < 3; i++) K.leaf(ctx.foliage, ctx.leafDarkM, 0.2, 0.04, i * 2.1, 1.25, 0.02);
    for (let i = 0; i < 2; i++) {
      const p = front(0.06, 1.4, i, 2, 0.48 + i * 0.08);
      stem(ctx, p.x * 0.3, p.z * 0.3, p.y);
      const g = new THREE.Group();
      g.position.copy(p);
      g.add(K.mesh(K.sph(0.052, 14, 12), ctx.bodyDarkM, 0, 0, 0));
      for (let k = 0; k < 22; k++) {
        const y = 1 - (k / 21) * 2;
        const r = Math.sqrt(1 - y * y);
        const a = k * 2.399;
        g.add(K.mesh(K.star(0.016, 0.007, 0.006, 5), ctx.bodyM, Math.cos(a) * r * 0.056, y * 0.056, Math.sin(a) * r * 0.056, { shadow: false }));
      }
      ctx.fruit.add(g);
      ctx.blooms.push(g);
    }
  },
  foxglove(ctx) {
    const { K } = ctx;
    leaves(ctx, 6, 0.2, 0.08, 1.15);
    const H = 0.6;
    ctx.foliage.add(K.mesh(K.cyl(0.009, 0.013, H, 6), ctx.leafM, 0, H / 2, 0));
    const g = new THREE.Group();
    for (let k = 0; k < 9; k++) {
      const y = 0.2 + k * 0.045;
      const a = FACE + (k % 3 - 1) * 0.9;
      const r = 0.035 - k * 0.002;
      const bell = K.mesh(K.cone(0.022 - k * 0.0012, 0.05, 8), k % 2 ? ctx.bodyM : ctx.bodyDarkM, Math.sin(a) * r, y, Math.cos(a) * r);
      bell.rotation.set(Math.PI * 0.62, a, 0, 'YXZ');
      g.add(bell);
    }
    ctx.fruit.add(g);
    ctx.blooms.push(g);
  },
  hollyhock(ctx) {
    const { K } = ctx;
    leaves(ctx, 5, 0.18, 0.1, 1.15);
    const H = 0.72;
    ctx.foliage.add(K.mesh(K.cyl(0.01, 0.015, H, 6), ctx.leafM, 0, H / 2, 0));
    for (let k = 0; k < 6; k++) {
      const y = 0.22 + k * 0.085;
      const a = FACE + (k % 2 ? 0.5 : -0.5);
      const p = new THREE.Vector3(Math.sin(a) * 0.03, y, Math.cos(a) * 0.03);
      disc(ctx, p, { n: 5, len: 0.04 - k * 0.003, wid: 0.04 - k * 0.003, core: 0xfff3bf, coreR: 0.011, cup: 0.3 });
    }
  },
  starflower(ctx) {
    const { K } = ctx;
    leaves(ctx, 5, 0.16, 0.05);
    const glowM = K.toon(ctx.body, { emissive: ctx.body, emissiveIntensity: ctx.ripe ? 0.7 : 0.1 });
    for (let i = 0; i < 3; i++) {
      const p = front(0.09, 2.0, i, 3, 0.3 + (i === 1 ? 0.08 : 0));
      stem(ctx, p.x * 0.5, p.z * 0.5, p.y, 0.1);
      const s = K.mesh(K.star(0.06, 0.026, 0.02), glowM, p.x, p.y, p.z);
      s.rotation.set(-0.35, FACE, i * 0.3, 'YXZ');
      ctx.fruit.add(s);
      ctx.blooms.push(s);
    }
    if (ctx.ripe) {
      const sparkM = K.flat(0xfff9db);
      ctx.sparks = [];
      for (let k = 0; k < 5; k++) {
        const sp = K.mesh(K.octa(0.012), sparkM, Math.cos(k * 1.26) * 0.14, 0.36 + (k % 3) * 0.06, Math.sin(k * 1.26) * 0.14, { shadow: false });
        ctx.foliage.add(sp);
        ctx.sparks.push(sp);
      }
    }
  },
  pepper(ctx) {
    const { K } = ctx;
    for (let i = 0; i < 5; i++) ctx.foliage.add(K.mesh(K.sph(0.07, 12, 10), i % 2 ? ctx.leafM : ctx.leafDarkM, Math.cos(i * 1.3) * 0.08, 0.15 + (i % 2) * 0.04, Math.sin(i * 1.3) * 0.08));
    const fruitM = K.toon(ctx.ripe ? 0x37b24d : lerpHex(0x37b24d, LEAF, 0.4));
    const redM = K.toon(0xf03e3e);
    for (let i = 0; i < 3; i++) {
      const p = front(0.12, 2.0, i, 3, 0.1 + (i === 1 ? 0.05 : 0));
      const f = K.mesh(K.caps(0.032, 0.03, 10), i === 1 ? redM : fruitM, p.x, p.y, p.z);
      ctx.fruit.add(f);
    }
  },
  eggplant(ctx) {
    const { K } = ctx;
    leaves(ctx, 6, 0.2, 0.09, 1.0, 0.06);
    const fruitM = K.toon(0x6741d9);
    const capM = K.toon(0x2f9e44);
    for (let i = 0; i < 2; i++) {
      const p = front(0.1, 1.4, i, 2, 0.12);
      const f = K.mesh(K.caps(0.035, 0.07, 12), fruitM, p.x, p.y, p.z);
      f.rotation.set(0.25, 0, (i ? -1 : 1) * 0.25);
      ctx.fruit.add(f);
      ctx.fruit.add(K.mesh(K.cone(0.03, 0.03, 6), capM, p.x, p.y + 0.06, p.z, { shadow: false }));
    }
  },
};

// ---------------------------------------------------------------- 稀有特性
function applyTrait(K, root, ctx, trait) {
  const ud = root.userData;
  ud.trait = trait;
  if (!trait) return;
  if (trait === 'glow') {
    const h = K.halo(ctx.body, 0.55, 0.5);
    h.position.set(0, 0.32, 0);
    root.add(h);
    ud.billboards.push(h);
    ud.halo = h;
  } else if (trait === 'frost') {
    const sparkM = K.flat(0xe7f5ff);
    ud.glints = [];
    for (let k = 0; k < 6; k++) {
      const g = K.mesh(K.octa(0.014), sparkM, Math.cos(k * 1.05) * 0.13, 0.12 + (k % 3) * 0.1, Math.sin(k * 1.05) * 0.13, { shadow: false });
      root.add(g);
      ud.glints.push(g);
    }
  } else if (trait === 'rainbow') {
    ud.form = 'rainbow';
  }
}

function recolorMeshes(group, test, make) {
  group.traverse((o) => {
    if (o.isMesh && o.material && test(o.material)) o.material = make(o.material);
  });
}

// ---------------------------------------------------------------- 入口
export function buildPlant(K, sp, col, stage, trait = '') {
  const colHex = PALETTE[col] ?? VEG_COLOR[sp] ?? 0xffffff;
  const ripe = stage >= 4;
  const reuse = REUSE[sp];
  let root;
  if (reuse && CROP_BY_ID[reuse]) {
    const base = CROP_BY_ID[reuse];
    const spec = RECOLOR.has(sp) ? { ...base, body: colHex } : (VEG_COLOR[sp] ? { ...base, body: VEG_COLOR[sp] } : base);
    const cStage = stage <= 0 ? 0 : stage === 1 ? 1 : stage <= 3 ? 2 : 3;
    const traits = ripe && trait && trait !== 'rainbow' ? [trait] : [];
    root = buildCrop(K, spec, { stage: cStage, size: 'normal', traits: ripe && trait === 'rainbow' ? ['rainbow'] : traits, compactFx: true });
    if (stage === 3) root.userData.sway.scale.setScalar(0.82);
    root.userData.garden = true;
    return root;
  }
  if (stage <= 1) {
    root = buildCrop(K, { id: 'g_' + sp, body: colHex, leaf: LEAF, shape: 'flower' }, { stage });
    root.userData.garden = true;
    return root;
  }
  root = new THREE.Group();
  root.userData.kind = 'crop';
  root.userData.garden = true;
  const sway = new THREE.Group();
  root.add(sway);
  root.userData.sway = sway;
  root.userData.bodyMeshes = [];
  root.userData.billboards = [];
  const body = ripe ? colHex : lerpHex(colHex, LEAF, stage === 2 ? 0.7 : 0.32);
  const glow = ripe && trait === 'glow';
  const ctx = {
    K, ripe, body,
    bodyM: K.toon(body, glow ? { emissive: body, emissiveIntensity: 0.45 } : {}),
    bodyDarkM: K.toon(lerpHex(body, 0x2b2522, 0.14), glow ? { emissive: body, emissiveIntensity: 0.3 } : {}),
    leafM: K.toon(LEAF),
    leafDarkM: K.toon(LEAF_DARK),
    foliage: new THREE.Group(),
    fruit: new THREE.Group(),
    blooms: [],
    sparks: null,
  };
  if (ripe && trait === 'frost') {
    ctx.bodyM = K.toon(lerpHex(body, 0xe7f5ff, 0.45), { emissive: 0xa5d8ff, emissiveIntensity: 0.25 });
    ctx.bodyDarkM = ctx.bodyM;
  }
  sway.add(ctx.foliage);
  sway.add(ctx.fruit);
  (BUILD[sp] || BUILD.daisy)(ctx);
  if (stage === 2) {
    sway.scale.setScalar(0.56);
    ctx.fruit.visible = sp === 'pepper' || sp === 'eggplant' ? false : true;
    for (const b of ctx.blooms) b.scale.setScalar(0.35);
  } else if (stage === 3) {
    sway.scale.setScalar(0.84);
    for (const b of ctx.blooms) b.scale.setScalar(0.6);
  }
  if (ripe && trait === 'rainbow') {
    // 彩虹：每片花瓣自己一份材质，逐帧换色
    recolorMeshes(ctx.fruit, (m) => m === ctx.bodyM || m === ctx.bodyDarkM, (m) => {
      const c = m.clone();
      return c;
    });
    ctx.fruit.traverse((o) => { if (o.isMesh && o.material !== ctx.bodyM && o.material !== ctx.bodyDarkM && o.material.color) root.userData.bodyMeshes.push(o); });
  }
  if (ctx.sparks) root.userData.sparks = ctx.sparks;
  applyTrait(K, root, ctx, ripe ? trait : '');
  return root;
}

export function animatePlant(root, t, seed, camera, night = 0) {
  animateCrop(root, t, seed, camera, night);
  const ud = root.userData;
  if (ud.sparks) ud.sparks.forEach((s, i) => s.scale.setScalar(0.6 + Math.max(0, Math.sin(t * 3 + i * 1.7 + seed)) * 1.2));
  if (ud.halo) ud.halo.material.opacity = 0.35 + 0.25 * (0.5 + 0.5 * Math.sin(t * 2 + seed)) + night * 0.2;
}

export function plantKey(c) {
  return c ? `${c.sp}|${c.col}|${c.st}|${c.tr || ''}` : '';
}

void rand;
