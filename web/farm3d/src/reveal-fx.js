// 萌宠小农场 4.5.4 · 神秘种子 4 档品质揭晓演出（纯 t 函数，可实时播放也可定格截连拍）
// 稀有：礼盒弹开 + 彩纸
// 史诗：再加一圈光环扩散
// 传说：再加金色光柱升起
// 神话：礼盒升空、炸开烟花，画面柔光 2~3 秒（外加 UI 金色边框弹窗）
// 约束：零真光源；粒子一律 InstancedMesh；所有 GLSL pow 底数严格 clamp ≥ 0。
import * as THREE from 'three';
import { TAU, rand } from './kit.js';

export const REVEAL_TIERS = {
  rare:      { name: '稀有', duration: 2.35, boxCol: 0x5c9eff, ribCol: 0xffe066, ringCol: 0x74c0fc, beamCol: 0x74c0fc, glowDur: 0.0 },
  epic:      { name: '史诗', duration: 2.55, boxCol: 0x9d7bff, ribCol: 0xffe066, ringCol: 0xc084fc, beamCol: 0xd0a8ff, glowDur: 0.0 },
  legendary: { name: '传说', duration: 2.85, boxCol: 0xf59f00, ribCol: 0xfff3bf, ringCol: 0xffd43b, beamCol: 0xffe066, glowDur: 0.4 },
  mythic:    { name: '神话', duration: 3.40, boxCol: 0xff6b9d, ribCol: 0xffe885, ringCol: 0xffcf52, beamCol: 0xffe999, glowDur: 2.6 },
};

const RING_VS = `
  varying vec2 vUv;
  void main() {
    vUv = uv;
    gl_Position = projectionMatrix * modelViewMatrix * vec4(position, 1.0);
  }`;

const RING_FS = `
  uniform vec3 uColor;
  uniform float uAlpha;
  varying vec2 vUv;
  void main() {
    vec2 p = (vUv - 0.5) * 2.0;
    float r = length(p);
    float core = smoothstep(0.56, 0.80, r) * smoothstep(1.0, 0.84, r);
    float glow = smoothstep(0.28, 0.80, r) * (1.0 - smoothstep(0.80, 1.0, r)) * 0.42;
    float a = clamp((core + glow) * uAlpha, 0.0, 1.0);
    gl_FragColor = vec4(uColor, a);
  }`;

const PILLAR_VS = `
  varying vec2 vUv;
  varying vec3 vN;
  varying vec3 vV;
  void main() {
    vUv = uv;
    vec4 mv = modelViewMatrix * vec4(position, 1.0);
    vN = normalize(normalMatrix * normal);
    vV = normalize(-mv.xyz);
    gl_Position = projectionMatrix * mv;
  }`;

const PILLAR_FS = `
  uniform vec3 uColor;
  uniform float uAlpha;
  uniform float uTime;
  varying vec2 vUv;
  varying vec3 vN;
  varying vec3 vV;
  void main() {
    float ndv = clamp(abs(dot(normalize(vN), normalize(vV))), 0.0, 1.0);
    float edge = smoothstep(0.0, 0.55, ndv);
    float vert = smoothstep(0.0, 0.12, vUv.y) * pow(clamp(1.0 - vUv.y, 0.0, 1.0), 1.45);
    float shimmer = 0.82 + 0.18 * sin(vUv.y * 18.0 - uTime * 9.0);
    float a = clamp(edge * vert * shimmer * uAlpha, 0.0, 1.0);
    gl_FragColor = vec4(uColor, a);
  }`;

