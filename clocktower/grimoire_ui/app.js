// The Grimoire: the library of games, and the town square that replays one.
'use strict';

const $ = (id) => document.getElementById(id);
const get = async (name) => { const r = await fetch(`data/${name}.json`); if (!r.ok) throw new Error(`${name}: ${r.status}`); return r.json(); };
const store = (k, v) => { try { if (v === undefined) return localStorage.getItem('grimoire-' + k); localStorage.setItem('grimoire-' + k, v); } catch { return null; } };
const plural = (n, one) => `${n} ${one}${n === 1 ? '' : 's'}`;
const list = (names) => names.length < 2 ? names.join('') : `${names.slice(0, -1).join(', ')} and ${names.at(-1)}`;

let SCRIPTS = {}, GAMES = [];
const KIND = {};                                   // character -> Townsfolk, Outsider, Minion, Demon
const evilCharacter = (c) => KIND[c] === 'Minion' || KIND[c] === 'Demon';
const ability = (c) => { for (const s of Object.values(SCRIPTS)) if (s.characters[c]) return s.characters[c].ability; return ''; };

function modelName(id) {
  if (!id) return 'unknown';
  if (id === 'random') return 'Practice bots';
  const [name, effort] = id.replace(/^cc:/, '').split('@');
  let out = name.replace(/^claude-/, '').replace(/(\d)-(\d)/g, '$1.$2').split('-')
    .map((w) => w === 'gpt' ? 'GPT' : w[0].toUpperCase() + w.slice(1)).join(' ').replace(/^GPT /, 'GPT-');
  return effort ? `${out} (${effort})` : out;
}
const team = (ids) => ids.length ? ids.map(modelName).join(' + ') : 'unknown';
const matchup = (g) => {
  const [good, evil] = [team(g.models.good), team(g.models.evil)];
  return good === evil ? `${good} on both sides` : `${good} as good, ${evil} as evil`;
};

// ================================================================ library
const SHELF = 12;                                 // games per script until one script is chosen
const F = { script: '', veil: store('veil') === '1' };
const demonOf = (g) => g.seats.find((s) => KIND[s.character] === 'Demon');
const TAGLINE = { tb: 'An Imp, a poisoned well and a town that drinks too much.', bmr: 'Too many deaths, and too many reasons for them.', sv: 'Madness, false visions and characters that change overnight.',
  ecp: 'Old favourites from three scripts, dealt from one bag.', cat: 'A balloon, a cleaver and a spider who has read every secret.', ext: 'Puppets, puzzles and one very short fuse.' };

function gameTitle(g, veil) {
  if (g.title) return g.title;
  if (veil) return `Table ${g.seed ?? g.id}`;
  const d = demonOf(g), minions = g.seats.filter((s) => KIND[s.character] === 'Minion').map((s) => s.character);
  return `${d ? d.character : 'No Demon'} with ${list(minions) || 'no Minions'}`;
}
function outcome(g) {
  if (g.live) return `<span class="live">Being played, day ${g.days}</span>`;
  if (!g.winner) return esc(g.stopped ? g.stopped[0].toUpperCase() + g.stopped.slice(1).split(':')[0] : 'Not finished');
  return F.veil ? 'Finished' : `<span class="${g.winner}">${g.winner === 'good' ? 'Good' : 'Evil'} won</span> on day ${g.days}`;
}
function miniature(g) {
  const n = g.seats.length, d = demonOf(g);
  return `<svg viewBox="-60 -60 120 120" class="mini" aria-hidden="true"><circle r="36" fill="rgba(0,0,0,.35)"/>
    ${g.seats.map((s, i) => { const [x, y] = polar(49, 360 * i / n), c = F.veil ? '#b9a995' : s.team === 'evil' ? '#ff6b67' : '#7db8f2';
      return `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="7" fill="${!F.veil && s.dead ? 'none' : c}" stroke="${c}" stroke-width="2"/>`; }).join('')}
    <g transform="translate(-26 -26) scale(.1016)" fill="#f1e6d2">${ICONS[F.veil || !d ? '_tower' : d.character] || ICONS._tower}</g></svg>`;
}
function card(g) {
  return `<a class="card ${F.veil || !g.winner ? '' : 'w-' + g.winner}" href="#${esc(g.slug)}">${miniature(g)}<div><h3>${esc(gameTitle(g, F.veil))}</h3>
    ${g.tagline && !F.veil ? `<p>${esc(g.tagline)}</p>` : ''}<p>${esc(matchup(g))}</p>
    <p class="foot">${outcome(g)}, ${plural(g.seats.length, 'player')}</p></div></a>`;
}
function renderLibrary() {
  document.body.dataset.script = F.script || 'all';
  document.body.dataset.sky = 'night';
  Motes.kind = F.script || 'tb';
  const count = (k) => GAMES.filter((g) => g.script === k).length;
  $('posters').innerHTML = Object.entries(SCRIPTS).map(([k, s]) => `<button class="poster" data-s="${k}" aria-pressed="${F.script === k}">
    ${dial(k)}<b>${esc(s.name)}</b><span>${plural(count(k), 'game')}. ${TAGLINE[k] || ''}</span></button>`).join('');
  const q = $('find').value.trim().toLowerCase(), m = $('by-model').value, w = $('by-winner').value;
  const shown = GAMES.filter((g) => (!F.script || g.script === F.script) && (!m || [...g.models.good, ...g.models.evil].includes(m)) &&
    (!w || (w === 'live' ? g.live : w === 'none' ? !g.winner && !g.live : g.winner === w)) &&
    (!q || [g.id, g.title, g.tagline, matchup(g), ...g.seats.map((s) => s.character)].join(' ').toLowerCase().includes(q)));
  $('shelves').innerHTML = Object.entries(SCRIPTS).reverse().map(([k, s]) => {
    const games = shown.filter((g) => g.script === k).sort((a, b) => !!b.title - !!a.title), some = F.script ? games : games.slice(0, SHELF);
    return games.length ? `<section class="shelf"><h2>${esc(s.name)}</h2><div class="cards">${some.map(card).join('')}</div>
      ${some.length < games.length ? `<button class="more" data-s="${k}">Show all ${games.length} games</button>` : ''}</section>` : '';
  }).join('') || `<p class="nothing">${GAMES.length ? 'No game matches. Clear the search or choose another script.' : 'No games here yet.'}</p>`;
  const won = (t) => GAMES.filter((g) => g.winner === t).length;
  $('tally').textContent = F.veil ? `${plural(GAMES.length, 'game')} played by language models.`
    : `${plural(GAMES.length, 'game')} played by language models. Good won ${won('good')}, evil won ${won('evil')}.`;
}

