// 萌宠小农场 3D · 农场展台全息投影（4.5.6 / 4.5.7 特效升级）
// 点击农场展台：玻璃罩顶端发射口亮起星芒，射出双层体积光束，在展台上空以激光扫描环自下而上打印出全息作物；
// 采用「深度预通 + 透明渲染」消除背面花瓣穿插糊成一团的问题，保留作物原软陶分色层次与 3D 立体明暗，
// 按品质（普通/稀有/史诗/传说/神话）与变异（彩虹/黄金/冰晶/熔岩/星月）切换专属全息配色与星轨光环；
// 零真光源：全部为着色器自发光与后期泛光；不使用指数函数、normalize 均有防 NaN 保护。
import * as THREE from 'three';
import { buildCrop, animateCrop, CROP_BY_ID } from './crops.js';

// ---------------------------------------------------------------- 着色器（全防 NaN、零真光源）
const DEPTH_VS = /* glsl */`
uniform float uTime;
uniform float uGlitch;
varying float vY;
void main() {
  vec4 p = vec4(position, 1.0);
#ifdef USE_INSTANCING
  p = instanceMatrix * p;
#endif
  vec4 wp = modelMatrix * p;
  float burst = step(0.84, fract(uTime * 0.28));
  float row = floor(wp.y * 26.0) + floor(uTime * 11.0) * 7.0;
  float hit = step(0.968, fract(sin(row * 12.9898) * 43758.5453));
  wp.x += hit * uGlitch * (0.25 + 0.75 * burst) * 0.036;
  vY = wp.y;
  gl_Position = projectionMatrix * viewMatrix * wp;
}`;

const DEPTH_FS = /* glsl */`
uniform float uReveal;
uniform float uBaseY;
uniform float uTopY;
varying float vY;
void main() {
  float span = max(0.001, uTopY - uBaseY);
  float h = clamp((vY - uBaseY) / span, 0.0, 1.0);
  if (h > uReveal) discard;
  gl_FragColor = vec4(0.0);
}`;

const HOLO_VS = /* glsl */`
uniform float uTime;
uniform float uGlitch;
varying vec3 vN;
varying vec3 vV;
varying float vY;
varying float vX;
void main() {
  vec4 p = vec4(position, 1.0);
  vec3 n = normal;
#ifdef USE_INSTANCING
  p = instanceMatrix * p;
  n = mat3(instanceMatrix) * n;
#endif
  vec4 wp = modelMatrix * p;
  // 节制型偶发横向故障：每数秒闪一瞬细横条，成形/收起阶段更明显
  float burst = step(0.84, fract(uTime * 0.28));
  float row = floor(wp.y * 26.0) + floor(uTime * 11.0) * 7.0;
  float hit = step(0.968, fract(sin(row * 12.9898) * 43758.5453));
  wp.x += hit * uGlitch * (0.25 + 0.75 * burst) * 0.036;
  vY = wp.y;
  vX = wp.x + wp.z;
  vec4 mv = viewMatrix * wp;
  vV = -mv.xyz;
  vN = mat3(viewMatrix) * mat3(modelMatrix) * n;
  gl_Position = projectionMatrix * mv;
}`;