export function createRevealFX(K) {
  const root = new THREE.Group();
  root.visible = false;

  // ---- 软陶礼盒（底座 + 可弹飞盒盖）
  const boxGroup = new THREE.Group();
  root.add(boxGroup);
  const boxMat = K.toon(0x9d7bff, { emissive: 0x4b2ea8, emissiveIntensity: 0.12 }).clone();
  const ribMat = K.toon(0xffe066, { emissive: 0xffc83d, emissiveIntensity: 0.18, noBrush: true }).clone();

  const bodyG = new THREE.Group();
  bodyG.add(K.mesh(K.box(0.32, 0.24, 0.32, 0.04), boxMat, 0, 0.12, 0));
  bodyG.add(K.mesh(K.box(0.335, 0.246, 0.06, 0.012), ribMat, 0, 0.12, 0, { shadow: false }));
  bodyG.add(K.mesh(K.box(0.06, 0.246, 0.335, 0.012), ribMat, 0, 0.12, 0, { shadow: false }));
  boxGroup.add(bodyG);

  const lidG = new THREE.Group();
  lidG.position.set(0, 0.255, 0);
  lidG.add(K.mesh(K.box(0.36, 0.075, 0.36, 0.025), boxMat, 0, 0, 0));
  lidG.add(K.mesh(K.box(0.37, 0.082, 0.064, 0.012), ribMat, 0, 0, 0, { shadow: false }));
  lidG.add(K.mesh(K.box(0.064, 0.082, 0.37, 0.012), ribMat, 0, 0, 0, { shadow: false }));
  for (const s of [-1, 1]) {
    lidG.add(K.mesh(K.sph(0.06, 12, 8), ribMat, s * 0.065, 0.065, 0, { s: [1.35, 0.72, 0.85], r: [0, 0, s * 0.35], shadow: false }));
  }
  boxGroup.add(lidG);

  // ---- 彩纸（InstancedMesh 56 片）
  const NC = 56;
  const confGeo = new THREE.BoxGeometry(0.055, 0.032, 0.008);
  const confMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const confetti = new THREE.InstancedMesh(confGeo, confMat, NC);
  confetti.frustumCulled = false;
  const confCols = [0xff6b8a, 0xffd43b, 0x69db7c, 0x74c0fc, 0xc7a4ff, 0xff922b, 0xfff3bf];
  const cTmp = new THREE.Color();
  const confSeeds = [];
  for (let i = 0; i < NC; i++) {
    confetti.setColorAt(i, cTmp.setHex(confCols[i % confCols.length]));
    const a = (i / NC) * TAU + rand(i * 3.1) * 0.45;
    confSeeds.push({
      a,
      spd: 0.45 + rand(i * 5.7) * 0.95,
      vy: 1.55 + rand(i * 7.3) * 1.15,
      spinX: (rand(i * 11.1) - 0.5) * 12,
      spinY: (rand(i * 13.7) - 0.5) * 12,
      spinZ: (rand(i * 17.3) - 0.5) * 10,
      sc: 0.75 + rand(i * 19.1) * 0.55,
    });
  }
  if (confetti.instanceColor) confetti.instanceColor.needsUpdate = true;
  root.add(confetti);

  // ---- 扩散光环（史诗/传说/神话，双环结构）
  const ringMat1 = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(0xc084fc) }, uAlpha: { value: 0 } },
    vertexShader: RING_VS,
    fragmentShader: RING_FS,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  const ringMat2 = ringMat1.clone();
  const ring1 = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), ringMat1);
  ring1.rotation.x = -Math.PI / 2;
  ring1.position.y = 0.04;
  ring1.renderOrder = 4;
  const ring2 = new THREE.Mesh(new THREE.PlaneGeometry(1, 1), ringMat2);
  ring2.rotation.x = -Math.PI / 2;
  ring2.position.y = 0.06;
  ring2.renderOrder = 4;
  root.add(ring1, ring2);

  // ---- 冲天金色光柱（传说/神话）
  const pillarMat = new THREE.ShaderMaterial({
    uniforms: { uColor: { value: new THREE.Color(0xffe066) }, uAlpha: { value: 0 }, uTime: { value: 0 } },
    vertexShader: PILLAR_VS,
    fragmentShader: PILLAR_FS,
    transparent: true,
    depthWrite: false,
    blending: THREE.AdditiveBlending,
    side: THREE.DoubleSide,
  });
  const pillar = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.52, 3.2, 24, 1, true), pillarMat);
  pillar.position.y = 1.6;
  pillar.renderOrder = 4;
  root.add(pillar);

  // ---- 神话烟花 + 传说光柱上升星粒（InstancedMesh 110 颗）
  const NF = 110;
  const fwMat = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const fwMesh = new THREE.InstancedMesh(K.octa(0.028), fwMat, NF);
  fwMesh.frustumCulled = false;
  root.add(fwMesh);
  for (let i = 0; i < NF; i++) fwMesh.setColorAt(i, cTmp.setHex(0xffe066));

  // 球面烟花射线方向（32 射线 × 3 拖尾 = 96，剩余 14 颗用于螺旋上升金星）
  const RAYS = 32;
  const rayDirs = [];
  for (let i = 0; i < RAYS; i++) {
    const phi = Math.acos(1 - 2 * ((i + 0.5) / RAYS));
    const theta = Math.PI * (1 + Math.sqrt(5)) * i;
    rayDirs.push(new THREE.Vector3(Math.sin(phi) * Math.cos(theta), Math.cos(phi), Math.sin(phi) * Math.sin(theta)));
  }

  // 核心爆闪光晕
  const flashHalo = K.halo(0xffeaa7, 1.8, 0);
  flashHalo.position.set(0, 0.6, 0);
  root.add(flashHalo);

  const dummy = new THREE.Object3D();
  const state = { active: false, tier: 'rare', elapsed: 0, targetCrop: null };

  function start(tier = 'rare', targetCrop = null) {
    const cfg = REVEAL_TIERS[tier] || REVEAL_TIERS.rare;
    state.active = true;
    state.tier = tier in REVEAL_TIERS ? tier : 'rare';
    state.elapsed = 0;
    state.targetCrop = targetCrop;
    root.visible = true;
    boxMat.color.setHex(cfg.boxCol);
    boxMat.emissive.setHex(cfg.boxCol);
    ribMat.color.setHex(cfg.ribCol);
    ringMat1.uniforms.uColor.value.setHex(cfg.ringCol);
    ringMat2.uniforms.uColor.value.setHex(0xff9ec7);
    pillarMat.uniforms.uColor.value.setHex(cfg.beamCol);
    flashHalo.material.color.setHex(cfg.beamCol);
    updateAt(0, null);
  }

  function stop() {
    state.active = false;
    root.visible = false;
    if (state.targetCrop) {
      state.targetCrop.visible = true;
      state.targetCrop.scale.setScalar(1);
    }
    state.targetCrop = null;
  }

  /** 按给定经过秒数 u 确定性求值整个演出状态；返回 { done, screenGlow, showModal, popProgress } */
  function updateAt(u, camera = null) {
    const cfg = REVEAL_TIERS[state.tier] || REVEAL_TIERS.rare;
    state.elapsed = u;
    const isRare = state.tier === 'rare';
    const isEpic = state.tier === 'epic';
    const isLeg = state.tier === 'legendary';
    const isMyth = state.tier === 'mythic';

    // 弹开时刻：稀有/史诗/传说 0.52s，神话先升空旋转蓄力至 0.92s 再空中炸开
    const popT = isMyth ? 0.92 : 0.52;
    const after = u - popT;

    // 1) 礼盒动画
    if (u < popT) {
      boxGroup.visible = true;
      const p = Math.max(0, u / popT);
      if (isMyth) {
        // 神话：礼盒边加速自转边升空到 y = 1.08
        const ease = p * p * (3 - 2 * p);
        boxGroup.position.set(0, ease * 1.08, 0);
        boxGroup.rotation.set(Math.sin(p * 24) * 0.12 * p, p * p * TAU * 2.5, Math.cos(p * 22) * 0.12 * p);
        const swell = 1 + p * 0.25 + Math.sin(p * 30) * 0.06 * p;
        boxGroup.scale.set(swell, swell * (1 - Math.sin(p * 18) * 0.08), swell);
        lidG.position.set(0, 0.255 + p * 0.05, 0);
        lidG.rotation.set(0, 0, 0);
      } else {
        // 稀有/史诗/传说：原地摇晃蓄力微缩再弹开
        const shake = Math.sin(p * 28) * 0.16 * p;
        boxGroup.position.set(0, Math.sin(p * Math.PI) * 0.08, 0);
        boxGroup.rotation.set(0, p * 0.6, shake);
        const sq = p > 0.72 ? (p - 0.72) / 0.28 : 0;
        boxGroup.scale.set(1 + sq * 0.22, 1 - sq * 0.24, 1 + sq * 0.22);
        lidG.position.set(0, 0.255, 0);
        lidG.rotation.set(0, 0, 0);
      }
      boxMat.emissiveIntensity = 0.15 + p * (isMyth ? 1.8 : isLeg ? 1.2 : 0.7);
      bodyG.visible = true;
      lidG.visible = true;
    } else if (after < 0.55) {
      const k = after / 0.55;
      boxGroup.visible = true;
      if (isMyth) {
        // 空中瞬间炸散消失
        boxGroup.scale.setScalar(Math.max(0.001, (1 - k * 2.4) * 1.4));
        boxGroup.visible = k < 0.35;
      } else {
        // 盒盖高高弹飞旋转，盒身缩小淡隐
        bodyG.scale.setScalar(Math.max(0.001, 1 - k * 1.4));
        bodyG.visible = k < 0.72;
        lidG.position.set(k * 0.35, 0.28 + Math.sin(k * Math.PI) * 0.75, -k * 0.22);
        lidG.rotation.set(-k * 3.8, k * 2.5, k * 2.2);
        lidG.scale.setScalar(Math.max(0.001, 1 - k));
      }
    } else {
      boxGroup.visible = false;
      bodyG.scale.setScalar(1);
      lidG.scale.setScalar(1);
    }

    // 2) 被揭晓作物的 Q 弹现身
    if (state.targetCrop) {
      if (after < 0) {
        state.targetCrop.visible = false;
      } else {
        state.targetCrop.visible = true;
        const p = Math.min(1, after / 0.48);
        // 弹性过冲：0 -> 1.18 -> 1.0
        const elastic = p < 0.65
          ? (p / 0.65) * 1.18
          : 1.18 - ((p - 0.65) / 0.35) * 0.18;
        state.targetCrop.scale.setScalar(Math.max(0.01, elastic));
      }
    }

    // 3) 彩纸喷涌（全部 4 档都有）
    const activeConf = isRare ? 36 : isEpic ? 44 : isLeg ? 52 : NC;
    const confOriginY = isMyth ? 1.05 : 0.28;
    for (let i = 0; i < NC; i++) {
      if (i >= activeConf || after < 0 || after > 2.05) {
        dummy.position.set(0, -9, 0);
        dummy.scale.setScalar(0.0001);
      } else {
        const s = confSeeds[i];
        const dt = after;
        const y = confOriginY + s.vy * dt - 2.6 * dt * dt;
        const fade = dt > 1.35 ? Math.max(0, 1 - (dt - 1.35) / 0.7) : 1;
        dummy.position.set(
          Math.cos(s.a) * s.spd * dt * (1 - dt * 0.18),
          Math.max(0.04, y),
          Math.sin(s.a) * s.spd * dt * (1 - dt * 0.18),
        );
        dummy.rotation.set(s.spinX * dt, s.spinY * dt, s.spinZ * dt);
        dummy.scale.setScalar(Math.max(0.0001, s.sc * fade));
      }
      dummy.updateMatrix();
      confetti.setMatrixAt(i, dummy.matrix);
    }
    confetti.instanceMatrix.needsUpdate = true;

    // 4) 扩散光环（史诗 / 传说 / 神话）
    if (!isRare && after >= 0 && after < 1.35) {
      const k = after / 1.35;
      const ease = 1 - (1 - k) * (1 - k);
      ring1.visible = true;
      ring1.scale.setScalar(0.35 + ease * (isMyth ? 2.6 : isLeg ? 2.1 : 1.75));
      ringMat1.uniforms.uAlpha.value = Math.sin(Math.min(1, k * 1.15) * Math.PI) * (isMyth ? 1.0 : 0.88);
    } else {
      ring1.visible = false;
    }
    if (isMyth && after >= 0.18 && after < 1.55) {
      const k2 = (after - 0.18) / 1.37;
      const ease2 = 1 - (1 - k2) * (1 - k2);
      ring2.visible = true;
      ring2.scale.setScalar(0.3 + ease2 * 2.25);
      ringMat2.uniforms.uAlpha.value = Math.sin(k2 * Math.PI) * 0.85;
    } else {
      ring2.visible = false;
    }

    // 5) 冲天金色光柱（传说 / 神话）
    if ((isLeg || isMyth) && after >= -0.08 && after < 1.95) {
      const k = Math.max(0, (after + 0.08) / 2.03);
      const rise = Math.min(1, k / 0.16);
      const fade = k > 0.55 ? Math.max(0, 1 - (k - 0.55) / 0.45) : 1;
      pillar.visible = true;
      pillar.scale.set(0.55 + rise * 0.42, Math.max(0.01, rise * (isMyth ? 1.15 : 0.95)), 0.55 + rise * 0.42);
      pillar.position.y = 1.6 * pillar.scale.y;
      pillarMat.uniforms.uAlpha.value = fade * (isMyth ? 0.34 : 0.42);
      pillarMat.uniforms.uTime.value = u;
    } else {
      pillar.visible = false;
    }

    // 6) 神话空中烟花（两波错开炸开 + 拖尾）& 传说/神话螺旋上升金星
    const fwPal = [0xff6b9d, 0xffe066, 0x74c0fc, 0xa8f582, 0xe0b3ff, 0xffa94d];
    let fi = 0;
    for (let r = 0; r < RAYS; r++) {
      const d = rayDirs[r];
      const wave2 = r >= 16;
      const dt = isMyth ? (after - (wave2 ? 0.24 : 0.0)) : -1;
      const rCol = fwPal[r % fwPal.length];
      for (let tr = 0; tr < 3; tr++) {
        if (isMyth && dt >= 0 && dt < 1.95) {
          const bu = Math.max(0, dt / 1.95 - tr * 0.05);
          const rad = (wave2 ? 0.92 : 1.22) * (1 - Math.pow(Math.max(0, 1 - bu), 2.5));
          const drop = bu * bu * 0.62;
          const fade = Math.max(0, 1 - bu * 1.05);
          const ox = wave2 ? 0.28 : -0.1;
          const oy = wave2 ? 1.28 : 1.12;
          const oz = wave2 ? -0.1 : 0.08;
          dummy.position.set(ox + d.x * rad, oy + d.y * rad - drop, oz + d.z * rad);
          dummy.scale.setScalar(Math.max(0.0001, fade * (1.35 - tr * 0.32)));
          dummy.rotation.set(u * 4 + r, u * 3 + tr, 0);
          cTmp.setHex(tr === 0 && bu < 0.22 ? 0xffffff : rCol).multiplyScalar(1.65 - tr * 0.28);
        } else {
          dummy.position.set(0, -9, 0);
          dummy.scale.setScalar(0.0001);
          cTmp.setHex(0xffe066);
        }
        dummy.updateMatrix();
        fwMesh.setMatrixAt(fi, dummy.matrix);
        fwMesh.setColorAt(fi, cTmp);
        fi++;
      }
    }
    // 剩余 14 颗：传说/神话光柱与升空螺旋金星
    for (let k = 0; fi < NF; k++, fi++) {
      if ((isLeg || isMyth) && u >= 0.05 && u < 2.4) {
        const uu = ((u * 0.65 + k / 14) % 1);
        const ang = u * 3.8 + (k / 14) * TAU;
        const rr = isMyth && u < popT ? 0.34 * (1 - u / popT * 0.35) : 0.42 + uu * 0.25;
        const yy = isMyth && u < popT ? (u / popT) * 1.05 + (uu - 0.5) * 0.35 : 0.1 + uu * 2.35;
        const fade = Math.sin(uu * Math.PI) * (u > 1.85 ? Math.max(0, 1 - (u - 1.85) / 0.55) : 1);
        dummy.position.set(Math.cos(ang) * rr, yy, Math.sin(ang) * rr);
        dummy.scale.setScalar(Math.max(0.0001, fade * 0.92));
        dummy.rotation.set(u * 3 + k, u * 2, 0);
        cTmp.setHex(k % 2 ? 0xffe885 : 0xffffff).multiplyScalar(1.5);
      } else {
        dummy.position.set(0, -9, 0);
        dummy.scale.setScalar(0.0001);
        cTmp.setHex(0xffe066);
      }
      dummy.updateMatrix();
      fwMesh.setMatrixAt(fi, dummy.matrix);
      fwMesh.setColorAt(fi, cTmp);
    }
    fwMesh.instanceMatrix.needsUpdate = true;
    if (fwMesh.instanceColor) fwMesh.instanceColor.needsUpdate = true;

    // 7) 爆闪柔光晕 + 神话画面柔光（2~3 秒，克制柔和绝不过曝，烟花与作物清晰绚丽！）
    const flash = after >= -0.04 && after < 0.52 ? Math.sin(Math.min(1, (after + 0.04) / 0.56) * Math.PI) : 0;
    flashHalo.position.set(0, isMyth ? 1.05 : 0.38, 0);
    flashHalo.scale.setScalar((isMyth ? 1.65 : isLeg ? 1.35 : 1.05) * (0.65 + flash * 0.45));
    flashHalo.material.opacity = flash * (isMyth ? 0.44 : isLeg ? 0.38 : 0.32);
    if (camera) flashHalo.quaternion.copy(camera.quaternion);

    let screenGlow = 0;
    if (isMyth && after >= -0.08 && after < 2.65) {
      const gU = Math.max(0, (after + 0.08) / 2.73);
      // 柔和点亮维持约 2.5s 后缓缓淡出
      screenGlow = gU < 0.12 ? (gU / 0.12) : Math.max(0, Math.pow(Math.max(0, 1 - (gU - 0.12) / 0.88), 1.35));
    } else if (isLeg && after >= 0 && after < 0.65) {
      screenGlow = Math.sin((after / 0.65) * Math.PI) * 0.22;
    }

    const showModal = after >= 0.35;
    const done = u >= cfg.duration;
    return { done, screenGlow, showModal, popProgress: after };
  }

  return {
    root,
    start,
    stop,
    updateAt,
    get active() { return state.active; },
    get tier() { return state.tier; },
    get elapsed() { return state.elapsed; },
  };
}
