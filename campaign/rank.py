"""Rank leaders' models by support: the average share of the assembly backing them on days 1 to 5, before the final vote.

  python -m campaign.rank /path/to/games/*      games must rotate the same models through the same seats

Wins are too noisy to rank on: a late rush decides them, and only one leader in a game can win. Support is measured
against the average of all models that played the same seat of the same world, so a lucky seat helps nobody. The error
is one standard error, from how much games differ after models and seats are accounted for."""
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
        for k, s in enumerate(c['sponsor']):
            yield {'seat': (c['seed'], json.dumps(c.get('love')), k), 'model': c['models'][s], 'won': r['adopted'] == k,
                   'support': 100 * float(np.mean([day[k] for day in r['shares'][:-1]])) / len(c['names'])}


def rank(data):
    """{model: (support above the seat's average, standard error, wins, games)}, best first"""
    seats, models = defaultdict(list), defaultdict(list)
    for x in data:
        seats[x['seat']].append(x['support'])
    for x in data:
        models[x['model']].append((x['support'] - np.mean(seats[x['seat']]), x['won']))
    mean = {m: float(np.mean([a for a, _ in v])) for m, v in models.items()}
    left = sum((a - mean[m]) ** 2 for m, v in models.items() for a, _ in v)
    spread = left / max(len(data) - len(seats) - len(models) + 1, 1)
    return {m: (mean[m], float(np.sqrt(spread / len(models[m]))), sum(w for _, w in models[m]), len(models[m]))
            for m in sorted(mean, key=lambda m: -mean[m])}


def main():
    data = list(rows(sys.argv[1:]))
    print(f'{sum(x["won"] for x in data)} plans adopted')
    for m, (a, e, w, n) in rank(data).items():
        print(f'{m:20} support {a:+5.1f} ±{e:.1f}   won {w}/{n}')


if __name__ == '__main__':
    main()
