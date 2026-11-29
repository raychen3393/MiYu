// 萌宠小农场 3D 卡通画面 · 密语 MiYu 内嵌入口（由 build.mjs 打包为 assets/farm3d/farm3d.bundle.js）
// 通信：Python → 网页调用 window.MIYU3D.*；网页 → Python 只通过 console 白名单消息（MIYU3D: + JSON），
// Python 端逐条校验，网页不能打开任何新通道。
// 功耗：有交互或动画时 30 FPS；8 秒无操作且萌宠回到休息位后降到 1 FPS；隐藏 / 老板键时完全停止。
import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { createStrokedToon } from './toon.js';
import { makeKit, CAM_AZIMUTH } from './kit.js';
import { createWorld } from './world.js';

const PREFIX = 'MIYU3D:';
const send = (msg) => { try { console.log(PREFIX + JSON.stringify(msg)); } catch (e) { /* 忽略 */ } };
const $ = (id) => document.getElementById(id);

const stage = $('stage');
const canvas = $('scene');
const badgeLayer = $('badges');
const popLayer = $('pops');
const tip = $('tip');
const quick = $('quick');
const guardTag = $('guard');

window.addEventListener('error', (ev) => send({ t: 'error', msg: String(ev.message || ev.error || 'error') }));

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'default' });
} catch (e) {
  send({ t: 'error', msg: 'WebGL 不可用：' + (e && e.message ? e.message : e) });
  throw e;
}
canvas.addEventListener('webglcontextlost', (ev) => { ev.preventDefault(); send({ t: 'lost' }); });

const look = createStrokedToon(renderer, { maxDpr: 1.5 });
const K = makeKit(look);
const world = createWorld(K);

// ---------------------------------------------------------------- 镜头：长焦三分之四视角 + 限定角度环绕
const FOV = 26;
const ELEV = 30 * Math.PI / 180;
const TARGET = new THREE.Vector3(0, 0.45, 0.2);
const camera = new THREE.PerspectiveCamera(FOV, 680 / 436, 0.5, 200);

// Ctrl+滚轮交给软件做「同比例缩放窗口」，并屏蔽浏览器自身的页面缩放；必须先于 OrbitControls 注册
canvas.addEventListener('wheel', (ev) => {
  if (ev.ctrlKey) {
    ev.preventDefault();
    ev.stopImmediatePropagation();
    send({ t: 'wheel', d: ev.deltaY < 0 ? 1 : -1 });
  }
  poke();
}, { passive: false, capture: true });
window.addEventListener('wheel', (ev) => { if (ev.ctrlKey) ev.preventDefault(); }, { passive: false });
window.addEventListener('keydown', (ev) => {
  if ((ev.ctrlKey || ev.metaKey) && ['+', '-', '=', '0'].includes(ev.key)) ev.preventDefault();
});
window.addEventListener('contextmenu', (ev) => ev.preventDefault());
window.addEventListener('dragstart', (ev) => ev.preventDefault());

const controls = new OrbitControls(camera, canvas);
controls.enablePan = false;
controls.enableDamping = true;
controls.dampingFactor = 0.12;
controls.rotateSpeed = 0.55;
controls.minPolarAngle = Math.PI / 2 - 54 * Math.PI / 180;
controls.maxPolarAngle = Math.PI / 2 - 14 * Math.PI / 180;
controls.minAzimuthAngle = CAM_AZIMUTH - 0.9;
controls.maxAzimuthAngle = CAM_AZIMUTH + 0.85;
controls.target.copy(TARGET);
controls.addEventListener('change', () => poke());

let fitDist = 24;
function computeFit(aspect) {
  const tanV = Math.tan((FOV * Math.PI / 180) / 2);
  return (6.6 / Math.min(tanV, tanV * aspect)) * 0.86;
}
function resetView() {
  const d = fitDist;
  camera.position.set(
    TARGET.x + Math.sin(CAM_AZIMUTH) * Math.cos(ELEV) * d,
    TARGET.y + Math.sin(ELEV) * d,
    TARGET.z + Math.cos(CAM_AZIMUTH) * Math.cos(ELEV) * d,
  );
  controls.target.copy(TARGET);
  controls.update();
  poke();
}
$('reset').addEventListener('click', resetView);

