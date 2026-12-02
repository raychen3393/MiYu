// 萌宠小农场 3D 资产 · 共用建模工具（升级版：支持 Stylized Low Poly 雕刻冷暖面着色 + 真实 3D 弯月）
import * as THREE from 'three';
import { RoundedBoxGeometry } from 'three/addons/geometries/RoundedBoxGeometry.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

// 静态物件合批：同材质、同阴影标记的静态不透明网格合并成一个，大幅降低 DrawCall
export function bakeStatic(group, minCount = 4) {
  group.updateMatrixWorld(true);
  const inv = new THREE.Matrix4().copy(group.matrixWorld).invert();
  const buckets = new Map();
  const drop = [];
  const tmpM = new THREE.Matrix4();
  group.traverse(o => {
    if (!o.isMesh || o.isInstancedMesh || Array.isArray(o.material) || o.material.transparent) return;
    if (o.userData.twinkle != null || o.userData.noBake || o.userData.billboard) return;
    const g = o.geometry.clone().applyMatrix4(tmpM.multiplyMatrices(inv, o.matrixWorld));
    const key = o.material.uuid + '|' + Object.keys(g.attributes).sort().join(',') + (g.index ? '|i' : '|n') + (o.castShadow ? '|c1' : '|c0');
    if (!buckets.has(key)) buckets.set(key, { mat: o.material, list: [], cast: o.castShadow });
    buckets.get(key).list.push(g);
    drop.push(o);
  });
  if (drop.length < minCount) return group;
  for (const o of drop) o.parent.remove(o);
  for (const { mat, list, cast } of buckets.values()) {
    const merged = mergeGeometries(list, false);
    list.forEach(x => x.dispose());
    if (!merged) continue;
    const m = new THREE.Mesh(merged, mat);
    m.castShadow = cast;
    m.receiveShadow = true;
    group.add(m);
  }
  return group;
}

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

  const LP = !!look.lowPoly;
  const STYLIZED = !!look.stylized;
  const CLAY = !!look.clay;

  // Low Poly 雕刻面着色：在 stylized 下结合三角面法线朝向，向阳顶面微暖微亮、底面微冷微沉，模拟美术厚涂笔触与微 AO
  const _va = new THREE.Vector3();
  const _vb = new THREE.Vector3();
  const _vc = new THREE.Vector3();
  const _e1 = new THREE.Vector3();
  const _e2 = new THREE.Vector3();
  const _fn = new THREE.Vector3();

  function facetize(g, key) {
    const n = g.index ? g.toNonIndexed() : g;
    if (n !== g) g.dispose();
    const pos = n.attributes.position;
    const cnt = pos.count;
    const col = new Float32Array(cnt * 3);
    let h = 0;
    for (let i = 0; i < key.length; i++) h = (h * 31 + key.charCodeAt(i)) | 0;
    for (let f = 0; f < cnt; f += 3) {
      if (STYLIZED && f + 2 < cnt) {
        _va.fromBufferAttribute(pos, f);
        _vb.fromBufferAttribute(pos, f + 1);
        _vc.fromBufferAttribute(pos, f + 2);
        _e1.subVectors(_vb, _va);
        _e2.subVectors(_vc, _va);
        _fn.crossVectors(_e1, _e2).normalize();
        const up = _fn.y; // -1..1
        const jitter = (rand(h * 0.001 + f * 0.37) - 0.5) * 0.085;
        const base = 0.96 + up * 0.065 + jitter;
        const r = Math.min(1.08, Math.max(0.82, base + up * 0.022));
        const gg = Math.min(1.07, Math.max(0.82, base + up * 0.006));
        const b = Math.min(1.08, Math.max(0.83, base - up * 0.025 + (up < 0 ? 0.02 : 0)));
        for (let k = 0; k < 3; k++) col.set([r, gg, b], (f + k) * 3);
      } else {
        const v = 0.955 + rand(h * 0.001 + f * 0.37) * 0.075;
        for (let k = 0; k < 3 && f + k < cnt; k++) col.set([v, v, v * 0.995], (f + k) * 3);
      }
    }
    n.setAttribute('color', new THREE.BufferAttribute(col, 3));
    n.computeVertexNormals();
    return n;
  }

  function geo(key, make) {
    let g = geos.get(key);
    if (!g) {
      g = make();
      if (LP && g.attributes && g.attributes.position) g = facetize(g, key);
      geos.set(key, g);
    }
    return g;
  }

  const seg = (n, lo) => (LP ? Math.max(lo + 1, Math.min(n, Math.round(n * (STYLIZED ? 0.72 : 0.66)))) : n);

  const sph = (r, ws = 18, hs = 14) => { ws = seg(ws, 6); hs = seg(hs, 4); return geo(`s${r}|${ws}|${hs}`, () => new THREE.SphereGeometry(r, ws, hs)); };
  const hemi = (r, ws = 18) => { ws = seg(ws, 7); return geo(`h${r}|${ws}`, () => new THREE.SphereGeometry(r, ws, LP ? 5 : 9, 0, TAU, 0, Math.PI / 2)); };
  const box = (w, h, d, r = 0.04) => {
    const halfMin = Math.min(w, h, d) * 0.44;
    const want = CLAY ? Math.max(r * 2.2, Math.min(w, h, d) * 0.24) : (STYLIZED ? Math.max(r * 1.15, Math.min(w, h, d) * 0.06) : r);
    const rr = Math.max(0.0004, Math.min(want, halfMin));
    return geo(`b${w}|${h}|${d}|${rr.toFixed(4)}`, () => new RoundedBoxGeometry(w, h, d, LP ? 1 : 3, rr));
  };
  const cyl = (rt, rb, h, s = 18) => {
    s = seg(s, 6);
    if (CLAY) {
      const b = Math.min(rt, rb, h / 2) * 0.32;
      if (b > 0.003) {
        return geo(`cr${rt}|${rb}|${h}|${s}`, () => {
          const pts = [new THREE.Vector2(0, -h / 2)];
          const arc = (cx, cy, a0, a1) => { for (let k = 0; k <= 4; k++) { const a = a0 + (a1 - a0) * (k / 4); pts.push(new THREE.Vector2(cx + Math.cos(a) * b, cy + Math.sin(a) * b)); } };
          arc(rb - b, -h / 2 + b, -Math.PI / 2, 0);
          arc(rt - b, h / 2 - b, 0, Math.PI / 2);
          pts.push(new THREE.Vector2(0, h / 2));
          return new THREE.LatheGeometry(pts, s);
        });
      }
    }
    return geo(`c${rt}|${rb}|${h}|${s}`, () => new THREE.CylinderGeometry(rt, rb, h, s));
  };
  const cone = (r, h, s = 16) => { s = s <= 6 ? s : seg(s, 5); return geo(`k${r}|${h}|${s}`, () => new THREE.ConeGeometry(r, h, s)); };
  const caps = (r, l, s = 12) => { s = seg(s, 6); return geo(`p${r}|${l}|${s}`, () => new THREE.CapsuleGeometry(r, l, LP ? 2 : 4, s)); };
  const tor = (R, r, s = 28, arc = TAU) => { s = seg(s, 10); return geo(`o${R}|${r}|${s}|${arc}`, () => new THREE.TorusGeometry(R, r, LP ? 5 : 8, s, arc)); };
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
  // 真实 3D 弯月几何体（星月变异用，各个角度都不穿帮）
  const crescent = (r = 0.085, depth = 0.022) => geo(`moon${r}|${depth}`, () => {
    const shape = new THREE.Shape();
    const outerN = 18;
    const innerN = 14;
    const a0 = -Math.PI * 0.62;
    const a1 = Math.PI * 0.62;
    for (let i = 0; i <= outerN; i++) {
      const a = a0 + (a1 - a0) * (i / outerN);
      const x = Math.cos(a) * r;
      const y = Math.sin(a) * r;
      if (i === 0) shape.moveTo(x, y); else shape.lineTo(x, y);
    }
    for (let i = innerN; i >= 0; i--) {
      const a = a0 + (a1 - a0) * (i / innerN);
      const x = Math.cos(a) * (r * 0.82) + r * 0.34;
      const y = Math.sin(a) * (r * 0.86);
      shape.lineTo(x, y);
    }
    shape.closePath();
    const g = new THREE.ExtrudeGeometry(shape, {
      depth, bevelEnabled: true, bevelThickness: depth * 0.3, bevelSize: r * 0.06, bevelSegments: 1, steps: 1,
    });
    g.center();
    return g;
  });

  const lathe = (key, pts, s = 28) => { s = seg(s, 10); return geo(`l${key}|${s}`, () => new THREE.LatheGeometry(pts.map(([x, y]) => new THREE.Vector2(x, y)), s)); };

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

  let shadowTex = null;
  function contactShadow(r, opacity = 0.34) {
    if (!shadowTex) {
      const cv = document.createElement('canvas');
      cv.width = cv.height = 64;
      const ctx = cv.getContext('2d');
      const grd = ctx.createRadialGradient(32, 32, 2, 32, 32, 31);
      grd.addColorStop(0, 'rgba(30,22,18,1)');
      grd.addColorStop(0.65, 'rgba(30,22,18,0.45)');
      grd.addColorStop(1, 'rgba(30,22,18,0)');
      ctx.fillStyle = grd;
      ctx.fillRect(0, 0, 64, 64);
      shadowTex = new THREE.CanvasTexture(cv);
    }
    const m = new THREE.MeshBasicMaterial({ map: shadowTex, transparent: true, opacity, depthWrite: false });
    m.userData.outlineParameters = { visible: false };
    const o = new THREE.Mesh(disc(r, 24), m);
    o.position.y = 0.005;
    o.renderOrder = 1;
    return o;
  }

  let haloTex = null;
  function halo(c, size, opacity = 0.7) {
    if (!haloTex) {
      const cv = document.createElement('canvas');
      cv.width = cv.height = 64;
      const ctx = cv.getContext('2d');
      const grd = ctx.createRadialGradient(32, 32, 0, 32, 32, 32);
      grd.addColorStop(0, 'rgba(255,255,255,1)');
      grd.addColorStop(0.32, 'rgba(255,255,255,0.48)');
      grd.addColorStop(0.68, 'rgba(255,255,255,0.12)');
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
    cv.width = Math.min(1024, Math.round(512 * Math.max(1, w)));
    cv.height = Math.max(32, Math.round(cv.width * (h / w)));
    const scale = cv.width / 256;
    const fm = /(\d+)px/.exec(font);
    const basePx = fm ? +fm[1] : 54;
    const tex = new THREE.CanvasTexture(cv);
    tex.colorSpace = THREE.SRGBColorSpace;
    tex.anisotropy = 4;
    const m = new THREE.MeshBasicMaterial({ map: tex, transparent: true, toneMapped: false });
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
      let px = Math.min(basePx * scale, cv.height * 0.78);
      ctx.font = font.replace(/\d+px/, `${Math.round(px)}px`);
      while (px > 8 && ctx.measureText && ctx.measureText(t).width > cv.width * 0.92) {
        px *= 0.9;
        ctx.font = font.replace(/\d+px/, `${Math.round(px)}px`);
      }
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText(t, cv.width / 2, cv.height / 2 + px * 0.04);
      tex.needsUpdate = true;
    };
    o.userData.setText(text);
    o.castShadow = false;
    return o;
  }

  function face(parent, cx, cy, cz, r, { blush = 0xff8fa3 } = {}) {
    const g = new THREE.Group();
    const d = CAM_DIR;
    const side = new THREE.Vector3(d.z, 0, -d.x);
    const eyeM = toon(0x2b2522, { outline: false, noBrush: true, roughness: 0.25 });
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

  return {
    LP, STYLIZED, CLAY,
    variantTex: look.variantTex,
    applyEnv: look.applyEnv,
    toon, flat, geo, sph, hemi, box, cyl, cone, caps, tor, octa, disc, star, crescent, lathe,
    mesh, leaf, contactShadow, halo, textPlane, face,
  };
}
