"""End-to-end smoke tests of the command line with random bots (no API calls, no keys needed)."""
import contextlib
import io
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
# runs a script with python-sat unimportable, as for a user who installed without the solver extra
WITHOUT_SAT = """
import sys
class Block:
    def find_spec(self, name, path=None, target=None):
        if name == 'pysat' or name.startswith('pysat.'):
            raise ImportError('No module named ' + repr(name))
sys.meta_path.insert(0, Block())
"""

from clocktower import cli


def quiet(fn, *args):
    out = io.StringIO()
    with contextlib.redirect_stdout(out):
        result = fn(*args)
    return result, out.getvalue()


class CommandLineTests(unittest.TestCase):
    def test_a_random_bot_game_runs_end_to_end_and_writes_its_logs(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'game'
            quiet(cli.main, ['run', '--model', 'random', '--seed', '7', '--out', str(out), '--no-probes'])
            result = json.loads((out / 'result.json').read_text())
            config = json.loads((out / 'config.json').read_text())
            self.assertIn(result['winner'], ('good', 'evil'))
            self.assertEqual(result['cost'], 0)
            self.assertEqual(config['protocol'], cli.PROTOCOL)
            self.assertEqual(config['players'], 10 + 7 % 3)  # --players 10-12 picks by seed
            self.assertTrue((out / 'events.jsonl').read_text().strip())
            self.assertIn('Night', (out / 'transcript.md').read_text())
            _, text = quiet(cli.main, ['replay', str(out), '--view', 'public'])
            self.assertTrue(text.strip())

    def test_a_side_swapped_batch_plays_both_games_on_one_seed(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / 'batch'
            quiet(cli.main, ['run', '--good-model', 'random', '--evil-model', 'random', '--games', '1', '--swap',
                             '--seed', '11', '--out', str(root), '--no-probes', '--minions', 'Spy'])
            games = sorted(p.name for p in root.iterdir())
            self.assertEqual(games, ['game-01', 'game-01-swap'])
            seeds = {json.loads((root / g / 'config.json').read_text())['seed'] for g in games}
            self.assertEqual(seeds, {11})
            for g in games:
                self.assertEqual(json.loads((root / g / 'config.json').read_text())['minion'], 'Spy')
                self.assertTrue(json.loads((root / g / 'result.json').read_text())['winner'])

    def test_the_logic_tool_needs_cc_models_and_is_refused_before_anything_is_written(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'game'
            for argv in (['--model', 'random', '--good-solver', 'formula'],
                         ['--model', 'claude-haiku-4-5', '--evil-solver', 'formula'],
                         ['--model', 'cc:claude-haiku-4-5', '--good-solver', 'formula', '--seat-model', 'good:random:1']):
                with self.assertRaises(SystemExit) as stop:
                    quiet(cli.main, ['run', '--seed', '1', '--out', str(out), *argv])
                self.assertIn('needs a Claude Code model (cc:', str(stop.exception))
            self.assertFalse(out.exists())
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                quiet(cli.main, ['run', '--model', 'random', '--good-solver', 'solver'])  # only off and formula

    def test_a_game_without_the_tool_runs_without_python_sat_and_the_tool_names_it(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp) / 'game'
            script = WITHOUT_SAT + f"""
from unittest import mock
from pathlib import Path
from clocktower import cli
with mock.patch.object(cli, 'GAMES', Path({tmp!r}) / 'games'):
    cli.main(['run', '--model', 'random', '--seed', '3', '--days', '1', '--no-probes', '--out', {str(out)!r}])
    try:
        cli.main(['run', '--model', 'cc:claude-haiku-4-5', '--good-solver', 'formula', '--out', {tmp!r} + '/tool'])
    except SystemExit as e:
        print('REFUSED:', e)
"""
            done = subprocess.run([sys.executable, '-c', script], cwd=ROOT, capture_output=True, text=True, timeout=300,
                                  env={**os.environ, 'CLOCKTOWER_CLAUDE_BIN': str(Path(tmp) / 'no-claude-here')})
            self.assertEqual(done.returncode, 0, done.stderr)
            self.assertEqual(json.loads((out / 'result.json').read_text())['stopped'], 'stopped after day 1')
            config = json.loads((out / 'config.json').read_text())
            for key in ('good_solver', 'evil_solver', 'good_prompt_sha', 'evil_prompt_sha'):
                self.assertNotIn(key, config)
            self.assertIn('REFUSED: --good-solver formula: the logic tool needs python-sat: pip install python-sat',
                          done.stdout)
            self.assertFalse((Path(tmp) / 'tool').exists())

    def test_a_game_resumes_only_with_the_logic_tool_settings_it_started_with(self):
        with tempfile.TemporaryDirectory() as tmp:
            out = Path(tmp)
            tool = {'good_solver': 'formula', 'evil_solver': 'off'}
            (out / 'config.json').write_text(json.dumps(tool))
            cli.check_resume(out, {})  # no checkpoint: a new game in this folder, whatever it held
            (out / 'checkpoint.pkl').write_bytes(b'')
            cli.check_resume(out, dict(tool))
            for config in ({}, {'good_solver': 'off', 'evil_solver': 'formula'}):
                with self.assertRaises(SystemExit) as stop:
                    cli.check_resume(out, config)
                self.assertIn('--good-solver formula', str(stop.exception))
            (out / 'config.json').write_text(json.dumps({'protocol': cli.PROTOCOL}))  # a game without the tool
            cli.check_resume(out, {})
            with self.assertRaises(SystemExit):
                cli.check_resume(out, tool)

    def test_sim_and_help(self):
        _, text = quiet(cli.main, ['sim', '--games', '3', '--seed', '1'])
        self.assertIn('3 random games', text)
        with self.assertRaises(SystemExit) as done:
            quiet(cli.main, ['--help'])
        self.assertEqual(done.exception.code, 0)


if __name__ == '__main__':
    unittest.main()