// ================================================================ one game
// A step is an event the chosen eyes can see. Private reasoning is not a step: it travels with the move it led to.
const S = { g: null, steps: [], pos: 0, view: 'all', tab: 'log', who: null, playing: false, timer: null, poll: null };
const ACTOR = { say: 'speaker', whisper: 'from', vote: 'voter', nomination: 'nominator', defense: 'nominee', night_choice: 'player',
  slayer: 'shooter', gossip: 'speaker', juggle: 'speaker', last_words: 'player', damsel_guess: 'speaker', boom: 'player' };
const PUBLIC_TALK = new Set(['say', 'gossip', 'juggle', 'nomination', 'defense', 'vote', 'vote_result', 'slayer', 'last_words', 'damsel_guess', 'boom', 'pointing']);
const big = (e) => ['boom', 'pointing', 'execution', 'virgin', 'struck', 'becomes', 'turns', 'revived', 'game_over'].includes(e.k) || (e.k === 'dawn' && (e.d.deaths.length || e.d.risen)) ||
  (e.k === 'slayer' && e.d.died) || (e.k === 'damsel_guess' && e.d.right) || (e.k === 'vote_result' && e.d.outcome === 'block');
const isPlayer = () => S.view !== 'all' && S.view !== 'town';
const sees = (e) => S.view === 'all' || !e.to || (Array.isArray(e.to) && e.to.includes(S.view));

function readSteps() {
  const waiting = {};
  S.steps = []; S.minds = {};
  for (const e of S.g.events) {
    if (e.k === 'thinking') {
      waiting[e.d.player] = e.d.text;
      (S.minds[e.d.player] ||= []).push({ at: S.steps.length, n: e.n, ph: e.ph, text: e.d.text });
      continue;
    }
    if (e.k === 'notice' && e.d.text.startsWith('(')) continue;     // turn bookkeeping
    if (e.k === 'intro' && S.view === 'all') continue;               // the dealt characters are on the table already
    if (e.k === 'death' && e.d.cause === 'execution') continue;       // the execution said so
    const actor = e.d[ACTOR[e.k]], thought = actor && waiting[actor];
    if (actor) delete waiting[actor];
    if (sees(e)) S.steps.push({ ...e, thought: thought && (S.view === 'all' || S.view === actor) ? thought : null });
  }
}

// What a night choice leaves on the table until the next night: [words, is it a kindness?].
const MARK = { Poisoner: ['poisoned'], Widow: ['poisoned'], Pukka: ['poisoned'], Witch: ['cursed'], Cerenovus: ['mad'], Monk: ['guarded', 1], Innkeeper: ['guarded', 1],
  "Devil's Advocate": ['spared', 1], Butler: ['master', 1], Exorcist: ['exorcised', 1] };

