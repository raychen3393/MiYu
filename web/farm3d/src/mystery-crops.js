// 萌宠小农场 4.5.4 · 8 种神秘专属植物 + 通用神秘植株（软陶微缩手办风）
// 性能约束：每种成熟植物 Draw Call ≤ 8、三角面 ≤ ~6,000；粒子一律 InstancedMesh；零真光源；所有 GLSL pow 底数 clamp ≥ 0。
import * as THREE from 'three';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';
import { CAM_DIR, TAU, hex, lerpHex, rand } from './kit.js';

export const MYSTERY_CROPS = [
  { id: 'marshmallow_shroom', name: '棉花糖蘑菇', ico: '🍬', rarity: 'rare',      body: 0xffa6c9, leaf: 0xffeef6, refLv: 12 },
  { id: 'bubble_lily',        name: '泡泡铃兰',   ico: '🫧', rarity: 'rare',      body: 0xf7fbff, leaf: 0x52c46b, refLv: 12 },
  { id: 'windchime_gourd',    name: '风铃葫芦',   ico: '🎐', rarity: 'epic',      body: 0xf5be4f, leaf: 0x55b85c, refLv: 20 },
  { id: 'catpaw_berry',       name: '猫爪莓',     ico: '🐾', rarity: 'epic',      body: 0xff7da8, leaf: 0x45b357, refLv: 20 },
  { id: 'hourglass_flower',   name: '时光沙漏花', ico: '⏳', rarity: 'legendary', body: 0xffbe55, leaf: 0x3b8f5c, refLv: 30 },
  { id: 'balloon_fruit',      name: '气球果',     ico: '🎈', rarity: 'legendary', body: 0xff7eb6, leaf: 0x48b860, refLv: 30 },
  { id: 'firework_cactus',    name: '烟花仙人掌', ico: '🎆', rarity: 'mythic',    body: 0x56c26e, leaf: 0xff5a6e, refLv: 38 },
  { id: 'moon_rabbit',        name: '月兔果',     ico: '🌙', rarity: 'mythic',    body: 0xffe89e, leaf: 0xdce6f5, refLv: 38 },
];

export const MYSTERY_CROP_BY_ID = Object.fromEntries(MYSTERY_CROPS.map((c) => [c.id, c]));
export const MYSTERY_RARITY_META = {
  rare:      { name: '稀有', color: '#339AF0', hex: 0x339af0 },
  epic:      { name: '史诗', color: '#9775FA', hex: 0x9775fa },
  legendary: { name: '传说', color: '#F59F00', hex: 0xf59f00 },
  mythic:    { name: '神话', color: '#FF6B9D', hex: 0xff6b9d },
};

// ---------------------------------------------------------------- 合批与顶点着色工具
const _m4 = new THREE.Matrix4();
const _q = new THREE.Quaternion();
const _e = new THREE.Euler();
const _vP = new THREE.Vector3();
const _vS = new THREE.Vector3();
const _cA = new THREE.Color();
const _cB = new THREE.Color();
const _cOut = new THREE.Color();

/**
 * 规范化单个几何体（转为非索引，确保 position/normal/uv/color 齐全）并写入矩阵变换与顶点色。
 * colorSpec 可以是：十六进制颜色 | { bot, top, y0, y1 } 竖向渐变 | (x, y, z, nx, ny, nz, outColor) => void
 */
function prepGeo(srcGeo, { pos = [0, 0, 0], rot = [0, 0, 0], scale = 1, color = 0xffffff, localColor = false } = {}) {
  const g = srcGeo.index ? srcGeo.toNonIndexed() : srcGeo.clone();
  if (!g.attributes.normal) g.computeVertexNormals();
  const posAttr = g.attributes.position;
  const count = posAttr.count;
  if (!g.attributes.uv) {
    const uv = new Float32Array(count * 2);
    for (let i = 0; i < count; i++) {
      uv[i * 2] = posAttr.getX(i) * 1.5 + 0.5;
      uv[i * 2 + 1] = posAttr.getY(i) * 1.5 + 0.5;
    }
    g.setAttribute('uv', new THREE.BufferAttribute(uv, 2));
  }
  // 清除多余属性保证 mergeGeometries 严格对齐
  for (const name of Object.keys(g.attributes)) {
    if (name !== 'position' && name !== 'normal' && name !== 'uv') g.deleteAttribute(name);
  }

  // 若需要局部坐标系着色，先计算顶点色再变换
  const paint = (arr) => {
    const pA = g.attributes.position;
    const nA = g.attributes.normal;
    if (typeof color === 'function') {
      for (let i = 0; i < count; i++) {
        _cOut.setHex(0xffffff);
        color(pA.getX(i), pA.getY(i), pA.getZ(i), nA.getX(i), nA.getY(i), nA.getZ(i), _cOut);
        arr[i * 3] = _cOut.r;
        arr[i * 3 + 1] = _cOut.g;
        arr[i * 3 + 2] = _cOut.b;
      }
    } else if (color && typeof color === 'object' && color.bot != null && color.top != null) {
      _cA.setHex(hex(color.bot));
      _cB.setHex(hex(color.top));
      const y0 = color.y0 ?? -0.2;
      const y1 = color.y1 ?? 0.2;
      const inv = 1 / Math.max(1e-4, y1 - y0);
      for (let i = 0; i < count; i++) {
        const u = Math.max(0, Math.min(1, (pA.getY(i) - y0) * inv));
        _cOut.copy(_cA).lerp(_cB, u);
        arr[i * 3] = _cOut.r;
        arr[i * 3 + 1] = _cOut.g;
        arr[i * 3 + 2] = _cOut.b;
      }
    } else {
      _cA.setHex(hex(color));
      for (let i = 0; i < count; i++) {
        arr[i * 3] = _cA.r;
        arr[i * 3 + 1] = _cA.g;
        arr[i * 3 + 2] = _cA.b;
      }
    }
  };

  const colArr = new Float32Array(count * 3);
  if (localColor) paint(colArr);

  _vP.set(pos[0], pos[1], pos[2]);
  _e.set(rot[0], rot[1], rot[2], 'XYZ');
  _q.setFromEuler(_e);
  if (typeof scale === 'number') _vS.setScalar(scale);
  else _vS.set(scale[0], scale[1], scale[2]);
  _m4.compose(_vP, _q, _vS);
  g.applyMatrix4(_m4);

  if (!localColor) paint(colArr);
  g.setAttribute('color', new THREE.BufferAttribute(colArr, 3));
  return g;
}

/** 将一批部件合批成 1 个 DrawCall 的顶点着色软陶网格 */
function mergeParts(parts, mat, { castShadow = true, receiveShadow = true, renderOrder = 0 } = {}) {
  const geos = parts.map((p) => prepGeo(p.geo, p));
  const merged = mergeGeometries(geos, false);
  for (const g of geos) g.dispose();
  const m = new THREE.Mesh(merged, mat);
  m.castShadow = castShadow;
  m.receiveShadow = receiveShadow;
  if (renderOrder) m.renderOrder = renderOrder;
  return m;
}

/** 获取共用的顶点色软陶材质（同画风下复用，支持哑光微磨砂 + 柔光绒边） */
function makeClayVC(K, opts = {}) {
  const m = K.toon(0xffffff, opts).clone();
  m.vertexColors = true;
  m.userData.outlineParameters = { visible: false };
  return m;
}

/** 构造一条沿点集的光滑软陶管（茎 / 藤 / 枝条） */
function tubeGeo(points, r = 0.018, segs = 16, rSegs = 7, taper = 0) {
  const curve = new THREE.CatmullRomCurve3(points.map((p) => (p.isVector3 ? p : new THREE.Vector3(p[0], p[1], p[2]))));
  const g = new THREE.TubeGeometry(curve, segs, r, rSegs, false);
  if (taper > 0) {
    const pos = g.attributes.position;
    const v = new THREE.Vector3();
    for (let i = 0; i <= segs; i++) {
      const u = i / segs;
      const c = curve.getPointAt(u);
      const k = 1 - u * taper;
      for (let j = 0; j <= rSegs; j++) {
        const idx = i * (rSegs + 1) + j;
        v.fromBufferAttribute(pos, idx).sub(c).multiplyScalar(k).add(c);
        pos.setXYZ(idx, v.x, v.y, v.z);
      }
    }
    g.computeVertexNormals();
  }
  return g;
}

/** 构造柔润锯齿草莓叶几何体（沿 +Z 水平舒展，自然微拱，绕 Y 旋转即可优雅放射展开） */
function makeSerratedLeafGeo(len = 0.24, wid = 0.14) {
  const shape = new THREE.Shape();
  shape.moveTo(0, 0);
  const teeth = 4;
  for (let i = 1; i <= teeth; i++) {
    const u = i / (teeth + 0.5);
    const w = Math.sin(u * Math.PI) * wid * 0.54;
    shape.lineTo(w * 1.12, u * len);
    shape.lineTo(w * 0.78, (u + 0.055) * len);
  }
  shape.lineTo(0, len);
  for (let i = teeth; i >= 1; i--) {
    const u = i / (teeth + 0.5);
    const w = Math.sin(u * Math.PI) * wid * 0.54;
    shape.lineTo(-w * 0.78, (u + 0.055) * len);
    shape.lineTo(-w * 1.12, u * len);
  }
  shape.closePath();
  const g = new THREE.ExtrudeGeometry(shape, {
    depth: 0.014,
    bevelEnabled: true,
    bevelThickness: 0.007,
    bevelSize: 0.006,
    bevelSegments: 1,
    steps: 1,
  });
  // 将 XY 平面叶片平放到 XZ 平面（叶尖朝 +Z，叶面朝 +Y），再施加软陶微拱弧度
  g.rotateX(Math.PI / 2);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i);
    const y = p.getY(i);
    const z = p.getZ(i);
    const u = Math.max(0, Math.min(1, z / len));
    const archY = Math.sin(u * Math.PI * 0.9) * len * 0.16 - u * u * len * 0.08 + (x * x) * 0.35;
    p.setY(i, y + archY);
  }
  g.computeVertexNormals();
  return g;
}

/** 构造软陶宽叶几何体（沿 +Z 水平放射舒展，可调向上弧拱，用于铃兰 / 沙漏花 / 气球果 / 神秘幼苗） */
function makeBroadLeafGeo(len = 0.30, wid = 0.13, arch = 0.07) {
  const shape = new THREE.Shape();
  shape.moveTo(0, 0);
  shape.bezierCurveTo(wid * 0.78, len * 0.24, wid * 0.68, len * 0.72, 0, len);
  shape.bezierCurveTo(-wid * 0.68, len * 0.72, -wid * 0.78, len * 0.24, 0, 0);
  const g = new THREE.ExtrudeGeometry(shape, {
    depth: 0.012,
    bevelEnabled: true,
    bevelThickness: 0.006,
    bevelSize: 0.005,
    bevelSegments: 1,
    steps: 1,
  });
  // 平放到 XZ 平面（叶尖朝 +Z，叶面朝 +Y）
  g.rotateX(Math.PI / 2);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i);
    const y = p.getY(i);
    const z = p.getZ(i);
    const u = Math.max(0, Math.min(1, z / len));
    const archY = Math.sin(u * Math.PI * 0.88) * arch - u * u * arch * 0.35 + Math.abs(x) * 0.14;
    p.setY(i, y + archY);
  }
  g.computeVertexNormals();
  return g;
}

/** 将局部几何体按先绕 X 抬升、再绕 Y 朝向的顺序变换（供平放 +Z 叶片放射排布，永不打结！） */
function placeLeafPart(geo, { pos = [0, 0, 0], yaw = 0, pitch = -0.35, roll = 0, scale = 1, color = 0x52c464, localColor = false } = {}) {
  const g = prepGeo(geo, { pos: [0, 0, 0], rot: [0, 0, 0], scale, color, localColor });
  const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch, yaw, roll, 'YXZ'));
  const m = new THREE.Matrix4().compose(new THREE.Vector3(...pos), q, new THREE.Vector3(1, 1, 1));
  g.applyMatrix4(m);
  return g;
}

/** 构造小音符几何体（风铃葫芦粒子用） */
function makeNoteGeo() {
  const parts = [
    { geo: new THREE.SphereGeometry(0.032, 8, 6), pos: [-0.018, 0, 0], scale: [1.15, 0.85, 0.6], rot: [0, 0, 0.35], color: 0xffffff },
    { geo: new THREE.CylinderGeometry(0.007, 0.007, 0.095, 6), pos: [0.008, 0.048, 0], color: 0xffffff },
    { geo: new THREE.BoxGeometry(0.044, 0.018, 0.012), pos: [0.026, 0.085, 0], rot: [0, 0, -0.35], color: 0xffffff },
  ];
  const geos = parts.map((p) => prepGeo(p.geo, p));
  const merged = mergeGeometries(geos, false);
  for (const g of geos) g.dispose();
  for (const p of parts) p.geo.dispose();
  return merged;
}

/** 构造铃兰卷边钟形铃铛 LatheGeometry */
function makeBellGeo(r = 0.058, h = 0.088) {
  const pts = [
    new THREE.Vector2(0.001, h),
    new THREE.Vector2(r * 0.45, h * 0.96),
    new THREE.Vector2(r * 0.78, h * 0.76),
    new THREE.Vector2(r * 0.86, h * 0.44),
    new THREE.Vector2(r * 0.96, h * 0.16),
    new THREE.Vector2(r * 1.15, h * 0.04),   // 微微外卷花边
    new THREE.Vector2(r * 1.06, -h * 0.01),
    new THREE.Vector2(r * 0.86, h * 0.06),   // 内壁厚度
    new THREE.Vector2(r * 0.72, h * 0.45),
    new THREE.Vector2(0.001, h * 0.82),
  ];
  return new THREE.LatheGeometry(pts, 14);
}

/** 构造收腰软陶葫芦 LatheGeometry */
function makeGourdGeo(scale = 1) {
  const pts = [
    new THREE.Vector2(0.001, -0.11 * scale),
    new THREE.Vector2(0.045 * scale, -0.105 * scale),
    new THREE.Vector2(0.082 * scale, -0.072 * scale),
    new THREE.Vector2(0.088 * scale, -0.025 * scale),  // 饱满下腹
    new THREE.Vector2(0.064 * scale, 0.022 * scale),
    new THREE.Vector2(0.036 * scale, 0.052 * scale),   // 清晰收紧腰身
    new THREE.Vector2(0.056 * scale, 0.088 * scale),   // 圆俏上球
    new THREE.Vector2(0.052 * scale, 0.125 * scale),
    new THREE.Vector2(0.024 * scale, 0.148 * scale),
    new THREE.Vector2(0.001, 0.155 * scale),
  ];
  return new THREE.LatheGeometry(pts, 12);
}

/** 构造玻璃沙漏双球收腰内胆 LatheGeometry */
function makeHourglassBulbGeo(h = 0.25, r = 0.082) {
  const pts = [];
  const N = 16;
  for (let i = 0; i <= N; i++) {
    const u = i / N;
    const y = (u - 0.5) * h;
    const t = Math.abs(u - 0.5) * 2; // 0 at waist, 1 at ends
    // 细腰收紧到 0.14*r，上下圆润鼓出
    const rad = t < 0.08
      ? r * 0.14
      : r * (0.14 + 0.86 * Math.pow(Math.sin(Math.min(1, (t - 0.05) / 0.95) * Math.PI * 0.88), 0.72));
    pts.push(new THREE.Vector2(Math.max(0.006, rad), y));
  }
  return new THREE.LatheGeometry(pts, 18);
}

/** 构造圆润光泽气球果 + 底部打结 LatheGeometry */
function makeBalloonGeo(r = 0.095) {
  const pts = [
    new THREE.Vector2(0.001, -r * 1.38),
    new THREE.Vector2(r * 0.22, -r * 1.34),  // 底部俏皮小打结喇叭口
    new THREE.Vector2(r * 0.12, -r * 1.16),  // 结颈
    new THREE.Vector2(r * 0.34, -r * 0.92),
    new THREE.Vector2(r * 0.74, -r * 0.55),
    new THREE.Vector2(r * 0.98, -r * 0.05),
    new THREE.Vector2(r * 1.02, r * 0.42),
    new THREE.Vector2(r * 0.84, r * 0.84),
    new THREE.Vector2(r * 0.44, r * 1.08),
    new THREE.Vector2(0.001, r * 1.15),
  ];
  return new THREE.LatheGeometry(pts, 24);
}

/** 构造带 12 道软陶竖棱的圆润仙人掌球体 */
function makeRibbedCactusGeo(r = 0.16, ribs = 12, depth = 0.12) {
  const g = new THREE.SphereGeometry(r, 24, 14);
  const p = g.attributes.position;
  for (let i = 0; i < p.count; i++) {
    const x = p.getX(i);
    const y = p.getY(i);
    const z = p.getZ(i);
    const ang = Math.atan2(z, x);
    const horiz = Math.hypot(x, z);
    const poleFade = Math.min(1, horiz / (r * 0.55));
    const rib = 1 + Math.cos(ang * ribs) * depth * poleFade;
    p.setXYZ(i, x * rib, y * 1.08, z * rib);
  }
  g.computeVertexNormals();
  return g;
}

