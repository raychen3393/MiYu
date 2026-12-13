// 萌宠骗子酒馆 3D · 拟人酷飒酒馆动物角色（7 物种 + 毛色/瞳色/饰品）+ 3D 金属 6 发左轮 + 第一人称玩家双手
import * as THREE from 'three';
import { getCardTexture, makeSoftGlowTexture, makeFurTextures, makeFabricTextures } from './textures.js';
import { applyFx, resetFx } from './fx.js';

const SPECIES_PRESET = {
  shiba:   { fur: 0xc97d3c, muzzle: 0xf0d5b5, outfit: 0x201d22, shirt: 0x161418, chain: true,  ears: 'pointed', snout: 'long',  bulk: 1.04 },
  cat:     { fur: 0x9b806c, muzzle: 0xe6d6c7, outfit: 0x3a242c, shirt: 0xd9cbb8, chain: false, ears: 'cat',     snout: 'short', bulk: 0.96 },
  bear:    { fur: 0x6b442b, muzzle: 0xb68660, outfit: 0x2a241e, shirt: 0x4b4238, chain: false, ears: 'round',   snout: 'wide',  bulk: 1.18 },
  fox:     { fur: 0xc85328, muzzle: 0xf4e4d4, outfit: 0x4d1924, shirt: 0xeadcc8, chain: false, ears: 'tall',    snout: 'sharp', bulk: 0.95 },
  bunny:   { fur: 0xd8cfc6, muzzle: 0xf8f0e8, outfit: 0x261f36, shirt: 0xe4dcd0, chain: false, ears: 'long',    snout: 'short', bulk: 0.94 },
  capy:    { fur: 0x8e6240, muzzle: 0x6e492e, outfit: 0x2f3b32, shirt: 0xcfc2a8, chain: true,  ears: 'tiny',    snout: 'boxy',  bulk: 1.12 },
  penguin: { fur: 0x263248, muzzle: 0xe8edf5, outfit: 0x181a22, shirt: 0xf2f4f8, chain: false, ears: 'none',    snout: 'beak',  bulk: 1.02 },
};

const COAT_TINT = {
  classic: null,
  siamese: { fur: 0xd8c3a5, muzzle: 0x4e392d },
  calico:  { fur: 0xe5b887, muzzle: 0xf6ece0 },
  tuxedo:  { fur: 0x2a2b30, muzzle: 0xf2f0eb },
  sakura:  { fur: 0xd69ba8, muzzle: 0xf9e5ea },
  snow:    { fur: 0xdce4ed, muzzle: 0xf7fbff },
  mocha:   { fur: 0x734b32, muzzle: 0xc99c74 },
};

const EYE_COL = {
  obsidian: 0x1b1615,
  amber:    0xffa928,
  sapphire: 0x3b9eff,
  emerald:  0x2fd678,
  ruby:     0xff3b52,
  hetero:   [0x3b9eff, 0xffa928],
};

function makeMat(color, roughness = 0.72, metalness = 0.06, extra = {}) {
  return new THREE.MeshStandardMaterial({ color, roughness, metalness, ...extra });
}

/** 3D 金属 6 发左轮手枪（带可旋转 6 孔弹巢、准星、击锤、胡桃木握把与枪口挂点） */
export function buildRevolver(scale = 1.0) {
  const g = new THREE.Group();
  g.scale.setScalar(scale);

  const steelDark = makeMat(0x363c46, 0.28, 0.84);
  const steelLight = makeMat(0x7c8694, 0.22, 0.88);
  const gripWood = makeMat(0x6c381c, 0.56, 0.08);
  const boreDark = makeMat(0x0b0b0e, 0.9, 0.1);

  // 枪身框架
  const frame = new THREE.Mesh(new THREE.BoxGeometry(0.055, 0.095, 0.16), steelDark);
  frame.position.set(0, 0.02, 0.02);
  frame.castShadow = true;
  g.add(frame);

  // 枪管（沿 +Z 朝前）
  const barrel = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.024, 0.24, 12), steelDark);
  barrel.rotation.x = Math.PI / 2;
  barrel.position.set(0, 0.052, 0.21);
  barrel.castShadow = true;
  g.add(barrel);

  // 枪管下方退弹杆 + 顶部准星
  const rod = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.19, 8), steelLight);
  rod.rotation.x = Math.PI / 2;
  rod.position.set(0, 0.024, 0.18);
  g.add(rod);
  const sight = new THREE.Mesh(new THREE.BoxGeometry(0.012, 0.024, 0.028), steelLight);
  sight.position.set(0, 0.078, 0.31);
  g.add(sight);

  // 可旋转 6 孔弹巢
  const cylGroup = new THREE.Group();
  cylGroup.position.set(0, 0.036, 0.04);
  const cylBody = new THREE.Mesh(new THREE.CylinderGeometry(0.044, 0.044, 0.09, 18), steelLight);
  cylBody.rotation.x = Math.PI / 2;
  cylBody.castShadow = true;
  cylGroup.add(cylBody);
  for (let i = 0; i < 6; i++) {
    const a = (i / 6) * Math.PI * 2;
    const hole = new THREE.Mesh(new THREE.CylinderGeometry(0.011, 0.011, 0.095, 8), boreDark);
    hole.rotation.x = Math.PI / 2;
    hole.position.set(Math.cos(a) * 0.026, Math.sin(a) * 0.026, 0);
    cylGroup.add(hole);
  }
  g.add(cylGroup);

  // 击锤
  const hammer = new THREE.Mesh(new THREE.BoxGeometry(0.018, 0.042, 0.036), steelLight);
  hammer.position.set(0, 0.068, -0.068);
  hammer.rotation.x = -0.35;
  g.add(hammer);

  // 扳机护圈
  const guard = new THREE.Mesh(new THREE.TorusGeometry(0.032, 0.006, 6, 14), steelDark);
  guard.rotation.y = Math.PI / 2;
  guard.position.set(0, -0.032, 0.01);
  g.add(guard);

  // 胡桃木握把
  const grip = new THREE.Mesh(new THREE.BoxGeometry(0.048, 0.145, 0.072), gripWood);
  grip.position.set(0, -0.065, -0.078);
  grip.rotation.x = 0.34;
  grip.castShadow = true;
  g.add(grip);

  // 枪口火光 + 烟雾锚点
  const muzzle = new THREE.Object3D();
  muzzle.position.set(0, 0.052, 0.34);
  g.add(muzzle);

  // 枪口闪光精灵（默认隐藏，中弹时爆亮）
  const flashMat = new THREE.SpriteMaterial({
    map: makeSoftGlowTexture('rgba(255,248,200,1)', 'rgba(255,95,28,0.85)'),
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0,
  });
  const flash = new THREE.Sprite(flashMat);
  flash.position.copy(muzzle.position);
  flash.scale.setScalar(0.55);
  g.add(flash);

  // 枪口烟雾精灵（空弹轻烟 / 中弹浓烟）
  const smokeMat = new THREE.SpriteMaterial({
    map: makeSoftGlowTexture('rgba(215,210,205,0.65)', 'rgba(130,120,115,0.22)'),
    transparent: true, depthWrite: false, opacity: 0,
  });
  const smoke = new THREE.Sprite(smokeMat);
  smoke.position.copy(muzzle.position);
  smoke.scale.setScalar(0.25);
  g.add(smoke);

  g.userData = { cylinder: cylGroup, hammer, muzzle, flash, flashMat, smoke, smokeMat };
  return g;
}

