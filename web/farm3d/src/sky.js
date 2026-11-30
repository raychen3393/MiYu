// 萌宠小农场 4.4 · 昼夜循环（类 GTA5：1 个游戏日 = 现实 24 分钟，即 60 倍速）
// 游戏时间 = 当前时刻 × 60 对 24 小时取余：局域网里每台电脑算出的天色天然一致，不需要任何网络消息。
// 天空、日月、星空、云、雾、主光 / 半球光、路灯与窗户亮度按关键帧平滑插值。
import * as THREE from 'three';
import { TAU, rand } from './kit.js';

export const GAME_SPEED = 60;                      // 现实 1 秒 = 游戏 1 分钟
export function gameHour(unixMs = Date.now()) {
  return (((unixMs / 1000) * GAME_SPEED) / 3600) % 24;
}
export function phaseName(h) {
  if (h >= 5 && h < 7) return '清晨';
  if (h >= 7 && h < 17.3) return '白天';
  if (h >= 17.3 && h < 19.8) return '黄昏';
  return '黑夜';
}

// 关键帧：天顶 / 地平线 / 雾色、主光颜色与强度、半球光、路灯、星空、曝光、泛光
const K = [
  { h: 0, top: '#0a1028', hor: '#1b2a52', fog: '#16213d', key: ['#9fb2ff', 0.6], hemi: ['#46578e', '#262c22', 0.62], lamp: 1, star: 1, exp: 1.08, bloom: 0.62 },
  { h: 4.8, top: '#121b44', hor: '#3b3a6a', fog: '#2c2e52', key: ['#a4a0ff', 0.5], hemi: ['#424c84', '#22231c', 0.5], lamp: 1, star: 0.8, exp: 1.06, bloom: 0.6 },
  { h: 6.0, top: '#4a6bb4', hor: '#ffab7a', fog: '#d99c80', key: ['#ffb684', 1.25], hemi: ['#b4c8f2', '#8a8466', 1.0], lamp: 0.35, star: 0.05, exp: 1.02, bloom: 0.5 },
  { h: 7.6, top: '#82baf0', hor: '#e2f0ff', fog: '#dde9f2', key: ['#fff1dc', 2.15], hemi: ['#d9ecff', '#a6bf86', 1.4], lamp: 0, star: 0, exp: 1.0, bloom: 0.36 },
  { h: 12, top: '#7ab4ee', hor: '#dcefff', fog: '#dce9f2', key: ['#fffaf0', 2.35], hemi: ['#e0f0ff', '#b0c890', 1.5], lamp: 0, star: 0, exp: 0.98, bloom: 0.32 },
  { h: 16.4, top: '#5f9fe4', hor: '#ffe0b4', fog: '#e6d8c0', key: ['#ffe2b6', 2.1], hemi: ['#dbe6ff', '#b0b484', 1.4], lamp: 0, star: 0, exp: 1.0, bloom: 0.38 },
  { h: 18.0, top: '#3a4c94', hor: '#ff8650', fog: '#d4866a', key: ['#ff9a5e', 1.45], hemi: ['#a4a6dc', '#7a6a58', 1.0], lamp: 0.65, star: 0, exp: 1.03, bloom: 0.55 },
  { h: 19.3, top: '#1d2864', hor: '#a85c7c', fog: '#4f4468', key: ['#c3a0ff', 0.7], hemi: ['#6a70ac', '#3c3838', 0.75], lamp: 1, star: 0.45, exp: 1.06, bloom: 0.62 },
  { h: 21, top: '#0a1028', hor: '#1b2a52', fog: '#16213d', key: ['#9fb2ff', 0.6], hemi: ['#46578e', '#262c22', 0.62], lamp: 1, star: 1, exp: 1.08, bloom: 0.62 },
  { h: 24, top: '#0a1028', hor: '#1b2a52', fog: '#16213d', key: ['#9fb2ff', 0.6], hemi: ['#46578e', '#262c22', 0.62], lamp: 1, star: 1, exp: 1.08, bloom: 0.62 },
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
    top: mixHex(A.top, B.top, u), hor: mixHex(A.hor, B.hor, u), fog: mixHex(A.fog, B.fog, u),
    keyCol: mixHex(A.key[0], B.key[0], u), keyI: n(A.key[1], B.key[1]),
    hemiSky: mixHex(A.hemi[0], B.hemi[0], u), hemiGround: mixHex(A.hemi[1], B.hemi[1], u), hemiI: n(A.hemi[2], B.hemi[2]),
    lamp: n(A.lamp, B.lamp), star: n(A.star, B.star), exp: n(A.exp, B.exp), bloom: n(A.bloom, B.bloom),
  };
}

