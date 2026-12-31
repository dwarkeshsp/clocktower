"""`clocktower verify` on games recorded here, and checkpoints from before the engine had its own package."""
import asyncio
import io
import json
import pickle
import random
import tempfile
import unittest
from pathlib import Path

from clocktower.engine.agents import ModelSeat, RandomSeat, Request
from clocktower.engine.characters import SCRIPTS
from clocktower.engine.game import ALL_NAMES, Game
from clocktower.engine.referee import ModelReferee
from clocktower.engine.saving import Unpickler
from clocktower.engine.state import Grimoire, random_setup
from clocktower.llm import Reply
from clocktower.verify import verify


class Conversation:
    """Plays at random, logging each reply as the model conversations do; now and then a first attempt is unusable."""

    def __init__(self, name, rng, names, script, game):
        self.name, self.rng, self.game, self.seat = name, rng, game, RandomSeat(name, rng, names, script)
        self.messages, self.trimmed, self.last_input = [], 0, 0

    async def send(self, text, meta=None, commit=True):
        reply = await self.seat.act(text, self.request)
        record = {'label': self.name, **meta, 'thinking': '', 'stop': 'end_turn', 'cost': 0, 'usage': {}}
        if spoiled := self.rng.random() < .1:
            self.game.record_call({**record, 'attempt': 0, 'output': 'not JSON'})
        self.game.record_call({**record, 'attempt': int(spoiled), 'output': json.dumps(reply.action)})
        return Reply(reply.action)


class Seat(ModelSeat):
    async def act(self, text, request: Request):
        self.conversation.request = request
        return await super().act(text, request)


class Referee:
    def __init__(self, rng, schema):
        self.rng, self.verdicts = rng, schema['properties']['verdict']['enum']

    async def send(self, text, meta=None):
        return Reply({'verdict': self.rng.choice(self.verdicts), 'say': 'That is how it looks.'})


def record(out, seed, script):
    """Play a game into `out` with everything `verify` reads."""
    config = {'script': script, 'players': 7, 'seed': seed, 'private_beats': 2, 'public_beats': 1, 'max_days': 15,
              'characters': None, 'minion': None, 'demon': None}
    names, rng = ALL_NAMES[:7], random.Random(seed)
    game = Game({}, None, names=names, out=out, script=script,
                **{k: config[k] for k in ('seed', 'private_beats', 'public_beats', 'max_days', 'characters', 'minion', 'demon')})
    game.meta['models'] = {n: 'gpt-6.1-sol' for n in names}
    game.seat_factory = lambda name, team: Seat(Conversation(name, random.Random(rng.random()), names, SCRIPTS[script], game))
    game.referee = ModelReferee(lambda system, schema: Referee(rng, schema))
    asyncio.run(game.run())
    (out / 'config.json').write_text(json.dumps(config))


class VerifyTest(unittest.TestCase):
    def test_a_recorded_game_plays_out_the_same_and_a_changed_log_is_noticed(self):
        for seed, script in enumerate(SCRIPTS):
            with self.subTest(script=script), tempfile.TemporaryDirectory() as tmp:
                out = Path(tmp)
                record(out, seed, script)
                why, digest = verify(out)
                self.assertEqual(why, '')
                self.assertEqual(verify(out), ('', digest))
                lines = (out / 'events.jsonl').read_text().splitlines()
                i = next(i for i, x in enumerate(lines) if json.loads(x)['kind'] == 'say')
                e = json.loads(lines[i])
                e['data']['text'] += ' And one more thing.'
                (out / 'events.jsonl').write_text('\n'.join([*lines[:i], json.dumps(e), *lines[i + 1:]]))
                self.assertIn('event', verify(out)[0])


class OldCheckpointTest(unittest.TestCase):
    def test_a_grimoire_saved_under_the_old_module_names_still_loads(self):
        g = Grimoire(ALL_NAMES[:7], random_setup(random.Random(1), players=7))
        new = pickle.dumps(g, protocol=0)
        old = new.replace(b'clocktower.engine.', b'clocktower.')
        self.assertNotEqual(old, new)
        again = Unpickler(io.BytesIO(old)).load()
        self.assertEqual([(p.name, p.character) for p in again.players], [(p.name, p.character) for p in g.players])


if __name__ == '__main__':
    unittest.main()
