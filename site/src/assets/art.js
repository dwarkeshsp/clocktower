// Everything drawn: each script's dial, character tokens, lab logos and the town at night.
'use strict';

const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const polar = (r, deg) => [r * Math.sin(deg * Math.PI / 180), -r * Math.cos(deg * Math.PI / 180)];
const times = (n, f) => Array.from({ length: n }, (_, i) => f(i)).join('');
function dice(seed) { return () => { seed = (seed * 16807) % 2147483647; return seed / 2147483647; }; }

const DEFS = `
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

document.body.insertAdjacentHTML('afterbegin', `<svg width="0" height="0" style="position:absolute" aria-hidden="true"><defs>${DEFS}</defs></svg>`);

// ---- dials: a lit clock face, a blood moon, a rose window, a carousel, a pool of catfish, a coil of cable. Drawn around (0,0), radius 480.
const ROMAN = ['XII', 'I', 'II', 'III', 'IIII', 'V', 'VI', 'VII', 'VIII', 'IX', 'X', 'XI'];
const DIALS = {
  tb: () => `<circle r="480" fill="#2a1210"/><circle r="462" fill="url(#g-clock)"/>
    ${times(60, (i) => `<path d="M0-446V${i % 5 ? -430 : -416}" stroke="#3a1410" stroke-width="${i % 5 ? 4 : 10}" transform="rotate(${i * 6})"/>`)}
    ${ROMAN.map((n, i) => `<text transform="rotate(${i * 30}) translate(0 -318)" text-anchor="middle" font-family="Grenze Gotisch,serif" font-weight="600" font-size="104" fill="#3a1410">${n}</text>`).join('')}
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
const dial = (script) => `<svg viewBox="-500 -500 1000 1000" aria-hidden="true">${(DIALS[script] || DIALS.tb)()}</svg>`;
// The pale clock face of the town square, with room for words in the middle.
const HANDS = `<g class="hand short"><path d="M-12-300L0-334L12-300L5-246H-5Z"/></g><g class="hand long"><path d="M-7-300L0-366L7-300L3-246H-3Z"/></g>`;
const moon = () => `<svg viewBox="-500 -500 1000 1000" aria-hidden="true"><circle r="484" class="m-rim"/><circle r="468" class="m-face"/><circle r="356" class="m-line"/>
  ${times(60, (i) => `<path class="m-tick" d="M0-462V${i % 5 ? -448 : -436}" stroke-width="${i % 5 ? 3 : 8}" transform="rotate(${i * 6})"/>`)}
  ${ROMAN.map((n, i) => `<text class="m-num" transform="rotate(${i * 30}) translate(0 -374)" text-anchor="middle">${n}</text>`).join('')}${HANDS}</svg>`;

// ---- tokens
const icon = (name) => `<svg viewBox="0 0 512 512" class="icon" aria-hidden="true"><g fill="currentColor">${ICONS[name] || ''}</g></svg>`;
function token(character, evil) {
  if (!character) return `<svg viewBox="0 0 100 100" class="disc" aria-hidden="true"><circle cx="50" cy="50" r="48" fill="#2b2433" stroke="#0b090d" stroke-width="2"/><circle cx="50" cy="50" r="41" fill="none" stroke="#6d6178" stroke-width=".8"/><g transform="translate(27 27) scale(.09)" fill="#8d8199">${ICONS._tower}</g></svg>`;
  const ink = evil ? '#a01226' : '#1a4a8a';
  return `<svg viewBox="0 0 100 100" class="disc" role="img" aria-label="${esc(character)}"><circle cx="50" cy="50" r="48" fill="url(#g-token)" stroke="#2c1d12" stroke-width="2"/>
    <circle cx="50" cy="50" r="44.6" fill="none" stroke="${ink}" stroke-width="1.1" opacity=".6"/>
    <g transform="translate(23.5 15) scale(.1035)" fill="${ink}">${ICONS[character] || ''}</g>
    <text font-family="Literata,serif" font-weight="650" font-size="${Math.min(11.5, 138 / character.length).toFixed(1)}" fill="#21140c" text-anchor="middle"><textPath href="#p-arc" startOffset="50%">${esc(character)}</textPath></text></svg>`;
}
const SHROUD = '<svg viewBox="0 0 100 100" class="shroud" aria-hidden="true"><path d="M36-6H64V31L50 23L36 31Z" fill="url(#g-shroud)"/><g transform="translate(40.5 -2) scale(.037)" fill="#cfc4d6">' + ICONS._skull + '</g></svg>';

