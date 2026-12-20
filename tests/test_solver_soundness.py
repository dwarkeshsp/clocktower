"""Soundness of the world tracker on simulated games (random seats, scripted Storyteller, no model):
replayed from every seat, the true world must survive every step, with and without the other seats'
real reports taken as honest.

The default run is short: one game per table size. The volume run is opt-in, because it takes minutes:

    CLOCKTOWER_SOLVER_VOLUME=1 python -m unittest tests.test_solver_soundness     # 60 games, 7-12 players
    CLOCKTOWER_SOLVER_VOLUME=600 python -m unittest tests.test_solver_soundness   # 600 games
    python -m clocktower.solver.soundness --games 600 --players 7-12 --jobs 8      # the same, with coverage
"""
import importlib.util
import os
import unittest

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.solver.soundness import check_game, run

VOLUME = os.environ.get('CLOCKTOWER_SOLVER_VOLUME', '')


class SoundnessTests(unittest.TestCase):
    def test_every_table_size(self):
        # the truth after every event at every size; query answers at every dawn at 7 players, at the end
        # of each replay up to 12
        for players in range(5, 16):
            queries = True if players == 7 else 'end' if players <= 12 else False
            st = check_game(4000 + players, players, queries=queries)
            self.assertEqual(st['failures'], [], st['failures'][:2])
            self.assertEqual(st['seats'], players)
            self.assertGreater(st['steps'], 0)

    @unittest.skipUnless(VOLUME, 'set CLOCKTOWER_SOLVER_VOLUME=1 (60 games) or =N (N games) for the volume run')
    def test_volume(self):
        games = int(VOLUME) if VOLUME.isdigit() and int(VOLUME) > 1 else 60
        res = run(games, list(range(7, 13)), base_seed=4100, jobs=os.cpu_count() or 2)
        self.assertEqual(res['games'], games)
        self.assertEqual(res['failures'], [], res['failures'][:2])


if __name__ == '__main__':
    unittest.main()
