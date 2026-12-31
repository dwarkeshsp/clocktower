"""The multiplayer table (clocktower/play): lobby rules, seat assignment, whole games played by people through the
API against practice bots, persistence across a restart, spend caps, own-key handling, rate limits and the
HTTP layer. No API calls: AI seats are `random` bots and costs are faked."""
import argparse
import asyncio
import json
import os
import random
import re
import shutil
import subprocess
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path
from unittest import mock

from clocktower.engine.agents import HumanSeat, Request
from clocktower.engine.characters import SCRIPTS
from clocktower.play.check import PlayCheck
from clocktower.engine.game import Game
from clocktower.llm import BudgetExceeded
from clocktower.engine.state import Grimoire
from clocktower.play import server, settings, table
from clocktower.play.server import Hub
from clocktower.play.settings import Settings, redact
from clocktower.play.store import PlayLedger
from clocktower.play.table import RateLimited, Table, assign, clean, evil_seats, run_game

# No test may reach a paid API: the house keys are taken out of the environment for this module (a test
# that needs the server to "have" a key patches in a fake one, with a runner that plays no model).
_SAVED = {}


def setUpModule():
    for k in ('OPENAI_API_KEY', 'ANTHROPIC_API_KEY', 'MY_ANTHROPIC_API_KEY', 'OPENROUTER_API_KEY'):
        if k in os.environ:
            _SAVED[k] = os.environ.pop(k)


def tearDownModule():
    os.environ.update(_SAVED)


KEY = 'sk-ant-api03-' + 'Zq7' * 20  # a fake own key: it must never reach a file


def args(out=None, model='random'):
    return argparse.Namespace(model=model, good_model=None, evil_model=None, seed=7, private_beats=4,
                              public_beats=1, days=15, effort='high', good_effort=None, evil_effort=None,
                              max_output=8000, flex=False, concurrency=0, workspace='x', out=out, cap=None,
                              minions=None, players='10', host='127.0.0.1', port=0)


def wait(cond, timeout=60, step=0.02):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(step)
    return False


def settled(t):
    """Whether the table's game thread has ended. A game is 'over' a moment before its thread saves the table;
    closing the database under that save can crash the interpreter."""
    return wait(lambda: not any(th.name == f'game-{t.id}' and th.is_alive() for th in threading.enumerate()), 30)


def ended(final):
    """The game was played out: somebody won, or nobody had by the last day (random play can stall that long)."""
    return final['reveal']['winner'] in ('good', 'evil') or final['reveal']['reason'].startswith('stopped after day')


def play(t, tokens, rng, until=lambda: False, timeout=90):
    """Answer every pending turn for these people until the game ends or `until()`; returns turns taken."""
    seen, turns, end = {tok: 0 for tok in tokens}, 0, time.time() + timeout
    while t.status == 'playing' and time.time() < end and not until():
        for tok in tokens:
            s = t.state(tok, seen[tok])
            if not s.get('seated'):
                continue
            seen[tok] = s['next']
            for ev in s['events']:  # a seat never sees another's night info or a private whisper
                assert not ev['private'] or ev['kind'] in ('intro', 'info', 'notice', 'whisper'), ev
            p = s['pending']
            if p:
                act = ({'vote': False} if p['kind'] == 'vote' else  # random targets: an Imp stuck on one dead player never ends
                       {'targets': rng.sample(p['options'], min(p['n_targets'], len(p['options'])))})
                if p['kind'] == 'beat' and p['mode'] == 'private':
                    other = next(x['name'] for x in s['players'] if x['name'] != s['me']['seat'])
                    act = {'whispers': [{'to': [other], 'text': 'hello <b>there</b>'}]}
                try:
                    t.act(tok, {'turn': p['turn'], 'action': act})
                    turns += 1
                except ValueError:
                    pass  # the turn passed meanwhile
        time.sleep(0.01)
    return turns


class LobbyTest(unittest.TestCase):
    def test_assign_respects_teams(self):
        chars = ['Imp', 'Poisoner', 'Chef', 'Empath', 'Monk', 'Saint', 'Soldier']
        g = Grimoire([f'P{i}' for i in range(7)], chars)
        for k in range(30):
            seats = assign([('a', 'evil'), ('b', 'good'), ('c', 'any'), ('d', 'evil')], g.players, random.Random(k))
            self.assertEqual(len(set(seats.values())), 4)
            self.assertTrue(g[seats['a']].evil and g[seats['d']].evil)
            self.assertFalse(g[seats['b']].evil)

    def test_problems_count_only(self):
        t = Table(args())
        host = t.join('Host', 'evil', t.host_key)
        t.set_config(host, {'players': 10})
        for i in range(evil_seats(10)):
            t.join(f'E{i}', 'evil')
        self.assertIn('Too many people chose evil', t.problem())
        guest = t.join('Guest', 'good')
        with self.assertRaises(PermissionError):
            t.set_config(guest, {'players': 12})
        t.claim_host(guest)  # anyone may take the host's chair
        t.set_config(guest, {'players': 12})
        lobby = t.lobby(guest)
        self.assertNotIn('team', str(lobby['people']))
        self.assertNotIn(host, json.dumps(lobby))  # nobody sees another person's token (it would show their seat)

    def test_sizes_and_people(self):
        t = Table(args())
        a = t.join('A', 'any')
        for n in (9, 13, 5):
            with self.assertRaises(ValueError):
                t.set_config(a, {'players': n})
        for i in range(11):
            t.join(f'P{i}', 'any')
        with self.assertRaises(ValueError):
            t.join('Thirteenth', 'any')

    def test_input_cleaning(self):
        t = Table(args())
        tok = t.join('  <img src=x onerror=alert(1)>\u0000‮  long name that goes on and on ', 'good')
        name = t.people[tok]['name']
        self.assertLessEqual(len(name), settings.NAME_LEN)
        self.assertNotIn('\u0000', name)
        with self.assertRaises(ValueError):
            t.join(' \u0000 ', 'good')
        a = clean({'say': 'x' * 10_000, 'whispers': [{'to': ['A', 'B', 'C', 'D'], 'text': 'hi\u0007'}, {'to': ['E']}],
                   'vote': 'yes', 'targets': 'Alex', 'nominate': ['x']})
        self.assertEqual(len(a['say']), settings.TEXT_LEN)
        self.assertEqual(a['whispers'], [{'to': ['A', 'B', 'C'], 'text': 'hi'}])
        self.assertIsNone(a['vote'])
        self.assertEqual(a['targets'], [])
        self.assertIsNone(a['nominate'])
        self.assertEqual(clean('nonsense')['whispers'], [])
        self.assertEqual(clean({'say': 'I am\u00a0the Chef'})['say'], 'I am the Chef')

    def test_emoji_only_messages_are_refused_not_dropped(self):
        t = Table(args())
        tok = t.join('Ann', 'good')
        t.people[tok]['seat'], t.dealt, t.status = 'Alex', {tok}, 'playing'
        seat = t.seats['Alex'] = mock.Mock(pending=Request('beat', '', 1, mode='private'))
        with self.assertRaisesRegex(ValueError, 'say it in words'):
            t.act(tok, {'turn': 1, 'action': {'whispers': [{'to': ['Blake'], 'text': '\U0001F44D'}]}})
        seat.submit.assert_not_called()
        t.act(tok, {'turn': 1, 'action': {'whispers': [{'to': ['Blake'], 'text': 'yes \U0001F44D'}]}})
        t.act(tok, {'turn': 1, 'action': {}})  # staying silent is still fine
        self.assertEqual(seat.submit.call_count, 2)


