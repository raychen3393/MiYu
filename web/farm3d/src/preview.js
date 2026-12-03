// 萌宠小农场 · 风格化升级效果预览工作台
// 支持：完整农场 / 重点特写对比台 / 16格全变异对比台 / 个人展览馆
// 支持画风对比：升级风格化低多边形（stylized） / 原 4.4 低多边形（lowpoly） / 原 4.4 软陶（clay）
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
import { buildIsland } from './island.js';
import { makePath } from './world.js';

const $ = (s) => document.querySelector(s);
const stage = $('#stage');
const canvas = $('#scene');

const HP = new URLSearchParams(location.hash.replace(/^#/, '').replace(/^(low|high)$/, 'q=$1'));
const quality = HP.get('q') === 'low' ? 'low' : 'high';
const style = STYLES.includes(HP.get('style')) ? HP.get('style') : 'clay';
const land = HP.get('land') === 'flat' ? 'flat' : 'island';
const initView = ['farm', 'showcase', 'compare', 'gallery'].includes(HP.get('view')) ? HP.get('view') : 'farm';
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
  renderer = new THREE.WebGLRenderer({ canvas, antialias: quality !== 'low', alpha: false, powerPreference: 'high-performance' });
} catch (e) {
  $('#status').textContent = '这台设备的浏览器无法启用 WebGL，3D 预览无法显示。';
  throw e;
}
// 排查用：网址 # 后面加 &aa=off / smaa / msaa 可以强制指定抗锯齿方式
const look = createPainterlyLook(renderer, { quality, style, aa: HP.get('aa') || 'auto' });
const K = makeKit(look);

// ---------------------------------------------------------------- 主场景（农场 + 16 格对比台）
const scene = new THREE.Scene();
const sky = createSky(scene, K, { high: look.high });
const island = land === 'island' ? buildIsland(K, { high: look.high }) : null;
scene.add(island ? island.group : buildTerrain(K));
scene.add(buildFieldBed(K, 4));
const ambient = createAmbient(K, { high: look.high, inside: island ? island.inside : null });
scene.add(ambient.root);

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

// 甘露日的雨（和软件里同一套时间表）：清晨一场小雨 + 白天一两阵短雨，其余时间作物上闪露珠
let weather = 'sunny';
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
document.querySelectorAll('[data-weather]').forEach(b => {
  b.addEventListener('click', () => {
    weather = b.dataset.weather;
    document.querySelectorAll('[data-weather]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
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
  speed: initHourParam != null ? 0 : 0,
  frozenAt: initHourParam != null ? (Number(initHourParam) || 16.5) : 16.5, // 默认黄金午后暖阳，光影最立体
  simStart: performance.now(),
};

let estate = null;
function rebuildEstate() {
  if (estate) scene.remove(estate);
  reg.nights.length = 0; reg.lights.length = 0; reg.halos.length = 0;
  estate = buildEstate(K, reg, tierOf(P.level), P.decor);
  estate.userData.sign.userData.setText(P.view === 'compare' ? '变异对比台' : '密语农场');
  scene.add(estate);
}

// ---------------------------------------------------------------- 16 块农田
const FARM = [
  ['corn', 'normal', 3], ['sunflower', 'fertile', 3, 'giant', ['rainbow']], ['grape', 'black', 3, 'normal', ['star']], ['pumpkin', 'fertile', 3, 'giant'],
  ['tomato', 'normal', 3, 'normal', ['twin']], ['strawberry', 'fertile', 3, 'normal', ['frost']], ['starfruit', 'gold', 3, 'normal', ['gold']], ['rose', 'black', 2],
  ['carrot', 'normal', 3], ['bokchoy', 'normal', 1], ['dragonfruit', 'black', 3, 'normal', ['lava']], ['lavender', 'fertile', 3],
  ['radish', 'normal', 0], ['melon', 'black', 2], ['peach', 'gold', 3, 'giant', ['gold', 'frost']], ['cherry', 'fertile', 3, 'withered'],
];
const VARIANTS = [
  ['普通', 'normal', []], ['巨型', 'giant', []], ['彩虹', 'normal', ['rainbow']], ['双生', 'normal', ['twin']],
  ['发光', 'normal', ['glow']], ['冰晶', 'normal', ['frost']], ['熔岩', 'normal', ['lava']], ['黄金', 'normal', ['gold']],
  ['星月', 'normal', ['star']], ['巨型+彩虹', 'giant', ['rainbow']], ['巨型+黄金', 'giant', ['gold']], ['巨型+冰晶', 'giant', ['frost']],
  ['巨型+熔岩', 'giant', ['lava']], ['巨型+星月', 'giant', ['star']], ['巨型+黄金+冰晶', 'giant', ['gold', 'frost']], ['巨型+熔岩+星月', 'giant', ['lava', 'star']],
];
const plots = [];
for (let i = 0; i < 16; i++) {
  const g = new THREE.Group();
  g.position.copy(plotCenter(Math.floor(i / 4), i % 4, 4));
  scene.add(g);
  plots.push({ g, mound: null, crop: null, key: '', label: '' });
}
function layoutField() {
  plots.forEach((pl, i) => {
    let crop, soil, stage, size = 'normal', traits = [], withered = false, label = '';
    if (P.view === 'compare') {
      const v = VARIANTS[i];
      crop = P.compareCrop; soil = 'fertile'; stage = 3; size = v[1]; traits = v[2]; label = v[0];
    } else {
      const f = FARM[i];
      crop = f[0]; soil = f[1]; stage = f[2];
      if (f[3] === 'withered') withered = true; else if (f[3]) { size = f[3]; traits = f[4] || []; }
      label = stage === 3 && !withered && (size === 'giant' || traits.length) ? variantName(size, traits) : '';
    }
    const key = `${crop}|${soil}|${stage}|${size}|${traits.join(',')}|${withered}`;
    pl.label = label;
    if (key === pl.key) return;
    pl.key = key;
    if (pl.mound) pl.g.remove(pl.mound);
    if (pl.crop) pl.g.remove(pl.crop);
    pl.mound = buildMound(K, soil, { watered: i % 3 === 0 && stage < 3, fert: i % 5 === 0 && stage < 3 ? 'super' : '' });
    pl.g.add(pl.mound);
    pl.crop = buildCrop(K, CROP_BY_ID[crop], { stage, size, traits, withered, soilTop: SOILS[soil].top });
    pl.crop.position.y = MOUND_TOP;
    pl.g.add(pl.crop);
  });
}

// ---------------------------------------------------------------- 重点特写对比台（普通 vs 巨型 vs 4大新变异 vs 巨型+彩虹）
const showScene = new THREE.Scene();
const showSky = createSky(showScene, K, { high: look.high });
const showStage = new THREE.Group();
showScene.add(showStage);
// 观景浮空生态圆台（低多边形岩石底 + 泥土层 + 草皮 + 石砖步道环 + 围边灌木与小花）
showStage.add(K.mesh(K.cone(4.6, 3.6, 12), K.toon(0x747a8e), 0, -2.35, 0, { r: [Math.PI, 0.2, 0], shadow: false }));
showStage.add(K.mesh(K.cyl(5.2, 4.6, 0.48, 16), K.toon(0x8a5f3e), 0, -0.34, 0));
showStage.add(K.mesh(K.cyl(5.45, 5.2, 0.22, 16), K.toon(0x82c05e), 0, -0.01, 0));
showStage.add(K.mesh(K.tor(5.38, 0.09, 32), K.toon(0xd8d0c2), 0, 0.1, 0, { r: [Math.PI / 2, 0, 0] }));
showStage.add(K.mesh(K.cyl(3.85, 3.85, 0.025, 24), K.toon(0x90cb6c), 0, 0.11, 0, { shadow: false }));
// 观景台周围点缀低多边形灌木、花丛与小石子，消除空旷感
const showFlowerCols = [0xffe066, 0xff9fb8, 0xffffff, 0xc7b4ff];
for (let i = 0; i < 18; i++) {
  const a = (i / 18) * TAU + 0.15;
  const rr = 4.65 + (i % 2) * 0.28;
  const bx = Math.cos(a) * rr;
  const bz = Math.sin(a) * rr;
  if (bz > 2.2) continue; // 前方留空给镜头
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

// ---------------------------------------------------------------- 个人展览馆（16 件精品演示）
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

// ---------------------------------------------------------------- 镜头
const camera = new THREE.PerspectiveCamera(30, 1, 0.3, 450);
const fcam = createFixedCam(camera, canvas);
const VIEWS = {
  farm: { target: new THREE.Vector3(0, 0.35, 0.6), elev: 52, az: CAM_AZIMUTH * 0.8, r: 3.7, near: 0.45, pan: 2.6, far: 1.4, farTarget: new THREE.Vector3(0, 0.35, -0.95) },
  showcase: { target: new THREE.Vector3(-0.2, 0.85, 0.05), elev: 23, az: 0.08, r: 3.35 },
  compare: { target: new THREE.Vector3(0, 0.7, 0.3), elev: 36, az: CAM_AZIMUTH * 0.55, r: 4.2 },
  gallery: { target: new THREE.Vector3(0, 1.05, 0.1), elev: 24, az: 0.22, r: 6.8 },
};
let fit = 22;
function fitFor(view) {
  const v = VIEWS[view];
  const tv = Math.tan((camera.fov * Math.PI / 180) / 2);
  return (v.r / Math.min(tv, tv * camera.aspect)) * 0.9;
}
function resetView() {
  const v = VIEWS[P.view];
  fit = fitFor(P.view);
  // 4.4.4：固定视角，不能旋转；滚轮朝鼠标处放大，放大后可拖动平移，双击空白处复位
  fcam.setView({ target: v.target, elev: v.elev, az: v.az, fitDist: fit, near: v.near ?? 0.45, far: v.far ?? 1, farTarget: v.farTarget, panRadius: v.pan ?? 3 });
}
canvas.addEventListener('dblclick', () => fcam.reset());
let sizedOnce = false;
new ResizeObserver(() => {
  const w = Math.max(1, stage.clientWidth);
  const h = Math.max(1, stage.clientHeight);
  look.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  if (!sizedOnce) { resetView(); sizedOnce = true; } else { fit = fitFor(P.view); fcam.setFit(fit); }
}).observe(stage);

// ---------------------------------------------------------------- 交互控制面板
const lvInput = $('#lv');
const lvOut = $('#lvOut');
const timeInput = $('#time');
lvInput.value = P.level;
function syncLevel() {
  const t = tierOf(P.level);
  lvOut.textContent = `Lv.${P.level} · ${TIERS[t].name}`;
  document.querySelectorAll('[data-tier]').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.tier) === t)));
}
lvInput.addEventListener('input', () => {
  const before = tierOf(P.level);
  P.level = Number(lvInput.value);
  syncLevel();
  if (tierOf(P.level) !== before) rebuildEstate();
});
document.querySelectorAll('[data-tier]').forEach(b => b.addEventListener('click', () => {
  P.level = TIERS[Number(b.dataset.tier)].lv + (Number(b.dataset.tier) === 4 ? 9 : 3);
  lvInput.value = P.level;
  syncLevel();
  rebuildEstate();
}));

function baseHour() { return gameHour(Date.now()); }
function currentHour() {
  if (P.speed === 60) return baseHour();
  const extra = P.speed === 600 ? ((performance.now() - P.simStart) / 1000) * 600 / 3600 : 0;
  return ((P.frozenAt + extra) % 24 + 24) % 24;
}
function markSpeed() { document.querySelectorAll('[data-speed]').forEach(b => b.setAttribute('aria-pressed', String(Number(b.dataset.speed) === P.speed))); }
function setSpeed(v) {
  P.frozenAt = currentHour();
  P.simStart = performance.now();
  P.speed = v;
  markSpeed();
}
function jumpTo(h) {
  if (P.speed === 60) P.speed = 0;
  P.frozenAt = h;
  P.simStart = performance.now();
  markSpeed();
}
document.querySelectorAll('[data-speed]').forEach(b => b.addEventListener('click', () => setSpeed(Number(b.dataset.speed))));
document.querySelectorAll('[data-hour]').forEach(b => b.addEventListener('click', () => jumpTo(Number(b.dataset.hour))));
timeInput.addEventListener('input', () => jumpTo(Number(timeInput.value)));

function syncViewUI() {
  document.querySelectorAll('[data-view]').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.view === P.view)));
  $('#cropRow').hidden = !(P.view === 'compare' || P.view === 'showcase');
  if (P.view === 'showcase') layoutShowcase();
  else if (P.view !== 'gallery') {
    layoutField();
    if (estate) estate.userData.sign.userData.setText(P.view === 'compare' ? '变异对比台' : '密语农场');
  }
}
document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => {
  P.view = b.dataset.view;
  syncViewUI();
  resetView();
}));