/** 构造厚实圆润月牙（或接近满月的盈月）几何体 */
function makeMoonFruitGeo(r = 0.11, fullness = 0.35) {
  // fullness: 0.35 = 弯月牙，0.95 = 接近满月（巨型月兔果）
  if (fullness >= 0.85) {
    const g = new THREE.SphereGeometry(r * 1.05, 16, 12);
    g.scale(1, 1, 0.82);
    return g;
  }
  const shape = new THREE.Shape();
  const outerN = 14;
  const innerN = 10;
  const a0 = -Math.PI * 0.66;
  const a1 = Math.PI * 0.66;
  for (let i = 0; i <= outerN; i++) {
    const a = a0 + (a1 - a0) * (i / outerN);
    const x = Math.cos(a) * r;
    const y = Math.sin(a) * r;
    if (i === 0) shape.moveTo(x, y); else shape.lineTo(x, y);
  }
  const shift = r * (0.34 + fullness * 0.18);
  for (let i = innerN; i >= 0; i--) {
    const a = a0 + (a1 - a0) * (i / innerN);
    const x = Math.cos(a) * (r * 0.78) + shift;
    const y = Math.sin(a) * (r * 0.85);
    shape.lineTo(x, y);
  }
  shape.closePath();
  const g = new THREE.ExtrudeGeometry(shape, {
    depth: r * 0.32,
    bevelEnabled: true,
    bevelThickness: r * 0.15,
    bevelSize: r * 0.11,
    bevelSegments: 2,
    steps: 1,
  });
  g.center();
  return g;
}

/** 轻量圆角星形叶几何体（仅 bevelSegments=1，12 片叶也只占 ~1,300 三角面） */
function makeStarLeafGeo(ro = 0.052, ri = 0.024, depth = 0.012) {
  const shape = new THREE.Shape();
  for (let i = 0; i < 10; i++) {
    const a = Math.PI / 2 + (i * Math.PI) / 5;
    const r = i % 2 === 0 ? ro : ri;
    const x = Math.cos(a) * r;
    const y = Math.sin(a) * r;
    if (i === 0) shape.moveTo(x, y); else shape.lineTo(x, y);
  }
  shape.closePath();
  const g = new THREE.ExtrudeGeometry(shape, {
    depth, bevelEnabled: true, bevelThickness: depth * 0.3, bevelSize: ro * 0.08, bevelSegments: 1, steps: 1,
  });
  g.center();
  return g;
}

// ---------------------------------------------------------------- 虹彩肥皂泡 Shader（所有 pow 底数严格 clamp ≥ 0）
const BUBBLE_VS = `
  varying vec3 vNormal;
  varying vec3 vViewDir;
  varying vec3 vLocal;
  void main() {
    vLocal = position;
    vec4 wp = modelMatrix * instanceMatrix * vec4(position, 1.0);
    vec3 worldN = normalize(mat3(modelMatrix) * mat3(instanceMatrix) * normal);
    vNormal = worldN;
    vViewDir = normalize(cameraPosition - wp.xyz);
    gl_Position = projectionMatrix * viewMatrix * wp;
  }`;

const BUBBLE_FS = `
  uniform float uTime;
  uniform float uNight;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  varying vec3 vLocal;
  vec3 irid(float t) {
    return 0.56 + 0.44 * cos(6.28318 * (vec3(0.0, 0.33, 0.67) + t));
  }
  void main() {
    float ndv = clamp(abs(dot(normalize(vNormal), normalize(vViewDir))), 0.0, 1.0);
    float fres = pow(clamp(1.0 - ndv, 0.0, 1.0), 1.85);
    float swirl = vLocal.y * 4.2 + vLocal.x * 2.8 + uTime * 0.85 + fres * 1.8;
    vec3 rainbow = irid(swirl);
    vec3 col = mix(mix(vec3(0.86, 0.96, 1.0), rainbow, 0.42), rainbow * 1.18, fres * 0.88);
    // 软高光点
    float spec = pow(clamp(dot(normalize(vNormal), normalize(vec3(0.42, 0.84, 0.44))), 0.0, 1.0), 16.0);
    col += vec3(1.0) * spec * 0.9;
    // 夜间带柔和微光
    col *= (1.0 + uNight * 0.75);
    float alpha = clamp(0.32 + fres * 0.58 + spec * 0.35 + uNight * 0.12, 0.0, 0.94);
    gl_FragColor = vec4(col, alpha);
  }`;

