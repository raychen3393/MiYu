// 萌宠小农场 4.4 画风模块：三种画风共用同一套资产（toon / flat / render / setSize 接口不变）
//   lowpoly：低多边形 + 轻笔触（4.4 第一版）
//   clay   ：软陶微缩手办 —— 平滑圆润、哑光磨砂、柔和天鹅绒边光、移轴微距（上下柔焦）
//   paint  ：水彩 / 油画厚涂 —— 方向性笔触贴图（草地竖笔、屋顶横笔、树冠团状笔）+ 油画滤镜 + 冷暖撞色 + 画布纹
// 所有纹理由 canvas 程序化生成，零外部图片。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

export const STYLES = ['clay', 'paint', 'lowpoly'];

function seeded(seed) {
  let s = seed * 9301 + 49297;
  return () => { s = (s * 9301 + 49297) % 233280; return s / 233280; };
}
function finish(cv) {
  const tex = new THREE.CanvasTexture(cv);
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  return tex;
}

// 轻笔触（lowpoly 用）：整体接近白色，只给颜色加一点深浅起伏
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
  return finish(cv);
}

// 软陶的哑光磨砂：极细的颗粒，几乎看不出来，但让表面不再像塑料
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
  // 几处浅浅的指纹 / 压痕，手捏的感觉
  for (let i = 0; i < 26; i++) {
    const x = rnd() * size, y = rnd() * size, r = 6 + rnd() * 18;
    const g = ctx.createRadialGradient(x, y, 0, x, y, r);
    g.addColorStop(0, 'rgba(255,255,255,0.18)');
    g.addColorStop(0.7, 'rgba(225,225,225,0.10)');
    g.addColorStop(1, 'rgba(255,255,255,0)');
    ctx.fillStyle = g;
    ctx.beginPath(); ctx.arc(x, y, r, 0, Math.PI * 2); ctx.fill();
  }
  return finish(cv);
}

// 厚涂方向性笔触：kind = grass（竖向短笔）/ roof（横向长笔）/ leaf（团状弧形笔）/ base（斜向交叠）
export function makeStrokeTexture(kind = 'base', seed = 3, size = 256) {
  const cv = document.createElement('canvas');
  cv.width = cv.height = size;
  const ctx = cv.getContext('2d');
  ctx.fillStyle = '#e9e9e9';
  ctx.fillRect(0, 0, size, size);
  const rnd = seeded(seed + kind.length * 13);
  const N = { grass: 1500, roof: 520, leaf: 900, base: 700 }[kind];
  ctx.lineCap = 'round';
  for (let i = 0; i < N; i++) {
    const x = rnd() * size;
    const y = rnd() * size;
    let len, ang, w;
    if (kind === 'grass') { len = 8 + rnd() * 16; ang = -Math.PI / 2 + (rnd() - 0.5) * 0.7; w = 1.6 + rnd() * 2.6; }
    else if (kind === 'roof') { len = 26 + rnd() * 50; ang = (rnd() - 0.5) * 0.18; w = 3 + rnd() * 5; }
    else if (kind === 'leaf') { len = 7 + rnd() * 12; ang = rnd() * Math.PI * 2; w = 3 + rnd() * 4; }
    else { len = 12 + rnd() * 24; ang = -0.75 + (rnd() - 0.5) * 0.5; w = 2.5 + rnd() * 4; }
    const v = Math.round(kind === 'roof' ? 196 + rnd() * 59 : 180 + rnd() * 75);
    ctx.strokeStyle = `rgba(${v},${v},${v},${0.35 + rnd() * 0.4})`;
    ctx.lineWidth = w;
    const bend = kind === 'leaf' ? 0.9 : 0.25;
    const ex = x + Math.cos(ang) * len, ey = y + Math.sin(ang) * len;
    const cx = x + Math.cos(ang + bend) * len * 0.55, cy = y + Math.sin(ang + bend) * len * 0.55;
    for (const [ox, oy] of [[0, 0], [size, 0], [-size, 0], [0, size], [0, -size]]) {
      ctx.beginPath();
      ctx.moveTo(x + ox, y + oy);
      ctx.quadraticCurveTo(cx + ox, cy + oy, ex + ox, ey + oy);
      ctx.stroke();
    }
    // 笔尖的高光，模拟颜料堆起来的边
    if (rnd() < 0.35) {
      ctx.strokeStyle = 'rgba(255,255,255,0.35)';
      ctx.lineWidth = Math.max(1, w * 0.35);
      ctx.beginPath(); ctx.moveTo(x, y); ctx.quadraticCurveTo(cx, cy, ex, ey); ctx.stroke();
    }
  }
  return finish(cv);
}

