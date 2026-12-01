// 萌宠小农场画风模块（toon / flat / render / setSize 接口）
//   clay   ：软陶微缩手办（4.4 定稿，软件里用这个）—— 平滑圆润、哑光磨砂、柔和天鹅绒边光、移轴微距（上下柔焦）
//   lowpoly：低多边形 + 轻笔触（备用，开销更小）
// 所有纹理由 canvas 程序化生成，零外部图片。
import * as THREE from 'three';
import { EffectComposer } from 'three/addons/postprocessing/EffectComposer.js';
import { RenderPass } from 'three/addons/postprocessing/RenderPass.js';
import { UnrealBloomPass } from 'three/addons/postprocessing/UnrealBloomPass.js';
import { ShaderPass } from 'three/addons/postprocessing/ShaderPass.js';
import { OutputPass } from 'three/addons/postprocessing/OutputPass.js';

export const STYLES = ['clay', 'lowpoly'];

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
};

export function createPainterlyLook(renderer, { quality = 'high', style = 'clay', maxDpr = 0 } = {}) {
  const high = quality !== 'low';
  if (!STYLE_GRADE[style]) style = 'clay';
  const SG = STYLE_GRADE[style];
  const clay = style === 'clay';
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
  let renderPass = null;
  let bloom = null;
  let grade = null;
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
    for (const p of [tiltH, tiltV]) if (p) p.uniforms.uTexel.value.copy(tx);
    if (grade) grade.uniforms.uRes.value.set(size.w * renderer.getPixelRatio(), size.h * renderer.getPixelRatio());
  }

  return {
    renderer,
    style,
    lowPoly: !clay,
    clay,
    high,
    brush,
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
