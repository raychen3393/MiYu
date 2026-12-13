// 萌宠骗子酒馆 3D · 程序化酒馆 PBR 贴图与复古扑克牌贴图（零外部资源、全离线）
import * as THREE from 'three';

function hash2(x, y) {
  const s = Math.sin(x * 127.1 + y * 311.7) * 43758.5453;
  return s - Math.floor(s);
}

/** 复古暗红砖墙纹理（彩色 + 凹凸贴图），还原地下酒馆的厚重红砖与深色灰缝 */
export function makeBrickTextures() {
  const w = 512, h = 512;
  const colC = document.createElement('canvas');
  colC.width = w; colC.height = h;
  const g = colC.getContext('2d');

  const bumpC = document.createElement('canvas');
  bumpC.width = w; bumpC.height = h;
  const bg = bumpC.getContext('2d');

  // 灰缝底色
  g.fillStyle = '#1b1310';
  g.fillRect(0, 0, w, h);
  bg.fillStyle = '#181818';
  bg.fillRect(0, 0, w, h);

  const rows = 12, cols = 6;
  const rh = h / rows, cw = w / cols;
  const mortar = 5;

  for (let r = 0; r < rows; r++) {
    const off = (r % 2) * (cw * 0.5);
    for (let c = -1; c <= cols; c++) {
      const n1 = hash2(c + r * 7, r * 3.1);
      const n2 = hash2(c * 2.3, r * 11.7);
      const x = c * cw + off + mortar * 0.5;
      const y = r * rh + mortar * 0.5;
      const bw = cw - mortar;
      const bh = rh - mortar;

      // 深暗砖红 ~ 烟熏褐红随机色差
      const rr = Math.round(92 + n1 * 48 - n2 * 18);
      const gg = Math.round(38 + n1 * 22 - n2 * 10);
      const bb = Math.round(28 + n1 * 14 - n2 * 8);
      const grad = g.createLinearGradient(x, y, x, y + bh);
      grad.addColorStop(0, `rgb(${rr + 10},${gg + 5},${bb + 3})`);
      grad.addColorStop(1, `rgb(${Math.max(20, rr - 14)},${Math.max(12, gg - 8)},${Math.max(10, bb - 6)})`);
      g.fillStyle = grad;
      g.fillRect(x, y, bw, bh);

      // 砖面微颗粒与烟熏渍
      for (let k = 0; k < 18; k++) {
        const px = x + hash2(c * 19 + k, r * 13) * bw;
        const py = y + hash2(r * 23 + k, c * 17) * bh;
        g.fillStyle = k % 2 ? 'rgba(18,8,6,0.22)' : 'rgba(210,130,90,0.08)';
        g.fillRect(px, py, 3 + (k % 5), 2 + (k % 3));
      }

      const bVal = Math.round(165 + n1 * 55);
      bg.fillStyle = `rgb(${bVal},${bVal},${bVal})`;
      bg.fillRect(x + 1, y + 1, bw - 2, bh - 2);
    }
  }

  const map = new THREE.CanvasTexture(colC);
  map.colorSpace = THREE.SRGBColorSpace;
  map.wrapS = map.wrapT = THREE.RepeatWrapping;
  const bump = new THREE.CanvasTexture(bumpC);
  bump.wrapS = bump.wrapT = THREE.RepeatWrapping;
  return { map, bump };
}

