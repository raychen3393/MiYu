// 萌宠花园岛 3D · 密语 MiYu 内嵌入口（由 build.mjs 打包为 assets/garden3d/garden3d.bundle.js）
// 通信：Python → 网页调用 window.GARDEN3D.*；网页 → Python 只通过 console 白名单（GARDEN3D: + JSON），Python 逐条校验。
// 画面：「感谢花园」那样的绘本风——斜 45° 正交视角看一座菱形草地岛，小路切出街区，中间广场一棵大树；
// 每个人一块木框花圃，大家以自己的萌宠在小路上走来走去。
import * as THREE from 'three';
import { makeKit, TAU, rand } from '../kit.js';
import { gameHour } from '../sky.js';
import { buildPet, animatePet } from '../pets.js';
import { buildPlant, animatePlant, plantKey, PALETTE } from './plants.js';
import { createStorybookLook } from './look.js';
import { buildWorld, SLOTS, HALF } from './world.js';

const PREFIX = 'GARDEN3D:';
const send = (msg) => { try { console.log(PREFIX + JSON.stringify(msg)); } catch (e) { /* 忽略 */ } };
const $ = (id) => document.getElementById(id);
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
window.addEventListener('error', (ev) => send({ t: 'error', msg: String(ev.message || ev.error || 'error') }));

const canvas = $('scene');
const tagLayer = $('tags');
let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: false, alpha: false, powerPreference: 'default' });
} catch (e) {
  send({ t: 'error', msg: 'WebGL 不可用：' + (e && e.message ? e.message : e) });
  throw e;
}
canvas.addEventListener('webglcontextlost', (ev) => { ev.preventDefault(); send({ t: 'lost' }); });

const Q = new URLSearchParams(location.search);
const quality = ['medium', 'low'].includes(Q.get('q')) ? Q.get('q') : 'high';
const high = quality !== 'low';
// ?h=12 固定游戏时刻（只给预览截图用；软件里不带这个参数，天色按局域网统一的游戏时间走）
const fixedHour = Q.get('h') != null && isFinite(+Q.get('h')) ? ((+Q.get('h') % 24) + 24) % 24 : null;
const look = createStorybookLook(renderer, { quality });
const K = makeKit(look);
const scene = new THREE.Scene();

// ---------------------------------------------------------------- 光（三阶卡通明暗）
const hemi = new THREE.HemisphereLight(0xffffff, 0xe6edd2, 1.0);
scene.add(hemi);
const sun = new THREE.DirectionalLight(0xfffaf0, 2.3);
sun.position.set(-6, 10, 3.5);
scene.add(sun);
scene.add(sun.target);

// ---------------------------------------------------------------- 岛
const world = buildWorld(K, look, { high });
scene.add(world.root);

// ---------------------------------------------------------------- 镜头：固定角度的正交视角（和感谢花园一样斜 45°、俯 33°）
const ELEV = 33 * Math.PI / 180;
const ce = Math.cos(ELEV);
const se = Math.sin(ELEV);
const VIEW_F = new THREE.Vector3(-ce * Math.SQRT1_2, -se, -ce * Math.SQRT1_2);
const VIEW_R = new THREE.Vector3(Math.SQRT1_2, 0, -Math.SQRT1_2);
const VIEW_U = new THREE.Vector3().crossVectors(VIEW_R, VIEW_F).normalize();
const SCREEN_UP = new THREE.Vector3(-Math.SQRT1_2, 0, -Math.SQRT1_2);     // 屏幕「上」在地面上的方向
const DIST = 160;
const camera = new THREE.OrthographicCamera(-1, 1, 1, -1, DIST - 120, DIST + 120);
const view = { x: 0, z: 0, ppm: 20, want: 20, fit: 12, follow: true, overview: false, w: 1, h: 1 };

function fitPpm() {
  let r0 = Infinity; let r1 = -Infinity; let u0 = Infinity; let u1 = -Infinity;
  for (const p of world.fitPoints) {
    const r = p[0] * VIEW_R.x + p[1] * VIEW_R.y + p[2] * VIEW_R.z;
    const u = p[0] * VIEW_U.x + p[1] * VIEW_U.y + p[2] * VIEW_U.z;
    r0 = Math.min(r0, r); r1 = Math.max(r1, r); u0 = Math.min(u0, u); u1 = Math.max(u1, u);
  }
  const usable = Math.max(160, view.h - 150);
  return Math.min(view.w / ((r1 - r0) * 1.06), usable / ((u1 - u0) * 1.08));
}
const zoomMin = () => view.fit * 0.85;
const zoomMax = () => Math.max(view.fit * 7, 60);
function clampView() {
  const lim = HALF + 2;
  view.x = Math.max(-lim, Math.min(lim, view.x));
  view.z = Math.max(-lim, Math.min(lim, view.z));
}
function applyCamera() {
  const t = new THREE.Vector3(view.x, 0.6, view.z);
  camera.position.copy(t).addScaledVector(VIEW_F, -DIST);
  camera.up.set(0, 1, 0);
  camera.lookAt(t);
  const hw = view.w / (2 * view.ppm);
  const hh = view.h / (2 * view.ppm);
  // 看整座岛时，画面中心稍微上移，给底部工具栏留位置
  const lift = view.overview ? 40 / view.ppm : 0;
  camera.left = -hw; camera.right = hw; camera.top = hh - lift; camera.bottom = -hh - lift;
  camera.updateProjectionMatrix();
  camera.updateMatrixWorld();
}
function placeCamera(dt) {
  const k = 1 - Math.exp(-dt * 5);
  if (view.overview) {
    view.x += (0 - view.x) * k;
    view.z += (0 - view.z) * k;
    view.ppm += (view.fit - view.ppm) * k;
  } else {
    if (view.follow) {
      view.x += (me.x - view.x) * k;
      view.z += (me.z - view.z) * k;
    }
    view.ppm += (view.want - view.ppm) * Math.min(1, k * 1.6);
  }
  applyCamera();
}
function setOverview(on) {
  view.overview = !!on;
  if (!on) { view.follow = true; view.want = Math.max(view.want, view.fit * 2.9); }
  syncViewBtn();
  poke();
}
function zoomBy(f) {
  if (view.overview) { view.overview = false; view.want = view.ppm; syncViewBtn(); }
  view.want = Math.max(zoomMin(), Math.min(zoomMax(), view.want * f));
  poke();
}
canvas.addEventListener('wheel', (ev) => { ev.preventDefault(); zoomBy(ev.deltaY > 0 ? 0.88 : 1.13); }, { passive: false });
window.addEventListener('contextmenu', (ev) => ev.preventDefault());
window.addEventListener('dragstart', (ev) => ev.preventDefault());
function syncViewBtn() {
  const b = $('btnView');
  b.title = view.overview ? '跟着我' : '看整座岛';
  b.classList.toggle('on', view.overview);
}
$('btnView').onclick = () => setOverview(!view.overview);
$('zoomIn').onclick = () => zoomBy(1.25);
$('zoomOut').onclick = () => zoomBy(0.8);

