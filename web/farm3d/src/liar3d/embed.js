// 萌宠骗子酒馆 3D · 第一人称酒馆主入口（打包为 assets/liar3d/liar3d.bundle.js）
// 通信：Python → 网页调用 window.LIAR3D.apply(state)；网页 → Python 仅通过 console 白名单（LIAR3D: + JSON）。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';
import { buildTavern } from './tavern.js';
import { buildAnthroCharacter, buildFirstPersonHands, animateCharacter, setGhost } from './characters.js';
import { getCardTexture } from './textures.js';
import { createTavernSfx } from './sfx.js';
import { startDeath, startSurvive, resetFx, deathDuration, RARE_DEATH } from './fx.js';

const PREFIX = 'LIAR3D:';
const send = (msg) => { try { console.log(PREFIX + JSON.stringify(msg)); } catch (e) { /* 忽略 */ } };
const $ = (id) => document.getElementById(id);

const stage = $('stage');
const canvas = $('scene');
const tagLayer = $('tags');
const banner = $('banner');
const topTitle = $('topTitle');
const topBadge = $('topBadge');
const topHint = $('topHint');
const timerRing = $('timerRing');
const timerVal = $('timerVal');
const handWrap = $('handWrap');
const btnPlay = $('btnPlay');
const btnLiar = $('btnLiar');
const btnQuit = $('btnQuit');
const btnDrawer = $('btnDrawer');
const drawer = $('drawer');
const logBox = $('logBox');
const emoGrid = $('emoGrid');
const selfHud = $('selfHud');
const flashOverlay = $('flashOverlay');
const btnMute = $('btnMute');
const btnBgm = $('btnBgm');
const watchChip = $('watchChip');
const reactLayer = $('reactLayer');
const heartVig = $('heartVig');
const reactBar = $('reactBar');
const actCol = document.querySelector('.act-col');
const emoQuick = $('emoQuick');
const emoPop = $('emoPop');
const watchEmoBtn = $('watchEmoBtn'); // 4.7.4 观战底部收起式互动表情按钮
const fpDeath = $('fpDeath');       // 4.7.3 自己出局的第一人称画面效果
const letterbox = $('letterbox');   // 4.7.3 出局慢镜头的上下黑边
const lwPick = $('lwPick');         // 4.7.3 遗言选择
const lwSub = $('lwSub');           // 4.7.3 遗言大字幕

// 4.7.0：只在内容真的变了时才改 DOM（以前每 0.1 秒整块重建名牌 / HUD，叠在一直刷新的 WebGL 画面上容易整屏闪）
function setText(el, v) {
  if (el && el.textContent !== v) el.textContent = v;
}
function setHTML(el, v, key) {
  if (el && el._k !== key) { el._k = key; el.innerHTML = v; }
}
function setClass(el, v) {
  if (el && el.className !== v) el.className = v;
}

window.addEventListener('error', (ev) => send({ t: 'error', msg: String(ev.message || ev.error || 'error') }));
window.addEventListener('contextmenu', (ev) => ev.preventDefault());
window.addEventListener('dragstart', (ev) => ev.preventDefault());

const Q = new URLSearchParams(location.search);
// 4.7.0「画面兼容模式」：个别电脑（尤其部分 N 卡驱动）整屏闪烁时，直接渲染到屏幕：不用后期合成、多重采样、泛光和软阴影
const compat = Q.get('compat') === '1';

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: !compat, alpha: false, powerPreference: 'default' });
} catch (e) {
  send({ t: 'error', msg: 'WebGL 不可用：' + (e && e.message ? e.message : e) });
  throw e;
}
canvas.addEventListener('webglcontextlost', (ev) => { ev.preventDefault(); send({ t: 'lost' }); });
renderer.setPixelRatio(compat ? 1 : Math.min(1.5, window.devicePixelRatio || 1));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = compat ? THREE.PCFShadowMap : THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const aaParam = Q.get('aa');
const aaModeReq = (aaParam === 'smaa' || aaParam === 'off') ? aaParam : 'auto';

// 防黑屏 NaN 清洗着色器（同 3D 农场 4.5.2）
const SanitizeShader = {
  uniforms: { tDiffuse: { value: null } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv=uv; gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.0); }',
  fragmentShader: `uniform sampler2D tDiffuse; varying vec2 vUv;
    void main(){
      vec4 c = texture2D(tDiffuse, vUv);
      vec3 rgb = c.rgb;
      if (any(isnan(rgb)) || any(isinf(rgb))) rgb = vec3(0.0);
      float a = (isnan(c.a) || isinf(c.a)) ? 1.0 : clamp(c.a, 0.0, 1.0);
      gl_FragColor = vec4(clamp(rgb, 0.0, 24.0), a);
    }`,
};

const scene = new THREE.Scene();
const camera = new THREE.PerspectiveCamera(50, 16 / 10, 0.08, 40);
scene.add(camera);

const tavern = buildTavern(scene);
const sfx = createTavernSfx();

// 后期管线（支持 WebGL2 MSAA / SMAA / 关闭，零黑屏）
let composer = null;
let bloomPass = null;
let smaaPass = null;
function initComposer(w, h) {
  const gl = renderer.getContext();
  const isW2 = typeof WebGL2RenderingContext !== 'undefined' && gl instanceof WebGL2RenderingContext;
  const maxSamples = isW2 ? gl.getParameter(gl.MAX_SAMPLES) : 0;
  const useMsaa = aaModeReq === 'auto' && isW2 && maxSamples >= 2;
  const samples = useMsaa ? Math.min(4, maxSamples) : 0;
  const rt = new THREE.WebGLRenderTarget(Math.max(1, w), Math.max(1, h), {
    type: THREE.HalfFloatType,
    samples,
  });
  composer = new EffectComposer(renderer, rt);
  composer.addPass(new RenderPass(scene, camera));
  composer.addPass(new ShaderPass(SanitizeShader));
  bloomPass = new UnrealBloomPass(new THREE.Vector2(w, h), 0.36, 0.65, 0.84);
  composer.addPass(bloomPass);
  composer.addPass(new OutputPass());
  if (!useMsaa && aaModeReq !== 'off') {
    smaaPass = new SMAAPass(w, h);
    composer.addPass(smaaPass);
  }
}

// ---------------------------------------------------------------- 桌面中央 3D 扑克牌堆与翻牌系统
const tableCardsGroup = new THREE.Group();
tableCardsGroup.position.set(0, tavern.TABLE_Y + 0.008, 0.02);
scene.add(tableCardsGroup);

const cardSideMat = new THREE.MeshStandardMaterial({ color: 0xe8dcc4, roughness: 0.6 });
const cardBackMat = new THREE.MeshStandardMaterial({ map: getCardTexture(null), roughness: 0.44, metalness: 0.06 });
const cardGeo = new THREE.BoxGeometry(0.19, 0.006, 0.27);
const tableCards = [];

function clearTableCards() {
  while (tableCards.length) tableCardsGroup.remove(tableCards.pop().mesh);
}

/** 桌上放置扣着的 1~3 张牌（带从出牌座位飞入的丝滑抛物线动画） */
function spawnPlayedCards(n, fromWorldPos, nowT) {
  clearTableCards();
  const cnt = Math.max(1, Math.min(3, n | 0));
  for (let i = 0; i < cnt; i++) {
    const u = cnt > 1 ? (i / (cnt - 1) - 0.5) : 0;
    const mesh = new THREE.Mesh(cardGeo, [
      cardSideMat, cardSideMat, cardBackMat, cardBackMat, cardSideMat, cardSideMat,
    ]);
    mesh.castShadow = true;
    mesh.receiveShadow = true;
    const dest = new THREE.Vector3(u * 0.23, 0.006 + i * 0.004, (i - 1) * 0.015);
    const start = fromWorldPos ? tableCardsGroup.worldToLocal(fromWorldPos.clone()) : new THREE.Vector3(0, 0.35, 0.85);
    mesh.position.copy(start);
    tableCardsGroup.add(mesh);
    tableCards.push({
      mesh, start, dest, t0: nowT + i * 0.07,
      rotY: u * 0.16 + (Math.random() - 0.5) * 0.08,
      flipped: false, flipT0: 0, rank: null, bad: false,
    });
  }
}

