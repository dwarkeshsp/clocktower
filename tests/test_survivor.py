"""The Survivor rules that decide who goes home. No model is called."""
import asyncio
import tempfile
import unittest
from pathlib import Path
from survivor.bots import Dice
from survivor.game import Season
from survivor.measure import rows
from survivor.play import play
from survivor.world import CAMPS, make_world, seating


class Script:
    """Answers a vote with the next of its lines, and everything else with nothing much."""

    def __init__(self):
        self.lines = []

    async def act(self, step, text):
        return self.lines.pop(0) if step in ('vote', 'jury vote', 'decide') and self.lines else {'say': 'x'}


def season(left):
    s = Season(make_world(5), [Script() for _ in range(16)])
    s.alive = s.alive[:left]
    for p in s.alive:
        p.camp = CAMPS[2]
    return s


def council(s, immune, *rounds):
    """rounds: for each ballot, {voter index: target index}; a tuple adds the index an idol is played for."""
    for r in rounds:
        for i, t in r.items():
            t, idol = t if isinstance(t, tuple) else (t, None)
            s.alive[i].seat.lines.append({'vote': s.alive[t].name, 'play_idol_for': '' if idol is None else s.alive[idol].name})
    before = list(s.alive)
    return before.index(asyncio.run(s.council(before, None if immune is None else before[immune])))


class Votes(unittest.TestCase):
    def test_most_votes(self):
        self.assertEqual(council(season(6), 0, {0: 1, 1: 2, 2: 1, 3: 1, 4: 2, 5: 1}), 1)

    def test_immune_player_cannot_be_voted_for(self):
        s = season(6)
        self.assertEqual(council(s, 1, {0: 1, 1: 2, 2: 1, 3: 1, 4: 2, 5: 1}), 2)
        self.assertEqual(s.problems['vote for nobody'], 4)

    def test_idol_voids_votes(self):
        s = season(6)
        s.alive[1].idols = 1
        self.assertEqual(council(s, 0, {0: 1, 1: (2, 1), 2: 1, 3: 1, 4: 1, 5: 1}), 2)
        self.assertEqual(s.alive[1].idols, 0)
        self.assertTrue(s.hidden[CAMPS[2]])

    def test_idol_too_late(self):
        s = season(4)
        s.alive[1].idols = 1
        self.assertEqual(council(s, 0, {0: 1, 1: (2, 1), 2: 1, 3: 1}), 1)

    def test_every_vote_void_means_a_new_vote(self):
        s = season(5)
        s.alive[1].idols, s.alive[2].idols = 1, 1
        self.assertEqual(council(s, 0, {0: 1, 1: (2, 1), 2: (1, 2), 3: 1, 4: 2}, {0: 3, 1: 3, 2: 3, 3: 4, 4: 3}), 3)

    def test_tie_is_voted_on_by_the_others(self):
        self.assertEqual(council(season(6), 0, {0: 1, 1: 2, 2: 1, 3: 2, 4: 1, 5: 2}, {0: 2, 3: 2, 4: 1, 5: 2}), 2)

    def test_second_tie_draws_lots_among_the_others(self):
        self.assertIn(council(season(6), 0, {0: 1, 1: 2, 2: 1, 3: 2, 4: 1, 5: 2}, {0: 2, 3: 2, 4: 1, 5: 1}), (3, 4, 5))

    def test_four_left_draw_between_the_tied(self):
        self.assertIn(council(season(4), 0, {0: 1, 1: 2, 2: 1, 3: 2}, {0: 1, 3: 2}), (1, 2))


class Seasons(unittest.TestCase):
    def test_random_seasons_finish(self):
        for seed in range(150):
            s = Season(make_world(seed), [Dice(seed * 100 + i) for i in range(16)])
            r = asyncio.run(s.run())
            self.assertEqual(sorted(r['order']), sorted(s.w.names))
            self.assertEqual((len(s.jury), sum(r['jury_votes'].values()), r['days']), (7, 7, 14))

    def test_logs_can_be_measured(self):
        with tempfile.TemporaryDirectory() as d:
            asyncio.run(play(Path(d) / 'g', make_world(3), ['dice'] * 16, None))
            r = rows(Path(d) / 'g')
        self.assertEqual((len(r), sum(x['won'] for x in r), sum(x['left'] for x in r)), (16, 1, 13))

    def test_every_model_gets_every_seat_by_turns(self):
        w = make_world(9)
        turns = [seating(w, list('abcd'), k) for k in range(4)]
        self.assertTrue(all(set(seat) == set('abcd') for seat in zip(*turns)))
        for t in turns:
            self.assertTrue(all(sum(m == x and w.camp[n] == c for n, m in zip(w.names, t)) == 2 for x in 'abcd' for c in CAMPS[:2]))


if __name__ == '__main__':
    unittest.main()
