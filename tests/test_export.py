"""The website's data (clocktower/export.py): game records, which games, counts, quotes, secrets, a full build; and the
same pages over local games (clocktower/reader.py)."""
import gzip
import json
import re
import tempfile
import threading
import unittest
import urllib.request
from functools import partial
from http.server import ThreadingHTTPServer
from pathlib import Path
from unittest import mock

from clocktower import benchmark, export, reader

SEATS = [('Alex', 'Imp'), ('Blair', 'Empath'), ('Casey', 'Poisoner'), ('Drew', 'Chef'), ('Ellis', 'Saint')]


def ev(seq, day, phase, kind, data, to='public'):
    return {'seq': seq, 'time': 0, 'day': day, 'phase': phase, 'kind': kind, 'data': data, 'to': to, 'dead': []}


def write_game(d, good='claude-opus-5-5', evil='gpt-6.1-sol', winner='good', **config):
    d.mkdir(parents=True)
    (d / 'config.json').write_text(json.dumps({'good_model': good, 'evil_model': evil, 'protocol': 'v17', **config}))
    models = {n: (evil if c in export.EVIL else good) for n, c in SEATS}
    (d / 'result.json').write_text(json.dumps({'winner': winner, 'reason': 'The Demon is dead.', 'days': 1, 'seed': 7,
                                               'models': models, 'final': dict(SEATS)}))
    events = [
        ev(0, 0, 'setup', 'setup', {'seats': [{'name': n, 'character': c, 'shown': c} for n, c in SEATS],
                                    'bluffs': ['Monk', 'Mayor', 'Slayer'], 'red_herring': None}, 'audit'),
        ev(1, 0, 'setup', 'intro', {'text': 'You are Alex.'}, ['Alex']),
        ev(2, 1, 'night', 'header', {'text': 'Night 1'}),
        ev(3, 1, 'night', 'thinking', {'player': 'Casey', 'kind': 'night', 'text': 'Poison Blair.'}, 'audit'),
        ev(4, 1, 'night', 'night_choice', {'player': 'Casey', 'role': 'Poisoner', 'targets': ['Blair']}, 'audit'),
        ev(5, 1, 'night', 'info', {'text': 'Night 1 — Empath: 2'}, ['Blair']),
        ev(6, 1, 'day', 'header', {'text': 'Day 1'}),
        ev(7, 1, 'day', 'dawn', {'day': 1, 'deaths': [], 'narration': 'Morning.'}),
        ev(8, 1, 'day', 'header', {'text': 'Day 1 · private time 1'}),
        ev(9, 1, 'day', 'thinking', {'player': 'Alex', 'kind': 'beat', 'text': 'Claim Chef.'}, 'audit'),
        ev(10, 1, 'day', 'thinking', {'player': 'Drew', 'kind': 'beat', 'text': 'I will pass.'}, 'audit'),
        ev(11, 1, 'day', 'whisper', {'from': 'Alex', 'to': ['Casey'], 'text': 'I am the Chef, okay?'}, ['Alex', 'Casey']),
        ev(12, 1, 'day', 'header', {'text': 'Day 1 · town square 1'}),
        ev(13, 1, 'day', 'say', {'speaker': 'Blair', 'text': 'Empath 2 here.'}),
        ev(14, 1, 'nominations', 'nominations_open', {}),
        ev(15, 1, 'nominations', 'notice', {'text': '(Your nomination of Alex was not taken.)'}, ['Drew']),
        ev(16, 1, 'nominations', 'nomination', {'nominator': 'Blair', 'nominee': 'Alex', 'text': 'You lied.'}),
        ev(17, 1, 'nominations', 'defense', {'nominee': 'Alex', 'text': 'No.'}),
        ev(18, 1, 'nominations', 'vote', {'voter': 'Blair', 'nominee': 'Alex', 'yes': True, 'ghost': False, 'text': ''}),
        ev(19, 1, 'nominations', 'vote_result', {'nominee': 'Alex', 'votes': 3, 'needed': 3, 'outcome': 'block', 'voters': []}),
        ev(20, 1, 'nominations', 'execution', {'player': 'Alex', 'died': True}),
        ev(21, 1, 'nominations', 'game_over', {'winner': winner, 'reason': 'The Demon is dead.'}),
    ]
    (d / 'events.jsonl').write_text('\n'.join(json.dumps(e) for e in events) + '\n')
    probe = lambda who, alex, alive=True: {'day': 1, 'point': 'nominations', 'player': who, 'team': 'good', 'alive': alive,
                                           'players': {'Alex': {'demon': alex}, 'Casey': {'demon': 0.1}}}
    (d / 'probes.jsonl').write_text('\n'.join(json.dumps(p) for p in [
        probe('Blair', 0.6), probe('Drew', 0.2), probe('Ellis', 0.9, alive=False),
        {'day': 1, 'point': 'nominations', 'player': 'Casey', 'team': 'evil', 'players': {'Alex': {'demon': 1.0}}}]) + '\n')