// ---- labs
const LAB_LOGO = {
  Anthropic: ['0 0 100 100', '<path fill="currentColor" d="m19.6 66.5 19.7-11 .3-1-.3-.5h-1l-3.3-.2-11.2-.3L14 53l-9.5-.5-2.4-.5L0 49l.2-1.5 2-1.3 2.9.2 6.3.5 9.5.6 6.9.4L38 49.1h1.6l.2-.7-.5-.4-.4-.4L29 41l-10.6-7-5.6-4.1-3-2-1.5-2-.6-4.2 2.7-3 3.7.3.9.2 3.7 2.9 8 6.1L37 36l1.5 1.2.6-.4.1-.3-.7-1.1L33 25l-6-10.4-2.7-4.3-.7-2.6c-.3-1-.4-2-.4-3l3-4.2L28 0l4.2.6L33.8 2l2.6 6 4.1 9.3L47 29.9l2 3.8 1 3.4.3 1h.7v-.5l.5-7.2 1-8.7 1-11.2.3-3.2 1.6-3.8 3-2L61 2.6l2 2.9-.3 1.8-1.1 7.7L59 27.1l-1.5 8.2h.9l1-1.1 4.1-5.4 6.9-8.6 3-3.5L77 13l2.3-1.8h4.3l3.1 4.7-1.4 4.9-4.4 5.6-3.7 4.7-5.3 7.1-3.2 5.7.3.4h.7l12-2.6 6.4-1.1 7.6-1.3 3.5 1.6.4 1.6-1.4 3.4-8.2 2-9.6 2-14.3 3.3-.2.1.2.3 6.4.6 2.8.2h6.8l12.6 1 3.3 2 1.9 2.7-.3 2-5.1 2.6-6.8-1.6-16-3.8-5.4-1.3h-.8v.4l4.6 4.5 8.3 7.5L89 80.1l.5 2.4-1.3 2-1.4-.2-9.2-7-3.6-3-8-6.8h-.5v.7l1.8 2.7 9.8 14.7.5 4.5-.7 1.4-2.6 1-2.7-.6-5.8-8-6-9-4.7-8.2-.5.4-2.9 30.2-1.3 1.5-3 1.2-2.5-2-1.4-3 1.4-6.2 1.6-8 1.3-6.4 1.2-7.9.7-2.6v-.2H49L43 72l-9 12.3-7.2 7.6-1.7.7-3-1.5.3-2.8L24 86l10-12.8 6-7.9 4-4.6-.1-.5h-.3L17.2 77.4l-4.7.6-2-2 .2-3 1-1 8-5.5Z"/>'],
  OpenAI: ['1.68 1.75 16.65 16.5', '<path fill="currentColor" d="M11.248 18.25q-.825 0-1.568-.314a4.3 4.3 0 0 1-1.32-.874 4 4 0 0 1-1.304.214 4 4 0 0 1-2.046-.544 4.27 4.27 0 0 1-1.518-1.485 4 4 0 0 1-.56-2.095q0-.48.131-1.04A4.4 4.4 0 0 1 2.04 10.71a4.07 4.07 0 0 1 .017-3.4 4.2 4.2 0 0 1 1.056-1.418 3.8 3.8 0 0 1 1.6-.842 3.9 3.9 0 0 1 .76-1.683q.593-.759 1.451-1.188a4.04 4.04 0 0 1 1.832-.429q.825 0 1.567.313.742.314 1.32.875a4 4 0 0 1 1.304-.215q1.106 0 2.046.545a4.14 4.14 0 0 1 1.501 1.485q.578.941.578 2.095 0 .48-.132 1.04.66.61 1.023 1.419.363.792.363 1.666 0 .892-.38 1.717a4.3 4.3 0 0 1-1.072 1.435 3.8 3.8 0 0 1-1.584.825 3.8 3.8 0 0 1-.775 1.683 4.06 4.06 0 0 1-1.436 1.188 4.04 4.04 0 0 1-1.832.429m-4.076-2.062q.825 0 1.435-.347l3.103-1.782a.36.36 0 0 0 .164-.313v-1.42L7.881 14.62a.67.67 0 0 1-.726 0l-3.118-1.798a.5.5 0 0 1-.017.115v.198q0 .841.396 1.551.413.693 1.139 1.089a3.2 3.2 0 0 0 1.617.412m.165-2.69a.4.4 0 0 0 .181.05q.083 0 .165-.05l1.238-.71-3.977-2.31a.7.7 0 0 1-.363-.643v-3.58q-.825.362-1.32 1.122a2.9 2.9 0 0 0-.495 1.65q0 .809.413 1.55.412.743 1.072 1.123zm3.91 3.663q.875 0 1.585-.396a2.96 2.96 0 0 0 1.534-2.64v-3.564a.32.32 0 0 0-.165-.297l-1.254-.726v4.604a.7.7 0 0 1-.363.643l-3.119 1.799a3 3 0 0 0 1.783.577m.627-6.039V8.878L10.01 7.822 8.129 8.878v2.244l1.881 1.056zM7.057 5.859a.7.7 0 0 1 .363-.644l3.119-1.798a3 3 0 0 0-1.782-.578q-.874 0-1.584.396A2.96 2.96 0 0 0 6.05 4.324a3.07 3.07 0 0 0-.396 1.551v3.547q0 .199.165.314l1.237.726zm8.383 7.887q.825-.364 1.303-1.123.495-.758.495-1.65a3.15 3.15 0 0 0-.412-1.55q-.413-.743-1.073-1.123l-3.086-1.782q-.099-.065-.181-.049a.3.3 0 0 0-.165.05l-1.238.692 3.993 2.327a.6.6 0 0 1 .264.264.64.64 0 0 1 .1.363zm-3.317-8.382a.63.63 0 0 1 .726 0l3.135 1.831v-.297q0-.792-.396-1.501a2.86 2.86 0 0 0-1.105-1.155q-.71-.43-1.65-.43-.825 0-1.436.347L8.294 5.941a.36.36 0 0 0-.165.314v1.418z"/>'],
  Google: ['0 0 100 100', '<path fill="currentColor" d="M50 2C53 30 70 47 98 50C70 53 53 70 50 98C47 70 30 53 2 50C30 47 47 30 50 2Z"/>'],
};
const labLogo = (lab) => LAB_LOGO[lab] ? `<svg class="lab" viewBox="${LAB_LOGO[lab][0]}" aria-hidden="true">${LAB_LOGO[lab][1]}</svg>` : '';

