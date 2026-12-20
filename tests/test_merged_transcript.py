"""Tests of clocktower/solver/merged_transcript.py (the transcript with the tool calls put where they were made) on small
made-up game folders. No model is called.

The made-up game: three players, Alex with the tool. Alex's first turn has a discarded attempt with a tool call, then a
used attempt that made three requests to the model but holds only two thinking parts (one request had no thinking);
Alex's second turn has one thinking part per request; Blair's turn has no tool. Alex's tool log also holds a line of a
turn that a resume discarded, with the same tool and arguments as the second turn's call but at another time. With
conversations/Alex.json the placement is exact; without it the first turn says that its placement is not certain.
Nothing under sessions/ may be opened, listed or stat'ed (a game folder may hold one from another tool)."""
import builtins
import contextlib
import io
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

from clocktower.render import render
from clocktower.solver import merged_transcript as M

BASE = 1_800_000_000.0
PLAYERS = ['Alex', 'Blair', 'Casey']


def iso(t):
    return datetime.fromtimestamp(t, timezone.utc).isoformat(timespec='milliseconds')


@contextlib.contextmanager
def no_sessions():
    """Record every open, listing or stat of a path with a sessions/ part (and refuse the opens and listings)."""
    tried = []
    real = {'open': builtins.open, 'io_open': io.open, 'scandir': os.scandir, 'listdir': os.listdir, 'stat': os.stat}

    def guarded(name, refuse=True):
        def inner(path=None, *a, **kw):
            p = os.fspath(path) if isinstance(path, (str, bytes, os.PathLike)) else ''
            p = p.decode() if isinstance(p, bytes) else p
            if 'sessions' in Path(p).parts:
                tried.append(p)
                if refuse:
                    raise PermissionError(f'test: {p} is under sessions/')
            return real[name](path, *a, **kw) if path is not None else real[name](*a, **kw)
        return inner

    with mock.patch('builtins.open', guarded('open')), mock.patch('io.open', guarded('io_open')), \
            mock.patch('os.scandir', guarded('scandir')), mock.patch('os.listdir', guarded('listdir')), \
            mock.patch('os.stat', guarded('stat', refuse=False)):
        yield tried


def ev(seq, t, day, kind, data, to='public', phase='day'):
    return {'seq': seq, 'time': t, 'day': day, 'phase': phase, 'kind': kind, 'data': data, 'to': to, 'dead': []}


def answer(**kw):
    return json.dumps(kw)


ASK_X = {'purpose': 'Can Blair be the Demon?', 'operator': 'possible', 'formula': {'seat': 'Blair', 'demon': True}}
ASK_Y = {'purpose': 'Who can be the Demon?', 'for_decision': 'vote: yes on Blair', 'operator': 'which',
         'which': [{'seat': 'each living', 'demon': True}]}
ASK_Z = {'purpose': 'Is Blair certainly evil?', 'operator': 'certain', 'formula': {'seat': 'Blair', 'alignment': 'evil'}}
CLAIM = {'claims': [{'seat': 'Blair', 'character': 'Slayer'}, {'seat': 'Casey', 'character': 'Monk'}]}

T1_FINAL = 'P1 thought.\n\n\nP2 thought.\n\n'   # two thinking parts for three requests
T2 = 'Q1.\n\n\nQ2.\n\n'                          # two parts for two requests


