// 萌宠花园岛 · 绘本画风（和「感谢花园」同一种观感）
// · 物体用三阶卡通明暗（MeshToonMaterial + 渐变贴图），颜色是粉彩，不做反光
// · 后期一遍：按深度的二阶差分找轮廓，描深褐色细线；纸张颗粒；昼夜调色
// · 抗锯齿：高画质时画面按 1.5 倍大小渲染，合成时 4 点采样缩小（轮廓线也一起被平滑）
// 和 kit.js 的 makeKit(look) 对接：提供 toon() / flat()，萌宠和作物的建模代码原样复用。
import * as THREE from 'three';

function rampTexture() {
  // 三阶明暗：背光 / 半光 / 受光。数值偏亮，画面保持粉彩，不发灰
  const data = new Uint8Array([150, 150, 150, 255, 205, 205, 205, 255, 255, 255, 255, 255]);
  const t = new THREE.DataTexture(data, 3, 1, THREE.RGBAFormat);
  t.minFilter = THREE.NearestFilter;
  t.magFilter = THREE.NearestFilter;
  t.generateMipmaps = false;
  t.needsUpdate = true;
  return t;
}

const COMPOSITE_VS = /* glsl */`
varying vec2 vUv;
void main() { vUv = uv; gl_Position = vec4(position.xy, 0.0, 1.0); }
`;

const COMPOSITE_FS = /* glsl */`
precision highp float;
uniform sampler2D tColor;
uniform sampler2D tDepth;
uniform vec2 uTexel;        // 一个渲染像素的 uv 大小
uniform float uRange;       // far - near（正交镜头：深度是线性的）
uniform float uLine;        // 轮廓线宽（渲染像素）
uniform float uThr;         // 轮廓阈值（世界单位）
uniform vec3 uInk;
uniform float uInkAlpha;
uniform vec3 uPaper;
uniform vec3 uTint;
uniform float uSat;
uniform float uTaps;        // 1 或 4
uniform float uGrain;
varying vec2 vUv;

float depthAt(vec2 uv) { return texture2D(tDepth, uv).x * uRange; }

float edgeAt(vec2 uv) {
  vec2 o = uTexel * uLine;
  float c = depthAt(uv);
  float l = depthAt(uv - vec2(o.x, 0.0));
  float r = depthAt(uv + vec2(o.x, 0.0));
  float d = depthAt(uv - vec2(0.0, o.y));
  float u = depthAt(uv + vec2(0.0, o.y));
  // 二阶差分：平面（地面、桌面）是 0，物体轮廓靠近镜头的一侧是正数
  float lap = max(l + r - 2.0 * c, d + u - 2.0 * c);
  return smoothstep(uThr, uThr * 2.2, lap);
}

vec3 sampleAt(vec2 uv, out float ink) {
  ink = edgeAt(uv);
  return texture2D(tColor, uv).rgb;
}

float hash(vec2 p) { vec3 p3 = fract(vec3(p.xyx) * 0.1031); p3 += dot(p3, p3.yzx + 33.33); return fract((p3.x + p3.y) * p3.z); }

vec3 toSRGB(vec3 c) {
  c = clamp(c, 0.0, 1.0);
  return mix(c * 12.92, 1.055 * pow(c, vec3(1.0 / 2.4)) - 0.055, step(vec3(0.0031308), c));
}

void main() {
  vec3 col;
  float ink;
  if (uTaps > 2.0) {
    vec2 q = uTexel * 0.5;
    float i0, i1, i2, i3;
    vec3 c0 = sampleAt(vUv + vec2(-q.x, -q.y), i0);
    vec3 c1 = sampleAt(vUv + vec2(q.x, -q.y), i1);
    vec3 c2 = sampleAt(vUv + vec2(-q.x, q.y), i2);
    vec3 c3 = sampleAt(vUv + vec2(q.x, q.y), i3);
    col = (c0 + c1 + c2 + c3) * 0.25;
    ink = (i0 + i1 + i2 + i3) * 0.25;
  } else {
    col = sampleAt(vUv, ink);
  }
  // 昼夜：灯和亮窗（很亮的颜色）不跟着变暗
  float lum = dot(col, vec3(0.299, 0.587, 0.114));
  col = mix(col * uTint, col, smoothstep(0.80, 0.97, lum) * 0.85);
  float g = dot(col, vec3(0.299, 0.587, 0.114));
  col = mix(vec3(g), col, uSat);
  col = mix(col, uInk * mix(vec3(1.0), uTint, 0.5), ink * uInkAlpha);
  vec3 s = toSRGB(col);
  // 纸张颗粒：固定在屏幕上，很淡
  float n = hash(floor(gl_FragCoord.xy)) - 0.5;
  s += n * uGrain;
  gl_FragColor = vec4(s, 1.0);
}
`;

