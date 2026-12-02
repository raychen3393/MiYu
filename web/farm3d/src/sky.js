// 萌宠小农场 · 升级版大气光影与昼夜循环（Atmospheric Lighting & Cinematic Sky）
// 1 游戏日 = 现实 24 分钟（60x，局域网天然同步）。
// 升级亮点：三层瑞利/米氏大气散射天空 + 夜晚银河星带 + 多色温异步闪烁星海 + 太阳逆光镶边低多边形体积云 + 动态 PMREM 环境反射切换。
import * as THREE from 'three';
import { TAU, rand } from './kit.js';

export const GAME_SPEED = 60;
// 甘露日的雨：清晨一场小雨 + 白天一两阵短雨，其余时间不下雨、只在作物上闪露珠。
// 按游戏时刻算，局域网里大家同一时间下雨。返回 0~1 的雨量。
const DEW_SHOWERS = [[5.4, 7.6, 0.75], [11.2, 11.9, 0.45], [15.3, 15.9, 0.5]];
export function dewRainLevel(h) {
  let v = 0;
  for (const [a, b, peak] of DEW_SHOWERS) {
    if (h <= a || h >= b) continue;
    const ramp = Math.min(0.35, (b - a) / 3);
    const k = Math.min(1, (h - a) / ramp, (b - h) / ramp);
    v = Math.max(v, peak * k * k * (3 - 2 * k));
  }
  return v;
}

export function gameHour(unixMs = Date.now()) {
  return (((unixMs / 1000) * GAME_SPEED) / 3600) % 24;
}
export function phaseName(h) {
  if (h >= 5 && h < 7.2) return '清晨';
  if (h >= 7.2 && h < 17.2) return '白天';
  if (h >= 17.2 && h < 19.8) return '黄昏';
  return '黑夜';
}

// 关键帧：天顶 / 中天 / 地平线 / 雾色 / 主光 / 半球光 / 轮廓补光 / 路灯 / 星空 / 曝光 / 泛光 / IBL 强度
const K = [
  { h: 0,    top: '#070c22', mid: '#121e46', hor: '#1d305e', fog: '#131e38', key: ['#9fb8ff', 0.7],  hemi: ['#485fa2', '#232a24', 0.56], rim: ['#6680d0', 0.3],  lamp: 1,    star: 1,    exp: 1.02, bloom: 0.52, env: 0.68 },
  { h: 4.8,  top: '#101840', mid: '#2a2e64', hor: '#503f6e', fog: '#2b2a50', key: ['#b0a4f8', 0.6],  hemi: ['#4e5490', '#292622', 0.52], rim: ['#8272c0', 0.28], lamp: 1,    star: 0.78, exp: 1.0,  bloom: 0.48, env: 0.65 },
  { h: 6.1,  top: '#3256a4', mid: '#9872a4', hor: '#f59c66', fog: '#d89b7e', key: ['#ffae70', 1.48], hemi: ['#b0bce8', '#807458', 0.72], rim: ['#7ea8ee', 0.32], lamp: 0.28, star: 0.04, exp: 0.94, bloom: 0.36, env: 0.9 },
  { h: 7.8,  top: '#347ad4', mid: '#74b5ee', hor: '#cde6fa', fog: '#c6dff2', key: ['#ffeed2', 2.02], hemi: ['#badbff', '#7a985c', 0.74], rim: ['#96c6f8', 0.24], lamp: 0,    star: 0,    exp: 0.9,  bloom: 0.16, env: 0.95 },
  { h: 12.0, top: '#2b70cc', mid: '#6aaeea', hor: '#c4e1f8', fog: '#c0dbf0', key: ['#fff5e2', 2.12], hemi: ['#c0dfff', '#7c9b5c', 0.76], rim: ['#9cc9f8', 0.22], lamp: 0,    star: 0,    exp: 0.88, bloom: 0.14, env: 0.98 },
  { h: 16.3, top: '#3572be', mid: '#88addc', hor: '#f6cb94', fog: '#dec7aa', key: ['#ffd092', 1.98], hemi: ['#bdd2f4', '#8a865c', 0.74], rim: ['#8bb2f0', 0.28], lamp: 0,    star: 0,    exp: 0.92, bloom: 0.24, env: 0.96 },
  { h: 18.0, top: '#26347c', mid: '#9c4e74', hor: '#f57642', fog: '#cb7a5e', key: ['#ff8848', 1.64], hemi: ['#a48ac8', '#6e5444', 0.68], rim: ['#727ed0', 0.38], lamp: 0.68, star: 0.03, exp: 0.96, bloom: 0.42, env: 0.94 },
  { h: 19.3, top: '#151d50', mid: '#423670', hor: '#a45474', fog: '#443a60', key: ['#bd96f8', 0.82], hemi: ['#6068a6', '#363032', 0.58], rim: ['#7482cc', 0.34], lamp: 1,    star: 0.52, exp: 1.0,  bloom: 0.48, env: 0.74 },
  { h: 21.0, top: '#070c22', mid: '#121e46', hor: '#1d305e', fog: '#131e38', key: ['#9fb8ff', 0.7],  hemi: ['#485fa2', '#232a24', 0.56], rim: ['#6680d0', 0.3],  lamp: 1,    star: 1,    exp: 1.02, bloom: 0.52, env: 0.68 },
  { h: 24.0, top: '#070c22', mid: '#121e46', hor: '#1d305e', fog: '#131e38', key: ['#9fb8ff', 0.7],  hemi: ['#485fa2', '#232a24', 0.56], rim: ['#6680d0', 0.3],  lamp: 1,    star: 1,    exp: 1.02, bloom: 0.52, env: 0.68 },
];

