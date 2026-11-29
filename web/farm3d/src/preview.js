// 萌宠小农场 3D 卡通画面 · 独立美术预览页（演示数据，不连软件）
// 与 MiYu 内嵌版共用 world.js 及全部资产模块；画面状态由本文件按与软件相同的格式模拟生成。
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createStrokedToon } from './toon.js';
import { makeKit, CAM_AZIMUTH } from './kit.js';
import { createWorld } from './world.js';
import { CROP_BY_ID, FORM_NAMES } from './crops.js';
import { SOILS } from './props.js';

const $ = (s) => document.querySelector(s);
const stage = $('#stage');
const canvas = $('#scene');
const tip = $('#tip');
const quick = $('#quick');

// 两页演示田：覆盖 29 种作物、5 种土地、4 个阶段、枯萎、4 种形态、空地与未解锁
const PAGES = [
  [['corn', 'normal', 3], ['sunflower', 'fertile', 3, 'giant'], ['grape', 'black', 3], ['pumpkin', 'fertile', 3, 'giant'],
    ['tomato', 'normal', 3, 'twin'], ['strawberry', 'fertile', 3], ['starfruit', 'gold', 3, 'rainbow'], ['rose', 'black', 2],
    ['carrot', 'normal', 3], ['bokchoy', 'normal', 1], ['dragonfruit', 'black', 3, 'glow'], ['lavender', 'fertile', 3],
    ['radish', 'normal', 0], ['melon', 'black', 2], [null, 'starlight'], ['cherry', 'fertile', 3, 'withered']],
  [['turnip', 'normal', 3], ['blueberry', 'fertile', 3], ['peach', 'gold', 3, 'giant'], ['fig', 'black', 3],
    ['moonbean', 'fertile', 3, 'glow'], ['starbloom', 'starlight', 3, 'rainbow'], ['mint', 'normal', 3], ['truffle', 'black', 3],
    ['lotus', 'gold', 3], ['kumquat', 'fertile', 3], ['tangyuan', 'fertile', 3, 'twin'], ['zongzi', 'fertile', 3],
    ['moonmelon', 'black', 3], ['pinecone', 'gold', 3, 'giant'], ['lock', 'normal', 30], ['lock', 'normal', 35]],
];
const REGROW = 18;
const P = { page: 0, night: false, weather: 'sunny', visit: false, pet: 'cat', house: 'cottage', prop: 'waterwheel', fence: true, path: true, selected: -1, hover: -1, plots: [], steal: {} };

function loadPage(p) {
  P.page = p;
  P.steal = {};
  P.plots = PAGES[p].map(([crop, soil, a, b], i) => ({ crop, soil, stage: a, form: b && b !== 'withered' ? b : 'normal', withered: b === 'withered', regrowAt: null, base: 60 + ((i * 97) % 900), i }));
}
const fmt = (s) => { s = Math.max(0, Math.ceil(s)); return s >= 60 ? `${Math.floor(s / 60)}m${String(s % 60).padStart(2, '0')}s` : `${s}s`; };
function stageOf(p, t) {
  if (p.regrowAt == null) return p.stage;
  const k = (t - p.regrowAt) / REGROW;
  return k < 0.33 ? 0 : k < 0.66 ? 1 : k < 1 ? 2 : 3;
}