let sized = false;
function resize() {
  const w = Math.max(1, stage.clientWidth);
  const h = Math.max(1, stage.clientHeight);
  document.documentElement.style.fontSize = `${(16 * w / 680).toFixed(2)}px`;   // 提示层随同比例缩放
  renderer.setSize(w, h, false);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const prev = fitDist;
  fitDist = computeFit(camera.aspect);
  controls.minDistance = fitDist * 0.62;
  controls.maxDistance = fitDist * 1.2;
  if (!sized) { resetView(); sized = true; } else if (Math.abs(prev - fitDist) > 0.01) {
    const dir = camera.position.clone().sub(controls.target);
    dir.setLength(dir.length() * (fitDist / prev));
    camera.position.copy(controls.target).add(dir);
  }
  poke();
}
new ResizeObserver(resize).observe(stage);

// ---------------------------------------------------------------- 时钟与功耗模式
let t = 0;
let lastNow = performance.now();
let paused = false;
let lastPoke = performance.now();
let timer = 0;
let raf = 0;
function poke() {
  lastPoke = performance.now();
  if (!paused && !raf) { clearTimeout(timer); timer = 0; raf = requestAnimationFrame(frame); }
}
function isActive(now) {
  return now - lastPoke < 8000 || world.busy(t) || !world.petRest;
}

// ---------------------------------------------------------------- 拾取
const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
let downAt = null;
let hover = -1;
function pick(ev) {
  const r = canvas.getBoundingClientRect();
  ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const hits = ray.intersectObjects(world.hitboxes, false);
  for (const h of hits) {
    if (h.object.parent && h.object.parent.visible && h.object.userData.plot >= 0) return h.object.userData.plot;
  }
  return -1;
}
function setHover(i) {
  if (i === hover) return;
  hover = i;
  world.setHover(i);
  send({ t: 'hover', i });
}
canvas.addEventListener('pointermove', (ev) => {
  setHover(pick(ev));
  canvas.style.cursor = hover >= 0 ? 'pointer' : 'grab';
  poke();
});
canvas.addEventListener('pointerleave', () => setHover(-1));
canvas.addEventListener('pointerdown', (ev) => { downAt = { x: ev.clientX, y: ev.clientY }; poke(); });
canvas.addEventListener('pointerup', (ev) => {
  if (!downAt) return;
  const moved = Math.hypot(ev.clientX - downAt.x, ev.clientY - downAt.y);
  downAt = null;
  if (moved > 6 || ev.button !== 0) return;
  const i = pick(ev);
  if (i >= 0) send({ t: 'click', i });
});
quick.addEventListener('click', () => {
  const act = quick.dataset.act || '';
  if (act && !quick.disabled) send({ t: 'quick', act });
});