// 调色：分离着色（冷暗部 / 暖亮部）+ 暗部奶油提亮 + 暗角 + 胶片颗粒 + 画布纹
const GradeShader = {
  uniforms: {
    tDiffuse: { value: null },
    uVignette: { value: 0.18 },
    uWarm: { value: new THREE.Color(1.03, 1.0, 0.95) },
    uCool: { value: new THREE.Color(0.97, 0.99, 1.04) },
    uSat: { value: 0.96 },
    uLift: { value: 0.035 },
    uCanvas: { value: 0 },
    uRes: { value: new THREE.Vector2(1, 1) },
    uTime: { value: 0 },
  },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform float uVignette; uniform vec3 uWarm; uniform vec3 uCool; uniform float uSat;
    uniform float uTime; uniform float uLift; uniform float uCanvas; uniform vec2 uRes;
    varying vec2 vUv;
    float hash(vec2 p){ return fract(sin(dot(p, vec2(12.9898,78.233))) * 43758.5453); }
    void main(){
      vec4 c = texture2D(tDiffuse, vUv);
      float l = dot(c.rgb, vec3(0.299,0.587,0.114));
      c.rgb = mix(vec3(l), c.rgb, uSat);
      c.rgb *= mix(uCool, uWarm, smoothstep(0.12, 0.8, l));
      c.rgb = mix(c.rgb, vec3(1.0, 0.97, 0.92), uLift * (1.0 - l));
      c.rgb = c.rgb * (1.0 - 0.05 * (c.rgb - 0.5));
      vec2 d = vUv - 0.5;
      c.rgb *= 1.0 - uVignette * smoothstep(0.25, 0.85, dot(d, d) * 2.2);
      if (uCanvas > 0.0) {
        vec2 px = vUv * uRes / 2.2;
        float weave = sin(px.x) * sin(px.y * 1.07) * 0.5 + 0.5;
        c.rgb *= 1.0 + (weave - 0.5) * 0.05 * uCanvas;
      }
      c.rgb += (hash(vUv * 900.0 + uTime) - 0.5) * 0.012;
      gl_FragColor = c;
    }`,
};

// 油画滤镜（Kuwahara）：把细碎的明暗合并成一块块颜料，边缘保留
const KuwaharaShader = {
  uniforms: { tDiffuse: { value: null }, uTexel: { value: new THREE.Vector2(1, 1) }, uScale: { value: 1.4 } },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform vec2 uTexel; uniform float uScale;
    varying vec2 vUv;
    void quad(vec2 sgn, out vec3 mean, out float v){
      vec3 m = vec3(0.0); vec3 s = vec3(0.0);
      for (int j = 0; j <= 2; j++) for (int i = 0; i <= 2; i++) {
        vec3 c = texture2D(tDiffuse, vUv + vec2(float(i), float(j)) * sgn * uTexel * uScale).rgb;
        m += c; s += c * c;
      }
      m /= 9.0; s = abs(s / 9.0 - m * m);
      mean = m; v = s.r + s.g + s.b;
    }
    void main(){
      vec3 m0, m1, m2, m3; float v0, v1, v2, v3;
      quad(vec2(-1.0,-1.0), m0, v0); quad(vec2(1.0,-1.0), m1, v1);
      quad(vec2(-1.0, 1.0), m2, v2); quad(vec2(1.0, 1.0), m3, v3);
      vec3 r = m0; float b = v0;
      if (v1 < b) { b = v1; r = m1; }
      if (v2 < b) { b = v2; r = m2; }
      if (v3 < b) { b = v3; r = m3; }
      gl_FragColor = vec4(r, texture2D(tDiffuse, vUv).a);
    }`,
};

