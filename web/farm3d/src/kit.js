// 萌宠小农场 3D 卡通资产 · 共用建模工具（Three.js r170 · stroked-toon）
// 全部几何体程序化生成，零外部模型 / 贴图文件；材质与几何体按参数缓存复用。
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';

export const CAM_AZIMUTH = 38 * Math.PI / 180;
export const CAM_DIR = new THREE.Vector3(Math.sin(CAM_AZIMUTH), 0, Math.cos(CAM_AZIMUTH));
export const TAU = Math.PI * 2;

export function hex(c) {
  return typeof c === 'string' ? parseInt(c.replace('#', ''), 16) : c;
}

export function lerpHex(a, b, t) {
  const ca = new THREE.Color(hex(a));
  const cb = new THREE.Color(hex(b));
  return ca.lerp(cb, t).getHex();
}

export function isGreenish(c) {
  const hsl = {};
  new THREE.Color(hex(c)).getHSL(hsl);
  const deg = hsl.h * 360;
  return deg >= 70 && deg <= 175 && hsl.s > 0.25 && hsl.l > 0.18 && hsl.l < 0.75;
}

// 确定性伪随机（同一 seed 永远同一结果，便于逐帧冻结比对）
export function rand(seed) {
  const x = Math.sin(seed * 127.1 + 311.7) * 43758.5453;
  return x - Math.floor(x);
}