function stateAt(t) {
  const plots = P.plots.map((p, i) => {
    const item = { i, r: Math.floor(i / 4), c: i % 4, soil: p.soil };
    if (p.crop === 'lock') return { ...item, locked: true, lockLv: p.stage };
    if (!p.crop) return item;
    const st = stageOf(p, t);
    const form = p.regrowAt != null ? 'normal' : p.form;
    Object.assign(item, { crop: p.crop, stage: st, form: st === 3 ? form : 'normal', withered: p.withered });
    if (p.withered) item.badge = { kind: 'dead', text: P.visit ? '🥀枯死' : '🥀铲除' };
    else if (st === 3) {
      if (P.visit) {
        const left = 2 - (P.steal[i] || 0);
        item.badge = left > 0 ? { kind: form === 'giant' ? 'dew' : 'steal', text: form === 'giant' ? '采露珠' : '可偷' } : { kind: 'empty_steal', text: '✓已顺满' };
      } else item.badge = { kind: 'harvest', text: '可摘' };
    } else {
      const rem = p.regrowAt != null ? REGROW - (t - p.regrowAt) : p.base - (t % p.base);
      item.badge = P.visit ? { kind: 'water', text: '帮浇' } : { kind: 'timer', text: `💧${fmt(rem)}` };
    }
    return item;
  });
  const mature = plots.filter(p => p.crop && p.stage === 3 && !p.withered && (!P.visit || (P.steal[p.i] || 0) < 2)).length;
  const q = mature ? (P.visit ? { act: 'steal_all', ico: '🖐', label: `一键偷菜(${mature})`, kind: 'steal' } : { act: 'harvest', ico: '⭐', label: `一键收获(${mature})`, kind: 'harvest' }) : null;
  let tipText = '';
  const h = P.hover >= 0 ? P.hover : -1;
  if (h >= 0) {
    const p = plots[h];
    if (p.locked) tipText = `#${h + 1} 未解锁 · 农场 Lv.${p.lockLv} 开放`;
    else if (!p.crop) tipText = `#${h + 1} 空地 · ${SOILS[p.soil].name}`;
    else {
      const spec = CROP_BY_ID[p.crop];
      tipText = [`#${h + 1} ${spec.ico}${spec.name}`, SOILS[p.soil].name, p.withered ? '枯萎' : ['种子', '发芽', '长大', '成熟'][p.stage], p.stage === 3 && p.form !== 'normal' ? FORM_NAMES[p.form] : ''].filter(Boolean).join(' · ');
    }
  }
  return {
    grid: 4, visit: P.visit, plots,
    decor: { house: P.house, prop: P.prop, fence: P.fence, path: P.path },
    sign: P.visit ? '小明农庄' : { bright: '艳阳高照', dew: '甘露降临', drought: '防旱护苗' }[P.weather] || '勤劳致富',
    pet: { species: P.pet, name: '萌宠' }, guardTag: P.visit ? '🐾旺财 抓贼11%' : '',
    night: P.night, weather: P.weather, quick: q, tip: tipText, hover: P.hover, selected: P.selected,
  };
}

// ---------------------------------------------------------------- 渲染器与镜头
const renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true });
const look = createStrokedToon(renderer);
const K = makeKit(look);
const world = createWorld(K);
const FOV = 26;
const ELEV = 30 * Math.PI / 180;
const TARGET = new THREE.Vector3(0, 0.45, 0.2);
const camera = new THREE.PerspectiveCamera(FOV, 1, 0.5, 200);
const controls = new OrbitControls(camera, canvas);
Object.assign(controls, { enablePan: false, enableDamping: true, dampingFactor: 0.09, rotateSpeed: 0.6 });
controls.minPolarAngle = Math.PI / 2 - 54 * Math.PI / 180;
controls.maxPolarAngle = Math.PI / 2 - 13 * Math.PI / 180;
controls.minAzimuthAngle = CAM_AZIMUTH - 1.05;
controls.maxAzimuthAngle = CAM_AZIMUTH + 1.0;
controls.target.copy(TARGET);
let fitDist = 26;
const fit = (a) => { const tv = Math.tan((FOV * Math.PI / 180) / 2); return (6.9 / Math.min(tv, tv * a)) * 0.86; };
function resetView() {
  camera.position.set(TARGET.x + Math.sin(CAM_AZIMUTH) * Math.cos(ELEV) * fitDist, TARGET.y + Math.sin(ELEV) * fitDist, TARGET.z + Math.cos(CAM_AZIMUTH) * Math.cos(ELEV) * fitDist);
  controls.target.copy(TARGET);
  controls.update();
}
let sized = false;
new ResizeObserver(() => {
  const w = Math.max(1, stage.clientWidth), h = Math.max(1, stage.clientHeight);
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  fitDist = fit(camera.aspect);
  controls.minDistance = fitDist * 0.5;
  controls.maxDistance = fitDist * 1.3;
  if (!sized) { resetView(); sized = true; }
}).observe(stage);