const _a = new THREE.Color();
const _b = new THREE.Color();
const mixHex = (x, y, u) => _a.set(x).lerp(_b.set(y), u).getHex();
const smooth = (u) => u * u * (3 - 2 * u);

export function sample(h) {
  h = ((h % 24) + 24) % 24;
  let i = 0;
  while (i < K.length - 2 && K[i + 1].h <= h) i++;
  const A = K[i];
  const B = K[i + 1];
  const u = smooth((h - A.h) / (B.h - A.h || 1));
  const n = (x, y) => x + (y - x) * u;
  return {
    h,
    top: mixHex(A.top, B.top, u),
    mid: mixHex(A.mid, B.mid, u),
    hor: mixHex(A.hor, B.hor, u),
    fog: mixHex(A.fog, B.fog, u),
    keyCol: mixHex(A.key[0], B.key[0], u),
    keyI: n(A.key[1], B.key[1]),
    hemiSky: mixHex(A.hemi[0], B.hemi[0], u),
    hemiGround: mixHex(A.hemi[1], B.hemi[1], u),
    hemiI: n(A.hemi[2], B.hemi[2]),
    rimCol: mixHex(A.rim[0], B.rim[0], u),
    rimI: n(A.rim[1], B.rim[1]),
    lamp: n(A.lamp, B.lamp),
    star: n(A.star, B.star),
    exp: n(A.exp, B.exp),
    bloom: n(A.bloom, B.bloom),
    env: n(A.env, B.env),
  };
}

const SKY_VS = `
  varying vec3 vDir;
  void main(){
    vDir = normalize((modelMatrix * vec4(position, 0.0)).xyz);
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
    gl_Position.z = gl_Position.w;
  }`;

const SKY_FS = `
  uniform vec3 uTop;
  uniform vec3 uMid;
  uniform vec3 uHor;
  uniform vec3 uSunDir;
  uniform vec3 uSunCol;
  uniform float uSunVis;
  uniform float uStar;
  uniform float uTime;
  varying vec3 vDir;

  float hash(vec2 p){ return fract(sin(dot(p, vec2(127.1, 311.7))) * 43758.5453123); }
  float noise(vec2 p){
    vec2 i = floor(p), f = fract(p);
    f = f * f * (3.0 - 2.0 * f);
    return mix(mix(hash(i), hash(i + vec2(1.0, 0.0)), f.x),
               mix(hash(i + vec2(0.0, 1.0)), hash(i + vec2(1.0, 1.0)), f.x), f.y);
  }
  float fbm(vec2 p){
    float v = 0.0, a = 0.5;
    for (int i = 0; i < 4; i++) { v += a * noise(p); p *= 2.06; a *= 0.5; }
    return v;
  }

  void main(){
    vec3 dir = normalize(vDir);
    float y = clamp(dir.y, -0.35, 1.0);
    // 三层大气渐变：地平线 → 中天 → 天顶
    vec3 low = mix(uHor, uMid, smoothstep(-0.04, 0.28, y));
    vec3 c = mix(low, uTop, pow(smoothstep(0.18, 0.85, y), 0.85));

    // 地平线空气辉光带
    float horBand = exp(-abs(y) * 9.0);
    c = mix(c, uHor * 1.08, horBand * 0.35);

    // 太阳方向米氏前向大气散射（清晨/黄昏时染出通透霞光）
    float s = max(dot(dir, normalize(uSunDir)), 0.0);
    float lowSun = 1.0 - smoothstep(0.0, 0.55, max(uSunDir.y, 0.0));
    c += uSunCol * (pow(s, 420.0) * 2.5 + pow(s, 36.0) * 0.42 + pow(s, 4.5) * (0.16 + lowSun * 0.24)) * uSunVis;

    // 夜晚柔和银河雾带
    if (uStar > 0.02 && y > 0.0) {
      vec3 mwAxis = normalize(vec3(0.45, 0.32, 0.83));
      float bd = dot(dir, mwAxis) * 4.2;
      float band = exp(-bd * bd);   // 4.4.4：不用 pow(负数, 2.0)（GLSL 未定义，部分显卡出 NaN）
      vec2 uv = vec2(atan(dir.z, dir.x) * 2.4, dir.y * 5.2);
      float neb = fbm(uv + vec2(uTime * 0.002, 0.0));
      float dust = fbm(uv * 2.1 + 3.4);
      vec3 mwCol = mix(vec3(0.28, 0.42, 0.85), vec3(0.72, 0.56, 0.96), neb);
      c += mwCol * band * smoothstep(0.28, 0.78, neb) * (0.55 + 0.45 * dust) * uStar * smoothstep(0.02, 0.26, y) * 0.32;
    }

    // 地平线以下柔和过渡到云海雾色
    c = mix(c, uHor * 0.86, smoothstep(0.0, -0.28, y));
    gl_FragColor = vec4(c, 1.0);
    #include <colorspace_fragment>
  }`;