class GameTest(unittest.TestCase):
    def test_two_people_play_a_whole_game(self):
        with tempfile.TemporaryDirectory() as d:
            t = Table(args(d))
            a = t.join('Ann', 'good', t.host_key)
            b = t.join('Bo', 'evil')
            t.start(a)
            turns = play(t, [a, b], random.Random(3))
            self.assertEqual(t.status, 'over', t.error)
            final = t.state(a, 0)
            self.assertTrue(ended(final), final['reveal'])
            people = {s['player'] for s in final['reveal']['seats'] if s['player']}
            self.assertEqual(people, {'Ann', 'Bo'})
            by = {s['player']: s for s in final['reveal']['seats'] if s['player']}
            self.assertFalse(by['Ann']['evil'])
            self.assertTrue(by['Bo']['evil'])
            self.assertGreater(turns, 10)
            self.assertIn('Night 1', t.transcript(a))
            self.assertEqual(len(final['players']), 10)

    def test_people_play_the_other_scripts(self):
        for script in ('bmr', 'sv', 'ecp', 'cat', 'ext'):
            with self.subTest(script), tempfile.TemporaryDirectory() as d:
                t = Table(args(d))
                a = t.join('Ann', 'good', t.host_key)
                b = t.join('Bo', 'evil')
                t.set_config(a, {'script': script})
                t.start(a)
                play(t, [a, b], random.Random(3))
                self.assertEqual(t.status, 'over', t.error)
                final = t.state(a, 0)
                self.assertTrue(ended(final), final['reveal'])
                self.assertTrue({s['character'] for s in final['reveal']['seats']} <= set(SCRIPTS[script].all))
                self.assertEqual(final['script'], script)
                self.assertEqual(t.rules()['script'], SCRIPTS[script].name)
                self.assertIn(SCRIPTS[script].demons[0], t.rules()['text'])

    def test_a_lunatic_sees_what_a_demon_would(self):
        for seed in range(400):
            g = Game({}, seed=seed, script='bmr')
            asyncio.run(g.setup())
            fool = next((p for p in g.g.players if p.character == 'Lunatic'), None)
            if fool:
                break
        view = lambda name: Table.seat_view(g.g, g.starting, name, set(), set())[0]
        mine, demon = view(fool.name), view(g.g.demon().name)
        self.assertEqual((mine['kind'], mine['evil']), ('Demon', True))
        self.assertEqual(mine['known'], dict.fromkeys(fool.memory['minions'], 'Minion'))
        self.assertEqual({k: len(v) for k, v in mine.items() if k in ('known', 'bluffs')},
                         {k: len(v) for k, v in demon.items() if k in ('known', 'bluffs')})
        # nobody who asked for good is made the Lunatic: they would know at once
        for k in range(50):
            self.assertNotEqual(assign([('a', 'good')], g.g.players, random.Random(k))['a'], fool.name)
        good = {p.name for p in g.g.players if not p.evil}  # (unless every good seat is asked for)
        everyone = assign([(i, 'good' if i < len(good) else 'evil') for i in range(len(g.g.players))], g.g.players, random.Random(0))
        self.assertEqual({everyone[i] for i in range(len(good))}, good)


class MarionetteTest(unittest.TestCase):
    def test_a_marionette_sees_nothing_of_the_evil_team(self):
        g = Game({}, seed=3, script='ext', minion='Marionette')
        asyncio.run(g.setup())
        m, demon = g.g.with_character('Marionette'), g.g.demon()
        view = lambda name: Table.seat_view(g.g, g.starting, name, set(), set())[0]
        self.assertEqual((view(m.name)['evil'], view(m.name)['known'], view(m.name)['bluffs']), (False, {}, []))
        self.assertEqual(view(demon.name)['known'][m.name], 'Marionette')
        for q in g.g.players:
            if q.character in g.script.minions and q is not m:
                self.assertNotIn(m.name, view(q.name)['known'])
        for k in range(50):  # nobody who asked for evil is dealt a character who thinks they are good
            self.assertNotEqual(assign([('a', 'evil')], g.g.players, random.Random(k))['a'], m.name)


