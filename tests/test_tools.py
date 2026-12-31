"""Experiment tooling: plans' Minion balancing and the ratings fit (no API, no game logs needed)."""
import collections
import contextlib
import io
import json
import random
import tempfile
import unittest
from unittest import mock
from pathlib import Path

from clocktower.engine.characters import MINIONS, SCRIPTS
from clocktower.first_study.ratings import fit, load, ratings
from clocktower.tournament import assign_minions, commands, make_plan


def minion_flags(plan):
    out = {}
    for name, cmd in commands(plan):
        out[name] = cmd[cmd.index('--minions') + 1].split(',') if '--minions' in cmd else None
    return out


class MinionTests(unittest.TestCase):
    def test_a_round_robin_with_one_pair_each_deals_every_minion_evenly(self):
        models = [f'm{i}' for i in range(8)]
        plan = make_plan(models, pairs=1, seed=80000, out='x')  # seeds step by 100: by seed alone, all Poisoner
        got = assign_minions(plan)
        total = collections.Counter(m for ms in got.values() for m in ms)
        self.assertEqual(sum(total.values()), 28)
        self.assertEqual(set(total.values()), {7})
        per = collections.defaultdict(collections.Counter)
        for m in plan['matchups']:
            for x in got[m['name']]:
                per[m['good']][x] += 1; per[m['evil']][x] += 1
        for model in models:  # 7 opponents each: every Minion 1-2 times
            self.assertLessEqual(max(per[model].values()) - min(per[model][x] for x in MINIONS), 1, model)

    def test_a_matchup_with_several_pairs_cycles(self):
        plan = make_plan(['a', 'b'], pairs=4, out='x')
        self.assertEqual(sorted(assign_minions(plan)['a-v-b']), sorted(MINIONS))

    def test_forced_minions_are_kept_and_counted(self):
        plan = make_plan(['a', 'b', 'c'], pairs=1, out='x')
        plan['matchups'][0]['args'] = ['--minions', 'Spy']
        plan['matchups'][1]['minions'] = ['Baron']
        flags = minion_flags(plan)
        self.assertEqual(flags['a-v-b'], ['Spy'])
        self.assertEqual(flags['a-v-c'], ['Baron'])
        self.assertNotIn(flags['b-v-c'][0], ('Spy', 'Baron'))  # b already had Spy, c already had Baron
        cmd = dict(commands(plan))['a-v-b']
        self.assertEqual(cmd.count('--minions'), 1)  # an explicit flag is passed once, as written

    def test_choices_depend_on_the_whole_plan_so_a_single_game_rerun_matches(self):
        plan = make_plan([f'm{i}' for i in range(5)], pairs=2, out='x')
        full = minion_flags(plan)
        for name, cmd in commands(plan, per_game=True):
            self.assertEqual(cmd[cmd.index('--minions') + 1].split(','), full[name.split('/')[0]])

    def test_a_plan_can_name_its_script_and_seating(self):
        plan = {**make_plan(['a', 'b', 'c'], pairs=4, out='x'), 'script': 'sv', 'seating': 'decoy'}
        plan['matchups'][2]['script'] = 'tb'
        cmds = dict(commands(plan))
        self.assertEqual(sorted(minion_flags(plan)['a-v-b']), sorted(SCRIPTS['sv'].minions))
        self.assertEqual(sorted(minion_flags(plan)['b-v-c']), sorted(MINIONS))
        flag = lambda name, f: cmds[name][cmds[name].index(f) + 1]
        self.assertEqual([flag('a-v-b', '--script'), flag('b-v-c', '--script'), flag('a-v-b', '--seating')], ['sv', 'tb', 'decoy'])
        self.assertNotIn('--script', dict(commands(make_plan(['a', 'b'], out='x')))['a-v-b'])

    def test_forced_setups_get_no_minion(self):
        plan = make_plan(['a', 'b'], out='x')
        plan['matchups'][0]['args'] = ['--characters', 'Imp,Spy,Chef,Saint,Monk']
        self.assertIsNone(minion_flags(plan)['a-v-b'])