const SKY_VS = `varying vec3 vDir; void main(){ vDir = normalize((modelMatrix * vec4(position,0.0)).xyz); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); gl_Position.z = gl_Position.w; }`;
const SKY_FS = `
  uniform vec3 uTop; uniform vec3 uHor; uniform vec3 uSunDir; uniform vec3 uSunCol; uniform float uSunVis;
  varying vec3 vDir;
  void main(){
    float y = clamp(vDir.y, -0.2, 1.0);
    vec3 c = mix(uHor, uTop, pow(smoothstep(-0.05, 0.75, y), 0.7));
    float s = max(dot(normalize(vDir), normalize(uSunDir)), 0.0);
    c += uSunCol * (pow(s, 380.0) * 2.2 + pow(s, 12.0) * 0.28) * uSunVis;
    c = mix(c, uHor * 0.85, smoothstep(0.0, -0.2, y));
    gl_FragColor = vec4(c, 1.0);
    #include <colorspace_fragment>
  }`;

export function createSky(scene, K3, { high = true } = {}) {
  const root = new THREE.Group();
  scene.add(root);

  const skyMat = new THREE.ShaderMaterial({
    uniforms: {
      uTop: { value: new THREE.Color() }, uHor: { value: new THREE.Color() },
      uSunDir: { value: new THREE.Vector3(0, 1, 0) }, uSunCol: { value: new THREE.Color(1, 0.9, 0.7) }, uSunVis: { value: 1 },
    },
    vertexShader: SKY_VS, fragmentShader: SKY_FS, side: THREE.BackSide, depthWrite: false, fog: false,
  });
  skyMat.userData.outlineParameters = { visible: false };
  const dome = new THREE.Mesh(new THREE.SphereGeometry(150, 32, 16), skyMat);
  dome.renderOrder = -10;
  dome.frustumCulled = false;
  root.add(dome);

  // 星空
  const starGeo = new THREE.BufferGeometry();
  const N = 520;
  const pos = new Float32Array(N * 3);
  for (let i = 0; i < N; i++) {
    const a = rand(i * 1.7) * TAU;
    const e = Math.asin(0.08 + rand(i * 3.1) * 0.92);
    pos.set([Math.cos(a) * Math.cos(e) * 140, Math.sin(e) * 140, Math.sin(a) * Math.cos(e) * 140], i * 3);
  }
  starGeo.setAttribute('position', new THREE.BufferAttribute(pos, 3));
  const starMat = new THREE.PointsMaterial({ color: 0xffffff, size: 1.6, sizeAttenuation: false, transparent: true, opacity: 0, fog: false, depthWrite: false });
  const stars = new THREE.Points(starGeo, starMat);
  stars.frustumCulled = false;
  root.add(stars);

  // 太阳 / 月亮
  const sunDisc = new THREE.Mesh(new THREE.CircleGeometry(4.5, 24), new THREE.MeshBasicMaterial({ color: 0xfff3d6, fog: false, transparent: true }));
  const moon = new THREE.Group();
  moon.add(new THREE.Mesh(new THREE.IcosahedronGeometry(3.2, 1), new THREE.MeshBasicMaterial({ color: 0xe9edff, fog: false })));
  const crater = new THREE.MeshBasicMaterial({ color: 0xc9cfe8, fog: false });
  for (let i = 0; i < 4; i++) moon.add(new THREE.Mesh(new THREE.CircleGeometry(0.5 + i * 0.15, 8), crater).translateX(-1 + i * 0.7).translateY(0.8 - i * 0.6).translateZ(3.1));
  root.add(sunDisc, moon);

  // 低多边形云
  const clouds = [];
  const cloudMat = new THREE.MeshStandardMaterial({ color: 0xffffff, roughness: 1, flatShading: true, transparent: true, opacity: 0.94 });
  for (let c = 0; c < 9; c++) {
    const g = new THREE.Group();
    const n = 3 + (c % 3);
    for (let k = 0; k < n; k++) {
      const m = new THREE.Mesh(new THREE.IcosahedronGeometry(1.6 + rand(c * 7 + k) * 1.4, 0), cloudMat);
      m.position.set(k * 1.9 - n, rand(c + k * 3) * 0.8, (rand(c * 5 + k) - 0.5) * 1.6);
      m.scale.y = 0.6;
      g.add(m);
    }
    g.userData = { r: 32 + rand(c * 9) * 38, a: rand(c * 13) * TAU, y: 17 + rand(c * 2) * 12, sp: 0.004 + rand(c) * 0.004 };
    g.scale.setScalar(1 + rand(c * 4) * 0.8);
    clouds.push(g);
    root.add(g);
  }

  // 灯光
  const key = new THREE.DirectionalLight(0xffffff, 3);
  key.castShadow = true;
  key.shadow.mapSize.set(high ? 2048 : 1024, high ? 2048 : 1024);
  const sc = key.shadow.camera;
  sc.left = -11; sc.right = 11; sc.top = 11; sc.bottom = -11; sc.near = 1; sc.far = 60;
  key.shadow.bias = -0.0005;
  key.shadow.normalBias = 0.03;
  key.shadow.radius = 7;
  key.shadow.blurSamples = 16;
  scene.add(key, key.target);
  const hemi = new THREE.HemisphereLight(0xdff1ff, 0x8aa868, 1);
  scene.add(hemi);
  const bounce = new THREE.DirectionalLight(0xfff0dd, 0.25);     // 地面反光补光，压住死黑阴影
  bounce.position.set(-6, 3, -5);
  scene.add(bounce);
  scene.fog = new THREE.Fog(0xdce9f2, 24, 105);

  const lampHooks = [];
  const sunDir = new THREE.Vector3();
  let last = null;

  function update(h, t, look) {
    const S = sample(h);
    last = S;
    // 太阳从东（+x）升起、西（-x）落下；夜里改用对侧的月亮做主光
    const ang = ((h - 6) / 12) * Math.PI;
    sunDir.set(Math.cos(ang), Math.sin(ang), 0.35).normalize();
    const day = h > 5.4 && h < 19.6;
    const moonDir = new THREE.Vector3(-Math.cos(ang) * 0.6, 0.62 + 0.2 * Math.abs(Math.sin(ang)), -0.45).normalize();
    const L = day ? new THREE.Vector3(sunDir.x, Math.max(0.12, sunDir.y), sunDir.z).normalize() : moonDir;
    key.position.copy(L).multiplyScalar(30);
    key.color.setHex(S.keyCol);
    key.intensity = S.keyI;
    hemi.color.setHex(S.hemiSky);
    hemi.groundColor.setHex(S.hemiGround);
    hemi.intensity = S.hemiI;
    bounce.intensity = 0.22 + 0.22 * Math.min(1, S.keyI / 2.4);
    scene.fog.color.setHex(S.fog);
    skyMat.uniforms.uTop.value.setHex(S.top);
    skyMat.uniforms.uHor.value.setHex(S.hor);
    skyMat.uniforms.uSunDir.value.copy(sunDir);
    skyMat.uniforms.uSunCol.value.setHex(S.keyCol);
    skyMat.uniforms.uSunVis.value = Math.max(0, Math.min(1, sunDir.y * 4 + 0.4));
    sunDisc.position.copy(sunDir).multiplyScalar(140);
    sunDisc.lookAt(0, 0, 0);
    sunDisc.visible = sunDir.y > -0.08;
    sunDisc.material.color.setHex(S.keyCol);
    moon.position.copy(moonDir).multiplyScalar(130);
    moon.lookAt(0, 0, 0);
    moon.visible = S.star > 0.05;
    starMat.opacity = S.star * (0.75 + 0.25 * Math.sin(t * 0.7));
    stars.visible = S.star > 0.01;
    for (const c of clouds) {
      const u = c.userData;
      const a = u.a + t * u.sp;
      c.position.set(Math.cos(a) * u.r, u.y, Math.sin(a) * u.r);
      c.lookAt(0, u.y, 0);
    }
    cloudMat.color.setHex(mixHex('#ffffff', S.hor, 0.35));
    for (const fn of lampHooks) fn(S.lamp, S);
    if (look) {
      look.renderer && (look.renderer.toneMappingExposure = S.exp);
      look.setGrade && look.setGrade({ bloomStrength: S.bloom * 0.85, vignette: 0.14 + 0.1 * S.star });
    }
    return S;
  }

  return {
    root, key, hemi, update, onLamp: (fn) => lampHooks.push(fn),
    get sample() { return last; },
  };
}
