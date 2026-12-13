// 萌宠小农场 · 升级版风格化渲染引擎（Three.js r170）
// 支持三种画风自由对比：
//   stylized（升级推荐）：Low Poly 3D + Painterly Textures + Atmospheric Lighting + Stylized Realism
//                         含程序化多品类手绘厚涂笔触/凹凸图、动态昼夜 PMREM 环境反射贴图（IBL）、电影感冷暖调色
//   lowpoly （原 4.4）：低多边形 + 轻笔触
//   clay    （原 4.4）：软陶微缩手办 + 移轴微距
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';
import { SMAAPass } from 'three/addons/postprocessing/SMAAPass.js';

export const STYLES = ['stylized', 'lowpoly', 'clay'];

function seeded(seed) {
  let s = (seed * 9301 + 49297) % 233280;
  return () => {
    s = (s * 9301 + 49297) % 233280;
    return s / 233280;
  };
}

function finish(cv, { srgb = true, repeat = 1 } = {}) {
  const tex = new THREE.CanvasTexture(cv);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  if (srgb) tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  if (repeat !== 1) tex.repeat.set(repeat, repeat);
  return tex;
}

// ---------------------------------------------------------------- 程序化手绘笔触与特殊材质贴图
// 升级版 Painterly 厚涂笔触（色彩略带水粉冷暖偏移 + 对应凹凸高度图）
export function makePainterlyMaps(seed = 11, size = 384) {
  const cvC = document.createElement('canvas');
  const cvB = document.createElement('canvas');
  cvC.width = cvC.height = size;
  cvB.width = cvB.height = size;
  const cC = cvC.getContext('2d');
  const cB = cvB.getContext('2d');

  cC.fillStyle = '#f4f2ee';
  cC.fillRect(0, 0, size, size);
  cB.fillStyle = '#808080';
  cB.fillRect(0, 0, size, size);

  const rnd = seeded(seed);
  // 第一层：宽画笔铺底色块（营造手绘明暗节奏）
  for (let i = 0; i < 340; i++) {
    const x = rnd() * size;
    const y = rnd() * size;
    const len = 24 + rnd() * 54;
    const w = 7 + rnd() * 14;
    const ang = -0.35 + rnd() * 0.7 + (i % 7 === 0 ? Math.PI * 0.5 : 0);
    const warm = rnd() > 0.48;
    const lum = 234 + Math.round((rnd() - 0.5) * 26);
    const r = Math.min(255, lum + (warm ? 5 : -4));
    const g = Math.min(255, lum + (warm ? 2 : 0));
    const b = Math.min(255, lum + (warm ? -5 : 6));
    const alpha = 0.14 + rnd() * 0.18;
    const bumpV = 112 + Math.round(rnd() * 36);

    // 环绕绘制保证无缝平铺
    for (const ox of [-size, 0, size]) {
      for (const oy of [-size, 0, size]) {
        const px = x + ox;
        const py = y + oy;
        if (px < -70 || px > size + 70 || py < -70 || py > size + 70) continue;
        const mx = px + Math.cos(ang) * len * 0.5;
        const my = py + Math.sin(ang) * len * 0.5 + (rnd() - 0.5) * 8;
        const ex = px + Math.cos(ang) * len;
        const ey = py + Math.sin(ang) * len;

        cC.strokeStyle = `rgba(${r},${g},${b},${alpha})`;
        cC.lineWidth = w;
        cC.lineCap = 'round';
        cC.beginPath();
        cC.moveTo(px, py);
        cC.quadraticCurveTo(mx, my, ex, ey);
        cC.stroke();

        cB.strokeStyle = `rgba(${bumpV},${bumpV},${bumpV},0.22)`;
        cB.lineWidth = w * 0.75;
        cB.lineCap = 'round';
        cB.beginPath();
        cB.moveTo(px, py);
        cB.quadraticCurveTo(mx, my, ex, ey);
        cB.stroke();
      }
    }
  }
  // 第二层：中细毛刷笔触（鬃毛质感）
  for (let i = 0; i < 1100; i++) {
    const x = rnd() * size;
    const y = rnd() * size;
    const len = 10 + rnd() * 28;
    const ang = -0.45 + rnd() * 0.9;
    const lum = 216 + Math.round(rnd() * 39);
    const warm = rnd() > 0.5;
    const r = Math.min(255, lum + (warm ? 4 : -3));
    const g = lum;
    const b = Math.min(255, lum + (warm ? -4 : 5));
    const lw = 1.1 + rnd() * 3.2;
    const bv = 95 + Math.round(rnd() * 75);

    const ex = x + Math.cos(ang) * len;
    const ey = y + Math.sin(ang) * len;
    cC.strokeStyle = `rgba(${r},${g},${b},${0.1 + rnd() * 0.16})`;
    cC.lineWidth = lw;
    cC.lineCap = 'round';
    cC.beginPath();
    cC.moveTo(x, y);
    cC.lineTo(ex, ey);
    cC.stroke();

    cB.strokeStyle = `rgba(${bv},${bv},${bv},0.26)`;
    cB.lineWidth = lw * 0.8;
    cB.beginPath();
    cB.moveTo(x, y);
    cB.lineTo(ex, ey);
    cB.stroke();
  }
  // 极轻微纸张纤维点
  for (let i = 0; i < 650; i++) {
    const x = rnd() * size;
    const y = rnd() * size;
    const v = rnd() > 0.5 ? 255 : 210;
    cC.fillStyle = `rgba(${v},${v},${v},0.08)`;
    cC.fillRect(x, y, 1.5, 1.5);
  }
  return {
    map: finish(cvC, { srgb: true, repeat: 1.6 }),
    bumpMap: finish(cvB, { srgb: false, repeat: 1.6 }),
  };
}