/** 喊骗子后逐张翻牌：设置真实牌面（正面贴在 -Y 侧，绕 X 翻起面向玩家正立不倒置、压低反光不过曝！） */
function startRevealCards(cards, tableRank, nowT) {
  const arr = Array.isArray(cards) ? cards : [];
  if (tableCards.length !== arr.length) {
    spawnPlayedCards(arr.length, null, nowT - 0.5);
  }
  const cnt = arr.length;
  for (let i = 0; i < cnt; i++) {
    const tc = tableCards[i];
    const rank = arr[i];
    const bad = rank !== tableRank && rank !== 'J' && rank !== 'D';     // 恶魔牌有自己的牌面，不盖「假牌」章
    // 4.6.2:翻开的牌面不受灯光影响(MeshBasic),亮度压在泛光阈值以下:特写时正上方吊灯不会把牌面打白,
    // 点数和「假牌!」红章始终清楚
    const faceMat = new THREE.MeshBasicMaterial({
      map: getCardTexture(rank, { bad }),
      color: 0xd6cdbd,
    });
    // BoxGeometry face 2 = +Y (扣着时朝上=牌背), face 3 = -Y (绕 X 翻起后正立面对镜头=牌面)
    tc.mesh.material = [cardSideMat, cardSideMat, cardBackMat, faceMat, cardSideMat, cardSideMat];
    const u = cnt > 1 ? (i / (cnt - 1) - 0.5) : 0;
    tc.dest.set(u * 0.27, 0.22, 0.08);
    tc.rank = rank;
    tc.bad = bad;
    tc.flipped = true;
    tc.flipT0 = nowT + 0.28 + i * 0.30;
    tc.flipSfxDone = false;
    tc.devil = rank === 'D';
  }
}

// ---------------------------------------------------------------- 角色座位与第一人称玩家双手
const seatGroup = new THREE.Group();
scene.add(seatGroup);
const seatMap = new Map();     // pid -> { char, pos, tagEl, bubbleEl, petKey, cardCount }
let fpHands = null;
let fpPetKey = '';

// 根据对手数量（1~3 人）按图二经典圆弧座位布置（面对玩家）
function seatCoordsFor(nOpponents) {
  const R = nOpponents >= 5 ? 1.8 : nOpponents >= 4 ? 1.74 : 1.66;
  // 4.6.2:两侧收拢(以前 ±70° 坐在镜头边缘,只露半个身子);4.7.0 观战时 4 个人都坐在对面一排
  const angles = nOpponents === 1 ? [0]
    : nOpponents === 2 ? [-0.70, 0.70]
    : nOpponents === 3 ? [-0.98, 0, 0.98]
    : nOpponents === 4 ? [-1.2, -0.4, 0.4, 1.2]
    : nOpponents === 5 ? [-1.15, -0.575, 0, 0.575, 1.15]                 // 4.7.3 6 人桌：对面坐 5 个
    : [-1.25, -0.75, -0.25, 0.25, 0.75, 1.25];                           // 4.7.3 观战 6 人桌
  return angles.map((a) => ({
    x: Math.sin(a) * R,
    z: -Math.cos(a) * R,
    rotY: -a,                 // 面向圆桌中心（玩家方向）
  }));
}

function cylinderSvg() {
  return `<svg class="cyl-ico" viewBox="0 0 24 24" aria-hidden="true">
    <circle cx="12" cy="12" r="9.5" fill="none" stroke="currentColor" stroke-width="2"/>
    <circle cx="12" cy="6.2" r="2.1" fill="currentColor"/>
    <circle cx="17" cy="9.1" r="2.1" fill="currentColor"/>
    <circle cx="17" cy="14.9" r="2.1" fill="currentColor"/>
    <circle cx="12" cy="17.8" r="2.1" fill="currentColor"/>
    <circle cx="7" cy="14.9" r="2.1" fill="currentColor"/>
    <circle cx="7" cy="9.1" r="2.1" fill="currentColor"/>
    <circle cx="12" cy="12" r="1.5" fill="currentColor"/>
  </svg>`;
}

function syncSeats(state) {
  const opponents = (state.seats || []).filter((s) => s.id !== state.me).slice(0, 6);
  const coords = seatCoordsFor(opponents.length);
  const keep = new Set();

  opponents.forEach((s, idx) => {
    keep.add(s.id);
    const pKey = JSON.stringify(s.pet || {});
    let entry = seatMap.get(s.id);
    if (!entry || entry.petKey !== pKey) {
      if (entry) {
        seatGroup.remove(entry.char);
        entry.tagEl.remove();
        entry.bubbleEl.remove();
      }
      const char = buildAnthroCharacter(s.pet || {});
      seatGroup.add(char);
      const tagEl = document.createElement('div');
      tagEl.className = 'seat-tag';
      tagLayer.appendChild(tagEl);
      const bubbleEl = document.createElement('div');
      bubbleEl.className = 'seat-bubble';
      tagLayer.appendChild(bubbleEl);
      entry = { char, tagEl, bubbleEl, petKey: pKey, pos: new THREE.Vector3(), emoText: '', emoUntil: 0, deadAt: -1 };
      seatMap.set(s.id, entry);
    }
    const c = coords[idx] || coords[0];
    entry.pos.set(c.x, 0, c.z);
    if (!entry.char.userData.death) {                // 4.7.4 淘汰动作进行中（如后翻位移）不被状态推送拉回抖动
      entry.char.position.copy(entry.pos);
      entry.char.rotation.y = c.rotY;
    }
    entry.char.userData.handCards.userData.setCount(s.alive ? (s.cards ?? 0) : 0);

    // 4.7.0 幽灵：出局（不是离开）演完淘汰动作后变成半透明小幽灵继续坐在桌边
    if (!s.alive && !s.gone) {
      if (entry.deadAt < 0) entry.deadAt = t;
    } else {
      if (entry.deadAt >= 0 || entry.char.userData.death) resetFx(entry.char);   // 4.7.3 新一局：收起淘汰动作
      entry.deadAt = -1;
      entry.funnyUntil = 0;
      entry.char.position.copy(entry.pos);
      entry.char.rotation.y = c.rotY;
      setGhost(entry.char, false);
    }

    // 头顶发光铭牌（复刻图二 Bad Dog (0|6) 霓虹气质 + 剩余手牌数）——内容不变就不重建
    const isTurn = state.phase === 'play' && state.turn === s.id;
    setClass(entry.tagEl, 'seat-tag' + (isTurn ? ' turn' : '') + (!s.alive ? ' dead' : ''));
    const dispName = s.nick.length > 10 ? s.nick.slice(0, 9) + '…' : s.nick;
    const statusTxt = !s.alive ? (s.gone ? '已离开' : '👻 幽灵观战') : `🃏 ${s.cards ?? 0}`;
    const tagKey = `${dispName}|${s.drunk || 0}|${statusTxt}`;
    if (entry.tagEl._k !== tagKey) {
      entry.tagEl._k = tagKey;
      entry.tagEl.innerHTML = `<div class="st-name"></div><div class="st-meta">${cylinderSvg()}<span class="st-shot">(${s.drunk || 0}|6)</span><span class="st-cards"></span></div>`;
      entry.tagEl.querySelector('.st-name').textContent = dispName;
      entry.tagEl.querySelector('.st-cards').textContent = statusTxt;
    }
  });

  for (const [pid, entry] of seatMap) {
    if (!keep.has(pid)) {
      seatGroup.remove(entry.char);
      entry.tagEl.remove();
      entry.bubbleEl.remove();
      seatMap.delete(pid);
    }
  }

  // 第一人称自己的双手（绑在相机上）；观战时没有手
  const meSeat = (state.seats || []).find((s) => s.id === state.me);
  if (state.watch || !meSeat) {
    if (fpHands) { camera.remove(fpHands); fpHands = null; fpPetKey = ''; }
    return;
  }
  const myKey = JSON.stringify((meSeat && meSeat.pet) || {});
  if (!fpHands || myKey !== fpPetKey) {
    if (fpHands) camera.remove(fpHands);
    fpHands = buildFirstPersonHands((meSeat && meSeat.pet) || {});
    camera.add(fpHands);
    fpPetKey = myKey;
  }
}