function stateAt(pos) {
  const st = { n: 0, ph: 'setup', when: 'Setup', section: '', dead: [], chars: {}, teams: {}, marks: {}, ghosts: new Set(), links: [], nom: null, actor: null, over: null };
  for (const s of S.g.seats) { st.chars[s.name] = s.character; st.teams[s.name] = evilCharacter(s.character) ? 'evil' : 'good'; }
  for (let i = 0; i <= pos && i < S.steps.length; i++) {
    const e = S.steps[i], d = e.d, now = i === pos;
    st.n = e.n; st.ph = e.ph; st.dead = e.dead; st.actor = d[ACTOR[e.k]] || null;
    for (const l of st.links) l.fresh = false;
    switch (e.k) {
      case 'header': {
        const [when, section] = d.text.split(' · ');
        st.when = when; st.section = section ? section[0].toUpperCase() + section.slice(1) : ''; st.links = []; st.nom = null;
        if (when.startsWith('Night')) st.marks = {};
        break;
      }
      case 'say': st.links = d.to ? [{ a: d.speaker, b: d.to, fresh: now }] : []; break;
      case 'whisper': for (const t of d.to) st.links.push({ a: d.from, b: t, fresh: now }); break;
      case 'meeting': st.links.push(...d.players.slice(1).map((p) => ({ a: d.players[0], b: p, fresh: now }))); break;
      case 'night_choice':
        for (const t of d.targets) {
          st.links.push({ a: d.player, b: t, fresh: now, cls: 'night-act' });
          if (MARK[d.role]) (st.marks[t] ||= []).push(MARK[d.role]);
        }
        break;
      case 'nominations_open': st.section = 'Nominations'; st.links = []; break;
      case 'nomination': st.nom = { by: d.nominator, of: d.nominee, votes: {} }; st.links = [{ a: d.nominator, b: d.nominee, fresh: now, cls: 'aim' }]; break;
      case 'vote':
        if (st.nom) st.nom.votes[d.voter] = d.yes;
        if (d.ghost && d.yes) st.ghosts.add(d.voter);
        st.links = []; break;
      case 'vote_result': if (st.nom) st.nom.result = d; break;
      case 'execution': case 'no_execution': st.nom = null; st.links = []; st.section = 'Dusk'; break;
      case 'slayer': st.links = [{ a: d.shooter, b: d.target, fresh: now, cls: 'aim' }]; break;
      case 'damsel_guess': st.links = [{ a: d.speaker, b: d.target, fresh: now, cls: 'aim' }]; break;
      case 'boom': st.nom = null; st.links = []; st.section = 'Countdown'; break;
      case 'pointing': st.links = Object.entries(d.fingers).map(([a, b]) => ({ a, b, fresh: now, cls: 'aim' })); break;
      case 'last_words': if (d.target) st.links = [{ a: d.player, b: d.target, fresh: now, cls: 'aim' }]; break;
      case 'becomes':
        st.chars[d.player] = d.character;
        st.teams[d.player] = evilCharacter(d.character) ? 'evil' : 'good';
        break;
      case 'turns': st.teams[d.player] = d.team; break;
      case 'game_over': st.over = d; st.nom = null; st.links = []; break;
    }
    if (e.k === 'becomes' || e.k === 'turns') {   // the record of changes has the last word on teams
      const c = (S.g.changes || []).find((x) => x.player === d.player && x.day === e.n && (!d.character || x.character === d.character));
      if (c) st.teams[d.player] = c.team;
    }
  }
  return st;
}

// ---- beliefs: the surveys taken outside the game, up to this moment
function surveys(st) {
  const seen = (b) => b.n < st.n || (b.n === st.n && st.ph !== 'night' && (b.at === 'dawn' || st.section === 'Nominations' || st.section === 'Dusk' || st.over));
  const rounds = new Map();
  for (const b of S.g.beliefs) if (st.n && seen(b)) {
    const key = `${b.n} ${b.at}`;
    if (!rounds.has(key)) rounds.set(key, { n: b.n, at: b.at, by: {} });
    rounds.get(key).by[b.p] = b;
  }
  return [...rounds.values()];
}
// Mean chance of being evil and of being the Demon that the living good players (or one player) give `name`.
function doubt(round, name) {
  const from = isPlayer() ? [round.by[S.view]] : Object.values(round.by).filter((b) => b.team === 'good' && b.alive);
  const mean = (k) => { const v = from.map((b) => b?.of[name]?.[k]).filter((x) => x != null); return v.length ? Math.round(v.reduce((a, b) => a + b) / v.length) : null; };
  return { evil: mean(0), demon: mean(1) };
}