class PaceTest(unittest.TestCase):
    """What keeps a table with people at it moving: the AI seats' effort, no belief probes, and a page that
    can say how many players the table is waiting on."""

    def test_effort_default_choice_and_what_the_engine_gets(self):
        self.assertEqual(Settings().effort, 'low')
        self.assertEqual(Settings.from_env({}).effort, 'low')
        self.assertEqual(Settings.from_env({'PLAY_EFFORT': 'Medium'}).effort, 'medium')
        self.assertEqual(Settings.from_env({'PLAY_EFFORT': 'nonsense'}).effort, 'low')
        seen = []
        with tempfile.TemporaryDirectory() as d:
            a_ = args(d)
            a_.effort = None  # `python -m clocktower play` with no --effort
            h = Hub(a_, Settings(data_dir=Path(d)), runner=lambda table, cfg: seen.append(cfg) or {})
            t = h.create('x')
            a, b = t.join('Ann', 'good'), t.join('Bo', 'good')
            self.assertEqual(t.config['effort'], 'low')
            self.assertEqual(t.lobby(a)['efforts'], ['low', 'medium', 'high'])
            with self.assertRaises(PermissionError):
                t.set_config(b, {'effort': 'high'})
            with self.assertRaisesRegex(ValueError, 'thinking'):
                t.set_config(a, {'effort': 'max'})
            t.set_config(a, {'effort': 'medium'})
            t.start(a)
            self.assertTrue(wait(lambda: t.status == 'over'))
            self.assertEqual((seen[0]['effort'], seen[0]['probes']), ('medium', False))
            # a table saved before hosts could choose gets the server's default when it is loaded again
            data = t.snapshot()
            del data['config']['effort']
            self.assertEqual(Table.from_snapshot(a_, data, h).config['effort'], 'low')
        self.assertEqual(Table(args()).config['effort'], 'high')  # an explicit --effort wins over the setting

    def test_the_engine_is_given_the_tables_effort(self):
        with tempfile.TemporaryDirectory() as d, mock.patch('clocktower.runner.play_one') as play_one:
            async def fake(a_, seed, out, env, humans=None, serve=None):
                return vars(a_)
            play_one.side_effect = fake
            a_ = args(d)
            a_.effort = None
            t = Table(a_)
            got = run_game(t, {**t.config, 'effort': 'low', 'seed': 1, 'out': str(Path(d) / 'g'), 'probes': False})
            self.assertEqual((got['effort'], got['probes'], got['max_output']), ('low', False, 8000))

    def test_probes_are_off_unless_asked_for(self):
        self.assertFalse(Settings().probes)
        self.assertFalse(Settings.from_env({}).probes)
        self.assertTrue(Settings.from_env({'PLAY_PROBES': '1'}).probes)
        self.assertFalse(Settings.from_env({'PLAY_PROBES': '0'}).probes)

    def test_only_play_changes_the_cli_default_effort(self):
        """The benchmark commands keep --effort low; only `play` leaves it to the play server."""
        from clocktower import cli
        got = {}
        with mock.patch('clocktower.play.server.main', side_effect=lambda a_: got.update(play=a_.effort)), \
                mock.patch.object(cli, 'run_batch', new=lambda a_: got.update(run=a_.effort)), \
                mock.patch.object(cli.asyncio, 'run', new=lambda x: None):
            cli.main(['play'])
            cli.main(['run', '--model', 'random'])
            cli.main(['play', '--effort', 'high'])
        self.assertEqual(got['run'], 'low')
        self.assertEqual(got['play'], 'high')
        with mock.patch('clocktower.play.server.main', side_effect=lambda a_: got.update(play=a_.effort)):
            cli.main(['play'])
        self.assertIsNone(got['play'])

    def test_progress_counts_who_the_table_waits_on(self):
        """While a seat's turn is pending the state says how many seats are being waited on and how many
        have gone this round: counts only, nothing at night, and nothing new arrives until the seat acts."""
        with tempfile.TemporaryDirectory() as d:
            t = Table(args(d))
            a, b = t.join('Ann', 'good', t.host_key), t.join('Bo', 'good')
            t.start(a)
            seen, kinds, end = {a: 0, b: 0}, set(), time.time() + 60
            held = None  # (events seen by Ann, when) while Ann sits on a town-square turn
            while t.status == 'playing' and time.time() < end and not {'beat', 'nominate', 'vote'} <= kinds:
                for tok in (a, b):
                    s = t.state(tok, seen[tok])
                    if not s.get('seated'):
                        continue
                    seen[tok] = s['next']
                    p, g = s['pending'], s['progress']
                    if g:
                        self.assertEqual(set(g), {'kind', 'waiting', 'you', 'done', 'of'})
                        self.assertTrue(all(isinstance(g[k], (int, bool)) for k in ('waiting', 'you', 'done', 'of')), g)
                        self.assertLessEqual(g['done'] + g['waiting'], g['of'])
                    if not p:
                        self.assertFalse(g and g['you'])
                        continue
                    if p['kind'] in ('night', 'ravenkeeper'):
                        self.assertIsNone(g)  # how many players are awake would give characters away
                    else:
                        self.assertEqual((g['kind'], g['you']), (p['kind'], True), g)
                        self.assertGreaterEqual(g['waiting'], 1)
                        if p['mode'] == 'public':  # one person speaks at a time
                            self.assertEqual((g['of'], g['waiting']), (1, 1))
                        kinds.add(p['kind'])
                    if tok == a and p['kind'] == 'beat' and p['mode'] == 'public' and held is None:
                        held = (s['next'], time.time())
                        continue
                    if tok == a and held and time.time() - held[1] < 0.5:
                        self.assertEqual(s['next'], held[0], 'something arrived while the table waited on Ann')
                        continue
                    act = ({'vote': False} if p['kind'] == 'vote' else
                           {'targets': p['options'][:p['n_targets']]} if p['n_targets'] else {'say': 'hello'})
                    try:
                        t.act(tok, {'turn': p['turn'], 'action': act})
                    except ValueError:
                        pass
                time.sleep(0.01)
            self.assertTrue({'beat', 'nominate', 'vote'} <= kinds, kinds)
            self.assertIsNotNone(held)
            self.assertNotIn('Ann', json.dumps(t.state(a, 0)['progress']))
            t.end(a)
            self.assertTrue(wait(lambda: t.status == 'over', 30))
            self.assertIsNone(t.state(a, 0)['progress'])


class StallTest(unittest.TestCase):
    def test_absent_player_and_host_end(self):
        """A player whose page never checks in passes (no stall); the host can end the game early."""
        with tempfile.TemporaryDirectory() as d:
            old, table.AWAY = table.AWAY, 1
            try:
                t = Table(args(d))
                a = t.join('Ann', 'good')
                t.join('Ghost', 'evil')  # never polls
                t.start(a)
                deadline, turns = time.time() + 60, 0
                while t.status == 'playing' and time.time() < deadline and turns < 30:
                    s = t.state(a, 0)
                    p = s.get('pending')
                    if p:
                        t.act(a, {'turn': p['turn'], 'action': {'vote': False} if p['kind'] == 'vote' else {}})
                        turns += 1
                    time.sleep(0.02)
                self.assertGreaterEqual(turns, 30, 'the absent player stalled the game')
                t.end(a)
                self.assertTrue(wait(lambda: t.status == 'over', 30))
                self.assertEqual(t.state(a, 0)['reveal']['reason'], 'The host ended the game.')
            finally:
                table.AWAY = old


