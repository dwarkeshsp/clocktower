// Everything drawn: each script's dial, tokens, the skyline and the motes in the air.
'use strict';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const polar = (r, deg) => [r * Math.sin(deg * Math.PI / 180), -r * Math.cos(deg * Math.PI / 180)];
const times = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
function dice(seed) { return () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }; }

document.getElementById('defs').innerHTML = `
  <radialGradient id="g-token" cx="38%" cy="30%" r="80%"><stop offset="0" stop-color="#f6e9cb"/><stop offset=".62" stop-color="#dcc597"/><stop offset="1" stop-color="#a98a58"/></radialGradient>
  <radialGradient id="g-back" cx="38%" cy="30%" r="80%"><stop offset="0" stop-color="#4a4252"/><stop offset="1" stop-color="#1d1824"/></radialGradient>
  <radialGradient id="g-clock"><stop offset="0" stop-color="#ffdf9e"/><stop offset=".7" stop-color="#e99a45"/><stop offset="1" stop-color="#8e3a1c"/></radialGradient>
  <radialGradient id="g-moon" cx="40%" cy="36%" r="72%"><stop offset="0" stop-color="#ffb27a"/><stop offset=".45" stop-color="#e0572f"/><stop offset=".82" stop-color="#96231c"/><stop offset="1" stop-color="#4a0f14"/></radialGradient>
  <radialGradient id="g-crater" cx="60%" cy="65%" r="70%"><stop offset="0" stop-color="#c8492c"/><stop offset="1" stop-color="#8b2119"/></radialGradient>
  <radialGradient id="g-glass"><stop offset="0" stop-color="#f7d4ff"/><stop offset="1" stop-color="#a24be0"/></radialGradient>
  <radialGradient id="g-pool"><stop offset="0" stop-color="#3f9db0"/><stop offset=".6" stop-color="#17567d"/><stop offset="1" stop-color="#0a2547"/></radialGradient>
  <radialGradient id="g-socket"><stop offset="0" stop-color="#fffbe0"/><stop offset=".55" stop-color="#ffe35a"/><stop offset="1" stop-color="#c98a1c"/></radialGradient>
  <linearGradient id="g-shroud" x1="0" x2="1"><stop offset="0" stop-color="#17131c"/><stop offset=".5" stop-color="#3a3342"/><stop offset="1" stop-color="#120f16"/></linearGradient>
  <clipPath id="c-moon"><circle r="478"/></clipPath>
  <path id="p-arc" d="M 9.5 50 A 40.5 40.5 0 0 0 90.5 50"/>`;

