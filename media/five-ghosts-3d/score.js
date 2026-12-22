// Sound, synthesised from the same timeline: bells for votes and executions, slow chords underneath, a low rush for each kill.
const SCORE = (() => {
  const S = STORY, cues = [], add = (t, type, o = {}) => cues.push({ t, type, ...o });
  const chord = (t, d, notes, v = .05) => add(t, 'pad', { d, notes, v });
  const Dm = [73.4, 146.8, 174.6, 220], Bb = [58.3, 116.5, 174.6, 233.1], Gm = [98, 146.8, 196, 233.1], A = [55, 164.8, 220, 277.2],
        D = [73.4, 146.8, 185, 220, 293.7], G = [98, 146.8, 196, 246.9];
  [[0, 9, Dm], [8, 10, Bb], [17, 8, Gm], [24, 9, A], [32, 7, Dm], [38, 6, Bb], [43, 8, Gm], [50, 6, A], [55, 7, Dm], [61, 8, Bb],
   [68, 7, Gm], [74, 7, A], [80, 7, Dm], [86, 7, Bb], [92, 6, Gm], [97, 6, Bb], [102, 6, A], [107, 8, Dm]].forEach(c => chord(...c));
  chord(114.6, 8, D, .07); chord(121, 8, G, .06); chord(125.5, 6, D, .06);
  add(.6, 'bell', { f: 98, v: .4 });
  for (const v of S.votes) v.yes.forEach((p, n) => {
    const k = (p - v.who + 10) % 10 || 10;
    add(v.start + k * v.step, 'bell', v.slow ? { f: [147, 165, 175, 196, 220, 294][n], v: .4 } : { f: 440, v: .07, short: true });
  });
  for (const d of S.deaths) {
    if (d.walk) add(d.t - .5, 'bell', { f: 73.4, v: .55 }); else add(d.t - 2.6, 'creep', { d: 2.8 });
    add(d.t, 'burn', { d: d.who === S.id.HARPER ? 3.4 : 2, v: d.who === S.id.HARPER ? .4 : .2 });
  }
  [115.5, 117.2, 118.9, 120.6].forEach((t, i) => add(t, 'bell', { f: [220, 185, 165, 147][i], v: .28 }));
  cues.sort((a, b) => a.t - b.t);

  let noise;
  function play(ctx, out, c, at) {
    const env = (g, pts) => { g.gain.setValueAtTime(pts[0][1], at); pts.slice(1).forEach(([t, v]) => g.gain.linearRampToValueAtTime(v, at + t)); };
    const osc = (f, type, dest, d) => { const o = ctx.createOscillator(); o.type = type; o.frequency.value = f; o.connect(dest); o.start(at); o.stop(at + d); return o; };
    if (c.type === 'bell') {
      [[.5, .5, 5], [1, .6, 4], [1.19, .35, 3], [1.5, .25, 2.4], [2, .4, 1.8], [2.74, .2, 1.1], [3.8, .1, .6]].forEach(([m, a, d]) => {
        d *= c.short ? .3 : 1; const g = ctx.createGain(); g.connect(out);
        g.gain.setValueAtTime(0, at); g.gain.linearRampToValueAtTime(a * c.v * .5, at + .006); g.gain.exponentialRampToValueAtTime(.0002, at + d);
        osc(c.f * m, 'sine', g, d + .05);
      });
    } else if (c.type === 'pad') {
      const f = ctx.createBiquadFilter(), g = ctx.createGain(); f.type = 'lowpass'; f.frequency.value = 620; f.connect(g); g.connect(out);
      env(g, [[0, 0], [2.4, c.v], [c.d - 2, c.v], [c.d + 1.5, 0]]);
      c.notes.forEach((n, i) => { osc(n * 1.003, 'sawtooth', f, c.d + 1.6); osc(n * .997, i ? 'triangle' : 'sine', f, c.d + 1.6); });
    } else {
      if (!noise || noise.sampleRate !== ctx.sampleRate) {
        noise = ctx.createBuffer(1, ctx.sampleRate * 4, ctx.sampleRate); const a = noise.getChannelData(0); let s = 7;
        for (let i = 0; i < a.length; i++) { s = (s * 16807) % 2147483647; a[i] = s / 1073741824 - 1; }
      }
      const n = ctx.createBufferSource(), f = ctx.createBiquadFilter(), g = ctx.createGain(); n.buffer = noise; n.connect(f); f.connect(g); g.connect(out);
      if (c.type === 'creep') { f.type = 'bandpass'; f.Q.value = 3; f.frequency.setValueAtTime(130, at); f.frequency.exponentialRampToValueAtTime(700, at + c.d); env(g, [[0, 0], [c.d - .2, .5], [c.d, 0]]); }
      else { f.type = 'lowpass'; f.frequency.setValueAtTime(3200, at); f.frequency.exponentialRampToValueAtTime(160, at + c.d); env(g, [[0, 0], [.05, c.v], [c.d, 0]]); }
      n.start(at); n.stop(at + c.d);
    }
  }
  return { cues, play };
})();