/** 暗色实木圆桌纹理（带同心木纹、使用划痕与标志性白色内圈） */
export function makeTableTopTextures() {
  const sz = 1024;
  const colC = document.createElement('canvas');
  colC.width = colC.height = sz;
  const g = colC.getContext('2d');

  const bumpC = document.createElement('canvas');
  bumpC.width = bumpC.height = sz;
  const bg = bumpC.getContext('2d');

  // 红木暖棕底色 + 中心提亮聚光底
  const rad = g.createRadialGradient(sz / 2, sz / 2, 40, sz / 2, sz / 2, sz * 0.52);
  rad.addColorStop(0.0, '#7c4328');
  rad.addColorStop(0.55, '#60301b');
  rad.addColorStop(0.86, '#431f11');
  rad.addColorStop(1.0, '#2a1209');
  g.fillStyle = rad;
  g.fillRect(0, 0, sz, sz);

  bg.fillStyle = '#808080';
  bg.fillRect(0, 0, sz, sz);

  // 拼接实木条纹与细腻木纤维
  const planks = 12;
  const pw = sz / planks;
  for (let i = 0; i < planks; i++) {
    const x0 = i * pw;
    const tone = (hash2(i, 4.7) - 0.5) * 18;
    g.fillStyle = tone > 0 ? `rgba(215,130,75,${(tone / 240).toFixed(3)})` : `rgba(22,8,4,${(-tone / 180).toFixed(3)})`;
    g.fillRect(x0, 0, pw, sz);
    // 拼缝线
    g.fillStyle = 'rgba(20,8,4,0.52)';
    g.fillRect(x0, 0, 2, sz);
    bg.fillStyle = '#383838';
    bg.fillRect(x0, 0, 2, sz);

    // 细腻木纹丝
    for (let s = 0; s < 26; s++) {
      const gx = x0 + hash2(i * 31, s * 7) * pw;
      g.strokeStyle = s % 2 ? 'rgba(26,10,5,0.16)' : 'rgba(195,120,70,0.09)';
      g.lineWidth = 1 + (s % 2);
      g.beginPath();
      g.moveTo(gx, 0);
      for (let y = 0; y <= sz; y += 64) {
        g.lineTo(gx + Math.sin(y * 0.012 + i + s) * 4, y);
      }
      g.stroke();
    }
  }

  // 岁月刮痕与淡淡酒杯印
  g.strokeStyle = 'rgba(245,215,180,0.09)';
  for (let i = 0; i < 38; i++) {
    const x = hash2(i, 9.1) * sz;
    const y = hash2(i * 3.7, 2.4) * sz;
    const a = hash2(i * 5, 1.3) * Math.PI * 2;
    const len = 18 + hash2(i, 8.2) * 55;
    g.lineWidth = 1.2;
    g.beginPath();
    g.moveTo(x, y);
    g.lineTo(x + Math.cos(a) * len, y + Math.sin(a) * len);
    g.stroke();
  }

  // 图二标志性：桌面内圈手绘白线（微磨损质感）
  g.save();
  g.translate(sz / 2, sz / 2);
  g.strokeStyle = 'rgba(248,238,220,0.72)';
  g.lineWidth = 7;
  g.beginPath();
  g.arc(0, 0, sz * 0.255, 0, Math.PI * 2);
  g.stroke();
  // 外圈极淡的装饰暗金压线
  g.strokeStyle = 'rgba(25,11,5,0.48)';
  g.lineWidth = 10;
  g.beginPath();
  g.arc(0, 0, sz * 0.445, 0, Math.PI * 2);
  g.stroke();
  g.restore();

  const map = new THREE.CanvasTexture(colC);
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(bumpC);
  return { map, bump };
}

/** 暗木地板/木柱纹理 */
export function makeWoodTexture(baseHex = '#382115', darkHex = '#1f110a') {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 256;
  const g = c.getContext('2d');
  g.fillStyle = baseHex;
  g.fillRect(0, 0, 256, 256);
  for (let i = 0; i < 64; i++) {
    const x = hash2(i, 1.7) * 256;
    g.fillStyle = i % 2 ? darkHex : 'rgba(210,145,90,0.08)';
    g.globalAlpha = i % 2 ? 0.34 : 0.6;
    g.fillRect(x, 0, 2 + (i % 4), 256);
  }
  g.globalAlpha = 1;
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.wrapS = tex.wrapT = THREE.RepeatWrapping;
  return tex;
}

const CARD_STYLE = {
  K: { label: 'K', sub: 'KING', col: '#2c4fc9', accent: '#6284f5', glyph: '♛' },
  Q: { label: 'Q', sub: 'QUEEN', col: '#c92a5e', accent: '#f06595', glyph: '♦' },
  A: { label: 'A', sub: 'ACE', col: '#0c855e', accent: '#38d9a9', glyph: '♠' },
  T: { label: '10', sub: 'TEN', col: '#6741d9', accent: '#9775fa', glyph: '♣' },
  J: { label: '王', sub: 'JOKER', col: '#d97706', accent: '#ffd43b', glyph: '★' },
  D: { label: '恶魔', sub: 'DEVIL', col: '#ff4d4f', accent: '#c92a2a', glyph: '♆' },   // 4.7.0 恶魔牌
};

const cardCache = new Map();

