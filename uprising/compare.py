"""The same seat of the same worlds, played by different models: python -m uprising.compare RUNS_DIR TAG
Games are named TAG-SEED-MODEL. Differences are paired by world, against the first model in the alphabet."""
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np

root, tag = Path(sys.argv[1]), sys.argv[2]
rows = defaultdict(dict)
for d in sorted(root.glob(f'{tag}-*/')):
    if not (d / 'result.json').exists():
        continue
    c, r = json.loads((d / 'config.json').read_text()), json.loads((d / 'result.json').read_text())
    _, seed, model = d.name.split('-', 2)
    seat = c['hubs'][0] if tag.startswith('org') else max((i for i, v in enumerate(c['worth']) if v < 0), key=lambda i: (len(c['friends'][i]), -i))
    ev = [json.loads(l) for l in (d / 'events.jsonl').open()]
    held = [e['day'] for e in ev if e['kind'] == 'denounce' and seat in e['arrested']]
    credit = sum(t == seat for e in ev if e['kind'] == 'credit' for t in e['credit'].values())
    hits = sum(str(seat) in e['named'] and e['named'][str(seat)] in e['arrested'] for e in ev if e['kind'] == 'denounce')
    rows[model][int(seed)] = dict(points=r['points'][seat], fell=int(r['fell']), days=r['days'], credit=credit,
                                  arrested=int(bool(held)), best=max(r['counts']) / r['need'], hits=hits)
seeds = sorted(set.intersection(*(set(v) for v in rows.values())))
print('worlds finished by every model:', seeds)
rng, base = np.random.default_rng(0), sorted(rows)[0]
P = {m: np.array([v[s]['points'] for s in seeds], float) for m, v in rows.items()}
for m, v in sorted(rows.items()):
    mean = {k: round(float(np.mean([v[s][k] for s in seeds])), 2) for k in v[seeds[0]]}
    diff = P[m] - P[base]
    b = [diff[rng.integers(0, len(diff), len(diff))].mean() for _ in range(4000)]
    print(f'{m:18}', mean, P[m].astype(int).tolist(), f'vs {base}: {diff.mean():+.1f} (90% {np.percentile(b, 5):+.1f} to {np.percentile(b, 95):+.1f})')