const HOLO_FS = /* glsl */`
uniform vec3 uColor;
uniform vec3 uRim;
uniform vec3 uAccent;
uniform vec3 uPartCol;
uniform float uPartMix;
uniform float uTime;
uniform float uReveal;
uniform float uBaseY;
uniform float uTopY;
uniform float uAlpha;
uniform float uGain;
uniform float uDay;
uniform float uRainbow;
uniform float uFlash;
varying vec3 vN;
varying vec3 vV;
varying float vY;
varying float vX;

vec3 safeNorm(vec3 v, vec3 fb) {
  float l = length(v);
  return l > 1e-5 ? v / l : fb;
}
vec3 rainbowAt(float x) {
  return 0.56 + 0.44 * cos(6.2831853 * x + vec3(0.0, 2.094395, 4.18879));
}

void main() {
  float span = max(0.001, uTopY - uBaseY);
  float h = clamp((vY - uBaseY) / span, 0.0, 1.0);
  if (h > uReveal) discard;

  vec3 n = safeNorm(vN, vec3(0.0, 0.0, 1.0));
  vec3 v = safeNorm(vV, vec3(0.0, 0.0, 1.0));
  // 虚拟柔和主光：让软陶花瓣、果身、叶片的 3D 凹凸立体感清晰可辨
  vec3 lDir = normalize(vec3(0.42, 0.78, 0.46));
  float ndl = clamp(dot(n, lDir), 0.0, 1.0);
  float shade = 0.54 + 0.46 * ndl;

  // 锐利双阶菲涅尔边缘光
  float fres = clamp(1.0 - abs(dot(n, v)), 0.0, 1.0);
  float rim2 = fres * fres;
  float rim4 = rim2 * rim2;

  // 精密扫描线 + 极轻微晶格纹 + 周期向上扫过的全息扫描光带
  float fine = 0.5 + 0.5 * sin(vY * 128.0 - uTime * 5.8);
  float grid = 0.92 + 0.08 * sin(vX * 52.0 + uTime * 1.4);
  float bandPos = fract(uTime * 0.28);
  float dBand = h - bandPos;
  float band = clamp(1.0 - abs(dBand) * 15.0, 0.0, 1.0);
  float bandTail = clamp(1.0 + dBand * 6.5, 0.0, 1.0) * step(dBand, 0.0) * step(-0.18, dBand);
  float scanWave = band * band + bandTail * 0.22;

  // 激光成形前沿（自下而上打印边界的灼热亮带）
  float front = clamp(1.0 - (uReveal - h) * 32.0, 0.0, 1.0) * step(uReveal, 0.998);
  float flick = 0.95 + 0.05 * sin(uTime * 37.0) * sin(uTime * 19.0);

  // 保留原作物分色层次，同时融合品质主题色与双色边缘色散
  vec3 baseHue = mix(uColor, uPartCol, uPartMix);
  vec3 specCol = rainbowAt(h * 0.75 - uTime * 0.34 + fres * 0.25);
  vec3 rimCol = mix(uRim, uAccent, clamp(sin(h * 5.2 - uTime * 2.2) * 0.5 + 0.5, 0.0, 1.0) * 0.55);
  rimCol = mix(rimCol, specCol * 1.25, uRainbow);
  baseHue = mix(baseHue, mix(baseHue, specCol, 0.52), uRainbow);

  // 夜间/黄昏：剔透饱和的宝石全息晶体，边缘流光不过曝
  vec3 nightBody = baseHue * shade * (0.68 + 0.22 * fine) * grid;
  vec3 nightCol = mix(nightBody, rimCol * 1.15, clamp(rim2 * 0.65 + rim4 * 0.42, 0.0, 1.0));
  nightCol += rimCol * (scanWave * 0.42 + front * 1.05 + uFlash * 0.45);

  // 白天：高饱和宝石蓝/粉/金玻璃质感 + 明亮高对比边缘与扫描带，在亮天空前依旧鲜明通透不发灰
  vec3 dayBody = mix(uColor * 0.68, uPartCol * 0.90, uPartMix * 0.90) * shade * (0.80 + 0.20 * fine) * grid;
  vec3 dayCol = mix(dayBody, rimCol * 1.16, clamp(rim2 * 0.68 + rim4 * 0.48, 0.0, 1.0));
  dayCol += mix(vec3(0.84, 0.98, 1.0), rimCol, 0.55) * (scanWave * 0.50 + front * 1.05 + uFlash * 0.40);

  vec3 col = mix(nightCol, dayCol, uDay);
  // 实体感核心 + 锐利边缘不透明度，配合深度预通确保花瓣与主体层次分明
  float aCore = mix(0.50, 0.70, uDay);
  float a = (aCore + 0.13 * fine + 0.36 * rim2 + 0.20 * rim4 + scanWave * 0.22 + front * 0.60) * flick * uAlpha;
  a = clamp(a, 0.0, 0.94);

  // 节制泛光增益：边缘与扫描前沿出柔光，中心保留鲜明色彩层次
  float bloomBoost = uGain * (0.88 + 0.34 * rim4 + 0.42 * front + 0.22 * scanWave);
  gl_FragColor = vec4(clamp(col * bloomBoost, 0.0, 2.35), a);
}`;

const BEAM_VS = /* glsl */`
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
void main() {
  vUv = uv;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vV = -mv.xyz;
  vN = normalMatrix * normal;
  gl_Position = projectionMatrix * mv;
}`;

const BEAM_FS = /* glsl */`
uniform vec3 uColor;
uniform vec3 uAccent;
uniform float uTime;
uniform float uAlpha;
uniform float uGain;
uniform float uInner;
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
vec3 safeNorm(vec3 v, vec3 fb) {
  float l = length(v);
  return l > 1e-5 ? v / l : fb;
}
void main() {
  float hgt = clamp(vUv.y, 0.0, 1.0);
  vec3 n = safeNorm(vN, vec3(0.0, 0.0, 1.0));
  vec3 v = safeNorm(vV, vec3(0.0, 0.0, 1.0));
  // 边缘柔化：光柱轮廓丝滑消散，无生硬几何边线
  float edge = clamp(abs(dot(n, v)), 0.0, 1.0);
  float soft = edge * edge;
  float bottomGlow = (1.0 - hgt) * (1.0 - hgt);
  float fade = bottomGlow * 0.68 + (1.0 - hgt) * 0.32;
  float rays = 0.62 + 0.38 * sin(vUv.x * 6.2831853 * 12.0 + uTime * 1.2);
  float flow = 0.68 + 0.32 * sin(hgt * 28.0 - uTime * 8.2);
  float pulse = clamp(1.0 - abs(hgt - fract(uTime * 0.55)) * 6.5, 0.0, 1.0);
  vec3 col = mix(uColor, uAccent, hgt * 0.45 + pulse * 0.35);
  float density = mix(0.58, 0.84, uInner);
  float a = clamp(fade * soft * rays * flow * density * uAlpha + bottomGlow * soft * 0.34 * uAlpha + pulse * soft * 0.20 * uAlpha, 0.0, 0.95);
  gl_FragColor = vec4(clamp(col * uGain * (1.05 + 0.38 * uInner + 0.32 * pulse), 0.0, 2.4), a);
}`;