// ---------------------------------------------------------------- 花圃（木框 + 深色泥土，一格一株）
const PITCH = 0.94;
const COLS = 6;
const BED_Y = 0.36;
const PLANT_S = 2.4;
const beds = new Map();        // owner -> bed
const woodM = K.toon(0xc08b58);
const woodTopM = K.toon(0xd6a36c);
const postM = K.toon(0x9a6a42);
const soilM = K.toon(0x6e4a32);
const moundM = K.toon(0x7b5439);
const wetM = K.toon(0x543621);
const hoverM = new THREE.MeshBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.4, depthWrite: false });
const pickM = new THREE.MeshBasicMaterial({ visible: false });
const OWNER_COLORS = ['#7c5cd6', '#d9623b', '#2f9e8f', '#4f7fb0', '#d6538a', '#c99a2e', '#5f9e3c', '#6b7a8f'];
function ownerColor(owner) {
  let h = 0x811c9dc5;                     // FNV-1a：每台电脑上同一个人的颜色一样
  for (let i = 0; i < owner.length; i++) { h ^= owner.charCodeAt(i); h = Math.imul(h, 0x01000193); }
  h ^= h >>> 13;
  return OWNER_COLORS[(h >>> 0) % OWNER_COLORS.length];
}

function bedDims(n) {
  const rows = Math.max(1, Math.ceil(n / COLS));
  return { rows, w: COLS * PITCH + 0.5, d: rows * PITCH + 0.5 };
}
function cellLocal(i, rows) {
  const c = i % COLS;
  const r = Math.floor(i / COLS);
  return [(c - (COLS - 1) / 2) * PITCH, (r - (rows - 1) / 2) * PITCH];
}

function buildBedFrame(bed) {
  if (bed.frame) bed.group.remove(bed.frame);
  const { rows, w, d } = bedDims(bed.n);
  const f = new THREE.Group();
  f.add(K.mesh(K.box(w - 0.2, 0.3, d - 0.2, 0.02), soilM, 0, 0.17, 0));
  const t = 0.16;
  const h = 0.42;
  for (const s of [-1, 1]) {
    f.add(K.mesh(K.box(w, h, t, 0.02), woodM, 0, h / 2, s * (d / 2 - t / 2)));
    f.add(K.mesh(K.box(t, h, d - t * 2, 0.02), woodM, s * (w / 2 - t / 2), h / 2, 0));
    f.add(K.mesh(K.box(w + 0.04, 0.05, t + 0.04, 0.01), woodTopM, 0, h + 0.02, s * (d / 2 - t / 2)));
    f.add(K.mesh(K.box(t + 0.04, 0.05, d, 0.01), woodTopM, s * (w / 2 - t / 2), h + 0.02, 0));
  }
  for (const sx of [-1, 1]) for (const sz of [-1, 1]) f.add(K.mesh(K.box(0.22, h + 0.12, 0.22, 0.02), postM, sx * (w / 2 - 0.08), (h + 0.12) / 2, sz * (d / 2 - 0.08)));
  const pick = new THREE.Mesh(new THREE.PlaneGeometry(w, d), pickM);
  pick.rotation.x = -Math.PI / 2;
  pick.position.y = BED_Y + 0.04;
  pick.userData.bed = bed;
  f.add(pick);
  bed.pick = pick;
  bed.mounds = [];
  for (let i = 0; i < bed.n; i++) {
    const [x, z] = cellLocal(i, rows);
    const m = K.mesh(K.box(PITCH * 0.84, 0.08, PITCH * 0.84, 0.03), moundM, x, BED_Y - 0.02, z);
    f.add(m);
    bed.mounds.push(m);
  }
  const sh = K.contactShadow(1, 0.2);
  sh.scale.set(w * 0.62, 1, d * 0.7);
  sh.position.set(0.5, 0.013, 0.1);
  f.add(sh);
  bed.group.add(f);
  bed.frame = f;
  bed.rows = rows;
  bed.w = w;
  bed.d = d;
  bed.plants = new Array(bed.n).fill(null);
  bed.keys = new Array(bed.n).fill('');
}

function ensureBed(info, slot) {
  let bed = beds.get(info.owner);
  if (!bed) {
    bed = { owner: info.owner, group: new THREE.Group(), n: 0, frame: null, sign: null, color: ownerColor(info.owner) };
    scene.add(bed.group);
    beds.set(info.owner, bed);
    const el = document.createElement('div');
    el.className = 'tag bed';
    el.style.setProperty('--c', bed.color);
    tagLayer.appendChild(el);
    bed.sign = el;
  }
  const s = SLOTS[slot % SLOTS.length];
  bed.group.position.set(s.x, 0, s.z);
  bed.cx = s.x;
  bed.cz = s.z;
  bed.info = info;
  const n = Math.max(1, Math.min(24, info.n | 0));
  if (n !== bed.n) {
    for (const p of bed.plants || []) if (p) bed.group.remove(p);
    bed.n = n;
    buildBedFrame(bed);
  }
  const blooms = (info.cells || []).filter((c) => c && c.st >= 4).length;
  const html = `<i></i><b>${esc(info.mine ? '我的花园' : info.nick)}</b><span>Lv.${info.lv | 0}</span>`
    + `<em>❀ ${blooms}</em>${info.online || info.mine ? '' : '<span class="off">离线</span>'}`;
  if (bed.signHtml !== html) { bed.sign.innerHTML = html; bed.signHtml = html; }
  bed.sign.classList.toggle('mine', !!info.mine);
  for (let i = 0; i < bed.n; i++) {
    const c = info.cells[i] || null;
    const key = plantKey(c);
    bed.mounds[i].material = c && c.ws ? wetM : moundM;
    if (key === bed.keys[i]) continue;
    if (bed.plants[i]) { bed.group.remove(bed.plants[i]); bed.plants[i] = null; }
    bed.keys[i] = key;
    if (!c) continue;
    const p = buildPlant(K, c.sp, c.col, c.st, c.tr);
    const [lx, lz] = cellLocal(i, bed.rows);
    p.position.set(lx, BED_Y + 0.02, lz);
    p.scale.setScalar(PLANT_S);
    p.userData.seed = rand(i * 7.1 + (info.owner.length || 1));
    bed.group.add(p);
    bed.plants[i] = p;
  }
  return bed;
}

function dropBed(owner) {
  const bed = beds.get(owner);
  if (!bed) return;
  scene.remove(bed.group);
  bed.sign.remove();
  beds.delete(owner);
}

