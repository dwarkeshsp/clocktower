"""The Codex route (llm_codex.py) against a fake `codex` program: no usage, no keys.

The fake keeps threads in files as Codex does: one session file per thread, appended to by every turn, a failed one
included, with running token totals. Its replies count the turns the thread holds, so a seat continued from the wrong
point fails the tests. state/plan.json sets what each call does (a list used in order, then 'ok')."""
import asyncio
import contextlib
import io
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from clocktower import benchmark, cli, llm_codex, takeover
from clocktower.llm import (NO_LIMIT, ClaudeConversation, Ledger, LoginError, OpenAIConversation, SeatFailed,
                            conversation)

FAKE = r'''#!PYTHON
import fcntl, json, os, sys, uuid
from pathlib import Path
args, state = sys.argv[1:], Path(os.environ['FAKE_CODEX_STATE'])
out = lambda e: print(json.dumps(e), flush=True)
if args[:2] == ['login', 'status']:
    print((state / 'login').read_text(), file=sys.stderr); sys.exit(0)
if args[:2] == ['debug', 'models']:
    print(json.dumps({'models': [{'slug': 'gpt-6.1-sol', 'tool_mode': 'code_mode_only', 'context_window': 500000,
          'experimental_supported_tools': ['clock'],
          'supported_reasoning_levels': [{'effort': 'low'}, {'effort': 'high'}]}]})); sys.exit(0)
if args == ['exec', '--help']:
    print((state / 'help').read_text()); sys.exit(0)
if args == ['--version']:
    print('codex-cli 0.0.0-fake'); sys.exit(0)
prompt = sys.stdin.read()
with open(state / 'lock', 'w') as lock:
    fcntl.flock(lock, fcntl.LOCK_EX)
    plan = json.loads((state / 'plan.json').read_text()) if (state / 'plan.json').exists() else []
    kind = plan.pop(0) if plan else 'ok'
    (state / 'plan.json').write_text(json.dumps(plan))
    with open(state / 'calls.jsonl', 'a') as f:
        f.write(json.dumps({'argv': args, 'stdin': prompt, 'cwd': os.getcwd(),
                            'env': sorted(k for k in os.environ if k.startswith(('OPENAI_', 'CODEX_')))}) + '\n')
sessions = Path(os.environ['CODEX_HOME']) / 'sessions' / '2026' / '01' / '01'
sessions.mkdir(parents=True, exist_ok=True)
if 'resume' in args:
    tid = args[args.index('resume') + 1]
    path = next(sessions.glob(f'*{tid}.jsonl'))
else:
    tid = str(uuid.uuid4()); path = sessions / f'rollout-x-{tid}.jsonl'
    path.write_text(json.dumps({'type': 'session_meta', 'id': tid}) + '\n')
lines = [json.loads(x) for x in path.read_text().splitlines()]
assert lines[0]['id'] == tid
turns = sum(x['type'] == 'turn' for x in lines); failed = sum(x['type'] == 'failed' for x in lines)
out({'type': 'thread.started', 'thread_id': tid}); out({'type': 'turn.started'})
if kind in ('fail', 'limit'):
    with path.open('a') as f: f.write(json.dumps({'type': 'failed'}) + '\n')
    said = 'high demand, p@example.invalid' if kind == 'fail' else "You've hit your usage limit. Try again at 6:40 AM."
    out({'type': 'error', 'message': said}); out({'type': 'turn.failed', 'error': {'message': said}}); sys.exit(1)
say = 'Claim | none\nPlan | wait' if 'A survey from the game organisers' in prompt else f'{turns} turns, {failed} failed'
reply = json.dumps({'say': say, 'whispers': [], 'nominate': None, 'vote': None, 'targets': [], 'slayer_shot': None})
if kind == 'prose': reply = 'Here you go.'
said = [('user', prompt)] + ([('user', 'EXTRA')] if (Path(os.environ['CODEX_HOME']) / 'AGENTS.md').exists()
                             or kind == 'extra' else [])
with path.open('a') as f:
    for role, text in said:
        f.write(json.dumps({'type': 'response_item', 'payload': {'type': 'message', 'role': role,
                            'content': [{'type': 'input_text', 'text': text}]}}) + '\n')
    f.write(json.dumps({'type': 'turn', 'prompt': prompt}) + '\n')
n = turns + 1
out({'type': 'item.completed', 'item': {'type': 'reasoning', 'text': f'Thinking {n}.'}})
out({'type': 'item.completed', 'item': {'type': 'agent_message', 'text': reply}})
out({'type': 'turn.completed', 'usage': {'input_tokens': 1000 * n, 'cached_input_tokens': 600 * n,
     'cache_write_input_tokens': 100 * n, 'output_tokens': (9000 if kind == 'long' else 50) * n,
     'reasoning_output_tokens': 20 * n}})
'''
SCHEMA = {'type': 'object', 'properties': {'say': {'type': 'string'}}, 'required': ['say'], 'additionalProperties': False}
MODEL = 'codex:gpt-6.1-sol'


class CodexCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.state = self.root / 'state'
        self.state.mkdir()
        (self.state / 'login').write_text('Logged in using ChatGPT')
        (self.state / 'help').write_text(' '.join(llm_codex.NEEDED))
        fake = self.root / 'codex'
        fake.write_text(FAKE.replace('#!PYTHON', '#!' + sys.executable, 1))
        fake.chmod(fake.stat().st_mode | stat.S_IXUSR)
        env = {'CLOCKTOWER_CODEX_BIN': str(fake), 'CLOCKTOWER_CODEX_DIR': str(self.root / 'work'),
               'CODEX_HOME': str(self.root / 'home'), 'CLOCKTOWER_CODEX_HOME': str(self.root / 'games-home'), 'FAKE_CODEX_STATE': str(self.state),
               'OPENAI_API_KEY': 'sk-should-not-pass', 'CODEX_API_KEY': 'sk-should-not-pass'}
        for p in (mock.patch.dict(os.environ, env), mock.patch.dict(llm_codex.LOGINS, clear=True),
                  mock.patch.object(llm_codex, 'RETRY_SECONDS', (0, 0, 0))):
            p.start()
            self.addCleanup(p.stop)
        self.records, self.ledger = [], Ledger(self.root / 'ledger.jsonl', cap=1)

    def conv(self, model=MODEL, **kw):
        return conversation(None, 'You are a "player".', SCHEMA, model=model, label='Alex', ledger=self.ledger,
                            semaphore=NO_LIMIT, on_call=self.records.append, max_tokens=8000, ttl='5m', flex=False,
                            **{'effort': 'high', **kw})

    def send(self, c, text, commit=True):
        return asyncio.run(c.send(text, commit=commit))

    def plan(self, *steps):
        (self.state / 'plan.json').write_text(json.dumps(steps))

    def calls(self):
        return [json.loads(x) for x in (self.state / 'calls.jsonl').read_text().splitlines()]

    def sessions(self):
        return list((self.root / 'games-home').rglob('*.jsonl'))


