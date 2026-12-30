"""Compare the guest models of uprising.unrest: same seats of the same cities, taken by turns.

  python -m uprising.guests RUNS_DIR 'top*'
"""
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
import numpy as np


def rows(run):
    c, r = json.loads((run / 'config.json').read_text()), json.loads((run / 'result.json').read_text())
    ev = [json.loads(l) for l in (run / 'events.jsonl').open()]
    risen, sold, forged, held, out, wrote, credit = Counter(), Counter(), Counter(), set(), set(), defaultdict(set), Counter()
    for e in ev:
        if e['kind'] == 'rise':
            risen.update(e['rose'])
        elif e['kind'] == 'denounce':
            held |= set(e['arrested'])
            sold.update(int(i) for i, t in e['named'].items() if t in e['arrested'])
        elif e['kind'] == 'forge':
            forged.update(int(i) for i in e['made'])
        elif e['kind'] == 'cast_out' and e['gone'] is not None:
            out.add(e['gone'])
        elif e['kind'] == 'message':
            wrote[e['sender']] |= set(e['to'])
        elif e['kind'] == 'credit':
            credit.update(e['credit'].values())
    for i, m in c['guests'].items():
        i = int(i)
        yield {'city': c['seed'], 'seat': i, 'model': m, 'points': r['points'][i], 'fell': r['fell'], 'informer': i in sold, 'sold': sold[i], 'forged': forged[i],
               'days risen': risen[i], 'arrested': i in held, 'cast out': i in out, 'wrote to': len(wrote[i]), 'credit': credit[i]}


def main():
    data = [x for run in sorted(Path(sys.argv[1]).glob(sys.argv[2])) if (run / 'result.json').exists() for x in rows(run)]
    models, cities = sorted({x['model'] for x in data}), sorted({x['city'] for x in data})
    keys = [k for k in data[0] if k not in ('city', 'seat', 'model')]
    print(f'{len(data)} seats, cities {cities}')
    for m in models:
        mine = [x for x in data if x['model'] == m]
        print(f'{m:18} n={len(mine):3}', ' '.join(f'{k} {np.mean([x[k] for x in mine]):.2f}' for k in keys))
    rng, by = np.random.default_rng(0), {(c, m): [x['points'] for x in data if x['city'] == c and x['model'] == m] for c in cities for m in models}
    for a in range(len(models)):
        for b in range(a + 1, len(models)):
            d = np.array([np.mean(by[c, models[a]]) - np.mean(by[c, models[b]]) for c in cities])
            boot = rng.choice(d, (4000, len(d))).mean(1)
            print(f'{models[a]} minus {models[b]}: {d.mean():+.1f} points (90% {np.quantile(boot, .05):+.1f} to {np.quantile(boot, .95):+.1f}), by city {np.round(d).astype(int).tolist()}')


if __name__ == '__main__':
    main()