const sel = $('#crop');
sel.innerHTML = CROPS.map(c => `<option value="${c.id}">${c.ico} ${c.name}</option>`).join('');
sel.value = P.compareCrop;
sel.addEventListener('change', () => {
  P.compareCrop = sel.value;
  if (P.view === 'showcase') layoutShowcase();
  else layoutField();
});

document.querySelectorAll('[data-decor]').forEach(b => b.addEventListener('click', () => {
  const k = b.dataset.decor;
  P.decor[k] = !P.decor[k];
  b.setAttribute('aria-pressed', String(P.decor[k]));
  rebuildEstate();
}));
document.querySelectorAll('[data-q]').forEach(b => {
  b.setAttribute('aria-pressed', String(b.dataset.q === quality));
  b.addEventListener('click', () => { if (b.dataset.q !== quality) switchTo('q', b.dataset.q); });
});
document.querySelectorAll('[data-style]').forEach(b => {
  b.setAttribute('aria-pressed', String(b.dataset.style === style));
  b.addEventListener('click', () => { if (b.dataset.style !== style) switchTo('style', b.dataset.style); });
});
document.querySelectorAll('[data-land]').forEach(b => {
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
  let src;
  if (P.view === 'gallery') {
    src = gallery.labelAnchors();
  } else if (P.view === 'showcase') {
    src = showSlots.map(s => ({ text: s.it.label, pos: new THREE.Vector3(s.it.x, s.topY + 0.14, s.it.z) }));
  } else {
    src = plots.filter(pl => pl.label).map(pl => ({ text: pl.label, pos: pl.g.position.clone().setY(pl.label.startsWith('巨型') ? 2.15 : 1.05) }));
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
      const hit = placed.find(p => Math.abs(p.x - it.x) < (p.w + it.w) / 2 + 4 && Math.abs(p.y - it.y) < 22);
      if (!hit) break;
      it.y = hit.y - 23;
    }
    placed.push(it);
    it.el.style.transform = `translate(${it.x.toFixed(1)}px, ${it.y.toFixed(1)}px) translate(-50%, -100%)`;
  }
}

