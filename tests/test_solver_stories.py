"""What each side of a question rests on: stories (clocktower/solver/stories.py, and the ask answers' holds_if,
fails_if, in_every_world and other_teams), checked without any model call.

A switch is one source of unreliable information: a condition where it mattered (a player is the Drunk, was poisoned
on night n, is the Spy or the Recluse and could misregister, is the red herring), or a good player's bluff in one
claim (the player is good and the claim is not an honest report). An evil player's lie is no switch. A story of a side
(the formula holding, failing, or every world) is a subset-minimal set of switches under which that side can hold. The
checks rebuild every switch independently of stories.py (solver_support.switches) and test, on positions replayed from
simulated games and on hand-made cases, that each listed story is possible and minimal, that the list is complete, in
the neutral order and never cut by size (solver_support.check_family), and that each story's forced line is exact;
plus in_every_world with every verdict, the truth (the side the truth is on has a story contained in the true world's
switches), the hand cases (the poisoned Slayer, the claimed Slayer, the Recluse, the Spy, the red herring, four nights
of Empath ones, two Investigators, misregistration only where a result needed it), summaries and the switches that
occur in some story (against brute force), whether an impaired player's reports are true in a story's worlds, every
possible evil team named, the answer length and time at 12 and 15 players, and no slow-down over many queries.

The volume run is opt-in (one process):

    CLOCKTOWER_STORIES_VOLUME=1 python -m unittest tests.test_solver_stories      # 20 games, 7-15 players
    CLOCKTOWER_STORIES_VOLUME=100 python -m unittest tests.test_solver_stories    # 100 games
"""
import importlib.util
import itertools
import json
import os
import random
import re
import time
import unittest
from unittest import mock

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.solver import formula as F
from clocktower.solver import stories as ST
from clocktower.solver.cnf import CNF, neg
from clocktower.solver.engine_feed import truth
from clocktower.solver.soundness import play
from clocktower.solver.tracker import WorldTracker

try:  # run by discover (tests/ on the path) or as tests.test_solver_stories
    from solver_support import (DEMONS, EVIL, EVIL_TEAMS, P7, P9, Judge, add_claims, ask, as_call, check_family,
                                dawn, default_games, groups, holds, info, known_evil, named_in_row,
                                position_with_truth, rand_formula, replay, replay_with_truth, row_teams, seats_of,
                                shot, switches, tracker)
except ImportError:  # pragma: no cover
    from tests.solver_support import (DEMONS, EVIL, EVIL_TEAMS, P7, P9, Judge, add_claims, ask, as_call,
                                      check_family, dawn, default_games, groups, holds, info, known_evil, named_in_row,
                                      position_with_truth, rand_formula, replay, replay_with_truth, row_teams,
                                      seats_of, shot, switches, tracker)

VOLUME = os.environ.get('CLOCKTOWER_STORIES_VOLUME', '')
A, B, C, D, E, Fr, G, H, I = P9
NS = ST.NO_SWITCH
NONE, SWITCH, LEAST = ST.STATE_TEXT['none'], ST.STATE_TEXT['switch'], ST.STATE_TEXT['least']


def shows(world, key, names, tr):
    """Whether a world summary (formula.shown_world) shows a switch: a condition's plain reading (poison is not
    checked: the summary shows poisoning after a same-night clearing, the condition the Poisoner's target before it),
    or a bluff listed as such in false_claims."""
    name, kind = names[key[1]], key[0]
    if kind == 'drunk':
        return world['characters'][name].startswith('Drunk')
    if kind == 'herring':
        return world.get('red_herring') == name
    if kind == 'poison':
        return True
    if kind == 'bluff':
        c = next(c for c in tr.claims if c['id'] == key[2])
        return any(x.startswith(f'{tr.claim_name(c)} {name}:') and x.endswith(f'(a bluff, {name} is good here)')
                   for x in world.get('false_claims') or [])
    return world['characters'][name] in ({'spy': 'Spy', 'recluse': 'Recluse'}[kind],
                                         'Imp (was ' + {'spy': 'Spy', 'recluse': 'Recluse'}[kind] + ')')


def check_answer(test, tr, fm, h):
    """The explanation for fm under the what-ifs h, checked side by side and for every world. Returns the explanation
    (None when no world fits)."""
    res = F.evaluate(tr, fm, h, want=('certain',), why_not=True)
    msg = (fm, h)
    if not res['consistent']:
        test.assertNotIn('explain', res, msg)
        return None
    ex = res['explain']
    J = Judge(tr, fm, h)
    try:
        forced = ex['forced']
        free = [k for k in J.sw if k not in forced]
        on, off = [J.sw[k] for k in forced], [neg(J.sw[k]) for k in free]
        if forced:  # each holds in every possible world, which needs the facts to need a switch at all
            test.assertFalse(J.sat([neg(x) for x in J.sw.values()]), msg)
            for k in forced:
                test.assertFalse(J.sat([neg(J.sw[k])]), (msg, k))
        facts_ok = J.sat(on + off)
        test.assertEqual(ex['every'] is None, facts_ok, msg)                       # in_every_world with every verdict
        if ex['every'] is not None:
            check_family(test, J, ex['every'], forced, None, msg)
        possible = F.possible(tr, fm, h)['possible']
        test.assertEqual('holds' in ex, possible and not res['certain'], msg)
        if 'holds' in ex:
            for side in ('holds', 'fails'):
                data = ex[side]
                listed = check_family(test, J, data, forced, side, (msg, side))
                # the story with no switch is listed exactly when the side holds with every switch off: the switch
                # vocabulary is complete
                test.assertEqual(listed and [s['keys'] for s in data['stories']] == [[]],
                                 J.sat(on + off, side=side), (msg, side))
            # the counterexample shows the forced switches and the fails side's first listed story
            if ex['fails']['listed']:
                for k in forced + ex['fails']['stories'][0]['keys']:
                    test.assertTrue(shows(res['counterexample'], k, tr.players, tr), (msg, k, res['counterexample']))
    finally:
        J.close()
    return ex


def truth_switches(test, tr, lits, h=None):
    """The switches on in the true world (with the claims' true honesty); the true world must fit everything."""
    sw = switches(tr, h)
    f = tr.correct.f
    test.assertTrue(f.solve(tr._base(tr.correct, tr.honesty(h)) + lits), 'the true world does not fit')
    return {k for k, x in sw.items() if f.true(x)}


def check_truth(test, tr, lits, w, fm, h, on_truth):
    """The side the truth is on: when listed, one of its stories is contained in the true world's switches (the true
    world is on that side, and its switches contain a minimal set); when summarised, its shared switches are on in the
    truth; likewise in_every_world. Returns 1 if a listed family was checked."""
    res = F.evaluate(tr, fm, h, want=('certain',), why_not=True, worlds=False)
    true = holds(fm, w)
    if res['certain']:
        test.assertTrue(true, fm)
    ex = res['explain']
    test.assertTrue(set(ex['forced']) <= on_truth, (fm, h, ex['forced'], on_truth))
    fams = ([ex['holds' if true else 'fails']] if 'holds' in ex else []) + ([ex['every']] if ex['every'] else [])
    said = 0
    for fam in fams:
        if fam['listed']:
            test.assertTrue(any(set(s['keys']) <= on_truth for s in fam['stories']), (fm, h, fam, on_truth))
            said = 1
        elif fam.get('common') is not None:
            test.assertTrue(set(fam['common']) <= on_truth, (fm, h, fam, on_truth))
    return said


def statements(tr, w, rng, k=3):
    """Formulas about the true world, true and false: the Demon now, alignments, characters, characters in play."""
    out = []
    if w['demon']:
        out += [{'seat': w['demon'], 'demon': False}, {'seat': w['demon'], 'demon': True}]
    for name in rng.sample(tr.players, min(k, len(tr.players))):
        out.append({'seat': name, 'alignment': rng.choice(['good', 'evil'])})
        out.append({'seat': name, 'character': w['now'][name]})
    out += [{'in_play': c, 'value': False} for c in rng.sample(sorted(w['in_play']), 1)]
    return out


def rows(ans):
    """{row text: stories} of a which answer."""
    return {', '.join(r['true']) or 'no atom true': r['stories'] for r in ans['answers']}


def no_switch(stories):
    """Whether a family (list or summary) holds the story with no switch at all."""
    if isinstance(stories, dict):
        return stories['shortened'].endswith('possible with no switch')
    return any(s.split(': ', 1)[0] == NS for s in stories)


