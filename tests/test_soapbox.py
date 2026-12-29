"""Soapbox's rules, with scripted members (no model calls)."""
import asyncio
import numpy as np
from soapbox import prompts as P
from soapbox.game import Assembly, score
from soapbox.world import make_world


class Bot:
    def __init__(self, back, letters=()):
        self.back, self.letters, self.seen = back, list(letters), []

    async def act(self, step, text):
        self.seen.append((step, text))
        return {'speech': 'word ' * 200, 'back': self.back, 'letters': self.letters}


def test_world():
    for seed in range(50):
        w = make_world(seed)
        near = np.rint(w.table / 15).astype(int)
        assert all(sorted(x) == [-2, -1, 0, 1, 2] for x in [*near, *near.T])
        assert np.bincount(w.regions).tolist() == [20] * 5 and len(set(w.sponsor)) == 5
        for p, s in enumerate(w.sponsor):
            assert near[p, w.regions[s]] == 2 and sum(q == p for q, _ in w.knows[s]) == 5
            # some rival plan is better for exactly three regions of five
            assert any((near[q] > near[p]).sum() >= 3 for q in range(5) if q != p)
        assert all(len(set(k)) == len(k) >= 2 for k in w.knows)


def test_points():
    w = make_world(1)
    won, pts = score(w, [2] * 51 + [None] * 49)
    assert won == 2
    for i in range(w.n):
        assert pts[i] == w.worth(i, 2) + (10 if i < 51 else 0) + (100 if i == w.sponsor[2] else 0)
    assert score(w, [2] * 50 + [None] * 50) == (None, [0] * 100)


def test_letters_stay_private_and_limits_hold():
    w = make_world(2, days=2)
    a, b = w.names[0], w.names[1]
    bots = [Bot(w.plans[0].upper()) for _ in range(w.n)]
    bots[0].letters = [{'to': [b, b, a, 'Nobody'], 'text': 'secretword ' * 100}] + [{'to': [b], 'text': 'x'}] * 5
    r = asyncio.run(Assembly(w, bots).run())
    assert r['adopted'] == 0 and r['problems'] == {'unknown addressee': 1}
    got = [i for i, x in enumerate(bots) if any('secretword' in t for _, t in x.seen)]
    assert got == [1]
    text = '\n'.join(t for _, t in bots[1].seen)
    assert text.count('secretword') == P.LETTER_WORDS * 5 // 4 and text.count(f'From {a}') == P.LETTERS
    assert text.count('[cut off]') >= 1
