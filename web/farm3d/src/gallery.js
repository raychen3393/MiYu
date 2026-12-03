// 萌宠小农场 · 升级版电影感个人展览馆（最多 24 个展位）
// 升级亮点：
// - 室内暖光 PMREM 环境反射贴图（金属展台金边、黄金/冰晶标本与玻璃柜泛出温润高光）
// - 柔边渐隐丁达尔体积光束 Shader（彻底告别生硬方块光柱）+ 阳光光束中缓缓漂浮的金色微尘
// - 展柜高度按标本真实包围盒自适应（巨型向日葵/玉米再也不戳穿玻璃柜顶）+ 丝绒展示垫 + 精致黄铜细框
import * as THREE from 'three';
import { CROP_BY_ID, buildCrop, animateCrop, variantName } from './crops.js';
import { TAU, rand } from './kit.js';

export const GALLERY_SLOTS = 24;
const COLS = 8;
const ROWS = 3;
const DX = 1.24;
const DZ = 1.82;

export function slotPos(i) {
  const r = Math.floor(i / COLS);
  const c = i % COLS;
  return new THREE.Vector3((c - (COLS - 1) / 2) * DX, 0, (r - (ROWS - 1) / 2) * DZ - 0.18 + r * 0.05);
}

const BEAM_VS = `
  varying vec2 vUv;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  void main(){
    vUv = uv;
    vec4 mvPos = modelViewMatrix * vec4(position, 1.0);
    vNormal = normalize(normalMatrix * normal);
    vViewDir = normalize(-mvPos.xyz);
    gl_Position = projectionMatrix * mvPos;
  }`;

const BEAM_FS = `
  uniform vec3 uColor;
  uniform float uOpacity;
  varying vec2 vUv;
  varying vec3 vNormal;
  varying vec3 vViewDir;
  void main(){
    // 边缘柔焦羽化 + 上亮下淡自然衰减
    float edge = pow(abs(dot(normalize(vNormal), normalize(vViewDir))), 1.65);
    float vertical = smoothstep(0.0, 0.25, vUv.y) * smoothstep(1.0, 0.15, vUv.y);
    float alpha = edge * vertical * uOpacity;
    gl_FragColor = vec4(uColor, alpha);
  }`;

