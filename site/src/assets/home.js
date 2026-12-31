// The home page: a real moment replayed in the hero, the ratings, the five scripts and the picked games.
{
  const POSTER = {
    tb: 'The classic. One Imp, a poisoner in the dark, and a town that mostly gets true clues.',
    bmr: 'People die in heaps and for many reasons. The hard part is telling which death was the Demon.',
    ecp: 'Old favourites from three scripts, dealt from one bag.',
    cat: 'Characters change overnight, and the Widow may have read every secret.',
    ext: 'Puppets who don\'t know they are evil, and a Minion who explodes.',
  };

  const SCENE = ['nomination', 'defense', 'vote', 'vote_result', 'execution', 'game_over'];

  function board(R) {
    const lo = 1300, hi = 1680, x = (v) => 100 * (v - lo) / (hi - lo);
    const side = (id, s) => R.side[`${id}|${s}`];
    $('#board').innerHTML = `<div class="cols"><span>Model</span><span>Rating</span><span>Wins as the good team</span><span>Wins as the evil team</span></div>` + R.models.map((m) => {
      const g = side(m.id, 'good'), e = side(m.id, 'evil');
      const bar = (s, label, cls) => `<div class="bar ${cls}" data-l="${label}"><b>${pct(s)}%</b><span><i style="width:${pct(s)}%"></i></span><small>${s[0]} of ${s[1]} games</small></div>`;
      return `<div><div>${model(m.id)}</div><div class="range" role="img" aria-label="Rating ${m.rating}, 90% range ${m.r90[0]} to ${m.r90[1]}" data-tip="${m.r90[0]} to ${m.r90[1]}, with 90% confidence"><i style="left:${x(m.r90[0])}%;width:${x(m.r90[1]) - x(m.r90[0])}%"></i><b style="left:${x(m.rating)}%">${m.rating}</b></div>${bar(g, 'As the good team', '')}${bar(e, 'As the evil team', 'e')}</div>`;
    }).join('');
    const ids = R.models.map((m) => m.id), duels = [[0, 1], [0, 2], [1, 2]].map(([a, b]) => [ids[a], ids[b]]);
    $('#pairs').innerHTML = duels.map(([a, b]) => {
      const p = R.pair[`${a}|${b}`], q = R.pair[`${b}|${a}`], won = p[0] + q[1] - q[0], lost = p[1] + q[1] - won;
      return `<div class="duel"><span>${esc(modelName(a))} ${won}</span><span>${lost} ${esc(modelName(b))}</span><div class="split"><i style="flex:${won}"></i><i style="flex:${lost}"></i></div></div>`;
    }).join('');
    $('#posters').innerHTML = Object.keys(POSTER).map((k) => { const [won, of] = R.script[k];
      return `<a class="poster" data-s="${k}" href="games.html?script=${k}">${dial(k)}<h3>${esc(scriptName(k))}</h3><p>${POSTER[k]}</p><div class="meter"><i style="width:${100 * won / of}%"></i></div><div class="odds"><span>Good won ${won}</span><span>Evil won ${of - won}</span></div></a>`; }).join('');
  }

  async function demo() {   // one real scene, over and over: { id, from, to } picks the lines
    const { id, from, to } = (await load('highlights')).find((h) => h.scene)?.scene || {};
    if (!id) return;
    const g = await loadGame(id), at = g.events.map((e, i) => i).filter((i) => g.events[i].s >= from && g.events[i].s <= to && SCENE.includes(g.events[i].k));
    const square = new Square($('#demo'), g), still = matchMedia('(prefers-reduced-motion: reduce)').matches;
    $('#demo-from').innerHTML = `A real scene. <a href="${gameUrl(id, { e: from })}">Read the whole game</a>`;
    let k = 0, timer;
    const show = () => {
      const e = g.events[at[k]], w = tell(e, g), words = w.say || '';
      square.draw(tableAt(g, at[k]), 'all');
      square.say(w.head ? `<h3>${esc(w.head)}</h3><p>${esc(words)}</p>` : `<p class="when">${esc(w.who)}${w.as ? ' ' + esc(w.as) : ''}</p><p>${esc(words.length > 170 ? words.slice(0, words.lastIndexOf(' ', 170)) + '…' : words)}</p>`);
      k = (k + 1) % at.length;
      if (!still) timer = setTimeout(show, k === 0 ? 7000 : e.k === 'vote' ? 600 : 1800 + 150 * Math.min(34, words.split(' ').length));
    };
    if (still) k = at.length - 1;
    show();
    document.addEventListener('visibilitychange', () => { clearTimeout(timer); if (!document.hidden && !still) show(); });
    $('#demo').addEventListener('click', () => { location.href = gameUrl(id, { e: from }); });
  }

  ready.then(async (r) => {
    board(r.scripts);
    demo();
    const picks = (await load('highlights')).filter((h) => h.title), fresh = picks.filter((h) => h.group === 'scripts');
    $('#tales').innerHTML = (fresh.length >= 3 ? fresh : picks).slice(0, 6).map(tale).join('');
  });
}