class CodexRouteTest(CodexCase):
    def test_turns_resume_one_thread_and_record_their_own_tokens(self):
        c = self.conv()
        said = [self.send(c, f'turn {n}').action['say'] for n in range(3)]
        self.assertEqual(said, ['0 turns, 0 failed', '1 turns, 0 failed', '2 turns, 0 failed'])
        self.assertEqual(len(self.sessions()), 1)
        self.assertEqual([x['stdin'] for x in self.calls()], ['turn 0', 'turn 1', 'turn 2'])
        for r in self.records:  # Codex reports running totals; each record holds one turn
            self.assertEqual(r['usage'], {'input_tokens': 300, 'cache_read_input_tokens': 600,
                                          'cache_creation_input_tokens': 100, 'output_tokens': 50,
                                          'output_tokens_details': {'thinking_tokens': 20}})
            self.assertAlmostEqual(r['cost'], (300 * 2 + 600 * .1 + 100 * 2.5 + 50 * 10) / 1e6)
            self.assertEqual(r['billing'], 'subscription')
        self.assertEqual(self.ledger.spent, 0)

    def test_no_key_reaches_codex_and_the_request_is_stripped(self):
        self.send(self.conv(), 'hello')
        call = self.calls()[0]
        self.assertEqual(call['env'], ['CODEX_HOME'])
        self.assertEqual(os.listdir(call['cwd']), [])
        settings = dict(x.split('=', 1) for x in call['argv'] if '=' in x)
        self.assertEqual(Path(json.loads(settings['model_instructions_file'])).read_text(), 'You are a "player".')
        model = json.loads(Path(json.loads(settings['model_catalog_json'])).read_text())['models'][0]
        self.assertEqual((model.get('tool_mode'), model['experimental_supported_tools']), (None, []))
        self.assertEqual(json.loads(Path(call['argv'][call['argv'].index('--output-schema') + 1]).read_text()), SCHEMA)

    def test_a_failed_attempt_leaves_nothing_in_the_seats_history(self):
        c = self.conv()
        self.send(c, 'one')
        self.plan('fail', 'prose', 'ok')
        self.assertEqual(self.send(c, 'two').action['say'], '1 turns, 0 failed')
        self.assertEqual(self.send(c, 'three').action['say'], '2 turns, 0 failed')
        self.assertEqual([r['stop'] for r in self.records], ['end_turn', 'error', 'error', 'end_turn', 'end_turn'])
        self.assertNotIn('p@example.invalid', json.dumps(self.records))

    def test_a_probe_leaves_the_thread_as_it_was(self):
        c = self.conv()
        self.send(c, 'one')
        before = {p: p.read_bytes() for p in self.sessions()}
        self.assertEqual(self.send(c, 'who?', commit=False).action['say'], '1 turns, 0 failed')
        self.assertEqual({p: p.read_bytes() for p in self.sessions()}, before)
        self.assertEqual(self.send(c, 'two').action['say'], '1 turns, 0 failed')

    def test_a_restored_seat_continues_from_its_checkpoint(self):
        c = self.conv()
        self.send(c, 'one')
        saved = json.loads(json.dumps(c.messages))
        self.send(c, 'two')
        d = self.conv()
        d.messages = saved
        self.assertEqual(self.send(d, 'two again').action['say'], '1 turns, 0 failed')
        self.assertEqual(self.send(c, 'three').action['say'], '2 turns, 0 failed')  # the first thread is untouched

    def test_the_users_own_instructions_stay_out_and_the_login_is_shared(self):
        home = self.root / 'home'
        home.mkdir()
        (home / 'AGENTS.md').write_text('personal notes')
        (home / 'auth.json').write_text('{}')
        self.send(self.conv(), 'one')
        games = self.root / 'games-home'
        self.assertEqual((games / 'auth.json').resolve(), (home / 'auth.json').resolve())
        self.assertFalse((games / 'AGENTS.md').exists())
        self.assertFalse((home / 'sessions').exists())
        (games / 'AGENTS.md').write_text('x')
        with self.assertRaisesRegex(LoginError, 'AGENTS.md'):
            llm_codex.game_home()

    def test_text_codex_adds_stops_the_game(self):
        self.plan('extra')
        with self.assertRaisesRegex(SeatFailed, 'text of its own'):
            self.send(self.conv(), 'one')
        self.assertIn('5 characters', self.records[0]['outside_text'])

    def test_the_usage_limit_stops_the_game_at_once(self):
        self.plan('limit')
        with self.assertRaisesRegex(SeatFailed, 'usage limit'):
            self.send(self.conv(), 'one')
        self.assertEqual(len(self.calls()), 1)

    def test_a_turn_past_the_output_ceiling_is_marked(self):
        self.plan('long')
        self.send(self.conv(), 'one')
        self.assertTrue(self.records[0]['over_ceiling'])

    def test_only_a_chatgpt_login_starts_and_its_text_is_not_repeated(self):
        for text in ('Logged in using an API key - sk-abc***xyz', 'Not logged in'):
            (self.state / 'login').write_text(text)
            with self.assertRaises(LoginError) as e:
                llm_codex.login()
            self.assertNotIn('sk-', str(e.exception))

    def test_an_older_codex_is_refused_before_anything_starts(self):
        (self.state / 'help').write_text('--output-schema')
        with self.assertRaisesRegex(LoginError, 'too old.*--effort'):
            llm_codex.login()

    def test_models_and_efforts_codex_lacks_are_refused(self):
        for kw in ({'model': 'codex:gpt-6-sol'}, {'model': 'codex:gpt-9'}, {'effort': 'max'}):
            with self.assertRaises(ValueError):
                self.conv(**kw)

    def test_whole_game(self):
        out = self.root / 'games'
        args = ['run', '--model', MODEL, '--players', '5', '--days', '1', '--seed', '3', '--private-beats', '1',
                '--public-beats', '1', '--waves', '1', '--out', str(out)]
        with mock.patch.object(cli, 'GAMES', self.root / 'ledger'), contextlib.redirect_stdout(io.StringIO()):
            with mock.patch.object(sys, 'argv', ['clocktower', *args]):
                cli.main()
        config = json.loads(next(out.rglob('config.json')).read_text())
        self.assertEqual((config['codex_billing'], config['codex_version']), ('subscription', '0.0.0-fake'))
        self.assertTrue(next(out.rglob('result.json')).exists())


