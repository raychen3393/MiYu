// 萌宠小农场 3D 卡通画面 · 场景装配（由软件推送的画面状态驱动）
// 场景是时间 t 的纯函数：动作都记录为「事件 + 起始时刻」，任意时刻都能冻结、重放、截图比对。
import * as THREE from 'three';
import { CAM_DIR, TAU, rand } from './kit.js';
import { CROP_BY_ID, buildCrop, animateCrop } from './crops.js';
import {
  SOILS, plotCenter, fieldHalf, FIELD, MOUND_TOP, buildSlab, buildFieldBed, buildMound, buildCottage, buildFountain,
  buildGoldMill, buildStarHouse, buildWaterwheel, buildScarecrow, buildFence, buildPath, buildSign, buildPetHouse,
  buildTree, buildBush, buildPond, buildLantern, buildHaystack,
} from './props.js';
import { buildPet, animatePet, SPECIES } from './pets.js';

const LIGHTING = {
  day: {
    sunny: { key: [0xfff6e8, 2.45], hemi: [0xdff1ff, 0x9bc27a, 1.55], fill: [0xcfe3ff, 0.72], sky: ['#bfe6ff', '#effaff'] },
    bright: { key: [0xffefd0, 2.75], hemi: [0xe8f4ff, 0xa8c97a, 1.6], fill: [0xffe8c7, 0.7], sky: ['#9fd8ff', '#fff6dc'] },
    dew: { key: [0xf0fbff, 2.15], hemi: [0xd3f9f5, 0x8cc5a0, 1.75], fill: [0xc5f6fa, 0.8], sky: ['#c3ece9', '#f1fbf8'] },
    drought: { key: [0xffd49a, 2.85], hemi: [0xffe8c7, 0xc9a86a, 1.35], fill: [0xffd8a8, 0.6], sky: ['#ffd7a3', '#fff3df'] },
  },
  night: {
    sunny: { key: [0xa9bcff, 0.85], hemi: [0x4a5a9a, 0x24331f, 0.85], fill: [0x7f8fe8, 0.42], sky: ['#18213f', '#3a4a7c'] },
    bright: { key: [0xb4c4ff, 0.9], hemi: [0x52619e, 0x283622, 0.9], fill: [0x8a98ea, 0.42], sky: ['#1a2446', '#40538a'] },
    dew: { key: [0xa5d8ff, 0.8], hemi: [0x3f6a8a, 0x1f3328, 0.9], fill: [0x74c0fc, 0.42], sky: ['#13283a', '#2f5870'] },
    drought: { key: [0xc0a8ff, 0.8], hemi: [0x5a4a7a, 0x332a1f, 0.8], fill: [0xb197fc, 0.4], sky: ['#241a3a', '#57406e'] },
  },
};

// ---------------------------------------------------------------- 路径工具（按距离采样，朝向前后看）
export function makePath(points, speed, tStart) {
  const pts = points.map(p => (p.isVector3 ? p.clone() : new THREE.Vector3(p[0], 0, p[1])));
  const cum = [0];
  for (let i = 1; i < pts.length; i++) cum.push(cum[i - 1] + pts[i].distanceTo(pts[i - 1]));
  const length = cum[cum.length - 1];
  const at = (d) => {
    d = Math.max(0, Math.min(length, d));
    let i = 1;
    while (i < cum.length - 1 && cum[i] < d) i++;
    const seg = cum[i] - cum[i - 1] || 1;
    return pts[i - 1].clone().lerp(pts[i], (d - cum[i - 1]) / seg);
  };
  return {
    pts, cum, length, speed, tStart, tEnd: tStart + length / speed, at,
    sample(t) {
      const d = Math.max(0, Math.min(length, (t - tStart) * speed));
      const a = at(d - 0.18);
      const b = at(d + 0.18);
      return { pos: at(d), heading: Math.atan2(b.x - a.x, b.z - a.z), dist: d, done: d >= length };
    },
    timeAtVertex(i) { return tStart + cum[i] / speed; },
  };
}

const STRIDE_K = TAU / 0.34;
const HOME = [3.4, -0.3];

