"""The ask tool's `which` and `suppose` (clocktower/solver/formula.py, suppose.py, case_split.py, endings.py), checked
without any model call:

which: the combinations listed are exactly the possible ones (brute force over every combination of truth values of a
   few atoms, each checked with `possible`, on positions replayed from simulated games), in the neutral order, with
   exact true-in-all and false-in-all; the templates ("each", "each living", "each Minion", ...) and their refusals; no
   count of how often an atom occurs; each listed combination's stories have the properties of check_family; a
   summarised combination has no count, says it is shortened and its state; a long answer drops in_some_story, then
   the stories, then rows, never past the limit.
suppose: the real tracker's state, answers and seat files are unchanged (byte for byte) by a supposed question; a
   supposed question answers as a tracker fed the same events would; the order rules and their messages, each refusal
   ending with a valid call; a supposed claim counts with its own bluff switch; the game goes on (the pending facts are
   applied at query time on a live tracker); how a supposed death can end the game (outcomes); executions compared.
case split: "each" in place of one value of one result answers once without that result and groups the result's legal
   values by the states they give every combination (or the two sides of possible and certain), checked against
   separate questions, one per value; wrong uses are refused with a message that names the fix and ends with a valid
   call; values not computed within the bound are listed as such; team changes against separate questions.
"""
import hashlib
import importlib.util
import itertools
import json
import random
import re
import tempfile
import unittest
from itertools import combinations
from pathlib import Path
from unittest import mock

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.characters import ALL, MINIONS, OUTSIDERS, TOWNSFOLK
from clocktower.game import ALL_NAMES
from clocktower.solver import case_split as CS
from clocktower.solver import endings as EN
from clocktower.solver import formula as F
from clocktower.solver import stories as ST
from clocktower.solver.engine_feed import seat_view, truth, truth_assumptions
from clocktower.solver.soundness import play
from clocktower.solver.suppose import hypothetical
from clocktower.solver.tool_server import Normalizer, SeatState, Server, run_tool
from clocktower.solver.tracker import WorldTracker

try:  # run by discover (tests/ on the path) or as tests.test_solver_which_suppose
    from solver_support import (DAY1_CLAIMS, DEMONS, EVIL_TEAMS, P7, P9, PAIRS, Judge, add_claims, ask, atom,
                                check_family, dawn, day1, default_games, info, rand_formula, replay, row_teams,
                                seat_folder, seats_of, tracker)
except ImportError:  # pragma: no cover
    from tests.solver_support import (DAY1_CLAIMS, DEMONS, EVIL_TEAMS, P7, P9, PAIRS, Judge, add_claims, ask, atom,
                                      check_family, dawn, day1, default_games, info, rand_formula, replay, row_teams,
                                      seat_folder, seats_of, tracker)

A, B, C, D, E, Fr, G, H, I = P9
NS = ST.NO_SWITCH
NONE, SWITCH, LEAST = ST.STATE_TEXT['none'], ST.STATE_TEXT['switch'], ST.STATE_TEXT['least']


def conj(hyps, values):
    return {'and': [h if v else {'not': h} for h, v in zip(hyps, values)]}


def brute(test, tr, hyps, cond=None, h=None):
    """Every combination of truth values of `hyps` (and the condition) checked with possible: the possible ones."""
    out = []
    for values in itertools.product((True, False), repeat=len(hyps)):
        fm = conj(hyps, values)
        if cond is not None:
            fm = {'and': [cond, fm]}
        if F.evaluate(tr, fm, h, want=('possible',), worlds=False)['possible']:
            out.append(values)
    return sorted(out, key=lambda c: [i for i, v in enumerate(c) if v])


def family_state(value):
    """'none' or 'switch' of a side or combination as its answer shows it: a listed story with no switch at all (its
    head exactly the no-switch words, not "beyond in_every_world"), or a summary's mark."""
    if isinstance(value, list):
        return 'none' if any(s.split(': ', 1)[0] == NS for s in value) else 'switch'
    return {'possible with no switch': 'none', 'possible only with a switch': 'switch'}[
        value['shortened'].rpartition('; ')[2]]


# ---- which -----------------------------------------------------------------------------------------------------------
class WhichTests(unittest.TestCase):
    def test_the_combinations_are_exactly_the_possible_ones(self):
        rng = random.Random(21)
        compared = listed = 0
        for game in default_games()[:2]:
            for me in seats_of(game):
                for k, (tr, honest, _) in enumerate(replay(game, me)):
                    if k not in (1, 2):
                        continue
                    for h in (None, 'good'):
                        hyps = [atom(rng, tr.players, tr.correct.night) for _ in range(rng.randint(2, 5))]
                        hyps = [x for i, x in enumerate(hyps) if x not in hyps[:i]]
                        cond = rand_formula(rng, tr.players, tr.correct.night, 2) if rng.random() < 0.5 else None
                        res = F.evaluate_which(tr, hyps, cond, h, why_not=False)
                        want = brute(self, tr, hyps, cond, h)
                        self.assertTrue(res['complete'])
                        self.assertEqual(res['combos'], want, (hyps, cond, h))
                        if want:  # exact: an atom true (false) in every possible combination
                            self.assertEqual(res['true_in_all'], [i for i in range(len(hyps))
                                                                  if all(c[i] for c in want)])
                            self.assertEqual(res['false_in_all'], [i for i in range(len(hyps))
                                                                   if not any(c[i] for c in want)])
                        compared += 1
                        listed += res['listed']
        self.assertGreater(compared, 10)
        self.assertGreater(listed, 5)

    def test_evil_teams_and_characters_by_template(self):
        game = default_games()[0]  # 7 players
        me = seats_of(game)[0]
        tr, honest, _ = list(replay(game, me))[1]
        res = F.evaluate_which(tr, [{'seat': 'each', 'alignment': 'evil'}], None, 'good', why_not=False)
        hyps = [{'seat': p, 'alignment': 'evil'} for p in tr.players]
        self.assertEqual(res['combos'], brute(self, tr, hyps, None, 'good'))
        self.assertTrue(all(sum(c) == 2 for c in res['combos']))   # 7 players: the Demon and one Minion
        self.assertEqual(res['words'], ['X is evil, for each player X'])
        other = next(p for p in tr.players if p != me)
        res = F.evaluate_which(tr, [{'seat': other, 'character': 'each'}], None, None, why_not=False)
        possible = [c for c in ALL if F.possible(tr, {'seat': other, 'character': c})['possible']]
        self.assertEqual([res['atoms'][c.index(True)].split(' the ')[-1] for c in res['combos']], possible)
        self.assertEqual(res['words'], [f'{other} is the C, for each character C'])
        res = F.evaluate_which(tr, [{'seat': other, 'character': 'each minion'}], None, None, why_not=False)
        self.assertEqual(len(res['atoms']), len(MINIONS))
        alive = [p for s, p in enumerate(tr.players) if s in tr.correct.alive]
        res = F.evaluate_which(tr, [{'seat': 'each living', 'demon': True}], None, None, why_not=False)
        self.assertEqual(res['atoms'], [f'{p} is the Demon' for p in alive])
        res = F.evaluate_which(tr, [{'seat': 'each', 'poisoned': True, 'night': 1}], None, None, why_not=False)
        self.assertEqual(len(res['atoms']), len(tr.players))

    def test_listed_combinations_carry_their_stories(self):
        rng = random.Random(22)
        checked = 0
        for game in default_games()[:2]:
            me = seats_of(game)[0]
            for k, (tr, honest, _) in enumerate(replay(game, me)):
                if k != 1:
                    continue
                for h in (None, {'honest_if_good': honest}):
                    hyps = [{'seat': p, 'alignment': 'evil'} for p in rng.sample(tr.players, 3)]
                    res = F.evaluate_which(tr, hyps, None, h, why_not=True)
                    self.assertTrue(res['listed'])
                    for c, data in zip(res['combos'], res['stories']):
                        J = Judge(tr, conj(hyps, c), h)
                        try:
                            check_family(self, J, data, res['forced'], 'holds', (hyps, c), limit=F.WHICH_STORIES)
                        finally:
                            J.close()
                        checked += 1
                    out = F.run_ask(tr, {'purpose': 't', 'operator': 'which', 'which': hyps,
                                         **({} if h is None else h)})
                    self.assertEqual(out['combinations'], len(res['combos']))
                    self.assertEqual([r['true'] for r in out['answers']],
                                     [[res['atoms'][i] for i, v in enumerate(c) if v] for c in res['combos']])
        self.assertGreater(checked, 5)

    def test_above_the_limit_every_combination_is_named_never_a_part(self):
        t = tracker(A, 'Empath', players=P7, events=[dawn(1)])
        out = ask(t, operator='which', which=EVIL_TEAMS)
        self.assertEqual(out['combinations'], 15)  # 15 possible pairs, all listed at 7 players (the limit is 15)
        self.assertEqual(len(out['answers']), 15)
        with mock.patch.object(F, 'WHICH_LIMIT', 12):  # above the limit every one is named, its stories left out
            out = ask(t, operator='which', which=EVIL_TEAMS)
        self.assertEqual((out['combinations'], len(out['answers'])), (15, 15))
        for row in out['answers']:
            self.assertEqual(list(row['stories']), ['shortened'])
            self.assertRegex(row['stories']['shortened'], r'^stories not searched: more than 12 combinations; '
                                                          r'possible (with no|only with a) switch$')
        self.assertEqual(out['note'], F.WHICH_ROWS.format(limit=12))
        with mock.patch.object(F, 'WHICH_CAP', 5):
            out = ask(t, operator='which', which=EVIL_TEAMS)
        self.assertEqual(out['combinations'], 'more than 5')
        with mock.patch.object(ST, 'BUDGET_CALLS', 4):
            out = ask(t, operator='which', which=EVIL_TEAMS)
        self.assertTrue(str(out['combinations']).startswith('at least'))
        self.assertIn('note_on_bound', out)
        # no answer counts how often an atom or a player occurs across combinations
        self.assertFalse({'evil_in_teams', 'counts', 'occurrences'} & set(ask(t, operator='which', which=EVIL_TEAMS)))
        # a condition narrows; an impossible one leaves no combination
        out = ask(t, operator='which', which=EVIL_TEAMS, condition={'seat': B, 'demon': True})
        self.assertEqual(out['combinations'], 5)
        self.assertTrue(all('Blair is evil' in r['true'] for r in out['answers']))
        out = ask(t, operator='which', which=[{'seat': B, 'alignment': 'evil'}], condition={'seat': A, 'demon': True})
        self.assertEqual((out['combinations'], out['note']), (0, 'no world fits the condition'))
        # "formula" is accepted as the condition with which
        self.assertEqual(ask(t, operator='which', which=EVIL_TEAMS, formula={'seat': B, 'demon': True})['combinations'],
                         5)

    def test_refusals(self):
        t = tracker(A, 'Empath', players=P7, events=[dawn(1)])
        for kw, part in (({'operator': 'which'}, '"which" is required'),
                         ({'operator': 'which', 'which': []}, 'list of atoms'),
                         ({'operator': 'which', 'which': [{'or': [{'seat': B, 'demon': True}]}]}, 'condition'),
                         ({'operator': 'which', 'which': [{'seat': 'each', 'character': 'each'}]}, 'one template'),
                         ({'operator': 'which', 'which': [{'seat': C, 'character': 'each Minion'},
                                                          {'seat': B, 'character': 'each'}]}, 'at most 24'),
                         ({'operator': 'which', 'which': [{'seat': 'Blare', 'demon': True}]}, 'Blair'),
                         ({'operator': 'which', 'which': [{'seat': B, 'demon': True}], 'condition': {'seat': B,
                          'demon': True}, 'formula': {'seat': B, 'demon': True}}, 'once'),
                         ({'operator': 'possible', 'which': [{'seat': B, 'demon': True}],
                           'formula': {'seat': B, 'demon': True}}, 'go with "operator": "which"')):
            text = F.ask_text(t, {'purpose': 'test', **kw})
            self.assertTrue(text.startswith('Error: '), (kw, text))
            self.assertIn(part, text, kw)

    def test_a_which_question_whose_what_ifs_admit_no_world_gets_the_groups(self):
        """A which question whose what-ifs admit no world names the players who cannot all be as assumed (the no-world
        result keeps its 'consistent': False beside the fields merged after it)."""
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        t.add_claim({'seat': B, 'character': 'Chef'})
        out = F.run_ask(t, {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'assume_honest': [B]})
        self.assertEqual((out['consistent'], out['not_all_honest']), (False, [[B]]))
        self.assertIn('at least one player cannot be as you assumed', out['note'])


