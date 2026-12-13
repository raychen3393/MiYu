// 萌宠小农场 3D 卡通画面 · 场景装配（由软件推送的画面状态驱动）
// 场景是时间 t 的纯函数：动作都记录为「事件 + 起始时刻」，任意时刻都能冻结、重放、截图比对。
import * as THREE from 'three';
import { CAM_DIR, TAU, rand } from './kit.js';
import { CROP_BY_ID, MYSTERY_HIDDEN_SPEC, isMysteryCropId, buildCrop, animateCrop, normalizeVariant } from './crops.js';
import { SOILS, plotCenter, fieldHalf, pitchFor, FIELD, MOUND_TOP, buildFieldBed, buildMound } from './props.js';
import { buildPet, animatePet, SPECIES } from './pets.js';
import { createSky, gameHour, dewRainLevel } from './sky.js';
import { buildEstate, tierOf, FENCE_LINES, PATH_PTS } from './estate.js';
import { buildIsland, ISLAND, ISLAND_BIG, insideIsland, EXPAND_SX, EXPAND_SZ } from './island.js';
import { createAmbient } from './ambient.js';
import { createGallery } from './gallery.js';
import { createRevealFX } from './reveal-fx.js';
import { createHologram } from './hologram.js';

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
const HOME = [2.95, 0.25];

