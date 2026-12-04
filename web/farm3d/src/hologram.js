// 萌宠小农场 3D · 农场展台全息投影（4.5.6）
// 点击农场展台：从玻璃罩顶部射出一道投影光柱，在展台上空展开一个放大约 3.5 倍、缓慢旋转的全息作物，
// 自下而上「扫描成形」，带菲涅尔边缘光、流动扫描线、偶发横向故障、旋转刻度环和上升光点；再点一次 / 点别处收起。
// 零真光源：全部为加色混合 + 后期泛光；着色器不用 pow，normalize 都做了防 NaN 保护。
import * as THREE from 'three';
import { buildCrop, animateCrop, CROP_BY_ID } from './crops.js';

const HOLO_VS = /* glsl */`
uniform float uTime;
uniform float uGlitch;
varying vec3 vN;
varying vec3 vV;
varying float vY;
void main() {
  vec4 p = vec4(position, 1.0);
  vec3 n = normal;
#ifdef USE_INSTANCING
  p = instanceMatrix * p;
  n = mat3(instanceMatrix) * n;
#endif
  vec4 wp = modelMatrix * p;
  // 偶发横向故障：少数细横条瞬间错位
  float row = floor(wp.y * 22.0) + floor(uTime * 9.0) * 7.0;
  float hit = step(0.972, fract(sin(row * 12.9898) * 43758.5453));
  wp.x += hit * uGlitch * 0.05;
  vY = wp.y;
  vec4 mv = viewMatrix * wp;
  vV = -mv.xyz;
  vN = mat3(viewMatrix) * mat3(modelMatrix) * n;
  gl_Position = projectionMatrix * mv;
}`;

const HOLO_FS = /* glsl */`
uniform vec3 uColor;
uniform vec3 uRim;
uniform float uTime;
uniform float uReveal;
uniform float uBaseY;
uniform float uTopY;
uniform float uAlpha;
uniform float uGain;
uniform float uDay;
varying vec3 vN;
varying vec3 vV;
varying float vY;
vec3 safeNorm(vec3 v, vec3 fb) {
  float l = length(v);
  return l > 1e-5 ? v / l : fb;
}
void main() {
  float span = max(0.001, uTopY - uBaseY);
  float h = clamp((vY - uBaseY) / span, 0.0, 1.0);
  if (h > uReveal) discard;
  vec3 n = safeNorm(vN, vec3(0.0, 0.0, 1.0));
  vec3 v = safeNorm(vV, vec3(0.0, 0.0, 1.0));
  float fres = clamp(1.0 - abs(dot(n, v)), 0.0, 1.0);
  float rim = fres * fres;
  float fine = 0.5 + 0.5 * sin(vY * 95.0 - uTime * 6.0);
  float bandPos = fract(uTime * 0.32);
  float band = clamp(1.0 - abs(h - bandPos) * 14.0, 0.0, 1.0);
  float front = clamp(1.0 - (uReveal - h) * 28.0, 0.0, 1.0) * step(uReveal, 0.999);
  float flick = 0.93 + 0.07 * sin(uTime * 41.0) * sin(uTime * 17.0);
  // 主体保留青色（形状看得清），边缘与扫描带提亮
  vec3 body = uColor * (0.55 + 0.25 * fine);
  vec3 col = mix(body, uRim, clamp(rim * 0.85, 0.0, 1.0));
  col += vec3(0.75, 1.0, 1.0) * (band * 0.28 + front * 0.9);
  float a = (0.30 + 0.16 * fine + 0.45 * rim + band * 0.18 + front * 0.6) * flick * uAlpha;
  // 白天：背景很亮，改成深一点、更实的青色玻璃，靠颜色反差而不是亮度来显形
  vec3 dayCol = mix(uColor * vec3(0.35, 0.62, 0.78), uRim * 0.85, clamp(rim, 0.0, 1.0)) + vec3(0.55, 0.95, 1.0) * (band * 0.35 + front * 0.8);
  col = mix(col, dayCol, uDay);
  a = mix(a, a * 1.25 + 0.14, uDay);
  a = clamp(a, 0.0, 0.92);
  gl_FragColor = vec4(clamp(col * uGain, 0.0, 4.0), a);
}`;

const BEAM_VS = /* glsl */`
varying vec2 vUv;
void main() { vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }`;