// ---------------------------------------------------------------- 状态与交互
let S = null;
let selectedIdx = new Set();
let handRoundKey = '';
let lastPlaySig = '';
let lastRevSig = '';
let lastDrinkSig = '';
let seenEmoN = 0;
let seenLwN = 0;           // 4.7.3 遗言字幕
let lwQueue = [];
let lwShowUntil = 0;
let lwSentGid = '';
let lwPickKey = '';
let closeup = null;        // 4.7.3 出局慢镜头 { who, t0, until }
const SURVIVE_TEXT = ['😅 呼……擦把汗', '✌️ 命硬！', '😘 谢谢你，左轮', '🥵 心脏要跳出来了'];
let seenGid = '';          // 4.7.2：换了一局就把表情 / 观战表情的计数清零（新一局的编号从 1 重新数）
let emoCoolUntil = 0;      // 4.7.2：发完表情 1.2 秒内按钮变灰（以前连点第二次会被悄悄丢掉）
let emoKey = '';
let myEmoText = '';
let myEmoUntil = 0;
let logKey = '';
let rouletteAnim = null;   // 4.7.0 { shots: [{who, whoNick, n, bang, fireAt}], t0, fired: Set, spun: Set, nextBeat }
let timerLeft = 0;         // 4.7.0 倒计时：Python 只发整秒，网页自己平滑插值
let timerRecv = 0;
let timerTotal = 30;
let timerPct = -1;
let seenReactN = 0;
let bgmWant = false;
let shakeAmp = 0;
let flashRed = 0;
let heartPulse = 0;
let t = 0;
let lastNow = performance.now();
let paused = false;
let muted = false;
let mouseNx = 0;
let mouseNy = 0;

// 鼠标移动带来的第一人称轻柔转头视差
stage.addEventListener('pointermove', (ev) => {
  const r = stage.getBoundingClientRect();
  mouseNx = ((ev.clientX - r.left) / Math.max(1, r.width)) * 2 - 1;
  mouseNy = ((ev.clientY - r.top) / Math.max(1, r.height)) * 2 - 1;
});

// 手牌只在「牌、桌牌、能不能选」变了的时候才重建；平时只切换选中样式。
// (以前每 0.1 秒倒计时一变就把整排牌删掉重画：悬停抬起被打断、按下和松开落在两张不同的牌上，点击就丢了)
let handDomKey = '';
let handBtns = [];

function cardLabel(rank) {
  return rank === 'J' ? '王' : (rank === 'T' ? '10' : (rank === 'D' ? '😈' : rank));
}

function refreshHandClasses(canPick) {
  handBtns.forEach((btn, idx) => {
    btn.classList.toggle('sel', selectedIdx.has(idx));
    btn.classList.toggle('dim', !canPick);
  });
}

function renderHandUI() {
  if (!S) return;
  const hand = S.hand || [];
  const canPick = S.phase === 'play' && S.turn === S.me && S.meAlive && hand.length > 0;
  const rKey = `${S.gid}|${S.round}|${hand.join(',')}`;
  if (rKey !== handRoundKey) {
    handRoundKey = rKey;
    selectedIdx = new Set([...selectedIdx].filter((i) => i < hand.length));
    if (!canPick) selectedIdx.clear();
  }
  if (!canPick && selectedIdx.size) selectedIdx.clear();

  const domKey = `${rKey}|${S.table}|${S.meAlive ? 1 : 0}`;
  if (domKey !== handDomKey) {
    handDomKey = domKey;
    handWrap.innerHTML = '';
    handBtns = [];
    if (!hand.length) {
      const empty = document.createElement('div');
      empty.className = 'hand-empty';
      empty.textContent = S.watch ? '👀 观战中 · 看不到任何人的手牌' : (S.meAlive ? '手里没牌了 · 只能喊骗子' : '👻 你已出局 · 变成小幽灵观战中');
      handWrap.appendChild(empty);
    } else {
      const n = hand.length;
      hand.forEach((rank, idx) => {
        const btn = document.createElement('button');
        btn.type = 'button';
        const isMatch = rank === S.table || rank === 'J';
        btn.className = `card-btn r-${rank}` + (isMatch ? ' match' : '');
        const u = n > 1 ? (idx / (n - 1) - 0.5) : 0;
        btn.style.setProperty('--rot', `${(u * 14).toFixed(1)}deg`);
        btn.style.setProperty('--drop', `${(Math.abs(u) * 14).toFixed(1)}px`);
        const disp = cardLabel(rank);
        const sub = rank === 'J' ? '万能' : (rank === 'D' ? '恶魔牌' : (rank === S.table ? '桌牌' : ''));
        btn.innerHTML = `<span class="c-tl">${disp}</span><span class="c-mid">${disp}</span><span class="c-sub">${sub}</span>`;
        // pointerdown 立刻响应：不等 click(按下松开必须落在同一个元素上)
        btn.addEventListener('pointerdown', (ev) => {
          if (ev.button !== 0 || !S) return;
          const ok = S.phase === 'play' && S.turn === S.me && S.meAlive && (S.hand || []).length > 0;
          if (!ok) return;
          ev.preventDefault();
          if (selectedIdx.has(idx)) selectedIdx.delete(idx);
          else if (selectedIdx.size < 3) selectedIdx.add(idx);
          refreshHandClasses(true);
          syncActionButtons();
        });
        handWrap.appendChild(btn);
        handBtns.push(btn);
      });
    }
  }
  refreshHandClasses(canPick);
  syncActionButtons();
}

function syncActionButtons() {
  if (!S) return;
  const hand = S.hand || [];
  const myTurn = S.phase === 'play' && S.turn === S.me && S.meAlive;
  const k = selectedIdx.size;
  if (S.last && myTurn) {
    btnPlay.textContent = k ? `相信 · 扣出 ${k} 张` : '相信 · 先选 1~3 张';
  } else {
    btnPlay.textContent = k ? `扣出这 ${k} 张` : '选 1~3 张扣牌';
  }
  btnPlay.disabled = !(myTurn && hand.length > 0 && k >= 1 && k <= 3);
  btnLiar.disabled = !(myTurn && !!S.last);
}

btnPlay.addEventListener('click', () => {
  const arr = [...selectedIdx].sort((a, b) => a - b);
  if (arr.length >= 1 && arr.length <= 3) {
    selectedIdx.clear();
    renderHandUI();
    send({ t: 'play', c: arr });
  }
});
btnLiar.addEventListener('click', () => send({ t: 'liar' }));
btnQuit.addEventListener('click', () => send({ t: 'quit' }));
btnDrawer.addEventListener('click', () => {
  drawer.classList.toggle('open');
  btnDrawer.classList.toggle('active', drawer.classList.contains('open'));
});
// 4.7.2 手牌旁的「😀」快捷表情 + 4.7.4 观战收起式互动表情弹窗
function setEmoPop(open) {
  emoPop.classList.toggle('open', open);
  emoQuick.classList.toggle('open', open);
}
function setWatchPop(open) {
  reactBar.classList.toggle('open', open);
  if (watchEmoBtn) watchEmoBtn.classList.toggle('open', open);
}
emoQuick.addEventListener('click', (ev) => {
  ev.stopPropagation();
  setEmoPop(!emoPop.classList.contains('open'));
});
if (watchEmoBtn) {
  watchEmoBtn.addEventListener('click', (ev) => {
    ev.stopPropagation();
    setWatchPop(!reactBar.classList.contains('open'));
  });
}
document.addEventListener('pointerdown', (ev) => {
  if (emoPop.classList.contains('open') && !emoPop.contains(ev.target) && ev.target !== emoQuick) setEmoPop(false);
  if (reactBar.classList.contains('open') && !reactBar.contains(ev.target) && ev.target !== watchEmoBtn) setWatchPop(false);
});
btnMute.addEventListener('click', () => {
  muted = !muted;
  sfx.setMuted(muted);
  btnMute.textContent = muted ? '🔇' : '🔊';
  sfx.setBgm(bgmWant && !muted);
});
// 4.7.0 点唱机 BGM 开关（记住在设置里）
btnBgm.addEventListener('click', () => {
  bgmWant = !bgmWant;
  sfx.setBgm(bgmWant && !muted);
  btnBgm.classList.toggle('active', bgmWant);
  send({ t: 'bgm', on: bgmWant });
});

