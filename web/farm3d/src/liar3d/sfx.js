// 萌宠骗子酒馆 3D · 零依赖程序合成 WebAudio 酒馆音效（甩牌 / 翻牌 / 喊骗子 / 转弹巢 / 空弹咔哒 / 中弹砰）
export function createTavernSfx() {
  let ctx = null;
  let muted = false;

  function ensure() {
    if (muted) return null;
    if (!ctx) {
      const AC = window.AudioContext || window.webkitAudioContext;
      if (!AC) return null;
      try { ctx = new AC(); } catch (e) { return null; }
    }
    if (ctx.state === 'suspended') {
      try { ctx.resume(); } catch (e) { /* 忽略 */ }
    }
    return ctx;
  }

  function noiseBuf(ac, sec) {
    const n = Math.max(1, Math.floor(ac.sampleRate * sec));
    const buf = ac.createBuffer(1, n, ac.sampleRate);
    const d = buf.getChannelData(0);
    for (let i = 0; i < n; i++) d[i] = Math.random() * 2 - 1;
    return buf;
  }

  function cardPlay() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    const src = ac.createBufferSource();
    src.buffer = noiseBuf(ac, 0.09);
    const flt = ac.createBiquadFilter();
    flt.type = 'bandpass';
    flt.frequency.setValueAtTime(1600, t);
    flt.frequency.exponentialRampToValueAtTime(620, t + 0.08);
    flt.Q.value = 1.6;
    const g = ac.createGain();
    g.gain.setValueAtTime(0.24, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.085);
    src.connect(flt).connect(g).connect(ac.destination);
    src.start(t);
  }

  function cardFlip() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    const src = ac.createBufferSource();
    src.buffer = noiseBuf(ac, 0.06);
    const flt = ac.createBiquadFilter();
    flt.type = 'highpass';
    flt.frequency.setValueAtTime(2200, t);
    const g = ac.createGain();
    g.gain.setValueAtTime(0.20, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.055);
    src.connect(flt).connect(g).connect(ac.destination);
    src.start(t);
  }

  function liarCall() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    for (const [freq, dur, vol] of [[110, 0.45, 0.24], [164.8, 0.36, 0.14], [220, 0.28, 0.10]]) {
      const o = ac.createOscillator();
      o.type = 'sawtooth';
      o.frequency.setValueAtTime(freq, t);
      o.frequency.exponentialRampToValueAtTime(freq * 0.86, t + dur);
      const flt = ac.createBiquadFilter();
      flt.type = 'lowpass';
      flt.frequency.setValueAtTime(920, t);
      const g = ac.createGain();
      g.gain.setValueAtTime(vol, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + dur);
      o.connect(flt).connect(g).connect(ac.destination);
      o.start(t);
      o.stop(t + dur + 0.02);
    }
  }

  function cylinderSpin() {
    const ac = ensure();
    if (!ac) return;
    const t0 = ac.currentTime;
    // 金属弹巢旋转 7 声清脆棘轮声，越转越慢
    const offsets = [0.0, 0.055, 0.115, 0.185, 0.265, 0.36, 0.48];
    for (const off of offsets) {
      const t = t0 + off;
      const o = ac.createOscillator();
      o.type = 'triangle';
      o.frequency.setValueAtTime(2400 + off * 400, t);
      o.frequency.exponentialRampToValueAtTime(950, t + 0.028);
      const g = ac.createGain();
      g.gain.setValueAtTime(0.14, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.03);
      o.connect(g).connect(ac.destination);
      o.start(t);
      o.stop(t + 0.035);
    }
  }

  function dryClick() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    // 撞针空击：清脆金属双响
    for (const off of [0, 0.024]) {
      const o = ac.createOscillator();
      o.type = 'square';
      o.frequency.setValueAtTime(off === 0 ? 1950 : 1280, t + off);
      o.frequency.exponentialRampToValueAtTime(420, t + off + 0.024);
      const g = ac.createGain();
      g.gain.setValueAtTime(0.22, t + off);
      g.gain.exponentialRampToValueAtTime(0.001, t + off + 0.028);
      o.connect(g).connect(ac.destination);
      o.start(t + off);
      o.stop(t + off + 0.032);
    }
  }

  function bang() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    // 厚重低频冲击 + 枪声噪波尾音
    const o = ac.createOscillator();
    o.type = 'sine';
    o.frequency.setValueAtTime(160, t);
    o.frequency.exponentialRampToValueAtTime(34, t + 0.34);
    const og = ac.createGain();
    og.gain.setValueAtTime(0.45, t);
    og.gain.exponentialRampToValueAtTime(0.001, t + 0.38);
    o.connect(og).connect(ac.destination);
    o.start(t);
    o.stop(t + 0.4);

    const src = ac.createBufferSource();
    src.buffer = noiseBuf(ac, 0.45);
    const flt = ac.createBiquadFilter();
    flt.type = 'lowpass';
    flt.frequency.setValueAtTime(2800, t);
    flt.frequency.exponentialRampToValueAtTime(320, t + 0.42);
    const ng = ac.createGain();
    ng.gain.setValueAtTime(0.42, t);
    ng.gain.exponentialRampToValueAtTime(0.001, t + 0.44);
    src.connect(flt).connect(ng).connect(ac.destination);
    src.start(t);
  }

  return {
    setMuted(v) { muted = !!v; },
    cardPlay, cardFlip, liarCall, cylinderSpin, dryClick, bang,
  };
}