/** 构造一把手里的折扇扑克牌组（背面朝外，可动态按手牌张数显示 0~5 张） */
function buildHandCards() {
  const grp = new THREE.Group();
  const backTex = getCardTexture(null);
  const mat = new THREE.MeshStandardMaterial({ map: backTex, roughness: 0.45, metalness: 0.05 });
  const sideMat = makeMat(0xefe5d2, 0.6);
  const geo = new THREE.BoxGeometry(0.115, 0.165, 0.004);
  const meshes = [];
  for (let i = 0; i < 5; i++) {
    const m = new THREE.Mesh(geo, [sideMat, sideMat, sideMat, sideMat, mat, mat]);
    m.castShadow = true;
    grp.add(m);
    meshes.push(m);
  }
  grp.userData.setCount = (n) => {
    const cnt = Math.max(0, Math.min(5, n | 0));
    for (let i = 0; i < 5; i++) {
      const m = meshes[i];
      m.visible = i < cnt;
      if (i < cnt) {
        const u = cnt > 1 ? (i / (cnt - 1) - 0.5) : 0;
        m.position.set(u * 0.12, Math.abs(u) * -0.015, i * 0.005);
        m.rotation.set(-0.12, 0, -u * 0.34);
      }
    }
  };
  grp.userData.setCount(5);
  return grp;
}

