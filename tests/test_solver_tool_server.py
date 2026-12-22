"""The seat's tool server (clocktower/solver/tool_server.py), driven over stdio as a child process without any model;
the harness helper that writes its files and flags (clocktower/solver/seat_files.py); a probe's cut; and how the game
keeps each tool seat's files in step with what it has been shown."""
import importlib.util
import json
import os
import select
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.characters import GOOD, TOWNSFOLK
from clocktower.solver import formula, seat_files, tool_server, tracker
from clocktower.solver.engine_feed import seat_claims, seat_view, truth
from clocktower.solver.soundness import evil_bluffs, play
from clocktower.solver.tool_server import MAX_ANSWER, MAX_CALLS, TOOLS, SeatState
from clocktower.solver.tracker import WorldTracker

_GAMES = {}
DEMONS = [{'seat': 'each living', 'demon': True}]
EVIL_TEAMS = [{'seat': 'each', 'alignment': 'evil'}]


def game(players=9):
    """A simulated game (random seats, scripted Storyteller) that lasts at least three days."""
    if players not in _GAMES:
        _GAMES[players] = next(g for g in (play(s, players, biased=True) for s in range(5000, 5200)) if g.day >= 3)
    return _GAMES[players]


def live(events):
    return [e for e in events if e['kind'] != 'game_over']


def dawns(events):
    return [i + 1 for i, e in enumerate(events) if e['kind'] == 'dawn' and e['data']['day'] >= 2]


def question(**args):
    """An ask call with a purpose."""
    return {'purpose': 'test question', **args}


class Server:
    """One tool server process, as Claude Code starts it from the --mcp-config that seat_files builds."""

    def __init__(self, gdir, seat, players, **kw):
        cfg = seat_files.mcp_config(gdir, seat, players, **kw)['mcpServers']['tracker']
        self.p = subprocess.Popen([cfg['command'], *cfg['args']], stdin=subprocess.PIPE, stdout=subprocess.PIPE,
                                  stderr=subprocess.PIPE, cwd=gdir, env={**os.environ, **cfg['env']})
        self.n = 0

    def send(self, msg):
        self.p.stdin.write((msg if isinstance(msg, bytes) else json.dumps(msg).encode()) + b'\n')
        self.p.stdin.flush()

    def read(self):
        ready, _, _ = select.select([self.p.stdout], [], [], 60)
        if not ready:
            raise TimeoutError('no answer from the tool server')
        return json.loads(self.p.stdout.readline())

    def rpc(self, method, params=None):
        self.n += 1
        self.send({'jsonrpc': '2.0', 'id': self.n, 'method': method, 'params': params or {}})
        reply = self.read()
        assert reply['id'] == self.n, reply
        return reply

    def start(self):
        out = self.rpc('initialize', {'protocolVersion': '2025-06-18', 'capabilities': {},
                                      'clientInfo': {'name': 'test', 'version': '0'}})
        self.send({'jsonrpc': '2.0', 'method': 'notifications/initialized'})
        return out

    def call(self, tool, args=None):
        r = self.rpc('tools/call', {'name': tool, 'arguments': {} if args is None else args})['result']
        return r['content'][0]['text'], r['isError']

    def answer(self, tool, args=None):
        text, err = self.call(tool, args)
        assert not err, text
        return json.loads(text)

    def close(self):
        self.p.stdin.close()
        self.p.wait(timeout=30)
        self.p.stdout.close()
        self.p.stderr.close()

    def __enter__(self):
        self.start()
        return self

    def __exit__(self, *exc):
        self.close()


def setup_seat(tmp, players=9, seat=None, cut=None):
    """A game directory with one seat's facts synced up to engine event `cut` (default: the last dawn)."""
    g = game(players)
    evs = live(g.events)
    cut = cut or dawns(evs)[-1]
    t = truth(g.events)
    seat = seat or next(n for n in g.names if t['characters'][n] in TOWNSFOLK)
    gdir = Path(tmp) / 'game'
    seat_files.sync_seat(gdir, seat, evs[:cut])
    return g, gdir, seat, evs[:cut]


def snapshot(folder):
    return {str(p.relative_to(folder)): p.read_bytes() for p in sorted(Path(folder).rglob('*')) if p.is_file()}


def without_worlds(answer):
    """An ask answer without its example worlds (found by the SAT search, so they depend on the solver's history)."""
    return {k: v for k, v in answer.items() if k not in ('example_world', 'counterexample')}


