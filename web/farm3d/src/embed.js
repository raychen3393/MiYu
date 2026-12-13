// 萌宠小农场 3D 卡通画面 · 密语 MiYu 内嵌入口（由 build.mjs 打包为 assets/farm3d/farm3d.bundle.js）
// 通信：Python → 网页调用 window.MIYU3D.*；网页 → Python 只通过 console 白名单消息（MIYU3D: + JSON），
// Python 端逐条校验，网页不能打开任何新通道。
// 功耗：有交互或动画时 30 FPS；8 秒无操作且萌宠回到休息位后降到 1 FPS；隐藏 / 老板键时完全停止。
// 4.4.4 画风：软陶微缩手办（圆润、哑光、移轴微距、多重采样抗锯齿）+ 柔和环境反射 + 浮空生态岛屿 + 游戏内昼夜（1 游戏日 = 现实 24 分钟，局域网天色一致）。
import * as THREE from 'three';
import { createFixedCam } from './fixedcam.js';
import { createPainterlyLook } from './look-painterly.js';
import { makeKit, CAM_AZIMUTH } from './kit.js';
import { createWorld } from './world.js';
import { layoutBadges } from './badges.js';
import { variantName } from './crops.js';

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
const revealGlow = $('revealGlow');
const revealToast = $('revealToast');

window.addEventListener('error', (ev) => send({ t: 'error', msg: String(ev.message || ev.error || 'error') }));

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: true, powerPreference: 'default' });
} catch (e) {
  send({ t: 'error', msg: 'WebGL 不可用：' + (e && e.message ? e.message : e) });
  throw e;
}
canvas.addEventListener('webglcontextlost', (ev) => { ev.preventDefault(); send({ t: 'lost' }); });

const Q = new URLSearchParams(location.search);
const aaParam = Q.get('aa');
const aa = (aaParam === 'smaa' || aaParam === 'off') ? aaParam : 'auto';
// 4.6.4：画质档位（?q=high|medium|low，缺省高）与移轴开关（?tilt=0 关闭，缺省开），由 Python 端 fun 设置透传
const qParam = Q.get('q');
const quality = (qParam === 'medium' || qParam === 'low') ? qParam : 'high';
const tiltOn = Q.get('tilt') !== '0';

function detectGpuName(r) {
  try {
    const gl = r.getContext();
    const ext = gl && gl.getExtension('WEBGL_debug_renderer_info');
    if (ext) {
      const name = gl.getParameter(ext.UNMASKED_RENDERER_WEBGL);
      if (name && String(name).trim()) return String(name).trim().slice(0, 180);
    }
  } catch (e) { /* 忽略 */ }
  return '未知';
}

const gpuName = detectGpuName(renderer);
const look = createPainterlyLook(renderer, { quality, style: 'clay', maxDpr: 1.5, aa, tilt: tiltOn });
const K = makeKit(look);
const world = createWorld(K, look, { high: quality !== 'low', shadowRes: quality === 'high' ? 2048 : 1024 });
const galBtn = $('galBtn');
const editBtn = $('editBtn');
const editBanner = $('editBanner');
const editToast = $('editToast');
const editSel = $('editSel');
const editRotL = $('editRotL');
const editRotR = $('editRotR');
const editReset = $('editReset');
const editCancel = $('editCancel');
const editDone = $('editDone');
const labelLayer = $('labels');