// 原 4.4 轻笔触
export function makeBrushTexture(seed = 1, size = 256) {
  const cv = document.createElement('canvas');
  cv.width = cv.height = size;
  const ctx = cv.getContext('2d');
  ctx.fillStyle = '#f6f6f6';
  ctx.fillRect(0, 0, size, size);
  const rnd = seeded(seed);
  for (let i = 0; i < 900; i++) {
    const x = rnd() * size;
    const y = rnd() * size;
    const len = 6 + rnd() * 22;
    const ang = -0.5 + rnd() * 1.0;
    const v = Math.round(222 + rnd() * 33);
    ctx.strokeStyle = `rgba(${v},${v},${v},${0.12 + rnd() * 0.18})`;
    ctx.lineWidth = 1.2 + rnd() * 3.2;
    ctx.lineCap = 'round';
    ctx.beginPath();
    ctx.moveTo(x, y);
    ctx.quadraticCurveTo(x + Math.cos(ang) * len * 0.5, y + Math.sin(ang) * len * 0.5 + (rnd() - 0.5) * 4, x + Math.cos(ang) * len, y + Math.sin(ang) * len);
    ctx.stroke();
  }
  return finish(cv, { srgb: true, repeat: 1.5 });
}

// 原 4.4 软陶磨砂
function makeGrainTexture(size = 256) {
  const cv = document.createElement('canvas');
  cv.width = cv.height = size;
  const ctx = cv.getContext('2d');
  const img = ctx.createImageData(size, size);
  const rnd = seeded(7);
  for (let i = 0; i < size * size; i++) {
    const v = 236 + rnd() * 19;
    img.data[i * 4] = v; img.data[i * 4 + 1] = v; img.data[i * 4 + 2] = v; img.data[i * 4 + 3] = 255;
  }
  ctx.putImageData(img, 0, 0);
  for (let i = 0; i < 26; i++) {
    const x = rnd() * size, y = rnd() * size, r = 6 + rnd() * 18;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, 'rgba(255,255,255,0.18)');
    g.addColorStop(0.7, 'rgba(225,225,225,0.10)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  }
  return finish(cv, { srgb: true, repeat: 2 });
}

// 程序化特殊变异贴图（熔岩龟裂 / 星月星云 / 冰晶棱面 / 锻打金箔）
function makeVariantTextures() {
  // 1) 熔岩：周期性 Voronoi 裂纹（深炭黑玄武岩壳 + 炽白橙红岩浆缝隙）
  const lavaSize = 256;
  const cvLC = document.createElement('canvas');
  const cvLE = document.createElement('canvas');
  cvLC.width = cvLC.height = lavaSize;
  cvLE.width = cvLE.height = lavaSize;
  const cLC = cvLC.getContext('2d');
  const cLE = cvLE.getContext('2d');
  const imgC = cLC.createImageData(lavaSize, lavaSize);
  const imgE = cLE.createImageData(lavaSize, lavaSize);
  const rndL = seeded(31);
  const cells = [];
  const N = 22;
  for (let i = 0; i < N; i++) cells.push([rndL(), rndL()]);
  for (let y = 0; y < lavaSize; y++) {
    for (let x = 0; x < lavaSize; x++) {
      const u = x / lavaSize;
      const v = y / lavaSize;
      let d1 = 9, d2 = 9;
      for (let i = 0; i < N; i++) {
        let dx = Math.abs(u - cells[i][0]);
        let dy = Math.abs(v - cells[i][1]);
        if (dx > 0.5) dx = 1 - dx;
        if (dy > 0.5) dy = 1 - dy;
        const d = Math.hypot(dx, dy);
        if (d < d1) { d2 = d1; d1 = d; } else if (d < d2) d2 = d;
      }
      const edge = d2 - d1;
      const crack = Math.max(0, 1 - edge / 0.048);
      const core = Math.pow(crack, 2.4);
      const glow = Math.pow(crack, 1.15);
      const idx = (y * lavaSize + x) * 4;
      const rock = 34 + Math.round(((Math.sin(x * 0.25) * Math.cos(y * 0.23)) * 0.5 + 0.5) * 18);
      imgC.data[idx] = Math.min(255, Math.round(rock * 1.15 + glow * 190));
      imgC.data[idx + 1] = Math.min(255, Math.round(rock * 0.72 + core * 140));
      imgC.data[idx + 2] = Math.min(255, Math.round(rock * 0.68 + core * 30));
      imgC.data[idx + 3] = 255;

      imgE.data[idx] = Math.min(255, Math.round(glow * 255));
      imgE.data[idx + 1] = Math.min(255, Math.round(glow * 115 + core * 140));
      imgE.data[idx + 2] = Math.min(255, Math.round(core * 110));
      imgE.data[idx + 3] = 255;
    }
  }
  cLC.putImageData(imgC, 0, 0);
  cLE.putImageData(imgE, 0, 0);

  // 2) 星月：深邃星空星云 + 璀璨星点
  const stSize = 256;
  const cvSC = document.createElement('canvas');
  const cvSE = document.createElement('canvas');
  cvSC.width = cvSC.height = stSize;
  cvSE.width = cvSE.height = stSize;
  const cSC = cvSC.getContext('2d');
  const cSE = cvSE.getContext('2d');
  const bg = cSC.createLinearGradient(0, 0, stSize, stSize);
  bg.addColorStop(0, '#1e1948');
  bg.addColorStop(0.5, '#342573');
  bg.addColorStop(1, '#1a2356');
  cSC.fillStyle = bg;
  cSC.fillRect(0, 0, stSize, stSize);
  cSE.fillStyle = '#0c0824';
  cSE.fillRect(0, 0, stSize, stSize);
  const rndS = seeded(53);
  // 星云薄雾
  for (let i = 0; i < 18; i++) {
    const x = rndS() * stSize, y = rndS() * stSize, r = 30 + rndS() * 68;
    const cols = ['rgba(155,120,255,0.28)', 'rgba(110,195,255,0.22)', 'rgba(255,140,220,0.18)'];
    const col = cols[i % 3];
    for (const ctx of [cSC, cSE]) {
      const gr = ctx.createRadialGradient(x, y, 0, x, y, r);
      gr.addColorStop(0, col);
      gr.addColorStop(1, 'rgba(0,0,0,0)');
      ctx.fillStyle = gr;
      ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
    }
  }
  // 星星与十字星芒
  for (let i = 0; i < 150; i++) {
    const x = rndS() * stSize, y = rndS() * stSize;
    const big = i < 18;
    const rad = big ? 2.1 + rndS() * 1.4 : 0.7 + rndS() * 1.1;
    const sc = i % 3 === 0 ? '#fff6cc' : i % 3 === 1 ? '#d8ecff' : '#ffffff';
    for (const ctx of [cSC, cSE]) {
      ctx.fillStyle = sc;
      ctx.beginPath(); ctx.arc(x, y, rad, 0, Math.PI * 2); ctx.fill();
      if (big) {
        ctx.strokeStyle = 'rgba(255,248,210,0.75)';
        ctx.lineWidth = 1;
        ctx.beginPath();
        ctx.moveTo(x - rad * 3.2, y); ctx.lineTo(x + rad * 3.2, y);
        ctx.moveTo(x, y - rad * 3.2); ctx.lineTo(x, y + rad * 3.2);
        ctx.stroke();
      }
    }
  }

  // 3) 冰晶结晶凹凸图
  const cvF = document.createElement('canvas');
  cvF.width = cvF.height = 256;
  const cF = cvF.getContext('2d');
  cF.fillStyle = '#808080';
  cF.fillRect(0, 0, 256, 256);
  const rndF = seeded(79);
  for (let i = 0; i < 180; i++) {
    const x = rndF() * 256, y = rndF() * 256, r = 8 + rndF() * 26;
    const v = 90 + Math.round(rndF() * 150);
    cF.fillStyle = `rgba(${v},${v},${v},0.35)`;
    cF.beginPath();
    const sides = 5 + (i % 3);
    for (let k = 0; k < sides; k++) {
      const a = (k / sides) * Math.PI * 2 + rndF() * 0.4;
      const px = x + Math.cos(a) * r, py = y + Math.sin(a) * r;
      if (k === 0) cF.moveTo(px, py); else cF.lineTo(px, py);
    }
    cF.closePath();
    cF.fill();
  }

  // 4) 黄金微锻打光泽图
  const cvG = document.createElement('canvas');
  cvG.width = cvG.height = 256;
  const cG = cvG.getContext('2d');
  cG.fillStyle = '#7c7c7c';
  cG.fillRect(0, 0, 256, 256);
  const rndG = seeded(97);
  for (let i = 0; i < 320; i++) {
    const x = rndG() * 256, y = rndG() * 256, r = 4 + rndG() * 14;
    const gr = cG.createRadialGradient(x, y, 0, x, y, r);
    gr.addColorStop(0, 'rgba(210,210,210,0.22)');
    gr.addColorStop(1, 'rgba(110,110,110,0)');
    cG.fillStyle = gr;
    cG.beginPath(); cG.arc(x, y, r, 0, Math.PI * 2); cG.fill();
  }

  return {
    lavaMap: finish(cvLC, { srgb: true, repeat: 1.5 }),
    lavaEmissive: finish(cvLE, { srgb: true, repeat: 1.5 }),
    starMap: finish(cvSC, { srgb: true, repeat: 1.3 }),
    starEmissive: finish(cvSE, { srgb: true, repeat: 1.3 }),
    frostBump: finish(cvF, { srgb: false, repeat: 2 }),
    goldBump: finish(cvG, { srgb: false, repeat: 2 }),
  };
}

// ---------------------------------------------------------------- 程序化动态天空与室内 IBL 环境贴图（PMREM）
// 解决 PBR 金属 / 冰晶 / 水面在无环境贴图时发黑的问题，赋予 Stylized Realism 真实反光质感
function bakeEnv(pmrem, { top, mid, hor, ground, sunCol, sunPos, sunSize = 3.2, sunPower = 5.5, lamps = [] }) {
  const s = new THREE.Scene();
  // 天空梯度球
  const domeMat = new THREE.ShaderMaterial({
    side: THREE.BackSide,
    uniforms: {
      uTop: { value: new THREE.Color(top) },
      uMid: { value: new THREE.Color(mid) },
      uHor: { value: new THREE.Color(hor) },
      uGnd: { value: new THREE.Color(ground) },
    },
    vertexShader: 'varying vec3 vP; void main(){ vP = normalize(position); gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
    fragmentShader: `
      uniform vec3 uTop; uniform vec3 uMid; uniform vec3 uHor; uniform vec3 uGnd;
      varying vec3 vP;
      void main(){
        float y = vP.y;
        vec3 c = y >= 0.0
          ? mix(mix(uHor, uMid, smoothstep(0.0, 0.35, y)), uTop, smoothstep(0.28, 0.9, y))
          : mix(uHor * 0.85, uGnd, smoothstep(0.0, -0.45, y));
        gl_FragColor = vec4(c, 1.0);
      }`,
  });
  s.add(new THREE.Mesh(new THREE.SphereGeometry(20, 24, 16), domeMat));
  // HDR 高亮太阳/光源球（驱动镜面高光）
  if (sunPos) {
    const sc = new THREE.Color(sunCol).multiplyScalar(sunPower);
    const sun = new THREE.Mesh(new THREE.SphereGeometry(sunSize, 12, 10), new THREE.MeshBasicMaterial({ color: sc }));
    sun.position.set(...sunPos);
    s.add(sun);
  }
  for (const [pos, col, rad, pwr] of lamps) {
    const lc = new THREE.Color(col).multiplyScalar(pwr);
    const lm = new THREE.Mesh(new THREE.SphereGeometry(rad, 10, 8), new THREE.MeshBasicMaterial({ color: lc }));
    lm.position.set(...pos);
    s.add(lm);
  }
  const rt = pmrem.fromScene(s, 0.035);
  s.traverse(o => {
    if (o.geometry) o.geometry.dispose();
    if (o.material) o.material.dispose();
  });
  return rt.texture;
}

function createEnvironmentSet(renderer) {
  const pmrem = new THREE.PMREMGenerator(renderer);
  pmrem.compileEquirectangularShader();
  const envs = {
    day: bakeEnv(pmrem, {
      top: 0x4e92e4, mid: 0x9fd0f8, hor: 0xf4f8ff, ground: 0x6f9454,
      sunCol: 0xfff5dc, sunPos: [9, 13, 6], sunSize: 2.6, sunPower: 5.8,
      lamps: [[[-10, 6, -8], 0xd9ecff, 4.5, 1.6]],
    }),
    sunset: bakeEnv(pmrem, {
      top: 0x2f3b7d, mid: 0xb66078, hor: 0xffa05c, ground: 0x5c483d,
      sunCol: 0xffb866, sunPos: [-14, 3.8, 5], sunSize: 3.4, sunPower: 6.4,
      lamps: [[[10, 7, -6], 0x8678c4, 4.2, 1.5], [[0, -6, 0], 0xff9a52, 4.0, 0.9]],
    }),
    night: bakeEnv(pmrem, {
      top: 0x091029, mid: 0x182754, hor: 0x283e72, ground: 0x1d262b,
      sunCol: 0xb8ccff, sunPos: [-8, 12, -9], sunSize: 2.4, sunPower: 4.5,
      lamps: [[[6, 2.5, 6], 0xffc67c, 2.6, 2.4], [[-5, 2.2, 5], 0xffbd70, 2.2, 2.0]],
    }),
    gallery: bakeEnv(pmrem, {
      top: 0x614c3c, mid: 0x9b7e60, hor: 0xd9bfa0, ground: 0x4b3526,
      sunCol: 0xfff0d4, sunPos: [4, 11, 8], sunSize: 3.6, sunPower: 4.6,
      lamps: [
        [[-8, 6, -8], 0xfff2d2, 2.6, 4.8],
        [[0, 6, -9], 0xfff2d2, 2.8, 5.2],
        [[8, 6, -8], 0xfff2d2, 2.6, 4.8],
        [[0, 12, 2], 0xffe8c2, 4.5, 2.4],
      ],
    }),
  };
  pmrem.dispose();
  return envs;
}

// ---------------------------------------------------------------- 无效值清洗着色器（4.5.2 防黑屏保险）
// 在 RenderPass 之后、UnrealBloomPass 之前清洗 NaN / Inf 与极端高亮像素，防止泛光扩散导致整屏或半屏闪黑。
// three r170 仅运行在 WebGL2（GLSL ES 3.0），直接使用标准 isnan() / isinf()，避免 x != x 被编译器优化。
const SanitizeShader = {
  uniforms: {
    tDiffuse: { value: null },
  },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0); }',
  fragmentShader: `
    uniform sampler2D tDiffuse;
    varying vec2 vUv;
    void main(){
      vec4 c = texture2D(tDiffuse, vUv);
      if (any(isnan(c)) || any(isinf(c))) {
        gl_FragColor = vec4(0.0);
        return;
      }
      gl_FragColor = vec4(clamp(c.rgb, 0.0, 32.0), clamp(c.a, 0.0, 1.0));
    }`,
};

