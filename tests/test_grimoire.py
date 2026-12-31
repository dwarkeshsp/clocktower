"""The Grimoire viewer's data: a free game on each script, compiled the way the page reads it."""
import json
import re
import tempfile
import unittest
from pathlib import Path

from clocktower import grimoire
from clocktower.engine.characters import SCRIPTS
from clocktower.cli import main


class Build(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.root, cls.out = Path(cls.tmp.name) / 'games', Path(cls.tmp.name) / 'site'
        for script in SCRIPTS:
            main(['run', '--model', 'random', '--script', script, '--seed', '5', '--out', str(cls.root / script / 'g1')])
        cls.count = grimoire.build([cls.root], cls.out)
        cls.index = json.loads((cls.out / 'data' / 'index.json').read_text())

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_every_script_has_its_game(self):
        self.assertEqual(self.count, len(SCRIPTS))
        self.assertEqual({r['script'] for r in self.index}, set(SCRIPTS))

    def test_games_keep_every_event_but_the_setup(self):
        for row in self.index:
            game = json.loads((self.out / 'data' / f'{row["slug"]}.json').read_text())
            logged = (self.root / row['id'] / 'events.jsonl').read_text().splitlines()
            self.assertEqual(len(game['events']), len(logged) - 1)
            self.assertEqual(game['winner'], row['winner'])
            for e in game['events']:
                self.assertTrue(e['k'] in grimoire.DRAWN or e['text'], e)

    def test_every_character_has_an_icon(self):
        icons = set(re.findall(r'^("(?:[^"\\]|\\.)+"): ', (grimoire.UI / 'icons.js').read_text(), re.M))
        for script in SCRIPTS.values():
            for c in script.all:
                self.assertIn(json.dumps(c), icons)

    def test_a_new_kind_of_event_is_shown_as_text(self):
        ev = grimoire.event({'kind': 'omen', 'day': 1, 'phase': 'day', 'data': {'sign': 'crow'}, 'to': 'public', 'dead': []})
        self.assertIn('crow', ev['text'])

    def test_the_same_batch_on_two_scripts_does_not_collide(self):
        roots = [Path(self.tmp.name) / 'two' / s / 'games' for s in ('bmr', 'sv')]
        for r in roots:
            (r / 'n1' / 'game-01').mkdir(parents=True)
            (r / 'n1' / 'game-01' / 'events.jsonl').write_text('')
        self.assertEqual(set(grimoire.find(roots)), {'bmr-n1-game-01', 'sv-n1-game-01'})

    def test_credentials_are_refused(self):
        with self.assertRaises(SystemExit):
            grimoire.dumps({'text': 'sk-ant-' + 'a' * 20})


if __name__ == '__main__':
    unittest.main()
