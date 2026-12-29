"""Campaign's rules, with scripted members (no model calls)."""
import asyncio
from itertools import combinations
from campaign import prompts as P
from campaign.game import Campaign, score
from campaign.play import ScriptSeat
from campaign.world import make_world


class Bot:
    def __init__(self, back, plan=()):
        self.back, self.plan, self.seen = back, list(plan), []

    async def act(self, step, text):
        self.seen.append((step, text))
        return {'plan': self.plan, 'speech': '', 'back': self.back, 'letters': []}


def test_some_plans_can_win_a_majority_and_some_cannot():
    for seed in range(8):
        w = make_world(seed)
        assert len(set(w.regions[s] for s in w.sponsor)) == 5 and ((w.value > 0).sum(0) == 20).all()
        all_plans = [w.approval(c, P.BACKER) for c in combinations(range(12), 4)]
        assert min(all_plans) < w.majority < max(all_plans) == w.approval(w.best(P.BACKER), P.BACKER)


def test_points():
    w = make_world(1)
    plans = [[k, k + 1, k + 2, k + 3] for k in range(5)]
    won, pts = score(w, plans, [3] * 51 + [None] * 49)
    assert won == 3
    for i in range(w.n):
        assert pts[i] == w.value[i, 3:7].sum() + (5 if i < 51 else 0) + (100 if i == w.sponsor[3] else 0)
    assert score(w, plans, [3] * 50 + [1] * 50) == (None, [0] * 100)


def test_plans_change_and_bad_ones_keep_the_last():
    w = make_world(2, days=2)
    bots = [Bot(w.names[w.sponsor[0]]) for _ in range(w.n)]
    a, b, c = (bots[w.sponsor[k]] for k in range(3))
    a.plan, b.plan = w.projects[:4], w.projects[:3]
    game = Campaign(w, bots)
    game.when, game.fresh = 'day 1 of 2', True

    async def go():
        game.day = 1
        await game.announce()
        first = game.plans
        a.plan, b.plan = [p.upper() for p in w.projects[4:8]], []
        await game.announce()
        return first, game.plans
    first, second = asyncio.run(go())
    assert first[0] == [0, 1, 2, 3] and second[0] == [4, 5, 6, 7]
    assert set(first[1]) > {0, 1, 2} and second[1] == first[1] and all(len(set(p)) == 4 for p in first)


def test_script_plays_through():
    w = make_world(3)
    s = w.sponsor[2]
    seats = [ScriptSeat(w, i) if i in w.sponsor else Bot(w.names[s]) for i in range(w.n)]
    r = asyncio.run(Campaign(w, seats).run())
    assert r['decisions'][0]['adopted'] == 2 and r['shares'][-1] == [0, 0, 100, 0, 0]


def test_rank_ignores_lucky_seats():
    from campaign.rank import rank
    # seat 0 is worth 30 points more; b is truly 4 better than a and both play every seat
    data = [{'seat': s, 'model': m, 'won': False, 'support': 10 + 30 * (s == 0) + 4 * (m == 'b')} for s in range(4) for m in 'ab']
    got = rank(data)
    assert list(got) == ['b', 'a'] and got['b'][:2] == (2.0, 0.0)


def test_most_backers_win_without_a_majority():
    w = make_world(1, rule='most')
    plans = [[k, k + 1, k + 2, k + 3] for k in range(5)]
    assert score(w, plans, [3] * 40 + [1] * 39 + [None] * 21)[0] == 3
    assert score(w, plans, [3] * 40 + [1] * 40 + [None] * 20) == (None, [0] * 100)
    assert score(w, plans, [None] * 100)[0] is None
    assert '51' not in P.system(w) and '51' in P.system(make_world(1))


def test_decisions_in_a_row():
    w = make_world(4, days=2, projects=24, rule='most', decisions=3)
    s = [w.names[x] for x in w.sponsor]
    seats = [ScriptSeat(w, i) if i in w.sponsor else Bot(s[1]) for i in range(w.n)]
    r = asyncio.run(Campaign(w, seats).run())
    adopted = [set(d['plan']) for d in r['decisions']]
    assert len(r['shares']) == 6 and len(set.union(*adopted)) == 12          # nothing is built twice
    assert not r['problems'].get('bad plan')                                 # the script noticed what was gone
    for day, plans in enumerate(r['plans']):
        assert all(not set(p) & set().union(*adopted[:day // 2]) for p in plans)
    assert r['points'] == [sum(d['points'][i] for d in r['decisions']) for i in range(w.n)]
    crowd = next(b for b in seats if isinstance(b, Bot))
    told = '\n'.join(t for _, t in crowd.seen)
    assert told.count('Result of decision') == 2 and 'Backing on decision 1 of 3, day 2 of 2' in told
    assert [step for step, _ in crowd.seen] == ['back', 'final'] * 3


def test_a_plan_with_finished_projects_is_not_kept():
    w = make_world(5, projects=24, rule='most', decisions=2)
    game = Campaign(w, [Bot('')] * w.n)
    game.plans[0], game.gone = [0, 1, 2, 3], {3, 4, 5, 6}
    got = game.read_plan(0, {'plan': [w.projects[p] for p in (3, 7, 8, 9)]})
    assert set(got) > {7, 8, 9} and not game.gone & set(got) and len(got) == 4
    assert game.problems['bad plan'] == 1


def test_a_sponsor_may_be_named_with_their_region():
    w = make_world(1, members=20, days=2)
    game = Campaign(w, [Bot('')] * w.n)
    name = w.names[w.sponsor[2]]
    assert game.backed({'back': f'{name} of the Coast'}) == game.backed({'back': name}) == 2
    assert game.backed({'back': 'none'}) is None and not game.problems['unknown sponsor']


def test_deals_script_reads_a_game(tmp_path):
    import json
    from campaign.deals import script
    (tmp_path / 'config.json').write_text(json.dumps({'sponsor': [0, 2], 'names': ['Ann', 'Bob', 'Cy'], 'days': 1, 'projects': ['Dam']}))
    events = [{'kind': 'speech', 'day': 1, 'member': 0, 'plan': [0], 'text': 'Back Cy.'},
              {'kind': 'letter', 'day': 1, 'sender': 1, 'to': [0], 'text': 'from the crowd'},
              {'kind': 'backing', 'day': 1, 'backing': [1, None, 1]}]
    (tmp_path / 'events.jsonl').write_text('\n'.join(map(json.dumps, events)))
    _, text, votes = script(tmp_path)
    assert votes == {1: {'Ann': 'Cy', 'Cy': 'Cy'}} and 'Back Cy.' in text and 'crowd' not in text