// ---------------------------------------------------------------- 主循环
rebuildEstate();
layoutField();
layoutShowcase();
syncLevel();
markSpeed();
syncViewUI();

let t = 0;
let last = performance.now();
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

const STYLE_TITLE = { stylized: '4.4.3 风格化低多边形', lowpoly: '低多边形', clay: '软陶（4.4.4 默认）' };

function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
  last = now;
  t += dt;
  if (!document.hidden) {
    fcam.update(dt);
    const h = currentHour();
    const hh = Math.floor(h);
    const mm = Math.floor((h - hh) * 60);
    $('#clock').textContent = `游戏时间 ${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')} · ${phaseName(h)} · ${STYLE_TITLE[style]} · 抗锯齿 ${look.aaMode || "…"}`;
    if (document.activeElement !== timeInput) timeInput.value = h.toFixed(2);

    if (P.view === 'gallery') {
      look.renderer.toneMappingExposure = 1.02;
      look.setGrade({ bloomStrength: 0.42, vignette: 0.32, warm: [1.05, 1.0, 0.93], cool: [0.95, 0.97, 1.04] });
      look.setTilt(0);
      safe('gallery', () => gallery.update(t, camera));
      safe('render', () => look.render(gallery.scene, camera, t));
      safe('labels', syncLabels);
    } else if (P.view === 'showcase') {
      look.setTilt(0);
      safe('showSky', () => showSky.update(h, t, look));
      safe('showcase', () => showSlots.forEach((s, i) => s.crop && animateCrop(s.crop, t, i * 1.15, camera)));
      safe('render', () => look.render(showScene, camera, t));
      safe('labels', syncLabels);
    } else {
      look.setTilt();
      const S = safe('sky', () => sky.update(h, t, look));
      if (island) safe('island', () => island.update(t, S));
      safe('ambient', () => ambient.update(t, S));
      safe('rain', () => updateRain(t, h));
      safe('estate', () => {
        if (estate.userData.anim) estate.userData.anim(t);
        for (const b of estate.userData.billboards || []) b.quaternion.copy(camera.quaternion);
      });
      safe('crops', () => plots.forEach((pl, i) => pl.crop && animateCrop(pl.crop, t, i * 1.37, camera)));
      safe('pet', () => {
        const lt = t % patrolT;
        const walking = lt < patrol.length / patrol.speed;
        const smp = patrol.sample(Math.min(lt, patrol.length / patrol.speed));
        pet.position.set(smp.pos.x, 0, smp.pos.z);
        pet.rotation.y = walking ? smp.heading : Math.atan2(Math.sin(CAM_AZIMUTH), Math.cos(CAM_AZIMUTH)) - 0.4;
        animatePet(pet, t, { phase: smp.dist * (TAU / 0.34), move: walking ? 1 : 0, sit: walking ? 0 : 1, seed: 1.3 });
      });
      safe('render', () => look.render(scene, camera, t));
      safe('labels', syncLabels);
    }
    $('#stageTitle').textContent =
      P.view === 'gallery' ? '个人展览馆 · 24 展位升级版（演示 16 件）' :
      P.view === 'showcase' ? `重点特写对比台 · ${CROP_BY_ID[P.compareCrop].name}` :
      P.view === 'compare' ? `16 格全变异对比台 · ${CROP_BY_ID[P.compareCrop].name}` :
      `Lv.${P.level} ${TIERS[tierOf(P.level)].name}`;
  }
}
requestAnimationFrame(frame);
window.__farmReady = true;
$('#status').hidden = true;
window.__diorama = {
  scene, showScene, gallery, camera, look, P, sky, showSky,
  setHour: jumpTo,
  setView(v) { P.view = v; syncViewUI(); resetView(); },
  setLevel(lv) { P.level = lv; lvInput.value = lv; syncLevel(); rebuildEstate(); },
};