// ---- dials: a lit clock face, a blood moon, a rose window, a carousel, a pool of catfish, a coil of cable. Drawn around (0,0), radius 480.
const ROMAN = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'];
const DIALS = {
  tb: () => `<circle r="480" fill="#2a1210"/><circle r="462" fill="url(#g-clock)"/>
    ${times(60, (i) => `<path d="M0-446V${i % 5 ? -430 : -416}" stroke="#3a1410" stroke-width="${i % 5 ? 4 : 10}" transform="rotate(${i * 6})"/>`)}
    ${ROMAN.map((n, i) => `<text transform="rotate(${i * 30}) translate(0 -318)" text-anchor="middle" font-family="Pirata One,serif" font-size="104" fill="#3a1410">${n}</text>`).join('')}
    <circle r="286" fill="none" stroke="#3a1410" stroke-width="6"/><circle r="272" fill="none" stroke="#3a1410" stroke-width="2"/>
    ${times(12, (i) => `<path d="M0-270C34-190 34-120 0-60C-34-120-34-190 0-270Z" fill="#b5551f" opacity=".55" transform="rotate(${i * 30})"/>`)}`,
  bmr: () => {
    const r = dice(77);
    const craters = times(26, () => {
      const [x, y] = polar(40 + 400 * Math.sqrt(r()), 360 * r()), s = 12 + 58 * r() * r();
      return `<g transform="translate(${x.toFixed(0)} ${y.toFixed(0)})"><circle r="${s.toFixed(0)}" fill="#ff9d66" opacity=".35" cx="-4" cy="-5"/><circle r="${s.toFixed(0)}" fill="url(#g-crater)" opacity=".8"/></g>`;
    });
    return `<circle r="500" fill="#e0572f" opacity=".12"/><circle r="478" fill="url(#g-moon)"/>
      <g clip-path="url(#c-moon)"><path d="M-300-240C-180-360 20-330 60-230S-20-90-130-60-360-120-300-240ZM90 60C190-10 350 30 360 150S220 340 110 300 20 120 90 60ZM-260 150C-190 110-90 160-110 240S-250 330-300 270-310 180-260 150Z" fill="#8b2119" opacity=".5"/>
      ${craters}<circle cx="-90" cy="-110" r="560" fill="none" stroke="#2a070c" stroke-width="170" opacity=".45"/></g>`;
  },
  sv: () => `<circle r="480" fill="#150a22"/><circle r="462" fill="#3b1a57"/>
    ${times(12, (i) => `<g transform="rotate(${i * 30})">
      <path d="M0-452C82-430 104-350 62-286L0-236L-62-286C-104-350-82-430 0-452Z" fill="${['#8f3fd1', '#c04fb9', '#5d3fb8'][i % 3]}" stroke="#150a22" stroke-width="12"/>
      <circle cy="-352" r="34" fill="url(#g-glass)" stroke="#150a22" stroke-width="8"/>
      <path d="M0-228C46-196 46-140 0-88C-46-140-46-196 0-228Z" fill="${i % 2 ? '#7fae3f' : '#d269c4'}" stroke="#150a22" stroke-width="9"/>
      <circle cy="-420" r="17" fill="#a9d25a" stroke="#150a22" stroke-width="6" transform="rotate(15)"/></g>`)}
    <circle r="90" fill="url(#g-glass)" stroke="#150a22" stroke-width="12"/>
    ${times(6, (i) => `<path d="M0-82C26-56 26-30 0-6C-26-30-26-56 0-82Z" fill="#7a2fb0" transform="rotate(${i * 60})"/>`)}`,
  ecp: () => `<circle r="480" fill="#0c1d14"/>
    ${times(24, (i) => `<circle cy="-438" r="${i % 2 ? 46 : 50}" fill="${i % 2 ? '#f3e3b8' : '#2f8a55'}" stroke="#0c1d14" stroke-width="8" transform="rotate(${i * 15})"/>`)}
    ${times(12, (i) => `<path d="M0 0L-113.9-425A440 440 0 0 1 113.9-425Z" fill="${['#f3e3b8', '#2f8a55', '#f3e3b8', '#d9503f'][i % 4]}" stroke="#0c1d14" stroke-width="8" transform="rotate(${i * 30})"/>`)}
    <circle r="300" fill="none" stroke="#0c1d14" stroke-width="34"/>
    ${times(24, (i) => `<circle cy="-300" r="10" fill="${i % 2 ? '#ffd968' : '#fff6d6'}" transform="rotate(${i * 15})"/>`)}
    <path d="${times(16, (i) => `${i ? 'L' : 'M'}${polar(i % 2 ? 74 : 158, i * 22.5).map((v) => v.toFixed(0)).join(' ')}`)}Z" fill="#ffd968" stroke="#0c1d14" stroke-width="10"/>`,
  cat: () => `<circle r="480" fill="#04101f"/><circle r="462" fill="url(#g-pool)"/>
    ${times(5, (i) => `<circle r="${120 + 78 * i}" fill="none" stroke="#9fe9e4" stroke-width="${7 - i}" stroke-dasharray="${260 + 90 * i} ${60 + 22 * i}" opacity="${(.6 - .09 * i).toFixed(2)}" transform="rotate(${i * 47})"/>`)}
    ${times(8, (i) => `<g transform="rotate(${i * 45}) translate(0 -326) scale(.36) translate(-256 -256)" fill="${i % 2 ? '#0a2a4a' : '#e9f6e4'}">${ICONS._fish}</g>`)}
    <circle r="92" fill="#eef8ea"/><circle cx="26" cy="-18" r="74" fill="#c4e6dc" opacity=".6"/>`,
  ext: () => `<circle r="480" fill="#0b0d16"/><circle r="462" fill="#242a44"/>
    ${times(4, (i) => `<circle r="${424 - 50 * i}" fill="none" stroke="#0b0d16" stroke-width="42"/><circle r="${424 - 50 * i}" fill="none" stroke="${i % 2 ? '#f2d43c' : '#e98a2b'}" stroke-width="30"/>
      <circle r="${431 - 50 * i}" fill="none" stroke="#fff3b0" stroke-width="5" opacity=".55" stroke-dasharray="170 120" transform="rotate(${i * 33})"/>`)}
    <circle r="236" fill="#0b0d16"/><circle r="220" fill="url(#g-socket)"/>
    ${times(12, (i) => `<path d="M0-206V-182" stroke="#0b0d16" stroke-width="9" transform="rotate(${i * 30})"/>`)}
    <g transform="scale(.56) translate(-256 -256)" fill="#1a1d2c">${ICONS._bolt}</g>`,
};
const HANDS = `<g id="hand-long" class="hand"><path d="M-9 60L-6-292L0-326L6-292L9 60Z"/></g>
  <g id="hand-short" class="hand"><path d="M-13 50L-9-168C-34-190-22-222 0-246C22-222 34-190 9-168L13 50Z"/></g><circle r="22" class="hub"/>`;
function dial(script, hands) {
  return `<svg viewBox="-500 -500 1000 1000">${(DIALS[script] || DIALS.tb)()}${hands ? HANDS : ''}</svg>`;
}