const STAR_VS = `
  attribute float aSize;
  attribute float aPhase;
  attribute vec3 aColor;
  uniform float uTime;
  uniform float uOp;
  varying vec3 vColor;
  varying float vAlpha;
  void main(){
    vColor = aColor;
    float tw = 0.52 + 0.48 * sin(uTime * (1.2 + mod(aPhase, 2.0)) + aPhase * 6.2831);
    vAlpha = uOp * tw;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    gl_Position = projectionMatrix * mv;
    gl_PointSize = aSize * (0.8 + 0.35 * tw);
  }`;

const STAR_FS = `
  varying vec3 vColor;
  varying float vAlpha;
  void main(){
    vec2 p = gl_PointCoord - 0.5;
    float r = length(p) * 2.0;
    if (r > 1.0) discard;
    float core = exp(-r * r * 5.5);
    gl_FragColor = vec4(vColor, core * vAlpha);
  }`;

export function createSky(scene, K3, { high = true } = {}) {
  const root = new THREE.Group();
  scene.add(root);

  const skyMat = new THREE.ShaderMaterial({
    uniforms: {
      uTop: { value: new THREE.Color() },
      uMid: { value: new THREE.Color() },
      uHor: { value: new THREE.Color() },
      uSunDir: { value: new THREE.Vector3(0, 1, 0) },
      uSunCol: { value: new THREE.Color(1, 0.9, 0.7) },
      uSunVis: { value: 1 },
      uStar: { value: 0 },
      uTime: { value: 0 },
    },
    vertexShader: SKY_VS,
    fragmentShader: SKY_FS,
    side: THREE.BackSide,
    depthWrite: false,
    fog: false,
  });
  skyMat.userData.outlineParameters = { visible: false };
  const dome = new THREE.Mesh(new THREE.SphereGeometry(160, 36, 20), skyMat);
  dome.renderOrder = -10;
  dome.frustumCulled = false;
  root.add(dome);

  // 多色温异步闪烁星空
  const starGeo = new THREE.BufferGeometry();
  const N = high ? 780 : 420;
  const pos = new Float32Array(N * 3);
  const sizes = new Float32Array(N);
  const phases = new Float32Array(N);
  const colors = new Float32Array(N * 3);
  const starPalette = [new THREE.Color(0xffffff), new THREE.Color(0xd6e8ff), new THREE.Color(0xfff1c9), new THREE.Color(0xe5d4ff)];
  for (let i = 0; i < N; i++) {
    const a = rand(i * 1.7) * TAU;
    const e = Math.asin(0.06 + rand(i * 3.1) * 0.94);
    pos.set([Math.cos(a) * Math.cos(e) * 145, Math.sin(e) * 145, Math.sin(a) * Math.cos(e) * 145], i * 3);
    sizes[i] = i < 45 ? 2.6 + rand(i * 5.3) * 1.8 : 1.1 + rand(i * 7.1) * 1.4;
    phases[i] = rand(i * 11.3);
    const sc = starPalette[i % starPalette.length];
    colors.set([sc.r, sc.g, sc.b], i * 3);
  }
  starGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  starGeo.setAttribute('aSize', new THREE.BufferAttribute(sizes, 1));
  starGeo.setAttribute('aPhase', new THREE.BufferAttribute(phases, 1));
  starGeo.setAttribute('aColor', new THREE.BufferAttribute(colors, 3));
  const starMat = new THREE.ShaderMaterial({
    uniforms: { uTime: { value: 0 }, uOp: { value: 0 } },
    vertexShader: STAR_VS,
    fragmentShader: STAR_FS,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    fog: false,
  });
  const stars = new THREE.Points(starGeo, starMat);
  stars.frustumCulled = false;
  root.add(stars);

  // 太阳 + 柔光外晕
  const sunGroup = new THREE.Group();
  const sunDiscMat = new THREE.MeshBasicMaterial({ color: 0xfff6dd, fog: false, transparent: true });
  const sunDisc = new THREE.Mesh(new THREE.CircleGeometry(4.2, 24), sunDiscMat);
  const sunGlow = K3.halo(0xffe6a8, 22, 0.55);
  sunGlow.material.fog = false;
  sunGroup.add(sunDisc, sunGlow);

  // 立体低多边形月亮 + 月晕
  const moon = new THREE.Group();
  moon.add(new THREE.Mesh(new THREE.IcosahedronGeometry(3.3, 1), new THREE.MeshBasicMaterial({ color: 0xedf1ff, fog: false })));
  const crater = new THREE.MeshBasicMaterial({ color: 0xc5cde8, fog: false });
  for (let i = 0; i < 4; i++) {
    moon.add(new THREE.Mesh(new THREE.CircleGeometry(0.48 + i * 0.14, 7), crater).translateX(-0.9 + i * 0.65).translateY(0.75 - i * 0.55).translateZ(3.18));
  }
  const moonGlow = K3.halo(0x9fb8ff, 18, 0.38);
  moonGlow.material.fog = false;
  moon.add(moonGlow);
  root.add(sunGroup, moon);

  // 电影感低多边形高空云层（带微暖逆光自发光镶边）
  const clouds = [];
  const cloudMat = new THREE.MeshStandardMaterial({
    color: 0xffffff,
    roughness: 0.96,
    flatShading: !K3.CLAY,
    transparent: true,
    opacity: 0.94,
    emissive: new THREE.Color(0xfff0dd),
    emissiveIntensity: 0.12,
  });
  const cloudCount = high ? 12 : 8;
  for (let c = 0; c < cloudCount; c++) {
    const g = new THREE.Group();
    const n = 4 + (c % 3);
    for (let k = 0; k < n; k++) {
      const m = new THREE.Mesh(new THREE.IcosahedronGeometry(1.5 + rand(c * 7 + k) * 1.5, K3.CLAY ? 2 : 0), cloudMat);
      m.position.set(k * 1.8 - n * 0.9, rand(c + k * 3) * 0.9, (rand(c * 5 + k) - 0.5) * 1.8);
      m.scale.set(1.15, 0.56, 0.95);
      g.add(m);
    }
    g.userData = { r: 30 + rand(c * 9) * 44, a: rand(c * 13) * TAU, y: 16 + rand(c * 2) * 14, sp: 0.0035 + rand(c) * 0.0035 };
    g.scale.setScalar(1.0 + rand(c * 4) * 0.85);
    clouds.push(g);
    root.add(g);
  }

  // 主光（太阳/月亮）
  const key = new THREE.DirectionalLight(0xffffff, 2.5);
  key.castShadow = true;
  key.shadow.mapSize.set(high ? 2048 : 1024, high ? 2048 : 1024);
  const sc = key.shadow.camera;
  sc.left = -12; sc.right = 12; sc.top = 12; sc.bottom = -12; sc.near = 1; sc.far = 65;
  key.shadow.bias = -0.00045;
  key.shadow.normalBias = 0.028;
  key.shadow.radius = high ? 6 : 3;
  key.shadow.blurSamples = high ? 16 : 8;
  scene.add(key, key.target);

  // 天地半球光
  const hemi = new THREE.HemisphereLight(0xdff1ff, 0x8aa868, 1.25);
  scene.add(hemi);

  // 电影感反向轮廓补光（让背光棱面透出天空冷色或晚霞暖色，立体感飙升）
  const rim = new THREE.DirectionalLight(0xb6dcff, 0.42);
  rim.position.set(-14, 9, -12);
  scene.add(rim);

  // 远景大气雾：28 米以内农场本体 0 雾气保持通透清晰，28 米以外平滑渐入空气透视
  scene.fog = new THREE.Fog(0xc0dbf0, 28, 122);

  const lampHooks = [];
  const sunDir = new THREE.Vector3();
  let last = null;

  function pickEnvMode(h) {
    if (h >= 20.0 || h < 5.2) return 'night';
    if ((h >= 5.2 && h < 7.2) || (h >= 16.9 && h < 20.0)) return 'sunset';
    return 'day';
  }

  function update(h, t, look) {
    const S = sample(h);
    last = S;
    const ang = ((h - 6) / 12) * Math.PI;
    sunDir.set(Math.cos(ang), Math.sin(ang), 0.36).normalize();
    const day = h > 5.3 && h < 19.6;
    const moonDir = new THREE.Vector3(-Math.cos(ang) * 0.62, 0.62 + 0.18 * Math.abs(Math.sin(ang)), -0.42).normalize();
    const L = day ? new THREE.Vector3(sunDir.x, Math.max(0.14, sunDir.y), sunDir.z).normalize() : moonDir;

    key.position.copy(L).multiplyScalar(32);
    key.color.setHex(S.keyCol);
    key.intensity = S.keyI;

    hemi.color.setHex(S.hemiSky);
    hemi.groundColor.setHex(S.hemiGround);
    hemi.intensity = S.hemiI;

    rim.position.set(-L.x * 16, 8.5, -L.z * 16);
    rim.color.setHex(S.rimCol);
    rim.intensity = S.rimI;

    scene.fog.color.setHex(S.fog);

    skyMat.uniforms.uTop.value.setHex(S.top);
    skyMat.uniforms.uMid.value.setHex(S.mid);
    skyMat.uniforms.uHor.value.setHex(S.hor);
    skyMat.uniforms.uSunDir.value.copy(sunDir);
    skyMat.uniforms.uSunCol.value.setHex(S.keyCol);
    skyMat.uniforms.uSunVis.value = Math.max(0, Math.min(1, sunDir.y * 3.8 + 0.45));
    skyMat.uniforms.uStar.value = S.star;
    skyMat.uniforms.uTime.value = t;

    sunGroup.position.copy(sunDir).multiplyScalar(142);
    sunGroup.lookAt(0, 0, 0);
    sunGroup.visible = sunDir.y > -0.1;
    sunDiscMat.color.setHex(S.keyCol);
    sunGlow.material.color.setHex(S.keyCol);

    moon.position.copy(moonDir).multiplyScalar(132);
    moon.lookAt(0, 0, 0);
    moon.visible = S.star > 0.05;

    starMat.uniforms.uTime.value = t;
    starMat.uniforms.uOp.value = S.star;
    stars.visible = S.star > 0.01;

    for (const c of clouds) {
      const u = c.userData;
      const a = u.a + t * u.sp;
      c.position.set(Math.cos(a) * u.r, u.y, Math.sin(a) * u.r);
      c.lookAt(0, u.y, 0);
    }
    cloudMat.color.setHex(mixHex('#ffffff', S.hor, 0.36));
    cloudMat.emissive.setHex(mixHex(S.hor, S.keyCol, 0.45));
    cloudMat.emissiveIntensity = 0.08 + (1 - S.star) * 0.16;

    for (const fn of lampHooks) fn(S.lamp, S);
    if (look) {
      if (look.applyEnv) look.applyEnv(scene, pickEnvMode(h), S.env);
      if (look.renderer) look.renderer.toneMappingExposure = S.exp;
      if (look.setGrade) {
        const isSunset = (h >= 5.3 && h < 7.3) || (h >= 16.8 && h < 19.6);
        const warm = isSunset ? [1.09, 1.0, 0.9] : S.star > 0.5 ? [0.98, 1.0, 1.04] : [1.04, 1.0, 0.94];
        const cool = isSunset ? [0.97, 0.93, 1.05] : S.star > 0.5 ? [0.9, 0.96, 1.1] : [0.94, 0.98, 1.05];
        look.setGrade({
          bloomStrength: S.bloom * 0.85,
          vignette: 0.16 + 0.11 * S.star + (isSunset ? 0.04 : 0),
          warm,
          cool,
        });
      }
    }
    return S;
  }

  return {
    root, key, hemi, rim, update,
    onLamp: (fn) => lampHooks.push(fn),
    get sample() { return last; },
  };
}