function bedRect(bed, pad = 0) {
  return { x0: bed.cx - bed.w / 2 - pad, x1: bed.cx + bed.w / 2 + pad, z0: bed.cz - bed.d / 2 - pad, z1: bed.cz + bed.d / 2 + pad };
}
function cellWorld(bed, i) {
  const [lx, lz] = cellLocal(i, bed.rows);
  return [bed.cx + lx, bed.cz + lz];
}

const hover = new THREE.Mesh(new THREE.PlaneGeometry(PITCH * 0.9, PITCH * 0.9), hoverM);
hover.rotation.x = -Math.PI / 2;
hover.visible = false;
scene.add(hover);

// ---------------------------------------------------------------- 角色
const PET_S = 2.0;
function makeAvatar(species, nick, mine, color) {
  const pet = buildPet(K, species || 'cat');
  pet.scale.multiplyScalar(PET_S);
  scene.add(pet);
  const tag = document.createElement('div');
  tag.className = 'tag pet' + (mine ? ' me' : '');
  if (color) tag.style.setProperty('--c', color);
  tag.textContent = nick;
  tagLayer.appendChild(tag);
  return { pet, species, tag, bubble: null, bubbleUntil: 0, x: 0, z: 0, ry: 0, tx: 0, tz: 0, tr: 0, mv: 0, phase: 0, move: 0, hop: 0, hopT: -9, seed: Math.random() * 10 };
}
const me = { x: 0, z: 6, ry: 0, walk: null, stuck: 0, av: null, keys: new Set(), lastSend: 0, sentMv: 0, lastSig: '' };
const peers = new Map();       // pid -> avatar

function setBubble(av, text, ms = 2600) {
  if (!av) return;
  if (!av.bubble) {
    av.bubble = document.createElement('div');
    av.bubble.className = 'tag bubble';
    tagLayer.appendChild(av.bubble);
  }
  av.bubble.textContent = text;
  av.bubble.style.display = '';
  av.bubbleUntil = performance.now() + ms;
}

function blocked(x, z) {
  if (world.blocked(x, z)) return true;
  for (const bed of beds.values()) {
    const r = bedRect(bed, 0.2);
    if (x > r.x0 && x < r.x1 && z > r.z0 && z < r.z1) return true;
  }
  return false;
}

function approachPoint(bed, i) {
  const [cx, cz] = cellWorld(bed, i);
  const r = bedRect(bed, 0.55);
  const cands = [[cx, r.z1], [cx, r.z0], [r.x0, cz], [r.x1, cz]];
  let best = cands[0];
  let bd = 1e9;
  for (const c of cands) {
    if (blocked(c[0], c[1])) continue;
    const d = Math.hypot(c[0] - cx, c[1] - cz) + Math.hypot(c[0] - me.x, c[1] - me.z) * 0.05;
    if (d < bd) { bd = d; best = c; }
  }
  return best;
}

// ---------------------------------------------------------------- 输入：键盘走路、拖动看别处、点地面走过去、点格子弹菜单
const KEYMAP = { KeyW: 'f', ArrowUp: 'f', KeyS: 'b', ArrowDown: 'b', KeyA: 'l', ArrowLeft: 'l', KeyD: 'r', ArrowRight: 'r' };
window.addEventListener('keydown', (ev) => {
  if (ev.target && ev.target.tagName === 'INPUT') return;
  const k = KEYMAP[ev.code];
  if (k) {
    me.keys.add(k); me.walk = null; ev.preventDefault(); closeCtx();
    if (view.overview) { view.overview = false; view.want = Math.max(view.ppm, view.fit * 2.9); syncViewBtn(); }
    view.follow = true;
    poke();
  }
  if (ev.code === 'Equal' || ev.code === 'NumpadAdd') zoomBy(1.2);
  if (ev.code === 'Minus' || ev.code === 'NumpadSubtract') zoomBy(0.83);
  if (ev.code === 'Escape') { closeCtx(); closePanel(); $('emoPop').classList.remove('show'); }
});
window.addEventListener('keyup', (ev) => { const k = KEYMAP[ev.code]; if (k) me.keys.delete(k); });
window.addEventListener('blur', () => me.keys.clear());

const ray = new THREE.Raycaster();
const ndc = new THREE.Vector2();
const groundPlane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
function pickAt(cx, cy) {
  const rc = canvas.getBoundingClientRect();
  ndc.set(((cx - rc.left) / rc.width) * 2 - 1, -((cy - rc.top) / rc.height) * 2 + 1);
  ray.setFromCamera(ndc, camera);
  const picks = [...beds.values()].map((b) => b.pick).filter(Boolean);
  const hit = ray.intersectObjects(picks, false)[0];
  if (hit) {
    const bed = hit.object.userData.bed;
    const lx = hit.point.x - bed.cx;
    const lz = hit.point.z - bed.cz;
    const c = Math.round(lx / PITCH + (COLS - 1) / 2);
    const r = Math.round(lz / PITCH + (bed.rows - 1) / 2);
    const i = r * COLS + c;
    if (c >= 0 && c < COLS && r >= 0 && i < bed.n) return { bed, cell: i };
    return { bed, cell: -1 };
  }
  const p = new THREE.Vector3();
  if (ray.ray.intersectPlane(groundPlane, p)) return { ground: p };
  return null;
}
let downAt = null;
canvas.addEventListener('pointerdown', (ev) => {
  downAt = { x: ev.clientX, y: ev.clientY, vx: view.x, vz: view.z, drag: false, id: ev.pointerId };
  canvas.focus();
});
canvas.addEventListener('pointermove', (ev) => {
  if (downAt && (ev.buttons & 1)) {
    const dx = ev.clientX - downAt.x;
    const dy = ev.clientY - downAt.y;
    if (!downAt.drag && Math.hypot(dx, dy) > 6) {
      downAt.drag = true;
      try { canvas.setPointerCapture(downAt.id); } catch (e) { /* 忽略 */ }
      if (view.overview) { view.overview = false; view.want = view.ppm; syncViewBtn(); }
      view.follow = false;
      closeCtx();
      canvas.classList.add('dragging');
    }
    if (downAt.drag) {
      view.x = downAt.vx - VIEW_R.x * dx / view.ppm + SCREEN_UP.x * dy / (view.ppm * se);
      view.z = downAt.vz - VIEW_R.z * dx / view.ppm + SCREEN_UP.z * dy / (view.ppm * se);
      clampView();
      poke();
      return;
    }
  }
  const hit = pickAt(ev.clientX, ev.clientY);
  if (hit && hit.bed && hit.cell >= 0) {
    const [x, z] = cellWorld(hit.bed, hit.cell);
    hover.position.set(x, BED_Y + 0.06, z);
    hover.visible = true;
    canvas.classList.add('pointing');
  } else {
    hover.visible = false;
    canvas.classList.remove('pointing');
  }
  poke();
});
canvas.addEventListener('pointerup', (ev) => {
  canvas.classList.remove('dragging');
  if (!downAt) return;
  const wasDrag = downAt.drag;
  downAt = null;
  if (wasDrag) return;
  $('emoPop').classList.remove('show');
  const hit = pickAt(ev.clientX, ev.clientY);
  if (!hit) return;
  if (hit.bed && hit.cell >= 0) {
    openCtx(hit.bed, hit.cell, ev.clientX, ev.clientY);
  } else if (hit.ground && !blocked(hit.ground.x, hit.ground.z)) {
    closeCtx();
    me.walk = [hit.ground.x, hit.ground.z];
    view.follow = true;
  }
  poke();
});
canvas.addEventListener('dblclick', () => { if (!view.overview) { view.follow = true; poke(); } });