// ---------------------------------------------------------------- 交互（模拟软件端逻辑）
let t = 0;
let running = !matchMedia('(prefers-reduced-motion: reduce)').matches;
const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
function pick(ev) {
  const r = canvas.getBoundingClientRect();
  ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const h = ray.intersectObjects(world.hitboxes, false).find(x => x.object.userData.plot >= 0);
  return h ? h.object.userData.plot : -1;
}
function clickPlot(i) {
  const p = P.plots[i];
  P.selected = i;
  if (p.crop === 'lock') return world.fx(t, { i, text: `🔒 农场 Lv.${p.stage} 解锁`, col: '#ADB5BD' });
  if (!p.crop) return world.fx(t, { i, text: P.visit ? '好友空地' : '空地 · 选种子即可播种', col: '#CED4DA' });
  const spec = CROP_BY_ID[p.crop];
  if (p.withered) { if (P.visit) return; p.withered = false; p.regrowAt = t; return world.fx(t, { i, text: '🥀 已铲除', col: '#ADB5BD' }); }
  if (stageOf(p, t) === 3) {
    if (P.visit) {
      if ((P.steal[i] || 0) >= 2) return world.fx(t, { i, text: '这块地你已顺满', col: '#CED4DA' });
      P.steal[i] = (P.steal[i] || 0) + 1;
      return world.fx(t, { i, text: '🕵️ 顺手+1!', col: '#51CF66', burst: true });
    }
    const giant = p.regrowAt == null && p.form === 'giant';
    p.regrowAt = t;
    return world.fx(t, { i, text: `+${giant ? 18 : 6} ${spec.ico}${spec.name}`, col: '#51CF66', burst: true, big: giant });
  }
  world.fx(t, { i, text: P.visit ? '💧帮浇 +5XP' : '💧 浇水加速', col: '#22B8CF', burst: true });
}
let downAt = null;
canvas.addEventListener('pointermove', (ev) => { if (ev.pointerType === 'mouse') { P.hover = pick(ev); world.setHover(P.hover); } canvas.style.cursor = P.hover >= 0 ? 'pointer' : 'grab'; });
canvas.addEventListener('pointerleave', () => { P.hover = -1; world.setHover(-1); });
canvas.addEventListener('pointerdown', (ev) => { downAt = { x: ev.clientX, y: ev.clientY }; });
canvas.addEventListener('pointerup', (ev) => {
  if (!downAt) return;
  const moved = Math.hypot(ev.clientX - downAt.x, ev.clientY - downAt.y);
  downAt = null;
  if (moved > 6 || ev.button !== 0) return;
  const i = pick(ev);
  if (i >= 0) clickPlot(i); else P.selected = -1;
});
quick.addEventListener('click', () => {
  let k = 0;
  P.plots.forEach((p, i) => { if (p.crop && p.crop !== 'lock' && !p.withered && stageOf(p, t) === 3 && !(P.visit && (P.steal[i] || 0) >= 2)) setTimeout(() => clickPlot(i), 120 * k++); });
});

