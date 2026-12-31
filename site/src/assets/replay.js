// One game: the page is what was said, a day at a time, and the square beside it follows the line being read.
{
  const params = new URLSearchParams(location.search), id = params.get('g');
  const page = $('#page'), days = $('#days'), eyes = $('#eyes'), thoughts = $('#thoughts');
  let g, square, day = 1, now = -1, chosen = null, playing = null, lines = [];

  // ---------------------------------------------------------------- the page
  const face = (name, t) => {
    const seat = g.seats.find((s) => s.n === name);
    if (!seat) return `<b>${esc(name)}</b>`;
    const [c, evil] = seen(g, seat, t, eyes.value);
    return `<span class="who ${c ? (evil ? 'evil' : 'good') : ''}">${c ? `<span class="pip" data-term="${esc(c)}">${icon(c)}</span>` : ''}<b>${esc(name)}</b></span>`;
  };
  const thought = (e, name) => e.t && thoughts.checked && (eyes.value === 'all' || eyes.value === name)
    ? `<details class="thought"><summary>${esc(e.t.replace(/\*\*/g, '').replace(/\s+/g, ' '))}</summary></details>` : '';

  function line(e, i, t) {
    const w = tell(e, g);
    if (w.line) return `<p class="line note" data-i="${i}">${w.ic ? icon(w.ic) : ''}<span>${explain(w.line)}</span></p>`;
    if (w.head) return `<div class="line event ${w.end ? 'end ' + w.end : ''}" data-i="${i}">${w.ic ? icon(w.ic) : ''}<div><h3>${esc(w.head)}</h3>${w.say ? `<p>${esc(w.say)}</p>` : ''}</div></div>`;
    if (w.thought) return thoughts.checked ? `<div class="line said" data-i="${i}"><p class="by">${face(w.who, t)} <span>says nothing, but thinks</span></p>${thought({ t: w.thought }, w.who)}</div>` : '';
    return `<div class="line said ${e.k}" data-i="${i}"><p class="by">${face(w.who, t)}${w.as ? ` <span>${esc(w.as)}</span>` : ''}${w.to ? ` <span>to ${esc(list(w.to))}</span>` : ''}</p>${thought(e, w.who)}${w.say ? `<p class="speech">${explain(w.say)}</p>` : ''}</div>`;
  }

  // Whispers of one round, gathered by who was talking: [players, [[event, index]...]]
  function talks(items) {
    const by = new Map();
    for (const [e, i] of items) {
      const key = [e.d.from, ...e.d.to].sort().join(' ');
      let to = by.get(key);
      if (!to) for (const [k, v] of by) if (key.split(' ').every((n) => k.split(' ').includes(n))) to = v;   // an aside in a talk of three
      if (!to) by.set(key, to = []);
      to.push([e, i]);
    }
    return [...by].map(([k, v]) => [k.split(' '), v]);
  }

  // What the good players privately thought before the vote, where the game asked them (older games did).
  function doubts(t) {
    const b = g.belief.find((x) => x.d === day);
    if (!b || eyes.value !== 'all') return '';
    const top = Object.entries(b.v).sort((x, y) => y[1] - x[1]).slice(0, 5);
    if (b.demon && !top.some(([n]) => n === b.demon)) top.push([b.demon, b.v[b.demon] ?? 0]);
    return `<div class="doubts"><h4>Who the good players privately suspect of being the Demon</h4>${top.map(([n, v]) => `<div class="${n === b.demon ? 'is' : ''}">${face(n, t)}<i style="--p:${v}%"></i><span>${v}%</span></div>`).join('')}</div>`;
  }

  function renderDay() {
    const E = g.events, show = (e) => sees(e, eyes.value) && (e.k !== 'meeting' || (eyes.value === 'town' && !e.d.still)) && !(e.k === 'death' && e.d.cause === 'execution');
    const items = E.map((e, i) => [e, i]).filter(([e]) => (e.n || 1) === day);
    // sections: night, dawn and the talk of each round, the vote
    const secs = [];
    for (const [e, i] of items) {
      if (e.k === 'header') {
        const what = e.d.text.split(' · ')[1];
        if (what || e.night) secs.push({ kind: e.night ? 'night' : what.startsWith('private') ? 'private' : 'square', name: what || e.d.text, items: [], at: i });
        continue;
      }
      if (e.k === 'dawn') secs.push({ kind: 'dawn', items: [], at: i });
      if (e.k === 'nominations_open') { secs.push({ kind: 'vote', items: [], at: i }); continue; }
      if (!secs.length) secs.push({ kind: 'night', name: 'Before the first night', items: [], at: i });
      if (show(e)) secs.at(-1).items.push([e, i]);
    }
    const nights = secs.filter((s) => s.kind === 'night'), rest = secs.filter((s) => s.kind !== 'night');
    page.innerHTML = nights.map((s) => section(s)).join('') + `<div class="daylight">${rest.map((s) => section(s)).join('')}${after()}</div>`;
    for (const m of g.moments || []) if (m.day === day) {
      const i = E.findIndex((e) => e.s >= m.event), el = $$(`.line[data-i="${i}"]:not(.hand)`, page)[0];
      el?.insertAdjacentHTML('beforebegin', `<aside class="moment"><b>${esc(m.label)}</b> ${esc(m.note)}</aside>`);
    }
    lines = $$('.line', page).sort((a, b) => a.compareDocumentPosition(b) & 4 ? -1 : 1);
    for (const b of $$('button', days)) b.setAttribute('aria-current', +b.dataset.d === day);
    now = -1;
  }

  function section(s) {
    const t = tableAt(g, s.at), all = eyes.value === 'all';
    if (s.kind === 'night') return `<section class="night" id="night"><h2>Night ${day}</h2>${s.items.map(([e, i]) => line(e, i, t)).join('') || '<p class="hush">The town sleeps. What happens in the dark stays hidden from these eyes.</p>'}</section>`;
    if (s.kind === 'dawn') return `<section class="dawn"><h2>Day ${day}</h2>${s.items.map(([e, i]) => line(e, i, t)).join('')}</section>`;
    if (s.kind === 'private') {
      const round = +(s.name.match(/\d+/) || [1])[0], words = s.items.filter(([e]) => e.k === 'whisper'), other = s.items.filter(([e]) => e.k !== 'whisper');
      const groups = talks(words);
      const html = groups.map(([who, said]) => {
        const evil = all && who.every((n) => t.evil[n]);
        return `<article class="talk ${evil ? 'plot' : ''}"><h4>${who.map((n) => face(n, t)).join('<i>and</i>')}${evil ? '<em>evil, alone together</em>' : ''}</h4>${said.map(([e, i]) => line(e, i, t)).join('')}</article>`;
      }).join('');
      return `<section class="private"><h2>${round > 1 ? `Whispers, round ${round}` : 'Whispers'}</h2>${html ? `<div class="talks">${html}</div>` : `<p class="hush">${eyes.value === 'town' ? 'The town splits into private talks. Nobody else hears the words.' : 'Nobody whispers.'}</p>`}${other.map(([e, i]) => line(e, i, t)).join('')}</section>`;
    }
    if (s.kind === 'square') return `<section class="open"><h2>${/ [2-9]$/.test(s.name) ? `Town square, round ${s.name.slice(-1)}` : 'Town square'}</h2>${s.items.map(([e, i]) => line(e, i, t)).join('')}</section>`;
    // the vote: hands are gathered into one tally per nomination, with remarks kept as lines
    let html = '', hands = null;
    const flush = () => {
      if (!hands) return;
      const side = (yes) => hands.v.filter(([e]) => !!e.d.yes === yes).map(([e, i]) => `<span class="line hand" data-i="${i}">${face(e.d.voter, t)}${e.d.ghost && yes ? '<small>last vote</small>' : ''}</span>`).join('');
      html += `<div class="tally"><div><h4>For</h4>${side(true) || 'Nobody'}</div><div><h4>Against</h4>${side(false) || 'Nobody'}</div></div>${hands.v.filter(([e]) => e.d.text).map(([e, i]) => line(e, i, t)).join('')}`;
      hands = null;
    };
    for (const [e, i] of s.items) {
      if (e.k === 'vote') { (hands ||= { v: [] }).v.push([e, i]); continue; }
      if (e.k !== 'thinking') flush();
      html += line(e, i, t);
    }
    flush();
    return `<section class="vote"><h2>Nominations</h2>${doubts(t)}${html || '<p class="hush">Nobody is nominated.</p>'}</section>`;
  }
  const lastDay = () => Math.max(...g.events.map((e) => e.n));
  const after = () => day < lastDay() ? `<button type="button" class="btn next" data-day="${day + 1}">Night ${day + 1} falls</button>`
    : `<div class="btns">${g.twin ? `<a class="btn" href="${gameUrl(g.twin)}">Same deal, models swapped</a>` : ''}<a class="btn" href="games.html">More games</a></div>`;

  // ---------------------------------------------------------------- the square
  function caption(e) {
    if (!e) return `<p class="when">${esc(scriptName(g.script))}</p><h3>${g.seats.length} players</h3>`;
    const w = tell(e, g), cut = (s, n = 190) => s && s.length > n ? s.slice(0, s.lastIndexOf(' ', n)) + '…' : s;
    if (w.head) return `<h3 class="${w.end || ''}">${esc(w.head)}</h3><p>${esc(cut(w.say))}</p>`;
    if (w.line) return `<p>${esc(cut(w.line))}</p>`;
    return `<p class="when">${esc(w.who)}${w.to ? ` to ${esc(list(w.to))}` : ''}${w.as ? ` ${esc(w.as)}` : ''}</p><p class="${e.k === 'whisper' ? 'soft' : ''}">${esc(cut(w.say || w.thought))}</p>`;
  }
  function focus(k) {   // the k-th line on the page is the one being read
    if (k === now || !lines.length) return;
    lines[now]?.classList.remove('now');
    now = Math.max(0, Math.min(lines.length - 1, k));
    lines[now].classList.add('now');
    const i = +lines[now].dataset.i, t = tableAt(g, i);
    square.draw(t, eyes.value, chosen);
    square.say(caption(g.events[i]));
    document.body.classList.toggle('dark', t.night);
  }
  const readingLine = () => innerWidth < 900 ? $('#stage').offsetHeight + 90 : innerHeight * .42;
  function follow() {
    if (!lines.length || playing) return;
    const y = readingLine();
    let lo = 0, hi = lines.length - 1;
    while (lo < hi) { const m = (lo + hi + 1) >> 1; if (lines[m].getBoundingClientRect().top <= y) lo = m; else hi = m - 1; }
    if (scrollY + innerHeight >= document.documentElement.scrollHeight - 4) lo = lines.length - 1;
    focus(lo);
  }
  function bring(k, smooth = true) {   // scroll a line to where the eye is, and focus it
    k = Math.max(0, Math.min(lines.length - 1, k));
    focus(k);
    scrollTo({ top: scrollY + lines[k].getBoundingClientRect().top - readingLine() + 30, behavior: smooth && !matchMedia('(prefers-reduced-motion: reduce)').matches ? 'smooth' : 'instant' });
  }

  // ---------------------------------------------------------------- moving through it
  const lineOf = (i) => {   // where an event is read: a vote's remark rather than the raised hand, else the next line there is
    const spoken = lines.findIndex((l) => +l.dataset.i === i && !l.classList.contains('hand')), any = lines.findIndex((l) => +l.dataset.i >= i);
    return spoken >= 0 ? spoken : Math.max(0, any);
  };
  function openDay(d, at = null) {
    day = d;
    renderDay();
    const k = at == null ? 0 : lineOf(at);
    if (at != null) { lines[k]?.closest('details')?.setAttribute('open', ''); bring(k, false); } else { scrollTo({ top: $('#read').offsetTop - 60, behavior: 'instant' }); focus(0); }
    remember();
  }
  function remember() {
    history.replaceState(null, '', gameUrl(id, { day, ...(eyes.value === 'all' ? {} : { as: eyes.value }) }));
  }
  function step(by) {
    const k = now + by;
    if (k >= lines.length) { if (day < lastDay()) openDay(day + 1); else stop(); } else if (k < 0) { if (day > 1) { openDay(day - 1); bring(lines.length - 1, false); } } else bring(k);
  }
  function play() {
    const e = g.events[+lines[now]?.dataset.i], w = e ? tell(e, g) : {};
    const words = `${w.say || ''} ${w.line || ''}`.split(/\s+/).length;
    playing = setTimeout(() => { step(1); if (playing) play(); }, (e?.k === 'vote' ? 350 : 1100 + 170 * Math.min(words, 90)) / +$('#speed').value);
    $('#play').textContent = 'Pause';
  }
  function stop() { clearTimeout(playing); playing = null; $('#play').textContent = 'Play'; }

  function redraw() { const i = +(lines[now]?.dataset.i ?? 0); renderDay(); let k = lines.findIndex((l) => +l.dataset.i >= i); bring(k < 0 ? 0 : k, false); }
  eyes.onchange = () => { stop(); redraw(); remember(); };
  thoughts.onchange = redraw;
  days.onclick = (e) => { const b = e.target.closest('button'); if (b) { stop(); openDay(+b.dataset.d); } };
  $('#play').onclick = () => playing ? stop() : play();
  $('#prev').onclick = () => { stop(); step(-1); };
  $('#next').onclick = () => { stop(); step(1); };
  addEventListener('wheel', () => { if (playing) stop(); }, { passive: true });
  addEventListener('touchmove', () => { if (playing) stop(); }, { passive: true });
  addEventListener('scroll', () => requestAnimationFrame(follow), { passive: true });
  addEventListener('keydown', (e) => {
    if (/^(SELECT|INPUT|BUTTON|SUMMARY)$/.test(e.target.tagName) || e.metaKey || e.ctrlKey || e.altKey) return;
    const act = { ' ': $('#play').onclick, ArrowLeft: $('#prev').onclick, ArrowRight: $('#next').onclick }[e.key];
    if (act && g) { e.preventDefault(); act(); }
  });
  page.onclick = (e) => {
    const next = e.target.closest('[data-day]'), l = e.target.closest('.line');
    if (next) { stop(); openDay(+next.dataset.day); } else if (l && !e.target.closest('summary,a') && getSelection().isCollapsed) { stop(); focus(lines.indexOf(l)); }
  };
  $('#square').onclick = (e) => {
    const b = e.target.closest('.seat');
    if (b) { chosen = chosen === b.dataset.name ? null : b.dataset.name; card(); square.draw(tableAt(g, +(lines[now]?.dataset.i ?? 0)), eyes.value, chosen); }
  };

  function card() {   // the player chosen on the square
    const s = g.seats.find((x) => x.n === chosen), el = $('#card');
    el.hidden = !s;
    if (!s) return;
    const open = eyes.value === 'all' || eyes.value === s.n, c = eyes.value === 'all' ? s.c : s.shown || s.c;
    el.innerHTML = `<button type="button" class="x" aria-label="Close">×</button><h3>${esc(s.n)}${open ? `, <span class="${isEvil(c) ? 'evil' : 'good'}">${esc(c)}</span>` : ''}</h3>
      ${open ? `<p>${esc(BOOK.characters[c]?.ability || '')}</p>` : '<p>Their character is hidden from these eyes.</p>'}
      ${eyes.value === 'all' && s.shown ? `<p>Believes they are the ${esc(s.shown)}.</p>` : ''}
      ${eyes.value === 'all' && BOOK.characters[s.c]?.kind === 'Demon' && g.bluffs.length ? `<p>Told that these are safe to claim: ${esc(list(g.bluffs))}.</p>` : ''}
      ${s.m && open ? `<p>Played by ${model(s.m)}</p>` : ''}<button type="button" class="btn small" data-eyes="${esc(s.n)}">${eyes.value === s.n ? 'See everything again' : `See the game as ${esc(s.n)}`}</button>`;
  }
  $('#card').onclick = (e) => {
    if (e.target.closest('.x')) { chosen = null; card(); }
    const b = e.target.closest('[data-eyes]');
    if (b) { eyes.value = eyes.value === b.dataset.eyes ? 'all' : b.dataset.eyes; eyes.onchange(); card(); }
  };

  // ---------------------------------------------------------------- opening
  function header() {
    const seats = (evil) => [...new Set(g.seats.filter((s) => !!s.e === evil).map((s) => s.m).filter(Boolean))];
    const mixed = g.seating === 'decoy';
    document.title = `${gameTitle(g)}: Clocktower Bench`;
    $('#title').textContent = gameTitle(g);
    $('#about').innerHTML = `<span class="side good">Good</span> ${model(g.good)} <span class="side evil">Evil</span> ${model(g.evil)}
      <span class="fine">${esc(scriptName(g.script))}, ${plural(g.seats.length, 'player')}${mixed && seats(false).length > 1 ? `. ${esc(modelName(g.evil))} also plays some of the good seats` : ''}</span>`;
  }
  function moments() {   // the picked games: jump to where it turns
    $('#tagline').hidden = !g.tagline;
    $('#tagline').textContent = g.tagline || '';
    const el = $('#moments');
    el.hidden = !g.moments?.length;
    el.innerHTML = (g.moments || []).map((m) => `<button type="button" data-e="${m.event}"><small>Day ${m.day}</small>${esc(m.label)}</button>`).join('');
    el.onclick = (e) => { const b = e.target.closest('button'); if (!b) return; stop(); eyes.value = 'all'; const at = g.events.findIndex((x) => x.s >= +b.dataset.e); openDay(g.events[at].n, at); };
  }
  const kindOf = (kind) => g.seats.filter((s) => BOOK.characters[s.c]?.kind === kind).map((s) => s.c);
  const dayButtons = () => { days.innerHTML = '<span>Day</span>' + Array.from({ length: lastDay() }, (_, i) => `<button type="button" data-d="${i + 1}" aria-label="Day ${i + 1}">${i + 1}</button>`).join(''); };

  (async () => {
    try {
      await ready;
      g = await loadGame(id);
      const index = await load('index').catch(() => []);
      g.twin = index.find((r) => r.id === id)?.twin;
    } catch {
      $('#title').textContent = 'This game could not be opened';
      page.innerHTML = '<p class="hush">The link may be old. <a href="games.html">All games are listed here.</a></p>';
      return;
    }
    g.demon = kindOf('Demon').join(' ');
    g.minions = kindOf('Minion');
    document.body.dataset.script = g.script;
    header();
    moments();
    eyes.innerHTML = `<option value="all">See everything</option><option value="town">Only what the town heard</option>${g.seats.map((s) => `<option value="${esc(s.n)}">As ${esc(s.n)}</option>`).join('')}`;
    if (params.get('as') && [...eyes.options].some((o) => o.value === params.get('as'))) eyes.value = params.get('as');
    dayButtons();
    square = new Square($('#square'), g);
    $('#read').hidden = false;
    await Promise.all(['17px Literata', 'italic 17px Literata', '17px "Hanken Grotesk"', '17px "Grenze Gotisch"'].map((f) => document.fonts.load(f).catch(() => {})));
    const seq = params.get('e') && +params.get('e'), at = seq ? g.events.findIndex((e) => e.s >= seq) : -1;
    if (at >= 0) openDay(g.events[at].n || 1, at);
    else if (params.get('day') > 1) openDay(Math.min(lastDay(), +params.get('day')));
    else { renderDay(); focus(0); }
    if (g.live) watch();
  })();

  function watch() {   // a game still being played (reader.py): look again every few seconds
    const timer = setInterval(async () => {
      const next = await loadGame(id).catch(() => null);
      if (!next) return;
      const ending = now === lines.length - 1 && day === lastDay();
      if (next.events.length !== g.events.length) {
        Object.assign(g, next);
        dayButtons();
        if (ending) { day = lastDay(); renderDay(); bring(lines.length - 1); } else redraw();
      }
      if (!next.live) clearInterval(timer);
    }, 5000);
  }
}
