// 萌宠骗子酒馆 3D · 暗调暖光地下酒馆室内场景（红砖墙、红木白圈圆桌、吊灯聚光锥、橙色霓虹灯条、酒桶吧台、冷青月光侧门与背景吟游乐手）
import * as THREE from 'three';
import {
  makeBrickTextures, makeTableTopTextures, makeWoodTexture, makeTableSignTexture, makeSoftGlowTexture,
} from './textures.js';

const CONE_VS = /* glsl */`
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
void main() {
  vUv = uv;
  vec4 mv = modelViewMatrix * vec4(position, 1.0);
  vV = -mv.xyz;
  vN = normalMatrix * normal;
  gl_Position = projectionMatrix * mv;
}`;

const CONE_FS = /* glsl */`
uniform vec3 uColor;
uniform float uTime;
varying vec2 vUv;
varying vec3 vN;
varying vec3 vV;
void main() {
  float ln = length(vN);
  float lv = length(vV);
  vec3 n = ln > 1e-5 ? vN / ln : vec3(0.0, 0.0, 1.0);
  vec3 v = lv > 1e-5 ? vV / lv : vec3(0.0, 0.0, 1.0);
  float edge = clamp(abs(dot(n, v)), 0.0, 1.0);
  float soft = edge * edge;
  float h = clamp(vUv.y, 0.0, 1.0);
  float vFade = h * (1.0 - (1.0 - h) * (1.0 - h) * 0.72);
  float shimmer = 0.92 + 0.08 * sin(uTime * 1.4 + vUv.x * 12.566);
  float a = clamp(soft * vFade * 0.145 * shimmer, 0.0, 0.35);
  gl_FragColor = vec4(uColor, a);
}`;

