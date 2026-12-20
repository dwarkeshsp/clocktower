"""The ask tool's formulas (clocktower/solver/formula.py) and which claims count (the what-ifs), checked without any
model call:

1. against demon_candidates, certain_facts and check (the tracker's own queries, checked against the truth in
   tests/test_solver_soundness.py): on positions replayed from simulated games, possible(demon(s)) is membership in
   demon_candidates, the character / alignment / in-play answers agree with certain_facts, and a conjunction asked
   through ask agrees with check;
2. truth soundness: the game's true world is always possible, so a formula true in the truth must be possible
   and a certain formula must be true in the truth (the truth is evaluated here, independently of the SAT
   encoding, from the game's audit events), with no what-if and with what-ifs that hold in the truth;
3. logical laws on random formulas (certain = not possible not, or distributes over possible, De Morgan,
   double negation, implies = its or form, counting forms = their expansion);
4. which claims count: by default every claim counts with its own switch (an evil player may lie freely; a good
   player's lie is a bluff switch); the what-ifs `honest_if_good` (a player's claims are honest reports wherever that
   player is good; "all" for everyone) and `assume_honest` (honest reports outright) agree with the same encodings
   built directly on the solver; when no world fits the what-ifs, the groups listed are real conflicts, each minimal,
   in seat order;
plus validation messages, the parameters as a model meets them, the implies notes, the tool specification, the
answer size, and bounded growth over many queries.

The volume run is opt-in (one process, about 5 seconds per game, so the 30-game run takes about 2.5 minutes):

    CLOCKTOWER_FORMULA_VOLUME=1 python -m unittest tests.test_solver_formula     # 30 games, 7-12 players
    CLOCKTOWER_FORMULA_VOLUME=200 python -m unittest tests.test_solver_formula   # 200 games
"""
import importlib.util
import json
import os
import random
import re
import tempfile
import unittest
from itertools import combinations
from unittest import mock

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.characters import ALL
from clocktower.solver import formula as F
from clocktower.solver import stories as ST
from clocktower.solver.cnf import neg
from clocktower.solver.rules import InputError
from clocktower.solver.soundness import play
from clocktower.solver.tool_server import Normalizer, SeatState, Server, run_tool
from clocktower.solver.tracker import honesty_echo, parse_honesty

try:  # run by discover (tests/ on the path) or as tests.test_solver_formula
    from solver_support import (DAY1_CLAIMS, DEMONS, EVIL_TEAMS, P7, P9, PAIRS, add_claims, as_call, ask, atom, cert,
                                dawn, day1, default_games, holds, info, position, poss, rand_formula, replay,
                                seat_folder, seats_of, tracker)
except ImportError:  # pragma: no cover
    from tests.solver_support import (DAY1_CLAIMS, DEMONS, EVIL_TEAMS, P7, P9, PAIRS, add_claims, as_call, ask, atom,
                                      cert, dawn, day1, default_games, holds, info, position, poss, rand_formula,
                                      replay, seat_folder, seats_of, tracker)

VOLUME = os.environ.get('CLOCKTOWER_FORMULA_VOLUME', '')
A, B, C, D, E, Fr, G, H, I = P9


# ---- the checks, shared by the default and the volume run ---------------------------------------------------------
def check_agreement(test, tr, honest):
    for trust in (None, honest, 'good'):
        dc = tr.demon_candidates(trust)
        cf = tr.certain_facts(trust)
        test.assertTrue(dc['consistent'] and cf['consistent'])
        for s, name in enumerate(tr.players):
            test.assertEqual(poss(tr, {'seat': name, 'demon': True}, trust), name in dc['candidates'], (name, trust))
            test.assertEqual(cert(tr, {'seat': name, 'demon': False}, trust), name not in dc['candidates'])
            info = cf['seats'][name]
            chars = [c for c in ALL if poss(tr, {'seat': name, 'character': c}, trust)]
            test.assertEqual(chars, info['characters'], (name, trust))
            test.assertEqual(cert(tr, {'seat': name, 'alignment': 'evil'}, trust), info['alignment'] == ['evil'])
            test.assertEqual(cert(tr, {'seat': name, 'alignment': 'good'}, trust), info['alignment'] == ['good'])
            if len(info['characters']) == 1:
                test.assertTrue(cert(tr, {'seat': name, 'character': info['characters'][0]}, trust))
        in_play = [x[4:-11] for x in cf['certain'] if x.startswith('the ') and x.endswith(' is in play')]
        for c in ALL:
            test.assertEqual(cert(tr, {'in_play': c}, trust), c in in_play, (c, trust))
            test.assertEqual(cert(tr, {'in_play': c, 'value': False}, trust), c in cf['not_in_play'], (c, trust))
        test.assertEqual(poss(tr, {'seat': tr.me, 'drunk': True}, trust), cf['you_may_be_the_drunk'])


def check_conjunctions(test, tr, honest, rng):
    nights = tr.correct.night
    for _ in range(25):
        hyps = [atom(rng, tr.players, nights) for _ in range(rng.randint(1, 3))]
        for trust in (None, honest, 'good'):
            ref = tr.check(hyps, trust)['possible']
            test.assertEqual(poss(tr, {'and': hyps}, trust), ref, (hyps, trust))
            if _ % 3 == 0:  # the tool's own path, on a third of them (each answer also finds its explanation)
                answer = F.run_ask(tr, as_call({'operator': 'possible', 'formula': {'and': hyps}, 'trust': trust}))
                test.assertEqual(answer['possible'], ref)


def check_truth(test, tr, honest, w, rng, n=40):
    nights = tr.correct.night
    facts = []  # every atom true in the truth: their conjunction describes the true world and must be possible
    for name in tr.players:
        facts += [{'seat': name, 'character': w['now'][name]}, {'seat': name, 'demon': w['demon'] == name},
                  {'seat': name, 'drunk': w['start'][name] == 'Drunk'},
                  {'seat': name, 'sober': holds({'seat': name, 'sober': True}, w)}]
        facts += [{'seat': name, 'poisoned': w['poisoned'][k] == name, 'night': k} for k in range(1, nights + 1)]
    facts += [{'in_play': c, 'value': c in w['in_play']} for c in ALL]
    for trust in (None, honest, 'good'):
        test.assertTrue(all(holds(x, w) for x in facts))
        test.assertTrue(poss(tr, {'and': facts}, trust), trust)
        for _ in range(n):
            fm = rand_formula(rng, tr.players, nights)
            res = F.evaluate(tr, fm, trust, worlds=False)
            true = holds(fm, w)
            if true:
                test.assertTrue(res['possible'], (fm, trust))
            if res['certain']:
                test.assertTrue(true, (fm, trust))