// ---------------------------------------------------------------- 程序纹理（零外部图片）
function makeOuterRingTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 512;
  const g = c.getContext('2d');
  g.translate(256, 256);
  g.strokeStyle = '#ffffff';
  g.fillStyle = '#ffffff';
  g.lineCap = 'round';
  // 外圈 6 段精密星弧
  g.lineWidth = 7;
  for (let i = 0; i < 6; i++) {
    const a0 = (i / 6) * Math.PI * 2 + 0.09;
    g.beginPath();
    g.arc(0, 0, 234, a0, a0 + Math.PI * 2 / 6 - 0.22);
    g.stroke();
  }
  // 细伴随外线
  g.globalAlpha = 0.48;
  g.lineWidth = 2.5;
  g.beginPath();
  g.arc(0, 0, 218, 0, Math.PI * 2);
  g.stroke();
  g.globalAlpha = 1.0;
  // 72 刻度线（主刻度更长更亮）
  for (let i = 0; i < 72; i++) {
    const a = (i / 72) * Math.PI * 2;
    const major = i % 6 === 0;
    g.lineWidth = major ? 4 : 2;
    g.globalAlpha = major ? 0.95 : 0.45;
    const r0 = major ? 186 : 198;
    const r1 = 212;
    g.beginPath();
    g.moveTo(Math.cos(a) * r0, Math.sin(a) * r0);
    g.lineTo(Math.cos(a) * r1, Math.sin(a) * r1);
    g.stroke();
  }
  // 4 方位星菱标记
  g.globalAlpha = 1.0;
  for (let i = 0; i < 4; i++) {
    g.save();
    g.rotate((i / 4) * Math.PI * 2);
    g.translate(234, 0);
    g.beginPath();
    g.moveTo(11, 0); g.lineTo(0, 6); g.lineTo(-11, 0); g.lineTo(0, -6); g.closePath();
    g.fill();
    g.restore();
  }
  // 内圈纤细光环
  g.globalAlpha = 0.6;
  g.lineWidth = 3;
  g.beginPath();
  g.arc(0, 0, 158, 0, Math.PI * 2);
  g.stroke();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeInnerRingTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 512;
  const g = c.getContext('2d');
  g.translate(256, 256);
  // 底座中心柔和发光盘
  const grd = g.createRadialGradient(0, 0, 8, 0, 0, 215);
  grd.addColorStop(0.0, 'rgba(255,255,255,0.42)');
  grd.addColorStop(0.42, 'rgba(255,255,255,0.16)');
  grd.addColorStop(0.75, 'rgba(255,255,255,0.04)');
  grd.addColorStop(1.0, 'rgba(255,255,255,0.0)');
  g.fillStyle = grd;
  g.beginPath();
  g.arc(0, 0, 215, 0, Math.PI * 2);
  g.fill();
  // 虚线轨道环
  g.strokeStyle = '#ffffff';
  g.lineWidth = 5;
  g.setLineDash([16, 14]);
  g.beginPath();
  g.arc(0, 0, 210, 0, Math.PI * 2);
  g.stroke();
  g.setLineDash([]);
  // 8 颗轨道亮星点
  g.fillStyle = '#ffffff';
  for (let i = 0; i < 8; i++) {
    const a = (i / 8) * Math.PI * 2;
    g.beginPath();
    g.arc(Math.cos(a) * 165, Math.sin(a) * 165, i % 2 === 0 ? 7 : 4, 0, Math.PI * 2);
    g.fill();
  }
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

