// 萌宠骗子酒馆 3D · 4.7.3/4.7.4 淘汰动作（8 种，随机）与空枪庆祝（4 种）
// 动作编号由 Python 按「局号 + 轮数 + 玩家 id」算好随局面发来（drink.shots[].ds / ss），每台电脑、观战的人看到的都一样。
// 全部是卡通搞笑风：只用 MeshBasic 材质、软贴图精灵和小几何体，不加真实灯光；道具第一次用到时才创建。
import * as THREE from 'three';

export const DEATH_NAMES = ['🌶 辣到喷火', '💫 转圈晕倒', '🪑 连人带椅后翻', '👻 灵魂出窍', '🏳 举白旗', '💤 当场睡着', '🍜 软成面条', '🎉 礼花炸裂'];
export const RARE_DEATH = 7;

const clamp01 = (x) => Math.max(0, Math.min(1, x));
const easeOut = (x) => 1 - (1 - clamp01(x)) * (1 - clamp01(x));
const lerp = (a, b, k) => a + (b - a) * k;

// ---------------------------------------------------------------- 共享材质 / 贴图（全部 MeshBasic，不受灯光影响）
let M = null;
function mats() {
  if (M) return M;
  const basic = (color, extra = {}) => new THREE.MeshBasicMaterial({ color, ...extra });
  M = {
    flameOuter: basic(0xff4a14, { transparent: true, opacity: 0.86, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }),
    flameMid: basic(0xff9b1a, { transparent: true, opacity: 0.90, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }),
    flameInner: basic(0xfff4a3, { transparent: true, opacity: 0.95, blending: THREE.AdditiveBlending, depthWrite: false, side: THREE.DoubleSide }),
    spark: basic(0xffd24a, { transparent: true, opacity: 0.92, blending: THREE.AdditiveBlending, depthWrite: false }),
    spiral: basic(0xffffff, { map: spiralTexture(), transparent: true, depthWrite: false }),
    stick: basic(0x7c5330),
    flag: basic(0xffffff, { map: flagTexture(), side: THREE.DoubleSide }),
    leg: basic(0x2b2230),
    shoe: basic(0x15100d),
    soul: basic(0xeaf6ff, { transparent: true, opacity: 0, depthWrite: false }),
    soulEye: basic(0x1b2b38, { transparent: true, opacity: 0, depthWrite: false }),
    halo: basic(0xffe066, { transparent: true, opacity: 0, depthWrite: false }),
    snot: basic(0xb8ecff, { transparent: true, opacity: 0.72, depthWrite: false }),
    sweat: basic(0x74d4ff, { transparent: true, opacity: 0.95 }),
    confetti: [0xff4d6d, 0xffd23f, 0x3ec1ff, 0x7bd88f, 0xc77dff, 0xff922b].map((c) => basic(c, { side: THREE.DoubleSide })),
  };
  M.blushTex = radialTex('rgba(255,62,78,0.92)', 'rgba(255,62,78,0.0)');
  M.puffTex = radialTex('rgba(245,245,250,0.92)', 'rgba(220,225,235,0.0)');
  M.burstTex = radialTex('rgba(255,244,170,0.95)', 'rgba(255,130,80,0.0)');
  M.starTex = starTexture();
  M.zTex = textTexture('Z', '#dff0ff');
  M.heartTex = heartTexture();
  M.peaceTex = peaceTexture();
  return M;
}