// ---------------------------------------------------------------- 状态（Python 推送）
let S = null;
let stateAt = performance.now();
let selSeed = null;            // {key} 或 {h: 序号}
const SP = {};                 // 品种目录

function applyState(st) {
  if (!st || typeof st !== 'object') return;
  S = st;
  stateAt = performance.now();
  if (st.catalog) for (const s of st.catalog) SP[s.id] = s;
  // HUD
  const h = st.hud || {};
  setText($('dew'), String(h.dew ?? 0));
  setText($('lv'), `Lv.${h.lv ?? 1}`);
  $('expBar').style.width = `${Math.round(Math.max(0, Math.min(1, (h.exp || 0) / Math.max(1, h.need || 1))) * 100)}%`;
  $('newbie').style.display = h.newbie ? '' : 'none';
  renderHere(st);
  // 花圃
  const want = (st.beds || []).slice(0, SLOTS.length);
  const keep = new Set(want.map((b) => b.owner));
  for (const owner of [...beds.keys()]) if (!keep.has(owner)) dropBed(owner);
  want.forEach((b, i) => ensureBed(b, i));
  bedOrder = want.map((b) => b.owner);
  // 我的角色
  if (!me.av) {
    me.av = makeAvatar(st.mePet, st.meNick || '我', true, ownerColor(st.me || ''));
    const myBed = beds.get(st.me);
    if (myBed) { me.x = myBed.cx; me.z = myBed.cz + myBed.d / 2 + 0.9; }
    if (blocked(me.x, me.z)) { me.x = 0; me.z = 6.2; }
    view.x = me.x;
    view.z = me.z;
  } else if (me.av.species !== st.mePet) {
    scene.remove(me.av.pet);
    me.av.tag.remove();
    me.av = makeAvatar(st.mePet, st.meNick || '我', true, ownerColor(st.me || ''));
  }
  // 当前种子
  const seeds = st.seeds || [];
  if (selSeed && selSeed.key && !seeds.find((s) => s.key === selSeed.key)) selSeed = null;
  if (selSeed && selSeed.h != null && selSeed.h >= (st.hseeds || []).length) selSeed = null;
  if (!selSeed && seeds.length) selSeed = { key: seeds[0].key };
  if (!selSeed && (st.hseeds || []).length) selSeed = { h: 0 };
  syncSeedBtn();
  if (panelTab) renderPanel();
  if (ctxAt) refreshCtx();
  poke();
}
function setText(el, v) { if (el && el.textContent !== v) el.textContent = v; }
// 右上角：此刻在岛上的人（和感谢花园一样的小方块，底边是各自花圃的颜色）
let hereSig = '';
function renderHere(st) {
  const list = (st.beds || []).filter((b) => b.mine || b.online);
  const sig = list.map((b) => b.owner + b.nick).join('|');
  if (sig === hereSig) return;
  hereSig = sig;
  const box = $('here');
  box.innerHTML = '';
  for (const b of list) {
    const d = document.createElement('div');
    d.className = 'peer';
    d.style.setProperty('--c', ownerColor(b.owner));
    d.textContent = Array.from(b.nick || '?')[0].toUpperCase();
    d.title = b.mine ? `${b.nick}（我）` : b.nick;
    box.append(d);
  }
}
function seedLabel(sel) {
  if (!S || !sel) return '🌱 选种子';
  if (sel.h != null) return `🎁 杂交种子 ×${(S.hseeds || []).length}`;
  const s = (S.seeds || []).find((x) => x.key === sel.key);
  return s ? `${s.ico} ${s.name} ×${s.n}` : '🌱 选种子';
}
function syncSeedBtn() { setText($('seedBtn'), seedLabel(selSeed)); }

function applyPeers(list) {
  const seen = new Set();
  for (const p of list || []) {
    if (!p || !p.pid) continue;
    seen.add(p.pid);
    let av = peers.get(p.pid);
    if (!av || av.species !== p.pet) {
      if (av) { scene.remove(av.pet); av.tag.remove(); if (av.bubble) av.bubble.remove(); }
      av = makeAvatar(p.pet, p.nick || '好友', false, ownerColor(p.pid));
      peers.set(p.pid, av);
      av.fresh = true;
    }
    setText(av.tag, p.nick || '好友');
    let wx = p.x;
    let wz = p.z;
    if (p.a) {
      const bed = beds.get(p.a);
      if (bed) { wx += bed.cx; wz += bed.cz; }
    }
    av.tx = wx;
    av.tz = wz;
    av.tr = p.ry;
    av.mv = p.mv;
    if (av.fresh) { av.x = wx; av.z = wz; av.ry = p.ry; av.fresh = false; }
  }
  for (const [pid, av] of peers) {
    if (!seen.has(pid)) {
      scene.remove(av.pet);
      av.tag.remove();
      if (av.bubble) av.bubble.remove();
      peers.delete(pid);
    }
  }
  poke();
}