// ---- tokens
const icon = (name, attrs = '') => `<svg viewBox="0 0 512 512" class="icon" ${attrs} aria-hidden="true"><g fill="currentColor">${ICONS[name] || ''}</g></svg>`;
function token(character, evil) {
  if (!character) {
    return `<svg viewBox="0 0 100 100" class="disc"><circle cx="50" cy="50" r="48" fill="url(#g-back)" stroke="#0b090d" stroke-width="2"/>
      <circle cx="50" cy="50" r="41" fill="none" stroke="#6d6178" stroke-width=".8"/><g transform="translate(27 27) scale(.09)" fill="#6d6178">${ICONS._tower}</g></svg>`;
  }
  const ink = evil ? '#8d1420' : '#173f73';
  const size = Math.min(12, 150 / character.length);
  return `<svg viewBox="0 0 100 100" class="disc"><circle cx="50" cy="50" r="48" fill="url(#g-token)" stroke="#2c1d12" stroke-width="2"/>
    <circle cx="50" cy="50" r="44.6" fill="none" stroke="${ink}" stroke-width=".9" opacity=".55"/>
    <g transform="translate(23.5 15) scale(.1035)" fill="${ink}">${ICONS[character] || ''}</g>
    <text font-family="'EB Garamond',serif" font-weight="600" font-size="${size}" fill="#21140c" text-anchor="middle"><textPath href="#p-arc" startOffset="50%">${esc(character)}</textPath></text></svg>`;
}
const SHROUD = '<svg viewBox="0 0 100 100" class="shroud"><path d="M36-6H64V31L50 23L36 31Z" fill="url(#g-shroud)"/><g transform="translate(40.5 -2) scale(.037)" fill="#cfc4d6">' + ICONS._skull + '</g></svg>';

// ---- the town at the bottom of the library's sky
function skyline() {
  const r = dice(42);
  const row = (base, low, high, fill, lit) => {
    let x = -20, d = '', w = '';
    while (x < 1620) {
      const b = 44 + 70 * r(), h = low + (high - low) * r(), y = base - h, peak = 22 + 34 * r();
      d += `M${x} ${base}V${y}L${x + b / 2} ${y - peak}L${x + b} ${y}V${base}Z`;
      if (r() < .5) d += `M${x + b * .7} ${y - peak * .3}V${y - peak - 8}h9V${y}Z`;
      if (lit) for (let k = 0; k < 3; k++) if (r() < .5) w += `<rect x="${(x + 9 + k * (b - 22) / 2.4).toFixed(0)}" y="${(y + 14 + 24 * Math.floor(2 * r())).toFixed(0)}" width="7" height="11" rx="3"/>`;
      x += b - 2;
    }
    return `<path d="${d}" fill="${fill}"/><g fill="#ffc46b">${w}</g>`;
  };
  return `<svg viewBox="0 0 1600 420" preserveAspectRatio="xMidYMax slice">
    ${row(420, 90, 170, 'var(--far)', false)}
    <g fill="var(--mid)"><path d="M1130 420V150H1250V420ZM1118 150H1262L1190 -6ZM1112 262H1268V274H1112Z"/><path d="M1187 0h6v-34h-6zM1176-20h28v5h-28z"/></g>
    <circle cx="1190" cy="206" r="43" fill="#ffd486"/><path d="M1190 206V172M1190 206L1213 219" stroke="#3a1410" stroke-width="5" stroke-linecap="round"/>
    ${times(12, (i) => { const [x, y] = polar(36, i * 30); return `<circle cx="${1190 + x}" cy="${206 + y}" r="2.4" fill="#3a1410"/>`; })}
    ${row(420, 40, 100, 'var(--near)', true)}</svg>`;
}

// ---- motes: embers for Trouble Brewing, ash for Bad Moon Rising, petals for Sects & Violets
const Motes = {
  kind: 'tb', list: [],
  start() {
    const c = document.getElementById('motes'), g = c.getContext('2d');
    if (matchMedia('(prefers-reduced-motion: reduce)').matches) return;
    const fit = () => { c.width = innerWidth; c.height = innerHeight; };
    addEventListener('resize', fit); fit();
    this.list = Array.from({ length: 46 }, () => ({ x: Math.random(), y: Math.random(), z: .4 + Math.random(), a: 6.3 * Math.random() }));
    let last = 0;
    const draw = (t) => {
      requestAnimationFrame(draw);
      if (document.hidden || t - last < 33) return;
      const dt = Math.min(.1, (t - last) / 1000); last = t;
      g.clearRect(0, 0, c.width, c.height);
      const petals = this.kind === 'sv', up = this.kind !== 'bmr' && !petals;
      g.fillStyle = { sv: '#cf7be0', bmr: '#d9c4bd', ecp: '#ffe08a', cat: '#a5e8ea', ext: '#ffe95c' }[this.kind] || '#ffb159';
      for (const m of this.list) {
        m.a += dt * m.z;
        m.y += (up ? -1 : 1) * dt * m.z * (petals ? .045 : .03);
        m.x += dt * .02 * Math.sin(m.a);
        if (m.y < -.03) m.y = 1.03; if (m.y > 1.03) m.y = -.03;
        g.globalAlpha = (petals ? .5 : .45) * (.55 + .45 * Math.sin(m.a * 2));
        g.beginPath();
        if (petals) g.ellipse(m.x * c.width, m.y * c.height, 5 * m.z, 2.4 * m.z, m.a, 0, 6.3);
        else g.arc(m.x * c.width, m.y * c.height, 1.5 * m.z, 0, 6.3);
        g.fill();
      }
    };
    requestAnimationFrame(draw);
  },
};