def hub(d, runner=None, model='random', **kw):
    s = Settings(data_dir=Path(d), **{'probes': False, **kw})
    return Hub(args(model=model), s, runner=runner, check_key=lambda prov, key: None)


class PersistenceTest(unittest.TestCase):
    def test_game_survives_a_restart(self):
        """Tables, people and the game come back after a restart; the game continues from its last dusk
        and the same links still work."""
        # Human seat assignment has its own unseeded RNG. Fix the seats so this practice game
        # reaches a winner within the day limit, independent of the machine running the test.
        def fixed_seats(people, players, rng):
            return assign(people, players, random.Random(0))

        with tempfile.TemporaryDirectory() as d, mock.patch.object(table, 'assign', side_effect=fixed_seats):
            h1 = hub(d)
            t = h1.create('1.2.3.4')
            a, b = t.join('Ann', 'good'), t.join('Bo', 'any')
            t.start(a)
            rng = random.Random(5)
            # play into day 2, so the game has a checkpoint from a dusk after night 1
            play(t, [a, b], rng, until=lambda: t.game and t.game.day >= 2 and t.game.phase not in ('setup', 'night'))
            self.assertEqual(t.status, 'playing', t.error)
            seat_a, seat_b = t.people[a]['seat'], t.people[b]['seat']
            before = t.state(a, 0)
            self.assertTrue(before['seated'])
            out = Path(t.out)
            self.assertTrue((out / 'checkpoint.pkl').exists())

            # the process dies: halt the old game thread (in a real restart it is simply gone) without
            # letting it record an ending, then clear the halt so the checkpoint can resume
            h1.shutdown()
            (out / 'STOP').touch()
            for seat in list(t.seats.values()):
                seat.submit({})
            self.assertTrue(settled(t))
            (out / 'STOP').unlink()
            h1.store.db.close()

            h2 = hub(d).restore()
            t2 = h2.get(t.id)
            self.assertEqual(t2.status, 'playing')
            self.assertEqual(t2.run, 2)
            self.assertTrue(wait(lambda: t2.game is not None and t2.game.g is not None, 30))
            self.assertEqual(t2.people[a]['seat'], seat_a)  # same seats, same tokens
            self.assertEqual(t2.people[b]['seat'], seat_b)
            after = t2.state(a, 0)
            self.assertEqual(after['me']['character'], before['me']['character'])
            self.assertEqual(after['events'][0]['text'], before['events'][0]['text'])  # history kept
            play(t2, [a, b], rng)
            self.assertEqual(t2.status, 'over', t2.error)
            self.assertIn(t2.state(b, 0)['reveal']['winner'], ('good', 'evil'))
            self.assertTrue(settled(t2))
            h2.store.db.close()

            # a finished game still shows after another restart (from the saved reveal and the logs)
            h3 = hub(d).restore()
            t3 = h3.get(t.id)
            s = t3.state(a, 0)
            self.assertTrue(s['over'] and s['seated'])
            self.assertTrue(t3.lobby(a)['me']['seated'])
            self.assertEqual({x['player'] for x in s['reveal']['seats'] if x['player']}, {'Ann', 'Bo'})
            self.assertGreater(len(s['events']), 50)
            self.assertIn('Night 1', t3.transcript(b))

    def test_own_key_game_pauses_after_restart(self):
        with tempfile.TemporaryDirectory() as d:
            h1 = hub(d, runner=lambda table, cfg: time.sleep(3600))
            t = h1.create()
            a = t.join('Ann', 'good')
            t.set_key(a, 'anthropic', KEY)
            t.set_config(a, {'good_model': 'claude-opus-5-5', 'evil_model': 'claude-opus-5-5'})
            t.start(a)
            self.assertEqual(t.paid_by, 'player')
            h1.store.db.close()
            h2 = hub(d).restore()
            t2 = h2.get(t.id)
            self.assertEqual(t2.status, 'paused')
            self.assertIn('API key again', t2.lobby(a)['error'])
            with self.assertRaises(ValueError):
                t2.resume(a)  # no key yet
            self.assertEqual(t2.keys, {})

    def test_ending_restored_own_key_game_returns_to_lobby(self):
        """Lobby and state must agree, including records ended before this fix was deployed."""
        for legacy_ended in (False, True):
            with self.subTest(legacy_ended=legacy_ended), tempfile.TemporaryDirectory() as d:
                h1 = hub(d)
                t = h1.create()
                token = t.join('Host', 'good')
                t.people[token]['seat'] = 'Alex'
                t.seat_map, t.dealt = {'Alex': token}, {token}
                t.status, t.paid_by = ('over' if legacy_ended else 'playing'), 'player'
                t.save()
                h1.store.db.close()

                h2 = hub(d).restore()
                t2 = h2.get(t.id)
                if not legacy_ended:
                    self.assertEqual(t2.status, 'paused')
                    self.assertTrue(t2.lobby(token)['me']['in_game'])
                    t2.end(token)
                    self.assertNotIn('API key again', t2.error)
                self.assertEqual(t2.status, 'over')
                self.assertFalse(t2.lobby(token)['me']['seated'])
                self.assertFalse(t2.state(token, 0)['seated'])
                h2.store.db.close()

                h3 = hub(d).restore()
                t3 = h3.get(t.id)
                self.assertFalse(t3.lobby(token)['me']['seated'])
                self.assertFalse(t3.state(token, 0)['seated'])
                with mock.patch.object(Table, 'launch'):
                    t3.set_config(token, {'good_model': 'random', 'evil_model': 'random'})
                    t3.start(token)
                self.assertEqual(t3.status, 'playing')
                h3.store.db.close()