// ---------------------------------------------------------------- 弹出菜单
const ctx = $('ctx');
let ctxAt = null;
function cellInfo(bed, i) { return (bed.info && bed.info.cells && bed.info.cells[i]) || null; }
function stageName(st) { return ['种子', '嫩芽', '幼苗', '花苞', '盛开'][st] || ''; }
function fmtLeft(sec) {
  sec = Math.max(0, Math.round(sec));
  if (sec >= 3600) return `${Math.floor(sec / 3600)} 小时 ${Math.floor((sec % 3600) / 60)} 分`;
  if (sec >= 60) return `${Math.floor(sec / 60)} 分 ${sec % 60} 秒`;
  return `${sec} 秒`;
}
function plantName(c) {
  const sp = SP[c.sp];
  if (!sp) return '神秘植物';
  const cn = sp.kind === 'flower' && c.col ? (S.colors[c.col] || '') : '';
  const tr = c.tr ? ({ glow: '发光·', rainbow: '彩虹·', frost: '水晶·' }[c.tr] || '') : '';
  return `${sp.ico} ${tr}${cn}${sp.name}`;
}
function btn(text, cls, fn, disabled = false) {
  const b = document.createElement('button');
  b.className = 'btn ' + (cls || '');
  b.textContent = text;
  b.disabled = !!disabled;
  b.onclick = (ev) => { ev.stopPropagation(); fn(); };
  return b;
}
function act(op, extra = {}, bed = null, cell = -1) {
  send({ t: 'act', op, ...extra });
  if (bed && cell >= 0) me.walk = approachPoint(bed, cell);
  poke();
}
function openCtx(bed, cell, x, y) {
  ctxAt = { owner: bed.owner, cell, x, y, confirm: '' };
  refreshCtx();
}
function closeCtx() { ctxAt = null; ctx.style.display = 'none'; }
function refreshCtx() {
  if (!ctxAt || !S) return;
  const bed = beds.get(ctxAt.owner);
  if (!bed) { closeCtx(); return; }
  const i = ctxAt.cell;
  const c = cellInfo(bed, i);
  const info = bed.info;
  const acts = $('ctxActs');
  acts.innerHTML = '';
  let title;
  let sub;
  const left = c ? Math.max(0, (1 - c.pr) * c.g - (performance.now() - stateAt) / 1000) : 0;
  if (!c) {
    title = info.mine ? '🟫 空地' : `🟫 ${info.nick} 的空地`;
    sub = info.mine ? '选一颗种子种下去' : '这块地还空着';
    if (info.mine) {
      const lab = seedLabel(selSeed).replace(/^🌱 选种子$/, '');
      acts.append(btn(lab ? `🌱 种下 ${lab}` : '背包里没有种子', 'primary', () => {
        const extra = selSeed && selSeed.h != null ? { cell: i, h: selSeed.h } : { cell: i, key: selSeed ? selSeed.key : '' };
        act('plant', extra, bed, i);
        closeCtx();
      }, !lab));
      acts.append(btn('🎒 换种子 / 去商店', '', () => { closeCtx(); openPanel('bag'); }));
    }
  } else {
    title = plantName(c);
    const bloom = c.st >= 4;
    sub = bloom ? '已经开花啦' : `${stageName(c.st)} · 还要 ${fmtLeft(left)} 开花`;
    if (c.ws && !bloom) sub += ' · 这一阶段浇过水了';
    if (c.hy) sub += ' · 已授粉 🐝';
    else if (c.pol) sub += ' · 授过粉了';
    const sp = SP[c.sp] || {};
    const breedable = sp.kind === 'flower' || sp.kind === 'magic';
    if (info.mine) {
      if (bloom) {
        acts.append(btn('🧺 收获', 'green', () => { act('harvest', { cell: i }, bed, i); closeCtx(); }));
        if (breedable && !c.pol) {
          const pol = S.pollen || [];
          if (pol.length) {
            pol.slice(0, 6).forEach((p, k) => acts.append(btn(`🐝 用 ${p.nick} 的${p.name}花粉授粉`, 'primary', () => {
              act('pollinate', { cell: i, i: k }, bed, i);
              closeCtx();
            })));
          } else {
            const tip = document.createElement('div');
            tip.className = 'sub';
            tip.textContent = '去好友的花圃采一份花粉，回来就能给它授粉';
            acts.append(tip);
          }
        }
      } else if (!c.ws) {
        acts.append(btn('💧 浇水', 'blue', () => { act('water', { owner: info.owner, cell: i }, bed, i); closeCtx(); }));
      }
      if (ctxAt.confirm === 'remove') {
        acts.append(btn('确定铲掉？再点一次', '', () => { act('remove', { cell: i }, bed, i); closeCtx(); }));
      } else {
        acts.append(btn('🗑 铲掉', '', () => { ctxAt.confirm = 'remove'; refreshCtx(); }));
      }
    } else if (!info.online) {
      sub += ` · ${info.nick} 现在不在线，只能看看`;
    } else if (bloom && breedable) {
      acts.append(btn(`🐝 采一份花粉（今天还能采 ${S.hud.pl} 份）`, 'primary', () => {
        act('pollen', { owner: info.owner, cell: i }, bed, i);
        closeCtx();
      }, S.hud.pl <= 0));
    } else if (!bloom && !c.ws) {
      acts.append(btn(`💧 帮 TA 浇水（今天还能帮 ${S.hud.hw} 次）`, 'blue', () => {
        act('water', { owner: info.owner, cell: i }, bed, i);
        closeCtx();
      }, S.hud.hw <= 0));
    }
  }
  $('ctxTitle').textContent = title;
  $('ctxSub').textContent = sub;
  ctx.style.display = 'block';
  const rc = $('stage').getBoundingClientRect();
  const w = ctx.offsetWidth;
  const hgt = ctx.offsetHeight;
  ctx.style.left = `${Math.max(8, Math.min(rc.width - w - 8, ctxAt.x + 12))}px`;
  ctx.style.top = `${Math.max(56, Math.min(rc.height - hgt - 64, ctxAt.y - hgt / 2))}px`;
}

// ---------------------------------------------------------------- 面板：商店 / 背包 / 图鉴
const panel = $('panel');
let panelTab = '';
const shopColor = {};
function openPanel(tab) { panelTab = tab; panel.classList.add('show'); renderPanel(); }
function closePanel() { panelTab = ''; panel.classList.remove('show'); }
$('panelClose').onclick = closePanel;
$('btnShop').onclick = () => (panelTab === 'shop' ? closePanel() : openPanel('shop'));
$('btnBag').onclick = () => (panelTab === 'bag' ? closePanel() : openPanel('bag'));
$('btnCodex').onclick = () => (panelTab === 'codex' ? closePanel() : openPanel('codex'));
$('seedBtn').onclick = () => openPanel('bag');
$('btnWaterAll').onclick = () => act('water_all');
$('btnHarvestAll').onclick = () => act('harvest_all');
$('btnHelp').onclick = () => {
  const h = $('hint');
  h.style.display = h.style.display === 'none' ? '' : 'none';
};

function row(ico, html, buttons = [], cls = '') {
  const r = document.createElement('div');
  r.className = 'row ' + cls;
  r.innerHTML = `<div class="ico">${esc(ico)}</div><div class="tx">${html}</div>`;
  for (const b of buttons) r.append(b);
  return r;
}
function sec(text) { const d = document.createElement('div'); d.className = 'sec'; d.textContent = text; return d; }
function empty(text) { const d = document.createElement('div'); d.className = 'empty'; d.textContent = text; return d; }
function mins(s) { return s >= 3600 ? `${s / 3600} 小时` : `${Math.round(s / 60)} 分钟`; }