/** 生成复古酒馆 3D 扑克牌贴图（正/背面/假牌红叉标） */
export function getCardTexture(rank, { bad = false } = {}) {
  const key = `${rank || 'BACK'}|${bad ? 1 : 0}`;
  if (cardCache.has(key)) return cardCache.get(key);

  const w = 256, h = 360;
  const c = document.createElement('canvas');
  c.width = w; c.height = h;
  const g = c.getContext('2d');

  if (!rank) {
    // 牌背：暗酒红 + 鎏金菱格花纹
    const bg = g.createLinearGradient(0, 0, w, h);
    bg.addColorStop(0, '#7c1d2e');
    bg.addColorStop(0.5, '#591120');
    bg.addColorStop(1, '#360912');
    g.fillStyle = bg;
    g.fillRect(0, 0, w, h);

    g.strokeStyle = '#e6c280';
    g.lineWidth = 8;
    g.strokeRect(12, 12, w - 24, h - 24);
    g.lineWidth = 2.5;
    g.strokeStyle = 'rgba(230,194,128,0.65)';
    g.strokeRect(24, 24, w - 48, h - 48);

    // 菱格暗纹
    g.strokeStyle = 'rgba(230,194,128,0.20)';
    g.lineWidth = 1.5;
    for (let y = 32; y < h - 32; y += 26) {
      for (let x = 32; x < w - 32; x += 26) {
        g.beginPath();
        g.moveTo(x + 13, y); g.lineTo(x + 26, y + 13);
        g.lineTo(x + 13, y + 26); g.lineTo(x, y + 13);
        g.closePath();
        g.stroke();
      }
    }
    // 中央金色徽菱
    g.fillStyle = '#e6c280';
    g.beginPath();
    g.moveTo(w / 2, h / 2 - 46);
    g.lineTo(w / 2 + 34, h / 2);
    g.lineTo(w / 2, h / 2 + 46);
    g.lineTo(w / 2 - 34, h / 2);
    g.closePath();
    g.fill();
    g.fillStyle = '#591120';
    g.beginPath();
    g.arc(w / 2, h / 2, 13, 0, Math.PI * 2);
    g.fill();
  } else if (rank === 'D') {
    // 4.7.0 恶魔牌：焦黑底 + 血红描边 + 一对小恶魔角 + 三叉戟
    const bg = g.createRadialGradient(w / 2, h / 2, 10, w / 2, h / 2, h * 0.7);
    bg.addColorStop(0, '#3a0b10');
    bg.addColorStop(1, '#0d0405');
    g.fillStyle = bg;
    g.fillRect(0, 0, w, h);
    g.strokeStyle = '#ff4d4f';
    g.lineWidth = 8;
    g.strokeRect(10, 10, w - 20, h - 20);
    g.strokeStyle = 'rgba(255,77,79,0.35)';
    g.lineWidth = 2;
    g.strokeRect(22, 22, w - 44, h - 44);
    g.fillStyle = '#ff4d4f';
    for (const sx of [-1, 1]) {                     // 小恶魔角
      g.beginPath();
      g.moveTo(w / 2 + sx * 30, h / 2 - 70);
      g.quadraticCurveTo(w / 2 + sx * 62, h / 2 - 112, w / 2 + sx * 48, h / 2 - 132);
      g.quadraticCurveTo(w / 2 + sx * 46, h / 2 - 96, w / 2 + sx * 14, h / 2 - 76);
      g.closePath();
      g.fill();
    }
    g.font = '900 96px "Microsoft YaHei", sans-serif';
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText('♆', w / 2, h / 2 - 8);
    g.font = '900 40px "Microsoft YaHei", sans-serif';
    g.fillText('恶 魔', w / 2, h / 2 + 76);
    g.font = '800 18px "Microsoft YaHei", sans-serif';
    g.fillStyle = 'rgba(255,200,200,0.7)';
    g.fillText('DEVIL', w / 2, h / 2 + 112);
    g.textAlign = 'left';
    g.textBaseline = 'top';
    g.font = '900 26px "Microsoft YaHei", sans-serif';
    g.fillStyle = '#ff4d4f';
    g.fillText('♆', 26, 24);
  } else {
    const st = CARD_STYLE[rank] || CARD_STYLE.K;
    // 做旧象牙羊皮纸卡面
    const bg = g.createRadialGradient(w / 2, h / 2, 20, w / 2, h / 2, h * 0.65);
    bg.addColorStop(0, '#fffaf0');
    bg.addColorStop(0.8, '#f3e7cf');
    bg.addColorStop(1, '#dfc9a4');
    g.fillStyle = bg;
    g.fillRect(0, 0, w, h);

    g.strokeStyle = bad ? '#e03131' : '#b89b6e';
    g.lineWidth = bad ? 12 : 6;
    g.strokeRect(10, 10, w - 20, h - 20);
    g.strokeStyle = 'rgba(120,90,55,0.28)';
    g.lineWidth = 2;
    g.strokeRect(22, 22, w - 44, h - 44);

    // 左上 & 右下角标
    g.fillStyle = st.col;
    g.font = `900 ${st.label.length > 1 ? 34 : 42}px "Microsoft YaHei", sans-serif`;
    g.textAlign = 'left';
    g.textBaseline = 'top';
    g.fillText(st.label, 26, 24);
    g.font = '700 24px "Microsoft YaHei", sans-serif';
    g.fillText(st.glyph, 30, 72);

    g.save();
    g.translate(w - 26, h - 24);
    g.rotate(Math.PI);
    g.font = `900 ${st.label.length > 1 ? 34 : 42}px "Microsoft YaHei", sans-serif`;
    g.fillText(st.label, 0, 0);
    g.restore();

    // 中央超大主字与底纹
    g.globalAlpha = 0.14;
    g.fillStyle = st.accent;
    g.beginPath();
    g.arc(w / 2, h / 2, 74, 0, Math.PI * 2);
    g.fill();
    g.globalAlpha = 1;

    g.fillStyle = st.col;
    g.font = `900 ${rank === 'J' ? 112 : (st.label.length > 1 ? 104 : 132)}px "Microsoft YaHei", sans-serif`;
    g.textAlign = 'center';
    g.textBaseline = 'middle';
    g.fillText(st.label, w / 2, h / 2 - 4);

    g.font = '800 22px "Microsoft YaHei", sans-serif';
    g.fillStyle = 'rgba(55,38,24,0.65)';
    g.fillText(rank === 'J' ? '万能牌' : st.sub, w / 2, h / 2 + 78);

    if (bad) {
      // 翻开假牌：醒目血红大叉 + LIAR 印章
      g.strokeStyle = 'rgba(224,49,49,0.85)';
      g.lineWidth = 14;
      g.lineCap = 'round';
      g.beginPath();
      g.moveTo(42, 62); g.lineTo(w - 42, h - 62);
      g.moveTo(w - 42, 62); g.lineTo(42, h - 62);
      g.stroke();

      g.save();
      g.translate(w / 2, h / 2);
      g.rotate(-0.22);
      g.fillStyle = 'rgba(210,28,28,0.92)';
      g.fillRect(-82, -26, 164, 52);
      g.strokeStyle = '#ffd8d8';
      g.lineWidth = 3;
      g.strokeRect(-82, -26, 164, 52);
      g.fillStyle = '#fff5f5';
      g.font = '900 30px "Microsoft YaHei", sans-serif';
      g.textAlign = 'center';
      g.textBaseline = 'middle';
      g.fillText('假 牌 !', 0, 1);
      g.restore();
    }
  }

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  tex.anisotropy = 4;
  cardCache.set(key, tex);
  return tex;
}