def heads(stories):
    """The switches of each listed story (without what a story says about an impaired player's reports)."""
    return [re.sub(r' \([^()]*its worlds[^()]*\)', '', s.split(': ', 1)[0]) for s in stories]


def mentions(stories, text):
    """Whether a family names a switch: in a listed story, or in a summary's in_some_story or in_every_story."""
    if isinstance(stories, dict):
        return text in stories.get('in_some_story', '') + ' ' + stories.get('in_every_story', '')
    return text in ' '.join(heads(stories))


# ---- hand-made cases -------------------------------------------------------------------------------------------------
class HandTests(unittest.TestCase):
    def ask(self, t, fm, op='certain', **kw):
        return F.run_ask(t, {'purpose': 'test', 'operator': op, 'formula': fm, **kw})

    def test_poisoned_slayer(self):
        # Alex, told Slayer, shoots Blair on day 1 and nothing happens: Blair is not the Demon unless the Slayer was
        # the Drunk or poisoned
        t = tracker(A, 'Slayer', events=[dawn(1), shot(A, B)])
        fm = {'seat': B, 'demon': False}
        ex = check_answer(self, t, fm, None)
        self.assertEqual([s['keys'] for s in ex['holds']['stories']], [[]])
        self.assertEqual([s['keys'] for s in ex['fails']['stories']], [[('drunk', 0)], [('poison', 0, 1)]])
        out = self.ask(t, fm)
        self.assertEqual(out['holds_if'], [f'{NS}: nothing more is forced; the whole{ST.OPEN}'])
        self.assertEqual(out['fails_if'], [f'Alex is the Drunk: Blair is evil; Blair is the Demon now; the rest of the'
                                           f'{ST.OPEN}', f'Alex was poisoned on night 1: Blair is evil; Blair is the '
                                                         f'Demon now; the rest of the{ST.OPEN}'])
        self.assertEqual((out['counterexample']['characters'][A], out['counterexample']['demon']),
                         ('Drunk (thinks Slayer)', B))
        sober = {'and': [{'seat': A, 'drunk': False}, {'seat': A, 'poisoned': False, 'night': 1}]}
        self.assertTrue(self.ask(t, {'implies': [sober, fm]})['certain'])

    def test_claimed_slayer_needs_the_claimant_good(self):
        t = tracker(C, 'Empath', events=[dawn(1)])
        t.add_claim({'seat': B, 'character': 'Slayer'})
        t.add_event(shot(B, D))
        fm = {'seat': D, 'demon': False}
        # Blair may be evil and lying about the Slayer: Drew can be the Demon with no switch
        self.assertEqual(check_answer(self, t, fm, None)['fails']['stories'][0]['keys'], [])
        # with "Blair is good" in the if part: Drew is cleared unless Blair bluffed, was the Drunk or was poisoned
        ex = check_answer(self, t, {'implies': [{'seat': B, 'alignment': 'good'}, fm]}, None)
        self.assertEqual([s['keys'] for s in ex['fails']['stories']], [[('drunk', 1)], [('poison', 1, 1)],
                                                                         [('bluff', 1, 1)]])
        out = self.ask(t, {'implies': [{'seat': B, 'alignment': 'good'}, fm]})
        self.assertEqual([x.split(':')[0] for x in out['fails_if']],
                         ['Blair is the Drunk', 'Blair was poisoned on night 1', 'Blair, good, bluffed in #1 (Slayer)'])
        # as a what-if: Blair honest if good rules out her bluff; assumed honest, Blair is good as well
        ex = check_answer(self, t, {'implies': [{'seat': B, 'alignment': 'good'}, fm]}, {'honest_if_good': [B]})
        self.assertEqual([s['keys'] for s in ex['fails']['stories']], [[('drunk', 1)], [('poison', 1, 1)]])
        ex = check_answer(self, t, fm, {'assume_honest': [B]})
        self.assertEqual([s['keys'] for s in ex['fails']['stories']], [[('drunk', 1)], [('poison', 1, 1)]])

    def test_empath_recluse(self):
        t = tracker(A, 'Empath', events=[info(1, 'Empath', number=1), dawn(1)])
        fm = {'or': [{'seat': B, 'alignment': 'evil'}, {'seat': I, 'alignment': 'evil'}]}
        ex = check_answer(self, t, fm, None)
        self.assertEqual([s['keys'] for s in ex['fails']['stories']],
                         [[('drunk', 0)], [('poison', 0, 1)], [('recluse', 1)], [('recluse', 8)]])

    def test_washerwoman_spy_and_fortune_teller_red_herring(self):
        t = tracker(A, 'Washerwoman', events=[info(1, 'Washerwoman', players=[B, C], character='Chef'), dawn(1)])
        ex = check_answer(self, t, {'or': [{'seat': B, 'character': 'Chef'}, {'seat': C, 'character': 'Chef'}]}, None)
        self.assertEqual([s['keys'] for s in ex['fails']['stories']],
                         [[('drunk', 0)], [('poison', 0, 1)], [('spy', 1)], [('spy', 2)]])
        t = tracker(A, 'Fortune Teller', events=[info(1, 'Fortune Teller', players=[B, C], yes=True), dawn(1)])
        fm = {'or': [{'seat': B, 'demon': True}, {'seat': C, 'demon': True}]}
        ex = check_answer(self, t, fm, None)
        self.assertEqual([s['keys'] for s in ex['fails']['stories']],
                         [[('drunk', 0)], [('poison', 0, 1)], [('recluse', 1)], [('herring', 1)], [('recluse', 2)],
                          [('herring', 2)]])

    def test_four_nights_of_empath_ones_no_size_cut(self):
        evs = [info(1, 'Empath', number=1), dawn(1)]
        for n, dead in ((2, D), (3, E), (4, Fr)):
            evs += [info(n, 'Empath', number=1), dawn(n, dead)]
        t = tracker(A, 'Empath', events=evs)
        fm = {'or': [{'seat': B, 'alignment': 'evil'}, {'seat': I, 'alignment': 'evil'}]}
        ex = check_answer(self, t, fm, None)
        # poisoned on all four nights is a story of four switches beside stories of one: listed, in seat order
        self.assertEqual([s['keys'] for s in ex['fails']['stories']],
                         [[('drunk', 0)], [('poison', 0, 1), ('poison', 0, 2), ('poison', 0, 3), ('poison', 0, 4)],
                          [('recluse', 1)], [('recluse', 8)]])
        # with what the story says of Alex's own reports (Blair and Indigo good: each 1 is wrong in every world)
        self.assertIn('Alex was poisoned on nights 1, 2, 3 and 4 (your night 1, 2, 3 and 4 Empath results true in none '
                      'of its worlds): ', ''.join(self.ask(t, fm)['fails_if']))

    def test_more_stories_than_the_limit_are_counted_never_cut(self):
        t = tracker(A, 'Fortune Teller', events=[info(1, 'Fortune Teller', players=[B, C], yes=True), dawn(1)])
        fm = {'or': [{'seat': B, 'demon': True}, {'seat': C, 'demon': True}]}
        with mock.patch.object(ST, 'STORY_LIMIT', 4):
            ex = check_answer(self, t, fm, None)
            self.assertEqual((ex['fails']['listed'], ex['fails']['count'], ex['fails']['complete']), (False, 6, True))
            out = self.ask(t, fm)
        self.assertEqual(out['fails_if']['stories'], 6)
        self.assertEqual(out['fails_if']['in_every_story'], 'none')
        self.assertIn('forced_in_all', out['fails_if'])
        self.assertIn('narrow', out['fails_if']['note'])
        with mock.patch.object(ST, 'STORY_CAP', 3):  # counting capped: "more than 3", never a sample
            out = self.ask(t, fm)
            self.assertEqual(out['fails_if']['stories'], 'more than 3')
            ex = check_answer(self, t, fm, None)
            self.assertEqual((ex['fails']['bound'], ex['fails']['count']), ('cap', 4))
        # the budget: a search stopped by it is never shown as a list, and the answer says so
        with mock.patch.object(ST, 'BUDGET_CALLS', 12):
            out = self.ask(t, fm)
        self.assertIn('note_on_bound', out)
        self.assertFalse(isinstance(out['fails_if'], list) and len(out['fails_if']) < 6)

    def test_two_investigators(self):
        # two players claim Investigator; possible(Casey is evil)
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        add_claims(t, [{'seat': B, 'character': 'Librarian'}, {'seat': C, 'character': 'Investigator'},
                       {'seat': D, 'character': 'Empath'}, {'seat': Fr, 'character': 'Monk'},
                       {'seat': E, 'character': 'Investigator'}])
        out = self.ask(t, {'seat': C, 'alignment': 'evil'}, 'possible')
        self.assertEqual(out['holds_if'], [f'{NS}: Casey is evil (#2 Investigator carries no weight); the rest of the'
                                           f'{ST.OPEN}'])
        self.assertEqual(out['fails_if'], [f'{NS}: Ellis is evil (#5 Investigator carries no weight); the rest of the'
                                           f'{ST.OPEN}'])
        check_answer(self, t, {'seat': C, 'alignment': 'evil'}, None)
        # "Casey bluffed in claim 2" (nothing more is forced) is not a minimal story of the fails side (it contains the
        # story with no switch); it is a story of "both are good"
        out = self.ask(t, {'and': [{'seat': C, 'alignment': 'good'}, {'seat': E, 'alignment': 'good'}]}, 'possible')
        self.assertIn(f'Casey, good, bluffed in #2 (Investigator): nothing more is forced; the whole{ST.OPEN}',
                      out['holds_if'])

    def test_in_every_world_with_every_verdict_and_forced(self):
        # Blair's Empath 1 about Alex (told Chef, good) and Casey (claims Monk): with both assumed honest, the facts
        # need Blair drunk or poisoned; a certain answer shows it too
        t = tracker(A, 'Chef', events=[info(1, 'Chef', number=0), dawn(1)])
        add_claims(t, [{'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 1}},
                       {'seat': C, 'character': 'Monk'}])
        h = {'assume_honest': [B, C]}
        ex = check_answer(self, t, {'seat': D, 'demon': False}, h)
        self.assertEqual([s['keys'] for s in ex['every']['stories']], [[('drunk', 1)], [('poison', 1, 1)]])
        out = self.ask(t, {'seat': A, 'alignment': 'good'}, assume_honest=[B, C])   # certain: no sides, but every
        self.assertTrue(out['certain'])
        self.assertNotIn('holds_if', out)
        self.assertEqual([re.sub(r' \([^()]*its worlds[^()]*\)', '', x.split(':')[0])  # and what it says of the reports
                          for x in out['in_every_world']['stories']],
                         ['Blair is the Drunk', 'Blair was poisoned on night 1'])
        self.assertIn('Blair is the Drunk (#1 Empath result true in none of its worlds)',  # Casey good, Alex good
                      out['in_every_world']['stories'][0])
        self.assertNotIn('in_every_world', self.ask(t, {'seat': A, 'alignment': 'good'}))  # nothing needed by default
        # forced: the Poisoner (evil, knows the Demon is Blair) poisons the Imp on night 2 and nobody dies
        t = tracker(A, 'Poisoner', events=[{'type': 'evil_team', 'demon': B, 'minions': [A], 'bluffs': []},
                                           {'type': 'my_action', 'night': 1, 'role': 'Poisoner', 'targets': [C]},
                                           dawn(1),
                                           {'type': 'my_action', 'night': 2, 'role': 'Poisoner', 'targets': [B]},
                                           dawn(2)])
        ex = check_answer(self, t, {'seat': D, 'character': 'Empath'}, None)
        self.assertEqual(ex['forced'], [('poison', 1, 2)])
        out = self.ask(t, {'seat': D, 'character': 'Empath'})
        self.assertEqual(out['in_every_world'], {'always': 'Blair was poisoned on night 2'})
        self.assertEqual(out['fails_if'], [f'{NS} beyond in_every_world: nothing more is forced'])  # the team is known
        self.assertEqual(self.ask(t, {'seat': A, 'alignment': 'evil'})['in_every_world'],
                         {'always': 'Blair was poisoned on night 2'})

    def test_no_sides_for_a_certain_answer_and_none_when_inconsistent(self):
        t = tracker(A, 'Slayer', events=[dawn(1), shot(A, B)])
        for op in F.OPERATORS:
            out = self.ask(t, {'seat': A, 'alignment': 'good'}, op)          # certain
            self.assertFalse({'holds_if', 'fails_if', 'in_every_world'} & set(out))
        out = self.ask(t, {'seat': B, 'demon': True}, 'possible')            # a possible gets both sides too
        self.assertEqual(out['fails_if'], [f'{NS}: nothing more is forced; the whole{ST.OPEN}'])
        add_claims(t, [{'seat': C, 'character': 'Chef'}, {'seat': D, 'character': 'Chef'}])
        out = self.ask(t, {'seat': B, 'demon': False}, assume_honest=[C, D])
        self.assertEqual(out['consistent'], False)
        self.assertFalse({'holds_if', 'fails_if', 'in_every_world'} & set(out))

    def test_bluff_switches_are_per_claim_and_retractions_have_both_readings(self):
        t = tracker(A, 'Empath', events=[info(1, 'Empath', number=0), dawn(1)])  # Blair and Indigo are good
        t.add_claim({'seat': B, 'character': 'Chef'})                           # #1
        adm = t.add_admission(1)['id']                                          # #2: "my Chef claim was a lie"
        t.add_claim({'seat': B, 'character': 'Monk'})                           # #3: "I am really the Monk"
        self.assertEqual(t.claim_what(t.claims[1]), 'says #1 was false')
        r, f = t.correct, t.correct.f
        g1, g2, g3 = (t.guard(r, c) for c in t.claims)
        self.assertFalse(f.solve(t._base(r, None) + [g2, g1]))
        self.assertTrue(f.solve(t._base(r, None) + [g2, -g1]))
        self.assertTrue(f.solve(t._base(r, None) + [-g2, g1, r.S[1]['Chef']]))
        ex = check_answer(self, t, {'seat': B, 'alignment': 'evil'}, None)
        self.assertEqual([s['keys'] for s in ex['fails']['stories']],
                         [[('bluff', 1, 1)], [('bluff', 1, adm), ('bluff', 1, 3)]])
        self.assertTrue(F.certain(t, {'seat': B, 'alignment': 'evil'}, {'honest_if_good': [B]})['certain'])
        out = self.ask(t, {'seat': B, 'alignment': 'evil'}, assume_honest=[B])
        self.assertEqual((out['consistent'], out['not_all_honest']), (False, [[B]]))
        u = WorldTracker.restore(t.snapshot())
        self.assertEqual([c.get('admits_false') for c in u.claims], [None, 1, None])
        with self.assertRaises(Exception):
            t.add_admission(adm)

    def test_a_claim_no_honest_sober_good_player_could_make(self):
        """Casey the Empath is shown 0 (Blair and Drew good), and Ellis claims the Chef with 2: with two evil players at
        seven, no sober good Chef sees 2 unless a Recluse registers as evil. "Ellis is evil" holds with no switch (the
        claim then carries no weight); it fails only with a good Ellis's bluff alone, Ellis drunk or poisoned, or a
        Recluse beside the evil player."""
        t = tracker(C, 'Empath', players=P7, events=[info(1, 'Empath', number=0), dawn(1)])
        t.add_claim({'seat': E, 'info': {'role': 'Chef', 'night': 1, 'number': 2}})
        fm = {'seat': E, 'alignment': 'evil'}
        ex = check_answer(self, t, fm, None)
        self.assertEqual([s['keys'] for s in ex['fails']['stories']],
                         [[('recluse', 0)], [('recluse', 1)], [('drunk', 4)], [('poison', 4, 1)], [('bluff', 4, 1)],
                          [('recluse', 5)], [('recluse', 6)]])
        out = self.ask(t, fm)
        self.assertFalse(out['certain'])
        self.assertEqual(out['holds_if'], [f'{NS}: Ellis is evil (#1 Chef result carries no weight); the rest of the'
                                           f'{ST.OPEN}'])
        self.assertIn(f'Ellis, good, bluffed in #1 (Chef): nothing more is forced; the whole{ST.OPEN}', out['fails_if'])
        self.assertIn('Ellis was poisoned on night 1 (#1 Chef result true in none of its worlds): nothing more is '
                      f'forced; the whole{ST.OPEN}', out['fails_if'])

    def test_a_long_answer_shows_summaries_never_a_part_of_a_list(self):
        t = tracker(A, 'Fortune Teller', events=[info(1, 'Fortune Teller', players=[B, C], yes=True), dawn(1)])
        fm = {'or': [{'seat': B, 'demon': True}, {'seat': C, 'demon': True}]}
        full = self.ask(t, fm)
        summary = False
        for limit in range(len(json.dumps(full)), 400, -20):  # ever shorter limits
            with mock.patch.object(F, 'MAX_ANSWER', limit):
                out = self.ask(t, fm)
            for side in ('holds_if', 'fails_if'):
                if isinstance(out[side], list):
                    self.assertEqual(out[side], full[side])  # a list is whole or not there
                else:  # every summary says that it is shortened, and the side's state
                    self.assertRegex(out[side]['shortened'], '; possible (with no|only with a) switch$')
                    self.assertTrue(out[side]['shortened'].endswith('possible with no switch' if side == 'holds_if'
                                                                    else 'possible only with a switch'))
            if isinstance(out['fails_if'], dict) and 'stories' in out['fails_if']:
                self.assertEqual(out['fails_if']['stories'], 6)  # the long side became its summary
                self.assertIn(out['fails_if']['shortened'], (
                    'to keep the answer short; possible only with a switch',
                    'to keep the answer short, in_some_story left out too; possible only with a switch'))
                self.assertEqual('in_some_story' in out['fails_if'], 'left out too' not in out['fails_if']['shortened'])
                self.assertIsInstance(out['holds_if'], list)
                summary = True
        self.assertTrue(summary)


# ---- misregistration and the red herring only where a result needed them ---------------------------------------------
class SwitchTests(unittest.TestCase):
    def test_a_recluse_beside_an_empath(self):
        """Frankie the Empath (neighbours Ellis and Gray) is shown 1; Ellis says they are the Recluse. With every claim
        honest if good, the teams with Gray evil explain the 1 with Ellis registering as what they are (no switch);
        the teams with neither Gray nor Ellis need Ellis to register as evil (the Recluse switch)."""
        t = tracker(Fr, 'Empath', players=P7, events=[info(1, 'Empath', number=1), dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        out = rows(ask(t, operator='which', which=EVIL_TEAMS, honest_if_good='all'))
        for team in ('Alex is evil, Gray is evil', 'Casey is evil, Gray is evil', 'Drew is evil, Gray is evil'):
            self.assertTrue(no_switch(out[team]), team)
        for team in ('Alex is evil, Blair is evil', 'Casey is evil, Drew is evil'):
            self.assertFalse(no_switch(out[team]), team)
            self.assertIn('Ellis is the Recluse', ' '.join(heads(out[team])), team)

    def test_the_storyteller_did_misregister(self):
        """Shown 2 beside Ellis (the Recluse if honest) and Gray: with Gray evil and Ellis good, Ellis registered as
        evil, a real misregistration: the switch is right."""
        t = tracker(Fr, 'Empath', players=P7, events=[info(1, 'Empath', number=2), dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        out = ask(t, operator='possible', honest_if_good='all',
                  formula={'and': [{'seat': G, 'alignment': 'evil'}, {'seat': E, 'alignment': 'good'}]})
        self.assertTrue(out['possible'])
        stories = out['holds_if'] if 'holds_if' in out else out['in_every_world']['stories']
        self.assertFalse(no_switch(stories))
        self.assertIn('Ellis is the Recluse', ' '.join(heads(stories)))

    def test_after_a_real_misregistration_the_switch_stays(self):
        """Frankie the Empath is shown 1 on night 1 and 2 on night 2 beside the same Ellis (the Recluse if honest) and
        Gray: with Gray evil and Ellis good, the 2 needs Ellis to register as evil, so the team Casey with Gray keeps
        the Recluse switch (or Frankie the Drunk)."""
        t = tracker(Fr, 'Empath', players=P7, events=[info(1, 'Empath', number=1), dawn(1), {'type': 'no_execution'},
                                                      info(2, 'Empath', number=2), dawn(2, B)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        out = rows(ask(t, operator='which', which=EVIL_TEAMS, honest_if_good='all'))
        team = out['Casey is evil, Gray is evil']
        self.assertFalse(no_switch(team))
        self.assertEqual(heads(team), ['Ellis is the Recluse', 'Frankie is the Drunk'])

    def test_a_librarian_shown_the_real_recluse(self):
        t = tracker(B, 'Librarian', players=P7, events=[info(1, 'Librarian', players=[E, C], character='Recluse'),
                                                        dawn(1)])
        out = ask(t, operator='possible', formula={'seat': E, 'character': 'Recluse'})
        self.assertTrue(no_switch(out['holds_if']))  # the Librarian saw the Recluse as the Recluse: nothing misled

    def test_an_investigator_result_about_a_recluse(self):
        """Casey the Investigator (nine players: two Outsiders without a Baron) is shown "Ellis or Drew is the
        Poisoner"; Ellis says Recluse. Drew the Poisoner: no switch; otherwise, with Ellis good (an evil Ellis can be
        the Poisoner), Ellis registers as the Poisoner."""
        t = tracker(C, 'Investigator', players=P9,
                    events=[info(1, 'Investigator', players=[E, D], character='Poisoner'), dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        out = rows(ask(t, operator='which', which=[{'seat': D, 'character': 'Poisoner'}], honest_if_good='all',
                       condition={'seat': E, 'alignment': 'good'}))
        self.assertTrue(no_switch(out['Drew is the Poisoner']))
        self.assertFalse(no_switch(out['no atom true']))
        self.assertIn('Ellis is the Recluse', ' '.join(heads(out['no atom true'])))

    def test_fortune_teller_results_and_the_red_herring(self):
        """Alex the Fortune Teller: a yes on Ellis (the Recluse if honest) and Drew. Drew the Demon: no switch, even in
        worlds where Ellis is the red herring; otherwise the red herring (Drew or Ellis) or Ellis registering as the
        Demon. A no on the Recluse needs nothing."""
        t = tracker(A, 'Fortune Teller', players=P7, events=[info(1, 'Fortune Teller', players=[E, D], yes=True),
                                                             dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        out = rows(ask(t, operator='which', which=[{'seat': D, 'demon': True}], honest_if_good='all',
                       condition={'seat': E, 'alignment': 'good'}))
        self.assertTrue(no_switch(out['Drew is the Demon']))
        self.assertFalse(no_switch(out['no atom true']))
        other = out['no atom true']
        if isinstance(other, dict):
            self.assertIn('Recluse: Ellis', other['in_some_story'])
            self.assertIn('red herring: Drew, Ellis', other['in_some_story'])
        else:
            for story in ('Drew is the red herring', 'Ellis is the red herring', 'Ellis is the Recluse'):
                self.assertIn(story, heads(other))
        t = tracker(A, 'Fortune Teller', players=P7, events=[info(1, 'Fortune Teller', players=[E, D], yes=False),
                                                             dawn(1)])
        t.add_claim({'seat': E, 'character': 'Recluse'})
        out = ask(t, operator='possible', formula={'seat': E, 'character': 'Recluse'}, honest_if_good='all')
        self.assertTrue(out['possible'])
        self.assertNotIn('in_every_world', out)

    def test_the_spy_shown_as_a_townsfolk_and_beside_an_empath(self):
        # a Washerwoman shown "Casey or Drew is the Chef": with Drew the Spy and Casey the Chef, nothing misregistered
        t = tracker(A, 'Washerwoman', players=P7, events=[info(1, 'Washerwoman', players=[C, D], character='Chef'),
                                                          dawn(1)])
        out = ask(t, operator='possible', formula={'and': [{'seat': D, 'character': 'Spy'},
                                                           {'seat': C, 'character': 'Chef'}]})
        self.assertTrue(no_switch(out['holds_if']))
        out = rows(ask(t, operator='which', which=[{'seat': C, 'character': 'Chef'}, {'seat': D, 'character': 'Chef'}]))
        self.assertTrue(no_switch(out['Casey is the Chef']) and no_switch(out['Drew is the Chef']))
        self.assertFalse(no_switch(out['no atom true']))
        none = out['no atom true']
        self.assertTrue(mentions(none, 'Spy: Casey, Drew') or
                        mentions(none, 'Casey is the Spy') and mentions(none, 'Drew is the Spy'))
        # an Empath shown 0 beside Gray the Spy: the Spy registered as good
        t = tracker(Fr, 'Empath', players=P7, events=[info(1, 'Empath', number=0), dawn(1)])
        out = ask(t, operator='possible', formula={'seat': G, 'character': 'Spy'})
        self.assertTrue(out['possible'])
        self.assertFalse(no_switch(out['holds_if']))
        self.assertIn('Gray is the Spy', ' '.join(heads(out['holds_if'])))

    def test_an_undertaker_shown_an_executed_spy(self):
        ev = [dawn(1), {'type': 'execution', 'player': C, 'died': True}]
        for shown, spy_needs_switch in (('Chef', True), ('Spy', False)):
            t = tracker(D, 'Undertaker', players=P7, events=ev + [info(2, 'Undertaker', player=C, character=shown),
                                                                   dawn(2, A)])
            out = ask(t, operator='possible', formula={'seat': C, 'character': 'Spy'})
            self.assertTrue(out['possible'])
            if spy_needs_switch:  # shown the Chef: Casey the Spy registered as a Townsfolk
                self.assertFalse(no_switch(out['holds_if']), shown)
                self.assertTrue(mentions(out['holds_if'], 'Casey is the Spy'))
            else:  # shown the Spy: nothing misregistered (certain, or the story with no switch)
                self.assertTrue('holds_if' not in out and 'in_every_world' not in out or no_switch(out['holds_if']),
                                (shown, out))

    def test_the_spy_nominating_the_virgin(self):
        """Alex the Virgin is nominated by Blair. If the Virgin fired, Blair registered as a Townsfolk: Blair the Spy
        needs the switch. If it did not, Blair registered as what they are: Blair the Spy needs no switch."""
        for fired in (True, False):
            t = tracker(A, 'Virgin', players=P7, events=[dawn(1), {'type': 'nomination', 'nominator': B, 'nominee': A,
                                                                   'virgin_execution': fired}])
            out = ask(t, operator='possible', formula={'seat': B, 'character': 'Spy'})
            self.assertTrue(out['possible'], fired)
            self.assertEqual(no_switch(out['holds_if']), not fired, fired)
            if fired:
                self.assertIn('Blair is the Spy', ' '.join(heads(out['holds_if'])))


# ---- whether an impaired player's report is true in a story's worlds -------------------------------------------------
class ReportTests(unittest.TestCase):
    def test_a_drunks_report_true_in_every_world(self):
        """Alex is the Chef; Blair, assumed honest, says Washerwoman: "Alex or Casey is the Chef". If Blair is the Drunk
        (who thinks she is the Washerwoman), her result is still true in every world: Alex is the Chef."""
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        t.add_claim({'seat': B, 'info': {'role': 'Washerwoman', 'night': 1, 'players': [A, C], 'character': 'Chef'}})
        out = ask(t, operator='certain', assume_honest=[B], formula={'seat': B, 'character': 'Washerwoman'})
        drunk = next(s for s in out['fails_if'] if s.startswith('Blair is the Drunk'))
        self.assertTrue(drunk.startswith('Blair is the Drunk (#1 Washerwoman result true in all its worlds): '), drunk)

    def test_wrong_in_every_world_and_some(self):
        """Blair, assumed honest, says Empath 1 beside Alex (the seat, good) and Casey. Where Casey is good the 1 is
        wrong in every world of a Drunk or poisoned Blair; asked whether Casey is good, with no other claim, the stories
        of "Casey is evil" hold no impairment, and those of Casey good hold the report false in every world."""
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        t.add_claim({'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 1}})
        out = ask(t, operator='certain', assume_honest=[B], formula={'seat': C, 'alignment': 'evil'})
        self.assertIn('Blair is the Drunk (#1 Empath result true in none of its worlds)', out['fails_if'][0])
        self.assertIn('Blair was poisoned on night 1 (#1 Empath result true in none of its worlds)', out['fails_if'][1])
        # with Casey's alignment left open the same report is true in some worlds of the Drunk's story
        out = ask(t, operator='possible', assume_honest=[B], formula={'seat': B, 'drunk': True})
        self.assertIn('true in some of its worlds', json.dumps(out))

    def test_a_poisoning_names_only_that_nights_reports_and_a_bluff_is_no_report(self):
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1), dawn(2, G)])
        add_claims(t, [{'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 1}},
                       {'seat': B, 'info': {'role': 'Empath', 'night': 2, 'number': 1}}])
        out = ask(t, operator='possible', assume_honest=[B],
                  formula={'and': [{'seat': C, 'alignment': 'good'}, {'seat': B, 'poisoned': True, 'night': 2}]})
        text = json.dumps(out)
        for m in re.finditer(r'Blair was poisoned on night 2 \(([^)]*)\)', text):
            self.assertNotIn('#1', m[1])
        story = ST.reports_text([('#1 Empath result', 'none'), ('#2 Empath result', 'none'), ('#3 Chef result', 'all')])
        self.assertEqual(story, '#1 and #2 Empath results true in none of its worlds; #3 Chef result true in all its '
                                'worlds')
        # a claim whose bluff switch is in the story is no report there (Blair not assumed honest: her bluff of #1)
        out = ask(t, operator='certain', formula={'seat': C, 'alignment': 'evil'})
        for s in json.dumps(out).split('"'):
            if 'Blair, good, bluffed in #1' in s and 'Blair is the Drunk (' in s:
                self.assertNotIn('#1 Empath result', s.split('Blair is the Drunk (')[1].split(')')[0])


# ---- summaries: the switches that occur in some story ------------------------------------------------------------
def brute_cnf(nvars, clauses, nsw):
    """The minimal sets of switches (the first nsw variables) on in some model, by trying every assignment."""
    on = set()
    for bits in itertools.product((False, True), repeat=nvars):
        if all(any(bits[abs(x) - 1] == (x > 0) for x in cl) for cl in clauses):
            on.add(frozenset(i for i in range(nsw) if bits[i]))
    return {s for s in on if not any(t < s for t in on)}


def brute_family(J, forced, side):
    """The minimal stories of a side by brute force over the sets of switches, smallest first (Judge's switches, built
    independently of stories.py): a set is a story when exactly it (and the forced switches) can be on with the side
    holding and it contains no story found before."""
    free = [k for k in J.sw if k not in forced]
    on = [J.sw[k] for k in forced]
    found = []
    for r in range(len(free) + 1):
        for s in itertools.combinations(free, r):
            if any(set(x) <= set(s) for x in found):
                continue
            if J.sat(on + [J.sw[k] for k in s] + [neg(J.sw[k]) for k in free if k not in s], side=side):
                found.append(s)
    return found


class OccursTests(unittest.TestCase):
    """A summary (a side with more than STORY_LIMIT stories) names in in_some_story every switch that occurs in at least
    one story, and only those; partial lists say so."""

    def test_occurring_and_search_against_brute_force_on_random_cnfs(self):
        rng = random.Random(31)
        checked = partial = 0
        for _ in range(300):
            nsw, naux = rng.randint(1, 7), rng.randint(0, 4)
            n = nsw + naux
            clauses = [[rng.choice((1, -1)) * rng.randint(1, n) for _ in range(rng.randint(1, 3))]
                       for _ in range(rng.randint(1, 2 * n))]
            want = brute_cnf(n, clauses, nsw)
            f = CNF()
            xs = [f.new() for _ in range(n)]
            for cl in clauses:
                f.add([xs[abs(x) - 1] * (1 if x > 0 else -1) for x in cl])
            lits = xs[:nsw]
            fam = ST.search(f, [], lits, ST.Budget())
            if not want:
                self.assertEqual(fam.stories, [])
                continue
            self.assertTrue(fam.complete)
            self.assertEqual(set(map(frozenset, fam.stories)), want)
            union = set().union(*want)
            for cap in (0, 1, 2, None):  # a search stopped early (past its cap), completed by occurring
                found = ST.search(f, [], lits, ST.Budget(), cap=cap)
                occ, complete = ST.occurring(f, [], lits, found.stories, ST.Budget())
                self.assertTrue(complete)
                self.assertEqual(set(occ), union, (clauses, cap))
                checked += 1
                for limit in (0, 1, 3):  # a call limit: never more than the truth, and complete only when exact
                    occ, complete = ST.occurring(f, [], lits, found.stories[:1], ST.Budget(), limit=limit)
                    self.assertLessEqual(set(occ), union)
                    if complete:
                        self.assertEqual(set(occ), union)
                    else:
                        partial += 1
            self.assertEqual(f._open, {})  # every activation literal retired
        self.assertGreater(checked, 500)
        self.assertGreater(partial, 50)

    def summary(self, t, fm, side, h=None):
        res = F.evaluate(t, fm, h, want=('certain',), why_not=True)
        return res['explain'], res['explain'][side]

    def check_occurs(self, t, fm, side, h=None):
        """The family's in_some_story keys equal the union of its stories: found by brute force (every set of up to 12
        free switches tried), or with more switches, listed in full by the tool and checked by check_family (each
        story possible and minimal, and no world of the side outside them: exactly the minimal stories)."""
        ex, data = self.summary(t, fm, side, h)
        self.assertFalse(data['listed'])
        J = Judge(t, fm, h)
        try:
            if len(J.sw) - len(ex['forced']) <= 12:
                stories = brute_family(J, ex['forced'], side)
            else:
                with mock.patch.object(ST, 'STORY_LIMIT', 60), mock.patch.object(ST, 'STORY_CAP', 64):
                    full = self.summary(t, fm, side, h)[1]
                if not full['listed']:  # more than 60 stories: not checkable this way
                    return None, None
                self.assertTrue(check_family(self, J, full, ex['forced'], side, (fm, side), limit=60))
                stories = [tuple(x['keys']) for x in full['stories']]
        finally:
            J.close()
        union = {k for s in stories for k in s}
        if data['occurs_complete']:
            self.assertEqual(set(data['occurs']), union, (fm, side))
        else:
            self.assertLessEqual(set(data['occurs']), union, (fm, side))
        self.assertEqual(data['occurs'], sorted(data['occurs'], key=lambda k: (k[1], ST.KINDS.index(k[0]), k[2:])))
        return data, stories

    def test_in_some_story_against_brute_force_on_hand_positions(self):
        t = tracker(A, 'Fortune Teller', events=[info(1, 'Fortune Teller', players=[B, C], yes=True), dawn(1)])
        fm = {'or': [{'seat': B, 'demon': True}, {'seat': C, 'demon': True}]}
        with mock.patch.object(ST, 'STORY_LIMIT', 4):
            data, stories = self.check_occurs(t, fm, 'fails')
            self.assertEqual((data['count'], len(stories), data['occurs_complete']), (6, 6, True))
            out = F.run_ask(t, {'purpose': 't', 'operator': 'certain', 'formula': fm})['fails_if']
            self.assertEqual(out['in_some_story'], 'Drunk: Alex; poisoned on night 1: Alex; Recluse: Blair, Casey; '
                                                   'red herring: Blair, Casey')
            self.assertEqual(list(out), ['shortened', 'stories', 'in_some_story', 'in_every_story', 'forced_in_all',
                                         'note'])  # "shortened" first
            self.assertEqual(out['shortened'], 'more than 4 stories; possible only with a switch')
            self.assertIn('not how often or how likely', out['note'])
            with mock.patch.object(ST, 'STORY_CAP', 2):  # counting capped: occurring completes the list exactly
                data, _ = self.check_occurs(t, fm, 'fails')
                self.assertEqual((data['bound'], data['occurs_complete']), ('cap', True))
                self.assertEqual(F.run_ask(t, {'purpose': 't', 'operator': 'certain', 'formula': fm})['fails_if']
                                 ['in_some_story'], out['in_some_story'])
                with mock.patch.object(ST, 'OCCUR_CALLS', 1):  # too few calls: said plainly, never shown as complete
                    data, _ = self.check_occurs(t, fm, 'fails')
                    self.assertFalse(data['occurs_complete'])
                    text = F.run_ask(t, {'purpose': 't', 'operator': 'certain', 'formula': fm})['fails_if']
                    self.assertIn('this covers only the stories found (the search stopped before finding them all)',
                                  text['in_some_story'])
            with mock.patch.object(ST, 'BUDGET_CALLS', 12):  # the answer's budget stopped the search itself
                data = self.summary(t, fm, 'fails')[1]
                self.assertFalse(data['occurs_complete'])
        # the Empath's four nights: poisoning grouped by night, the Drunk and the Recluses
        evs = [info(1, 'Empath', number=1), dawn(1)]
        for n, dead in ((2, D), (3, E), (4, Fr)):
            evs += [info(n, 'Empath', number=1), dawn(n, dead)]
        t = tracker(A, 'Empath', events=evs)
        fm = {'or': [{'seat': B, 'alignment': 'evil'}, {'seat': I, 'alignment': 'evil'}]}
        with mock.patch.object(ST, 'STORY_LIMIT', 1):
            data, stories = self.check_occurs(t, fm, 'fails')
            self.assertGreater(len(stories), 1)
            text = F.run_ask(t, {'purpose': 't', 'operator': 'certain', 'formula': fm})['fails_if']['in_some_story']
            self.assertTrue(text.startswith('Drunk: Alex; poisoned on night 1: Alex; poisoned on night 2: Alex; '),
                            text)
            self.assertNotRegex(text, r'\b\d+ (stories|times|of)\b')

    def test_in_some_story_on_simulated_positions(self):
        """Every side summarised (STORY_LIMIT patched to 1, so nearly every side is) on positions from simulated
        games: in_some_story is complete and equals the union of the side's stories, listed in full and checked by
        check_family (exactly the minimal stories), or found by brute force where at most 12 switches are free."""
        rng = random.Random(5)
        compared = 0
        with mock.patch.object(ST, 'STORY_LIMIT', 1):
            for game in default_games()[:2]:
                for me in seats_of(game)[:2]:
                    for k, (tr, honest, _) in enumerate(replay(game, me)):
                        if k > 2:
                            break
                        for h in (None, {'honest_if_good': honest}):
                            for _ in range(2):
                                fm = rand_formula(rng, tr.players, tr.correct.night, 2)
                                ex = F.evaluate(tr, fm, h, want=('certain',), why_not=True)
                                if not ex['consistent'] or 'holds' not in ex['explain']:
                                    continue
                                for side in ('holds', 'fails'):
                                    if ex['explain'][side]['listed']:
                                        continue
                                    data, stories = self.check_occurs(tr, fm, side, h)
                                    if data is not None:
                                        self.assertTrue(data['occurs_complete'])
                                        compared += 1
        self.assertGreater(compared, 10)


# ---- every possible evil team is named -------------------------------------------------------------------------------
def recluse_position():
    """Frankie the Empath, shown 2 on night 1 beside Ellis and Gray; Ellis says Recluse."""
    t = tracker(Fr, 'Empath', players=P7, events=[info(1, 'Empath', number=2), dawn(1)])
    t.add_claim({'seat': E, 'character': 'Recluse'})
    return t


class TeamTests(unittest.TestCase):
    """A row (a which combination, a side of a formula, an end of the game) that does not spell out every team of its
    worlds with that state names the others in other_teams; shortening keeps the names and says what it leaves out."""

    def test_a_no_switch_row_names_the_teams_that_need_a_switch(self):
        """Gray the Demon, every claim honest if good: with Ellis evil (his claim carries no weight) Frankie's 2 needs
        nothing; with Ellis good he is the Recluse and must register as evil. The row's one story (no switch) names Gray
        with Ellis; Gray with each of Alex, Blair, Casey and Drew needs the switch and is named in other_teams."""
        out = ask(recluse_position(), operator='which', which=DEMONS, honest_if_good='all')
        by_row = {', '.join(r['true']): r for r in out['answers']}
        gray = by_row['Gray is the Demon']
        self.assertEqual(len(gray['stories']), 1)
        self.assertTrue(gray['stories'][0].startswith(ST.NO_SWITCH + ': Ellis is evil'))
        self.assertEqual(gray['other_teams'], {SWITCH: {'Gray (Demon) with': [A, B, C, D]}})

    def test_every_team_of_every_row_is_named_on_simulated_positions(self):
        """On replayed positions of simulated games, for which questions (evil teams, Demons, a character) and formula
        sides: every team our own queries find in a row is named there, by the row's atoms, a listed story or summary
        whose forced line names it, or other_teams with its state; other_teams names no team the row does not hold."""
        checked = 0
        for seed in (702, 705):
            g = play(seed, 7)
            for tr, honest, w, lits in list(replay_with_truth(g, g.names[0]))[:2]:
                if 'evil_team' in json.dumps(tr.events):
                    continue
                for h in (None, {'honest_if_good': 'all'}):
                    for which in (EVIL_TEAMS, DEMONS, [{'seat': B, 'character': 'each Minion'}]):
                        out = F.run_ask(tr, {'purpose': 't', 'operator': 'which', 'which': which, **(h or {})})
                        hyps, _ = F.which_atoms(which, tr.players, tr.correct.alive, tr.correct.night)
                        for row in out.get('answers') or []:
                            values = [(hyp, text in row['true']) for hyp, text in hyps]
                            want = row_teams(tr, h, values)
                            shown = groups(row.get('other_teams'))
                            named = named_in_row(row['true'], row.get('stories'), tr.players, known_evil(tr, h))
                            for tm, st in want.items():
                                if tm in shown:
                                    self.assertEqual(shown[tm], NONE if st == 'none' else SWITCH, (seed, row, tm))
                                else:
                                    self.assertTrue(any(ev == set(tm[1]) and (dm is None or dm == tm[0])
                                                        for ev, dm, _ in named), (seed, which, row, tm))
                            self.assertLessEqual(set(shown), set(want), (seed, row))
                            checked += 1
        self.assertGreater(checked, 20)

    def test_a_shortened_row_still_names_its_teams_and_the_cut_says_how_many(self):
        """Ever shorter limits: every team of every row stays named (by the row, its stories, or other_teams) as long as
        no list of teams is cut; once lists are cut, each cut box says how many it left out, and the counts add up."""
        t = recluse_position()
        full = ask(t, operator='which', which=DEMONS, honest_if_good='all')
        want = {', '.join(r['true']): row_teams(t, {'honest_if_good': 'all'},
                                                [(h, x in r['true']) for h, x in
                                                 F.which_atoms(DEMONS, P7, t.correct.alive, 1)[0]])
                for r in full['answers']}
        cut_seen = False
        for limit in range(len(json.dumps(full)), 300, -150):
            with mock.patch.object(F, 'MAX_ANSWER', limit):
                out = ask(t, operator='which', which=DEMONS, honest_if_good='all')
            for r in out['answers']:
                key = ', '.join(r['true'])
                box = r.get('other_teams') or {}
                lost = sum(int(re.match(r'(\d+) more teams', g['shortened'])[1]) for g in box.values()
                           if isinstance(g, dict) and 'shortened' in g)
                cut_seen |= bool(lost)
                named = named_in_row(r['true'], r['stories'], P7)
                unnamed = [tm for tm in want[key] if tm not in groups(box)
                           and not any(ev == set(tm[1]) and (dm is None or dm == tm[0]) for ev, dm, _ in named)]
                self.assertEqual(len(unnamed), lost, (limit, key))
                if lost:  # cut only once every story is a mark
                    self.assertTrue(all(isinstance(x['stories'], dict) and set(x['stories']) == {'shortened'}
                                        for x in out['answers']), limit)
        self.assertTrue(cut_seen)

    def test_more_teams_than_the_cap_are_counted_not_named(self):
        t = recluse_position()
        with mock.patch.object(ST, 'TEAM_CAP', 2):
            out = ask(t, operator='which', which=DEMONS, honest_if_good='all')
        by_row = {', '.join(r['true']): r for r in out['answers']}
        self.assertEqual(by_row['Alex is the Demon']['other_teams'], {'more': ST.TOO_MANY_TEAMS})

    def test_an_evil_seat_knows_its_team_and_names_none(self):
        """The Imp knows its Minion (the evil_team event): every world has that team, so no answer names teams."""
        t = tracker(A, 'Imp', players=P7, events=[{'type': 'evil_team', 'demon': A, 'minions': [B], 'bluffs': []},
                                                  dawn(1)])
        t.add_claim({'seat': C, 'info': {'role': 'Empath', 'night': 1, 'number': 0}})
        for args in ({'operator': 'which', 'which': [{'seat': 'each', 'character': 'Empath'}]},
                     {'operator': 'certain', 'formula': {'seat': C, 'character': 'Empath'}},
                     {'operator': 'which', 'which': DEMONS, 'suppose': [{'executed': [C, D]}]}):
            self.assertNotIn('(Demon) with', json.dumps(ask(t, **args)), args)

    def test_every_combination_is_named(self):
        """Seven players, night 1 over, nothing claimed: any of the six other players can be the Demon with any of the
        other five: 30 combinations, all named; the 30 marks keep their states, the note says once that every story is
        left out. Past WHICH_LIMIT their stories are not searched, each marked so."""
        t = tracker(A, 'Empath', players=P7, events=[info(1, 'Empath', number=0), dawn(1)])
        out = ask(t, operator='which', which=DEMONS + EVIL_TEAMS)
        self.assertEqual((out['combinations'], len(out['answers'])), (30, 30))  # an Empath 0 can be drunk or poisoned
        self.assertNotIn('shortened', out)
        self.assertLessEqual(len(json.dumps(out)), F.MAX_ANSWER)
        if out['note'] == F.WHICH_STATES:
            self.assertTrue(all(r['stories']['shortened'] in (NONE, SWITCH) for r in out['answers']))
        t = tracker(A, 'Chef', players=P7, events=[info(1, 'Chef', number=0), dawn(1)])
        with mock.patch.object(F, 'WHICH_LIMIT', 10):
            out = ask(t, operator='which', which=DEMONS + EVIL_TEAMS)
        self.assertEqual((out['combinations'], len(out['answers'])), (30, 30))
        for r in out['answers']:  # the mark, or (when 30 marks do not fit) its state alone; the note says why, once
            self.assertIn(r['stories']['shortened'], [x + y for x in ('stories not searched: more than 10 '
                                                                       'combinations; ', '') for y in (NONE, SWITCH)])
        self.assertEqual(out['note'], F.WHICH_ROWS.format(limit=10))

    def test_a_formula_with_one_possible_side_names_all_its_teams(self):
        """A certain answer shows no holds_if: its one side's teams are all named in other_teams."""
        t = recluse_position()
        out = ask(t, operator='certain', honest_if_good='all',
                  formula={'or': [{'seat': E, 'alignment': 'evil'}, {'seat': G, 'alignment': 'evil'},
                                  {'seat': Fr, 'drunk': True}, {'seat': Fr, 'poisoned': True, 'night': 1}]})
        self.assertTrue(out['certain'])
        self.assertEqual(set(out['other_teams']), {'holds'})
        self.assertEqual(set(groups(out['other_teams']['holds'])), set(row_teams(t, {'honest_if_good': 'all'}, [])))


# ---- properties on simulated positions ------------------------------------------------------------------------------
class PropertyTests(unittest.TestCase):
    def test_the_properties_on_simulated_positions(self):
        rng = random.Random(11)
        cases = {}
        for game in default_games():
            for me in seats_of(game):
                for k, (tr, honest, w, lits) in enumerate(replay_with_truth(game, me)):
                    if k not in (1, 3):  # dawns 2 and 4, where reached
                        continue
                    for h in (None, {'assume_honest': honest}, {'honest_if_good': honest}, 'good'):
                        fms = rng.sample(statements(tr, w, rng, k=3), 4)
                        fms += [rand_formula(rng, tr.players, tr.correct.night, depth=2) for _ in range(2)]
                        for fm in fms:
                            ex = check_answer(self, tr, fm, h)
                            if not ex or 'holds' not in ex:
                                continue
                            for side in ('holds', 'fails'):
                                d = ex[side]
                                key = ('none' if d['listed'] and d['stories'][0]['keys'] == [] else
                                       'listed' if d['listed'] else 'summary')
                                cases[key] = cases.get(key, 0) + 1
                                if d['listed'] and any(k[0] == 'bluff' for s in d['stories'] for k in s['keys']):
                                    cases['bluff'] = cases.get('bluff', 0) + 1
                                if d['listed'] and any(s['line']['evil'] for s in d['stories']):
                                    cases['forced evil'] = cases.get('forced evil', 0) + 1
                            if ex['every']:
                                cases['every'] = cases.get('every', 0) + 1
        for case in ('none', 'listed', 'bluff', 'forced evil', 'every'):
            self.assertGreater(cases.get(case, 0), 0, cases)

    def test_forced_switches_are_exactly_those_in_every_world(self):
        game = default_games()[2]
        me = seats_of(game)[1]  # an evil seat: it knows its own night actions
        checked = 0
        for k, (tr, honest, w, lits) in enumerate(replay_with_truth(game, me)):
            for h in (None, 'good'):
                fm = {'seat': tr.players[0], 'character': 'Empath'}
                res = F.evaluate(tr, fm, h, want=('certain',), why_not=True, worlds=False)
                J = Judge(tr, fm, h)
                try:
                    in_every = [key for key in J.sw if not J.sat([neg(J.sw[key])])]
                finally:
                    J.close()
                self.assertEqual(sorted(in_every), sorted(res['explain']['forced']), (k, h))
                checked += bool(in_every)
        self.assertGreater(checked, 0)


class TruthTests(unittest.TestCase):
    def test_the_truth_side_has_a_story_within_the_truth(self):
        rng = random.Random(12)
        said = total = 0
        for game in default_games():
            for me in seats_of(game):
                for tr, honest, w, lits in replay_with_truth(game, me):
                    for h in (None, {'honest_if_good': honest}, {'assume_honest': honest}):
                        on_truth = truth_switches(self, tr, lits, h)
                        for fm in statements(tr, w, rng, k=2) + [rand_formula(rng, tr.players, tr.correct.night, 2)]:
                            said += check_truth(self, tr, lits, w, fm, h, on_truth)
                            total += 1
        self.assertGreater(said, 20, (said, total))   # not vacuous

    def test_the_bluffer_and_the_evil_liars_are_named_in_the_true_world(self):
        checked = 0
        for game in default_games():
            t = truth(game.events)
            for me in seats_of(game):
                last = None
                for last in replay_with_truth(game, me):
                    pass
                tr, honest, w, lits = last
                f = tr.correct.f
                self.assertTrue(f.solve(tr._base(tr.correct, {}) + lits))
                listed = F.false_claims(tr, f.model)
                listed = listed if isinstance(listed, list) else []
                for c in tr.claims:
                    line = next((x for x in listed if x.startswith(f'#{c["id"]} {c["seat"]}:')), None)
                    if c['seat'] in honest:
                        if line:
                            self.assertIn('reported honestly but wrong', line, (me, c))
                    elif t['characters'][c['seat']] in EVIL:
                        if line:
                            self.assertIn(f'a lie, {c["seat"]} is evil here', line, (me, c))
                    else:
                        self.assertEqual(line[-len(f'(a bluff, {c["seat"]} is good here)'):],
                                         f'(a bluff, {c["seat"]} is good here)', (me, c))
                        checked += 1
                for c in tr.claims:
                    if t['characters'][c['seat']] in EVIL and 'character' in c:
                        self.assertTrue(any(x.startswith(f'#{c["id"]} {c["seat"]}:') for x in listed), (me, c))
        self.assertGreater(checked, 3)


class BoundsTests(unittest.TestCase):
    def timed(self, game, n=4):
        rng = random.Random(13)
        lengths, seconds = [], []
        for tr, honest, w, lits in replay_with_truth(game, seats_of(game)[0]):
            for h in ({}, {'honest_if_good': honest}, {'honest_if_good': 'all'}):
                for fm in statements(tr, w, rng, k=2)[:n] + [rand_formula(rng, tr.players, tr.correct.night, 2)]:
                    t0 = time.perf_counter()
                    text = F.ask_text(tr, {'purpose': 'test', 'operator': 'certain', 'formula': fm, **h})
                    seconds.append(time.perf_counter() - t0)
                    if 'fails_if' in json.loads(text):
                        lengths.append(len(text))
        return sorted(lengths), sorted(seconds)

    def test_answers_are_bounded_and_fast_at_twelve_and_fifteen_players(self):
        for game in (default_games()[2], next(g for g in (play(s, 15, biased=True) for s in range(6400, 6450))
                                              if g.day >= 3)):
            lengths, seconds = self.timed(game)
            self.assertGreater(len(lengths), 20)
            self.assertLess(lengths[len(lengths) // 2], 2600)   # median under about 650 tokens, world and echo included
            self.assertLessEqual(lengths[-1], F.MAX_ANSWER + 600)  # long lists become summaries (the world adds some)
            self.assertLess(seconds[len(seconds) // 2], 0.2)
            self.assertLess(seconds[-1], ST.BUDGET_SECONDS + 2.0)

    def test_many_queries_do_not_slow_the_solver_or_change_answers(self):
        game = default_games()[2]
        me = seats_of(game)[0]
        tr, honest, _, _ = position_with_truth(game, me, 4)
        fresh, _, _, _ = position_with_truth(game, me, 4)
        f = tr.correct.f
        f.rebuild_min, f.rebuild_ratio = 300, 0.0   # a low threshold: a few hundred queries show the bound
        rng = random.Random(14)
        probe = [rand_formula(rng, tr.players, tr.correct.night) for _ in range(12)]

        def answer(t):  # what does not depend on the solver's history (the worlds shown do)
            out = []
            for fm in probe:
                res = F.evaluate(t, fm, None, want=('certain',), why_not=True, worlds=False)
                ex = res.get('explain') or {}
                sides = []
                for side in ('holds', 'fails'):
                    s = ex.get(side)
                    sides.append(None if s is None else (s['count'], s['listed'],
                                                         sorted(x['keys'] for x in s.get('stories', [])),
                                                         [x['line'] for x in s.get('stories', [])]))
                out.append((res['certain'], ex.get('forced'), sides))
            return out
        reference = answer(fresh)
        self.assertEqual(answer(tr), reference)
        top0, rebuilds0, times = f.top, f.rebuilds, []
        for i in range(150):
            fm = rand_formula(rng, tr.players, tr.correct.night)
            t0 = time.perf_counter()
            F.run_ask(tr, as_call({'operator': 'certain', 'formula': fm, 'trust': rng.choice([None, honest, 'good'])}))
            times.append(time.perf_counter() - t0)
        self.assertGreater(f.rebuilds - rebuilds0, 2)
        self.assertLess(f.top, top0 + 3000)          # gate and counter variables are reused, not added per query
        self.assertEqual(f._open, {})                 # no activation literal left open
        live = len(f.log) - f.dead
        for _ in range(50):
            F.run_ask(tr, as_call({'operator': 'certain', 'formula': rand_formula(rng, tr.players, tr.correct.night)}))
        self.assertLess(len(f.log) - f.dead, live + 6000)
        self.assertEqual(answer(tr), reference)
        first, last = sorted(times[:50]), sorted(times[-50:])
        self.assertLess(last[25], 3 * first[25] + 0.01)  # the median query does not grow


class SwitchTextTests(unittest.TestCase):
    def test_switch_texts(self):
        t = tracker(A, 'Slayer', events=[dawn(1), shot(A, B)])
        add_claims(t, [{'seat': B, 'character': 'Chef'},
                       {'seat': B, 'info': {'role': 'Chef', 'night': 1, 'number': 1}}])
        self.assertEqual([ST.condition_text(t, k) for k in (('drunk', 0), ('poison', 1, 2), ('spy', 2), ('recluse', 3),
                                                            ('herring', 4), ('bluff', 1, 1))],
                         ['Alex is the Drunk', 'Blair was poisoned on night 2', 'Casey is the Spy',
                          'Drew is the Recluse', 'Ellis is the red herring', 'Blair, good, bluffed in #1 (Chef)'])
        self.assertEqual(ST.switches_text(t, [('drunk', 0), ('poison', 0, 1), ('poison', 0, 3), ('bluff', 1, 1),
                                              ('bluff', 1, 2), ('recluse', 2)]),
                         'Alex is the Drunk and Alex was poisoned on nights 1 and 3 and Blair, good, bluffed in #1 '
                         'and #2 (Chef) and Casey is the Recluse')
        self.assertEqual(set(F.KINDS), {k[0] for k in switches(t)} | {'spy', 'recluse', 'herring'})
        line = {'evil': [B], 'demon': B, 'team_complete': False, 'some_evil': True}
        self.assertEqual(ST.forced_text(t, line), f'Blair is evil (#1 Chef and #2 Chef result carry no weight); Blair '
                                                  f'is the Demon now; the rest of the{ST.OPEN}')
        self.assertEqual(ST.forced_text(t, {'evil': [], 'demon': None, 'team_complete': True, 'some_evil': True}),
                         'nothing more is forced')
        for text in (ST.NARROW, ST.PARTIAL):  # summaries add nothing that ranks one story above another
            self.assertNotRegex(text, r'\b(likelier|more likely|stronger|weaker|probab)')
        self.assertIn('not how often or how likely', ST.NARROW)


@unittest.skipUnless(VOLUME, 'set CLOCKTOWER_STORIES_VOLUME=1 (20 games) or =N (N games) for the volume run')
class VolumeTests(unittest.TestCase):
    def test_volume(self):
        n = int(VOLUME) if VOLUME.isdigit() and int(VOLUME) > 1 else 20
        rng = random.Random(15)
        said = answers = 0
        for i in range(n):
            game = play(9000 + i, 7 + i % 9, biased=i % 2 == 1)
            for me in seats_of(game) if game.day >= 2 else []:
                for tr, honest, w, lits in replay_with_truth(game, me):
                    for h in (None, {'honest_if_good': honest}, {'assume_honest': honest}):
                        on_truth = truth_switches(self, tr, lits, h)
                        for fm in statements(tr, w, rng, k=2):
                            said += check_truth(self, tr, lits, w, fm, h, on_truth)
                        for fm in rng.sample(statements(tr, w, rng, k=2), 3) + [
                                rand_formula(rng, tr.players, tr.correct.night, depth=2)]:
                            answers += check_answer(self, tr, fm, h) is not None
        print(f'\nexplanation volume: {n} games, {answers} answers checked, {said} truth checks with a listed family')
        self.assertGreater(said, n)


if __name__ == '__main__':
    unittest.main()