export function createStorybookLook(renderer, { quality = 'high', maxDpr = 2 } = {}) {
  const high = quality !== 'low';
  const ramp = rampTexture();
  renderer.outputColorSpace = THREE.SRGBColorSpace;
  renderer.toneMapping = THREE.NoToneMapping;
  renderer.shadowMap.enabled = false;
  renderer.setClearColor(0xffffff, 1);
  const dpr = Math.min(window.devicePixelRatio || 1, maxDpr);
  renderer.setPixelRatio(dpr);
  let ss = quality === 'high' ? 1.5 : 1.0;

  function toon(hex, o = {}) {
    const m = new THREE.MeshToonMaterial({
      color: hex,
      gradientMap: ramp,
      transparent: !!o.transparent,
      opacity: o.opacity ?? 1,
      side: o.side ?? THREE.FrontSide,
    });
    if (o.emissive != null) {
      m.emissive = new THREE.Color(o.emissive);
      m.emissiveIntensity = Math.min(1.2, o.emissiveIntensity ?? 1);
    }
    if (o.transparent) m.depthWrite = (o.opacity ?? 1) > 0.9;
    m.userData.outlineParameters = { visible: false };
    return m;
  }

  function flat(hex, o = {}) {
    const m = new THREE.MeshBasicMaterial({ color: hex, ...o });
    m.userData.outlineParameters = { visible: false };
    return m;
  }

  // ---------------------------------------------------------------- 后期
  let rt = null;
  let size = { w: 1, h: 1 };
  const quadScene = new THREE.Scene();
  const quadCam = new THREE.OrthographicCamera(-1, 1, 1, -1, 0, 1);
  const mat = new THREE.ShaderMaterial({
    vertexShader: COMPOSITE_VS,
    fragmentShader: COMPOSITE_FS,
    depthTest: false,
    depthWrite: false,
    uniforms: {
      tColor: { value: null },
      tDepth: { value: null },
      uTexel: { value: new THREE.Vector2(1, 1) },
      uRange: { value: 600 },
      uLine: { value: 1.5 },
      uThr: { value: 0.08 },
      uInk: { value: new THREE.Color(0x3b2f27) },
      uInkAlpha: { value: 0.82 },
      uPaper: { value: new THREE.Color(0xffffff) },
      uTint: { value: new THREE.Vector3(1, 1, 1) },
      uSat: { value: 1.0 },
      uTaps: { value: high && ss > 1 ? 4 : 1 },
      uGrain: { value: high ? 0.018 : 0.0 },
    },
  });
  const quad = new THREE.Mesh(new THREE.PlaneGeometry(2, 2), mat);
  quad.frustumCulled = false;
  quadScene.add(quad);

  function makeTarget() {
    if (rt) { rt.dispose(); rt.depthTexture && rt.depthTexture.dispose(); }
    let w = Math.max(1, Math.round(size.w * dpr * ss));
    let h = Math.max(1, Math.round(size.h * dpr * ss));
    const cap = 5.2e6;                                   // 超大窗口时限制渲染像素，避免卡顿
    if (w * h > cap) { const k = Math.sqrt(cap / (w * h)); w = Math.round(w * k); h = Math.round(h * k); }
    const depth = new THREE.DepthTexture(w, h);
    depth.type = THREE.UnsignedIntType;
    rt = new THREE.WebGLRenderTarget(w, h, { depthBuffer: true, depthTexture: depth, samples: 0 });
    rt.texture.colorSpace = THREE.SRGBColorSpace;
    rt.texture.minFilter = THREE.LinearFilter;
    rt.texture.magFilter = THREE.LinearFilter;
    rt.texture.generateMipmaps = false;
    mat.uniforms.tColor.value = rt.texture;
    mat.uniforms.tDepth.value = depth;
    mat.uniforms.uTexel.value.set(1 / w, 1 / h);
    mat.uniforms.uLine.value = Math.max(1, (w / Math.max(1, size.w)) * 0.9);
  }

  const grade = { tint: new THREE.Vector3(1, 1, 1), sat: 1 };

  return {
    renderer,
    style: 'storybook',
    stylized: false,
    lowPoly: false,
    clay: false,
    high,
    variantTex: null,
    applyEnv() {},
    toon,
    flat,
    ramp,
    get scale() { return dpr * ss; },
    setSize(w, h) {
      size = { w, h };
      renderer.setSize(w, h, false);
      makeTarget();
    },
    setGrade({ tint, sat } = {}) {
      if (tint) grade.tint.set(tint[0], tint[1], tint[2]);
      if (sat != null) grade.sat = sat;
    },
    // camera：正交镜头；upp：每个 CSS 像素对应多少世界单位（决定轮廓阈值）
    render(scene, camera, upp = 0.05) {
      if (!rt) makeTarget();
      renderer.setRenderTarget(rt);
      renderer.clear();
      renderer.render(scene, camera);
      renderer.setRenderTarget(null);
      const u = mat.uniforms;
      u.uRange.value = camera.far - camera.near;
      const uppRT = upp * (size.w / Math.max(1, rt.width));
      u.uThr.value = Math.max(0.035, uppRT * u.uLine.value * 2.2);
      u.uTint.value.copy(grade.tint);
      u.uSat.value = grade.sat;
      renderer.render(quadScene, quadCam);
    },
  };
}