class WhichSummaryTests(unittest.TestCase):
    def test_which_combinations_are_summarised_without_a_count(self):
        t = day1()
        out = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': PAIRS})
        self.assertEqual(out['combinations'], 15)
        self.assertLessEqual(len(json.dumps(out)), F.MAX_ANSWER)
        self.assertEqual(out['note'], F.WHICH_SUMMARY)
        summaries = [row for row in out['answers'] if isinstance(row['stories'], dict)]
        self.assertEqual(len(summaries), 9)
        for row in summaries:
            self.assertNotIn('stories', row['stories'])           # no number of stories per combination
            # "shortened" first; in_some_story kept where it fits (left out longest first, and said so)
            self.assertIn(list(row['stories']), (['shortened', 'in_some_story', 'forced_in_all'],
                                                 ['shortened', 'forced_in_all']))  # in_every_story: none here
            self.assertEqual(row['stories']['shortened'], 'more than 3 stories' + (
                '' if 'in_some_story' in row['stories'] else ', in_some_story left out too')
                + '; possible only with a switch')
        with mock.patch.object(F, 'MAX_ANSWER', 6000):  # with room, every summary keeps its in_some_story
            out = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': PAIRS})
        summaries = [row for row in out['answers'] if isinstance(row['stories'], dict)]
        self.assertTrue(all('in_some_story' in row['stories'] for row in summaries))
        # exact for the combination Alex and Blair (13 stories; 30 switches, too many to try every set): its stories
        # listed in full and checked by check_family (each possible and minimal, and no world of the combination outside
        # them, so exactly its minimal stories), their union against in_some_story
        first = summaries[0]
        self.assertEqual(first['true'], ['Alex is evil', 'Blair is evil'])
        fm = {'and': [{'seat': p, 'alignment': 'evil' if p in (A, B) else 'good'} for p in (A, B, C, D, E, G)]}
        with mock.patch.object(ST, 'STORY_LIMIT', 20):
            ex = F.evaluate(t, fm, None, want=('certain',), why_not=True)['explain']
        J = Judge(t, fm, None)
        try:
            self.assertTrue(check_family(self, J, ex['holds'], ex['forced'], 'holds', 'Alex and Blair', limit=20))
        finally:
            J.close()
        self.assertEqual(len(ex['holds']['stories']), 13)
        keys = {k for s in ex['holds']['stories'] for k in s['keys']}
        self.assertEqual(first['stories']['in_some_story'], ST.occurs_text(t, sorted(
            keys, key=lambda k: (k[1], ST.KINDS.index(k[0]), k[2:]))))
        self.assertEqual(first['stories']['in_some_story'], 'Drunk: Casey, Drew, Gray; poisoned on night 1: Drew, '
                         'Gray; Spy: Alex, Blair; Recluse: Casey, Ellis, Gray; bluff: Casey #6, Drew #5, Ellis #4, '
                         'Gray #1')
        # a combination listed with its stories stays a list of story lines
        listed = [row for row in out['answers'] if isinstance(row['stories'], list)]
        self.assertEqual(len(listed), 6)
        self.assertTrue(all(isinstance(x, str) for row in listed for x in row['stories']))

    def test_a_long_which_answer_drops_in_some_story_before_the_stories(self):
        t = day1()
        with mock.patch.object(F, 'MAX_ANSWER', 6000):
            full = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': PAIRS})
        n = len(json.dumps(full))
        with mock.patch.object(F, 'MAX_ANSWER', n - 200):
            out = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': PAIRS})
        self.assertLessEqual(len(json.dumps(out)), n - 200)
        self.assertEqual(out['note'], F.WHICH_SUMMARY)  # each summary says itself what it lost
        summaries = [row for row in out['answers'] if isinstance(row['stories'], dict)]
        kept = [row for row in summaries if 'in_some_story' in row['stories']]
        gone = [row for row in summaries if 'in_some_story' not in row['stories']]
        self.assertTrue(kept and gone)
        for row in gone:
            self.assertIn('in_some_story left out too; possible only with a switch', row['stories']['shortened'])
        self.assertGreaterEqual(min(len(r['stories']['in_some_story']) for r in full['answers']
                                    if isinstance(r['stories'], dict) and r['true'] in [g['true'] for g in gone]),
                                max(len(r['stories']['in_some_story']) for r in kept))  # the longest go first

        # ever shorter limits go through the steps in order (summaries, in_some_story left out, the stories left out
        # with their marks kept, the marks' states only, then the first combinations), never past the limit, and every
        # mark says the combination's state
        def phase(o):
            rows = o.get('answers')
            if 'shortened' in o:  # names first: the first combinations, and how many are left out
                self.assertTrue(o['shortened'].startswith(f'{len(rows)} of 15 combinations listed'), o['shortened'])
                return 4
            if all(list(r['stories']) == ['shortened'] for r in rows):
                if o['note'] == F.WHICH_STATES:  # then each mark keeps only its state, the note saying why once
                    for r in rows:
                        self.assertRegex(r['stories']['shortened'], '^possible (with no|only with a) switch$')
                    return 3.5
                self.assertEqual(o['note'], F.WHICH_DROPPED)
                for r in rows:
                    self.assertRegex(r['stories']['shortened'], '^stories left out to keep the answer short; possible '
                                                                '(with no|only with a) switch$')
                return 3
            if any(isinstance(r['stories'], dict) and 'in_some_story' not in r['stories'] for r in rows):
                return 2
            return 1
        seen = []
        for limit in range(n, 500, -100):
            with mock.patch.object(F, 'MAX_ANSWER', limit):
                o = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': PAIRS})
            self.assertLessEqual(len(json.dumps(o)), limit, limit)
            seen.append(phase(o))
        self.assertEqual(seen, sorted(seen))
        self.assertEqual(set(seen) - {3.5}, {1, 2, 3, 4})

    def test_no_answer_exceeds_the_cap(self):
        t = day1()
        for limit in range(3000, 5200, 100):
            with mock.patch.object(F, 'MAX_ANSWER', limit):
                for which in (PAIRS, PAIRS[:4], [{'seat': 'each', 'demon': True}]):
                    out = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': which})
                    self.assertLessEqual(len(json.dumps(out)), limit, (limit, which))

    def test_every_summary_says_it_is_shortened_and_its_state_computed_apart(self):
        """On simulated positions, every summary in an answer, at every limit, starts with "shortened", and its state is
        the state of that combination (checked with one solver question of our own: is there a world of it with every
        switch off?)."""
        marks = 0
        for game in default_games()[:2]:
            me = seats_of(game)[0]
            for k, (tr, honest, _) in enumerate(replay(game, me)):
                if k != 1:
                    continue
                for which in (EVIL_TEAMS[:1], DEMONS):
                    for h in (None, 'all'):
                        args = {'purpose': 't', 'operator': 'which', 'which': which}
                        if h:
                            args['honest_if_good'] = h
                        for limit in (5000, 3000, 1500):
                            with mock.patch.object(F, 'MAX_ANSWER', limit):
                                out = F.run_ask(tr, args)
                            for row in out.get('answers') or []:
                                if isinstance(row['stories'], dict):
                                    marks += 1
                                    self.assertEqual(family_state(row['stories']), self.state(tr, args, row['true']))
        self.assertGreater(marks, 20)

    @staticmethod
    def state(tr, args, true):
        """'none' if some world of the combination has every switch off (our own question: the combination and
        every switch off, with switches built by stories.switches), else 'switch'."""
        r = tr.correct
        f = r.f
        h = tr.honesty({'honest_if_good': args.get('honest_if_good')} if args.get('honest_if_good') else None)
        atoms, _ = F.which_atoms(args['which'], tr.players, r.alive, r.night)
        texts = [x for _, x in atoms]
        lits = [r.hypothesis(a) for a, _ in atoms]
        g = F._Gates(f)
        try:
            sw = [x for _, x in ST.switches(tr, g, h)]
            combo = [x if t in true else -x for x, t in zip(lits, texts) if not isinstance(x, bool)]
            ok = f.solve(tr._base(r, h) + [g.act] + combo + [-x for x in sw if not isinstance(x, bool)])
        finally:
            g.close()
        return 'none' if ok else 'switch'

    def test_the_mark_is_never_dropped_and_no_partial_list(self):
        t = day1()
        for limit in range(5000, 400, -150):
            with mock.patch.object(F, 'MAX_ANSWER', limit):
                out = F.run_ask(t, {'purpose': 'Which pairs?', 'operator': 'which', 'which': PAIRS})
            # names first; when even the marks do not fit, the first combinations are listed and "shortened" says how
            # many are left out
            self.assertIn('answers', out)
            if len(out['answers']) < out['combinations']:
                self.assertTrue(out['shortened'].startswith(f'{len(out["answers"])} of {out["combinations"]} '
                                                            'combinations listed'), out['shortened'])
                self.assertIn(f'the other {out["combinations"] - len(out["answers"])} are left out', out['shortened'])
            for row in out['answers']:
                if isinstance(row['stories'], dict):  # or the state alone, when the note says why once
                    self.assertRegex(row['stories']['shortened'], r'(; |^)possible (with no|only with a) switch$')
                    if not row['stories']['shortened'].startswith('possible'):
                        continue
                    self.assertEqual(out['note'], F.WHICH_STATES)