/** 构造一位坐在木椅上的拟人酒馆动物角色 */
export function buildAnthroCharacter(pet = {}) {
  const spKey = SPECIES_PRESET[pet.sp] ? pet.sp : 'cat';
  const preset = SPECIES_PRESET[spKey];
  const coat = COAT_TINT[pet.coat];
  const furHex = coat ? coat.fur : preset.fur;
  const muzHex = coat ? coat.muzzle : preset.muzzle;
  const wear = Array.isArray(pet.wear) ? pet.wear : [];

  // 4.6.2:毛和衣服加上纹理和凹凸,告别光滑塑料感
  const fur = makeFurTextures();
  const cloth = makeFabricTextures();
  const furM = makeMat(furHex, 0.86, 0.02, { map: fur.map, bumpMap: fur.bump, bumpScale: 0.9 });
  const muzM = makeMat(muzHex, 0.8, 0.02, { map: fur.map, bumpMap: fur.bump, bumpScale: 0.5 });
  const darkM = makeMat(0x231a16, 0.65, 0.05);
  const outfitM = makeMat(preset.outfit, 0.8, 0.06, { map: cloth.map, bumpMap: cloth.bump, bumpScale: 0.6 });
  const shirtM = makeMat(preset.shirt, 0.82, 0.04, { map: cloth.map, bumpMap: cloth.bump, bumpScale: 0.35 });
  const chairM = makeMat(0x361d11, 0.78, 0.05);
  const goldM = makeMat(0xe5b84b, 0.25, 0.88);

  const root = new THREE.Group();
  root.rotation.order = 'YXZ';                       // 4.7.3：先按座位转向，再在自己的方向上往后翻（连人带椅后翻）

  // 木椅靠背（角色背后可见轮廓）
  const chairBack = new THREE.Mesh(new THREE.BoxGeometry(0.68, 0.76, 0.07), chairM);
  chairBack.position.set(0, 1.02, -0.34);
  chairBack.castShadow = true;
  root.add(chairBack);
  for (const sx of [-0.30, 0.30]) {
    const post = new THREE.Mesh(new THREE.CylinderGeometry(0.035, 0.04, 1.44, 8), chairM);
    post.position.set(sx, 0.72, -0.34);
    root.add(post);
  }

  // 上半身主轴（用于呼吸、前倾压迫、出局倒桌！）
  const bodyRig = new THREE.Group();
  bodyRig.position.set(0, 0.68, -0.06);
  root.add(bodyRig);

  const bk = preset.bulk;
  // 宽阔酒馆胸膛 & 修身马甲（圆润雕塑过渡，不再显僵硬）
  const chest = new THREE.Mesh(new THREE.CylinderGeometry(0.28 * bk, 0.22 * bk, 0.54, 18), outfitM);
  chest.scale.set(1.18, 1.0, 0.78);
  chest.position.set(0, 0.34, 0);
  chest.castShadow = true;
  chest.receiveShadow = true;
  bodyRig.add(chest);

  const collarTor = new THREE.Mesh(new THREE.TorusGeometry(0.145 * bk, 0.032, 8, 18), outfitM);
  collarTor.rotation.x = Math.PI / 2 + 0.15;
  collarTor.position.set(0, 0.60, 0.02);
  bodyRig.add(collarTor);

  // 内搭 V 领衬衫 + 左右翻领
  const vNeck = new THREE.Mesh(new THREE.ConeGeometry(0.13 * bk, 0.28, 4), shirtM);
  vNeck.rotation.z = Math.PI;
  vNeck.rotation.y = Math.PI / 4;
  vNeck.scale.set(1.0, 1.0, 0.35);
  vNeck.position.set(0, 0.48, 0.172 * bk);
  bodyRig.add(vNeck);

  const lapelM = makeMat(0x161214, 0.72, 0.1);
  for (const sx of [-1, 1]) {
    const lap = new THREE.Mesh(new THREE.BoxGeometry(0.065 * bk, 0.24, 0.028), lapelM);
    lap.position.set(sx * 0.088 * bk, 0.49, 0.185 * bk);
    lap.rotation.z = -sx * 0.34;
    lap.rotation.y = sx * 0.18;
    bodyRig.add(lap);
  }

  // 自然圆滑肩膀
  for (const sx of [-1, 1]) {
    const sh = new THREE.Mesh(new THREE.SphereGeometry(0.135 * bk, 16, 12), spKey === 'shiba' ? furM : outfitM);
    sh.scale.set(1.08, 0.92, 0.94);
    sh.position.set(sx * 0.31 * bk, 0.52, 0);
    sh.castShadow = true;
    bodyRig.add(sh);
  }

  // 标志性金链 / 领结装饰
  if (preset.chain || wear.some(w => w.includes('scarf') || w.includes('chain'))) {
    const chain = new THREE.Mesh(new THREE.TorusGeometry(0.14 * bk, 0.015, 8, 22, Math.PI), goldM);
    chain.position.set(0, 0.54, 0.18 * bk);
    chain.rotation.z = Math.PI;
    chain.rotation.x = 0.25;
    bodyRig.add(chain);
  } else {
    const bowM = makeMat(0x9e1b32, 0.55);
    const bowL = new THREE.Mesh(new THREE.ConeGeometry(0.042, 0.075, 6), bowM);
    bowL.rotation.z = -Math.PI / 2;
    bowL.position.set(-0.04, 0.585, 0.195 * bk);
    const bowR = new THREE.Mesh(new THREE.ConeGeometry(0.042, 0.075, 6), bowM);
    bowR.rotation.z = Math.PI / 2;
    bowR.position.set(0.04, 0.585, 0.195 * bk);
    const bowC = new THREE.Mesh(new THREE.SphereGeometry(0.026, 8, 8), bowM);
    bowC.position.set(0, 0.585, 0.20 * bk);
    bodyRig.add(bowL, bowR, bowC);
  }

  // 颈部 + 可自由转头盯人的雕塑感拟人动物头部
  const neck = new THREE.Mesh(new THREE.CylinderGeometry(0.098, 0.125, 0.16, 14), furM);
  neck.position.set(0, 0.65, 0.01);
  bodyRig.add(neck);

  const head = new THREE.Group();
  head.position.set(0, 0.80, 0.03);
  bodyRig.add(head);

  // 雕塑颅骨 + 颊部蓬毛（彻底告别死板圆球+方块嘴）
  const cranium = new THREE.Mesh(new THREE.SphereGeometry(0.22, 22, 18), furM);
  cranium.scale.set(spKey === 'bear' ? 1.08 : 0.96, 1.0, 1.06);
  cranium.castShadow = true;
  cranium.receiveShadow = true;
  head.add(cranium);

  for (const sx of [-1, 1]) {
    // 4.6.2:腮毛收小、往后贴,不再像两团棉花
    const cheek = new THREE.Mesh(new THREE.SphereGeometry(0.092, 18, 14), spKey === 'fox' || spKey === 'shiba' ? muzM : furM);
    cheek.scale.set(1.08, 0.72, 0.8);
    cheek.position.set(sx * 0.128, -0.06, 0.065);
    cheek.rotation.z = sx * 0.35;
    head.add(cheek);
  }

  // 下颌与圆润雕塑吻部（物种辨识度拉满）
  const jaw = new THREE.Group();
  jaw.position.set(0, -0.048, 0.145);
  head.add(jaw);

  if (preset.snout === 'beak') {
    const beakM = makeMat(0xf0932b, 0.42, 0.08);
    const upper = new THREE.Mesh(new THREE.ConeGeometry(0.072, 0.19, 12), beakM);
    upper.rotation.x = Math.PI / 2;
    upper.position.set(0, 0.02, 0.08);
    jaw.add(upper);
    const facePatch = new THREE.Mesh(new THREE.SphereGeometry(0.18, 16, 12), muzM);
    facePatch.position.set(0, -0.02, 0.065);
    facePatch.scale.set(0.95, 0.85, 0.85);
    head.add(facePatch);
  } else {
    const sLen = preset.snout === 'long' ? 0.21 : preset.snout === 'sharp' ? 0.20 : preset.snout === 'boxy' ? 0.17 : 0.125;
    const sWid = preset.snout === 'wide' ? 0.135 : preset.snout === 'boxy' ? 0.125 : preset.snout === 'sharp' ? 0.088 : 0.108;
    // 主吻部（椭球微锥雕塑，告别方块棱角）
    const snout = new THREE.Mesh(new THREE.SphereGeometry(sWid, 18, 14), muzM);
    snout.scale.set(1.06, 0.72, sLen / sWid);
    snout.position.set(0, 0.014, sLen * 0.42);
    snout.castShadow = true;
    jaw.add(snout);

    // 圆润鼻梁过渡
    const bridge = new THREE.Mesh(new THREE.CapsuleGeometry(sWid * 0.48, sLen * 0.58, 6, 10), furM);
    bridge.rotation.x = Math.PI / 2 + 0.14;
    bridge.position.set(0, 0.056, sLen * 0.34);
    jaw.add(bridge);

    // 下巴
    const chin = new THREE.Mesh(new THREE.SphereGeometry(sWid * 0.72, 14, 10), muzM);
    chin.scale.set(1.0, 0.56, 1.15);
    chin.position.set(0, -0.052, sLen * 0.38);
    jaw.add(chin);

    // 亮润深色鼻头
    const noseM = makeMat(0x1b1514, 0.28, 0.18);
    const nose = new THREE.Mesh(new THREE.SphereGeometry(preset.snout === 'wide' ? 0.048 : 0.036, 14, 10), noseM);
    nose.scale.set(1.32, 0.82, 0.85);
    nose.position.set(0, 0.042, sLen * 1.12);
    jaw.add(nose);

    // 酷痞微翘嘴线
    const mouth = new THREE.Mesh(new THREE.CapsuleGeometry(0.008, sWid * 0.82, 4, 6), darkM);
    mouth.rotation.z = Math.PI / 2 + 0.08;
    mouth.position.set(0, -0.028, sLen * 0.96);
    jaw.add(mouth);
  }

  // 眼神系统（带眼白、瞳色发光虹膜、上下眼皮与可皱紧的浓眉！）
  const eDef = EYE_COL[pet.eyes] || EYE_COL.amber;
  const eyeLeftHex = Array.isArray(eDef) ? eDef[0] : eDef;
  const eyeRightHex = Array.isArray(eDef) ? eDef[1] : eDef;
  const eyes = [];
  const brows = [];
  const eyeWhiteM = makeMat(0xf4ecdf, 0.3, 0.0, { emissive: 0x3b2d1d, emissiveIntensity: 0.25 });
  const glintM = new THREE.MeshBasicMaterial({ color: 0xffffff });

  for (const s of [-1, 1]) {
    const eyeGrp = new THREE.Group();
    eyeGrp.position.set(s * 0.082, 0.045, 0.195);
    const sclera = new THREE.Mesh(new THREE.SphereGeometry(0.038, 12, 10), eyeWhiteM);
    sclera.scale.set(1.05, 0.86, 0.55);
    eyeGrp.add(sclera);

    const irisHex = s < 0 ? eyeLeftHex : eyeRightHex;
    const irisM = makeMat(irisHex, 0.2, 0.1, { emissive: irisHex, emissiveIntensity: irisHex === 0x1b1615 ? 0.0 : 0.55 });
    const iris = new THREE.Mesh(new THREE.SphereGeometry(0.024, 10, 8), irisM);
    iris.position.set(0, 0, 0.016);
    iris.scale.set(0.95, 1.0, 0.5);
    eyeGrp.add(iris);

    const pupil = new THREE.Mesh(new THREE.SphereGeometry(0.013, 8, 6), darkM);
    pupil.position.set(0, 0, 0.024);
    eyeGrp.add(pupil);

    // 眼神光:一个小亮点,眼睛立刻有神
    const glint = new THREE.Mesh(new THREE.SphereGeometry(0.0055, 8, 6), glintM);
    glint.position.set(0.009, 0.01, 0.03);
    eyeGrp.add(glint);

    head.add(eyeGrp);
    eyes.push(eyeGrp);

    // 浓厚可动的眉骨（决定“审视/怀疑/嚣张/惊恐”神态的关键！）
    const brow = new THREE.Mesh(new THREE.BoxGeometry(0.095, 0.028, 0.045), darkM);
    brow.position.set(s * 0.084, 0.092, 0.205);
    brow.rotation.z = -s * 0.16;               // 默认带一点酒馆老手的压迫锐角
    head.add(brow);
    brows.push(brow);
  }

  // 物种专属耳朵
  const ears = [];
  for (const s of [-1, 1]) {
    const ear = new THREE.Group();
    ear.position.set(s * 0.145, 0.18, -0.02);
    if (preset.ears === 'pointed' || preset.ears === 'tall' || preset.ears === 'cat') {
      const eh = preset.ears === 'tall' ? 0.25 : preset.ears === 'pointed' ? 0.21 : 0.16;
      const eOut = new THREE.Mesh(new THREE.ConeGeometry(0.072, eh, 4), furM);
      eOut.position.y = eh * 0.5;
      eOut.rotation.y = Math.PI / 4;
      ear.add(eOut);
      const eIn = new THREE.Mesh(new THREE.ConeGeometry(0.04, eh * 0.68, 4), muzM);
      eIn.position.set(0, eh * 0.44, 0.02);
      eIn.rotation.y = Math.PI / 4;
      ear.add(eIn);
      ear.rotation.z = -s * 0.24;
    } else if (preset.ears === 'long') {
      const eOut = new THREE.Mesh(new THREE.CapsuleGeometry(0.048, 0.26, 6, 10), furM);
      eOut.position.y = 0.17;
      eOut.scale.set(1, 1, 0.55);
      ear.add(eOut);
      ear.rotation.z = -s * (s > 0 ? 0.38 : 0.14);   // 一只微折更酷痞
    } else if (preset.ears === 'round' || preset.ears === 'tiny') {
      const rad = preset.ears === 'tiny' ? 0.048 : 0.078;
      ear.add(new THREE.Mesh(new THREE.SphereGeometry(rad, 12, 10), furM));
      ear.position.set(s * 0.17, 0.16, -0.02);
    }
    head.add(ear);
    ears.push(ear);
  }

  // 可选穿戴饰品映射（皇冠、墨镜、礼帽）
  if (wear.some(w => w.includes('crown') || w.includes('halo'))) {
    const crown = new THREE.Mesh(new THREE.CylinderGeometry(0.11, 0.09, 0.09, 6), goldM);
    crown.position.set(0, 0.25, 0.01);
    head.add(crown);
  } else if (wear.some(w => w.includes('hat') || w.includes('beret') || w.includes('helmet'))) {
    const brim = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.29, 0.03, 16), outfitM);
    brim.position.set(0, 0.21, 0.01);
    const top = new THREE.Mesh(new THREE.CylinderGeometry(0.16, 0.19, 0.15, 16), outfitM);
    top.position.set(0, 0.29, 0.01);
    head.add(brim, top);
  }
  if (wear.some(w => w.includes('shade') || w.includes('glass') || w.includes('goggle'))) {
    // 双片复古飞行员墨镜 + 金色细镜架
    const glassM = makeMat(0x101318, 0.12, 0.90);
    for (const sx of [-1, 1]) {
      const lens = new THREE.Mesh(new THREE.CylinderGeometry(0.052, 0.046, 0.014, 14), glassM);
      lens.rotation.x = Math.PI / 2;
      lens.scale.set(1.18, 1.0, 0.85);
      lens.position.set(sx * 0.084, 0.048, 0.228);
      head.add(lens);
      const rim = new THREE.Mesh(new THREE.TorusGeometry(0.051, 0.006, 6, 16), goldM);
      rim.scale.set(1.18, 0.85, 1.0);
      rim.position.set(sx * 0.084, 0.048, 0.232);
      head.add(rim);
    }
    const bridge = new THREE.Mesh(new THREE.BoxGeometry(0.06, 0.010, 0.010), goldM);
    bridge.position.set(0, 0.058, 0.232);
    head.add(bridge);
  }

  // ---------------------------------------------------------------- 左臂（持牌手）
  const leftArm = new THREE.Group();
  leftArm.position.set(0.36 * bk, 0.50, 0.02);
  bodyRig.add(leftArm);
  const lUpper = new THREE.Mesh(new THREE.CapsuleGeometry(0.078, 0.26, 6, 10), spKey === 'shiba' ? furM : outfitM);
  lUpper.position.set(0, -0.15, 0.08);
  lUpper.rotation.x = -0.45;
  lUpper.castShadow = true;
  leftArm.add(lUpper);

  const leftFore = new THREE.Group();
  leftFore.position.set(-0.04, -0.28, 0.22);
  leftArm.add(leftFore);
  const lForeMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.066, 0.24, 6, 10), furM);
  lForeMesh.rotation.x = Math.PI * 0.42;
  lForeMesh.position.set(-0.04, -0.02, 0.14);
  lForeMesh.castShadow = true;
  leftFore.add(lForeMesh);

  const handCards = buildHandCards();
  handCards.position.set(-0.06, 0.03, 0.28);
  handCards.rotation.set(0.28, -0.22, 0.12);
  leftFore.add(handCards);

  // ---------------------------------------------------------------- 右臂（持 3D 左轮手枪！）
  const rightArm = new THREE.Group();
  rightArm.position.set(-0.36 * bk, 0.50, 0.02);
  bodyRig.add(rightArm);
  const rUpper = new THREE.Mesh(new THREE.CapsuleGeometry(0.078, 0.26, 6, 10), spKey === 'shiba' ? furM : outfitM);
  rUpper.position.set(0, -0.15, 0.08);
  rUpper.rotation.x = -0.45;
  rUpper.castShadow = true;
  rightArm.add(rUpper);

  const rightFore = new THREE.Group();
  rightFore.position.set(0.04, -0.28, 0.22);
  rightArm.add(rightFore);
  const rForeMesh = new THREE.Mesh(new THREE.CapsuleGeometry(0.066, 0.24, 6, 10), furM);
  rForeMesh.rotation.x = Math.PI * 0.42;
  rForeMesh.position.set(0.04, -0.02, 0.14);
  rForeMesh.castShadow = true;
  rightFore.add(rForeMesh);

  const revolver = buildRevolver(1.24);
  revolver.position.set(0.05, 0.03, 0.30);
  revolver.rotation.set(-0.08, 0.25, 0.0);
  rightFore.add(revolver);

  // 头顶锚点（给 3D 投影悬浮名字 + 0|6 弹巢 HUD 用）
  const tagAnchor = new THREE.Object3D();
  tagAnchor.position.set(0, 1.88, 0.04);
  root.add(tagAnchor);

  // 脸部锚点（给惩罚/特写镜头对焦用）
  const faceAnchor = new THREE.Object3D();
  faceAnchor.position.set(0, 1.48, 0.12);
  root.add(faceAnchor);

  const snoutLen = preset.snout === 'beak' ? 0.16
    : preset.snout === 'long' ? 0.21
    : preset.snout === 'sharp' ? 0.20
    : preset.snout === 'boxy' ? 0.17 : 0.125;
  const hasHat = wear.some(w => w.includes('hat') || w.includes('beret') || w.includes('helmet'));
  const hasShades = wear.some(w => w.includes('shade') || w.includes('glass') || w.includes('goggle'));

  root.userData = {
    bodyRig, head, jaw, eyes, brows, ears, leftArm, leftFore, rightArm, rightFore,
    handCards, revolver, tagAnchor, faceAnchor, bulk: bk, snoutLen, hasHat, hasShades,
    // 动画内部平滑态
    lookYaw: 0, lookPitch: 0, slump: 0, playPulse: 0, accusePulse: 0,
    rouletteMode: 'none', rouletteT: 0, alive: true,
    ghost: false, ghostK: 0, flinch: 0,
    seed: Math.random() * 20,
  };
  return root;
}

