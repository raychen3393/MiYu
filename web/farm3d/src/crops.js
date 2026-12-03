// 萌宠小农场 3D 卡通资产 · 29 种作物
// 8 种形态原型（root / leafy / berry / round / ear / cluster / star / flower）+ 按作物的特化细节；
// 4 个生长阶段（种子 → 发芽 → 长大 → 成熟）+ 枯萎 + 巨型 / 彩虹 / 双生 / 发光 四种形态。
import * as THREE from 'three';
import { CAM_DIR, TAU, hex, lerpHex, isGreenish, rand } from './kit.js';
import {
  MYSTERY_CROPS, MYSTERY_CROP_BY_ID, isMysteryCropId,
  buildMysteryCrop, buildMysteryHidden, animateMysteryCrop,
} from './mystery-crops.js';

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
  ['potato', '奶香土豆', '🥔', '#E6B87D', '#51CF66', 'root', 'normal'],
  ['pea', '翠绿豌豆', '🫛', '#69DB7C', '#2F9E44', 'cluster', 'normal'],
  ['pineapple', '蜜糖菠萝', '🍍', '#FCC419', '#37B24D', 'ear', 'normal'],
  ['avocado', '奶油牛油果', '🥑', '#82C91E', '#2B8A3E', 'berry', 'fertile'],
  ['mango', '黄金芒果', '🥭', '#FFB020', '#40C057', 'berry', 'black'],
  ['clover_gold', '黄金四叶草', '🍀', '#FFE066', '#51CF66', 'flower', 'starlight'],
  ['crystal_cherry', '水晶蓝樱', '💎', '#74C0FC', '#38D9A9', 'cluster', 'gold'],
  ['celestial_peony', '琉璃牡丹', '🌸', '#FF9EC7', '#FFE066', 'flower', 'starlight'],
  ['galaxy_fruit', '银河星辰果', '🪐', '#9775FA', '#66D9E8', 'star', 'starlight'],
  ['moonbean', '月光魔豆', '🫘', '#74C0FC', '#38D9A9', 'cluster', 'fertile'],
  ['starbloom', '梦境星兰', '🌌', '#B197FC', '#FFE066', 'flower', 'fertile'],
  ['moon_lotus', '永夜月光莲', '🌙', '#A5D8FF', '#B197FC', 'flower', 'starlight'],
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

export const CROP_BY_ID = Object.assign(
  Object.fromEntries(CROPS.map(c => [c.id, c])),
  Object.fromEntries(MYSTERY_CROPS.map(c => [c.id, { ...c, shape: 'flower', soil: 'normal', mysteryExclusive: true }])),
);
export const MYSTERY_HIDDEN_SPEC = { id: 'mystery', name: '神秘植株', ico: '🎁', body: 0xff8fab, leaf: 0x51cf66, shape: 'round', soil: 'normal', mysteryHidden: true };
export { MYSTERY_CROPS, MYSTERY_CROP_BY_ID, isMysteryCropId };

export const FORM_NAMES = { normal: '普通', giant: '巨型', rainbow: '彩虹变异', twin: '双生变异', glow: '发光变异' };
// 4.4 变异词条：体型（普通 / 巨型）+ 最多 2 个变异
let _beamTex = null;
function beamFade() {
  if (_beamTex) return _beamTex;
  const cv = document.createElement('canvas');
  cv.width = 4; cv.height = 128;
  const ctx = cv.getContext('2d');
  const g = ctx.createLinearGradient(0, 0, 0, 128);
  g.addColorStop(0, 'rgb(0,0,0)');
  g.addColorStop(0.45, 'rgb(70,70,70)');
  g.addColorStop(0.85, 'rgb(190,190,190)');
  g.addColorStop(1, 'rgb(255,255,255)');
  ctx.fillStyle = g;
  ctx.fillRect(0, 0, 4, 128);
  _beamTex = new THREE.CanvasTexture(cv);
  return _beamTex;
}

export const TRAITS = {
  rainbow: { name: '彩虹', ico: '🌈' }, twin: { name: '双生', ico: '👯' }, glow: { name: '发光', ico: '✨' },
  frost: { name: '冰晶', ico: '❄️' }, lava: { name: '熔岩', ico: '🔥' }, gold: { name: '黄金', ico: '🪙' }, star: { name: '星月', ico: '🌙' },
};
export function variantName(size, traits = []) {
  const parts = [];
  if (size === 'giant') parts.push('巨型');
  for (const t of traits) if (TRAITS[t]) parts.push(TRAITS[t].name);
  return parts.length ? parts.join(' + ') : '普通';
}
// 旧格式 form → 新格式（体型 + 词条）
export function normalizeVariant(form = 'normal', size, traits) {
  if (size || traits) return { size: size === 'giant' ? 'giant' : 'normal', traits: (traits || []).filter(t => TRAITS[t]).slice(0, 2) };
  if (form === 'giant') return { size: 'giant', traits: [] };
  if (TRAITS[form]) return { size: 'normal', traits: [form] };
  return { size: 'normal', traits: [] };
}

const DEFAULT_LEAF = 0x40c057;
const WITHER_BODY = 0x8d7b68;
const WITHER_LEAF = 0x9a8f6a;
const BARK = 0x8a5a3b;