function makeSparkleTexture() {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  // 柔和发光圆核 + 纤细四角星芒（彻底告别硬方块粒子）
  const grd = g.createRadialGradient(32, 32, 0, 32, 32, 30);
  grd.addColorStop(0.0, 'rgba(255,255,255,1.0)');
  grd.addColorStop(0.26, 'rgba(255,255,255,0.78)');
  grd.addColorStop(0.62, 'rgba(255,255,255,0.18)');
  grd.addColorStop(1.0, 'rgba(255,255,255,0.0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 64, 64);
  g.fillStyle = 'rgba(255,255,255,0.92)';
  g.beginPath();
  g.moveTo(32, 3); g.lineTo(35.2, 28.8); g.lineTo(61, 32); g.lineTo(35.2, 35.2);
  g.lineTo(32, 61); g.lineTo(28.8, 35.2); g.lineTo(3, 32); g.lineTo(28.8, 28.8);
  g.closePath();
  g.fill();
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

// ---------------------------------------------------------------- 品质 & 变异全息主题色板
const RARITY_THEME = {
  common:    { body: 0x3ce2ff, rim: 0xdcfbff, accent: 0x74c0fc, ring: 0x5ce6ff, orbits: 1 },
  uncommon:  { body: 0x45e8c2, rim: 0xe3fffa, accent: 0x74f0ff, ring: 0x5be8c8, orbits: 1 },
  rare:      { body: 0x3eb4ff, rim: 0xe0f3ff, accent: 0x7ce8ff, ring: 0x5cc4ff, orbits: 1 },
  epic:      { body: 0xb178ff, rim: 0xf4e3ff, accent: 0xff94e2, ring: 0xc28cff, orbits: 1 },
  legendary: { body: 0xffbc38, rim: 0xfff5c4, accent: 0xffdf7a, ring: 0xffcb4d, orbits: 2 },
  mythic:    { body: 0xff7ac8, rim: 0xfff2d6, accent: 0x6ef2ff, ring: 0xff94d4, orbits: 2 },
};

const TRAIT_OVERRIDE = {
  gold:      { rim: 0xfff0a6, accent: 0xffc940, ring: 0xffd24d },
  golden:    { rim: 0xfff0a6, accent: 0xffc940, ring: 0xffd24d },
  frost:     { rim: 0xe8fbff, accent: 0x7ae8ff, ring: 0x8ceeff },
  crystal:   { rim: 0xe8fbff, accent: 0x7ae8ff, ring: 0x8ceeff },
  lava:      { rim: 0xffcf94, accent: 0xff6b45, ring: 0xff8252 },
  star:      { rim: 0xe6e0ff, accent: 0x8fa8ff, ring: 0xa2b4ff },
  starlight: { rim: 0xe6e0ff, accent: 0x8fa8ff, ring: 0xa2b4ff },
};

export function createHologram(K) {
  const root = new THREE.Group();
  root.visible = false;

  const bodyTint = new THREE.Color(0x3ce2ff);
  const rimTint = new THREE.Color(0xe0fbff);
  const accentTint = new THREE.Color(0x74c0fc);
  const ringTint = new THREE.Color(0x5ce6ff);
  const goldAccent = new THREE.Color(0xffd25a);

  // 共享全息 Uniform（克隆子材质共享同一组 uniform 对象，每帧只需更新一次，0 额外开销）
  const sharedU = {
    uColor: { value: bodyTint },
    uRim: { value: rimTint },
    uAccent: { value: accentTint },
    uTime: { value: 0 },
    uReveal: { value: 0 },
    uBaseY: { value: 0 },
    uTopY: { value: 1 },
    uAlpha: { value: 1 },
    uGlitch: { value: 1 },
    uGain: { value: 1 },
    uDay: { value: 0 },
    uRainbow: { value: 0 },
    uFlash: { value: 0 },
  };

  // 深度预通材质（放在透明通道 renderOrder 8，位于光柱/底座环之后、全息着色体之前）：
  // 写入前置实体深度并加 polygonOffset 消除 1-ULP 误差，彻底杜绝背面花瓣穿插
  const depthMat = new THREE.ShaderMaterial({
    vertexShader: DEPTH_VS,
    fragmentShader: DEPTH_FS,
    uniforms: {
      uTime: sharedU.uTime,
      uGlitch: sharedU.uGlitch,
      uReveal: sharedU.uReveal,
      uBaseY: sharedU.uBaseY,
      uTopY: sharedU.uTopY,
    },
    colorWrite: false,
    depthWrite: true,
    transparent: true,
    polygonOffset: true,
    polygonOffsetFactor: 1.5,
    polygonOffsetUnits: 2.0,
    side: THREE.FrontSide,
  });
  depthMat.userData.outlineParameters = { visible: false };

  function makeHoloPartMat(partColorHex, partMix = 0.36) {
    const mat = new THREE.ShaderMaterial({
      vertexShader: HOLO_VS,
      fragmentShader: HOLO_FS,
      uniforms: {
        ...sharedU,
        uPartCol: { value: new THREE.Color(partColorHex) },
        uPartMix: { value: partMix },
      },
      transparent: true,
      depthWrite: false,
      depthFunc: THREE.LessEqualDepth,
      blending: THREE.NormalBlending,
      side: THREE.FrontSide,
    });
    mat.userData.outlineParameters = { visible: false };
    return mat;
  }

  // 1. 玻璃罩顶部发射口星芒 + 发射口光环
  const sparkTex = makeSparkleTexture();
  const emitterFlareMat = new THREE.SpriteMaterial({
    map: sparkTex, color: rimTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
  });
  const emitterFlare = new THREE.Sprite(emitterFlareMat);
  emitterFlare.renderOrder = 10;
  root.add(emitterFlare);

  const emitterRingMat = new THREE.MeshBasicMaterial({
    color: ringTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, opacity: 0,
  });
  emitterRingMat.userData.outlineParameters = { visible: false };
  const emitterRing = new THREE.Mesh(new THREE.RingGeometry(0.06, 0.14, 28), emitterRingMat);
  emitterRing.rotation.x = -Math.PI / 2;
  emitterRing.renderOrder = 7;
  root.add(emitterRing);

  // 2. 双层体积投影光柱（外层宽光幕 + 内层聚能光束，边缘柔和无硬边）
  const beamOuterMat = new THREE.ShaderMaterial({
    vertexShader: BEAM_VS, fragmentShader: BEAM_FS,
    uniforms: { uColor: { value: ringTint }, uAccent: { value: accentTint }, uTime: sharedU.uTime, uAlpha: { value: 0 }, uGain: { value: 1 }, uInner: { value: 0 } },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  beamOuterMat.userData.outlineParameters = { visible: false };
  const beamOuter = new THREE.Mesh(new THREE.CylinderGeometry(0.76, 0.08, 1, 36, 1, true), beamOuterMat);
  beamOuter.renderOrder = 6;
  root.add(beamOuter);

  const beamInnerMat = new THREE.ShaderMaterial({
    vertexShader: BEAM_VS, fragmentShader: BEAM_FS,
    uniforms: { uColor: { value: rimTint }, uAccent: { value: ringTint }, uTime: sharedU.uTime, uAlpha: { value: 0 }, uGain: { value: 1 }, uInner: { value: 1 } },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  beamInnerMat.userData.outlineParameters = { visible: false };
  const beamInner = new THREE.Mesh(new THREE.CylinderGeometry(0.30, 0.04, 1, 24, 1, true), beamInnerMat);
  beamInner.renderOrder = 6;
  root.add(beamInner);

  // 3. 底座精密双环（512px 外星弧刻度环 + 反向内轨道光盘）
  const outerRingTex = makeOuterRingTexture();
  const innerRingTex = makeInnerRingTexture();
  const ringMatA = new THREE.MeshBasicMaterial({
    map: outerRingTex, color: ringTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, opacity: 0,
  });
  ringMatA.userData.outlineParameters = { visible: false };
  const ringMatB = new THREE.MeshBasicMaterial({
    map: innerRingTex, color: accentTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide, opacity: 0,
  });
  ringMatB.userData.outlineParameters = { visible: false };
  const ringA = new THREE.Mesh(new THREE.PlaneGeometry(1.92, 1.92), ringMatA);
  ringA.rotation.x = -Math.PI / 2;
  ringA.renderOrder = 7;
  const ringB = new THREE.Mesh(new THREE.PlaneGeometry(1.38, 1.38), ringMatB);
  ringB.rotation.x = -Math.PI / 2;
  ringB.renderOrder = 7;
  root.add(ringA, ringB);

  // 4. 激光扫描打印环（随 uReveal 物理向上扫过作物，成形时闪亮收光）
  const scanRingMat = new THREE.MeshBasicMaterial({
    color: rimTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
  });
  scanRingMat.userData.outlineParameters = { visible: false };
  const scanRing = new THREE.Mesh(new THREE.TorusGeometry(0.82, 0.018, 10, 48), scanRingMat);
  scanRing.rotation.x = Math.PI / 2;
  scanRing.renderOrder = 10;
  root.add(scanRing);

  // 5. 倾斜进动星轨环 ×2（普通/稀有/史诗 1 道，传说/神话/巨型/彩虹 2 道交叉星轨 + 环绕星珠）
  const orbitGroup = new THREE.Group();
  root.add(orbitGroup);
  const orbitMatA = new THREE.MeshBasicMaterial({
    color: ringTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
  });
  orbitMatA.userData.outlineParameters = { visible: false };
  const orbitMatB = new THREE.MeshBasicMaterial({
    color: accentTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
  });
  orbitMatB.userData.outlineParameters = { visible: false };
  const orbitA = new THREE.Group();
  const orbitRingMeshA = new THREE.Mesh(new THREE.TorusGeometry(1.06, 0.011, 8, 56), orbitMatA);
  orbitA.add(orbitRingMeshA);
  const orbBeadA1 = new THREE.Sprite(new THREE.SpriteMaterial({
    map: sparkTex, color: rimTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.95,
  }));
  orbBeadA1.scale.setScalar(0.22);
  orbBeadA1.position.set(1.06, 0, 0);
  const orbBeadA2 = orbBeadA1.clone();
  orbBeadA2.scale.setScalar(0.16);
  orbBeadA2.position.set(-1.06, 0, 0);
  orbitA.add(orbBeadA1, orbBeadA2);
  orbitA.renderOrder = 10;
  orbitGroup.add(orbitA);

  const orbitB = new THREE.Group();
  const orbitRingMeshB = new THREE.Mesh(new THREE.TorusGeometry(1.18, 0.010, 8, 56), orbitMatB);
  orbitB.add(orbitRingMeshB);
  const orbBeadB1 = new THREE.Sprite(new THREE.SpriteMaterial({
    map: sparkTex, color: accentTint, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.9,
  }));
  orbBeadB1.scale.setScalar(0.20);
  orbBeadB1.position.set(0, 1.18, 0);
  orbitB.add(orbBeadB1);
  orbitB.renderOrder = 10;
  orbitGroup.add(orbitB);

  // 6. 螺旋上升柔光星尘（带星芒纹理，零硬方块）
  const N_MOTES = 56;
  const moteGeo = new THREE.BufferGeometry();
  const motePos = new Float32Array(N_MOTES * 3);
  const moteCol = new Float32Array(N_MOTES * 3);
  const moteSeed = [];
  for (let i = 0; i < N_MOTES; i++) {
    moteSeed.push({
      a: (i / N_MOTES) * Math.PI * 2 + Math.random() * 0.6,
      r: 0.12 + Math.random() * 0.72,
      y: Math.random(),
      s: 0.22 + Math.random() * 0.42,
      dir: i % 3 === 0 ? -1 : 1,
    });
  }
  moteGeo.setAttribute('position', new THREE.BufferAttribute(motePos, 3));
  moteGeo.setAttribute('color', new THREE.BufferAttribute(moteCol, 3));
  const moteMat = new THREE.PointsMaterial({
    map: sparkTex, size: 0.16, vertexColors: true, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0, sizeAttenuation: true,
  });
  const motes = new THREE.Points(moteGeo, moteMat);
  motes.frustumCulled = false;
  motes.renderOrder = 10;
  root.add(motes);

  // 全息作物容器（含前景着色体 + 深度预通体）
  const model = new THREE.Group();
  root.add(model);
  let crop = null;
  let depthCrop = null;
  let partMats = [];

  const st = {
    slot: -1, phase: 'off', t0: 0, baseY: 1.7, topY: 3.4, standTop: 1.0, height: 1.8, radius: 0.9,
    item: null, info: null, animOk: true, orbits: 1, rainbow: false, goldDome: false,
  };

  function clearModel() {
    if (crop) { model.remove(crop); crop = null; }
    if (depthCrop) { model.remove(depthCrop); depthCrop = null; }
    for (const m of partMats) { try { m.dispose(); } catch (e) { /* 忽略 */ } }
    partMats = [];
  }

  // 过滤透明特效/光柱/地面土盘/变异浮粒，保留清晰实体网格（含冰晶变异透明果身），并提取原软陶色彩赋给全息子材质
  function holoify(obj, totalH, minY, partMix) {
    const box = new THREE.Box3();
    const cache = new Map();
    const tmpCol = new THREE.Color();
    const ud = obj.userData || {};
    // 隐藏原作物自带的变异小浮粒与露珠星芒（全息台已有更精致的柔光星尘与双星轨），并移除会写旧 material.color 的动画引用
    const skip = new Set();
    if (Array.isArray(ud.motes)) for (const o of ud.motes) skip.add(o);
    if (Array.isArray(ud.glints)) for (const o of ud.glints) skip.add(o);
    if (Array.isArray(ud.billboards)) for (const o of ud.billboards) skip.add(o);
    if (ud.ring) skip.add(ud.ring);
    if (ud.outerRing) skip.add(ud.outerRing);
    ud.bodyMeshes = [];
    ud.motes = [];
    ud.glints = [];
    ud.billboards = [];
    ud.outerRing = null;
    ud.beamMat = null;
    ud.form = '';

    obj.updateMatrixWorld(true);
    obj.traverse((o) => {
      if (skip.has(o)) { o.visible = false; return; }
      if (o.isSprite || o.isPoints || o.isLine) { o.visible = false; return; }
      if (!o.isMesh) return;
      const m = Array.isArray(o.material) ? o.material[0] : o.material;
      const isBody = !!(o.userData && o.userData.body);
      const fx = !m || (!isBody && (m.transparent || m.depthWrite === false || (m.blending && m.blending !== THREE.NormalBlending)));
      if (fx) { o.visible = false; return; }
      if (o.geometry && !isBody) {
        box.setFromObject(o);
        const hgt = box.max.y - box.min.y;
        if (hgt < totalH * 0.025 && box.max.y < minY + totalH * 0.12) { o.visible = false; return; }
      }
      // 提取原材质颜色（适度提亮饱和，使花瓣/果身/绿叶层次在全息体中清晰可辨）
      let hex = bodyTint.getHex();
      if (m && m.color) {
        tmpCol.copy(m.color);
        const hsl = { h: 0, s: 0, l: 0 };
        tmpCol.getHSL(hsl);
        tmpCol.setHSL(hsl.h, Math.min(1, hsl.s * 1.08 + 0.08), Math.max(0.52, Math.min(0.86, hsl.l * 1.15 + 0.12)));
        hex = tmpCol.getHex();
      }
      let hm = cache.get(hex);
      if (!hm) {
        hm = makeHoloPartMat(hex, partMix);
        cache.set(hex, hm);
        partMats.push(hm);
      }
      o.material = hm;
      o.castShadow = false;
      o.receiveShadow = false;
      o.renderOrder = 9;
    });
  }

  function syncPose(src, dst) {
    dst.position.copy(src.position);
    dst.quaternion.copy(src.quaternion);
    dst.scale.copy(src.scale);
    dst.visible = src.visible;
    const n = Math.min(src.children.length, dst.children.length);
    for (let i = 0; i < n; i++) syncPose(src.children[i], dst.children[i]);
  }

  function buildDepthProxy(srcObj) {
    const clone = srcObj.clone(true);
    clone.traverse((o) => {
      if (!o.isMesh) return;
      if (!o.visible) return;
      o.material = depthMat;
      o.castShadow = false;
      o.receiveShadow = false;
      o.renderOrder = 8;
    });
    return clone;
  }

  function info(item) {
    const spec = CROP_BY_ID[item.crop];
    const rar = item.rarity && RARITY_THEME[item.rarity] ? item.rarity : null;
    return {
      crop: item.crop,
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
   * @param slot     展台序号
   * @param item     展台展品 {crop,size,traits,mystery,rarity?}
   * @param pos      展台世界坐标（底座中心）
   * @param standTop 玻璃罩顶部高度（相对展台）
   */
  function show(t, slot, item, pos, standTop, { gold = false } = {}) {
    const spec = item && CROP_BY_ID[item.crop];
    if (!spec) return false;
    clearModel();
    st.slot = slot;
    st.item = item;
    st.info = info(item);
    st.goldDome = !!gold;
    const giant = st.info.giant;
    const traits = st.info.traits;
    const isRainbow = traits.includes('rainbow');
    st.rainbow = isRainbow;

    // 品质主题色 + 变异光泽叠层 + 金罩底座尊贵金环
    const theme = RARITY_THEME[st.info.rarity] || RARITY_THEME.rare;
    bodyTint.setHex(theme.body);
    rimTint.setHex(theme.rim);
    accentTint.setHex(theme.accent);
    ringTint.setHex(gold ? 0xffd25a : theme.ring);
    for (const tr of traits) {
      const ov = TRAIT_OVERRIDE[tr];
      if (ov) {
        rimTint.setHex(ov.rim);
        accentTint.setHex(ov.accent);
        if (!gold) ringTint.setHex(ov.ring);
        break;
      }
    }
    if (gold && st.info.rarity !== 'mythic' && !isRainbow) {
      accentTint.lerp(goldAccent, 0.45);
    }
    st.orbits = (theme.orbits >= 2 || giant || isRainbow || gold) ? 2 : 1;
    sharedU.uRainbow.value = isRainbow ? 1.0 : 0.0;

    root.position.copy(pos);
    st.standTop = standTop;
    const maxH = giant ? 2.15 : 1.78;
    const maxW = giant ? 2.10 : 1.72;
    st.baseY = standTop + 0.78;

    crop = buildCrop(K, spec, { stage: 3, size: item.size, traits: traits.slice(0, 2), soilTop: 0x8a6a48, compactFx: true });
    let box = new THREE.Box3().setFromObject(crop);
    const partMix = isRainbow ? 0.34 : 0.48;
    holoify(crop, Math.max(0.15, box.max.y - box.min.y), box.min.y, partMix);
    // 仅量取实体网格，按高度与水平宽度双约束居中缩放（宽扁植物不再撑爆屏幕、偏心植物绕真中心旋转）
    box = new THREE.Box3();
    crop.traverse((o) => { if (o.isMesh && o.visible && partMats.includes(o.material)) box.expandByObject(o); });
    if (box.isEmpty()) box.setFromObject(crop);
    const sz = new THREE.Vector3();
    const ctr = new THREE.Vector3();
    box.getSize(sz);
    box.getCenter(ctr);
    const rawH = Math.max(0.15, sz.y);
    const rawW = Math.max(0.15, Math.max(sz.x, sz.z));
    const s = Math.min(maxH / rawH, maxW / rawW);
    const finalH = rawH * s;
    const finalR = Math.max(0.55, Math.min(1.18, (rawW * s) * 0.56));
    st.height = finalH;
    st.radius = finalR;
    st.topY = st.baseY + finalH;

    crop.scale.setScalar(s);
    crop.position.set(-ctr.x * s, st.baseY - box.min.y * s, -ctr.z * s);
    depthCrop = buildDepthProxy(crop);
    model.add(depthCrop);
    model.add(crop);
    st.animOk = true;

    // 发射口、体积光柱、双层底座环、扫描环、星轨环按实体尺寸自适应对齐
    emitterFlare.position.set(0, standTop + 0.03, 0);
    emitterRing.position.set(0, standTop + 0.02, 0);
    const beamH = Math.max(0.1, st.baseY - standTop);
    beamOuter.position.y = standTop + beamH * 0.5;
    beamOuter.scale.set(finalR * 1.12, beamH, finalR * 1.12);
    beamInner.position.y = standTop + beamH * 0.5;
    beamInner.scale.set(finalR * 0.92, beamH, finalR * 0.92);
    ringA.position.y = st.baseY + 0.01;
    ringB.position.y = st.baseY + 0.025;
    orbitGroup.position.set(0, st.baseY + finalH * 0.52, 0);
    orbitA.scale.setScalar(Math.max(0.75, finalR * 1.02));
    orbitB.scale.setScalar(Math.max(0.75, finalR * 1.06));
    orbitB.visible = st.orbits >= 2;
    scanRing.scale.setScalar(Math.max(0.68, finalR * 1.02));

    // 给上升星尘配色（主题色与高光色交错）
    const cTmp = new THREE.Color();
    for (let i = 0; i < N_MOTES; i++) {
      cTmp.copy(i % 3 === 0 ? rimTint : (i % 3 === 1 ? ringTint : accentTint));
      moteCol[i * 3] = cTmp.r;
      moteCol[i * 3 + 1] = cTmp.g;
      moteCol[i * 3 + 2] = cTmp.b;
    }
    moteGeo.attributes.color.needsUpdate = true;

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

  const rainbowCol = new THREE.Color();

  function update(t, dt, camera, { day = 1 } = {}) {
    if (st.phase === 'off') return false;
    const e = t - st.t0;
    let reveal = 1;
    let alpha = 1;
    let flash = 0;
    let ringOpen = 1;
    let beamOpen = 1;
    if (st.phase === 'in') {
      const k = Math.min(1, e / 1.10);
      beamOpen = Math.min(1, e / 0.24);
      const rk = Math.min(1, Math.max(0, (e - 0.08) / 0.36));
      // 柔和弹性展开曲线
      ringOpen = rk < 1 ? (1 - (1 - rk) * (1 - rk) * (1 - rk)) * (1 + 0.08 * Math.sin(rk * Math.PI)) : 1;
      const revRaw = k < 0.18 ? 0 : (k - 0.18) / 0.82;
      const inv = 1 - Math.min(1, revRaw);
      reveal = 1 - inv * inv;
      alpha = Math.min(1, e / 0.22);
      // 成形收官一瞬轻微星光闪耀
      if (k > 0.84) flash = Math.sin(((k - 0.84) / 0.16) * Math.PI) * 0.85;
      if (k >= 1) st.phase = 'on';
    } else if (st.phase === 'out') {
      const k = Math.min(1, e / 0.42);
      reveal = 1 - k * k;
      alpha = 1 - k * 0.72;
      ringOpen = 1 - k * 0.65;
      beamOpen = 1 - k;
      if (k >= 1) {
        st.phase = 'off';
        root.visible = false;
        clearModel();
        st.slot = -1;
        return false;
      }
    }

    const dayK = Math.max(0, Math.min(1, day));
    const dayBlend = Math.max(0, Math.min(1, (dayK - 0.32) / 0.48));
    // 白天保持清亮高饱和，夜间泛光柔润不刺眼
    const gain = 1.06 + 0.18 * (1 - dayK);

    sharedU.uTime.value = t;
    sharedU.uReveal.value = reveal;
    sharedU.uBaseY.value = root.position.y + st.baseY;
    sharedU.uTopY.value = root.position.y + st.topY;
    sharedU.uAlpha.value = alpha;
    sharedU.uGain.value = gain;
    sharedU.uDay.value = dayBlend;
    sharedU.uGlitch.value = st.phase === 'on' ? 1.0 : 2.1;
    sharedU.uFlash.value = flash;

    // 彩虹变异：光环与星轨也随之流转柔彩光谱
    if (st.rainbow) {
      rainbowCol.setHSL((t * 0.14) % 1, 0.85, 0.72);
      if (!st.goldDome) ringMatA.color.copy(rainbowCol);
      else ringMatA.color.copy(goldAccent);
      orbitMatA.color.copy(rainbowCol);
      rainbowCol.setHSL((t * 0.14 + 0.35) % 1, 0.85, 0.74);
      ringMatB.color.copy(rainbowCol);
      orbitMatB.color.copy(rainbowCol);
    } else {
      ringMatA.color.copy(ringTint);
      ringMatB.color.copy(accentTint);
      orbitMatA.color.copy(ringTint);
      orbitMatB.color.copy(accentTint);
    }

    // 发射口星芒脉冲
    const flarePulse = 0.88 + 0.16 * Math.sin(t * 5.2);
    emitterFlareMat.opacity = (0.85 + 0.15 * flash) * beamOpen * (0.78 + 0.22 * (1 - dayK));
    emitterFlare.scale.setScalar((0.36 + 0.14 * flash) * flarePulse * beamOpen);
    emitterRingMat.opacity = 0.82 * beamOpen;
    emitterRing.scale.setScalar(0.65 + 0.35 * beamOpen + 0.08 * Math.sin(t * 3.8));

    // 双层体积光柱
    const beamVis = beamOpen * (0.72 + 0.28 * (1 - dayK));
    beamOuterMat.uniforms.uAlpha.value = beamVis * 0.92;
    beamOuterMat.uniforms.uGain.value = gain;
    beamInnerMat.uniforms.uAlpha.value = beamVis * 0.82;
    beamInnerMat.uniforms.uGain.value = gain * 1.15;

    // 底座精密双环
    const baseScale = Math.max(0.74, st.radius * 1.05);
    ringMatA.opacity = (0.84 - 0.14 * dayBlend) * alpha * Math.min(1, ringOpen);
    ringMatB.opacity = (0.68 - 0.12 * dayBlend) * alpha * Math.min(1, ringOpen);
    ringA.scale.setScalar(baseScale * ringOpen * (st.info && st.info.giant ? 1.08 : 1));
    ringB.scale.setScalar(baseScale * ringOpen);
    ringA.rotation.z = t * 0.32;
    ringB.rotation.z = -t * 0.56;

    // 激光打印扫描环：开合时紧贴 uReveal 前沿上下扫过，常驻时随周期扫描带轻柔巡游
    if (st.phase === 'in' || st.phase === 'out') {
      scanRing.visible = reveal > 0.01 && reveal < 0.995;
      scanRing.position.y = st.baseY + reveal * st.height;
      scanRingMat.opacity = 0.92 * alpha;
      const pinch = 0.86 + 0.22 * Math.sin(reveal * Math.PI);
      scanRing.scale.setScalar(Math.max(0.65, st.radius * 1.06 * pinch));
    } else {
      const sp = (t * 0.28) % 1;
      scanRing.visible = true;
      scanRing.position.y = st.baseY + sp * st.height;
      const env = Math.sin(sp * Math.PI);
      scanRingMat.opacity = 0.38 * env * alpha;
      scanRing.scale.setScalar(Math.max(0.62, st.radius * (0.88 + 0.18 * env)));
    }

    // 倾斜进动星轨环
    const orbVis = alpha * Math.min(1, ringOpen);
    orbitMatA.opacity = (0.58 - 0.12 * dayBlend) * orbVis;
    orbitMatB.opacity = (0.48 - 0.10 * dayBlend) * orbVis;
    orbitA.rotation.set(0.48 + 0.12 * Math.sin(t * 0.6), t * 0.52, 0.28);
    orbitB.rotation.set(-0.52 + 0.10 * Math.cos(t * 0.5), -t * 0.42, -0.36);

    // 螺旋上升柔光星尘
    moteMat.opacity = (0.92 - 0.12 * dayBlend) * alpha * beamOpen;
    const span = st.topY - st.standTop + 0.25;
    for (let i = 0; i < N_MOTES; i++) {
      const m = moteSeed[i];
      const y = (m.y + t * m.s * 0.26) % 1;
      // 下窄上宽贴合光锥，再在作物周围温柔环绕
      const coneR = st.radius * (0.14 + 0.98 * Math.min(1, y * 1.45)) * (0.42 + 0.58 * (m.r / 0.84));
      const ang = m.a + t * 0.48 * m.dir;
      motePos[i * 3] = Math.cos(ang) * coneR;
      motePos[i * 3 + 1] = st.standTop + 0.05 + y * span;
      motePos[i * 3 + 2] = Math.sin(ang) * coneR;
    }
    moteGeo.attributes.position.needsUpdate = true;

    // 全息作物缓慢自转 + 轻微失重悬浮
    model.rotation.y += dt * 0.52;
    model.position.y = Math.sin(t * 1.35) * 0.04;
    if (crop && st.animOk) {
      try {
        animateCrop(crop, t, 1.7, camera, 0.4);
      } catch (err) {
        st.animOk = false;
      } finally {
        if (depthCrop) syncPose(crop, depthCrop);
      }
    }
    return true;
  }

  /** 全息体顶部的世界坐标（放信息卡） */
  function topWorld(out = new THREE.Vector3()) {
    return out.set(root.position.x, root.position.y + st.topY + 0.28, root.position.z);
  }

  /** 镜头聚焦点：兼顾下方展台、光柱、全息体与顶部信息卡 */
  function focusPoint(out = new THREE.Vector3()) {
    return out.set(root.position.x, root.position.y + st.standTop + (st.topY - st.standTop) * 0.50, root.position.z);
  }

  return {
    root, show, hide, update, topWorld, focusPoint,
    get active() { return st.phase !== 'off'; },
    get open() { return st.phase === 'in' || st.phase === 'on'; },
    get slot() { return st.slot; },
    get info() { return st.info; },
  };
}