/** 构造屏幕底部第一人称玩家双手（左手半露指手套托牌，右手握 3D 金属左轮，还原图二前景沉浸感！） */
export function buildFirstPersonHands(pet = {}) {
  const spKey = SPECIES_PRESET[pet.sp] ? pet.sp : 'cat';
  const preset = SPECIES_PRESET[spKey];
  const coat = COAT_TINT[pet.coat];
  const furM = makeMat(coat ? coat.fur : preset.fur, 0.78, 0.04);
  const gloveM = makeMat(0x261c17, 0.72, 0.12);
  const strapM = makeMat(0x6e4326, 0.65, 0.14);

  const rig = new THREE.Group();

  // 左前臂 + 半露指手套（悬于左下桌面边缘）
  const left = new THREE.Group();
  left.position.set(-0.46, -0.44, -0.78);
  left.rotation.set(0.18, 0.38, -0.14);
  const lArm = new THREE.Mesh(new THREE.CapsuleGeometry(0.072, 0.36, 6, 10), furM);
  lArm.rotation.x = Math.PI * 0.45;
  lArm.position.set(0, -0.02, 0.16);
  left.add(lArm);
  const lGlove = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.085, 0.16), gloveM);
  lGlove.position.set(0.01, 0.01, -0.06);
  left.add(lGlove);
  const lStrap = new THREE.Mesh(new THREE.CylinderGeometry(0.076, 0.078, 0.045, 12), strapM);
  lStrap.rotation.x = Math.PI * 0.45;
  lStrap.position.set(0, -0.01, 0.04);
  left.add(lStrap);
  for (let i = 0; i < 4; i++) {
    const f = new THREE.Mesh(new THREE.CapsuleGeometry(0.018, 0.06, 4, 6), furM);
    f.rotation.x = Math.PI * 0.38;
    f.position.set(-0.042 + i * 0.028, 0.018, -0.145);
    left.add(f);
  }
  rig.add(left);

  // 右前臂 + 手握 3D 金属左轮（斜置右下，清晰露出 6 孔弹巢，不遮按钮）
  const right = new THREE.Group();
  right.position.set(0.58, -0.52, -0.82);
  right.rotation.set(0.14, -0.48, 0.12);
  const rArm = new THREE.Mesh(new THREE.CapsuleGeometry(0.068, 0.36, 6, 10), furM);
  rArm.rotation.x = Math.PI * 0.45;
  rArm.position.set(0, -0.02, 0.16);
  right.add(rArm);
  const rGlove = new THREE.Mesh(new THREE.BoxGeometry(0.135, 0.08, 0.145), gloveM);
  rGlove.position.set(-0.01, 0.01, -0.05);
  right.add(rGlove);
  const rStrap = new THREE.Mesh(new THREE.CylinderGeometry(0.072, 0.074, 0.045, 12), strapM);
  rStrap.rotation.x = Math.PI * 0.45;
  rStrap.position.set(0, -0.01, 0.04);
  right.add(rStrap);

  const gun = buildRevolver(1.08);
  gun.position.set(-0.03, 0.075, -0.14);
  gun.rotation.set(0.14, Math.PI - 0.58, -0.18);   // 斜角露出 6 孔金属弹巢，画面更有张力
  right.add(gun);
  rig.add(right);

  // 轻柔近景暖补光（不投射阴影），让玩家自己的露指手套与 3D 金属左轮浮现金属高光
  const fpFill = new THREE.PointLight(0xffc384, 1.15, 2.0, 1.6);
  fpFill.position.set(0.10, 0.20, -0.45);
  rig.add(fpFill);

  rig.userData = { left, right, gun, baseLeft: left.position.clone(), baseRight: right.position.clone() };
  return rig;
}