// ---- the town at the foot of the sky: a far row of roofs, then a near row with lit windows
function skyline() {
  const r = dice(42);
  const row = (low, high, cls, lit) => {
    let x = -20, d = '', w = '';
    while (x < 2020) {
      const b = 48 + 74 * r(), h = low + (high - low) * r(), y = 300 - h, peak = 26 + 40 * r(), kind = r();
      if (kind < .14) d += `M${x} 300V${y}H${x + b * .3}V${y - 40}L${x + b * .5} ${y - 104}L${x + b * .7} ${y - 40}V${y}H${x + b}V300Z`;   // a chapel
      else if (kind < .4) d += `M${x} 300V${y}L${x + b * .16} ${y - peak * .7}H${x + b * .84}L${x + b} ${y}V300Z`;                          // a hipped roof
      else d += `M${x} 300V${y}L${x + b / 2} ${y - peak}L${x + b} ${y}V300Z`;
      if (kind > .5) d += `M${x + b * .7} ${y}V${y - peak - 9}h10V${y}Z`;
      if (lit) for (let k = 0; k < 3; k++) if (r() < .42) w += `<rect x="${(x + 10 + k * (b - 24) / 2.4).toFixed(0)}" y="${(y + 14 + 26 * Math.floor(2 * r())).toFixed(0)}" width="7" height="12" rx="3.5"/>`;
      x += b - 2;
    }
    return `<path d="${d}" class="${cls}"/><g class="lit">${w}</g>`;
  };
  return `<svg viewBox="0 0 2000 300" preserveAspectRatio="xMidYMax slice">${row(80, 150, 'far', false)}${row(30, 86, 'near', true)}</svg>`;
}