// 时光沙漏翻转金色光环 Shader（安全 clamp）
const RING_WAVE_VS = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`;
const RING_WAVE_FS = `
  uniform vec3 uColor;
  uniform float uAlpha;
  varying vec2 vUv;
  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    float ring = smoothstep(0.55, 0.82, r) * smoothstep(1.0, 0.86, r);
    float inner = smoothstep(0.35, 0.78, r) * (1.0 - smoothstep(0.78, 0.96, r)) * 0.35;
    float a = clamp((ring + inner) * uAlpha, 0.0, 1.0);
    gl_FragColor = vec4(uColor, a);
  }`;

// =========================================================================
// 0. 通用「🎁 神秘植株」（成熟前在地里统一显示，不泄露作物与品质）
// =========================================================================
export function buildMysteryHidden(K, { stage = 1 } = {}) {
  const root = new THREE.Group();
  root.userData.kind = 'mystery_hidden';
  const sway = new THREE.Group();
  root.add(sway);
  root.userData.sway = sway;
  root.userData.billboards = [];

  const clayM = makeClayVC(K);
  const glowM = K.toon(0xffe066, { emissive: 0xffd43b, emissiveIntensity: 0.45, noBrush: true }).clone();

  const parts = [];
  const boxS = stage <= 0 ? 0.72 : stage === 1 ? 0.9 : 1.02;
  const bh = 0.14 * boxS;
  const bw = 0.19 * boxS;
  // 淡薰衣草礼盒本体 + 奶金丝带交叉
  parts.push({ geo: K.box(bw, bh, bw, 0.025), pos: [0, bh / 2, 0], color: { bot: 0x9b82f3, top: 0xc2b0ff, y0: -bh / 2, y1: bh / 2 }, localColor: true });
  parts.push({ geo: K.box(bw + 0.014, bh + 0.008, 0.036 * boxS, 0.008), pos: [0, bh / 2, 0], color: 0xffd86b });
  parts.push({ geo: K.box(0.036 * boxS, bh + 0.008, bw + 0.014, 0.008), pos: [0, bh / 2, 0], color: 0xffd86b });
  // 盒盖（幼苗/成长中略微掀起）
  const lidY = stage <= 0 ? bh + 0.018 : bh + 0.026;
  const lidTilt = stage <= 0 ? 0 : stage === 1 ? -0.22 : -0.34;
  parts.push({ geo: K.box(bw + 0.024, 0.042 * boxS, bw + 0.024, 0.012), pos: [0, lidY, stage <= 0 ? 0 : -0.025], rot: [lidTilt, 0, 0], color: 0xb197fc });
  // 蝴蝶结双环
  for (const s of [-1, 1]) {
    parts.push({ geo: K.sph(0.036 * boxS, 10, 8), pos: [s * 0.038 * boxS, lidY + 0.032, stage <= 0 ? 0 : -0.025], scale: [1.3, 0.72, 0.85], rot: [lidTilt, 0, s * 0.35], color: 0xffe066 });
  }
  const boxMesh = mergeParts(parts, clayM);
  sway.add(boxMesh);

  // 从礼盒中探出的软陶嫩芽（stage 1/2 越大越有生机）
  const sproutG = new THREE.Group();
  sproutG.position.set(0, bh + 0.01, 0.01);
  if (stage >= 1) {
    const stemH = stage === 1 ? 0.14 : 0.24;
    const spGeos = [
      prepGeo(K.cyl(0.014, 0.02, stemH, 8), { pos: [0, stemH / 2, 0], color: 0x69db7c }),
    ];
    const leafGeo = makeBroadLeafGeo(stage === 1 ? 0.13 : 0.18, stage === 1 ? 0.075 : 0.10, 0.032);
    const spCol = (_x, _y, z, _nx, _ny, _nz, out) => {
      _cA.setHex(0x40c057); _cB.setHex(0xa9f0b8);
      out.copy(_cA).lerp(_cB, Math.max(0, Math.min(1, z / 0.18)));
    };
    spGeos.push(placeLeafPart(leafGeo, { pos: [0, stemH * 0.72, 0], yaw: 1.45, pitch: -0.45, color: spCol, localColor: true }));
    spGeos.push(placeLeafPart(leafGeo, { pos: [0, stemH * 0.70, 0], yaw: -1.45, pitch: -0.45, color: spCol, localColor: true }));
    if (stage >= 2) {
      spGeos.push(placeLeafPart(leafGeo, { pos: [0, stemH * 0.45, 0], yaw: 0.0, pitch: -0.25, scale: 0.76, color: 0x51cf66 }));
    }
    const mergedSp = mergeGeometries(spGeos, false);
    for (const g of spGeos) g.dispose();
    leafGeo.dispose();
    const spMesh = new THREE.Mesh(mergedSp, clayM);
    spMesh.castShadow = true;
    spMesh.receiveShadow = true;
    sproutG.add(spMesh);
    // 顶部神秘发光小花苞
    const bud = K.mesh(K.sph(stage === 1 ? 0.038 : 0.056, 12, 10), glowM, 0, stemH + 0.035, 0, { s: [1, 1.18, 1] });
    sproutG.add(bud);
    sway.add(sproutG);
  }

  // 4 颗绕行小星粒（InstancedMesh）
  const moteMat = new THREE.MeshBasicMaterial({ color: 0xfff0a6 });
  const motes = new THREE.InstancedMesh(K.octa(0.02), moteMat, 5);
  motes.frustumCulled = false;
  root.add(motes);
  const dummy = new THREE.Object3D();

  root.userData.customAnim = (t, seed, camera, night = 0) => {
    glowM.emissiveIntensity = 0.45 + night * 1.1 + 0.18 * Math.sin(t * 2.8 + seed);
    if (stage >= 1) {
      const bob = Math.sin(t * 2.4 + seed) * 0.04;
      sproutG.scale.set(1 - bob * 0.5, 1 + bob, 1 - bob * 0.5);
    }
    const baseH = stage <= 0 ? 0.22 : stage === 1 ? 0.34 : 0.48;
    for (let i = 0; i < 5; i++) {
      const a = t * 0.9 + (i / 5) * TAU + seed;
      const rr = 0.16 + Math.sin(t * 1.6 + i) * 0.03;
      dummy.position.set(Math.cos(a) * rr, baseH + Math.sin(t * 2.1 + i * 1.7) * 0.06, Math.sin(a) * rr);
      dummy.rotation.set(t + i, t * 1.4, 0);
      dummy.scale.setScalar(0.65 + 0.45 * Math.sin(t * 3 + i * 2));
      dummy.updateMatrix();
      motes.setMatrixAt(i, dummy.matrix);
    }
    motes.instanceMatrix.needsUpdate = true;
  };
  return root;
}

// =========================================================================
// 1. 🍬 棉花糖蘑菇（稀有）
// =========================================================================
function buildMarshmallowShroom(ctx) {
  const { K, stage, giant, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const baseParts = [];

  // 柔软草垫小土环
  baseParts.push({ geo: K.sph(0.24, 10, 6), pos: [0, 0.015, 0], scale: [1.05, 0.22, 1.05], color: 0x73c46c });

  if (stage === 1) {
    // 幼苗：胖墩奶白小菇胚 + 淡粉小圆顶 + 1 颗超迷你菇芽
    baseParts.push({ geo: K.cyl(0.048, 0.064, 0.13, 12), pos: [0, 0.075, 0], color: 0xfff8ef });
    baseParts.push({ geo: K.sph(0.088, 14, 10), pos: [0, 0.15, 0], scale: [1.1, 0.85, 1.1], color: { bot: 0xfff5fa, top: 0xffb3d1, y0: -0.04, y1: 0.08 }, localColor: true });
    baseParts.push({ geo: K.cyl(0.02, 0.026, 0.06, 8), pos: [0.11, 0.035, 0.05], rot: [0, 0, -0.22], color: 0xfff8ef });
    baseParts.push({ geo: K.sph(0.036, 10, 8), pos: [0.12, 0.075, 0.05], color: 0xffc6de });
    sway.add(mergeParts(baseParts, clayM));
    ctx.customAnim = (t, seed) => {
      const b = Math.sin(t * 2.2 + seed) * 0.035;
      sway.scale.set(1 - b * 0.5, 1 + b, 1 - b * 0.5);
    };
    return;
  }

  // 阶段 2（成长中）或 阶段 3（成熟）
  const mature = stage >= 3;
  const sc = mature ? 1.0 : 0.76;

  // 奶白软陶收腰菌柄（LatheGeometry）
  const stemPts = [
    new THREE.Vector2(0.001, 0),
    new THREE.Vector2(0.085 * sc, 0.006),
    new THREE.Vector2(0.076 * sc, 0.065 * sc),
    new THREE.Vector2(0.062 * sc, 0.145 * sc),
    new THREE.Vector2(0.070 * sc, 0.235 * sc),
    new THREE.Vector2(0.001, 0.255 * sc),
  ];
  const stemGeo = new THREE.LatheGeometry(stemPts, 12);
  baseParts.push({ geo: stemGeo, pos: [0, 0.01, 0], color: { bot: 0xf7ead8, top: 0xfffaf2, y0: 0, y1: 0.25 * sc }, localColor: true });

  // 菌柄腰间糖丝小缎带 + 蝴蝶结 + 两条俏皮飘带尾
  const ribY = 0.135 * sc;
  baseParts.push({ geo: K.tor(0.068 * sc, 0.015 * sc, 12), pos: [0, ribY, 0], rot: [Math.PI / 2, 0, 0], color: 0x8be0d4 });
  const frontA = Math.atan2(CAM_DIR.x, CAM_DIR.z);
  const bx = Math.sin(frontA) * 0.078 * sc;
  const bz = Math.cos(frontA) * 0.078 * sc;
  const tx = Math.cos(frontA), tz = -Math.sin(frontA);
  baseParts.push({ geo: K.sph(0.022 * sc, 10, 8), pos: [bx, ribY, bz], color: 0x6fd4c7 });
  for (const s of [-1, 1]) {
    baseParts.push({
      geo: K.sph(0.032 * sc, 10, 8),
      pos: [bx + tx * s * 0.034 * sc, ribY + 0.006, bz + tz * s * 0.034 * sc],
      rot: [0, frontA, s * 0.28],
      scale: [1.32, 0.78, 0.62],
      color: 0x99ebe0,
    });
    baseParts.push({
      geo: K.caps(0.011 * sc, 0.045 * sc, 6),
      pos: [bx + tx * s * 0.022 * sc, ribY - 0.036 * sc, bz + tz * s * 0.022 * sc],
      rot: [0.18, frontA, -s * 0.28],
      color: 0x7fd8cc,
    });
  }

  // 旁边的小蘑菇宝宝（阶段 2 长 1 颗，成熟长 2 颗）
  const babies = mature
    ? [[-0.175, 0.06, 0.125, 0.062, 0.16], [0.175, 0.095, 0.10, 0.052, -0.22]]
    : [[0.15, 0.06, 0.095, 0.048, -0.18]];
  for (const [x, z, h, r, tilt] of babies) {
    baseParts.push({ geo: K.cyl(r * 0.42, r * 0.56, h, 10), pos: [x, h / 2 + 0.01, z], rot: [0, 0, tilt], color: 0xfff8ef });
    const topX = x - Math.sin(tilt) * h * 0.55;
    const topY = h + 0.015;
    baseParts.push({
      geo: K.sph(r, 12, 10),
      pos: [topX, topY, z],
      scale: [1.15, 0.78, 1.15],
      color: { bot: 0xfff4f9, top: 0xffa8cb, y0: -r * 0.5, y1: r * 0.75 },
      localColor: true,
    });
    for (let k = 0; k < 4; k++) {
      const a = (k / 4) * TAU + 0.4;
      baseParts.push({
        geo: K.sph(r * 0.56, 8, 6),
        pos: [topX + Math.cos(a) * r * 0.62, topY - r * 0.08, z + Math.sin(a) * r * 0.62],
        color: 0xffe4f0,
      });
    }
  }
  const baseMesh = mergeParts(baseParts, clayM);
  stemGeo.dispose();
  sway.add(baseMesh);

  // ---- 可呼吸 Q 弹起伏的云朵蓬松伞盖（单独合批 1 个 DrawCall）
  const capGroup = new THREE.Group();
  capGroup.position.set(0, 0.245 * sc, 0);
  sway.add(capGroup);

  const capParts = [];
  const capR = 0.165 * sc;
  // 中心大圆顶 + 围绕一圈 7 个蓬松棉花糖云团
  const capGrad = (x, y, z, _nx, _ny, _nz, out) => {
    const h = Math.max(0, Math.min(1, (y + 0.02) / (0.20 * sc)));
    const radial = Math.min(1, Math.hypot(x, z) / (0.24 * sc));
    const mixPink = Math.max(0, Math.min(1, h * 0.85 + (1 - radial) * 0.35));
    _cA.setHex(0xfff7fb); // 边缘奶油白
    _cB.setHex(0xff8fbd); // 顶部梦幻棉花糖粉
    out.copy(_cA).lerp(_cB, mixPink);
  };
  capParts.push({ geo: K.sph(capR, 14, 10), pos: [0, 0.075 * sc, 0], scale: [1.12, 0.82, 1.12], color: capGrad });
  const puffs = mature ? 7 : 5;
  for (let i = 0; i < puffs; i++) {
    const a = (i / puffs) * TAU + 0.2;
    const pr = (0.092 + (i % 2) * 0.015) * sc;
    const dist = 0.128 * sc;
    capParts.push({
      geo: K.sph(pr, 10, 8),
      pos: [Math.cos(a) * dist, (0.032 + (i % 2) * 0.014) * sc, Math.sin(a) * dist],
      scale: [1.08, 0.84, 1.08],
      color: capGrad,
    });
  }
  // 顶部再叠 3 个软软云朵小包，增加手办雕塑感
  for (let i = 0; i < 3; i++) {
    const a = (i / 3) * TAU + 0.8;
    capParts.push({
      geo: K.sph(0.078 * sc, 10, 8),
      pos: [Math.cos(a) * 0.068 * sc, 0.125 * sc, Math.sin(a) * 0.068 * sc],
      scale: [1.05, 0.78, 1.05],
      color: capGrad,
    });
  }
  // 表面细小糖霜颗粒（均匀分布在整个粉白蓬松伞盖，0 额外 DrawCall！）
  const sugarCols = [0xffffff, 0xfff3bf, 0xffd6e8, 0xd0f4ff];
  const nSugar = mature ? 24 : 10;
  for (let i = 0; i < nSugar; i++) {
    const a = (i / nSugar) * TAU * 3.1 + rand(i * 3.7) * 0.45;
    const hU = 0.22 + (i / nSugar) * 0.72;
    const rr = (0.195 * Math.cos((hU - 0.1) * 1.12)) * sc;
    capParts.push({
      geo: K.sph(0.0082 * sc, 5, 4),
      pos: [Math.cos(a) * rr, (0.045 + Math.sin(hU * 1.38) * 0.155) * sc, Math.sin(a) * rr],
      color: sugarCols[i % sugarCols.length],
    });
  }
  const capClayM = makeClayVC(K, { emissive: 0xffb3d4, emissiveIntensity: 0.02 });
  const capMesh = mergeParts(capParts, capClayM);
  capMesh.userData.body = true;
  capGroup.add(capMesh);

  // ---- 伞下浅粉色发光菌褶（1 DrawCall，夜晚内侧淡粉色柔光从伞底透出；用轻量 BoxGeometry 控制面数）
  const gillMat = K.toon(0xffc6df, { emissive: 0xff80bc, emissiveIntensity: 0.15, noBrush: true }).clone();
  const gillSlatGeo = new THREE.BoxGeometry(0.009 * sc, 0.02 * sc, 0.16 * sc);
  const gillParts = [
    { geo: K.cyl(0.195 * sc, 0.165 * sc, 0.032 * sc, 14), pos: [0, -0.012, 0], color: 0xffffff },
    { geo: K.tor(0.168 * sc, 0.018 * sc, 14), pos: [0, -0.022 * sc, 0], rot: [Math.PI / 2, 0, 0], color: 0xffffff },
  ];
  for (let i = 0; i < 12; i++) {
    const a = (i / 12) * TAU;
    gillParts.push({
      geo: gillSlatGeo,
      pos: [Math.cos(a) * 0.095 * sc, -0.022 * sc, Math.sin(a) * 0.095 * sc],
      rot: [0, -a + Math.PI / 2, 0],
      color: 0xffffff,
    });
  }
  const gillMesh = mergeParts(gillParts, gillMat, { castShadow: false });
  gillSlatGeo.dispose();
  capGroup.add(gillMesh);

  // ---- 偶尔飘落的小糖粒（InstancedMesh，1 DrawCall）
  let sugars = null;
  const NS = mature ? 8 : 0;
  if (NS > 0) {
    const sMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    sugars = new THREE.InstancedMesh(K.sph(0.012, 6, 5), sMat, NS);
    sugars.frustumCulled = false;
    const scCol = new THREE.Color();
    for (let i = 0; i < NS; i++) {
      scCol.setHex(sugarCols[i % sugarCols.length]);
      sugars.setColorAt(i, scCol);
    }
    if (sugars.instanceColor) sugars.instanceColor.needsUpdate = true;
    root.add(sugars);
  }

  // 夜间内侧淡粉柔光晕（克制柔亮，不发灰）
  const halo = K.halo(0xffa6d0, 0.64 * sc, 0.02);
  halo.position.set(0, 0.21 * sc, 0.04);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    // 棉花糖 Q 弹呼吸起伏
    const br = Math.sin(t * 2.3 + seed);
    const sx = 1 - br * 0.055;
    const sy = 1 + br * 0.075;
    capGroup.scale.set(sx, sy, sx);
    capGroup.position.y = 0.245 * sc + br * 0.008;

    capClayM.emissiveIntensity = 0.02 + night * 0.22;
    gillMat.emissiveIntensity = 0.14 + night * 1.65 + Math.max(0, br) * 0.18 * night;
    halo.material.opacity = 0.02 + night * 0.28;

    if (sugars) {
      for (let i = 0; i < NS; i++) {
        const cyc = (t * 0.26 + i / NS + seed * 0.13) % 1;
        // 只有前 55% 处于飘落阶段，形成「偶尔掉下一颗」的自然节奏
        const falling = cyc < 0.55;
        const u = Math.min(1, cyc / 0.55);
        const a = i * 2.35 + seed;
        const r0 = (0.14 + (i % 3) * 0.035) * sc;
        const scale = falling ? Math.sin(u * Math.PI) * 1.1 : 0.0001;
        dummy.position.set(
          Math.cos(a) * r0 + Math.sin(t * 2 + i) * 0.025 * u,
          0.26 * sc - u * 0.24 * sc,
          Math.sin(a) * r0 + Math.cos(t * 1.8 + i) * 0.025 * u,
        );
        dummy.scale.setScalar(Math.max(0.0001, scale));
        dummy.rotation.set(t * 2 + i, t + i, 0);
        dummy.updateMatrix();
        sugars.setMatrixAt(i, dummy.matrix);
      }
      sugars.instanceMatrix.needsUpdate = true;
    }
  };
}

// =========================================================================
// 2. 🫧 泡泡铃兰（稀有）
// =========================================================================
function buildBubbleLily(ctx) {
  const { K, stage, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const baseParts = [];
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.62 : stage === 2 ? 0.84 : 1.0;

  // 底部两片优雅宽叶（左右向斜上方舒展环抱，绝不遮挡 6 朵白铃铛！）
  const leafGeo = makeBroadLeafGeo(0.32 * sc, 0.145 * sc, 0.068 * sc);
  const leafColor = (x, _y, z, _nx, _ny, _nz, out) => {
    const u = Math.max(0, Math.min(1, z / (0.32 * sc)));
    _cA.setHex(0x2f9447);
    _cB.setHex(0x74de82);
    out.copy(_cA).lerp(_cB, u * 0.85 + Math.min(0.15, Math.abs(x) * 1.5));
  };
  const baseGeos = [
    placeLeafPart(leafGeo, { pos: [-0.03, 0.015, -0.02], yaw: -1.72, pitch: -0.78, color: leafColor, localColor: true }),
    placeLeafPart(leafGeo, { pos: [0.03, 0.015, -0.03], yaw: 1.85, pitch: -0.68, color: leafColor, localColor: true }),
  ];
  if (mature) {
    baseGeos.push(placeLeafPart(leafGeo, { pos: [0.0, 0.015, -0.06], yaw: 3.05, pitch: -0.92, scale: 0.82, color: leafColor, localColor: true }));
  }

  // 一根优雅弯成弧形的翠绿花茎
  const stemPts = [
    [0.0, 0.01, -0.02],
    [-0.08 * sc, 0.19 * sc, -0.01],
    [-0.04 * sc, 0.38 * sc, 0.02 * sc],
    [0.08 * sc, 0.49 * sc, 0.05 * sc],
    [0.21 * sc, 0.46 * sc, 0.07 * sc],
    [0.28 * sc, 0.37 * sc, 0.08 * sc],
  ];
  const stemCurve = new THREE.CatmullRomCurve3(stemPts.map((p) => new THREE.Vector3(...p)));
  const stemGeo = tubeGeo(stemPts, 0.015 * sc, 20, 8, 0.45);
  baseGeos.push(prepGeo(stemGeo, { color: 0x4bc462 }));

  // 铃铛挂载点（幼苗 2 苞，成长中 4 朵，成熟 6 朵）
  const bellUs = stage === 1 ? [0.68, 0.92] : stage === 2 ? [0.46, 0.62, 0.78, 0.94] : [0.34, 0.46, 0.58, 0.70, 0.82, 0.95];
  const bellAnchors = [];
  bellUs.forEach((u, idx) => {
    const pt = stemCurve.getPointAt(u);
    const side = (idx % 2 === 0 ? 1 : -1) * 0.038 * sc;
    const tip = new THREE.Vector3(pt.x + side * 0.45, pt.y - 0.032 * sc, pt.z + 0.048 * sc + (idx % 2) * 0.015);
    const pedGeo = tubeGeo([pt, pt.clone().lerp(tip, 0.5).add(new THREE.Vector3(0, 0.018, 0)), tip], 0.006 * sc, 6, 5, 0.2);
    baseGeos.push(prepGeo(pedGeo, { color: 0x62d474 }));
    pedGeo.dispose();
    bellAnchors.push({ pos: tip, idx, r: (0.056 - idx * 0.0025) * sc });
  });
  const baseMerged = mergeGeometries(baseGeos, false);
  for (const g of baseGeos) g.dispose();
  leafGeo.dispose();
  stemGeo.dispose();
  const baseMesh = new THREE.Mesh(baseMerged, clayM);
  baseMesh.castShadow = true;
  baseMesh.receiveShadow = true;
  sway.add(baseMesh);

  // ---- 铃铛分组摇摆（分成 2 个摇摆组，只占 2 DrawCall；带柔和蓝白夜间自发光）
  const bellClayM = makeClayVC(K, { emissive: 0x9be7ff, emissiveIntensity: 0.04 });
  const bellGroups = [new THREE.Group(), new THREE.Group()];
  const bellPartsByGrp = [[], []];
  const bellGeo = makeBellGeo(0.056 * sc, 0.082 * sc);
  const bellColor = (x, y, z, nx, ny, nz, out) => {
    // 外侧奶白，内侧（法线朝内/下方铃口处）淡晴蓝！
    const radial = Math.hypot(x, z);
    const inward = (x * nx + z * nz) < 0 || (y < 0.025 * sc && radial < 0.045 * sc);
    if (inward) out.setHex(0xa8e0ff);
    else {
      const tipMix = Math.max(0, Math.min(1, 1 - y / (0.075 * sc)));
      _cA.setHex(0xffffff);
      _cB.setHex(0xdcf4ff);
      out.copy(_cA).lerp(_cB, tipMix * 0.55);
    }
  };

  bellAnchors.forEach(({ pos, idx, r }) => {
    const gi = idx % 2;
    if (stage === 1) {
      // 幼苗期：含苞小白珠
      bellPartsByGrp[gi].push({ geo: K.sph(r * 0.72, 10, 8), pos: [pos.x, pos.y - r * 0.55, pos.z], color: 0xeaf8ff });
    } else {
      const s = r / (0.056 * sc);
      bellPartsByGrp[gi].push({
        geo: bellGeo,
        pos: [pos.x, pos.y - 0.078 * sc * s, pos.z],
        scale: s,
        color: bellColor,
        localColor: true,
      });
      // 淡蓝微甜铃舌花蕊
      bellPartsByGrp[gi].push({
        geo: K.sph(0.015 * sc * s, 8, 6),
        pos: [pos.x, pos.y - 0.068 * sc * s, pos.z],
        color: 0x74c8ff,
      });
    }
  });
  bellGeo.dispose();

  // 使用锚点中心作为每组的旋转枢纽
  bellGroups.forEach((bg, gi) => {
    if (!bellPartsByGrp[gi].length) return;
    const m = mergeParts(bellPartsByGrp[gi], bellClayM);
    if (gi === 0) m.userData.body = true;
    bg.add(m);
    sway.add(bg);
  });

  // ---- 彩虹薄膜泡泡（InstancedMesh 最多 6 个，1 DrawCall，自定义虹彩薄膜 Shader！）
  const NB = mature ? 6 : 0;
  let bubbles = null;
  let bubbleMat = null;
  if (NB > 0) {
    bubbleMat = new THREE.ShaderMaterial({
      uniforms: { uTime: { value: 0 }, uNight: { value: 0 } },
      vertexShader: BUBBLE_VS,
      fragmentShader: BUBBLE_FS,
      transparent: true,
      depthWrite: false,
      side: THREE.FrontSide,
    });
    bubbleMat.userData.outlineParameters = { visible: false };
    bubbles = new THREE.InstancedMesh(K.sph(0.052, 16, 12), bubbleMat, NB);
    bubbles.frustumCulled = false;
    bubbles.renderOrder = 3;
    root.add(bubbles);
  }

  const halo = K.halo(0x9be7ff, 0.62, 0.02);
  halo.position.set(0.12, 0.42, 0.04);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    bellGroups.forEach((bg, gi) => {
      bg.rotation.z = Math.sin(t * 2.5 + seed + gi * 1.45) * 0.055;
      bg.rotation.x = Math.cos(t * 1.9 + seed + gi * 0.9) * 0.04;
    });
    bellClayM.emissiveIntensity = 0.03 + night * 0.34;
    halo.material.opacity = 0.02 + night * 0.24;
    if (bubbles && bubbleMat) {
      bubbleMat.uniforms.uTime.value = t + seed;
      bubbleMat.uniforms.uNight.value = night;
      for (let i = 0; i < NB; i++) {
        const anchor = bellAnchors[i % bellAnchors.length].pos;
        const u = (t * 0.22 + i / NB + seed * 0.17) % 1;
        // 刚吐出时缓缓变大，高处柔和渐隐收缩
        const grow = Math.min(1, u / 0.14);
        const fade = u > 0.82 ? Math.max(0, 1 - (u - 0.82) / 0.18) : 1;
        const baseS = (0.72 + (i % 3) * 0.22) * grow * fade;
        const wob = 1 + Math.sin(t * 4.5 + i * 2.1) * 0.07;
        const dx = Math.sin(t * 1.6 + i * 1.9) * (0.04 + u * 0.11);
        const dz = Math.cos(t * 1.4 + i * 2.3) * (0.03 + u * 0.08);
        dummy.position.set(anchor.x + dx, anchor.y - 0.06 + u * 0.56, anchor.z + 0.02 + dz);
        dummy.scale.set(Math.max(0.0001, baseS * wob), Math.max(0.0001, baseS / wob), Math.max(0.0001, baseS * wob));
        dummy.rotation.set(0, t * 0.5 + i, 0);
        dummy.updateMatrix();
        bubbles.setMatrixAt(i, dummy.matrix);
      }
      bubbles.instanceMatrix.needsUpdate = true;
    }
  };
}

// =========================================================================
// 3. 🎐 风铃葫芦（史诗）
// =========================================================================
function buildWindchimeGourd(ctx) {
  const { K, stage, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.65 : stage === 2 ? 0.86 : 1.0;

  // ---- 静态小竹架 + 卷曲藤蔓 + 叶片（1 DrawCall）
  const frameParts = [];
  const bambooC = 0x7cb85a;
  const nodeC = 0xa9db7e;
  const ropeC = 0xe85d5d;

  if (stage === 1) {
    // 幼苗：两根小竹签 + 嫩爬藤 + 2 片圆叶
    frameParts.push({ geo: K.cyl(0.014, 0.018, 0.24, 8), pos: [-0.07, 0.12, 0], rot: [0, 0, -0.15], color: bambooC });
    frameParts.push({ geo: K.cyl(0.014, 0.018, 0.24, 8), pos: [0.07, 0.12, 0], rot: [0, 0, 0.15], color: bambooC });
    const vPts = [[-0.08, 0.02, 0.02], [-0.02, 0.1, 0.04], [0.04, 0.18, 0.01], [0.01, 0.24, -0.02]];
    const vGeo = tubeGeo(vPts, 0.009, 12, 6, 0.35);
    frameParts.push({ geo: vGeo, color: 0x4db85c });
    const lGeo = makeBroadLeafGeo(0.11, 0.08, 0.02);
    frameParts.push({ geo: lGeo, pos: [-0.02, 0.1, 0.04], rot: [0.7, -0.8, 0.2], color: 0x52c464 });
    frameParts.push({ geo: lGeo, pos: [0.04, 0.17, 0.02], rot: [0.6, 0.9, -0.2], color: 0x62d474 });
    sway.add(mergeParts(frameParts, clayM));
    vGeo.dispose();
    lGeo.dispose();
    return;
  }

  // 小竹架：左右双竹竿（带竹节）+ 顶部微出头横竹梁 + 绑绳结
  const H = 0.56 * sc;
  const W = 0.21 * sc;
  for (const s of [-1, 1]) {
    frameParts.push({ geo: K.cyl(0.019 * sc, 0.023 * sc, H, 7), pos: [s * W, H / 2, -0.02], color: bambooC });
    for (const ny of [0.16, 0.34, 0.49]) {
      frameParts.push({ geo: K.tor(0.022 * sc, 0.006 * sc, 7), pos: [s * W, ny * sc, -0.02], rot: [Math.PI / 2, 0, 0], color: nodeC });
    }
    // 红色绑绳装饰
    frameParts.push({ geo: K.tor(0.027 * sc, 0.009 * sc, 7), pos: [s * W, H - 0.055 * sc, -0.02], rot: [0.7, 0, 0.7], color: ropeC });
  }
  frameParts.push({ geo: K.cyl(0.018 * sc, 0.018 * sc, W * 2.55, 7), pos: [0, H - 0.055 * sc, -0.02], rot: [0, 0, Math.PI / 2], color: bambooC });
  for (const nx of [-0.14, 0, 0.14]) {
    frameParts.push({ geo: K.tor(0.02 * sc, 0.006 * sc, 7), pos: [nx * sc, H - 0.055 * sc, -0.02], rot: [0, Math.PI / 2, 0], color: nodeC });
  }

  // 缠绕竹架的优雅绿藤 + 卷曲小藤须 + 圆葫芦叶
  const vinePts = [
    [-W - 0.02, 0.02, 0.02], [-W + 0.03, 0.18 * sc, 0.03], [-W - 0.02, 0.36 * sc, -0.04],
    [-W * 0.65, H - 0.03 * sc, 0.02], [0, H - 0.04 * sc, 0.03], [W * 0.7, H - 0.05 * sc, -0.04],
    [W + 0.02, 0.34 * sc, 0.03], [W - 0.02, 0.15 * sc, 0.02],
  ];
  const vineGeo = tubeGeo(vinePts, 0.011 * sc, 18, 5, 0.15);
  frameParts.push({ geo: vineGeo, color: 0x45a852 });
  // 2 段俏皮螺旋卷须
  const curls = [];
  for (const [cx, cy, cz, dir] of [[-0.24 * sc, H - 0.04 * sc, 0.03, -1], [0.23 * sc, H - 0.06 * sc, 0.02, 1]]) {
    const cPts = [];
    for (let k = 0; k <= 8; k++) {
      const a = k * 1.1;
      cPts.push([cx + dir * k * 0.01, cy - k * 0.009 + Math.sin(a) * 0.018, cz + Math.cos(a) * 0.018]);
    }
    const cg = tubeGeo(cPts, 0.005 * sc, 8, 4, 0.4);
    curls.push(cg);
    frameParts.push({ geo: cg, color: 0x62cc6e });
  }
  const leafG = makeBroadLeafGeo(0.14 * sc, 0.11 * sc, 0.028 * sc);
  const wLeafCol = (_x, _y, z, _nx, _ny, _nz, out) => {
    _cA.setHex(0x3b9c4a); _cB.setHex(0x73d97b);
    out.copy(_cA).lerp(_cB, Math.max(0, Math.min(1, z / (0.14 * sc))));
  };
  const frameGeos = frameParts.map((p) => prepGeo(p.geo, p));
  const leafSpecs = [
    [-W, 0.25 * sc, 0.02, -1.35, -0.35],
    [-W * 0.72, H - 0.02 * sc, 0.02, -0.55, -0.55],
    [0.05, H - 0.01 * sc, -0.02, 0.35, -0.65],
    [W * 0.85, H - 0.03 * sc, 0.01, 0.85, -0.5],
    [W, 0.22 * sc, 0.02, 1.35, -0.35],
  ];
  for (const [lx, ly, lz, yaw, pitch] of leafSpecs) {
    frameGeos.push(placeLeafPart(leafG, { pos: [lx, ly, lz], yaw, pitch, color: wLeafCol, localColor: true }));
  }
  const frameMerged = mergeGeometries(frameGeos, false);
  for (const g of frameGeos) g.dispose();
  const frameMesh = new THREE.Mesh(frameMerged, clayM);
  frameMesh.castShadow = true;
  frameMesh.receiveShadow = true;
  sway.add(frameMesh);
  vineGeo.dispose();
  leafG.dispose();
  for (const cg of curls) cg.dispose();

  // ---- 挂着的 2~3 个收腰条纹葫芦 + 下方小玻璃风铃 + 彩签（按挂轴摇摆）
  const hangGroup = new THREE.Group();
  hangGroup.position.set(0, H - 0.06 * sc, 0.01);
  sway.add(hangGroup);

  const gourdSpecs = mature
    ? [[-0.135, -0.06, 0.02, 0.84, 0xff8fa3], [0.0, -0.04, 0.05, 1.0, 0x74c0fc], [0.135, -0.065, 0.01, 0.82, 0x7ae582]]
    : [[-0.085, -0.05, 0.03, 0.72, 0xff8fa3], [0.085, -0.055, 0.02, 0.68, 0x74c0fc]];

  const gourdParts = [];
  const glassParts = [];
  const tagParts = [];
  const gourdColor = (x, y, z, _nx, _ny, _nz, out) => {
    const ang = Math.atan2(z, x);
    const stripe = Math.pow(0.5 + 0.5 * Math.cos(ang * 8), 2.5);
    _cA.setHex(mature ? 0xf2b84b : 0xa5d66b); // 哑光暖黄 / 成长青黄
    _cB.setHex(mature ? 0xfff0be : 0xd8f5a2); // 浅色竖条纹
    out.copy(_cA).lerp(_cB, stripe * 0.65);
    // 顶部略带青绿过渡
    if (y > 0.11) out.lerp(new THREE.Color(0x69b856), (y - 0.11) * 8);
  };
  const bellDomeGeo = new THREE.SphereGeometry(0.044, 10, 7, 0, TAU, 0, Math.PI * 0.65);

  const tagPivot = new THREE.Group();
  tagPivot.position.set(0, -0.34, 0);
  hangGroup.add(tagPivot);

  const tagBoxGeo = new THREE.BoxGeometry(0.038, 0.088, 0.008);
  gourdSpecs.forEach(([gx, gy, gz, gs, tagCol]) => {
    const gGeo = makeGourdGeo(gs * 0.76);
    // 顶部挂绳 + 小绿蒂 + 葫芦本体
    gourdParts.push({ geo: K.cyl(0.005, 0.005, 0.075, 5), pos: [gx, gy + 0.05, gz], color: 0x8a5a3b });
    gourdParts.push({ geo: K.cyl(0.01 * gs, 0.014 * gs, 0.03 * gs, 6), pos: [gx, gy - 0.005, gz], color: 0x3b8f44 });
    gourdParts.push({ geo: gGeo, pos: [gx, gy - 0.125 * gs, gz], color: gourdColor, localColor: true });
    gGeo.dispose();

    if (mature) {
      // 葫芦下方挂玻璃风铃罩
      const chimeY = gy - 0.245 * gs;
      gourdParts.push({ geo: K.cyl(0.004, 0.004, 0.055, 5), pos: [gx, chimeY + 0.032, gz], color: 0xd8c39e });
      glassParts.push({ geo: bellDomeGeo, pos: [gx, chimeY - 0.01, gz], scale: gs * 0.95, color: 0xdff6ff });
      // 铃口彩金细边环
      gourdParts.push({ geo: K.tor(0.038 * gs, 0.005, 10), pos: [gx, chimeY - 0.025 * gs, gz], rot: [Math.PI / 2, 0, 0], color: 0xffd86b });
      // 内部小金铃舌 + 下垂短彩签（放进 tagPivot 独立飘动）
      const relY = chimeY - 0.03 - (-0.34);
      tagParts.push({ geo: K.sph(0.012 * gs, 6, 5), pos: [gx, relY + 0.015, gz], color: 0xffcf52 });
      tagParts.push({ geo: K.cyl(0.003, 0.003, 0.05, 4), pos: [gx, relY - 0.018, gz], color: 0xe8d4b0 });
      tagParts.push({
        geo: tagBoxGeo,
        pos: [gx, relY - 0.078 * gs, gz],
        scale: gs,
        color: { bot: tagCol, top: lerpHex(tagCol, 0xffffff, 0.35), y0: -0.045, y1: 0.045 },
        localColor: true,
      });
    }
  });
  tagBoxGeo.dispose();
  bellDomeGeo.dispose();

  const gourdClayM = makeClayVC(K, { emissive: 0xffcf70, emissiveIntensity: 0.02 });
  const gourdMesh = mergeParts(gourdParts, gourdClayM);
  gourdMesh.userData.body = true;
  hangGroup.add(gourdMesh);

  let glassMat = null;
  if (mature && glassParts.length) {
    glassMat = new THREE.MeshPhysicalMaterial({
      color: 0xdcf4ff,
      roughness: 0.08,
      metalness: 0.08,
      clearcoat: 1.0,
      clearcoatRoughness: 0.06,
      transparent: true,
      opacity: 0.56,
      emissive: new THREE.Color(0x9be7ff),
      emissiveIntensity: 0.1,
      depthWrite: false,
      side: THREE.DoubleSide,
    });
    glassMat.userData.outlineParameters = { visible: false };
    const glassMesh = mergeParts(glassParts, glassMat, { castShadow: false, renderOrder: 2 });
    hangGroup.add(glassMesh);
    tagPivot.add(mergeParts(tagParts, clayM, { castShadow: false }));
  }

  // ---- 音符粒子（InstancedMesh 8 枚，1 DrawCall）
  const NN = mature ? 8 : 0;
  let notes = null;
  let noteMat = null;
  if (NN > 0) {
    noteMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
    const noteGeo = makeNoteGeo();
    notes = new THREE.InstancedMesh(noteGeo, noteMat, NN);
    notes.frustumCulled = false;
    const nCols = [0xffe066, 0xff9ec7, 0x8ce8ff, 0xa8f5b8];
    const nc = new THREE.Color();
    for (let i = 0; i < NN; i++) {
      nc.setHex(nCols[i % nCols.length]);
      notes.setColorAt(i, nc);
    }
    if (notes.instanceColor) notes.instanceColor.needsUpdate = true;
    root.add(notes);
  }

  const halo = K.halo(0xffe6a3, 0.7, 0.02);
  halo.position.set(0, 0.24, 0.05);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    const wind = Math.sin(t * 2.1 + seed) * 0.095 + Math.sin(t * 3.6 + seed * 1.7) * 0.03;
    hangGroup.rotation.z = wind;
    hangGroup.rotation.x = Math.cos(t * 1.6 + seed) * 0.04;
    if (mature) {
      // 彩签相对风铃多一拍延迟飘动
      tagPivot.rotation.z = Math.sin(t * 2.1 + seed - 0.65) * 0.22;
      tagPivot.rotation.x = 0.14 + Math.sin(t * 3.1 + seed) * 0.16;
    }
    gourdClayM.emissiveIntensity = 0.02 + night * 0.24;
    if (glassMat) glassMat.emissiveIntensity = 0.1 + night * 1.5;
    halo.material.opacity = 0.02 + night * 0.26;

    if (notes) {
      for (let i = 0; i < NN; i++) {
        const u = (t * 0.28 + i / NN + seed * 0.19) % 1;
        const gIdx = i % gourdSpecs.length;
        const gx = gourdSpecs[gIdx][0];
        const fade = Math.sin(u * Math.PI);
        const scN = 0.65 * fade * (0.9 + 0.2 * night);
        dummy.position.set(
          gx + Math.sin(t * 2.2 + i * 2.1) * 0.08 + u * (gIdx - 1) * 0.12,
          0.22 + u * 0.42,
          0.08 + Math.cos(t * 1.8 + i) * 0.06,
        );
        dummy.rotation.set(0, Math.sin(t * 1.5 + i) * 0.5, Math.sin(t * 3 + i) * 0.25);
        dummy.scale.setScalar(Math.max(0.0001, scN));
        dummy.updateMatrix();
        notes.setMatrixAt(i, dummy.matrix);
      }
      notes.instanceMatrix.needsUpdate = true;
    }
  };
}

// =========================================================================
// 4. 🐾 猫爪莓（史诗）
// =========================================================================
function buildCatpawBerry(ctx) {
  const { K, stage, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.66 : stage === 2 ? 0.85 : 1.0;

  // ---- 草莓锯齿三出叶丛 + 小白草莓花（1 DrawCall，清晰放射舒展的锯齿叶！）
  const leafGeos = [];
  const serGeo = makeSerratedLeafGeo(0.24 * sc, 0.155 * sc);
  const leafCol = (_x, _y, z, _nx, _ny, _nz, out) => {
    const u = Math.max(0, Math.min(1, z / (0.24 * sc)));
    _cA.setHex(0x2d8a45);
    _cB.setHex(0x63d16e);
    out.copy(_cA).lerp(_cB, u * 0.85);
  };
  const clusters = 3;
  for (let c = 0; c < clusters; c++) {
    const baseYaw = (c / clusters) * TAU + 0.35;
    // 每组三片带锯齿草莓叶（中叶 + 左右侧叶，向外放射平铺微翘）
    for (const [dy, scaleL, pitch] of [[0, 1.02, -0.22], [-0.46, 0.82, -0.16], [0.46, 0.82, -0.16]]) {
      const a = baseYaw + dy;
      leafGeos.push(placeLeafPart(serGeo, {
        pos: [Math.sin(a) * 0.03, 0.022, Math.cos(a) * 0.03],
        yaw: a,
        pitch,
        scale: scaleL,
        color: leafCol,
        localColor: true,
      }));
    }
  }
  serGeo.dispose();

  // 阶段 2/3 点缀 2 朵可爱小白五瓣草莓花
  if (stage >= 2) {
    const flPos = [[-0.19 * sc, 0.17 * sc, 0.04], [0.19 * sc, 0.19 * sc, -0.02]];
    for (const [fx, fy, fz] of flPos) {
      leafGeos.push(prepGeo(K.cyl(0.008, 0.01, fy, 6), { pos: [fx * 0.72, fy / 2, fz * 0.72], rot: [fz * 1.2, 0, -fx * 1.2], color: 0x4db85c }));
      for (let k = 0; k < 5; k++) {
        const a = (k / 5) * TAU;
        leafGeos.push(prepGeo(K.sph(0.024 * sc, 8, 6), { pos: [fx + Math.cos(a) * 0.028 * sc, fy, fz + Math.sin(a) * 0.028 * sc], scale: [1, 0.45, 1], color: 0xffffff }));
      }
      leafGeos.push(prepGeo(K.sph(0.019 * sc, 8, 6), { pos: [fx, fy + 0.009, fz], color: 0xffd43b }));
    }
  }
  const mergedLeaf = mergeGeometries(leafGeos, false);
  for (const g of leafGeos) g.dispose();
  const leafMesh = new THREE.Mesh(mergedLeaf, clayM);
  leafMesh.castShadow = true;
  leafMesh.receiveShadow = true;
  sway.add(leafMesh);

  // ---- 叶丛里藏着的一对软陶猫耳朵造型嫩叶（独立抖动组，1 DrawCall）
  const earGroup = new THREE.Group();
  earGroup.position.set(0.0, 0.21 * sc, -0.05 * sc);
  sway.add(earGroup);
  const earParts = [];
  for (const s of [-1, 1]) {
    // 嫩绿圆润猫耳外轮廓 + 娇嫩浅粉内耳窝
    earParts.push({
      geo: K.cone(0.052 * sc, 0.115 * sc, 10),
      pos: [s * 0.068 * sc, 0.045 * sc, 0],
      rot: [0.15, 0, -s * 0.28],
      scale: [1.0, 1.0, 0.52],
      color: 0x7be07f,
    });
    earParts.push({
      geo: K.cone(0.028 * sc, 0.068 * sc, 8),
      pos: [s * 0.068 * sc, 0.042 * sc, 0.018 * sc],
      rot: [0.15, 0, -s * 0.28],
      scale: [1.0, 1.0, 0.45],
      color: 0xffb3cc,
    });
  }
  earGroup.add(mergeParts(earParts, clayM));

  // ---- 猫爪肉垫莓果（阶段 2 长 1 颗小雏形，成熟长 3 颗丰满大猫爪莓）
  const pawGroup = new THREE.Group();
  pawGroup.position.set(0, 0.06, 0.05);
  sway.add(pawGroup);

  const pawParts = [];
  const seedParts = [];
  const addCatPaw = (px, py, pz, ps, yaw, tiltX) => {
    // 用临时欧拉组装猫爪局部坐标系
    const localParts = [];
    const localSeeds = [];
    // 1) 圆润饱满粉红草莓底托（略偏扁像可爱猫爪掌背）
    localParts.push({ geo: K.sph(0.115 * ps, 10, 8), pos: [0, 0, -0.015 * ps], scale: [1.06, 0.96, 0.72], color: mature ? 0xff7da8 : 0xffb3c9 });
    // 2) 软萌大掌垫（主肉垫：心形三叶组合，粉白柔润）
    localParts.push({ geo: K.sph(0.068 * ps, 9, 7), pos: [0, -0.025 * ps, 0.046 * ps], scale: [1.18, 0.88, 0.58], color: 0xffb3cf });
    localParts.push({ geo: K.sph(0.045 * ps, 7, 5), pos: [-0.036 * ps, -0.042 * ps, 0.042 * ps], scale: [1.0, 0.9, 0.55], color: 0xffc2d8 });
    localParts.push({ geo: K.sph(0.045 * ps, 7, 5), pos: [0.036 * ps, -0.042 * ps, 0.042 * ps], scale: [1.0, 0.9, 0.55], color: 0xffc2d8 });
    // 3) 上弧 4 个圆鼓鼓小趾垫（超强辨识度猫爪符号！）
    const toes = [[-0.082, 0.034, 0.35], [-0.031, 0.078, 0.14], [0.031, 0.078, -0.14], [0.082, 0.034, -0.35]];
    for (const [tx, ty, rz] of toes) {
      localParts.push({ geo: K.sph(0.036 * ps, 8, 6), pos: [tx * ps, ty * ps, 0.032 * ps], rot: [0, 0, rz], scale: [0.88, 1.15, 0.72], color: 0xff5e94 });
      localParts.push({ geo: K.sph(0.026 * ps, 7, 5), pos: [tx * ps, ty * ps, 0.052 * ps], rot: [0, 0, rz], scale: [0.85, 1.08, 0.45], color: 0xffc4db });
    }
    // 4) 底部 5 片星形翠绿草莓花萼托
    for (let k = 0; k < 5; k++) {
      const a = (k / 5) * TAU + 0.3;
      localParts.push({ geo: K.cone(0.024 * ps, 0.068 * ps, 5), pos: [Math.cos(a) * 0.045 * ps, -0.105 * ps, Math.sin(a) * 0.045 * ps - 0.01 * ps], rot: [Math.PI * 0.65, a, 0], color: 0x3fa852 });
    }
    // 5) 细小金色籽点（绕在粉红莓果侧面与边缘，夜晚微亮！）
    if (mature) {
      const sPts = [
        [-0.095, -0.025, 0.025], [0.095, -0.025, 0.025], [-0.07, -0.075, 0.038], [0.07, -0.075, 0.038],
        [0, -0.095, 0.042], [-0.058, 0.042, 0.056], [0.058, 0.042, 0.056], [0, 0.052, 0.062],
        [-0.082, 0.065, -0.035], [0.082, 0.065, -0.035], [0, 0.02, -0.092],
      ];
      for (const [sx, sy, sz] of sPts) {
        localSeeds.push({ geo: K.octa(0.0095 * ps), pos: [sx * ps, sy * ps, sz * ps], color: 0xffffff });
      }
    }

    // 变换到果实世界局部位置
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(tiltX, yaw, 0, 'YXZ'));
    const offset = new THREE.Vector3(px, py, pz);
    const applyT = (arr, outArr) => {
      for (const item of arr) {
        const g = prepGeo(item.geo, item);
        const m = new THREE.Matrix4().compose(offset, q, new THREE.Vector3(1, 1, 1));
        g.applyMatrix4(m);
        outArr.push({ geo: g, color: 0xffffff, alreadyColored: true });
      }
    };
    applyT(localParts, pawParts);
    applyT(localSeeds, seedParts);
  };

  if (stage === 2) {
    addCatPaw(0, 0.09, 0.04, 0.85, Math.atan2(CAM_DIR.x, CAM_DIR.z) * 0.4, -0.35);
  } else if (mature) {
    // 居中大猫爪主果（面向镜头完美展示肉垫）+ 左右两颗歪头小猫爪果
    addCatPaw(0.0, 0.145, 0.075, 1.15, 0.18, -0.34);
    addCatPaw(-0.155, 0.085, 0.045, 0.78, -0.45, -0.25);
    addCatPaw(0.155, 0.09, 0.025, 0.75, 0.65, -0.25);
  }

  let pawClayM = null;
  let seedMat = null;
  if (pawParts.length) {
    pawClayM = makeClayVC(K, { emissive: 0xff9ec2, emissiveIntensity: 0.02 });
    const geos = pawParts.map((p) => p.geo);
    const merged = mergeGeometries(geos, false);
    for (const g of geos) g.dispose();
    const pawMesh = new THREE.Mesh(merged, pawClayM);
    pawMesh.castShadow = true;
    pawMesh.receiveShadow = true;
    pawMesh.userData.body = true;
    pawGroup.add(pawMesh);
  }
  if (seedParts.length) {
    seedMat = K.toon(0xffe066, { emissive: 0xffcf33, emissiveIntensity: 0.25, roughness: 0.3, noBrush: true }).clone();
    const geos = seedParts.map((p) => p.geo);
    const merged = mergeGeometries(geos, false);
    for (const g of geos) g.dispose();
    const seedMesh = new THREE.Mesh(merged, seedMat);
    seedMesh.castShadow = false;
    pawGroup.add(seedMesh);
  }

  // ---- 踩奶时冒出的小小金粉微光粒（InstancedMesh 6 颗，1 DrawCall）
  const NM = mature ? 6 : 0;
  let motes = null;
  if (NM > 0) {
    motes = new THREE.InstancedMesh(K.octa(0.015), new THREE.MeshBasicMaterial({ color: 0xffd8ea }), NM);
    motes.frustumCulled = false;
    root.add(motes);
  }

  const halo = K.halo(0xffb8d4, 0.72, 0.02);
  halo.position.set(0, 0.18, 0.08);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    // 1) 猫爪偶尔「踩一下」（每 4.2 秒一次：压扁 squash → Q 弹回弹）
    const pCyc = ((t + seed * 1.1) % 4.2) / 4.2;
    let sy = 1;
    let sx = 1;
    let py = 0.06;
    if (pCyc < 0.22) {
      const u = pCyc / 0.22;
      // 前半压扁、后半弹性弹回
      const squash = Math.sin(u * Math.PI);
      const rebound = u > 0.55 ? Math.sin((u - 0.55) / 0.45 * Math.PI) * 0.14 : 0;
      sy = 1 - squash * 0.28 + rebound;
      sx = 1 + squash * 0.20 - rebound * 0.5;
      py = 0.06 - squash * 0.025;
    }
    pawGroup.scale.set(sx, sy, sx);
    pawGroup.position.y = py;

    // 2) 猫耳嫩叶偶尔快速抖一抖（每 3.4 秒抖两下）
    const eCyc = ((t + seed * 1.9) % 3.4) / 3.4;
    let earRot = 0;
    if (eCyc < 0.16) {
      earRot = Math.sin((eCyc / 0.16) * TAU * 2) * 0.26;
    }
    earGroup.rotation.z = earRot;
    earGroup.rotation.x = Math.abs(earRot) * 0.35;

    if (pawClayM) pawClayM.emissiveIntensity = 0.02 + night * 0.18;
    if (seedMat) seedMat.emissiveIntensity = 0.22 + night * 1.9 + 0.25 * Math.sin(t * 2.8 + seed);
    halo.material.opacity = 0.02 + night * 0.24;

    if (motes) {
      for (let i = 0; i < NM; i++) {
        const a = (i / NM) * TAU + t * 0.4 + seed;
        const pop = pCyc < 0.38 ? Math.sin((pCyc / 0.38) * Math.PI) : 0;
        const u = (t * 0.25 + i / NM) % 1;
        const r = 0.17 + pop * 0.09 + Math.sin(t + i) * 0.02;
        dummy.position.set(Math.cos(a) * r, 0.14 + u * 0.24 + pop * 0.05, 0.06 + Math.sin(a) * r * 0.7);
        dummy.rotation.set(t + i, t * 1.6, 0);
        dummy.scale.setScalar(0.35 + pop * 0.85 + night * 0.35);
        dummy.updateMatrix();
        motes.setMatrixAt(i, dummy.matrix);
      }
      motes.instanceMatrix.needsUpdate = true;
    }
  };
}

// =========================================================================
// 5. ⏳ 时光沙漏花（传说）
// =========================================================================
function buildHourglassFlower(ctx) {
  const { K, stage, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.65 : stage === 2 ? 0.86 : 1.0;

  // ---- 静态花茎 + 带钟表刻度细纹的舒展宽叶（1 DrawCall，刻度直接刻在每片叶面上！）
  const baseGeos = [];
  const leafLen = 0.28 * sc;
  const leafGeo = makeBroadLeafGeo(leafLen, 0.14 * sc, 0.045 * sc);
  const leafCol = (_x, _y, z, _nx, _ny, _nz, out) => {
    const u = Math.max(0, Math.min(1, z / leafLen));
    _cA.setHex(0x266b4c);
    _cB.setHex(0x52c286);
    out.copy(_cA).lerp(_cB, u * 0.85);
  };
  // 先构建单叶局部模板（叶面 + 金色中脉 + 4 道精致钟表刻度线，用轻量 BoxGeometry 严格控面数）
  const veinGeo = new THREE.BoxGeometry(0.006 * sc, 0.008, leafLen * 0.72);
  const tickLongGeo = new THREE.BoxGeometry(0.056 * sc, 0.007, 0.006);
  const tickShortGeo = new THREE.BoxGeometry(0.034 * sc, 0.007, 0.006);
  const nLeaves = stage === 1 ? 2 : 4;
  for (let i = 0; i < nLeaves; i++) {
    const yaw = (i / nLeaves) * TAU + 0.55;
    const pitch = -0.14;
    const leafPartsLocal = [
      prepGeo(leafGeo, { color: leafCol, localColor: true }),
      prepGeo(veinGeo, { pos: [0, 0.036 * sc, leafLen * 0.44], color: 0xffe066 }),
    ];
    // 4 道垂直钟表刻度细纹贴合叶面弧拱
    for (let k = 1; k <= 4; k++) {
      const u = 0.2 + k * 0.15;
      const archY = Math.sin(u * Math.PI * 0.88) * 0.045 * sc - u * u * 0.045 * sc * 0.35 + 0.012;
      leafPartsLocal.push(prepGeo((k === 2 || k === 4) ? tickLongGeo : tickShortGeo, { pos: [0, archY, u * leafLen], color: 0xffd86b }));
    }
    const q = new THREE.Quaternion().setFromEuler(new THREE.Euler(pitch, yaw, 0, 'YXZ'));
    const m = new THREE.Matrix4().compose(new THREE.Vector3(Math.sin(yaw) * 0.025, 0.018, Math.cos(yaw) * 0.025), q, new THREE.Vector3(1, 1, 1));
    for (const lg of leafPartsLocal) {
      lg.applyMatrix4(m);
      baseGeos.push(lg);
    }
  }
  veinGeo.dispose();
  tickLongGeo.dispose();
  tickShortGeo.dispose();
  leafGeo.dispose();

  // 修长花茎 + 金色托杯底座
  const stemH = (mature ? 0.23 : 0.17) * sc;
  baseGeos.push(prepGeo(K.cyl(0.018 * sc, 0.025 * sc, stemH, 10), { pos: [0, stemH / 2, 0], color: 0x3b8f5c }));
  baseGeos.push(prepGeo(K.cyl(0.06 * sc, 0.028 * sc, 0.045 * sc, 12), { pos: [0, stemH + 0.015, 0], color: 0xdeb147 }));
  const baseMerged = mergeGeometries(baseGeos, false);
  for (const g of baseGeos) g.dispose();
  const baseMesh = new THREE.Mesh(baseMerged, clayM);
  baseMesh.castShadow = true;
  baseMesh.receiveShadow = true;
  sway.add(baseMesh);

  // ---- 外层半透明琥珀色花瓣（优雅向外舒展盛开，完整托举玻璃沙漏！1 DrawCall）
  const petalMat = new THREE.MeshPhysicalMaterial({
    color: 0xffb84d,
    roughness: 0.14,
    metalness: 0.06,
    clearcoat: 0.9,
    transparent: true,
    opacity: 0.62,
    emissive: new THREE.Color(0xff9626),
    emissiveIntensity: 0.14,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  petalMat.userData.outlineParameters = { visible: false };
  const petalGeos = [];
  const pGeo = makeBroadLeafGeo((mature ? 0.24 : 0.16) * sc, (mature ? 0.105 : 0.075) * sc, 0.05 * sc);
  const nPetals = stage === 1 ? 4 : 6;
  const cupY = stemH + 0.032;
  for (let i = 0; i < nPetals; i++) {
    const yaw = (i / nPetals) * TAU + 0.25;
    // 盛开倾角：幼苗微合、成熟舒展成莲台托起沙漏
    const pitch = stage === 1 ? -1.05 : stage === 2 ? -0.78 : -0.62;
    petalGeos.push(placeLeafPart(pGeo, {
      pos: [Math.sin(yaw) * 0.052 * sc, cupY, Math.cos(yaw) * 0.052 * sc],
      yaw,
      pitch,
      color: 0xffffff,
    }));
  }
  pGeo.dispose();
  const petalMerged = mergeGeometries(petalGeos, false);
  for (const g of petalGeos) g.dispose();
  const petalMesh = new THREE.Mesh(petalMerged, petalMat);
  petalMesh.renderOrder = 2;
  sway.add(petalMesh);

  // ---- 可翻转的玻璃沙漏花苞核心（放进 flipGroup，约 20 秒翻转一次！）
  const hgY = cupY + (mature ? 0.175 : 0.115) * sc;
  const flipGroup = new THREE.Group();
  flipGroup.position.set(0, hgY, 0);
  sway.add(flipGroup);

  const hgH = (mature ? 0.27 : 0.17) * sc;
  const hgR = (mature ? 0.095 : 0.068) * sc;
  // 1) 金色花萼组成的沙漏框架（上下圆盘 + 4 根细柱 + 花瓣齿边）（1 DrawCall）
  const goldFrameMat = K.toon(0xf5c44b, { metalness: 0.72, roughness: 0.24, emissive: 0x8c5a08, emissiveIntensity: 0.12, noBrush: true }).clone();
  const frameParts = [];
  for (const s of [-1, 1]) {
    frameParts.push({ geo: K.cyl(hgR * 1.12, hgR * 1.12, 0.022 * sc, 18), pos: [0, s * (hgH / 2 + 0.008), 0], color: 0xffffff });
    frameParts.push({ geo: K.tor(hgR * 1.08, 0.009 * sc, 18), pos: [0, s * (hgH / 2 - 0.004), 0], rot: [Math.PI / 2, 0, 0], color: 0xffffff });
    frameParts.push({ geo: K.sph(0.018 * sc, 8, 6), pos: [0, s * (hgH / 2 + 0.028), 0], color: 0xffffff });
  }
  if (stage >= 2) {
    for (let i = 0; i < 4; i++) {
      const a = (i / 4) * TAU + Math.PI / 4;
      frameParts.push({
        geo: K.cyl(0.0085 * sc, 0.0085 * sc, hgH + 0.01, 7),
        pos: [Math.cos(a) * hgR * 0.98, 0, Math.sin(a) * hgR * 0.98],
        color: 0xffffff,
      });
    }
  }
  const frameMesh = mergeParts(frameParts, goldFrameMat);
  frameMesh.userData.body = true;
  flipGroup.add(frameMesh);

  // 2) 玻璃沙漏透明内胆（1 DrawCall）
  const glassMat = new THREE.MeshPhysicalMaterial({
    color: 0xfff8e6,
    roughness: 0.05,
    metalness: 0.05,
    clearcoat: 1.0,
    clearcoatRoughness: 0.04,
    transparent: true,
    opacity: 0.34,
    depthWrite: false,
    side: THREE.DoubleSide,
  });
  glassMat.userData.outlineParameters = { visible: false };
  const bulbGeo = makeHourglassBulbGeo(hgH * 0.94, hgR * 0.84);
  const bulbMesh = new THREE.Mesh(bulbGeo, glassMat);
  bulbMesh.renderOrder = 3;
  flipGroup.add(bulbMesh);

  // 3) 沙漏里的金沙上下堆（2 实例 InstancedMesh = 1 DrawCall，保证总 DrawCall ≤ 7）
  const sandMat = K.toon(0xffe066, { emissive: 0xffc42b, emissiveIntensity: 0.55, roughness: 0.35, noBrush: true }).clone();
  const sandCones = new THREE.InstancedMesh(K.cone(hgR * 0.70, hgH * 0.35, 14), sandMat, 2);
  sandCones.frustumCulled = false;
  flipGroup.add(sandCones);

  // 流动金沙粒子 + 外围星点（InstancedMesh，1 DrawCall）
  const NP = mature ? 26 : 0;
  let sandParticles = null;
  let sandPartMat = null;
  if (NP > 0) {
    sandPartMat = new THREE.MeshBasicMaterial({ color: 0xffe885 });
    sandParticles = new THREE.InstancedMesh(K.octa(0.011), sandPartMat, NP);
    sandParticles.frustumCulled = false;
    root.add(sandParticles);
  }

  // 翻转时散开的一圈金色光环（1 DrawCall，安全 Shader）
  let waveMat = null;
  let waveMesh = null;
  if (mature) {
    waveMat = new THREE.ShaderMaterial({
      uniforms: { uColor: { value: new THREE.Color(0xffd86b) }, uAlpha: { value: 0 } },
      vertexShader: RING_WAVE_VS,
      fragmentShader: RING_WAVE_FS,
      transparent: true,
      depthWrite: false,
      blending: THREE.AdditiveBlending,
      side: THREE.DoubleSide,
    });
    waveMesh = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), waveMat);
    waveMesh.rotation.x = -Math.PI / 2;
    waveMesh.position.set(0, hgY, 0);
    waveMesh.renderOrder = 4;
    sway.add(waveMesh);
  }

  const dummy = new THREE.Object3D();
  const CYCLE = 20.0; // 约 20 秒一轮（含约 1.8 秒优雅翻转 + 光环散开）
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    const cycT = ((t + seed * 3.1) % CYCLE) / CYCLE;
    const flowPhase = 0.88; // 0..0.88 金沙流动，0.88..1.0 沙漏优雅翻转
    let fill = 0.5;
    let flipAngle = 0;
    let ringU = 0;

    if (cycT < flowPhase) {
      fill = cycT / flowPhase;
      flipAngle = 0;
    } else {
      const f = (cycT - flowPhase) / (1 - flowPhase); // 0..1
      const ease = f * f * (3 - 2 * f);
      flipAngle = ease * Math.PI;
      fill = 1 - ease;
      ringU = f;
    }
    flipGroup.rotation.z = flipAngle;
    flipGroup.rotation.y = Math.sin(t * 0.45 + seed) * 0.25;

    // 上沙渐少、下沙渐多（InstancedMesh 2 实例）
    const topK = Math.max(0.05, 1 - fill * 0.9);
    const botK = Math.max(0.08, 0.12 + fill * 0.88);
    dummy.position.set(0, hgH * 0.06 + (hgH * 0.17) * topK, 0);
    dummy.rotation.set(Math.PI, 0, 0);
    dummy.scale.set(Math.sqrt(topK), topK, Math.sqrt(topK));
    dummy.updateMatrix();
    sandCones.setMatrixAt(0, dummy.matrix);
    dummy.position.set(0, -hgH * 0.44 + (hgH * 0.18) * botK, 0);
    dummy.rotation.set(0, 0, 0);
    dummy.scale.set(Math.sqrt(botK), botK, Math.sqrt(botK));
    dummy.updateMatrix();
    sandCones.setMatrixAt(1, dummy.matrix);
    sandCones.instanceMatrix.needsUpdate = true;

    // 夜间沙粒与琥珀花瓣微光
    sandMat.emissiveIntensity = 0.48 + night * 1.9 + 0.2 * Math.sin(t * 3 + seed);
    petalMat.emissiveIntensity = 0.1 + night * 0.45;
    goldFrameMat.emissiveIntensity = 0.12 + night * 0.35;

    if (waveMesh && waveMat) {
      if (ringU > 0.01 && ringU < 0.99) {
        waveMesh.visible = true;
        const sR = 0.35 + ringU * 0.95;
        waveMesh.scale.setScalar(sR);
        waveMat.uniforms.uAlpha.value = Math.sin(ringU * Math.PI) * (0.78 + night * 0.22);
      } else {
        // 平时极微弱常驻光环让静态图也能感受时光气场（夜间略明显）
        waveMesh.visible = night > 0.1;
        waveMesh.scale.setScalar(0.48 + Math.sin(t * 1.4) * 0.04);
        waveMat.uniforms.uAlpha.value = night * 0.26;
      }
    }

    if (sandParticles && sandPartMat) {
      sandPartMat.color.setHex(night > 0.4 ? 0xfff5b8 : 0xffe066);
      const isFlowing = cycT < flowPhase;
      for (let i = 0; i < NP; i++) {
        if (i < 16) {
          // 16 颗沙漏内倾泻金沙粒子
          const u = (t * 1.35 + i / 16) % 1;
          const scP = isFlowing ? (0.65 + 0.35 * Math.sin(u * Math.PI)) : 0.0001;
          dummy.position.set(
            (rand(i * 7.1) - 0.5) * 0.014 * (0.4 + u),
            hgY + 0.015 - u * (hgH * 0.42),
            (rand(i * 3.9) - 0.5) * 0.014 * (0.4 + u),
          );
          dummy.scale.setScalar(Math.max(0.0001, scP));
          dummy.rotation.set(t * 3 + i, t * 2, 0);
        } else {
          // 10 颗环绕花苞的金色时光星尘
          const k = i - 16;
          const a = t * 0.55 + (k / 10) * TAU + seed;
          const rr = 0.22 + (ringU > 0 ? ringU * 0.16 : 0) + Math.sin(t * 1.4 + k) * 0.03;
          dummy.position.set(Math.cos(a) * rr, hgY + Math.sin(t * 1.6 + k * 1.3) * 0.14, Math.sin(a) * rr);
          dummy.scale.setScalar(0.55 + 0.55 * Math.sin(t * 3.1 + k * 2.1) + night * 0.45);
          dummy.rotation.set(t + k, t * 1.5, 0);
        }
        dummy.updateMatrix();
        sandParticles.setMatrixAt(i, dummy.matrix);
      }
      sandParticles.instanceMatrix.needsUpdate = true;
    }
  };
}

// =========================================================================
// 6. 🎈 气球果（传说）
// =========================================================================
function buildBalloonFruit(ctx) {
  const { K, stage, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.68 : stage === 2 ? 0.85 : 1.0;

  // ---- 细藤与底部舒展圆叶丛（1 DrawCall）
  const vineGeos = [];
  const leafLenB = 0.21 * sc;
  const leafG = makeBroadLeafGeo(leafLenB, 0.135 * sc, 0.032 * sc);
  const vLeafCol = (_x, _y, z, _nx, _ny, _nz, out) => {
    const u = Math.max(0, Math.min(1, z / leafLenB));
    _cA.setHex(0x359648);
    _cB.setHex(0x74de80);
    out.copy(_cA).lerp(_cB, u * 0.85);
  };
  const nLeaves = stage === 1 ? 3 : 5;
  for (let i = 0; i < nLeaves; i++) {
    const yaw = (i / nLeaves) * TAU + 0.35;
    vineGeos.push(placeLeafPart(leafG, {
      pos: [Math.sin(yaw) * 0.035, 0.015, Math.cos(yaw) * 0.035],
      yaw,
      pitch: -0.18,
      color: vLeafCol,
      localColor: true,
    }));
  }
  leafG.dispose();

  // 优雅盘旋细藤
  const vinePts = [
    [-0.08 * sc, 0.01, 0.04],
    [0.02, 0.08 * sc, -0.04],
    [0.1 * sc, 0.14 * sc, 0.04],
    [-0.04 * sc, 0.2 * sc, 0.06],
    [-0.12 * sc, 0.15 * sc, -0.02],
  ];
  const vineGeo = tubeGeo(vinePts, 0.012 * sc, 20, 7, 0.25);
  vineGeos.push(prepGeo(vineGeo, { color: 0x49b559 }));
  vineGeo.dispose();
  const vineMerged = mergeGeometries(vineGeos, false);
  for (const g of vineGeos) g.dispose();
  const vineMesh = new THREE.Mesh(vineMerged, clayM);
  vineMesh.castShadow = true;
  vineMesh.receiveShadow = true;
  sway.add(vineMesh);

  // 5 颗不同糖果色气球果配置（幼苗 1 颗、成长中 3 颗、成熟 5 颗）
  const ALL_BALLOONS = [
    { col: 0xff6fa8, ax: -0.06, ay: 0.14, az: 0.04, bx: -0.145, by: 0.44, bz: 0.06, r: 1.02, ph: 0.0 }, // 樱花粉
    { col: 0x4ee3c8, ax: 0.06,  ay: 0.14, az: 0.03, bx: 0.135,  by: 0.49, bz: 0.04, r: 0.96, ph: 1.3 }, // 薄荷青
    { col: 0xffd94a, ax: 0.0,   ay: 0.18, az: -0.02, bx: 0.0,   by: 0.58, bz: -0.02, r: 1.08, ph: 2.6 }, // 柠檬黄（最高主果）
    { col: 0xb89eff, ax: -0.09, ay: 0.13, az: -0.02, bx: -0.10, by: 0.36, bz: -0.09, r: 0.88, ph: 3.9 }, // 薰衣草紫
    { col: 0x5ec8ff, ax: 0.09,  ay: 0.12, az: -0.02, bx: 0.125, by: 0.37, bz: -0.08, r: 0.90, ph: 5.1 }, // 天空蓝
  ];
  const list = stage === 1 ? ALL_BALLOONS.slice(0, 1) : stage === 2 ? ALL_BALLOONS.slice(0, 3) : ALL_BALLOONS;
  const NB = list.length;

  // 1) 光泽糖果气球果（InstancedMesh 1 DrawCall：白天饱满高光实色糖果，夜晚平滑过渡透出暖光灯芯！）
  const balGeo = makeBalloonGeo(0.092 * sc);
  const balMat = new THREE.MeshPhysicalMaterial({
    color: 0xffffff,
    roughness: 0.10,
    metalness: 0.04,
    clearcoat: 1.0,
    clearcoatRoughness: 0.05,
    sheen: 0.25,
    transparent: true,
    opacity: 1.0,
    emissive: new THREE.Color(0xffb878),
    emissiveIntensity: 0.04,
  });
  balMat.userData.outlineParameters = { visible: false };
  const balloons = new THREE.InstancedMesh(balGeo, balMat, NB);
  balloons.castShadow = true;
  balloons.receiveShadow = true;
  balloons.frustumCulled = false;
  balloons.userData.body = true;
  const tmpC = new THREE.Color();
  list.forEach((b, i) => {
    tmpC.setHex(b.col);
    balloons.setColorAt(i, tmpC);
  });
  if (balloons.instanceColor) balloons.instanceColor.needsUpdate = true;
  sway.add(balloons);

  // 2) 气球内部暖光小灯芯（InstancedMesh 1 DrawCall，夜晚内部亮起暖光像小灯笼！）
  const coreMat = K.toon(0xfff4d0, { emissive: 0xffd27a, emissiveIntensity: 0.08, noBrush: true }).clone();
  const cores = new THREE.InstancedMesh(K.sph(0.052 * sc, 10, 8), coreMat, NB);
  cores.frustumCulled = false;
  sway.add(cores);

  // 3) 细丝连线（InstancedMesh 1 DrawCall，逐帧对齐锚点与气球底部打结！）
  const stringMat = K.toon(0xf4ead5, { noBrush: true });
  const stringGeo = new THREE.CylinderGeometry(0.004, 0.004, 1, 5);
  const strings = new THREE.InstancedMesh(stringGeo, stringMat, NB);
  strings.frustumCulled = false;
  sway.add(strings);

  // 4) 传说级漂浮暖星微粒（InstancedMesh 8 颗，1 DrawCall）
  const NM = mature ? 8 : 0;
  let motes = null;
  if (NM > 0) {
    motes = new THREE.InstancedMesh(K.octa(0.014), new THREE.MeshBasicMaterial({ color: 0xfff0b8 }), NM);
    motes.frustumCulled = false;
    root.add(motes);
  }

  const halo = K.halo(0xffd6a5, 1.05, 0.02);
  halo.position.set(0, 0.45 * sc, 0);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  const pA = new THREE.Vector3();
  const pB = new THREE.Vector3();
  const pMid = new THREE.Vector3();
  const dirV = new THREE.Vector3();
  const upV = new THREE.Vector3(0, 1, 0);
  const knotOffset = 0.088 * sc * 1.34;

  ctx.customAnim = (t, seed, _cam, night = 0) => {
    // 白天实色光泽糖果，夜间过渡为通透暖光小灯笼
    balMat.opacity = 1.0 - night * 0.24;
    balMat.emissiveIntensity = 0.04 + night * 0.45;
    cores.visible = night > 0.04;
    coreMat.emissiveIntensity = 0.06 + night * 2.5;
    halo.material.opacity = 0.02 + night * 0.36;

    // 每 5.5 秒轮流有一颗气球「飘高一点再慢慢回来」
    const slotF = ((t + seed * 1.3) / 5.5);
    const activeIdx = Math.floor(slotF) % NB;
    const slotU = slotF - Math.floor(slotF);
    const risePulse = slotU < 0.55 ? Math.sin((slotU / 0.55) * Math.PI) : 0;

    for (let i = 0; i < NB; i++) {
      const b = list[i];
      const extraLift = (mature && i === activeIdx) ? risePulse * 0.16 : 0;
      const bobY = Math.sin(t * 1.85 + b.ph + seed) * 0.032 + extraLift;
      const swayX = Math.sin(t * 1.45 + b.ph * 1.3 + seed) * 0.028;
      const swayZ = Math.cos(t * 1.25 + b.ph + seed) * 0.022;
      const cx = b.bx * sc + swayX;
      const cy = (stage === 1 ? 0.28 : b.by * sc) + bobY;
      const cz = b.bz * sc + swayZ;
      const tiltZ = -swayX * 3.8 + Math.sin(t * 2.1 + b.ph) * 0.06;
      const tiltX = swayZ * 3.2;

      dummy.position.set(cx, cy, cz);
      dummy.rotation.set(tiltX, 0, tiltZ);
      dummy.scale.setScalar(b.r * (stage === 1 ? 0.72 : stage === 2 ? 0.88 : 1.0));
      dummy.updateMatrix();
      balloons.setMatrixAt(i, dummy.matrix);

      // 内芯同位
      dummy.scale.setScalar(b.r * (stage === 1 ? 0.62 : 0.88) * (0.85 + night * 0.25));
      dummy.updateMatrix();
      cores.setMatrixAt(i, dummy.matrix);

      // 细丝精确连接藤蔓锚点 → 气球底部小结
      pA.set(b.ax * sc, b.ay * sc, b.az * sc);
      pB.set(cx + Math.sin(tiltZ) * knotOffset * b.r, cy - Math.cos(tiltZ) * knotOffset * b.r, cz);
      pMid.addVectors(pA, pB).multiplyScalar(0.5);
      dirV.subVectors(pB, pA);
      const len = Math.max(0.02, dirV.length());
      dummy.position.copy(pMid);
      dummy.quaternion.setFromUnitVectors(upV, dirV.normalize());
      dummy.scale.set(1, len, 1);
      dummy.updateMatrix();
      strings.setMatrixAt(i, dummy.matrix);
    }
    balloons.instanceMatrix.needsUpdate = true;
    cores.instanceMatrix.needsUpdate = true;
    strings.instanceMatrix.needsUpdate = true;

    if (motes) {
      for (let i = 0; i < NM; i++) {
        const a = t * 0.45 + (i / NM) * TAU + seed;
        const u = (t * 0.18 + i / NM) % 1;
        const rr = 0.26 + Math.sin(t + i) * 0.05;
        dummy.position.set(Math.cos(a) * rr, 0.25 + u * 0.48, Math.sin(a) * rr);
        dummy.rotation.set(t + i, t * 1.4, 0);
        dummy.scale.setScalar((0.45 + 0.55 * Math.sin(u * Math.PI)) * (0.8 + night * 0.55));
        dummy.updateMatrix();
        motes.setMatrixAt(i, dummy.matrix);
      }
      motes.instanceMatrix.needsUpdate = true;
    }
  };
}

// =========================================================================
// 7. 🎆 烟花仙人掌（神话）
// =========================================================================
function buildFireworkCactus(ctx) {
  const { K, stage, giant, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.65 : stage === 2 ? 0.85 : 1.0;

  // ---- 1) 软陶小烟花筒花盆（朱红+暖金条纹+金星环+卷曲引线）（1 DrawCall）
  const potParts = [];
  const potH = 0.165 * sc;
  const potR = 0.145 * sc;
  const potCol = (x, y, z, _nx, _ny, _nz, out) => {
    const a = Math.atan2(z, x);
    // 斜向节庆红金条纹
    const band = Math.sin(a * 6 + y * 28);
    if (y > potH * 0.36) out.setHex(0xffcf52); // 金色卷边
    else if (band > 0.32) out.setHex(0xffe066); // 金色斜纹
    else out.setHex(0xe84855); // 软陶朱红烟花筒身
  };
  potParts.push({ geo: K.cyl(potR * 1.04, potR * 0.9, potH, 18), pos: [0, potH / 2, 0], color: potCol, localColor: true });
  potParts.push({ geo: K.tor(potR * 1.04, 0.018 * sc, 18), pos: [0, potH - 0.008, 0], rot: [Math.PI / 2, 0, 0], color: 0xffcf52 });
  potParts.push({ geo: K.cyl(potR * 0.94, potR * 0.94, 0.02, 14), pos: [0, potH - 0.015, 0], color: 0x6b4b34 });
  // 盆侧小金星浮雕 + 卷曲小白引线
  for (let i = 0; i < 4; i++) {
    const a = (i / 4) * TAU + 0.4;
    potParts.push({ geo: K.star(0.026 * sc, 0.012 * sc, 0.012, 5), pos: [Math.cos(a) * potR * 1.01, potH * 0.48, Math.sin(a) * potR * 1.01], rot: [0, -a + Math.PI / 2, 0], color: 0xfff3bf });
  }
  const fusePts = [[potR * 0.92, potH * 0.55, 0.04], [potR * 1.25, potH * 0.65, 0.08], [potR * 1.38, potH * 0.85, 0.06]];
  const fuseGeo = tubeGeo(fusePts, 0.007 * sc, 8, 5, 0.2);
  potParts.push({ geo: fuseGeo, color: 0xf4ead5 });
  sway.add(mergeParts(potParts, clayM));
  fuseGeo.dispose();

  // ---- 2) 圆润 12 棱仙人掌主体 + 小手臂（普通 2 只 / 巨型 3 只！）+ 细软小刺点（1 DrawCall）
  const cacParts = [];
  const bodyY = potH + 0.135 * sc;
  const bodyR = 0.145 * sc;
  const ribGeo = makeRibbedCactusGeo(bodyR, 12, 0.11);
  const cacCol = (x, y, z, _nx, _ny, _nz, out) => {
    const a = Math.atan2(z, x);
    const crest = Math.cos(a * 12) * 0.5 + 0.5;
    _cA.setHex(0x319449); // 棱谷深翠
    _cB.setHex(0x74de78); // 棱脊嫩绿
    out.copy(_cA).lerp(_cB, crest * 0.72 + Math.max(0, y / bodyR) * 0.22);
  };
  cacParts.push({ geo: ribGeo, pos: [0, bodyY, 0], color: cacCol, localColor: true });
  ribGeo.dispose();

  // 表面柔和奶油黄小刺点（合批进仙人掌主体，0 额外 DrawCall）
  const spineRings = mature ? 3 : 2;
  for (let rIdx = 0; rIdx < spineRings; rIdx++) {
    const elev = -0.35 + (rIdx / Math.max(1, spineRings - 1)) * 0.85;
    for (let k = 0; k < 12; k++) {
      const a = (k / 12) * TAU;
      const rr = bodyR * 1.07 * Math.cos(elev);
      cacParts.push({
        geo: K.sph(0.0085 * sc, 5, 4),
        pos: [Math.cos(a) * rr, bodyY + Math.sin(elev) * bodyR * 1.05, Math.sin(a) * rr],
        color: 0xfff5c2,
      });
    }
  }

  // 小手臂（阶段 1 无手臂，阶段 2 长 1 只，成熟普通 2 只，成熟巨型 3 只！）
  const armSpecs = stage === 1
    ? []
    : stage === 2
      ? [[1, 0.15, 0.0, 0.75]]
      : giant
        ? [[-1, -0.15, 0.02, 0.92], [1, 0.18, 0.04, 0.96], [0.25, 0.08, -0.95, 0.88]] // 巨型多长一只欢呼手臂！
        : [[-1, -0.1, 0.02, 0.9], [1, 0.12, 0.02, 0.9]];

  armSpecs.forEach(([sx, dyOff, sz, asc], ai) => {
    const isBackArm = ai === 2;
    const armX = isBackArm ? 0.03 * sc : sx * (bodyR * 0.96);
    const armZ = isBackArm ? -bodyR * 0.92 : sz;
    const armY = bodyY + (dyOff * 0.35) * sc;
    // 横向肘部 + 向上翘起的圆润小手臂
    cacParts.push({
      geo: K.caps(0.036 * sc * asc, 0.05 * sc * asc, 10),
      pos: [armX * 1.05, armY, armZ * 1.05],
      rot: [isBackArm ? -0.6 : 0, 0, isBackArm ? -0.25 : -sx * 1.05],
      color: 0x56c767,
    });
    const tipX = isBackArm ? 0.06 * sc : armX + sx * 0.058 * sc * asc;
    const tipY = armY + 0.065 * sc * asc;
    const tipZ = isBackArm ? armZ - 0.055 * sc : armZ;
    cacParts.push({
      geo: K.caps(0.035 * sc * asc, 0.075 * sc * asc, 10),
      pos: [tipX, tipY, tipZ],
      rot: [isBackArm ? -0.22 : 0, 0, isBackArm ? -0.15 : -sx * 0.12],
      color: 0x62d470,
    });
    // 手臂小刺点
    for (let k = 0; k < 4; k++) {
      const a = (k / 4) * TAU;
      cacParts.push({
        geo: K.sph(0.007 * sc, 5, 4),
        pos: [tipX + Math.cos(a) * 0.038 * sc, tipY + 0.015 * sc, tipZ + Math.sin(a) * 0.038 * sc],
        color: 0xfff5c2,
      });
    }
  });

  const cacClayM = makeClayVC(K, { emissive: 0x56c46e, emissiveIntensity: 0.02 });
  const cacMesh = mergeParts(cacParts, cacClayM);
  cacMesh.userData.body = true;
  sway.add(cacMesh);

  // ---- 3) 顶部发光星形花（发射烟花时 Q 弹绽放！）（1 DrawCall）
  const flowerY = bodyY + bodyR * 1.1;
  const flowerG = new THREE.Group();
  flowerG.position.set(0, flowerY, 0);
  sway.add(flowerG);

  const flMat = K.toon(0xffffff, { emissive: 0xff5a82, emissiveIntensity: 0.25, noBrush: true }).clone();
  flMat.vertexColors = true;
  const flParts = [];
  if (stage === 1) {
    flParts.push({ geo: K.sph(0.038 * sc, 10, 8), pos: [0, 0.018, 0], color: 0xff6b8a });
  } else {
    flParts.push({ geo: K.star(0.105 * sc, 0.048 * sc, 0.028 * sc, 5), pos: [0, 0.018, 0], rot: [Math.PI / 2, 0, 0], color: 0xff5e8a });
    flParts.push({ geo: K.star(0.068 * sc, 0.032 * sc, 0.025 * sc, 5), pos: [0, 0.036, 0], rot: [Math.PI / 2, 0.31, 0], color: 0xffe066 });
    flParts.push({ geo: K.sph(0.03 * sc, 10, 8), pos: [0, 0.044, 0], color: 0xfff3bf });
  }
  const flMesh = mergeParts(flParts, flMat, { castShadow: false });
  flowerG.add(flMesh);

  // ---- 4) 周期绽放小烟花（带拖尾）+ 常驻火花星点（全部 1 个 InstancedMesh = 1 DrawCall！）
  const BURST_RAYS = giant ? 22 : 18;
  const TRAIL_LEN = 3;
  const LAUNCH_BEADS = 5;
  const BURSTS = giant ? 2 : 1; // 巨型一次连放两朵烟花！
  const AMBIENT_SPARKS = mature ? 14 : 4;
  const TOTAL_P = mature ? (BURSTS * (BURST_RAYS * TRAIL_LEN + LAUNCH_BEADS) + AMBIENT_SPARKS) : AMBIENT_SPARKS;

  const fwMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const fwMesh = new THREE.InstancedMesh(K.octa(0.018), fwMat, TOTAL_P);
  fwMesh.frustumCulled = false;
  root.add(fwMesh);
  const cTmp = new THREE.Color();
  for (let i = 0; i < TOTAL_P; i++) fwMesh.setColorAt(i, cTmp.setHex(0xffe066));

  // 预计算烟花球面放射方向
  const rayDirs = [];
  for (let i = 0; i < BURST_RAYS; i++) {
    const phi = Math.acos(1 - 2 * ((i + 0.5) / BURST_RAYS));
    const theta = Math.PI * (1 + Math.sqrt(5)) * i;
    rayDirs.push(new THREE.Vector3(Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta)));
  }
  // 4 套高颜值烟花轮换配色
  const PALETTES = [
    [0xff5ea8, 0xffe066, 0xff9f43],
    [0x5eead4, 0x74c0fc, 0xe0b3ff],
    [0xffd43b, 0xff6b6b, 0xffffff],
    [0xa8f57a, 0x66e3ff, 0xff9ec7],
  ];

  // 夜间柔光晕
  const halo = K.halo(0xffa8c8, 1.05, 0.03);
  halo.position.set(0, flowerY + 0.28, 0);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  const FW_CYCLE = 7.5; // 每隔 7.5 秒放一次烟花（在 6~10 秒区间内）
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    const bright = 1.0 + night * 0.95; // 夜间 HDR 亮度进泛光，烟花更醒目成为焦点！
    let idx = 0;

    let maxBurstGlow = 0;
    if (mature) {
      for (let b = 0; b < BURSTS; b++) {
        // 巨型两朵错开 0.48 秒连放，略分左右高低
        const localT = t + seed * 2.3 - b * 0.48;
        const cycleIdx = Math.floor(Math.max(0, localT) / FW_CYCLE);
        const cyc = ((localT % FW_CYCLE) + FW_CYCLE) % FW_CYCLE;
        const pal = PALETTES[(cycleIdx + b * 2) % PALETTES.length];
        const bxOff = b === 0 ? (giant ? -0.14 : 0) : 0.16;
        const bzOff = b === 0 ? 0.02 : -0.04;
        const apexY = flowerY + (giant ? 0.44 + b * 0.09 : 0.35);
        const radius = giant ? 0.36 : 0.26;

        // 0.0..0.55s：上升光球+拖尾；0.55..3.15s：炸开放射+拖尾+重力缓缓落下
        const launching = cyc < 0.55;
        const bursting = cyc >= 0.55 && cyc < 3.15;
        if (b === 0 && cyc < 0.72) {
          // 顶部星花发射瞬间的蓄力与绽放回弹
          const pop = cyc < 0.18 ? 1 - Math.sin((cyc / 0.18) * Math.PI) * 0.22 : 1 + Math.sin(Math.min(1, (cyc - 0.18) / 0.54) * Math.PI) * 0.28;
          flowerG.scale.set(pop, 2 - pop * 0.95, pop);
        } else if (b === 0) {
          flowerG.scale.setScalar(1 + Math.sin(t * 2.5 + seed) * 0.04);
        }

        // 上升珠（5 颗）
        for (let k = 0; k < LAUNCH_BEADS; k++) {
          if (launching) {
            const u = Math.max(0, cyc / 0.55 - k * 0.075);
            const ease = 1 - (1 - u) * (1 - u);
            dummy.position.set(bxOff * ease, flowerY + 0.04 + (apexY - flowerY) * ease, bzOff * ease);
            dummy.scale.setScalar(Math.max(0.0001, (1.15 - k * 0.18) * (0.8 + night * 0.45)));
            cTmp.setHex(k === 0 ? 0xffffff : pal[0]).multiplyScalar(bright);
          } else {
            dummy.position.set(0, -9, 0);
            dummy.scale.setScalar(0.0001);
            cTmp.setHex(0xffffff);
          }
          dummy.rotation.set(t * 4, t * 3, 0);
          dummy.updateMatrix();
          fwMesh.setMatrixAt(idx, dummy.matrix);
          fwMesh.setColorAt(idx, cTmp);
          idx++;
        }

        // 炸开放射粒子 + 3 节渐隐拖尾
        if (bursting) {
          const bu = (cyc - 0.55) / 2.6; // 0..1
          maxBurstGlow = Math.max(maxBurstGlow, Math.sin(Math.min(1, bu * 1.4) * Math.PI));
          for (let r = 0; r < BURST_RAYS; r++) {
            const d = rayDirs[r];
            const rCol = pal[r % pal.length];
            for (let tr = 0; tr < TRAIL_LEN; tr++) {
              const tu = Math.max(0, bu - tr * 0.055);
              // 快速爆开 + 空气阻力减速 + 重力缓缓垂落
              const spread = (1 - Math.pow(Math.max(0, 1 - tu), 2.4)) * radius;
              const drop = tu * tu * (giant ? 0.38 : 0.28);
              const fade = Math.max(0, 1 - tu * 1.05);
              const twinkle = 0.78 + 0.22 * Math.sin(t * 14 + r * 3.1 + tr);
              const pScale = fade * (1.15 - tr * 0.28) * twinkle * (giant ? 1.18 : 0.95) * (0.85 + night * 0.42);
              dummy.position.set(bxOff + d.x * spread, apexY + d.y * spread - drop, bzOff + d.z * spread);
              dummy.rotation.set(t * 3 + r, t * 2 + tr, 0);
              dummy.scale.setScalar(Math.max(0.0001, pScale));
              dummy.updateMatrix();
              fwMesh.setMatrixAt(idx, dummy.matrix);
              cTmp.setHex(tr === 0 && bu < 0.25 ? 0xffffff : rCol).multiplyScalar(bright * (1 - tr * 0.18));
              fwMesh.setColorAt(idx, cTmp);
              idx++;
            }
          }
        } else {
          for (let k = 0; k < BURST_RAYS * TRAIL_LEN; k++) {
            dummy.position.set(0, -9, 0);
            dummy.scale.setScalar(0.0001);
            dummy.updateMatrix();
            fwMesh.setMatrixAt(idx, dummy.matrix);
            idx++;
          }
        }
      }
    }

    // 常驻细小火花星点 + 引线末梢火星
    for (let k = 0; k < AMBIENT_SPARKS; k++) {
      if (k === 0) {
        // 引线末梢常燃小火星
        const flk = 0.55 + 0.55 * Math.sin(t * 12 + seed);
        dummy.position.set(potR * 1.38, potH * 0.87, 0.06);
        dummy.scale.setScalar(flk * 0.72);
        cTmp.setHex(0xffc44d).multiplyScalar(bright);
      } else {
        const a = t * (0.55 + (k % 3) * 0.16) + (k / AMBIENT_SPARKS) * TAU + seed;
        const u = (t * 0.24 + k / AMBIENT_SPARKS) % 1;
        const rr = 0.22 + Math.sin(t * 1.8 + k * 2.1) * 0.06;
        const tw = (0.4 + 0.6 * Math.sin(t * 4.2 + k * 1.9)) * Math.sin(u * Math.PI);
        dummy.position.set(Math.cos(a) * rr, 0.18 + u * 0.48, Math.sin(a) * rr);
        dummy.scale.setScalar(Math.max(0.0001, tw * 0.65 * (0.75 + night * 0.55)));
        cTmp.setHex(k % 2 ? 0xffe066 : 0xff9ec7).multiplyScalar(bright);
      }
      dummy.rotation.set(t * 2 + k, t * 3, 0);
      dummy.updateMatrix();
      fwMesh.setMatrixAt(idx, dummy.matrix);
      fwMesh.setColorAt(idx, cTmp);
      idx++;
    }
    fwMesh.instanceMatrix.needsUpdate = true;
    if (fwMesh.instanceColor) fwMesh.instanceColor.needsUpdate = true;

    cacClayM.emissiveIntensity = 0.02 + night * 0.22 + maxBurstGlow * 0.12;
    flMat.emissiveIntensity = 0.25 + night * 1.15 + maxBurstGlow * 0.65;
    halo.material.opacity = 0.02 + night * 0.22 + maxBurstGlow * (0.20 + night * 0.18);
  };
}

// =========================================================================
// 8. 🌙 月兔果（神话）
// =========================================================================
function buildMoonRabbit(ctx) {
  const { K, stage, giant, sway, root } = ctx;
  const clayM = makeClayVC(K);
  const mature = stage >= 3;
  const sc = stage === 1 ? 0.64 : stage === 2 ? 0.84 : 1.0;

  // ---- 1) 银白色枝条 + 小星星形状的叶子 + 树下青玉石药臼（1 DrawCall）
  const treeParts = [];
  // 柔和月光草石底座
  treeParts.push({ geo: K.sph(0.24 * sc, 10, 6), pos: [0, 0.012, 0], scale: [1.08, 0.2, 1.05], color: 0x6ea684 });

  // 优雅弯曲的银白主干与分枝（向左上方优雅弧拱，把右下方空间留给捣药玉兔！）
  const trunkPts = [
    [-0.10 * sc, 0.01, -0.05],
    [-0.13 * sc, 0.18 * sc, -0.05],
    [-0.08 * sc, 0.38 * sc, -0.02],
    [0.03 * sc, 0.52 * sc, 0.01],
    [0.14 * sc, 0.49 * sc, 0.03],
  ];
  const trunkGeo = tubeGeo(trunkPts, 0.025 * sc, 14, 6, 0.58);
  const silverCol = (_x, y, _z, _nx, _ny, _nz, out) => {
    const u = Math.max(0, Math.min(1, y / (0.55 * sc)));
    _cA.setHex(0xc8d4e8);
    _cB.setHex(0xf4f8ff);
    out.copy(_cA).lerp(_cB, u);
  };
  treeParts.push({ geo: trunkGeo, color: silverCol, localColor: true });

  const subBranches = [];
  if (stage >= 2) {
    const b1 = tubeGeo([[-0.10 * sc, 0.30 * sc, -0.03], [-0.19 * sc, 0.40 * sc, 0.02], [-0.22 * sc, 0.44 * sc, 0.04]], 0.014 * sc, 8, 5, 0.45);
    const b2 = tubeGeo([[-0.02 * sc, 0.46 * sc, -0.01], [-0.04 * sc, 0.57 * sc, -0.05], [0.02 * sc, 0.61 * sc, -0.06]], 0.012 * sc, 8, 5, 0.45);
    subBranches.push(b1, b2);
    treeParts.push({ geo: b1, color: 0xe6effc });
    treeParts.push({ geo: b2, color: 0xeff5ff });
  }

  // 小星星形状的叶子（轻量软陶倒角五角星，薄荷银蓝渐变！）
  const starLeafGeo = makeStarLeafGeo(0.052 * sc, 0.024 * sc, 0.012 * sc);
  const leafSpots = stage === 1
    ? [[-0.07, 0.25, -0.01], [0.02, 0.34, 0.01], [0.09, 0.32, 0.03]]
    : stage === 2
      ? [[-0.18, 0.37, 0.03], [-0.12, 0.43, -0.02], [-0.04, 0.49, 0.04], [0.04, 0.52, -0.03], [0.12, 0.46, 0.04], [-0.02, 0.36, -0.06]]
      : [
          [-0.22, 0.45, 0.05], [-0.16, 0.42, -0.05], [-0.14, 0.50, 0.03], [-0.07, 0.56, -0.03],
          [0.01, 0.61, -0.05], [0.07, 0.57, 0.04], [0.15, 0.52, -0.02], [0.20, 0.47, 0.04],
          [-0.19, 0.34, 0.06], [-0.09, 0.36, 0.06], [0.08, 0.46, -0.06], [-0.02, 0.52, 0.06],
        ];
  leafSpots.forEach(([lx, ly, lz], i) => {
    const col = i % 3 === 0 ? 0xa3f0dc : i % 3 === 1 ? 0xc7e8ff : 0xd8f7d6;
    treeParts.push({
      geo: starLeafGeo,
      pos: [lx * sc, ly * sc, lz * sc],
      rot: [0.35 + (i % 3) * 0.3, i * 0.9, (i % 2 ? 0.3 : -0.3)],
      scale: 0.82 + (i % 3) * 0.14,
      color: col,
    });
  });

  // 树下青玉石药臼（圆润石臼 + 发光桂花泥）
  const mortarX = 0.11 * sc;
  const mortarZ = 0.09 * sc;
  treeParts.push({ geo: K.cyl(0.056 * sc, 0.042 * sc, 0.075 * sc, 12), pos: [mortarX, 0.042 * sc, mortarZ], color: 0xb7d4d8 });
  treeParts.push({ geo: K.tor(0.052 * sc, 0.011 * sc, 12), pos: [mortarX, 0.078 * sc, mortarZ], rot: [Math.PI / 2, 0, 0], color: 0xd6ecef });
  treeParts.push({ geo: K.sph(0.042 * sc, 10, 6), pos: [mortarX, 0.072 * sc, mortarZ], scale: [1, 0.38, 1], color: 0xffe699 });

  sway.add(mergeParts(treeParts, clayM));
  starLeafGeo.dispose();
  trunkGeo.dispose();
  for (const b of subBranches) b.dispose();

  // ---- 2) 月牙形果实（奶黄色 + 淡淡环形山凹痕；巨型进化为接近满月的大圆月！）（1 DrawCall）
  const moonMat = K.toon(0xffffff, { emissive: 0xffdf80, emissiveIntensity: 0.16, roughness: 0.65, noBrush: false }).clone();
  moonMat.vertexColors = true;
  const moonParts = [];
  const moonPos = [0.13 * sc, (mature ? 0.39 : 0.33) * sc, 0.04 * sc];
  const mainFullness = (mature && giant) ? 0.94 : 0.34;
  const mainMoonR = (mature ? (giant ? 0.118 : 0.108) : stage === 2 ? 0.075 : 0.045) * sc;
  const moonGeo = makeMoonFruitGeo(mainMoonR, mainFullness);
  // 奶黄色 + 表面淡淡环形山凹痕着色 + 立体微环浮雕
  const craterCenters = [
    [-0.035, 0.032, 0.04, 0.028],
    [0.018, -0.025, 0.04, 0.022],
    [-0.012, -0.052, 0.035, 0.018],
    [-0.055, -0.008, 0.032, 0.020],
  ];
  const moonColor = (x, y, z, _nx, _ny, _nz, out) => {
    _cA.setHex(0xfff1b8); // 奶黄月光色
    _cB.setHex(0xf5cf72); // 柔暖月黄阴影
    out.copy(_cA).lerp(_cB, Math.max(0, Math.min(1, 0.45 - y * 3.5)));
    for (const [cx, cy, _cz, cr] of craterCenters) {
      const d = Math.hypot(x - cx * (mainMoonR / 0.108), y - cy * (mainMoonR / 0.108));
      if (d < cr) {
        // 环形山凹痕内侧浅暖褐、边缘亮奶黄
        const k = 1 - d / cr;
        out.lerp(new THREE.Color(0xd9a84e), k * 0.42);
      }
    }
  };
  moonParts.push({ geo: K.cyl(0.005, 0.005, 0.055 * sc, 5), pos: [moonPos[0], moonPos[1] + mainMoonR * 0.92, moonPos[2]], color: 0xe6effc });
  moonParts.push({
    geo: moonGeo,
    pos: moonPos,
    rot: [0, 0.25, -0.18],
    color: moonColor,
    localColor: true,
  });
  // 环形山微凹边环（精确贴合在月牙实心弧面 / 满月正面，绝不悬空在凹口！）
  if (mature) {
    const frontZ = moonPos[2] + (giant ? mainMoonR * 0.82 : mainMoonR * 0.28);
    if (giant) {
      // 接近满月的大圆月：两处柔和月海环形山
      moonParts.push({ geo: K.tor(0.026 * sc, 0.005 * sc, 12), pos: [moonPos[0] - 0.035 * sc, moonPos[1] + 0.026 * sc, frontZ], color: 0xe6b85c });
      moonParts.push({ geo: K.tor(0.018 * sc, 0.004 * sc, 10), pos: [moonPos[0] + 0.025 * sc, moonPos[1] - 0.032 * sc, frontZ], color: 0xe6b85c });
      moonParts.push({ geo: K.tor(0.013 * sc, 0.0035 * sc, 10), pos: [moonPos[0] - 0.01 * sc, moonPos[1] - 0.052 * sc, frontZ - 0.005], color: 0xe6b85c });
    } else {
      // 月牙实心弧体在右侧圆弧（x > 0.02），环形山轻柔贴附在实心弯月肉上
      moonParts.push({ geo: K.tor(0.016 * sc, 0.0038 * sc, 10), pos: [moonPos[0] + 0.038 * sc, moonPos[1] + 0.024 * sc, frontZ], color: 0xe6b85c });
      moonParts.push({ geo: K.tor(0.012 * sc, 0.0032 * sc, 10), pos: [moonPos[0] + 0.044 * sc, moonPos[1] - 0.022 * sc, frontZ], color: 0xe6b85c });
    }
    // 侧枝挂 1 颗小副月牙
    const miniMoon = makeMoonFruitGeo(0.055 * sc, 0.34);
    moonParts.push({ geo: miniMoon, pos: [-0.21 * sc, 0.39 * sc, 0.05 * sc], rot: [0, -0.3, 0.22], color: 0xfff3c4 });
    miniMoon.dispose();
  }
  moonGeo.dispose();
  // 发光月果不投黑影，避免夜间遮暗树下小玉兔的脸
  const moonMesh = mergeParts(moonParts, moonMat, { castShadow: false });
  moonMesh.userData.body = true;
  sway.add(moonMesh);

  // ---- 3) 树下软陶小玉兔（坐姿本体 + 巨型多一只小兔子！带柔和月光反光材质）（1 DrawCall）
  const rabbitClayM = makeClayVC(K, { emissive: 0xfff3d4, emissiveIntensity: 0.02 });
  const earsG = new THREE.Group();
  const pestleG = new THREE.Group();
  if (stage >= 2) {
    const bx = 0.01 * sc;
    const bz = 0.08 * sc;
    const rabbitParts = [];
    // 圆滚滚玉兔身体 + 小圆尾 + 乖巧圆头 + 红眼睛 + 粉腮红
    rabbitParts.push({ geo: K.sph(0.068 * sc, 14, 10), pos: [bx, 0.072 * sc, bz], scale: [1.02, 1.12, 0.96], color: 0xfffaf5 });
    rabbitParts.push({ geo: K.sph(0.028 * sc, 8, 6), pos: [bx - 0.062 * sc, 0.048 * sc, bz - 0.015], color: 0xffffff }); // 小圆尾
    rabbitParts.push({ geo: K.sph(0.056 * sc, 14, 10), pos: [bx + 0.012 * sc, 0.155 * sc, bz + 0.008], scale: [1.05, 0.96, 0.98], color: 0xfffcf8 });
    // 红宝石小圆眼 + 粉嫩小鼻 + 粉腮红（面向药臼略朝前右）
    rabbitParts.push({ geo: K.sph(0.011 * sc, 8, 6), pos: [bx + 0.052 * sc, 0.162 * sc, bz + 0.036 * sc], color: 0xe63956 });
    rabbitParts.push({ geo: K.sph(0.011 * sc, 8, 6), pos: [bx + 0.032 * sc, 0.162 * sc, bz + 0.054 * sc], color: 0xe63956 });
    rabbitParts.push({ geo: K.sph(0.0045 * sc, 6, 4), pos: [bx + 0.056 * sc, 0.166 * sc, bz + 0.04 * sc], color: 0xffffff });
    rabbitParts.push({ geo: K.sph(0.0045 * sc, 6, 4), pos: [bx + 0.036 * sc, 0.166 * sc, bz + 0.058 * sc], color: 0xffffff });
    rabbitParts.push({ geo: K.sph(0.008 * sc, 6, 5), pos: [bx + 0.056 * sc, 0.15 * sc, bz + 0.05 * sc], color: 0xff8fab });
    rabbitParts.push({ geo: K.sph(0.015 * sc, 6, 5), pos: [bx + 0.05 * sc, 0.142 * sc, bz + 0.025 * sc], scale: [1.1, 0.6, 0.5], color: 0xffb3c6 });
    rabbitParts.push({ geo: K.sph(0.015 * sc, 6, 5), pos: [bx + 0.015 * sc, 0.142 * sc, bz + 0.055 * sc], scale: [1.1, 0.6, 0.5], color: 0xffb3c6 });
    // 小脚丫
    rabbitParts.push({ geo: K.sph(0.024 * sc, 8, 6), pos: [bx + 0.038 * sc, 0.025 * sc, bz + 0.035 * sc], scale: [1.3, 0.65, 0.9], color: 0xfff5ee });

    // 巨型形态专属：玉兔旁边多一只软萌小兔子仰望满月！
    if (mature && giant) {
      const sbx = -0.145 * sc;
      const sbz = 0.105 * sc;
      rabbitParts.push({ geo: K.sph(0.048 * sc, 12, 10), pos: [sbx, 0.052 * sc, sbz], scale: [1.0, 1.08, 0.96], color: 0xfff5f8 });
      rabbitParts.push({ geo: K.sph(0.04 * sc, 12, 10), pos: [sbx + 0.006, 0.112 * sc, sbz + 0.005], color: 0xfff8fa });
      rabbitParts.push({ geo: K.sph(0.02 * sc, 8, 6), pos: [sbx - 0.042 * sc, 0.036 * sc, sbz - 0.01], color: 0xffffff });
      // 小兔长耳朵 + 红眼睛
      for (const s of [-1, 1]) {
        rabbitParts.push({ geo: K.caps(0.012 * sc, 0.046 * sc, 8), pos: [sbx + s * 0.018 * sc, 0.168 * sc, sbz], rot: [0.1, 0, -s * 0.25], color: 0xfff8fa });
        rabbitParts.push({ geo: K.caps(0.007 * sc, 0.032 * sc, 6), pos: [sbx + s * 0.018 * sc, 0.168 * sc, sbz + 0.008 * sc], rot: [0.1, 0, -s * 0.25], color: 0xffb3c6 });
      }
      rabbitParts.push({ geo: K.sph(0.008 * sc, 6, 5), pos: [sbx + 0.022 * sc, 0.118 * sc, sbz + 0.034 * sc], color: 0xe63956 });
      rabbitParts.push({ geo: K.sph(0.008 * sc, 6, 5), pos: [sbx - 0.004 * sc, 0.118 * sc, sbz + 0.038 * sc], color: 0xe63956 });
    }
    sway.add(mergeParts(rabbitParts, rabbitClayM));

    // ---- 4) 玉兔可抖动的长耳朵（1 DrawCall）
    earsG.position.set(bx + 0.01 * sc, 0.198 * sc, bz + 0.004);
    const earParts = [];
    for (const s of [-1, 1]) {
      earParts.push({ geo: K.caps(0.016 * sc, 0.068 * sc, 8), pos: [s * 0.024 * sc, 0.042 * sc, 0], rot: [-0.12, 0.3, -s * 0.24], color: 0xfffcf8 });
      earParts.push({ geo: K.caps(0.009 * sc, 0.05 * sc, 6), pos: [s * 0.024 * sc, 0.04 * sc, 0.011 * sc], rot: [-0.12, 0.3, -s * 0.24], color: 0xffafc8 });
    }
    earsG.add(mergeParts(earParts, rabbitClayM));
    sway.add(earsG);

    // ---- 5) 玉兔前爪 + 小木杵（上下有节奏捣药！）（1 DrawCall）
    if (mature) {
      pestleG.position.set(bx + 0.045 * sc, 0.105 * sc, bz + 0.012);
      const pesParts = [
        // 双前爪
        { geo: K.caps(0.016 * sc, 0.038 * sc, 8), pos: [0.02 * sc, -0.005, 0.022 * sc], rot: [0.2, 0, -1.1], color: 0xfffaf5 },
        { geo: K.caps(0.016 * sc, 0.038 * sc, 8), pos: [0.024 * sc, -0.005, -0.016 * sc], rot: [-0.2, 0, -1.1], color: 0xfffaf5 },
        // 暖木小药杵
        { geo: K.caps(0.012 * sc, 0.095 * sc, 8), pos: [0.055 * sc, 0.005, 0.004], rot: [0, 0, -0.22], color: 0xd49a6a },
        { geo: K.sph(0.017 * sc, 8, 6), pos: [0.065 * sc, -0.042 * sc, 0.004], color: 0xbd8152 },
      ];
      pestleG.add(mergeParts(pesParts, rabbitClayM));
      sway.add(pestleG);
    }
  }

  // ---- 6) 常驻梦幻星尘 + 捣药桂花星粉（InstancedMesh 22 颗，1 DrawCall）
  const NS = mature ? 22 : 6;
  const starMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const dust = new THREE.InstancedMesh(K.octa(0.014), starMat, NS);
  dust.frustumCulled = false;
  const dc = new THREE.Color();
  const dCols = [0xfff3bf, 0xc7e8ff, 0xffe066, 0xe8d5ff];
  for (let i = 0; i < NS; i++) dust.setColorAt(i, dc.setHex(dCols[i % dCols.length]));
  if (dust.instanceColor) dust.instanceColor.needsUpdate = true;
  root.add(dust);

  // ---- 7) 夜间柔和月光晕（1 DrawCall）
  const halo = K.halo(0xfff0b8, 1.12, 0.03);
  halo.position.set(moonPos[0], moonPos[1], moonPos[2]);
  root.add(halo);
  root.userData.billboards.push(halo);

  const dummy = new THREE.Object3D();
  ctx.customAnim = (t, seed, _cam, night = 0) => {
    // 玉兔一下一下轻快捣药（带敲击弹性停顿）
    const beat = (t * 2.4 + seed) % 1;
    // 0..0.38 抬起，0.38..0.62 落下捣实，0.62..1.0 缓冲
    let pound = 0;
    if (beat < 0.42) pound = Math.sin((beat / 0.42) * Math.PI * 0.5);
    else if (beat < 0.65) pound = Math.cos(((beat - 0.42) / 0.23) * Math.PI * 0.5);
    pestleG.rotation.z = pound * 0.44 - 0.12;
    pestleG.position.y = (0.105 + pound * 0.025) * sc;

    // 玉兔长耳朵偶尔抖一抖
    const earCyc = ((t + seed * 1.7) % 3.8) / 3.8;
    earsG.rotation.z = earCyc < 0.15 ? Math.sin((earCyc / 0.15) * TAU * 2) * 0.24 : Math.sin(t * 1.6 + seed) * 0.04;

    // 夜间月牙果柔和月光自发光 + 树下小玉兔沐浴温柔月光反光 + 星尘更璀璨
    moonMat.emissiveIntensity = 0.14 + night * 1.12 + 0.10 * Math.sin(t * 2.0 + seed);
    rabbitClayM.emissiveIntensity = 0.02 + night * 0.24;
    halo.material.opacity = 0.02 + night * 0.34;

    const hitPulse = beat > 0.58 && beat < 0.92 ? Math.sin(((beat - 0.58) / 0.34) * Math.PI) : 0;
    for (let i = 0; i < NS; i++) {
      if (mature && i < 4) {
        // 4 颗从药臼蹦出的桂花星粉
        const a = (i / 4) * TAU + t * 0.8;
        dummy.position.set(mortarX + Math.cos(a) * 0.05 * hitPulse, 0.085 + hitPulse * 0.095, mortarZ + Math.sin(a) * 0.05 * hitPulse);
        dummy.scale.setScalar(Math.max(0.0001, hitPulse * 0.78 * (0.85 + night * 0.55)));
      } else {
        // 周围缓慢盘旋飘浮的细小星尘
        const a = t * (0.34 + (i % 4) * 0.08) + (i / NS) * TAU + seed;
        const u = (t * 0.12 + i / NS) % 1;
        const rr = 0.26 + Math.sin(t * 1.2 + i * 1.7) * 0.08;
        const tw = 0.45 + 0.55 * Math.sin(t * 3.2 + i * 2.3);
        dummy.position.set(Math.cos(a) * rr, 0.12 + u * 0.56, Math.sin(a) * rr);
        dummy.scale.setScalar(Math.max(0.0001, tw * Math.sin(u * Math.PI) * (0.62 + night * 0.72)));
      }
      dummy.rotation.set(t * 1.5 + i, t * 2.1, 0);
      dummy.updateMatrix();
      dust.setMatrixAt(i, dummy.matrix);
    }
    dust.instanceMatrix.needsUpdate = true;
  };
}

// =========================================================================
// 主构建与动画入口
// =========================================================================
const MYSTERY_BUILDERS = {
  marshmallow_shroom: buildMarshmallowShroom,
  bubble_lily:        buildBubbleLily,
  windchime_gourd:    buildWindchimeGourd,
  catpaw_berry:       buildCatpawBerry,
  hourglass_flower:   buildHourglassFlower,
  balloon_fruit:      buildBalloonFruit,
  firework_cactus:    buildFireworkCactus,
  moon_rabbit:        buildMoonRabbit,
};

export function isMysteryCropId(id) {
  return !!MYSTERY_BUILDERS[id];
}

/**
 * 构建神秘专属植物（支持 stage 1/2/3、giant 巨型形态含神话专属加料）。
 * 返回与 buildCrop 兼容的 THREE.Group（含 userData.sway / userData.customAnim / userData.billboards）。
 */
export function buildMysteryCrop(K, id, { stage = 3, giant = false } = {}) {
  const root = new THREE.Group();
  root.userData.kind = 'mystery_crop';
  root.userData.cropId = id;
  root.userData.stage = stage;
  root.userData.giant = !!giant;

  const sway = new THREE.Group();
  root.add(sway);
  root.userData.sway = sway;
  root.userData.billboards = [];

  const builder = MYSTERY_BUILDERS[id];
  if (!builder) return root;

  const ctx = { K, id, stage: Math.max(1, Math.min(3, stage | 0)), giant: !!giant && stage >= 3, sway, root, customAnim: null };
  builder(ctx);
  root.userData.customAnim = ctx.customAnim;

  // 巨型整体放大（在保留神话专属造型加料的同时突出巨型体量感）
  if (ctx.giant) {
    sway.scale.setScalar(1.48);
  }
  return root;
}

/** 驱动神秘专属植物或神秘幼苗的逐帧动画（支持 nightFactor 0~1 驱动夜间微光） */
export function animateMysteryCrop(group, t, seed = 0, camera = null, night = 0) {
  const ud = group.userData;
  if (ud.sway) {
    ud.sway.rotation.z = (ud.sway.userData.baseZ ??= ud.sway.rotation.z) + Math.sin(t * 1.55 + seed * 1.7) * 0.026;
    ud.sway.rotation.x = (ud.sway.userData.baseX ??= ud.sway.rotation.x) + Math.sin(t * 1.2 + seed) * 0.018;
  }
  if (ud.customAnim) ud.customAnim(t, seed, camera, night);
  if (camera && ud.billboards) {
    for (const b of ud.billboards) b.quaternion.copy(camera.quaternion);
  }
}

/** 统计单株植物的实际 DrawCall 与三角面数（用于第 55 条硬性预算自检） */
export function inspectCropBudget(group) {
  let drawCalls = 0;
  let triangles = 0;
  group.traverse((o) => {
    if (!o.isMesh) return;
    drawCalls += 1;
    const g = o.geometry;
    if (!g) return;
    const baseTris = g.index ? g.index.count / 3 : (g.attributes.position ? g.attributes.position.count / 3 : 0);
    const mult = o.isInstancedMesh ? o.count : 1;
    triangles += Math.round(baseTris * mult);
  });
  return { drawCalls, triangles };
}