def synthetic(strength, n_pairs=60, h=0.4, seed=3):
    """Side-swapped pairs between random models, won by the true model + h (logits)."""
    rng = random.Random(seed); names = list(strength); games = []
    for i in range(n_pairs):
        a, b = rng.sample(names, 2)
        minions = [rng.random() < 0.25 for _ in range(3)]; players = rng.choice((10, 11, 12))
        for good, evil in ((a, b), (b, a)):
            p = 1 / (1 + 2.718281828 ** -(strength[good] - strength[evil] + h))
            games.append({'pair': f'x/game-{i}', 'good': good, 'evil': evil, 'won': rng.random() < p,
                          'minions': minions, 'players': players})
    return games


class FitTests(unittest.TestCase):
    def test_fit_recovers_the_order_and_centres_on_1500(self):
        strength = {'weak': -1.5, 'mid': 0.0, 'strong': 1.5}
        games = synthetic(strength, n_pairs=300)
        comb, none, extra = fit(games, list(strength))
        self.assertIsNone(none)
        self.assertAlmostEqual(sum(comb.values()) / 3, 1500, places=6)
        self.assertLess(comb['weak'], comb['mid']); self.assertLess(comb['mid'], comb['strong'])
        self.assertGreater(extra[-1], 0)  # good-side advantage
        det, dec, _ = fit(games, list(strength), split=True)
        self.assertLess(det['weak'], det['strong']); self.assertLess(dec['weak'], dec['strong'])

    def test_ratings_json_shape_and_records(self):
        strength = {'a': -0.5, 'b': 0.5}
        models = [{'id': 'a', 'released': '2026-02-01', 'lab': 'X'}, {'id': 'b', 'released': '2026-06-01', 'lab': 'Y'}]
        games = synthetic(strength, n_pairs=20)
        out = ratings(games, models, boot=5)
        self.assertEqual(out['games'], 40)
        a = out['models'][0]
        self.assertEqual(a['good_games'] + a['evil_games'], 40)
        self.assertEqual(sum(m['good_wins'] for m in out['models']) / 40, 1 - out['evil_win_rate'])
        self.assertEqual(set(out['setup_effects']), {'Spy', 'Scarlet Woman', 'Baron', '11 players', '12 players'})
        self.assertEqual(out, ratings(games, models, boot=5))  # deterministic

    def test_load_reads_finished_games_and_drops_opus48_v16(self):
        with tempfile.TemporaryDirectory() as root:
            def game(path, good, evil, winner, chars):
                d = Path(root, path); d.mkdir(parents=True)
                (d / 'config.json').write_text(json.dumps({'protocol': 'v17', 'good_model': good, 'evil_model': evil, 'players': len(chars)}))
                (d / 'result.json').write_text(json.dumps({'winner': winner}))
                seats = [{'character': c} for c in chars]
                (d / 'events.jsonl').write_text(json.dumps({'kind': 'setup', 'data': {'seats': seats}}) + '\n')
            chars = ['Imp', 'Spy', 'Baron'] + ['Chef'] * 8
            game('v17/f3-a-v-b/game-01', 'a', 'b', 'good', chars)
            game('v17/f3-a-v-b/game-01-swap', 'b', 'a', 'evil', chars)
            game('v17/f3-a-v-b/game-02', 'a', 'b', None, chars)  # stopped
            game('v16/f2-a-v-o/game-01', 'a', 'claude-opus-4-8', 'good', chars)  # dropped
            game('v16/f2-a-v-b/game-01', 'a', 'b', 'evil', chars[:10])
            gs = sorted(load(root), key=lambda g: (g['pair'], g['good']))
            self.assertEqual(len(gs), 3)
            self.assertEqual([g['pair'] for g in gs], ['f2-a-v-b/game-01', 'f3-a-v-b/game-01', 'f3-a-v-b/game-01'])
            self.assertEqual(gs[1]['minions'], [True, False, True])
            self.assertEqual((gs[1]['players'], gs[0]['players']), (11, 10))

    def test_load_leaves_out_games_with_a_claude_code_seat(self):
        with tempfile.TemporaryDirectory() as root:
            def game(n, **config):
                d = Path(root, f'v17/f3-a-v-b/game-{n:02}'); d.mkdir(parents=True)
                (d / 'config.json').write_text(json.dumps({'protocol': 'v17', 'good_model': 'a', 'evil_model': 'b', **config}))
                (d / 'result.json').write_text(json.dumps({'winner': 'good'}))
                (d / 'events.jsonl').write_text(json.dumps(
                    {'kind': 'setup', 'data': {'seats': [{'character': 'Imp'}] * 10}}) + '\n')
            game(1, seat_models=['good:openrouter:x/y:1'])
            game(2, good_model='cc:a')
            game(3, evil_model='b, cc:a')
            game(4, seat_models=['Imp:cc:b'])  # the team's model is the API one: only the override says cc:
            game(5, seat_models=['good:cc:a:2'])
            game(6, good_model='codex:a')
            self.assertEqual([g['pair'] for g in load(root)], ['f3-a-v-b/game-01'])