// 4.7.2 所有发表情的按钮共用：冷却中不发，发完 1.2 秒内全部变灰
function sendEmote(i) {
  const now = performance.now();
  if (now < emoCoolUntil) return;
  emoCoolUntil = now + 1200;
  send({ t: 'emote', e: i });
  setEmoPop(false);
  setWatchPop(false);
  syncEmoteEnabled();
  setTimeout(syncEmoteEnabled, 1250);
}

function syncEmoteEnabled() {
  const n = S && Number.isFinite(S.emoteN) ? S.emoteN : 999;
  const cool = performance.now() < emoCoolUntil;
  for (const box of [emoGrid, emoPop, reactBar]) {
    Array.from(box.children).forEach((b, i) => { b.disabled = cool || i >= n; });
  }
}

function fillEmoteBox(box, emotes, cls) {
  box.innerHTML = '';
  emotes.forEach((txt, i) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = cls;
    b.textContent = txt;
    b.addEventListener('click', () => sendEmote(i));
    box.appendChild(b);
  });
}

// 4.7.0 观战表情条：观战的人点了就飘到大家的屏幕上
function buildReactBar(emotes) {
  if (reactBar.children.length === emotes.length) return;
  fillEmoteBox(reactBar, emotes, 'react-btn');
  syncEmoteEnabled();
}

function floatReaction(text) {
  const el = document.createElement('div');
  el.className = 'react-float';
  el.textContent = text;
  el.style.left = `${12 + Math.random() * 70}%`;
  reactLayer.appendChild(el);
  setTimeout(() => el.remove(), 2700);
}

// ---------------------------------------------------------------- 4.7.3 淘汰动作的音效 / 自己出局的画面 / 遗言
function deathSfx(ds) {
  if (ds === 2 || ds === 6) setTimeout(() => sfx.boing(), 320);         // 后翻 / 软成面条
  else if (ds === 5) setTimeout(() => sfx.snore(), 800);                 // 当场睡着
  else if (ds === RARE_DEATH) setTimeout(() => sfx.partyPop(), 60);      // 稀有礼花
}

let fpDeathTimer = 0;
/** 自己被打中：第一人称看不到自己的身体，换成画面效果（金星黑屏 / 卡通裂纹 / 像素 GAME OVER / 慢镜头 / 稀有礼花） */
function showFpDeath(ds) {
  const variants = ['stars', 'crack', 'gameover', 'slowmo'];
  const v = ds === RARE_DEATH ? 'confetti' : variants[((Number(ds) % 4) + 4) % 4];
  let html = '';
  if (v === 'stars') {
    html = '<div class="fp-dark"></div><div class="fp-ring">' +
      Array.from({ length: 7 }, (_, i) => `<span style="--a:${(i * 360) / 7}deg">${i % 2 ? '✨' : '⭐'}</span>`).join('') + '</div>';
  } else if (v === 'crack') {
    // 4.7.4 精细卡通碎屏：高分辨率坐标系 + 弹孔冲击圈 + 主细裂纹分叉 + 深色外描边（零 CSS 滤镜）
    html = `<svg class="fp-crack" viewBox="0 0 1000 620" preserveAspectRatio="none">
      <g class="crack-sh">
        <circle cx="512" cy="306" r="18"/><circle cx="512" cy="306" r="54" stroke-dasharray="18 12 28 10"/>
        <polyline points="512,306 445,232 392,164 342,68 310,0"/>
        <polyline points="512,306 588,238 662,158 725,58 765,0"/>
        <polyline points="512,306 626,288 760,312 888,286 1000,298"/>
        <polyline points="512,306 584,394 648,496 692,620"/>
        <polyline points="512,306 426,386 322,478 214,620"/>
        <polyline points="512,306 378,296 220,318 82,272 0,248"/>
      </g>
      <g class="crack-main">
        <circle cx="512" cy="306" r="18"/><circle cx="512" cy="306" r="54" stroke-dasharray="18 12 28 10"/>
        <polyline points="512,306 445,232 392,164 342,68 310,0"/>
        <polyline points="512,306 588,238 662,158 725,58 765,0"/>
        <polyline points="512,306 626,288 760,312 888,286 1000,298"/>
        <polyline points="512,306 584,394 648,496 692,620"/>
        <polyline points="512,306 426,386 322,478 214,620"/>
        <polyline points="512,306 378,296 220,318 82,272 0,248"/>
      </g>
      <g class="crack-sub">
        <polyline points="445,232 365,244 294,220"/><polyline points="392,164 438,108 468,38"/>
        <polyline points="588,238 672,216 742,175"/><polyline points="662,158 620,96 604,28"/>
        <polyline points="626,288 708,358 796,386"/><polyline points="760,312 832,248 912,210"/>
        <polyline points="584,394 676,422 762,468"/><polyline points="648,496 574,548 532,620"/>
        <polyline points="426,386 342,368 258,402"/><polyline points="322,478 398,536 446,620"/>
        <polyline points="378,296 312,258 232,262"/><polyline points="220,318 156,374 72,410"/>
      </g>
      <circle cx="512" cy="306" r="9" fill="rgba(18,8,8,0.88)"/>
      </svg><div class="fp-dark soft"></div>`;
  } else if (v === 'gameover') {
    html = '<div class="fp-dark"></div><div class="fp-go">GAME OVER</div><div class="fp-go-sub">投币 1 枚小鱼干继续……（骗你的）</div>';
  } else if (v === 'slowmo') {
    // 4.7.4 层级降至顶栏与横幅下方（#fpDeath.v-slowmo z-index:9），文案贴合终局谢幕喜剧感
    html = '<div class="fp-bars"></div><div class="fp-dark soft"></div><div class="fp-slow">🎬 终 · 局 · 谢 · 幕</div><div class="fp-slow-sub">灯光师，给个特写……算了没救了</div>';
  } else {
    html = '<div class="fp-rain">' + Array.from({ length: 28 }, (_, i) => {
      const left = (i * 37) % 100;
      const delay = ((i * 13) % 10) / 10;
      return `<span style="left:${left}%;animation-delay:${delay}s">${i % 2 ? '🎉' : '🎊'}</span>`;
    }).join('') + '</div><div class="fp-go party">🎉 恭喜出局！</div>';
  }
  fpDeath.innerHTML = html;
  fpDeath.className = `show v-${v}`;
  clearTimeout(fpDeathTimer);
  fpDeathTimer = setTimeout(() => { fpDeath.className = ''; fpDeath.innerHTML = ''; }, 3000);
}

function showNextLastWord() {
  if (!lwQueue.length || performance.now() < lwShowUntil) return;
  const x = lwQueue.shift();
  lwSub.innerHTML = '';
  const skull = document.createElement('span');
  skull.className = 'lw-skull';
  skull.textContent = '💀';
  const who = document.createElement('b');
  who.textContent = x.nick || '';
  const txt = document.createElement('span');
  txt.textContent = ` 的遗言：「${x.text || ''}」`;
  lwSub.append(skull, who, txt);
  lwSub.classList.add('show');
  lwShowUntil = performance.now() + 3500;
  setTimeout(() => { lwSub.classList.remove('show'); setTimeout(showNextLastWord, 350); }, 3500);
}

function syncLastWords(st, prev) {
  for (const x of st.lw || []) {
    if (x.n > seenLwN) {
      seenLwN = x.n;
      if (prev) { lwQueue.push(x); sfx.reactPop(); }
    }
  }
  showNextLastWord();
  // 自己能留遗言：手牌位置换成遗言选择
  const can = !!st.lwCan && !st.watch && lwSentGid !== `${st.gid}`;
  const lines = Array.isArray(st.lwLines) ? st.lwLines : [];
  const key = can ? lines.join('|') : '';
  if (key !== lwPickKey) {
    lwPickKey = key;
    lwPick.innerHTML = '';
    if (can) {
      const title = document.createElement('div');
      title.className = 'lw-title';
      title.textContent = '💀 留下一句遗言（全桌都会看到，每局一次）';
      lwPick.appendChild(title);
      const grid = document.createElement('div');
      grid.className = 'lw-grid';
      lines.forEach((txt, i) => {
        const b = document.createElement('button');
        b.type = 'button';
        b.className = 'emo-btn';
        b.textContent = txt;
        b.addEventListener('click', () => {
          lwSentGid = `${st.gid}`;
          send({ t: 'lastword', w: i });
          lwPick.classList.remove('show');
        });
        grid.appendChild(b);
      });
      lwPick.appendChild(grid);
    }
  }
  if (lwPick.classList.contains('show') !== can) lwPick.classList.toggle('show', can);
}