# ---- suppose ---------------------------------------------------------------------------------------------------------
def files(folder):
    return {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in sorted(Path(folder).iterdir())
            if p.name != 'tool_calls.jsonl'}


def state(t):
    r = t.correct
    return (json.dumps(t.snapshot(), sort_keys=True), sorted(r.alive), r.night, len(r.D), list(r.nights),
            list(r.pending), r.over, t.game_goes_on, len(t.claims))


SUPPOSE = [{'executed': C}, {'game_goes_on': True}, {'my_info': {'number': 1}}, {'dies_at_night': A},
           {'game_goes_on': True}]


def day2_tracker():
    """Drew, a good Empath at 7 players, on day 2 (an execution on day 1, a death on night 2), with claims."""
    t = tracker(D, 'Empath', players=P7, events=[
        {'type': 'my_info', 'night': 1, 'role': 'Empath', 'number': 1}, dawn(1),
        {'type': 'nomination', 'nominator': A, 'nominee': G, 'virgin_execution': False},
        {'type': 'execution', 'player': G, 'died': True},
        {'type': 'my_info', 'night': 2, 'role': 'Empath', 'number': 1}, dawn(2, Fr)])
    add_claims(t, [{'seat': C, 'info': {'role': 'Investigator', 'night': 1, 'players': [G, A],
                                        'character': 'Scarlet Woman'}},
                   {'seat': B, 'info': {'role': 'Librarian', 'night': 1, 'players': []}},
                   {'seat': A, 'character': 'Mayor'}, {'seat': E, 'character': 'Soldier'},
                   {'seat': G, 'info': {'role': 'Chef', 'night': 1, 'number': 1}}])
    t.game_goes_on = True
    return t


class SupposeTests(unittest.TestCase):
    def test_the_real_tracker_is_never_changed(self):
        t = day2_tracker()
        probe = [{'seat': p, 'demon': True} for p in P7] + [{'seat': p, 'alignment': 'evil'} for p in P7]
        before = state(t)
        answers = [F.evaluate(t, fm, None, worlds=False) for fm in probe]
        for op in ('possible', 'certain', 'which'):
            kw = {'which': [{'seat': 'each', 'alignment': 'evil'}]} if op == 'which' else \
                {'formula': {'seat': E, 'demon': True}}
            out = ask(t, operator=op, suppose=SUPPOSE + [{'claim': {'seat': B, 'character': 'Monk'}}], **kw)
            self.assertEqual(len(out['supposed']), 6)
        self.assertEqual(state(t), before)
        self.assertEqual([F.evaluate(t, fm, None, worlds=False) for fm in probe], answers)

    def test_the_seat_files_are_byte_identical(self):
        t = day2_tracker()
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch) / D
            folder.mkdir()
            (folder / 'seat.json').write_text(json.dumps({'me': D, 'players': P7, 'character': 'Empath'}))
            (folder / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in t.events))
            (folder / 'claims.jsonl').write_text(''.join(
                json.dumps({'op': 'add', 'id': c['id'],
                            'claim': {k: v for k, v in c.items() if k in ('seat', 'character', 'info')},
                            'after_events': c['after_events'], 'time': 1.0}) + '\n' for c in t.claims))
            before = files(folder)
            server = Server(folder, D, P7)
            text, err = server.call('ask', {'purpose': 'look ahead', 'operator': 'which',
                                            'which': [{'seat': 'each', 'alignment': 'evil'}], 'suppose': SUPPOSE})
            self.assertFalse(err, text)
            self.assertIn('supposed', json.loads(text))
            self.assertEqual(files(folder), before)
            snap = json.dumps(server.state.tracker.snapshot(), sort_keys=True)
            text2, _ = server.call('ask', {'purpose': 'now', 'operator': 'possible', 'formula': {'seat': C, 'demon':
                                                                                                    True}})
            self.assertEqual(json.dumps(server.state.tracker.snapshot(), sort_keys=True), snap)
            self.assertEqual(json.loads(text2)['supposed'], 'none')  # stated also when nothing is supposed
            self.assertEqual(files(folder), before)

    def test_a_supposed_question_answers_as_a_tracker_fed_the_events(self):
        t = day2_tracker()
        u = WorldTracker.restore(t.snapshot())
        for ev in ({'type': 'execution', 'player': C, 'died': True}, {'type': 'my_info', 'night': 3, 'role': 'Empath',
                                                                       'number': 1}, dawn(3, A)):
            u.add_event(ev)
        u.correct._flush()
        rng = random.Random(23)
        for _ in range(30):
            fm = rand_formula(rng, P7, 3, 2)
            for h in (None, 'good'):
                a = ask(t, operator='certain', formula=fm, suppose=SUPPOSE, **({} if h is None else
                                                                               {'honest_if_good': 'all'}))
                b = F.evaluate(u, fm, h, worlds=False)
                self.assertEqual(a['certain'], b['certain'], fm)
                self.assertEqual(ask(t, operator='possible', formula=fm, suppose=SUPPOSE)['possible'],
                                 F.evaluate(u, fm, None, worlds=False)['possible'], fm)

    def test_order_rules_and_messages(self):
        t = day2_tracker()
        for sup, part in (([{'dies_at_night': A}], 'today (day 2) has not ended yet'),
                          ([{'my_info': {'number': 1}}], 'has not ended yet'),
                          ([{'executed': G}], 'dead already'),
                          ([{'executed': C}, {'executed': B}], 'no day to end'),
                          ([{'executed': C}, {'my_info': {'number': 1}}], 'needs its night to end'),
                          ([{'executed': C}, {'my_info': {'number': 1}}, {'my_info': {'number': 0}}], 'one my_info'),
                          ([{'executed': C}, {'dies_at_night': C}], 'dead already'),
                          ([{'claim': {'seat': D, 'character': 'Monk'}}], 'you'),
                          ([{'claim': {'seat': B, 'info': {'role': 'Empath', 'night': 3, 'number': 1}}}], 'refused'),
                          ([{'executed': C, 'no_execution': True}], 'exactly one key'),
                          ([{'party': True}], 'unknown event'),
                          ([{'no_execution': 'yes'}], 'true'),
                          ([{'executed': C}] * 9, 'at most 8'),
                          ([], 'a list of events')):
            text = F.ask_text(t, {'purpose': 't', 'operator': 'possible', 'formula': {'seat': E, 'demon': True},
                                  'suppose': sup})
            self.assertTrue(text.startswith('Error: '), (sup, text))
            self.assertIn(part, text, sup)
        # a Monk is told nothing at night: no my_info to suppose
        m = tracker(A, 'Monk', players=P7, events=[dawn(1)])
        text = F.ask_text(m, {'purpose': 't', 'operator': 'possible', 'formula': {'seat': B, 'demon': True},
                              'suppose': [{'no_execution': True}, {'my_info': {'number': 1}}]})
        self.assertIn('told nothing at night', text)
        # an impossible own result is refused (the Empath sees 0 to 2)
        text = F.ask_text(t, {'purpose': 't', 'operator': 'possible', 'formula': {'seat': E, 'demon': True},
                              'suppose': [{'executed': C}, {'my_info': {'number': 3}}, {'dies_at_night': A}]})
        self.assertIn('impossible Empath result', text)

    def test_a_refused_suppose_list_ends_with_a_valid_suppose_call(self):
        bad = [[{'event': 'execution', 'player': C}],
               [{'party': True}], [{'executed': 'Zed'}], [{'no_execution': 'yes'}], [{'my_info': 1}],
               [{'dies_at_night': C}],                                     # before today's end
               [{'no_execution': True}, {'my_info': {'number': 1}}],      # a night without its end
               [{'executed': C}, {'executed': D}],                         # today ends once
               [{'no_execution': True}, {'nobody_dies_at_night': True}, {'dies_at_night': D}],  # day 2 not ended
               [{'claim': {'seat': D, 'character': 'Chef'}}],             # a claim about the seat itself
               [{'game_goes_on': True}] * 9, 'tomorrow', []]
        states = {'today on': [dawn(1)], 'today over': [dawn(1), {'type': 'execution', 'player': E, 'died': True}],
                  'day 2 on': [dawn(1), {'type': 'no_execution'}, dawn(2, A)]}
        for label, events in states.items():
            with tempfile.TemporaryDirectory() as tmp:
                folder = seat_folder(tmp, D, 'Empath', events, [c for c in DAY1_CLAIMS if c['seat'] != D])
                server = Server(folder, D, P7, max_calls=100)
                for suppose in bad:
                    text, err = server.call('ask', {'purpose': 'Who can be the Demon then?', 'operator': 'which',
                                                    'which': [{'seat': 'each living', 'demon': True}],
                                                    'suppose': suppose})
                    if not err:  # valid in this state (the night events once today is over)
                        continue
                    self.assertIn('suppose', text.split('Example of a valid ask call: ')[0], (label, suppose))
                    example = json.loads(text.split('Example of a valid ask call: ')[1].rstrip('.'))
                    self.assertIn('suppose', example, (label, suppose))
                    answer, err = server.call('ask', example)
                    self.assertFalse(err, (label, example, answer))
                    self.assertEqual(json.loads(answer)['supposed'][-1], 'the game goes on')
                # a refusal not about suppose keeps the general example
                text, err = server.call('ask', {'purpose': 't', 'operator': 'possible', 'formula': {'seat': 'Zed'}})
                self.assertTrue(err)
                self.assertIn('Example of a valid ask call: {"purpose": "Can that player be the Demon?"', text)
        # a day-1 refusal of an event written in another form: the exact text the player gets
        with tempfile.TemporaryDirectory() as tmp:
            folder = seat_folder(tmp, C, 'Investigator', [dawn(1)], [c for c in DAY1_CLAIMS if c['seat'] != C])
            text, err = Server(folder, C, P7).call('ask', {
                'purpose': 'Suppose Ellis is executed today: who can be the Demon then?', 'operator': 'which',
                'which': [{'seat': p, 'demon': True} for p in (A, G, B, D, Fr)], 'assume_honest': [D, B],
                'suppose': [{'event': 'execution', 'player': E}]})
        self.assertTrue(err)
        self.assertTrue(text.endswith('Example of a valid ask call: {"purpose": "If Alex is executed today and the '
                                      'game goes on, who can be the Demon?", "operator": "which", "which": [{"seat": '
                                      '"each living", "demon": true}], "suppose": [{"executed": "Alex"}, '
                                      '{"game_goes_on": true}]}'), text)

    def test_the_game_goes_on_and_the_open_end(self):
        t = day2_tracker()
        living_demon = {'or': [{'seat': p, 'demon': True} for p in (A, B, D, E)]}  # living after Casey's execution
        out = ask(t, operator='certain', formula=living_demon, suppose=[{'executed': C}])
        # the answer is about the worlds where the game goes on; the worlds where Casey's execution ended it (Casey the
        # Imp with no Minion to follow) are its outcomes, never mixed in
        self.assertTrue(out['certain'])
        self.assertNotIn('note_on_supposed', out)
        self.assertEqual(out['outcomes'][0]['after'], 'Casey is executed today (day 2)')
        self.assertIn('good wins: the Demon is dead (Casey was the Demon)', out['outcomes'][0])
        self.assertIn('note_on_outcomes', out)
        out = ask(t, operator='certain', formula=living_demon, suppose=[{'executed': C}, {'game_goes_on': True}])
        self.assertTrue(out['certain'])
        self.assertNotIn('note_on_supposed', out)
        self.assertNotIn('outcomes', out)  # game_goes_on leaves the ends of the game out
        self.assertEqual(out['supposed'], ['Casey is executed today (day 2)', 'the game goes on'])
        # a later event means the game went on after the earlier ones
        out = ask(t, operator='certain', formula={'or': [{'seat': p, 'demon': True} for p in (B, D, E)]},
                  suppose=[{'executed': C}, {'dies_at_night': A}, {'game_goes_on': True}])
        self.assertTrue(out['certain'])

    def test_the_server_reads_supposed_events_forgivingly(self):
        n = Normalizer(P7)
        args = n({'formula': {'seat': 'blair', 'demon': True}, 'which': [{'seat': 'each', 'alignment': 'evil'}],
                  'suppose': [{'executed': ' casey '}, {'game_goes_on': 'true'}, {'dies_at_night': 'Alex (dead)'},
                              {'claim': {'seat': 'drew', 'character': 'the monk'}}]})
        self.assertEqual(args['suppose'], [{'executed': C}, {'game_goes_on': True}, {'dies_at_night': A},
                                           {'claim': {'seat': D, 'character': 'Monk'}}])
        self.assertEqual(args['which'], [{'seat': 'each', 'alignment': 'evil'}])

    def test_a_supposed_claim_counts_with_its_own_switch(self):
        t = day2_tracker()
        fm = {'seat': B, 'alignment': 'evil'}
        out = ask(t, operator='certain', formula=fm,
                  suppose=[{'claim': {'seat': E, 'info': {'role': 'Empath', 'night': 2, 'number': 0}}}])
        self.assertEqual(out['supposed'], ['#S1 Ellis: Empath, night 2, number 0 (a supposed claim)'])
        self.assertIn('#S1', json.dumps(out))

    def test_a_day_2_look_ahead_ties_tomorrow_as_today(self):
        """Drew the Empath on day 2 (two 1s): if Casey is executed and the game goes on, Alex dies in the night and
        Drew's Empath shows 1 again. The evil teams of that look-ahead, and whether each needs a switch, are exactly
        those of a tracker fed those events."""
        t = day2_tracker()
        out = ask(t, operator='which', which=EVIL_TEAMS, suppose=SUPPOSE)
        u = WorldTracker.restore(t.snapshot())
        for ev in ({'type': 'execution', 'player': C, 'died': True}, {'type': 'my_info', 'night': 3, 'role': 'Empath',
                                                                       'number': 1}, dawn(3, A)):
            u.add_event(ev)
        u.game_goes_on = True
        fed = F.run_ask(u, {'purpose': 't', 'operator': 'which', 'which': EVIL_TEAMS})
        self.assertEqual([r['true'] for r in out['answers']], [r['true'] for r in fed['answers']])
        self.assertEqual([family_state(r['stories']) for r in out['answers']],
                         [family_state(r['stories']) for r in fed['answers']])


