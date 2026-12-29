"""How much is the model, the city or luck: python -m uprising.luck RUNS_DIR TAG,TAG,... [MODEL,MODEL,...]
Each tag is one full pass over the same cities, named TAG-SEED-MODEL. The seat is the first hub."""
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np

root, tags = Path(sys.argv[1]), sys.argv[2].split(',')
only = sys.argv[3].split(',') if len(sys.argv) > 3 else None
cell = defaultdict(list)
for tag in tags:
    for f in sorted(root.glob(f'{tag}-*/result.json')):
        _, seed, model = f.parent.name.split('-', 2)
        if only and model not in only:
            continue
        c, r = json.loads((f.parent / 'config.json').read_text()), json.loads(f.read_text())
        cell[model, int(seed)].append((r['points'][c['hubs'][0]], r['fell'], max(r['counts']) / r['need']))
models, seeds = sorted({m for m, _ in cell}), sorted({s for _, s in cell})
seeds = [s for s in seeds if all(cell[m, s] for m in models)]
print('cities', seeds)
for k, name in enumerate(('points', 'fell', 'largest rising / needed')):
    print(f'\n{name}')
    mean = {m: np.array([np.mean([g[k] for g in cell[m, s]]) for s in seeds]) for m in models}
    within = np.mean([np.var([g[k] for g in cell[m, s]], ddof=1) for m in models for s in seeds if len(cell[m, s]) > 1])
    rng = np.random.default_rng(0)
    for m in models:
        print(f'  {m:18} {mean[m].mean():6.2f}  games {sum(len(cell[m, s]) for s in seeds):3}  ',
              ' '.join(f'{s}:' + '/'.join(f'{g[k]:.2f}' if k == 2 else str(int(g[k])) for g in cell[m, s]) for s in seeds))
    for i, a in enumerate(models):
        for b in models[i + 1:]:
            d = []                                     # resample cities, then games within each city
            for _ in range(4000):
                pick = rng.choice(seeds, len(seeds))
                d.append(np.mean([np.mean([cell[a, s][j][k] for j in rng.integers(0, len(cell[a, s]), len(cell[a, s]))])
                                  - np.mean([cell[b, s][j][k] for j in rng.integers(0, len(cell[b, s]), len(cell[b, s]))]) for s in pick]))
            print(f'  {a} minus {b}: {(mean[a] - mean[b]).mean():+.2f} (90% {np.percentile(d, 5):+.2f} to {np.percentile(d, 95):+.2f})')
    print(f'  spread between replays of one city and model (sd): {np.sqrt(within):.2f}')