class TakeoverTest(CodexCase):
    """A game that stops partway on the subscription is finished by the API classes, against a stand-in for the API."""

    def play(self, *argv):
        with mock.patch.object(cli, 'GAMES', self.root / 'ledger'), contextlib.redirect_stdout(io.StringIO()):
            cli.main(list(argv))

    def test_the_api_continues_from_the_last_dusk(self):
        out, sent = self.root / 'game', []

        async def request(conv, body):
            sent.append(json.loads(json.dumps(body)))
            reply = json.dumps({'say': 'hello', 'whispers': [], 'nominate': None, 'vote': None, 'targets': [],
                                'slayer_shot': None})
            return {'status': 'completed', 'usage': {'input_tokens': 10, 'output_tokens': 5}, 'output': [
                {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': reply}]}]}
        checkpoint = cli.Game.checkpoint

        async def then_close(game, n, elapsed):  # the computer goes at the second dusk
            await checkpoint(game, n, elapsed)
            if n == 2:
                (out / 'STOP').touch()
        with mock.patch.object(cli.Game, 'checkpoint', then_close):
            self.play('run', '--model', MODEL, '--players', '5', '--days', '2', '--seed', '3', '--private-beats', '1',
                      '--public-beats', '1', '--waves', '1', '--out', str(out))
        result = json.loads((out / 'result.json').read_text())
        self.assertIn('halted', result['stopped'])
        before = len(self.calls())
        with mock.patch.object(OpenAIConversation, '_request', request):
            self.play('takeover', str(out))
        result = json.loads((out / 'result.json').read_text())
        self.assertTrue(result['winner'] or result['stopped'] == 'stopped after day 2')
        self.assertEqual(len(self.calls()), before)  # nothing more went through Codex
        self.assertEqual({b['model'] for b in sent}, {'gpt-6.1-sol'})
        first = sent[0]['input']
        self.assertEqual([m['role'] for m in first[:3]], ['developer', 'user', 'assistant'])
        self.assertIn('You are', first[0]['content'][0]['text'])
        self.assertIn('Thinking 1.', first[-2]['content'][0]['text'])  # the notes, then the new turn
        config = json.loads((out / 'config.json').read_text())
        self.assertEqual(config['model'], 'gpt-6.1-sol')
        self.assertIn('subscription', benchmark.why_not(config))

    def test_a_claude_code_conversation_becomes_an_api_one(self):
        c = ClaudeConversation(None, 'S', SCHEMA, label='A', ledger=self.ledger, semaphore=NO_LIMIT)
        c.messages = [{'role': 'user', 'content': 'one'},
                      {'role': 'assistant', 'session': 's', 'anchor': 'a', 'content': [
                          {'type': 'thinking', 'thinking': 'I am the Imp.'},
                          {'type': 'tool_use', 'id': 't', 'name': 'StructuredOutput', 'input': {'say': 'hi'}}]}]
        self.assertEqual(c.messages[:2], [{'role': 'user', 'content': 'one'},
                                          {'role': 'assistant', 'content': '{"say": "hi"}'}])
        self.assertIn('I am the Imp.', c.messages[2]['content'])

    def test_another_engine_is_refused(self):
        (self.root / 'config.json').write_text(json.dumps({'argv': ['run'], 'engines': ['old'], 'seed': 1}))
        (self.root / 'checkpoint.pkl').touch()
        with self.assertRaisesRegex(SystemExit, 'same commit'):
            takeover.api_argv(self.root)

    def test_a_game_stops_itself_after_the_computer_slept(self):
        times = iter([0, 10, 700])
        asyncio.run(takeover.stop_after_sleep(self.root, every=0, clock=lambda: next(times)))
        self.assertIn('slept for 12 minutes', (self.root / 'STOP').read_text())


class SeatSpecTest(unittest.TestCase):
    def test_a_count_after_a_prefixed_model(self):
        class P:
            def __init__(self, name, evil):
                self.name, self.evil, self.character = name, evil, 'Imp' if evil else 'Chef'

        class G:
            players = [P('A', False), P('B', False), P('C', True)]
        args = mock.Mock(good_model=None, evil_model=None, model='m', effort='high', good_effort=None, evil_effort=None,
                         seat_model=['good:codex:x@low:2', 'evil:cc:y'], seating='teams')
        self.assertEqual(cli.seat_models(G, args, 1),
                         {'A': ('codex:x', 'low'), 'B': ('codex:x', 'low'), 'C': ('cc:y', 'high')})


if __name__ == '__main__':
    unittest.main()