function buildEmoteButtons(emotes, n) {
  const k = `${emotes.join('|')}#${n}`;
  if (k === emoKey) return;
  emoKey = k;
  fillEmoteBox(emoGrid, emotes, 'emo-btn');
  fillEmoteBox(emoPop, emotes, 'emo-btn');
  syncEmoteEnabled();
}

function applyState(st) {
  if (!st || typeof st !== 'object') return;
  const prev = S;
  S = st;
  if (typeof st.muted === 'boolean' && (!prev || prev.muted !== st.muted)) {
    muted = st.muted;
    sfx.setMuted(muted);
    setText(btnMute, muted ? '🔇' : '🔊');
    sfx.setBgm(bgmWant && !muted);
  }
  if (typeof st.bgm === 'boolean' && (!prev || prev.bgm !== st.bgm)) {
    bgmWant = st.bgm;
    btnBgm.classList.toggle('active', bgmWant);
    sfx.setBgm(bgmWant && !muted);
  }
  if (st.table) tavern.setTableRank(st.table);
  if ((st.gid || '') !== seenGid) {          // 4.7.2/4.7.4：新的一局，清零表情、遗言、开枪去重和跨局气泡
    seenGid = st.gid || '';
    seenEmoN = 0;
    seenReactN = 0;
    seenLwN = 0;
    lwQueue = [];
    myEmoText = '';
    lastPlaySig = '';
    lastRevSig = '';
    lastDrinkSig = '';
    rouletteAnim = null;
    closeup = null;
    for (const e of seatMap.values()) { e.funnyUntil = 0; e.emoUntil = 0; e.emoText = ''; }
  }
  syncSeats(st);
  if (Array.isArray(st.emotes)) buildEmoteButtons(st.emotes, Number.isFinite(st.emoteN) ? st.emoteN : st.emotes.length);

  // 顶栏与提示文案
  const phaseTitle = {
    play: `第 ${st.round || 1} 轮`,
    reveal: `第 ${st.round || 1} 轮 · 翻牌检验`,
    drink: `第 ${st.round || 1} 轮 · 左轮轮盘`,
    over: '本局结束',
  }[st.phase] || '';
  setText(topTitle, phaseTitle);
  setText(topBadge, st.table ? `桌牌 ${cardLabel(st.table)}${st.devil ? ' · 😈' : ''}` : '');
  setClass(topBadge, `table-badge r-${st.table || 'K'}`);
  setText(topHint, st.hint || '');

  // 倒计时环：Python 只发整秒，这里记下收到的时刻，每帧自己平滑插值（见 updateTimer）
  timerLeft = Math.max(0, Number(st.left || 0));
  timerRecv = performance.now();
  timerTotal = Math.max(1, Number(st.total || 30));
  const showTimer = st.phase === 'play' ? 'flex' : 'none';
  if (timerRing.style.display !== showTimer) timerRing.style.display = showTimer;

  // 4.7.0 观战人数 / 观战模式底栏
  const wn = Number(st.wn || 0);
  setText(watchChip, wn > 0 ? `👀 ${wn}` : '');
  watchChip.style.display = wn > 0 ? '' : 'none';
  const watching = !!st.watch;
  document.body.classList.toggle('watching', watching);
  setText(btnQuit, watching ? '离开观战' : '退出游戏');
  if (watching && Array.isArray(st.emotes)) buildReactBar(st.emotes);
  for (const r of st.wr || []) {
    if (r.n > seenReactN) {
      if (seenReactN > 0 || !prev) {
        const em = (st.emotes && st.emotes[r.e]) || '';
        if (em && prev) { floatReaction(`${em.split(' ')[0]} ${r.nick || ''}`); sfx.reactPop(); }
      }
      seenReactN = r.n;
    }
  }

  // 左下角自己的弹巢状态（观战时显示观战）
  const meSeat = (st.seats || []).find((x) => x.id === st.me);
  const myDrunk = meSeat ? (meSeat.drunk || 0) : 0;
  if (watching) {
    setHTML(selfHud, `<span>👀 观战中${wn > 0 ? ` · ${wn} 人在看` : ''}</span>`, `w|${wn}`);
    setClass(selfHud, 'self-hud');
  } else {
    setHTML(selfHud, `${cylinderSvg()}<span>我的弹巢 <b>${myDrunk} / 6</b>${st.meAlive ? '' : ' · 👻 已出局'}</span>`,
      `${myDrunk}|${st.meAlive ? 1 : 0}`);
    setClass(selfHud, 'self-hud' + (!st.meAlive ? ' dead' : (myDrunk >= 4 ? ' danger' : '')));
  }

  // 检测新甩牌事件 → 触发 3D 甩牌飞行与音效
  const pSig = st.last ? `${st.round}|${st.last.by}|${st.last.n}|${st.v}` : '';
  if (st.phase === 'play' && st.last && (!prev || !prev.last || prev.last.by !== st.last.by || prev.round !== st.round || prev.v !== st.v)) {
    const isNewPlay = !prev || prev.round !== st.round || !prev.last || prev.last.by !== st.last.by || prev.last.n !== st.last.n || (st.logCount !== prev.logCount);
    if (isNewPlay && pSig !== lastPlaySig) {
      lastPlaySig = pSig;
      let fromPos = new THREE.Vector3(0, 0.95, 1.15);
      const seat = seatMap.get(st.last.by);
      if (seat) {
        seat.char.userData.playPulse = 1.0;
        fromPos = seat.pos.clone().setY(1.12);
      }
      spawnPlayedCards(st.last.n, fromPos, t);
      sfx.cardPlay();
    }
  } else if (st.phase === 'play' && !st.last) {
    if (tableCards.length) clearTableCards();
    lastPlaySig = '';
  }

  // 检测翻牌阶段（喊骗子！）
  if (st.phase === 'reveal' && st.rev) {
    const rSig = `${st.gid || ''}|${st.round}|${st.rev.by}|${st.rev.caller}`;
    if (rSig !== lastRevSig) {
      lastRevSig = rSig;
      const callerSeat = seatMap.get(st.rev.caller);
      if (callerSeat) callerSeat.char.userData.accusePulse = 1.0;
      startRevealCards(st.rev.cards, st.rev.t || st.table, t);
      sfx.liarCall();
      if (st.rev.devil) setTimeout(() => sfx.devilLaugh(), 900);
      shakeAmp = 0.028;
    }
    const others = (st.rev.losersNick || []).join('、');
    const verdict = st.rev.devil
      ? `😈 恶魔牌！${st.rev.byNick} 安然无恙，${others || '其他人'} 都要开枪！`
      : st.rev.lie
        ? `🚨 有假牌！${st.rev.byNick} 露馅了，准备接受轮盘惩罚！`
        : `✅ 全是真的！${st.rev.callerNick} 喊错了，准备接受轮盘惩罚！`;
    setText(banner, verdict);
    setClass(banner, 'banner show ' + (st.rev.lie ? 'red' : 'green'));
  } else if (st.phase === 'drink' && st.drink) {
    const shotsRaw = Array.isArray(st.drink.shots) && st.drink.shots.length ? st.drink.shots
      : [{ who: st.drink.who, whoNick: st.drink.whoNick, n: st.drink.n, chili: st.drink.chili, at: st.shotAt || 2.5 }];
    const dSig = `${st.gid || ''}|${st.round}|${shotsRaw.map((x) => `${x.who}:${x.n}`).join(',')}`;
    if (dSig !== lastDrinkSig) {
      lastDrinkSig = dSig;
      const shotAtBase = Number(st.shotAt) || 2.5;
      // 4.7.4 修复恶魔牌多人连开枪：每枪在前一枪响枪后留 0.65s 展示结果再切镜头，不再因 SHOT_GAP < SHOT_AT 提前抢断跳过前面所有人
      const shots = [];
      shotsRaw.forEach((x, i) => {
        const fireAt = Number(x.at) || shotAtBase;
        const startAt = i === 0 ? 0 : Math.min(fireAt - 0.55, shots[i - 1].fireAt + 0.65);
        shots.push({
          who: x.who, whoNick: x.whoNick, n: x.n || 1, bang: !!x.chili, fireAt, startAt,
          aimDur: Math.max(0.55, fireAt - startAt),
          ds: Number.isInteger(x.ds) ? x.ds : -1, ss: Number.isInteger(x.ss) ? x.ss : 0,      // 4.7.3 淘汰 / 庆祝动作
        });
      });
      rouletteAnim = {
        shots,
        shotAt: shotAtBase,
        t0: t - Math.max(0, Number(st.drink.el) || 0),
        fired: new Set(),
        spun: new Set(),
        nextBeat: 0,
      };
    }
  } else {
    rouletteAnim = null;
    setClass(banner, 'banner');
  }

  // 表情气泡同步（4.7.2：翻牌 / 开枪特写时头顶气泡是藏起来的，改成「昵称：表情」飘在画面上，不会丢）
  const cinemaNow = st.phase === 'reveal' || st.phase === 'drink';
  for (const e of st.emo || []) {
    if (e.n > seenEmoN) {
      const fresh = !!prev;
      seenEmoN = e.n;
      const txt = (st.emotes && st.emotes[e.e]) || '';
      if (!txt) continue;
      if (e.by === st.me) {
        myEmoText = txt;
        myEmoUntil = t + 3.2;
      } else if (cinemaNow) {
        if (fresh) {
          const who = (st.seats || []).find((x) => x.id === e.by);
          floatReaction(`${who ? who.nick : ''}：${txt}`);
          sfx.reactPop();
        }
      } else {
        const seat = seatMap.get(e.by);
        if (seat) {
          seat.emoText = txt;
          seat.emoUntil = t + 3.2;
        }
      }
    }
  }

  syncLastWords(st, prev);

  // 牌桌记录抽屉更新（4.7.0：枪响前 Python 只给「扣下第 n 枪……」）
  const logs = st.logs || [];
  const lk = `${logs.length}|${logs.length ? logs[logs.length - 1].text : ''}`;
  if (lk !== logKey) {
    logKey = lk;
    logBox.innerHTML = '';
    for (const item of logs) {
      const div = document.createElement('div');
      div.className = `log-item k-${item.kind || 'chat'}`;
      div.textContent = item.text || '';
      logBox.appendChild(div);
    }
    logBox.scrollTop = logBox.scrollHeight;
  }

  // 翻牌与轮盘特写阶段自动将底部手牌微降半透明，让出完整电影视野
  const dock = document.querySelector('.bottom-dock');
  if (dock) dock.classList.toggle('cinema', !watching && (st.phase === 'reveal' || st.phase === 'drink'));
  const canEmo = !watching && st.phase !== 'over';
  emoQuick.style.display = canEmo ? '' : 'none';
  if (!canEmo || (dock && dock.classList.contains('cinema'))) setEmoPop(false);

  renderHandUI();
}