// 移轴微距：画面中间一条清晰带，上下（前景和远景）逐渐柔焦，像拍桌面微缩模型
const TiltShiftShader = {
  uniforms: {
    tDiffuse: { value: null }, uDir: { value: new THREE.Vector2(1, 0) }, uTexel: { value: new THREE.Vector2(1, 1) },
    uFocus: { value: 0.47 }, uBand: { value: 0.24 }, uAmount: { value: 0 },
  },
  vertexShader: 'varying vec2 vUv; void main(){ vUv = uv; gl_Position = projectionMatrix * modelViewMatrix * vec4(position,1.0); }',
  fragmentShader: `
    uniform sampler2D tDiffuse; uniform vec2 uDir; uniform vec2 uTexel; uniform float uFocus; uniform float uBand; uniform float uAmount;
    varying vec2 vUv;
    void main(){
      float k = smoothstep(uBand, uBand + 0.36, abs(vUv.y - uFocus)) * uAmount;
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
  lowpoly: { warm: [1.03, 1.0, 0.95], cool: [0.97, 0.99, 1.04], sat: 0.96, lift: 0.035, canvas: 0, tilt: 0 },
  clay: { warm: [1.04, 1.0, 0.95], cool: [0.98, 0.98, 1.03], sat: 0.94, lift: 0.05, canvas: 0, tilt: 0.6 },
  paint: { warm: [1.1, 1.0, 0.86], cool: [0.86, 0.92, 1.14], sat: 1.04, lift: 0.03, canvas: 1, tilt: 0.25 },
};

export function createPainterlyLook(renderer, { quality = 'high', style = 'lowpoly', maxDpr = 0 } = {}) {
  const high = quality !== 'low';
  if (!STYLE_GRADE[style]) style = 'lowpoly';
  const SG = STYLE_GRADE[style];
  const clay = style === 'clay';
  const paint = style === 'paint';
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.0;
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = high ? THREE.PCFSoftShadowMap : THREE.PCFShadowMap;
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, maxDpr > 0 ? maxDpr : (high ? 2 : 1.25)));
  renderer.setClearColor(0x000000, 0);

  const brush = makeBrushTexture(3);
  brush.repeat.set(1.5, 1.5);
  const grain = clay ? makeGrainTexture() : null;
  if (grain) grain.repeat.set(2, 2);
  const strokes = paint ? {
    base: makeStrokeTexture('base', 3), grass: makeStrokeTexture('grass', 5),
    roof: makeStrokeTexture('roof', 7), leaf: makeStrokeTexture('leaf', 9),
  } : null;
  if (strokes) { strokes.base.repeat.set(1.2, 1.2); strokes.leaf.repeat.set(1.6, 1.6); strokes.roof.repeat.set(1.0, 1.4); strokes.grass.repeat.set(1.4, 1.4); }

  // 按颜色自动挑笔触：绿色系 → 团状叶笔；其它 → 斜向笔；屋顶 / 草地由资产显式指定
  function pickStroke(hex, o) {
    if (o.brush && strokes[o.brush]) return strokes[o.brush];
    const c = new THREE.Color(hex);
    const hsl = {};
    c.getHSL(hsl);
    if (hsl.h > 0.17 && hsl.h < 0.47 && hsl.s > 0.18) return strokes.leaf;
    return strokes.base;
  }

  function toon(hex, o = {}) {
    let m;
    if (clay) {
      m = new THREE.MeshPhysicalMaterial({
        color: hex,
        roughness: Math.max(0.78, o.roughness ?? 0.92),
        metalness: Math.min(o.metalness ?? 0, 0.55),
        sheen: 0.55, sheenRoughness: 0.85, sheenColor: new THREE.Color(0xfff6ea),
        flatShading: false,
        transparent: !!o.transparent,
        opacity: o.opacity ?? 1,
      });
      if (o.roughness != null && o.roughness < 0.3) m.roughness = 0.45;   // 冰晶、金子仍保留一点光泽
      if (!o.noBrush) m.map = grain;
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
      if (!o.noBrush) m.map = paint ? pickStroke(hex, o) : brush;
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
  let renderPass = null;
  let bloom = null;
  let grade = null;
  let kuwa = null;
  let tiltH = null;
  let tiltV = null;
  let tiltAmount = SG.tilt;
  let size = { w: 1, h: 1 };
  function texel() {
    const pr = renderer.getPixelRatio();
    return new THREE.Vector2(1 / (size.w * pr), 1 / (size.h * pr));
  }
  function ensureComposer(scene, camera) {
    if (composer) return;
    composer = new EffectComposer(renderer);
    renderPass = new RenderPass(scene, camera);
    composer.addPass(renderPass);
    if (paint && high) {
      kuwa = new ShaderPass(KuwaharaShader);
      composer.addPass(kuwa);
    }
    if (high) {
      bloom = new UnrealBloomPass(new THREE.Vector2(size.w, size.h), 0.36, 0.85, 0.78);
      composer.addPass(bloom);
    }
    grade = new ShaderPass(GradeShader);
    grade.uniforms.uWarm.value.setRGB(...SG.warm);
    grade.uniforms.uCool.value.setRGB(...SG.cool);
    grade.uniforms.uSat.value = SG.sat;
    grade.uniforms.uLift.value = SG.lift;
    grade.uniforms.uCanvas.value = SG.canvas;
    composer.addPass(grade);
    if (SG.tilt > 0) {
      tiltH = new ShaderPass(TiltShiftShader);
      tiltV = new ShaderPass(TiltShiftShader);
      tiltV.uniforms.uDir.value.set(0, 1);
      composer.addPass(tiltH);
      composer.addPass(tiltV);
    }
    composer.addPass(new OutputPass());
    composer.setSize(size.w, size.h);
    syncSizes();
  }
  function syncSizes() {
    const tx = texel();
    if (kuwa) kuwa.uniforms.uTexel.value.copy(tx);
    for (const p of [tiltH, tiltV]) if (p) p.uniforms.uTexel.value.copy(tx);
    if (grade) grade.uniforms.uRes.value.set(size.w * renderer.getPixelRatio(), size.h * renderer.getPixelRatio());
  }

  return {
    renderer,
    style,
    lowPoly: !clay,
    clay,
    paint,
    high,
    brush,
    strokes,
    toon,
    flat,
    setSize(w, h) {
      size = { w, h };
      renderer.setSize(w, h, false);
      if (composer) { composer.setSize(w, h); syncSizes(); }
    },
    setGrade({ vignette, sat, bloomStrength } = {}) {
      if (grade) {
        if (vignette != null) grade.uniforms.uVignette.value = vignette;
        if (sat != null) grade.uniforms.uSat.value = sat;
      }
      if (bloom && bloomStrength != null) bloom.strength = bloomStrength;
    },
    // 移轴强度：0 = 关；展览馆里关掉，农场里按画风默认
    setTilt(v = SG.tilt) { tiltAmount = v; },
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