def records():
    calls = [
        {'label': 'Alex', 'kind': 'beat', 'day': 1, 'beat': 1, 'attempt': 0, 'stop': 'error', 'latency': 10,
         'error': 'no structured reply', 'thinking': 'D1 thought.\n\n', 'output': '',
         'tool_calls': [{'name': 'ask', 'input': ASK_X, 'request': 0, 'result_chars': 10, 'error': False}],
         'requests': [{'tools': ['ask']}]},
        {'label': 'Alex', 'kind': 'beat', 'day': 1, 'beat': 1, 'attempt': 1, 'stop': 'end_turn', 'latency': 20,
         'thinking': T1_FINAL, 'output': '{"say": "hi"}',
         'tool_calls': [{'name': 'add_claims', 'input': CLAIM, 'request': 0, 'result_chars': 10, 'error': False},
                        {'name': 'ask', 'input': ASK_Y, 'request': 1, 'result_chars': 10, 'error': False}],
         'requests': [{'tools': ['add_claims']}, {'tools': ['ask']}, {'tools': ['StructuredOutput']}]},
        {'label': 'Blair', 'kind': 'beat', 'day': 1, 'beat': 1, 'attempt': 0, 'stop': 'end_turn', 'latency': 5,
         'thinking': 'B thought.\n\n', 'output': '{"say": "hello"}'},
        {'label': 'Alex', 'kind': 'beat', 'day': 2, 'beat': 1, 'attempt': 0, 'stop': 'end_turn', 'latency': 15,
         'thinking': T2, 'output': '{"say": "Blair"}',
         'tool_calls': [{'name': 'ask', 'input': ASK_Z, 'request': 0, 'result_chars': 10, 'error': False}],
         'requests': [{'tools': ['ask']}, {'tools': ['StructuredOutput']}]},
    ]
    setup = {'seats': [{'name': 'Alex', 'character': 'Slayer', 'shown': 'Slayer'},
                       {'name': 'Blair', 'character': 'Imp', 'shown': 'Imp'},
                       {'name': 'Casey', 'character': 'Monk', 'shown': 'Monk'}],
             'red_herring': None, 'bluffs': ['Chef', 'Mayor', 'Saint']}
    events = [ev(0, BASE, 0, 'setup', setup, 'audit', 'setup'),
              ev(1, BASE + 1, 1, 'header', {'text': 'Day 1'}),
              ev(2, BASE + 30, 1, 'thinking', {'player': 'Alex', 'kind': 'beat', 'text': T1_FINAL}, 'audit'),
              ev(3, BASE + 31, 1, 'thinking', {'player': 'Blair', 'kind': 'beat', 'text': 'B thought.\n\n'}, 'audit'),
              ev(4, BASE + 32, 1, 'say', {'speaker': 'Alex', 'text': 'hi'}),
              ev(5, BASE + 32, 1, 'say', {'speaker': 'Blair', 'text': 'hello'}),
              ev(6, BASE + 80, 2, 'header', {'text': 'Day 2'}),
              ev(7, BASE + 110, 2, 'thinking', {'player': 'Alex', 'kind': 'beat', 'text': T2}, 'audit'),
              ev(8, BASE + 111, 2, 'say', {'speaker': 'Alex', 'text': 'Blair'})]
    verdict = answer(purpose='x', asked='possible: Blair is the Demon', supposed='none', assuming_honest='none',
                     honest_if_good='none', possible=True, verdict='possible but not certain: true in some possible '
                     'worlds, false in others')
    which = answer(purpose='Who can be the Demon?', asked='which: X is the Demon, for each living player X',
                   supposed='none', assuming_honest='none', honest_if_good='none', combinations=2,
                   answers=[{'true': ['Blair is the Demon']}, {'true': ['Casey is the Demon']}])
    certain = answer(purpose='Is Blair certainly evil?', asked='certain: Blair is evil', supposed='none',
                     assuming_honest='none', honest_if_good='none', certain=True,
                     verdict='certain: true in every possible world')
    tool = [  # Alex's tool log, in the order of time
        {'time': iso(BASE + 5), 'pid': 100, 'call': 1, 'tool': 'ask', 'purpose': ASK_X['purpose'], 'arguments': ASK_X,
         'answer': verdict, 'error': False, 'read_only': False},
        {'time': iso(BASE + 20), 'pid': 101, 'call': 1, 'tool': 'add_claims', 'purpose': None, 'arguments': CLAIM,
         'answer': answer(entered=['#1 Blair: Slayer', '#2 Casey: Monk']), 'error': False, 'read_only': False},
        {'time': iso(BASE + 21), 'pid': 101, 'call': 2, 'tool': 'ask', 'purpose': ASK_Y['purpose'], 'arguments': ASK_Y,
         'answer': which, 'error': False, 'read_only': False},
        {'time': iso(BASE + 40), 'pid': 99, 'call': 1, 'tool': 'ask', 'purpose': ASK_Z['purpose'], 'arguments': ASK_Z,
         'answer': certain, 'error': False, 'read_only': False},  # a turn a resume discarded
        {'time': iso(BASE + 100), 'pid': 102, 'call': 1, 'tool': 'ask', 'purpose': ASK_Z['purpose'],
         'arguments': ASK_Z, 'answer': certain, 'error': False, 'read_only': False},
    ]
    return calls, events, tool