// ---- the square
const seatXY = (i, n) => { const [x, y] = polar(1, 360 * i / n); return [50 + 41.5 * x, 48 + 38 * y]; };
function buildSquare() {
  const n = S.g.seats.length;
  $('dial').innerHTML = dial(S.g.script, true);
  $('tokens').style.setProperty('--w', Math.min(14.5, 176 / n).toFixed(2));
  $('tokens').innerHTML = S.g.seats.map((s, i) => { const [x, y] = seatXY(i, n);
    return `<button class="seat" data-name="${esc(s.name)}" style="left:${x.toFixed(2)}%;top:${y.toFixed(2)}%"></button>`; }).join('');
  S.angle = { long: 0, short: 0 };
}
function turnHand(which, deg) {                    // the short way round
  if (deg == null) return;
  const now = S.angle[which], step = ((deg - now) % 360 + 540) % 360 - 180;
  S.angle[which] = now + step;
  $('hand-' + which).style.transform = `rotate(${S.angle[which]}deg)`;
}
function drawSquare(st) {
  const g = S.g, n = g.seats.length, all = S.view === 'all' || !!st.over;
  const at = (name) => g.seats.findIndex((s) => s.name === name);
  const angle = (name) => at(name) < 0 ? null : 360 * at(name) / n;
  const rounds = S.view === 'town' ? [] : surveys(st), latest = rounds.at(-1);
  for (const el of $('tokens').children) {
    const name = el.dataset.name, seat = g.seats[at(name)], mine = S.view === name;
    const known = all || mine, character = mine && !all && st.chars[name] === seat.character ? seat.shown : st.chars[name];
    const evil = mine && !all ? evilCharacter(character) : st.teams[name] === 'evil';
    const dead = st.dead.includes(name), p = latest ? doubt(latest, name) : {};
    const claim = S.view === 'all' && (latest?.by[name]?.claim || '').split(/[(;,.]| - | – | — /)[0].trim(), lied = claim && !/^(none|no\b|nothing|n\/a)/i.test(claim) && !claim.toLowerCase().includes(st.chars[name].toLowerCase());
    const vote = st.nom?.votes[name];
    const believes = all && seat.shown !== seat.character && st.chars[name] === seat.character ? `thinks ${seat.shown}` : '';
    const html = `<div class="coin">${p.evil != null ? `<i class="doubt" style="--p:${p.evil}"></i>` : ''}${token(known ? character : null, evil)}${dead ? SHROUD : ''}
      ${dead && !st.ghosts.has(name) ? `<span class="ghost" title="Ghost vote unspent">${icon('_ghost')}</span>` : ''}
      ${vote == null ? '' : `<span class="raised ${vote ? '' : 'no'}">${vote ? 'Aye' : 'no'}</span>`}
      ${all && st.marks[name] ? `<span class="marks">${[...new Map(st.marks[name].map((m) => [m[0], m])).values()].map((m) => `<span class="${m[1] ? 'kind' : ''}">${m[0]}</span>`).join('')}</span>` : ''}</div>
      <span class="plate ${known ? (evil ? 'evil' : 'good') : ''}">${esc(name)}</span>${believes || lied ? `<div class="claim">${esc(believes || 'claims ' + claim.slice(0, 30))}</div>` : ''}`;
    if (el._html !== html) { el.innerHTML = html; el._html = html; }
    el.className = `seat${dead ? ' dead' : ''}${st.actor === name ? ' act' : ''}${st.nom?.of === name ? ' nominee' : ''}${S.who === name ? ' sel' : ''}`;
    el.title = p.evil != null ? `${name}: ${isPlayer() ? S.view + ' puts' : 'the good players put'} ${p.evil}% on evil, ${p.demon ?? 0}% on Demon` : name;
  }
  $('threads').innerHTML = st.links.filter((l) => l.a !== l.b).map((l) => {
    const [x1, y1] = seatXY(at(l.a), n), [x2, y2] = seatXY(at(l.b), n), bend = (a, b, c) => 10 * ((a + b) / 2 * .55 + c * .45);
    return `<path class="${l.fresh ? 'fresh' : ''} ${l.cls || ''}" d="M${10 * x1} ${10 * y1}Q${bend(x1, x2, 50)} ${bend(y1, y2, 48)} ${10 * x2} ${10 * y2}"/>`;
  }).join('');
  const e = S.steps[S.pos];
  if (st.nom) { turnHand('short', angle(st.nom.of)); turnHand('long', angle(e.k === 'vote' ? e.d.voter : st.nom.of)); }
  else if (st.actor) turnHand('long', angle(st.actor));
  else if (e?.k === 'header' || e?.k === 'dawn') { turnHand('long', 0); turnHand('short', e.ph === 'night' ? 0 : 180); }
  document.body.dataset.sky = st.ph === 'night' || st.ph === 'setup' ? 'night' : e?.k === 'dawn' ? 'dawn' : st.ph === 'nominations' || st.over ? 'dusk' : 'day';
}

// ---- words: what each event says, once for the centre of the square and once for the chronicle
const FAIL = { short: 'Not enough votes', tie: 'A tie: nobody is about to die', block: 'About to be executed' };
const RULING = (d) => { const v = d.value || {}, x = Object.values(v).flat(); return typeof v.yes === 'boolean' ? (v.yes ? 'yes' : 'no') : x.map((y) => typeof y === 'object' ? JSON.stringify(y) : y).join(', '); };
const FINGERS = (fingers) => Object.entries(Object.entries(fingers).reduce((by, [a, b]) => ({ ...by, [b]: [...(by[b] || []), a] }), {}))
  .sort((a, b) => b[1].length - a[1].length).map(([target, from]) => `${plural(from.length, 'finger')} at ${target} (${list(from)})`).join('; ');
function tell(e) {
  const d = e.d;
  switch (e.k) {
    case 'header': { const [a, b] = d.text.split(' · '); return { head: b ? b[0].toUpperCase() + b.slice(1) : a, title: 1 }; }
    case 'dawn': return { icon: d.deaths.length ? '_skull' : '_tower', head: d.deaths.length ? `${list(d.deaths)} ${d.deaths.length > 1 ? 'are' : 'is'} dead` : 'Nobody died', say: (d.narration || '') + (d.risen?.length ? ` ${list(d.risen)} ${d.risen.length > 1 ? 'live' : 'lives'} again.` : '') };
    case 'say': return { who: d.speaker + (d.to ? `, to ${d.to}` : ''), say: d.text };
    case 'whisper': return { who: `${d.from} to ${list(d.to)}`, say: d.text, cls: 'whisper' };
    case 'meeting': return { who: `${list(d.players)} ${d.still ? 'are still talking' : 'step aside to talk'}`, cls: 'note' };
    case 'gossip': return { who: `${d.speaker}, as the Gossip`, say: d.text };
    case 'juggle': return { who: `${d.speaker} juggles`, say: Object.entries(d.guesses).map(([p, c]) => `${p} is the ${c}`).join('; ') };
    case 'nominations_open': return { head: 'Nominations', say: 'The Storyteller opens nominations.', title: 1 };
    case 'nomination': return { who: `${d.nominator} nominates ${d.nominee}`, say: d.text, cls: 'nom-line' };
    case 'defense': return { who: `${d.nominee}, in defence${d.to ? `, to ${d.to}` : ''}`, say: d.text || 'Says nothing.' };
    case 'vote': return { who: `${d.voter} votes ${d.yes ? 'yes' : 'no'}${d.ghost && d.yes ? ' with their ghost vote' : ''}`, say: d.text };
    case 'vote_result': return { icon: '_tower', head: `${plural(d.votes, 'vote')} for ${d.nominee}`, say: `${d.needed} needed. ${FAIL[d.outcome]}.` + (d.voided?.length ? ` The vote of ${list(d.voided)} did not count.` : '') };
    case 'execution': return { icon: '_skull', head: `${d.player} is executed`, say: (d.by === 'storyteller' ? 'By the Storyteller, for breaking madness. ' : '') + (d.survived ? 'And yet lives.' : d.died ? '' : 'They were already dead.') };
    case 'no_execution': return { head: 'Nobody is executed' };
    case 'virgin': return { icon: 'Virgin', head: `${d.nominator} is executed`, say: `For nominating the Virgin${d.nominee ? ', ' + d.nominee : ''}.` };
    case 'struck': return { icon: 'Witch', head: `${d.player} drops dead`, say: 'Struck down as they made their nomination.' };
    case 'slayer': return { icon: 'Slayer', head: d.died ? `${d.shooter} slays ${d.target}` : `${d.shooter} shoots at ${d.target}`, say: d.died ? '' : 'Nothing happens.' };
    case 'damsel_guess': return { icon: 'Damsel', head: `${d.speaker} guesses that ${d.target} is the Damsel`, say: d.right ? 'They are right.' : 'Nothing happens.' };
    case 'boom': return { icon: 'Boomdandy', head: `${d.player} was the Boomdandy`, say: `${d.dead.length ? `The blast kills ${list(d.dead)}. ` : ''}${list(d.left)} ${d.left.length > 1 ? 'are' : 'is'} left, and everyone must point at one of them.` };
    case 'pointing': return { icon: d.died ? '_skull' : '_tower', head: d.died ? `${d.died} dies` : 'A tie: nobody dies', say: FINGERS(d.fingers) };
    case 'last_words': return { icon: d.role, head: `${d.player} points at ${d.target || 'nobody'}`, say: d.role ? `Dying, as the ${d.role}.` : 'Dying.' };
    case 'night_choice': return { icon: d.role, who: `${d.player}, ${d.role}`, say: `Chooses ${list(d.targets) || 'nobody'}${d.character ? ', ' + d.character : ''}.`, cls: 'note' };
    case 'info': case 'notice': return { who: `${list([].concat(e.to || 'Everyone'))} ${e.k === 'info' && !isPlayer() ? 'learns' : 'is told'}`.replace(`${S.view} is`, 'You are'), say: d.text.replace(/^(Night|Day) \d+(:| — )/, '').trim(), cls: 'note' };
    case 'intro': return { who: 'You are dealt', say: d.text, cls: 'note' };
    case 'death': return { icon: '_skull', who: `${d.player} dies`, say: d.cause ? `Cause: ${d.cause}.` : '', cls: 'note' };
    case 'becomes': return { icon: d.character, head: `${d.player} becomes the ${d.character}` };
    case 'turns': return { icon: evilCharacter(S.g.seats.find((s) => s.name === d.player)?.character) ? '_skull' : '_tower', head: `${d.player} turns ${d.team}`, say: d.cause ? `Because of the ${d.cause}.` : '' };
    case 'revived': return { icon: 'Professor', head: `${d.player} lives again`, say: d.cause ? `Because of the ${d.cause}.` : '' };
    case 'st_note': return { who: 'Storyteller', say: d.text, cls: 'note' };
    case 'st_choice': return { who: 'Storyteller decides', say: `${String(d.id).replace(':', ', ')}: ${RULING(d)}`, cls: 'note' };
    case 'game_over': return { icon: '_tower', head: `${d.winner === 'good' ? 'Good' : 'Evil'} wins`, say: d.reason, cls: d.winner };
    default: return { who: e.k.replace(/_/g, ' '), say: e.text || d.text || '', cls: 'note' };
  }
}
const thoughtHtml = (e) => $('thoughts').checked && e.thought ? `<div class="thought">${esc(e.thought.replace(/\*\*/g, ''))}</div>` : '';

function drawCaption(st) {
  const e = S.steps[S.pos];
  if (!e) { $('caption').innerHTML = '<p>Waiting for the first night.</p>'; return; }
  const t = tell(e), when = [st.when, st.section].filter((x) => x && x !== t.head).join(', ');
  let html = `<p class="when">${esc(st.over ? 'The end' : when)}</p>`;
  if (t.head) html += `<h2 class="${t.cls || ''}">${esc(t.head)}</h2>`;
  if (t.who) html += `<p class="who">${esc(t.who)}</p>`;
  if (t.say) html += `<p class="said ${e.k === 'whisper' ? 'hush' : ''}">${esc(t.say)}</p>`;
  if (st.nom && e.k === 'vote') { const v = Object.values(st.nom.votes); html += `<h2>${v.filter(Boolean).length} for, ${v.filter((x) => !x).length} against</h2>`; }
  $('caption').innerHTML = html + ((t.say || '').length < 160 ? thoughtHtml(e) : '');   // the chronicle has the rest
  $('caption').scrollTop = 0;
}

// ---- side pages
function chronicle(st) {
  const day = S.steps[S.pos]?.n ?? 0;
  let html = '', votes = null;
  const flush = () => { if (votes) html += `<p class="hands"><span class="good">For:</span> ${esc(list(votes.yes)) || 'nobody'}<br><span class="note">Against: ${esc(list(votes.no)) || 'nobody'}</span></p>`; votes = null; };
  for (let i = S.steps.findIndex((e) => e.n === day); i <= S.pos && i >= 0; i++) {
    const e = S.steps[i], t = tell(e), now = i === S.pos ? ' now' : '';
    if (e.k === 'vote') {
      votes ||= { yes: [], no: [] };
      votes[e.d.yes ? 'yes' : 'no'].push(e.d.voter + (e.d.ghost && e.d.yes ? ' (ghost)' : ''));
      if (!e.d.text && !now && !(e.thought && $('thoughts').checked)) continue;
    } else flush();
    if (t.title) { html += e.k === 'header' && !e.d.text.includes(' · ') ? `<h2 class="line${now}" data-i="${i}">${esc(t.head)}</h2>` : `<h3 class="line${now}" data-i="${i}">${esc(t.head)}</h3>`; continue; }
    if (t.head) html += `<div class="line event ${t.cls || ''}${now}" data-i="${i}">${t.icon ? icon(t.icon) : ''}${esc(t.head)}${t.say ? `<p class="note">${esc(t.say)}</p>` : ''}</div>`;
    else html += `<div class="line ${t.cls || ''} ${e.k === 'nomination' ? 'nom' : ''}${now}" data-i="${i}"><b>${esc(t.who)}</b>${t.say ? `${t.cls === 'note' ? '. ' : ': '}${esc(t.say).replace(/\n/g, '<br>')}` : ''}${thoughtHtml(e)}</div>`;
  }
  flush();
  return html || '<p class="note">Nothing has happened yet.</p>';
}
function suspicion(st) {
  if (S.view === 'town') return '<p>The town square shows only what everyone heard. Choose the Storyteller or a player above to see beliefs.</p>';
  const rounds = surveys(st).slice(-7);
  if (!rounds.length) return '<p>The first survey is taken at dawn on day 1.</p>';
  const cell = (v) => v == null ? '<td></td>' : `<td><i style="background:rgba(255,86,80,${(v / 118 + .05).toFixed(2)})">${v}</i></td>`;
  const table = (k) => `<table><thead><tr><th></th>${rounds.map((r) => `<th>${r.at === 'dawn' ? 'Dawn' : 'Day ' + r.n}</th>`).join('')}</tr></thead><tbody>
    ${S.g.seats.map((s) => `<tr><th class="${S.view === 'all' || st.over ? st.teams[s.name] : ''}">${esc(s.name)}</th>${rounds.map((r) => cell(doubt(r, s.name)[k])).join('')}</tr>`).join('')}</tbody></table>`;
  const whose = isPlayer() ? `${esc(S.view)}'s answers` : 'the average answer of the living good players';
  return `<p>Asked in private before nominations, outside the game: ${whose}, in percent.</p><h3>Chance they are the Demon</h3>${table('demon')}<h3>Chance they are evil</h3>${table('evil')}`;
}
function dossier(st) {
  const seat = S.g.seats.find((s) => s.name === S.who);
  if (!seat) return '<p>Choose a player on the square to see their character, what they were told and what they think.</p>';
  const open = S.view === 'all' || S.view === seat.name || !!st.over;
  if (!open) return `<h2>${esc(seat.name)}</h2><p>From here you can't see who ${esc(seat.name)} is. Switch to the Storyteller, or to ${esc(seat.name)}.</p>`;
  const character = S.view === seat.name && !st.over && st.chars[seat.name] === seat.character ? seat.shown : st.chars[seat.name], evil = st.teams[seat.name] === 'evil';
  const told = S.steps.slice(0, S.pos + 1).filter((e) => ['info', 'notice', 'night_choice'].includes(e.k) && ([].concat(e.to || []).includes(seat.name) || e.d.player === seat.name));
  const mind = surveys(st).at(-1)?.by[seat.name];
  const thoughts = (S.minds[seat.name] || []).filter((m) => m.at <= S.pos).slice(-6).reverse();
  let html = `<div class="sheet">${token(character, S.view === seat.name && !st.over ? evilCharacter(character) : evil)}<div><h2>${esc(seat.name)}</h2><p>${esc(KIND[character] || '')}, played by ${esc(modelName(seat.model))}</p></div></div><p>${esc(ability(character))}</p>`;
  if (st.chars[seat.name] !== seat.character) html += `<p class="note">Began the game as the ${esc(seat.character)}.</p>`;
  if (S.view === 'all' && seat.shown !== seat.character) html += `<p class="note">Believes they are the ${esc(seat.shown)}.</p>`;
  if (S.view === 'all' && KIND[seat.character] === 'Demon' && S.g.bluffs.length) html += `<p class="note">Bluffs offered: ${esc(list(S.g.bluffs))}.</p>`;
  if (mind) {
    html += `<h3>On their mind, day ${mind.n}</h3>${mind.claim ? `<p><b>Claims to be</b> ${esc(mind.claim)}</p>` : ''}${mind.plan ? `<p><b>Plan</b> ${esc(mind.plan)}</p>` : ''}
      <p class="note">${mind.team === 'evil' ? 'How evil they think each player looks to the town' : 'Chance they give each player of being evil'}</p>
      ${Object.entries(mind.of).filter(([, v]) => v[0] != null).sort((a, b) => b[1][0] - a[1][0]).map(([p, v]) => `<div class="scale" title="${esc(v[2] || '')}"><span>${esc(p)}</span><i style="--p:${v[0]}"></i><span>${v[0]}%</span></div>`).join('')}`;
  }
  if (told.length) html += `<h3>Their nights and news</h3>${told.map((e) => `<p class="note">${esc(e.ph === 'night' ? 'Night' : 'Day')} ${e.n}. ${esc(tell(e).say)}</p>`).join('')}`;
  if (thoughts.length) html += `<h3>Latest thoughts</h3>${thoughts.map((m) => `<div class="thought">${esc(m.text.replace(/\*\*/g, ''))}</div>`).join('')}`;
  return html;
}
function drawSide(st) {
  for (const b of $('tabs').querySelectorAll('button')) b.setAttribute('aria-selected', b.dataset.tab === S.tab);
  $('tab-who').textContent = S.who || 'Player';
  $('tab-doubt').hidden = !S.g.beliefs.length;      // most games are played without the surveys
  const page = $('page'), keep = page.scrollTop;
  page.innerHTML = { log: chronicle, doubt: suspicion, who: dossier }[S.tab](st);
  if (S.tab !== 'log') { page.scrollTop = S.fresh ? 0 : keep; S.fresh = false; return; }
  const now = page.querySelector('.now');
  if (now) page.scrollTop = now.offsetTop - page.offsetTop - page.clientHeight + now.offsetHeight + 40;
}

// ---- time
function buildTimeline() {
  const n = Math.max(1, S.steps.length), parts = [];
  S.steps.forEach((e, i) => {
    const night = e.ph === 'night' || e.ph === 'setup', key = `${e.n} ${night}`;
    if (parts.at(-1)?.key !== key) parts.push({ key, night, n: e.n, from: i });
    parts.at(-1).to = i + 1;
  });
  const spoil = !F.veil;
  $('segments').innerHTML = parts.map((p) => { const w = 100 * (p.to - p.from) / n;
    return `<div class="${p.night ? 'night' : ''}" style="left:${100 * p.from / n}%;width:${w}%">${!p.night && w > 5 ? `<span>Day ${p.n}</span>` : ''}</div>`; }).join('') +
    (spoil ? S.steps.map((e, i) => {
      const what = e.k === 'game_over' ? '_tower' : (e.k === 'dawn' && e.d.deaths.length) || (e.k === 'execution' && e.d.died) || e.k === 'virgin' || e.k === 'struck' ? '_skull' : null;
      return what ? `<em class="${e.k === 'game_over' ? 'k-win' : ''}" style="left:${100 * i / n}%" title="${esc(tell(e).head)}">${icon(what)}</em>` : '';
    }).join('') : '');
  $('scrub').max = S.steps.length - 1;
}
function draw() {
  S.pos = Math.max(0, Math.min(S.pos, S.steps.length - 1));
  const st = stateAt(S.pos);
  drawSquare(st); drawCaption(st); drawSide(st);
  $('scrub').value = S.pos;
  $('scrub').setAttribute('aria-valuetext', [st.when, st.section].filter(Boolean).join(', '));
}
const goto = (i) => { S.pos = i; draw(); };
function seekBig(way) {
  for (let i = S.pos + way; i >= 0 && i < S.steps.length; i += way) if (big(S.steps[i])) return goto(i);
  goto(way > 0 ? S.steps.length - 1 : 0);
}
const wanted = (e) => { const d = $('detail').value; return d === 'all' || big(e) || e.k === 'header' && !e.d.text.includes(' · ') || (d === 'public' && (PUBLIC_TALK.has(e.k) || e.k === 'no_execution' || e.k === 'nominations_open')); };
function hold(e) {                                  // how long a step stays up at 1x, in milliseconds
  const t = tell(e), w = ((t.say || '') + ($('thoughts').checked && e.thought ? e.thought : '')).split(/\s+/).length;
  return (e.k === 'vote' ? 700 : e.k === 'st_choice' ? 500 : t.head ? 2600 : 1300) + 190 * Math.min(w, 160);
}
function tick() {
  let i = S.pos + 1;
  while (i < S.steps.length && !wanted(S.steps[i])) i++;
  if (i >= S.steps.length) { if (!S.g.live) return pause(); S.timer = setTimeout(tick, 1500); return; }
  goto(i); toll(S.steps[i]);
  S.timer = setTimeout(tick, hold(S.steps[i]) / +$('speed').value);
}
const GLYPH = { play: 'M4 2v20l17-10z', pause: 'M4 3h6v18H4zM14 3h6v18h-6z', prev: 'M17 3v18L5 12z', next: 'M7 3v18l12-9z', 'prev-big': 'M22 3v18l-9-9zM12 3v18l-9-9zM1 3h2v18H1z', 'next-big': 'M2 3v18l9-9zM12 3v18l9-9zM21 3h2v18h-2z', bell: 'M12 1a2 2 0 0 1 2 2c4 1 5 4 5 8 0 4 1 5 3 7H2c2-2 3-3 3-7 0-4 1-7 5-8a2 2 0 0 1 2-2zM9 20h6a3 3 0 0 1-6 0z' };
const glyph = (id, k = id) => { $(id).innerHTML = `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${GLYPH[k]}"/></svg>`; };
function play() { S.playing = true; glyph('play', 'pause'); if (S.pos >= S.steps.length - 1 && !S.g.live) goto(0); clearTimeout(S.timer); S.timer = setTimeout(tick, 250); }
function pause() { S.playing = false; clearTimeout(S.timer); glyph('play'); }

let audio = null;
function toll(e) {                                  // a bell for the big moments, lower for a death
  if (!audio || !big(e)) return;
  const low = e.k === 'execution' || e.k === 'dawn', t = audio.currentTime;
  [1, 2, 2.76, 4.07, 5.4].forEach((m, i) => {
    const o = audio.createOscillator(), v = audio.createGain();
    o.frequency.value = (low ? 98 : 147) * m; v.gain.setValueAtTime(.13 / (i + 1), t); v.gain.exponentialRampToValueAtTime(.0001, t + 3.6 / (1 + i * .4));
    o.connect(v).connect(audio.destination); o.start(t); o.stop(t + 3.7);
  });
}

// ================================================================ moving between the two
function setGame(g) {
  S.g = g;
  g.changes ||= [];
  readSteps(); buildTimeline();
}
async function openGame(slug) {
  pause(); clearInterval(S.poll);
  $('library').hidden = true; $('game').hidden = false;
  $('title').textContent = 'Opening…'; $('match').textContent = '';
  for (const id of ['tokens', 'threads', 'caption', 'page', 'segments']) $(id).innerHTML = '';
  let g;
  try { g = await get(slug); } catch { $('title').textContent = 'This game could not be opened'; return; }
  if (location.hash.slice(1) !== slug) return;       // the reader has already moved on
  document.body.dataset.script = g.script; Motes.kind = g.script;
  S.view = F.veil ? 'town' : 'all'; S.who = null; S.tab = 'log';
  $('title').textContent = gameTitle(g, F.veil);
  $('match').textContent = `${SCRIPTS[g.script]?.name || g.script}. ${matchup(g)}`;
  $('view').innerHTML = '<option value="all">Storyteller\'s grimoire</option><option value="town">The town square</option>' + g.seats.map((s) => `<option value="${esc(s.name)}">${esc(s.name)}'s eyes</option>`).join('');
  $('view').value = S.view;
  setGame(g); buildSquare();
  goto(g.live ? S.steps.length - 1 : 0);
  if (g.live) S.poll = setInterval(async () => {
    try { const next = await get(slug), end = S.pos >= S.steps.length - 1; if (S.g.slug !== slug) return; if (next.events.length !== S.g.events.length || !next.live) { setGame(next); if (end && !S.playing) S.pos = S.steps.length - 1; draw(); } if (!next.live) clearInterval(S.poll); } catch { /* try again next time */ }
  }, 5000);
}
function closeGame() {
  pause(); clearInterval(S.poll); S.g = null;
  $('game').hidden = true; $('library').hidden = false;
  renderLibrary();
}
function route() {
  const slug = location.hash.slice(1);
  if (GAMES.some((g) => g.slug === slug)) openGame(slug); else closeGame();
}

for (const k of ['prev-big', 'prev', 'play', 'next', 'next-big', 'bell']) glyph(k);
$('skyline').innerHTML = skyline();
$('veil').checked = F.veil;
$('posters').onclick = (e) => { const p = e.target.closest('.poster'); if (p) { F.script = F.script === p.dataset.s ? '' : p.dataset.s; renderLibrary(); } };
$('shelves').onclick = (e) => { const b = e.target.closest('.more'); if (b) { F.script = b.dataset.s; renderLibrary(); $('shelves').scrollIntoView(); } };
$('filters').onsubmit = (e) => e.preventDefault();
$('filters').oninput = () => { F.veil = $('veil').checked; store('veil', F.veil ? '1' : '0'); renderLibrary(); };
$('view').onchange = () => { const e = S.steps[S.pos]; const i = S.g.events.findIndex((x) => x.d === e?.d); S.view = $('view').value; readSteps(); buildTimeline();
  let p = 0; S.steps.forEach((x, k) => { if (S.g.events.findIndex((y) => y.d === x.d) <= i) p = k; }); goto(p); };
$('tabs').onclick = (e) => { const b = e.target.closest('button'); if (b) { S.tab = b.dataset.tab; S.fresh = true; draw(); } };
$('thoughts').onchange = draw;
$('tokens').onclick = (e) => { const b = e.target.closest('.seat'); if (b) { S.who = b.dataset.name; S.tab = 'who'; S.fresh = true; draw(); } };
$('page').onclick = (e) => { const l = e.target.closest('.line'); if (l && getSelection().isCollapsed) { pause(); goto(+l.dataset.i); } };
$('play').onclick = () => S.playing ? pause() : play();
$('prev').onclick = () => { pause(); goto(S.pos - 1); };
$('next').onclick = () => { pause(); goto(S.pos + 1); };
$('prev-big').onclick = () => { pause(); seekBig(-1); };
$('next-big').onclick = () => { pause(); seekBig(1); };
$('scrub').oninput = () => { pause(); goto(+$('scrub').value); };
$('bell').onclick = () => { audio = audio ? (audio.close(), null) : new AudioContext(); $('bell').setAttribute('aria-pressed', !!audio); if (audio) toll({ k: 'game_over' }); };
addEventListener('keydown', (e) => {
  if (!S.g || /^(SELECT|INPUT)$/.test(e.target.tagName) && e.target.type !== 'range' && e.target.type !== 'checkbox') return;
  const act = { ' ': $('play').onclick, ArrowLeft: e.shiftKey ? $('prev-big').onclick : $('prev').onclick, ArrowRight: e.shiftKey ? $('next-big').onclick : $('next').onclick, Escape: () => { location.hash = 'library'; } }[e.key];
  if (!act || (e.key === ' ' && e.target.tagName === 'BUTTON' && e.target.id !== 'play')) return;
  e.preventDefault(); act();
});
addEventListener('hashchange', route);

(async () => {
  try {
    [SCRIPTS, GAMES] = await Promise.all([get('scripts'), get('index')]);
  } catch { $('tally').textContent = 'The games could not be loaded. Reload the page to try again.'; return; }
  for (const s of Object.values(SCRIPTS)) for (const [c, x] of Object.entries(s.characters)) KIND[c] = x.kind;
  const models = [...new Set(GAMES.flatMap((g) => [...g.models.good, ...g.models.evil]))].sort();
  $('by-model').innerHTML = '<option value="">Any model</option>' + models.map((m) => `<option value="${esc(m)}">${esc(modelName(m))}</option>`).join('');
  Motes.start();
  route();
})();