def check_laws(test, tr, honest, rng, n=30):
    nights = tr.correct.night
    for _ in range(n):
        f1, f2 = rand_formula(rng, tr.players, nights), rand_formula(rng, tr.players, nights)
        trust = rng.choice([None, honest, 'good'])
        ev = lambda fm: F.evaluate(tr, fm, trust, worlds=False)  # noqa: E731
        a, b = ev(f1), ev(f2)
        pv = lambda r: (r['possible'], r['certain'])  # noqa: E731
        test.assertEqual(a['certain'], not ev({'not': f1})['possible'], f1)
        test.assertEqual(ev({'or': [f1, f2]})['possible'], a['possible'] or b['possible'])
        test.assertEqual(ev({'and': [f1, f2]})['certain'], a['certain'] and b['certain'])
        test.assertEqual(pv(ev({'not': {'and': [f1, f2]}})), pv(ev({'or': [{'not': f1}, {'not': f2}]})))
        test.assertEqual(pv(ev({'not': {'or': [f1, f2]}})), pv(ev({'and': [{'not': f1}, {'not': f2}]})))
        test.assertEqual(pv(ev({'not': {'not': f1}})), pv(a))
        imp = pv(ev({'implies': [f1, f2]}))
        test.assertEqual(imp, pv(ev({'or': [{'not': f1}, f2]})))
        test.assertEqual(imp, pv(ev({'if': f1, 'then': f2})))
        test.assertEqual(pv(ev({'iff': [f1, f2]})),
                         pv(ev({'or': [{'and': [f1, f2]}, {'and': [{'not': f1}, {'not': f2}]}]})))


def expand(op, k, xs):
    """A counting form written out with and / or / not only (xs distinct)."""
    true, false = {'or': [xs[0], {'not': xs[0]}]}, {'and': [xs[0], {'not': xs[0]}]}

    def at_least(k):
        if k <= 0:
            return true
        if k > len(xs):
            return false
        return {'or': [{'and': list(c)} for c in combinations(xs, k)]}
    if op == 'at_least':
        return at_least(k)
    if op == 'at_most':
        return {'not': at_least(k + 1)}
    if k > len(xs):
        return false
    if k == 0:
        return {'and': [{'not': x} for x in xs]}
    return {'or': [{'and': list(c) + [{'not': x} for x in xs if x not in c]} for c in combinations(xs, k)]}


def check_counting(test, tr, honest, rng, n=25):
    nights = tr.correct.night
    for _ in range(n):
        xs = [rand_formula(rng, tr.players, nights, depth=1) for _ in range(rng.randint(1, 4))]
        xs = [x for i, x in enumerate(xs) if x not in xs[:i]]  # distinct items (expand compares by value)
        trust = rng.choice([None, honest, 'good'])
        for op in F.COUNTS:
            for k in range(0, len(xs) + 2):
                got = F.evaluate(tr, {op: k, 'of': xs}, trust, worlds=False)
                ref = F.evaluate(tr, expand(op, k, xs), trust, worlds=False)
                test.assertEqual((got['possible'], got['certain']), (ref['possible'], ref['certain']), (op, k, xs))


# ---- formulas ------------------------------------------------------------------------------------------------------
class AgreementTests(unittest.TestCase):
    """demon_candidates, certain_facts and check are the reference (checked against the truth in
    tests/test_solver_soundness.py)."""

    def test_agrees_with_demon_candidates_certain_facts_and_check(self):
        rng = random.Random(1)
        checked = 0
        for game in default_games():
            for me in seats_of(game):
                for k, (tr, honest, _) in enumerate(replay(game, me)):
                    if k in (1, 3):  # dawns 2 and 4 (where reached)
                        check_agreement(self, tr, honest)
                        check_conjunctions(self, tr, honest, rng)
                        checked += 1
        self.assertGreaterEqual(checked, 6)


class TruthTests(unittest.TestCase):
    def test_true_world_is_possible_and_certain_formulas_are_true(self):
        rng = random.Random(2)
        checked = 0
        for game in default_games():
            for me in seats_of(game):
                for tr, honest, w in replay(game, me):
                    check_truth(self, tr, honest, w, rng, n=15)
                    checked += 1
        self.assertGreater(checked, 15)


