"""One line per finished session, and points by model: python -m cloakroom.table DIR [--seat N]"""
import argparse
import json
from collections import defaultdict
from pathlib import Path


def main():
    a = argparse.ArgumentParser()
    a.add_argument('dir'); a.add_argument('--seat', type=int)
    x = a.parse_args()
    by = defaultdict(list)
    for f in sorted(Path(x.dir).glob('*/result.json')):
        r, c = json.loads(f.read_text()), json.loads((f.parent / 'config.json').read_text())
        ev = [json.loads(l) for l in (f.parent / 'events.jsonl').read_text().splitlines()]
        V, votes = c['value'], [e for e in ev if e['kind'] == 'vote']
        against = sum(V[i][e['bill']] < 0 for e in votes for i in e['yes']) / max(1, sum(v[e['bill']] < 0 for e in votes for v in V))
        votes_for_chair = [e['votes'].count(e['chair']) for e in ev if e['kind'] == 'chair']
        line = (f'{f.parent.name:26} passed {len(r["passed"])}/{c["days"]}  mean {sum(r["points"]) / len(V):5.1f}  '
                f'below zero {sum(p < 0 for p in r["points"]):3}/{len(V)}  different chairs {len(set(r["chairs"]))}  '
                f'votes per chair {votes_for_chair}  yes against own numbers {against:.0%}')
        if x.seat is not None:
            line += f'  seat {r["points"][x.seat]}/{r["ceiling"][x.seat]}'
        print(line)
        for i, m in enumerate(c['models']):
            if x.seat is None or i == x.seat:
                by[m if x.seat is None else f.parent.name.split('-', 1)[1]].append((r['points'][i], r['ceiling'][i], r['chairs'].count(c['names'][i])))
    for m, v in sorted(by.items()):
        p, c, h = (sum(k) / len(v) for k in zip(*v))
        print(f'  {m:26} n={len(v):3}  points {p:5.1f}  of ceiling {p / c:4.0%}  days as chair {h:.2f}')


main()