// ---------------------------------------------------------------- 电影感调色与移轴着色器
const GradeShader = {
  uniforms: {
    tDiffuse: { value: null },
    uVignette: { value: 0.2 },
    uWarm: { value: new THREE.Color(1.04, 1.0, 0.94) },
    uCool: { value: new THREE.Color(0.95, 0.98, 1.05) },
    uSat: { value: 1.04 },
    uLift: { value: 0.028 },
    uContrast: { value: 1.04 },
    uPivot: { value: 0 },
    uCanvas: { value: 0 },
    uChroma: { value: 0 },
    uRes: { value: new THREE.Vector2(1, 1) },
    uTime: { value: 0 },
  },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float uVignette; uniform vec3 uWarm; uniform vec3 uCool; uniform float uSat;
    uniform float uTime; uniform float uLift; uniform float uContrast; uniform float uPivot; uniform float uCanvas; uniform float uChroma; uniform vec2 uRes;
    varying vec2 vUv;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233))) * 43758.5453); }
    void main(){
      vec2 d = vUv - 0.5;
      vec4 c;
      if (uChroma > 0.0001) {
        vec2 off = d * uChroma * dot(d, d);
        c.r = texture2D(tDiffuse, vUv + off).r;
        c.g = texture2D(tDiffuse, vUv).g;
        c.b = texture2D(tDiffuse, vUv - off).b;
        c.a = 1.0;
      } else {
        c = texture2D(tDiffuse, vUv);
      }
      float l = dot(c.rgb, vec3(0.299,0.587,0.114));
      c.rgb = mix(vec3(l), c.rgb, uSat);
      c.rgb *= mix(uCool, uWarm, smoothstep(0.14, 0.82, l));
      // 轻柔暗部提亮与电影微反差
      // 4.6.4：这一步在 OutputPass（色调映射 + sRGB）之前的线性空间里。线性 0.05 的提亮经 sRGB 后接近 26% 灰，
      // 所以软陶风改由 sky.js 按时段给极小的 lift（夜里 0），反差改成以线性中灰 uPivot 为支点的幂次反差，
      // 不再以 0.5 为支点把暗部整体压黑或抬灰。uPivot = 0 时保持旧的线性反差（其它画风不受影响）。
      c.rgb = mix(c.rgb, vec3(1.0, 0.97, 0.92), uLift * (1.0 - l));
      if (uPivot > 0.0) {
        c.rgb = uPivot * pow(max(c.rgb / uPivot, vec3(0.0)), vec3(uContrast));
      } else {
        c.rgb = (c.rgb - 0.5) * uContrast + 0.5;
      }
      // 柔和电影暗角
      c.rgb *= 1.0 - uVignette * smoothstep(0.22, 0.88, dot(d, d) * 2.15);
      // 极细腻手绘画纸/帆布纹理
      if (uCanvas > 0.0) {
        vec2 px = vUv * uRes / 2.6;
        float weave = (sin(px.x) * sin(px.y * 1.05)) * 0.5 + 0.5;
        c.rgb *= 1.0 + (weave - 0.5) * 0.032 * uCanvas;
      }
      // 细腻胶片颗粒
      c.rgb += (hash(vUv * 920.0 + uTime) - 0.5) * 0.011;
      gl_FragColor = vec4(max(c.rgb, 0.0), c.a);
    }`,
};

// 4.6.4 非对称轻移轴：只把屏幕最顶上约 14% 的远景天边轻轻虚化，屏幕下半部分完全不虚化
// （底部正是观测台、泡泡机、豪华喷泉和瀑布这些贵重摆件常在的位置）。vUv.y = 1 是屏幕顶边。
const TiltShiftShader = {
  uniforms: {
    tDiffuse: { value: null }, uDir: { value: new THREE.Vector2(1, 0) }, uTexel: { value: new THREE.Vector2(1, 1) },
    uTop: { value: 0.86 }, uRamp: { value: 0.13 }, uAmount: { value: 0 },
  },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform vec2 uDir; uniform vec2 uTexel; uniform float uTop; uniform float uRamp; uniform float uAmount;
    varying vec2 vUv;
    void main(){
      float k = smoothstep(uTop, uTop + uRamp, vUv.y) * uAmount;
      if (k < 0.01) { gl_FragColor = texture2D(tDiffuse, vUv); return; }
      vec2 st = uDir * uTexel * k * 1.6;
      vec4 c = texture2D(tDiffuse, vUv) * 0.1964;
      c += (texture2D(tDiffuse, vUv + st) + texture2D(tDiffuse, vUv - st)) * 0.1747;
      c += (texture2D(tDiffuse, vUv + st * 2.0) + texture2D(tDiffuse, vUv - st * 2.0)) * 0.1210;
      c += (texture2D(tDiffuse, vUv + st * 3.0) + texture2D(tDiffuse, vUv - st * 3.0)) * 0.0654;
      c += (texture2D(tDiffuse, vUv + st * 4.0) + texture2D(tDiffuse, vUv - st * 4.0)) * 0.0275;
      gl_FragColor = c;
    }`,
};