function radialTex(inner, outer) {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  const gr = g.createRadialGradient(32, 32, 3, 32, 32, 30);
  gr.addColorStop(0, inner);
  gr.addColorStop(0.55, inner);
  gr.addColorStop(1, outer);
  g.fillStyle = gr;
  g.fillRect(0, 0, 64, 64);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function spiralTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 128;
  const g = c.getContext('2d');
  g.fillStyle = '#ffffff';
  g.beginPath();
  g.arc(64, 64, 60, 0, Math.PI * 2);
  g.fill();
  g.strokeStyle = '#181818';
  g.lineWidth = 10;
  g.lineCap = 'round';
  g.beginPath();
  for (let a = 0; a < Math.PI * 6.6; a += 0.08) {
    const r = 4 + a * 2.65;
    const x = 64 + Math.cos(a) * r;
    const y = 64 + Math.sin(a) * r;
    if (a === 0) g.moveTo(x, y); else g.lineTo(x, y);
  }
  g.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function starTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.beginPath();
  for (let i = 0; i < 10; i++) {
    const a = -Math.PI / 2 + (i * Math.PI) / 5;
    const r = i % 2 === 0 ? 27 : 11;
    const x = 32 + Math.cos(a) * r;
    const y = 32 + Math.sin(a) * r;
    if (i === 0) g.moveTo(x, y); else g.lineTo(x, y);
  }
  g.closePath();
  g.fillStyle = '#ffe052';
  g.fill();
  g.lineWidth = 4;
  g.strokeStyle = '#995300';
  g.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function flagTexture() {
  const c = document.createElement('canvas');
  c.width = 128; c.height = 84;
  const g = c.getContext('2d');
  const gr = g.createLinearGradient(0, 0, 128, 84);
  gr.addColorStop(0, '#ffffff');
  gr.addColorStop(0.65, '#f4efe6');
  gr.addColorStop(1, '#dfd6c8');
  g.fillStyle = gr;
  g.fillRect(0, 0, 128, 84);
  g.strokeStyle = '#b9ac9a';
  g.lineWidth = 4;
  g.strokeRect(2, 2, 124, 80);
  g.fillStyle = '#6c5a4c';
  g.font = 'bold 34px "Microsoft YaHei", sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText('投降', 64, 44);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function textTexture(txt, color) {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.font = 'bold 52px Arial, sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.lineWidth = 7;
  g.strokeStyle = 'rgba(18,28,60,0.92)';
  g.strokeText(txt, 32, 34);
  g.fillStyle = color;
  g.fillText(txt, 32, 34);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function heartTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  g.fillStyle = '#ff4f8b';
  g.strokeStyle = '#fff0f6';
  g.lineWidth = 4;
  g.beginPath();
  g.moveTo(32, 55);
  g.bezierCurveTo(3, 35, 7, 7, 32, 20);
  g.bezierCurveTo(57, 7, 61, 35, 32, 55);
  g.fill();
  g.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function peaceTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 96;
  const g = c.getContext('2d');
  g.fillStyle = 'rgba(255,244,210,0.92)';
  g.strokeStyle = '#e59a24';
  g.lineWidth = 5;
  g.beginPath();
  g.arc(48, 48, 42, 0, Math.PI * 2);
  g.fill();
  g.stroke();
  g.font = '50px "Segoe UI Emoji", "Microsoft YaHei", sans-serif';
  g.textAlign = 'center';
  g.textBaseline = 'middle';
  g.fillText('✌️', 48, 52);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeFlameGeo(rMax, len) {
  // 喷火水滴流线剖面：嘴口细、中段鼓胀火舌、末端拉尖，从任何角度都像熊熊喷火
  const pts = [
    new THREE.Vector2(0.012, 0),
    new THREE.Vector2(rMax * 0.65, len * 0.22),
    new THREE.Vector2(rMax, len * 0.46),
    new THREE.Vector2(rMax * 0.72, len * 0.74),
    new THREE.Vector2(0.004, len),
  ];
  return new THREE.LatheGeometry(pts, 14);
}

function makeGhostBodyGeo() {
  // 4.7.4 一体成型圆润小幽灵轮廓（告别旧版球体+倒锥重叠的半透明横条接缝）
  const pts = [
    new THREE.Vector2(0.001, -0.26),
    new THREE.Vector2(0.055, -0.18),
    new THREE.Vector2(0.105, -0.08),
    new THREE.Vector2(0.118, 0.02),
    new THREE.Vector2(0.116, 0.08),
    new THREE.Vector2(0.095, 0.13),
    new THREE.Vector2(0.052, 0.16),
    new THREE.Vector2(0.001, 0.17),
  ];
  return new THREE.LatheGeometry(pts, 18);
}

function sprite(tex, opacity = 0) {
  const s = new THREE.Sprite(new THREE.SpriteMaterial({ map: tex, transparent: true, depthWrite: false, opacity }));
  s.scale.setScalar(0.14);
  return s;
}

// ---------------------------------------------------------------- 道具（第一次用到时才建）
function props(char) {
  const ud = char.userData;
  if (ud.fx) return ud.fx;
  const m = mats();
  const fx = { all: [] };
  const keep = (o) => { o.visible = false; fx.all.push(o); return o; };
  const bk = ud.bulk || 1;
  const snoutZ = (ud.snoutLen || 0.14) * 1.05;

  // 🌶 喷火：挂在 jaw 嘴筒正前方，适配所有长短吻物种 + 多层喷火流线 + 火星 + 柔和腮红 + 双耳连绵白烟
  const flame = keep(new THREE.Group());
  const fo = new THREE.Mesh(makeFlameGeo(0.15, 0.76), m.flameOuter);
  fo.rotation.x = Math.PI / 2;
  const fm = new THREE.Mesh(makeFlameGeo(0.10, 0.60), m.flameMid);
  fm.rotation.x = Math.PI / 2;
  const fi = new THREE.Mesh(makeFlameGeo(0.055, 0.42), m.flameInner);
  fi.rotation.x = Math.PI / 2;
  flame.add(fo, fm, fi);
  fx.sparks = [];
  const sparkGeo = new THREE.SphereGeometry(0.026, 8, 6);
  for (let i = 0; i < 8; i++) {
    const sp = new THREE.Mesh(sparkGeo, m.spark);
    flame.add(sp);
    fx.sparks.push({ mesh: sp, a: (i / 8) * Math.PI * 2, ph: i / 8 });
  }
  flame.position.set(0, -0.072, 0.145 + (ud.snoutLen || 0.14) * 0.96);
  ud.head.add(flame);
  fx.flame = flame;

  fx.blush = [-1, 1].map((sx) => {
    const b = keep(sprite(m.blushTex, 0));
    b.position.set(sx * 0.165, -0.045, 0.155);
    b.scale.setScalar(0.14);
    ud.head.add(b);
    return b;
  });
  fx.smoke = [];
  for (const sx of [-1, 1]) {
    for (let k = 0; k < 3; k++) {
      const p = keep(sprite(m.puffTex, 0));
      p.userData.base = new THREE.Vector3(sx * 0.185, 0.17, 0.0);
      p.userData.sx = sx;
      p.userData.off = k / 3;
      ud.head.add(p);
      fx.smoke.push(p);
    }
  }

  // 💫 晕倒：蚊香眼置于墨镜前层防遮挡 + 5 颗清晰五角星精灵环
  const spiralZ = ud.hasShades ? 0.248 : 0.236;
  fx.spirals = ud.eyes.map((e) => {
    const sp = keep(new THREE.Mesh(new THREE.CircleGeometry(0.056, 22), m.spiral));
    sp.position.set(e.position.x, e.position.y, spiralZ);
    ud.head.add(sp);
    return sp;
  });
  const stars = keep(new THREE.Group());
  for (let i = 0; i < 5; i++) {
    const st = sprite(m.starTex, 1);
    st.scale.setScalar(0.11);
    const a = (i / 5) * Math.PI * 2;
    st.position.set(Math.cos(a) * 0.22, 0, Math.sin(a) * 0.22);
    stars.add(st);
  }
  stars.position.set(0, 0.34, 0);
  ud.head.add(stars);
  fx.stars = stars;

  // 🪑 后翻：翘到天上的两条腿（4.7.4 抬高坐标，配合浅仰角在桌沿上方完整露出双脚）
  fx.legs = [-1, 1].map((sx) => {
    const leg = keep(new THREE.Group());
    const shin = new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.42, 6, 10), m.leg);
    shin.position.y = 0.26;
    const shoe = new THREE.Mesh(new THREE.SphereGeometry(0.088, 12, 10), m.shoe);
    shoe.scale.set(1, 0.7, 1.42);
    shoe.position.set(0, 0.52, 0.04);
    leg.add(shin, shoe);
    leg.position.set(sx * 0.13 * bk, 0.72, 0.22);
    leg.rotation.x = 1.55;
    char.add(leg);
    return leg;
  });

  // 👻 灵魂出窍：一体光滑小幽灵（无接缝）+ 小天使光环 + 挥手小短臂
  const soul = keep(new THREE.Group());
  const soulM = m.soul.clone();
  const soulEyeM = m.soulEye.clone();
  const haloM = m.halo.clone();
  fx.soulM = soulM;
  fx.soulEyeM = soulEyeM;
  fx.haloM = haloM;
  const sBody = new THREE.Mesh(makeGhostBodyGeo(), soulM);
  const armR = new THREE.Mesh(new THREE.CapsuleGeometry(0.024, 0.09, 4, 6), soulM);
  armR.position.set(0.145, 0.01, 0);
  const armL = new THREE.Mesh(new THREE.CapsuleGeometry(0.024, 0.08, 4, 6), soulM);
  armL.position.set(-0.14, -0.02, 0);
  armL.rotation.z = 0.55;
  const halo = new THREE.Mesh(new THREE.TorusGeometry(0.072, 0.012, 8, 20), haloM);
  halo.rotation.x = Math.PI / 2;
  halo.position.y = 0.22;
  soul.add(sBody, armR, armL, halo);
  for (const sx of [-1, 1]) {
    const eye = new THREE.Mesh(new THREE.SphereGeometry(0.018, 8, 6), soulEyeM);
    eye.position.set(sx * 0.042, 0.065, 0.108);
    soul.add(eye);
  }
  char.add(soul);
  fx.soul = soul;
  fx.soulArm = armR;

  // 🏳 白旗：4.7.4 直接挂到右手小臂爪子处，彻底杜绝悬空脱离手部
  const flag = keep(new THREE.Group());
  const stick = new THREE.Mesh(new THREE.CylinderGeometry(0.01, 0.01, 0.44, 8), m.stick);
  stick.position.y = 0.16;
  const cloth = new THREE.Mesh(new THREE.PlaneGeometry(0.27, 0.18, 6, 2), m.flag);
  cloth.position.set(0.135, 0.29, 0);
  flag.add(stick, cloth);
  flag.position.set(0.04, 0.02, 0.27);
  flag.rotation.set(0.42, 0, 0);
  ud.rightFore.add(flag);
  fx.flag = flag;
  fx.cloth = cloth;

  // 💤 睡着：头顶冒 Z + 鼻尖打鼾鼻涕泡
  fx.zzz = [0, 1, 2].map(() => {
    const z = keep(sprite(m.zTex, 0));
    char.add(z);
    return z;
  });
  const snot = keep(new THREE.Mesh(new THREE.SphereGeometry(0.055, 14, 10), m.snot));
  snot.position.set(0.032, 0.018, snoutZ + 0.02);
  (ud.jaw || ud.head).add(snot);
  fx.snot = snot;

  // 🎉 礼花：60 片大号彩纸 + 炸开闪光环
  const conf = keep(new THREE.Group());
  const pg = new THREE.PlaneGeometry(0.058, 0.032);
  fx.bits = [];
  for (let i = 0; i < 60; i++) {
    const b = new THREE.Mesh(pg, m.confetti[i % m.confetti.length]);
    conf.add(b);
    fx.bits.push({ mesh: b, v: new THREE.Vector3(), spin: new THREE.Vector3() });
  }
  fx.popFlash = sprite(m.burstTex, 0);
  fx.popFlash.material.blending = THREE.AdditiveBlending;
  fx.popFlash.position.set(0, 1.52, 0.16);
  conf.add(fx.popFlash);
  char.add(conf);
  fx.conf = conf;

  // 空枪庆祝：大号汗珠 / 醒目 ✌️ 比耶牌 / 3 颗粉红飞吻爱心 / 喘气白雾
  const sweat = keep(new THREE.Mesh(new THREE.SphereGeometry(0.044, 12, 10), m.sweat));
  sweat.scale.set(0.75, 1.38, 0.75);
  ud.head.add(sweat);
  fx.sweat = sweat;

  const peace = keep(sprite(m.peaceTex, 1));
  peace.scale.setScalar(0.28);
  peace.position.set(0.02, 0.12, 0.44);
  ud.leftFore.add(peace);
  fx.peace = peace;

  fx.hearts = [0, 1, 2].map(() => {
    const h = keep(sprite(m.heartTex, 0));
    char.add(h);
    return h;
  });
  fx.sighs = [0, 1].map(() => {
    const sf = keep(sprite(m.puffTex, 0));
    char.add(sf);
    return sf;
  });

  ud.fx = fx;
  return fx;
}

