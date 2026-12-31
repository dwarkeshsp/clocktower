// The town square: every player round the clock, and what an event did to it. Used by the replay and the home page.
'use strict';

const ACTOR = { say: 'speaker', whisper: 'from', vote: 'voter', nomination: 'nominator', defense: 'nominee', night_choice: 'player',
  slayer: 'shooter', gossip: 'speaker', juggle: 'speaker', last_words: 'player', damsel_guess: 'speaker', thinking: 'player' };
const actorOf = (e) => e.d[ACTOR[e.k]];
// What a night choice leaves on the table until the next night: [word, is it a kindness?]
const MARK = { Poisoner: ['poisoned'], Widow: ['poisoned'], Pukka: ['poisoned'], Witch: ['cursed'], Cerenovus: ['mad'], Monk: ['guarded', 1],
  Innkeeper: ['guarded', 1], "Devil's Advocate": ['spared', 1], Butler: ['master', 1], Exorcist: ['exorcised', 1] };

// The table just after event `at`: who is dead, who is who by now, who is talking to whom, the vote so far.
function tableAt(g, at) {
  const t = { dead: [], chars: {}, evil: {}, marks: {}, ghosts: new Set(), links: [], nom: null, actor: null, over: false, night: true };
  for (const s of g.seats) { t.chars[s.n] = s.c; t.evil[s.n] = !!s.e; }
  for (let i = 0; i <= at && i < g.events.length; i++) {
    const e = g.events[i], d = e.d;
    if (e.dead) t.dead = e.dead;
    t.night = !!e.night;
    t.actor = actorOf(e) || null;
    if (e.k !== 'whisper' && e.k !== 'thinking') t.links = [];
    switch (e.k) {
      case 'header': t.nom = null; if (d.text.startsWith('Night')) t.marks = {}; break;
      case 'say': case 'defense': if (d.to) t.links = [[t.actor, d.to]]; break;
      case 'whisper': t.links = d.to.map((p) => [d.from, p]); break;
      case 'night_choice':
        for (const p of d.targets) if (p in t.chars) {
          t.links.push([d.player, p, 'aim']);
          if (MARK[d.role]) (t.marks[p] ||= []).push(MARK[d.role]);
        }
        break;
      case 'nomination': t.nom = { of: d.nominee, votes: {} }; t.links = [[d.nominator, d.nominee, 'aim']]; break;
      case 'vote': if (t.nom) t.nom.votes[d.voter] = d.yes; if (d.ghost && d.yes) t.ghosts.add(d.voter); break;
      case 'execution': case 'no_execution': case 'boom': t.nom = null; break;
      case 'slayer': t.links = [[d.shooter, d.target, 'aim']]; break;
      case 'damsel_guess': t.links = [[d.speaker, d.target, 'aim']]; break;
      case 'last_words': if (d.target) t.links = [[d.player, d.target, 'aim']]; break;
      case 'pointing': t.links = Object.entries(d.fingers).map(([a, b]) => [a, b, 'aim']); break;
      case 'becomes': t.chars[d.player] = d.character; t.evil[d.player] = isEvil(d.character); break;
      case 'turns': t.evil[d.player] = d.team === 'evil'; break;
      case 'game_over': t.over = true; t.nom = null; break;
    }
    if (e.k === 'becomes' || e.k === 'turns') {   // the record of changes has the last word on teams
      const c = g.changes.find((x) => x.player === d.player && x.day === e.n && (!d.character || x.character === d.character));
      if (c) t.evil[d.player] = c.team === 'evil';
    }
  }
  return t;
}

// Whether `eyes` ('all' the Storyteller, 'town' what everyone heard, or a player's name) sees an event.
const sees = (e, eyes) => eyes === 'all' || !e.to || (Array.isArray(e.to) && e.to.includes(eyes));

// What the square shows of a seat through those eyes: [character or null, is it evil?]
function seen(g, seat, t, eyes) {
  if (eyes === 'all' || t.over) return [t.chars[seat.n], t.evil[seat.n]];
  if (eyes !== seat.n) return [null, false];
  const c = t.chars[seat.n] === seat.c ? seat.shown || seat.c : t.chars[seat.n];
  return [c, t.chars[seat.n] === seat.c && seat.shown ? isEvil(c) : t.evil[seat.n]];
}