const STYLE_GRADE = {
  stylized: { warm: [1.04, 1.0, 0.94], cool: [0.93, 0.97, 1.05], sat: 1.08, lift: 0.008, contrast: 1.08, canvas: 0.35, chroma: 0.0022, tilt: 0 },
  lowpoly: { warm: [1.03, 1.0, 0.95], cool: [0.97, 0.99, 1.04], sat: 0.96, lift: 0.035, contrast: 1.0, canvas: 0, chroma: 0, tilt: 0 },
  // 4.6.4：软陶风去灰去奶白。sat / lift / contrast 只是开场默认值，运行中由 sky.js 按时段平滑下发；
  // pivot 为线性中灰支点（> 0 时用幂次反差），tilt 为非对称轻移轴强度（只虚化顶部远景）。
  clay: { warm: [1.05, 1.0, 0.93], cool: [0.93, 0.97, 1.06], sat: 1.06, lift: 0.006, contrast: 1.04, pivot: 0.18, canvas: 0, chroma: 0, tilt: 0.45 },
};

// 4.6.4 软陶风轻量 IBL：普通哑光软陶只吃一点环境光（避免发白），金属 / 水 / 玻璃这类亮面单独挂环境贴图并给足强度。
// 哑光 0.14：白天半球光 0.68 + 环境光合起来的阴影亮度与 4.6.3 去掉 lift 之后相当，只是多了天蓝 / 草绿的方向变化，
// 不会再把阴影抬亮、抬灰（0.25 时阴影补光比 4.6.3 高约一半，画面又会发平）。
export const CLAY_IBL = { matte: 0.14, glossy: 1.3 };
// 4.6.4 软陶 sheen（掠射角绒光）：原 0.55 在 52° 俯视下整片发白发雾，降到 0.18。
export const CLAY_SHEEN = 0.18;
export const QUALITY_LEVELS = ['high', 'medium', 'low'];