// ---------------------------------------------------------------- HTML 提示层
const v3 = new THREE.Vector3();
function toScreen(p) {
  v3.copy(p).project(camera);
  return { x: (v3.x * 0.5 + 0.5) * stage.clientWidth, y: (-v3.y * 0.5 + 0.5) * stage.clientHeight, vis: v3.z < 1 };
}
const badgeEls = new Map();
const popEls = new Map();
function syncOverlays() {
  const seen = new Set();
  for (const b of world.badgeAnchors()) {
    let el = badgeEls.get(b.i);
    if (!el) { el = document.createElement('div'); badgeLayer.appendChild(el); badgeEls.set(b.i, el); }
    const s = toScreen(b.pos);
    const cls = `badge k-${b.kind.replace(/[^a-z_]/g, '')}` + (hover === b.i ? ' hot' : '');
    if (el.className !== cls) el.className = cls;
    if (el.textContent !== b.text) el.textContent = b.text;
    el.style.transform = `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px) translate(-50%, -100%)`;
    el.style.display = s.vis ? '' : 'none';
    seen.add(b.i);
  }
  for (const [i, el] of badgeEls) if (!seen.has(i)) { el.remove(); badgeEls.delete(i); }

  const seenP = new Set();
  for (const p of world.pops(t)) {
    let el = popEls.get(p.id);
    if (!el) {
      el = document.createElement('div');
      el.className = 'pop' + (p.big ? ' big' : '');
      el.textContent = p.text;
      el.style.color = /^#[0-9a-fA-F]{3,8}$/.test(p.color) ? p.color : '#ffd43b';
      popLayer.appendChild(el);
      popEls.set(p.id, el);
    }
    const s = toScreen(p.pos);
    el.style.transform = `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px) translate(-50%, -50%)`;
    el.style.opacity = Math.max(0, Math.min(1, p.alpha)).toFixed(2);
    seenP.add(p.id);
  }
  for (const [id, el] of popEls) if (!seenP.has(id)) { el.remove(); popEls.delete(id); }

  if (guardTag.textContent) {
    const s = toScreen(world.petHousePos.clone().setY(1.25));
    guardTag.style.transform = `translate(${s.x.toFixed(1)}px, ${s.y.toFixed(1)}px) translate(-50%, -100%)`;
  }
}

function applyChrome(state) {
  const sky = world.sky();
  stage.style.setProperty('--sky-a', sky[0]);
  stage.style.setProperty('--sky-b', sky[1]);
  stage.classList.toggle('night', world.night);
  const tipText = String(state.tip || '');
  if (tip.textContent !== tipText) tip.textContent = tipText;
  tip.hidden = !tipText;
  const q = state.quick;
  if (q && q.label) {
    quick.hidden = false;
    const label = `${q.ico || ''} ${q.label}`.trim();
    if (quick.textContent !== label) quick.textContent = label;
    quick.dataset.act = q.act || '';
    quick.disabled = !!q.disabled;
    quick.className = `k-${String(q.kind || '').replace(/[^a-z]/g, '')}`;
  } else {
    quick.hidden = true;
    quick.dataset.act = '';
  }
  const g = String(state.guardTag || '');
  if (guardTag.textContent !== g) guardTag.textContent = g;
  guardTag.hidden = !g;
}

// ---------------------------------------------------------------- 主循环
function renderOnce(now) {
  const dt = Math.min(0.05, Math.max(0, (now - lastNow) / 1000));
  lastNow = now;
  t += dt;
  const active = isActive(now);
  controls.update();
  world.update(t, dt, camera, active);
  look.render(scene(), camera);
  syncOverlays();
  return active;
}
const scene = () => world.scene;
let lastFrame = 0;
function frame(now) {
  raf = 0;
  if (paused) return;
  if (now - lastFrame < 31) { raf = requestAnimationFrame(frame); return; }   // 上限 30 FPS
  lastFrame = now;
  const active = renderOnce(now);
  if (active) raf = requestAnimationFrame(frame);
  else timer = setTimeout(() => { timer = 0; frame(performance.now()); }, 1000);
}

// ---------------------------------------------------------------- 软件调用接口
let readySent = false;
window.MIYU3D = {
  apply(state) {
    if (!state || typeof state !== 'object') return;
    world.apply(state);
    applyChrome(state);
    if (!paused && !raf && !timer) frame(performance.now());
    if (!readySent) {
      readySent = true;
      renderOnce(performance.now());
      send({ t: 'ready', webgl: true });
    }
  },
  fx(e) { world.fx(t, e || {}); poke(); },
  chase(e) { world.chase(t, e || {}); poke(); },
  setMode(mode) {
    if (mode === 'paused') {
      paused = true;
      cancelAnimationFrame(raf); raf = 0;
      clearTimeout(timer); timer = 0;
    } else {
      const was = paused;
      paused = false;
      lastNow = performance.now();
      if (was || (!raf && !timer)) poke();
    }
  },
  resetView,
};

resize();