export function makeKit(look) {
  const mats = new Map();
  const geos = new Map();

  function toon(c, opts = {}) {
    const key = 't' + hex(c) + JSON.stringify(opts);
    let m = mats.get(key);
    if (!m) {
      const o = { ...opts };
      if (o.emissive != null) o.emissive = hex(o.emissive);
      m = look.toon(hex(c), o);
      mats.set(key, m);
    }
    return m;
  }

  function flat(c, opts = {}) {
    const key = 'f' + hex(c) + JSON.stringify(opts);
    let m = mats.get(key);
    if (!m) {
      m = look.flat(hex(c), opts);
      mats.set(key, m);
    }
    return m;
  }

  function geo(key, make) {
    let g = geos.get(key);
    if (!g) {
      g = make();
      geos.set(key, g);
    }
    return g;
  }

  const sph = (r, ws = 18, hs = 14) => geo(`s${r}|${ws}|${hs}`, () => new THREE.SphereGeometry(r, ws, hs));
  const hemi = (r, ws = 18) => geo(`h${r}|${ws}`, () => new THREE.SphereGeometry(r, ws, 9, 0, TAU, 0, Math.PI / 2));
  const box = (w, h, d, r = 0.04) => {
    const rr = Math.max(0.002, Math.min(r, w / 2 - 0.002, h / 2 - 0.002, d / 2 - 0.002));
    return geo(`b${w}|${h}|${d}|${rr}`, () => new RoundedBoxGeometry(w, h, d, 3, rr));
  };
  const cyl = (rt, rb, h, s = 18) => geo(`c${rt}|${rb}|${h}|${s}`, () => new THREE.CylinderGeometry(rt, rb, h, s));
  const cone = (r, h, s = 16) => geo(`k${r}|${h}|${s}`, () => new THREE.ConeGeometry(r, h, s));
  const caps = (r, l, s = 12) => geo(`p${r}|${l}|${s}`, () => new THREE.CapsuleGeometry(r, l, 4, s));
  const tor = (R, r, s = 28, arc = TAU) => geo(`o${R}|${r}|${s}|${arc}`, () => new THREE.TorusGeometry(R, r, 8, s, arc));
  const octa = (r) => geo(`q${r}`, () => new THREE.OctahedronGeometry(r, 0));
  const disc = (r, s = 28, start = 0, len = TAU) => geo(`d${r}|${s}|${start}|${len}`, () => {
    const g = new THREE.CircleGeometry(r, s, start, len);
    g.rotateX(-Math.PI / 2);
    return g;
  });
  const star = (ro, ri, depth, pts = 5) => geo(`*${ro}|${ri}|${depth}|${pts}`, () => {
    const shape = new THREE.Shape();
    for (let i = 0; i < pts * 2; i++) {
      const a = Math.PI / 2 + (i * Math.PI) / pts;
      const r = i % 2 === 0 ? ro : ri;
      const x = Math.cos(a) * r;
      const y = Math.sin(a) * r;
      if (i === 0) shape.moveTo(x, y); else shape.lineTo(x, y);
    }
    shape.closePath();
    const g = new THREE.ExtrudeGeometry(shape, {
      depth, bevelEnabled: true, bevelThickness: depth * 0.35, bevelSize: ro * 0.12, bevelSegments: 2, steps: 1,
    });
    g.center();
    return g;
  });
  const lathe = (key, pts, s = 28) => geo(`l${key}`, () => new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(x, y)), s));

  function mesh(g, m, x = 0, y = 0, z = 0, { s, r, shadow = true } = {}) {
    const o = new THREE.Mesh(g, m);
    o.position.set(x, y, z);
    if (s != null) {
      if (typeof s === 'number') o.scale.setScalar(s);
      else o.scale.set(s[0], s[1], s[2]);
    }
    if (r) o.rotation.set(r[0], r[1], r[2]);
    o.castShadow = shadow;
    o.receiveShadow = true;
    return o;
  }

  // 叶片：沿 pivot 局部 +Y 伸出的扁椭球；tilt 为离开竖直方向的倾角，yaw 为水平朝向
  function leaf(parent, m, len, wid, yaw, tilt, y = 0, x = 0, z = 0) {
    const pivot = new THREE.Group();
    pivot.position.set(x, y, z);
    pivot.rotation.order = 'YXZ';
    pivot.rotation.y = yaw;
    pivot.rotation.x = tilt;
    const l = mesh(sph(0.5, 14, 10), m, 0, len / 2, 0, { s: [wid, len, wid * 0.28] });
    pivot.add(l);
    parent.add(pivot);
    return pivot;
  }

  // 柔和接触阴影（径向渐变圆片，无描边）
  let shadowTex = null;
  function contactShadow(r, opacity = 0.32) {
    if (!shadowTex) {
      const cv = document.createElement('canvas');
      cv.width = cv.height = 64;
      const ctx = cv.getContext('2d');
      const grd = ctx.createRadialGradient(32, 32, 2, 32, 32, 31);
      grd.addColorStop(0, 'rgba(40,30,20,1)');
      grd.addColorStop(1, 'rgba(40,30,20,0)');
      ctx.fillStyle = grd;
      ctx.fillRect(0, 0, 64, 64);
      shadowTex = new THREE.CanvasTexture(cv);
    }
    const m = new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity, depthWrite: false });
    m.userData.outlineParameters = { visible: false };
    const o = new THREE.Mesh(disc(r, 24), m);
    o.position.y = 0.004;
    o.renderOrder = 1;
    return o;
  }

  // 光晕（加色混合，逐帧朝向镜头）
  let haloTex = null;
  function halo(c, size, opacity = 0.7) {
    if (!haloTex) {
      const cv = document.createElement('canvas');
      cv.width = cv.height = 64;
      const ctx = cv.getContext('2d');
      const grd = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
      grd.addColorStop(0, 'rgba(255,255,255,1)');
      grd.addColorStop(0.35, 'rgba(255,255,255,0.45)');
      grd.addColorStop(1, 'rgba(255,255,255,0)');
      ctx.fillStyle = grd;
      ctx.fillRect(0, 0, 64, 64);
      haloTex = new THREE.CanvasTexture(cv);
    }
    const m = new THREE.MeshBasicMaterial({
      map: haloTex, color: hex(c), transparent: true, opacity, depthWrite: false, blending: THREE.AdditiveBlending,
    });
    m.userData.outlineParameters = { visible: false };
    const o = new THREE.Mesh(geo('haloPlane', () => new THREE.PlaneGeometry(1, 1)), m);
    o.scale.setScalar(size);
    o.userData.billboard = true;
    o.castShadow = false;
    o.receiveShadow = false;
    return o;
  }

  function textPlane(text, { w = 1, h = 0.4, color = '#5C3D2E', bg = null, font = 'bold 54px sans-serif' } = {}) {
    const cv = document.createElement('canvas');
    cv.width = 256;
    cv.height = Math.round(256 * (h / w));
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    const m = new THREE.MeshBasicMaterial({ map: tex, transparent: true });
    m.userData.outlineParameters = { visible: false };
    const o = new THREE.Mesh(new THREE.PlaneGeometry(w, h), m);
    o.userData.setText = (t) => {
      const ctx = cv.getContext('2d');
      ctx.clearRect(0, 0, cv.width, cv.height);
      if (bg) {
        ctx.fillStyle = bg;
        ctx.fillRect(0, 0, cv.width, cv.height);
      }
      ctx.fillStyle = color;
      ctx.font = font;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(t, cv.width / 2, cv.height / 2 + 2);
      tex.needsUpdate = true;
    };
    o.userData.setText(text);
    o.castShadow = false;
    return o;
  }

  // 萌系五官：沿镜头方向贴在球形主体正面
  function face(parent, cx, cy, cz, r, { blush = 0xff8fa3 } = {}) {
    const g = new THREE.Group();
    const d = CAM_DIR;
    const side = new THREE.Vector3(d.z, 0, -d.x);
    const eyeM = toon(0x2b2522, { outline: false });
    const hiM = flat(0xffffff);
    const blushM = flat(blush, { transparent: true, opacity: 0.75 });
    for (const sgn of [-1, 1]) {
      const p = new THREE.Vector3(cx, cy + r * 0.12, cz)
        .addScaledVector(d, r * 0.9)
        .addScaledVector(side, sgn * r * 0.34);
      const e = mesh(sph(r * 0.14, 12, 10), eyeM, p.x, p.y, p.z, { shadow: false });
      e.scale.set(1, 1.15, 0.7);
      e.lookAt(p.clone().add(d));
      e.userData.eye = true;
      g.add(e);
      const h = mesh(sph(r * 0.05, 8, 6), hiM, p.x + d.x * r * 0.08 - side.x * r * 0.04, p.y + r * 0.05, p.z + d.z * r * 0.08 - side.z * r * 0.04, { shadow: false });
      g.add(h);
      const b = new THREE.Vector3(cx, cy - r * 0.12, cz).addScaledVector(d, r * 0.86).addScaledVector(side, sgn * r * 0.6);
      const bm = mesh(sph(r * 0.13, 10, 8), blushM, b.x, b.y, b.z, { s: [1, 0.55, 0.35], shadow: false });
      bm.lookAt(b.clone().add(d));
      g.add(bm);
    }
    const mp = new THREE.Vector3(cx, cy - r * 0.1, cz).addScaledVector(d, r * 0.97);
    const mouth = mesh(tor(r * 0.11, r * 0.028, 10, Math.PI), eyeM, mp.x, mp.y, mp.z, { shadow: false });
    mouth.lookAt(mp.clone().add(d));
    mouth.rotateZ(Math.PI);
    g.add(mouth);
    parent.add(g);
    return g;
  }

  return { toon, flat, geo, sph, hemi, box, cyl, cone, caps, tor, octa, disc, star, lathe, mesh, leaf, contactShadow, halo, textPlane, face };
}