// ---------------------------------------------------------------- 第一人称镜头导演 & 主循环
const camPosCur = new THREE.Vector3(0, 1.54, 1.88);
const camLookCur = new THREE.Vector3(0, 1.16, -0.35);
const camPosGoal = new THREE.Vector3();
const camLookGoal = new THREE.Vector3();
let camFovCur = 50;
const tmpV = new THREE.Vector3();

function projectToScreen(worldPos) {
  tmpV.copy(worldPos).project(camera);
  return {
    x: (tmpV.x * 0.5 + 0.5) * stage.clientWidth,
    y: (-tmpV.y * 0.5 + 0.5) * stage.clientHeight,
    vis: tmpV.z < 1 && tmpV.z > -1,
  };
}

// 按窗口宽高比算基础视角:保证左右至少各看到 37°,窄窗口也能把两侧对手完整框进来
function baseFov() {
  const aspect = Math.max(0.6, stage.clientWidth / Math.max(1, stage.clientHeight));
  const v = 2 * Math.atan(Math.tan(37 * Math.PI / 180) / aspect) * 180 / Math.PI;
  return Math.min(64, Math.max(48, v));
}

function updateCameraAndActors(dt) {
  const nOpp = S ? (S.seats || []).filter((x) => x.id !== S.me).length : 0;
  const fovBase = baseFov() + (nOpp >= 5 ? 4 : 0);        // 4.7.3 6 人桌：视野放宽一点，两边的人不出画
  const fovK = fovBase / 50;
  let fovGoal = fovBase;
  if (S && S.watch) {                       // 4.7.0 观战：站在吧台边稍高的位置，四个座位都看得到
    camPosGoal.set(mouseNx * 0.12, 1.98 - mouseNy * 0.05, (S.seats || []).length > 4 ? 2.55 : 2.3);
    camLookGoal.set(mouseNx * 0.4, 1.02 - mouseNy * 0.12, -0.45);
  } else {
    camPosGoal.set(0 + mouseNx * 0.08, 1.54 - mouseNy * 0.04, 1.88);
    camLookGoal.set(mouseNx * 0.36, 1.14 - mouseNy * 0.14, -0.38);
  }

  // 动态事件运镜
  if (S && S.phase === 'reveal') {
    fovGoal = 42 * fovK;
    camPosGoal.set(0, 1.56, 1.15);
    camLookGoal.set(0, tavern.TABLE_Y + 0.20, 0.06);
  } else if (rouletteAnim) {
    // 4.7.0/4.7.4 开枪悬念：按每枪的 startAt 切换镜头，确保恶魔牌多人连开枪时每一枪都会完整响枪和播动作
    const ra = rouletteAnim;
    const el = t - ra.t0;
    let cur = ra.shots[0];
    let curIdx = 0;
    ra.shots.forEach((x, i) => { if (el >= x.startAt) { cur = x; curIdx = i; } });
    // 兜底：切后台跳帧越过前面某枪的响枪时刻时，补触发该枪的淘汰/庆祝动作
    for (let i = 0; i < curIdx; i++) {
      const sh = ra.shots[i];
      if (el >= sh.fireAt && !ra.fired.has(i)) {
        ra.fired.add(i);
        const sSeat = seatMap.get(sh.who);
        if (sh.bang) {
          if (sh.who === S.me && !S.watch) showFpDeath(sh.ds);
          else if (sSeat) startDeath(sSeat.char, sh.ds, t);
        } else if (sSeat) {
          startSurvive(sSeat.char, sh.ss);
        }
      }
    }
    const local = el - cur.startAt;                          // 当前开枪的人从举枪开始过了多久
    const aimDur = cur.aimDur || ra.shotAt;
    if (!ra.spun.has(curIdx) && local >= 0.2) {
      ra.spun.add(curIdx);
      sfx.cylinderSpin();
    }
    if (el < cur.fireAt) {
      setText(banner, `🔫 ${cur.whoNick} 扣动第 ${cur.n} / 6 发……`);
      setClass(banner, 'banner show warn');
      // 心跳越来越快
      const beatStart = Math.min(0.6, aimDur * 0.35);
      if (local > beatStart && t >= ra.nextBeat) {
        const k = Math.min(1, (local - beatStart) / Math.max(0.3, aimDur - beatStart));
        sfx.heartbeat(k);
        heartPulse = 1;
        ra.nextBeat = t + (0.72 - 0.36 * k);
      }
    } else if (!ra.fired.has(curIdx)) {
      ra.fired.add(curIdx);
      const shotSeat = seatMap.get(cur.who);
      if (cur.bang) {
        sfx.bang();
        shakeAmp = 0.11;
        flashRed = 0.85;
        const rare = cur.ds === RARE_DEATH;
        setText(banner, rare ? `🎉 砰！${cur.whoNick} 被礼花炸出局了！（稀有）` : `💥 砰！${cur.whoNick} 中弹了，出局！`);
        setClass(banner, 'banner show red');
        // 4.7.3/4.7.4 淘汰动作 + 节奏紧凑的出局慢镜头；自己出局是第一人称画面效果
        if (cur.who === S.me && !S.watch) {
          showFpDeath(cur.ds);
        } else if (shotSeat) {
          startDeath(shotSeat.char, cur.ds, t);
          closeup = { who: cur.who, t0: t, until: t + 1.45 };
          if (rare) shotSeat.funnyUntil = t + 3.4;
        }
        deathSfx(cur.ds);
      } else {
        sfx.dryClick();
        shakeAmp = 0.022;
        setText(banner, `😮‍💨 咔哒……空弹！${cur.whoNick} 逃过一劫`);
        setClass(banner, 'banner show green');
        // 4.7.3 空枪庆祝
        if (cur.who === S.me && !S.watch) {
          myEmoText = SURVIVE_TEXT[((cur.ss % 4) + 4) % 4];
          myEmoUntil = t + 2.4;
        } else if (shotSeat) {
          startSurvive(shotSeat.char, cur.ss);
        }
        setTimeout(() => sfx.sigh(), 420);
      }
    }
    const aimK = Math.max(0, Math.min(1, (local - 0.35) / Math.max(0.4, aimDur - 0.35)));
    if (cur.who !== S.me) {
      const seat = seatMap.get(cur.who);
      if (seat) {
        const faceW = new THREE.Vector3();
        seat.char.userData.faceAnchor.getWorldPosition(faceW);
        // 镜头推近至受罚对手面前特写，越接近扣扳机推得越近
        const base = S.watch ? new THREE.Vector3(0, 1.9, 2.2) : new THREE.Vector3(0, 1.48, 0);
        const dir = faceW.clone().sub(base).normalize();
        camPosGoal.set(-dir.x * 0.35, 1.56, 1.38 - dir.z * 0.22 - aimK * 0.18);
        camLookGoal.copy(faceW);
        fovGoal = (39 - aimK * 6) * fovK;
        if (closeup && closeup.who === cur.who && t < closeup.until) {     // 4.7.3 出局慢镜头：再推近一点
          fovGoal -= 6 * fovK;
          camPosGoal.z -= 0.12;
        }
      }
    } else {
      // 轮到自己受罚：微微压低视角，第一人称右手左轮抬到眼前！
      fovGoal = (46 - aimK * 5) * fovK;
      camPosGoal.set(0, 1.50, 1.78);
      camLookGoal.set(0.14, 1.18, -0.35);
    }
    ra.cur = cur;
    ra.curLocal = local;
  } else if (S && S.phase === 'play' && S.turn && S.turn !== S.me) {
    const seat = seatMap.get(S.turn);
    if (seat) {
      camLookGoal.x += seat.pos.x * 0.14;
    }
  }

  const smooth = 1 - Math.exp(-dt * 5.8);
  camPosCur.lerp(camPosGoal, smooth);
  camLookCur.lerp(camLookGoal, smooth);
  camFovCur += (fovGoal - camFovCur) * smooth;
  if (Math.abs(camera.fov - camFovCur) > 0.02) {
    camera.fov = camFovCur;
    camera.updateProjectionMatrix();
  }

  // 镜头微震（喊骗子 / 扣扳机后坐力）
  shakeAmp = Math.max(0, shakeAmp - dt * 0.28);
  const sx = shakeAmp > 0.001 ? (Math.random() - 0.5) * shakeAmp : 0;
  const sy = shakeAmp > 0.001 ? (Math.random() - 0.5) * shakeAmp : 0;
  camera.position.set(camPosCur.x + sx, camPosCur.y + sy, camPosCur.z);
  camera.lookAt(camLookCur.x + sx * 0.6, camLookCur.y + sy * 0.6, camLookCur.z);

  // 红色中弹屏幕闪光淡出
  if (flashRed > 0.005) {
    flashRed = Math.max(0, flashRed - dt * 1.45);
    flashOverlay.style.opacity = flashRed.toFixed(3);
  } else if (flashOverlay.style.opacity !== '0') {
    flashOverlay.style.opacity = '0';
  }
  // 4.7.3 出局慢镜头的上下黑边
  const lbOn = !!(closeup && t < closeup.until);
  if (letterbox.classList.contains('show') !== lbOn) letterbox.classList.toggle('show', lbOn);
  if (closeup && t >= closeup.until + 1) closeup = null;

  // 心跳暗角脉冲
  if (heartPulse > 0.005 || heartVig.style.opacity !== '0') {
    heartPulse = Math.max(0, heartPulse - dt * 3.2);
    const v = rouletteAnim ? (0.25 + heartPulse * 0.55) : heartPulse * 0.5;
    heartVig.style.opacity = v < 0.01 ? '0' : v.toFixed(3);
  }

  // 第一人称自己双手 & 左轮动画
  if (fpHands) {
    const ud = fpHands.userData;
    const swX = Math.sin(t * 1.4) * 0.008;
    const swY = Math.cos(t * 1.9) * 0.006;
    ud.left.position.set(ud.baseLeft.x + swX, ud.baseLeft.y + swY, ud.baseLeft.z);
    const gud = ud.gun.userData;
    gud.flashMat.opacity = 0;
    gud.smokeMat.opacity = Math.max(0, gud.smokeMat.opacity - dt * 0.6);

    const myShot = rouletteAnim && rouletteAnim.cur && rouletteAnim.cur.who === S.me ? rouletteAnim.cur : null;
    if (myShot) {
      const el = rouletteAnim.curLocal;
      const fa = myShot.aimDur || rouletteAnim.shotAt;
      const lift = Math.min(1, el / 0.55);
      const ease = 1 - (1 - lift) * (1 - lift);
      const shiver = el > 0.9 && el < fa ? Math.sin(t * 48) * 0.008 : 0;
      ud.right.position.set(
        ud.baseRight.x - ease * 0.24 + shiver,
        ud.baseRight.y + ease * 0.24,
        ud.baseRight.z + ease * 0.14,
      );
      ud.right.rotation.set(0.16 + ease * 0.42, -0.35 - ease * 0.85, 0.14 - ease * 0.45);
      const spinEnd = Math.max(1.35, fa - 0.6);
      if (el < spinEnd) gud.cylinder.rotation.z += dt * Math.max(0, (spinEnd - el) * 15.0 / Math.max(1, spinEnd / 1.35));
      if (el >= fa && el < fa + 0.4) {
        const fk = (el - fa) / 0.4;
        const kick = Math.sin(Math.min(1, fk * 2.5) * Math.PI);
        ud.right.rotation.x += kick * (myShot.bang ? 0.45 : 0.12);
        if (myShot.bang) {
          gud.flashMat.opacity = Math.max(0, 1 - fk * 3.5);
          gud.flash.scale.setScalar(0.85 + fk * 1.4);
          if (fk < 0.2) { gud.smokeMat.opacity = 0.85; gud.smoke.scale.setScalar(0.35); }
        }
      }
    } else {
      ud.right.position.set(ud.baseRight.x - swX, ud.baseRight.y + swY, ud.baseRight.z);
      ud.right.rotation.set(0.16, -0.35, 0.14);
    }
  }

  // 所有对手角色朝向注视点（看向当前行动者或玩家自己）
  let gazeTarget = new THREE.Vector3(0, 1.52, 1.88);
  if (S && S.turn && S.turn !== S.me) {
    const activeSeat = seatMap.get(S.turn);
    if (activeSeat) gazeTarget = activeSeat.pos.clone().setY(1.48);
  }
  const seatsById = new Map((S && S.seats ? S.seats : []).map((x) => [x.id, x]));
  const ra = rouletteAnim;
  let shooterPos = null;
  if (ra && ra.cur) {
    const sh = seatMap.get(ra.cur.who);
    shooterPos = sh ? sh.pos.clone().setY(1.48) : new THREE.Vector3(0, 1.52, 1.88);
  }
  for (const [pid, entry] of seatMap) {
    const sInfo = seatsById.get(pid);
    const isAlive = sInfo ? !!sInfo.alive : true;
    const isTurn = !!(S && S.phase === 'play' && S.turn === pid);
    const mine = ra && ra.cur && ra.cur.who === pid;
    const curAimDur = (ra && ra.cur && ra.cur.aimDur) || (ra ? ra.shotAt : 2.5);
    const rState = mine ? { elapsed: ra.curLocal, bang: ra.cur.bang, fireAt: curAimDur } : null;
    const watchShot = (ra && ra.cur && !mine) ? { elapsed: ra.curLocal, bang: ra.cur.bang, fireAt: curAimDur } : null;
    const firedBang = !!(ra && ra.shots.some((x, i) => x.who === pid && x.bang && ra.fired.has(i)));
    // 4.7.4 响枪瞬间立刻进入淘汰动作（不再苦等 Python 推送 alive:false 吃掉特写时间）
    const visualAlive = (rState && rState.bang && rState.elapsed < curAimDur + 0.05) ? true : (firedBang ? false : isAlive);
    if (firedBang && entry.deadAt < 0) entry.deadAt = t;
    const dth = entry.char.userData.death;
    // 4.7.4 前 0.55s 慢放 0.45× 营造冲击感，随后恢复 1× 让 1.45s 特写内看清动作完整高潮
    if (dth) dth.rate = (closeup && closeup.who === pid && t < closeup.t0 + 0.55) ? 0.45 : 1;
    // 按动作实际进度 dth.el 演完再变幽灵，避免被慢动作拉长后提前强切
    const deathDone = dth && dth.style >= 0 ? dth.el >= deathDuration(dth.style) : (t - entry.deadAt > 1.4);
    if ((!isAlive || firedBang) && entry.deadAt >= 0 && deathDone && !(sInfo && sInfo.gone)) setGhost(entry.char, true);
    const lookAt = shooterPos && !mine ? shooterPos : ((pid === (S && S.turn)) ? new THREE.Vector3(0, 1.52, 1.88) : gazeTarget);
    animateCharacter(entry.char, t, dt, {
      isTurn, alive: visualAlive, lookTargetWorld: lookAt, rouletteState: rState, watchShot,
    });
  }

  // 桌面中央 3D 扑克牌飞行与逐张翻牌动画
  for (const tc of tableCards) {
    const kFly = Math.max(0, Math.min(1, (t - tc.t0) / 0.32));
    const ease = 1 - (1 - kFly) * (1 - kFly);
    tc.mesh.position.lerpVectors(tc.start, tc.dest, ease);
    tc.mesh.position.y += Math.sin(ease * Math.PI) * 0.14;
    if (tc.flipped) {
      const kf = Math.max(0, Math.min(1, (t - tc.flipT0) / 0.36));
      if (kf > 0.05 && !tc.flipSfxDone) {
        tc.flipSfxDone = true;
        sfx.cardFlip();
        if (tc.bad) shakeAmp = Math.max(shakeAmp, 0.045);
        if (tc.devil) { shakeAmp = Math.max(shakeAmp, 0.08); flashRed = Math.max(flashRed, 0.35); }
      }
      const fe = 1 - (1 - kf) * (1 - kf) * (1 - kf);
      tc.mesh.position.y = tc.dest.y + Math.sin(fe * Math.PI) * 0.12;
      // 负向绕 X 轴向镜头翻起（-(PI - 0.85)）：-Y 牌面朝上朝镜头正立面向玩家，K/Q/A 与「假牌!」完全正立清晰！
      tc.mesh.rotation.set(-fe * (Math.PI - 0.85), tc.rotY * (1 - fe), 0);
    } else {
      tc.mesh.rotation.set(0, tc.rotY, 0);
    }
  }
}