// 复用临时四元数与向量，避免动画帧频繁 GC
const _m4 = new THREE.Matrix4();
const _qArm = new THREE.Quaternion();
const _qForeGoal = new THREE.Quaternion();
const _qForeLocal = new THREE.Quaternion();
const _qForeIdle = new THREE.Quaternion();
const _qForeBody = new THREE.Quaternion();
const _qGunGoal = new THREE.Quaternion();
const _qGunLocal = new THREE.Quaternion();
const _qGunIdle = new THREE.Quaternion();
const _vElbow = new THREE.Vector3();
const _vHandTarget = new THREE.Vector3();
const _vGunPos = new THREE.Vector3();
const _vTemple = new THREE.Vector3();
const _vUp = new THREE.Vector3(0, 1, 0);
const _vFwd = new THREE.Vector3(0, 0, 1);
const _eIdleFore = new THREE.Euler(0.08, 0.12, 0);
const _eIdleGun = new THREE.Euler(-0.08, 0.22, 0);

/** 逐帧驱动某位对手角色的呼吸、眨眼、盯人转头、出牌、喊骗子、左轮轮盘演出与中弹出局倒地 */
/** 4.7.0 幽灵模式：出局的人变成半透明的小幽灵继续观战（一次性把材质换成半透明冷蓝色） */
export function setGhost(char, on) {
  const ud = char.userData;
  if (!!on === ud.ghost) return;
  ud.ghost = !!on;
  char.traverse((o) => {
    if (!o.isMesh || !o.material) return;
    const mats = Array.isArray(o.material) ? o.material : [o.material];
    if (on) {
      if (!o.userData.solidMat) o.userData.solidMat = o.material;
      const gm = mats.map((m) => {
        const c = m.clone();
        c.transparent = true;
        c.opacity = 0.38;
        c.depthWrite = false;
        if (c.color) c.color.lerp(new THREE.Color(0xbfe4ff), 0.55);
        if ('emissive' in c && c.emissive) { c.emissive.setHex(0x5fa8d8); c.emissiveIntensity = 0.35; }
        return c;
      });
      o.material = Array.isArray(o.material) ? gm : gm[0];
      o.castShadow = false;
    } else if (o.userData.solidMat) {
      o.material = o.userData.solidMat;
      o.castShadow = true;
    }
  });
  ud.revolver.visible = !on;
  ud.handCards.visible = !on;
  resetFx(char);                                     // 4.7.3：收起淘汰动作的道具，幽灵坐直
}