class GameGoesOnTests(unittest.TestCase):
    def test_pending_facts_apply_at_query_time_on_a_live_tracker(self):
        # an execution on day 1 and a death on night 2: until the game is seen to go on, a world where the executed
        # player was the only Minion and the dead one the Imp who killed himself (no Demon left) still counts
        t = tracker(A, 'Empath', players=P7, events=[dawn(1), {'type': 'execution', 'player': B, 'died': True},
                                                     dawn(2, C)])
        no_demon = {'not': {'or': [{'seat': p, 'demon': True} for p in P7]}}
        self.assertTrue(F.possible(t, no_demon)['possible'])
        t.game_goes_on = True
        self.assertFalse(F.possible(t, no_demon)['possible'])
        self.assertTrue(t.correct.pending)                      # nothing permanent: the pending list is kept
        t.game_goes_on = False
        self.assertTrue(F.possible(t, no_demon)['possible'])
        # the tracker's own queries read the same base
        t.game_goes_on = True
        self.assertTrue(t.check([{'seat': D, 'demon': True}], None)['possible'])
        self.assertFalse(t.check([{'seat': p, 'demon': False} for p in P7])['possible'])

    def test_the_tool_server_treats_its_seat_as_live(self):
        with tempfile.TemporaryDirectory() as scratch:
            folder = Path(scratch) / A
            folder.mkdir()
            (folder / 'seat.json').write_text(json.dumps({'me': A, 'players': P7, 'character': 'Empath'}))
            evs = [dawn(1), {'type': 'execution', 'player': B, 'died': True}, dawn(2, C)]
            (folder / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in evs))
            st = SeatState(folder, A, P7)
            st.sync()
            self.assertTrue(st.tracker.game_goes_on)
            out, _ = run_tool(st, 'ask', {'purpose': 'is there a Demon?', 'operator': 'certain',
                                          'formula': {'or': [{'seat': p, 'demon': True} for p in P7]}})
            self.assertTrue(out['certain'])

    def test_the_truth_stays_consistent_wherever_the_game_went_on(self):
        checked = 0
        for seed, players in ((6100, 7), (6201, 9), (6302, 8)):
            game = play(seed, players, biased=True)
            t = truth(game.events)
            for me in game.names[:3]:
                players_, character, evs = seat_view(game.events, me)
                tr = WorldTracker(players_, me, character)
                r = tr.correct
                for i, ev in enumerate(evs):
                    tr.add_event(ev)
                    tr.game_goes_on = not (i + 1 < len(evs) and evs[i + 1]['type'] == 'game_over')
                    self.assertTrue(r.f.solve(truth_assumptions(r, t) + tr._base(r)), (seed, me, ev))
                    checked += bool(r.pending) and tr.game_goes_on
        self.assertGreater(checked, 5)


# ---- the case split: "each" in place of one result's value -----------------------------------------------------------
def answer_states(ans, op):
    """('ok', {row: state}), ('rows', count) for a which answer given as a number, or ('no world',) when no world fits:
    the states a separate question's answer shows (read back without case_split.py)."""
    if ans.get('consistent') is False:
        return ('no world',)
    if op == 'which':
        if 'answers' not in ans:
            return ('rows', ans['combinations'], ans.get('true_in_all'), ans.get('false_in_all'))
        return ('ok', {', '.join(r['true']) or 'no atom true': family_state(r['stories']) for r in ans['answers']})
    every = 'switch' if ans.get('in_every_world') else 'none'
    v = ans['verdict']
    if v.startswith('certain'):
        return ('ok', {'the formula is true': every})
    if v.startswith('impossible'):
        return ('ok', {'the formula is false': every})
    return ('ok', {'the formula is true': family_state(ans['holds_if']),
                   'the formula is false': family_state(ans['fails_if'])})


def with_value(args, value):
    """args with its "each" replaced by `value`."""
    out = json.loads(json.dumps(args))
    for ev in out['suppose']:
        for kind in ('my_info', 'claim'):
            if kind in ev:
                box = ev[kind] if kind == 'my_info' else ev[kind]['info']
                for k, v in box.items():
                    if v == 'each':
                        box[k] = value
                        return out
    raise AssertionError('no each')


def without(args):
    out = json.loads(json.dumps(args))
    out['suppose'] = [ev for ev in out['suppose'] if 'each' not in json.dumps(ev)]
    if not out['suppose']:  # the result was the only supposed event: the question without suppose
        del out['suppose']
    return out


def group_values(split, values):
    """[(values of a group, group)] of a case split answer (a single group with no change included)."""
    split_groups = split.get('groups')
    if split_groups is None:
        split_groups = [split] if 'values' in split else []  # one group with no change: its fields are the split's
    out = []
    named = {json.dumps(v) for k in ('cannot_happen', 'no_world_with_your_what_ifs', 'not_computed')
             for v in split.get(k, [])}
    for g in split_groups:
        if isinstance(g['values'], list):
            named |= {json.dumps(v) for v in g['values']}
    for g in split_groups:
        vs = g['values'] if isinstance(g['values'], list) else [v for v in values if json.dumps(v) not in named]
        out.append((vs, g))
    return out