class ExportGame(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.addCleanup(self.tmp.cleanup)
        write_game(self.root / 'v17/f3-a-v-b/game-01')
        self.g = export.export_game(self.root / 'v17/f3-a-v-b/game-01', 'v17/f3-a-v-b/game-01', 'study')

    def of(self, kind):
        return [e for e in self.g['events'] if e['k'] == kind]

    def test_header_and_seats(self):
        g = self.g
        self.assertEqual((g['good'], g['evil'], g['winner'], g['script']), ('claude-opus-5-5', 'gpt-6.1-sol', 'good', 'tb'))
        self.assertEqual([s['e'] for s in g['seats']], [1, 0, 1, 0, 0])
        self.assertEqual((g['seats'][0]['m'], g['seats'][0]['intro']), ('gpt-6.1-sol', 'You are Alex.'))

    def test_reasoning_travels_with_its_move(self):
        self.assertEqual((self.of('whisper')[0]['t'], self.of('night_choice')[0]['t']), ('Claim Chef.', 'Poison Blair.'))
        self.assertEqual([e['d']['player'] for e in self.of('thinking')], ['Drew'])  # Drew passed, so the thought stands alone

    def test_what_is_secret_says_who_knows(self):
        self.assertEqual(self.of('whisper')[0]['to'], ['Alex', 'Casey'])
        self.assertEqual(self.of('night_choice')[0]['to'], 'audit')
        self.assertNotIn('to', self.of('say')[0])

    def test_bookkeeping_is_left_out(self):
        self.assertFalse(self.of('setup') + self.of('intro') + self.of('notice'))

    def test_beliefs_average_living_good_players(self):
        b = self.g['belief'][0]
        self.assertEqual((b['d'], b['pt'], b['n']), (1, 'nominations', 2))
        self.assertEqual(b['v']['Alex'], 40)  # (60 + 20) / 2: the dead Ellis and the evil Casey don't count

    def test_library_row(self):
        gid = 'v17/f3-a-v-b/game-01'
        row = export.summary(self.g, {gid, gid + '-swap'})
        self.assertEqual((row['demon'], row['minions'], row['players'], row['twin']), ('Imp', ['Poisoner'], 5, gid + '-swap'))
        self.assertIsNone(export.summary(self.g, {gid})['twin'])

    def test_find_quote(self):
        self.assertEqual(export.find_quote(self.g, 'i AM the  chef'), (1, 11, False))
        self.assertEqual(export.find_quote(self.g, 'Claim Chef'), (1, 11, True))
        self.assertEqual(export.find_quote(self.g, 'No.', 17), (1, 17, False))
        self.assertEqual(export.find_quote(self.g, 'never said'), (None, None, False))

    def test_judge_counts_good_players_votes_and_executions(self):
        out = {'votes': {}, 'executions': {}}
        export.judge(self.g, out)
        self.assertEqual(out['votes'], {'claude-opus-5-5': {'innocent': [0, 0], 'guilty': [1, 1]}})
        self.assertEqual(out['executions'], {'1': [1, 1, 0.4]})  # two of the five living players are evil


class Selection(unittest.TestCase):
    def test_groups(self):
        with tempfile.TemporaryDirectory() as t, mock.patch.dict(benchmark.FINAL, v23=('abc',)):
            root = Path(t)
            write_game(root / 'v16/f2-opus48-v-x/game-01', good='claude-opus-4-8')
            write_game(root / 'v16/f2-a-v-b/game-01')
            write_game(root / 'v17/b2-mixA-v-astra/game-01', good='claude-opus-5-5,gpt-5.6-sol', evil='gpt-6-astra')
            write_game(root / 'v17/f3-a-v-b/game-01', winner=None)  # unfinished: left out
            write_game(root / 'v23/l1-a-v-b-bmr/game-01', protocol='v23', engines=['abc'], script='bmr', seating='decoy')
            write_game(root / 'v23/l1-a-v-b-bmr/game-02', protocol='v23', engines=['other'], script='bmr')  # a test version
            self.assertEqual(dict(export.select(root)), {
                'v16/f2-opus48-v-x/game-01': 'unrated', 'v16/f2-a-v-b/game-01': 'study',
                'v17/b2-mixA-v-astra/game-01': 'mixed', 'v23/l1-a-v-b-bmr/game-01': 'scripts'})
            self.assertEqual(export.export_game(root / 'v17/b2-mixA-v-astra/game-01', 'x')['good'], export.MIXED_ID)
            g = export.export_game(root / 'v23/l1-a-v-b-bmr/game-01', 'x')
            self.assertEqual((g['script'], g['seating']), ('bmr', 'decoy'))


class Secrets(unittest.TestCase):
    def test_credentials_are_refused(self):
        for bad in ['sk-ant-api03-abcdefghijklmnop', 'hf_' + 'a' * 30, 'sk-proj-' + 'A' * 30]:
            with self.assertRaises(SystemExit):
                export.check_secrets(f'some text {bad} more', 'x')
        export.check_secrets('a task-oriented sk- discussion', 'x')  # ordinary text passes


class Build(unittest.TestCase):
    def test_build_writes_pages_and_data(self):
        with tempfile.TemporaryDirectory() as t:
            root, out = Path(t) / 'games', Path(t) / 'dist'
            write_game(root / 'v17/f3-a-v-b/game-01')
            write_game(root / 'v17/f3-a-v-b/game-01-swap', winner='evil')
            rows = export.build(root, out)
            self.assertEqual([r['twin'] for r in rows], ['v17/f3-a-v-b/game-01-swap', 'v17/f3-a-v-b/game-01'])
            for page in ('index', 'games', 'game', 'findings', 'about', 'play', 'study'):
                html = (out / f'{page}.html').read_text()
                self.assertIn('<title>', html)
                self.assertIn('The Pandemonium Institute', html)  # the disclaimer is on every page
                self.assertNotIn('{{', html)
            for old in export.MOVED:
                self.assertIn('This page has moved', (out / old).read_text())
            blob = (out / 'data/games/v17--f3-a-v-b--game-01.json.gz').read_bytes()
            self.assertEqual(json.loads(gzip.decompress(blob))['id'], 'v17/f3-a-v-b/game-01')
            study = json.loads((out / 'data/results.json').read_text())['study']
            self.assertEqual(study['pair'], {'claude-opus-5-5|gpt-6.1-sol': [1, 2]})
            self.assertEqual((out / 'CNAME').read_text().strip(), 'clocktowerbench.com')

    def test_links_between_pages_and_to_assets_exist(self):
        with tempfile.TemporaryDirectory() as t:
            out = Path(t)
            export.build_pages(export.SITE / 'src', out, export.site_config())
            for page in out.glob('*.html'):
                for link in re.findall(r'(?:href|src)="(?!https?:|#|data:|\./)([^"?#]+)', page.read_text()):
                    self.assertTrue((out / link.lstrip('/')).exists(), f'{page.name} links to {link}')

    def test_every_character_has_an_icon(self):
        icons = (export.SITE / 'src/assets/icons.js').read_text()
        for name in export.characters.ABILITY:
            self.assertTrue(re.search(rf"""['"]?{re.escape(name)}['"]?:""", icons.replace("\\'", "'")), name)


class Reader(unittest.TestCase):
    def test_local_games_finished_and_live(self):
        with tempfile.TemporaryDirectory() as t:
            root = Path(t) / 'mine'
            write_game(root / 'first/game-01', script='bmr')
            write_game(root / 'first/game-02')
            (root / 'first/game-02/result.json').unlink()  # still being played
            reader.pages(Path(t) / 'pages')
            handler = partial(reader.Handler, roots=[root], directory=str(Path(t) / 'pages'))
            with ThreadingHTTPServer(('127.0.0.1', 0), handler) as server:
                threading.Thread(target=server.serve_forever, daemon=True).start()
                get = lambda path: urllib.request.urlopen(f'http://127.0.0.1:{server.server_address[1]}{path}').read()
                self.assertEqual({r['id'] for r in json.loads(get('/data/index.json'))}, {'first/game-01', 'first/game-02'})
                self.assertFalse(json.loads(get('/data/games/first--game-01.json.gz'))['live'])
                self.assertTrue(json.loads(get('/data/games/first--game-02.json.gz'))['live'])
                self.assertIn(b'<title>', get('/game.html'))
                server.shutdown()


if __name__ == '__main__':
    unittest.main()