// ---------------------------------------------------------------- 对外接口
/** 枪响中弹：开始这个人的淘汰动作（style = drink.shots[].ds；-1 = 没有编号，用原来的瘫倒） */
export function startDeath(char, style, t) {
  const ud = char.userData;
  if (!ud.origPos) ud.origPos = char.position.clone();
  ud.death = { style: Number.isInteger(style) ? style : -1, el: 0, rate: 1, t0: t };
  ud.survive = null;
  ud.handCards.visible = true;
  if (ud.death.style === RARE_DEATH) burstConfetti(char);
}

/** 空枪活下来：开始庆祝动作（style = drink.shots[].ss） */
export function startSurvive(char, style) {
  char.userData.survive = { style: Number.isInteger(style) ? style : 0, el: 0 };
}

/** 新一局 / 变成幽灵：收起所有道具、把身体摆正 */
export function resetFx(char) {
  const ud = char.userData;
  ud.death = null;
  ud.survive = null;
  char.rotation.x = 0;
  if (ud.origPos) {
    char.position.copy(ud.origPos);
    ud.origPos = null;
  }
  ud.bodyRig.scale.set(1, 1, 1);
  ud.head.rotation.z = 0;
  ud.leftArm.rotation.z = 0;
  ud.rightFore.rotation.set(0, 0, 0);
  if (ud.jaw) ud.jaw.rotation.x = 0;
  if (ud.fx) {
    for (const o of ud.fx.all) o.visible = false;
    ud.fx.flag.position.set(0.04, 0.02, 0.27);
  }
  ud.handCards.visible = true;
  ud.revolver.visible = !ud.ghost;
}