function renderPanel() {
  if (!S || !panelTab) return;
  const tabs = $('panelTabs');
  tabs.innerHTML = '';
  for (const [k, n] of [['shop', '🛒 商店'], ['bag', '🎒 背包'], ['codex', '📖 图鉴']]) {
    const b = document.createElement('button');
    b.className = 'tab' + (panelTab === k ? ' on' : '');
    b.textContent = n;
    b.onclick = () => openPanel(k);
    tabs.append(b);
  }
  const body = $('panelBody');
  const top = body.scrollTop;
  body.innerHTML = '';
  if (panelTab === 'shop') {
    $('panelTitle').textContent = `商店 · 💧${S.hud.dew}`;
    let tier = '';
    for (const sp of S.catalog.filter((s) => s.kind !== 'magic')) {
      if (sp.tier !== tier) { tier = sp.tier; body.append(sec(`${tier} · ${sp.unlock} 级解锁`)); }
      const lock = S.hud.lv < sp.unlock;
      const col = shopColor[sp.id] || (sp.colors[0] || '');
      const info = `<b>${esc(sp.name)}</b> <span>种子 ${sp.price} · ${mins(sp.grow)} · 卖 ${sp.sell}</span>`;
      const r = row(sp.ico, info, lock ? [] : [btn('买 1', '', () => act('buy', { sp: sp.id, col, n: 1 })), btn('买 5', 'primary', () => act('buy', { sp: sp.id, col, n: 5 }))], lock ? 'lock' : '');
      if (sp.colors.length > 1) {
        const dots = document.createElement('div');
        dots.className = 'dots';
        for (const c of sp.colors) {
          const d = document.createElement('div');
          d.className = 'dot' + (c === col ? ' on' : '');
          d.style.background = '#' + PALETTE[c].toString(16).padStart(6, '0');
          d.title = S.colors[c] || c;
          d.onclick = () => { shopColor[sp.id] = c; renderPanel(); };
          dots.append(d);
        }
        r.querySelector('.tx').append(dots);
      }
      body.append(r);
    }
    if (S.hud.expandPrice) {
      body.append(sec('扩建花圃'));
      body.append(row('🧱', `<b>再开一格</b> <span>${S.hud.expandPrice} 花露</span>`, [btn('扩建', 'primary', () => act('expand'), !S.hud.canExpand)]));
    }
  } else if (panelTab === 'bag') {
    $('panelTitle').textContent = '背包';
    body.append(sec('种子（点一下选中，点空地种下）'));
    if (!(S.seeds || []).length && !(S.hseeds || []).length) body.append(empty('背包空空的，去商店买几颗种子吧'));
    for (const s of S.seeds || []) {
      const r = row(s.ico, `<b>${esc(s.name)}</b> <span>×${s.n}</span>`, [], selSeed && selSeed.key === s.key ? 'sel' : '');
      r.onclick = () => { selSeed = { key: s.key }; syncSeedBtn(); renderPanel(); };
      body.append(r);
    }
    if ((S.hseeds || []).length) {
      const r = row('🎁', `<b>杂交种子</b> <span>×${S.hseeds.length} · 种出来才知道是什么</span>`, [], selSeed && selSeed.h != null ? 'sel' : '');
      r.onclick = () => { selSeed = { h: 0 }; syncSeedBtn(); renderPanel(); };
      body.append(r);
    }
    body.append(sec(`花粉袋（今天还能采 ${S.hud.pl} 份）`));
    if (!(S.pollen || []).length) body.append(empty('去好友开花的花上采花粉，回来给自己开花的花授粉'));
    for (const p of S.pollen || []) body.append(row('🐝', `<b>${esc(p.name)}花粉</b> <span>来自 ${esc(p.nick)}</span>`));
    body.append(sec('花篮'));
    const basket = S.basket || [];
    if (!basket.length) body.append(empty('收获的花和果蔬会放在这里'));
    else body.append(row('🧺', `<b>一键卖出</b> <span>带稀有特性的会留着</span>`, [btn('卖出', 'green', () => act('sell_all'))]));
    for (const it of basket) {
      body.append(row(it.ico, `<b>${esc(it.name)}</b> <span>×${it.n} · 每件 ${it.price}</span>`, [
        btn('卖 1', '', () => act('sell', { item: it.item })),
        ...(it.keep ? [btn('留种', 'primary', () => act('keep', { item: it.item }))] : []),
      ]));
    }
  } else {
    $('panelTitle').textContent = `图鉴 · ${(S.codex.have || []).length} 种`;
    const have = new Set(S.codex.have || []);
    let tier = '';
    for (const sp of S.catalog) {
      if (sp.tier !== tier) { tier = sp.tier; body.append(sec(tier)); }
      if (sp.kind === 'flower') {
        const got = Object.keys(PALETTE).filter((c) => have.has(`${sp.id}|${c}`));
        const r = row(sp.ico, `<b>${esc(sp.name)}</b> <span>${got.length} / 17 色</span>`);
        const dots = document.createElement('div');
        dots.className = 'dots';
        for (const c of Object.keys(PALETTE)) {
          const d = document.createElement('div');
          d.className = 'dot' + (got.includes(c) ? '' : ' miss');
          d.style.background = '#' + PALETTE[c].toString(16).padStart(6, '0');
          d.title = (S.colors[c] || c) + (got.includes(c) ? '' : '（还没收获过）');
          dots.append(d);
        }
        r.querySelector('.tx').append(dots);
        body.append(r);
      } else if (sp.kind === 'veg') {
        body.append(row(sp.ico, `<b>${esc(sp.name)}</b> <span>${have.has(`${sp.id}|`) ? '✓ 收获过' : '还没收获过'}</span>`, [], have.has(`${sp.id}|`) ? '' : 'lock'));
      } else {
        const m = (S.codex.magic || {})[sp.id] || {};
        const recipe = m.known ? esc(m.hint) : '？？？ × ？？？';
        const fb = m.fb ? ` · 首位培育者：${esc(m.fb)}` : '';
        body.append(row(m.got ? sp.ico : '❔', `<b>${m.got ? esc(sp.name) : '神秘魔法植物'}</b> <span>${recipe}${fb}</span>`, [], m.got ? '' : 'lock'));
      }
    }
  }
  body.scrollTop = top;
}

// ---------------------------------------------------------------- 表情
const emoPop = $('emoPop');
$('btnEmo').onclick = () => {
  if (!S) return;
  emoPop.innerHTML = '';
  (S.emotes || []).forEach((e, k) => {
    const b = document.createElement('button');
    b.textContent = e;
    b.onclick = () => { send({ t: 'emote', e: k }); setBubble(me.av, e); emoPop.classList.remove('show'); poke(); };
    emoPop.append(b);
  });
  emoPop.classList.toggle('show');
};