/** 桌牌木立牌上的高对比大字纹理 */
export function makeTableSignTexture(rank) {
  const c = document.createElement('canvas');
  c.width = 256; c.height = 320;
  const g = c.getContext('2d');
  const st = CARD_STYLE[rank] || CARD_STYLE.K;

  const bg = g.createLinearGradient(0, 0, 0, 320);
  bg.addColorStop(0, '#241814');
  bg.addColorStop(1, '#120b09');
  g.fillStyle = bg;
  g.fillRect(0, 0, 256, 320);

  g.strokeStyle = '#e0a958';
  g.lineWidth = 8;
  g.strokeRect(10, 10, 236, 300);

  g.fillStyle = '#e6be7e';
  g.font = '800 24px "Microsoft YaHei", sans-serif';
  g.textAlign = 'center';
  g.fillText('本 轮 桌 牌', 128, 56);

  g.fillStyle = st.accent;
  g.shadowColor = st.accent;
  g.shadowBlur = 18;
  g.font = `900 ${st.label.length > 1 ? 118 : 156}px "Microsoft YaHei", sans-serif`;
  g.textBaseline = 'middle';
  g.fillText(st.label, 128, 182);

  g.shadowBlur = 0;
  g.fillStyle = 'rgba(255,232,190,0.68)';
  g.font = '700 20px "Microsoft YaHei", sans-serif';
  g.fillText('大王万能 · 扣牌吹牛', 128, 276);

  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}