// ---------------------------------------------------------------- 主入口
export function buildCrop(K, spec, { stage = 3, form = 'normal', size, traits, withered = false, soilTop = 0xc4744f, compactFx = false } = {}) {
  // 4.5.4：神秘种子成熟前统一渲染为「🎁 神秘植株」通用幼苗，不暴露真实作物造型
  if (spec && (spec.id === 'mystery' || spec.mysteryHidden)) {
    return buildMysteryHidden(K, { stage });
  }
  // 4.5.4：8 种神秘专属植物（内置 3 阶段、自定义动画与神话巨型加料，叠加通用巨型/变异特效）
  if (spec && isMysteryCropId(spec.id)) {
    const vr = normalizeVariant(form, size, traits);
    const gStage = stage <= 1 ? 1 : (stage === 2 ? 2 : 3);
    const ripe = stage >= 3 && !withered;
    const root = buildMysteryCrop(K, spec.id, { stage: gStage, giant: ripe && vr.size === 'giant' });
    if (withered) {
      root.userData.sway.scale.set(1, 0.78, 1);
      root.userData.sway.rotation.z = 0.22;
      root.userData.sway.rotation.x = -0.12;
      addFallenLeaves(K, root, WITHER_LEAF);
      return root;
    }
    if (ripe && (vr.size === 'giant' || vr.traits.length)) {
      root.userData.sway.traverse((o) => {
        if (o.isMesh && !o.isInstancedMesh && o.material && !o.material.transparent) {
          o.userData.body = true;
        }
      });
      const ctx = { K, spec, ripe: true, withered: false, body: spec.body, fruit: root.userData.sway, face: null, skipGiantScale: true };
      applyVariant(ctx, root, vr, soilTop, compactFx);
    }
    return root;
  }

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

  applyVariant(ctx, root, normalizeVariant(form, size, traits), soilTop, compactFx);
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

// ---------------------------------------------------------------- 形态（升级版：Stylized Realism 材质与特效）
const BODY_PRIORITY = ['gold', 'lava', 'frost', 'star', 'rainbow', 'glow'];
const SHINE = { frost: 0x9be7ff, lava: 0xff6a2a, gold: 0xffd43b, star: 0x9d8cff, rainbow: 0xff9be2, glow: null, twin: null };

// 柔边渐隐体积光柱着色器（边缘平滑羽化 + 底部聚焦 + 中段通透不遮挡植物）
const GIANT_BEAM_VS = `
  varying vec2 vUv;
  varying vec3 vN;
  varying vec3 vV;
  void main(){
    vUv = uv;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vN = normalize(normalMatrix * normal);
    vV = normalize(-mv.xyz);
    gl_Position = projectionMatrix * mv;
  }`;
const GIANT_BEAM_FS = `
  uniform vec3 uColor;
  uniform float uOpacity;
  varying vec2 vUv;
  varying vec3 vN;
  varying vec3 vV;
  void main(){
    float ndv = abs(dot(normalize(vN), normalize(vV)));
    // 软边缘羽化 + 微微偏边缘发光，中间保持通透让花瓣/果实清晰
    float edgeSoft = smoothstep(0.0, 0.45, ndv);
    float hollow = mix(1.0, 0.52, smoothstep(0.35, 0.95, ndv));
    // 4.4.4：顶边插值会让 1.0 - vUv.y 略小于 0，pow(负数) 在 GLSL 里是 NaN，经泛光扩散会让整屏发黑 → 先夹到 0
    float vert = smoothstep(0.0, 0.14, vUv.y) * pow(clamp(1.0 - vUv.y, 0.0, 1.0), 1.75);
    float a = clamp(edgeSoft * hollow * vert * uOpacity, 0.0, 1.0);
    gl_FragColor = vec4(uColor, a);
  }`;

function applyVariant(ctx, root, { size, traits }, soilTop, compactFx = false) {
  const { K } = ctx;
  const ud = root.userData;
  ud.traits = traits;
  ud.size = size;
  ud.fx = [];
  if (traits.includes('twin') && ctx.fruit && !ctx.skipGiantScale) {
    const twin = ctx.fruit.clone(true);
    twin.position.set(0.13, 0, -0.06);
    twin.scale.setScalar(0.86);
    ctx.fruit.position.x -= 0.07;
    ctx.fruit.parent.add(twin);
    ctx.twin = twin;
  }
  const giant = size === 'giant';
  if (giant && !ctx.skipGiantScale) root.userData.sway.scale.setScalar(2.2);
  if (ctx.face && (giant || traits.length)) {
    K.face(ctx.fruit, ctx.face.x, ctx.face.y, ctx.face.z, ctx.face.r);
    if (ctx.twin) K.face(ctx.twin, ctx.face.x, ctx.face.y, ctx.face.z, ctx.face.r);
  }
  const bodies = [];
  root.traverse(o => { if (o.isMesh && o.userData.body) bodies.push(o); });
  ud.bodyMeshes = bodies;
  const bodyTrait = BODY_PRIORITY.find(t => traits.includes(t));
  const vTex = K.variantTex || {};
  const isStylized = !!K.STYLIZED;

  if (bodyTrait || traits.includes('glow')) {
    for (const m of bodies) {
      let mt;
      if (isStylized && bodyTrait === 'frost') {
        mt = new THREE.MeshPhysicalMaterial({
          color: 0xd4f3ff,
          roughness: 0.09,
          metalness: 0.08,
          clearcoat: 1.0,
          clearcoatRoughness: 0.08,
          reflectivity: 1.0,
          transparent: true,
          opacity: 0.86,
          emissive: new THREE.Color(0x4bc5ff),
          emissiveIntensity: 0.28,
          bumpMap: vTex.frostBump || null,
          bumpScale: 0.028,
          flatShading: true,
          vertexColors: true,
          envMapIntensity: 1.65,
        });
      } else {
        mt = m.material.clone();
        if (bodyTrait === 'gold') {
          mt.color.set(0xffd252);
          mt.vertexColors = false;
          mt.metalness = isStylized ? 0.96 : 0.92;
          mt.roughness = isStylized ? 0.18 : 0.22;
          mt.emissive = new THREE.Color(0x8c5a08);
          mt.emissiveIntensity = isStylized ? 0.14 : 0.08;
          if (isStylized) {
            mt.map = null;
            mt.bumpMap = vTex.goldBump || null;
            mt.bumpScale = 0.022;
            mt.envMapIntensity = 1.75;
          }
        } else if (bodyTrait === 'lava') {
          if (isStylized && vTex.lavaMap && vTex.lavaEmissive) {
            mt.color.set(0xffffff);
            mt.map = vTex.lavaMap;
            mt.emissiveMap = vTex.lavaEmissive;
            mt.emissive = new THREE.Color(0xff7a24);
            mt.emissiveIntensity = 1.65;
            mt.roughness = 0.72;
            mt.metalness = 0.12;
            mt.vertexColors = false;
          } else {
            mt.color.set(0x3a1610);
            mt.vertexColors = false;
            mt.emissive = new THREE.Color(0xff4d12);
            mt.emissiveIntensity = 0.95;
            mt.roughness = 0.7;
          }
        } else if (bodyTrait === 'frost') {
          mt.color.set(0xc4ecff);
          mt.vertexColors = false;
          mt.roughness = 0.12;
          mt.metalness = 0.15;
          mt.transparent = true;
          mt.opacity = 0.86;
          mt.emissive = new THREE.Color(0x3fb8ff);
          mt.emissiveIntensity = 0.2;
        } else if (bodyTrait === 'star') {
          if (isStylized && vTex.starMap && vTex.starEmissive) {
            mt.color.set(0xffffff);
            mt.map = vTex.starMap;
            mt.emissiveMap = vTex.starEmissive;
            mt.emissive = new THREE.Color(0xa694ff);
            mt.emissiveIntensity = 1.25;
            mt.roughness = 0.34;
            mt.metalness = 0.22;
            mt.vertexColors = false;
            mt.envMapIntensity = 1.3;
          } else {
            mt.color.set(0x2e2668);
            mt.vertexColors = false;
            mt.emissive = new THREE.Color(0x6c5cff);
            mt.emissiveIntensity = 0.45;
            mt.roughness = 0.4;
          }
        } else if (bodyTrait === 'rainbow') {
          mt.vertexColors = false;
          mt.roughness = isStylized ? 0.26 : 0.42;
          mt.metalness = isStylized ? 0.24 : 0.08;
          mt.emissive = new THREE.Color(0xffffff);
          mt.emissiveIntensity = isStylized ? 0.22 : 0.08;
          if (isStylized) mt.envMapIntensity = 1.45;
        }
      }
      if (traits.includes('glow') && bodyTrait !== 'lava') {
        mt.emissive = new THREE.Color(bodyTrait && bodyTrait !== 'star' ? mt.color : ctx.spec.body);
        mt.emissiveIntensity = Math.max(mt.emissiveIntensity || 0, 0.65);
      }
      mt.userData.outlineParameters = { visible: false };
      m.material = mt;
    }
  }

  const box = new THREE.Box3().setFromObject(root.userData.sway);
  const c = box.getCenter(new THREE.Vector3());
  const top = box.max.y;
  const rad = Math.max(0.18, (box.max.x - box.min.x) * 0.5);
  const fx = new THREE.Group();
  root.add(fx);

  const hasRainbow = traits.includes('rainbow');
  const fxScale = compactFx ? 0.68 : 1.0;

  if (giant) {
    // 根部隆起的土堆 + 立体翻土块 + 放射裂纹
    const dirt = K.toon(lerpHex(soilTop, 0x3b2a1e, 0.16));
    const dirtDark = K.toon(lerpHex(soilTop, 0x241710, 0.36));
    root.add(K.mesh(K.sph(0.52 * fxScale, 10, 6), dirt, 0, -0.02, 0, { s: [0.98, 0.34, 0.98] }));
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * TAU + 0.2;
      const dist = (0.34 + rand(i * 3.1) * 0.14) * fxScale;
      root.add(K.mesh(K.octa((0.065 + rand(i * 5.7) * 0.035) * fxScale), i % 2 ? dirt : dirtDark, Math.cos(a) * dist, 0.035, Math.sin(a) * dist, { s: [1.2, 0.68, 0.9], r: [rand(i) * 0.8, a, rand(i * 2) * 0.8] }));
    }
    const crack = K.toon(lerpHex(soilTop, 0x160e08, 0.62), { noBrush: true });
    for (let i = 0; i < 6; i++) {
      const a = (i / 6) * TAU + 0.3;
      root.add(K.mesh(K.box(0.024 * fxScale, 0.014, 0.25 * fxScale, 0.004), crack, Math.cos(a) * 0.37 * fxScale, 0.105, Math.sin(a) * 0.37 * fxScale, { r: [0, -a + Math.PI / 2, 0], shadow: false }));
    }

    // 双层地面光环（巨型+彩虹时外环流转七彩）
    const ringM = K.toon(0xffd43b, { emissive: 0xffc61a, emissiveIntensity: 1.2, noBrush: true }).clone();
    const ring = K.mesh(K.tor(0.60 * fxScale, 0.022 * fxScale, 36), ringM, 0, 0.055, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
    root.add(ring);

    const outerRingM = K.toon(hasRainbow ? 0xff9be2 : 0xfff0a6, { emissive: hasRainbow ? 0xff80d5 : 0xffd452, emissiveIntensity: 0.95, noBrush: true, transparent: true, opacity: 0.72 }).clone();
    const outerRing = K.mesh(K.tor(0.71 * fxScale, 0.011 * fxScale, 36), outerRingM, 0, 0.04, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
    root.add(outerRing);
    ud.outerRing = outerRing;

    // 柔边渐隐升腾光柱（Shader 边缘柔化、中段通透，完全不遮挡植物细节）
    const colM = new THREE.ShaderMaterial({
      uniforms: {
        uColor: { value: new THREE.Color(hasRainbow ? 0xffd2f8 : 0xffe9a6) },
        uOpacity: { value: compactFx ? 0.16 : (K.CLAY ? 0.18 : 0.24) },
      },
      vertexShader: GIANT_BEAM_VS,
      fragmentShader: GIANT_BEAM_FS,
      transparent: true,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    colM.userData.outlineParameters = { visible: false };
    const beamH = top + 0.42;
    const column = new THREE.Mesh(K.geo(`beam${beamH.toFixed(2)}|${fxScale.toFixed(2)}`, () => new THREE.CylinderGeometry(0.42 * fxScale, 0.62 * fxScale, beamH, 24, 1, true)), colM);
    column.position.y = beamH / 2;
    column.renderOrder = 2;
    root.add(column);
    ud.beamMat = colM;

    // 霸气真金皇冠（带 IBL 高反光 + 宝石镶嵌）
    const crown = new THREE.Group();
    const goldM = K.toon(0xffcf52, { metalness: 0.96, roughness: 0.16, emissive: 0x7a5200, emissiveIntensity: 0.22, noBrush: true, envMapIntensity: 1.8 });
    crown.add(K.mesh(K.cyl(0.14, 0.125, 0.085, 10), goldM, 0, 0, 0));
    crown.add(K.mesh(K.tor(0.132, 0.016, 16), goldM, 0, -0.036, 0, { r: [Math.PI / 2, 0, 0] }));
    for (let i = 0; i < 5; i++) {
      const a = (i / 5) * TAU;
      crown.add(K.mesh(K.cone(0.036, 0.13, 4), goldM, Math.cos(a) * 0.125, 0.095, Math.sin(a) * 0.125));
      crown.add(K.mesh(K.sph(0.023, 6, 4), goldM, Math.cos(a) * 0.125, 0.168, Math.sin(a) * 0.125));
    }
    const gem = K.toon(hasRainbow ? 0x74e8ff : 0xff4d6d, { emissive: hasRainbow ? 0x58d8ff : 0xff2a55, emissiveIntensity: 1.15, roughness: 0.1, noBrush: true });
    crown.add(K.mesh(K.octa(0.038), gem, CAM_DIR.x * 0.135, 0.01, CAM_DIR.z * 0.135, { shadow: false }));
    crown.position.set(c.x, top + 0.2, c.z);
    root.add(crown);
    ud.crown = crown;
    ud.ring = ring;

    // 立体晶莹露珠 + 闪光星芒
    const dewM = K.toon(0xe8faff, { physical: true, roughness: 0.03, metalness: 0.06, clearcoat: 1, transparent: true, opacity: 0.82, emissive: 0x9fe3ff, emissiveIntensity: 0.22, noBrush: true, envMapIntensity: 1.8 });
    const glints = [];
    for (let i = 0; i < 8; i++) {
      const a = i * 2.35 + 0.4;
      const y = c.y + (rand(i * 3.3) - 0.3) * (top - c.y);
      const d = K.mesh(K.sph(0.036, 8, 6), dewM, c.x + Math.cos(a) * rad * 0.92, y, c.z + Math.sin(a) * rad * 0.92, { s: [1, 1.28, 1], shadow: false });
      root.add(d);
      const gl = K.mesh(K.octa(0.032), K.flat(0xffffff), d.position.x, d.position.y + 0.032, d.position.z, { shadow: false });
      root.add(gl);
      glints.push(gl);
    }
    ud.glints = glints;

    const h = K.halo(hasRainbow ? 0xffd0f8 : 0xffe08a, (top + 0.4) * 1.05 * fxScale, 0.3);
    h.position.set(c.x, c.y, c.z);
    root.add(h);
    ud.billboards.push(h);
  }

  // 词条专属立体特效（支持双词条完美叠加）
  const motes = [];
  const addMotes = (col, n, kind) => {
    const m = K.flat(col, kind === 'frost' ? { transparent: true, opacity: 0.88 } : {});
    for (let i = 0; i < n; i++) {
      const mat = kind === 'rainbow' ? K.flat(0xffffff).clone() : m;
      const geo = (kind === 'gold' || kind === 'star' || kind === 'rainbow') ? K.octa(0.032) : K.sph(0.023, 5, 3);
      const o = K.mesh(geo, mat, 0, 0, 0, { shadow: false });
      o.userData = { kind, i, n };
      fx.add(o);
      motes.push(o);
    }
  };

  if (traits.includes('glow')) addMotes(lerpHex(ctx.spec.body, 0xffffff, 0.5), 6, 'glow');
  if (traits.includes('rainbow')) addMotes(0xffffff, giant ? 12 : 8, 'rainbow');

  if (traits.includes('frost')) {
    const ice = K.toon(0xdbf6ff, { physical: true, roughness: 0.05, metalness: 0.12, clearcoat: 1, transparent: true, opacity: 0.78, emissive: 0x59c8ff, emissiveIntensity: 0.35, noBrush: true, envMapIntensity: 1.75 });
    for (let i = 0; i < 8; i++) {
      const a = (i / 8) * TAU + 0.35;
      const rr = rad * (0.95 + rand(i * 1.9) * 0.25) * fxScale;
      const sh = K.mesh(K.octa(0.068 * fxScale), ice, c.x + Math.cos(a) * rr, 0.07 + rand(i) * 0.08, c.z + Math.sin(a) * rr, {
        s: [0.55, 1.65 + rand(i * 2) * 1.0, 0.55],
        r: [(rand(i) - 0.5) * 0.55, a, (rand(i * 3) - 0.5) * 0.55],
      });
      root.add(sh);
    }
    const frostRing = K.mesh(K.tor(rad * 1.12 * fxScale, 0.014 * fxScale, 24), K.flat(0xb5ecff, { transparent: true, opacity: 0.52 }), c.x, 0.035, c.z, { r: [Math.PI / 2, 0, 0], shadow: false });
    root.add(frostRing);
    addMotes(0xf1fbff, 10, 'frost');
  }

  if (traits.includes('lava')) {
    const lavaGlow = K.mesh(K.disc(rad * 1.18 * fxScale, 20), K.flat(0xff4d12, { transparent: true, opacity: 0.26, blending: THREE.AdditiveBlending, depthWrite: false }), c.x, 0.018, c.z, { shadow: false });
    root.add(lavaGlow);
    addMotes(0xff8e2b, 12, 'lava');
  }

  if (traits.includes('gold')) {
    addMotes(0xfff5c0, 9, 'gold');
  }

  if (traits.includes('star')) {
    addMotes(0xfff6d6, 9, 'star');
    const moonM = K.toon(0xfff2b2, { emissive: 0xffdf7a, emissiveIntensity: 1.05, roughness: 0.25, metalness: 0.4, noBrush: true });
    const moon = new THREE.Group();
    moon.add(K.mesh(K.crescent((giant ? 0.11 : 0.082) * fxScale, 0.022), moonM, 0, 0, 0, { shadow: false }));
    root.add(moon);
    ud.moon = moon;

    const orbit = K.mesh(K.tor(rad * 1.38 * fxScale, 0.011 * fxScale, 32), K.flat(0xc6b4ff, { transparent: true, opacity: 0.6 }), c.x, c.y + 0.08, c.z, { r: [1.18, 0.3, 0], shadow: false });
    root.add(orbit);
    ud.starOrbit = orbit;
  }

  ud.motes = motes;
  ud.fxCenter = c;
  ud.fxTop = top;
  ud.fxRad = rad * fxScale;
  const shine = traits.map(t => SHINE[t]).find(v => v != null);
  if (shine != null || traits.includes('glow')) {
    const h = K.halo(shine ?? ctx.spec.body, Math.max(0.95, (top - box.min.y) * 1.45), giant ? 0.36 : 0.52);
    h.position.copy(c);
    root.add(h);
    ud.billboards.push(h);
  }
  ud.form = traits.includes('rainbow') && bodyTrait === 'rainbow' ? 'rainbow' : (traits.includes('glow') || bodyTrait === 'lava' || bodyTrait === 'star') ? 'pulse' : '';
  ud.bodyTrait = bodyTrait || '';
}

// 逐帧动画（纯 t 函数）
export function animateCrop(group, t, seed, camera, night = 0) {
  const ud = group.userData;
  if (ud.kind === 'mystery_crop' || ud.kind === 'mystery_hidden') {
    animateMysteryCrop(group, t, seed, camera, night);
  } else if (ud.sway) {
    ud.sway.rotation.z = (ud.sway.userData.baseZ ??= ud.sway.rotation.z) + Math.sin(t * 1.7 + seed * 1.9) * 0.035;
    ud.sway.rotation.x = (ud.sway.userData.baseX ??= ud.sway.rotation.x) + Math.sin(t * 1.3 + seed) * 0.025;
  }
  if (ud.form === 'rainbow') {
    ud.bodyMeshes.forEach((m, i) => {
      const hue = (t * 0.14 + i * 0.12 + seed * 0.07) % 1;
      m.material.color.setHSL(hue, 0.84, 0.6);
      if (m.material.emissive) m.material.emissive.setHSL((hue + 0.08) % 1, 0.85, 0.52);
    });
  } else if (ud.form === 'pulse') {
    const base = ud.bodyTrait === 'lava' ? 1.25 : ud.bodyTrait === 'star' ? 0.95 : 0.55;
    const amp = ud.bodyTrait === 'lava' ? 0.65 : 0.45;
    const k = base + amp * (0.5 + 0.5 * Math.sin(t * 2.6 + seed));
    ud.bodyMeshes.forEach(m => { m.material.emissiveIntensity = k; });
  }
  if (ud.crown) {
    ud.crown.rotation.y = t * 0.85 + seed;
    ud.crown.position.y = ud.fxTop + 0.22 + Math.sin(t * 2.1 + seed) * 0.04;
  }
  if (ud.ring) ud.ring.rotation.z = t * 0.65;
  if (ud.outerRing) {
    ud.outerRing.rotation.z = -t * 0.42;
    if (ud.traits && ud.traits.includes('rainbow')) {
      const h = (t * 0.15 + seed * 0.1) % 1;
      ud.outerRing.material.color.setHSL(h, 0.85, 0.68);
      ud.outerRing.material.emissive.setHSL(h, 0.9, 0.56);
      if (ud.beamMat && ud.beamMat.uniforms) ud.beamMat.uniforms.uColor.value.setHSL((h + 0.12) % 1, 0.72, 0.78);
    }
  }
  if (ud.glints) ud.glints.forEach((g, i) => g.scale.setScalar(Math.max(0, Math.sin(t * 3.1 + i * 1.9 + seed)) * 1.45));
  if (ud.moon) {
    const a = t * 0.88 + seed;
    ud.moon.position.set(ud.fxCenter.x + Math.cos(a) * ud.fxRad * 1.52, ud.fxTop + 0.08 + Math.sin(t * 1.7 + seed) * 0.04, ud.fxCenter.z + Math.sin(a) * ud.fxRad * 1.52);
    ud.moon.rotation.y = t * 1.2 + seed;
  }
  if (ud.starOrbit) {
    ud.starOrbit.rotation.z = t * 0.55 + seed;
  }
  if (ud.motes && ud.motes.length) {
    const c = ud.fxCenter;
    const R = ud.fxRad;
    const H = ud.fxTop;
    for (const m of ud.motes) {
      const { kind, i, n } = m.userData;
      const ph = (i / n) * TAU + seed;
      if (kind === 'lava') {
        const u = (t * 0.48 + i / n) % 1;
        m.position.set(c.x + Math.cos(ph + u * 2.2) * R * 0.72 * (1 - u * 0.4), 0.1 + u * (H + 0.45), c.z + Math.sin(ph + u * 2.2) * R * 0.72 * (1 - u * 0.4));
        m.scale.setScalar(1.25 - u * 0.95);
      } else if (kind === 'frost') {
        const u = (t * 0.18 + i / n) % 1;
        m.position.set(c.x + Math.cos(ph + t * 0.35) * R * 1.15, H + 0.32 - u * (H + 0.24), c.z + Math.sin(ph + t * 0.35) * R * 1.15);
        m.scale.setScalar(0.8 + 0.45 * Math.sin(t * 2.2 + i));
      } else if (kind === 'gold' || kind === 'star') {
        const a = ph + t * (kind === 'star' ? 0.75 : 0.45);
        m.position.set(c.x + Math.cos(a) * R * 1.32, c.y + Math.sin(t * 1.4 + i) * R * 0.65, c.z + Math.sin(a) * R * 1.32);
        m.scale.setScalar(0.45 + Math.max(0, Math.sin(t * 3.4 + i * 2.1)) * 1.0);
        m.rotation.y = t * 2.4;
      } else if (kind === 'rainbow') {
        const a = ph + t * 0.85;
        const u = (t * 0.28 + i / n) % 1;
        m.position.set(c.x + Math.cos(a) * R * 1.35, 0.12 + u * (H + 0.35), c.z + Math.sin(a) * R * 1.35);
        m.scale.setScalar(0.75 + 0.45 * Math.sin(u * Math.PI));
        m.rotation.y = t * 2.5;
        m.material.color.setHSL((t * 0.2 + i / n) % 1, 0.9, 0.68);
      } else {
        const a = t * 0.8 + i * 1.7 + seed;
        m.position.set(c.x + Math.cos(a) * 0.28, c.y + ((t * 0.25 + i * 0.27) % 1) * 0.5 - 0.15, c.z + Math.sin(a) * 0.28);
      }
    }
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
  // ---- 4.5.0 新增 10 种软陶作物专属建模
  potato(ctx) {
    const { K } = ctx;
    tuft(ctx, 5, 0.24, 0.1, 0.55, 0.12);
    const spotM = K.toon(lerpHex(ctx.body, 0x7a5230, 0.35), { outline: false });
    [[-0.1, 0.08, 0.06, 0.11, 1.25], [0.1, 0.07, 0.04, 0.095, 1.15], [0, 0.09, -0.07, 0.1, 1.2]].forEach(([x, y, z, r, sx], i) => {
      ctx.fruit.add(K.mesh(K.sph(r, 14, 10), ctx.bodyM, x, y, z, { s: [sx, 0.85, 0.95], r: [0.1 * i, i * 0.8, 0.15] }));
      ctx.fruit.add(K.mesh(K.sph(0.016, 6, 4), spotM, x + 0.04, y + 0.04, z + r * 0.78, { shadow: false }));
    });
    ctx.face = { x: -0.1, y: 0.08, z: 0.06, r: 0.11 };
  },
  pea(ctx) {
    const { K } = ctx;
    tuft(ctx, 6, 0.28, 0.1, 0.45, 0.06);
    const beanM = K.toon(lerpHex(ctx.body, 0xd8f5a2, 0.35));
    for (let p = 0; p < 2; p++) {
      const pod = new THREE.Group();
      pod.position.set(p === 0 ? -0.07 : 0.09, 0.18 + p * 0.05, p === 0 ? 0.07 : -0.02);
      pod.rotation.set(0.25, p * 0.9 - 0.3, p === 0 ? 0.35 : -0.35);
      pod.add(K.mesh(K.caps(0.05, 0.2, 10), ctx.leafDarkM, 0, 0, -0.01, { s: [1, 1, 0.6] }));
      for (let k = -1; k <= 1; k++) pod.add(K.mesh(K.sph(0.042, 10, 8), beanM, 0, k * 0.075, 0.025));
      ctx.fruit.add(pod);
    }
    ctx.face = { x: -0.07, y: 0.18, z: 0.09, r: 0.08 };
  },
  pineapple(ctx) {
    const { K } = ctx;
    lyingLeaves(ctx, 5, 0.28, 0.16);
    ctx.fruit.add(K.mesh(K.sph(0.145, 16, 12), ctx.bodyM, 0, 0.18, 0, { s: [0.92, 1.25, 0.92] }));
    const ringM = K.toon(lerpHex(ctx.body, 0xd9480f, 0.32), { noBrush: true });
    for (const y of [0.11, 0.18, 0.25]) ctx.fruit.add(K.mesh(K.tor(0.125, 0.012, 14), ringM, 0, y, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
    for (let i = 0; i < 6; i++) K.leaf(ctx.foliage, i % 2 ? ctx.leafM : ctx.leafDarkM, 0.24, 0.08, (i / 6) * TAU, 0.42, 0.34);
    ctx.face = { x: 0, y: 0.18, z: 0, r: 0.14 };
  },
  avocado(ctx) {
    const { K } = ctx;
    tuft(ctx, 5, 0.24, 0.13, 0.85, 0.04);
    const flesh = K.toon(0xd8f5a2);
    const pit = K.toon(0x8a5a3b);
    const g = new THREE.Group();
    g.position.set(0, 0.17, 0.03);
    g.rotation.set(-0.22, Math.atan2(CAM_DIR.x, CAM_DIR.z), 0);
    g.add(K.mesh(K.sph(0.135, 16, 12), ctx.bodyM, 0, 0, -0.02, { s: [0.92, 1.24, 0.65] }));
    g.add(K.mesh(K.sph(0.112, 14, 10), flesh, 0, 0, 0.035, { s: [0.88, 1.18, 0.35], shadow: false }));
    g.add(K.mesh(K.sph(0.056, 12, 10), pit, 0, -0.03, 0.065));
    ctx.fruit.add(g);
    ctx.face = { x: 0, y: 0.19, z: 0.06, r: 0.11 };
  },
  mango(ctx) {
    const { K } = ctx;
    trunk(ctx, 0, -0.04, 0.24, 0.026);
    canopy(ctx, 0, 0.26, -0.04, 0.16, 4);
    const blush = K.toon(0xff6b6b, { outline: false });
    for (let i = 0; i < 2; i++) {
      const p = frontPoint(0.15, 1.5, i, 2, 0.15 + i * 0.04);
      ctx.fruit.add(K.mesh(K.sph(0.095, 14, 12), ctx.bodyM, p.x, p.y, p.z, { s: [0.85, 1.26, 0.85], r: [0.1, i, -0.25] }));
      ctx.fruit.add(K.mesh(K.sph(0.05, 10, 8), blush, p.x + 0.03, p.y + 0.04, p.z + 0.04, { shadow: false }));
    }
    ctx.face = { x: 0.06, y: 0.17, z: 0.12, r: 0.095 };
  },
  clover_gold(ctx) {
    const { K } = ctx;
    const stemM = ctx.leafDarkM;
    const goldL = K.toon(ctx.body, { metalness: 0.42, roughness: 0.28, emissive: 0xffcf52, emissiveIntensity: 0.25 });
    for (let s = 0; s < 3; s++) {
      const a0 = (s / 3) * TAU + 0.3;
      const sx = s === 0 ? 0 : Math.cos(a0) * 0.13;
      const sz = s === 0 ? 0 : Math.sin(a0) * 0.13;
      const h = s === 0 ? 0.32 : 0.23;
      ctx.foliage.add(K.mesh(K.cyl(0.01, 0.014, h, 6), stemM, sx, h / 2, sz));
      const head = new THREE.Group();
      head.position.set(sx, h, sz);
      for (let k = 0; k < 4; k++) {
        const a = (k / 4) * TAU + 0.4;
        head.add(K.mesh(K.sph(0.068, 12, 10), goldL, Math.cos(a) * 0.065, 0.01, Math.sin(a) * 0.065, { s: [1.05, 0.36, 1.05] }));
      }
      head.add(K.mesh(K.sph(0.03, 8, 6), K.toon(0xfff3bf, { emissive: 0xffe066, emissiveIntensity: 0.5 }), 0, 0.03, 0, { shadow: false }));
      ctx.fruit.add(head);
    }
  },
  crystal_cherry(ctx) {
    const { K } = ctx;
    trunk(ctx, 0, -0.05, 0.26, 0.025);
    canopy(ctx, 0, 0.28, -0.05, 0.15, 4);
    const crysM = K.toon(ctx.body, { roughness: 0.14, metalness: 0.18, emissive: 0x4dabf7, emissiveIntensity: 0.32 });
    const stemM = ctx.leafDarkM;
    for (let i = 0; i < 3; i++) {
      const p = frontPoint(0.15, 1.9, i, 3, 0.12 + (i === 1 ? 0.05 : 0));
      ctx.foliage.add(K.mesh(K.cyl(0.006, 0.006, 0.16, 5), stemM, p.x * 0.7, p.y + 0.09, p.z * 0.7, { r: [0.15, 0, -p.x * 1.1] }));
      ctx.fruit.add(K.mesh(K.sph(0.072, 14, 12), crysM, p.x, p.y, p.z));
      ctx.fruit.add(K.mesh(K.octa(0.026), K.flat(0xe7f5ff), p.x + 0.03, p.y + 0.05, p.z + 0.04, { shadow: false }));
    }
    ctx.face = { x: 0, y: 0.17, z: 0.15, r: 0.072 };
  },
  celestial_peony(ctx) {
    const { K } = ctx;
    tuft(ctx, 7, 0.28, 0.13, 0.9, 0.03);
    const fl = new THREE.Group();
    fl.position.set(0, 0.18, 0.02);
    const outerM = ctx.bodyM;
    const midM = K.toon(lerpHex(ctx.body, 0xffffff, 0.32));
    const coreM = K.toon(0xffe066, { emissive: 0xffd43b, emissiveIntensity: 0.75, noBrush: true });
    for (let k = 0; k < 8; k++) K.leaf(fl, outerM, 0.18, 0.11, (k / 8) * TAU, 1.05, 0);
    for (let k = 0; k < 6; k++) K.leaf(fl, midM, 0.14, 0.09, (k / 6) * TAU + 0.35, 0.58, 0.03);
    fl.add(K.mesh(K.sph(0.058, 12, 10), coreM, 0, 0.06, 0, { shadow: false }));
    ctx.fruit.add(fl);
  },
  galaxy_fruit(ctx) {
    const { K } = ctx;
    lyingLeaves(ctx, 5, 0.25, 0.12);
    const orbM = K.toon(ctx.body, { roughness: 0.18, metalness: 0.25, emissive: 0x7048e8, emissiveIntensity: 0.45 });
    const ringM = K.toon(0x66d9e8, { emissive: 0x3bc9db, emissiveIntensity: 0.7, noBrush: true });
    ctx.fruit.add(K.mesh(K.sph(0.145, 18, 14), orbM, 0, 0.22, 0));
    ctx.fruit.add(K.mesh(K.tor(0.24, 0.018, 24), ringM, 0, 0.22, 0, { r: [Math.PI / 2.6, 0.35, 0.25], shadow: false }));
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * TAU;
      ctx.fruit.add(K.mesh(K.octa(0.028), K.flat(0xfff3bf), Math.cos(a) * 0.22, 0.22 + (i % 2 ? 0.08 : -0.06), Math.sin(a) * 0.22, { shadow: false }));
    }
    ctx.face = { x: 0, y: 0.22, z: 0, r: 0.145 };
  },
  moon_lotus(ctx) {
    const { K } = ctx;
    const poolM = K.toon(0x3b399e, { emissive: 0x5e5ce6, emissiveIntensity: 0.35, outline: false });
    ctx.foliage.add(K.mesh(K.cyl(0.35, 0.35, 0.03, 26), poolM, 0, 0.015, 0, { shadow: false }));
    const fl = new THREE.Group();
    fl.position.set(0, 0.05, 0.02);
    const petalM = K.toon(ctx.body, { emissive: 0x74c0fc, emissiveIntensity: 0.42 });
    for (let k = 0; k < 8; k++) K.leaf(fl, petalM, 0.16, 0.08, (k / 8) * TAU, 0.85, 0);
    // 悬浮小弯月
    const moonM = K.toon(0xfff3bf, { emissive: 0xffe066, emissiveIntensity: 0.9, noBrush: true });
    fl.add(K.mesh(K.tor(0.065, 0.022, 16, Math.PI * 1.25), moonM, 0, 0.16, 0, { r: [0, 0.3, 0.7], shadow: false }));
    ctx.fruit.add(fl);
  },
};
