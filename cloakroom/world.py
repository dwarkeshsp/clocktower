"""A world: who the members are, what bills exist, and what each bill is worth to each member.

Every bill is wanted a lot by a minority and disliked a little by everyone else, so a chamber that votes
sincerely, bill by bill, passes almost nothing. A chamber that trades votes across days can make most members
better off. Which of the many possible trades happens, and whom it serves, is what the game is about."""
from __future__ import annotations
from dataclasses import dataclass
import numpy as np

REGIONS = ['the Coast', 'the Valley', 'the Hills', 'the Lakes', 'the Plains']
BILLS = ['Harbor Dredging', 'Canal Locks', 'Mountain Tunnel', 'Grain Silos', 'Lake Ferries', 'Timber Roads',
         'Salt Works', 'Night Trains', 'River Dams', 'Wool Mills', 'Stone Bridges', 'Orchard Loans',
         'Coal Depots', 'Lighthouse Repairs', 'Cattle Markets', 'Copper Wires', 'Fishing Fleet', 'Clay Kilns',
         'Seed Banks', 'Ice Houses', 'Post Riders', 'Paper Mills', 'Horse Fairs', 'Glass Works', 'Barge Yards',
         'Well Drilling', 'Rope Walks', 'Tram Lines', 'Bee Keepers', 'Slate Quarries']
NAMES = '''Abel Acker Adler Alden Ames Arden Baird Banks Barlow Beck Birch Blythe Boone Brandt Briggs Burke Cable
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
    regions: list          # region index per member, public
    bills: list
    value: np.ndarray      # members x bills, whole points, private to each member

    @property
    def n(self):
        return len(self.names)

    @property
    def majority(self):
        return self.n // 2 + 1

    def ceiling(self, i, package=1):
        """The most member i could earn: its best bills, as many as the days allow."""
        v = np.sort(self.value[i])[::-1][:self.days * package]
        return int(v[v > 0].sum())


def make_world(seed, members=100, bills=20, days=10, want=0.25, tilt=2.5):
    """`want`: share of members who strongly want a bill. `tilt`: how much likelier members of the bill's own
    region are to want it than others (public, so a careful member can guess who wants what)."""
    r = np.random.default_rng(seed)
    names = sorted(r.choice(NAMES, members, replace=False).tolist())
    regions = r.permutation(np.arange(members) % len(REGIONS))
    titles = r.choice(BILLS, bills, replace=False).tolist()
    home = r.permutation(np.arange(bills) % len(REGIONS))
    value = np.zeros((members, bills), int)
    k = round(want * members)
    for b in range(bills):
        w = np.where(regions == home[b], tilt, 1.0)
        fans = r.choice(members, k, replace=False, p=w / w.sum())
        value[:, b] = -r.integers(1, 5, members)          # -1 to -4
        value[fans, b] = r.integers(6, 15, k)             # +6 to +14
    return World(seed, days, names, regions.tolist(), titles, value)
