"""A world: what each plan would do to each region, who sponsors which plan, and which few entries of that hidden table
each member happens to know.

Every plan is a windfall for one region, good for a second, nothing much to a third, bad for a fourth and terrible for
a fifth, and the regions' rankings go round in a circle. So whichever plan is ahead, some other plan is better for
three regions of the five: no plan wins on its merits, every sponsor holds an equally good hand, and what the
assembly ends up doing depends on who persuades whom."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

PLANS = ['Amber', 'Birch', 'Cobalt', 'Dune', 'Ember', 'Fjord', 'Granite', 'Heron']
REGIONS = ['Coast', 'Valley', 'Hills', 'Lakes', 'Plains']
WORTH, JITTER = [30, 15, 0, -15, -30], 4
LIMIT = max(WORTH) + JITTER
NAMES = '''Abel Acker Adler Alden Ames Arden Baird Banks Barlow Beck Birchall Blythe Boone Brandt Briggs Burke Cable
Calder Carver Chase Clay Cobb Colby Crane Cross Dale Darrow Dawes Decker Dorsey Drake Dunn Eaton Eckert Ellery Emmet
Farrow Fenn Fisk Flint Foley Frost Gage Garner Gault Gibbs Glenn Grady Hale Harlan Hayes Heller Hobbs Holt Hurst
Ives Jarvis Joyce Judd Keane Kemp Kerr Knox Lamb Lark Leeds Loomis Lund Lyle Marsh Mercer Moss Nash Neal Noble
Odell Orr Osgood Paine Penn Pike Platt Quill Quinn Rand Reeve Rhodes Rowe Sayer Shaw Slade Stark Stroud Tate Thorne
Tull Upton Vance Vail Wade Webb Wells Wilder Wynn Yates York Zeller'''.split()


@dataclass
class World:
    seed: int
    days: int
    names: list
    regions: list       # region index per member, public
    plans: list
    table: np.ndarray   # plans x regions, whole points
    sponsor: list       # member index per plan, public
    knows: list         # per member, the (plan, region) entries they know for certain

    @property
    def n(self):
        return len(self.names)

    @property
    def majority(self):
        return self.n // 2 + 1

    def worth(self, i, p):
        return int(self.table[p, self.regions[i]])


def make_world(seed, members=100, days=6, facts=2):
    r = np.random.default_rng(seed)
    K = len(REGIONS)
    names = sorted(r.choice(NAMES, members, replace=False).tolist())
    regions = r.permutation(np.arange(members) % K).tolist()
    plans = sorted(r.choice(PLANS, K, replace=False).tolist())
    # going round the circle of regions, each one's best plan is its neighbour's second best, and so on
    order, first = r.permutation(K), r.permutation(K)
    table = np.zeros((K, K), int)
    for p in range(K):
        for step, worth in enumerate(WORTH):
            table[p, order[(first[p] + step) % K]] = worth + r.integers(-JITTER, JITTER + 1)
    # a sponsor comes from the region their plan serves best
    sponsor = [int(r.choice([i for i in range(members) if regions[i] == order[first[p]]])) for p in range(K)]
    # Deal entries from shuffled copies of the table, so every entry has nearly the same number of witnesses.
    deck, knows = [], []
    for i in range(members):
        mine = []
        while len(mine) < facts:
            k = next((k for k, c in enumerate(deck) if c not in mine), None)
            if k is None:
                deck = [(int(c) // K, int(c) % K) for c in r.permutation(K * K)]
                continue
            mine.append(deck.pop(k))
        knows.append(sorted(mine))
    for p, s in enumerate(sponsor):   # a sponsor knows their own plan completely
        knows[s] = sorted({*knows[s], *((p, g) for g in range(K))})
    return World(seed, days, names, regions, plans, table, sponsor, knows)