class SpendTest(unittest.TestCase):
    def test_free_budget(self):
        """Free games reserve their whole per-game cap, so the day's spend can't pass the daily cap; own-key
        games ignore the free budget but not the cap on games at once."""
        with tempfile.TemporaryDirectory() as d, mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'sk-fake-house-key-000000000000'}):
            h = hub(d, runner=lambda table, cfg: time.sleep(3600), model=None, daily_cap=10.0, game_cap=4.0, max_games=3)
            t1, t2, t3, t4 = (h.create(ip) for ip in 'abcd')
            a, b, c, e = (t.join('P', 'good') for t in (t1, t2, t3, t4))
            self.assertEqual(t1.config['good_model'], 'gpt-6.1-sol')  # the free model by default
            self.assertEqual(t1.payer()[0], 'house')
            with self.assertRaises(ValueError):  # other models need the host's own key
                t1.set_config(a, {'good_model': 'claude-opus-5-5'})
            h.store.add_spend('old', 'g0', 1.0, 'house')    # spent earlier today
            h.store.add_spend('old', 'g0', 100.0, 'player')  # own keys don't count
            h.store.add_spend('old', 'g0', 50.0, 'house')
            h.store.db.execute('UPDATE spend SET time = time - 2 * 86400 WHERE cost = 50.0')  # an earlier day
            t1.start(a)  # 1 + 4 <= 10
            t2.start(b)  # 1 + 4 + 4 <= 10
            with self.assertRaisesRegex(ValueError, 'fully booked'):
                t3.start(c)  # 1 + 8 + 4 > 10
            t1.status = 'over'  # a free game ends: its reserve is released
            t3.start(c)
            t4.set_key(e, 'openai', 'sk-proj-' + 'k' * 40)
            self.assertEqual(t4.payer()[0], 'player')
            t1.status = 'playing'
            with self.assertRaisesRegex(ValueError, 'game slots'):
                t4.start(e)
            t1.status = 'over'
            h.store.add_spend('x', 'y', 9.0, 'house')  # the day's budget is used up
            with self.assertRaisesRegex(ValueError, 'used up'):
                h.admit(t1, 'house')
            self.assertFalse(h.info()['free']['open'])
            t4.start(e)  # an own key still plays

    def test_game_cap(self):
        with tempfile.TemporaryDirectory() as d:
            h = hub(d)
            led = PlayLedger('t', 'g1', 'house', 4.0, h.store)
            led.check()
            led.add(2.5, label='Alex')
            led.add(1.6, label='Alex')
            with self.assertRaises(BudgetExceeded):
                led.check()
            self.assertAlmostEqual(PlayLedger('t', 'g1', 'house', 4.0, h.store).spent, 4.1)  # still counted after a restart
            self.assertAlmostEqual(h.spent_today(), 4.1)
            t = h.create()
            t.paid_by, t.result = 'house', {'stopped': 'budget: this game has spent $4.10 of its $4.00 cap'}
            self.assertEqual(t.reason(None), 'The AI budget for this game ($5) ran out.')


class KeyTest(unittest.TestCase):
    def test_own_key_never_written(self):
        """A host's key lives in memory only: not in the database, the logs, the lobby or any reply."""
        with tempfile.TemporaryDirectory() as d:
            def runner(table, cfg):  # the game runs on the host's key, played here by free bots
                return run_game(table, {**cfg, 'good_model': 'random', 'evil_model': 'random'})
            h = hub(d, runner=runner)
            t = h.create()
            a, b = t.join('Ann', 'good'), t.join('Bo', 'evil')
            with self.assertRaises(PermissionError):
                t.set_key(b, 'anthropic', KEY)  # only the host
            t.set_key(a, 'anthropic', KEY)
            with self.assertRaises(ValueError):
                t.set_key(a, 'anthropic', 'not a key')
            t.set_config(a, {'good_model': 'claude-opus-5-5', 'evil_model': 'claude-fable-5-1'})
            self.assertEqual(t.lobby(a)['keys'], ['anthropic'])
            self.assertEqual(t.lobby(b)['keys'], [])
            t.start(a)
            self.assertEqual(t.paid_by, 'player')
            client = t.client()
            self.assertEqual(client.api_key, KEY)
            self.assertNotIn('anthropic-workspace-id', client.default_headers)  # the house's workspace isn't theirs
            replies = [t.lobby(a), t.lobby(b)]
            play(t, [a, b], random.Random(2))
            self.assertEqual(t.status, 'over', t.error)
            replies += [t.state(a, 0), t.state(b, 0)]
            self.assertNotIn(KEY, json.dumps(replies))
            # a provider's error echoing a masked key is scrubbed from the logs
            ev = Path(t.out) / 'events.jsonl'
            ev.write_text(ev.read_text() + json.dumps({'error': f'Incorrect API key provided: {KEY[:8]}***{KEY[-4:]}'}) + '\n')
            t.scrub()
            self.assertTrue(settled(t))
            h.shutdown()
            h.store.db.close()
            leaks = []
            for f in Path(d).rglob('*'):
                if f.is_file():
                    data = f.read_bytes()
                    if KEY.encode() in data or KEY[:8].encode() + b'***' in data or KEY[-12:].encode() in data:
                        leaks.append(str(f))
            self.assertEqual(leaks, [])
            self.assertIn('[key]', ev.read_text())

    def test_redact(self):
        self.assertEqual(redact(f'bad key {KEY} here', [KEY]), 'bad key [key] here')
        self.assertNotIn('sk-', redact('Incorrect API key provided: sk-proj-abc***wxyz.'))

    def test_payer_rules(self):
        with mock.patch.dict(os.environ, {'OPENAI_API_KEY': 'sk-fake-house-key-000000000000'}):
            t = Table(args(model=None), hub=hub(tempfile.mkdtemp(), model=None))
            a = t.join('A', 'good')
            self.assertEqual(t.payer()[0], 'house')
            t.set_key(a, 'anthropic', KEY)
            t.set_config(a, {'good_model': 'claude-opus-5-5'})  # Claude on the key, GPT-6.1 Sol free: no mixing
            self.assertIn('your own keys', t.problem())
            t.set_config(a, {'evil_model': 'random'})
            self.assertEqual(t.payer()[0], 'player')
            t.set_key(a, 'anthropic', '')  # removing the key puts the table back on what it can play
            self.assertTrue(t.ready(t.config['good_model']))
            self.assertEqual(t.payer()[0], 'house')


class HumanSeatTest(unittest.TestCase):
    def test_a_move_accepted_at_the_deadline_counts(self):
        """The page was told the move was sent, so the timeout may not throw it away."""
        async def go():
            seat, accepted = HumanSeat('Ann', timeout=0.1), []

            def late():  # the loop is busy past the deadline while the web thread submits
                th = threading.Thread(target=lambda: accepted.append(seat.submit({'say': 'hi'}, seat.turn)))
                th.start()
                th.join()
                time.sleep(0.2)
            asyncio.get_running_loop().call_later(0.05, late)
            reply = await seat.act('', Request('beat', '', 1))
            return accepted, reply.action
        self.assertEqual(asyncio.run(go()), ([True], {'say': 'hi'}))

    def test_a_vote_that_times_out_is_a_no(self):
        """An empty vote makes the engine ask again, so the table would wait out the timer twice."""
        seat = HumanSeat('Ann', timeout=0.05)
        self.assertEqual(asyncio.run(seat.act('', Request('vote', '', 1))).action, {'vote': False})
        self.assertEqual(asyncio.run(seat.act('', Request('beat', '', 1))).action, {})