// ---------------------------------------------------------------- 飘字与提示
function toast(text, tone = '') {
  const el = document.createElement('div');
  el.className = 'toast ' + tone;
  el.textContent = text;
  $('toasts').append(el);
  requestAnimationFrame(() => el.classList.add('show'));
  setTimeout(() => { el.classList.remove('show'); setTimeout(() => el.remove(), 300); }, tone === 'big' ? 3600 : 2600);
  while ($('toasts').children.length > 4) $('toasts').firstChild.remove();
}
const pops = [];
function pop(owner, cell, text, tone = '') {
  const bed = beds.get(owner);
  if (!bed || cell < 0 || cell >= bed.n) return;
  const [x, z] = cellWorld(bed, cell);
  const el = document.createElement('div');
  el.className = 'tag pop ' + tone;
  el.textContent = text;
  tagLayer.append(el);
  pops.push({ el, x, z, t0: performance.now() });
  poke();
}
function fx(e) {
  if (!e || typeof e !== 'object') return;
  if (e.kind === 'pop') pop(e.owner, e.cell | 0, String(e.text || ''), e.tone || '');
  else if (e.kind === 'bubble') {
    const av = e.pid ? peers.get(e.pid) : me.av;
    setBubble(av, String(e.text || ''));
  }
}

// ---------------------------------------------------------------- 昼夜（游戏时间和农场一样，局域网里大家一致）
const C_ = (h) => new THREE.Color(h);
const DAY = { sky: C_(0xffffff), gnd: C_(0xe6edd2), sun: C_(0xfffaf0), bg: C_(0xffffff), hemiI: 1.0, sunI: 2.3 };
const DUSK = { sky: C_(0xffe9d6), gnd: C_(0xd9c7b0), sun: C_(0xffc08a), bg: C_(0xfdf1e6), hemiI: 0.95, sunI: 2.1 };
const NIGHT = { sky: C_(0x8090c8), gnd: C_(0x3a4262), sun: C_(0xa8b8ff), bg: C_(0x283150), hemiI: 0.62, sunI: 0.95 };
const BASIC_DAY = C_(0xffffff);
const BASIC_DUSK = C_(0xf6e2cf);
const BASIC_NIGHT = C_(0x6c78a8);
const light = { night: 0, dusk: 0, basic: new THREE.Color(1, 1, 1), phase: '白天' };
const tmpC = new THREE.Color();
function smooth(a, b, x) { const t = Math.max(0, Math.min(1, (x - a) / (b - a))); return t * t * (3 - 2 * t); }
function updateLight(h) {
  const night = h >= 12 ? smooth(18.6, 20.4, h) : 1 - smooth(4.6, 6.4, h);
  const dusk = Math.max(0, 1 - Math.abs(h - 18.4) / 1.6, 1 - Math.abs(h - 5.6) / 1.2) * (1 - night * 0.6);
  light.night = night;
  light.dusk = dusk;
  light.phase = night > 0.6 ? '夜晚' : dusk > 0.4 ? (h > 12 ? '黄昏' : '清晨') : '白天';
  const mix = (key) => tmpC.copy(DAY[key]).lerp(DUSK[key], dusk).lerp(NIGHT[key], night);
  hemi.color.copy(mix('sky'));
  hemi.groundColor.copy(mix('gnd'));
  sun.color.copy(mix('sun'));
  hemi.intensity = DAY.hemiI + (DUSK.hemiI - DAY.hemiI) * dusk + (NIGHT.hemiI - DAY.hemiI) * night;
  sun.intensity = DAY.sunI + (DUSK.sunI - DAY.sunI) * dusk + (NIGHT.sunI - DAY.sunI) * night;
  renderer.setClearColor(mix('bg'), 1);
  light.basic.copy(BASIC_DAY).lerp(BASIC_DUSK, dusk).lerp(BASIC_NIGHT, night);
}

// ---------------------------------------------------------------- 逐帧
const tmpV = new THREE.Vector3();
function project(x, y, z) {
  tmpV.set(x, y, z).project(camera);
  const rc = canvas.getBoundingClientRect();
  const vis = tmpV.x > -1.2 && tmpV.x < 1.2 && tmpV.y > -1.2 && tmpV.y < 1.2;
  return [(tmpV.x * 0.5 + 0.5) * rc.width, (-tmpV.y * 0.5 + 0.5) * rc.height, vis];
}
function placeTag(el, x, y, z, dy = 0) {
  const [sx, sy, vis] = project(x, y, z);
  el.style.display = vis ? '' : 'none';
  if (vis) el.style.transform = `translate(${Math.round(sx - el.offsetWidth / 2)}px, ${Math.round(sy - el.offsetHeight + dy)}px)`;
}

const SPEED = 4.2;
function stepMe(dt) {
  if (!me.av) return 0;
  let vx = 0;
  let vz = 0;
  if (me.keys.size) {
    if (me.keys.has('f')) { vx += SCREEN_UP.x; vz += SCREEN_UP.z; }
    if (me.keys.has('b')) { vx -= SCREEN_UP.x; vz -= SCREEN_UP.z; }
    if (me.keys.has('l')) { vx -= VIEW_R.x; vz -= VIEW_R.z; }
    if (me.keys.has('r')) { vx += VIEW_R.x; vz += VIEW_R.z; }
  } else if (me.walk) {
    vx = me.walk[0] - me.x;
    vz = me.walk[1] - me.z;
    if (Math.hypot(vx, vz) < 0.08) { me.walk = null; vx = 0; vz = 0; }
  }
  const len = Math.hypot(vx, vz);
  let moving = 0;
  if (len > 1e-4) {
    const step = Math.min(len, SPEED * dt);
    const dx = (vx / len) * step;
    const dz = (vz / len) * step;
    let nx = me.x + dx;
    let nz = me.z + dz;
    if (blocked(nx, nz)) {
      if (!blocked(me.x + dx, me.z)) { nx = me.x + dx; nz = me.z; } else if (!blocked(me.x, me.z + dz)) { nx = me.x; nz = me.z + dz; } else { nx = me.x; nz = me.z; }
    }
    const moved = Math.hypot(nx - me.x, nz - me.z);
    if (moved < step * 0.2) {
      me.stuck += dt;
      if (me.walk && me.stuck > 0.5 && !blocked(me.walk[0], me.walk[1])) {
        me.x = me.walk[0]; me.z = me.walk[1]; me.walk = null; me.av.hopT = performance.now() / 1000; me.stuck = 0;
      }
    } else me.stuck = 0;
    me.x = nx;
    me.z = nz;
    me.ry = Math.atan2(vx, vz);
    moving = moved > 1e-4 ? 1 : 0;
  }
  const av = me.av;
  av.x = me.x; av.z = me.z;
  av.ry = lerpAngle(av.ry, me.ry, 1 - Math.exp(-dt * 12));
  av.move += ((moving ? 1 : 0) - av.move) * Math.min(1, dt * 8);
  av.phase += dt * 11 * av.move;
  // 发给 Python（走动时 8 次 / 秒，站着时 1 秒 1 次）；位置记成离最近花圃的相对坐标，
  // 因为每台电脑上花圃的摆放顺序可能不同（离线的人的花圃只在见过的电脑上有）
  const now = performance.now();
  const interval = moving ? 125 : 1000;
  if (now - me.lastSend >= interval || (moving !== me.sentMv)) {
    me.lastSend = now;
    me.sentMv = moving;
    let a = '';
    let bx = 0;
    let bz = 0;
    let bd = 8.5;
    for (const bed of beds.values()) {
      const d = Math.hypot(bed.cx - me.x, bed.cz - me.z);
      if (d < bd) { bd = d; a = bed.owner; bx = bed.cx; bz = bed.cz; }
    }
    const msg = { t: 'move', a, x: +(me.x - bx).toFixed(3), z: +(me.z - bz).toFixed(3), ry: +me.ry.toFixed(3), mv: moving };
    const sig = `${msg.a}|${msg.x}|${msg.z}|${msg.mv}`;
    if (sig !== me.lastSig || !moving) { me.lastSig = sig; send(msg); }
  }
  return moving;
}
function lerpAngle(a, b, k) {
  let d = b - a;
  while (d > Math.PI) d -= TAU;
  while (d < -Math.PI) d += TAU;
  return a + d * k;
}