class UploadTests(unittest.TestCase):
    def test_a_plan_with_a_subscription_model_is_not_uploaded(self):
        from clocktower.tournament import upload
        for matchup in ({'name': 'x', 'good': 'codex:a', 'evil': 'b'},
                        {'name': 'x', 'good': 'a', 'evil': 'b', 'seat_models': ['Imp:cc:c']}):
            with mock.patch('huggingface_hub.HfApi') as api, contextlib.redirect_stdout(io.StringIO()):
                upload({'out': 'games/v1/t', 'matchups': [matchup]})
            api.assert_not_called()


class SuperviseTests(unittest.TestCase):
    def test_spend_counts_money_and_not_subscription_list_prices(self):
        from clocktower.supervise import scan
        with tempfile.TemporaryDirectory() as root:
            d = Path(root, 'x', 'game-01'); d.mkdir(parents=True)
            calls = [{'cost': 1.0}, {'cost': 2.0, 'billing': 'api'}, {'cost': 4.0, 'billing': 'subscription'}]
            (d / 'calls.jsonl').write_text(''.join(
                json.dumps({'model': 'm', 'stop': 'end_turn', **c}) + '\n' for c in calls))
            self.assertEqual(scan([str(d.parent)])['cost'], 3.0)


class MixedRatingTests(unittest.TestCase):
    def test_mixed_team_is_a_twelfth_player_on_the_published_scale(self):
        from clocktower.first_study import mixed
        o, s5 = mixed.MEMBERS
        strength = {o: -0.3, s5: 0.3, 'x': 0.8, 'y': -0.8, mixed.MIX: 1.0}  # mixing effect +1 logit = +174 Elo
        games = synthetic(strength, n_pairs=600, seed=5)
        out = mixed.rate(games, [o, s5, 'x', 'y'], boot=5)
        r = out['ratings_all']
        self.assertAlmostEqual(sum(r[n] for n in (o, s5, 'x', 'y')) / 4, 1500, delta=2)  # centred without MIX
        eff = out['combined']['effect']
        self.assertGreater(eff[0], 80); self.assertLess(eff[0], 280)
        self.assertAlmostEqual(eff[0], out['combined']['mixed'][0] - out['combined']['members_mean'][0], delta=1)
        rec = out['record_by_opponent']['x']
        self.assertEqual(rec['good_games'], sum(g['good'] == mixed.MIX and g['evil'] == 'x' for g in games))

    def test_either_list_order_maps_to_the_mixed_team(self):
        from clocktower.first_study import mixed
        with tempfile.TemporaryDirectory() as root:
            chars = ['Imp', 'Spy', 'Baron'] + ['Chef'] * 7
            for path, good, evil in (('v17/b2-mixA/game-01', 'claude-opus-5-5,gpt-5.6-sol', 'x'),
                                     ('v17/b2-mixB/game-01-swap', 'x', 'gpt-5.6-sol,claude-opus-5-5')):
                d = Path(root, path); d.mkdir(parents=True)
                (d / 'config.json').write_text(json.dumps({'protocol': 'v17', 'good_model': good, 'evil_model': evil, 'players': 10}))
                (d / 'result.json').write_text(json.dumps({'winner': 'good'}))
                (d / 'events.jsonl').write_text(json.dumps({'kind': 'setup', 'data': {'seats': [{'character': c} for c in chars]}}) + '\n')
            gs = sorted(mixed.rating_games(root, ['v17/b2-*']), key=lambda g: g['good'])
            self.assertEqual([(g['good'], g['evil']) for g in gs], [(mixed.MIX, 'x'), ('x', mixed.MIX)])


if __name__ == '__main__':
    unittest.main()
