// 萌宠小农场 4.5.4 · 美术预览与验收工作台
// 支持：完整农场（含 4×4 / 5×5 扩建与最远视角验收）/ 神秘植物展示台 / 重点特写对比台 / 16格全变异对比台 / 个人展览馆
import * as THREE from 'three';
import { createFixedCam } from './fixedcam.js';
import { createPainterlyLook, STYLES } from './look-painterly.js';
import { makeKit, CAM_AZIMUTH, TAU } from './kit.js';
import { createSky, gameHour, phaseName, dewRainLevel } from './sky.js';
import { buildTerrain, buildEstate, tierOf, TIERS } from './estate.js';
import { buildFieldBed, buildMound, plotCenter, MOUND_TOP, SOILS } from './props.js';
import { CROPS, CROP_BY_ID, buildCrop, animateCrop, variantName } from './crops.js';
import { buildPet, animatePet } from './pets.js';
import { createGallery } from './gallery.js';
import { createAmbient } from './ambient.js';
import { buildIsland, EXPAND_SX, EXPAND_SZ } from './island.js';
import { makePath } from './world.js';
import {
  MYSTERY_CROPS, MYSTERY_CROP_BY_ID, MYSTERY_RARITY_META,
  buildMysteryCrop, buildMysteryHidden, animateMysteryCrop, inspectCropBudget,
} from './mystery-crops.js';
import { createRevealFX, REVEAL_TIERS } from './reveal-fx.js';

const $ = (s) => document.querySelector(s);
const stage = $('#stage');
const canvas = $('#scene');
const revealGlowEl = $('#revealGlow');
const revealToastEl = $('#revealToast');
const perfMarkEl = $('#perfMark');

const HP = new URLSearchParams(location.hash.replace(/^#/, '').replace(/^(low|high)$/, 'q=$1'));
const quality = HP.get('q') === 'low' ? 'low' : 'high';
const style = STYLES.includes(HP.get('style')) ? HP.get('style') : 'clay';
const land = HP.get('land') === 'flat' ? 'flat' : 'island';
const initView = ['farm', 'mystery', 'showcase', 'compare', 'gallery'].includes(HP.get('view')) ? HP.get('view') : 'farm';
const initHourParam = HP.get('hour');
const initLevelParam = HP.get('lv');
const nanTest = HP.get('nan') === '1';

function switchTo(k, v) {
  if (HP.get(k) === v) return;
  HP.set(k, v);
  if (!HP.get('style')) HP.set('style', style);
  if (!HP.get('land')) HP.set('land', land);
  HP.set('view', P.view);
  location.hash = HP.toString();
  location.reload();
}

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: quality !== 'low', alpha: false, powerPreference: 'high-performance', preserveDrawingBuffer: true });
} catch (e) {
  $('#status').textContent = '这台设备的浏览器无法启用 WebGL，3D 预览无法显示。';
  throw e;
}
// 排查用：网址 # 后面加 &aa=off / smaa / msaa 可以强制指定抗锯齿方式
const look = createPainterlyLook(renderer, { quality, style, aa: HP.get('aa') || 'auto' });
const K = makeKit(look);

// ---------------------------------------------------------------- 主场景（农场 4×4 / 5×5 + 16 格对比台）
const scene = new THREE.Scene();
const sky = createSky(scene, K, { high: look.high });
let island = null;
let flatTerrain = null;
let fieldBed = null;
let ambient = null;
let curGrid = 4;
let curExpanded = false;

function rebuildLand(expanded, dim) {
  if (island) { scene.remove(island.group); island = null; }
  if (flatTerrain) { scene.remove(flatTerrain); flatTerrain = null; }
  if (ambient) { scene.remove(ambient.root); ambient = null; }
  if (fieldBed) { scene.remove(fieldBed); fieldBed = null; }
  if (land === 'island') {
    island = buildIsland(K, { high: look.high, expanded });
    scene.add(island.group);
  } else {
    flatTerrain = buildTerrain(K);
    scene.add(flatTerrain);
  }
  fieldBed = buildFieldBed(K, dim);
  scene.add(fieldBed);
  ambient = createAmbient(K, { high: look.high, inside: island ? island.inside : null });
  scene.add(ambient.root);
}

// 4.5.2 调试开关 #nan=1：放置一个故意输出 NaN（sqrt(-1.0)）的小方块，验证 SanitizeShader 能拦截 NaN 防整屏黑屏
if (nanTest) {
  const nanMat = new THREE.ShaderMaterial({
    uniforms: { uNeg: { value: -1.0 } },
    vertexShader: 'void main(){ gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
    fragmentShader: 'uniform float uNeg; void main(){ float v = sqrt(uNeg); gl_FragColor = vec4(v, v, v, 1.0); }',
  });
  const nanBox = new THREE.Mesh(new THREE.BoxGeometry(0.45, 0.45, 0.45), nanMat);
  nanBox.position.set(0, 1.15, 0.4);
  nanBox.name = 'nan-debug-box';
  scene.add(nanBox);
}

// 甘露日的雨
let weather = HP.get('weather') === 'dew' ? 'dew' : 'sunny';
const rainGeo = new THREE.BoxGeometry(0.012, 0.32, 0.012);
const rainMat = new THREE.MeshBasicMaterial({ color: 0xd8f3fb, transparent: true, opacity: 0.55, depthWrite: false });
const NR = 140;
const rainMesh = new THREE.InstancedMesh(rainGeo, rainMat, NR);
rainMesh.frustumCulled = false;
scene.add(rainMesh);
const dewMesh = new THREE.InstancedMesh(new THREE.SphereGeometry(0.03, 8, 6), new THREE.MeshBasicMaterial({ color: 0xf2fdff, transparent: true, opacity: 0.9 }), 40);
dewMesh.frustumCulled = false;
scene.add(dewMesh);
const rd = new THREE.Object3D();
const rr = (i) => { const x = Math.sin(i * 127.1) * 43758.5453; return x - Math.floor(x); };
function updateRain(t, h) {
  const rain = weather === 'dew' ? dewRainLevel(h) : 0;
  const nr = Math.round(NR * rain);
  for (let k = 0; k < nr; k++) {
    const u = (t * (0.9 + rr(k) * 0.4) + rr(k + 7)) % 1;
    rd.position.set((rr(k * 3) * 2 - 1) * 6, 5.5 - u * 5.4, (rr(k * 5) * 2 - 1) * 5);
    rd.scale.setScalar(1); rd.updateMatrix(); rainMesh.setMatrixAt(k, rd.matrix);
  }
  rainMesh.count = nr; rainMesh.instanceMatrix.needsUpdate = true;
  const nd = weather === 'dew' ? Math.round(40 * (1 - rain)) : 0;
  for (let k = 0; k < nd; k++) {
    const g = Math.max(0, Math.sin(t * 1.6 + k * 2.3));
    rd.position.set((rr(k * 11) * 2 - 1) * 2.2, 0.32 + rr(k * 13) * 0.4, (rr(k * 17) * 2 - 1) * 2.2 + 0.3);
    rd.scale.setScalar(0.4 + g); rd.updateMatrix(); dewMesh.setMatrixAt(k, rd.matrix);
  }
  dewMesh.count = nd; dewMesh.instanceMatrix.needsUpdate = true;
  const st = document.getElementById('rainState');
  if (st) st.textContent = weather !== 'dew' ? '' : rain > 0.02 ? `正在下雨（雨量 ${Math.round(rain * 100)}%）` : '没在下雨：作物上闪露珠';
}
document.querySelectorAll('[data-weather]').forEach((b) => {
  b.setAttribute('aria-pressed', String(b.dataset.weather === weather));
  b.addEventListener('click', () => {
    weather = b.dataset.weather;
    document.querySelectorAll('[data-weather]').forEach((x) => x.setAttribute('aria-pressed', String(x === b)));
  });
});