@unittest.skipUnless(shutil.which('node'), 'needs node')
class TablePageTest(unittest.TestCase):
    """The table page's own code (table.js), run in Node against a stub page and scripted server replies."""

    HARNESS = """
const els = {};
const element = () => ({ dataset: {}, children: [], style: { setProperty() {} }, hidden: false, className: '', innerHTML: '',
  classList: { add() {}, remove() {}, toggle() {}, contains: () => false }, setAttribute() {}, removeAttribute() {},
  addEventListener() {}, insertAdjacentHTML() {}, querySelector: () => null, querySelectorAll: () => [], focus() {},
  appendChild(c) { this.children.push(c); }, scrollHeight: 0, scrollTop: 0, clientHeight: 0, offsetHeight: 0 });
const document = { getElementById: (id) => (els[id] ||= element()), createElement: element, querySelectorAll: () => [],
  addEventListener() {}, body: element(), documentElement: element(), title: '' };
const location = { pathname: '/t/abcdef', hash: '', origin: '' }, history = { replaceState() {} }, navigator = {};
const matchMedia = () => ({ matches: true, addEventListener() {} }), getComputedStyle = () => ({ display: 'none' });
const window = { addEventListener() {} }, addEventListener = () => {}, setTimeout = () => 0, clearTimeout = () => {}, setInterval = () => 0;
let localStorage;
"""
    SETUP = """
const names = ['Ann', 'Bo', 'Cy'], shown = () => $('feed').children.filter((e) => !e.hidden).map((e) => e.dataset.cat);
const turn = (n) => n && { turn: n, kind: 'beat', mode: 'private', prompt: '', options: [], words: 150, whisper_words: 150 };
const state = (next, events, pending) => ({ seated: true, game: 'g', run: 1, next, events, pending: turn(pending), over: false,
  players: names.map((name) => ({ name, alive: true, ghost: true })), me: { seat: 'Ann', known: {}, alive: true, character: 'Chef' } });
const whisper = (to) => ({ kind: 'whisper', day: 1, data: { from: 'Ann', to: [to], text: 'hello' } });
api = (path) => (path === 'act' ? act() : Promise.resolve(replies.shift()));
let replies = [], act = () => Promise.resolve({ ok: true });
const poll = (...s) => { replies = s; return pollState(); };
const draft = (to, text) => { T.form.picks = [to]; T.form.text = text; };
const refused = () => { const e = new Error('That turn has passed.'); e.status = 400; return Promise.reject(e); };
const flush = () => new Promise((r) => setImmediate(r));
"""

    def page(self, script):
        js = (server.PAGE / 'table.js').read_text()
        js = js[:js.index('// ---------------------------------------------------------------- turn alerts')]
        js = js.replace('async function api(', 'let api = async function (', 1)
        tail = 'function alertTurn() {}\nfunction renderReveal() {}\n'
        run = f'(async () => {{ {script} }})().then((r) => console.log(JSON.stringify(r)));'
        out = subprocess.run(['node', '-e', self.HARNESS + js + tail + self.SETUP + run], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        return json.loads(out.stdout)

    def test_own_whisper_shows_through_a_filter(self):
        got = self.page("""
            await poll(state(1, [], 1));
            T.who = 'Bo';
            await poll(state(2, [whisper('Bo')], 0));
            const kept = T.who;
            await poll(state(3, [whisper('Cy')], 0));
            const cleared = T.who, both = shown().length;
            T.filter = 'town';
            await poll(state(4, [whisper('Bo')], 0));
            return [kept, cleared, both, T.filter, shown().length];""")
        self.assertEqual(got, ['Bo', None, 2, 'all', 3])

    def test_answering_someone_goes_to_the_whole_conversation(self):
        got = self.page("""
            const ask = (turn, options, n_targets) => { const s = state(1, [], turn); Object.assign(s.pending, { options, n_targets }); s.rounds = 4; return s; };
            await poll(ask(1, ['Cy'], 2));
            const free = [T.form.pickable, T.form.picks, $('dock').innerHTML.includes('Whisper to')];
            draft('Cy', 'for Cy only');
            await poll(ask(2, ['Bo'], 0));
            const reply = [T.form.picks, T.form.text, $('dock').innerHTML.includes('one or two players'), track().length];
            let sent; const post = api; api = (path, body) => { if (path === 'act') sent = body; return post(path); };
            T.form.text = 'hello'; replies = [state(1, [], 0)]; submit(false);
            return [free, reply, sent.action.whispers];""")
        self.assertEqual(got, [[['Cy'], [], True], [['Bo'], '', False, 7], [{'to': ['Bo'], 'text': 'hello'}]])

    def test_whisper_kept_when_the_turn_passes(self):
        got = self.page("""
            await poll(state(1, [], 1));
            draft('Cy', 'half writ');
            await poll(state(1, [], 0));
            const told = $('dock').innerHTML.includes('Your turn passed');
            await poll(state(1, [], 2));
            return [told, T.form.picks, T.form.text, T.form.err.includes('still here'), T.unsent];""")
        self.assertEqual(got, [True, ['Cy'], 'half writ', True, None])

    def test_whisper_kept_when_the_server_refuses_it_late(self):
        got = self.page("""
            await poll(state(1, [], 1));
            draft('Cy', 'too late');
            let refuse; act = () => new Promise((_, no) => { refuse = () => refused().catch(no); });
            submit(false);
            await poll(state(1, [], 2));   // the next turn is on screen before the refusal arrives
            refuse(); await flush();
            return [T.form.picks, T.form.text, T.form.err.includes('still here')];""")
        self.assertEqual(got, [['Cy'], 'too late', True])

    def test_a_delivered_whisper_is_not_offered_again(self):
        got = self.page("""
            await poll(state(1, [], 1));
            draft('Cy', 'got there');
            act = () => Promise.reject(new TypeError('Failed to fetch'));   // the reply was lost, not the move
            submit(false); await flush();
            await poll(state(1, [], 0));
            const kept = T.unsent.unsure;
            await poll(state(2, [whisper('Cy')], 2));
            return [kept, T.unsent, T.form.text];""")
        self.assertEqual(got, [True, None, ''])

    def test_an_unsent_whisper_is_never_offered_to_the_town(self):
        got = self.page("""
            await poll(state(1, [], 1));
            draft('Cy', 'secret');
            const town = state(1, [], 2); town.pending.mode = 'public';
            await poll(town);
            const inTown = T.form.text;
            await poll(state(1, [], 3));
            return [inTown, T.form.text];""")
        self.assertEqual(got, ['', 'secret'])

    def test_countdown_follows_the_servers_clock(self):
        got = self.page("""
            const s = state(1, [], 1), server = Date.now() / 1000 - 3600;   // this device runs an hour fast
            s.now = server; s.pending.deadline = server + 90;
            await poll(s);
            return timerHTML();""")
        self.assertRegex(got, r'>1:(30|29)<')

    def test_a_rewound_game_says_so(self):
        got = self.page("""
            await poll(state(5, [whisper('Bo')], 0));
            const restarted = { ...state(1, [whisper('Bo')], 0), run: 2 };
            await poll(restarted); await poll(restarted); await poll({ ...restarted, events: [] });
            return $('feed').children.map((e) => e.innerHTML.includes('server restarted'));""")
        self.assertEqual(got.count(True), 1)
        self.assertTrue(got[-1])


class ReadsTest(unittest.TestCase):
    def test_what_the_ais_believed(self):
        with tempfile.TemporaryDirectory() as d:
            rows = [{'player': 'Alex', 'team': 'good', 'day': 1, 'players': {'Bo': {'evil': 0.2, 'demon': 0.1, 'character': 'Chef'}}},
                    {'player': 'Alex', 'team': 'good', 'day': 2, 'players': {'Bo': {'evil': 0.6, 'demon': 0.4, 'character': 'Imp'}}},
                    {'player': 'Cy', 'team': 'good', 'day': 2, 'players': {'Bo': {'evil': 0.4, 'demon': 0.2, 'character': None}}},
                    {'player': 'Dee', 'team': 'evil', 'day': 2, 'players': {'Bo': {'evil': 0.9, 'demon': 0.9, 'character': 'x'}}},
                    {'player': 'Bo', 'team': 'good', 'day': 2, 'players': {'Alex': {'evil': 1.0}}}]
            (Path(d) / 'probes.jsonl').write_text(''.join(json.dumps(r) + '\n' for r in rows) + 'not json\n')
            r = table.reads(d, {'Bo'})
            self.assertEqual(set(r), {'Bo'})
            self.assertAlmostEqual(r['Bo']['evil'], 0.5)  # Alex's last read and Cy's; evil seats and humans skipped
            self.assertEqual([b['seat'] for b in r['Bo']['by']], ['Alex', 'Cy'])
            self.assertEqual(table.reads(d, set()), {})


class LimitsTest(unittest.TestCase):
    def test_table_creation_rate_limit(self):
        with tempfile.TemporaryDirectory() as d:
            h = hub(d, tables_per_hour=3)
            for _ in range(3):
                h.create('9.9.9.9')
            with self.assertRaises(RateLimited):
                h.create('9.9.9.9')
            h.create('8.8.8.8')
            h.create('7.7.7.7')
            h.create('6.6.6.6')

    def test_finished_tables_do_not_consume_game_capacity_after_restart(self):
        with tempfile.TemporaryDirectory() as d, mock.patch.object(Table, 'launch'):
            h = hub(d, max_games=1)
            # Fill the old 300-table limit with retained game history.
            for i in range(300):
                archived = h.create(f'old-{i}')
                archived.status, archived.finished = 'over', time.time()
                archived.save()
            h.store.db.close()

            h = hub(d, max_games=1).restore()
            self.addCleanup(h.store.db.close)
            self.assertEqual(len(h.tables), 300)
            self.assertEqual(h.running(), [])
            first, second, paused = (h.create(ip) for ip in ('first', 'second', 'paused'))
            paused.status = 'paused'
            a, b = first.join('A', 'good'), second.join('B', 'good')
            first.start(a)  # saved games, lobbies and paused games consume no running-game slots
            self.assertEqual(h.running(), [first])
            with self.assertRaisesRegex(ValueError, 'game slots'):
                second.start(b)
            first.status = 'over'
            second.start(b)  # finishing a game immediately frees its slot
            self.assertEqual(h.running(), [second])

    def test_bucket(self):
        b = server.Bucket(rate=1, burst=3)
        self.assertEqual([b.allow('ip', 100.0) for _ in range(4)], [True, True, True, False])
        self.assertTrue(b.allow('ip', 101.5))
        self.assertTrue(b.allow('other', 101.5))

    def test_tokens_unguessable(self):
        t = Table(args())
        tokens = {t.join(f'P{i}', 'any') for i in range(10)}
        self.assertEqual(len(tokens), 10)
        self.assertTrue(all(len(x) >= 24 for x in tokens))
        self.assertGreaterEqual(len(t.id), 12)

    def test_idle_tables_close(self):
        with tempfile.TemporaryDirectory() as d:
            h = hub(d, runner=lambda table, cfg: time.sleep(3600), idle_minutes=1, keep_days=1)
            lobby, game, done = h.create('a'), h.create('b'), h.create('c')
            done.status, done.finished = 'over', time.time() - 2 * 86400
            log = Path(d) / 'old-game'
            log.mkdir()
            done.games = [str(log)]
            lobby.join('A', 'good')
            g = game.join('B', 'good')
            game.start(g)
            game.game = mock.Mock(out=Path(d), STOP='STOP')
            later = time.time() + 120
            h.sweep(later)
            self.assertNotIn(lobby.id, h.tables)
            self.assertEqual(game.ended, 'idle')  # a game nobody watches is told to stop (it stops spending)
            self.assertTrue((Path(d) / 'STOP').exists())
            h.sweep(later)
            self.assertNotIn(done.id, h.tables)
            self.assertFalse(log.exists())
            self.assertEqual([x['id'] for x in h.store.load_tables()], [game.id])


class HTTPTest(unittest.TestCase):
    """The real server on a free port: routes, headers, limits, and that the page escapes what people type."""

    @classmethod
    def setUpClass(cls):
        cls.dir = tempfile.TemporaryDirectory()
        cls.hub = hub(cls.dir.name)
        cls.server = server.serve(cls.hub, '127.0.0.1', 0, sweep_every=3600)
        cls.base = f'http://127.0.0.1:{cls.server.server_address[1]}'
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.dir.cleanup()

    def call(self, path, body=None, headers=None, raw=None):
        data = raw if raw is not None else (json.dumps(body).encode() if body is not None else None)
        req = urllib.request.Request(self.base + path, data=data, headers={'Content-Type': 'application/json', **(headers or {})})
        try:
            with urllib.request.urlopen(req) as r:
                return r.status, dict(r.headers), r.read()
        except urllib.error.HTTPError as e:
            return e.code, dict(e.headers), e.read()

    def test_hourly_check_starts_and_ends_a_real_practice_game(self):
        check = PlayCheck(self.base, poll_interval=0.1)
        with mock.patch.object(table, 'assign', side_effect=lambda people, players, rng: assign(people, players, random.Random(0))):
            check.run()
        t = self.hub.get(check.table)
        self.assertEqual(t.status, 'over')
        self.assertEqual(t.ended, 'host')
        self.assertIsNone(t.paid_by)
        self.assertEqual((t.config['good_model'], t.config['evil_model']), ('random', 'random'))
        self.assertTrue(t.state(check.token, 0)['seated'])
        self.assertNotIn(t, self.hub.running())

    def test_flow(self):
        code, _, body = self.call('/healthz')
        self.assertEqual((code, json.loads(body)['ok']), (200, True))
        code, h, page = self.call('/')
        self.assertEqual(code, 200)
        self.assertIn("script-src 'self'", h['Content-Security-Policy'])
        self.assertEqual(h['X-Content-Type-Options'], 'nosniff')
        code, _, page2 = self.call('/t/abcdefgh1234')
        self.assertEqual(page, page2)
        code, _, body = self.call('/api/new', {})
        tid = json.loads(body)['table']
        code, _, body = self.call(f'/api/t/{tid}/join', {'name': '<b onclick=x>hi</b>', 'team': 'good'})
        token = json.loads(body)['token']
        code, _, body = self.call(f'/api/t/{tid}/lobby', headers={'X-Token': token})
        lobby = json.loads(body)
        self.assertTrue(lobby['me']['host'])
        self.assertEqual(lobby['people'][0]['name'], '<b onclick=x>hi</b>')  # JSON: the page escapes it
        self.assertTrue(lobby['links']['friends'].endswith(f'/t/{tid}'))
        self.assertEqual(self.call('/api/t/nosuchtable1/lobby')[0], 404)
        self.assertEqual(self.call(f'/api/t/{tid}/state', headers={'X-Token': 'guess'})[0], 403)
        self.assertEqual(self.call(f'/api/t/{tid}/config', {'players': 15}, {'X-Token': token})[0], 400)
        self.assertEqual(self.call(f'/api/t/{tid}/join', raw=b'x' * 40_000)[0], 413)
        self.assertEqual(self.call(f'/api/t/{tid}/join', raw=b'[1, 2]')[0], 400)
        self.assertEqual(self.call(f'/api/t/{tid}/me', {'name': 'x'}, {'X-Token': token, 'Origin': 'https://evil.example'})[0], 403)
        self.assertEqual(self.call(f'/api/t/{tid}/me', {'name': 'x'}, {'X-Token': token, 'Origin': self.base})[0], 200)
        self.assertEqual(self.call('/../server.py')[0], 404)
        js = self.call('/table.js')[2].decode()
        self.assertIn('const esc', js)

    def test_self_hosted_assets_and_strict_csp(self):
        """The page loads nothing from other hosts and allows no inline styles; its fonts come from table/fonts."""
        _, h, page = self.call('/')
        csp = h['Content-Security-Policy']
        self.assertNotIn('unsafe-inline', csp)
        self.assertNotIn('http', csp)  # no external host (fonts used to come from Google)
        self.assertIn("font-src 'self'", csp)
        self.assertNotIn(b'googleapis', page)
        self.assertNotIn(b' style="', page + self.call('/table.js')[2])  # inline styles would be blocked by the CSP
        for name, ctype in [('/fonts/inter.woff2', 'font/woff2'), ('/fonts/eb-garamond.woff2', 'font/woff2'), ('/fonts/pirata-one.woff', 'font/woff')]:
            code, h, body = self.call(name)
            self.assertEqual((code, h['Content-Type']), (200, ctype), name)
            self.assertGreater(len(body), 1000)
        css = self.call('/table.css')[2].decode()
        for url in re.findall(r'url\((/[^)]+)\)', css):  # every file the stylesheet asks for is served
            self.assertEqual(self.call(url)[0], 200, url)
        self.assertEqual(self.call('/fonts/OFL.txt')[0], 404)  # only the listed types are served

    def test_post_rate_limit(self):
        old, self.hub.posts = self.hub.posts, server.Bucket(1, 5)
        try:
            codes = [self.call('/api/t/nosuchtable1/join', {'name': 'a', 'team': 'good'})[0] for _ in range(8)]
            self.assertIn(429, codes)
        finally:
            self.hub.posts = old


@unittest.skipUnless(shutil.which('node'), 'needs node')
class TablePollTest(unittest.TestCase):
    def test_overlapping_polls_paint_each_event_once(self):
        """submit() polls while the timer's poll is in flight: both ask for the same events, one may paint them."""
        js = (server.PAGE / 'table.js').read_text()
        poll = js[js.index('let tableTimer = null;'):js.index('// ---------------------------------------------------------------- derived')]
        script = """
const painted = [], replies = [], el = { scrollHeight: 0, scrollTop: 0, clientHeight: 0 };
const T = { game: 1, run: 1, since: 5 }, $ = () => el, document = {}, setTimeout = () => 0, clearTimeout = () => {};
const api = () => new Promise((done) => replies.push(done)), addEvent = (ev) => painted.push(ev);
const waitSig = () => '', nop = () => {};
const [renderDock, tickDock, paintTally, renderBar, renderPhase, renderTown, renderBanner] = Array(7).fill(nop);
""" + poll + """
const reply = { seated: true, game: 1, run: 1, next: 6, events: ['whisper'], pending: null };
const polls = [pollState(), pollState()];
replies.forEach((done) => done(reply));
Promise.all(polls).then(() => console.log(JSON.stringify(painted)));
"""
        out = subprocess.run(['node', '-e', script], capture_output=True, text=True, timeout=30)
        self.assertEqual(out.returncode, 0, out.stderr)
        self.assertEqual(json.loads(out.stdout), ['whisper'])


if __name__ == '__main__':
    unittest.main()
