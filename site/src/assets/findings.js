// The findings page's three charts, drawn from the counts in data/results.json.
ready.then(({ scripts: R }) => {
  // Two shares per model on one 0 to 100% line: [label, count, class] twice.
  const gap = (id, a, b) => `<div><div>${model(id)}</div><div class="gap" style="--a:${pct(a[1])};--b:${pct(b[1])}">${[a, b].map(([label, n, cls], i) =>
    `<b class="${cls}" style="left:${pct(n)}%" tabindex="0" data-tip="${esc(modelName(id))}, ${label}: ${n[0]} of ${n[1]}">${pct(n)}%</b>`).join('')}</div></div>`;
  const key = (a, b) => `<p class="key"><span><i style="background:var(--${a[1]})"></i>${a[0]}</span><span><i style="background:var(--${b[1]})"></i>${b[0]}</span></p>`;
  $('#sides').innerHTML = key(['As the evil team', 'evil'], ['As the good team', 'good']) + R.models.map(({ id }) =>
    gap(id, ['games won as evil', R.side[`${id}|evil`], 'evil'], ['games won as good', R.side[`${id}|good`], 'good'])).join('');
  $('#votes').innerHTML = key(['For innocent players', 'good'], ['For guilty players', 'evil']) + R.models.map(({ id }) =>
    gap(id, ['yes votes on innocent players', R.votes[id].innocent, 'good'], ['yes votes on guilty players', R.votes[id].guilty, 'evil'])).join('');

  function aim() {   // days 1 to 6: later days have too few executions to mean much
    const el = $('#aim'), w = el.clientWidth, h = 300, L = 44, right = 96, T = 16, B = 34, days = [1, 2, 3, 4, 5, 6];
    const x = (d) => L + 16 + (w - L - right - 16) * (d - 1) / 5, y = (v) => T + (h - T - B) * (80 - v) / 80;
    const rows = days.map((d) => { const [hit, all, chance] = R.executions[d]; return [d, 100 * hit / all, 100 * chance / all, hit, all]; });
    const path = (k) => 'M' + rows.map((r) => `${x(r[0])} ${y(r[k])}`).join('L'), end = rows.at(-1);
    el.innerHTML = `<svg viewBox="0 0 ${w} ${h}" height="${h}" role="img" aria-label="${rows.map((r) => `Day ${r[0]}: ${Math.round(r[1])}% hit evil, ${Math.round(r[2])}% by chance`).join('. ')}">
      ${[0, 20, 40, 60, 80].map((v) => `<path class="grid" d="M${L} ${y(v)}H${w - right}"/><text x="0" y="${y(v) + 5}">${v}%</text>`).join('')}
      ${days.map((d) => `<text text-anchor="middle" x="${x(d)}" y="${h - 8}">${w < 480 ? d : `Day ${d}`}</text>`).join('')}
      <path class="trend" d="${path(2)}"/><path class="solid" d="${path(1)}"/>
      ${rows.map((r) => `<g tabindex="0" data-tip="Day ${r[0]}: ${r[3]} of ${r[4]} executions hit evil. Picking a living player at random would hit ${Math.round(r[2])}%."><rect x="${x(r[0]) - 20}" y="${T}" width="40" height="${h - T - B}" fill="transparent"/><circle cx="${x(r[0])}" cy="${y(r[1])}" r="6" fill="var(--ink)" stroke="var(--paper)" stroke-width="2"/></g>`).join('')}
      <text class="name" x="${x(6) + 14}" y="${y(end[1]) + 5}">The town</text><text x="${x(6) + 14}" y="${y(end[2]) + 5}">By chance</text></svg>`;
  }
  new ResizeObserver(aim).observe($('#aim'));
});