const reg = { nights: [], lights: [], halos: [] };
reg.night = (m, d, n) => reg.nights.push({ m, d, n });
reg.light = (l, d, n) => reg.lights.push({ l, d, n });
reg.haloNight = (h, d, n) => reg.halos.push({ h, d, n });
sky.onLamp((k) => {
  for (const { m, d, n } of reg.nights) m.emissiveIntensity = d + (n - d) * k;
  for (const { l, d, n } of reg.lights) l.intensity = d + (n - d) * k;
  for (const { h, d, n } of reg.halos) h.material.opacity = d + (n - d) * k;
});

const P = {
  level: initLevelParam ? Math.max(1, Math.min(40, Number(initLevelParam) || 24)) : 24,
  view: initView,
  compareCrop: 'pumpkin',
  decor: { fountain: false, gold_mill: true, star_house: false, waterwheel: true, scarecrow: false },
  speed: 0,
  frozenAt: initHourParam != null ? (Number(initHourParam) || 12) : 16.5,
  simStart: performance.now(),
  // 神秘植物展示台参数
  mFocus: 'all',        // 'all' | 8 种 id | 'mystery'
  mStage: 3,            // 1 | 2 | 3
  mGiant: false,
  mSpin: true,
  mCamMode: 'front',    // 'front' | 'closeup'
  benchCrop: 'none',    // 'none' | 'firework_cactus' | 'moon_rabbit'
};

let estate = null;
function desiredFarmLayout() {
  const expanded = P.view === 'farm' && (P.level >= 26 || P.benchCrop !== 'none');
  const dim = expanded ? 5 : 4;
  return { expanded, dim };
}

function rebuildEstate() {
  const { expanded, dim } = desiredFarmLayout();
  const landChanged = !island && !flatTerrain || expanded !== curExpanded || dim !== curGrid;
  curExpanded = expanded;
  curGrid = dim;
  if (landChanged) rebuildLand(expanded, dim);
  if (estate) scene.remove(estate);
  reg.nights.length = 0; reg.lights.length = 0; reg.halos.length = 0;
  const decorFlags = P.level >= 10 ? P.decor : { scarecrow: P.decor.scarecrow };
  estate = buildEstate(K, reg, tierOf(P.level), decorFlags, { expanded, dim });
  estate.userData.sign.userData.setText(P.view === 'compare' ? '变异对比台' : '密语农场');
  scene.add(estate);
  layoutField();
}

// ---------------------------------------------------------------- 16 / 25 块农田
const FARM = [
  ['corn', 'normal', 3], ['sunflower', 'fertile', 3, 'giant', ['rainbow']], ['grape', 'black', 3, 'normal', ['star']], ['pumpkin', 'fertile', 3, 'giant'],
  ['tomato', 'normal', 3, 'normal', ['twin']], ['strawberry', 'fertile', 3, 'normal', ['frost']], ['starfruit', 'gold', 3, 'normal', ['gold']], ['rose', 'black', 2],
  ['carrot', 'normal', 3], ['bokchoy', 'normal', 1], ['dragonfruit', 'black', 3, 'normal', ['lava']], ['lavender', 'fertile', 3],
  ['radish', 'normal', 0], ['melon', 'black', 2], ['peach', 'gold', 3, 'giant', ['gold', 'frost']], ['cherry', 'fertile', 3, 'withered'],
  ['galaxy_fruit', 'starlight', 3], ['moon_lotus', 'starlight', 3], ['celestial_peony', 'starlight', 3], ['clover_gold', 'starlight', 3],
  ['crystal_cherry', 'gold', 3], ['mango', 'black', 3], ['avocado', 'fertile', 3], ['pineapple', 'normal', 3], ['potato', 'normal', 3],
];
const VARIANTS = [
  ['普通', 'normal', []], ['巨型', 'giant', []], ['彩虹', 'normal', ['rainbow']], ['双生', 'normal', ['twin']],
  ['发光', 'normal', ['glow']], ['冰晶', 'normal', ['frost']], ['熔岩', 'normal', ['lava']], ['黄金', 'normal', ['gold']],
  ['星月', 'normal', ['star']], ['巨型+彩虹', 'giant', ['rainbow']], ['巨型+黄金', 'giant', ['gold']], ['巨型+冰晶', 'giant', ['frost']],
  ['巨型+熔岩', 'giant', ['lava']], ['巨型+星月', 'giant', ['star']], ['巨型+黄金+冰晶', 'giant', ['gold', 'frost']], ['巨型+熔岩+星月', 'giant', ['lava', 'star']],
];
const plots = [];
for (let i = 0; i < 25; i++) {
  const g = new THREE.Group();
  scene.add(g);
  plots.push({ g, mound: null, crop: null, key: '', label: '', isMystery: false });
}
function layoutField() {
  const dim = curGrid;
  const count = dim * dim;
  plots.forEach((pl, i) => {
    const visible = i < count;
    pl.g.visible = visible;
    if (!visible) return;
    pl.g.position.copy(plotCenter(Math.floor(i / dim), i % dim, dim));

    // 25 格神话压测模式
    if (P.view === 'farm' && P.benchCrop !== 'none') {
      const key = `BENCH|${P.benchCrop}|starlight`;
      pl.label = '';
      if (key === pl.key) return;
      pl.key = key;
      if (pl.mound) pl.g.remove(pl.mound);
      if (pl.crop) pl.g.remove(pl.crop);
      pl.mound = buildMound(K, 'starlight', {});
      pl.g.add(pl.mound);
      pl.crop = buildMysteryCrop(K, P.benchCrop, { stage: 3, giant: false });
      pl.crop.position.y = MOUND_TOP;
      pl.isMystery = true;
      pl.g.add(pl.crop);
      return;
    }

    let crop, soil, stageVal, size = 'normal', traits = [], withered = false, label = '';
    if (P.view === 'compare') {
      const v = VARIANTS[i % VARIANTS.length];
      crop = P.compareCrop; soil = 'fertile'; stageVal = 3; size = v[1]; traits = v[2]; label = v[0];
    } else {
      const f = FARM[i % FARM.length];
      crop = f[0]; soil = f[1]; stageVal = f[2];
      if (f[3] === 'withered') withered = true; else if (f[3]) { size = f[3]; traits = f[4] || []; }
      label = stageVal === 3 && !withered && (size === 'giant' || traits.length) ? variantName(size, traits) : '';
    }
    const key = `${crop}|${soil}|${stageVal}|${size}|${traits.join(',')}|${withered}`;
    pl.label = label;
    if (key === pl.key) return;
    pl.key = key;
    if (pl.mound) pl.g.remove(pl.mound);
    if (pl.crop) pl.g.remove(pl.crop);
    pl.mound = buildMound(K, soil, { watered: i % 3 === 0 && stageVal < 3, fert: i % 5 === 0 && stageVal < 3 ? 'super' : '' });
    pl.g.add(pl.mound);
    pl.crop = buildCrop(K, CROP_BY_ID[crop], { stage: stageVal, size, traits, withered, soilTop: SOILS[soil].top });
    pl.crop.position.y = MOUND_TOP;
    pl.isMystery = false;
    pl.g.add(pl.crop);
  });
}

