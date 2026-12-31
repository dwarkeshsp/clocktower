"""Which games may count for the benchmark (benchmark.py)."""
import argparse
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from clocktower import benchmark, runner

GAME = {'protocol': 'x-1', 'model': 'a', 'good_model': None, 'evil_model': 'b', 'engines': ['abc'], **benchmark.SETTINGS}


class CountsTest(unittest.TestCase):
    def why(self, **changes):
        with mock.patch.object(benchmark, 'FINAL', {'x-1': ('abc', 'abd')}):
            return benchmark.why_not({**GAME, **changes})

    def test_an_api_game_on_the_final_engine_counts(self):
        self.assertEqual(self.why(), '')
        self.assertEqual(self.why(engines=['abc', 'abd']), '')  # both listed: shown to play identically

    def test_test_games_do_not_count_under_the_same_protocol_name(self):
        for changes, reason in (({'engines': ['old']}, 'final engine'), ({'engines': ['abc', 'old']}, 'final engine'),
                                ({'engines': None}, 'no engine'), ({'protocol': 'x-2'}, 'not final'),
                                ({'private_beats': 3}, 'private_beats'), ({'good_effort': 'high'}, 'good_effort'),
                                ({'human': True}, 'person'), ({'model': 'codex:a'}, 'subscription'),
                                ({'evil_model': 'b, cc:a'}, 'subscription'),
                                ({'seat_models': ['Imp:cc:b']}, 'subscription')):
            self.assertIn(reason, self.why(**changes))

    def test_published_games_from_before_fingerprints_still_count(self):
        self.assertEqual(self.why(protocol='v17', engines=None, private_beats=5), '')

    def test_games_from_before_a_rule_was_put_right_do_not_count_on_that_script(self):
        with mock.patch.object(benchmark, 'REPLAYED', {('abc', 'ext')}):
            self.assertIn('rule', self.why(script='ext'))
            self.assertEqual(self.why(script='tb'), '')

    def test_the_old_protocol_keeps_its_own_standard_private_time(self):
        self.assertIn('private_beats', self.why(private_beats=6))
        self.assertIn('private_beats', self.why(protocol='v17', private_beats=4))
        self.assertNotIn('non-standard', self.why(protocol='v17', private_beats=6, public_beats=3, waves=3, max_output_tokens=8000,
                                                   player_effort='high', good_effort='high', evil_effort='high'))
        self.assertIn('conversations', self.why(protocol='v17', private_beats=6, conversations=True))

    def test_an_edit_to_the_engine_changes_the_fingerprint_and_other_code_does_not(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp, 'c')
            shutil.copytree(benchmark.ENGINE, root, ignore=shutil.ignore_patterns('__pycache__'))
            self.assertEqual(benchmark.engine(root), benchmark.engine())
            (root / 'notes.txt').write_text('x')
            self.assertEqual(benchmark.engine(root), benchmark.engine())
            for path in ('prompts.py', 'roles/tb.py', 'seating.py'):
                before = benchmark.engine(root)
                (root / path).write_text('x')
                self.assertNotEqual(benchmark.engine(root), before)

    def test_this_engine_is_final(self):
        self.assertIn(benchmark.engine(), benchmark.FINAL[runner.PROTOCOL], 'an edit to clocktower/engine: see CONTRIBUTING.md')

    def test_a_resumed_game_records_every_engine_it_ran_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            args = argparse.Namespace(**{'characters': None, 'players': '5', 'private_beats': 6, 'public_beats': 3,
                'days': 15, 'waves': 3, 'model': 'random', 'good_model': None, 'evil_model': None, 'effort': 'high',
                'good_effort': None, 'evil_effort': None, 'max_output': 8000, 'flex': False, 'probes': False})
            for e in ('one', 'two', 'two'):
                with mock.patch.object(benchmark, 'engine', lambda e=e: e):
                    runner.build(args, 1, out, runner.Shared(None, None, None))
            self.assertEqual(json.loads((out / 'config.json').read_text())['engines'], ['one', 'two'])


if __name__ == '__main__':
    unittest.main()