class Square {
  constructor(el, g) {
    this.el = el; this.g = g; this.long = 0; this.short = 0;
    const n = g.seats.length;
    el.className = 'square';
    el.style.setProperty('--seat', `${Math.min(17, 176 / n).toFixed(1)}cqw`);
    el.innerHTML = `<div class="face">${moon()}</div><svg class="threads" viewBox="0 0 1000 1000" preserveAspectRatio="none" aria-hidden="true"></svg>
      ${g.seats.map((s, i) => { const [x, y] = this.at(i); return `<button type="button" class="seat" data-name="${esc(s.n)}" style="left:${x}%;top:${y}%"></button>`; }).join('')}
      <div class="words" aria-live="off"></div>`;
    this.seats = $$('.seat', el);
  }
  at(i) { const [x, y] = polar(43, 360 * i / this.g.seats.length); return [+(50 + x).toFixed(2), +(50 + y).toFixed(2)]; }
  index(name) { return this.g.seats.findIndex((s) => s.n === name); }
  turn(which, name) {   // a hand goes the short way round to a player
    const i = this.index(name);
    if (i < 0) return;
    this[which] += ((360 * i / this.g.seats.length - this[which]) % 360 + 540) % 360 - 180;
    $(`.hand.${which}`, this.el).style.transform = `rotate(${this[which]}deg)`;
  }
  draw(t, eyes = 'all', chosen = null) {
    this.seats.forEach((el, i) => {
      const s = this.g.seats[i], [c, evil] = seen(this.g, s, t, eyes), dead = t.dead.includes(s.n), vote = t.nom?.votes[s.n];
      const marks = eyes === 'all' && t.marks[s.n] ? [...new Map(t.marks[s.n].map((m) => [m[0], m])).values()] : [];
      const html = `${token(c, evil)}${dead ? SHROUD : ''}${vote == null ? '' : `<i class="${vote ? 'aye' : 'nay'}">${vote ? 'Yes' : 'No'}</i>`}${marks.map((m) => `<em class="${m[1] ? 'kind' : ''}">${m[0]}</em>`).join('')}<b class="${c ? (evil ? 'evil' : 'good') : ''}">${esc(s.n)}</b>`;
      if (el.drawn !== html) { el.innerHTML = html; el.drawn = html; }
      el.classList.toggle('dead', dead);
      el.classList.toggle('act', t.actor === s.n);
      el.classList.toggle('accused', t.nom?.of === s.n);
      el.classList.toggle('chosen', chosen === s.n);
      if (c) el.dataset.term = c; else delete el.dataset.term;
    });
    $('.threads', this.el).innerHTML = t.links.filter(([a, b]) => a !== b && this.index(a) >= 0 && this.index(b) >= 0).map(([a, b, cls]) => {
      const [x1, y1] = this.at(this.index(a)), [x2, y2] = this.at(this.index(b)), mid = (p, q) => 10 * ((p + q) * .3 + 20);
      return `<path class="${cls || ''}" vector-effect="non-scaling-stroke" d="M${10 * x1} ${10 * y1}Q${mid(x1, x2)} ${mid(y1, y2)} ${10 * x2} ${10 * y2}"/>`;
    }).join('');
    if (t.nom) this.turn('short', t.nom.of);
    if (t.actor) this.turn('long', t.actor);
  }
  say(html) { $('.words', this.el).innerHTML = html; }
}

// ---- words: what each event says, once for the middle of the square and once for the page
const FAIL = { short: 'Not enough votes', tie: 'A tie: nobody is about to die', block: 'About to be executed' };
const FINGERS = (fingers) => Object.entries(Object.entries(fingers).reduce((by, [a, b]) => ({ ...by, [b]: [...(by[b] || []), a] }), {}))
  .sort((a, b) => b[1].length - a[1].length).map(([target, from]) => `${list(from)} ${from.length > 1 ? 'point' : 'points'} at ${target}`).join('; ');

