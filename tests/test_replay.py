"""Trouble Brewing plays exactly as it did when the rated games were played.

`replays.json` holds a fingerprint of 80 games between scripted players, recorded on the engine that played the
published v17 games (commit 5b70e94): every event and every word each seat was shown. If one changes, either
play has changed (which needs a new protocol version; see CONTRIBUTING.md) or a refactor has a bug."""
import asyncio
import hashlib
import json
import random
import unittest
from pathlib import Path

from clocktower.agents import RandomSeat
from clocktower.characters import MINIONS
from clocktower.game import ALL_NAMES, Game


class HashedSeat(RandomSeat):
    async def act(self, text, request):
        self.hash.update(repr((self.name, request.kind, text, request.n_targets, request.options, request.alive,
                               request.mode)).encode())
        return await super().act(text, request)


def fingerprint(seed):
    n = 5 + seed % 11 if seed % 2 else 10 + seed % 3
    names, h, r, seats = ALL_NAMES[:n], hashlib.sha256(), random.Random(seed + 1), {}
    for x in names:
        seats[x] = HashedSeat(x, random.Random(r.random()), names)
        seats[x].hash = h
    g = Game(seats, names=names, seed=seed, max_days=15, minion=MINIONS[seed % 4], private_beats=2, public_beats=2)
    asyncio.run(g.run())
    for e in g.events:
        h.update(json.dumps({k: v for k, v in e.items() if k != 'time'}, sort_keys=True).encode())
    return h.hexdigest()[:16]


class ReplayTest(unittest.TestCase):
    def test_trouble_brewing_replays_identically(self):
        for seed, want in json.loads((Path(__file__).parent / 'replays.json').read_text()).items():
            self.assertEqual(fingerprint(int(seed)), want, f'seed {seed} plays differently')


if __name__ == '__main__':
    unittest.main()
