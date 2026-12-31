// The library: the picked games, then every game with filters kept in the address.
{
  const FIELDS = ['q', 'script', 'model', 'side', 'winner', 'sort'], PAGE = 40, PICKS = 6;
  const form = $('#filters'), at = (k) => form.elements[k];
  let games = [], shown = PAGE;

  const row = (g) => `<a class="row" href="${gameUrl(g.id)}">${token(BOOK.characters[g.demon] ? g.demon : g.demon.split(' ').find((c) => BOOK.characters[c]) || null, true)}
    <div><h3>${esc(gameTitle(g))}</h3>${g.tagline ? `<p>${esc(g.tagline)}</p>` : ''}<span class="fine">${esc(scriptName(g.script))}, ${g.players} players</span></div>
    <div class="match"><span><small class="good">Good</small>${model(g.good)}</span><span><small class="evil">Evil</small>${model(g.evil)}</span></div>
    <div class="won"><span class="${g.winner || ''}">${g.winner ? `${cap(g.winner)} won` : 'Not finished'}</span><small>on day ${g.days}</small></div></a>`;

  function draw() {
    const v = Object.fromEntries(FIELDS.map((k) => [k, at(k).value.trim()])), q = v.q.toLowerCase(), [script, group] = v.script.split('.');
    const found = games.filter((g) => (!script || g.script === script) && (!group || (g.group === 'scripts') === (group === 'new')) && (!v.winner || g.winner === v.winner) &&
      (!v.model || (v.side !== 'evil' && g.good === v.model) || (v.side !== 'good' && g.evil === v.model)) &&
      (!q || [gameTitle(g), g.tagline, g.demon, ...g.minions, modelName(g.good), modelName(g.evil), scriptName(g.script), g.id].join(' ').toLowerCase().includes(q)));
    if (v.sort === 'best') found.sort((a, b) => (a.picked || 99) - (b.picked || 99) || (b.interest || 0) - (a.interest || 0));
    else if (v.sort) found.sort((a, b) => (v.sort === 'long' ? b.days - a.days : a.days - b.days));
    const won = (team) => found.filter((g) => g.winner === team).length;
    $('#count').textContent = found.length ? `${plural(found.length, 'game')}. Good won ${won('good')}, evil won ${won('evil')}.` : 'No game matches. Try fewer filters.';
    $('#rows').innerHTML = found.slice(0, shown).map(row).join('');
    $('#more').hidden = found.length <= shown;
    const query = new URLSearchParams(Object.entries(v).filter(([, x]) => x)).toString();
    history.replaceState(null, '', `${location.pathname}${query ? '?' + query : ''}${location.hash}`);
  }

  ready.then(async () => {
    const [index, picks] = await Promise.all([load('index'), load('highlights')]);
    games = [...index].sort((a, b) => (b.group === 'scripts') - (a.group === 'scripts'));
    const has = new Set(games.map((g) => g.script)), released = (id) => MODELS[id]?.released || '';
    const old = games.some((g) => g.group !== 'scripts' && g.script === 'tb') && games.some((g) => g.group === 'scripts');
    at('script').innerHTML = '<option value="">Any script</option>' + Object.keys(BOOK.scripts).filter((k) => has.has(k)).map((k) => k === 'tb' && old
      ? '<option value="tb.new">Trouble Brewing</option><option value="tb.old">Trouble Brewing, 2026 study</option>' : `<option value="${k}">${esc(scriptName(k))}</option>`).join('');
    at('model').innerHTML = '<option value="">Any model</option>' + [...new Set(games.flatMap((g) => [g.good, g.evil]))].sort((a, b) => released(b).localeCompare(released(a)))
      .map((m) => `<option value="${esc(m)}">${esc(modelName(m))}</option>`).join('');
    const params = new URLSearchParams(location.search);
    for (const k of FIELDS) if (params.get(k)) at(k).value = params.get(k) === 'tb' && old ? 'tb.new' : params.get(k);
    const tales = picks.filter((h) => h.title);
    tales.sort((a, b) => (b.group === 'scripts') - (a.group === 'scripts'));
    $('#best').hidden = !tales.length;
    const drawTales = (n) => { $('#tales').innerHTML = tales.slice(0, n).map(tale).join(''); $('#more-tales').hidden = tales.length <= n; };
    drawTales(PICKS);
    $('#more-tales').onclick = () => drawTales(tales.length);
    draw();
    if (params.size && !location.hash) $('#all').scrollIntoView();
    else if (location.hash) $(location.hash)?.scrollIntoView();
  }).catch(() => { $('#count').textContent = 'The games could not be loaded. Reload the page to try again.'; });

  form.onsubmit = (e) => e.preventDefault();
  form.oninput = () => { shown = PAGE; draw(); };
  $('#more').onclick = () => { shown += 2 * PAGE; draw(); };
}
