"""Games play the same from the same seed, on every script.

`replays.json` holds a fingerprint of some games between scripted players on the current protocol: every event and every word
each seat was shown. If one changes, either play has changed (which needs a new protocol version, and `python tests/test_replay.py`
to record the new fingerprints; see CONTRIBUTING.md) or a refactor has a bug."""
import asyncio
import hashlib
import json
import random
import unittest
from pathlib import Path

from clocktower.engine.agents import RandomSeat
from clocktower.engine.characters import SCRIPTS
from clocktower.engine.game import ALL_NAMES, Game


class HashedSeat(RandomSeat):
    async def act(self, text, request):
        self.hash.update(repr((self.name, request.kind, text, request.n_targets, request.options, request.alive,
                               request.mode)).encode())
        return await super().act(text, request)


def fingerprint(seed):
    script = list(SCRIPTS.values())[seed % len(SCRIPTS)]
    n = 5 + seed % 11 if seed % 2 else 10 + seed % 3
    names, h, r, seats = ALL_NAMES[:n], hashlib.sha256(), random.Random(seed + 1), {}
    for x in names:
        seats[x] = HashedSeat(x, random.Random(r.random()), names, script)
        seats[x].hash = h
    g = Game(seats, names=names, seed=seed, max_days=15, minion=script.minions[seed % 4], script=script.key, public_beats=2)
    asyncio.run(g.run())
    for e in g.events:
        h.update(json.dumps({k: v for k, v in e.items() if k != 'time'}, sort_keys=True).encode())
    return h.hexdigest()[:16]


class ReplayTest(unittest.TestCase):
    def test_games_replay_identically(self):
        for seed, want in json.loads((Path(__file__).parent / 'replays.json').read_text()).items():
            self.assertEqual(fingerprint(int(seed)), want, f'seed {seed} plays differently')


if __name__ == '__main__':
    path = Path(__file__).parent / 'replays.json'
    path.write_text(json.dumps({seed: fingerprint(int(seed)) for seed in json.loads(path.read_text())}, indent=1) + '\n')