/** 柔光微尘 / 枪口火花贴图 */
export function makeSoftGlowTexture(inner = 'rgba(255,245,215,1)', mid = 'rgba(255,180,95,0.45)') {
  const c = document.createElement('canvas');
  c.width = c.height = 64;
  const g = c.getContext('2d');
  const grd = g.createRadialGradient(32, 32, 0, 32, 32, 31);
  grd.addColorStop(0, inner);
  grd.addColorStop(0.35, mid);
  grd.addColorStop(1, 'rgba(0,0,0,0)');
  g.fillStyle = grd;
  g.fillRect(0, 0, 64, 64);
  const tex = new THREE.CanvasTexture(c);
  tex.colorSpace = THREE.SRGBColorSpace;
  return tex;
}


// ---------------------------------------------------------------- 4.6.2 角色材质细节:毛发纹理与布料纹理
// 都是接近白色的灰度图(乘到材质颜色上),再配一张凹凸图,让毛和衣服有细碎的明暗,不再像光滑塑料。
let furCache = null;
let fabricCache = null;

/** 毛发:密集的短毛丝 + 少量深色毛根,可平铺 */
export function makeFurTextures() {
  if (furCache) return furCache;
  const n = 256;
  const c = document.createElement('canvas');
  c.width = c.height = n;
  const g = c.getContext('2d');
  g.fillStyle = 'rgb(236,236,236)';
  g.fillRect(0, 0, n, n);
  const b = document.createElement('canvas');
  b.width = b.height = n;
  const gb = b.getContext('2d');
  gb.fillStyle = 'rgb(128,128,128)';
  gb.fillRect(0, 0, n, n);
  let seed = 1;
  const rnd = () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; };
  for (let i = 0; i < 5200; i++) {
    const x = rnd() * n, y = rnd() * n;
    const len = 4 + rnd() * 9;
    const ang = Math.PI / 2 + (rnd() - 0.5) * 0.7;          // 毛大致朝下顺
    const dx = Math.cos(ang) * len, dy = Math.sin(ang) * len;
    const v = rnd();
    const shade = v < 0.18 ? 168 + rnd() * 30 : 225 + rnd() * 30;
    for (const [ox, oy] of [[0, 0], [n, 0], [-n, 0], [0, n], [0, -n]]) {   // 边缘也画一遍,平铺无缝
      g.strokeStyle = `rgba(${shade},${shade},${shade},0.55)`;
      g.lineWidth = 0.9 + rnd() * 0.6;
      g.beginPath(); g.moveTo(x + ox, y + oy); g.lineTo(x + ox + dx, y + oy + dy); g.stroke();
      const bv = v < 0.18 ? 70 : 150 + rnd() * 60;
      gb.strokeStyle = `rgba(${bv},${bv},${bv},0.6)`;
      gb.lineWidth = 1.0;
      gb.beginPath(); gb.moveTo(x + ox, y + oy); gb.lineTo(x + ox + dx, y + oy + dy); gb.stroke();
    }
  }
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(b);
  for (const t of [map, bump]) {
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(3, 2);
    t.anisotropy = 4;
  }
  furCache = { map, bump };
  return furCache;
}

/** 布料:细斜纹 + 轻微杂色,用于马甲、外套、衬衫 */
export function makeFabricTextures() {
  if (fabricCache) return fabricCache;
  const n = 128;
  const c = document.createElement('canvas');
  c.width = c.height = n;
  const g = c.getContext('2d');
  const b = document.createElement('canvas');
  b.width = b.height = n;
  const gb = b.getContext('2d');
  const img = g.createImageData(n, n);
  const imgB = gb.createImageData(n, n);
  for (let y = 0; y < n; y++) {
    for (let x = 0; x < n; x++) {
      const twill = ((x + y) % 4 < 2) ? 1 : 0;               // 斜纹
      const noise = hash2(x, y);
      const v = 222 + twill * 18 + noise * 15;
      const bv = 110 + twill * 60 + noise * 40;
      const i = (y * n + x) * 4;
      img.data[i] = img.data[i + 1] = img.data[i + 2] = Math.min(255, v);
      img.data[i + 3] = 255;
      imgB.data[i] = imgB.data[i + 1] = imgB.data[i + 2] = bv;
      imgB.data[i + 3] = 255;
    }
  }
  g.putImageData(img, 0, 0);
  gb.putImageData(imgB, 0, 0);
  const map = new THREE.CanvasTexture(c);
  map.colorSpace = THREE.SRGBColorSpace;
  const bump = new THREE.CanvasTexture(b);
  for (const t of [map, bump]) {
    t.wrapS = t.wrapT = THREE.RepeatWrapping;
    t.repeat.set(6, 6);
    t.anisotropy = 4;
  }
  fabricCache = { map, bump };
  return fabricCache;
}