// ---------------------------------------------------------------- 🎁 神秘植物展示台（8 种并排 + 单株特写 + 4 档揭晓演出）
const mysteryScene = new THREE.Scene();
const mysterySky = createSky(mysteryScene, K, { high: look.high });
const mysteryStage = new THREE.Group();
mysteryScene.add(mysteryStage);

// 全景弧形软陶展台底座（容纳 8 种并排摆放）
const mRowStage = new THREE.Group();
mysteryStage.add(mRowStage);
mRowStage.add(K.mesh(K.box(10.6, 0.24, 3.3, 0.10), K.toon(0x88c563), 0, -0.12, -0.15));
mRowStage.add(K.mesh(K.box(10.2, 0.56, 3.0, 0.08), K.toon(0x8c603f), 0, -0.46, -0.15));
mRowStage.add(K.mesh(K.box(9.6, 0.72, 2.5, 0.08), K.toon(0x747a8e), 0, -0.96, -0.15, { shadow: false }));
// 后排柔雅小灌木与花朵点缀背景
const bgFlowerCols = [0xffe066, 0xffa6c9, 0xffffff, 0xc7b4ff];
for (let i = 0; i < 16; i++) {
  const bx = -4.6 + (i / 15) * 9.2;
  const bz = -1.32 - (i % 2) * 0.16;
  mRowStage.add(K.mesh(K.sph(0.22 + (i % 3) * 0.05, 8, 6), K.toon(i % 2 ? 0x5ca64c : 0x4f9443), bx, 0.14, bz, { s: [1.15, 0.75, 0.95] }));
  mRowStage.add(K.mesh(K.sph(0.055, 6, 4), K.toon(bgFlowerCols[i % 4]), bx + 0.08, 0.28, bz + 0.1, { shadow: false }));
}

// 8 个并排软陶展示座（略微弧形排布，并排全览清晰无遮挡）
const mRowSlots = MYSTERY_CROPS.map((spec, idx) => {
  const u = (idx / (MYSTERY_CROPS.length - 1)) * 2 - 1; // -1..1
  const x = u * 4.28;
  const z = -0.35 + (1 - u * u) * 0.42;
  const g = new THREE.Group();
  g.position.set(x, 0, z);
  const rMeta = MYSTERY_RARITY_META[spec.rarity];
  g.add(K.mesh(K.cyl(0.46, 0.52, 0.14, 16), K.toon(0xf2ebe0), 0, 0.07, 0));
  g.add(K.mesh(K.tor(0.47, 0.022, 24), K.toon(rMeta.hex, { metalness: 0.45, roughness: 0.3, noBrush: true }), 0, 0.14, 0, { r: [Math.PI / 2, 0, 0] }));
  const soilId = spec.rarity === 'mythic' ? 'starlight' : spec.rarity === 'legendary' ? 'gold' : spec.rarity === 'epic' ? 'black' : 'fertile';
  const mound = buildMound(K, soilId, {});
  mound.scale.setScalar(0.62);
  mound.position.y = 0.13;
  g.add(mound);
  const pivot = new THREE.Group();
  pivot.position.y = 0.13 + MOUND_TOP * 0.62;
  g.add(pivot);
  mRowStage.add(g);
  return { spec, g, pivot, crop: null, x, z, topY: 1.0 };
});

// 单株特写 / 揭晓演出圆台（位于中心，不与 8 株并排相互干扰）
const mSoloStage = new THREE.Group();
mSoloStage.visible = false;
mysteryStage.add(mSoloStage);
mSoloStage.add(K.mesh(K.cyl(1.45, 1.32, 0.18, 28), K.toon(0x88c563), 0, -0.09, 0));
mSoloStage.add(K.mesh(K.cyl(1.32, 1.15, 0.36, 20), K.toon(0x8c603f), 0, -0.35, 0));
mSoloStage.add(K.mesh(K.cyl(0.68, 0.74, 0.16, 24), K.toon(0xf5efe6), 0, 0.08, 0));
const soloRimMat = K.toon(0xffcf52, { metalness: 0.65, roughness: 0.25, noBrush: true }).clone();
mSoloStage.add(K.mesh(K.tor(0.69, 0.024, 32), soloRimMat, 0, 0.16, 0, { r: [Math.PI / 2, 0, 0] }));
let soloMound = buildMound(K, 'starlight', {});
soloMound.scale.setScalar(0.84);
soloMound.position.y = 0.15;
mSoloStage.add(soloMound);

const soloPivot = new THREE.Group();
soloPivot.position.y = 0.15 + MOUND_TOP * 0.84;
mSoloStage.add(soloPivot);
let soloCrop = null;

// 4 档揭晓演出实例（挂在单株展示台中心）
const revealFX = createRevealFX(K);
revealFX.root.position.y = soloPivot.position.y;
mSoloStage.add(revealFX.root);
let revealMode = { playing: false, frozenSec: null, cropId: 'firework_cactus', tier: 'mythic' };

function layoutMysteryStage() {
  const isAll = P.mFocus === 'all';
  mRowStage.visible = isAll;
  mSoloStage.visible = !isAll;

  if (isAll) {
    mRowSlots.forEach((s) => {
      if (s.crop) { s.pivot.remove(s.crop); s.crop = null; }
      const crop = buildMysteryCrop(K, s.spec.id, { stage: P.mStage, giant: P.mGiant });
      s.pivot.add(crop);
      s.crop = crop;
      s.pivot.rotation.y = 0;
      const b = new THREE.Box3().setFromObject(crop);
      s.topY = Math.max(0.85, b.max.y + 0.14);
    });
    const maxBudget = mRowSlots.reduce((acc, s) => {
      const st = inspectCropBudget(s.crop);
      return { dc: Math.max(acc.dc, st.drawCalls), tri: Math.max(acc.tri, st.triangles) };
    }, { dc: 0, tri: 0 });
    $('#mStats').textContent = `峰值 ${maxBudget.dc} DC / ${maxBudget.tri} Tris`;
  } else {
    if (soloCrop) { soloPivot.remove(soloCrop); soloCrop = null; }
    let soilId = 'fertile';
    let rimHex = 0x9d7bff;
    if (P.mFocus === 'mystery') {
      soloCrop = buildMysteryHidden(K, { stage: Math.min(2, P.mStage) });
      soilId = 'fertile';
      rimHex = 0x9d7bff;
    } else {
      const spec = MYSTERY_CROP_BY_ID[P.mFocus] || MYSTERY_CROPS[0];
      soilId = spec.rarity === 'mythic' ? 'starlight' : spec.rarity === 'legendary' ? 'gold' : spec.rarity === 'epic' ? 'black' : 'fertile';
      rimHex = MYSTERY_RARITY_META[spec.rarity].hex;
      soloCrop = buildMysteryCrop(K, spec.id, { stage: P.mStage, giant: P.mGiant });
    }
    soloRimMat.color.setHex(rimHex);
    mSoloStage.remove(soloMound);
    soloMound = buildMound(K, soilId, {});
    soloMound.scale.setScalar(P.mGiant ? 0.96 : 0.84);
    soloMound.position.y = 0.15;
    mSoloStage.add(soloMound);
    soloPivot.position.y = 0.15 + MOUND_TOP * (P.mGiant ? 0.96 : 0.84);
    revealFX.root.position.y = soloPivot.position.y;
    soloPivot.add(soloCrop);
    soloPivot.rotation.y = 0;
    const st = inspectCropBudget(soloCrop);
    $('#mStats').textContent = `${st.drawCalls} DC · ${st.triangles} Tris`;
  }
}

