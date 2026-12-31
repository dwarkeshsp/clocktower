// What every page shares: loading data, naming models, explaining words on hover.
'use strict';

const $ = (sel, root = document) => root.querySelector(sel);
const $$ = (sel, root = document) => [...root.querySelectorAll(sel)];
const plural = (n, one, many = one + 's') => `${n} ${n === 1 ? one : many}`;
const list = (names) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;
const cap = (s) => s ? s[0].toUpperCase() + s.slice(1) : '';
const pct = ([won, of]) => Math.round(100 * won / of);

const loaded = {};
const load = (name) => loaded[name] ||= fetch(`data/${name}.json`).then((r) => { if (!r.ok) throw new Error(`${name}: ${r.status}`); return r.json(); });
async function loadGame(id) {
  const r = await fetch(`data/games/${id.replaceAll('/', '--')}.json.gz`);
  if (!r.ok) throw new Error(`${id}: ${r.status}`);
  const bytes = new Uint8Array(await r.arrayBuffer());
  if (bytes[0] !== 0x1f || bytes[1] !== 0x8b) return JSON.parse(new TextDecoder().decode(bytes));   // the host already inflated it
  return new Response(new Blob([bytes]).stream().pipeThrough(new DecompressionStream('gzip'))).json();
}

// ---- models. MODELS and BOOK are filled once `ready` resolves.
let MODELS = {}, BOOK = { scripts: {}, characters: {}, terms: {} };
const ready = Promise.all([load('results'), load('scripts')]).then(([r, s]) => { MODELS = r.models; BOOK = s; return r; });
const modelName = (id) => MODELS[id]?.name || (id === 'random' ? 'Practice bots' : (id || 'unknown').replace(/^mixed:/, '').replaceAll('+', ' + '));
const model = (id) => `<span class="model">${labLogo(MODELS[id]?.lab)}<span>${esc(modelName(id))}</span></span>`;
const isEvil = (character) => !!BOOK.characters[character]?.evil;
const scriptName = (key) => BOOK.scripts[key]?.name || key;
const gameUrl = (id, at = {}) => `game.html?${new URLSearchParams({ g: id, ...at }).toString().replaceAll('%2F', '/')}`;
const gameTitle = (g) => g.title || `${g.demon || 'No Demon'} with ${list(g.minions) || 'no Minions'}`;

// ---- words explained on hover, focus or tap: data-term names a character or term, data-tip holds plain text
const tip = document.createElement('div');
tip.id = 'tip';
tip.hidden = true;
tip.setAttribute('role', 'tooltip');
document.body.append(tip);
function showTip(el) {
  const word = el.dataset.term, c = BOOK.characters[word], t = BOOK.terms[word];
  tip.innerHTML = el.dataset.tip ? `<p>${esc(el.dataset.tip)}</p>` : c ? `<b>${esc(word)}</b> <span>${c.kind}</span><p>${esc(c.ability)}</p>` : t ? `<b>${esc(cap(word))}</b><p>${esc(t.text)}</p>` : '';
  if (!tip.innerHTML) return;
  tip.hidden = false;
  const r = el.getBoundingClientRect(), w = tip.offsetWidth, h = tip.offsetHeight;
  tip.style.left = Math.max(8, Math.min(innerWidth - w - 8, r.left + r.width / 2 - w / 2)) + 'px';
  tip.style.top = (r.top - h - 8 > 8 ? r.top - h - 8 : r.bottom + 8) + 'px';
}
for (const on of ['pointerover', 'focusin', 'click']) {
  document.addEventListener(on, (e) => {
    const el = e.target.closest?.('[data-term],[data-tip]');
    if (el) showTip(el); else tip.hidden = true;
  });
}
addEventListener('scroll', () => { tip.hidden = true; }, { passive: true });

let words = null;
function explain(text) {   // the text escaped, with the first use of each of the game's words marked
  if (!words) {
    const all = [...Object.keys(BOOK.characters), ...Object.keys(BOOK.terms)].sort((a, b) => b.length - a.length);
    if (!all.length) return esc(text);
    words = new RegExp(`(?<![\\w-])(${all.join('|')})(?=s?(?!\\w))`, 'g');
  }
  const seen = new Set();
  return String(text ?? '').split(words).map((part, i) => {
    if (i % 2 === 0 || seen.has(part)) return esc(part);
    seen.add(part);
    return `<span class="term" data-term="${esc(part)}">${esc(part)}</span>`;
  }).join('');
}

for (const a of $$('.top nav a')) if (a.dataset.nav === document.body.dataset.nav) a.setAttribute('aria-current', 'page');
addEventListener('DOMContentLoaded', () => { for (const el of $$('[data-skyline]')) el.innerHTML = skyline(); });