export function animateCharacter(char, t, dt, {
  isTurn = false,
  alive = true,
  lookTargetWorld = null,
  rouletteState = null, // null | { elapsed, bang, fireAt }
  watchShot = null,     // 4.7.0 别人在扣扳机：{ elapsed, bang, fireAt }（旁观者往后缩、枪响时一哆嗦）
} = {}) {
  const ud = char.userData;
  const s = ud.seed;
  ud.alive = alive;
  const fireAt = rouletteState ? (rouletteState.fireAt || 1.95) : 1.95;

  // 1. 出局倒地插值（幽灵：先倒下，再慢慢飘起来坐直）
  const wantSlump = (alive || ud.ghost) ? 0 : 1;
  ud.slump += (wantSlump - ud.slump) * Math.min(1, dt * 6.5);
  ud.ghostK += ((ud.ghost ? 1 : 0) - ud.ghostK) * Math.min(1, dt * 1.6);
  const sl = ud.slump;
  const gk = ud.ghostK;

  // 旁观者反应：扣扳机前往后缩，枪响那一下哆嗦
  let flinchGoal = 0;
  if (watchShot && alive && !ud.ghost) {
    const el = watchShot.elapsed;
    const fa = watchShot.fireAt || 2.5;
    if (el > 0.5 && el < fa) flinchGoal = 0.6 + 0.4 * Math.min(1, (el - 0.5) / Math.max(0.1, fa - 0.5));
    if (el >= fa && el < fa + 0.35 && watchShot.bang) flinchGoal = 1.6;
  }
  ud.flinch += (flinchGoal - ud.flinch) * Math.min(1, dt * 9);
  const fl = ud.flinch;

  // 2. 呼吸与轮到时的前倾压迫
  const breath = Math.sin(t * 2.1 + s) * 0.016 * (1 - sl);
  const turnLean = (isTurn && alive && !rouletteState) ? 0.11 : 0;
  const ghostBob = gk * (0.2 + Math.sin(t * 1.6 + s) * 0.05);
  ud.bodyRig.position.y = 0.68 + breath - sl * 0.24 + ghostBob;
  ud.bodyRig.rotation.x = turnLean + sl * 0.72 - fl * 0.12 + gk * Math.sin(t * 0.9 + s) * 0.06;
  ud.bodyRig.rotation.z = sl * 0.26 + gk * Math.sin(t * 1.3 + s) * 0.05 + (fl > 1.2 ? Math.sin(t * 60) * 0.02 : 0);

  // 3. 眨眼（自然非同步）
  const blinkCycle = (t * 0.36 + s * 0.7) % 1;
  const eyeScaleY = (!alive && !ud.ghost) ? 0.12 : (fl > 1.2 ? 0.2 : (blinkCycle > 0.94 ? 0.15 : 1.0));
  for (const e of ud.eyes) e.scale.y = eyeScaleY;

  // 4. 转头盯人（盯住当前出牌/喊骗子的人，或在轮到你时直视镜头！）
  let targetYaw = 0;
  let targetPitch = 0;
  if ((alive || ud.ghost) && lookTargetWorld && !rouletteState) {
    const local = char.worldToLocal(lookTargetWorld.clone());
    targetYaw = Math.max(-0.62, Math.min(0.62, Math.atan2(local.x, Math.max(0.2, local.z))));
    targetPitch = Math.max(-0.22, Math.min(0.24, -Math.atan2(local.y - 1.48, Math.hypot(local.x, local.z))));
  }
  if (rouletteState) {
    targetYaw = -0.14;
    targetPitch = -0.05;
  }
  ud.lookYaw += (targetYaw - ud.lookYaw) * Math.min(1, dt * 6.0);
  ud.lookPitch += (targetPitch - ud.lookPitch) * Math.min(1, dt * 6.0);
  ud.head.rotation.y = ud.lookYaw * (1 - sl);
  ud.head.rotation.x = ud.lookPitch * (1 - sl) + sl * 0.35 - fl * 0.08;
  ud.head.rotation.z = 0;                               // 4.7.4 每帧归零侧倾，防止中弹后坐力 += 累乘永久歪头

  // 5. 眉骨神态（轮到/喊骗子时更凶狠，受罚时紧绷）
  const browTilt = rouletteState ? 0.32 : (isTurn ? 0.24 : 0.15);
  ud.brows[0].rotation.z = browTilt;
  ud.brows[1].rotation.z = -browTilt;
  ud.brows[0].position.y = rouletteState ? 0.082 : 0.092;
  ud.brows[1].position.y = rouletteState ? 0.082 : 0.092;

  // 6. 出牌甩手脉冲衰减
  ud.playPulse = Math.max(0, ud.playPulse - dt * 2.4);
  ud.accusePulse = Math.max(0, ud.accusePulse - dt * 1.8);
  const pp = Math.sin(ud.playPulse * Math.PI);
  ud.leftArm.rotation.x = -pp * 0.65 - sl * 0.3 - Math.min(1, fl) * 0.9;   // 旁观者抬起左手半捂眼
  ud.leftFore.rotation.x = pp * 0.35 + Math.min(1, fl) * 1.1;

  // 7. 右臂左轮手枪动作（平时稳稳架在桌沿指着牌桌 / 惩罚时高举旋转弹巢并扣扳机！）
  const gun = ud.revolver;
  const gud = gun.userData;
  gud.flashMat.opacity = 0;
  gud.smokeMat.opacity = Math.max(0, gud.smokeMat.opacity - dt * 0.55);
  if (gud.smokeMat.opacity > 0.01) {
    gud.smoke.position.y += dt * 0.18;
    gud.smoke.scale.addScalar(dt * 0.35);
  }

  if (rouletteState && alive) {
    const el = rouletteState.elapsed;
    // 用 bodyRig 空间精确四元数解算：右臂外展举至太阳穴外侧，左轮枪管水平直指太阳穴、准星朝上、6 孔弹巢正对镜头！
    // 4.7.4 空弹后迅速放下枪臂，避免 6 人桌举枪一直横捅邻座脸部
    const lift = Math.min(1, el / 0.55);
    const raiseEase = 1 - (1 - lift) * (1 - lift);
    const ease = (!rouletteState.bang && el > fireAt + 0.1)
      ? Math.max(0, 1 - (el - fireAt - 0.1) / 0.32)
      : raiseEase;
    const shiver = el > 0.9 && el < fireAt ? Math.sin(t * 48) * 0.022 : 0;

    let kick = 0;
    if (el >= fireAt && el < fireAt + 0.5) {
      const fireK = (el - fireAt) / 0.5;
      kick = Math.sin(Math.min(1, fireK * 2.5) * Math.PI);
      if (rouletteState.bang) {
        ud.head.rotation.z = kick * 0.36;
        ud.head.rotation.x -= kick * 0.28;
        gud.flashMat.opacity = Math.max(0, 1 - fireK * 3.0);
        gud.flash.scale.setScalar(0.95 + fireK * 1.45);
        if (fireK < 0.22) {
          gud.smoke.position.copy(gud.muzzle.position);
          gud.smoke.scale.setScalar(0.38);
          gud.smokeMat.opacity = 0.90;
        }
      } else {
        if (fireK < 0.18) {
          gud.smoke.position.copy(gud.muzzle.position);
          gud.smoke.scale.setScalar(0.16);
          gud.smokeMat.opacity = 0.32;
        }
      }
    }

    const bk = ud.bulk || 1.0;
    const armRecoil = kick * (rouletteState.bang ? 0.24 : 0.08);
    ud.rightArm.rotation.set(0.06 * ease + shiver, 0, -1.25 * ease - armRecoil);
    _qArm.setFromEuler(ud.rightArm.rotation);

    // 计算肘部在 bodyRig 中的位置（4.7.4 略收紧外展幅度，6 人桌不再捅到邻座嘴筒）
    _vElbow.copy(ud.rightFore.position).applyQuaternion(_qArm).add(ud.rightArm.position);
    _vHandTarget.set(-0.48 * bk - 0.04, 0.76 + armRecoil * 0.18, 0.16);
    _m4.lookAt(_vHandTarget, _vElbow, _vFwd);
    _qForeGoal.setFromRotationMatrix(_m4);
    _qForeLocal.copy(_qArm).invert().multiply(_qForeGoal);
    _qForeIdle.setFromEuler(_eIdleFore);
    ud.rightFore.quaternion.copy(_qForeIdle).slerp(_qForeLocal, ease);

    // 计算左轮在 bodyRig 中的准确枢轴位置，让 +Z 枪管水平直指右太阳穴、+Y 准星与击锤严格朝上！
    _qForeBody.copy(_qArm).multiply(ud.rightFore.quaternion);
    _vGunPos.copy(gun.position).applyQuaternion(_qForeBody).add(_vElbow);
    _vTemple.set(-0.16, 0.80 + kick * (rouletteState.bang ? 0.30 : 0.08), 0.11);
    _m4.lookAt(_vTemple, _vGunPos, _vUp);
    _qGunGoal.setFromRotationMatrix(_m4);
    _qGunLocal.copy(_qForeBody).invert().multiply(_qGunGoal);
    _qGunIdle.setFromEuler(_eIdleGun);
    gun.quaternion.copy(_qGunIdle).slerp(_qGunLocal, ease);

    const spinEnd = Math.max(1.35, fireAt - 0.6);
    if (el < spinEnd) {
      const spinSpeed = Math.max(0, (spinEnd - el) * 16.0 / Math.max(1, spinEnd / 1.35));
      gud.cylinder.rotation.z += dt * spinSpeed;
    }
  } else {
    // 平时：举在桌面上若即若离指着牌桌中心（还原图二剑拔弩张的气势）
    const aimIdle = Math.sin(t * 1.4 + s) * 0.04;
    const acc = Math.sin(ud.accusePulse * Math.PI);
    ud.rightArm.rotation.x = -0.32 - acc * 0.48 + aimIdle + sl * 0.55;
    ud.rightArm.rotation.z = sl * 0.3;
    ud.rightArm.rotation.y = 0;
    ud.rightFore.rotation.y = 0.12;
    ud.rightFore.rotation.x = 0.08 - acc * 0.18;
    ud.rightFore.rotation.z = 0;
    gun.rotation.set(-0.08, 0.22, 0);
  }

  // 8. 4.7.3 淘汰动作 / 空枪庆祝（覆盖上面的默认姿势，见 fx.js）
  applyFx(char, t, dt, { alive, rouletteState });
}