TEAM_KEYS = ('teams_now_impossible', 'teams_now_only_with_a_switch', 'teams_now_possible_with_no_switch')


def check_against_separate(test, t, args, label=''):
    """The case split of `args` against one separate question per value and one without the result: the same states
    for without_the_result, the same grouping of the values, the same changes in each group, and the values that fit
    no world. Returns the case split answer."""
    op = args['operator']
    out = F.run_ask(t, args)
    test.assertIn('case_split', out, label)
    split = out['case_split']
    each = CS.find_each(t, args['suppose'])
    free = answer_states(F.run_ask(t, without(args)), op)
    test.assertEqual(answer_states(out['without_the_result'], op), free, label)
    raw = {json.dumps(v): F.run_ask(t, with_value(args, v)) for v in each.values}
    seps = {k: answer_states(a, op) for k, a in raw.items()}
    nowhere = sorted(k for k, s in seps.items() if s == ('no world',))
    test.assertEqual(sorted(json.dumps(v) for k in ('cannot_happen', 'no_world_with_your_what_ifs')
                            for v in split.get(k, [])), nowhere, label)
    test.assertNotIn('not_computed', split, label)
    if free[0] != 'ok':  # more combinations than are listed: per group, their number
        for vs, g in group_values(split, each.values):
            for v in vs:
                test.assertEqual(seps[json.dumps(v)][1], g['combinations'], label)
        return out
    parts = {}
    for v in each.values:
        if seps[json.dumps(v)][0] == 'ok':
            parts.setdefault(json.dumps(sorted(seps[json.dumps(v)][1].items())), []).append(v)
    split_groups = group_values(split, each.values)
    # the values are grouped by their states and by the stories of the rows whose state stays
    # (same_state_other_stories), so the case split's groups refine the grouping by states: each lies within one
    # group of equal states, every value is in one, and two groups within the same states differ in those stories
    block = {json.dumps(v): k for k, vs in parts.items() for v in vs}
    test.assertEqual(sorted(json.dumps(v) for vs, _ in split_groups for v in vs), sorted(block), label)
    for vs, g in split_groups:
        test.assertEqual(len({block[json.dumps(v)] for v in vs}), 1, (label, vs))
    for (vs1, g1), (vs2, g2) in combinations(split_groups, 2):
        if block[json.dumps(vs1[0])] == block[json.dumps(vs2[0])]:  # or in what they do to the evil teams
            test.assertNotEqual([g1.get(k) for k in ('same_state_other_stories',) + TEAM_KEYS],
                                [g2.get(k) for k in ('same_state_other_stories',) + TEAM_KEYS], label)
    # the stories shown for a row are those the separate question with that value shows (which questions, rows that
    # the separate answer did not shorten for length)
    for vs, g in split_groups:
        other = g.get('same_state_other_stories')
        if op != 'which' or not isinstance(other, dict):
            continue
        sep = raw[json.dumps(vs[0])]
        sep_rows = {', '.join(r['true']) or 'no atom true': r['stories'] for r in sep.get('answers', [])}
        for row, stories in other.items():
            shown = sep_rows[row]
            if isinstance(shown, dict) and shown.get('shortened', '').startswith(('to keep', 'stories left out')):
                continue
            test.assertEqual(stories, shown, (label, vs, row))
    keys = {'impossible': 'now_impossible', 'switch': 'now_only_with_a_switch', 'none': 'now_possible_with_no_switch'}
    for vs, g in split_groups:
        after = seps[json.dumps(vs[0])][1]
        want = {}
        for row in set(free[1]) | set(after):
            b, a = free[1].get(row, 'impossible'), after.get(row, 'impossible')
            if b != a:
                want.setdefault(keys[a], []).append(row)
        if 'rows' in split:
            got = {k: g[k] for k in keys.values() if g.get(k)}
            test.assertEqual(got, {k: len(x) for k, x in want.items()}, label)
        else:
            got = {k: sorted(g[k]) for k in keys.values() if k in g}
            test.assertEqual(got, {k: sorted(x) for k, x in want.items()}, (label, vs))
        if op != 'which':
            verdict = ('impossible' if 'the formula is true' not in after else 'certain'
                       if 'the formula is false' not in after else 'possible but not certain')
            test.assertEqual(g['verdict'], verdict, label)
        # every world needs a switch with these values, where some world needed none without them: said, never hidden
        test.assertEqual('every_world_needs_a_switch' in g, any(s == 'none' for s in free[1].values())
                         and not any(s == 'none' for s in after.values()), label)
    if 'states' in split:  # one group with no change: the sentence, never "tells nothing"
        test.assertEqual(len(parts), 1)
        test.assertNotIn('same_state_other_stories', split)
        test.assertNotRegex(split['states'], r'tells? (you )?nothing|cannot change|no information|useless')
        test.assertIn('which the tool does not compute', split['states'])
    return out


def empath_day2(me=D):
    """Drew the Empath on day 2 (numbers 1 and 1 on nights 1 and 2), with the day-1 claims."""
    t = tracker(me, 'Empath', players=P7, events=[info(1, 'Empath', number=1), dawn(1), {'type': 'no_execution'},
                                                 info(2, 'Empath', number=1), dawn(2, B)])
    add_claims(t, [c for c in DAY1_CLAIMS if c['seat'] not in (me, B)])
    return t


LOOK = [{'executed': E}, {'game_goes_on': True}, {'my_info': {'number': 'each'}}, {'dies_at_night': A},
        {'game_goes_on': True}]


