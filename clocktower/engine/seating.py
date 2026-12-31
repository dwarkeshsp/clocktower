"""Which model sits where: a draw of its own, seeded apart from the deal, so one deal can be replayed with
different seatings. Players are never told how models were seated.

    teams    one model is the good team and the other the evil team (the rated v16-v17 games)
    decoy    the evil team is one model, and some good players run on it too. The two models' groups have fixed
             sizes, and the evil team falls in either group in proportion to its size, so noticing who writes
             alike says nothing by itself about who is evil
    random   every seat is one of the two models, at random

Teams are the starting ones: a player who changes sides later keeps their seat's model.
"""
from __future__ import annotations
import random

RULES = ('teams', 'decoy', 'random')
SMALL_GROUP = 5  # decoy tables: the size of the smaller model group (at ten or more players)


def seat(rule, good, evil, good_model, evil_model, seed):
    """{seat: model} for seats `good` and `evil` (lists of names)."""
    if rule == 'teams':
        return {**dict.fromkeys(good, good_model), **dict.fromkeys(evil, evil_model)}
    r, n = random.Random(f'{seed}-seating-{rule}'), len(good) + len(evil)
    if rule == 'random':
        return {x: r.choice((good_model, evil_model)) for x in [*good, *evil]}
    if rule != 'decoy':
        raise ValueError(f'unknown seating rule {rule!r}: {RULES}')
    small = min(SMALL_GROUP, n // 2)
    group = small if r.random() < small / n else n - small  # everyone on the evil team's model
    decoys = r.sample(sorted(good), max(0, group - len(evil)))
    return {**dict.fromkeys(good, good_model), **dict.fromkeys([*evil, *decoys], evil_model)}