export function createPainterlyLook(renderer, { quality = 'high', style = 'clay', maxDpr = 0, aa = 'auto', tilt = true } = {}) {
  if (!QUALITY_LEVELS.includes(quality)) quality = 'high';
  const high = quality !== 'low';
  const medium = quality === 'medium';
  if (!STYLE_GRADE[style]) style = 'clay';
  const SG = STYLE_GRADE[style];
  const stylized = style === 'stylized';
  const clay = style === 'clay';
  // 画质：高 = 原样；中 = 像素比封顶 1.25；低 = 像素比 1.0、无泛光、无环境反射、无移轴
  const dprCap = !high ? 1.0 : medium ? Math.min(1.25, maxDpr > 0 ? maxDpr : 1.25) : (maxDpr > 0 ? maxDpr : 2);
  const tiltBase = high && tilt !== false ? (SG.tilt || 0) : 0;

  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.02;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = high ? THREE.PCFSoftShadowMap : THREE.PCFShadowMap;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, dprCap));
  renderer.setClearColor(0x000000, 0);

  const painterly = stylized ? makePainterlyMaps(11, high ? 384 : 256) : null;
  const brush = stylized ? painterly.map : makeBrushTexture(3);
  const grain = clay ? makeGrainTexture() : null;
  const variantTex = makeVariantTextures();
  const envs = (stylized || (clay && high)) ? createEnvironmentSet(renderer) : null;
  // 软陶亮面材质（金属 / 水 / 玻璃）：直接挂各自的环境贴图（scene.environment 会用 environmentIntensity
  // 覆盖材质自己的 envMapIntensity，所以亮面要单独挂才能比哑光面更亮）。每新建一个亮面材质 epoch + 1，
  // applyEnv 在换天色或出现新亮面材质时才遍历一次场景，平时零开销。
  let glossyEpoch = 0;

  function toon(hex, o = {}) {
    let m;
    if (stylized) {
      const isGlossy = (o.metalness ?? 0) > 0.35 || (o.roughness != null && o.roughness < 0.35);
      if (o.physical || (o.transparent && (o.roughness ?? 1) < 0.25)) {
        m = new THREE.MeshPhysicalMaterial({
          color: hex,
          roughness: o.roughness ?? 0.14,
          metalness: o.metalness ?? 0.1,
          clearcoat: o.clearcoat ?? 0.85,
          clearcoatRoughness: o.clearcoatRoughness ?? 0.12,
          reflectivity: 0.9,
          flatShading: o.flatShading ?? true,
          vertexColors: o.vertexColors ?? true,
          transparent: !!o.transparent,
          opacity: o.opacity ?? 1,
          envMapIntensity: o.envMapIntensity ?? 1.35,
        });
      } else {
        m = new THREE.MeshStandardMaterial({
          color: hex,
          roughness: o.roughness ?? 0.86,
          metalness: o.metalness ?? 0,
          flatShading: o.flatShading ?? true,
          vertexColors: o.vertexColors ?? true,
          transparent: !!o.transparent,
          opacity: o.opacity ?? 1,
          envMapIntensity: o.envMapIntensity ?? (isGlossy ? 1.48 : 0.28),
        });
      }
      if (!o.noBrush) {
        m.map = painterly.map;
        if (high && !isGlossy) {
          m.bumpMap = painterly.bumpMap;
          m.bumpScale = o.bumpScale ?? 0.016;
        }
      }
    } else if (clay) {
      m = new THREE.MeshPhysicalMaterial({
        color: hex,
        roughness: Math.max(0.78, o.roughness ?? 0.92),
        metalness: Math.min(o.metalness ?? 0, 0.55),
        sheen: CLAY_SHEEN, sheenRoughness: 0.85, sheenColor: new THREE.Color(0xfff6ea),
        flatShading: false,
        transparent: !!o.transparent,
        opacity: o.opacity ?? 1,
      });
      if (o.roughness != null && o.roughness < 0.3) m.roughness = 0.45;
      if (!o.noBrush) m.map = grain;
      const glossy = (o.metalness ?? 0) > 0.35 || (o.roughness != null && o.roughness < 0.35)
        || (!!o.transparent && (o.roughness ?? 1) < 0.4);
      if (glossy && envs) {
        m.envMap = envs.day;
        m.envMapIntensity = o.envMapIntensity ?? CLAY_IBL.glossy;
        m.userData.iblGlossy = true;
        glossyEpoch++;
      }
    } else {
      m = new THREE.MeshStandardMaterial({
        color: hex,
        roughness: o.roughness ?? 0.9,
        metalness: o.metalness ?? 0,
        flatShading: true,
        vertexColors: true,
        transparent: !!o.transparent,
        opacity: o.opacity ?? 1,
      });
      if (!o.noBrush) m.map = brush;
    }
    if (o.emissive != null) {
      m.emissive = new THREE.Color(o.emissive);
      m.emissiveIntensity = o.emissiveIntensity ?? 1;
    }
    m.userData.outlineParameters = { visible: false };
    return m;
  }

  function flat(hex, o = {}) {
    const m = new THREE.MeshBasicMaterial({ color: hex, ...o });
    m.userData.outlineParameters = { visible: false };
    return m;
  }

  let composer = null;
  let aaMode = '';
  let msaaSamples = 0;
  let smaa = null;
  let renderPass = null;
  let sanitizePass = null;
  let bloom = null;
  let grade = null;
  let tiltH = null;
  let tiltV = null;
  let tiltAmount = tiltBase;
  let size = { w: 1, h: 1 };

  function texel() {
    const pr = renderer.getPixelRatio();
    return new THREE.Vector2(1 / (size.w * pr), 1 / (size.h * pr));
  }

  function ensureComposer(scene, camera) {
    if (composer) return;
    // 4.4.4 抗锯齿：后期链路默认不带多重采样，边缘一圈锯齿。
    // 显卡支持浮点多重采样时给渲染目标开 MSAA；不支持（否则会整屏发黑）就退回普通渲染目标，最后加一道 SMAA。
    const gl = renderer.getContext();
    const canMsaa = renderer.capabilities.isWebGL2 && !!(gl.getExtension('EXT_color_buffer_float') || gl.getExtension('EXT_color_buffer_half_float'));
    aaMode = aa === 'off' ? 'off' : aa === 'smaa' ? 'smaa' : aa === 'msaa' ? 'msaa' : (canMsaa ? 'msaa' : 'smaa');
    const reqSamples = high ? 4 : 2;
    const maxSamples = Number(renderer.capabilities.maxSamples || 0);
    msaaSamples = aaMode === 'msaa' ? (maxSamples > 0 ? Math.min(reqSamples, maxSamples) : reqSamples) : 0;
    composer = aaMode === 'msaa'
      ? new EffectComposer(renderer, new THREE.WebGLRenderTarget(Math.max(1, size.w), Math.max(1, size.h),
        { type: THREE.HalfFloatType, samples: high ? 4 : 2 }))
      : new EffectComposer(renderer);
    renderPass = new RenderPass(scene, camera);
    composer.addPass(renderPass);
    sanitizePass = new ShaderPass(SanitizeShader);
    composer.addPass(sanitizePass);
    if (high) {
      bloom = new UnrealBloomPass(new THREE.Vector2(size.w, size.h), 0.28, 0.65, 0.9);
      composer.addPass(bloom);
    }
    grade = new ShaderPass(GradeShader);
    grade.uniforms.uWarm.value.setRGB(...SG.warm);
    grade.uniforms.uCool.value.setRGB(...SG.cool);
    grade.uniforms.uSat.value = SG.sat;
    grade.uniforms.uLift.value = SG.lift;
    grade.uniforms.uContrast.value = SG.contrast;
    grade.uniforms.uPivot.value = SG.pivot || 0;
    grade.uniforms.uCanvas.value = high ? SG.canvas : 0;
    grade.uniforms.uChroma.value = high ? SG.chroma : 0;
    composer.addPass(grade);
    if (tiltBase > 0) {
      tiltH = new ShaderPass(TiltShiftShader);
      tiltV = new ShaderPass(TiltShiftShader);
      tiltV.uniforms.uDir.value.set(0, 1);
      composer.addPass(tiltH);
      composer.addPass(tiltV);
    }
    composer.addPass(new OutputPass());
    if (aaMode === 'smaa') {
      smaa = new SMAAPass(size.w * renderer.getPixelRatio(), size.h * renderer.getPixelRatio());
      composer.addPass(smaa);
    }
    composer.setSize(size.w, size.h);
    syncSizes();
  }

  function syncSizes() {
    const tx = texel();
    for (const p of [tiltH, tiltV]) if (p) p.uniforms.uTexel.value.copy(tx);
    if (grade) grade.uniforms.uRes.value.set(size.w * renderer.getPixelRatio(), size.h * renderer.getPixelRatio());
  }

  function applyEnv(scene, mode = 'day', intensity = 1.0) {
    if (!envs || !scene) return;
    const tex = envs[mode] || envs.day;
    if (scene.environment !== tex) scene.environment = tex;
    scene.environmentIntensity = clay ? intensity * CLAY_IBL.matte : intensity;
    if (!clay) return;
    const ud = scene.userData;
    if (ud.iblMode === mode && ud.iblEpoch === glossyEpoch) return;
    ud.iblMode = mode;
    ud.iblEpoch = glossyEpoch;
    scene.traverse((o) => {
      const mats = Array.isArray(o.material) ? o.material : (o.material ? [o.material] : []);
      for (const mt of mats) if (mt.userData && mt.userData.iblGlossy && mt.envMap !== tex) mt.envMap = tex;
    });
  }

  return {
    renderer,
    get aaMode() { return aaMode; },
    get msaaSamples() { return msaaSamples; },
    style,
    stylized,
    lowPoly: !clay,
    clay,
    high,
    brush,
    variantTex,
    envs,
    applyEnv,
    toon,
    flat,
    setSize(w, h) {
      size = { w, h };
      renderer.setSize(w, h, false);
      if (composer) { composer.setSize(w, h); syncSizes(); }
    },
    setGrade({ vignette, sat, bloomStrength, bloomRadius, warm, cool, lift, contrast } = {}) {
      if (grade) {
        if (vignette != null) grade.uniforms.uVignette.value = vignette;
        if (sat != null) grade.uniforms.uSat.value = sat;
        if (lift != null) grade.uniforms.uLift.value = Math.max(0, lift);
        if (contrast != null) grade.uniforms.uContrast.value = Math.max(0.8, Math.min(1.25, contrast));
        if (warm) grade.uniforms.uWarm.value.setRGB(...warm);
        if (cool) grade.uniforms.uCool.value.setRGB(...cool);
      }
      if (bloom && bloomStrength != null) bloom.strength = bloomStrength;
      if (bloom && bloomRadius != null) bloom.radius = bloomRadius;
    },
    get tiltEnabled() { return tiltBase > 0; },
    quality,
    setTilt(v = tiltBase) { tiltAmount = tiltBase > 0 ? v : 0; },
    render(scene, camera, t = 0) {
      ensureComposer(scene, camera);
      renderPass.scene = scene;
      renderPass.camera = camera;
      if (grade) grade.uniforms.uTime.value = t % 100;
      for (const p of [tiltH, tiltV]) if (p) p.uniforms.uAmount.value = tiltAmount;
      composer.render();
    },
  };
}
