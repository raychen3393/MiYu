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
import { buildAnthroCharacter, buildFirstPersonHands, animateCharacter } from './characters.js';
import { getCardTexture } from './textures.js';
import { createTavernSfx } from './sfx.js';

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

window.addEventListener('error', (ev) => send({ t: 'error', msg: String(ev.message || ev.error || 'error') }));
window.addEventListener('contextmenu', (ev) => ev.preventDefault());
window.addEventListener('dragstart', (ev) => ev.preventDefault());

let renderer;
try {
  renderer = new THREE.WebGLRenderer({ canvas, antialias: true, alpha: false, powerPreference: 'default' });
} catch (e) {
  send({ t: 'error', msg: 'WebGL 不可用：' + (e && e.message ? e.message : e) });
  throw e;
}
canvas.addEventListener('webglcontextlost', (ev) => { ev.preventDefault(); send({ t: 'lost' }); });
renderer.setPixelRatio(Math.min(1.5, window.devicePixelRatio || 1));
renderer.shadowMap.enabled = true;
renderer.shadowMap.type = THREE.PCFSoftShadowMap;
renderer.toneMapping = THREE.ACESFilmicToneMapping;
renderer.toneMappingExposure = 1.12;
renderer.outputColorSpace = THREE.SRGBColorSpace;

const Q = new URLSearchParams(location.search);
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
    const bad = rank !== tableRank && rank !== 'J';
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
  const R = 1.66;
  // 4.6.2:两侧收拢(以前 ±70° 坐在镜头边缘,只露半个身子)
  const angles = nOpponents === 1 ? [0]
    : nOpponents === 2 ? [-0.70, 0.70]
    : [-0.98, 0, 0.98];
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
  const opponents = (state.seats || []).filter((s) => s.id !== state.me);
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
      entry = { char, tagEl, bubbleEl, petKey: pKey, pos: new THREE.Vector3(), emoText: '', emoUntil: 0 };
      seatMap.set(s.id, entry);
    }
    const c = coords[idx] || coords[0];
    entry.pos.set(c.x, 0, c.z);
    entry.char.position.copy(entry.pos);
    entry.char.rotation.y = c.rotY;
    entry.char.userData.handCards.userData.setCount(s.alive ? (s.cards ?? 0) : 0);

    // 头顶发光铭牌（复刻图二 Bad Dog (0|6) 霓虹气质 + 剩余手牌数）
    const isTurn = state.phase === 'play' && state.turn === s.id;
    entry.tagEl.className = 'seat-tag' + (isTurn ? ' turn' : '') + (!s.alive ? ' dead' : '');
    const dispName = s.nick.length > 10 ? s.nick.slice(0, 9) + '…' : s.nick;
    const statusTxt = !s.alive ? (s.gone ? '已离开' : '💀 已出局') : `🃏 ${s.cards ?? 0}`;
    entry.tagEl.innerHTML = `<div class="st-name"></div><div class="st-meta">${cylinderSvg()}<span class="st-shot">(${s.drunk || 0}|6)</span><span class="st-cards">${statusTxt}</span></div>`;
    entry.tagEl.querySelector('.st-name').textContent = dispName;
  });

  for (const [pid, entry] of seatMap) {
    if (!keep.has(pid)) {
      seatGroup.remove(entry.char);
      entry.tagEl.remove();
      entry.bubbleEl.remove();
      seatMap.delete(pid);
    }
  }

  // 第一人称自己的双手（绑在相机上）
  const meSeat = (state.seats || []).find((s) => s.id === state.me);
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
let myEmoText = '';
let myEmoUntil = 0;
let logKey = '';
let rouletteAnim = null;   // { who, bang, t0, spinSfx, fireSfx, n }
let shakeAmp = 0;
let flashRed = 0;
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
  return rank === 'J' ? '王' : (rank === 'T' ? '10' : rank);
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
      empty.textContent = S.meAlive ? '手里没牌了 · 只能喊骗子' : '💀 你已出局 · 观战中';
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
        const sub = rank === 'J' ? '万能' : (rank === S.table ? '桌牌' : '');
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
btnMute.addEventListener('click', () => {
  muted = !muted;
  sfx.setMuted(muted);
  btnMute.textContent = muted ? '🔇' : '🔊';
});

function buildEmoteButtons(emotes) {
  if (emoGrid.children.length === emotes.length) return;
  emoGrid.innerHTML = '';
  emotes.forEach((txt, i) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.className = 'emo-btn';
    b.textContent = txt;
    b.addEventListener('click', () => send({ t: 'emote', e: i }));
    emoGrid.appendChild(b);
  });
}