class CaseSplitTests(unittest.TestCase):
    def test_against_separate_questions_on_hand_positions(self):
        t = empath_day2()
        for op, extra in (('which', {'which': EVIL_TEAMS}), ('which', {'which': DEMONS, 'honest_if_good': 'all'}),
                          ('which', {'which': DEMONS, 'condition': {'seat': C, 'alignment': 'good'}}),
                          ('certain', {'formula': {'seat': C, 'alignment': 'evil'}, 'honest_if_good': 'all'}),
                          ('possible', {'formula': {'seat': G, 'demon': True}})):
            args = {'purpose': 't', 'operator': op, **extra, 'suppose': LOOK}
            check_against_separate(self, t, args, (op, extra))
        # supposed claims: an Empath number, a Fortune Teller's yes, an Investigator's character, a Washerwoman's pair,
        # a Librarian's pair (with "zero Outsiders"), an Undertaker's character
        t = day1(Fr, 'Monk')
        claims = [{'seat': D, 'info': {'role': 'Empath', 'night': 1, 'number': 'each'}},
                  {'seat': A, 'info': {'role': 'Fortune Teller', 'night': 1, 'players': [C, G], 'yes': 'each'}},
                  {'seat': C, 'info': {'role': 'Investigator', 'night': 1, 'players': [G, A], 'character': 'each'}},
                  {'seat': E, 'info': {'role': 'Washerwoman', 'night': 1, 'players': 'each', 'character': 'Chef'}},
                  {'seat': B, 'info': {'role': 'Librarian', 'night': 1, 'players': 'each', 'character': 'Saint'}}]
        for claim in claims:
            for extra in ({'which': DEMONS}, {'which': DEMONS, 'honest_if_good': 'all'}):
                args = {'purpose': 't', 'operator': 'which', **extra, 'suppose': [{'claim': claim}]}
                check_against_separate(self, t, args, (claim, extra))
        t = tracker(D, 'Empath', players=P7, events=[dawn(1), {'type': 'execution', 'player': E, 'died': True}])
        args = {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'honest_if_good': 'all',
                'suppose': [{'nobody_dies_at_night': True},
                            {'claim': {'seat': G, 'info': {'role': 'Undertaker', 'night': 2, 'player': E,
                                                           'character': 'each'}}}, {'game_goes_on': True}]}
        out = check_against_separate(self, t, args, 'Undertaker')
        self.assertEqual(out['supposed'][1], '#S1 Gray: Undertaker, night 2, player "Ellis", character "each" (a '
                                             'supposed claim; every value: see case_split)')

    def test_against_separate_questions_on_simulated_positions(self):
        rng = random.Random(32)
        checked = 0
        for game in default_games()[:2]:
            for me in seats_of(game)[:1]:
                for k, (tr, honest, _) in enumerate(replay(game, me)):
                    if k not in (1, 2):
                        continue
                    r = tr.correct
                    alive = [p for i, p in enumerate(tr.players) if i in r.alive and p != tr.me]
                    claim = rng.choice([{'role': 'Empath', 'night': r.night, 'number': 'each'},
                                        {'role': 'Investigator', 'night': 1, 'players': alive[1:3],
                                         'character': 'each'},
                                        {'role': 'Fortune Teller', 'night': r.night, 'players': alive[:2],
                                         'yes': 'each'}])
                    for extra in ({'operator': 'which', 'which': DEMONS},
                                  {'operator': 'which', 'which': DEMONS, 'honest_if_good': honest},
                                  {'operator': 'certain', 'formula': {'seat': alive[0], 'alignment': 'evil'},
                                   'honest_if_good': 'all'}):
                        args = {'purpose': 't', **extra, 'suppose': [{'claim': {'seat': alive[0], 'info': claim}}]}
                        check_against_separate(self, tr, args, (game.names, k, args))
                        checked += 1
        self.assertGreaterEqual(checked, 9)

    def test_wrong_uses_are_refused_with_a_valid_example(self):
        t = empath_day2()
        bad = {
            'twice': [{'executed': E}, {'my_info': {'number': 'each'}}, {'dies_at_night': A},
                      {'claim': {'seat': C, 'info': {'role': 'Empath', 'night': 3, 'number': 'each'}}}],
            'character claim': [{'claim': {'seat': C, 'character': 'each'}}],
            'the Fortune Teller\'s choice': [{'claim': {'seat': C, 'info': {'role': 'Fortune Teller', 'night': 2,
                                                                            'players': 'each', 'yes': True}}}],
            'the Ravenkeeper\'s choice': [{'claim': {'seat': C, 'info': {'role': 'Ravenkeeper', 'night': 2,
                                                                         'player': 'each', 'character': 'Imp'}}}],
            'the Undertaker\'s player': [{'claim': {'seat': C, 'info': {'role': 'Undertaker', 'night': 2,
                                                                        'player': 'each', 'character': 'Imp'}}}],
            'inside a list': [{'claim': {'seat': C, 'info': {'role': 'Investigator', 'night': 1,
                                                             'players': [A, 'each'], 'character': 'Spy'}}}],
            'the night': [{'claim': {'seat': C, 'info': {'role': 'Empath', 'night': 'each', 'number': 1}}}],
            'the player': [{'claim': {'seat': 'each', 'info': {'role': 'Empath', 'night': 2, 'number': 1}}}],
            'a Monk': [{'claim': {'seat': C, 'info': {'role': 'Monk', 'night': 2, 'player': 'each'}}}],
            'no such field': [{'claim': {'seat': C, 'info': {'role': 'Empath', 'night': 2, 'number': 1,
                                                             'yes': 'each'}}}],
            'a pair with no character': [{'claim': {'seat': C, 'info': {'role': 'Librarian', 'night': 1,
                                                                        'players': 'each'}}}]}
        words = {'twice': 'stands for the value of one result only, and this suppose list has it 2 times',
                 'character claim': 'which character a player claims is their choice, not a result',
                 'the Fortune Teller\'s choice': 'whom the Fortune Teller checks is their choice, not a result',
                 'the Ravenkeeper\'s choice': 'whom the Ravenkeeper picks is their choice, not a result',
                 'the Undertaker\'s player': 'the player executed that day, not a result',
                 'inside a list': 'stands for the whole value of one field',
                 'the night': 'the night of a result is named, not "each"',
                 'the player': '"each" stands for a value in a claimed result',
                 'a Monk': 'the Monk is shown no result',
                 'no such field': 'has no field "yes" that "each" can stand for',
                 'a pair with no character': 'with "players": "each", name the character shown with the pair'}
        for name, sup in bad.items():
            text = F.ask_text(t, {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'suppose': sup})
            self.assertTrue(text.startswith('Error: '), (name, text))
            self.assertIn(words[name], text, name)
            example = json.loads(text.split('Example of a valid ask call: ')[1])
            self.assertIn('each', json.dumps(example['suppose']), name)
            self.assertIn('case_split', F.run_ask(t, example), name)  # the example itself runs
        # through the server's argument reading: "Each" and " each " are "each"
        args = Normalizer(P7)({'purpose': 't', 'operator': 'which', 'which': DEMONS,
                               'suppose': [{'claim': {'seat': C, 'info': {'role': 'Empath', 'night': 2,
                                                                          'number': ' Each '}}}]})
        self.assertIn('case_split', F.run_ask(t, args))
        # a suppose list that does not fit the game is refused as before, with a suppose example
        text = F.ask_text(t, {'purpose': 't', 'operator': 'which', 'which': DEMONS,
                              'suppose': [{'my_info': {'number': 'each'}}]})
        self.assertIn('has not ended yet', text)
        self.assertIn('Example of a valid ask call', text)

    def test_legal_values(self):
        self.assertEqual(CS.legal_values('Empath', 'number', P7, D), [0, 1, 2])
        self.assertEqual(CS.legal_values('Chef', 'number', P7, D), [0, 1, 2, 3, 4])
        self.assertEqual(CS.legal_values('Fortune Teller', 'yes', P7, D), [True, False])
        self.assertEqual(CS.legal_values('Undertaker', 'character', P7, D), list(ALL))
        self.assertEqual(CS.legal_values('Ravenkeeper', 'character', P7, D), list(ALL))
        self.assertEqual(CS.legal_values('Washerwoman', 'character', P7, D), list(TOWNSFOLK))
        self.assertEqual(CS.legal_values('Librarian', 'character', P7, D), list(OUTSIDERS))
        self.assertEqual(CS.legal_values('Investigator', 'character', P7, D), list(MINIONS))
        pairs = CS.legal_values('Washerwoman', 'players', P7, D)
        self.assertEqual(len(pairs), 15)
        self.assertTrue(all(D not in p and len(set(p)) == 2 for p in pairs))
        self.assertEqual(CS.legal_values('Librarian', 'players', P7, D), pairs + [[]])
        self.assertEqual(len(CS.legal_values('Investigator', 'players', ALL_NAMES[:15], 'Alex')), 91)

    def test_values_not_computed_are_listed_never_left_out(self):
        t = empath_day2()
        args = {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'suppose': [{'claim': {'seat': C, 'info': {
            'role': 'Undertaker', 'night': 2, 'player': E, 'character': 'each'}}}]}
        with mock.patch.object(CS, 'SPLIT_SECONDS', 0.0):
            out = F.run_ask(t, args)
        split = out['case_split']
        self.assertEqual(split['not_computed'], list(ALL))
        self.assertNotIn('groups', split)
        self.assertIn('nothing is said about them', split['note_on_bound'])
        clock = iter([0.0] + [0.0] * 5 + [100.0] * 100)  # the case split's clock: the bound reached after 5 values
        with mock.patch.object(CS, '_clock', lambda: next(clock)):
            out = F.run_ask(t, args)
        split = out['case_split']
        computed = [v for vs, _ in group_values(split, ALL) for v in vs]
        self.assertTrue(split['not_computed'] and computed)
        self.assertEqual(sorted(computed + split['not_computed']), sorted(ALL))
        self.assertEqual(split['not_computed'], list(ALL)[len(computed):])  # in order, every one after the bound

    def test_cannot_happen_and_no_world_with_the_what_ifs(self):
        t = empath_day2()
        args = {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'suppose': LOOK}
        real = CS.states_of

        def fake(tracker_, op, a, h, stories=True, **kw):  # value 0: no world at all; value 2: none with the what-ifs
            info_ev = next((e for e in tracker_.events if e.get('type') == 'my_info' and e.get('night') == 3), None)
            if info_ev and info_ev['number'] == 0:
                return {'status': 'cannot happen'}
            if info_ev and info_ev['number'] == 2:
                return {'status': 'no world'}
            return real(tracker_, op, a, h, stories, **kw)
        with mock.patch.object(CS, 'states_of', fake):
            out = F.run_ask(t, args)
        split = out['case_split']
        self.assertEqual((split['cannot_happen'], split['no_world_with_your_what_ifs']), ([0], [2]))
        self.assertEqual([vs for vs, _ in group_values(split, [0, 1, 2])], [[1]])
        # and for real: with assume_honest on a supposed claim no honest report can make
        t = day1(Fr, 'Monk')
        out = F.run_ask(t, {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'assume_honest': [G],
                            'suppose': [{'claim': {'seat': G, 'info': {'role': 'Chef', 'night': 1,
                                                                       'number': 'each'}}}]})
        self.assertIn('case_split', out)
        self.assertNotIn('cannot_happen', out['case_split'])  # a claim can always be a lie of an evil player

    def test_the_same_states_for_every_value_is_said_without_saying_it_tells_nothing(self):
        t = empath_day2()
        for which, claim in (([{'in_play': 'Baron'}], {'seat': G, 'info': {'role': 'Empath', 'night': 2,
                                                                           'number': 'each'}}),
                             ([{'seat': G, 'alignment': 'evil'}], {'seat': C, 'info': {'role': 'Chef', 'night': 1,
                                                                                       'number': 'each'}})):
            out = check_against_separate(self, t, {'purpose': 't', 'operator': 'which', 'which': which,
                                                   'suppose': [{'claim': claim}]})
            split = out['case_split']
            # here every value changes the same stories in the same way (the claim itself makes its player evil in the
            # story with no switch, whatever its value): one group with every value and those stories, no sentence
            self.assertEqual(len(split['groups']), 1)
            g = split['groups'][0]
            self.assertEqual(g['values'], CS.legal_values(claim['info']['role'], 'number', P7, claim['seat']))
            self.assertFalse(any(k.startswith('now_') for k in g))
            self.assertIsInstance(g['same_state_other_stories'], dict)
            self.assertNotIn('states', split)
        # a value of a separate group that changes nothing is a group like any other; the sentence is only for all
        for text in (CS.SAME_WHICH, CS.SAME_SIDES, CS.NOTE_WHICH, CS.NOTE_SIDES, CS.NOTE_COUNTS):
            self.assertNotRegex(text, r'tells? (you )?nothing|cannot change|useless|likelier|more likely|stronger')
        self.assertIn('may still change', CS.SAME_WHICH)

    def test_the_answer_fits_and_long_value_lists_are_named_by_what_they_are_not(self):
        t = tracker(A, 'Chef', players=ALL_NAMES[:12], events=[info(1, 'Chef', number=0), dawn(1)])
        args = {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'suppose': [{'claim': {'seat': B, 'info': {
            'role': 'Washerwoman', 'night': 1, 'players': 'each', 'character': 'Chef'}}}]}
        out = F.run_ask(t, args)
        self.assertLessEqual(len(json.dumps(out)), F.MAX_ANSWER)
        split = out['case_split']
        texts = [g['values'] for _, g in group_values(split, CS.legal_values('Washerwoman', 'players', t.players, B))
                 if isinstance(g['values'], str)] + ([split['values']] if isinstance(split.get('values'), str) else [])
        self.assertTrue(any(re.match(r'(all 55 values|every value of this result not named elsewhere in case_split '
                                     r'\(\d+ of 55\))$', x) for x in texts), split)


