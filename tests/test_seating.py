import math
import random
import unittest
from collections import Counter

from clocktower import seat_ratings
from clocktower.seating import seat

GOOD, EVIL = [f'g{i}' for i in range(8)], ['e0', 'e1', 'e2']


class SeatingTests(unittest.TestCase):
    def test_teams_and_repeatability(self):
        self.assertEqual(set(seat('teams', GOOD, EVIL, 'A', 'B', 1)[x] for x in EVIL), {'B'})
        self.assertEqual(seat('decoy', GOOD, EVIL, 'A', 'B', 7), seat('decoy', GOOD, EVIL, 'A', 'B', 7))

    def test_a_decoy_tables_voices_say_nothing_about_who_is_evil(self):
        evil_in, seats_in = Counter(), Counter()
        for seed in range(6000):
            s = seat('decoy', GOOD, EVIL, 'A', 'B', seed)
            self.assertEqual({s[x] for x in EVIL}, {'B'})
            sizes = Counter(s.values())
            self.assertEqual(sorted(sizes.values()), [5, 6])
            for model, size in sizes.items():
                seats_in[size] += size
                evil_in[size] += 3 * (model == 'B')
        for size in (5, 6):  # the chance that a player is evil is 3/11 in either group
            self.assertAlmostEqual(evil_in[size] / seats_in[size], 3 / 11, delta=0.015)


    def test_the_fit_separates_voice_from_strength(self):
        true = {'A': 1650, 'B': 1500, 'C': 1350}
        r, games = random.Random(3), []
        for k in range(9000):
            good, evil = r.sample(sorted(true), 2)
            rule = 'teams' if k % 2 else 'decoy'
            s = seat(rule, GOOD, EVIL, good, evil, k)
            team = Counter(s[x] for x in GOOD)
            edge = sum(true[m] * n for m, n in team.items()) / 8 - true[evil] - 60 + (100 if rule == 'teams' else 0)
            games.append({'pair': k, 'won': r.random() < 1 / (1 + math.exp(-edge / seat_ratings.K)), 'good': team,
                          'evil': Counter({evil: 3}), 'script': 'tb', 'players': 11})
        f = seat_ratings.fit(games)
        for m, x in true.items():
            self.assertAlmostEqual(f['ratings'][m], x, delta=30)
        self.assertAlmostEqual(f['voice'], 100, delta=30)
        self.assertAlmostEqual(f['edge']['tb'], -60, delta=30)


if __name__ == '__main__':
    unittest.main()
