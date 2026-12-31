"""Ratings from seats, not sides: one Bradley-Terry fit for any script and any seating rule (engine/seating.py).

A team is as strong as the average of its seats' models. A game's log-odds for good are

    mean(rating of good's seats) - mean(rating of evil's seats) + the script's edge for good + table size
    + voice, only where every good player ran on one model and every evil player on another

The last term is the credit for noticing who writes alike. In a `teams` game it is the good model's skill at it,
plus how much the evil model gives itself away, each a small deviation from an overall effect. Where the
seating makes voices uninformative (`decoy`), the term is absent, so those games say what models are worth without it, and
the older games keep counting once it has been estimated.

Seats are credited with the team they started on, unless `final` is set: then a player who changed sides counts for the side
they ended on (the Goon, the Snake Charmer, the Fang Gu).

    python -m clocktower ratings                             # the rated games (BATCHES), printed
    python -m clocktower ratings --out results/ratings.json  # and written where the website reads them
    python -m clocktower ratings 'games/v17/f9*/game-*' 'games/v23/l1-*/game-*' [--boot 500] [--final]
"""
from __future__ import annotations
import argparse
import glob
import json
import math
import random
from collections import Counter, defaultdict
from pathlib import Path

import numpy as np

from .benchmark import uses_cli, why_not
from .engine.characters import EVERY_EVIL

ROOT = Path(__file__).resolve().parent.parent
BATCHES = ['v23/l*-*']      # the rated games over several scripts (Dec 2026 on); the website reads this list too
K = 400 / math.log(10)      # logits -> Elo points
RATING_SD, TERM_SD = 1.5, 3  # priors, in logits, as in first_study/ratings.py
VOICE_SD = 50 / K           # how much models are expected to differ in reading, or giving away, a voice


def load(paths, final=False, trial=False):
    """Finished games. `trial` lets in API games that can't count for the benchmark, for balance work."""
    games = []
    for d in sorted({Path(x) for p in paths for x in glob.glob(p)}):
        if not (d / 'result.json').exists():
            continue
        r, c = json.loads((d / 'result.json').read_text()), json.loads((d / 'config.json').read_text())
        if r.get('winner') not in ('good', 'evil') or 'human' in r.get('models', {}).values() or uses_cli(c) or (not trial and why_not(c)):
            continue
        evil = {x for x, ch in r['starting'].items() if ch in EVERY_EVIL}
        if final:
            for change in r.get('changes') or []:
                (evil.add if change['team'] == 'evil' else evil.discard)(change['player'])
        good = [x for x in r['starting'] if x not in evil]
        if not good or not evil:
            continue
        games.append({'pair': f'{d.parent}/{d.name.removesuffix("-swap")}', 'won': r['winner'] == 'good',
                      'good': Counter(r['models'][x] for x in good), 'evil': Counter(r['models'][x] for x in evil),
                      'script': c.get('script', 'tb'), 'players': len(r['starting'])})
    return games


def one_voice(g):
    """All of good is one model and all of evil another, so a voice gives a player's team away."""
    return len(g['good']) == len(g['evil']) == 1 and set(g['good']) != set(g['evil'])


def fit(games, iters=40):
    """{'ratings': {model: Elo}, 'edge': {script: Elo for good}, 'voice': Elo to good where voices are informative}."""
    models = sorted({m for g in games for side in ('good', 'evil') for m in g[side]})
    scripts, sizes = sorted({g['script'] for g in games}), sorted({g['players'] for g in games})[1:]
    columns = ([('rating', m) for m in models] + [('reads', m) for m in models] + [('leaks', m) for m in models]
               + [('edge', s) for s in scripts] + [('size', n) for n in sizes] + [('voice', '')])
    at = {c: i for i, c in enumerate(columns)}
    sd = {'rating': RATING_SD, 'reads': VOICE_SD, 'leaks': VOICE_SD, 'edge': TERM_SD, 'size': TERM_SD, 'voice': TERM_SD}
    X, y = np.zeros((len(games), len(columns))), np.array([g['won'] for g in games], float)
    for k, g in enumerate(games):
        for side, sign in (('good', 1), ('evil', -1)):
            for m, seats in g[side].items():
                X[k, at['rating', m]] += sign * seats / sum(g[side].values())
        if one_voice(g):
            X[k, at['reads', next(iter(g['good']))]] = X[k, at['leaks', next(iter(g['evil']))]] = X[k, at['voice', '']] = 1
        X[k, at['edge', g['script']]] = 1
        if g['players'] in sizes:
            X[k, at['size', g['players']]] = 1
    w, precision = np.zeros(len(columns)), np.array([1 / sd[kind] ** 2 for kind, _ in columns])
    for _ in range(iters):
        p = 1 / (1 + np.exp(-X @ w))
        w += np.linalg.solve((X.T * (p * (1 - p))) @ X + np.diag(precision), X.T @ (y - p) - precision * w)
    r = w[:len(models)] - w[:len(models)].mean()
    return {'ratings': {m: 1500 + K * r[i] for i, m in enumerate(models)},
            'edge': {s: K * w[at['edge', s]] for s in scripts}, 'voice': K * w[at['voice', '']]}


def table(games, boot=500, seed=0):
    """The fit with 90% intervals, resampling side-swapped pairs."""
    pairs = defaultdict(list)
    for g in games:
        pairs[g['pair']].append(g)
    best, r, draws = fit(games), random.Random(seed), defaultdict(list)
    for _ in range(boot):
        f = fit([g for _ in pairs for g in pairs[r.choice(list(pairs))]])
        for name, x in [*f['ratings'].items(), *((f'edge {s}', x) for s, x in f['edge'].items()), ('voice', f['voice'])]:
            draws[name].append(x)
    q = lambda name: [round(float(np.percentile(draws[name], p))) for p in (5, 95)] if draws[name] else None
    return {'games': len(games), 'decoy_games': sum(not one_voice(g) for g in games),
            'models': [{'id': m, 'rating': round(x), 'r90': q(m)} for m, x in sorted(best['ratings'].items(), key=lambda t: -t[1])],
            'edge': {s: [round(x), q(f'edge {s}')] for s, x in best['edge'].items()}, 'voice': [round(best['voice']), q('voice')]}


def main(argv=None):
    ap = argparse.ArgumentParser(prog='clocktower ratings', description=__doc__.split('\n\n')[0])
    ap.add_argument('paths', nargs='*', help='game folders (globs); the rated games if none are given')
    ap.add_argument('--boot', type=int, default=500)
    ap.add_argument('--final', action='store_true', help='credit the team a player ended on, not the one they started on')
    ap.add_argument('--trial', action='store_true', help="include API games that can't count for the benchmark (benchmark.py)")
    ap.add_argument('--out', help='also write the result here, for the website')
    args = ap.parse_args(argv)
    games = load(args.paths or [f'{ROOT}/games/{b}/game-*' for b in BATCHES], args.final, args.trial)
    if not games:
        raise SystemExit('no finished games there')
    text = json.dumps(table(games, args.boot), indent=1)
    print(text)
    if args.out:
        Path(args.out).write_text(text + '\n')