class LawTests(unittest.TestCase):
    def test_logical_laws_on_random_formulas(self):
        rng = random.Random(3)
        for game in default_games():
            tr, honest, _ = position(game, seats_of(game)[0], 1)
            check_laws(self, tr, honest, rng)

    def test_counting_forms_equal_their_expansion(self):
        rng = random.Random(4)
        for game in default_games()[1:]:
            tr, honest, _ = position(game, seats_of(game)[0], 1)
            check_counting(self, tr, honest, rng)

    def test_exactly_one_of_three_is_the_demon(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        three = [{'seat': x, 'demon': True} for x in (B, C, D)]
        self.assertTrue(poss(t, {'exactly': 1, 'of': three}))
        self.assertFalse(cert(t, {'exactly': 1, 'of': three}))
        self.assertTrue(cert(t, {'at_most': 1, 'of': three}))       # one Demon at most
        self.assertFalse(poss(t, {'at_least': 2, 'of': three}))
        everyone = [{'seat': x, 'demon': True} for x in P9]
        self.assertTrue(cert(t, {'exactly': 1, 'of': everyone}))     # nobody has died: the Imp is alive

    def test_equivalence_is_a_certain_iff(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        same = lambda f1, f2: cert(t, {'iff': [f1, f2]})  # noqa: E731
        self.assertTrue(same({'implies': [{'seat': B, 'demon': True}, {'seat': C, 'demon': True}]},
                             {'or': [{'seat': B, 'demon': False}, {'seat': C, 'demon': True}]}))
        # equal here because of the rules: the Demon is evil, and Alex is good
        self.assertTrue(same({'seat': B, 'demon': True}, {'and': [{'seat': B, 'demon': True},
                                                                  {'seat': B, 'alignment': 'evil'}]}))
        self.assertFalse(same({'seat': B, 'demon': True}, {'seat': B, 'alignment': 'evil'}))


class ValidationTests(unittest.TestCase):
    def setUp(self):
        self.t = tracker(A, 'Empath', events=[dawn(1), dawn(2, C)])

    def error(self, args, purpose=True):
        with self.assertRaises(F.FormulaError) as e:
            F.run_ask(self.t, as_call(args) if purpose else args)
        return str(e.exception)

    def bad(self, formula, *parts, operator='possible'):
        msg = self.error({'operator': operator, 'formula': formula})
        for p in parts:
            self.assertIn(p, msg)
        return msg

    def test_names_characters_keys_types_nights(self):
        self.bad({'seat': 'Blare', 'demon': True}, '"Blare" is not a player name', 'did you mean "Blair"',
                 ', '.join(P9))
        self.bad({'seat': B, 'character': 'Empth'}, 'not one of the characters', 'did you mean "Empath"',
                 'Washerwoman, Librarian')
        self.bad({'seat': B, 'character': 'empath'}, 'did you mean "Empath"')
        self.bad({'or': [{'seat': B, 'demon': True}, {'not': {'seat': C, 'charcter': 'Empath'}}]},
                 'formula.or[1].not', 'unknown key "charcter"', 'did you mean "character"')
        self.bad({'seat': B, 'demon': 'yes'}, '"demon" takes true or false')
        self.bad({'seat': B, 'demon': 'true'}, 'no quotes')
        self.bad({'seat': B, 'alignment': 'Evil'}, '"alignment" is "good" or "evil"')
        self.bad({'seat': B, 'poisoned': True}, '"poisoned" needs "night"')
        self.bad({'seat': B, 'poisoned': True, 'night': 3}, 'night 3 is out of range', '1 to 2')
        self.bad({'seat': B, 'poisoned': True, 'night': 0}, 'out of range')
        self.bad({'seat': B, 'poisoned': True, 'night': '2'}, '"night" takes a whole number')
        self.bad({'seat': B, 'demon': True, 'night': 2}, '"night" belongs only to "poisoned"')
        self.bad({'seat': B}, 'says nothing about Blair')
        self.bad({'seat': B, 'demon': True, 'drunk': False}, 'says one thing', '{"and": [...]}')
        self.bad({'in_play': 'Baron', 'seat': B}, 'in_play atom')
        self.bad({'in_play': 'Barron'}, 'did you mean "Baron"')
        self.bad({'demon': True}, 'needs "seat"')

    def test_connective_shapes(self):
        self.bad([{'seat': B, 'demon': True}], 'not a list', '{"and": [...]}')
        self.bad('Blair is the Demon', 'not text')
        self.bad(7, 'a JSON object')
        self.bad({}, 'empty object')
        self.bad({'and': {'seat': B, 'demon': True}}, '"and" takes a non-empty list')
        self.bad({'or': []}, 'non-empty list')
        self.bad({'not': [{'seat': B, 'demon': True}]}, 'formula.not', '"not" takes one formula')
        self.bad({'implies': [{'seat': B, 'demon': True}]}, 'exactly two formulas', '[condition, consequence]')
        self.bad({'iff': [{'seat': B, 'demon': True}] * 3}, 'exactly two formulas')
        self.bad({'and': [{'seat': B, 'demon': True}], 'seat': B}, 'single key "and"')
        self.bad({'if': {'seat': B, 'demon': True}}, 'exactly the keys "if" and "then"')
        self.bad({'at_least': 'two', 'of': [{'seat': B, 'demon': True}]}, 'whole number')
        self.bad({'at_least': -1, 'of': [{'seat': B, 'demon': True}]}, 'whole number')
        self.bad({'exactly': 1}, 'exactly these two keys')
        self.bad({'exactly': 1, 'of': []}, 'non-empty list')
        self.bad({'and': [{'seat': B, 'demon': True}, {'or': [{'seat': B, 'drunk': 1}]}]}, 'formula.and[1].or[0]')
        deep = {'seat': B, 'demon': True}
        for _ in range(F.MAX_DEPTH + 1):
            deep = {'not': deep}
        self.bad(deep, 'nested more than')
        self.bad({'or': [{'seat': B, 'demon': True}] * (F.MAX_NODES + 1)}, 'too large')

    def test_arguments(self):
        self.assertIn('"operator" is required', self.error({'formula': {'seat': B, 'demon': True}}))
        self.assertIn('not "likely"', self.error({'operator': 'likely', 'formula': {'seat': B, 'demon': True}}))
        self.assertIn('"formula" is required', self.error({'operator': 'certain'}))
        msg = self.error({'operator': 'certain', 'formula': {'seat': B, 'demon': True}, 'assume': []})
        self.assertIn('unknown argument "assume"', msg)
        self.assertIn('Hypotheses go inside the formula', msg)
        self.assertIn('"Blare" is not a player name',
                      self.error({'operator': 'certain', 'formula': {'seat': B, 'demon': True}, 'trust': ['Blare']}))
        self.assertIn('"honest_if_good" is a list', self.error({'operator': 'certain', 'formula': {'seat': B, 'demon':
                                                                True}, 'honest_if_good': 'Blair'}))
        self.assertTrue(F.ask_text(self.t, {'operator': 'certain'}).startswith('Error: '))
        # the old parameter "trust" is refused with a message that names the what-ifs; purpose is required
        msg = self.error({'purpose': 'Is Blair the Demon?', 'operator': 'certain',
                          'formula': {'seat': B, 'demon': True}, 'trust': 'good'}, purpose=False)
        for part in ('unknown argument "trust"', '"honest_if_good"', '"assume_honest"', '"honest_if_good": "all"'):
            self.assertIn(part, msg)
        for missing in ({}, {'purpose': ''}, {'purpose': '   '}, {'purpose': 7}):
            msg = self.error({**missing, 'operator': 'certain', 'formula': {'seat': B, 'demon': True}}, purpose=False)
            self.assertIn('"purpose" is required', msg)
            for word in ('reasoning', 'explain', 'think'):
                self.assertNotIn(word, msg.lower())
        self.assertIn('"for_decision" names the decision', self.error(
            {'operator': 'certain', 'formula': {'seat': B, 'demon': True}, 'for_decision': 'execute Blair'}))
        self.assertIn('"assume_honest" is a list', self.error({'operator': 'certain', 'formula': {'seat': B, 'demon':
                                                               True}, 'assume_honest': 'all'}))

    def test_lenient_but_unambiguous_forms(self):
        as_text = F.run_ask(self.t, as_call({'operator': 'possible',
                                             'formula': json.dumps({'seat': B, 'demon': True})}))
        self.assertTrue(as_text['possible'])
        spelled = F.run_ask(self.t, as_call({'operator': 'certain',
                                             'formula': {'if': {'seat': B, 'demon': True},
                                                         'then': {'seat': B, 'alignment': 'evil'}}}))
        self.assertTrue(spelled['certain'])

    def test_a_rejected_formula_changes_nothing(self):
        f = self.t.correct.f
        before = (f.top, len(f.log), f.dead, dict(f._open))
        self.bad({'and': [{'seat': B, 'demon': True}, {'seat': 'Nobody', 'demon': True}]}, 'not a player name')
        self.assertEqual((f.top, len(f.log), f.dead, dict(f._open)), before)


class AnswerTests(unittest.TestCase):
    def test_contradictory_what_ifs_are_reported_not_answered(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        add_claims(t, [{'seat': B, 'character': 'Chef'}, {'seat': C, 'character': 'Chef'}])
        out = F.run_ask(t, as_call({'operator': 'certain', 'formula': {'seat': D, 'demon': True}, 'trust': [B, C]}))
        self.assertEqual(out['consistent'], False)
        self.assertNotIn('certain', out)
        self.assertIn('drop one player of each group', out['note'])
        self.assertEqual(out['not_all_honest'], [[B, C]])  # the group of which at least one is not as assumed
        res = F.possible(t, {'seat': D, 'demon': True}, [B, C])
        self.assertEqual((res['consistent'], res['trust'], res['text'], res['conflicts']['groups']),
                         (False, {'assume_honest': [B, C], 'honest_if_good': []}, 'Drew is the Demon', [[B, C]]))
        self.assertTrue(F.run_ask(t, as_call({'operator': 'possible', 'formula': {'seat': D, 'demon': True},
                                              'trust': [B]}))['possible'])
        # in the default reading a world always exists: the two claims count, each with its bluff switch
        out = F.run_ask(t, as_call({'operator': 'possible', 'formula': {'seat': D, 'demon': True}}))
        self.assertTrue(out['possible'])

    def test_verdict_example_and_counterexample(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        out = F.run_ask(t, as_call({'operator': 'certain', 'formula': {'seat': B, 'demon': True}}))
        self.assertEqual(out['certain'], False)
        self.assertTrue(out['verdict'].startswith('possible but not certain'))
        self.assertNotEqual(out['counterexample']['demon'], B)            # a world where the formula is false
        out = F.run_ask(t, as_call({'operator': 'possible', 'formula': {'seat': B, 'demon': True}}))
        self.assertEqual(out['example_world']['demon'], B)
        self.assertIn(B, out['example_world']['evil'])
        self.assertEqual(out['asked'], 'possible: Blair is the Demon')
        self.assertEqual((out['assuming_honest'], out['honest_if_good'], out['supposed']), ('none',) * 3)
        out = F.run_ask(t, as_call({'operator': 'possible', 'formula': {'seat': A, 'demon': True}}))
        self.assertEqual((out['possible'], out['verdict']), (False, F.VERDICTS['impossible']))
        self.assertNotIn('example_world', out)
        out = F.run_ask(t, as_call({'operator': 'certain', 'formula': {'seat': A, 'alignment': 'good'}}))
        self.assertEqual((out['certain'], out['verdict']), (True, F.VERDICTS['certain']))

    def test_example_world_shows_drunk_poison_and_red_herring(self):
        t = tracker(A, 'Fortune Teller', events=[dawn(1)])
        out = F.run_ask(t, as_call({'operator': 'possible', 'formula': {'and': [
            {'seat': A, 'drunk': True}, {'seat': B, 'poisoned': True, 'night': 1},
            {'in_play': 'Fortune Teller', 'value': False}]}}))
        world = out['example_world']
        self.assertEqual(world['characters'][A], 'Drunk (thinks Fortune Teller)')
        self.assertEqual(world['poisoned_on_night'], {'1': B})
        self.assertIn('red_herring', world)                     # someone is shown the Fortune Teller

    def test_notes_on_implies(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        # Alex (told Empath) is good: "if Alex is the Demon" is impossible
        vac = F.run_ask(t, as_call({'operator': 'certain', 'formula': {'implies': [{'seat': A, 'demon': True},
                                                                                 {'seat': B, 'demon': True}]}}))
        self.assertTrue(vac['certain'])
        self.assertIn('vacuously', vac['note'])
        trap = F.run_ask(t, as_call({'operator': 'possible', 'formula': {'implies': [{'seat': A, 'demon': True},
                                                                                   {'seat': B, 'demon': True}]}}))
        self.assertTrue(trap['possible'])
        self.assertIn('{"and": [A, B]}', trap['note'])
        plain = F.run_ask(t, as_call({'operator': 'possible',
                                      'formula': {'implies': [{'seat': B, 'demon': True},
                                                              {'seat': B, 'alignment': 'evil'}]}}))
        self.assertNotIn('note', plain)
        self.assertEqual(plain['example_world']['demon'], B)   # the example satisfies the condition when it can

    def test_the_echo_of_a_long_formula_is_cut(self):
        t = tracker(A, 'Empath', events=[dawn(1), dawn(2, C)])
        rng = random.Random(8)
        big = {'or': [atom(rng, P9, 2) for _ in range(F.MAX_NODES - 1)]}
        out = F.run_ask(t, as_call({'operator': 'certain', 'formula': big}))
        self.assertLessEqual(len(out['asked']), F.MAX_ECHO)
        self.assertTrue(out['asked'].endswith('(long formula, cut)'))
        self.assertLess(len(json.dumps(out)), 1600)

    def test_answers_are_short_at_fifteen_players(self):
        game = next(g for g in (play(s, 15, biased=True) for s in range(6400, 6450)) if g.day >= 3)
        rng = random.Random(5)
        longest = 0
        for tr, honest, _ in replay(game, seats_of(game)[0]):
            for _ in range(10):
                for op in F.OPERATORS:
                    fm = rand_formula(rng, tr.players, tr.correct.night, depth=2)
                    text = F.ask_text(tr, as_call({'operator': op, 'formula': fm, 'trust': 'good'}))
                    longest = max(longest, len(text))
        # every story of each side with its forced line; a long list becomes its summary above F.MAX_ANSWER, so the
        # world shown and the echo are the rest
        self.assertLess(longest, F.MAX_ANSWER)


class SpecTests(unittest.TestCase):
    def test_spec_format_and_examples_run(self):
        spec = F.ask_spec(P9, D)  # the examples' seat (the look-ahead example never names the seat, so Alex's differs)
        self.assertEqual(spec['name'], 'ask')
        self.assertEqual(spec['input_schema']['required'], ['purpose', 'operator'])  # formula, or which
        self.assertEqual(list(spec['input_schema']['properties'])[0], 'purpose')  # written before the formula
        self.assertNotIn('trust', spec['input_schema']['properties'])
        self.assertEqual(spec['input_schema']['properties']['operator']['enum'], ['possible', 'certain', 'which'])
        self.assertIn('implies', spec['description'])
        self.assertIn('Players: Alex, Blair', spec['description'])
        self.assertEqual([s['name'] for s in F.tool_specs(P9, A)], list(F.TOOL_NAMES))
        for s in F.tool_specs(P9, A):
            self.assertEqual(set(s), {'name', 'description', 'input_schema'})
        t = tracker(D, 'Empath', events=[dawn(1), {'type': 'no_execution'}, dawn(2)])  # the examples' seat: Drew
        for question, args in F.ASK_EXAMPLES:
            self.assertIn(json.dumps(args), spec['description'])
            out = F.run_ask(t, args)
            each = 'each' in json.dumps(args.get('suppose', []))  # the look-ahead example is a case split
            self.assertIn('case_split' if each else 'combinations' if args['operator'] == 'which' else args['operator'],
                          out, question)


class GrowthTests(unittest.TestCase):
    def test_many_queries_do_not_grow_the_solver_or_change_answers(self):
        game = default_games()[1]
        me = seats_of(game)[0]
        tr, honest, _ = position(game, me, 2)
        fresh, _, _ = position(game, me, 2)
        f = tr.correct.f
        f.rebuild_min, f.rebuild_ratio = 300, 0.0   # a low threshold: a few hundred queries show the bound
        rng = random.Random(6)
        probe = [rand_formula(rng, tr.players, tr.correct.night) for _ in range(20)]
        answer = lambda t: [(r['possible'], r['certain']) for r in  # noqa: E731
                            (F.evaluate(t, fm, 'good', worlds=False) for fm in probe)]
        reference = answer(fresh)
        self.assertEqual(answer(tr), reference)
        top0, rebuilds0 = f.top, f.rebuilds
        for _ in range(150):  # each answer searches every story, so 150 questions pass the rebuild threshold often
            F.run_ask(tr, as_call({'operator': rng.choice(F.OPERATORS),
                                   'formula': rand_formula(rng, tr.players, tr.correct.night),
                                   'trust': rng.choice([None, honest, 'good'])}))
        self.assertGreater(f.rebuilds - rebuilds0, 2)
        self.assertLess(f.top, top0 + 600)            # gate variables are reused, not added per query
        self.assertEqual(f._open, {})                  # no activation literal left open
        live = len(f.log) - f.dead
        for _ in range(50):
            F.run_ask(tr, as_call({'operator': 'certain', 'formula': rand_formula(rng, tr.players, tr.correct.night)}))
        self.assertLess(len(f.log) - f.dead, live + 1000)  # the clauses in force do not pile up
        self.assertEqual(answer(tr), reference)


# ---- which claims count: the what-ifs --------------------------------------------------------------------------------
def direct_base(tr, mode, names=()):
    """The base assumptions of a reading built directly on the solver: every active claim switched on (inactive off),
    and the honesty literals of `mode`: None (nobody named), 'good' (every good seat's claims honest: good_truthful),
    'list' (the trust switches of `names`)."""
    r = tr.correct
    lits = [r.claim_lits[c['id']] if c['active'] else -r.claim_lits[c['id']] for c in tr.claims]
    if mode == 'good':
        lits.append(r.good_truthful())
    elif mode == 'list':
        lits += [r.trust_var(s) for s in names]
    return lits


def direct_verdict(tr, fm, base):
    """(possible, certain) of fm under `base`, with formula's gate encoding (no what-if parameter involved)."""
    r = tr.correct
    f = r.f
    g = F._Gates(f)
    try:
        root = g.build(F._resolve(F.parse(fm, tr.players, r.night), r))
        return f.solve(base + [g.act, root]), not f.solve(base + [g.act, neg(root)])
    finally:
        g.close()


def what_if_verdict(tr, fm, h):
    res = F.evaluate(tr, fm, h, worlds=False)
    return (res['possible'], res['certain']) if res['consistent'] else None


def _state(t):
    """A SeatState around an existing tracker (no files: queries only)."""
    st = SeatState.__new__(SeatState)
    st.tracker, st.seat, st.players, st.back = t, t.me, t.players, {c['id']: c['id'] for c in t.claims}
    return st


class WhatIfAgreementTests(unittest.TestCase):
    def test_the_what_ifs_agree_with_the_direct_encodings(self):
        rng = random.Random(21)
        compared = 0
        for game in default_games():
            for me in seats_of(game):
                for k, (tr, honest, w) in enumerate(replay(game, me)):
                    if k not in (1, 3):
                        continue
                    claimants = tr.claimants()
                    sub = rng.sample(honest, min(2, len(honest)))
                    for _ in range(12):
                        fm = rand_formula(rng, tr.players, tr.correct.night, depth=2)
                        none = direct_verdict(tr, fm, direct_base(tr, None))
                        self.assertEqual(what_if_verdict(tr, fm, {}), none, fm)            # the default reading
                        self.assertEqual(what_if_verdict(tr, fm, None), none, fm)
                        good = direct_verdict(tr, fm, direct_base(tr, 'good'))
                        self.assertEqual(what_if_verdict(tr, fm, {'honest_if_good': 'all'}), good, fm)
                        self.assertEqual(what_if_verdict(tr, fm, {'honest_if_good': claimants}), good, fm)  # one by one
                        listed = direct_verdict(tr, fm, direct_base(tr, 'list', sub))
                        self.assertEqual(what_if_verdict(tr, fm, {'assume_honest': sub}), listed, fm)
                        compared += 1
                    # the tracker's queries read the what-if dict and the short forms alike
                    for new, old in (({}, None), ({'honest_if_good': 'all'}, 'good'), ({'assume_honest': sub}, sub)):
                        self.assertEqual(tr.demon_candidates(new)['candidates'], tr.demon_candidates(old)['candidates'])
                        a, b = tr.certain_facts(new), tr.certain_facts(old)
                        self.assertEqual((a['certain'], a['seats']), (b['certain'], b['seats']))
                        if len(tr.players) <= 9:
                            self.assertEqual(F.evaluate_which(tr, EVIL_TEAMS, None, new, why_not=False)['combos'],
                                             F.evaluate_which(tr, EVIL_TEAMS, None, old, why_not=False)['combos'])
        self.assertGreater(compared, 100)

    def test_a_player_honest_if_good_binds_only_where_that_player_is_good(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        t.add_claim({'seat': B, 'character': 'Slayer'})
        t.add_event({'type': 'slayer_shot', 'shooter': B, 'target': D, 'died': False})
        fm = {'seat': D, 'demon': False}
        self.assertFalse(F.certain(t, fm, {})['certain'])                                       # Blair may lie
        self.assertFalse(F.certain(t, fm, {'honest_if_good': [B]})['certain'])                 # ... if evil
        self.assertTrue(F.certain(t, {'implies': [{'seat': B, 'alignment': 'good'},
                                                  {'or': [fm, {'seat': B, 'drunk': True},
                                                          {'seat': B, 'poisoned': True, 'night': 1}]}]},
                                  {'honest_if_good': [B]})['certain'])
        self.assertTrue(F.possible(t, {'and': [{'seat': B, 'alignment': 'evil'}, {'seat': D, 'demon': True}]},
                                   {'honest_if_good': [B]})['possible'])                          # evil, lying
        self.assertFalse(F.possible(t, {'seat': B, 'alignment': 'evil'}, {'assume_honest': [B]})['possible'])


class WhatIfTruthTests(unittest.TestCase):
    def test_what_ifs_that_hold_in_the_truth_keep_the_true_world_and_certain_answers_true(self):
        rng = random.Random(22)
        checked = 0
        for game in default_games():
            for me in seats_of(game):
                for tr, honest, w in replay(game, me):
                    facts = [{'seat': n, 'character': w['now'][n]} for n in tr.players]
                    for h in ({}, {'honest_if_good': honest},
                              {'assume_honest': rng.sample(honest, min(3, len(honest)))},
                              {'honest_if_good': honest[:2], 'assume_honest': honest[2:4]}):
                        self.assertTrue(F.possible(tr, {'and': facts}, h)['possible'], h)  # the truth fits
                        for _ in range(6):
                            fm = rand_formula(rng, tr.players, tr.correct.night, depth=2)
                            res = F.evaluate(tr, fm, h, worlds=False)
                            if holds(fm, w):
                                self.assertTrue(res['possible'], (fm, h))
                            if res['certain']:
                                self.assertTrue(holds(fm, w), (fm, h))
                            checked += 1
        self.assertGreater(checked, 300)


class WhatIfConflictTests(unittest.TestCase):
    def check_groups(self, tr, h, conf):
        """Each group is a real conflict (no world with exactly its players as assumed) and minimal (every smaller part
        has one); in seat order (not by size); every one of them, with 'more' set when there are more than six (an
        answer then gives their number); every conflict of up to three named players is found."""
        r = tr.correct
        f = r.f
        base0 = tr._base(r, {})
        per = tr._player_lits(r, tr.honesty(h))
        groups = conf['groups']
        self.assertEqual(conf['more'], len(groups) > 6)
        order = {p: i for i, p in enumerate(tr.players)}
        self.assertEqual(groups, sorted(groups, key=lambda g: [order[p] for p in g]))
        for g in groups:
            self.assertFalse(f.solve(base0 + [x for p in g for x in per[p]]), g)
            for k in range(len(g)):
                for part in combinations(g, k):
                    self.assertTrue(f.solve(base0 + [x for p in part for x in per[p]]), (g, part))
        # complete within size 3 (the data holds every group): no other conflict of up to three named players
        for k in (1, 2, 3):
            for combo in combinations(list(per), k):
                if any(set(g) <= set(combo) for g in groups):
                    continue
                self.assertTrue(f.solve(base0 + [x for p in combo for x in per[p]]), combo)

    def test_groups_when_no_world_fits_the_what_ifs(self):
        t = tracker(A, 'Empath', events=[dawn(1)])
        add_claims(t, [{'seat': B, 'character': 'Chef'}, {'seat': C, 'character': 'Chef'},
                       {'seat': D, 'character': 'Monk'}, {'seat': E, 'character': 'Monk'}])
        h = {'assume_honest': [B, C, D, E]}
        conf = t.honesty_conflicts(h)
        self.assertEqual(conf['groups'], [[B, C], [D, E]])
        self.check_groups(t, h, conf)
        out = F.run_ask(t, {'purpose': 'test', 'operator': 'certain', 'formula': {'seat': G, 'demon': True}, **h})
        self.assertEqual((out['consistent'], out['not_all_honest']), (False, [[B, C], [D, E]]))
        self.assertIn('drop one player of each group', out['note'])
        # seat order, not size order: a pair of seats before a later seat alone (Drew cannot be an honest Monk beside
        # the seat, who was shown the Monk)
        m = tracker(A, 'Monk', events=[dawn(1)])
        add_claims(m, [{'seat': B, 'character': 'Chef'}, {'seat': C, 'character': 'Chef'},
                       {'seat': D, 'character': 'Monk'}])
        hm = {'assume_honest': [B, C, D]}
        conf = m.honesty_conflicts(hm)
        self.assertEqual(conf['groups'], [[B, C], [D]])
        self.check_groups(m, hm, conf)
        self.assertEqual(F.run_ask(m, {'purpose': 't', 'operator': 'certain', 'formula': {'seat': G, 'demon': True},
                                       **hm})['not_all_honest'], [[B, C], [D]])
        # honest if good: two good Chefs cannot both be honest; one of them may be evil (then no conflict)
        self.assertTrue(t.honesty_conflicts({'honest_if_good': 'all'})['facts_consistent'])
        self.assertTrue(F.possible(t, {'seat': B, 'demon': True}, {'honest_if_good': 'all'})['possible'])
        # (with one Minion at nine players, the two evil players are then one Chef and one Monk: Gray is good)
        self.assertFalse(F.possible(t, {'seat': G, 'demon': True}, {'honest_if_good': 'all'})['possible'])
        # the default reading always has a world
        self.assertTrue(F.possible(t, {'seat': G, 'demon': True}, {})['possible'])

    def test_groups_on_simulated_positions(self):
        rng = random.Random(23)
        seen = 0
        for game in default_games():
            for me in seats_of(game):
                for tr, honest, w in replay(game, me):
                    claimants = tr.claimants()
                    for _ in range(3):
                        h = {'assume_honest': rng.sample(claimants, min(len(claimants), rng.randint(2, 6)))}
                        conf = tr.honesty_conflicts(h)
                        consistent = tr.correct.f.solve(tr._base(tr.correct, h))
                        if consistent:
                            self.assertEqual(conf['groups'], [])
                            continue
                        self.check_groups(tr, h, conf)
                        if conf['groups']:  # every group holds at least one player who did not report honestly
                            self.assertTrue(all(set(g) - set(honest) for g in conf['groups']), conf)
                        seen += 1
        self.assertGreater(seen, 5)


class WhatIfInterfaceTests(unittest.TestCase):
    def setUp(self):
        self.t = tracker(A, 'Empath', events=[dawn(1), dawn(2, C)])
        self.t.add_claim({'seat': B, 'character': 'Chef'})

    def test_the_old_parameter_is_refused_with_the_new_names(self):
        st = _state(self.t)
        args = {'purpose': 'x', 'operator': 'possible', 'formula': {'seat': B, 'demon': True}, 'trust': 'good'}
        with self.assertRaises(InputError) as e:
            run_tool(st, 'ask', args)
        msg = str(e.exception)
        for part in ('unknown argument "trust"', '"honest_if_good"', '"assume_honest"', '"honest_if_good": "all"'):
            self.assertIn(part, msg)

    def test_purpose_and_for_decision_are_required_checked_and_echoed(self):
        st = _state(self.t)
        extra = {'operator': 'possible', 'formula': {'seat': B, 'demon': True}}
        with self.assertRaises(InputError) as e:
            run_tool(st, 'ask', extra)
        self.assertIn('"purpose" is required', str(e.exception))
        out, _ = run_tool(st, 'ask', {'purpose': 'Can Blair be the Demon?', 'for_decision': 'Vote : yes on Blair',
                                      **extra})
        self.assertEqual((out['purpose'], out['for_decision']), ('Can Blair be the Demon?', 'vote: yes on Blair'))
        self.assertEqual(list(out)[:3], ['purpose', 'for_decision', 'asked'])  # the purpose next to the formula
        with self.assertRaises(InputError):
            run_tool(st, 'ask', {'purpose': 'x', 'for_decision': 'execute Blair', **extra})
        # claim entry takes no purpose
        out, _ = run_tool(st, 'list_claims', {})
        self.assertNotIn('purpose', out)
        ask, _ = run_tool(st, 'ask', {'purpose': 'p', 'operator': 'certain', 'formula': {'seat': B, 'demon': True}})
        self.assertEqual(list(ask)[:2], ['purpose', 'asked'])

    def test_the_forgiving_reading_of_all_and_strict_names(self):
        n = Normalizer(P9)
        for value in (['all'], 'all', '"all"', ' All ', ['"all"']):
            self.assertEqual(n({'honest_if_good': value})['honest_if_good'], 'all', value)
        self.assertEqual(n({'honest_if_good': 'blair (dead)'})['honest_if_good'], [B])
        self.assertEqual(n({'assume_honest': ['"Casey"', 'blair']})['assume_honest'], [C, B])
        with self.assertRaises(InputError) as e:
            parse_honesty(P9, ['Blare'])
        self.assertIn('did you mean "Blair"', str(e.exception))
        with self.assertRaises(InputError) as e:
            parse_honesty(P9, 'all')
        self.assertIn('"honest_if_good": "all"', str(e.exception))
        self.assertEqual(parse_honesty(P9, [C, B], [D]), {'assume_honest': [B, C], 'honest_if_good': [D]})

    def test_false_claims_show_the_claim_as_entered(self):
        t = tracker(A, 'Empath', events=[{'type': 'my_info', 'night': 1, 'role': 'Empath', 'number': 0}, dawn(1)])
        t.add_claim({'seat': B, 'info': {'role': 'Chef', 'night': 1, 'number': 3}})   # say, a slip: 3 for 1
        out = F.run_ask(t, {'purpose': 'p', 'operator': 'certain', 'formula': {'seat': B, 'alignment': 'evil'}})
        fc = out['counterexample']['false_claims']
        self.assertTrue(any(x.startswith(f'#1 {B}: Chef, night 1, number 3 (') for x in fc), fc)


class WrongResultTests(unittest.TestCase):
    def test_an_honest_report_of_a_wrong_result_is_named_as_such(self):
        # Blair claims Empath with 1 on night 1; her neighbours are Alex (the seat, told Chef: good) and Casey. With
        # Blair assumed honest, Casey is evil unless Blair was the Drunk or poisoned, or Casey is the Recluse; the
        # counterexample shows the first, and lists Blair's claim as an honest report of a wrong result
        t = tracker(A, 'Chef', events=[dawn(1)])
        t.add_claim({'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 1}})
        out = F.run_ask(t, {'purpose': 'Is Casey evil if Blair is honest?', 'operator': 'certain',
                            'formula': {'seat': C, 'alignment': 'evil'}, 'assume_honest': [B]})
        self.assertEqual([re.sub(r' \([^()]*its worlds[^()]*\)', '', x.split(':')[0]) for x in out['fails_if']],
                         ['Blair is the Drunk', 'Blair was poisoned on night 1', 'Casey is the Recluse'])
        # with Casey good, Blair's 1 beside Alex (good) and Casey is false in every world of either story
        self.assertTrue(out['fails_if'][0].startswith('Blair is the Drunk (#1 Empath result true in none of its '
                                                      'worlds)'), out['fails_if'][0])
        self.assertEqual(out['counterexample']['false_claims'],
                         [f'#1 {B}: Empath, night 1, number 1 (reported honestly but wrong, Blair is the Drunk)'])
        # in the default reading Blair's bluff is one more way for it to fail
        out = F.run_ask(t, {'purpose': 'Is Casey evil if Blair is good?', 'operator': 'certain',
                            'formula': {'implies': [{'seat': B, 'alignment': 'good'},
                                                    {'seat': C, 'alignment': 'evil'}]}})
        self.assertIn('Blair, good, bluffed in #1 (Empath)', [x.split(':')[0] for x in out['fails_if']])


class TakenAsHonestTests(unittest.TestCase):
    """An answer with honest_if_good or assume_honest names the claims on file it takes as honest reports, by number,
    player and short text, supposed claims included; a long list keeps every claim."""

    def ask(self, t, **kw):
        return F.run_ask(t, {'purpose': 't', 'operator': 'possible', 'formula': {'seat': E, 'demon': True}, **kw})

    def test_both_kinds_named_with_number_player_and_text(self):
        t = day1()
        out = self.ask(t, honest_if_good='all')  # "all" takes every claim on file, so by number only
        self.assertEqual(out['taken_as_honest_if_good'], 'every claim on file: #1 to #6')
        self.assertNotIn('taken_as_honest', out)
        self.assertEqual(list(out)[list(out).index('honest_if_good') + 1], 'taken_as_honest_if_good')
        out = self.ask(t, honest_if_good=[C, B])
        self.assertEqual(out['taken_as_honest_if_good'], '#2 Blair Librarian result, #6 Casey Investigator result')
        # assume_honest: honest in every world; a player in both lists counts there
        out = self.ask(t, assume_honest=[D], honest_if_good='all')
        self.assertEqual(out['taken_as_honest'], '#5 Drew Empath result')
        self.assertEqual(out['taken_as_honest_if_good'], 'every claim on file but those of assume_honest: #1 to #4 and '
                                                         '#6')
        self.assertEqual(list(out)[list(out).index('assuming_honest') + 1], 'taken_as_honest')
        out = self.ask(t, assume_honest=[D], honest_if_good=[D])
        self.assertEqual(out['taken_as_honest'], '#5 Drew Empath result')
        self.assertTrue(out['taken_as_honest_if_good'].startswith('none: every player named here is in assume_honest'))
        # a player with no claim on file; a withdrawn claim; the default reading names nothing
        self.assertEqual(self.ask(t, honest_if_good=[Fr])['taken_as_honest_if_good'],
                         'none: no claim on file by Frankie')
        t.withdraw_claim(3)
        self.assertEqual(self.ask(t, honest_if_good='all')['taken_as_honest_if_good'],
                         'every claim on file: #1, #2 and #4 to #6')
        out = self.ask(t)
        self.assertFalse([k for k in out if k.startswith('taken')])
        # the same in which answers, and when no world fits the what-ifs
        out = F.run_ask(t, {'purpose': 't', 'operator': 'which', 'which': PAIRS[:2], 'assume_honest': [C]})
        self.assertEqual(out['taken_as_honest'], '#6 Casey Investigator result')
        t2 = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        add_claims(t2, [{'seat': B, 'character': 'Chef'}, {'seat': B, 'character': 'Monk'}])  # both honest: no world
        out = self.ask(t2, assume_honest=[B])
        self.assertFalse(out['consistent'])
        self.assertEqual(out['taken_as_honest'], '#1 Blair Chef, #2 Blair Monk')

    def test_the_claims_named_are_exactly_those_whose_bluff_the_what_if_removes(self):
        t = day1()
        r = t.correct
        g = F._Gates(r.f)
        try:
            bluffs = lambda h: {k[2] for k, _ in ST.switches(t, g, t.honesty(h)) if k[0] == 'bluff'}  # noqa: E731
            every = bluffs(None)
            for h in ({'honest_if_good': 'all'}, {'honest_if_good': [C, B]}, {'assume_honest': [D]},
                      {'assume_honest': [D], 'honest_if_good': [G, D]}):
                out = self.ask(t, **h)
                named = {int(x) for k in ('taken_as_honest', 'taken_as_honest_if_good')
                         for x in re.findall(r'#(\d+) ', out.get(k, '')) if 'every claim on file' not in out.get(k, '')}
                for k in ('taken_as_honest', 'taken_as_honest_if_good'):  # "all" by number, with ranges
                    text = out.get(k, '')
                    if 'every claim on file' in text:
                        for a, b in re.findall(r'#(\d+)(?: to #(\d+))?', text.split(': ', 1)[1]):
                            named |= set(range(int(a), int(b or a) + 1))
                self.assertEqual(named, every - bluffs(h), h)
        finally:
            g.close()

    def test_supposed_claims_are_named_too(self):
        t = day1(D, 'Empath')
        sup = [{'claim': {'seat': Fr, 'character': 'Soldier'}}, {'executed': E}, {'game_goes_on': True}]
        out = self.ask(t, honest_if_good='all', suppose=sup)
        self.assertEqual(out['taken_as_honest_if_good'], 'every claim on file: #1 to #5, and the supposed #S1')
        out = self.ask(t, honest_if_good=[C], suppose=sup)
        self.assertNotIn('#S1', out['taken_as_honest_if_good'])
        out = self.ask(t, assume_honest=[Fr], suppose=sup)
        self.assertEqual(out['taken_as_honest'], '#S1 Frankie Soldier')
        # the real tracker is not changed by naming them
        self.assertEqual(self.ask(t, assume_honest=[Fr])['taken_as_honest'], 'none: no claim on file by Frankie')

    def test_a_long_list_keeps_every_claim_and_says_so(self):
        t = tracker(A, 'Chef', events=[info(1, 'Chef', number=0), dawn(1)])
        claims = [{'seat': p, 'character': c} for p, c in zip(P9[1:], ('Empath', 'Monk', 'Soldier', 'Mayor', 'Slayer',
                                                                         'Virgin', 'Undertaker', 'Ravenkeeper'))]
        add_claims(t, claims)
        out = self.ask(t, honest_if_good=P9[1:])  # a list of names keeps the texts ("all" gives numbers only)
        self.assertIn('#8 Indigo Ravenkeeper', out['taken_as_honest_if_good'])
        with mock.patch.object(F, 'HONEST_TEXT', 60):
            text = self.ask(t, honest_if_good=P9[1:])['taken_as_honest_if_good']
        self.assertEqual(text, ', '.join(f'#{i + 1} {c["seat"]}' for i, c in enumerate(claims))
                         + ' (all of them, by number; list_claims gives their texts)')

    def test_through_the_server_with_the_ids_on_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = seat_folder(tmp, Fr, 'Monk', [dawn(1)], DAY1_CLAIMS)
            server = Server(folder, Fr, P7)
            server.call('withdraw_claim', {'id': 2, 'reason': 'entered wrongly'})
            text, err = server.call('ask', {'purpose': 't', 'operator': 'certain',
                                            'formula': {'seat': E, 'demon': True}, 'honest_if_good': '"all"'})
        self.assertFalse(err, text)
        self.assertEqual(json.loads(text)['taken_as_honest_if_good'], 'every claim on file: #1 and #3 to #6')

    def test_the_echo_of_the_what_ifs_in_the_tracker_form(self):
        self.assertEqual(honesty_echo({'assume_honest': [D], 'honest_if_good': 'all'}),
                         {'assuming_honest': [D], 'honest_if_good': 'all'})
        self.assertEqual(honesty_echo(None), {})
        self.assertEqual(honesty_echo('good'), {'honest_if_good': 'all'})
        self.assertEqual(honesty_echo([B]), {'assuming_honest': [B]})


class WhatIfNoteTests(unittest.TestCase):
    """note_on_what_ifs: a player whom honest_if_good alone makes evil."""

    def test_contradictory_claims_under_honest_if_good(self):
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        add_claims(t, [{'seat': B, 'character': 'Empath'}, {'seat': B, 'character': 'Monk'},
                       {'seat': C, 'character': 'Mayor'}])
        out = ask(t, operator='possible', formula={'seat': B, 'alignment': 'good'}, honest_if_good='all')
        self.assertFalse(out['possible'])
        self.assertEqual(out['note_on_what_ifs'], "Blair's claims #1 and #2 cannot all be honest reports in any "
                                                  "world that fits the facts on file, so honest_if_good alone makes "
                                                  "Blair evil here; with Blair left out of honest_if_good, Blair could "
                                                  "be good")
        self.assertNotIn('note_on_what_ifs', ask(t, operator='possible', formula={'seat': B, 'alignment': 'good'},
                                                 honest_if_good=[C]))
        # a claim that contradicts the seat's own result is named alone
        t.add_claim({'seat': D, 'character': 'Chef'})
        out = ask(t, operator='possible', formula={'seat': D, 'alignment': 'good'}, honest_if_good=[D])
        self.assertIn("Drew's claims #4 cannot be an honest report", out['note_on_what_ifs'])

    def test_an_admission_and_a_new_claim_under_honest_if_good(self):
        """A claim, the player's admission that it was false, and a new claim cannot all be honest reports: with
        honest_if_good "all" that player is evil by the what-if alone, and the note says so; without that player in
        honest_if_good, nothing is certain."""
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        t.add_claim({'seat': G, 'info': {'role': 'Investigator', 'night': 1, 'players': [B, D], 'character': 'Baron'}})
        t.add_admission(1)
        t.add_claim({'seat': G, 'character': 'Saint'})
        out = ask(t, operator='certain', formula={'seat': G, 'alignment': 'evil'}, honest_if_good='all')
        self.assertTrue(out['certain'])
        note = out['note_on_what_ifs']
        self.assertTrue(note.startswith("Gray's claims "), note)
        self.assertIn('honest_if_good alone makes Gray evil', note)
        out = ask(t, operator='certain', formula={'seat': G, 'alignment': 'evil'},
                  honest_if_good=[p for p in P7 if p not in (A, G)])
        self.assertNotIn('note_on_what_ifs', out)
        self.assertFalse(out['certain'])


class WhatIfStatedTests(unittest.TestCase):
    def test_every_answer_states_its_what_ifs_and_supposed_events(self):
        t = tracker(Fr, 'Empath', players=P7, events=[info(1, 'Empath', number=2), dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        keys = ['supposed', 'assuming_honest', 'honest_if_good']
        cases = [({'operator': 'possible', 'formula': {'seat': G, 'demon': True}}, ['none', 'none', 'none']),
                 ({'operator': 'which', 'which': DEMONS, 'honest_if_good': 'all'}, ['none', 'none', 'all']),
                 ({'operator': 'certain', 'formula': {'seat': G, 'demon': True}, 'assume_honest': [E]},
                  ['none', [E], 'none']),
                 ({'operator': 'which', 'which': DEMONS, 'suppose': [{'executed': [G, C]}]},
                  [['the execution today compared: Gray or Casey (each in compare)'], 'none', 'none']),
                 ({'operator': 'which', 'which': DEMONS, 'suppose': [{'executed': G}, {'game_goes_on': True},
                   {'nobody_dies_at_night': True},
                   {'claim': {'seat': C, 'info': {'role': 'Empath', 'night': 2, 'number': 'each'}}}]}, None)]
        for args, want in cases:
            out = ask(t, **args)
            head = [k for k in out if k in keys]
            self.assertEqual(head, keys, args)
            self.assertEqual(list(out).index('supposed'), list(out).index('asked') + 1)
            if want:
                self.assertEqual([out[k] for k in keys], want, args)


@unittest.skipUnless(VOLUME, 'set CLOCKTOWER_FORMULA_VOLUME=1 (30 games) or =N (N games) for the volume run')
class VolumeTests(unittest.TestCase):
    def test_volume(self):
        n = int(VOLUME) if VOLUME.isdigit() and int(VOLUME) > 1 else 30
        rng = random.Random(7)
        positions = 0
        for i in range(n):
            game = play(7000 + i, 7 + i % 6, biased=i % 2 == 1)
            for me in seats_of(game) if game.day >= 2 else []:
                for tr, honest, w in replay(game, me):
                    check_agreement(self, tr, honest)
                    check_conjunctions(self, tr, honest, rng)
                    check_truth(self, tr, honest, w, rng)
                    check_laws(self, tr, honest, rng, n=10)
                    check_counting(self, tr, honest, rng, n=5)
                    positions += 1
        self.assertGreater(positions, n)


if __name__ == '__main__':
    unittest.main()