// ---------------------------------------------------------------- 镜头：固定视角（4.4.4）
// 不能旋转；角度固定成种菜最顺手的 52° 斜俯视（作物互相遮挡少、地块看得清，房子风车仍有立体感）。
// 滚轮朝鼠标所指处放大（最近约 2.2 倍）或拉远（最远 1.4 倍，看到整栋房子），放大后按住拖动平移（拖不出浮岛），双击空白处或 ⟲ 复位。
const FOV = 30;
const VIEWS = {
  farm: { target: new THREE.Vector3(0, 0.35, 0.6), elev: 52, az: CAM_AZIMUTH * 0.8, r: 3.7, near: 0.45, pan: 5.8,
    panBox: { cx: 0, cz: 0.3, rx: 6.2, rzBack: 5.0, rzFront: 5.8, p: 5 },
    far: 1.72, farTarget: new THREE.Vector3(0, 0.35, -0.25) },   // 4.5.4/4.5.5：最远看整岛，拉近按浮岛轮廓平移可直达四角
  farm5: { target: new THREE.Vector3(0, 0.35, 0.52), elev: 52, az: CAM_AZIMUTH * 0.8, r: 4.45, near: 0.45, pan: 7.4,
    panBox: { cx: 0, cz: 0.3, rx: 7.8, rzBack: 6.4, rzFront: 7.0, p: 5 },
    far: 1.88, farTarget: new THREE.Vector3(0, 0.35, -0.18) },   // 5×5 大浮岛扩建视角（4.5.4/4.5.5）
  gallery: { target: new THREE.Vector3(0, 1.0, 0.1), elev: 24, az: 0.22, r: 6.6, near: 0.5, pan: 3.0 },
};
let view = 'farm';
let curFarmGrid = 4;
let TARGET = VIEWS.farm.target.clone();
const camera = new THREE.PerspectiveCamera(FOV, 680 / 436, 0.3, 400);

// Ctrl+滚轮交给软件做「同比例缩放窗口」；装修模式拖动摆件时滚轮每次旋转 15°（先于镜头监听注册）
canvas.addEventListener('wheel', (ev) => {
  if (ev.ctrlKey) {
    ev.preventDefault();
    ev.stopImmediatePropagation();
    send({ t: 'wheel', d: ev.deltaY < 0 ? 1 : -1 });
  } else if (world.editMode && draggingDecor) {
    ev.preventDefault();
    ev.stopImmediatePropagation();
    rotateActiveDecor(ev.deltaY < 0 ? 15 : -15);
  }
  poke();
}, { passive: false, capture: true });
window.addEventListener('wheel', (ev) => { if (ev.ctrlKey) ev.preventDefault(); }, { passive: false });
window.addEventListener('keydown', (ev) => {
  if ((ev.ctrlKey || ev.metaKey) && ['+', '-', '=', '0'].includes(ev.key)) ev.preventDefault();
});
window.addEventListener('contextmenu', (ev) => ev.preventDefault());
window.addEventListener('dragstart', (ev) => ev.preventDefault());

const fcam = createFixedCam(camera, canvas, { onChange: () => poke() });

let fitDist = 12;
function activeViewSpec() {
  return (view === 'farm' && world.grid >= 5) ? VIEWS.farm5 : VIEWS[view];
}
function computeFit(aspect) {
  const tanV = Math.tan((FOV * Math.PI / 180) / 2);
  return (activeViewSpec().r / Math.min(tanV, tanV * aspect)) * 0.9;
}
function resetView() {
  const v = activeViewSpec();
  TARGET = v.target.clone();
  fcam.setView({ target: TARGET, elev: v.elev, az: v.az, fitDist, near: v.near, far: v.far, farTarget: v.farTarget, panRadius: v.pan, panBox: v.panBox });
  poke();
}
function setView(v) {
  if (v === view || !VIEWS[v]) return;
  if (world.editMode) exitEditMode(false);
  view = v;
  world.closeHolo();                    // 切到展览馆 / 回农场时收起全息投影（resetView 会顺带取消镜头聚焦）
  fitDist = computeFit(camera.aspect);
  if (view === 'gallery') world.gallery();
  galBtn.textContent = view === 'gallery' ? '🌾 回农场' : '🏛️ 展览馆';
  stage.classList.toggle('gal', view === 'gallery');
  if (view === 'gallery') setHover(-1);
  if (lastState) applyChrome(lastState);
  resetView();
}
let lastState = null;
galBtn.addEventListener('click', () => setView(view === 'gallery' ? 'farm' : 'gallery'));
$('reset').addEventListener('click', resetView);