function buildPatrol(dim) {
  const hx = fieldHalf(dim) + 0.5;
  const front = FIELD.z0 + fieldHalf(dim) + 0.55;
  const P = [HOME, [hx, FIELD.z0 + 0.3], [hx, front - 0.25], [1.0, front], [-0.6, front]];
  const out = makePath(P, 0.55, 0);
  const back = makePath([...P].reverse(), 0.55, 0);
  const segs = [
    { kind: 'idle', dur: 6, pos: out.pts[0], heading: Math.atan2(CAM_DIR.x, CAM_DIR.z) - 0.4, sit: 1 },
    { kind: 'walk', path: out, dur: out.length / out.speed },
    { kind: 'idle', dur: 4, pos: out.pts[out.pts.length - 1], heading: Math.PI, sit: 0, sniff: true },
    { kind: 'walk', path: back, dur: back.length / back.speed },
  ];
  let total = 0;
  for (const s of segs) { s.t0 = total; total += s.dur; }
  return { segs, total, home: out.pts[0], front };
}

// ---------------------------------------------------------------- 主体
export function createWorld(K) {
  const scene = new THREE.Scene();
  const reg = { nights: [], lights: [], halos: [] };
  reg.night = (m, d, n) => reg.nights.push({ m, d, n });
  reg.light = (l, d, n) => reg.lights.push({ l, d, n });
  reg.haloNight = (h, d, n) => reg.halos.push({ h, d, n });

  // 灯光（stroked-toon 起始值：主光 2.55 / 半球 1.55 / 补光 0.72）
  const key = new THREE.DirectionalLight(0xfff4e0, 2.55);
  key.position.set(5.5, 11, 6.5);
  key.castShadow = true;
  key.shadow.mapSize.set(2048, 2048);
  const sc = key.shadow.camera;
  sc.left = -8; sc.right = 8; sc.top = 8; sc.bottom = -8; sc.near = 2; sc.far = 30;
  key.shadow.bias = -0.0004;
  key.shadow.normalBias = 0.025;
  scene.add(key);
  scene.add(key.target);
  const hemi = new THREE.HemisphereLight(0xdff1ff, 0x9bc27a, 1.55);
  scene.add(hemi);
  const fill = new THREE.DirectionalLight(0xcfe3ff, 0.72);
  fill.position.set(-7, 5, -4);
  scene.add(fill);

  scene.add(buildSlab(K));
  const animated = [];
  const billboards = [];
  const addDecor = (g, x, z, ry = 0) => {
    g.position.set(x, 0, z);
    g.rotation.y = ry;
    scene.add(g);
    if (g.userData.anim) animated.push(g);
    if (g.userData.billboards) billboards.push(...g.userData.billboards);
    return g;
  };
  addDecor(buildTree(K, 1, 1, 0xff6b6b), 4.5, -3.3);
  addDecor(buildTree(K, 0.8, 2), -4.9, -3.85);
  addDecor(buildTree(K, 0.72, 3, 0xffa94d), 4.85, 3.0);
  addDecor(buildTree(K, 0.62, 4), 0.7, -3.9);
  addDecor(buildHaystack(K), 2.1, -3.25, 0.3);
  addDecor(buildBush(K, 1, 0xff8fa3), 1.6, 3.95);
  addDecor(buildBush(K, 2, 0xffd43b), 3.45, 3.85, 0.4);
  addDecor(buildBush(K, 3, 0xffffff), -0.5, 4.05, -0.2);
  addDecor(buildPond(K), -4.15, 2.95);
  const petHouse = addDecor(buildPetHouse(K), 3.85, -0.85, -0.64);
  const sign = addDecor(buildSign(K), -2.55, 3.8, 0.62);
  addDecor(buildLantern(K, reg), -3.55, -1.5);
  addDecor(buildLantern(K, reg), -1.45, 2.95);

  // ---------------------------------------------------------------- 可切换装饰
  const slots = { house: null, landmark: null, prop: null, stream: null, fence: null, path: null, bed: null };
  const swap = (slot, g, x = 0, z = 0, ry = 0) => {
    const old = slots[slot];
    if (old) {
      scene.remove(old);
      const i = animated.indexOf(old);
      if (i >= 0) animated.splice(i, 1);
      for (const b of old.userData.billboards || []) {
        const j = billboards.indexOf(b);
        if (j >= 0) billboards.splice(j, 1);
      }
    }
    slots[slot] = g ? addDecor(g, x, z, ry) : null;
  };
  const cur = { house: null, prop: null, fence: null, path: null, dim: 0, pet: '', sign: '', night: null, weather: '' };

  // 房屋位：未装备 = 茅草小屋；田园小屋 = 红瓦小屋；喷泉 / 黄金风车 = 茅草小屋 + 后方地标；星空温室替换小屋
  function setHouse(id) {
    if (id === cur.house) return;
    cur.house = id;
    if (id === 'star_house') swap('house', buildStarHouse(K, reg), -3.7, -2.85, 0.5);
    else swap('house', buildCottage(K, reg, { thatch: id !== 'cottage' }), -3.7, -2.85, 0.5);
    if (id === 'fountain') swap('landmark', buildFountain(K, reg), -1.35, -3.2, 0);
    else if (id === 'gold_mill') swap('landmark', buildGoldMill(K, reg), -1.45, -3.35, 0.35);
    else swap('landmark', null);
    applyLighting();
  }
  function setProp(id) {
    if (id === cur.prop) return;
    cur.prop = id;
    if (id === 'waterwheel') {
      const stream = new THREE.Group();
      stream.add(K.mesh(K.box(0.5, 0.04, 2.55, 0.02), K.toon(0x74c0fc, { outline: false }), 0, 0.005, 0, { shadow: false }));
      const st = K.toon(0xd9d2c5);
      for (let i = 0; i < 10; i++) stream.add(K.mesh(K.sph(0.08, 8, 6), st, (i % 2 ? 0.3 : -0.3), 0.02, -1.2 + Math.floor(i / 2) * 0.6, { s: [1.2, 0.5, 1] }));
      swap('stream', stream, -4.4, 1.05, -0.12);
      swap('prop', buildWaterwheel(K), -4.42, 0.55, 0.66);
    } else {
      swap('stream', null);
      swap('prop', id === 'scarecrow' ? buildScarecrow(K) : null, -3.65, 1.05, 0.6);
    }
  }
  function setFence(on) { if (on !== cur.fence) { cur.fence = on; swap('fence', on ? buildFence(K) : null); } }
  function setPath(on) { if (on !== cur.path) { cur.path = on; swap('path', on ? buildPath(K) : null); } }

  // ---------------------------------------------------------------- 农田
  const plotRoot = new THREE.Group();
  scene.add(plotRoot);
  const plots = [];
  const hitboxes = [];
  const hitM = new THREE.MeshBasicMaterial({ visible: false });
  hitM.userData.outlineParameters = { visible: false };
  const ring = K.mesh(K.tor(0.56, 0.028, 40), K.flat(0xffffff), 0, MOUND_TOP + 0.02, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
  ring.visible = false;
  plotRoot.add(ring);
  const selRing = K.mesh(K.tor(0.6, 0.035, 40), K.flat(0xffd43b), 0, MOUND_TOP + 0.03, 0, { r: [Math.PI / 2, 0, 0], shadow: false });
  selRing.visible = false;
  plotRoot.add(selRing);

  function ensurePlots(n) {
    while (plots.length < n) {
      const i = plots.length;
      const g = new THREE.Group();
      plotRoot.add(g);
      const hb = new THREE.Mesh(K.box(1.06, 0.6, 1.06, 0.02), hitM);
      hb.position.y = 0.3;
      hb.userData.plot = i;
      g.add(hb);
      hitboxes.push(hb);
      plots.push({ idx: i, group: g, hit: hb, mound: null, crop: null, moundKey: '', cropKey: '', st: null, lift: 0, bounceAt: -9 });
    }
    plots.forEach((pl, i) => {
      const on = i < n;
      pl.group.visible = on;
      pl.hit.userData.plot = on ? i : -1;
    });
  }

  const S = {
    state: null, hover: -1, events: [], chase: null, patrol: buildPatrol(4), patrolT: 0, nextId: 1, lastT: 0,
  };

  function syncPlot(pl) {
    const st = pl.st;
    const mk = `${st.soil}|${!!st.locked}|${st.lockLv || 0}|${!!st.watered}|${st.fert || ''}`;
    if (mk !== pl.moundKey) {
      if (pl.mound) pl.group.remove(pl.mound);
      pl.mound = buildMound(K, SOILS[st.soil] ? st.soil : 'normal', { locked: !!st.locked, lockLv: st.lockLv || 0, watered: !!st.watered, fert: st.fert || '' });
      pl.group.add(pl.mound);
      pl.moundKey = mk;
    }
    const spec = st.crop ? CROP_BY_ID[st.crop] : null;
    const ck = st.locked || !spec ? '' : `${st.crop}|${st.stage}|${st.form}|${!!st.withered}`;
    if (ck !== pl.cropKey) {
      if (pl.crop) pl.group.remove(pl.crop);
      pl.crop = null;
      if (ck) {
        pl.crop = buildCrop(K, spec, { stage: st.stage, form: st.form || 'normal', withered: !!st.withered, soilTop: (SOILS[st.soil] || SOILS.normal).top });
        pl.crop.position.y = MOUND_TOP;
        pl.group.add(pl.crop);
      }
      pl.cropKey = ck;
    }
  }

  // ---------------------------------------------------------------- 画面状态（来自软件）
  function apply(state) {
    S.state = state;
    const dim = state.grid === 3 ? 3 : 4;
    if (dim !== cur.dim) {
      cur.dim = dim;
      swap('bed', buildFieldBed(K, dim));
      S.patrol = buildPatrol(dim);
      S.patrolT = 0;
    }
    const list = Array.isArray(state.plots) ? state.plots : [];
    ensurePlots(list.length);
    list.forEach((p, i) => {
      const pl = plots[i];
      pl.st = p;
      pl.group.position.copy(plotCenter(p.r, p.c, dim));
      syncPlot(pl);
    });
    const d = state.decor || {};
    setHouse(d.house || '');
    setProp(d.prop || '');
    setFence(!!d.fence);
    setPath(!!d.path);
    const species = (state.pet && SPECIES[state.pet.species] && state.pet.species !== 'raccoon') ? state.pet.species : 'cat';
    if (species !== cur.pet) setPet(species);
    if ((state.sign || '') !== cur.sign) { cur.sign = state.sign || ''; sign.userData.setText(cur.sign); }
    if (!!state.night !== cur.night || (state.weather || 'sunny') !== cur.weather) {
      cur.night = !!state.night;
      cur.weather = LIGHTING.day[state.weather] ? state.weather : 'sunny';
      applyLighting();
    }
  }

  function applyLighting() {
    const L = LIGHTING[cur.night ? 'night' : 'day'][cur.weather || 'sunny'];
    key.color.setHex(L.key[0]); key.intensity = L.key[1];
    hemi.color.setHex(L.hemi[0]); hemi.groundColor.setHex(L.hemi[1]); hemi.intensity = L.hemi[2];
    fill.color.setHex(L.fill[0]); fill.intensity = L.fill[1];
    key.position.set(cur.night ? -4 : 5.5, 11, cur.night ? 7 : 6.5);
    for (const { m, d, n } of reg.nights) m.emissiveIntensity = cur.night ? n : d;
    for (const { l, d, n } of reg.lights) l.intensity = cur.night ? n : d;
    for (const { h, d, n } of reg.halos) h.material.opacity = cur.night ? n : d;
  }

  // ---------------------------------------------------------------- 萌宠、小偷、金币
  let pet = null;
  function setPet(id) {
    if (pet) scene.remove(pet);
    cur.pet = id;
    pet = buildPet(K, id);
    scene.add(pet);
  }
  setPet('cat');
  const thief = buildPet(K, 'raccoon');
  thief.visible = false;
  scene.add(thief);
  const coin = new THREE.Group();
  coin.add(K.mesh(K.cyl(0.07, 0.07, 0.025, 18), K.toon(0xffd43b), 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
  coin.add(K.mesh(K.cyl(0.045, 0.045, 0.03, 14), K.toon(0xfab005, { outline: false }), 0, 0, 0, { r: [Math.PI / 2, 0, 0] }));
  coin.visible = false;
  scene.add(coin);

  function patrolPose(pt, t) {
    const P = S.patrol;
    const local = ((pt % P.total) + P.total) % P.total;
    let distBefore = 0;
    for (const s of P.segs) {
      if (local < s.t0 + s.dur || s === P.segs[P.segs.length - 1]) {
        if (s.kind === 'idle') {
          return { pos: s.pos.clone(), heading: s.heading, move: 0, sit: s.sit, phase: distBefore * STRIDE_K, look: s.sniff ? Math.sin(t * 1.2) * 0.5 : 0, rest: true };
        }
        const smp = s.path.sample(s.path.tStart + (local - s.t0));
        const ease = Math.min(1, (local - s.t0) / 0.35, (s.t0 + s.dur - local) / 0.35);
        return { pos: smp.pos, heading: smp.heading, move: Math.max(0.15, ease), sit: 0, phase: (distBefore + smp.dist) * STRIDE_K, rest: false };
      }
      if (s.kind === 'walk') distBefore += s.path.length;
    }
    return { pos: P.home.clone(), heading: 0, move: 0, sit: 1, phase: 0, rest: true };
  }

  function pickTarget() {
    const list = S.state && Array.isArray(S.state.plots) ? S.state.plots : [];
    let best = null;
    for (const p of list) {
      if (!p.crop || p.locked || p.withered || p.stage !== 3) continue;
      const score = p.c * 10 + p.r;
      if (!best || score > best.score) best = { p, score };
    }
    if (best) return best.p;
    return list.length ? list[list.length - 1] : { r: 0, c: 0 };
  }

  // 追贼：sp = 看家萌宠物种，host = 是否我家萌宠抓到别人（否则是我去偷被抓）
  function chase(t, { sp = 'cat', gname = '守护宠', thief: thiefNick = '小偷', fine = 0, host = true } = {}) {
    if (S.chase && t < S.chase.tEnd) return false;
    const dim = cur.dim || 4;
    const tgt = pickTarget();
    const tp = plotCenter(tgt.r, tgt.c, dim);
    const edge = fieldHalf(dim) + 0.38;
    const A = new THREE.Vector3(Math.max(tp.x + 0.62, edge), 0, tp.z);
    const tA = t + 0.35;
    const C = new THREE.Vector3(3.6, 0, -2.5);
    const flee = makePath([A, [3.1, -1.4], C, [4.3, -3.5], [4.6, -4.05]], 1.75, tA + 0.9);
    const tCoin = flee.timeAtVertex(2);
    const pAlert = patrolPose(S.patrolT, t);
    const petStart = pAlert.pos;
    const detour = petStart.z > S.patrol.front - 0.6 && petStart.x < edge ? [[edge + 0.12, S.patrol.front - 0.25]] : [];
    const chaseP = makePath([petStart, ...detour, A.clone().add(new THREE.Vector3(0.12, 0, 0.38)), [3.1, -1.4], C, [4.25, -3.45]], 1.5, tA + 0.95);
    const tPickup = chaseP.timeAtVertex(3 + detour.length);
    const tBark = chaseP.tEnd;
    const home = S.patrol.home;
    const back = makePath([[4.25, -3.45], [3.9, -2.2], [home.x, home.z]], 0.6, tBark + 1.3);
    S.chase = {
      t0: t, ti: Number.isInteger(tgt.i) ? tgt.i : -1, tp, A, tA, flee, chaseP, back, tCoin, tPickup, tBark, pAlert,
      jump0: flee.tEnd, jump1: flee.tEnd + 0.75, tEnd: back.tEnd + 0.2, host,
    };
    if (SPECIES[sp] && sp !== 'raccoon' && sp !== cur.pet) setPet(sp);
    const nm = (v, n) => String(v || '').slice(0, n);
    push({ t0: tA + 0.45, kind: 'pop', text: '-1 份', pos: tp.clone().setY(1.2), color: '#ff6b6b' });
    push({ t0: tA + 0.4, kind: 'petpop', text: `💢 ${nm(gname, 10)}：站住！`, color: '#ff6b6b', big: true });
    push({ t0: flee.tStart + 0.2, kind: 'thiefpop', text: `💦 ${nm(thiefNick, 10)}：救命 -${Math.max(0, fine | 0)}💰！`, color: '#ffd43b' });
    push({ t0: tPickup, kind: 'pop', text: host ? `赔偿 +${Math.max(0, fine | 0)}💰` : `罚款 -${Math.max(0, fine | 0)}💰`, pos: C.clone().setY(0.9), color: host ? '#fab005' : '#ff8787', big: true });
    push({ t0: tBark, kind: 'petpop', text: '赶跑啦！', color: '#ffffff', big: true });
    return true;
  }

  function push(e) { e.id = S.nextId++; S.events.push(e); }

  // 地块飘字 / 迸发（软件端 trigger_plot_fx）
  function fx(t, { i = 0, text = '', col = '#FFD43B', burst = false, big = false } = {}) {
    const pl = plots[i];
    if (!pl || !pl.group.visible) return;
    pl.bounceAt = t;
    const top = pl.group.position.clone().setY(1.1);
    if (text) push({ t0: t, kind: 'pop', text: String(text).slice(0, 40), pos: top, color: col, big: !!big });
    if (burst) push({ t0: t, kind: 'burst', pos: top.clone().setY(0.6), color: new THREE.Color(col).getHex(), n: big ? 18 : 10, coins: !!big });
  }

  // ---------------------------------------------------------------- 粒子（实例化，纯 t 函数）
  const pM = new THREE.MeshBasicMaterial({ color: 0xffffff });
  pM.userData.outlineParameters = { visible: false };
  const NP = 260;
  const particles = new THREE.InstancedMesh(K.sph(0.05, 8, 6), pM, NP);
  particles.frustumCulled = false;
  const tmpC = new THREE.Color(0xffffff);
  for (let i = 0; i < NP; i++) particles.setColorAt(i, tmpC);
  particles.count = 0;
  scene.add(particles);
  const dummy = new THREE.Object3D();
  const burstCols = [0xffd43b, 0xff6b8a, 0x51cf66, 0x74c0fc, 0xcc5de8];

  function writeParticle(i, x, y, z, s, sy, color) {
    dummy.position.set(x, y, z);
    dummy.scale.set(s, sy, s);
    dummy.rotation.set(0, 0, 0);
    dummy.updateMatrix();
    particles.setMatrixAt(i, dummy.matrix);
    tmpC.set(color);
    particles.setColorAt(i, tmpC);
  }

  function updateParticles(t) {
    let n = 0;
    for (const e of S.events) {
      const dt = t - e.t0;
      if (dt < 0 || e.kind !== 'burst' || dt >= 1.2) continue;
      for (let k = 0; k < e.n && n < NP; k++) {
        const a = (k / e.n) * TAU + e.id;
        const sp = 1.0 + rand(k + e.id) * 0.9;
        const vy = 2.2 + rand(k * 3 + e.id) * 1.2;
        const y = e.pos.y + vy * dt - 4.6 * dt * dt;
        const s = (e.coins ? 1.1 : 0.85) * (1 - dt / 1.2);
        const col = e.coins ? burstCols[k % burstCols.length] : (k % 3 === 0 ? 0xfff3bf : e.color);
        writeParticle(n++, e.pos.x + Math.cos(a) * sp * dt, Math.max(0.25, y), e.pos.z + Math.sin(a) * sp * dt, s, s, col);
      }
    }
    if (cur.weather === 'dew') {
      for (let k = 0; k < 110 && n < NP; k++) {
        const u = (t * (0.32 + rand(k) * 0.15) + rand(k * 5.1)) % 1;
        writeParticle(n++, (rand(k * 1.7) * 2 - 1) * 5.2, 4.2 - u * 4.1, (rand(k * 2.3) * 2 - 1) * 4.3, 0.38, 1.7, cur.night ? 0x9fd6ff : 0xc5f6fa);
      }
    } else if (cur.weather === 'drought') {
      for (let k = 0; k < 40 && n < NP; k++) {
        const u = (t * 0.08 + rand(k * 3.3)) % 1;
        writeParticle(n++, (rand(k * 1.9) * 2 - 1) * 5 + Math.sin(t * 0.7 + k) * 0.2, 0.2 + u * 2.4, (rand(k * 2.7) * 2 - 1) * 4.1, 0.35, 0.35, 0xffc078);
      }
    } else if (cur.weather === 'bright' && !cur.night) {
      for (let k = 0; k < 24 && n < NP; k++) {
        const u = (t * 0.05 + rand(k * 7.7)) % 1;
        const glow = 0.5 + 0.5 * Math.sin(t * 2 + k);
        writeParticle(n++, (rand(k * 3.9) * 2 - 1) * 4.8, 0.4 + u * 2.6, (rand(k * 5.3) * 2 - 1) * 4.0, 0.28 * glow, 0.28 * glow, 0xfff3bf);
      }
    }
    if (cur.night) {
      for (let k = 0; k < 34 && n < NP; k++) {
        const x = (rand(k * 4.1) * 2 - 1) * 4.8 + Math.sin(t * 0.5 + k) * 0.35;
        const z = (rand(k * 6.3) * 2 - 1) * 4.0 + Math.cos(t * 0.43 + k * 2) * 0.35;
        const y = 0.5 + rand(k * 8.8) * 1.4 + Math.sin(t * 0.9 + k) * 0.15;
        const glow = 0.4 + 0.6 * (0.5 + 0.5 * Math.sin(t * 3 + k * 1.3));
        writeParticle(n++, x, y, z, 0.42 * glow, 0.42 * glow, 0xd8f5a2);
      }
    }
    particles.count = n;
    particles.instanceMatrix.needsUpdate = true;
    if (particles.instanceColor) particles.instanceColor.needsUpdate = true;
  }

  // ---------------------------------------------------------------- 逐帧
  function update(t, dt, camera, active) {
    S.lastT = t;
    if (active) S.patrolT += dt;
    for (const g of animated) g.userData.anim(t);
    for (const b of billboards) b.quaternion.copy(camera.quaternion);

    const ch = S.chase && t >= S.chase.t0 && t <= S.chase.tEnd ? S.chase : null;
    if (S.chase && t > S.chase.tEnd) { S.chase = null; S.patrolT = 0; }

    const st = S.state;
    const nShow = st && Array.isArray(st.plots) ? st.plots.length : 0;
    for (let i = 0; i < nShow; i++) {
      const pl = plots[i];
      const target = S.hover === i ? 0.035 : 0;
      pl.lift += (target - pl.lift) * 0.3;
      pl.group.position.y = pl.lift;
      if (pl.crop) {
        animateCrop(pl.crop, t, i * 1.37, camera);
        let s = 1;
        if (ch && ch.ti === i && t >= ch.tA + 0.3) s = 0.82;
        const b = t - pl.bounceAt;
        if (b >= 0 && b < 0.32) s *= 1 + Math.sin((b / 0.32) * Math.PI) * 0.16;
        pl.crop.scale.setScalar(s);
      }
      if (pl.mound && pl.mound.userData.twinkle) {
        pl.mound.children.forEach(o => {
          if (o.userData.twinkle != null) o.scale.setScalar(0.6 + 0.6 * (0.5 + 0.5 * Math.sin(t * 3 + o.userData.twinkle * 1.7 + i)));
        });
      }
    }
    if (S.hover >= 0 && S.hover < nShow && !(plots[S.hover].st && plots[S.hover].st.locked)) {
      const g = plots[S.hover].group;
      ring.visible = true;
      ring.position.set(g.position.x, MOUND_TOP + 0.02 + plots[S.hover].lift, g.position.z);
    } else ring.visible = false;
    const sel = st ? st.selected : -1;
    if (sel >= 0 && sel < nShow) {
      const g = plots[sel].group;
      selRing.visible = true;
      selRing.position.set(g.position.x, MOUND_TOP + 0.03 + plots[sel].lift, g.position.z);
      selRing.scale.setScalar(1 + Math.sin(t * 4) * 0.03);
    } else selRing.visible = false;

    // 看家萌宠
    let pose;
    if (ch) {
      if (t < ch.tA + 0.4) {
        pose = ch.pAlert;
      } else if (t < ch.chaseP.tStart) {
        const u = (t - ch.tA - 0.4) / 0.55;
        const toward = Math.atan2(ch.A.x - ch.pAlert.pos.x, ch.A.z - ch.pAlert.pos.z);
        pose = { pos: ch.pAlert.pos, heading: toward, move: 0, sit: 0, alert: 1, hop: Math.max(0, Math.sin(Math.min(1, u) * Math.PI)) * 0.18, phase: ch.pAlert.phase };
      } else if (t < ch.tBark) {
        const smp = ch.chaseP.sample(t);
        pose = { pos: smp.pos, heading: smp.heading, move: 1, run: 1, alert: 0.7, sit: 0, phase: smp.dist * STRIDE_K * 0.8 };
      } else if (t < ch.back.tStart) {
        const end = ch.chaseP.at(ch.chaseP.length);
        const u = (t - ch.tBark) / 1.3;
        pose = { pos: end, heading: Math.atan2(4.9 - end.x, -4.8 - end.z), move: 0, alert: 1, sit: 0, hop: Math.abs(Math.sin(u * TAU)) * 0.12, phase: 0 };
      } else {
        const smp = ch.back.sample(t);
        pose = { pos: smp.pos, heading: smp.heading, move: smp.done ? 0 : 1, sit: 0, phase: smp.dist * STRIDE_K };
      }
    } else {
      pose = patrolPose(S.patrolT, t);
    }
    pet.position.set(pose.pos.x, 0, pose.pos.z);
    pet.rotation.y = pose.heading;
    animatePet(pet, t, { phase: pose.phase, move: pose.move, sit: pose.sit, alert: pose.alert || 0, hop: pose.hop || 0, look: pose.look || 0, run: pose.run || 0, seed: 1.3 });
    S.petRest = !ch && !!pose.rest;

    // 偷菜小浣熊：冒出 → 顺走 → 逃跑 → 翻栅栏消失
    if (ch && t >= ch.t0 && t <= ch.jump1) {
      thief.visible = true;
      let tp;
      let hop = 0;
      let move = 1;
      let fillS = 0.25;
      let alert = 0;
      if (t < ch.flee.tStart) {
        const u = Math.max(0, (t - ch.t0) / 0.35);
        tp = { pos: ch.A, heading: Math.atan2(ch.tp.x - ch.A.x, ch.tp.z - ch.A.z), phase: 0 };
        thief.scale.setScalar(1.25 * Math.min(1, u));
        move = 0;
        const g = Math.max(0, t - ch.tA) / 0.9;
        hop = Math.abs(Math.sin(g * TAU * 1.5)) * 0.05;
        fillS = 0.25 + Math.min(1, g * 1.4) * 0.75;
        alert = g > 0.5 ? 1 : 0;
      } else if (t < ch.jump0) {
        const smp = ch.flee.sample(t);
        tp = { pos: smp.pos, heading: smp.heading, phase: smp.dist * STRIDE_K * 0.75 };
        fillS = t > ch.tCoin ? 0.85 : 1;
        alert = 1;
        thief.scale.setScalar(1.25);
      } else {
        const u = (t - ch.jump0) / (ch.jump1 - ch.jump0);
        const a = ch.flee.at(ch.flee.length);
        tp = { pos: new THREE.Vector3(a.x + u * 0.3, 0, a.z - u * 0.9), heading: Math.PI * 0.85, phase: 0 };
        hop = Math.sin(Math.min(1, u * 1.4) * Math.PI) * 0.55 - Math.max(0, u - 0.7) * 3;
        thief.scale.setScalar(1.25 * Math.max(0, 1 - Math.max(0, u - 0.6) * 2.2));
        fillS = 0.85;
        alert = 1;
      }
      thief.position.set(tp.pos.x, 0, tp.pos.z);
      thief.rotation.y = tp.heading;
      thief.userData.rig.sack.userData.fill = fillS;
      animatePet(thief, t, { phase: tp.phase, move, alert, hop, run: t > ch.flee.tStart ? 1 : 0, seed: 4.2 });
    } else thief.visible = false;

    if (ch && t >= ch.tCoin && t < ch.tPickup) {
      coin.visible = true;
      const c = ch.flee.pts[2];
      const d = t - ch.tCoin;
      coin.position.set(c.x, 0.07 + Math.abs(Math.sin(d * 7)) * 0.3 * Math.exp(-d * 2.2), c.z);
      coin.rotation.set(0, t * 6, 0);
    } else coin.visible = false;

    updateParticles(t);
    S.events = S.events.filter(e => t - e.t0 < 3 || e.t0 > t);
  }

  // ---------------------------------------------------------------- HTML 提示层数据
  function badgeAnchors() {
    const st = S.state;
    if (!st || !Array.isArray(st.plots)) return [];
    return st.plots.map((p, i) => {
      if (!p.badge) return null;
      const pl = plots[i];
      const spec = p.crop ? CROP_BY_ID[p.crop] : null;
      let h = p.stage >= 3 ? 1.0 : p.stage === 2 ? 0.75 : 0.55;
      if (spec && p.stage >= 3 && (spec.shape === 'ear' || spec.id === 'sunflower' || spec.id === 'grape')) h = 1.35;
      if (p.form === 'giant') h *= 1.5;
      return { i, pos: pl.group.position.clone().setY(h + pl.lift), kind: String(p.badge.kind || ''), text: String(p.badge.text || '') };
    }).filter(Boolean);
  }

  function pops(t) {
    const out = [];
    for (const e of S.events) {
      const dt = t - e.t0;
      if (dt < 0 || dt > 1.6) continue;
      const alpha = 1 - Math.max(0, dt - 1.1) / 0.5;
      if (e.kind === 'pop') out.push({ id: e.id, text: e.text, pos: e.pos.clone().setY(e.pos.y + dt * 0.45), alpha, color: e.color, big: !!e.big });
      else if (e.kind === 'petpop') out.push({ id: e.id, text: e.text, pos: pet.position.clone().setY(1.15 + dt * 0.2), alpha, color: e.color, big: !!e.big });
      else if (e.kind === 'thiefpop' && thief.visible) out.push({ id: e.id, text: e.text, pos: thief.position.clone().setY(1.0 + dt * 0.2), alpha, color: e.color, big: false });
    }
    return out;
  }

  function busy(t) {
    if (S.chase && t <= S.chase.tEnd + 0.1) return true;
    return S.events.some(e => t - e.t0 < 1.7 && e.t0 <= t + 0.5);
  }

  return {
    scene, S, hitboxes, apply, update, fx, chase, badgeAnchors, pops, busy,
    get petRest() { return !!S.petRest; },
    get petHousePos() { return petHouse.position; },
    sky() { return LIGHTING[cur.night ? 'night' : 'day'][cur.weather || 'sunny'].sky; },
    get night() { return !!cur.night; },
    setHover(i) { S.hover = i; },
  };
}
