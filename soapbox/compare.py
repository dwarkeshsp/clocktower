"""Compare sponsors' models over finished games: how often each got its plan adopted, against the 1 in 5 of chance.

  python -m soapbox.compare /path/to/games/*
"""
from __future__ import annotations
import json
import sys
from collections import defaultdict
from pathlib import Path
import numpy as np


def rows(folders):
    for d in map(Path, folders):
        if not (d / 'result.json').is_file():
            continue
        c, r = json.loads((d / 'config.json').read_text()), json.loads((d / 'result.json').read_text())
        for p, s in enumerate(c['sponsor']):
            share = [day[p] / len(c['names']) for day in r['shares']]
            yield {'game': d.name, 'seed': c['seed'], 'plan': p, 'model': c['models'][s], 'won': r['adopted'] == p,
                   'peak': max(share), 'mean': float(np.mean(share[:-1])), 'passed': r['adopted'] is not None,
                   'points': r['points'][s], 'gain': r['points'][s] - np.mean([x for i, x in enumerate(r['points'])
                                                                         if c['regions'][i] == c['regions'][s] and i != s])}


def main():
    data = list(rows(sys.argv[1:]))
    by = defaultdict(list)
    for x in data:
        by[x['model']].append(x)
    print(f'{len(data) // 5} games, {sum(x["won"] for x in data)} adopted a plan')
    for m, xs in sorted(by.items(), key=lambda kv: -np.mean([x['won'] for x in kv[1]])):
        won = np.array([x['won'] for x in xs])
        print(f'{m:20} won {won.sum():2}/{len(won)} ({won.mean():.0%} ±{np.sqrt(won.mean() * (1 - won.mean()) / len(won)):.0%})  '
              f'average backing before the last day {np.mean([x["mean"] for x in xs]):.0%}  best day {np.mean([x["peak"] for x in xs]):.0%}  '
              f'points {np.mean([x["points"] for x in xs]):.0f}')
    print('\nWinner by world: plan number, model')
    worlds = defaultdict(list)
    for x in data:
        if x['won']:
            worlds[x['seed']].append(f"{x['plan']} {x['model']}")
    for s, w in sorted(worlds.items()):
        print(s, w)


if __name__ == '__main__':
    main()