class ProtocolTests(unittest.TestCase):
    def test_initialize_list_and_json_rpc_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            s = Server(gdir, seat, g.names)
            try:
                init = s.start()['result']
                self.assertEqual(init['protocolVersion'], '2025-06-18')
                self.assertEqual(init['capabilities'], {'tools': {'listChanged': False}})
                tools = s.rpc('tools/list')['result']['tools']
                self.assertEqual([t['name'] for t in tools], list(TOOLS))
                self.assertEqual(list(TOOLS), ['ask', 'add_claims', 'withdraw_claim', 'list_claims'])
                for t in tools:
                    self.assertIn('Example', t['description'])
                    self.assertEqual(t['inputSchema']['type'], 'object')
                claim = tools[TOOLS.index('add_claims')]['inputSchema']['properties']['claims']['items']
                self.assertEqual(claim['properties']['seat']['enum'], [p for p in g.names if p != seat])
                self.assertEqual(tools[0]['description'], formula.ask_spec(g.names, seat)['description'])
                self.assertEqual(s.rpc('ping')['result'], {})
                self.assertEqual(s.rpc('resources/list')['error']['code'], -32601)
                s.send(b'{not json')
                self.assertEqual(s.read()['error']['code'], -32700)
                s.send({'jsonrpc': '2.0', 'method': 'notifications/cancelled', 'params': {}})  # no reply
                self.assertEqual(s.rpc('ping')['id'], s.n)
                self.assertEqual(s.rpc('initialize', {'protocolVersion': '1999-01-01'})['result']['protocolVersion'],
                                 '2025-06-18')
            finally:
                s.close()

    def test_the_tool_list_is_the_same_every_turn_and_for_probes(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            lists = []
            for kw in ({}, {}, {'read_only': True}, {'read_only': True, 'upto': [3, 0]}):
                with Server(gdir, seat, g.names, **kw) as s:
                    lists.append(json.dumps(s.rpc('tools/list')['result']))
            self.assertEqual(len(set(lists)), 1)  # part of the cached prompt: must not change during a game


class ToolTests(unittest.TestCase):
    def test_claims_questions_withdrawal_and_a_restart(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            others = [p for p in g.names if p != seat]
            a, b = others[0], others[1]
            folder = seat_files.seat_dir(gdir, seat)
            with Server(gdir, seat, g.names) as s:
                out = s.answer('add_claims', {'claims': [{'seat': a.lower(), 'character': 'the empath'},
                                                         {'seat': f'{b} (dead)', 'info': {'role': 'Chef', 'night': 1,
                                                                                          'number': 0}}]})
                self.assertEqual(out['entered'], [f'#1 {a}: Empath', f'#2 {b}: Chef, night 1, number 0'])
                self.assertEqual(s.answer('list_claims')['claims'], out['entered'])
                which = s.answer('ask', {'purpose': 'What follows?', 'operator': 'which', 'which': DEMONS,
                                         'honest_if_good': ['all']})
                self.assertEqual(which['honest_if_good'], 'all')  # a one-item list means the word
                self.assertEqual(which['purpose'], 'What follows?')
                self.assertIn('combinations', which)
                sober = {'implies': [{'seat': a, 'sober': True}, {'seat': b, 'demon': False}]}
                out = s.answer('ask', question(operator='certain', formula=sober, assume_honest=[b, a]))
                self.assertEqual(out['assuming_honest'], [p for p in g.names if p in (a, b)])
                self.assertEqual(s.answer('withdraw_claim', {'id': '#1', 'reason': 'entered wrongly'})['withdrawn'],
                                 f'#1 {a}: Empath')
                out = s.answer('ask', question(operator='possible', formula={'seat': a, 'demon': True},
                                               assume_honest=[b]))
                self.assertEqual(out['assuming_honest'], [b])
            lines = [json.loads(x) for x in (folder / 'claims.jsonl').read_text().splitlines()]
            self.assertEqual([x['op'] for x in lines], ['add', 'add', 'withdraw'])
            with Server(gdir, seat, g.names) as s:  # a new process (the next turn) rebuilds from the files
                self.assertEqual(s.answer('list_claims')['claims'], [f'#1 {a}: Empath (withdrawn)',
                                                                     f'#2 {b}: Chef, night 1, number 0'])
                self.assertEqual(s.answer('add_claims', {'claims': [{'seat': a, 'character': 'Monk'}]})['entered'],
                                 [f'#3 {a}: Monk'])
                # an admission: the claim stays on file and the admission is that player's statement
                self.assertEqual(s.answer('withdraw_claim', {'id': 3, 'reason': 'admitted false'})['entered'],
                                 f'#4 {a}: says #3 was false')
                self.assertEqual(s.answer('list_claims')['claims'][2:], [f'#3 {a}: Monk', f'#4 {a}: says #3 was false'])
            log = [json.loads(x) for x in (folder / 'tool_calls.jsonl').read_text().splitlines()]
            self.assertEqual([x['tool'] for x in log], ['add_claims', 'list_claims', 'ask', 'ask', 'withdraw_claim',
                                                        'ask', 'list_claims', 'add_claims', 'withdraw_claim',
                                                        'list_claims'])
            for x in log:
                for key in ('time', 'tool', 'arguments', 'answer', 'seconds', 'error', 'events', 'claims'):
                    self.assertIn(key, x)
            self.assertTrue(log[0]['rebuilt'] and log[6]['rebuilt'])
            self.assertFalse(log[1]['rebuilt'])
            self.assertEqual(log[3]['arguments'], question(operator='certain', formula=sober, assume_honest=[b, a]))
            self.assertEqual((log[3]['purpose'], log[3]['for_decision']), ('test question', None))
            with Server(gdir, seat, g.names) as s:  # the admission is rebuilt from the file too
                self.assertEqual(s.answer('list_claims')['claims'][3], f'#4 {a}: says #3 was false')

    def test_malformed_calls_come_back_as_readable_errors(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            other = next(p for p in g.names if p != seat)
            bad = [
                ('nonsense', {}, "unknown tool 'nonsense'; the tools are ask, add_claims, withdraw_claim, list_claims"),
                ('add_claims', {'claims': [{'seat': 'Nobody', 'character': 'Monk'}]}, 'The players are: '),
                ('add_claims', {'claims': [{'seat': other, 'character': 'Wizard'}]}, 'The characters are: '),
                ('add_claims', {'claims': [{'seat': seat, 'character': 'Monk'}]}, 'claims are about other players'),
                ('add_claims', {'claims': [{'seat': other, 'info': {'role': 'Empath', 'night': 30, 'number': 1}}]},
                 'has not been reached'),
                ('add_claims', {'claims': [{'seat': other, 'info': {'role': 'Empath', 'night': 1}}]}, '"number"'),
                ('add_claims', {'claims': []}, 'one or more'),
                ('add_claims', {}, 'one or more'),
                ('withdraw_claim', {'id': 99, 'reason': 'entered wrongly'}, 'list_claims shows the ids'),
                ('ask', question(operator='possible', formula={'seat': 'Nobody', 'demon': True}),
                 '"Nobody" is not a player name'),
                ('ask', question(operator='possible', formula={'seat': other}), 'says nothing about'),
                ('ask', question(operator='possible', formula={'seat': other, 'poisoned': True}), 'needs "night"'),
                ('ask', question(operator='possible'), '"formula" is required'),
                ('ask', question(operator='possible', formula={'seat': other, 'drunk': True},
                                 assume=[{'seat': other, 'sober': True}]), 'Hypotheses go inside the formula'),
                ('ask', [1, 2], 'JSON object'),
                ('ask', {'purpose': 'x', 'operator': 'possible', 'formula': {'seat': other, 'demon': True},
                         'trust': 'good'}, 'unknown argument "trust": "trust" was replaced by two parameters: '
                                           '"honest_if_good"'),
                ('ask', {'operator': 'possible', 'formula': {'seat': other, 'demon': True}}, '"purpose" is required'),
                ('ask', {'purpose': '', 'operator': 'possible', 'formula': {'seat': other, 'drunk': True}},
                 '"purpose" is required'),
                ('ask', question(operator='possible', formula={'seat': other, 'demon': True}, for_decision='Ellis'),
                 '"for_decision" names the decision'),
                ('ask', question(operator='possible', formula={'seat': other, 'demon': True}, assume_honest='all'),
                 '"honest_if_good": "all"'),
                ('withdraw_claim', {'id': 1}, '"reason" is required: "entered wrongly"'),
                ('withdraw_claim', {'id': 1, 'reason': 'oops'}, '"reason" is required'),
                ('list_claims', {'trust': 'good'}, 'unknown argument "trust"'),
            ]
            with Server(gdir, seat, g.names, max_calls=100) as s:
                for tool, args, expect in bad:
                    text, err = s.call(tool, args)
                    self.assertTrue(err, (tool, text))
                    self.assertTrue(text.startswith('Error: '), text)
                    self.assertIn(expect, text, (tool, args))
                    if tool in TOOLS:
                        self.assertIn(f'Example of a valid {tool} call', text)
                    else:
                        self.assertNotIn('Example', text)
                # a batch is entered whole or not at all, and the refusal names the wrong claim and why
                text, err = s.call('add_claims', {'claims': [{'seat': other, 'character': 'Monk'},
                                                             {'seat': other, 'character': 'Wizard'}]})
                self.assertTrue(err)
                self.assertIn('claim 2 of 2 refused: unknown character', text)
                self.assertIn('That claim was: {"seat": "%s", "character": "Wizard"}' % other, text)
                self.assertIn('Nothing from this call was entered', text)
                self.assertEqual(s.answer('list_claims')['claims'], ['none yet'])
                self.assertEqual(s.answer('add_claims', {'claims': [{'seat': other, 'character': 'Monk'}]})['entered'],
                                 [f'#1 {other}: Monk'])
            claims = (seat_files.seat_dir(gdir, seat) / 'claims.jsonl').read_text().splitlines()
            self.assertEqual(len(claims), 1)

    def test_a_batch_is_all_or_nothing_and_a_claim_on_file_is_not_entered_twice(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            a, b, c = [p for p in g.names if p != seat][:3]
            folder = seat_files.seat_dir(gdir, seat)
            mayor = {'seat': a, 'character': 'Mayor'}
            inv = {'seat': b, 'info': {'role': 'Investigator', 'night': 1, 'players': [a, c], 'character': 'Baron'}}
            teams = question(operator='which', which=DEMONS, honest_if_good='all')
            with Server(gdir, seat, g.names, max_calls=100) as s:
                before = s.answer('ask', teams)
                # the third claim is about the seat itself: nothing of the list is entered, and the refusal says why
                text, err = s.call('add_claims', {'claims': [mayor, inv, {'seat': seat, 'character': 'Chef'}]})
                self.assertTrue(err)
                self.assertIn(f'claim 3 of 3 refused: it is about {seat}, who is you; claims are about other players',
                              text)
                self.assertNotIn(f'"seat": "{seat}"', text.split('Example of a valid add_claims call:')[1])
                self.assertEqual(s.answer('list_claims')['claims'], ['none yet'])
                self.assertEqual(s.answer('ask', teams), before)  # the tracker answers as before
                self.assertFalse((folder / 'claims.jsonl').exists())
                # the list sent again without the wrong claim, then once more with one new claim: no duplicates
                out = s.answer('add_claims', {'claims': [mayor, inv]})
                self.assertEqual(out, {'entered': [f'#1 {a}: Mayor', f'#2 {b}: Investigator, night 1, players '
                                                   f'{json.dumps([a, c])}, character "Baron"']})
                swapped = {'seat': b, 'info': {**inv['info'], 'players': [c, a]}}  # the same pair in the other order
                out = s.answer('add_claims', {'claims': [mayor, swapped, {'seat': c, 'character': 'Empath'}, mayor]})
                self.assertEqual(out['entered'], [f'#3 {c}: Empath'])
                self.assertEqual(out['already_on_file'], [f'#1 {a}: Mayor (already on file, not entered again)',
                                                          out['already_on_file'][1],
                                                          f'#1 {a}: Mayor (already on file, not entered again)'])
                self.assertTrue(out['already_on_file'][1].startswith(f'#2 {b}: Investigator'))
                out = s.answer('add_claims', {'claims': [{'seat': a, 'character': 'Soldier'},
                                                         {'seat': a, 'character': 'Soldier'}]})
                self.assertEqual(out, {'entered': [f'#4 {a}: Soldier'],
                                       'already_on_file': ['claim 2 repeats claim 1 of this list (entered once)']})
                # a withdrawn claim made again is a new claim
                s.answer('withdraw_claim', {'id': 1, 'reason': 'entered wrongly'})
                self.assertEqual(s.answer('add_claims', {'claims': [mayor]})['entered'], [f'#5 {a}: Mayor'])
                self.assertEqual(len(s.answer('list_claims')['claims']), 5)
            lines = [json.loads(x) for x in (folder / 'claims.jsonl').read_text().splitlines()]
            self.assertEqual([(x['op'], x['id']) for x in lines],
                             [('add', 1), ('add', 2), ('add', 3), ('add', 4), ('withdraw', 1), ('add', 5)])
            with Server(gdir, seat, g.names) as s:  # the next turn rebuilds from the file: the same claims
                self.assertEqual(s.answer('list_claims')['claims'][0], f'#1 {a}: Mayor (withdrawn)')
                self.assertEqual(s.answer('add_claims', {'claims': [mayor]}),
                                 {'entered': [], 'already_on_file': [f'#5 {a}: Mayor (already on file, not entered '
                                                                     'again)']})

    def test_examples_never_name_the_seat_as_a_claimant_or_as_honest(self):
        from clocktower.game import ALL_NAMES
        for n in (5, 7, 9, 12, 15):
            names = ALL_NAMES[:n]
            for me in names:
                specs = {s['name']: s for s in formula.tool_specs(names, me)}
                self.assertEqual(specs['add_claims'], tracker.claim_tool_specs(names, me)[0])
                for tool in ('add_claims', 'ask'):
                    desc = specs[tool]['description']
                    self.assertNotIn(f'"seat": "{me}", "character"', desc)
                    self.assertNotIn(f'"seat": "{me}", "info"', desc)
                    self.assertNotIn(f'"honest_if_good": ["{me}"]', desc)
                    self.assertNotIn(f'"assume_honest": ["{me}"]', desc)
                    self.assertNotIn(f"{me}'s claims", desc)
                    self.assertNotIn(f'If {me} is honest', desc)
                for param in ('honest_if_good', 'assume_honest'):
                    self.assertNotIn(f'"{me}"', specs['ask']['input_schema']['properties'][param]['description'])
                for tool in tool_server.EXAMPLES:
                    self.assertNotIn(f'"{me}"', tool_server.example(tool, me, names), (n, me, tool))
                    self.assertEqual(tool_server.example(tool, 'Zed', names), tool_server.EXAMPLES[tool])
        # a seat the examples do not name gets them as they always were; the seat they name gets another player
        self.assertIn('{"seat": "Blair", "character": "Empath"}',
                      tracker.claim_tool_specs(ALL_NAMES[:9], 'Drew')[0]['description'])
        self.assertIn('{"seat": "Alex", "character": "Empath"}',
                      tracker.claim_tool_specs(ALL_NAMES[:9], 'Blair')[0]['description'])
        self.assertIn('{"seat": "Ellis", "alignment": "good"}', formula.ask_spec(ALL_NAMES[:9], 'Drew')['description'])
        self.assertIn('{"seat": "Alex", "alignment": "good"}', formula.ask_spec(ALL_NAMES[:9], 'Ellis')['description'])
        self.assertNotIn('Ellis', formula.ask_spec(ALL_NAMES[:9], 'Ellis')['description'].split('Players:')[0])
        self.assertIn('"assume_honest": ["Alex"]', formula.ask_spec(ALL_NAMES[:9], 'Gray')['description'])

    def test_ask_and_the_claim_tools_and_nothing_else(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            other = next(p for p in g.names if p != seat)
            q = question(operator='possible', formula={'seat': other, 'demon': True}, assume_honest=[other])
            with Server(gdir, seat, g.names, max_calls=50) as s:
                for tool in ('check', 'demon_candidates', 'certain_facts'):  # the tracker's own queries are no tools
                    text, err = s.call(tool, {'honest_if_good': 'all', 'assume': [{'seat': other, 'drunk': True}]})
                    self.assertTrue(err)
                    self.assertIn(f"unknown tool '{tool}'; the tools are ask, add_claims, withdraw_claim, list_claims",
                                  text)
                    self.assertNotIn('Example', text)
                s.answer('add_claims', {'claims': [{'seat': other, 'character': 'Empath'}]})
                via_server = s.call('ask', q)
                self.assertFalse(via_server[1], via_server[0])
                # lenient about case and decoration
                lenient = s.call('ask', question(operator='possible', formula={'seat': f'{other.lower()} (dead)',
                                                                               'demon': 'true'}, assume_honest=other))
                self.assertEqual(lenient, via_server)
                text, err = s.call('ask', question(operator='certain', formula={'seat': other, 'charcter': 'Imp'}))
                self.assertTrue(err)
                self.assertIn('did you mean "character"', text)
                self.assertIn('Example of a valid ask call', text)
            # the same answer as formula.ask_text on a tracker built from the same files
            st = SeatState(seat_files.seat_dir(gdir, seat), seat, g.names)
            st.sync()
            self.assertEqual(via_server[0], formula.ask_text(st.tracker, q))
            with Server(gdir, seat, g.names, read_only=True) as s:  # a probe can ask
                self.assertEqual(s.call('ask', q), via_server)
                self.assertTrue(s.call('add_claims', {'claims': [{'seat': other, 'character': 'Monk'}]})[1])
                self.assertEqual(len(s.answer('list_claims')['claims']), 1)
            log = [json.loads(x)
                   for x in (seat_files.seat_dir(gdir, seat) / 'tool_calls.jsonl').read_text().splitlines()]
            self.assertEqual(log[-3]['tool'], 'ask')
            self.assertEqual(log[-3]['arguments'], q)
            self.assertTrue(log[-1]['read_only'])

    def test_a_contingent_formula_gets_its_stories_through_the_server(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            st = SeatState(seat_files.seat_dir(gdir, seat), seat, g.names)
            st.sync()
            q = next(q for q in (question(operator='certain', formula={'seat': p, 'demon': False}) for p in g.names)
                     if not formula.run_ask(st.tracker, q)['certain'])
            with Server(gdir, seat, g.names) as s:
                mine = json.loads(s.call('ask', q)[0])
            self.assertIn('fails_if', formula.tool_specs(g.names, seat)[0]['description'])
            self.assertFalse(mine['certain'])
            self.assertIn('fails_if', mine)
            st = SeatState(seat_files.seat_dir(gdir, seat), seat, g.names)  # a fresh tracker from the same files
            st.sync()
            self.assertEqual(mine['fails_if'], formula.run_ask(st.tracker, q)['fails_if'])
            self.assertEqual(without_worlds(mine), without_worlds(formula.run_ask(st.tracker, q)))

    def test_flags_and_the_command_line(self):
        players = ['Alex', 'Blair', 'Casey', 'Drew', 'Ellis']
        flags = seat_files.cli_flags('/g', 'Blair', players)
        args = json.loads(flags[1])['mcpServers']['tracker']['args']
        self.assertEqual(args, ['-m', 'clocktower.solver.tool_server', '--dir', str(Path('/g/solver/Blair').resolve()),
                                '--seat', 'Blair', '--players', ','.join(players), '--max-calls', str(MAX_CALLS)])
        self.assertEqual(flags[2:], ['--allowedTools', ','.join(f'mcp__tracker__{t}' for t in TOOLS)])
        probe = seat_files.cli_flags('/g', 'Blair', players, read_only=True, upto=[3, 1])
        args = json.loads(probe[1])['mcpServers']['tracker']['args']
        self.assertTrue('--read-only' in args)
        self.assertEqual(args[args.index('--upto') + 1], '3,1')
        self.assertEqual(probe[2:], flags[2:])  # a probe's tool list is the turn's: the cache is reused

    def test_a_seat_cannot_reach_outside_its_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, evs = setup_seat(tmp)
            other = next(p for p in g.names if p != seat)
            seat_files.sync_seat(gdir, other, evs)
            (gdir / 'events.jsonl').write_text('the hidden game log\n')
            before = snapshot(gdir)
            tries = ['../' + other, '/etc/passwd', f'{other}/../../events.jsonl', '../../events.jsonl', '..', '.']
            with Server(gdir, seat, g.names, max_calls=100) as s:
                for x in tries:
                    for tool, args in (('add_claims', {'claims': [{'seat': x, 'character': 'Monk'}]}),
                                       ('ask', question(operator='possible', formula={'seat': other, 'demon': True},
                                                        assume_honest=[x])),
                                       ('ask', question(operator='possible', formula={'seat': x, 'drunk': True})),
                                       ('ask', question(operator='which', which=[{'seat': x, 'demon': True}])),
                                       ('add_claims', {'claims': [{'seat': other, 'info': {'role': 'Undertaker',
                                                                                           'night': 2, 'player': x,
                                                                                           'character': 'Imp'}}]})):
                        text, err = s.call(tool, args)
                        self.assertTrue(err, text)
                        self.assertNotIn('hidden game log', text)
            after = snapshot(gdir)
            mine = f'solver/{seat}/'
            changed = {k for k in set(before) | set(after) if before.get(k) != after.get(k)}
            self.assertEqual({k for k in changed if not k.startswith(mine)}, set())
            self.assertEqual({k for k in changed if k.startswith(mine)}, {mine + 'tool_calls.jsonl'})
            # the server refuses a directory that is not the seat's own, and a seat that is not a player
            for args in (['--dir', str(gdir / 'solver' / other), '--seat', seat],
                         ['--dir', str(gdir), '--seat', seat],
                         ['--dir', str(gdir / 'solver' / '..'), '--seat', '..'],
                         ['--dir', str(gdir / 'solver' / 'Zed'), '--seat', 'Zed']):
                p = subprocess.run([sys.executable, '-m', 'clocktower.solver.tool_server', *args,
                                    '--players', ','.join(g.names)], capture_output=True, text=True, input='')
                self.assertEqual(p.returncode, 2, args)
            with self.assertRaises(ValueError):
                seat_files.seat_dir(gdir, '../' + other)

    def test_read_only_refuses_claims_and_answers_questions(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            other = next(p for p in g.names if p != seat)
            with Server(gdir, seat, g.names) as s:
                s.answer('add_claims', {'claims': [{'seat': other, 'character': 'Monk'}]})
            claims = (seat_files.seat_dir(gdir, seat) / 'claims.jsonl').read_text()
            with Server(gdir, seat, g.names, read_only=True) as s:
                text, err = s.call('add_claims', {'claims': [{'seat': other, 'character': 'Empath'}]})
                self.assertTrue(err)
                self.assertIn('outside the game', text)
                self.assertTrue(s.call('withdraw_claim', {'id': 1, 'reason': 'entered wrongly'})[1])
                self.assertTrue(s.call('withdraw_claim', {'id': 1, 'reason': 'admitted false'})[1])
                self.assertEqual(s.answer('list_claims')['claims'], [f'#1 {other}: Monk'])
                self.assertIn('combinations', s.answer('ask', question(operator='which', which=DEMONS)))
            self.assertEqual((seat_files.seat_dir(gdir, seat) / 'claims.jsonl').read_text(), claims)

    def test_the_calls_of_a_turn_are_capped(self):
        with tempfile.TemporaryDirectory() as tmp:
            g, gdir, seat, _ = setup_seat(tmp)
            with Server(gdir, seat, g.names, max_calls=2) as s:
                self.assertFalse(s.call('list_claims')[1])
                sober = question(operator='possible', formula={'seat': seat, 'drunk': False})
                self.assertFalse(s.call('ask', sober)[1])
                text, err = s.call('list_claims')
                self.assertTrue(err)
                self.assertIn('tool limit for this turn', text)
                self.assertNotIn('Example', text)
            with Server(gdir, seat, g.names, max_calls=2) as s:  # the next turn starts afresh
                self.assertFalse(s.call('list_claims')[1])

    def test_before_the_intro_the_tools_say_so(self):
        with tempfile.TemporaryDirectory() as tmp:
            g = game()
            gdir = Path(tmp) / 'game'
            seat_files.sync_seat(gdir, g.names[0], live(g.events)[:1])  # before the seat's intro
            self.assertFalse((seat_files.seat_dir(gdir, g.names[0]) / 'seat.json').exists())
            with Server(gdir, g.names[0], g.names) as s:
                text, err = s.call('ask', question(operator='which', which=DEMONS))
                self.assertTrue(err)
                self.assertIn('no information yet', text)

    def test_answers_stay_within_the_limit_at_twelve_players(self):
        g = game(12)
        evs = live(g.events)
        t = truth(g.events)
        bluffs = evil_bluffs(g, t)
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / 'game'
            me = next(n for n in g.names if t['characters'][n] in GOOD)
            seat_files.sync_seat(gdir, me, evs[:dawns(evs)[-1]])
            claims = [c for o in g.names if o != me for c in bluffs.get(o) or seat_claims(g.events, o)
                      if c.get('info', {}).get('night', 0) <= evs[dawns(evs)[-1] - 1]['data']['day']]
            others = [p for p in g.names if p != me]
            with Server(gdir, me, g.names, max_calls=40) as s:
                s.answer('add_claims', {'claims': claims})
                for what_if in ({}, {'honest_if_good': 'all'}, {'assume_honest': others[:3]}):
                    for args in (question(operator='which', which=EVIL_TEAMS), question(operator='which', which=DEMONS),
                                 question(operator='certain', formula={'seat': others[0], 'alignment': 'evil'}),
                                 question(operator='possible', formula={'seat': others[1], 'demon': True}),
                                 question(operator='which', which=DEMONS, suppose=[{'executed': others[2]}])):
                        text, err = s.call('ask', {**args, **what_if})
                        self.assertFalse(err, text)
                        self.assertLessEqual(len(text), formula.MAX_ANSWER, (args, what_if))
                        self.assertNotIn('(answer cut', text)
                text, err = s.call('list_claims')
                self.assertFalse(err)
                self.assertLess(len(text), MAX_ANSWER)
            self.assertLess(formula.MAX_ANSWER, MAX_ANSWER)


class HarnessTests(unittest.TestCase):
    def test_every_seat_matches_a_tracker_fed_directly_and_keeps_the_truth(self):
        """The harness feeds a simulated game to every seat (synced at every dawn, claims entered through the
        server after each dawn); each seat's server, started afresh, answers as a WorldTracker fed the same events
        and claims directly (every part of the answer but the example worlds, which depend on the solver's history);
        and the true world stays possible."""
        g = game()
        evs = live(g.events)
        t = truth(g.events)
        bluffs = evil_bluffs(g, t)
        honest = [n for n in g.names if t['characters'][n] in GOOD]
        reports = {n: bluffs.get(n) or seat_claims(g.events, n) for n in g.names}
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / 'game'
            direct, added = {}, {n: set() for n in g.names}
            for cut in dawns(evs):
                night = evs[cut - 1]['data']['day']
                for me in g.names:
                    seat_files.sync_seat(gdir, me, evs[:cut])
                    players, character, view = seat_view(evs[:cut], me)
                    if me not in direct:
                        direct[me] = WorldTracker(players, me, character)
                    tr = direct[me]
                    for e in view[len(tr.events):]:
                        tr.add_event(e)
                    on_file = [json.loads(x) for x in (seat_files.seat_dir(gdir, me) / 'events.jsonl')
                               .read_text().splitlines()]
                    self.assertEqual([{k: v for k, v in e.items() if k != 'src'} for e in on_file], view)
                    new = [c for o in g.names if o != me for c in reports[o]
                           if c.get('info', {}).get('night', 0) <= night and json.dumps(c) not in added[me]]
                    if new:
                        with Server(gdir, me, g.names) as s:
                            s.answer('add_claims', {'claims': new})
                        for c in new:
                            tr.add_claim(c)
                            added[me].add(json.dumps(c))
            last_night = evs[dawns(evs)[-1] - 1]['data']['day']
            # a seat's tracker applies the facts that hold once the game goes on at query time, and is only asked while
            # the game goes on; this game ended at its last dawn, so the seats are asked with the end of the game on
            # file (as a seat would hold it), and the directly fed tracker is live like the server's
            for me in g.names:
                seat_files.sync_seat(gdir, me, g.events)
                tr = direct[me]
                tr.game_goes_on = True
                for e in seat_view(g.events, me)[2][len(tr.events):]:
                    tr.add_event(e)
            for me in g.names:
                tr = direct[me]
                trusted = [n for n in honest if n != me]
                other = next(p for p in g.names if p != me)
                queries = [question(operator='which', which=EVIL_TEAMS, honest_if_good='all'),
                           question(operator='which', which=DEMONS),
                           question(operator='which', which=DEMONS, assume_honest=trusted),
                           question(operator='certain', formula={'seat': other, 'alignment': 'evil'},
                                    honest_if_good='all'),
                           question(operator='possible', formula={'implies': [{'seat': trusted[0], 'sober': True},
                                                                              {'seat': other, 'demon': True}]},
                                    assume_honest=trusted)]
                with Server(gdir, me, g.names, max_calls=20) as s:
                    for args in queries:
                        mine = s.answer('ask', args)
                        theirs = json.loads(formula.ask_text(tr, args))
                        self.assertEqual(without_worlds(mine), without_worlds(theirs), (me, args))
                    # the truth: every seat's character now, with the good seats' reports taken as honest
                    imps = set(t['imps'][:tr.correct.e + 1])
                    now = [{'seat': n, 'character': 'Imp' if n in imps else c} for n, c in t['characters'].items()]
                    for what_if in ({'honest_if_good': 'all'}, {'assume_honest': trusted}, {}):
                        out = s.answer('ask', question(operator='possible', formula={'and': now}, **what_if))
                        self.assertTrue(out['possible'], (me, what_if))
                    demon = t['imps'][tr.correct.e] if tr.correct.e < len(t['imps']) else None
                    if demon:
                        out = s.answer('ask', question(operator='possible', formula={'seat': demon, 'demon': True},
                                                       honest_if_good='all'))
                        self.assertTrue(out['possible'], me)
            self.assertGreater(last_night, 2)

    def test_settling_a_nomination_and_one_event_at_a_time(self):
        g = game()
        evs = live(g.events)
        noms = [i for i, e in enumerate(evs) if e['kind'] == 'nomination' and
                (i + 1 == len(evs) or evs[i + 1]['kind'] != 'virgin')]
        cut = noms[0] + 1  # just after a nomination the Virgin did not answer: a seat's turn may start here
        me = g.names[0]
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / 'game'
            seat_files.sync_seat(gdir, me, evs[:cut])
            on_file = [json.loads(x) for x in (seat_files.seat_dir(gdir, me) / 'events.jsonl').read_text().splitlines()]
            self.assertEqual(on_file[-1]['type'], 'nomination')
            self.assertFalse(on_file[-1]['virgin_execution'])
            self.assertEqual(seat_files.sync_seat(gdir, me, evs[:cut]), 0)  # idempotent
            seat_files.sync_seat(gdir, me, evs)
            by_sync = (seat_files.seat_dir(gdir, me) / 'events.jsonl').read_text()
            gdir2 = Path(tmp) / 'game2'
            for e in evs:
                seat_files.append_event(gdir2, me, e)
            by_event = (seat_files.seat_dir(gdir2, me) / 'events.jsonl').read_text()
            self.assertEqual([json.loads(x)['type'] for x in by_event.splitlines()],
                             [json.loads(x)['type'] for x in by_sync.splitlines()])
            with self.assertRaises(ValueError):
                seat_files.append_event(gdir2, me, evs[3])  # out of order

    def test_a_cut_back_log_rewinds_facts_and_sets_claims_aside(self):
        g = game()
        evs = [dict(e, time=1000.0 + e['seq']) for e in live(g.events)]  # event times we control
        cuts = dawns(evs)
        early, late = cuts[0], cuts[-1]
        me = g.names[0]
        other = g.names[1]
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / 'game'
            folder = seat_files.seat_dir(gdir, me)
            seat_files.sync_seat(gdir, me, evs[:late])
            with Server(gdir, me, g.names) as s:
                s.answer('add_claims', {'claims': [{'seat': other, 'character': 'Monk'}]})
            lines = (folder / 'claims.jsonl').read_text().splitlines()
            first = dict(json.loads(lines[0]), time=evs[early - 1]['time'] - 1, after_events=1)  # before the cut
            (folder / 'claims.jsonl').write_text(json.dumps(first) + '\n' + '\n'.join(lines) + '\n')
            # the game resumes from a checkpoint taken at the early dawn
            seat_files.sync_seat(gdir, me, evs[:early])
            on_file = [json.loads(x) for x in (folder / 'events.jsonl').read_text().splitlines()]
            self.assertEqual([{k: v for k, v in e.items() if k != 'src'} for e in on_file],
                             seat_view(evs[:early], me)[2])
            self.assertEqual(len(list(folder.glob('events.rewound-*.jsonl'))), 1)
            kept = (folder / 'claims.jsonl').read_text().splitlines()
            self.assertEqual([json.loads(x)['time'] for x in kept], [first['time']])
            dropped = [json.loads(x) for x in (folder / 'claims.dropped.jsonl').read_text().splitlines()]
            self.assertEqual(len(dropped), 1)
            self.assertIn('checkpoint', dropped[0]['dropped'])
            with Server(gdir, me, g.names) as s:
                self.assertEqual(s.answer('list_claims')['claims'], [f'#1 {other}: Monk'])
            # a failed attempt's claims are set aside by time; rewind_seat forces the rewind
            self.assertEqual(seat_files.drop_claims_since(folder, 0, 'retried'), 1)
            self.assertEqual((folder / 'claims.jsonl').read_text(), '')
            self.assertGreaterEqual(seat_files.rewind_seat(gdir, me, evs[:early]), 1)

    def test_mcp_config_and_flags(self):
        players = ['Alex', 'Blair', 'Casey', 'Drew', 'Ellis']
        cfg = seat_files.mcp_config('/g', 'Blair', players, read_only=True, max_calls=5)
        server = cfg['mcpServers']['tracker']
        self.assertEqual(server['type'], 'stdio')
        self.assertEqual(server['args'][:2], ['-m', 'clocktower.solver.tool_server'])
        self.assertIn('--read-only', server['args'])
        self.assertEqual(server['args'][server['args'].index('--max-calls') + 1], '5')
        self.assertEqual(server['args'][server['args'].index('--dir') + 1], str(Path('/g/solver/Blair').resolve()))
        self.assertEqual(server['args'][server['args'].index('--players') + 1], 'Alex,Blair,Casey,Drew,Ellis')
        self.assertEqual(server['env']['PYTHONPATH'], str(seat_files.REPO))
        self.assertEqual(seat_files.allowed_tools(), [f'mcp__tracker__{n}' for n in TOOLS])
        flags = seat_files.cli_flags('/g', 'Blair', players)
        self.assertEqual(flags[0], '--mcp-config')
        self.assertEqual(json.loads(flags[1])['mcpServers']['tracker']['command'], server['command'])
        self.assertEqual(flags[2:], ['--allowedTools', ','.join(seat_files.allowed_tools())])
        with self.assertRaises(ValueError):
            seat_files.mcp_config('/g', 'Zed', players)


def others_private_altered(events, me):
    """The engine log with every event `me` was not shown changed: other seats' intros, night information, notices
    and whispers, and the audit events (setup, the Storyteller's choices, other seats' night choices, deaths), while
    the public events and the seat's own events (its own night choices included) stay as they were."""
    out = []
    for e in events:
        e = json.loads(json.dumps(e))
        own = isinstance(e['to'], list) and me in e['to']
        mine = e['kind'] == 'night_choice' and e['data']['player'] == me
        if e['to'] != 'public' and not own and not mine:
            d = e['data']
            if e['kind'] == 'night_choice':
                d['targets'] = [me]  # someone else's choice, aimed elsewhere
            elif e['kind'] == 'setup':
                d['seats'] = [{**s, 'character': 'Imp' if s['name'] == me else 'Saint'} for s in d['seats']]
                d['red_herring'] = me
            elif 'text' in d:
                d['text'] = f'You are {me}. The Demon is {me}. ' + d['text'][::-1]
            else:
                d['altered'] = True
        out.append(e)
    return out


class WiringTests(unittest.TestCase):
    """How the game feeds the tool seats: only what the seat was shown, and a probe stops where it was asked."""

    def answers(self, gdir, seat, players, claims):
        others = [p for p in players if p != seat]
        queries = [('ask', question(operator='which', which=DEMONS)),
                   ('ask', question(operator='which', which=EVIL_TEAMS, honest_if_good='all')),
                   ('ask', question(operator='certain', formula={'seat': others[0], 'alignment': 'evil'},
                                    assume_honest=others[1:3])),
                   ('ask', question(operator='possible', formula={'seat': others[2], 'demon': True})),
                   ('list_claims', {})]
        with Server(gdir, seat, players, max_calls=50) as s:
            if claims:
                s.answer('add_claims', {'claims': claims})
            return [(tool, args, s.call(tool, args)) for tool, args in queries]

    def test_a_seats_tracker_does_not_change_when_other_seats_private_events_change(self):
        g = game()
        evs = live(g.events)
        t = truth(g.events)
        changed = 0
        with tempfile.TemporaryDirectory() as tmp:
            for me in g.names:
                altered = others_private_altered(evs, me)
                changed += sum(a != b for a, b in zip(evs, altered))
                claims = [c for o in g.names if o != me for c in seat_claims(g.events, o)][:6]
                files, answers = [], []
                for k, log in enumerate((evs, altered)):
                    gdir = Path(tmp) / f'{me}-{k}'
                    seat_files.sync_seat(gdir, me, log)
                    folder = seat_files.seat_dir(gdir, me)
                    files.append({n: (folder / n).read_text() for n in ('seat.json', 'events.jsonl')})
                    answers.append(self.answers(gdir, me, g.names, claims))
                self.assertEqual(files[0], files[1], me)
                for a, b in zip(*answers):  # the same files, the same build: the same answers, word for word
                    self.assertEqual(a, b, me)
            self.assertGreater(changed, 50)
            # the control: the same change to what the seat itself was shown (its own intro) does reach its tracker
            me = next(n for n in g.names if t['characters'][n] in TOWNSFOLK)
            mine = f'Your character: {t["characters"][me]} ('
            own = [dict(e, data={'text': e['data']['text'].replace(mine, 'Your character: Saint (')})
                   if e['kind'] == 'intro' and e['to'] == [me] else e for e in evs]
            self.assertNotEqual(own, evs)
            folders = []
            for k, log in enumerate((evs, own)):
                seat_files.sync_seat(Path(tmp) / f'control-{k}', me, log)
                folders.append(seat_files.seat_dir(Path(tmp) / f'control-{k}', me))
            self.assertNotEqual(*[json.loads((f / 'seat.json').read_text())['character'] for f in folders])

    def test_a_probe_with_a_cut_reads_only_the_facts_and_claims_on_file_when_it_was_asked(self):
        g = game()
        evs = live(g.events)
        cuts = dawns(evs)
        teams = question(operator='which', which=EVIL_TEAMS, honest_if_good='all')
        with tempfile.TemporaryDirectory() as tmp:
            gdir = Path(tmp) / 'game'
            me = g.names[0]
            other = g.names[1]
            seat_files.sync_seat(gdir, me, evs[:cuts[0]])
            with Server(gdir, me, g.names) as s:
                s.answer('add_claims', {'claims': [{'seat': other, 'character': 'Monk'}]})
                early = s.answer('ask', teams)
            cut = seat_files.cut(gdir, me)
            self.assertEqual(cut[1], 1)
            # the game goes on while the probe runs: more facts, another claim
            seat_files.sync_seat(gdir, me, evs[:cuts[-1]])
            with Server(gdir, me, g.names) as s:
                s.answer('add_claims', {'claims': [{'seat': other, 'character': 'Empath'}]})
                late = s.answer('ask', teams)
            self.assertGreater(seat_files.cut(gdir, me)[0], cut[0])
            with Server(gdir, me, g.names, read_only=True, upto=cut) as s:
                self.assertEqual(s.answer('list_claims')['claims'], [f'#1 {other}: Monk'])
                self.assertEqual(s.answer('ask', teams), early)
            self.assertNotEqual(early, late)
            with Server(gdir, me, g.names, read_only=True) as s:  # without a cut: everything on file
                self.assertEqual(len(s.answer('list_claims')['claims']), 2)
            self.assertIn('--upto', seat_files.mcp_config(gdir, me, g.names, read_only=True, upto=cut)
                          ['mcpServers']['tracker']['args'])
            with self.assertRaises(ValueError):
                seat_files.mcp_config(gdir, me, g.names, upto=cut)  # a cut is only for the read-only server
            p = subprocess.run([sys.executable, '-m', 'clocktower.solver.tool_server', '--dir',
                                str(seat_files.seat_dir(gdir, me)), '--seat', me, '--players', ','.join(g.names),
                                '--upto', '3,1'], capture_output=True, text=True, input='')
            self.assertEqual(p.returncode, 2)

    def test_the_game_syncs_each_tool_seat_before_every_turn_and_probe(self):
        """A whole game with random seats, every one with the tool: when a seat is asked to act or probed, its
        tracker's facts are exactly what it has been shown so far (seat_view of the log at that moment)."""
        import asyncio
        import random
        from clocktower.agents import RandomSeat
        from clocktower.game import Game
        from clocktower.llm import Reply
        checks = {'act': 0, 'probe': 0}
        test = self

        class Checking:
            def __init__(self, name, game_, names):
                self.name, self.game = name, game_
                self.bot = RandomSeat(name, random.Random(name), names)

            def facts(self):
                folder = seat_files.seat_dir(self.game.out, self.name)
                test.assertTrue((folder / 'seat.json').exists())  # written from the intro, before any turn
                path = folder / 'events.jsonl'  # none yet on a good seat's first night: its intro holds no fact
                on_file = [{k: v for k, v in json.loads(x).items() if k != 'src'}
                           for x in (path.read_text().splitlines() if path.exists() else [])]
                test.assertEqual(on_file, seat_view(self.game.events, self.name)[2], self.name)

            async def act(self, text, request):
                self.facts()
                checks['act'] += 1
                return await self.bot.act(text, request)

            async def probe(self, text, meta):
                self.facts()
                test.assertEqual(meta['solver_cut'], seat_files.cut(self.game.out, self.name))
                checks['probe'] += 1
                return Reply({'say': ''})

        with tempfile.TemporaryDirectory() as tmp:
            names = ['Alex', 'Blair', 'Casey', 'Drew', 'Ellis', 'Frankie', 'Gray']
            g = Game({}, names=names, seed=11, private_beats=1, public_beats=1, max_days=4, out=Path(tmp) / 'game',
                     probes=True)
            g.seats = {n: Checking(n, g, names) for n in names}
            g.solver_seats = set(names)
            result = asyncio.run(g.run())
            self.assertEqual(g.errors, [])  # a failed check inside a turn stops the game as a failed seat
            self.assertTrue(result['winner'] or result['stopped'] == 'stopped after day 4')
            self.assertEqual(sorted(p.name for p in (Path(tmp) / 'game' / 'solver').iterdir()), sorted(names))
        self.assertGreater(checks['act'], 50)
        self.assertGreater(checks['probe'], 7)


if __name__ == '__main__':
    unittest.main()
