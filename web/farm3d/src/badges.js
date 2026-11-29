// 萌宠小农场 3D 卡通画面 · 头顶气泡排布（MiYu 内嵌版与预览页共用）
// 方案 B：需要动手的气泡（可摘 / 可偷 / 采露珠 / 帮浇 / 铲除）始终完整显示；
// 倒计时、保护期、已偷光这类只看不点的信息平时收成小图标，鼠标悬停或选中的地块才展开成完整文字。
// 同屏气泡按屏幕位置自动错开：悬停的优先，其次是要动手的，最后是小图标；小图标实在放不下就先隐藏。

const COLLAPSIBLE = new Set(['timer', 'protect', 'empty_steal']);

function iconFor(kind, text) {
  if (kind === 'timer') return text.startsWith('💧') ? '💧' : '⏳';
  if (kind === 'protect') return '🛡️';
  if (kind === 'empty_steal') return text.includes('🚫') || text.includes('偷满') ? '🚫' : '✓';
  return '•';
}

export function layoutBadges(layer, anchors, focus, toScreen, els) {
  const seen = new Set();
  const items = [];
  for (const b of anchors) {
    let el = els.get(b.i);
    if (!el) {
      el = document.createElement('div');
      layer.appendChild(el);
      els.set(b.i, el);
    }
    seen.add(b.i);
    const kind = String(b.kind || '').replace(/[^a-z_]/g, '');
    const expanded = focus.has(b.i);
    const mini = COLLAPSIBLE.has(kind) && !expanded;
    const text = mini ? iconFor(kind, b.text) : b.text;
    const cls = `badge k-${kind}${mini ? ' mini' : ''}${expanded ? ' hot' : ''}`;
    if (el.className !== cls) el.className = cls;
    if (el.textContent !== text) el.textContent = text;
    const s = toScreen(b.pos);
    if (!s.vis) { el.style.display = 'none'; continue; }
    el.style.display = '';
    items.push({ el, x: s.x, y: s.y, w: el.offsetWidth, h: el.offsetHeight, pri: expanded ? 0 : mini ? 2 : 1 });
  }
  for (const [i, el] of els) if (!seen.has(i)) { el.remove(); els.delete(i); }

  // 先放优先级高的；同级里离镜头近（屏幕更靠下）的先放
  items.sort((a, b) => a.pri - b.pri || b.y - a.y);
  const placed = [];
  for (const it of items) {
    const maxShift = it.h * 2.4;
    let dy = 0;
    let ok = false;
    for (let k = 0; k < 10; k++) {
      const r = { l: it.x - it.w / 2 - 2, r: it.x + it.w / 2 + 2, t: it.y - dy - it.h - 1, b: it.y - dy + 1 };
      const hit = placed.find(p => r.l < p.r && r.r > p.l && r.t < p.b && r.b > p.t);
      if (!hit) { placed.push(r); ok = true; break; }
      dy = it.y - hit.t + 1;                        // 抬到挡住它的气泡上方
      if (dy > maxShift) break;
    }
    if (!ok) {
      if (it.pri === 2) { it.el.style.display = 'none'; continue; }
      dy = 0;                                       // 要动手的气泡宁可重叠也不隐藏
      placed.push({ l: it.x - it.w / 2, r: it.x + it.w / 2, t: it.y - it.h, b: it.y });
    }
    it.el.style.transform = `translate(${it.x.toFixed(1)}px, ${(it.y - dy).toFixed(1)}px) translate(-50%, -100%)`;
  }
}