const BEAM_FS = /* glsl */`
uniform vec3 uColor;
uniform float uTime;
uniform float uAlpha;
uniform float uGain;
varying vec2 vUv;
void main() {
  float hgt = clamp(vUv.y, 0.0, 1.0);
  float fade = (1.0 - hgt) * (1.0 - hgt) * 0.75 + 0.25 * (1.0 - hgt);
  float streak = 0.55 + 0.45 * sin(vUv.x * 6.2831853 * 18.0 + uTime * 1.6);
  float flow = 0.6 + 0.4 * sin(hgt * 40.0 - uTime * 9.0);
  float a = clamp(fade * streak * flow * 0.38 * uAlpha, 0.0, 1.0);
  gl_FragColor = vec4(uColor * uGain, a);
}`;

function ringTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 256;
  const g = c.getContext('2d');
  g.translate(128, 128);
  g.strokeStyle = '#ffffff';
  g.lineCap = 'round';
  // 外圈：分段弧
  g.lineWidth = 5;
  for (let i = 0; i < 6; i++) {
    const a0 = (i / 6) * Math.PI * 2 + 0.08;
    g.beginPath();
    g.arc(0, 0, 116, a0, a0 + Math.PI * 2 / 6 - 0.22);
    g.stroke();
  }
  // 刻度
  g.lineWidth = 2;
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * Math.PI * 2;
    const r0 = i % 6 === 0 ? 92 : 100;
    g.beginPath();
    g.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
    g.lineTo(Math.cos(a) * 106, Math.sin(a) * 106);
    g.stroke();
  }
  // 内圈细环
  g.lineWidth = 1.5;
  g.beginPath();
  g.arc(0, 0, 78, 0, Math.PI * 2);
  g.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

const RARITY_COLOR = {
  common: 0xa5d8ff, uncommon: 0x8ce99a, rare: 0x74c0fc, epic: 0xb197fc, legendary: 0xffd43b, mythic: 0xff8fc8,
};

