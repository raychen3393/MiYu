// 萌宠小农场 3D · 固定视角镜头（4.4.4 / 4.5.5）
// 不能旋转：角度固定成种菜最顺手的斜俯视；滚轮朝鼠标所指处缩放；按住拖动平移（贴合浮岛边界，拖不出浮岛）；
// 默认视角（全景距离 × 1）再往外可拉远看整岛；拉到最远时自动居中；从任意远近朝角落拉近都能直接锁住角落；双击空白处 / ⟲ 按钮复位；手机上双指捏合缩放、单指拖动平移。
import * as THREE from 'three';

export function createFixedCam(camera, canvas, { onChange = () => {} } = {}) {
  const dir = new THREE.Vector3(0, 1, 1).normalize();   // 从观察点指向镜头的单位向量（固定）
  const base = new THREE.Vector3();                     // 默认视角的观察点（田地居中）
  const farBase = new THREE.Vector3();                  // 拉到最远时的观察点（往后挪，房子和整岛全进画面）
  const eff = new THREE.Vector3();
  const goal = { target: new THREE.Vector3(), dist: 10 };
  const cur = { target: new THREE.Vector3(), dist: 10 };
  let fit = 10;
  let minK = 0.45;      // 最近 = 全景距离 × minK
  let maxK = 1.0;       // 最远 = 全景距离 × maxK（可以比默认再拉远，看到整座浮岛）
  let bound = 3;        // 圆形平移半径（无 panBox 时的兜底，如展览馆）
  let box = null;       // 4.5.5：贴合圆角方形浮岛的超椭圆平移范围 { cx, cz, rx, rzBack, rzFront, p }
  let enabled = true;

  const ray = new THREE.Raycaster();
  const ndc = new THREE.Vector2();
  const plane = new THREE.Plane(new THREE.Vector3(0, 1, 0), 0);
  const hit = new THREE.Vector3();

  function place(state) {
    camera.position.copy(state.target).addScaledVector(dir, state.dist);
    camera.lookAt(state.target);
    camera.updateMatrixWorld();
  }

  // 当前缩放下的平移放开比例：拉到最远（maxK）时为 0（自动居中），越拉近越放开，放到最近（minK）时为 1
  function panFactor(dist) {
    const k = dist / fit;
    const span = Math.max(1e-3, maxK - minK);
    return Math.min(1, Math.max(0, (maxK - k) / span));
  }
  // 当前缩放下允许偏离中心的水平尺度
  function allowed(dist) {
    const s = panFactor(dist);
    if (box) return Math.max(box.rx, box.rzBack, box.rzFront) * s;
    return bound * s;
  }
  // 当前缩放下的「中心」：默认及更近时是 base，往外拉时逐渐挪到 farBase
  function centerAt(dist) {
    const k = dist / fit;
    const u = maxK > 1 ? Math.min(1, Math.max(0, (k - 1) / (maxK - 1))) : 0;
    return eff.copy(base).lerp(farBase, u);
  }
  function clampTarget(t, dist) {
    const s = panFactor(dist);
    if (box) {
      if (s <= 1e-6) {
        t.copy(farBase);
        return;
      }
      const cx = farBase.x + (box.cx - farBase.x) * s;
      const cz = farBase.z + (box.cz - farBase.z) * s;
      const rx = box.rx * s;
      const rz = (t.z < cz ? box.rzBack : box.rzFront) * s;
      const dx = t.x - cx;
      const dz = t.z - cz;
      const p = box.p || 5;
      const u = Math.abs(dx) / Math.max(1e-6, rx);
      const v = Math.abs(dz) / Math.max(1e-6, rz);
      const norm = Math.pow(Math.pow(u, p) + Math.pow(v, p), 1 / p);
      if (norm > 1) {
        const inv = 1 / norm;
        t.x = cx + dx * inv;
        t.z = cz + dz * inv;
      }
      t.y = farBase.y + (base.y - farBase.y) * s;
      return;
    }
    const r = bound * s;
    const c = centerAt(dist);
    const dx = t.x - c.x;
    const dz = t.z - c.z;
    const d = Math.hypot(dx, dz);
    if (d > r) {
      const sc = d > 1e-6 ? r / d : 0;
      t.x = c.x + dx * sc;
      t.z = c.z + dz * sc;
    }
    t.y = c.y;
  }

  // 屏幕坐标 → 观察点所在水平面上的点（用镜头当前真实位置算）
  function groundAt(clientX, clientY, state = cur) {
    const r = canvas.getBoundingClientRect();
    ndc.set(((clientX - r.left) / r.width) * 2 - 1, -((clientY - r.top) / r.height) * 2 + 1);
    place(state);
    ray.setFromCamera(ndc, camera);
    plane.constant = -state.target.y;
    const p = ray.ray.intersectPlane(plane, hit);
    place(cur);
    return p ? p.clone() : null;
  }

  function zoomAt(clientX, clientY, factor) {
    const nd = Math.min(fit * maxK, Math.max(fit * minK, goal.dist * factor));
    if (Math.abs(nd - goal.dist) < 1e-6) return;
    const p = clientX == null ? null : groundAt(clientX, clientY, goal);
    if (p) {
      // 方向固定时，观察点朝鼠标落点按同比例收缩，鼠标下的那块地保持不动
      goal.target.sub(p).multiplyScalar(nd / goal.dist).add(p);
    }
    goal.dist = nd;
    clampTarget(goal.target, goal.dist);
    onChange();
  }

  // ---------------- 输入
  const pts = new Map();          // pointerId → {x, y}
  let pinch0 = 0;
  let lastPan = null;
  let moved = 0;
  let panning = false;
  // 聚焦（全息投影等）：临时把镜头移到某点，结束后回到原来的位置；聚焦期间玩家一滚轮 / 拖动就退出聚焦
  let focusSaved = null;
  function dropFocus() {
    if (!focusSaved) return;
    focusSaved = null;
    clampTarget(goal.target, goal.dist);
  }

  canvas.addEventListener('wheel', (ev) => {
    if (!enabled || ev.ctrlKey) return;            // Ctrl+滚轮留给软件做窗口缩放
    ev.preventDefault();
    dropFocus();
    const step = Math.max(-3, Math.min(3, ev.deltaY / 100));
    zoomAt(ev.clientX, ev.clientY, Math.pow(1.12, step));
  }, { passive: false });

  canvas.addEventListener('pointerdown', (ev) => {
    if (!enabled) return;
    if (ev.pointerType === 'mouse' && ev.button !== 0) return;
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    moved = 0;
    if (pts.size === 1) {
      lastPan = { x: ev.clientX, y: ev.clientY };
      panning = false;
    }
    if (pts.size === 2) {
      const [a, b] = [...pts.values()];
      pinch0 = Math.hypot(a.x - b.x, a.y - b.y);
      lastPan = { x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
      panning = true;
    }
  });
  canvas.addEventListener('pointermove', (ev) => {
    if (!enabled || !pts.has(ev.pointerId)) return;
    const prev = pts.get(ev.pointerId);
    moved += Math.hypot(ev.clientX - prev.x, ev.clientY - prev.y);
    pts.set(ev.pointerId, { x: ev.clientX, y: ev.clientY });
    let cx = ev.clientX;
    let cy = ev.clientY;
    if (pts.size >= 2) {
      const [a, b] = [...pts.values()];
      const d = Math.hypot(a.x - b.x, a.y - b.y);
      cx = (a.x + b.x) / 2;
      cy = (a.y + b.y) / 2;
      if (pinch0 > 0 && d > 0) zoomAt(cx, cy, pinch0 / d);
      pinch0 = d;
      panning = true;
    }
    if (lastPan && allowed(goal.dist) > 0.01) {
      if (!panning && moved <= 3) return;          // 轻点地块时 3px 内不抖动镜头
      panning = true;
      dropFocus();
      const p0 = groundAt(lastPan.x, lastPan.y, goal);
      const p1 = groundAt(cx, cy, goal);
      if (p0 && p1) {
        goal.target.add(p0.sub(p1));
        clampTarget(goal.target, goal.dist);
        cur.target.copy(goal.target);              // 拖动要跟手，不做缓动
        onChange();
      }
      if (pts.size === 1 && canvas.setPointerCapture) {
        try { canvas.setPointerCapture(ev.pointerId); } catch (e) { /* 忽略 */ }
      }
    }
    lastPan = { x: cx, y: cy };
  });
  const up = (ev) => {
    pts.delete(ev.pointerId);
    if (pts.size < 2) pinch0 = 0;
    const rest = [...pts.values()][0];
    lastPan = rest ? { x: rest.x, y: rest.y } : null;
    if (pts.size === 0) panning = false;
  };
  canvas.addEventListener('pointerup', up);
  canvas.addEventListener('pointercancel', up);
  canvas.style.touchAction = 'none';

  return {
    /** 切换视角预设：elev / az 为角度（度 / 弧度），fitDist 为全景距离 */
    setView({ target, elev, az, fitDist, near = 0.45, far = 1.0, farTarget = null, panRadius = 3, panBox = null }, { keepZoom = false } = {}) {
      focusSaved = null;                 // 换视图时作废聚焦
      const e = elev * Math.PI / 180;
      dir.set(Math.sin(az) * Math.cos(e), Math.sin(e), Math.cos(az) * Math.cos(e)).normalize();
      base.copy(target);
      farBase.copy(farTarget || target);
      minK = near;
      maxK = Math.max(1, far);
      bound = panRadius;
      box = panBox ? {
        cx: panBox.cx ?? 0,
        cz: panBox.cz ?? 0,
        rx: Math.max(0.1, panBox.rx ?? panRadius),
        rzBack: Math.max(0.1, panBox.rzBack ?? panBox.rz ?? panRadius),
        rzFront: Math.max(0.1, panBox.rzFront ?? panBox.rz ?? panRadius),
        p: Math.max(2, panBox.p ?? 5),
      } : null;
      const k = keepZoom ? goal.dist / fit : 1;
      fit = fitDist;
      goal.dist = fit * Math.min(maxK, Math.max(minK, k));
      if (!keepZoom) goal.target.copy(base);
      clampTarget(goal.target, goal.dist);
      cur.target.copy(goal.target);
      cur.dist = goal.dist;
      place(cur);
      onChange();
    },
    /** 窗口尺寸变了：全景距离跟着变，当前缩放比例保持 */
    setFit(fitDist) {
      const k = goal.dist / fit;
      fit = fitDist;
      goal.dist = cur.dist = fit * k;
      clampTarget(goal.target, goal.dist);
      cur.target.copy(goal.target);
      place(cur);
    },
    /** 平滑移到 target（世界坐标，可以离地），距离 = 全景距离 × k；结束时调用 unfocus 回到原位 */
    focus(target, k = 0.6) {
      if (!focusSaved) focusSaved = { t: goal.target.clone(), d: goal.dist };
      goal.target.copy(target);
      goal.dist = fit * Math.min(maxK, Math.max(minK, k));
      onChange();
    },
    unfocus() {
      if (!focusSaved) return;
      goal.target.copy(focusSaved.t);
      goal.dist = focusSaved.d;
      focusSaved = null;
      onChange();
    },
    get focused() { return !!focusSaved; },
    reset() {
      focusSaved = null;
      goal.target.copy(base);
      goal.dist = fit;
      onChange();
    },
    zoomBy(factor) { zoomAt(null, null, factor); },
    /** 每帧调用：缓动到目标，返回镜头是否还在动 */
    update(dt = 1 / 60) {
      const a = 1 - Math.exp(-Math.max(0, dt) * 14);
      const dd = goal.dist - cur.dist;
      const dtg = cur.target.distanceTo(goal.target);
      if (Math.abs(dd) < 1e-4 && dtg < 1e-4) {
        cur.dist = goal.dist;
        cur.target.copy(goal.target);
        place(cur);
        return false;
      }
      cur.dist += dd * a;
      cur.target.lerp(goal.target, a);
      place(cur);
      return true;
    },
    /** 这次按下后拖了多远（像素），用来区分「点地块」和「拖动」 */
    get dragged() { return moved; },
    get zoomed() { return Math.abs(goal.dist - fit) > 1e-3 || goal.target.distanceTo(base) > 1e-3; },
    get canPan() { return allowed(goal.dist) > 0.01; },
    get target() { return cur.target; },
    set enabled(v) { enabled = !!v; },
    get enabled() { return enabled; },
  };
}