let sized = false;
function resize() {
  const w = Math.max(1, stage.clientWidth);
  const h = Math.max(1, stage.clientHeight);
  document.documentElement.style.fontSize = `${(16 * w / 680).toFixed(2)}px`;   // 提示层随同比例缩放
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  const prev = fitDist;
  fitDist = computeFit(camera.aspect);
  look.setSize(w, h);
  if (!sized) { resetView(); sized = true; } else if (Math.abs(prev - fitDist) > 0.01) {
    fcam.setFit(fitDist);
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

// ---------------------------------------------------------------- 拾取、装修拖拽与奇观点击彩蛋
const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
const groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
const groundHit = new THREE.Vector3();
const dragOffset = new THREE.Vector3();
let downAt = null;
let hover = -1;
let selected = -1;
let hoverShowcase = -1;
let hoverWonder = null;
let draggingDecor = null;
let dragPointerId = null;

function setRayFromEvent(ev) {
  const r = canvas.getBoundingClientRect();
  ndc.set(((ev.clientX - r.left) / r.width) * 2 - 1, -((ev.clientY - r.top) / r.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  return ray;
}

function showEditToast(msg, isErr = false) {
  if (!editToast) return;
  editToast.textContent = msg;
  editToast.className = isErr ? 'show err' : 'show';
  clearTimeout(editToast._tid);
  editToast._tid = setTimeout(() => { editToast.className = ''; }, 2000);
}

function syncEditUI(info = null, warn = '') {
  if (!editBanner || !editSel) return;
  if (!world.editMode) {
    editBanner.className = '';
    return;
  }
  if (warn) {
    editBanner.textContent = `⚠️ ${warn}`;
    editBanner.className = 'warn';
  } else if (info && info.name) {
    editBanner.textContent = `🛠️ 正在调整「${info.name}」· 拖动移动 · 拖动时滚轮旋转 · 空白处拖平移`;
    editBanner.className = '';
  } else {
    editBanner.textContent = '🛠️ 装修模式 · 按住任意地面摆件拖动 · 拖动时滚轮旋转 · 空白处平移镜头';
    editBanner.className = '';
  }
  if (info && info.name) {
    editSel.textContent = `${info.name} · ${info.deg}°`;
    if (editRotL) editRotL.disabled = false;
    if (editRotR) editRotR.disabled = false;
  } else {
    editSel.textContent = '点选或拖动摆件';
    if (editRotL) editRotL.disabled = true;
    if (editRotR) editRotR.disabled = true;
  }
}

function enterEditMode() {
  if (view !== 'farm' || world.editMode) return false;
  if (lastState && lastState.visit) return false;
  if (world.movableCount <= 0) {
    showEditToast('先在商店摆出至少 1 件地面装饰再来装修吧', true);
    return false;
  }
  closeHolo();
  setHover(-1);
  hoverShowcase = -1;
  hoverWonder = null;
  world.setEditMode(true);
  stage.classList.add('edit');
  syncEditUI(null);
  if (lastState) applyChrome(lastState);
  poke();
  return true;
}

function exitEditMode(commit = false) {
  if (!world.editMode) return;
  if (draggingDecor) {
    world.endDragDecor();
    draggingDecor = null;
    dragPointerId = null;
  }
  if (commit) {
    const pos = world.commitEditMode();
    send({ t: 'decor_layout', pos });
    showEditToast(Object.keys(pos).length ? '✨ 已保存庄园布局！' : '✨ 已恢复默认布局！');
  } else {
    world.setEditMode(false);
  }
  stage.classList.remove('edit');
  if (lastState) applyChrome(lastState);
  poke();
}

function rotateActiveDecor(deltaDeg) {
  if (!world.editMode) return;
  const info = world.rotateSelectedDecor(deltaDeg);
  if (info) {
    syncEditUI(info);
    poke();
  }
}

if (editBtn) editBtn.addEventListener('click', () => enterEditMode());
if (editRotL) editRotL.addEventListener('click', () => rotateActiveDecor(-15));
if (editRotR) editRotR.addEventListener('click', () => rotateActiveDecor(15));
if (editReset) editReset.addEventListener('click', () => {
  if (!world.editMode) return;
  world.resetAllDecorsToDefault();
  const sid = world.selectedDecorId;
  syncEditUI(sid ? world.selectDecor(sid) : null);
  showEditToast('已一键摆回默认位置，点「✅ 完成」保存');
  poke();
});
if (editCancel) editCancel.addEventListener('click', () => exitEditMode(false));
if (editDone) editDone.addEventListener('click', () => exitEditMode(true));

// 装修模式拖拽指针拦截（捕获阶段优先于 fcam，点到空白处仍交给 fcam 平移镜头）
canvas.addEventListener('pointerdown', (ev) => {
  if (!world.editMode || view !== 'farm' || ev.button !== 0) return;
  const r = setRayFromEvent(ev);
  const did = world.pickDecor(r);
  if (!did) return;
  ev.stopImmediatePropagation();
  const info = world.beginDragDecor(did);
  if (!info) return;
  draggingDecor = did;
  dragPointerId = ev.pointerId;
  if (r.ray.intersectPlane(groundPlane, groundHit)) {
    dragOffset.set(info.x - groundHit.x, 0, info.z - groundHit.z);
  } else {
    dragOffset.set(0, 0, 0);
  }
  if (canvas.setPointerCapture) {
    try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* 忽略 */ }
  }
  syncEditUI(info);
  canvas.style.cursor = 'grabbing';
  poke();
}, true);

canvas.addEventListener('pointermove', (ev) => {
  if (!world.editMode || !draggingDecor || ev.pointerId !== dragPointerId) return;
  ev.stopImmediatePropagation();
  const r = setRayFromEvent(ev);
  if (r.ray.intersectPlane(groundPlane, groundHit)) {
    const res = world.dragDecorToWorld(groundHit.x + dragOffset.x, groundHit.z + dragOffset.z);
    if (res) syncEditUI(res, res.ok ? '' : res.reason);
  }
  poke();
}, true);

const finishDrag = (ev) => {
  if (!draggingDecor || (dragPointerId != null && ev.pointerId !== dragPointerId)) return;
  ev.stopImmediatePropagation();
  if (canvas.releasePointerCapture) {
    try { canvas.releasePointerCapture(ev.pointerId); } catch (e) { /* 忽略 */ }
  }
  const res = world.endDragDecor();
  draggingDecor = null;
  dragPointerId = null;
  if (res && res.snappedBack) showEditToast(`⚠️ ${res.reason}，已弹回原位`, true);
  syncEditUI(res && res.name ? { name: res.name, deg: res.deg } : null);
  canvas.style.cursor = 'grab';
  poke();
};
canvas.addEventListener('pointerup', finishDrag, true);
canvas.addEventListener('pointercancel', finishDrag, true);

function pick(ev) {
  if (view !== 'farm' || world.editMode) return -1;
  setRayFromEvent(ev);
  const hits = ray.intersectObjects(world.hitboxes, false);
  for (const h of hits) {
    if (h.object.parent && h.object.parent.visible && h.object.userData.plot >= 0) return h.object.userData.plot;
  }
  return -1;
}
function pickShowcase(ev) {
  if (view !== 'farm' || world.editMode || !world.showcaseHitboxes) return -1;
  setRayFromEvent(ev);
  const hits = ray.intersectObjects(world.showcaseHitboxes, false);
  for (const h of hits) {
    if (h.object.parent && h.object.parent.visible && h.object.userData.showcase >= 0) return h.object.userData.showcase;
  }
  return -1;
}
function pickWonder(ev) {
  if (view !== 'farm' || world.editMode) return null;
  return world.pickWonder(setRayFromEvent(ev));
}
function setHover(i) {
  if (i === hover) return;
  hover = i;
  world.setHover(i);
  send({ t: 'hover', i });
}
canvas.addEventListener('pointermove', (ev) => {
  if (world.editMode) {
    if (!draggingDecor) {
      const h = world.pickDecor(setRayFromEvent(ev));
      world.setEditHover(h);
      canvas.style.cursor = h ? 'grab' : (fcam.canPan ? 'move' : 'default');
    }
    poke();
    return;
  }
  const p = pick(ev);
  setHover(p);
  hoverShowcase = p >= 0 ? -1 : pickShowcase(ev);
  hoverWonder = (p >= 0 || hoverShowcase >= 0) ? null : pickWonder(ev);
  canvas.style.cursor = (hover >= 0 || hoverShowcase >= 0 || hoverWonder) ? 'pointer' : (fcam.canPan ? 'grab' : 'default');
  poke();
});
canvas.addEventListener('pointerleave', () => { setHover(-1); hoverShowcase = -1; hoverWonder = null; world.setEditHover(null); });
canvas.addEventListener('pointerdown', (ev) => { downAt = { x: ev.clientX, y: ev.clientY }; poke(); });
canvas.addEventListener('pointerup', (ev) => {
  if (!downAt) return;
  const moved = Math.hypot(ev.clientX - downAt.x, ev.clientY - downAt.y);
  downAt = null;
  if (world.editMode) return;
  if (moved > 6 || fcam.dragged > 6 || ev.button !== 0) return;
  const i = pick(ev);
  if (i >= 0) { closeHolo(); send({ t: 'click', i }); return; }
  const sc = pickShowcase(ev);
  if (sc >= 0) {
    toggleHolo(sc);                     // 农场展台：点一下展开全息投影，再点一下收起（详情卡改为点全息信息卡打开）
  } else {
    closeHolo();
    const wid = pickWonder(ev);
    if (wid) world.triggerWonderEgg(wid, t);
  }
  poke();
});
// 全息投影开 / 关时，镜头平滑飞到展台上空把全息体框进画面，关掉后回到原来的视角
const holoFocusPt = new THREE.Vector3();
function toggleHolo(i) {
  const opened = world.toggleHolo(i, t);
  const h = world.holo;
  if (opened && h.open) {
    h.focusPoint(holoFocusPt);
    fcam.focus(holoFocusPt, 0.68);
  } else if (fcam.focused) {
    fcam.unfocus();
  }
  poke();
  return opened;
}
function closeHolo() {
  world.closeHolo();
  if (fcam.focused) fcam.unfocus();
  poke();
}
window.addEventListener('keydown', (ev) => {
  if (ev.key === 'Escape') {
    if (world.editMode) exitEditMode(false);
    else closeHolo();
  } else if (world.editMode) {
    if (ev.key === 'q' || ev.key === 'Q' || ev.key === 'ArrowLeft') rotateActiveDecor(-15);
    else if (ev.key === 'e' || ev.key === 'E' || ev.key === 'ArrowRight') rotateActiveDecor(15);
  }
});
canvas.addEventListener('dblclick', (ev) => {
  if (world.editMode) return;
  if (pick(ev) < 0 && pickShowcase(ev) < 0 && !pickWonder(ev)) { fcam.reset(); poke(); }
});
quick.addEventListener('click', () => {
  if (world.editMode) return;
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
const galEls = [];
function syncGalleryLabels() {
  const list = view === 'gallery' ? world.gallery().labelAnchors() : [];
  while (galEls.length < list.length) { const el = document.createElement('div'); el.className = 'tag'; labelLayer.appendChild(el); galEls.push(el); }
  const items = [];
  galEls.forEach((el, i) => {
    const a = list[i];
    if (!a) { el.style.display = 'none'; return; }
    const s = toScreen(a.pos);
    if (!s.vis) { el.style.display = 'none'; return; }
    el.style.display = '';
    if (el.textContent !== a.text) el.textContent = a.text;
    items.push({ el, x: s.x, y: s.y, w: el.offsetWidth || 50 });
  });
  items.sort((a, b) => b.y - a.y);
  const placed = [];
  for (const it of items) {
    for (let k = 0; k < 6; k++) {
      const hit = placed.find(p => Math.abs(p.x - it.x) < (p.w + it.w) / 2 + 3 && Math.abs(p.y - it.y) < 18);
      if (!hit) break;
      it.y = hit.y - 19;
    }
    placed.push(it);
    it.el.style.transform = `translate(${it.x.toFixed(1)}px, ${it.y.toFixed(1)}px) translate(-50%, -100%)`;
  }
}
// 全息投影信息卡（跟随全息体顶部）
const holoCard = document.createElement('div');
holoCard.id = 'holoCard';
stage.appendChild(holoCard);
(function injectHoloCss() {
  const css = document.createElement('style');
  css.textContent = `#holoCard{position:absolute;left:0;top:0;pointer-events:none;cursor:pointer;opacity:0;transition:opacity .22s ease,filter .18s ease;
    padding:.36rem .82rem .40rem;border-radius:.62rem;white-space:nowrap;text-align:center;font-weight:800;
    color:#eafcff;background:linear-gradient(180deg,rgba(8,36,56,.82),rgba(5,20,36,.88));
    border:.08rem solid rgba(110,235,255,.88);box-shadow:0 0 1.05rem rgba(72,220,255,.55),inset 0 0 .7rem rgba(90,225,255,.22);
    text-shadow:0 0 .35rem rgba(120,235,255,.88);letter-spacing:.02rem;backdrop-filter:blur(6px)}
  #holoCard::before,#holoCard::after{content:'';position:absolute;width:.42rem;height:.42rem;border-color:currentColor;border-style:solid;opacity:.75;pointer-events:none}
  #holoCard::before{left:.2rem;top:.2rem;border-width:.09rem 0 0 .09rem;border-top-left-radius:.22rem}
  #holoCard::after{right:.2rem;bottom:.2rem;border-width:0 .09rem .09rem 0;border-bottom-right-radius:.22rem}
  #holoCard.show{opacity:1;pointer-events:auto}
  #holoCard.show:hover{filter:brightness(1.14)}
  #holoCard .h{font-size:.5rem;font-weight:700;opacity:.72;margin-top:.12rem}
  #holoCard .n{font-size:.84rem}
  #holoCard .m{font-size:.58rem;font-weight:700;opacity:.95;margin-top:.08rem}
  #holoCard.r-rare{border-color:rgba(92,196,255,.92);box-shadow:0 0 1rem rgba(70,180,255,.58),inset 0 0 .6rem rgba(80,190,255,.22)}
  #holoCard.r-epic{color:#f6ebff;border-color:rgba(195,140,255,.95);background:linear-gradient(180deg,rgba(36,16,58,.84),rgba(22,10,40,.88));
    box-shadow:0 0 1.05rem rgba(180,120,255,.6),inset 0 0 .65rem rgba(190,130,255,.25);text-shadow:0 0 .35rem rgba(210,160,255,.9)}
  #holoCard.r-legendary{color:#fff8dc;border-color:rgba(255,212,82,.96);background:linear-gradient(180deg,rgba(54,34,8,.84),rgba(36,20,4,.88));
    box-shadow:0 0 1.1rem rgba(255,195,66,.62),inset 0 0 .65rem rgba(255,205,80,.26);text-shadow:0 0 .35rem rgba(255,215,96,.92)}
  #holoCard.r-mythic{color:#fff2fa;border-color:rgba(255,154,214,.96);background:linear-gradient(180deg,rgba(56,16,46,.84),rgba(28,14,48,.88));
    box-shadow:0 0 1.25rem rgba(255,126,202,.65),0 0 .65rem rgba(110,240,255,.35),inset 0 0 .7rem rgba(255,150,215,.26);
    text-shadow:0 0 .38rem rgba(255,165,220,.95)}
  #holoCard.gold{border-color:rgba(255,216,96,.98);box-shadow:0 0 1.25rem rgba(255,204,76,.68),inset 0 0 .7rem rgba(255,214,96,.28)}
  #holoCard.rainbow{box-shadow:0 0 1.2rem rgba(110,235,255,.65),0 0 1.5rem rgba(255,135,210,.55),inset 0 0 .7rem rgba(255,230,130,.28)}
  #stage.gal #holoCard{display:none}`;
  document.head.appendChild(css);
})();
const RARITY_NAME = { common: '普通', uncommon: '优良', rare: '稀有', epic: '史诗', legendary: '传说', mythic: '🌟 神话' };
let holoCardKey = '';
// 点全息信息卡 → 打开原来的展品详情卡（自家可撤下，串门只读）
holoCard.addEventListener('pointerup', (ev) => {
  ev.stopPropagation();
  const h = world.holo;
  if (h && h.open && h.slot >= 0) send({ t: 'showcase_click', i: h.slot });
});
holoCard.addEventListener('pointerdown', (ev) => ev.stopPropagation());
const holoTop = new THREE.Vector3();
function syncHoloCard() {
  const h = world.holo;
  const inf = h && h.open ? h.info : null;
  if (!inf || view !== 'farm') { holoCard.classList.remove('show'); return; }
  const isGold = !!(lastState && lastState.showcaseGold);
  const isRainbow = Array.isArray(inf.traits) && inf.traits.includes('rainbow');
  const key = `${h.slot}|${inf.crop}|${inf.rarity || ''}|${inf.giant ? 1 : 0}|${(inf.traits || []).join(',')}|${inf.mystery ? 1 : 0}|${isGold ? 1 : 0}`;
  if (key !== holoCardKey) {
    holoCardKey = key;
    const meta = [inf.rarity ? RARITY_NAME[inf.rarity] : '', variantName(inf.giant ? 'giant' : 'normal', inf.traits), inf.mystery ? '🎁 神秘种子' : '']
      .filter(Boolean).join(' · ');
    holoCard.innerHTML = '';
    const n = document.createElement('div'); n.className = 'n'; n.textContent = `${inf.ico} ${inf.name}`;
    const m = document.createElement('div'); m.className = 'm'; m.textContent = meta;
    const hint = document.createElement('div'); hint.className = 'h'; hint.textContent = '🔍 点击查看详情';
    holoCard.append(n, m, hint);
    holoCard.className = [inf.rarity ? `r-${inf.rarity}` : '', isGold ? 'gold' : '', isRainbow ? 'rainbow' : ''].filter(Boolean).join(' ');
  }
  const p = toScreen(h.topWorld(holoTop));
  const cw = holoCard.offsetWidth || 120;
  const ch = holoCard.offsetHeight || 52;
  const x = Math.max(8, Math.min(stage.clientWidth - cw - 8, p.x - cw / 2));
  const y = Math.max(10, Math.min(stage.clientHeight - ch - 10, p.y - ch - 8));
  holoCard.style.transform = `translate(${x.toFixed(1)}px, ${y.toFixed(1)}px)`;
  holoCard.classList.toggle('show', p.vis);
}

function syncOverlays() {
  syncGalleryLabels();
  syncHoloCard();
  if (view !== 'farm') return;          // 展览馆里农场的气泡 / 飘字 / 铭牌由 CSS（#stage.gal）整体隐藏
  layoutBadges(badgeLayer, world.badgeAnchors(), new Set([hover, selected]), toScreen, badgeEls);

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
  selected = Number.isInteger(state.selected) ? state.selected : -1;
  const tipText = view === 'farm' ? String(state.tip || '') : '';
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
  if (view !== 'farm' || world.editMode) quick.hidden = true;
  if (editBtn) editBtn.hidden = !(view === 'farm' && !state.visit && !world.editMode && world.movableCount > 0);
  const g = String(state.guardTag || '');
  if (guardTag.textContent !== g) guardTag.textContent = g;
  guardTag.hidden = !g;
}

// ---------------------------------------------------------------- 主循环
let lastRenderStats = { calls: 0, triangles: 0 };
function renderOnce(now) {
  const dt = Math.min(0.05, Math.max(0, (now - lastNow) / 1000));
  lastNow = now;
  t += dt;
  const active = isActive(now);
  if (fcam.update(dt)) poke();
  world.update(t, dt, camera, active);
  renderer.info.autoReset = false;
  renderer.info.reset();
  if (view === 'gallery') {
    const g = world.gallery();
    g.update(t, camera);
    look.setTilt(0);
    look.setGrade({ bloomStrength: 0.42, bloomRadius: 0.65, vignette: 0.32, warm: [1.05, 1.0, 0.93], cool: [0.95, 0.97, 1.04], lift: 0.006, sat: 1.06, contrast: 1.04 });
    look.applyEnv(g.scene, 'gallery', 1.15);   // 展品里的亮面材质（金属 / 玻璃）挂上展厅环境反射
    renderer.toneMappingExposure = 1.02;
    look.render(g.scene, camera, t);
  } else {
    look.setTilt();
    look.render(world.scene, camera, t);
  }
  lastRenderStats = { calls: renderer.info.render.calls, triangles: renderer.info.render.triangles };
  renderer.info.autoReset = true;
  const sky = world.sky();
  stage.style.setProperty('--sky-a', sky[0]);
  stage.style.setProperty('--sky-b', sky[1]);
  stage.classList.toggle('night', world.night);
  if (revealGlow) revealGlow.style.opacity = (view === 'farm' ? Math.min(0.45, (world.revealGlow || 0) * 0.45) : 0).toFixed(3);
  syncOverlays();
  return active;
}
let lastFrame = 0;
const IDLE_ANIM_MS = 115;   // 有特效/动态装饰时静止降频到 ~8.7 FPS（8-10 FPS），兼顾温馨观感与低功耗
function frame(now) {
  raf = 0;
  if (paused) return;
  if (now - lastFrame < 31) { raf = requestAnimationFrame(frame); return; }   // 上限 30 FPS
  lastFrame = now;
  const active = renderOnce(now);
  if (active) raf = requestAnimationFrame(frame);
  else timer = setTimeout(() => { timer = 0; frame(performance.now()); }, world.hasAnimDecors ? IDLE_ANIM_MS : 1000);
}

// ---------------------------------------------------------------- 软件调用接口
let readySent = false;
window.MIYU3D = {
  apply(state) {
    if (!state || typeof state !== 'object') return;
    lastState = state;
    world.apply(state);
    if (fcam.focused && !world.holo.open) fcam.unfocus();   // 展台内容变了（换展品 / 串门）投影已收起：镜头也回去
    const ng = world.grid >= 5 ? 5 : 4;
    if (ng !== curFarmGrid) {
      curFarmGrid = ng;
      if (view === 'farm') {
        fitDist = computeFit(camera.aspect);
        resetView();
      }
    }
    if (state.visit && world.editMode) exitEditMode(false);
    applyChrome(state);
    if (!paused) poke();
    if (!readySent) {
      readySent = true;
      renderOnce(performance.now());
      send({
        t: 'ready',
        webgl: true,
        gpu: gpuName,
        aa: look.aaMode || 'off',
        samples: look.msaaSamples || 0,
      });
    }
  },
  fx(e) { world.fx(t, e || {}); poke(); },
  chase(e) { world.chase(t, e || {}); poke(); },
  reveal(e) {
    const info = e || {};
    world.reveal(t, info);
    if (revealToast && info.name) {
      const tier = ['rare', 'epic', 'legendary', 'mythic'].includes(info.tier) ? info.tier : 'rare';
      revealToast.textContent = `🎉 神秘种子开出了 ${info.ico || '🎁'}${info.name}！`;
      revealToast.className = `show t-${tier}`;
      clearTimeout(revealToast._tid);
      revealToast._tid = setTimeout(() => { revealToast.className = ''; }, tier === 'mythic' ? 3600 : 2800);
    }
    poke();
  },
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
  setView,
  zoomBy(factor) { fcam.zoomBy(factor); poke(); },
  setEditMode(on) { return on ? enterEditMode() : (exitEditMode(false), false); },
  selectDecor(id) {
    if (!world.editMode) return null;
    const info = world.selectDecor(id);
    syncEditUI(info, info && !info.ok ? info.reason : '');
    poke();
    return info;
  },
  moveDecor(id, bx, bz) {
    if (!world.editMode) return null;
    world.selectDecor(id);
    const res = world.moveDecorToBase(id, bx, bz);
    if (res) syncEditUI(res, res.ok ? '' : res.reason);
    poke();
    return res;
  },
  rotateDecor(delta) { rotateActiveDecor(delta); },
  triggerWonderEgg(id) { const ok = world.triggerWonderEgg(id, t); poke(); return ok; },
  focusAt(x, y, z, k = 0.52) { fcam.focus(new THREE.Vector3(x, y, z), k); poke(); },
  unfocus() { fcam.unfocus(); poke(); },
  stats() {
    return {
      calls: lastRenderStats.calls,
      triangles: lastRenderStats.triangles,
      grid: world.grid,
      expanded: world.expanded,
      hasAnimDecors: world.hasAnimDecors,
      gpu: gpuName,
      aa: look.aaMode || 'off',
      samples: look.msaaSamples || 0,
    };
  },
};

resize();