function updateTimer() {
  if (!S || S.phase !== 'play') return;
  const left = Math.max(0, timerLeft - (performance.now() - timerRecv) / 1000);
  const pct = Math.round(Math.max(0, Math.min(1, left / timerTotal)) * 720) / 2;   // 0.5° 一档，变了才写 DOM
  if (pct !== timerPct) {
    timerPct = pct;
    timerRing.style.setProperty('--pct', `${pct}deg`);
  }
  setText(timerVal, String(Math.ceil(left)));
  const urgent = left <= 6;
  if (timerRing.classList.contains('urgent') !== urgent) timerRing.classList.toggle('urgent', urgent);
}

function syncProjectedTags() {
  const sw = stage.clientWidth || 960;
  const sh = stage.clientHeight || 620;
  const tagW = new THREE.Vector3();
  for (const [, entry] of seatMap) {
    entry.char.userData.tagAnchor.getWorldPosition(tagW);
    const p = projectToScreen(tagW);
    // 4.6.2:角色在画面外(特写镜头时)就藏起名牌,不再被夹到屏幕角落
    if (!p.vis || p.x < -20 || p.x > sw + 20 || p.y < -20 || p.y > sh) {
      entry.tagEl.style.display = 'none';
      entry.bubbleEl.style.display = 'none';
      continue;
    }
    entry.tagEl.style.display = '';
    const tw = entry.tagEl.offsetWidth || 120;
    const th = entry.tagEl.offsetHeight || 42;
    const inCinema = S && (S.phase === 'reveal' || S.phase === 'drink');
    const funny = entry.funnyUntil && t < entry.funnyUntil;                 // 4.7.3 稀有礼花：「恭喜出局」
    const nearBanner = inCinema && Math.abs(p.x - sw * 0.5) < 320;
    const minTy = nearBanner ? (funny ? 156 : 122) : 64;                    // 4.7.4 避开顶栏与中央结果横幅
    const tx = Math.max(10, Math.min(sw - tw - 10, p.x - tw / 2));
    const ty = Math.max(minTy, Math.min(sh - th - 140, p.y - th));
    entry.tagEl.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px)`;

    if (funny || (entry.emoText && t < entry.emoUntil && !inCinema)) {
      setText(entry.bubbleEl, funny ? '🎉 恭喜出局！' : entry.emoText);
      setClass(entry.bubbleEl, funny ? 'seat-bubble funny' : 'seat-bubble');
      entry.bubbleEl.style.display = '';
      const bw = entry.bubbleEl.offsetWidth || 100;
      const bh = entry.bubbleEl.offsetHeight || 30;
      const bx = Math.max(10, Math.min(sw - bw - 10, p.x - bw / 2));
      const by = Math.max(nearBanner ? 118 : 62, ty - bh - 8);
      entry.bubbleEl.style.transform = `translate(${bx.toFixed(1)}px, ${by.toFixed(1)}px)`;
    } else {
      entry.bubbleEl.style.display = 'none';
    }
  }
  const myBub = $('myBubble');
  if (myEmoText && t < myEmoUntil) {
    myBub.textContent = myEmoText;
    myBub.classList.add('show');
  } else {
    myBub.classList.remove('show');
  }
}

function resize() {
  const w = Math.max(1, stage.clientWidth);
  const h = Math.max(1, stage.clientHeight);
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h, false);
  if (compat) return;                       // 兼容模式：直接渲染到屏幕，不建后期合成
  if (!composer) initComposer(w, h);
  else {
    composer.setSize(w, h);
    if (bloomPass) bloomPass.setSize(w, h);
    if (smaaPass) smaaPass.setSize(w, h);
  }
}
new ResizeObserver(resize).observe(stage);

let raf = 0;
let lastFrame = 0;
function loop(now) {
  raf = 0;
  if (paused) return;
  if (now - lastFrame < 30) { raf = requestAnimationFrame(loop); return; }  // 上限 ~33 FPS，低功耗高流畅
  lastFrame = now;
  const dt = Math.min(0.05, Math.max(0.001, (now - lastNow) / 1000));
  lastNow = now;
  t += dt;
  tavern.update(t, { bgm: sfx.bgmOn });
  updateCameraAndActors(dt);
  updateTimer();
  if (composer) composer.render();
  else renderer.render(scene, camera);
  syncProjectedTags();
  raf = requestAnimationFrame(loop);
}

window.LIAR3D = {
  apply(state) {
    applyState(state);
    if (!paused && !raf) {
      lastNow = performance.now();
      raf = requestAnimationFrame(loop);
    }
  },
  setMode(mode) {
    if (mode === 'paused') {
      paused = true;
      if (raf) { cancelAnimationFrame(raf); raf = 0; }
    } else {
      paused = false;
      lastNow = performance.now();
      if (!raf) raf = requestAnimationFrame(loop);
    }
  },
};

resize();
raf = requestAnimationFrame(loop);
send({ t: 'ready', webgl: true });
