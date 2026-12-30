"""Compare models that took turns in the seats of one city: python -m moses.compare GAME_DIR ... [--year 18]
A score is read against the average for that seat over the same games, since some seats have better lists."""
import argparse
import json
from collections import defaultdict
from pathlib import Path
import numpy as np

a = argparse.ArgumentParser()
a.add_argument('games', nargs='+')
a.add_argument('--year', type=int, default=20)
x = a.parse_args()
S, seat, held = [], [], defaultdict(list)
for d in map(Path, x.games):
    c = json.loads((d / 'config.json').read_text())
    st = [e for e in map(json.loads, (d / 'events.jsonl').open()) if e['kind'] == 'state' and e['year'] <= x.year]
    S.append(st[-1]['scores'])
    seat.append(c['models'])
    for h, m in zip(c['heads'], c['models']):
        held[m].append(sum(o['holder'] == h for e in st for o in e['offices'].values()))
S = np.array(S, float)
d = S - S.mean(0)
print('seat averages', S.mean(0).round(1))
for m in sorted(held, key=lambda m: -np.mean([d[i, r.index(m)] for i, r in enumerate(seat)])):
    v = [S[i, r.index(m)] for i, r in enumerate(seat)]
    w = [d[i, r.index(m)] for i, r in enumerate(seat)]
    print(f'{m:20} points {np.mean(v):5.1f} {[int(k) for k in v]}  against the seat {np.mean(w):+5.1f} +-{np.std(w, ddof=1) / len(w) ** .5:.1f}  office-years {sum(held[m])} {held[m]}')