/** 这个人现在是不是在演淘汰动作（演完之前别变幽灵） */
export function deathDuration(style) {
  return style === 3 ? 2.4 : style === RARE_DEATH ? 2.6 : 2.5;
}

function burstConfetti(char) {
  const fx = props(char);
  fx.conf.visible = true;
  let seed = (char.userData.seed || 1) * 1000;
  const rnd = () => { seed = (seed * 9301 + 49297) % 233280; return seed / 233280; };
  for (const b of fx.bits) {
    b.mesh.position.set((rnd() - 0.5) * 0.14, 1.50, 0.18);
    const a = rnd() * Math.PI * 2;
    const sp = 0.75 + rnd() * 1.25;
    b.v.set(Math.cos(a) * sp * 0.7, 1.55 + rnd() * 1.55, Math.sin(a) * sp * 0.55 + 0.35);
    b.spin.set(rnd() * 12, rnd() * 12, rnd() * 12);
    b.mesh.rotation.set(rnd() * 6, rnd() * 6, rnd() * 6);
  }
}

/** 每帧在 animateCharacter 最后调用：按淘汰 / 庆祝动作覆盖默认姿势 */
export function applyFx(char, t, dt, { alive, rouletteState }) {
  const ud = char.userData;
  if (ud.ghost) return;
  if (!alive && ud.death && ud.death.style >= 0) {
    ud.death.el += dt * (ud.death.rate || 1);
    deathPose(char, ud.death.style, ud.death.el, t, dt);
  } else if (alive && ud.survive && rouletteState && !rouletteState.bang
             && rouletteState.elapsed >= (rouletteState.fireAt || 2.5) + 0.08) {
    ud.survive.el += dt;
    if (ud.survive.el > 1.75) {
      endSurvive(ud);
    } else {
      survivePose(char, ud.survive.style, ud.survive.el, t);
    }
  } else if (ud.survive && !rouletteState) {
    endSurvive(ud);
  }
}