function stepAvatar(av, t, dt, remote) {
  if (remote) {
    const k = 1 - Math.exp(-dt * 8);
    const dx = av.tx - av.x;
    const dz = av.tz - av.z;
    const dist = Math.hypot(dx, dz);
    if (dist > 10) { av.x = av.tx; av.z = av.tz; } else { av.x += dx * k; av.z += dz * k; }
    av.ry = lerpAngle(av.ry, av.tr, k);
    const moving = dist > 0.05 || av.mv;
    av.move += ((moving ? 1 : 0) - av.move) * Math.min(1, dt * 8);
    av.phase += dt * 11 * av.move;
  }
  const hopK = Math.max(0, 1 - (t - av.hopT) / 0.45);
  const hop = hopK > 0 ? Math.sin((1 - hopK) * Math.PI) * 0.35 : 0;
  av.pet.position.set(av.x, 0, av.z);
  av.pet.rotation.y = av.ry;
  animatePet(av.pet, t, { phase: av.phase, move: av.move, hop, seed: av.seed });
  placeTag(av.tag, av.x, 1.35, av.z);
  if (av.bubble) {
    if (performance.now() > av.bubbleUntil) av.bubble.style.display = 'none';
    else placeTag(av.bubble, av.x, 1.75, av.z, -16);
  }
}

let last = performance.now();
let lastPoke = performance.now();
let paused = false;
let rafId = 0;
function poke() {
  lastPoke = performance.now();
  if (!rafId && !paused) rafId = requestAnimationFrame(frame);
}
let lastFrame = 0;
let hudTick = 0;
function frame(nowMs) {
  rafId = 0;
  if (paused) return;
  const idle = nowMs - lastPoke > 15000 && !me.keys.size && !me.walk;
  const minGap = idle ? 1000 / 12 : 1000 / 45;
  if (nowMs - lastFrame < minGap) { rafId = requestAnimationFrame(frame); return; }
  const dt = Math.min(0.1, (nowMs - last) / 1000);
  last = nowMs;
  lastFrame = nowMs;
  const t = nowMs / 1000;
  const hour = fixedHour ?? gameHour(Date.now());
  updateLight(hour);
  if (nowMs - hudTick > 1000) {
    hudTick = nowMs;
    const hh = Math.floor(hour);
    const mm = Math.floor((hour - hh) * 60);
    setText($('clock'), `${light.phase} ${String(hh).padStart(2, '0')}:${String(mm).padStart(2, '0')}`);
  }
  if (stepMe(dt)) { lastPoke = nowMs; hideHintSoon(); }
  placeCamera(dt);
  world.update(t, light, camera);
  if (me.av) stepAvatar(me.av, t, dt, false);
  for (const av of peers.values()) stepAvatar(av, t, dt, true);
  for (const bed of beds.values()) {
    bed.plants.forEach((p, i) => { if (p) animatePlant(p, t, p.userData.seed || i, camera, light.night); });
    placeTag(bed.sign, bed.cx, 0.6, bed.cz - bed.d / 2 - 0.2, -4);
  }
  for (let k = pops.length - 1; k >= 0; k--) {
    const p = pops[k];
    const age = (nowMs - p.t0) / 1000;
    if (age > 1.6) { p.el.remove(); pops.splice(k, 1); continue; }
    placeTag(p.el, p.x, 1.0 + age * 0.9, p.z);
    p.el.style.opacity = String(Math.min(1, 2.2 - age * 1.4));
  }
  if (ctxAt && S && (nowMs | 0) % 1000 < 30) refreshCtx();
  look.render(scene, camera, 1 / view.ppm);
  rafId = requestAnimationFrame(frame);
}

// 玩法提示：走几步之后自己收起来（❔ 按钮可以再打开）
let hintTimer = 0;
function hideHintSoon() {
  if (hintTimer) return;
  hintTimer = setTimeout(() => { $('hint').style.display = 'none'; }, 6000);
}

function resize() {
  view.w = Math.max(1, canvas.clientWidth);
  view.h = Math.max(1, canvas.clientHeight);
  const oldFit = view.fit;
  view.fit = fitPpm();
  if (Math.abs(view.want - oldFit * 2.4) < 0.01 || view.want < zoomMin() || view.want > zoomMax()) view.want = view.fit * 2.9;
  if (view.overview) view.ppm = view.fit;
  look.setSize(view.w, view.h);
  applyCamera();
  poke();
}
window.addEventListener('resize', resize);

window.GARDEN3D = {
  apply(st) { try { applyState(st); } catch (e) { send({ t: 'error', msg: 'apply: ' + (e && e.message ? e.message : e) }); } },
  peers(list) { try { applyPeers(list); } catch (e) { send({ t: 'error', msg: 'peers: ' + (e && e.message ? e.message : e) }); } },
  emote(pid, e) { const av = peers.get(pid); if (av && S && S.emotes) setBubble(av, S.emotes[e] || '❔'); poke(); },
  toast(text, tone) { toast(String(text || ''), tone || ''); },
  fx(e) { fx(e); },
  setMode(m) {
    paused = m === 'paused';
    $('paused').style.display = paused ? 'flex' : 'none';
    if (!paused) { last = performance.now(); poke(); }
  },
  // 预览 / 截图用：直接设置镜头（软件里不会调用）
  _view(o) { Object.assign(view, o || {}); syncViewBtn(); poke(); },
};

view.w = Math.max(1, canvas.clientWidth);
view.h = Math.max(1, canvas.clientHeight);
view.fit = fitPpm();
view.want = view.fit * 2.9;
view.ppm = view.want;
resize();
syncViewBtn();
send({ t: 'ready' });
setTimeout(() => { $('hint').style.display = 'none'; }, 25000);
poke();