def conversation():
    def tu(name, inp):
        return {'type': 'tool_use', 'id': 'toolu_x', 'name': name, 'input': inp}
    return {'system': 'sys', 'messages': [
        {'role': 'user', 'content': 'turn 1'},
        {'role': 'assistant', 'content': [{'type': 'thinking', 'thinking': 'P1 thought.\n\n'},
                                          tu('mcp__tracker__add_claims', CLAIM), tu('mcp__tracker__ask', ASK_Y),
                                          {'type': 'thinking', 'thinking': 'P2 thought.\n\n'},
                                          tu('StructuredOutput', {'say': 'hi'})]},
        {'role': 'user', 'content': 'turn 2'},
        {'role': 'assistant', 'content': [{'type': 'thinking', 'thinking': 'Q1.\n\n'}, tu('mcp__tracker__ask', ASK_Z),
                                          {'type': 'thinking', 'thinking': 'Q2.\n\n'},
                                          tu('StructuredOutput', {'say': 'Blair'})]}]}


def make_game(root, with_conversation, with_tool=True):
    g = Path(root) / 'game'
    calls, events, tool = records()
    if not with_tool:
        for c in calls:
            c.pop('tool_calls', None)
            c.pop('requests', None)
    (g / 'sessions').mkdir(parents=True)
    (g / 'sessions' / 'Alex.jsonl').write_text('{"planted": "never to be read"}\n')
    (g / 'config.json').write_text(json.dumps({'good_solver': 'formula' if with_tool else 'off', 'evil_solver': 'off'}))
    (g / 'calls.jsonl').write_text(''.join(json.dumps(c) + '\n' for c in calls))
    (g / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
    (g / 'transcript.md').write_text(''.join((render(e, 'omniscient', set(e['dead'])) or '') + '\n' for e in events))
    if with_tool:
        (g / 'solver' / 'Alex').mkdir(parents=True)
        (g / 'solver' / 'Alex' / 'tool_calls.jsonl').write_text(''.join(json.dumps(t) + '\n' for t in tool))
    if with_conversation:
        (g / 'conversations').mkdir()
        (g / 'conversations' / 'Alex.json').write_text(json.dumps(conversation()))
    return g


def index_of(lines, needle, start=0):
    return next(i for i in range(start, len(lines)) if needle in lines[i])


class MergedTranscript(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = self.tmp.name

    def tearDown(self):
        self.tmp.cleanup()

    def build(self, with_conversation):
        g = make_game(self.root, with_conversation)
        with no_sessions() as tried:
            text, game = M.build(g)
        self.assertEqual(tried, [])
        return g, text, game, text.split('\n')

    def common(self, g, text, game, lines):
        # every line of transcript.md is kept, in order
        self.assertTrue(M._contains(lines, (g / 'transcript.md').read_text().split('\n')[:-1]))
        merged = M.merged_tool_calls(game)
        self.assertEqual([m['status'] for m in merged],
                         ['discarded attempt', 'played', 'played', 'in no call record', 'played'])
        self.assertEqual([m['seat_line'] for m in merged], [1, 2, 3, 4, 5])
        self.assertEqual([m['day'] for m in merged], [1, 1, 1, 1, 2])
        self.assertTrue(all(m['player'] == 'Alex' for m in merged))
        # the discarded attempt, marked, before the turn's own thinking, with its call
        d = index_of(lines, '✗ Discarded attempt 1 of 2 of this turn (not used: error: no structured reply)')
        self.assertLess(d, index_of(lines, '💭 Alex: P1 thought.'))
        self.assertIn('✗ 💭 Alex: D1 thought.', lines[d + 1])
        x = index_of(lines, '✗ 🔧 Alex asks the tool [#1]: "Can Blair be the Demon?"')
        self.assertLess(x, index_of(lines, '✗ End of the discarded attempt.'))
        # one line per claim; the question with its purpose, decision, arguments and one-line answer, then folded
        a = index_of(lines, '🔧 Alex enters a claim [#2]: #1 Blair: Slayer')
        self.assertIn('🔧 Alex enters a claim [#2]: #2 Casey: Monk', lines[a + 1])
        y = index_of(lines, '🔧 Alex asks the tool [#3]: "Who can be the Demon?"')
        self.assertIn('for the decision: vote: yes on Blair', lines[y + 1])
        self.assertIn('answer: 2 combinations: Blair is the Demon · Casey is the Demon', '\n'.join(lines[y:y + 6]))
        self.assertIn('<details><summary>The full answer [#3] (solver/Alex/tool_calls.jsonl line 3)</summary>',
                      lines[y:y + 8])
        # the second turn's call is the later line of the two equal ones: the earlier one, of a discarded turn, is
        # listed at the end, outside the game
        z = index_of(lines, '🔧 Alex asks the tool [#5]: "Is Blair certainly evil?"')
        self.assertLess(index_of(lines, '💭 Alex: Q1.'), z)
        self.assertLess(z, index_of(lines, 'Q2.', z))
        tail = index_of(lines, '— Tool calls outside the game as it counted —')
        self.assertLess(z, tail)
        self.assertIn('(in no call record, day 1, ', lines[index_of(lines, 'in no call record, day', tail)])
        self.assertIn('[#4]', '\n'.join(lines[tail:]))
        self.assertNotIn('[#4]', '\n'.join(lines[:tail]))
        self.assertEqual(lines[0], '# game: transcript with the tool calls')
        return a, y

    def test_exact_with_the_conversation(self):
        g, text, game, lines = self.build(True)
        a, y = self.common(g, text, game, lines)
        self.assertEqual(game.stats['placement'], {'conversation': 2, 'split': 0, 'uncertain': 0})
        self.assertNotIn('⚠ The place', text)
        # the conversation shows the true order: the second request (the question) had no thinking
        p1, p2 = index_of(lines, '💭 Alex: P1 thought.'), index_of(lines, 'P2 thought.', y)
        self.assertLess(p1, a)
        self.assertLess(a, y)
        self.assertLess(y, p2)
        self.assertIn('In 2 of them the place of every call is exact', text)

    def test_one_thinking_part_fewer_says_so(self):
        g, text, game, lines = self.build(False)
        a, y = self.common(g, text, game, lines)
        self.assertEqual(game.stats['placement'], {'conversation': 0, 'split': 1, 'uncertain': 1})
        note = index_of(lines, '⚠ The place of the tool calls in this turn\'s thinking is not certain')
        self.assertIn('made 3 requests to the model and its record holds 2 thinking parts, so 1 request had no '
                      'thinking, and the record does not say which', lines[note])
        self.assertEqual(lines[note + 1], '    > 💭 Alex: P1 thought.')
        # shown: the first part before the first request's call, the second before the last request's
        self.assertLess(note, a)
        self.assertLess(a, y)
        self.assertLess(y, index_of(lines, 'P2 thought.', y))
        self.assertEqual(text.count('⚠ The place'), 1)  # the second turn, one part per request, needs no note

    def test_the_files_beside_transcript_md_and_the_command_line(self):
        g = make_game(self.root, True)
        before = {p.name: p.read_bytes() for p in g.iterdir() if p.is_file()}
        with no_sessions() as tried:
            M.write(g)
        self.assertEqual(tried, [])
        text, game = M.build(g)
        self.assertEqual((g / 'transcript-with-tool.md').read_text(), text)
        merged = [json.loads(x) for x in (g / 'tool_calls.jsonl').read_text().splitlines()]
        self.assertEqual(merged, M.merged_tool_calls(game))
        self.assertEqual([m['seat_line'] for m in merged], [1, 2, 3, 4, 5])  # [#n] is line n of this file
        # the game's own files are as they were; only the two files are added
        self.assertEqual({p.name: p.read_bytes() for p in g.iterdir() if p.is_file() and p.name in before}, before)
        self.assertEqual({p.name for p in g.iterdir() if p.is_file()} - set(before),
                         {'transcript-with-tool.md', 'tool_calls.jsonl'})
        # written again (a resumed game ends again): replaced whole, by the command line too
        (g / 'transcript-with-tool.md').write_text('old')
        with no_sessions() as tried, contextlib.redirect_stdout(io.StringIO()):
            self.assertEqual(M.main([str(g)]), 0)
        self.assertEqual(tried, [])
        self.assertEqual((g / 'transcript-with-tool.md').read_text(), text)
        self.assertEqual([p.name for p in g.iterdir() if p.name.endswith('.tmp')], [])

    def test_an_error_is_reported_and_touches_nothing(self):
        g = make_game(self.root, True)
        before = {p.name: p.read_bytes() for p in g.iterdir() if p.is_file()}
        with mock.patch.object(M, 'build', side_effect=KeyError('requests')), \
                contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertIsNone(M.after_game(g))
        self.assertIn('transcript-with-tool.md not written (KeyError', err.getvalue())
        self.assertEqual({p.name: p.read_bytes() for p in g.iterdir() if p.is_file()}, before)

    def test_a_game_without_the_tool(self):
        g = make_game(self.root, False, with_tool=False)
        with self.assertRaises(M.NoTool) as e:
            M.build(g)
        self.assertIn("good_solver 'off'", str(e.exception))
        with contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(M.main([str(g)]), 2)
        self.assertIn('played without the logic tool', err.getvalue())
        self.assertFalse((g / 'transcript-with-tool.md').exists())
        self.assertFalse((g / 'tool_calls.jsonl').exists())

    def test_a_tool_seat_that_never_called(self):
        g = make_game(self.root, False, with_tool=False)
        (g / 'solver' / 'Alex').mkdir(parents=True)
        text, game = M.build(g)
        self.assertIn('No tool call was recorded in this game', text)
        self.assertTrue(M._contains(text.split('\n'), (g / 'transcript.md').read_text().split('\n')[:-1]))

    def test_sessions_is_refused(self):
        with self.assertRaises(PermissionError):
            M._read(self.root, 'sessions/index.json')


class Pieces(unittest.TestCase):
    def test_split_thinking(self):
        for text in ('', 'a\n\n', 'a\n\nb\n\n\nc\n\n', 'a\n\n\nb\n\n\nc\n\n'):
            self.assertEqual('\n'.join(M.split_thinking(text)), text)
        self.assertEqual(len(M.split_thinking('a\n\nb\n\n\nc\n\n')), 2)

    def test_one_line(self):
        self.assertEqual(M.one_line('ask', 'Error: suppose: my_info needs its night to end: add one. Example: {}',
                                    True), 'refused: suppose: my_info needs its night to end: add one.')
        out = json.dumps({'verdict': 'certain: true in every possible world', 'certain': True})
        self.assertEqual(M.one_line('ask', out, False), 'certain: true in every possible world')
        out = json.dumps({'combinations': 1, 'answers': [{'true': []}],
                          'outcomes': [{'after': 'Alex is executed today (day 1)',
                                        'the game goes on: Alex was not the Demon': 'possible with no switch',
                                        'other_teams': {}}]})
        self.assertEqual(M.one_line('ask', out, False), '1 combination: none of them — if Alex is executed today '
                                                        '(day 1): the game goes on: Alex was not the Demon')
        self.assertTrue(M.one_line('ask', json.dumps({'combinations': 3, 'answers': [{'true': ['x' * 500]}]}),
                                   False).endswith('…'))

    def test_pretty_keeps_short_lists_on_one_line(self):
        obj = {'true': ['Alex is evil', 'Blair is evil'], 'long': ['x' * 80, 'y' * 80]}
        text = M.pretty(obj)
        self.assertIn('"true": ["Alex is evil", "Blair is evil"]', text)
        self.assertEqual(json.loads(text), obj)


if __name__ == '__main__':
    unittest.main()
