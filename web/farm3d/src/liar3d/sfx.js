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

  // 4.7.0 心跳：低沉双拍（咚-咚），越接近扣扳机越快越重
  function heartbeat(k = 0.5) {
    const ac = ensure();
    if (!ac) return;
    const t0 = ac.currentTime;
    for (const [off, vol] of [[0, 0.30], [0.16, 0.20]]) {
      const t = t0 + off;
      const o = ac.createOscillator();
      o.type = 'sine';
      o.frequency.setValueAtTime(62 + k * 10, t);
      o.frequency.exponentialRampToValueAtTime(38, t + 0.16);
      const g = ac.createGain();
      g.gain.setValueAtTime(0.0001, t);
      g.gain.exponentialRampToValueAtTime(vol * (0.7 + k * 0.5), t + 0.018);
      g.gain.exponentialRampToValueAtTime(0.001, t + 0.2);
      o.connect(g).connect(ac.destination);
      o.start(t);
      o.stop(t + 0.22);
    }
  }

  // 4.7.0 恶魔牌翻开：低沉下滑的恶魔笑（两个失谐锯齿波 + 颤音）
  function devilLaugh() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    for (const det of [-14, 9]) {
      const o = ac.createOscillator();
      o.type = 'sawtooth';
      o.detune.value = det;
      o.frequency.setValueAtTime(150, t);
      o.frequency.exponentialRampToValueAtTime(58, t + 1.1);
      const lfo = ac.createOscillator();
      lfo.frequency.value = 7.5;
      const lg = ac.createGain();
      lg.gain.value = 9;
      lfo.connect(lg).connect(o.frequency);
      const flt = ac.createBiquadFilter();
      flt.type = 'lowpass';
      flt.frequency.value = 700;
      const g = ac.createGain();
      g.gain.setValueAtTime(0.12, t);
      g.gain.exponentialRampToValueAtTime(0.001, t + 1.15);
      o.connect(flt).connect(g).connect(ac.destination);
      o.start(t); lfo.start(t);
      o.stop(t + 1.2); lfo.stop(t + 1.2);
    }
  }

  // 4.7.0 观战表情飘过：轻快的「啵」
  function reactPop() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    const o = ac.createOscillator();
    o.type = 'triangle';
    o.frequency.setValueAtTime(880, t);
    o.frequency.exponentialRampToValueAtTime(1320, t + 0.06);
    const g = ac.createGain();
    g.gain.setValueAtTime(0.06, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.09);
    o.connect(g).connect(ac.destination);
    o.start(t);
    o.stop(t + 0.1);
  }

  // 4.7.3 淘汰动作 / 空枪庆祝的小音效（全部程序合成）
  function tone(type, f0, f1, dur, vol, delay = 0) {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime + delay;
    const o = ac.createOscillator();
    o.type = type;
    o.frequency.setValueAtTime(f0, t);
    o.frequency.exponentialRampToValueAtTime(Math.max(20, f1), t + dur);
    const g = ac.createGain();
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + dur);
    o.connect(g).connect(ac.destination);
    o.start(t);
    o.stop(t + dur + 0.02);
  }

  /** 稀有礼花：拉炮「啪」+ 一串上行的小喇叭 */
  function partyPop() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    const src = ac.createBufferSource();
    src.buffer = noiseBuf(ac, 0.12);
    const bp = ac.createBiquadFilter();
    bp.type = 'bandpass';
    bp.frequency.value = 2400;
    const g = ac.createGain();
    g.gain.setValueAtTime(0.32, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.12);
    src.connect(bp).connect(g).connect(ac.destination);
    src.start(t);
    [523, 659, 784, 1047].forEach((f, i) => tone('square', f, f, 0.14, 0.035, 0.12 + i * 0.11));
  }

  /** 连人带椅后翻 / 软成面条：滑稽的「嘣~」 */
  function boing() { tone('sine', 180, 620, 0.32, 0.12); tone('sine', 620, 160, 0.4, 0.06, 0.3); }

  /** 当场睡着：呼噜 */
  function snore() {
    const ac = ensure();
    if (!ac) return;
    for (let i = 0; i < 2; i++) tone('sawtooth', 70, 95, 0.55, 0.04, i * 0.9);
  }

  /** 空枪活下来：长出一口气 */
  function sigh() {
    const ac = ensure();
    if (!ac) return;
    const t = ac.currentTime;
    const src = ac.createBufferSource();
    src.buffer = noiseBuf(ac, 0.7);
    const lp = ac.createBiquadFilter();
    lp.type = 'lowpass';
    lp.frequency.setValueAtTime(1400, t);
    lp.frequency.exponentialRampToValueAtTime(380, t + 0.7);
    const g = ac.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(0.09, t + 0.12);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.7);
    src.connect(lp).connect(g).connect(ac.destination);
    src.start(t);
  }

  // 4.7.0 点唱机 BGM：程序合成的慢摇摆爵士（行走贝斯 + 和弦 + 刷子鼓），零外部音频文件
  const BPM = 92;
  const BEAT = 60 / BPM;
  const CHORDS = [[50, 53, 57, 60], [55, 59, 62, 65], [48, 52, 55, 59], [45, 48, 52, 55]];   // Dm7 G7 Cmaj7 Am7
  const WALK = [[38, 41, 45, 43], [43, 47, 50, 49], [36, 40, 43, 45], [33, 36, 40, 37]];
  let bgmOn = false;
  let bgmTimer = 0;
  let bgmNext = 0;
  let bgmStep = 0;
  let bgmBus = null;
  const midi = (m) => 440 * Math.pow(2, (m - 69) / 12);

  function bgmNote(ac, freq, t, dur, type, vol, cutoff) {
    const o = ac.createOscillator();
    o.type = type;
    o.frequency.setValueAtTime(freq, t);
    const f = ac.createBiquadFilter();
    f.type = 'lowpass';
    f.frequency.value = cutoff;
    const g = ac.createGain();
    g.gain.setValueAtTime(0.0001, t);
    g.gain.exponentialRampToValueAtTime(vol, t + 0.02);
    g.gain.exponentialRampToValueAtTime(0.0008, t + dur);
    o.connect(f).connect(g).connect(bgmBus);
    o.start(t);
    o.stop(t + dur + 0.05);
  }

  function bgmBrush(ac, t, vol) {
    const src = ac.createBufferSource();
    src.buffer = noiseBuf(ac, 0.08);
    const f = ac.createBiquadFilter();
    f.type = 'highpass';
    f.frequency.value = 5200;
    const g = ac.createGain();
    g.gain.setValueAtTime(vol, t);
    g.gain.exponentialRampToValueAtTime(0.001, t + 0.07);
    src.connect(f).connect(g).connect(bgmBus);
    src.start(t);
  }

  function bgmTick() {
    const ac = ensure();
    if (!ac || !bgmOn) return;
    while (bgmNext < ac.currentTime + 0.35) {
      const bar = Math.floor(bgmStep / 4) % 4;
      const beat = bgmStep % 4;
      const t = bgmNext;
      bgmNote(ac, midi(WALK[bar][beat]), t, BEAT * 0.9, 'triangle', 0.16, 900);
      if (beat === 1 || beat === 3) {
        for (const m of CHORDS[bar]) bgmNote(ac, midi(m), t + BEAT * 0.08, BEAT * 0.55, 'sine', 0.032, 1800);
      }
      bgmBrush(ac, t, beat % 2 ? 0.05 : 0.03);
      bgmBrush(ac, t + BEAT * 0.66, 0.022);                // 摇摆八分音符
      bgmNext += BEAT;
      bgmStep += 1;
    }
  }

  function setBgm(on) {
    on = !!on && !muted;
    if (on === bgmOn) return;
    bgmOn = on;
    if (on) {
      const ac = ensure();
      if (!ac) { bgmOn = false; return; }
      bgmBus = ac.createGain();
      bgmBus.gain.value = 0.55;
      bgmBus.connect(ac.destination);
      bgmNext = ac.currentTime + 0.1;
      bgmTimer = setInterval(bgmTick, 120);
      bgmTick();
    } else {
      if (bgmTimer) clearInterval(bgmTimer);
      bgmTimer = 0;
      if (bgmBus && ctx) {
        try { bgmBus.gain.setTargetAtTime(0, ctx.currentTime, 0.08); } catch (e) { /* 忽略 */ }
        const bus = bgmBus;
        setTimeout(() => { try { bus.disconnect(); } catch (e) { /* 忽略 */ } }, 600);
      }
      bgmBus = null;
    }
  }

  return {
    setMuted(v) { muted = !!v; if (muted) setBgm(false); },
    cardPlay, cardFlip, liarCall, cylinderSpin, dryClick, bang, heartbeat, devilLaugh, reactPop, setBgm,
    partyPop, boing, snore, sigh,
    get bgmOn() { return bgmOn; },
  };
}
