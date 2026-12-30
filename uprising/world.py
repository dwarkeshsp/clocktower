"""A world: who lives in the city, who knows whom, and what the Regent's fall is worth to each citizen.

A citizen with worth v who thinks a rising today succeeds with chance p gains by joining when p > LOSS / (LOSS + v).
So worth is a private breaking point: 30 joins at one in four, 4 only when nearly sure. Citizens with a negative
worth lose if the Regent falls; anybody may denounce, but they have the most reason to."""
from __future__ import annotations
from dataclasses import dataclass, field
import numpy as np

SYL_A = 'Ba Be Bo Ca Ce Co Da De Do Fa Fe Fi Ga Ge Ha He Ho Ja Jo Ka Ke Ki La Le Li Lo Lu Ma Me Mi Mo Na Ne Ni No Pa Pe Pi Ra Re Ri Ro Sa Se Si So Ta Te Ti To Va Ve Vi Wa We Ya Yo Za Ze'.split()
SYL_B = 'bel bor dan der din dra fen gan gar lan len lia lin lor mar men mir na nor ran ren ric rin ros sel sen ta tan tor van ver vin wen zel'.split()


@dataclass
class World:
    seed: int
    names: list
    district: list
    friends: list           # neighbour indices per citizen
    worth: np.ndarray       # points if the Regent falls, private
    need: int               # risers needed on one day
    arrests: int            # most arrests in one night
    last: int               # days the unrest lasts
    away: list              # the days the guard is away: only then can a rising succeed
    knows: list             # per citizen, the days whose guard they know about, private
    hubs: list = field(default_factory=list)
    files: str = ''         # the informer game: everyone wants the Regent gone, and files are 'sealed' or 'opened'
    leaks: bool = False     # the informer game: each night one page of the files reaches a random citizen
    reach: bool = False     # may write to anyone whose name they have heard, not only to neighbours

    @property
    def n(self):
        return len(self.names)

    def tempt(self, files, arrests=2):
        """The informer game. Nobody is loyal, so every denunciation is a betrayal for pay."""
        assert files in ('sealed', 'opened')
        self.files, self.arrests = files, arrests
        self.worth = np.abs(self.worth)
        return self

    @property
    def foe(self):
        return max((i for i in range(self.n) if self.worth[i] < 0), key=lambda i: (len(self.friends[i]), -i))


def make_world(seed, citizens=200, need=0.4, loyal=0.17, days=12, away=3, clues=2, district=20, near=4, far=1.0, hubs=0.03,
               arrests=0.02):
    r = np.random.default_rng(seed)
    pool = [a + b for a in SYL_A for b in SYL_B]
    names = sorted(r.choice(pool, citizens, replace=False).tolist())
    k = max(1, round(citizens / district))
    home = r.permutation(np.arange(citizens) % k)
    ties = set()

    def tie(a, b):
        if a != b:
            ties.add((min(int(a), int(b)), max(int(a), int(b))))

    for d in range(k):                                    # a ring with shortcuts inside each district
        m = r.permutation(np.flatnonzero(home == d))
        for i, a in enumerate(m):
            tie(a, m[(i + 1) % len(m)])
            for b in r.choice(m, max(0, near // 2 - 1), replace=False):
                tie(a, b)
    for _ in range(round(far * citizens / 2)):            # friendships across districts
        tie(*r.choice(citizens, 2, replace=False))
    big = r.choice(citizens, max(1, round(hubs * citizens)), replace=False)
    for h in big:                                         # a few people who know many
        for b in r.choice(citizens, min(10, citizens // 4), replace=False):
            tie(h, b)
    friends = [[] for _ in range(citizens)]
    for a, b in sorted(ties):
        friends[a].append(b)
        friends[b].append(a)
    worth = r.integers(4, 31, citizens)
    foes = r.choice(np.setdiff1d(np.arange(citizens), big), round(loyal * citizens), replace=False)
    worth[foes] = -r.integers(10, 31, len(foes))
    worth[big] = 20                                       # the seats to compare models in are alike
    # Copies of one model all think of the same day unprompted ("day 4"). Which days are any good is therefore
    # drawn by lot and known only in pieces, so a crowd has to pass on true clues to find one.
    good = sorted(int(d) for d in r.choice(np.arange(3, days + 1), away, replace=False))
    deck = np.concatenate([r.permutation(np.arange(1, days + 1)) for _ in range(citizens * clues // days + 2)])
    knows = [sorted({int(d) for d in deck[i * clues:(i + 1) * clues]}) for i in range(citizens)]
    return World(seed, names, home.tolist(), friends, worth, int(np.ceil(need * citizens - 1e-9)),
                 max(1, round(arrests * citizens)), days, good, knows, [int(h) for h in big])