const DEFAULT_REVEAL_CROP = {
  rare: 'marshmallow_shroom',
  epic: 'windchime_gourd',
  legendary: 'hourglass_flower',
  mythic: 'firework_cactus',
};

function startRevealPreview(tier, cropId = null, frozenSec = null) {
  const tKey = tier in REVEAL_TIERS ? tier : 'rare';
  const cid = (cropId && MYSTERY_CROP_BY_ID[cropId]) ? cropId : DEFAULT_REVEAL_CROP[tKey];
  P.view = 'mystery';
  P.mFocus = cid;
  P.mStage = 3;
  P.mGiant = false;
  P.mSpin = false;
  P.mCamMode = 'reveal';
  revealMode = { playing: true, frozenSec, cropId: cid, tier: tKey };
  syncMysteryControls();
  syncViewUI();
  layoutMysteryStage();
  revealFX.start(tKey, soloCrop);
  if (frozenSec != null) {
    applyRevealState(revealFX.updateAt(frozenSec, camera));
  }
  resetView();
}

function applyRevealState(res) {
  if (!res) {
    revealGlowEl.style.opacity = '0';
    revealToastEl.hidden = true;
    return;
  }
  revealGlowEl.style.opacity = (res.screenGlow * 0.45).toFixed(3);
  if (res.showModal) {
    const spec = MYSTERY_CROP_BY_ID[revealMode.cropId] || MYSTERY_CROPS[0];
    const rMeta = MYSTERY_RARITY_META[revealMode.tier] || MYSTERY_RARITY_META.rare;
    revealToastEl.className = revealMode.tier === 'mythic' ? 'mythic' : '';
    revealToastEl.innerHTML = `<span class="badge" style="background:${rMeta.color};color:#fff">${rMeta.name}</span>🎉 神秘种子开出了 ${spec.ico} ${spec.name}！`;
    revealToastEl.hidden = false;
  } else {
    revealToastEl.hidden = true;
  }
}

// ---------------------------------------------------------------- 重点特写对比台
const showScene = new THREE.Scene();
const showSky = createSky(showScene, K, { high: look.high });
const showStage = new THREE.Group();
showScene.add(showStage);
showStage.add(K.mesh(K.cone(4.6, 3.6, 12), K.toon(0x747a8e), 0, -2.35, 0, { r: [Math.PI, 0.2, 0], shadow: false }));
showStage.add(K.mesh(K.cyl(5.2, 4.6, 0.48, 16), K.toon(0x8a5f3e), 0, -0.34, 0));
showStage.add(K.mesh(K.cyl(5.45, 5.2, 0.22, 16), K.toon(0x82c05e), 0, -0.01, 0));
showStage.add(K.mesh(K.tor(5.38, 0.09, 32), K.toon(0xd8d0c2), 0, 0.1, 0, { r: [Math.PI / 2, 0, 0] }));
showStage.add(K.mesh(K.cyl(3.85, 3.85, 0.025, 24), K.toon(0x90cb6c), 0, 0.11, 0, { shadow: false }));
const showFlowerCols = [0xffe066, 0xff9fb8, 0xffffff, 0xc7b4ff];
for (let i = 0; i < 18; i++) {
  const a = (i / 18) * TAU + 0.15;
  const rr2 = 4.65 + (i % 2) * 0.28;
  const bx = Math.cos(a) * rr2;
  const bz = Math.sin(a) * rr2;
  if (bz > 2.2) continue;
  showStage.add(K.mesh(K.sph(0.22 + (i % 3) * 0.06, 7, 5), K.toon(i % 2 ? 0x5ca64c : 0x4f9443), bx, 0.2, bz, { s: [1.1, 0.78, 1.0] }));
  showStage.add(K.mesh(K.sph(0.055, 6, 4), K.toon(showFlowerCols[i % 4]), bx + Math.cos(a + 1) * 0.12, 0.34, bz + Math.sin(a + 1) * 0.12, { shadow: false }));
}
const SHOW_ITEMS = [
  { label: '普通植物', size: 'normal', traits: [], soil: 'normal', x: -3.25, z: 0.72 },
  { label: '巨型植物', size: 'giant', traits: [], soil: 'fertile', x: -1.65, z: -0.78 },
  { label: '❄️ 冰晶变异', size: 'normal', traits: ['frost'], soil: 'fertile', x: -1.15, z: 0.92 },
  { label: '🔥 熔岩变异', size: 'normal', traits: ['lava'], soil: 'black', x: 0.15, z: 0.92 },
  { label: '🪙 黄金变异', size: 'normal', traits: ['gold'], soil: 'gold', x: 1.45, z: 0.92 },
  { label: '🌙 星月变异', size: 'normal', traits: ['star'], soil: 'starlight', x: 2.75, z: 0.72 },
  { label: '👑 巨型 + 彩虹', size: 'giant', traits: ['rainbow'], soil: 'gold', x: 1.35, z: -0.82 },
];
const showSlots = SHOW_ITEMS.map((it) => {
  const g = new THREE.Group();
  g.position.set(it.x, 0.11, it.z);
  const r = it.size === 'giant' ? 0.86 : 0.56;
  g.add(K.mesh(K.cyl(r, r + 0.06, 0.16, 12), K.toon(0xe6dfd3), 0, 0.08, 0));
  g.add(K.mesh(K.tor(r, 0.022, 24), K.toon(it.size === 'giant' ? 0xffcf52 : 0xc8bfa8, { metalness: it.size === 'giant' ? 0.92 : 0.2, roughness: 0.25, noBrush: true }), 0, 0.16, 0, { r: [Math.PI / 2, 0, 0] }));
  const mound = buildMound(K, it.soil, {});
  mound.scale.setScalar(it.size === 'giant' ? 1.08 : 0.86);
  mound.position.y = 0.15;
  g.add(mound);
  showStage.add(g);
  return { it, g, crop: null, topY: 1.2 };
});
let lastShowCrop = '';
function layoutShowcase() {
  if (lastShowCrop === P.compareCrop) return;
  lastShowCrop = P.compareCrop;
  const spec = CROP_BY_ID[P.compareCrop];
  showSlots.forEach((s) => {
    if (s.crop) s.g.remove(s.crop);
    const crop = buildCrop(K, spec, { stage: 3, size: s.it.size, traits: s.it.traits, soilTop: SOILS[s.it.soil].top });
    crop.position.y = 0.15 + MOUND_TOP * (s.it.size === 'giant' ? 1.08 : 0.86);
    s.g.add(crop);
    s.crop = crop;
    const b = new THREE.Box3().setFromObject(crop);
    s.topY = Math.max(0.95, b.max.y + 0.15);
  });
}