function endSurvive(ud) {
  ud.survive = null;
  ud.head.rotation.z = 0;
  ud.leftArm.rotation.z = 0;
  ud.handCards.visible = true;
  if (ud.jaw) ud.jaw.rotation.x = 0;
  if (ud.fx) {
    ud.fx.sweat.visible = false;
    ud.fx.peace.visible = false;
    for (const h of ud.fx.hearts) h.visible = false;
    for (const s of ud.fx.sighs) s.visible = false;
  }
}

function deathPose(char, style, e, t, dt) {
  const ud = char.userData;
  const fx = props(char);
  const br = ud.bodyRig;
  if (style === 0) {                                 // 🌶 辣到喷火
    const w = 1 - clamp01((e - 1.55) / 0.45);
    const blush = clamp01(e / 0.16) * (1 - clamp01((e - 2.0) / 0.5));
    for (const b of fx.blush) { b.visible = blush > 0.01; b.material.opacity = 0.85 * blush; }
    const fOn = e > 0.04 && e < 1.65;
    fx.flame.visible = fOn;
    if (fOn) {
      const env = clamp01((e - 0.04) / 0.14) * (1 - clamp01((e - 1.25) / 0.4));
      const pulse = 0.9 + Math.sin(t * 42) * 0.16;
      fx.flame.scale.set(0.85 + 0.3 * env + Math.sin(t * 35) * 0.12, 0.85 + 0.3 * env + Math.sin(t * 29) * 0.12, Math.max(0.05, env * pulse));
      for (const sp of fx.sparks) {
        const ph = (e * 2.2 + sp.ph) % 1;
        const rad = 0.04 + ph * 0.16;
        sp.mesh.position.set(Math.cos(sp.a + t * 5) * rad, Math.sin(sp.a + t * 5) * rad + ph * 0.06, 0.12 + ph * 0.78);
        sp.mesh.scale.setScalar(Math.max(0.01, (1 - ph) * 1.1));
      }
    }
    fx.smoke.forEach((p) => {
      const on = e > 0.06 && e < 2.3;
      p.visible = on;
      if (on) {
        const ph = ((e * 1.15 + p.userData.off) % 1 + 1) % 1;
        p.position.set(
          p.userData.base.x + p.userData.sx * ph * 0.14,
          p.userData.base.y + ph * 0.34,
          p.userData.base.z + Math.sin(t * 6 + p.userData.off * 6) * 0.03,
        );
        p.scale.setScalar(0.09 + ph * 0.15);
        p.material.opacity = 0.72 * Math.sin(ph * Math.PI);
      }
    });
    br.rotation.x = lerp(br.rotation.x, -0.10 + Math.sin(t * 40) * 0.025, w);
    br.position.y = lerp(br.position.y, 0.70, w);
    br.rotation.z = lerp(br.rotation.z, Math.sin(t * 32) * 0.04, w);
    ud.head.rotation.x = lerp(ud.head.rotation.x, -0.16, w);
    ud.head.rotation.z = lerp(0, Math.sin(t * 36) * 0.05, w);
    if (ud.jaw) ud.jaw.rotation.x = lerp(0, 0.42, w);
    ud.handCards.visible = false;
    ud.leftArm.rotation.set(lerp(ud.leftArm.rotation.x, -0.55, w), 0, lerp(0, 0.88 + Math.sin(t * 22) * 0.22, w));
    ud.rightArm.rotation.set(lerp(ud.rightArm.rotation.x, -0.55, w), 0, lerp(0, -0.88 + Math.cos(t * 22) * 0.22, w));
    for (const ey of ud.eyes) ey.scale.y = lerp(ey.scale.y, 1.25, w);
  } else if (style === 1) {                          // 💫 转圈晕倒
    const w = 1 - clamp01((e - 0.60) / 0.45);        // 前 0.6s 剧烈摇晃，随后在特写内清晰歪倒！
    const fall = easeOut((e - 0.55) / 0.50);
    fx.stars.visible = true;
    fx.stars.rotation.y = t * 5.2;
    fx.stars.position.y = 0.34 + Math.sin(t * 7) * 0.02;
    for (const sp of fx.spirals) { sp.visible = true; sp.rotation.z = -t * 10; }
    for (const ey of ud.eyes) ey.scale.y = 1;
    const sway = Math.sin(e * 8.5) * (0.34 * clamp01(e / 0.22));
    br.rotation.z = lerp(0.56 * fall, sway, w);
    br.rotation.x = lerp(0.34 * fall, 0.06, w);
    br.position.y = lerp(0.68 - 0.16 * fall, 0.69, w);
    ud.head.rotation.z = lerp(0.42 * fall, Math.sin(e * 8.5 + 1.2) * 0.38, w);
    ud.head.rotation.x = lerp(0.24 * fall, 0.04, w);
  } else if (style === 2) {                          // 🪑 连人带椅后翻（前移补偿+浅仰角，不穿进背后钢琴）
    const tip = e < 0.42 ? (clamp01(e / 0.42) ** 2) * 0.92
      : 0.92 + Math.sin((e - 0.42) * 12) * 0.08 * Math.exp(-(e - 0.42) * 3.5);
    char.rotation.x = -tip;
    if (ud.origPos) {
      const fwd = Math.sin(tip) * 0.28;
      const up = Math.sin(tip) * 0.16;
      const ry = char.rotation.y;
      char.position.set(ud.origPos.x + Math.sin(ry) * fwd, ud.origPos.y + up, ud.origPos.z + Math.cos(ry) * fwd);
    }
    for (const leg of fx.legs) leg.visible = e > 0.06;
    fx.legs.forEach((leg, i) => {
      leg.rotation.x = 1.55 + Math.sin(t * 13 + i * Math.PI) * 0.32 * Math.exp(-Math.max(0, e - 0.6) * 1.1);
    });
    br.rotation.x = -0.18;
    br.position.y = 0.68;
    br.rotation.z = 0;
    ud.head.rotation.x = -0.15;
    ud.head.rotation.z = 0;
    ud.leftArm.rotation.x = -2.3 + Math.sin(t * 14) * 0.32;
    ud.rightArm.rotation.set(-2.3 + Math.sin(t * 14 + 1) * 0.32, 0, 0.22);
  } else if (style === 3) {                          // 👻 灵魂出窍
    const se = e - 0.08;
    fx.soul.visible = se > 0;
    if (se > 0) {
      const op = clamp01(se / 0.25) * (1 - clamp01((se - 1.65) / 0.45));
      fx.soul.position.set(0.26 + Math.sin(se * 2.6) * 0.05, 1.32 + se * 0.32, 0.20);
      fx.soul.rotation.z = Math.sin(se * 3.2) * 0.12;
      fx.soulArm.rotation.z = -0.7 + Math.sin(se * 15) * 0.65;
      fx.soulM.opacity = 0.80 * op;
      fx.soulEyeM.opacity = 0.95 * op;
      fx.haloM.opacity = 0.92 * op;
    }
    br.rotation.z = Math.min(br.rotation.z, 0.16);   // 轻柔侧倒，兔耳不深插邻座手牌
  } else if (style === 4) {                          // 🏳 举白旗（旗杆锁在右手爪子上，高度稳落特写画面正中）
    const rise = easeOut(e / 0.22);
    const droop = clamp01((e - 1.75) / 0.45);
    const w = rise * (1 - droop * 0.45);
    fx.flag.visible = e < 2.4;
    ud.revolver.visible = false;
    ud.rightArm.rotation.set(lerp(ud.rightArm.rotation.x, -1.35 + droop * 0.45, w), 0, lerp(ud.rightArm.rotation.z, 0.18, w));
    ud.rightFore.rotation.set(lerp(ud.rightFore.rotation.x, 0.95, w), 0, Math.sin(t * 10) * 0.24 * w);
    fx.cloth.rotation.y = Math.sin(t * 14) * 0.35;
    br.rotation.x = lerp(br.rotation.x, 0.04, rise);
    br.position.y = lerp(br.position.y, 0.69, rise);
    br.rotation.z = lerp(br.rotation.z, 0, rise);
    ud.head.rotation.x = lerp(ud.head.rotation.x, 0.20, rise);
    ud.head.rotation.z = lerp(0, 0.14, rise);
  } else if (style === 5) {                          // 💤 当场睡着：伏桌打鼾 + 鼻涕泡 + 特写内立刻冒 Z
    const slam = e < 0.20 ? (clamp01(e / 0.20) ** 2) * 0.88
      : 0.88 - Math.abs(Math.sin((e - 0.20) * 13)) * 0.05 * Math.exp(-(e - 0.20) * 6);
    br.rotation.x = slam;
    br.position.y = 0.68 - slam * 0.035;
    br.rotation.z = 0.04;
    ud.head.rotation.x = ud.hasHat ? 0.16 : 0.26;    // 礼帽不插穿桌面
    ud.head.rotation.z = 0.08;
    for (const ey of ud.eyes) ey.scale.y = 0.08;
    fx.snot.visible = e > 0.15;
    if (fx.snot.visible) {
      fx.snot.scale.setScalar(0.55 + Math.abs(Math.sin((e - 0.15) * 4.2)) * 0.85);
    }
    fx.zzz.forEach((z, i) => {
      const start = 0.18 + i * 0.32;
      const on = e > start;
      z.visible = on;
      if (on) {
        const ph = ((e - start) % 1.35 + 1.35) % 1.35;
        z.position.set(0.16 + ph * 0.16, 1.18 + ph * 0.48, 0.42 + ph * 0.06);
        z.scale.setScalar(0.11 + ph * 0.09);
        z.material.opacity = Math.sin((ph / 1.35) * Math.PI);
      }
    });
  } else if (style === 6) {                          // 🍜 软成面条：压扁同时抬高枢轴，稳稳留在特写镜头正中摊成波浪软饼
    const k = clamp01(e / 0.90);
    const ek = easeOut(k);
    br.position.y = 0.68 + ek * 0.46;
    br.rotation.x = 0.14 * ek;
    br.rotation.z = Math.sin(e * 7.5) * 0.24;
    br.scale.set(
      1 + 0.50 * ek + Math.sin(e * 11) * 0.14,
      Math.max(0.36, 1 - 0.60 * ek),
      1 + 0.32 * ek,
    );
    ud.head.rotation.x = 0.08;
    ud.head.rotation.z = Math.sin(e * 7.5 + 1.3) * 0.40;
    ud.handCards.visible = false;
    ud.leftArm.rotation.set(-0.2 + Math.sin(e * 9) * 0.35, 0, 0.72 + Math.sin(e * 7) * 0.2);
    ud.rightArm.rotation.set(-0.2 + Math.cos(e * 9) * 0.35, 0, -0.72 + Math.cos(e * 7) * 0.2);
  } else if (style === RARE_DEATH) {                 // 🎉 礼花炸裂（稀有）：重力/阻尼同步乘慢放倍率
    const g = 1.85;
    const on = e < 3.2;
    fx.conf.visible = on;
    if (on) {
      const step = dt * (ud.death.rate || 1);
      const drag = Math.max(0, 1 - step * 1.35);
      for (const b of fx.bits) {
        if (b.mesh.position.y > 0.80) {
          b.v.y -= g * step;
          b.v.multiplyScalar(drag);
          b.mesh.position.addScaledVector(b.v, step);
          b.mesh.rotation.x += b.spin.x * step;
          b.mesh.rotation.y += b.spin.y * step;
          b.mesh.rotation.z += b.spin.z * step;
        }
      }
      const fk = 1 - clamp01(e / 0.22);
      fx.popFlash.visible = fk > 0.01;
      if (fx.popFlash.visible) {
        fx.popFlash.scale.setScalar(0.24 + (1 - fk) * 0.52);
        fx.popFlash.material.opacity = fk * 0.45;
      }
    }
  }
}