export function createHologram(K) {
  const root = new THREE.Group();
  root.visible = false;
  const tint = new THREE.Color(0x63e6ff);
  const rimTint = new THREE.Color(0xffffff);

  const holoMat = new THREE.ShaderMaterial({
    vertexShader: HOLO_VS, fragmentShader: HOLO_FS,
    uniforms: {
      uColor: { value: tint }, uRim: { value: rimTint }, uTime: { value: 0 }, uReveal: { value: 0 },
      uBaseY: { value: 0 }, uTopY: { value: 1 }, uAlpha: { value: 1 }, uGlitch: { value: 1 }, uGain: { value: 1 }, uDay: { value: 0 },
    },
    transparent: true, depthWrite: false, blending: THREE.NormalBlending, side: THREE.FrontSide,
  });
  holoMat.userData.outlineParameters = { visible: false };
  const holoPts = new THREE.PointsMaterial({
    color: tint, size: 0.05, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.9,
  });
  const holoSprite = new THREE.SpriteMaterial({
    color: tint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.8,
  });

  // 投影光柱（玻璃罩顶 → 全息底座），开口圆锥
  const beamMat = new THREE.ShaderMaterial({
    vertexShader: BEAM_VS, fragmentShader: BEAM_FS,
    uniforms: { uColor: { value: tint }, uTime: { value: 0 }, uAlpha: { value: 0 }, uGain: { value: 1 } },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  beamMat.userData.outlineParameters = { visible: false };
  const beam = new THREE.Mesh(new THREE.CylinderGeometry(0.62, 0.1, 1, 40, 1, true), beamMat);
  beam.renderOrder = 6;
  root.add(beam);

  // 底座刻度环 ×2（反向旋转）+ 光柱底部的发射口小环
  const ringTex = ringTexture();
  const ringMatA = new THREE.MeshBasicMaterial({
    map: ringTex, color: tint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, opacity: 0,
  });
  ringMatA.userData.outlineParameters = { visible: false };
  const ringMatB = ringMatA.clone();
  ringMatB.userData.outlineParameters = { visible: false };
  const ringA = new THREE.Mesh(new THREE.PlaneGeometry(1.7, 1.7), ringMatA);
  ringA.rotation.x = -Math.PI / 2;
  ringA.renderOrder = 7;
  const ringB = new THREE.Mesh(new THREE.PlaneGeometry(1.15, 1.15), ringMatB);
  ringB.rotation.x = -Math.PI / 2;
  ringB.renderOrder = 7;
  root.add(ringA, ringB);

  // 上升光点
  const N_MOTES = 46;
  const moteGeo = new THREE.BufferGeometry();
  const motePos = new Float32Array(N_MOTES * 3);
  const moteSeed = [];
  for (let i = 0; i < N_MOTES; i++) {
    moteSeed.push({ a: Math.random() * Math.PI * 2, r: 0.1 + Math.random() * 0.55, y: Math.random(), s: 0.25 + Math.random() * 0.45 });
  }
  moteGeo.setAttribute('position', new THREE.BufferAttribute(motePos, 3));
  const moteMat = new THREE.PointsMaterial({
    color: tint, size: 0.045, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
  });
  const motes = new THREE.Points(moteGeo, moteMat);
  motes.frustumCulled = false;
  root.add(motes);

  const model = new THREE.Group();        // 旋转体
  root.add(model);
  let crop = null;

  const st = {
    slot: -1, phase: 'off', t0: 0, baseY: 1.6, topY: 3.4, standTop: 1.0, height: 1.8,
    item: null, info: null, animOk: true, lastPoke: 0,
  };

  function clearModel() {
    if (crop) { model.remove(crop); crop = null; }
  }

  // 只保留作物本体：巨型光柱 / 光环、闪光精灵、粒子、地面土盘等特效部件一律隐藏（否则会变成一片片白板）
  function holoify(obj, totalH, minY) {
    const box = new THREE.Box3();
    obj.updateMatrixWorld(true);
    obj.traverse((o) => {
      if (o.isSprite || o.isPoints || o.isLine) { o.visible = false; return; }
      if (!o.isMesh) return;
      const m = Array.isArray(o.material) ? o.material[0] : o.material;
      const fx = !m || m.transparent || m.depthWrite === false || (m.blending && m.blending !== THREE.NormalBlending);
      if (fx) { o.visible = false; return; }
      if (o.geometry) {
        box.setFromObject(o);
        const hgt = box.max.y - box.min.y;
        if (hgt < totalH * 0.025 && box.max.y < minY + totalH * 0.12) { o.visible = false; return; }   // 地面土盘
      }
      o.material = holoMat;
      o.castShadow = false;
      o.receiveShadow = false;
      o.renderOrder = 8;
    });
  }

  function info(item) {
    const spec = CROP_BY_ID[item.crop];
    const rar = item.rarity && RARITY_COLOR[item.rarity] ? item.rarity : null;
    return {
      name: spec ? spec.name : item.crop,
      ico: spec ? spec.ico : '🌱',
      rarity: rar,
      giant: item.size === 'giant',
      traits: Array.isArray(item.traits) ? item.traits : [],
      mystery: !!item.mystery,
    };
  }

  /**
   * 打开全息投影。
   * @param slot   展台序号
   * @param item   展台展品 {crop,size,traits,mystery,rarity?}
   * @param pos    展台世界坐标（底座中心）
   * @param standTop 玻璃罩顶部高度（相对展台）
   */
  function show(t, slot, item, pos, standTop, { gold = false } = {}) {
    const spec = item && CROP_BY_ID[item.crop];
    if (!spec) return false;
    clearModel();
    st.slot = slot;
    st.item = item;
    st.info = info(item);
    const giant = item.size === 'giant';
    tint.set(gold ? 0xffd36b : (st.info.rarity === 'mythic' ? 0x8fe8ff : 0x63e6ff));
    rimTint.set(gold ? 0xfff3bf : (RARITY_COLOR[st.info.rarity] || 0xffffff));

    root.position.copy(pos);
    st.standTop = standTop;
    st.height = giant ? 2.9 : 2.5;
    st.baseY = standTop + 0.62;
    st.topY = st.baseY + st.height;

    crop = buildCrop(K, spec, { stage: 3, size: item.size, traits: (item.traits || []).slice(0, 2), soilTop: 0x8a6a48, compactFx: true });
    let box = new THREE.Box3().setFromObject(crop);
    holoify(crop, Math.max(0.15, box.max.y - box.min.y), box.min.y);
    // 按留下来的本体重新量尺寸
    box = new THREE.Box3();
    crop.traverse((o) => { if (o.isMesh && o.visible && o.material === holoMat) box.expandByObject(o); });
    if (box.isEmpty()) box.setFromObject(crop);
    const h = Math.max(0.15, box.max.y - box.min.y);
    const s = st.height / h;
    crop.scale.setScalar(s);
    crop.position.y = st.baseY - box.min.y * s;
    model.add(crop);
    st.animOk = true;

    beam.position.y = (standTop + st.baseY) / 2 + 0.02;
    beam.scale.set(1, Math.max(0.05, st.baseY - standTop), 1);
    ringA.position.y = st.baseY + 0.01;
    ringB.position.y = st.baseY + 0.02;

    st.phase = 'in';
    st.t0 = t;
    root.visible = true;
    return true;
  }

  function hide(t) {
    if (st.phase === 'off' || st.phase === 'out') return;
    st.phase = 'out';
    st.t0 = t;
  }

  function update(t, dt, camera, { day = 1 } = {}) {
    if (st.phase === 'off') return false;
    const e = t - st.t0;
    let reveal = 1;
    let alpha = 1;
    if (st.phase === 'in') {
      const k = Math.min(1, e / 1.15);
      reveal = k < 0.25 ? 0 : (k - 0.25) / 0.75;
      const inv = 1 - Math.min(1, reveal);
      reveal = 1 - inv * inv;
      alpha = Math.min(1, e / 0.25);
      if (k >= 1) st.phase = 'on';
    } else if (st.phase === 'out') {
      const k = Math.min(1, e / 0.45);
      reveal = 1 - k;
      alpha = 1 - k * 0.6;
      if (k >= 1) {
        st.phase = 'off';
        root.visible = false;
        clearModel();
        st.slot = -1;
        return false;
      }
    }
    // 白天亮背景上加色混合偏淡，提高增益；夜里柔和一点
    const gain = 1.0 + 0.7 * (1 - Math.max(0, Math.min(1, day)));
    holoMat.uniforms.uTime.value = t;
    holoMat.uniforms.uReveal.value = reveal;
    holoMat.uniforms.uBaseY.value = root.position.y + st.baseY;
    holoMat.uniforms.uTopY.value = root.position.y + st.topY;
    holoMat.uniforms.uAlpha.value = alpha;
    holoMat.uniforms.uGain.value = gain;
    holoMat.uniforms.uDay.value = Math.max(0, Math.min(1, (day - 0.35) / 0.5));
    holoMat.uniforms.uGlitch.value = st.phase === 'on' ? 1 : 2.2;
    beamMat.uniforms.uTime.value = t;
    beamMat.uniforms.uAlpha.value = (st.phase === 'in' ? Math.min(1, e / 0.3) : alpha) * (0.55 + 0.45 * (1 - Math.max(0, Math.min(1, day))));
    beamMat.uniforms.uGain.value = gain;
    const ringA0 = Math.min(1, Math.max(0, (e - 0.15) / 0.4));
    const ringScale = st.phase === 'in' ? 0.4 + 0.6 * ringA0 : 1;
    ringMatA.opacity = 0.75 * alpha * (st.phase === 'in' ? ringA0 : 1);
    ringMatB.opacity = 0.55 * alpha * (st.phase === 'in' ? ringA0 : 1);
    ringA.scale.setScalar(ringScale * (st.info && st.info.giant ? 1.15 : 1));
    ringB.scale.setScalar(ringScale);
    ringA.rotation.z = t * 0.35;
    ringB.rotation.z = -t * 0.6;
    moteMat.opacity = 0.85 * alpha;
    const span = st.topY - st.standTop;
    for (let i = 0; i < N_MOTES; i++) {
      const m = moteSeed[i];
      const y = (m.y + t * m.s * 0.25) % 1;
      const r = m.r * (0.35 + 0.65 * y);
      motePos[i * 3] = Math.cos(m.a + t * 0.4) * r;
      motePos[i * 3 + 1] = st.standTop + y * span;
      motePos[i * 3 + 2] = Math.sin(m.a + t * 0.4) * r;
    }
    moteGeo.attributes.position.needsUpdate = true;
    model.rotation.y += dt * 0.55;
    model.position.y = Math.sin(t * 1.3) * 0.035;
    if (crop && st.animOk) {
      try { animateCrop(crop, t, 1.7, camera, 0.4); } catch (err) { st.animOk = false; }
    }
    return true;
  }

  /** 全息体顶部的世界坐标（放信息卡） */
  function topWorld(out = new THREE.Vector3()) {
    return out.set(root.position.x, root.position.y + st.topY + 0.15, root.position.z);
  }

  /** 镜头聚焦点：展台与全息体顶部之间偏上，让展台、光柱、全息体和信息卡都在画面里 */
  function focusPoint(out = new THREE.Vector3()) {
    return out.set(root.position.x, root.position.y + st.standTop + (st.topY - st.standTop) * 0.64, root.position.z);
  }

  return {
    root, show, hide, update, topWorld, focusPoint,
    get active() { return st.phase !== 'off'; },
    get open() { return st.phase === 'in' || st.phase === 'on'; },
    get slot() { return st.slot; },
    get info() { return st.info; },
  };
}