// ---------------------------------------------------------------- 看家萌宠（巡逻）
const pet = buildPet(K, 'shiba');
scene.add(pet);
const patrol = makePath([[3.4, -0.3], [2.95, 0.6], [2.95, 2.9], [1.0, 3.15], [-0.6, 3.15], [1.0, 3.15], [2.95, 2.9], [2.95, 0.6], [3.4, -0.3]], 0.55, 0);
const patrolT = patrol.length / patrol.speed + 8;

// ---------------------------------------------------------------- 个人展览馆
const gallery = createGallery(K);
gallery.setExhibits([
  { crop: 'pumpkin', size: 'giant', traits: [] },
  { crop: 'sunflower', size: 'giant', traits: ['rainbow'] },
  { crop: 'corn', size: 'normal', traits: ['gold'] },
  { crop: 'strawberry', size: 'normal', traits: ['frost'] },
  { crop: 'dragonfruit', size: 'normal', traits: ['lava'] },
  { crop: 'grape', size: 'normal', traits: ['star'] },
  { crop: 'peach', size: 'giant', traits: ['gold', 'frost'] },
  { crop: 'tomato', size: 'normal', traits: ['twin'] },
  { crop: 'moonbean', size: 'normal', traits: ['glow'] },
  { crop: 'starbloom', size: 'giant', traits: ['star'] },
  { crop: 'kumquat', size: 'normal', traits: ['lava', 'gold'] },
  { crop: 'tangyuan', size: 'normal', traits: ['rainbow', 'twin'] },
  { crop: 'melon', size: 'giant', traits: ['frost'] },
  { crop: 'pinecone', size: 'giant', traits: [] },
  { crop: 'lotus', size: 'giant', traits: ['star', 'frost'] },
  { crop: 'starfruit', size: 'giant', traits: ['gold', 'rainbow'] },
], '晨恺');

// ---------------------------------------------------------------- 镜头（第 31~34 条最远视角调校，默认视角严格不变！）
const camera = new THREE.PerspectiveCamera(30, 1, 0.15, 450);
const fcam = createFixedCam(camera, canvas);
const VIEWS = {
  // 默认视角（elev 52, target, r）完全不变；只调 far 和 farTarget！
  farm: {
    target: new THREE.Vector3(0, 0.35, 0.6), elev: 52, az: CAM_AZIMUTH * 0.8, r: 3.7, near: 0.45, pan: 5.8,
    panBox: { cx: 0, cz: 0.3, rx: 6.2, rzBack: 5.0, rzFront: 5.8, p: 5 },
    far: 1.72, farTarget: new THREE.Vector3(0, 0.35, -0.25),
  },
  farm5: {
    target: new THREE.Vector3(0, 0.35, 0.52), elev: 52, az: CAM_AZIMUTH * 0.8, r: 4.45, near: 0.45, pan: 7.4,
    panBox: { cx: 0, cz: 0.3, rx: 7.8, rzBack: 6.4, rzFront: 7.0, p: 5 },
    far: 1.88, farTarget: new THREE.Vector3(0, 0.35, -0.18),
  },
  mysteryAll:     { target: new THREE.Vector3(0, 0.56, 0.0), elev: 17, az: 0.0, r: 4.15, near: 0.3, far: 1.4, pan: 3.5 },
  mysteryFront:   { target: new THREE.Vector3(0, 0.56, 0.0), elev: 17, az: 0.14, r: 0.68, near: 0.35, far: 1.6, pan: 0.8 },
  mysteryCloseup: { target: new THREE.Vector3(0, 0.54, 0.03), elev: 12, az: 0.18, r: 0.44, near: 0.4, far: 1.6, pan: 0.5 },
  mysteryReveal:  { target: new THREE.Vector3(0, 0.85, 0.0), elev: 17, az: 0.12, r: 1.24, near: 0.4, far: 1.6, pan: 1.0 },
  showcase: { target: new THREE.Vector3(-0.2, 0.85, 0.05), elev: 23, az: 0.08, r: 3.35 },
  compare:  { target: new THREE.Vector3(0, 0.7, 0.3), elev: 36, az: CAM_AZIMUTH * 0.55, r: 4.2 },
  gallery:  { target: new THREE.Vector3(0, 1.05, 0.1), elev: 24, az: 0.22, r: 6.8 },
};

function activeViewSpec() {
  if (P.view === 'farm') return curExpanded ? VIEWS.farm5 : VIEWS.farm;
  if (P.view === 'mystery') {
    if (P.mFocus === 'all') return VIEWS.mysteryAll;
    if (P.mCamMode === 'reveal') return VIEWS.mysteryReveal;
    if (P.mCamMode === 'closeup') {
      const base = VIEWS.mysteryCloseup;
      const mul = P.mGiant ? 1.32 : 1.0;
      const yOff = (P.mFocus === 'firework_cactus' || P.mFocus === 'moon_rabbit' || P.mFocus === 'balloon_fruit') ? 0.62 : 0.52;
      return { ...base, target: new THREE.Vector3(0, yOff * (P.mGiant ? 1.18 : 1.0), 0.03), r: base.r * mul };
    }
    const base = VIEWS.mysteryFront;
    const isFw = P.mFocus === 'firework_cactus';
    const mul = (P.mGiant ? 1.45 : 1.0) * (isFw ? 1.18 : 1.0);
    const yOff = isFw ? 0.76 : (P.mFocus === 'moon_rabbit' || P.mFocus === 'balloon_fruit') ? 0.62 : 0.56;
    return { ...base, target: new THREE.Vector3(0, yOff * (P.mGiant ? 1.18 : 1.0), 0.0), r: base.r * mul };
  }
  return VIEWS[P.view] || VIEWS.farm;
}

let fit = 22;
function fitForSpec(v) {
  const tv = Math.tan((camera.fov * Math.PI / 180) / 2);
  return (v.r / Math.min(tv, tv * camera.aspect)) * 0.9;
}
function resetView() {
  const v = activeViewSpec();
  fit = fitForSpec(v);
  fcam.setView({ target: v.target, elev: v.elev, az: v.az, fitDist: fit, near: v.near ?? 0.45, far: v.far ?? 1, farTarget: v.farTarget, panRadius: v.pan ?? 3, panBox: v.panBox });
}
function zoomFarImmediate() {
  resetView();
  fcam.zoomBy(100);
  // 立即收敛缓动，方便截图验收
  for (let i = 0; i < 60; i++) fcam.update(0.05);
}