function applyState(st) {
  if (!st || typeof st !== 'object') return;
  const prev = S;
  S = st;
  if (typeof st.muted === 'boolean') {
    muted = st.muted;
    sfx.setMuted(muted);
    btnMute.textContent = muted ? '🔇' : '🔊';
  }
  if (st.table) tavern.setTableRank(st.table);
  syncSeats(st);
  if (Array.isArray(st.emotes)) buildEmoteButtons(st.emotes);

  // 顶栏与提示文案
  const phaseTitle = {
    play: `第 ${st.round || 1} 轮`,
    reveal: `第 ${st.round || 1} 轮 · 翻牌检验`,
    drink: `第 ${st.round || 1} 轮 · 左轮轮盘`,
    over: '本局结束',
  }[st.phase] || '';
  topTitle.textContent = phaseTitle;
  topBadge.textContent = st.table ? `桌牌 ${cardLabel(st.table)}` : '';
  topBadge.className = `table-badge r-${st.table || 'K'}`;
  topHint.textContent = st.hint || '';

  // 倒计时环
  const left = Math.max(0, Number(st.left || 0));
  const total = Math.max(1, Number(st.total || 30));
  timerRing.style.display = st.phase === 'play' ? 'flex' : 'none';
  timerVal.textContent = String(Math.ceil(left));
  const pct = Math.max(0, Math.min(1, left / total));
  timerRing.style.setProperty('--pct', `${(pct * 360).toFixed(1)}deg`);
  timerRing.classList.toggle('urgent', left <= 6);

  // 左下角自己的弹巢状态
  const meSeat = (st.seats || []).find((x) => x.id === st.me);
  const myDrunk = meSeat ? (meSeat.drunk || 0) : 0;
  selfHud.innerHTML = `${cylinderSvg()}<span>我的弹巢 <b>${myDrunk} / 6</b>${st.meAlive ? '' : ' · 💀 已出局'}</span>`;
  selfHud.className = 'self-hud' + (!st.meAlive ? ' dead' : (myDrunk >= 4 ? ' danger' : ''));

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
    const rSig = `${st.round}|${st.rev.by}|${st.rev.caller}`;
    if (rSig !== lastRevSig) {
      lastRevSig = rSig;
      const callerSeat = seatMap.get(st.rev.caller);
      if (callerSeat) callerSeat.char.userData.accusePulse = 1.0;
      startRevealCards(st.rev.cards, st.rev.t || st.table, t);
      sfx.liarCall();
      shakeAmp = 0.028;
    }
    const verdict = st.rev.lie
      ? `🚨 有假牌！${st.rev.byNick} 露馅了，准备接受轮盘惩罚！`
      : `✅ 全是真的！${st.rev.callerNick} 喊错了，准备接受轮盘惩罚！`;
    banner.textContent = verdict;
    banner.className = 'banner show ' + (st.rev.lie ? 'red' : 'green');
  } else if (st.phase === 'drink' && st.drink) {
    const dSig = `${st.round}|${st.drink.who}|${st.drink.n}`;
    if (dSig !== lastDrinkSig) {
      lastDrinkSig = dSig;
      rouletteAnim = {
        who: st.drink.who,
        whoNick: st.drink.whoNick,
        bang: !!st.drink.chili,
        n: st.drink.n || 1,
        t0: t,
        spinSfx: false,
        fireSfx: false,
      };
    }
  } else {
    rouletteAnim = null;
    banner.className = 'banner';
  }

  // 表情气泡同步
  for (const e of st.emo || []) {
    if (e.n > seenEmoN) {
      seenEmoN = e.n;
      const txt = (st.emotes && st.emotes[e.e]) || '';
      if (!txt) continue;
      if (e.by === st.me) {
        myEmoText = txt;
        myEmoUntil = t + 3.2;
      } else {
        const seat = seatMap.get(e.by);
        if (seat) {
          seat.emoText = txt;
          seat.emoUntil = t + 3.2;
        }
      }
    }
  }

  // 牌桌记录抽屉更新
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
  if (dock) dock.classList.toggle('cinema', st.phase === 'reveal' || st.phase === 'drink');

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
  const fovBase = baseFov();
  const fovK = fovBase / 50;
  let fovGoal = fovBase;
  camPosGoal.set(0 + mouseNx * 0.08, 1.54 - mouseNy * 0.04, 1.88);
  camLookGoal.set(mouseNx * 0.36, 1.14 - mouseNy * 0.14, -0.38);

  // 动态事件运镜
  if (S && S.phase === 'reveal') {
    fovGoal = 42 * fovK;
    camPosGoal.set(0, 1.56, 1.15);
    camLookGoal.set(0, tavern.TABLE_Y + 0.20, 0.06);
  } else if (rouletteAnim) {
    const el = t - rouletteAnim.t0;
    if (!rouletteAnim.spinSfx && el >= 0.25) {
      rouletteAnim.spinSfx = true;
      sfx.cylinderSpin();
    }
    if (el < 1.95) {
      banner.textContent = `🔫 ${rouletteAnim.whoNick} 扣动第 ${rouletteAnim.n} / 6 发……`;
      banner.className = 'banner show warn';
    } else if (!rouletteAnim.fireSfx) {
      rouletteAnim.fireSfx = true;
      if (rouletteAnim.bang) {
        sfx.bang();
        shakeAmp = 0.11;
        flashRed = 0.85;
        banner.textContent = `💥 砰！${rouletteAnim.whoNick} 中弹了，出局！`;
        banner.className = 'banner show red';
      } else {
        sfx.dryClick();
        shakeAmp = 0.022;
        banner.textContent = `😮‍💨 咔哒……空弹！${rouletteAnim.whoNick} 逃过一劫`;
        banner.className = 'banner show green';
      }
    }
    if (rouletteAnim.who !== S.me) {
      const seat = seatMap.get(rouletteAnim.who);
      if (seat) {
        const faceW = new THREE.Vector3();
        seat.char.userData.faceAnchor.getWorldPosition(faceW);
        // 镜头推近至受罚对手面前特写
        const dir = faceW.clone().sub(new THREE.Vector3(0, 1.48, 0)).normalize();
        camPosGoal.set(-dir.x * 0.35, 1.56, 1.38 - dir.z * 0.22);
        camLookGoal.copy(faceW);
        fovGoal = 39 * fovK;
      }
    } else {
      // 轮到自己受罚：微微压低视角，第一人称右手左轮抬到眼前！
      fovGoal = 46 * fovK;
      camPosGoal.set(0, 1.50, 1.78);
      camLookGoal.set(0.14, 1.18, -0.35);
    }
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

  // 第一人称自己双手 & 左轮动画
  if (fpHands) {
    const ud = fpHands.userData;
    const swX = Math.sin(t * 1.4) * 0.008;
    const swY = Math.cos(t * 1.9) * 0.006;
    ud.left.position.set(ud.baseLeft.x + swX, ud.baseLeft.y + swY, ud.baseLeft.z);
    const gud = ud.gun.userData;
    gud.flashMat.opacity = 0;
    gud.smokeMat.opacity = Math.max(0, gud.smokeMat.opacity - dt * 0.6);

    if (rouletteAnim && rouletteAnim.who === S.me) {
      const el = t - rouletteAnim.t0;
      const lift = Math.min(1, el / 0.55);
      const ease = 1 - (1 - lift) * (1 - lift);
      const shiver = el > 0.9 && el < 1.95 ? Math.sin(t * 48) * 0.008 : 0;
      ud.right.position.set(
        ud.baseRight.x - ease * 0.24 + shiver,
        ud.baseRight.y + ease * 0.24,
        ud.baseRight.z + ease * 0.14,
      );
      ud.right.rotation.set(0.16 + ease * 0.42, -0.35 - ease * 0.85, 0.14 - ease * 0.45);
      if (el < 1.35) gud.cylinder.rotation.z += dt * Math.max(0, (1.35 - el) * 15.0);
      if (el >= 1.95 && el < 2.35) {
        const fk = (el - 1.95) / 0.4;
        const kick = Math.sin(Math.min(1, fk * 2.5) * Math.PI);
        ud.right.rotation.x += kick * (rouletteAnim.bang ? 0.45 : 0.12);
        if (rouletteAnim.bang) {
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
  for (const [pid, entry] of seatMap) {
    const sInfo = seatsById.get(pid);
    const isAlive = sInfo ? !!sInfo.alive : true;
    const isTurn = !!(S && S.phase === 'play' && S.turn === pid);
    const rState = (rouletteAnim && rouletteAnim.who === pid)
      ? { elapsed: t - rouletteAnim.t0, bang: rouletteAnim.bang }
      : null;
    // 在刚刚中弹还没切换新轮前，保持倒下动画流畅衔接
    const visualAlive = (rState && rState.bang && rState.elapsed < 2.02) ? true : isAlive;
    const lookAt = (pid === (S && S.turn)) ? new THREE.Vector3(0, 1.52, 1.88) : gazeTarget;
    animateCharacter(entry.char, t, dt, {
      isTurn, alive: visualAlive, lookTargetWorld: lookAt, rouletteState: rState,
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
    const tx = Math.max(10, Math.min(sw - tw - 10, p.x - tw / 2));
    const ty = Math.max(58, Math.min(sh - th - 140, p.y - th));
    entry.tagEl.style.transform = `translate(${tx.toFixed(1)}px, ${ty.toFixed(1)}px)`;

    const inCinema = S && (S.phase === 'reveal' || S.phase === 'drink');
    if (entry.emoText && t < entry.emoUntil && !inCinema) {
      entry.bubbleEl.textContent = entry.emoText;
      entry.bubbleEl.style.display = '';
      const bw = entry.bubbleEl.offsetWidth || 100;
      const bh = entry.bubbleEl.offsetHeight || 30;
      const bx = Math.max(10, Math.min(sw - bw - 10, p.x - bw / 2));
      const by = Math.max(56, ty - bh - 8);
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
  tavern.update(t);
  updateCameraAndActors(dt);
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