export function buildTavern(scene) {
  const root = new THREE.Group();
  scene.add(root);

  // 昏暗烟熏酒馆背景雾
  scene.background = new THREE.Color(0x0c0706);
  scene.fog = new THREE.FogExp2(0x120907, 0.085);

  const brick = makeBrickTextures();
  brick.map.repeat.set(3.4, 1.8);
  brick.bump.repeat.set(3.4, 1.8);
  const brickMat = new THREE.MeshStandardMaterial({
    map: brick.map, bumpMap: brick.bump, bumpScale: 0.045, roughness: 0.88, metalness: 0.04,
  });

  const pillarBrick = makeBrickTextures();
  pillarBrick.map.repeat.set(1.0, 2.2);
  pillarBrick.bump.repeat.set(1.0, 2.2);
  const pillarMat = new THREE.MeshStandardMaterial({
    map: pillarBrick.map, bumpMap: pillarBrick.bump, bumpScale: 0.05, roughness: 0.88, metalness: 0.04,
  });

  const darkWoodTex = makeWoodTexture('#2e1a10', '#160b06');
  darkWoodTex.repeat.set(3, 3);
  const darkWoodMat = new THREE.MeshStandardMaterial({ map: darkWoodTex, roughness: 0.82, metalness: 0.06 });

  const trimWoodMat = new THREE.MeshStandardMaterial({ color: 0x26150d, roughness: 0.76, metalness: 0.08 });
  const ironMat = new THREE.MeshStandardMaterial({ color: 0x222024, roughness: 0.45, metalness: 0.78 });
  const brassMat = new THREE.MeshStandardMaterial({ color: 0xd9a148, roughness: 0.34, metalness: 0.82 });

  // ---------------------------------------------------------------- 1. 房间外壳（地板、天花木梁、三面红砖墙）
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(12, 12), darkWoodMat);
  floor.rotation.x = -Math.PI / 2;
  floor.receiveShadow = true;
  root.add(floor);

  const ceiling = new THREE.Mesh(new THREE.PlaneGeometry(12, 12), trimWoodMat);
  ceiling.position.y = 3.85;
  ceiling.rotation.x = Math.PI / 2;
  root.add(ceiling);

  // 天花粗木横梁
  for (const z of [-2.4, -0.7, 1.1]) {
    const beam = new THREE.Mesh(new THREE.BoxGeometry(10.5, 0.24, 0.28), trimWoodMat);
    beam.position.set(0, 3.72, z);
    root.add(beam);
  }

  // 后墙、左墙、右墙
  const backWall = new THREE.Mesh(new THREE.PlaneGeometry(11.5, 4.2), brickMat);
  backWall.position.set(0, 2.0, -3.55);
  backWall.receiveShadow = true;
  root.add(backWall);

  const leftWall = new THREE.Mesh(new THREE.PlaneGeometry(9.0, 4.2), brickMat);
  leftWall.position.set(-4.35, 2.0, 0.5);
  leftWall.rotation.y = Math.PI / 2;
  root.add(leftWall);

  const rightWall = new THREE.Mesh(new THREE.PlaneGeometry(9.0, 4.2), brickMat);
  rightWall.position.set(4.35, 2.0, 0.5);
  rightWall.rotation.y = -Math.PI / 2;
  root.add(rightWall);

  // 踢脚护墙木板
  const wainscot = new THREE.Mesh(new THREE.BoxGeometry(11.4, 0.92, 0.08), trimWoodMat);
  wainscot.position.set(0, 0.46, -3.5);
  root.add(wainscot);

  // 图二标志性：右后方厚重红砖承重柱
  const pillar = new THREE.Mesh(new THREE.BoxGeometry(0.78, 3.9, 0.78), pillarMat);
  pillar.position.set(2.45, 1.95, -2.55);
  pillar.castShadow = true;
  pillar.receiveShadow = true;
  root.add(pillar);
  const pillarCap = new THREE.Mesh(new THREE.BoxGeometry(0.92, 0.14, 0.92), trimWoodMat);
  pillarCap.position.set(2.45, 3.65, -2.55);
  root.add(pillarCap);

  // 左后方冷青月光楼梯门洞（柔和渐暗雾青渐变，还原电影冷暖对比而不刺眼）
  const doorFrame = new THREE.Mesh(new THREE.BoxGeometry(1.55, 2.65, 0.18), trimWoodMat);
  doorFrame.position.set(-3.15, 1.48, -3.45);
  root.add(doorFrame);
  const dgC = document.createElement('canvas');
  dgC.width = 64; dgC.height = 128;
  const dgg = dgC.getContext('2d');
  const dGrd = dgg.createLinearGradient(0, 0, 0, 128);
  dGrd.addColorStop(0.0, '#2e5d6a');
  dGrd.addColorStop(0.45, '#1d3c47');
  dGrd.addColorStop(1.0, '#0c181d');
  dgg.fillStyle = dGrd;
  dgg.fillRect(0, 0, 64, 128);
  const doorTex = new THREE.CanvasTexture(dgC);
  doorTex.colorSpace = THREE.SRGBColorSpace;
  const doorBack = new THREE.Mesh(new THREE.PlaneGeometry(1.26, 2.35), new THREE.MeshBasicMaterial({ map: doorTex }));
  doorBack.position.set(-3.15, 1.48, -3.35);
  root.add(doorBack);
  // 门洞内斜梯台阶剪影
  for (let i = 0; i < 6; i++) {
    const step = new THREE.Mesh(new THREE.BoxGeometry(1.2, 0.08, 0.18), new THREE.MeshStandardMaterial({ color: 0x162228, roughness: 0.9 }));
    step.position.set(-3.15, 0.52 + i * 0.25, -3.32);
    root.add(step);
  }
  const rail = new THREE.Mesh(new THREE.BoxGeometry(1.35, 0.035, 0.04), ironMat);
  rail.position.set(-3.15, 1.66, -3.28);
  rail.rotation.z = 0.52;
  root.add(rail);

  // ---------------------------------------------------------------- 2. 霓虹灯条、红色壁灯与后景摆件
  // 图二标志性：正中红砖墙上的暖橙水平霓虹灯管
  const neonMat = new THREE.MeshBasicMaterial({ color: 0xff8a3d });
  const neonBar = new THREE.Mesh(new THREE.CylinderGeometry(0.022, 0.022, 1.55, 12), neonMat);
  neonBar.rotation.z = Math.PI / 2;
  neonBar.position.set(-0.08, 2.52, -3.46);
  root.add(neonBar);
  const neonGlowMat = new THREE.SpriteMaterial({
    map: makeSoftGlowTexture('rgba(255,160,78,0.85)', 'rgba(255,90,30,0.3)'),
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending,
  });
  const neonGlow = new THREE.Sprite(neonGlowMat);
  neonGlow.position.set(-0.08, 2.52, -3.42);
  neonGlow.scale.set(2.3, 0.52, 1);
  root.add(neonGlow);

  // 两盏暖红复古壁灯（纯自发光 + 光晕精灵，零额外真光源）
  const redGlowTex = makeSoftGlowTexture('rgba(255,96,68,0.95)', 'rgba(230,36,28,0.32)');
  for (const [sx, sy, sz] of [[-2.05, 2.38, -3.44], [1.45, 2.25, -3.44]]) {
    const sconce = new THREE.Mesh(new THREE.BoxGeometry(0.14, 0.18, 0.12), ironMat);
    sconce.position.set(sx, sy, sz);
    root.add(sconce);
    const bulb = new THREE.Mesh(new THREE.SphereGeometry(0.055, 10, 8), new THREE.MeshBasicMaterial({ color: 0xff4c38 }));
    bulb.position.set(sx, sy - 0.02, sz + 0.05);
    root.add(bulb);
    const sp = new THREE.Sprite(new THREE.SpriteMaterial({
      map: redGlowTex, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.85,
    }));
    sp.position.set(sx, sy - 0.02, sz + 0.08);
    sp.scale.setScalar(0.82);
    root.add(sp);
  }

  // 后墙老式立式钢琴 + 几排彩色酒瓶 + 橡木酒桶
  const piano = new THREE.Mesh(new THREE.BoxGeometry(1.55, 1.32, 0.56), trimWoodMat);
  piano.position.set(-0.32, 0.66, -3.12);
  root.add(piano);
  const keys = new THREE.Mesh(new THREE.BoxGeometry(1.36, 0.07, 0.24), new THREE.MeshStandardMaterial({ color: 0xd8cdb8, roughness: 0.6 }));
  keys.position.set(-0.32, 0.86, -2.76);
  root.add(keys);

  // 几只发光微暗的酒瓶
  const bottleCols = [0x4c9a3d, 0xc87424, 0x9c2830, 0x3b7688, 0xd9a13b];
  for (let i = 0; i < 6; i++) {
    const bm = new THREE.MeshStandardMaterial({
      color: bottleCols[i % bottleCols.length], roughness: 0.22, metalness: 0.15,
      emissive: bottleCols[i % bottleCols.length], emissiveIntensity: 0.14,
    });
    const b = new THREE.Mesh(new THREE.CylinderGeometry(0.032, 0.042, 0.24, 10), bm);
    b.position.set(-0.92 + i * 0.24, 1.44, -3.06);
    root.add(b);
  }

  // 酒桶 & 贴画
  const barrelMat = new THREE.MeshStandardMaterial({ color: 0x452617, roughness: 0.85 });
  for (const [bx, bz, s] of [[1.32, -2.95, 1.0], [-1.72, -3.05, 0.88], [3.15, -1.65, 1.05]]) {
    const bar = new THREE.Group();
    bar.position.set(bx, 0, bz);
    bar.scale.setScalar(s);
    const body = new THREE.Mesh(new THREE.CylinderGeometry(0.32, 0.30, 0.88, 16), barrelMat);
    body.position.y = 0.44;
    bar.add(body);
    for (const hy of [0.2, 0.68]) {
      const hoop = new THREE.Mesh(new THREE.TorusGeometry(0.315, 0.018, 8, 20), ironMat);
      hoop.rotation.x = Math.PI / 2;
      hoop.position.y = hy;
      bar.add(hoop);
    }
    root.add(bar);
  }

  // 左后角落低光吟游乐手剪影（致敬图二后景弹琴的酒馆乐手！）
  const bard = new THREE.Group();
  bard.position.set(-1.75, 0, -2.35);
  bard.rotation.y = 0.42;
  const bardCloth = new THREE.MeshStandardMaterial({ color: 0x2a2320, roughness: 0.9 });
  const bardFur = new THREE.MeshStandardMaterial({ color: 0x7a5138, roughness: 0.85 });
  const stool = new THREE.Mesh(new THREE.CylinderGeometry(0.22, 0.25, 0.68, 12), trimWoodMat);
  stool.position.y = 0.34;
  bard.add(stool);
  const bTorso = new THREE.Mesh(new THREE.CylinderGeometry(0.18, 0.22, 0.56, 12), bardCloth);
  bTorso.position.y = 0.96;
  bard.add(bTorso);
  const bHead = new THREE.Mesh(new THREE.SphereGeometry(0.17, 14, 12), bardFur);
  bHead.position.set(0, 1.38, 0.02);
  bard.add(bHead);
  // 宽檐礼帽
  const hatBrim = new THREE.Mesh(new THREE.CylinderGeometry(0.26, 0.27, 0.03, 14), bardCloth);
  hatBrim.position.set(0, 1.50, 0.02);
  const hatTop = new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.17, 0.14, 14), bardCloth);
  hatTop.position.set(0, 1.58, 0.02);
  bard.add(hatBrim, hatTop);
  // 木吉他
  const guitar = new THREE.Group();
  guitar.position.set(0.06, 0.96, 0.21);
  guitar.rotation.z = -0.38;
  guitar.add(new THREE.Mesh(new THREE.CylinderGeometry(0.14, 0.14, 0.06, 14), new THREE.MeshStandardMaterial({ color: 0x7b4522, roughness: 0.65 })));
  const neck = new THREE.Mesh(new THREE.BoxGeometry(0.04, 0.42, 0.03), trimWoodMat);
  neck.position.y = 0.26;
  guitar.add(neck);
  bard.add(guitar);
  root.add(bard);

  // ---------------------------------------------------------------- 3. 核心：红木白圈圆桌 + 桌牌立架
  const TABLE_Y = 0.78;
  const TABLE_R = 1.46;
  const tableTex = makeTableTopTextures();
  const tableTopMat = new THREE.MeshStandardMaterial({
    map: tableTex.map, bumpMap: tableTex.bump, bumpScale: 0.018, roughness: 0.46, metalness: 0.08,
  });
  const tableEdgeMat = new THREE.MeshStandardMaterial({ color: 0x3b1c10, roughness: 0.52, metalness: 0.12 });

  const tableGroup = new THREE.Group();
  root.add(tableGroup);

  const tabletop = new THREE.Mesh(
    new THREE.CylinderGeometry(TABLE_R, TABLE_R * 0.985, 0.09, 56),
    [tableEdgeMat, tableTopMat, tableEdgeMat],
  );
  tabletop.position.y = TABLE_Y - 0.045;
  tabletop.receiveShadow = true;
  tabletop.castShadow = true;
  tableGroup.add(tabletop);

  // 圆桌厚重滚边护沿（更有图二实木圆桌的厚重手感）
  const rim = new THREE.Mesh(new THREE.TorusGeometry(TABLE_R - 0.015, 0.048, 12, 64), tableEdgeMat);
  rim.rotation.x = Math.PI / 2;
  rim.position.y = TABLE_Y - 0.015;
  rim.receiveShadow = true;
  tableGroup.add(rim);

  const pedestal = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 0.56, TABLE_Y - 0.08, 18), trimWoodMat);
  pedestal.position.y = (TABLE_Y - 0.08) * 0.5;
  tableGroup.add(pedestal);

  // 桌面角落黄铜牌架（清晰展示本轮桌牌 K / Q / A）
  const easel = new THREE.Group();
  easel.position.set(-0.62, TABLE_Y, -0.34);
  easel.rotation.y = 0.36;
  const easelBase = new THREE.Mesh(new THREE.BoxGeometry(0.28, 0.032, 0.12), brassMat);
  easelBase.position.y = 0.016;
  easel.add(easelBase);
  const signMat = new THREE.MeshStandardMaterial({
    map: makeTableSignTexture('K'), roughness: 0.38, metalness: 0.12,
    emissive: 0x3a2818, emissiveIntensity: 0.35,
  });
  const signBoard = new THREE.Mesh(new THREE.BoxGeometry(0.25, 0.31, 0.022), [
    brassMat, brassMat, brassMat, brassMat, signMat, trimWoodMat,
  ]);
  signBoard.position.set(0, 0.175, -0.01);
  signBoard.rotation.x = -0.18;
  signBoard.castShadow = true;
  easel.add(signBoard);
  tableGroup.add(easel);

  let curRank = 'K';
  function setTableRank(rank) {
    if (!rank || rank === curRank) return;
    curRank = rank;
    if (signMat.map) signMat.map.dispose();
    signMat.map = makeTableSignTexture(rank);
    signMat.needsUpdate = true;
  }

  // ---------------------------------------------------------------- 4. 头顶工业搪瓷吊灯 + 体积暖光锥 + 飘浮浮尘
  const lampGroup = new THREE.Group();
  lampGroup.position.set(0, 2.75, -0.05);
  const cord = new THREE.Mesh(new THREE.CylinderGeometry(0.012, 0.012, 1.15, 8), ironMat);
  cord.position.y = 0.56;
  lampGroup.add(cord);
  const shade = new THREE.Mesh(
    new THREE.ConeGeometry(0.42, 0.24, 24, 1, true),
    new THREE.MeshStandardMaterial({ color: 0x1c1918, roughness: 0.45, metalness: 0.65, side: THREE.DoubleSide }),
  );
  lampGroup.add(shade);
  const bulbMesh = new THREE.Mesh(new THREE.SphereGeometry(0.085, 14, 10), new THREE.MeshBasicMaterial({ color: 0xffdf9e }));
  bulbMesh.position.y = -0.06;
  lampGroup.add(bulbMesh);

  const coneMat = new THREE.ShaderMaterial({
    vertexShader: CONE_VS, fragmentShader: CONE_FS,
    uniforms: { uColor: { value: new THREE.Color(0xffb463) }, uTime: { value: 0 } },
    transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, side: THREE.DoubleSide,
  });
  const cone = new THREE.Mesh(new THREE.CylinderGeometry(0.28, 1.85, 2.15, 32, 1, true), coneMat);
  cone.position.y = -1.12;
  cone.renderOrder = 3;
  lampGroup.add(cone);
  root.add(lampGroup);

  // 灯光束里的飘浮微尘
  const N_DUST = 52;
  const dustGeo = new THREE.BufferGeometry();
  const dustPos = new Float32Array(N_DUST * 3);
  const dustSeed = [];
  for (let i = 0; i < N_DUST; i++) {
    dustSeed.push({
      x: (Math.random() - 0.5) * 3.0,
      y: 0.88 + Math.random() * 1.9,
      z: (Math.random() - 0.5) * 2.8 - 0.2,
      s: 0.15 + Math.random() * 0.35,
      p: Math.random() * Math.PI * 2,
    });
  }
  dustGeo.setAttribute('position', new THREE.BufferAttribute(dustPos, 3));
  const dustMat = new THREE.PointsMaterial({
    map: makeSoftGlowTexture('rgba(255,228,175,0.9)', 'rgba(255,175,90,0.25)'),
    size: 0.055, transparent: true, depthWrite: false, blending: THREE.AdditiveBlending, opacity: 0.52,
  });
  const dust = new THREE.Points(dustGeo, dustMat);
  dust.frustumCulled = false;
  root.add(dust);

  // ---------------------------------------------------------------- 5. 电影级暖暗冷暖对比布光
  const hemi = new THREE.HemisphereLight(0x523626, 0x150c09, 0.82);
  scene.add(hemi);

  // 吊灯主聚光：照亮圆桌与对面角色面孔，投下戏剧性深影
  const keyLight = new THREE.SpotLight(0xffb86b, 14.5, 11, Math.PI * 0.38, 0.62, 1.35);
  keyLight.position.set(0, 2.78, 0.08);
  keyLight.target.position.set(0, 0.85, -0.25);
  keyLight.castShadow = true;
  keyLight.shadow.mapSize.set(1024, 1024);
  keyLight.shadow.bias = -0.0006;
  scene.add(keyLight, keyLight.target);

  // 角色脸部暖补光（避免正对面角色脸过黑看不清表情）
  const faceFill = new THREE.PointLight(0xffa458, 2.8, 6.2, 1.6);
  faceFill.position.set(0, 1.52, 0.18);
  scene.add(faceFill);

  // 左侧门洞冷青轮廓光（图二灵魂冷暖反差）
  const tealRim = new THREE.DirectionalLight(0x4eaec4, 0.85);
  tealRim.position.set(-4.0, 2.2, -2.5);
  scene.add(tealRim);

  // 后墙橙红霓虹背光
  const backGlow = new THREE.PointLight(0xff5b2e, 2.2, 5.5, 1.8);
  backGlow.position.set(0, 2.25, -2.6);
  scene.add(backGlow);

  function update(t) {
    // 吊灯极轻微摇晃 + 光影微呼吸
    lampGroup.rotation.z = Math.sin(t * 0.55) * 0.012;
    lampGroup.rotation.x = Math.cos(t * 0.42) * 0.008;
    coneMat.uniforms.uTime.value = t;
    keyLight.intensity = 14.5 + Math.sin(t * 2.3) * 0.35 + Math.sin(t * 7.1) * 0.14;
    // 乐手轻弹琴
    bard.rotation.z = Math.sin(t * 1.8) * 0.025;
    guitar.rotation.z = -0.38 + Math.sin(t * 3.6) * 0.03;
    // 浮尘轻飘
    for (let i = 0; i < N_DUST; i++) {
      const d = dustSeed[i];
      dustPos[i * 3] = d.x + Math.sin(t * d.s + d.p) * 0.12;
      dustPos[i * 3 + 1] = d.y + Math.sin(t * d.s * 0.7 + d.p * 1.3) * 0.09;
      dustPos[i * 3 + 2] = d.z + Math.cos(t * d.s * 0.8 + d.p) * 0.12;
    }
    dustGeo.attributes.position.needsUpdate = true;
  }

  return { root, TABLE_Y, TABLE_R, setTableRank, update };
}
