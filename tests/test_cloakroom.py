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


def test_support_and_votes_pass_along_chains():
    from cloakroom.game import cast, chain_end
    back = [1, 2, 2, 4, 3, None]  # 0 -> 1 -> 2 (backs self); 3 <-> 4 circle; 5 blank
    assert [chain_end(back, i) for i in range(6)] == [2, 2, 2, None, None, None]
    votes = ['follow', 'follow', 'yes', 'follow', 'follow', 'follow']
    assert [cast(back, votes, i) for i in range(6)] == [True, True, True, False, False, False]
    votes[1] = 'no'
    assert not cast(back, votes, 0)


def test_proxy_session_elects_through_a_chain_and_passes_by_following():
    import asyncio
    from cloakroom.game import Session
    w, heard = make_world(5), []

    class Seat:
        def __init__(self, i): self.i = i
        async def act(self, step, text):
            heard.append(text)
            if step == 'chair':
                return {'name': w.names[0 if self.i in (0, 1) else 1]}  # everyone else backs 1, who passes it on to 0
            if step == 'call':
                return {'name': w.bills[0]}
            return {'vote': 'yes' if self.i == 0 else 'follow'} if step == 'vote' else {}

    w.days = 1
    s = Session(w, [Seat(i) for i in range(w.n)], chair='proxy')
    r = asyncio.run(s.run())
    assert r['chairs'] == [w.names[0]] and r['passed'] == [w.bills[0]]
    assert f'counting support passed on: {w.names[0]} {w.n}.' in ''.join(heard)


def test_package_passes_or_fails_as_one():
    import asyncio
    from cloakroom.game import Session
    w = make_world(5)
    w.days, votes = 2, iter([w.majority - 1, w.majority])  # one yes short on day 1, enough on day 2

    class Seat:
        need = 0
        def __init__(self, i): self.i = i
        async def act(self, step, text):
            if step == 'call':
                Seat.need = next(votes)
                return {'bills': [w.bills[2], w.bills[4], w.bills[4]]}
            return {'name': w.names[0]} if step == 'chair' else {'vote': 'yes' if self.i < Seat.need else 'no'} if step == 'vote' else {}

    s = Session(w, [Seat(i) for i in range(w.n)], package=2)
    r = asyncio.run(s.run())
    assert [e['passed'] for e in s.events if e['kind'] == 'vote'] == [False, True]
    assert r['passed'] == [w.bills[2], w.bills[4]]
    assert r['points'] == w.value[:, [2, 4]].sum(1).tolist()


def test_secret_ballot_announces_counts_only():
    import asyncio
    from cloakroom.game import Session
    w, heard = make_world(5), []
    w.days = 1

    class Seat:
        async def act(self, step, text):
            heard.append((step, text))
            return {'name': w.names[0]} if step == 'chair' else {}

    asyncio.run(Session(w, [Seat() for _ in range(w.n)], package=3, secret=True).run())
    assert sum(f'Times named: {w.names[0]} {w.n}.' in t for _, t in heard) == w.n  # each member hears the count once
    assert not any('Who named whom' in t for _, t in heard)


def test_daily_election_picks_the_finalist_with_most_votes():
    import asyncio
    from cloakroom.game import Session
    w, spoke, heard = make_world(5), [], []
    w.days = 1

    class Seat:
        def __init__(self, i): self.i = i
        async def act(self, step, text):
            if step == 'chair':
                return {'name': w.names[min(self.i, 5)]}      # members 0-4 get one name each, 5 gets the rest
            if step == 'candidate':
                spoke.append(self.i)
                return {'speech': f'speech by {self.i}'}
            if step == 'elect':
                heard.append(text)
                rival = next(i for i in spoke if i != 5)
                return {'name': w.names[rival if self.i % 3 else 9]}  # 9 isn't a candidate, so that vote doesn't count
            return {}

    s = Session(w, [Seat(i) for i in range(w.n)], package=3, secret=True, chair='election')
    r = asyncio.run(s.run())
    assert len(spoke) == 4 and 5 in spoke
    assert all(f'speech by {i}' in t for i in spoke for t in heard) and len(heard) == w.n
    assert r['chairs'] == [w.names[next(i for i in spoke if i != 5)]]
    assert r['problems']['no candidate vote'] == len(range(0, w.n, 3))


def test_chair_sits_for_a_whole_term():
    import asyncio
    from cloakroom import prompts as P
    from cloakroom.game import Session
    w, steps = make_world(5), []
    w.days = 5

    class Seat:
        async def act(self, step, text):
            steps.append(step)
            term = 0 if len([s for s in steps if s == 'elect']) <= w.n else 1
            return {'name': w.names[term]} if step in ('chair', 'elect') else {}

    s = Session(w, [Seat() for _ in range(w.n)], package=3, secret=True, chair='election', term=3)
    r = asyncio.run(s.run())
    assert steps.count('elect') == 2 * w.n and len(r['chairs']) == 5
    assert r['chairs'][0] == r['chairs'][1] == r['chairs'][2] and r['chairs'][3] == r['chairs'][4]
    assert 'every 3 days' in P.system(w, 'election', 3, True, 3) and 'chair for 3 days' in P.system(w, 'election', 3, True, 3)