function survivePose(char, style, e, t) {
  const ud = char.userData;
  const fx = props(char);
  const br = ud.bodyRig;
  const w = clamp01(e / 0.18) * (1 - clamp01((e - 1.4) / 0.35));
  if (style === 0) {                                 // 擦汗（隐藏手牌防插穿耳朵）
    ud.handCards.visible = false;
    fx.sweat.visible = true;
    const ph = (e * 1.2) % 1;
    fx.sweat.position.set(0.165, 0.13 - ph * 0.22, 0.22);
    ud.leftArm.rotation.x = lerp(ud.leftArm.rotation.x, -2.05, w);
    ud.leftArm.rotation.z = lerp(ud.leftArm.rotation.z, -0.42, w);
    ud.leftFore.rotation.x = lerp(ud.leftFore.rotation.x, 0.55 + Math.sin(e * 12) * 0.45, w);
    ud.head.rotation.x = lerp(ud.head.rotation.x, 0.10, w);
  } else if (style === 1) {                          // 比耶（隐藏手牌 + 醒目 ✌️ 标牌置于手掌正前）
    ud.handCards.visible = false;
    fx.peace.visible = w > 0.15;
    fx.peace.scale.setScalar(0.28 * (0.88 + 0.12 * Math.sin(e * 10)));
    ud.leftArm.rotation.x = lerp(ud.leftArm.rotation.x, -1.28, w);
    ud.leftArm.rotation.z = lerp(ud.leftArm.rotation.z, 0.34, w);
    ud.leftFore.rotation.x = lerp(ud.leftFore.rotation.x, -0.22, w);
    ud.head.rotation.z = lerp(0, 0.20, w);
    for (const ey of ud.eyes) ey.scale.y = lerp(ey.scale.y, 0.30, w);   // 眯眼笑
  } else if (style === 2) {                          // 亲一下枪：收拢枪臂到胸前 + 立刻连飞 3 颗大爱心
    ud.rightArm.rotation.set(lerp(ud.rightArm.rotation.x, -0.95, w), lerp(0, 0.28, w), lerp(ud.rightArm.rotation.z, -0.22, w));
    ud.rightFore.rotation.set(lerp(0, -0.55, w), lerp(0, 0.38, w), 0);
    fx.hearts.forEach((h, i) => {
      const he = e - 0.06 - i * 0.22;
      h.visible = he > 0 && he < 1.35;
      if (h.visible) {
        const p = he / 1.35;
        h.position.set(-0.08 + (i - 1) * 0.12 + Math.sin(he * 6 + i) * 0.04, 1.46 + p * 0.52, 0.36);
        h.scale.setScalar(0.16 + p * 0.10);
        h.material.opacity = Math.sin(p * Math.PI);
      }
    });
    ud.head.rotation.y = lerp(ud.head.rotation.y, -0.32, w);
    ud.head.rotation.z = lerp(0, -0.14, w);
    if (ud.jaw) ud.jaw.rotation.x = 0;
  } else {                                           // 瘫在椅背上大喘气 + 喘气白雾
    br.rotation.x = lerp(br.rotation.x, -0.34, w);
    br.position.y = lerp(br.position.y, 0.68 + Math.sin(t * 15) * 0.022, w);
    ud.head.rotation.x = lerp(ud.head.rotation.x, -0.32, w);
    if (ud.jaw) ud.jaw.rotation.x = lerp(0, 0.35 + Math.sin(t * 15) * 0.1, w);
    ud.leftArm.rotation.x = lerp(ud.leftArm.rotation.x, 0.3, w);
    fx.sighs.forEach((sf, i) => {
      const se = e - 0.08 - i * 0.35;
      sf.visible = se > 0 && se < 1.1;
      if (sf.visible) {
        const p = se / 1.1;
        sf.position.set((i ? 0.06 : -0.05), 1.46 + p * 0.38, 0.30 + p * 0.12);
        sf.scale.setScalar(0.12 + p * 0.16);
        sf.material.opacity = 0.65 * Math.sin(p * Math.PI);
      }
    });
  }
}