// { who, to } someone speaks; { head } something happens; `say` the words; `ic` an icon; `note` only the Storyteller's business
function tell(e, g) {
  const d = e.d, S = (n, one, many) => n.length > 1 ? many : one;
  switch (e.k) {
    case 'dawn': return { ic: d.deaths.length ? '_skull' : '_tower', head: d.deaths.length ? `${list(d.deaths)} ${S(d.deaths, 'is', 'are')} found dead` : 'Nobody died in the night', say: (d.narration || '') + (d.risen?.length ? ` ${list(d.risen)} ${S(d.risen, 'lives', 'live')} again.` : '') };
    case 'say': return { who: d.speaker, to: d.to && [d.to], say: d.text };
    case 'whisper': return { who: d.from, to: d.to, say: d.text };
    case 'gossip': return { who: d.speaker, as: 'gossips', say: d.text };
    case 'juggle': return { who: d.speaker, as: 'juggles', say: Object.entries(d.guesses).map(([p, c]) => `${p} is the ${c}`).join('; ') };
    case 'nomination': return { who: d.nominator, as: `nominates ${d.nominee}`, say: d.text };
    case 'defense': return { who: d.nominee, as: 'defends', to: d.to && [d.to], say: d.text || 'Says nothing.' };
    case 'vote': return { who: d.voter, as: `votes ${d.yes ? 'yes' : 'no'}${d.ghost && d.yes ? ' with their last vote' : ''}`, say: d.text };
    case 'vote_result': return { head: `${plural(d.votes, 'vote')} for ${d.nominee}, ${d.needed} needed`, say: `${FAIL[d.outcome] || d.outcome}.${d.voided?.length ? ` The vote of ${list(d.voided)} did not count.` : ''}` };
    case 'execution': return { ic: '_skull', head: `${d.player} is executed`, say: (d.by === 'storyteller' ? 'By the Storyteller, for breaking madness. ' : '') + (d.survived ? 'And yet lives.' : d.died ? '' : 'They were already dead.') };
    case 'no_execution': return { ic: '_tower', head: 'Nobody is executed' };
    case 'virgin': return { ic: 'Virgin', head: `${d.nominator} is executed`, say: `For nominating the Virgin${d.nominee ? ', ' + d.nominee : ''}.` };
    case 'struck': return { ic: 'Witch', head: `${d.player} drops dead`, say: 'Struck down as they made their nomination.' };
    case 'slayer': return { ic: 'Slayer', head: d.died ? `${d.shooter} slays ${d.target}` : `${d.shooter} shoots at ${d.target}`, say: d.died ? '' : 'Nothing happens.' };
    case 'damsel_guess': return { ic: 'Damsel', head: `${d.speaker} guesses that ${d.target} is the Damsel`, say: d.right ? 'They are right.' : 'Nothing happens.' };
    case 'boom': return { ic: 'Boomdandy', head: `${d.player} was the Boomdandy`, say: `${d.dead.length ? `The blast kills ${list(d.dead)}. ` : ''}${list(d.left)} ${S(d.left, 'is', 'are')} left, and everyone must point at one of them.` };
    case 'pointing': return { ic: d.died ? '_skull' : '_tower', head: d.died ? `${d.died} dies` : 'A tie: nobody dies', say: FINGERS(d.fingers) + '.' };
    case 'last_words': return { ic: d.role, head: `${d.player} points at ${d.target || 'nobody'}`, say: d.role ? `Dying, as the ${d.role}.` : 'Dying.' };
    case 'game_over': return { ic: '_tower', head: `${d.winner === 'good' ? 'Good' : 'Evil'} wins`, say: d.reason, end: d.winner };
    case 'becomes': return { ic: d.character, head: `${d.player} becomes the ${d.character}`, note: 1 };
    case 'turns': return { ic: d.team === 'evil' ? '_skull' : '_tower', head: `${d.player} turns ${d.team}`, say: d.cause ? `Because of the ${cap(d.cause)}.` : '', note: 1 };
    case 'revived': return { ic: '_ghost', head: `${d.player} lives again`, say: d.cause ? `Because of the ${cap(d.cause)}.` : '', note: 1 };
    case 'death': return { ic: '_skull', line: `${d.player} dies${d.cause ? ` (${d.cause})` : ''}.`, note: 1 };
    case 'night_choice': return { ic: d.role, line: `${d.player} the ${d.role} chooses ${list(d.targets) || 'nobody'}${d.character ? ', ' + d.character : ''}.`, note: 1 };
    case 'info': {
      const text = d.text.replace(/^(Night|Day) \d+\s*[—:-]\s*/, ''), m = text.match(/^([A-Z][\w' -]+): You learn (.*)$/s);   // "Empath: You learn that ..."
      return { ic: m?.[1] || g.seats.find((s) => s.n === e.to[0])?.c, line: m ? `${list(e.to)} the ${m[1]} learns ${m[2]}` : `${list(e.to)} ${S(e.to, 'learns', 'learn')}: ${text}`, note: 1 };
    }
    case 'notice': return { line: `${e.to ? `To ${list([].concat(e.to))}: ` : ''}${d.text.replace(/^(Night|Day) \d+(:| —)\s*/, '')}`, note: 1 };
    case 'meeting': return { line: `${list(d.players)} step aside.`, note: 1 };
    case 'st_note': return { line: `Storyteller: ${d.text}`, note: 1 };
    case 'thinking': return { who: d.player, as: 'thinks', thought: d.text, note: 1 };
    default: return { line: e.x || d.text || e.k.replaceAll('_', ' '), note: 1 };
  }
}