class CaseSplitTeamTests(unittest.TestCase):
    def test_a_team_change_the_row_says_is_not_repeated(self):
        """Evil-team rows: a value that moves the row "Alex is evil, Casey is evil" to "only with a switch" says it in
        now_only_with_a_switch; its two teams, spelled out by the row, are not repeated in teams_now_."""
        t = tracker(D, 'Empath', players=P7, events=[info(1, 'Empath', number=0), dawn(1)])
        out = ask(t, operator='which', which=EVIL_TEAMS, honest_if_good='all',
                  suppose=[{'no_execution': True}, {'my_info': {'number': 'each'}}, {'nobody_dies_at_night': True}])
        self.assertIn('groups', out['case_split'])
        for g in out['case_split'].get('groups', []):
            self.assertFalse([k for k in g if k.startswith('teams_now_')], g)

    def test_team_changes_against_the_teams_of_separate_questions(self):
        """Demon rows from the seat's own next Empath number: each group's team changes are exactly the teams whose
        state differs between the question without the result and the question with that value, inside rows possible
        in both (our own queries)."""
        t = tracker(D, 'Empath', players=P7, events=[info(1, 'Empath', number=1), dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        sup = [{'no_execution': True}, {'my_info': {'number': 'each'}}, {'nobody_dies_at_night': True},
               {'game_goes_on': True}]
        out = ask(t, operator='which', which=DEMONS, honest_if_good='all', suppose=sup)
        free = hypothetical(t, sup[:1] + sup[2:], close=True)[0]
        atoms = F.which_atoms(DEMONS, P7, free.correct.alive, free.correct.night)[0]
        for g in out['case_split'].get('groups', [out['case_split']]):
            for v in g['values']:
                copy = hypothetical(t, sup[:1] + [{'my_info': {'number': v}}] + sup[2:], close=True)[0]
                want = {}
                for hyp, text in atoms:
                    before = row_teams(free, {'honest_if_good': 'all'}, [(hyp, True)] +
                                       [(h2, False) for h2, _ in atoms if h2 != hyp])
                    after = row_teams(copy, {'honest_if_good': 'all'}, [(hyp, True)] +
                                      [(h2, False) for h2, _ in atoms if h2 != hyp])
                    if not before or not after:
                        continue
                    for tm, st in before.items():
                        now = after.get(tm, 'impossible')
                        if now != st:
                            want.setdefault({'impossible': 'teams_now_impossible', 'switch':
                                             'teams_now_only_with_a_switch'}[now], set()).add(tm)
                got = {k: {(d[:-len(ST.DEMON_WITH)], frozenset([d[:-len(ST.DEMON_WITH)], p])) for d, ps_ in box.items()
                           for p in ps_} for k, box in g.items() if k.startswith('teams_now_')}
                self.assertEqual(got, want, v)


# ---- outcomes of supposed deaths, executions compared --------------------------------------------------------------
def endings_of(out):
    """{after: {outcome: value}} of an answer's outcomes (their other_teams left out)."""
    return {e['after']: {k: v for k, v in e.items() if k not in ('after', 'other_teams')}
            for e in out.get('outcomes', [])}


class OutcomeTests(unittest.TestCase):
    def test_an_execution_that_can_lose_win_or_go_on(self):
        """Day 1, 7 alive: Gray claims the Saint. Executing Gray: evil wins where Gray is a working Saint, good wins
        where Gray is the Imp with no working Scarlet Woman, it goes on otherwise; with a Scarlet Woman (7 alive before
        the execution) also "Gray was the Demon, and the Scarlet Woman is the Demon now"."""
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        t.add_claim({'seat': G, 'character': 'Saint'})
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': G}])
        end = endings_of(out)['Gray is executed today (day 1)']
        self.assertEqual(set(end), {'evil wins: Gray was the Saint',
                                    'good wins: the Demon is dead (Gray was the Demon)',
                                    'the game goes on: Gray was not the Demon',
                                    'the game goes on: Gray was the Demon, and the Scarlet Woman is the Demon now'})
        self.assertIsInstance(end['evil wins: Gray was the Saint'], (list, dict))  # a family, with its stories
        self.assertIn(end['the game goes on: Gray was not the Demon'], ST.STATE_TEXT.values())
        self.assertNotIn(G, ' '.join(', '.join(r['true']) for r in out['answers']))  # Gray is dead in every row
        self.assertEqual(out['note_on_outcomes'], EN.NOTE_OUTCOMES)
        # with game_goes_on after the execution: no outcomes
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': G}, {'game_goes_on': True}])
        self.assertNotIn('outcomes', out)

    def test_no_scarlet_woman_below_five_alive_and_two_left(self):
        """Day 3 with four alive: an executed Imp has no Scarlet Woman to follow (she needs five alive), so good wins
        or the game goes on; with three alive an execution leaves two: the game ends in every world."""
        ev = [info(1, 'Chef', number=0), dawn(1), {'type': 'execution', 'player': B, 'died': True}, dawn(2, C),
              {'type': 'no_execution'}, dawn(3, D)]
        t = tracker(A, 'Chef', players=P7, events=ev)
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': G}])
        end = endings_of(out)['Gray is executed today (day 3)']
        self.assertIn('good wins: the Demon is dead (Gray was the Demon)', end)
        self.assertNotIn('the game goes on: Gray was the Demon, and the Scarlet Woman is the Demon now', end)
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': G}, {'dies_at_night': E}])
        end = endings_of(out)['Ellis dies in night 4']
        ends = {'good wins: the Demon is dead (Ellis was the Demon, and no Minion could take over)',
                'evil wins: only two players are left alive'}
        self.assertEqual(set(end) & ends, ends)
        self.assertEqual(out['note'], F.GAME_ENDS)
        self.assertNotIn('answers', out)
        text = F.ask_text(t, {'purpose': 't', 'operator': 'which', 'which': DEMONS,
                              'suppose': [{'executed': G}, {'dies_at_night': E}, {'executed': A}]})
        self.assertIn('only two players are left alive after suppose[1]', text)
        self.assertIn('Example of a valid ask call', text)

    def test_the_mayor_at_three_alive(self):
        ev = [info(1, 'Chef', number=0), dawn(1), {'type': 'execution', 'player': B, 'died': True}, dawn(2, C),
              {'type': 'execution', 'player': D, 'died': True}, dawn(3, E)]
        t = tracker(A, 'Chef', players=P7, events=ev)
        t.add_claim({'seat': Fr, 'character': 'Mayor'})
        out = ask(t, operator='which', which=DEMONS, suppose=[{'no_execution': True}])
        end = endings_of(out)['nobody is executed today (day 3)']
        self.assertEqual(set(end), {'good wins: the Mayor lives (three alive and no execution)', 'the game goes on'})
        # with more alive, a day without execution cannot end the game: no outcomes
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        self.assertNotIn('outcomes', ask(t, operator='which', which=DEMONS, suppose=[{'no_execution': True}]))

    def test_an_imp_killed_at_night(self):
        """A supposed night death of a possible Demon (the Imp killing themselves): a Minion becomes the Demon, or, with
        no living Minion, good wins."""
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': B}, {'game_goes_on': True},
                                                             {'dies_at_night': G}])
        end = endings_of(out)['Gray dies in night 2']
        self.assertIn('the game goes on: Gray was the Demon, and a Minion is the Demon now', end)
        self.assertIn('the game goes on: Gray was not the Demon', end)
        self.assertIn('good wins: the Demon is dead (Gray was the Demon, and no Minion could take over)', end)

    def test_executions_compared(self):
        ev = [info(1, 'Chef', number=0), dawn(1), {'type': 'execution', 'player': B, 'died': True}, dawn(2, C),
              {'type': 'execution', 'player': D, 'died': True}, dawn(3, E)]
        t = tracker(A, 'Chef', players=P7, events=ev)
        add_claims(t, [{'seat': Fr, 'character': 'Mayor'}, {'seat': G, 'character': 'Saint'}])
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': [G, 'nobody']}])
        self.assertEqual(out['supposed'], ['the execution today compared: Gray or nobody executed (each in compare)'])
        opts = {o['option']: o for o in out['compare']}
        self.assertEqual(list(opts), ['Gray is executed today (day 3)', 'nobody is executed today (day 3)'])
        gray = opts['Gray is executed today (day 3)']['outcomes'][0]
        self.assertIn('evil wins: Gray was the Saint', gray)
        self.assertIn('evil wins: only two players are left alive', gray)
        # an end of the game in a comparison gives the rows in which the game ends so, in place of what is forced
        self.assertEqual(set(gray['evil wins: Gray was the Saint']), {'state', 'rows'})
        self.assertEqual(opts['Gray is executed today (day 3)']['then'], EN.ENDS_TEXT)
        nobody = opts['nobody is executed today (day 3)']
        self.assertIn('good wins: the Mayor lives (three alive and no execution)', nobody['outcomes'][0])
        self.assertTrue(all(v in ST.STATE_TEXT.values() or next(iter(v)) in ST.STATE_TEXT.values()  # or teams
                            for v in nobody['then'].values()))
        self.assertEqual(out['note'], EN.NOTE_COMPARE)
        # "each": every living player
        out = ask(t, operator='possible', formula={'seat': G, 'demon': True}, suppose=[{'executed': 'each'}])
        self.assertEqual([o['option'] for o in out['compare']],
                         [f'{p} is executed today (day 3)' for p in (A, Fr, G)])
        for o in out['compare']:
            self.assertIn(o['then'] if isinstance(o['then'], str) else o['then']['verdict'],
                          (EN.ENDS_TEXT, 'impossible', 'possible but not certain', 'certain'))

    def test_wrong_uses_of_a_comparison_are_refused_with_a_valid_example(self):
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        bad = {'an empty list': [{'executed': []}],
               'a name twice': [{'executed': [B, B]}],
               'not a player': [{'executed': [B, 'Zed']}],
               'two lists': [{'executed': [B, C]}, {'dies_at_night': D}, {'executed': [E, Fr]}],
               'with a result split': [{'executed': [B, C]}, {'my_info': {'number': 'each'}},
                                       {'nobody_dies_at_night': True}]}
        words = {'an empty list': 'compares several executions', 'a name twice': 'name each player once',
                 'not a player': "not \"Zed\"", 'two lists': 'one list of executions compared per question',
                 'with a result split': 'one comparison per question'}
        for name, sup in bad.items():
            text = F.ask_text(t, {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'suppose': sup})
            self.assertTrue(text.startswith('Error: '), (name, text))
            self.assertIn(words[name], text, name)
            example = json.loads(text.split('Example of a valid ask call: ')[1])
            self.assertNotIn('Error', F.ask_text(t, example), name)  # the example itself runs
        t2 = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1),
                                                    {'type': 'execution', 'player': B, 'died': True}])
        text = F.ask_text(t2, {'purpose': 't', 'operator': 'which', 'which': DEMONS, 'suppose': [{'executed': [C, D]}]})
        self.assertIn('no execution left to compare', text)
        example = json.loads(text.split('Example of a valid ask call: ')[1])
        self.assertIn('compare', F.run_ask(t2, example))

    def test_an_option_that_does_not_fit_is_listed(self):
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': [B, C]}, {'game_goes_on': True},
                                                             {'dies_at_night': C}])
        self.assertEqual([o['option'] for o in out['compare']], ['Blair is executed today (day 1)'])
        self.assertEqual(out['options_that_do_not_fit'][0]['option'], C)
        self.assertIn('dead already', out['options_that_do_not_fit'][0]['does_not_fit'])

    def test_the_server_reads_a_comparison_forgivingly(self):
        n = Normalizer(P7)
        args = n({'suppose': [{'executed': [' casey ', 'Gray (dead)', ' Nobody ']}, {'executed': ' Each '}]})
        self.assertEqual(args['suppose'], [{'executed': [C, G, 'nobody']}, {'executed': 'Each'}])

    def test_every_answer_fits(self):
        t = tracker(A, 'Chef', players=P9, events=[info(1, 'Chef', number=1), dawn(1)])
        add_claims(t, [{'seat': B, 'character': 'Saint'}, {'seat': C, 'character': 'Mayor'},
                       {'seat': D, 'info': {'role': 'Empath', 'night': 1, 'number': 1}}])
        for sup in ([{'executed': B}], [{'executed': B}, {'dies_at_night': C}, {'executed': D}], [{'executed': 'each'}],
                    [{'executed': [B, C, 'nobody']}, {'dies_at_night': E}]):
            for extra in ({'operator': 'which', 'which': EVIL_TEAMS}, {'operator': 'which', 'which': DEMONS},
                          {'operator': 'possible', 'formula': {'seat': B, 'demon': True}}):
                out = ask(t, **extra, suppose=sup)
                self.assertLessEqual(len(json.dumps(out)), F.MAX_ANSWER, (sup, extra))


