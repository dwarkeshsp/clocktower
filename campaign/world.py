"""A world: what every project is worth to every member. Each project is wanted a lot by a fifth of the members and
mildly disliked by the rest, so only some mixes of projects suit a majority, nobody can tell which without finding out
what others want, and for almost any mix there is another that a majority would like better."""
from __future__ import annotations
from dataclasses import dataclass
from itertools import combinations
import numpy as np
from soapbox.world import NAMES

REGIONS = ['Coast', 'Valley', 'Hills', 'Lakes', 'Plains']
PROJECTS = ['Harbor', 'Canal', 'Tunnel', 'Granary', 'Ferries', 'Saltworks', 'Railway', 'Dam', 'Mills', 'Bridges', 'Orchards',
            'Lighthouse', 'Market', 'Telegraph', 'Fishery', 'Kilns', 'Icehouse', 'Library', 'Hospital', 'Quarry', 'Theater',
            'Aqueduct', 'Tramway', 'Observatory']
SPONSORS = 5
FANS, LOVE, HATE, TILT = 0.2, (12, 20), (4, 8), 2.5


@dataclass
class World:
    seed: int
    days: int           # days per decision
    size: int           # projects in a plan
    names: list
    regions: list       # region index per member, public
    projects: list
    value: np.ndarray   # members x projects, whole points, private to each member
    sponsor: list       # member index per sponsor, public
    rule: str = 'majority'   # the last day is won by 51 backers, or by the 'most' backers
    decisions: int = 1       # decisions taken one after another; an adopted project is gone from the later ones

    @property
    def n(self):
        return len(self.names)

    @property
    def majority(self):
        return self.n // 2 + 1

    def worth(self, i, plan):
        return int(self.value[i, list(plan)].sum())

    def approval(self, plan, bonus=0):
        """Members who would be better off with this plan (and the backers' bonus) than with nothing."""
        return int((self.value[:, list(plan)].sum(1) + bonus > 0).sum())

    def best(self, bonus=0, gone=()):
        return max(combinations([p for p in range(len(self.projects)) if p not in gone], self.size), key=lambda c: self.approval(c, bonus))


def make_world(seed, members=100, days=6, projects=12, size=4, rule='majority', decisions=1):
    assert projects - size * (decisions - 1) >= size
    r = np.random.default_rng([seed, 3])
    names = sorted(r.choice(NAMES, members, replace=False).tolist())
    regions = r.permutation(np.arange(members) % len(REGIONS))
    titles = sorted(r.choice(PROJECTS, projects, replace=False).tolist())
    home = r.permutation(np.arange(projects) % len(REGIONS))
    value = np.zeros((members, projects), int)
    k = round(FANS * members)
    for b in range(projects):
        w = np.where(regions == home[b], TILT, 1.0)
        fans = r.choice(members, k, replace=False, p=w / w.sum())
        value[:, b] = -r.integers(HATE[0], HATE[1] + 1, members)
        value[fans, b] = r.integers(LOVE[0], LOVE[1] + 1, k)
    sponsor = [int(r.choice(np.flatnonzero(regions == g))) for g in range(SPONSORS)]   # one from each region
    return World(seed, days, size, names, regions.tolist(), titles, value, r.permutation(sponsor).tolist(), rule, decisions)
