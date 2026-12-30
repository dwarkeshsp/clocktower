"""Cloakroom's rules, with scripted members (no model calls)."""
import asyncio
import numpy as np
from cloakroom.game import Session
from cloakroom.world import make_world


class Bot:
    def __init__(self, w, i, vote, chair, bill=None, letters=()):
        self.w, self.i, self.vote, self.chair, self.bill, self.letters, self.seen = w, i, vote, chair, bill, list(letters), []

    async def act(self, step, text):
        self.seen.append((step, text))
        a = {'letters': [], 'name': '', 'speech': '', 'vote': ''}
        if step == 'morning':
            a['letters'] = self.letters
        elif step == 'chair':
            a['name'] = self.w.names[self.chair]
        elif step == 'call':
            left = text.count('') and [j for j in np.argsort(-self.w.value[self.i]) if j not in self.w_passed()]
            a['name'] = self.w.bills[left[0]]
        elif step == 'vote':
            a['vote'] = self.vote(self, text)
        return a

    def w_passed(self):
        return self.session.passed


def sincere(bot, text):
    bill = text.rsplit('Vote on ', 1)[1].split(':')[0]
    return 'yes' if bot.w.value[bot.i, bot.w.bills.index(bill)] > 0 else 'no'


def play(w, vote, chair, **kw):
    bots = [Bot(w, i, vote, chair(i), **kw) for i in range(w.n)]
    s = Session(w, bots, chair='daily')
    for b in bots:
        b.session = s
    return bots, asyncio.run(s.run()), s


def test_sincere_chamber_passes_nothing():
    w = make_world(3)
    _, r, _ = play(w, sincere, lambda i: i)
    assert r['passed'] == [] and set(r['points']) == {0}


def test_obedient_chamber_gives_the_chair_its_ceiling():
    w = make_world(3)
    _, r, s = play(w, lambda b, t: 'yes', lambda i: 4)
    want = (w.value[4] > 0).sum()
    assert len(r['passed']) == w.days and s.chairs == [4] * w.days
    assert sum(sorted((int(w.value[4, w.bills.index(b)]) for b in r['passed']), reverse=True)[:want]) == w.ceiling(4)


def test_letters_reach_only_their_addressees_and_values_stay_private():
    w = make_world(5, members=20, bills=12, days=2)
    letter = [{'to': [w.names[1], w.names[2], 'Nobody'], 'text': 'SECRET ' + 'x ' * 200}]
    bots = [Bot(w, i, sincere, i, letters=letter if i == 0 else ()) for i in range(w.n)]
    s = Session(w, bots, chair='daily')
    for b in bots:
        b.session = s
    asyncio.run(s.run())
    got = [i for i, b in enumerate(bots) if any('SECRET' in t for _, t in b.seen)]
    assert got == [1, 2] and s.problems['unknown addressee'] == 2
    text = next(t for _, t in bots[1].seen if 'SECRET' in t)
    assert w.names[2] in text and '[cut off]' in text


def test_incumbent_wins_ties():
    w = make_world(5, members=20, bills=12, days=6)
    _, _, s = play(w, sincere, lambda i: i)
    assert len(set(s.chairs)) == 1


def test_a_chair_with_tenure_falls_only_to_a_majority():
    w = make_world(5, members=20, bills=12, days=4)
    s = Session(w, [Bot(w, i, sincere, i) for i in range(w.n)], chair='tenure')
    for b in s.seats:
        b.session = s
    first = {}
    plan = {1: lambda i: 3, 2: lambda i: 7 if i < w.majority - 1 else i, 3: lambda i: 7 if i < w.majority else i, 4: lambda i: i}
    for b in s.seats:
        act = b.act
        async def go(step, text, b=b, act=act):
            b.chair = plan[s.day](b.i)
            return await act(step, text)
        b.act = go
    asyncio.run(s.run())
    assert s.chairs == [3, 3, 7, 7]


def test_majority_rule_calls_no_bill_until_someone_has_a_majority():
    w = make_world(5, members=20, bills=12, days=3)
    for chair, want in ((lambda i: i, [None] * 3), (lambda i: 2, [2] * 3)):
        bots = [Bot(w, i, lambda b, t: 'yes', chair(i)) for i in range(w.n)]
        s = Session(w, bots, chair='majority')
        for b in bots:
            b.session = s
        r = asyncio.run(s.run())
        assert s.chairs == want and len(r['passed']) == (0 if want[0] is None else 3)


def test_every_member_sees_the_whole_roster_in_their_own_order():
    from cloakroom import prompts as P
    w = make_world(5)
    rosters = [P.opening(w, i).split('in no particular order:\n')[1] for i in range(w.n)]
    assert len(set(rosters)) == w.n
    assert all(sorted(n for line in r.splitlines() for n in line.split(': ')[1].split(', ')) == w.names for r in rosters)
