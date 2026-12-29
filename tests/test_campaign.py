"""Campaign's rules, with scripted members (no model calls)."""
import asyncio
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


def test_a_majority_can_be_found_but_not_blindly():
    for seed in range(8):
        w = make_world(seed)
        assert len(set(w.regions[s] for s in w.sponsor)) == 5 and ((w.value > 0).sum(0) == 20).all()
        assert w.approval(w.best(P.BACKER), P.BACKER) >= w.majority > w.approval(w.best())   # a majority only counting the bonus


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
    assert r['adopted'] == 2 and r['shares'][-1] == [0, 0, 100, 0, 0]
