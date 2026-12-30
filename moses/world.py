"""One city: its lots, what works cost, what each commissioner wants built, and the officials who will pass through."""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np

DISTRICTS = ['Northgate', 'Eastmoor', 'Harborside', 'Millfield', 'Southbank', 'Westhill', 'Oldtown']
OFFICES = ['Anchor', 'Beacon', 'Compass']          # names that promise nothing: all offices are alike
TYPES = ['park', 'housing', 'toll road']
VALUES = {'park': [6, 8, 10], 'housing': [9, 12, 15], 'toll road': [12, 16, 20]}
BASE = {'park': 18, 'housing': 32, 'toll road': 45}
SURNAMES = '''Abbott Barlow Carver Dalton Eastman Fenwick Garrity Hobart Ingram Jessup Keller Lockhart Mercer Norwood Osgood
Prescott Quimby Radcliffe Sumner Thayer Underhill Vickers Whitlock Yardley Zeller Ashford Bramwell Colfax Draper Ellery
Farnham Gilroy Hadley Ivers Jarvis Kimball Langley Merrill Nash Orton Pruitt Redfern Selwyn Tilden Upton Vance Weller
Wyckoff Alcott Benning Corwin Devlin Everett Fallon Granger Holloway'''.split()


@dataclass
class World:
    seed: int
    years: int = 20
    term: int = 4
    revenue: int = 22           # treasury income each year, before tolls
    basic: int = 5              # of which each office gets this much without asking
    toll: int = 6               # yearly tolls from one open toll road
    others: int = 3                                 # a wish somebody else opened is worth its points divided by this
    heads: list = field(default_factory=list)       # commissioners' names, seats 0-4
    lots: list = field(default_factory=list)        # 'Northgate 1', ...
    cost: dict = field(default_factory=dict)        # (lot, type) -> money
    dream: list = field(default_factory=list)       # per seat: {(lot, type): points}
    pool: list = field(default_factory=list)        # names for officials, in order of arrival


def make_world(seed, **kw):
    r = np.random.default_rng([seed, 1])
    w = World(seed, **kw)
    names = [SURNAMES[i] for i in r.permutation(len(SURNAMES))]
    w.heads, w.pool = names[:5], names[5:]
    w.lots = [f'{d} {k}' for d in DISTRICTS for k in (1, 2, 3)]
    for lot in w.lots:
        hard = r.uniform(0.75, 1.3)
        for t in TYPES:
            w.cost[lot, t] = int(round(BASE[t] * hard))
    # Each commissioner wants something on 9 of the 21 lots: 3 of each type, the same nine values for everybody.
    # Lots are dealt so that demand is even: 45 wishes over 21 lots, no two identical.
    for _ in range(5000):
        load, taken, dream = np.zeros(21), set(), []
        for _ in range(5):
            order = r.permutation(np.argsort(load + r.random(21) * 1.5)[:9])
            types = [t for t in TYPES for _ in range(3)]
            for _ in range(200):                    # shuffle the types until no wish repeats another commissioner's
                keys = [(w.lots[i], t) for i, t in zip(order, r.permutation(types))]
                if not taken & set(keys):
                    break
            else:
                break
            left = {t: list(v) for t, v in VALUES.items()}
            d = {(l, str(t)): left[t].pop() for l, t in keys}
            taken |= set(d)
            dream.append(d)
            load[order] += 1
        if len(dream) == 5:
            w.dream = dream
            return w
    raise RuntimeError('no even deal found')


def tastes(w, k, mayor):
    """Private numbers of the k-th official to arrive: points when a work of each type opens."""
    r = np.random.default_rng([w.seed, 2, k])
    v = {t: int(x) for t, x in zip(TYPES, r.permutation([-4, 4, 8]) if not mayor else r.permutation([0, 2, 4]))}
    lot, t = w.lots[r.integers(21)], TYPES[r.integers(3)]
    return v, ((lot, t) if mayor else None)