export function createGallery(K) {
  const scene = new THREE.Scene();
  scene.background = new THREE.Color(0x211915);
  scene.fog = new THREE.FogExp2(0x211915, 0.022);
  if (K.applyEnv) K.applyEnv(scene, 'gallery', 1.15);

  const W = 11.6;
  const D = 7.8;
  const H = 3.7;

  // 温润人字/双色胡桃木地板
  const wA = K.toon(0x9e6c42, { roughness: 0.52, envMapIntensity: 0.9 });
  const wB = K.toon(0x885a35, { roughness: 0.56, envMapIntensity: 0.85 });
  for (let i = 0; i < 16; i++) {
    scene.add(K.mesh(K.box(W, 0.1, D / 16 - 0.01, 0.006), i % 2 ? wA : wB, 0, -0.05, -D / 2 + (i + 0.5) * (D / 16)));
  }

  // 后墙 + 侧墙 + 护墙板 + 顶角石膏线
  const wall = K.toon(0xf2e4cc, { roughness: 0.88 });
  const wains = K.toon(0x5e3f2b, { roughness: 0.65 });
  const trimGold = K.toon(0xd8b16a, { metalness: 0.72, roughness: 0.32, noBrush: true });
  scene.add(K.mesh(K.box(W, H, 0.2, 0.02), wall, 0, H / 2, -D / 2));
  scene.add(K.mesh(K.box(W - 0.22, 0.95, 0.05, 0.015), wains, 0, 0.475, -D / 2 + 0.125));
  scene.add(K.mesh(K.box(W - 0.22, 0.05, 0.07, 0.01), trimGold, 0, 0.97, -D / 2 + 0.135));
  for (const s of [-1, 1]) {
    scene.add(K.mesh(K.box(0.2, H, D, 0.02), wall, s * W / 2, H / 2, 0));
    scene.add(K.mesh(K.box(0.05, 0.95, D - 0.22, 0.015), wains, s * (W / 2 - 0.125), 0.475, 0));
    scene.add(K.mesh(K.box(0.07, 0.05, D - 0.22, 0.01), trimGold, s * (W / 2 - 0.135), 0.97, 0));
  }
  scene.add(K.mesh(K.box(W, 0.14, 0.34, 0.02), K.toon(0xd9c298), 0, H, -D / 2 + 0.06));

  // 三扇温暖拱窗 + 柔边丁达尔体积光束
  const glass = K.toon(0xd6f0ff, { emissive: 0xffecc2, emissiveIntensity: 1.35, noBrush: true });
  const frame = K.toon(0xfaf4e8);
  const beamMat = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(0xfff0c8) }, uOpacity: { value: 0.19 } },
    vertexShader: BEAM_VS,
    fragmentShader: BEAM_FS,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  const beamGeo = new THREE.CylinderGeometry(0.48, 1.35, 4.6, 20, 1, true);
  for (const x of [-3.7, 0, 3.7]) {
    scene.add(K.mesh(K.box(1.14, 1.35, 0.05, 0.02), frame, x, 2.12, -D / 2 + 0.12));
    scene.add(K.mesh(K.box(0.98, 1.2, 0.06, 0.01), glass, x, 2.12, -D / 2 + 0.13, { shadow: false }));
    scene.add(K.mesh(K.cyl(0.57, 0.57, 0.06, 14), frame, x, 2.8, -D / 2 + 0.12, { r: [Math.PI / 2, 0, 0], s: [1, 1, 0.5] }));
    scene.add(K.mesh(K.cyl(0.49, 0.49, 0.07, 14), glass, x, 2.8, -D / 2 + 0.13, { r: [Math.PI / 2, 0, 0], s: [1, 1, 0.5], shadow: false }));
    const shaft = new THREE.Mesh(beamGeo, beamMat);
    shaft.position.set(x + 0.25, 1.35, -D / 2 + 1.85);
    shaft.rotation.set(0.76, 0, -0.1);
    shaft.renderOrder = 4;
    scene.add(shaft);
  }

  // 光柱内漂浮的金色阳光微尘
  const ND = 85;
  const dustMat = new THREE.MeshBasicMaterial({ color: 0xfff2c6, transparent: true, opacity: 0.72, depthWrite: false, blending: THREE.AdditiveBlending });
  const dust = new THREE.InstancedMesh(K.sph(0.016, 5, 4), dustMat, ND);
  dust.frustumCulled = false;
  scene.add(dust);
  const dustSeeds = [];
  for (let i = 0; i < ND; i++) {
    const winX = [-3.7, 0, 3.7][i % 3];
    dustSeeds.push({
      x: winX + (rand(i * 3.1) - 0.5) * 2.4,
      y: 0.35 + rand(i * 5.7) * 2.8,
      z: -D / 2 + 0.6 + rand(i * 7.3) * 4.8,
      ph: rand(i * 11.1) * TAU,
      sp: 0.22 + rand(i * 2.3) * 0.28,
    });
  }

  // 博物馆标题牌
  const titleFrame = K.mesh(K.box(3.46, 0.6, 0.06, 0.02), trimGold, 0, 3.22, -D / 2 + 0.11);
  scene.add(titleFrame);
  const title = K.textPlane('我的展览馆', { w: 3.3, h: 0.5, color: '#4A2F20', bg: '#F9E8C4', font: 'bold 64px "Microsoft YaHei","PingFang SC",sans-serif' });
  title.position.set(0, 3.22, -D / 2 + 0.15);
  scene.add(title);

  // 灯光：柔和暖调环境 + 柔和斜向主光 + 3 盏顶棚展柜聚光灯
  scene.add(new THREE.HemisphereLight(0xfff1dc, 0x453022, 1.15));
  const sun = new THREE.DirectionalLight(0xffe9c8, 1.65);
  sun.position.set(3.5, 8.5, 5.5);
  sun.castShadow = true;
  sun.shadow.mapSize.set(1024, 1024);
  sun.shadow.bias = -0.0005;
  sun.shadow.normalBias = 0.025;
  Object.assign(sun.shadow.camera, { left: -7.5, right: 7.5, top: 6.5, bottom: -6.5, near: 1, far: 30 });
  scene.add(sun, sun.target);
  for (const x of [-3.4, 0, 3.4]) {
    const sp = new THREE.SpotLight(0xfff2d6, 22, 10, 0.62, 0.68, 1.35);
    sp.position.set(x, 4.8, 2.0);
    sp.target.position.set(x, 0.2, -0.35);
    scene.add(sp, sp.target);
  }

  // 展台（大理石 + 真金镶边 + 深红丝绒托垫 + 铭牌）
  const marble = K.toon(0xf2ede4, { roughness: 0.34, envMapIntensity: 0.95 });
  const baseStone = K.toon(0xd8d0c2, { roughness: 0.5 });
  const goldRim = K.toon(0xffcf52, { metalness: 0.94, roughness: 0.2, noBrush: true, envMapIntensity: 1.6 });
  const velvet = K.toon(0x6e2430, { roughness: 0.92, noBrush: true });
  const plaqueM = K.toon(0x362822);
  const caseM = new THREE.MeshPhysicalMaterial({
    color: 0xe6f6ff,
    roughness: 0.04,
    metalness: 0.06,
    clearcoat: 1.0,
    clearcoatRoughness: 0.04,
    transparent: true,
    opacity: 0.16,
    depthWrite: false,
    envMapIntensity: 1.6,
  });
  caseM.userData.outlineParameters = { visible: false };

  const slots = [];
  for (let i = 0; i < GALLERY_SLOTS; i++) {
    const g = new THREE.Group();
    g.position.copy(slotPos(i));
    g.add(K.mesh(K.box(0.68, 0.5, 0.68, 0.03), marble, 0, 0.25, 0));
    g.add(K.mesh(K.box(0.74, 0.05, 0.74, 0.015), goldRim, 0, 0.52, 0));
    g.add(K.mesh(K.box(0.62, 0.026, 0.62, 0.01), velvet, 0, 0.555, 0));
    g.add(K.mesh(K.box(0.75, 0.06, 0.75, 0.015), baseStone, 0, 0.03, 0));
    const plate = K.textPlane('空展位', { w: 0.62, h: 0.16, color: '#FFE8A3', bg: '#362822', font: 'bold 34px "Microsoft YaHei","PingFang SC",sans-serif' });
    plate.position.set(0, 0.25, 0.348);
    g.add(K.mesh(K.box(0.66, 0.19, 0.022, 0.005), goldRim, 0, 0.25, 0.338));
    g.add(K.mesh(K.box(0.64, 0.17, 0.024, 0.005), plaqueM, 0, 0.25, 0.34));
    g.add(plate);
    scene.add(g);
    slots.push({ g, plate, crop: null, glass: null, msBadge: null, key: '', topY: 1.3 });
  }
  slots.caseM = caseM;
  const msBoxM = K.toon(0xff6b9d, { emissive: 0xff8fab, emissiveIntensity: 0.25, noBrush: true });
  const msRibM = K.toon(0xffd43b, { emissive: 0xffcf52, emissiveIntensity: 0.35, noBrush: true });
  function buildMysteryCornerMark() {
    const mg = new THREE.Group();
    mg.position.set(0.24, 0.59, 0.26);
    mg.add(K.mesh(K.box(0.085, 0.075, 0.085, 0.014), msBoxM, 0, 0, 0, { shadow: false }));
    mg.add(K.mesh(K.box(0.092, 0.02, 0.02, 0.004), msRibM, 0, 0.005, 0, { shadow: false }));
    mg.add(K.mesh(K.box(0.02, 0.02, 0.092, 0.004), msRibM, 0, 0.005, 0, { shadow: false }));
    mg.add(K.mesh(K.sph(0.018, 6, 4), msRibM, -0.016, 0.048, 0, { shadow: false }));
    mg.add(K.mesh(K.sph(0.018, 6, 4), msRibM, 0.016, 0.048, 0, { shadow: false }));
    return mg;
  }

  function buildCase(h) {
    const cg = new THREE.Group();
    const w = 0.64;
    const gl = new THREE.Mesh(K.box(w, h, w, 0.015), caseM);
    gl.position.y = 0.56 + h / 2;
    gl.renderOrder = 3;
    cg.add(gl);
    // 顶部精致黄铜细框 + 四角竖棱
    cg.add(K.mesh(K.box(w + 0.025, 0.022, w + 0.025, 0.006), goldRim, 0, 0.56 + h, 0, { shadow: false }));
    for (const sx of [-1, 1]) {
      for (const sz of [-1, 1]) {
        cg.add(K.mesh(K.box(0.014, h, 0.014, 0.003), goldRim, sx * (w / 2), 0.56 + h / 2, sz * (w / 2), { shadow: false }));
      }
    }
    return cg;
  }

  function setExhibits(list, owner = '我') {
    title.userData.setText(`${String(owner).slice(0, 8)}的展览馆`);
    slots.forEach((s, i) => {
      const e = list[i];
      const key = e ? `${e.crop}|${e.size}|${(e.traits || []).join(',')}|${e.mystery ? 1 : 0}` : '';
      if (key === s.key) return;
      s.key = key;
      if (s.crop) { s.g.remove(s.crop); s.crop = null; }
      if (s.glass) { s.g.remove(s.glass); s.glass = null; }
      if (s.msBadge) { s.g.remove(s.msBadge); s.msBadge = null; }
      const spec = e && CROP_BY_ID[e.crop];
      s.label = '';
      s.topY = 1.3;
      if (!spec) { s.plate.userData.setText('空展位'); return; }
      const traits = (e.traits || []).slice(0, 2);
      const crop = buildCrop(K, spec, { stage: 3, size: e.size, traits, soilTop: 0x8a6a48, compactFx: true });
      crop.position.y = 0.57;
      // 自适应缩放：避免超高巨型植物穿柜，又保留巨型的压迫感
      const rawBox = new THREE.Box3().setFromObject(crop);
      const rawH = Math.max(0.25, rawBox.max.y - rawBox.min.y);
      const targetScale = e.size === 'giant' ? Math.min(0.64, 1.15 / rawH) : Math.min(1.05, 0.85 / rawH);
      crop.scale.setScalar(targetScale);
      s.g.add(crop);
      s.crop = crop;

      const finalH = rawH * targetScale;
      if (e.size === 'giant' || traits.length >= 2) {
        const caseH = Math.max(0.88, Math.min(1.42, finalH + 0.18));
        const gl = buildCase(caseH);
        s.g.add(gl);
        s.glass = gl;
        s.topY = 0.62 + caseH;
      } else {
        s.topY = 0.68 + finalH;
      }
      if (e.mystery) {
        s.msBadge = buildMysteryCornerMark();
        s.g.add(s.msBadge);
      }
      const vn = variantName(e.size, traits);
      const vnTxt = vn && vn !== '普通' ? vn : '';
      s.label = e.mystery ? (vnTxt ? `🎁 神秘种子 · ${vnTxt}` : '🎁 神秘种子') : vnTxt;
      const platePrefix = e.mystery ? '🎁 ' : '';
      s.plate.userData.setText(`${platePrefix}${spec.name} · ${vn}`.slice(0, 16));
    });
  }

  const dummy = new THREE.Object3D();
  function update(t, camera) {
    slots.forEach((s, i) => {
      if (s.crop) {
        animateCrop(s.crop, t, i * 0.9, camera, 0.28);
        s.crop.rotation.y = Math.sin(t * 0.4 + i) * 0.42;
      }
    });
    for (let i = 0; i < ND; i++) {
      const d = dustSeeds[i];
      dummy.position.set(
        d.x + Math.sin(t * d.sp + d.ph) * 0.18,
        d.y + Math.sin(t * d.sp * 0.7 + d.ph * 2) * 0.15,
        d.z + Math.cos(t * d.sp * 0.8 + d.ph) * 0.16,
      );
      const sc = 0.55 + 0.6 * (0.5 + 0.5 * Math.sin(t * 1.8 + d.ph));
      dummy.scale.setScalar(sc);
      dummy.updateMatrix();
      dust.setMatrixAt(i, dummy.matrix);
    }
    dust.instanceMatrix.needsUpdate = true;
  }

  const tmp = new THREE.Vector3();
  function labelAnchors() {
    const out = [];
    slots.forEach((s) => {
      if (!s.crop || !s.label) return;
      tmp.set(0, s.topY + 0.08, 0);
      out.push({ text: s.label, pos: s.g.localToWorld(tmp.clone()) });
    });
    return out;
  }

  return { scene, setExhibits, update, slots, labelAnchors, focus: new THREE.Vector3(0, 0.95, 0.2), TAU };
}
