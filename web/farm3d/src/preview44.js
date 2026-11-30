// 萌宠小农场 4.4 效果预览：Low Poly + Painterly + 昼夜循环 + 等级庄园 + 巨型 / 多重变异 + 展览馆
// 演示数据，不连软件；确认效果后再接入 MiYu。
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createPainterlyLook } from './look-painterly.js';
import { makeKit, CAM_AZIMUTH, TAU } from './kit.js';
import { createSky, gameHour, phaseName } from './sky.js';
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
// 预览参数放在网址 # 后面（切换后刷新页面重建场景）：q=high|low  style=clay|paint|lowpoly  land=island|flat
const HP = new URLSearchParams(location.hash.replace(/^#/, '').replace(/^(low|high)$/, 'q=$1'));
const quality = HP.get('q') === 'low' ? 'low' : 'high';
const style = ['clay', 'paint', 'lowpoly'].includes(HP.get('style')) ? HP.get('style') : 'clay';
const land = HP.get('land') === 'flat' ? 'flat' : 'island';
function switchTo(k, v) {
  if (HP.get(k) === v) return;
  HP.set(k, v);
  if (!HP.get('style')) HP.set('style', style);
  if (!HP.get('land')) HP.set('land', land);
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
const look = createPainterlyLook(renderer, { quality, style });
const K = makeKit(look);

// ---------------------------------------------------------------- 农场场景
const scene = new THREE.Scene();
const sky = createSky(scene, K, { high: look.high });
const island = land === 'island' ? buildIsland(K, { high: look.high }) : null;
scene.add(island ? island.group : buildTerrain(K));
scene.add(buildFieldBed(K, 4));
const ambient = createAmbient(K, { high: look.high, inside: island ? island.inside : null });
scene.add(ambient.root);

const reg = { nights: [], lights: [], halos: [] };
reg.night = (m, d, n) => reg.nights.push({ m, d, n });
reg.light = (l, d, n) => reg.lights.push({ l, d, n });
reg.haloNight = (h, d, n) => reg.halos.push({ h, d, n });
sky.onLamp((k) => {
  for (const { m, d, n } of reg.nights) m.emissiveIntensity = d + (n - d) * k;
  for (const { l, d, n } of reg.lights) l.intensity = d + (n - d) * k;
  for (const { h, d, n } of reg.halos) h.material.opacity = d + (n - d) * k;
});

const P = { level: 24, view: 'farm', compareCrop: 'pumpkin', decor: { fountain: false, gold_mill: true, star_house: false, waterwheel: true, scarecrow: false }, speed: 60, frozenAt: 12, simStart: 0 };
let estate = null;
function rebuildEstate() {
  if (estate) scene.remove(estate);
  reg.nights.length = 0; reg.lights.length = 0; reg.halos.length = 0;
  estate = buildEstate(K, reg, tierOf(P.level), P.decor);
  estate.userData.sign.userData.setText(P.view === 'compare' ? '变异对比台' : '勤劳致富');
  scene.add(estate);
}

// ---------------------------------------------------------------- 农田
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

// ---------------------------------------------------------------- 看家萌宠（巡逻）
const pet = buildPet(K, 'shiba');
scene.add(pet);
const patrol = makePath([[3.4, -0.3], [2.95, 0.6], [2.95, 2.9], [1.0, 3.15], [-0.6, 3.15], [1.0, 3.15], [2.95, 2.9], [2.95, 0.6], [3.4, -0.3]], 0.55, 0);
const patrolT = patrol.length / patrol.speed + 8;

// ---------------------------------------------------------------- 展览馆
const gallery = createGallery(K);
gallery.setExhibits([
  { crop: 'pumpkin', size: 'giant', traits: [] }, { crop: 'sunflower', size: 'giant', traits: ['rainbow'] },
  { crop: 'corn', size: 'normal', traits: ['gold'] }, { crop: 'strawberry', size: 'normal', traits: ['frost'] },
  { crop: 'dragonfruit', size: 'normal', traits: ['lava'] }, { crop: 'grape', size: 'normal', traits: ['star'] },
  { crop: 'peach', size: 'giant', traits: ['gold', 'frost'] }, { crop: 'tomato', size: 'normal', traits: ['twin'] },
  { crop: 'moonbean', size: 'normal', traits: ['glow'] }, { crop: 'starbloom', size: 'giant', traits: ['star'] },
  { crop: 'kumquat', size: 'normal', traits: ['lava', 'gold'] }, { crop: 'tangyuan', size: 'normal', traits: ['rainbow', 'twin'] },
  { crop: 'melon', size: 'giant', traits: ['frost'] }, { crop: 'pinecone', size: 'giant', traits: [] },
], '小晨');

// ---------------------------------------------------------------- 镜头
const camera = new THREE.PerspectiveCamera(30, 1, 0.3, 400);
const controls = new OrbitControls(camera, canvas);
Object.assign(controls, { enablePan: false, enableDamping: true, dampingFactor: 0.08, rotateSpeed: 0.55 });
const VIEWS = {
  farm: { target: new THREE.Vector3(0, 0.35, 0.35), elev: 44, az: CAM_AZIMUTH * 0.8, r: 3.7 },   // 近景俯视：田地占画面大半，方便种菜
  compare: { target: new THREE.Vector3(0, 0.7, 0.3), elev: 36, az: CAM_AZIMUTH * 0.55, r: 4.2 },
  gallery: { target: new THREE.Vector3(0, 1.0, 0.1), elev: 24, az: 0.22, r: 6.6 },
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
  const e = v.elev * Math.PI / 180;
  camera.position.set(v.target.x + Math.sin(v.az) * Math.cos(e) * fit, v.target.y + Math.sin(e) * fit, v.target.z + Math.cos(v.az) * Math.cos(e) * fit);
  controls.target.copy(v.target);
  const farmish = P.view !== 'gallery';
  controls.minDistance = fit * 0.5;
  controls.maxDistance = fit * (farmish ? 1.3 : 1.5);          // 不能拉得太远
  controls.minPolarAngle = 0.35;
  controls.maxPolarAngle = farmish ? 1.1 : Math.PI / 2 - 0.08;  // 农场不许压到地平线

  controls.minAzimuthAngle = P.view === 'gallery' ? -0.9 : -Infinity;
  controls.maxAzimuthAngle = P.view === 'gallery' ? 0.9 : Infinity;
  controls.update();
}
new ResizeObserver(() => {
  const w = Math.max(1, stage.clientWidth);
  const h = Math.max(1, stage.clientHeight);
  look.setSize(w, h);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  resetView();
}).observe(stage);

// ---------------------------------------------------------------- 面板
const lvInput = $('#lv');
const lvOut = $('#lvOut');
const timeInput = $('#time');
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
// 时间：实时 = 与局域网同步的游戏时间（60 倍速）；暂停 = 停在某个时刻；快进 = 从当前时刻起 600 倍速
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
document.querySelectorAll('[data-view]').forEach(b => b.addEventListener('click', () => {
  P.view = b.dataset.view;
  document.querySelectorAll('[data-view]').forEach(x => x.setAttribute('aria-pressed', String(x === b)));
  $('#cropRow').hidden = P.view !== 'compare';
  if (P.view !== 'gallery') { layoutField(); estate.userData.sign.userData.setText(P.view === 'compare' ? '变异对比台' : '勤劳致富'); }
  resetView();
}));
const sel = $('#crop');
sel.innerHTML = CROPS.map(c => `<option value="${c.id}">${c.ico} ${c.name}</option>`).join('');
sel.value = P.compareCrop;
sel.addEventListener('change', () => { P.compareCrop = sel.value; layoutField(); });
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

// ---------------------------------------------------------------- 标签
const labelLayer = $('#labels');
const labelEls = [];
const v3 = new THREE.Vector3();
function syncLabels() {
  const W = stage.clientWidth;
  const H = stage.clientHeight;
  // 农场 / 对比台：田里作物的标签；展览馆：展品的标签（之前展览馆里残留的是农场标签，所以缩放后对不上）
  const src = P.view === 'gallery'
    ? gallery.labelAnchors()
    : plots.filter(pl => pl.label).map(pl => ({ text: pl.label, pos: pl.g.position.clone().setY(pl.label.startsWith('巨型') ? 2.15 : 1.05) }));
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
  // 标签互相避让：从上往下排，和已放好的标签重叠就往上挪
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
syncLevel();
markSpeed();
let t = 0;
let last = performance.now();
// 出错时不再整屏空白：每个子系统单独兜底，第一条错误显示在画面左下角，方便截图排查
const errSeen = new Set();
function showErr(where, e) {
  const msg = `${where}: ${e && e.message ? e.message : e}`;
  if (errSeen.has(msg)) return;
  errSeen.add(msg);
  console.error('[farm44]', where, e);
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

function frame(now) {
  requestAnimationFrame(frame);
  const dt = Math.max(0, Math.min(0.05, (now - last) / 1000));
  last = now;
  t += dt;
  if (!document.hidden) {
    controls.update();
    const h = currentHour();
    const hh = Math.floor(h);
    const mm = Math.floor((h - hh) * 60);
    $('#clock').textContent = `游戏时间 ${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')} · ${phaseName(h)}`;
    if (document.activeElement !== timeInput) timeInput.value = h.toFixed(2);
    if (P.view === 'gallery') {
      look.renderer.toneMappingExposure = 1.0;
      look.setGrade({ bloomStrength: 0.45, vignette: 0.36 });
      look.setTilt(0);
      safe('gallery', () => gallery.update(t, camera));
      safe('render', () => look.render(gallery.scene, camera, t));
      safe('labels', syncLabels);
    } else {
      look.setTilt();
      const S = safe('sky', () => sky.update(h, t, look));
      if (island) safe('island', () => island.update(t, S));
      safe('ambient', () => ambient.update(t, S));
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
    $('#stageTitle').textContent = P.view === 'gallery' ? '个人展览馆 · 24 个展位（演示 14 件）' : P.view === 'compare' ? `变异对比台 · ${CROP_BY_ID[P.compareCrop].name}` : `Lv.${P.level} ${TIERS[tierOf(P.level)].name}`;
  }
}
requestAnimationFrame(frame);
window.__farmReady = true;
$('#status').hidden = true;
window.__diorama = { scene, camera, look, P, sky, setHour: jumpTo };