class CompareTests(unittest.TestCase):
    def test_rows_in_which_the_game_ends_have_their_ending(self):
        """Day 3, three alive (Alex the Chef, Frankie who claims the Mayor, Gray who claims the Saint), Gray or nobody
        executed. Executing Gray ends the game in every world: evil wins where Gray is a working Saint, good wins where
        Gray is the Demon, evil wins where two are left with the Demon alive. Each end lists the rows of its worlds,
        read as the game stood when it ended: "Gray is the Demon" under good wins, although Gray is dead then. With no
        execution the Mayor's win lists its rows too; there is no forced_in_all in a comparison."""
        ev = [info(1, 'Chef', number=0), dawn(1), {'type': 'execution', 'player': B, 'died': True}, dawn(2, C),
              {'type': 'execution', 'player': D, 'died': True}, dawn(3, E)]
        t = tracker(A, 'Chef', players=P7, events=ev)
        add_claims(t, [{'seat': Fr, 'character': 'Mayor'}, {'seat': G, 'character': 'Saint'}])
        out = ask(t, operator='which', which=DEMONS, suppose=[{'executed': [G, 'nobody']}])
        gray = out['compare'][0]['outcomes'][0]
        saint = gray['evil wins: Gray was the Saint']['rows']
        self.assertNotIn('Gray is the Demon', saint)
        demon = gray['good wins: the Demon is dead (Gray was the Demon)']['rows']
        self.assertEqual(list(demon), ['Gray is the Demon'])  # the Demon of the evil team: Gray, who died
        two = gray['evil wins: only two players are left alive']['rows']
        self.assertEqual(set(two), {'Frankie is the Demon'})  # Alex, the seat, is the Chef
        self.assertEqual(out['compare'][0]['then'], 'the game ends in every world after these events: no world goes on')
        nobody = out['compare'][1]
        mayor = nobody['outcomes'][0]['good wins: the Mayor lives (three alive and no execution)']['rows']
        # either can be the Mayor (no what-if)
        self.assertEqual(set(mayor), {'Frankie is the Demon', 'Gray is the Demon'})
        self.assertEqual(mayor['Gray is the Demon'][NONE], {'Gray (Demon) with': [B, C, D, E]})  # Frankie the Mayor
        self.assertNotIn('forced_in_all', json.dumps(out['compare']))

    def snapshot(self):
        """A simulated position (seed 702 of the solver's simulator, Alex the Empath shown 1 on nights 1 and 2, after
        night 2): every world needs one of five switches (Blair or Frankie poisoned on night 1, or Blair, Casey or
        Frankie the Spy), because Casey and Frankie both claim the Chef and Blair's Washerwoman result names one of them
        as the Investigator."""
        snap = {'players': P7, 'me': A, 'character': 'Empath', 'events': [
            {'type': 'my_info', 'night': 1, 'role': 'Empath', 'number': 1}, {'type': 'dawn', 'night': 1, 'deaths': []},
            {'type': 'nomination', 'nominator': Fr, 'nominee': B, 'virgin_execution': False},
            {'type': 'nomination', 'nominator': D, 'nominee': A, 'virgin_execution': False},
            {'type': 'nomination', 'nominator': C, 'nominee': C, 'virgin_execution': False},
            {'type': 'execution', 'player': B, 'died': True},
            {'type': 'my_info', 'night': 2, 'role': 'Empath', 'number': 1},
            {'type': 'dawn', 'night': 2, 'deaths': [E]}],
            'claims': [
            {'id': 1, 'seat': B, 'character': 'Washerwoman', 'active': True, 'after_events': 2},
            {'id': 2, 'seat': B, 'info': {'role': 'Washerwoman', 'night': 1, 'players': [C, Fr],
                                          'character': 'Investigator'}, 'active': True, 'after_events': 2},
            {'id': 3, 'seat': C, 'character': 'Chef', 'active': True, 'after_events': 2},
            {'id': 4, 'seat': D, 'character': 'Ravenkeeper', 'active': True, 'after_events': 2},
            {'id': 5, 'seat': E, 'character': 'Slayer', 'active': True, 'after_events': 2},
            {'id': 6, 'seat': Fr, 'character': 'Chef', 'active': True, 'after_events': 2},
            {'id': 7, 'seat': Fr, 'info': {'role': 'Chef', 'night': 1, 'number': 0}, 'active': True, 'after_events': 2},
            {'id': 8, 'seat': G, 'character': 'Undertaker', 'active': True, 'after_events': 2}]}
        t = WorldTracker.restore(snap)
        t.game_goes_on = True
        return t

    def test_in_every_world_once_and_states_relative_to_it(self):
        """Casey (Demon) with Blair needs only Frankie poisoned on night 1 (Blair and Casey are an adjacent evil pair
        against Frankie's Chef 0): one of what every world needs. Casey (Demon) with Gray needs two: Frankie good is the
        Chef, so Blair's result needs Blair poisoned on night 1, and Alex's own night-2 1 beside two evil neighbours,
        Casey and Gray, needs Alex poisoned that night too."""
        out = ask(self.snapshot(), operator='which', which=DEMONS, honest_if_good='all', suppose=[{'executed': [C, D]}])
        self.assertEqual(len(out['in_every_world']['stories']), 5)
        drew = out['compare'][1]
        self.assertEqual(drew['then']['Casey is the Demon'], {LEAST: {'Casey (Demon) with': [B]},
                                                              SWITCH: {'Casey (Demon) with': [G]}})
        casey = out['compare'][0]['outcomes'][0]['good wins: the Demon is dead (Casey was the Demon)']
        self.assertEqual(casey['state'], LEAST)
        # without the what-if every world still needs a switch, but its stories are more than 8: nothing is relative
        out = ask(self.snapshot(), operator='which', which=DEMONS, suppose=[{'executed': [C, D]}])
        self.assertTrue(out['in_every_world']['stories']['shortened'].startswith('more than 8 stories'))
        self.assertNotIn(LEAST, json.dumps(out))

    def test_a_long_comparison_keeps_the_names(self):
        """Shorter limits: in_every_world's stories are summarised first, then team lists cut (each row saying how many
        it lost), then rows; each step says so."""
        t = self.snapshot()
        full = ask(t, operator='which', which=DEMONS, honest_if_good='all', suppose=[{'executed': [C, D, Fr]}])
        self.assertIsInstance(full['in_every_world']['stories'], list)
        steps = []
        for limit in range(len(json.dumps(full)) - 100, 1500, -200):
            with mock.patch.object(F, 'MAX_ANSWER', limit):
                out = ask(t, operator='which', which=DEMONS, honest_if_good='all', suppose=[{'executed': [C, D, Fr]}])
            self.assertLessEqual(len(json.dumps(out)), max(limit, 2600), limit)
            self.assertIsInstance(out['in_every_world']['stories'], dict, limit)  # summarised first
            text = json.dumps(out)
            steps.append(4 if out.get('shortened', '').startswith('shortened to fit: too long even with no row') else
                         3 if 'rows_left_out' in text else 2 if 'more teams with this state left out' in text else 1)
            if steps[-1] == 2:
                self.assertTrue(out['shortened'].startswith('shortened to fit: each Demon of a row keeps'))
            if steps[-1] == 3:  # rows are cut only after every list of teams is cut (to no name)
                self.assertNotIn('(Demon) with', text)
                self.assertTrue(all(isinstance(o.get('rows_left_out', 0), int) for o in out['compare']))
        self.assertEqual(steps, sorted(steps))
        self.assertGreaterEqual(steps[-1], 3)


class OrderTests(unittest.TestCase):
    def test_a_rejected_call_changes_nothing_and_a_supposed_night_can_be_asked_about(self):
        """The teams query on the seat's own facts runs only once the question has been read where it is asked: a
        rejected question leaves the solver as it was, in every form of call; and a formula about a night that only a
        supposed event creates is read on the copy, not refused on the seat's tracker."""
        forms = (None, [{'executed': C}, {'game_goes_on': True}], [{'executed': [C, D]}],
                 [{'executed': C}, {'game_goes_on': True}, {'nobody_dies_at_night': True},
                  {'claim': {'seat': D, 'info': {'role': 'Empath', 'night': 2, 'number': 'each'}}}])
        for sup in forms:
            t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
            f = t.correct.f
            before = (f.top, len(f.log), f.dead, dict(f._open))
            text = F.ask_text(t, {'purpose': 't', 'operator': 'which', 'which': [{'seat': 'Nobody', 'demon': True}],
                                  **({'suppose': sup} if sup else {})})
            self.assertTrue(text.startswith('Error: formula error'), text)
            self.assertEqual((f.top, len(f.log), f.dead, dict(f._open)), before, sup)
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        out = ask(t, operator='possible', formula={'seat': B, 'poisoned': True, 'night': 2},
                  suppose=[{'executed': C}, {'game_goes_on': True}, {'nobody_dies_at_night': True}])
        self.assertIn('verdict', out)


if __name__ == '__main__':
    unittest.main()