function buildPatrol(dim, expanded = false) {
  const home = expanded ? [HOME[0] * EXPAND_SX, HOME[1] * EXPAND_SZ] : HOME;
  const hx = fieldHalf(dim) + 0.5;
  const front = FIELD.z0 + fieldHalf(dim) + 0.55;
  const P = [home, [hx, FIELD.z0 + 0.3], [hx, front - 0.25], [1.0, front], [-0.6, front]];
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
export function createWorld(K, look, opts = {}) {
  const scene = new THREE.Scene();
  let gallery = null;
  const reg = { nights: [], lights: [], halos: [] };
  reg.night = (m, d, n) => reg.nights.push({ m, d, n });
  reg.light = (l, d, n) => reg.lights.push({ l, d, n });
  reg.haloNight = (h, d, n) => reg.halos.push({ h, d, n });

  // 4.4：游戏内昼夜（1 游戏日 = 现实 24 分钟，按 Unix 时间换算，局域网天色一致）+ 浮空岛 + 等级庄园 + 小生命
  const high = opts.high !== false;
  const sky = createSky(scene, K, { high, shadowRes: opts.shadowRes || 0 });
  sky.onLamp((k) => {
    for (const { m, d, n } of reg.nights) m.emissiveIntensity = d + (n - d) * k;
    for (const { l, d, n } of reg.lights) l.intensity = d + (n - d) * k;
    for (const { h, d, n } of reg.halos) h.material.opacity = d + (n - d) * k;
  });
  let island = buildIsland(K, { high, expanded: false });
  scene.add(island.group);
  let ambient = createAmbient(K, { high, inside: island.inside });
  scene.add(ambient.root);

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
  const PET_HOUSE = new THREE.Vector3(3.25, 0, -0.15);   // 萌宠小窝由庄园模块摆放，重建庄园时同步最新位置

  // ---------------------------------------------------------------- 4.6.3 装修模式地面网格 + 红绿占地圈 + 几何校验（与 farm_config.py 规则 1:1 同步）
  const DEG2RAD = Math.PI / 180;
  const editRoot = new THREE.Group();
  editRoot.visible = false;
  scene.add(editRoot);
  let editGrid = null;
  let editGridExpanded = null;

  function rebuildEditGrid(expanded) {
    if (editGrid && editGridExpanded === expanded) return;
    if (editGrid) editRoot.remove(editGrid);
    editGridExpanded = expanded;
    const isl = expanded ? ISLAND_BIG : ISLAND;
    const pts = [];
    const step = 0.5;
    const xMax = Math.ceil(isl.rx);
    const zMin = Math.floor(isl.cz - isl.rzBack);
    const zMax = Math.ceil(isl.cz + isl.rzFront);
    const y = 0.032;
    const ok = (x, z) => insideIsland(x, z, 0.32, isl);
    for (let x = -xMax; x <= xMax + 0.01; x += step) {
      for (let z = zMin; z < zMax; z += step) {
        if (ok(x, z) && ok(x, z + step)) pts.push(x, y, z, x, y, z + step);
      }
    }
    for (let z = zMin; z <= zMax + 0.01; z += step) {
      for (let x = -xMax; x < xMax; x += step) {
        if (ok(x, z) && ok(x + step, z)) pts.push(x, y, z, x + step, y, z);
      }
    }
    const geo = new THREE.BufferGeometry();
    geo.setAttribute('position', new THREE.Float32BufferAttribute(pts, 3));
    const mat = new THREE.LineBasicMaterial({ color: 0xffffff, transparent: true, opacity: 0.28, depthWrite: false });
    editGrid = new THREE.LineSegments(geo, mat);
    editGrid.renderOrder = 2;
    editRoot.add(editGrid);
  }
  rebuildEditGrid(false);

  // 选中摆件红绿占地圈 + 朝向小箭头（外圈与箭头关闭深度遮挡，即使拖到高底座或凸起菜田上也清晰醒目）
  const editRingGroup = new THREE.Group();
  editRingGroup.visible = false;
  const editRingFillMat = new THREE.MeshBasicMaterial({ color: 0x40c057, transparent: true, opacity: 0.24, depthWrite: false, side: THREE.DoubleSide });
  editRingFillMat.userData.outlineParameters = { visible: false };
  const editRingLineMat = new THREE.MeshBasicMaterial({ color: 0x51cf66, transparent: true, opacity: 0.96, depthWrite: false, depthTest: false, side: THREE.DoubleSide });
  editRingLineMat.userData.outlineParameters = { visible: false };
  const editRingFill = new THREE.Mesh(new THREE.CircleGeometry(1, 36), editRingFillMat);
  editRingFill.rotation.x = -Math.PI / 2;
  editRingFill.renderOrder = 18;
  const editRingBorder = new THREE.Mesh(new THREE.RingGeometry(0.88, 1.08, 44), editRingLineMat);
  editRingBorder.rotation.x = -Math.PI / 2;
  editRingBorder.position.y = 0.008;
  editRingBorder.renderOrder = 20;
  const arrowShape = new THREE.Shape();
  arrowShape.moveTo(0, 1.38); arrowShape.lineTo(-0.24, 1.06); arrowShape.lineTo(0.24, 1.06); arrowShape.closePath();
  const arrowGeo = new THREE.ShapeGeometry(arrowShape);
  arrowGeo.rotateX(Math.PI / 2);
  const editRingArrow = new THREE.Mesh(arrowGeo, editRingLineMat);
  editRingArrow.position.y = 0.01;
  editRingArrow.renderOrder = 21;
  editRingGroup.add(editRingFill, editRingBorder, editRingArrow);
  editRoot.add(editRingGroup);

  const editHoverMat = new THREE.MeshBasicMaterial({ color: 0xffe066, transparent: true, opacity: 0.62, depthWrite: false, side: THREE.DoubleSide });
  editHoverMat.userData.outlineParameters = { visible: false };
  const editHoverRing = new THREE.Mesh(new THREE.RingGeometry(0.94, 1.05, 36), editHoverMat);
  editHoverRing.rotation.x = -Math.PI / 2;
  editHoverRing.visible = false;
  editHoverRing.renderOrder = 4;
  editRoot.add(editHoverRing);

  function segDist(px, pz, ax, az, bx, bz) {
    const vx = bx - ax, vz = bz - az;
    const l2 = vx * vx + vz * vz;
    if (l2 <= 1e-9) return Math.hypot(px - ax, pz - az);
    const u = Math.max(0, Math.min(1, ((px - ax) * vx + (pz - az) * vz) / l2));
    return Math.hypot(px - (ax + vx * u), pz - (az + vz * u));
  }
  function distToPathWorld(x, z, expanded) {
    const sx = expanded ? EXPAND_SX : 1, sz = expanded ? EXPAND_SZ : 1;
    let best = 1e9;
    for (let i = 0; i < PATH_PTS.length - 1; i++) {
      const a = PATH_PTS[i], b = PATH_PTS[i + 1];
      const d = segDist(x, z, a[0] * sx, a[1] * sz, b[0] * sx, b[1] * sz);
      if (d < best) best = d;
    }
    return best;
  }
  function distToFenceWorld(x, z, expanded) {
    const sx = expanded ? EXPAND_SX : 1, sz = expanded ? EXPAND_SZ : 1;
    let best = 1e9;
    for (const [a, b] of FENCE_LINES) {
      const d = segDist(x, z, a[0] * sx, a[1] * sz, b[0] * sx, b[1] * sz);
      if (d < best) best = d;
    }
    return best;
  }
  function distToCreekWorld(x, z, expanded) {
    const isl = expanded ? ISLAND_BIG : ISLAND;
    const sx = expanded ? EXPAND_SX : 1, sz = expanded ? EXPAND_SZ : 1;
    const cx1 = -4.85 * sx, cz1 = 3.6 * sz;
    const a = Math.atan2(0.82, -1.0);
    const c = Math.cos(a), s = Math.sin(a), k = 2.0 / isl.p;
    const rz = s < 0 ? isl.rzBack : isl.rzFront;
    const fx = isl.cx + isl.rx * Math.sign(c) * (Math.abs(c) ** k);
    const fz = isl.cz + rz * Math.sign(s) * (Math.abs(s) ** k);
    return segDist(x, z, cx1, cz1, fx, fz);
  }
  function fieldRectDist(x, z, dim) {
    const fh = fieldHalf(dim) + 0.16;
    const dx = Math.max(0, Math.abs(x) - fh);
    const dz = Math.max(0, Math.abs(z - FIELD.z0) - fh);
    return Math.hypot(dx, dz);
  }

  // 田床（随 3×3 / 4×4 切换）
  const slots = { bed: null };
  const swap = (slot, g, x = 0, z = 0, ry = 0) => {
    const old = slots[slot];
    if (old) {
      scene.remove(old);
      const i = animated.indexOf(old);
      if (i >= 0) animated.splice(i, 1);
    }
    slots[slot] = g ? addDecor(g, x, z, ry) : null;
  };
  const cur = {
    estateKey: '', dim: 0, expanded: false, hasAnimDecors: false, hasAnimCrops: false,
    pet: '', sign: '', weather: '', S: null, revealGlow: 0, showcaseKey: '',
    editMode: false, decorLayout: null, fixedLayout: null, obstacles: [],
    lastEstateArgs: null, hasInitialEstate: false, lastWonderIds: new Set(), eggUntil: -99,
  };
  const edit = {
    selectedId: null, hoverId: null, dragging: false, dragValid: true, dragReason: '', lastValid: null,
  };
  const revealFx = createRevealFX(K);
  scene.add(revealFx.root);
  let revealT0 = -99;

  // ---------------------------------------------------------------- 4.5.4 农场展台（最多 3 个，软陶石台 + 玻璃罩，零真光源）
  const SHOWCASE_SLOTS = 3;
  const showcaseRoot = new THREE.Group();
  scene.add(showcaseRoot);
  const showcaseHitboxes = [];
  const showcaseSlots = [];
  const scHitM = new THREE.MeshBasicMaterial({ visible: false });
  scHitM.userData.outlineParameters = { visible: false };
  const scStone = K.toon(0xe6dfd3, { roughness: 0.62 });
  const scStoneDark = K.toon(0xc8bfb0, { roughness: 0.68 });
  const scVelvet = K.toon(0x842b3c, { roughness: 0.9, noBrush: true });
  const scRimBronze = K.toon(0xd8b16a, { metalness: 0.72, roughness: 0.3, noBrush: true });
  const scRimGold = K.toon(0xffd24c, { metalness: 0.92, roughness: 0.18, emissive: 0x8f5b00, emissiveIntensity: 0.22, noBrush: true });
  const scDomeNormal = new THREE.MeshPhysicalMaterial({
    color: 0xe8f7ff, roughness: 0.05, metalness: 0.05, clearcoat: 1.0, clearcoatRoughness: 0.05,
    transparent: true, opacity: 0.22, depthWrite: false, envMapIntensity: 1.5,
  });
  scDomeNormal.userData.outlineParameters = { visible: false };
  const scDomeGold = new THREE.MeshPhysicalMaterial({
    color: 0xfff3c4, roughness: 0.05, metalness: 0.12, clearcoat: 1.0, clearcoatRoughness: 0.04,
    emissive: new THREE.Color(0xffc940), emissiveIntensity: 0.14,
    transparent: true, opacity: 0.26, depthWrite: false, envMapIntensity: 1.75,
  });
  scDomeGold.userData.outlineParameters = { visible: false };
  const scMsBoxM = K.toon(0xff6b9d, { emissive: 0xff8fab, emissiveIntensity: 0.18, noBrush: true });
  const scMsRibM = K.toon(0xffd43b, { emissive: 0xffcf52, emissiveIntensity: 0.25, noBrush: true });

  function showcasePos(i, expanded) {
    const sx = expanded ? EXPAND_SX : 1;
    const zBase = expanded ? -3.12 : -2.56;
    const xs = [-1.05 * sx, 0, 1.05 * sx];
    const zs = [zBase, zBase - 0.08, zBase];
    return new THREE.Vector3(xs[i] || 0, 0, zs[i] || zBase);
  }

  for (let i = 0; i < SHOWCASE_SLOTS; i++) {
    const g = new THREE.Group();
    g.visible = false;
    showcaseRoot.add(g);
    const hb = new THREE.Mesh(K.cyl(0.42, 0.44, 1.35, 10), scHitM);
    hb.position.y = 0.68;
    hb.userData.showcase = i;
    g.add(hb);
    showcaseHitboxes.push(hb);
    showcaseSlots.push({ idx: i, group: g, hit: hb, body: null, crop: null, glowMat: null, item: null, topY: 1.25 });
  }

  // 展台全息投影（点击展台展开 / 收起）
  const holo = createHologram(K);
  scene.add(holo.root);
  let holoT = 0;
  function toggleHolo(i, t = holoT) {
    const slot = showcaseSlots[i];
    if (!slot || !slot.item || !slot.group.visible) { holo.hide(t); return false; }
    if (holo.open && holo.slot === i) { holo.hide(t); return false; }
    return holo.show(t, i, slot.item, slot.group.position, slot.topY - 0.12, { gold: !!cur.showcaseGold });
  }

  function rebuildShowcases(list, goldMode, expanded) {
    const arr = Array.isArray(list) ? list.slice(0, SHOWCASE_SLOTS) : [];
    const key = `${expanded ? 1 : 0}|${goldMode ? 1 : 0}|` + arr.map(e => `${e.crop}:${e.size}:${(e.traits || []).join(',')}:${e.mystery ? 1 : 0}`).join(';');
    if (key === cur.showcaseKey) return;
    cur.showcaseKey = key;
    cur.showcaseGold = !!goldMode;
    holo.hide(holoT);

    for (let i = 0; i < SHOWCASE_SLOTS; i++) {
      const slot = showcaseSlots[i];
      if (slot.body) { slot.group.remove(slot.body); slot.body = null; }
      slot.crop = null;
      slot.glowMat = null;
      const item = arr[i];
      slot.item = item || null;
      const spec = item && CROP_BY_ID[item.crop];
      if (!spec) {
        slot.group.visible = false;
        slot.hit.userData.showcase = -1;
        continue;
      }
      slot.group.visible = true;
      slot.hit.userData.showcase = i;
      slot.group.position.copy(showcasePos(i, expanded));

      const body = new THREE.Group();
      const rimM = goldMode ? scRimGold : scRimBronze;
      const domeM = goldMode ? scDomeGold : scDomeNormal;
      const isGiant = item.size === 'giant';
      const traits = Array.isArray(item.traits) ? item.traits.slice(0, 2) : [];

      // 软陶小石台底座 + 丝绒托垫 + 夜间微光环（零真光源）
      body.add(K.mesh(K.cyl(0.36, 0.41, 0.1, 18), scStoneDark, 0, 0.05, 0));
      body.add(K.mesh(K.cyl(0.30, 0.34, 0.34, 18), scStone, 0, 0.27, 0));
      body.add(K.mesh(K.cyl(0.35, 0.35, 0.05, 20), rimM, 0, 0.46, 0));
      body.add(K.mesh(K.cyl(0.28, 0.28, 0.03, 18), scVelvet, 0, 0.495, 0));
      const glowMat = K.toon(goldMode ? 0xffe066 : 0xfff0c2, {
        emissive: goldMode ? 0xffc933 : 0xffe08a, emissiveIntensity: 0.12, noBrush: true,
      }).clone();
      body.add(K.mesh(K.tor(0.315, 0.016, 22), glowMat, 0, 0.49, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
      slot.glowMat = glowMat;

      // 展品 3D 模型
      const crop = buildCrop(K, spec, { stage: 3, size: item.size, traits, soilTop: 0x8a6a48, compactFx: true });
      crop.position.y = 0.51;
      const rawBox = new THREE.Box3().setFromObject(crop);
      const rawH = Math.max(0.22, rawBox.max.y - rawBox.min.y);
      const targetH = isGiant ? 0.64 : 0.48;
      const sc = Math.min(isGiant ? 0.56 : 0.82, targetH / rawH);
      crop.scale.setScalar(sc);
      body.add(crop);
      slot.crop = crop;

      // 透明玻璃罩（圆柱罩身 + 半球顶盖 + 金属顶钮）
      const domeR = isGiant ? 0.31 : 0.27;
      const cylH = isGiant ? 0.52 : 0.38;
      const domeCyl = new THREE.Mesh(new THREE.CylinderGeometry(domeR, domeR, cylH, 20, 1, true), domeM);
      domeCyl.position.y = 0.51 + cylH * 0.5;
      domeCyl.renderOrder = 3;
      body.add(domeCyl);
      const domeCap = new THREE.Mesh(new THREE.SphereGeometry(domeR, 20, 12, 0, TAU, 0, Math.PI * 0.5), domeM);
      domeCap.position.y = 0.51 + cylH;
      domeCap.renderOrder = 3;
      body.add(domeCap);
      const topY = 0.51 + cylH + domeR;
      body.add(K.mesh(K.tor(domeR + 0.008, 0.014, 20), rimM, 0, 0.51, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
      if (goldMode) {
        body.add(K.mesh(K.tor(domeR * 0.99, 0.011, 20), rimM, 0, 0.51 + cylH, 0, { r: [Math.PI / 2, 0, 0], shadow: false }));
        body.add(K.mesh(K.octa(0.052), scRimGold, 0, topY + 0.04, 0, { shadow: false }));
      } else {
        body.add(K.mesh(K.sph(0.036, 10, 8), rimM, 0, topY + 0.02, 0, { shadow: false }));
      }

      // 神秘展品带「🎁」软陶礼盒小徽章
      if (item.mystery) {
        const mb = new THREE.Group();
        mb.position.set(0.18, 0.28, 0.29);
        mb.rotation.y = 0.45;
        mb.add(K.mesh(K.box(0.11, 0.1, 0.08, 0.018), scMsBoxM, 0, 0, 0, { shadow: false }));
        mb.add(K.mesh(K.box(0.118, 0.024, 0.024, 0.005), scMsRibM, 0, 0.004, 0.034, { shadow: false }));
        mb.add(K.mesh(K.box(0.024, 0.106, 0.024, 0.005), scMsRibM, 0, 0, 0.034, { shadow: false }));
        body.add(mb);
      }

      slot.topY = topY + 0.12;
      slot.group.add(body);
      slot.body = body;
    }
  }

  // 庄园：农场等级决定房子 / 围栏 / 小路 / 路灯；商店装饰改成按件独立摆件（26 件全开互不顶替）
  let estate = null;
  let sign = null;
  const HOUSE_DECOR = { cottage: 'cottage', fountain: 'fountain', gold_mill: 'gold_mill', star_house: 'star_house' };
  const PROP_DECOR = { waterwheel: 'waterwheel', scarecrow: 'scarecrow' };
  const KNOWN_DECORS = new Set([
    'fence_wood', 'path_stone', 'scarecrow', 'cottage', 'waterwheel', 'fountain', 'gold_mill', 'star_house',
    'pinwheel_bed', 'bunting', 'beehive', 'mini_bubble', 'sakura_tea', 'mushroom_lamps', 'camp_tent',
    'firefly_jars', 'lucky_cat', 'onsen_pool', 'hot_balloon', 'carousel', 'sky_lanterns', 'ferris_wheel',
    'sakura_tree', 'rainbow_arch', 'bubble_machine', 'observatory', 'fairy_treehouse',
  ]);
  const ANIM_DECORS = new Set([
    'cottage', 'scarecrow', 'waterwheel', 'fountain', 'gold_mill', 'star_house',
    'pinwheel_bed', 'bunting', 'beehive', 'mini_bubble', 'sakura_tea', 'mushroom_lamps', 'camp_tent',
    'firefly_jars', 'lucky_cat', 'onsen_pool', 'hot_balloon', 'carousel', 'sky_lanterns', 'ferris_wheel',
    'sakura_tree', 'rainbow_arch', 'bubble_machine', 'observatory', 'fairy_treehouse',
  ]);
  function layoutSig(list) {
    if (!Array.isArray(list)) return '';
    return list.map(r => `${r.id}:${r.bx ?? r.x ?? 0}:${r.bz ?? r.z ?? 0}:${r.deg ?? 0}`).join(';');
  }
  function setEstate(level, decor, decors, expanded, dim, decorLayout, fixedLayout, force = false) {
    const tier = tierOf(level);
    const flags = {};
    if (Array.isArray(decors)) {
      for (const id of decors) if (typeof id === 'string' && KNOWN_DECORS.has(id)) flags[id] = true;
    } else if (decor && typeof decor === 'object') {
      if (HOUSE_DECOR[decor.house]) flags[HOUSE_DECOR[decor.house]] = true;
      if (PROP_DECOR[decor.prop]) flags[PROP_DECOR[decor.prop]] = true;
      if (decor.fence) flags.fence_wood = true;
      if (decor.path) flags.path_stone = true;
    }
    cur.lastEstateArgs = { level, decor, decors, expanded, dim, decorLayout, fixedLayout };
    cur.hasAnimDecors = Object.keys(flags).some(k => ANIM_DECORS.has(k));
    const key = `${tier}|${expanded ? 1 : 0}|${dim}|${cur.editMode ? 1 : 0}|${Object.keys(flags).sort().join(',')}|${layoutSig(decorLayout)}`;
    if (!force && key === cur.estateKey) return;
    cur.estateKey = key;
    if (estate) scene.remove(estate);
    reg.nights.length = 0; reg.lights.length = 0; reg.halos.length = 0;
    estate = buildEstate(K, reg, tier, flags, { expanded, dim, decorLayout, fixedLayout, editMode: cur.editMode });
    sign = estate.userData.sign;
    if (sign && cur.sign) sign.userData.setText(cur.sign);
    if (estate.userData.petHousePos) PET_HOUSE.copy(estate.userData.petHousePos);
    scene.add(estate);

    // 新摆出奇观档时触发金色星环落地冲击波（首次初始化除外）
    const wEntries = estate.userData.wonderEntries;
    const nextWonders = new Set(wEntries ? wEntries.keys() : []);
    if (cur.hasInitialEstate && !cur.editMode && wEntries) {
      for (const [wid, we] of wEntries.entries()) {
        if (!cur.lastWonderIds.has(wid)) {
          we.playLand(S.lastT);
          cur.eggUntil = Math.max(cur.eggUntil, S.lastT + 1.8);
        }
      }
    }
    cur.hasInitialEstate = true;
    cur.lastWonderIds = nextWonders;
    if (cur.S) sky.update(cur.S.h, 0, null);   // 新庄园的灯立刻对上当前天色
  }

  // ---------------------------------------------------------------- 4.6.3 装修模式与奇观点击彩蛋 API
  function decorEntries() { return (estate && estate.userData && estate.userData.decorEntries) || new Map(); }
  function wonderEntries() { return (estate && estate.userData && estate.userData.wonderEntries) || new Map(); }

  function updateEditRing(entry, valid = true) {
    if (!cur.editMode || !entry) {
      editRingGroup.visible = false;
      return;
    }
    editRingGroup.visible = true;
    editRingGroup.position.set(entry.group.position.x, valid ? 0.06 : 0.24, entry.group.position.z);
    editRingGroup.scale.setScalar(Math.max(entry.r * 1.28, entry.r + 0.18));
    editRingGroup.rotation.y = entry.group.rotation.y;
    editRingFillMat.color.setHex(valid ? 0x2ecc71 : 0xff3b30);
    editRingFillMat.opacity = valid ? 0.24 : 0.34;
    editRingLineMat.color.setHex(valid ? 0x51cf66 : 0xff4d4f);
  }

  function validateDecorPos(id, bx, bz) {
    const entries = decorEntries();
    const entry = entries.get(id);
    if (!entry) return { ok: false, reason: '装饰不存在' };
    const expanded = !!cur.expanded;
    const isl = expanded ? ISLAND_BIG : ISLAND;
    const sx = expanded ? EXPAND_SX : 1, sz = expanded ? EXPAND_SZ : 1;
    const wx = bx * sx, wz = bz * sz;
    const r = entry.r;
    const checkDim = expanded ? 5 : 4;
    if (!insideIsland(wx, wz, r + 0.25, isl)) return { ok: false, reason: '超出浮岛边缘' };
    if (fieldRectDist(wx, wz, checkDim) < r) return { ok: false, reason: '不能压在菜田上' };
    for (const ob of cur.obstacles || []) {
      if (Math.hypot(wx - ob.x, wz - ob.z) < r + ob.r + 0.05) {
        const oid = String(ob.id || '');
        if (oid.startsWith('showcase_')) return { ok: false, reason: '与展台重叠' };
        if (oid.startsWith('bunting_') || oid.startsWith('rainbow_') || oid.startsWith('ff_')) return { ok: false, reason: '与田边装饰重叠' };
        return { ok: false, reason: '与庄园建筑重叠' };
      }
    }
    if (distToPathWorld(wx, wz, expanded) < r + 0.34) return { ok: false, reason: '不能挡住石板小路' };
    if (distToFenceWorld(wx, wz, expanded) < r + 0.16) return { ok: false, reason: '不能压在围栏上' };
    if (distToCreekWorld(wx, wz, expanded) < r + 0.36) return { ok: false, reason: '不能压在小溪上' };
    for (const [oid, other] of entries.entries()) {
      if (oid === id) continue;
      if (Math.hypot(wx - other.group.position.x, wz - other.group.position.z) < r + other.r + 0.05) {
        return { ok: false, reason: `与「${other.name}」重叠` };
      }
    }
    return { ok: true, reason: '' };
  }

  function setEditMode(on) {
    const next = !!on;
    if (next === cur.editMode) return next;
    cur.editMode = next;
    holo.hide(holoT);
    S.hover = -1;
    edit.selectedId = null;
    edit.hoverId = null;
    edit.dragging = false;
    edit.dragValid = true;
    edit.dragReason = '';
    edit.lastValid = null;
    editRoot.visible = next;
    editRingGroup.visible = false;
    editHoverRing.visible = false;
    if (next) rebuildEditGrid(!!cur.expanded);
    if (cur.lastEstateArgs) {
      const a = cur.lastEstateArgs;
      setEstate(a.level, a.decor, a.decors, a.expanded, a.dim, a.decorLayout, a.fixedLayout, true);
    }
    return cur.editMode;
  }

  function pickDecor(raycaster) {
    if (!cur.editMode || !estate || !estate.userData.decorHitboxes) return null;
    const hits = raycaster.intersectObjects(estate.userData.decorHitboxes, false);
    for (const h of hits) {
      if (h.object && h.object.userData && h.object.userData.decorId) return h.object.userData.decorId;
    }
    return null;
  }

  function pickWonder(raycaster) {
    if (cur.editMode || !estate || !estate.userData.wonderHitboxes) return null;
    const hits = raycaster.intersectObjects(estate.userData.wonderHitboxes, false);
    for (const h of hits) {
      if (h.object && h.object.userData && h.object.userData.wonderId) return h.object.userData.wonderId;
    }
    return null;
  }

  function setEditHover(id) {
    edit.hoverId = id || null;
    const entry = id && id !== edit.selectedId ? decorEntries().get(id) : null;
    if (cur.editMode && entry) {
      editHoverRing.visible = true;
      editHoverRing.position.set(entry.group.position.x, 0.042, entry.group.position.z);
      editHoverRing.scale.setScalar(entry.r * 1.04);
    } else {
      editHoverRing.visible = false;
    }
  }

  function selectDecor(id) {
    const entry = id ? decorEntries().get(id) : null;
    edit.selectedId = entry ? entry.id : null;
    if (!entry) {
      editRingGroup.visible = false;
      return null;
    }
    const v = validateDecorPos(entry.id, entry.bx, entry.bz);
    edit.dragValid = v.ok;
    edit.dragReason = v.reason;
    updateEditRing(entry, v.ok);
    setEditHover(edit.hoverId);
    return { id: entry.id, name: entry.name, deg: entry.deg, bx: entry.bx, bz: entry.bz, ok: v.ok, reason: v.reason };
  }

  function beginDragDecor(id) {
    const info = selectDecor(id);
    const entry = id ? decorEntries().get(id) : null;
    if (!entry) return null;
    edit.dragging = true;
    edit.lastValid = { bx: entry.bx, bz: entry.bz, deg: entry.deg };
    return { ...info, x: entry.group.position.x, z: entry.group.position.z };
  }

  function moveDecorToBase(id, bx, bz) {
    const entry = decorEntries().get(id);
    if (!entry) return { ok: false, reason: '装饰不存在' };
    const sx = cur.expanded ? EXPAND_SX : 1, sz = cur.expanded ? EXPAND_SZ : 1;
    const sxBx = Math.max(-7.8, Math.min(7.8, Math.round(bx * 10) / 10));
    const sxBz = Math.max(-6.8, Math.min(7.8, Math.round(bz * 10) / 10));
    entry.bx = sxBx;
    entry.bz = sxBz;
    entry.group.position.set(sxBx * sx, 0, sxBz * sz);
    const v = validateDecorPos(entry.id, sxBx, sxBz);
    edit.dragValid = v.ok;
    edit.dragReason = v.reason;
    if (edit.selectedId === entry.id) updateEditRing(entry, v.ok);
    return { ok: v.ok, reason: v.reason, bx: sxBx, bz: sxBz, name: entry.name, deg: entry.deg };
  }

  function dragDecorToWorld(wx, wz) {
    if (!edit.selectedId) return null;
    const sx = cur.expanded ? EXPAND_SX : 1, sz = cur.expanded ? EXPAND_SZ : 1;
    return moveDecorToBase(edit.selectedId, wx / sx, wz / sz);
  }

  function endDragDecor() {
    const id = edit.selectedId;
    const entry = id ? decorEntries().get(id) : null;
    const prev = edit.lastValid;
    edit.dragging = false;
    edit.lastValid = null;
    if (!entry) return { snappedBack: false, moved: false, reason: '' };
    const v = validateDecorPos(entry.id, entry.bx, entry.bz);
    if (!v.ok && prev) {
      const sx = cur.expanded ? EXPAND_SX : 1, sz = cur.expanded ? EXPAND_SZ : 1;
      entry.bx = prev.bx;
      entry.bz = prev.bz;
      entry.group.position.set(prev.bx * sx, 0, prev.bz * sz);
      edit.dragValid = true;
      edit.dragReason = '';
      updateEditRing(entry, true);
      return { snappedBack: true, moved: false, reason: v.reason, name: entry.name, deg: entry.deg };
    }
    const moved = !prev || Math.abs(entry.bx - prev.bx) > 0.01 || Math.abs(entry.bz - prev.bz) > 0.01;
    if (moved && entry.isWonder && entry.group.userData.playLand) {
      entry.group.userData.playLand(S.lastT);
      cur.eggUntil = Math.max(cur.eggUntil, S.lastT + 1.8);
    }
    updateEditRing(entry, true);
    return { snappedBack: false, moved, reason: '', name: entry.name, deg: entry.deg };
  }

  function rotateSelectedDecor(deltaDeg) {
    const entry = edit.selectedId ? decorEntries().get(edit.selectedId) : null;
    if (!entry) return null;
    entry.deg = ((Math.round(entry.deg + deltaDeg) % 360) + 360) % 360;
    entry.group.rotation.y = entry.deg * DEG2RAD;
    updateEditRing(entry, edit.dragValid);
    return { id: entry.id, name: entry.name, deg: entry.deg };
  }

  function resetAllDecorsToDefault() {
    const sx = cur.expanded ? EXPAND_SX : 1, sz = cur.expanded ? EXPAND_SZ : 1;
    let cnt = 0;
    for (const entry of decorEntries().values()) {
      entry.bx = entry.defBx;
      entry.bz = entry.defBz;
      entry.deg = entry.defDeg;
      entry.group.position.set(entry.bx * sx, 0, entry.bz * sz);
      entry.group.rotation.y = entry.deg * DEG2RAD;
      cnt++;
    }
    if (edit.selectedId) selectDecor(edit.selectedId);
    return cnt;
  }

  function collectDecorLayoutPayload() {
    const out = {};
    for (const [id, e] of decorEntries().entries()) {
      const samePos = Math.abs(e.bx - e.defBx) < 0.005 && Math.abs(e.bz - e.defBz) < 0.005;
      const sameDeg = ((e.deg - e.defDeg + 360) % 360) === 0;
      if (!samePos || !sameDeg) {
        out[id] = [Math.round(e.bx * 100) / 100, Math.round(e.bz * 100) / 100, ((Math.round(e.deg) % 360) + 360) % 360];
      }
    }
    return out;
  }

  function commitEditMode() {
    const payload = collectDecorLayoutPayload();
    if (cur.lastEstateArgs && Array.isArray(cur.lastEstateArgs.decorLayout)) {
      const sx = cur.expanded ? EXPAND_SX : 1, sz = cur.expanded ? EXPAND_SZ : 1;
      const entries = decorEntries();
      cur.lastEstateArgs.decorLayout = cur.lastEstateArgs.decorLayout.map(row => {
        const e = entries.get(row.id);
        if (!e) return row;
        return { ...row, bx: e.bx, bz: e.bz, x: e.bx * sx, z: e.bz * sz, deg: e.deg };
      });
    }
    setEditMode(false);
    return payload;
  }

  const WONDER_EGG_POP = {
    sakura_tree:     { text: '🌸 千年樱舞祈愿！',     col: '#ff8fab', hex: 0xff8fab, y: 2.8 },
    rainbow_arch:    { text: '🌈 彩虹极光流光！',     col: '#74c0fc', hex: 0x74c0fc, y: 2.5 },
    bubble_machine:  { text: '🫧 超级梦幻泡泡喷泉！', col: '#66d9e8', hex: 0x66d9e8, y: 2.1 },
    observatory:     { text: '🌠 星愿流星雨许愿！',   col: '#ffd43b', hex: 0xffd43b, y: 2.8 },
    fairy_treehouse: { text: '✨ 精灵星海协奏曲！',   col: '#d0bfff', hex: 0xd0bfff, y: 4.3 },
  };
  function triggerWonderEgg(id, t = S.lastT) {
    const we = wonderEntries().get(id);
    if (!we) return false;
    we.triggerEgg(t);
    cur.eggUntil = Math.max(cur.eggUntil, t + 3.4);
    const meta = WONDER_EGG_POP[id] || { text: `✨ ${we.name}！`, col: '#ffd43b', hex: 0xffd43b, y: 2.2 };
    const p = we.group.position.clone();
    p.y += meta.y;
    push({ t0: t, kind: 'pop', text: meta.text, pos: p, color: meta.col, big: true });
    push({ t0: t, kind: 'burst', pos: p.clone().setY(Math.max(0.8, p.y - 0.6)), color: meta.hex, n: 12, coins: false });
    return true;
  }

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
    const vr = normalizeVariant(pl.st.form, pl.st.size, pl.st.traits);
    const st = pl.st;
    const mk = `${st.soil}|${!!st.locked}|${st.lockLv || 0}|${!!st.watered}|${st.fert || ''}`;
    if (mk !== pl.moundKey) {
      if (pl.mound) pl.group.remove(pl.mound);
      pl.mound = buildMound(K, SOILS[st.soil] ? st.soil : 'normal', { locked: !!st.locked, lockLv: st.lockLv || 0, watered: !!st.watered, fert: st.fert || '' });
      pl.group.add(pl.mound);
      pl.moundKey = mk;
    }
    const spec = st.crop === 'mystery' ? MYSTERY_HIDDEN_SPEC : (st.crop ? CROP_BY_ID[st.crop] : null);
    const ck = st.locked || !spec ? '' : `${st.crop}|${st.stage}|${vr.size}|${vr.traits.join(',')}|${!!st.withered}`;
    if (ck !== pl.cropKey) {
      if (pl.crop) pl.group.remove(pl.crop);
      pl.crop = null;
      if (ck) {
        pl.crop = buildCrop(K, spec, { stage: st.stage, size: vr.size, traits: vr.traits, withered: !!st.withered, soilTop: (SOILS[st.soil] || SOILS.normal).top });
        pl.crop.position.y = MOUND_TOP;
        pl.group.add(pl.crop);
      }
      pl.cropKey = ck;
    }
  }

  // ---------------------------------------------------------------- 画面状态（来自软件）
  function apply(state) {
    S.state = state;
    const dim = state.grid === 5 ? 5 : state.grid === 3 ? 3 : 4;
    const expanded = !!state.expanded || dim >= 5;
    if (expanded !== cur.expanded) {
      cur.expanded = expanded;
      scene.remove(island.group);
      scene.remove(ambient.root);
      island = buildIsland(K, { high, expanded });
      scene.add(island.group);
      ambient = createAmbient(K, { high, inside: island.inside });
      scene.add(ambient.root);
      const sx = expanded ? EXPAND_SX : 1;
      const sz = expanded ? EXPAND_SZ : 1;
      PET_HOUSE.set(3.25 * sx, 0, -0.15 * sz);
      rebuildEditGrid(expanded);
      S.patrol = buildPatrol(dim, expanded);
      S.patrolT = 0;
    }
    if (dim !== cur.dim) {
      cur.dim = dim;
      swap('bed', buildFieldBed(K, dim));
      S.patrol = buildPatrol(dim, expanded);
      S.patrolT = 0;
    }
    const list = Array.isArray(state.plots) ? state.plots : [];
    ensurePlots(list.length);
    const hbScale = pitchFor(dim) / FIELD.pitch;
    let hasMystery = false;
    list.forEach((p, i) => {
      const pl = plots[i];
      pl.st = p;
      pl.group.position.copy(plotCenter(p.r, p.c, dim));
      pl.hit.scale.set(hbScale, 1, hbScale);
      syncPlot(pl);
      if (p.crop === 'mystery' || isMysteryCropId(p.crop)) hasMystery = true;
    });
    const d = state.decor || {};
    if (cur.editMode && state.visit) setEditMode(false);
    cur.decorLayout = Array.isArray(state.decorLayout) ? state.decorLayout : null;
    cur.fixedLayout = Array.isArray(state.fixedLayout) ? state.fixedLayout : null;
    cur.obstacles = Array.isArray(state.obstacles) ? state.obstacles : [];
    setEstate(Number.isFinite(+state.level) ? +state.level : 1, d, state.decors, expanded, dim, cur.decorLayout, cur.fixedLayout);
    if (Array.isArray(state.gallery)) {
      cur.gallery = state.gallery.slice(0, 24);
      cur.galOwner = String(state.galOwner || '我').slice(0, 8);
      if (gallery) gallery.setExhibits(cur.gallery, cur.galOwner);
    }
    const scList = Array.isArray(state.showcase) ? state.showcase : [];
    if (scList.some(e => e && isMysteryCropId(e.crop))) hasMystery = true;
    cur.hasAnimCrops = hasMystery;
    rebuildShowcases(scList, !!state.showcaseGold, expanded);
    const species = (state.pet && SPECIES[state.pet.species] && state.pet.species !== 'raccoon') ? state.pet.species : 'cat';
    if (species !== cur.pet) setPet(species);
    if ((state.sign || '') !== cur.sign) { cur.sign = state.sign || ''; if (sign) sign.userData.setText(cur.sign); }
    cur.weather = ['sunny', 'bright', 'dew', 'drought'].includes(state.weather) ? state.weather : 'sunny';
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
    const sx = cur.expanded ? EXPAND_SX : 1;
    const sz = cur.expanded ? EXPAND_SZ : 1;
    const tgt = pickTarget();
    const tp = plotCenter(tgt.r, tgt.c, dim);
    const edge = fieldHalf(dim) + 0.38;
    const A = new THREE.Vector3(Math.max(tp.x + 0.62, edge), 0, tp.z);
    const tA = t + 0.35;
    const C = new THREE.Vector3(3.6 * sx, 0, -2.5 * sz);
    const flee = makePath([A, [3.1 * sx, -1.4 * sz], C, [4.3 * sx, -3.5 * sz], [4.6 * sx, -4.05 * sz]], 1.75, tA + 0.9);
    const tCoin = flee.timeAtVertex(2);
    const pAlert = patrolPose(S.patrolT, t);
    const petStart = pAlert.pos;
    const detour = petStart.z > S.patrol.front - 0.6 && petStart.x < edge ? [[edge + 0.12, S.patrol.front - 0.25]] : [];
    const chaseP = makePath([petStart, ...detour, A.clone().add(new THREE.Vector3(0.12, 0, 0.38)), [3.1 * sx, -1.4 * sz], C, [4.25 * sx, -3.45 * sz]], 1.5, tA + 0.95);
    const tPickup = chaseP.timeAtVertex(3 + detour.length);
    const tBark = chaseP.tEnd;
    const home = S.patrol.home;
    const back = makePath([[4.25 * sx, -3.45 * sz], [3.9 * sx, -2.2 * sz], [home.x, home.z]], 0.6, tBark + 1.3);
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

  // 4.5.4：神秘种子成熟揭晓演出（rare / epic / legendary / mythic 4 档分级）
  function reveal(t, { i = 0, tier = 'rare', name = '', ico = '🎁' } = {}) {
    const pl = plots[i];
    const origin = (pl && pl.group.visible) ? pl.group.position.clone().setY(MOUND_TOP) : new THREE.Vector3(0, MOUND_TOP, 0.3);
    if (pl && pl.group.visible) pl.bounceAt = t;
    const safeTier = ['rare', 'epic', 'legendary', 'mythic'].includes(tier) ? tier : 'rare';
    revealFx.root.position.copy(origin);
    revealT0 = t;
    revealFx.start(safeTier, pl && pl.crop ? pl.crop : null);
    const tierCol = { rare: '#74C0FC', epic: '#D0BFFF', legendary: '#FFD43B', mythic: '#FF8FAB' }[safeTier];
    if (name) {
      push({ t0: t + 0.45, kind: 'pop', text: `🎉 ${ico}${name}！`, pos: origin.clone().setY(1.35), color: tierCol, big: true });
    }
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
      const rain = dewRainLevel(cur.S ? cur.S.h : gameHour(Date.now()));
      const nRain = Math.round(110 * rain);
      for (let k = 0; k < nRain && n < NP; k++) {
        const u = (t * (0.32 + rand(k) * 0.15) + rand(k * 5.1)) % 1;
        writeParticle(n++, (rand(k * 1.7) * 2 - 1) * 5.2, 4.2 - u * 4.1, (rand(k * 2.3) * 2 - 1) * 4.3, 0.3, 1.4, isNight() ? 0x9fd6ff : 0xd8f3fb);
      }
      // 不下雨时：田里作物上一闪一闪的露珠
      const nDew = Math.round(34 * (1 - rain));
      const half = fieldHalf(cur.dim || 4);
      for (let k = 0; k < nDew && n < NP; k++) {
        const g = Math.max(0, Math.sin(t * 1.6 + k * 2.3));
        writeParticle(n++, (rand(k * 4.1) * 2 - 1) * half, 0.32 + rand(k * 6.7) * 0.4, (rand(k * 3.7) * 2 - 1) * half + 0.3, 0.16 * g, 0.16 * g, 0xf2fdff);
      }
    } else if (cur.weather === 'drought') {
      for (let k = 0; k < 40 && n < NP; k++) {
        const u = (t * 0.08 + rand(k * 3.3)) % 1;
        writeParticle(n++, (rand(k * 1.9) * 2 - 1) * 5 + Math.sin(t * 0.7 + k) * 0.2, 0.2 + u * 2.4, (rand(k * 2.7) * 2 - 1) * 4.1, 0.35, 0.35, 0xffc078);
      }
    } else if (cur.weather === 'bright' && !isNight()) {
      for (let k = 0; k < 24 && n < NP; k++) {
        const u = (t * 0.05 + rand(k * 7.7)) % 1;
        const glow = 0.5 + 0.5 * Math.sin(t * 2 + k);
        writeParticle(n++, (rand(k * 3.9) * 2 - 1) * 4.8, 0.4 + u * 2.6, (rand(k * 5.3) * 2 - 1) * 4.0, 0.28 * glow, 0.28 * glow, 0xfff3bf);
      }
    }
    particles.count = n;
    particles.instanceMatrix.needsUpdate = true;
    if (particles.instanceColor) particles.instanceColor.needsUpdate = true;
  }

  // ---------------------------------------------------------------- 逐帧
  function isNight() { return !!(cur.S && cur.S.star > 0.5); }

  function update(t, dt, camera, active) {
    S.lastT = t;
    if (active) S.patrolT += dt;
    const SS = sky.update(gameHour(Date.now()), t, look);
    cur.S = SS;
    ambient.update(t, SS);
    island.update(t, SS);
    if (estate && estate.userData.anim) estate.userData.anim(t);
    if (estate) for (const b of estate.userData.billboards || []) b.quaternion.copy(camera.quaternion);
    for (const g of animated) g.userData.anim(t);
    for (const b of billboards) b.quaternion.copy(camera.quaternion);

    const ch = S.chase && t >= S.chase.t0 && t <= S.chase.tEnd ? S.chase : null;
    if (S.chase && t > S.chase.tEnd) { S.chase = null; S.patrolT = 0; }

    const nightK = SS ? SS.star : 0;
    const st = S.state;
    const nShow = st && Array.isArray(st.plots) ? st.plots.length : 0;
    for (let i = 0; i < nShow; i++) {
      const pl = plots[i];
      const target = S.hover === i ? 0.035 : 0;
      pl.lift += (target - pl.lift) * 0.3;
      pl.group.position.y = pl.lift;
      if (pl.crop) {
        animateCrop(pl.crop, t, i * 1.37, camera, nightK);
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
    // 农场展台逐帧微动 + 夜间自发光微光（零真光源）
    for (let i = 0; i < showcaseSlots.length; i++) {
      const sl = showcaseSlots[i];
      if (!sl.group.visible) continue;
      if (sl.crop) {
        animateCrop(sl.crop, t, i * 2.1 + 0.6, camera, Math.max(0.18, nightK));
        sl.crop.rotation.y = Math.sin(t * 0.45 + i * 1.3) * 0.48;
      }
      if (sl.glowMat) {
        const projecting = holo.open && holo.slot === i ? 1.15 + 0.25 * Math.sin(t * 4.8) : 0;
        sl.glowMat.emissiveIntensity = 0.1 + nightK * 0.95 + 0.06 * Math.sin(t * 2.0 + i) + projecting;
      }
    }
    holoT = t;
    holo.update(t, dt, camera, { day: 1 - nightK });
    if (revealFx.active) {
      const rFx = revealFx.updateAt(Math.max(0, t - revealT0), camera);
      cur.revealGlow = rFx.screenGlow || 0;
      if (rFx.done) {
        revealFx.stop();
        cur.revealGlow = 0;
      }
    } else {
      cur.revealGlow = 0;
    }
    if (!cur.editMode && S.hover >= 0 && S.hover < nShow && !(plots[S.hover].st && plots[S.hover].st.locked)) {
      const g = plots[S.hover].group;
      const rs = cur.dim >= 5 ? 0.92 : 1;
      ring.visible = true;
      ring.position.set(g.position.x, MOUND_TOP + 0.02 + plots[S.hover].lift, g.position.z);
      ring.scale.setScalar(rs);
    } else ring.visible = false;
    const sel = !cur.editMode && st ? st.selected : -1;
    if (sel >= 0 && sel < nShow) {
      const g = plots[sel].group;
      const rs = cur.dim >= 5 ? 0.92 : 1;
      selRing.visible = true;
      selRing.position.set(g.position.x, MOUND_TOP + 0.03 + plots[sel].lift, g.position.z);
      selRing.scale.setScalar(rs * (1 + Math.sin(t * 4) * 0.03));
    } else selRing.visible = false;
    if (cur.editMode && editRingGroup.visible) {
      editRingLineMat.opacity = 0.8 + Math.sin(t * 5.2) * 0.16;
    }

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
      if (normalizeVariant(p.form, p.size, p.traits).size === 'giant') h *= 1.5;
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
    if (cur.editMode) return true;
    if (t < cur.eggUntil) return true;
    if (revealFx.active) return true;
    if (holo.active) return true;
    if (S.chase && t <= S.chase.tEnd + 0.1) return true;
    return S.events.some(e => t - e.t0 < 1.7 && e.t0 <= t + 0.5);
  }

  return {
    scene, S, hitboxes, showcaseHitboxes, apply, update, fx, reveal, chase, badgeAnchors, pops, busy,
    get petRest() { return !!S.petRest; },
    get petHousePos() { return PET_HOUSE; },
    get hasAnimDecors() { return !!(cur.hasAnimDecors || cur.hasAnimCrops); },
    get revealGlow() { return cur.revealGlow || 0; },
    get grid() { return cur.dim || 4; },
    get expanded() { return !!cur.expanded; },
    get editMode() { return !!cur.editMode; },
    get movableCount() {
      if (Array.isArray(cur.decorLayout)) return cur.decorLayout.filter(r => r && r.movable).length;
      return decorEntries().size;
    },
    get selectedDecorId() { return edit.selectedId; },
    setEditMode, pickDecor, pickWonder, setEditHover, selectDecor,
    beginDragDecor, dragDecorToWorld, moveDecorToBase, endDragDecor,
    rotateSelectedDecor, resetAllDecorsToDefault, collectDecorLayoutPayload, commitEditMode, triggerWonderEgg,
    sky() {
      const SS = cur.S;
      if (!SS) return ['#bfe6ff', '#effaff'];
      const hx = (c) => (typeof c === 'number' ? '#' + (c >>> 0).toString(16).padStart(6, '0').slice(-6) : String(c));
      return [hx(SS.top), hx(SS.hor)];
    },
    get night() { return isNight(); },
    // 个人展览馆（我的 / 串门好友的）：独立小场景，按需创建
    gallery() {
      if (!gallery) {
        gallery = createGallery(K);
        gallery.setExhibits(cur.gallery || [], cur.galOwner || '我');
      }
      return gallery;
    },
    setHover(i) { S.hover = i; },
    toggleHolo,
    closeHolo() { holo.hide(holoT); },
    holo,
  };
}
