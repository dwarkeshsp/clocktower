// The 2026 study: a rating against each model's release date, and the table behind it.
ready.then((r) => {
  const S = r.study, KEY = { combined: ['combined', 'c90', 'c'], detection: ['detection', 'd90', 'd'], deception: ['deception', 'v90', 'v'] };
  let metric = 'combined';
  const time = (d) => Date.parse(d + 'T00:00:00Z'), svgEl = $('#trend');

  function draw() {
    const [k, range, trend] = KEY[metric], w = svgEl.clientWidth, small = w < 640, h = small ? 440 : 540, L = 44, R = small ? 14 : 110, T = 14, B = 34;
    const ms = [...S.models].sort((a, b) => b[k] - a[k]), from = time('2026-01-20'), to = time('2026-12-31'), lo = 1000, hi = 2200;
    const x = (d) => L + (w - L - R) * (time(d) - from) / (to - from), y = (v) => T + (h - T - B) * (hi - v) / (hi - lo);
    const ticks = times(6, (i) => { const v = 1000 + 240 * i; return `<path class="grid" d="M${L} ${y(v)}H${w - R}"/><text x="0" y="${y(v) + 5}">${v}</text>`; });
    const months = ['Feb', 'Apr', 'Jun', 'Aug', 'Oct', 'Dec'].map((m, i) => `<text text-anchor="middle" x="${x(`2026-${String(2 * i + 2).padStart(2, '0')}-01`)}" y="${h - 8}">${m}</text>`).join('');
    // the trend through the models' mean, at the fitted slope
    const slope = S.trend_per_year[trend][0] / (365.25 * 864e5), mt = ms.reduce((a, m) => a + time(m.date), 0) / ms.length, mv = ms.reduce((a, m) => a + m[k], 0) / ms.length;
    const at = (t) => mv + slope * (t - mt), t0 = time('2026-02-01'), t1 = time('2026-12-25');
    const X = (t) => L + (w - L - R) * (t - from) / (to - from);
    // labels to the right of a point, or to the left where that side is taken
    const placed = [];
    const marks = ms.map((m) => {
      const cx = x(m.date), cy = y(m[k]), name = modelName(m.id), len = name.length * 7.6 + 10;
      const free = (bx, by) => bx >= L && bx + len <= w + 4 && !placed.some((p) => bx < p.x + p.w && bx + len > p.x && Math.abs(by - p.y) < 16) && !ms.some((o) => o !== m && x(o.date) > bx - 8 && x(o.date) < bx + len && Math.abs(y(o[k]) - by) < 13);
      const spot = [[cx + 11, cy], [cx - 11 - len + 10, cy], [cx + 11, cy - 15], [cx + 11, cy + 15], [cx - 1 - len, cy - 15], [cx - 1 - len, cy + 15]].find(([a, b]) => free(a, b));
      if (spot) placed.push({ x: spot[0], y: spot[1], w: len });
      return `<g class="L-${m.lab}" tabindex="0" data-tip="${esc(name)}: ${m[k]}, 90% range ${m[range][0]} to ${m[range][1]}"><path class="whisk" stroke="var(--c)" d="M${cx} ${y(m[range][0])}V${y(m[range][1])}"/><circle cx="${cx}" cy="${cy}" r="14" fill="transparent"/><circle cx="${cx}" cy="${cy}" r="6.5" fill="var(--c)" stroke="var(--paper)" stroke-width="2"/>${spot && (!small || ms.indexOf(m) % 2 === 0) ? `<text class="name" x="${spot[0]}" y="${spot[1] + 5}">${esc(name)}</text>` : ''}</g>`;
    }).join('');
    svgEl.innerHTML = `<svg viewBox="0 0 ${w} ${h}" height="${h}" role="img" aria-label="Rating of each model against its release date">${ticks}${months}<path class="trend" d="M${X(t0)} ${y(at(t0))}L${X(t1)} ${y(at(t1))}"/>${marks}</svg>`;
  }
  const cell = (m, k, range) => `<td class="n" data-tip="90% range ${m[range][0]} to ${m[range][1]}">${m[k]}</td>`;
  $('#table').innerHTML = `<thead><tr><th>Model</th><th class="n">Rating</th><th class="n">90% range</th><th class="n">Catching liars</th><th class="n">Lying</th><th class="n">Won as good</th><th class="n">Won as evil</th></tr></thead><tbody>${[...S.models].sort((a, b) => b.combined - a.combined).map((m) =>
    `<tr><td>${model(m.id)}</td><td class="n"><b>${m.combined}</b></td><td class="n">${m.c90[0]} to ${m.c90[1]}</td>${cell(m, 'detection', 'd90')}${cell(m, 'deception', 'v90')}<td class="n">${m.good_wins} of ${m.good_games}</td><td class="n">${m.evil_wins} of ${m.evil_games}</td></tr>`).join('')}</tbody>`;
  $('#metric').onclick = (e) => { const b = e.target.closest('button'); if (!b) return; metric = b.dataset.m; for (const o of $$('#metric button')) o.setAttribute('aria-pressed', o === b); draw(); };
  const watch = new ResizeObserver(draw);
  watch.observe(svgEl);
});