canvas.addEventListener('dblclick', () => fcam.reset());
let sizedOnce = false;
new ResizeObserver(() => {
  const w = Math.max(1, stage.clientWidth);
  const h = Math.max(1, stage.clientHeight);
  look.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  if (!sizedOnce) { resetView(); sizedOnce = true; } else { fit = fitForSpec(activeViewSpec()); fcam.setFit(fit); }
}).observe(stage);

// ---------------------------------------------------------------- 交互控制面板
const lvInput = $('#lv');
const lvOut = $('#lvOut');
const timeInput = $('#time');
lvInput.value = P.level;
function syncLevel() {
  const tr = tierOf(P.level);
  const tag = curExpanded ? ' · 5×5大岛' : '';
  lvOut.textContent = `Lv.${P.level} · ${TIERS[tr].name}${tag}`;
  document.querySelectorAll('[data-lvbtn]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.lvbtn) === P.level)));
}
function applyLevel(lv) {
  const prevExpanded = curExpanded;
  P.level = Math.max(1, Math.min(40, Number(lv) || 1));
  lvInput.value = P.level;
  rebuildEstate();
  syncLevel();
  if (P.view === 'farm' && curExpanded !== prevExpanded) resetView();
}
lvInput.addEventListener('input', () => applyLevel(lvInput.value));
document.querySelectorAll('[data-lvbtn]').forEach((b) => b.addEventListener('click', () => applyLevel(b.dataset.lvbtn)));
$('#farBtn').addEventListener('click', () => { if (P.view !== 'farm') { P.view = 'farm'; syncViewUI(); } zoomFarImmediate(); });
$('#defBtn').addEventListener('click', () => { resetView(); });

function baseHour() { return gameHour(Date.now()); }
function currentHour() {
  if (P.speed === 60) return baseHour();
  const extra = P.speed === 600 ? ((performance.now() - P.simStart) / 1000) * 600 / 3600 : 0;
  return ((P.frozenAt + extra) % 24 + 24) % 24;
}
function markSpeed() { document.querySelectorAll('[data-speed]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.speed) === P.speed))); }
function setSpeed(v) { P.frozenAt = currentHour(); P.simStart = performance.now(); P.speed = v; markSpeed(); }
function jumpTo(h) { if (P.speed === 60) P.speed = 0; P.frozenAt = h; P.simStart = performance.now(); markSpeed(); }
document.querySelectorAll('[data-speed]').forEach((b) => b.addEventListener('click', () => setSpeed(Number(b.dataset.speed))));
document.querySelectorAll('[data-hour]').forEach((b) => b.addEventListener('click', () => jumpTo(Number(b.dataset.hour))));
timeInput.addEventListener('input', () => jumpTo(Number(timeInput.value)));

// 神秘植物控制项
const mFocusSel = $('#mFocus');
mFocusSel.innerHTML = [
  '<option value="all">✨ 全部 8 种并排展示</option>',
  ...MYSTERY_CROPS.map((c) => `<option value="${c.id}">${c.ico} ${c.name}（${MYSTERY_RARITY_META[c.rarity].name}）</option>`),
  '<option value="mystery">🎁 神秘植株（成熟前隐藏态）</option>',
].join('');
function syncMysteryControls() {
  mFocusSel.value = P.mFocus;
  document.querySelectorAll('[data-mstage]').forEach((b) => b.setAttribute('aria-pressed', String(Number(b.dataset.mstage) === P.mStage)));
  document.querySelectorAll('[data-msize]').forEach((b) => b.setAttribute('aria-pressed', String((b.dataset.msize === 'giant') === P.mGiant)));
  $('#mSpinBtn').setAttribute('aria-pressed', String(P.mSpin));
  document.querySelectorAll('[data-bench]').forEach((b) => b.setAttribute('aria-pressed', String(b.dataset.bench === P.benchCrop)));
}
mFocusSel.addEventListener('change', () => {
  revealMode.playing = false;
  revealFX.stop();
  applyRevealState(null);
  P.mFocus = mFocusSel.value;
  P.mCamMode = 'front';
  layoutMysteryStage();
  resetView();
});
document.querySelectorAll('[data-mstage]').forEach((b) => b.addEventListener('click', () => {
  P.mStage = Number(b.dataset.mstage);
  syncMysteryControls();
  layoutMysteryStage();
}));
document.querySelectorAll('[data-msize]').forEach((b) => b.addEventListener('click', () => {
  P.mGiant = b.dataset.msize === 'giant';
  syncMysteryControls();
  layoutMysteryStage();
  if (P.mFocus !== 'all') resetView();
}));
$('#mSpinBtn').addEventListener('click', () => {
  P.mSpin = !P.mSpin;
  syncMysteryControls();
});
document.querySelectorAll('[data-reveal]').forEach((b) => b.addEventListener('click', () => {
  startRevealPreview(b.dataset.reveal, null, null);
}));
document.querySelectorAll('[data-bench]').forEach((b) => b.addEventListener('click', () => {
  P.benchCrop = b.dataset.bench;
  syncMysteryControls();
  if (P.benchCrop !== 'none') {
    P.view = 'farm';
    P.level = 40;
    lvInput.value = 40;
  }
  syncViewUI();
  rebuildEstate();
  syncLevel();
  resetView();
}));

function syncViewUI() {
  document.querySelectorAll('[data-view]').forEach((x) => x.setAttribute('aria-pressed', String(x.dataset.view === P.view)));
  $('#cropRow').hidden = !(P.view === 'compare' || P.view === 'showcase');
  $('#mysteryRow').hidden = P.view !== 'mystery';
  if (P.view !== 'mystery') {
    revealMode.playing = false;
    revealFX.stop();
    applyRevealState(null);
  }
  if (P.view === 'showcase') layoutShowcase();
  else if (P.view === 'mystery') layoutMysteryStage();
  else if (P.view !== 'gallery') {
    rebuildEstate();
    if (estate) estate.userData.sign.userData.setText(P.view === 'compare' ? '变异对比台' : '密语农场');
  }
}
document.querySelectorAll('[data-view]').forEach((b) => b.addEventListener('click', () => {
  P.view = b.dataset.view;
  syncViewUI();
  resetView();
}));

const sel = $('#crop');
sel.innerHTML = CROPS.map((c) => `<option value="${c.id}">${c.ico} ${c.name}</option>`).join('');
sel.value = P.compareCrop;
sel.addEventListener('change', () => {
  P.compareCrop = sel.value;
  if (P.view === 'showcase') layoutShowcase();
  else layoutField();
});

document.querySelectorAll('[data-decor]').forEach((b) => b.addEventListener('click', () => {
  const k = b.dataset.decor;
  P.decor[k] = !P.decor[k];
  b.setAttribute('aria-pressed', String(P.decor[k]));
  rebuildEstate();
}));
document.querySelectorAll('[data-q]').forEach((b) => {
  b.setAttribute('aria-pressed', String(b.dataset.q === quality));
  b.addEventListener('click', () => { if (b.dataset.q !== quality) switchTo('q', b.dataset.q); });
});
document.querySelectorAll('[data-style]').forEach((b) => {
  b.setAttribute('aria-pressed', String(b.dataset.style === style));
  b.addEventListener('click', () => { if (b.dataset.style !== style) switchTo('style', b.dataset.style); });
});
document.querySelectorAll('[data-land]').forEach((b) => {
  b.setAttribute('aria-pressed', String(b.dataset.land === land));
  b.addEventListener('click', () => { if (b.dataset.land !== land) switchTo('land', b.dataset.land); });
});
$('#reset').addEventListener('click', resetView);

// ---------------------------------------------------------------- 悬浮标签
const labelLayer = $('#labels');
const labelEls = [];
const v3 = new THREE.Vector3();
function syncLabels() {
  const W = stage.clientWidth;
  const H = stage.clientHeight;
  let src = [];
  if (P.view === 'gallery') {
    src = gallery.labelAnchors();
  } else if (P.view === 'showcase') {
    src = showSlots.map((s) => ({ text: s.it.label, pos: new THREE.Vector3(s.it.x, s.topY + 0.14, s.it.z) }));
  } else if (P.view === 'mystery') {
    if (P.mFocus === 'all') {
      src = mRowSlots.map((s) => ({
        text: `${s.spec.ico} ${s.spec.name} · ${MYSTERY_RARITY_META[s.spec.rarity].name}`,
        pos: new THREE.Vector3(s.x, s.topY + 0.22, s.z),
      }));
    } else {
      src = [];
    }
  } else {
    src = plots.filter((pl) => pl.g.visible && pl.label).map((pl) => ({ text: pl.label, pos: pl.g.position.clone().setY(pl.label.startsWith('巨型') ? 2.15 : 1.05) }));
  }
  while (labelEls.length < src.length) { const el = document.createElement('div'); el.className = 'tag'; labelLayer.appendChild(el); labelEls.push(el); }
  const items = [];
  labelEls.forEach((el, i) => {
    const a = src[i];
    if (!a) { el.style.display = 'none'; return; }
    v3.copy(a.pos).project(camera);
    if (v3.z > 1 || Math.abs(v3.x) > 1.2 || Math.abs(v3.y) > 1.2) { el.style.display = 'none'; return; }
    el.style.display = '';
    if (el.textContent !== a.text) el.textContent = a.text;
    items.push({ el, x: (v3.x * 0.5 + 0.5) * W, y: (-v3.y * 0.5 + 0.5) * H, w: el.offsetWidth || 60 });
  });
  items.sort((a, b) => b.y - a.y);
  const placed = [];
  for (const it of items) {
    for (let guard = 0; guard < 6; guard++) {
      const hit = placed.find((p) => Math.abs(p.x - it.x) < (p.w + it.w) / 2 + 4 && Math.abs(p.y - it.y) < 22);
      if (!hit) break;
      it.y = hit.y - 23;
    }
    placed.push(it);
    it.el.style.transform = `translate(${it.x.toFixed(1)}px, ${it.y.toFixed(1)}px) translate(-50%, -100%)`;
  }
}

// ---------------------------------------------------------------- 主循环 & 确定性渲染
rebuildEstate();
layoutShowcase();
layoutMysteryStage();
syncLevel();
syncMysteryControls();
markSpeed();
syncViewUI();

let t = 0;
let pinnedTime = null;
let last = performance.now();
let fpsAcc = 0;
let fpsFrames = 0;
let curFps = 60;
let lastStats = { calls: 0, triangles: 0, fps: 60 };
const errSeen = new Set();
function showErr(where, e) {
  const msg = `${where}: ${e && e.message ? e.message : e}`;
  if (errSeen.has(msg)) return;
  errSeen.add(msg);
  console.error('[farm-upgrade]', where, e);
  let el = document.getElementById('errChip');
  if (!el) {
    el = document.createElement('div');
    el.id = 'errChip';
    el.style.cssText = 'position:absolute;left:50%;top:12px;transform:translateX(-50%);max-width:70%;font:12px/1.4 monospace;color:#fff;background:rgba(190,40,40,.88);padding:6px 10px;border-radius:8px;z-index:9;white-space:pre-wrap';
    stage.appendChild(el);
  }
  el.textContent = [...errSeen].slice(0, 4).join('\n');
}
window.addEventListener('error', (ev) => showErr('script', ev.error || ev.message));
window.addEventListener('unhandledrejection', (ev) => showErr('promise', ev.reason));
const safe = (where, fn) => { try { return fn(); } catch (e) { showErr(where, e); return undefined; } };

const STYLE_TITLE = { stylized: '4.4.3 风格化低多边形', lowpoly: '低多边形', clay: '软陶' };

function renderStep(dt, curT) {
  fcam.update(dt);
  const h = currentHour();
  const hh = Math.floor(h);
  const mm = Math.floor((h - hh) * 60);
  $('#clock').textContent = `游戏时间 ${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')} · ${phaseName(h)} · ${STYLE_TITLE[style]} · AA:${look.aaMode || '…'}`;
  if (document.activeElement !== timeInput) timeInput.value = h.toFixed(2);

  renderer.info.autoReset = false;
  renderer.info.reset();

  if (P.view === 'gallery') {
    look.renderer.toneMappingExposure = 1.02;
    look.setGrade({ bloomStrength: 0.42, vignette: 0.32, warm: [1.05, 1.0, 0.93], cool: [0.95, 0.97, 1.04] });
    look.setTilt(0);
    safe('gallery', () => gallery.update(curT, camera));
    safe('render', () => look.render(gallery.scene, camera, curT));
    safe('labels', syncLabels);
  } else if (P.view === 'showcase') {
    look.setTilt(0);
    safe('showSky', () => showSky.update(h, curT, look));
    safe('showcase', () => showSlots.forEach((s, i) => s.crop && animateCrop(s.crop, curT, i * 1.15, camera)));
    safe('render', () => look.render(showScene, camera, curT));
    safe('labels', syncLabels);
  } else if (P.view === 'mystery') {
    look.setTilt(0);
    const MS = safe('mysterySky', () => mysterySky.update(h, curT, look));
    const night = MS ? MS.lamp : 0;
    safe('mysteryAnim', () => {
      if (P.mFocus === 'all') {
        mRowSlots.forEach((s, i) => {
          if (!s.crop) return;
          if (P.mSpin) s.pivot.rotation.y = curT * 0.42 + i * 0.4;
          else s.pivot.rotation.y = 0;
          animateMysteryCrop(s.crop, curT, i * 0.73, camera, night);
        });
      } else if (soloCrop) {
        if (P.mSpin && !revealMode.playing) soloPivot.rotation.y = curT * 0.48;
        else soloPivot.rotation.y = 0;
        animateMysteryCrop(soloCrop, curT, 0.0, camera, night);
      }
      if (revealMode.playing) {
        const u = revealMode.frozenSec != null ? revealMode.frozenSec : (revealFX.elapsed + dt);
        const res = revealFX.updateAt(u, camera);
        applyRevealState(res);
        if (res.screenGlow > 0.01) {
          look.setGrade({ bloomStrength: (MS ? MS.bloom * 0.85 : 0.3) + res.screenGlow * 0.30 });
          look.renderer.toneMappingExposure = (MS ? MS.exp : 0.96) + res.screenGlow * 0.08;
        }
        if (revealMode.frozenSec == null && res.done) {
          revealMode.playing = false;
        }
      }
    });
    safe('render', () => look.render(mysteryScene, camera, curT));
    safe('labels', syncLabels);
  } else {
    look.setTilt();
    const S = safe('sky', () => sky.update(h, curT, look));
    const night = S ? S.lamp : 0;
    if (island) safe('island', () => island.update(curT, S));
    if (ambient) safe('ambient', () => ambient.update(curT, S));
    safe('rain', () => updateRain(curT, h));
    safe('estate', () => {
      if (estate && estate.userData.anim) estate.userData.anim(curT);
      if (estate) for (const b of estate.userData.billboards || []) b.quaternion.copy(camera.quaternion);
    });
    safe('crops', () => plots.forEach((pl, i) => {
      if (!pl.g.visible || !pl.crop) return;
      if (pl.isMystery) animateMysteryCrop(pl.crop, curT, i * 1.13, camera, night);
      else animateCrop(pl.crop, curT, i * 1.37, camera);
    }));
    safe('pet', () => {
      const sx = curExpanded ? EXPAND_SX : 1;
      const sz = curExpanded ? EXPAND_SZ : 1;
      const lt = curT % patrolT;
      const walking = lt < patrol.length / patrol.speed;
      const smp = patrol.sample(Math.min(lt, patrol.length / patrol.speed));
      pet.position.set(smp.pos.x * sx, 0, smp.pos.z * sz);
      pet.rotation.y = walking ? smp.heading : Math.atan2(Math.sin(CAM_AZIMUTH), Math.cos(CAM_AZIMUTH)) - 0.4;
      animatePet(pet, curT, { phase: smp.dist * (TAU / 0.34), move: walking ? 1 : 0, sit: walking ? 0 : 1, seed: 1.3 });
    });
    safe('render', () => look.render(scene, camera, curT));
    safe('labels', syncLabels);
  }

  lastStats = { calls: renderer.info.render.calls, triangles: renderer.info.render.triangles, fps: curFps };
  renderer.info.autoReset = true;
  if (perfMarkEl) perfMarkEl.textContent = `${lastStats.fps.toFixed(0)} FPS · ${lastStats.calls} DC · ${(lastStats.triangles / 1000).toFixed(1)}k Tris`;

  const mTitle = P.mFocus === 'all'
    ? `神秘植物展示 · 8 种并排（阶段 ${P.mStage}${P.mGiant ? ' · 巨型' : ''}）`
    : P.mFocus === 'mystery'
      ? `🎁 神秘植株（成熟前 · 阶段 ${Math.min(2, P.mStage)}）`
      : `${MYSTERY_CROP_BY_ID[P.mFocus].ico} ${MYSTERY_CROP_BY_ID[P.mFocus].name}（${MYSTERY_RARITY_META[MYSTERY_CROP_BY_ID[P.mFocus].rarity].name}${P.mGiant ? ' · 巨型' : ''} · 阶段 ${P.mStage}）`;
  $('#stageTitle').textContent =
    P.view === 'gallery' ? '个人展览馆 · 24 展位' :
    P.view === 'mystery' ? mTitle :
    P.view === 'showcase' ? `重点特写对比台 · ${CROP_BY_ID[P.compareCrop].name}` :
    P.view === 'compare' ? `16 格全变异对比台 · ${CROP_BY_ID[P.compareCrop].name}` :
    P.benchCrop !== 'none' ? `25 格神话压测 · ${MYSTERY_CROP_BY_ID[P.benchCrop].name}` :
    `Lv.${P.level} ${TIERS[tierOf(P.level)].name}${curExpanded ? '（5×5 大浮岛）' : ''}`;
}

function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
  last = now;
  fpsAcc += dt;
  fpsFrames++;
  if (fpsAcc >= 0.5) {
    curFps = fpsFrames / fpsAcc;
    fpsAcc = 0;
    fpsFrames = 0;
  }
  if (pinnedTime == null) t += dt;
  if (!document.hidden) renderStep(dt, pinnedTime != null ? pinnedTime : t);
}
requestAnimationFrame(frame);
window.__farmReady = true;
$('#status').hidden = true;

window.__diorama = {
  scene, showScene, mysteryScene, gallery, camera, look, P, sky, showSky, mysterySky, VIEWS,
  setHour(h) { jumpTo(h); },
  setWeather(w) { weather = w === 'dew' ? 'dew' : 'sunny'; },
  setView(v) { P.view = v; syncViewUI(); resetView(); },
  setLevel(lv) { applyLevel(lv); },
  setMystery({ focus, stage: st, giant, spin, camMode, tOverride } = {}) {
    revealMode.playing = false;
    revealFX.stop();
    applyRevealState(null);
    if (focus != null) P.mFocus = focus;
    if (st != null) P.mStage = st;
    if (giant != null) P.mGiant = !!giant;
    if (spin != null) P.mSpin = !!spin;
    if (camMode != null) P.mCamMode = camMode;
    pinnedTime = tOverride != null ? tOverride : null;
    P.view = 'mystery';
    syncMysteryControls();
    syncViewUI();
    layoutMysteryStage();
    resetView();
  },
  playReveal(tier, cropId = null, atSec = null) {
    pinnedTime = atSec != null ? atSec : null;
    startRevealPreview(tier, cropId, atSec);
  },
  setBench(cropId) {
    P.benchCrop = cropId || 'none';
    P.view = 'farm';
    if (P.benchCrop !== 'none') P.level = 40;
    pinnedTime = null;
    syncMysteryControls();
    syncViewUI();
    rebuildEstate();
    syncLevel();
    resetView();
  },
  zoomFar() { zoomFarImmediate(); },
  zoomDefault() { resetView(); },
  setFarParams(isBig, far, farTargetZ) {
    const v = isBig ? VIEWS.farm5 : VIEWS.farm;
    if (far != null) v.far = far;
    if (farTargetZ != null) v.farTarget.z = farTargetZ;
    zoomFarImmediate();
  },
  renderAt(curT) {
    pinnedTime = curT;
    renderStep(0.016, curT);
    return lastStats;
  },
  mysteryBudgets() {
    const out = {};
    for (const c of MYSTERY_CROPS) {
      const gN = buildMysteryCrop(K, c.id, { stage: 3, giant: false });
      const gG = buildMysteryCrop(K, c.id, { stage: 3, giant: true });
      out[c.id] = {
        name: c.name,
        rarity: c.rarity,
        normal: inspectCropBudget(gN),
        giant: inspectCropBudget(gG),
      };
    }
    return out;
  },
  frameStats() { return { ...lastStats, gpu: (function () { try { const gl = renderer.getContext(); const ext = gl && gl.getExtension('WEBGL_debug_renderer_info'); return ext ? gl.getParameter(ext.UNMASKED_RENDERER_WEBGL) : 'unknown'; } catch { return 'unknown'; } })() }; },
};