// ---------------------------------------------------------------- 面板
const H = {
  night: v => { P.night = v === '1'; }, weather: v => { P.weather = v; }, visit: v => { P.visit = v === '1'; P.steal = {}; },
  page: v => { loadPage(Number(v)); P.selected = -1; }, house: v => { P.house = v; }, prop: v => { P.prop = v; }, pet: v => { P.pet = v; },
};
document.querySelectorAll('.seg').forEach(seg => seg.addEventListener('click', ev => {
  const b = ev.target.closest('button');
  if (!b) return;
  seg.querySelectorAll('button').forEach(x => x.setAttribute('aria-pressed', x === b ? 'true' : 'false'));
  H[seg.dataset.ctl](b.dataset.v);
}));
document.querySelectorAll('.tog').forEach(b => b.addEventListener('click', () => {
  const on = b.getAttribute('aria-pressed') !== 'true';
  b.setAttribute('aria-pressed', on ? 'true' : 'false');
  P[b.dataset.ctl] = on;
}));
$('#reset').addEventListener('click', resetView);
const playBtn = $('#play');
const syncPlay = () => { playBtn.textContent = running ? '⏸ 暂停动画' : '▶ 继续动画'; };
playBtn.addEventListener('click', () => { running = !running; syncPlay(); });
syncPlay();
const chaseBtn = $('#chase');
chaseBtn.addEventListener('click', () => {
  if (!running) { running = true; syncPlay(); }
  world.chase(t, P.visit ? { sp: P.pet, gname: '旺财', thief: '我', fine: 80, host: false } : { sp: P.pet, gname: '萌宠', thief: '小明', fine: 80, host: true });
});

// ---------------------------------------------------------------- 提示层与主循环
const v3 = new THREE.Vector3();
const badgeEls = new Map();
const popEls = new Map();
const toScreen = (p) => { v3.copy(p).project(camera); return { x: (v3.x * 0.5 + 0.5) * stage.clientWidth, y: (-v3.y * 0.5 + 0.5) * stage.clientHeight, vis: v3.z < 1 }; };
function overlays(state) {
  const seen = new Set();
  for (const b of world.badgeAnchors()) {
    let el = badgeEls.get(b.i);
    if (!el) { el = document.createElement('div'); $('#badges').appendChild(el); badgeEls.set(b.i, el); }
    const s = toScreen(b.pos);
    el.className = `badge k-${b.kind}` + (P.hover === b.i ? ' hot' : '');
    if (el.textContent !== b.text) el.textContent = b.text;
    el.style.transform = `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px) translate(-50%, -100%)`;
    seen.add(b.i);
  }
  for (const [i, el] of badgeEls) if (!seen.has(i)) { el.remove(); badgeEls.delete(i); }
  const seenP = new Set();
  for (const p of world.pops(t)) {
    let el = popEls.get(p.id);
    if (!el) { el = document.createElement('div'); el.className = 'pop' + (p.big ? ' big' : ''); el.textContent = p.text; el.style.color = p.color; $('#pops').appendChild(el); popEls.set(p.id, el); }
    const s = toScreen(p.pos);
    el.style.transform = `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px) translate(-50%, -50%)`;
    el.style.opacity = Math.max(0, Math.min(1, p.alpha)).toFixed(2);
    seenP.add(p.id);
  }
  for (const [id, el] of popEls) if (!seenP.has(id)) { el.remove(); popEls.delete(id); }
  const text = state.tip || (P.visit ? '正在拜访「小明农庄」 · 点成熟作物顺走 1 份 · 点成长中的作物帮浇水' : '点击地块：成熟的收获 · 成长中的浇水 · 枯萎的铲除 · 拖动旋转视角 · 滚轮缩放');
  if (tip.textContent !== text) tip.textContent = text;
  const q = state.quick;
  quick.disabled = !q;
  quick.textContent = q ? `${q.ico} ${q.label}` : '没有可收获的作物';
  chaseBtn.disabled = !!(world.S.chase);
  const sky = world.sky();
  stage.style.setProperty('--sky-a', sky[0]);
  stage.style.setProperty('--sky-b', sky[1]);
  stage.classList.toggle('night', world.night);
}
loadPage(0);
let last = performance.now();
function frame(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  if (running) t += dt;
  if (!document.hidden) {
    controls.update();
    const state = stateAt(t);
    world.apply(state);
    world.update(t, running ? dt : 0, camera, true);
    look.render(world.scene, camera);
    overlays(state);
  }
  requestAnimationFrame(frame);
}
requestAnimationFrame(frame);
window.__farmReady = true;
$('#status').hidden = true;
window.__diorama = { freeze(at) { running = false; t = at; syncPlay(); }, play() { running = true; syncPlay(); }, get t() { return t; }, world, camera };
