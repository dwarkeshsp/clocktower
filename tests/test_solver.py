"""The world tracker (clocktower/solver): the rules on hand-written cases, what follows when claims cannot all be honest
reports, the tracker's interface, and scripted engine games that force rare mechanisms. No model calls."""
import asyncio
import importlib.util
import json
import random
import unittest

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.characters import TOWNSFOLK
from clocktower.game import ALL_NAMES, Game
from clocktower.llm import Reply
from clocktower.solver import formula as F
from clocktower.solver.engine_feed import seat_view
from clocktower.solver.rules import InputError
from clocktower.solver.soundness import check_played
from clocktower.solver.tracker import WorldTracker

try:  # run by discover (tests/ on the path) or as tests.test_solver
    from solver_support import EVIL_TEAMS, P9, add_claims, dawn, shot, tracker
except ImportError:  # pragma: no cover
    from tests.solver_support import EVIL_TEAMS, P9, add_claims, dawn, shot, tracker

A, B, C, D, E, Fr, G, H, I = P9
def unimpaired(seat, night):
    """The hypotheses: the seat was not the Drunk and not poisoned that night."""
    return [{'seat': seat, 'drunk': False}, {'seat': seat, 'poisoned': False, 'night': night}]


def evil_teams(t, trust=None):
    """The possible evil teams, as sets of players (a which question on every player's alignment); None when no world
    fits the what-ifs."""
    res = F.evaluate_which(t, EVIL_TEAMS, None, trust, why_not=False)
    if res.get('consistent') is False:
        return None
    assert res['complete'], res
    return [{p for p, v in zip(t.players, combo) if v} for combo in res['combos']]


class PoisonedSlayerTests(unittest.TestCase):
    """A Slayer shot that does nothing clears the target only if the Slayer was sober and healthy."""

    def test_own_shot_that_misses(self):
        t = tracker(A, 'Slayer', events=[dawn(1), shot(A, B)])
        self.assertIn(B, t.demon_candidates()['candidates'])
        # what really follows: if the Slayer is sober and healthy, the miss does clear the target
        self.assertNotIn(B, t.demon_candidates(assume=unimpaired(A, 1))['candidates'])
        self.assertNotIn(B, t.demon_candidates(assume=[{'seat': A, 'sober': True}])['candidates'])
        self.assertIn(B, t.demon_candidates(assume=[{'seat': A, 'drunk': False}])['candidates'])
        # the two ways the miss leaves Blair possible: the Slayer is the Drunk, or was poisoned that night
        blair = {'seat': B, 'demon': True}
        self.assertTrue(t.check([blair, {'seat': A, 'drunk': True}])['possible'])
        self.assertTrue(t.check([blair, {'seat': A, 'poisoned': True, 'night': 1}])['possible'])
        self.assertFalse(t.check([blair] + unimpaired(A, 1))['possible'])

    def test_claimed_slayer_needs_its_claim_to_count(self):
        t = tracker(C, 'Empath', events=[dawn(1)])
        t.add_claim({'seat': B, 'character': 'Slayer'})
        t.add_event(shot(B, D))
        drew = {'seat': D, 'demon': True}
        # with nobody assumed honest, Blair may simply not be the Slayer: Drew stays possible even with Blair sober
        self.assertTrue(t.check([drew] + unimpaired(B, 1))['possible'])
        self.assertIn(D, t.demon_candidates([B])['candidates'])
        # with Blair assumed honest, Drew is possible only if Blair was the Drunk or poisoned
        self.assertTrue(t.check([drew, {'seat': B, 'drunk': True}], [B])['possible'])
        self.assertTrue(t.check([drew, {'seat': B, 'poisoned': True, 'night': 1}], [B])['possible'])
        self.assertFalse(t.check([drew] + unimpaired(B, 1), [B])['possible'])

    def test_a_second_shot_does_nothing(self):
        t = tracker(A, 'Slayer', events=[dawn(1), shot(A, B), shot(A, C)])
        # sober and healthy, the first shot cleared B; the second was spent, so C stays possible
        cands = t.demon_candidates(assume=unimpaired(A, 1))['candidates']
        self.assertNotIn(B, cands)
        self.assertIn(C, cands)


class UsefulnessTests(unittest.TestCase):
    """What really follows, from a seat's own point of view."""

    def test_virgin_trigger(self):
        t = tracker(A, 'Chef', events=[dawn(1), {'type': 'nomination', 'nominator': B, 'nominee': C,
                                                 'virgin_execution': True},
                                       {'type': 'execution', 'player': B, 'died': True}, dawn(2)])
        seats = t.certain_facts()['seats']
        self.assertEqual(seats[C]['characters'], ['Virgin'])
        self.assertLessEqual(set(seats[B]['characters']), set(TOWNSFOLK) | {'Spy'})
        self.assertIn('Spy', seats[B]['characters'])  # a Spy may register as a Townsfolk to the Virgin

    def test_virgin_not_triggered_by_a_townsfolk(self):
        # A (a believed Washerwoman) nominates the believed Virgin C, nothing happens: if A is a sober
        # Townsfolk and C is the sober Virgin, it would have fired. Correct rules keep both escapes.
        t = tracker(A, 'Washerwoman', events=[dawn(1), {'type': 'nomination', 'nominator': A, 'nominee': C,
                                                        'virgin_execution': False}])
        t.add_claim({'seat': C, 'character': 'Virgin'})
        facts = t.certain_facts([C])
        self.assertTrue(facts['you_may_be_the_drunk'])
        poisoned = {'seat': C, 'poisoned': True, 'night': 1}
        self.assertTrue(t.check([poisoned], [C])['possible'])
        sober_virgin = [{'seat': C, 'poisoned': False, 'night': 1}, {'seat': C, 'drunk': False}]
        self.assertFalse(t.check(sober_virgin + [{'seat': A, 'drunk': False}], [C])['possible'])

    def test_slayer_kill_with_the_game_going_on(self):
        t = tracker(A, 'Empath', events=[dawn(1), shot(B, C, died=True), {'type': 'no_execution'}])
        seats = t.certain_facts()['seats']
        self.assertEqual(seats[B]['characters'], ['Slayer'])
        self.assertEqual(set(seats[C]['characters']), {'Recluse', 'Imp'})  # Imp only if a Scarlet Woman took over

    def test_executed_with_four_alive_was_not_the_imp(self):
        p5 = ALL_NAMES[:5]
        a, b, c, d, e = p5
        t = tracker(a, 'Washerwoman', p5, [dawn(1), {'type': 'execution', 'player': e, 'died': True},
                                           dawn(2, d), {'type': 'execution', 'player': c, 'died': True}, dawn(3)])
        seats = t.certain_facts()['seats']
        self.assertNotIn('Imp', seats[c]['characters'])  # 4 alive: no Scarlet Woman could have taken over
        self.assertIn('Imp', seats[e]['characters'])     # 5 alive: she could have

    def test_the_imp_knows_its_team(self):
        t = tracker(A, 'Imp', events=[{'type': 'evil_team', 'demon': None, 'minions': [B],
                                       'bluffs': ['Monk', 'Soldier', 'Mayor']}, dawn(1)])
        self.assertEqual(t.demon_candidates()['candidates'], [A])
        self.assertEqual(evil_teams(t), [{A, B}])  # one evil team only
        seats = t.certain_facts()['seats']
        self.assertEqual([p for p in P9 if seats[p]['alignment'] == ['evil']], [A, B])
        self.assertLessEqual({'Monk', 'Soldier', 'Mayor'}, set(t.certain_facts()['not_in_play']))

    def test_a_minion_after_a_starpass(self):
        p12 = ALL_NAMES[:12]
        a, b, c = p12[:3]
        t = tracker(b, 'Poisoner', p12, [{'type': 'evil_team', 'demon': a, 'minions': [c], 'bluffs': []},
                                         {'type': 'my_action', 'night': 1, 'role': 'Poisoner', 'targets': [p12[5]]},
                                         dawn(1), {'type': 'no_execution'},
                                         {'type': 'my_action', 'night': 2, 'role': 'Poisoner', 'targets': [p12[5]]},
                                         dawn(2, a)])
        # the Imp died at night: a starpass; not told, so this Poisoner is not the new Imp
        self.assertEqual(t.demon_candidates()['candidates'], [c])

    def test_sober_empath_zero(self):
        t = tracker(A, 'Empath', events=[{'type': 'my_info', 'night': 1, 'role': 'Empath', 'number': 0}, dawn(1)])
        self.assertTrue({I, B} <= set(t.demon_candidates()['candidates']))  # the Empath may be drunk or poisoned
        cands = t.demon_candidates(assume=unimpaired(A, 1))['candidates']
        self.assertFalse({I, B} & set(cands))

    def test_honest_reports_narrow_the_evil_team(self):
        t = tracker(A, 'Chef', events=[{'type': 'my_info', 'night': 1, 'role': 'Chef', 'number': 0}, dawn(1)])
        before = len(evil_teams(t))
        t.add_claim({'seat': B, 'info': {'role': 'Investigator', 'night': 1, 'players': [C, D],
                                         'character': 'Poisoner'}})
        t.add_claim({'seat': E, 'info': {'role': 'Fortune Teller', 'night': 1, 'players': [C, Fr], 'yes': True}})
        self.assertLess(len(evil_teams(t, [B, E])), before)
        self.assertEqual(len(evil_teams(t)), before)  # claims nobody is assumed honest about change no verdict


class HonestyConflictTests(unittest.TestCase):
    """Claims that cannot all be honest reports: the groups of players who cannot all be as assumed
    (WorldTracker.honesty_conflicts), and what follows when every good player reports honestly."""

    def test_two_claim_the_same_character(self):
        t = tracker(A, 'Chef', events=[dawn(1)])
        add_claims(t, [{'seat': B, 'character': 'Empath'}, {'seat': C, 'character': 'Empath'},
                       {'seat': D, 'character': 'Monk'}])
        conf = t.honesty_conflicts('all')
        self.assertEqual((conf['facts_consistent'], conf['groups']), (True, [[B, C]]))
        # one of the two is enough: either one with the Monk can be honest
        for honest in ([B, D], [C, D]):
            self.assertTrue(t.check([], honest)['possible'], honest)
        self.assertFalse(t.check([], [B, C])['possible'])

    def test_too_many_outsiders_with_a_baron_possible(self):
        p8 = ALL_NAMES[:8]
        t = tracker(p8[0], 'Chef', p8, [dawn(1)])
        for seat, c in zip(p8[1:4], ('Butler', 'Saint', 'Recluse')):
            t.add_claim({'seat': seat, 'character': c})
        self.assertTrue(t.check([], 'all')['possible'])  # with a Baron, 8 players have 3 Outsiders
        self.assertEqual(t.honesty_conflicts('all')['groups'], [])
        self.assertIn('the Baron is in play', t.certain_facts('all')['certain'])
        t.add_claim({'seat': p8[4], 'character': 'Drunk'})
        self.assertEqual(t.honesty_conflicts('all', max_size=4)['groups'], [p8[1:5]])
        for k in range(1, 5):  # any three of the four can be honest
            self.assertTrue(t.check([], p8[1:k] + p8[k + 1:5])['possible'], k)

    def test_too_many_outsiders_when_there_is_no_baron(self):
        p8 = ALL_NAMES[:8]
        t = tracker(p8[0], 'Poisoner', p8, [{'type': 'evil_team', 'demon': p8[7], 'minions': [], 'bluffs': []},
                                            dawn(1)])
        t.add_claim({'seat': p8[1], 'character': 'Butler'})
        t.add_claim({'seat': p8[2], 'character': 'Saint'})
        self.assertEqual(t.honesty_conflicts('all')['groups'], [[p8[1], p8[2]]])

    def test_an_impossible_report_is_a_conflict_on_its_own(self):
        t = tracker(A, 'Chef', events=[dawn(1), {'type': 'no_execution'}, dawn(2)])
        t.add_claim({'seat': B, 'info': {'role': 'Undertaker', 'night': 2, 'player': C, 'character': 'Imp'}})
        self.assertEqual(t.honesty_conflicts('all')['groups'], [[B]])

    def test_honest_if_good_for_all_means_every_good_seat_reports_honestly(self):
        t = tracker(A, 'Chef', events=[dawn(1)])
        t.add_claim({'seat': B, 'character': 'Empath'})
        t.add_claim({'seat': C, 'character': 'Empath'})
        # both honest is impossible (the Drunk believes a Townsfolk that is not in play), so with every good seat's
        # claims honest one of them is evil, in every remaining team
        teams = evil_teams(t, 'good')
        self.assertTrue(t.demon_candidates('good')['consistent'])
        self.assertGreater(len(teams), 0)
        self.assertTrue(all(B in x or C in x for x in teams))
        both_good = [{'seat': B, 'alignment': 'good'}, {'seat': C, 'alignment': 'good'}]
        self.assertFalse(t.check(both_good, 'good')['possible'])
        self.assertTrue(t.check(both_good)['possible'])  # with no what-if, anyone may be lying
        self.assertEqual(t.demon_candidates('good')['trust'], 'good')

    def test_a_fortune_teller_yes_beside_an_empath_zero_leaves_the_red_herring(self):
        # Blair's Empath 0 clears Casey; Drew's Fortune Teller YES on Casey and Alex (who is the Chef) would make
        # Casey the Demon if Fortune Tellers had no red herring. Correct rules: Casey may be the red herring.
        t = tracker(A, 'Chef', events=[dawn(1)])
        t.add_claim({'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 0}})
        t.add_claim({'seat': D, 'info': {'role': 'Fortune Teller', 'night': 1, 'players': [C, A], 'yes': True}})
        self.assertTrue(t.demon_candidates([B, D])['consistent'])
        self.assertEqual(t.honesty_conflicts([B, D])['groups'], [])
        sober = unimpaired(B, 1) + unimpaired(D, 1)
        self.assertTrue(t.check(sober + [{'seat': C, 'demon': False}], [B, D])['possible'])
        self.assertNotIn(C, t.demon_candidates([B, D], assume=sober)['candidates'])

    def test_malformed_claims_are_refused_impossible_ones_are_lies(self):
        t = tracker(A, 'Chef', events=[dawn(1)])
        for bad in ({'seat': B, 'info': {'role': 'Investigator', 'night': 1, 'players': [C, 'Nobody'],
                                         'character': 'Spy'}},
                    {'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 'one'}},
                    {'seat': B, 'info': {'role': 'Fortune Teller', 'night': 1, 'players': [C], 'yes': True}},
                    {'seat': B, 'info': {'role': 'Chef', 'night': 1}},
                    {'seat': B, 'info': 'Empath 1'}, {'seat': 'Nobody', 'character': 'Chef'}):
            with self.assertRaises(InputError, msg=bad):
                t.add_claim(bad)
        self.assertEqual(t.list_claims()['claims'], [])
        # well formed but impossible: a lie, so it conflicts on its own
        t.add_claim({'seat': B, 'info': {'role': 'Empath', 'night': 1, 'number': 3}})
        t.add_claim({'seat': C, 'info': {'role': 'Washerwoman', 'night': 1, 'players': [C, D], 'character': 'Monk'}})
        self.assertEqual(t.honesty_conflicts('all')['groups'], [[B], [C]])

    def test_withdrawn_claims_stop_binding(self):
        t = tracker(A, 'Chef', events=[dawn(1)])
        t.add_claim({'seat': B, 'character': 'Soldier'})
        cid = t.add_claim({'seat': B, 'character': 'Empath'})['id']
        self.assertEqual(t.honesty_conflicts([B])['groups'], [[B]])
        t.withdraw_claim(cid)
        self.assertTrue(t.check([], [B])['possible'])
        self.assertEqual(t.honesty_conflicts([B])['groups'], [])


class InterfaceTests(unittest.TestCase):
    def test_queries_take_and_return_json(self):
        t = tracker(A, 'Empath', events=[{'type': 'my_info', 'night': 1, 'role': 'Empath', 'number': 1}, dawn(1)])
        self.assertEqual(t.add_claim({'seat': B, 'character': 'Monk'})['id'], 1)
        for out in (t.demon_candidates('all'), t.certain_facts(), t.list_claims(), t.honesty_conflicts([B]),
                    t.check([{'seat': B, 'demon': True}])):
            self.assertNotIn('error', out)
            json.dumps(out)
        with self.assertRaises(InputError):
            t.demon_candidates(['Nobody'])
        with self.assertRaises(InputError):
            t.add_claim({'seat': B, 'info': {'role': 'Empath', 'night': 5, 'number': 1}})
        with self.assertRaises(InputError):
            t.add_event(dawn(3))

    def test_an_impossible_monk_choice_is_refused(self):
        t = tracker(A, 'Monk')
        for bad in ({'type': 'my_action', 'night': 1, 'role': 'Monk', 'targets': [B]},    # no Monk on night 1
                    {'type': 'my_action', 'night': 2, 'role': 'Monk', 'targets': [A]}):   # not themselves
            with self.assertRaises(InputError, msg=bad):
                t.add_event(bad)
        t.add_event(dawn(1))  # nothing was held back
        t.add_event({'type': 'my_action', 'night': 2, 'role': 'Monk', 'targets': [B]})
        t.add_event(dawn(2))
        self.assertTrue(t.demon_candidates()['consistent'])

    def test_snapshot_and_restore(self):
        t = tracker(A, 'Empath', events=[{'type': 'my_info', 'night': 1, 'role': 'Empath', 'number': 1}, dawn(1)])
        t.add_claim({'seat': B, 'character': 'Monk'})
        t.add_event({'type': 'execution', 'player': C, 'died': True})
        t.add_event(dawn(2, D))
        cid = t.add_claim({'seat': E, 'info': {'role': 'Fortune Teller', 'night': 2, 'players': [Fr, G],
                                               'yes': True}})['id']
        t.add_claim({'seat': Fr, 'character': 'Chef'})
        t.withdraw_claim(cid)
        aid = t.add_admission(1)['id']
        snap = json.loads(json.dumps(t.snapshot()))
        u = WorldTracker.restore(snap)
        self.assertEqual(u.snapshot(), snap)
        self.assertEqual([c.get('admits_false') for c in u.claims], [None, None, None, 1])
        self.assertEqual(aid, 4)
        for trust in (None, 'all', [B, E], 'good'):
            self.assertEqual(u.certain_facts(trust), t.certain_facts(trust))
            self.assertEqual(u.demon_candidates(trust), t.demon_candidates(trust))
            self.assertEqual(evil_teams(u, trust), evil_teams(t, trust))

    def test_a_rejected_event_changes_nothing(self):
        t = tracker(A, 'Empath', events=[dawn(1), {'type': 'execution', 'player': B, 'died': True}])
        before = t.certain_facts()
        bad = [{'type': 'slayer_shot', 'shooter': 'Nobody', 'target': C, 'died': False},
               {'type': 'my_info', 'night': 2, 'role': 'Chef', 'number': 1},     # not this seat's role
               {'type': 'my_info', 'night': 2, 'role': 'Empath', 'number': 7},   # not a possible result
               {'type': 'execution', 'player': B, 'died': True},                 # already dead
               {'type': 'dawn', 'night': 3, 'deaths': []}, {'type': 'parade'},
               {'type': 'became_imp', 'night': 2},                                # a good seat
               {'type': 'my_action', 'night': 2, 'role': 'Poisoner', 'targets': [C]},  # not this seat's role
               {'type': 'grimoire', 'night': 2, 'characters': {C: 'Imp'}}]        # only the Spy sees it
        for ev in bad:
            with self.assertRaises(InputError, msg=ev):
                t.add_event(ev)
        self.assertEqual(t.certain_facts(), before)
        self.assertEqual([k for k, _ in t.correct.pending], ['saint', 'imp'])  # still waiting for a real event
        t.add_event({'type': 'my_info', 'night': 2, 'role': 'Empath', 'number': 1})
        t.add_event(dawn(2))
        self.assertTrue(t.demon_candidates()['consistent'])


# ---- scripted engine games: rare mechanisms, checked against the engine itself ----------------------------
class _Seat:
    def __init__(self, name, script):
        self.name, self.script = name, script

    async def act(self, text, req):
        return Reply({**{'say': '', 'whispers': [], 'nominate': None, 'vote': None, 'targets': [],
                         'slayer_shot': None}, **(self.script.act(self.name, req) or {})})


class _Script:
    """nights: {night: {name: [targets]}}; shots: {day: (shooter, target)}; noms: {day: (nominator, nominee)}."""

    def __init__(self, nights=None, shots=None, noms=None):
        self.nights, self.shots, self.noms, self.done = nights or {}, shots or {}, noms or {}, set()

    def act(self, name, req):
        d = req.day
        if req.kind in ('night', 'ravenkeeper'):
            t = self.nights.get(d, {}).get(name)
            return {'targets': t} if t else None
        if (req.kind == 'beat' and req.mode == 'public' and self.shots.get(d, (None,))[0] == name
                and ('s', d) not in self.done):
            self.done.add(('s', d))
            return {'slayer_shot': self.shots[d][1]}
        if req.kind == 'nominate' and self.noms.get(d, (None,))[0] == name and ('n', d) not in self.done:
            self.done.add(('n', d))
            return {'nominate': self.noms[d][1]}
        if req.kind == 'vote':
            return {'vote': True}


class _Storyteller:
    def __init__(self, decisions):
        self.decisions, self.rng = decisions, random.Random(0)

    def choose(self, choice):
        return {**choice.options(self.rng), **self.decisions.get(choice.id, {})}


def scripted(chars, days, decisions=None, **script):
    names = ALL_NAMES[:len(chars)]
    s = _Script(**script)
    g = Game({n: _Seat(n, s) for n in names}, _Storyteller(decisions or {}), names=names, characters=chars, seed=3,
             private_beats=1, public_beats=1, max_days=days, probes=False)
    asyncio.run(g.run())
    return g


class ScriptedGameTests(unittest.TestCase):
    """Each game is replayed from every seat: the true world must survive every step (check_played)."""

    def sound(self, g):
        st = check_played(g, queries='end')  # the truth after every event; query answers at the end
        self.assertEqual(st['failures'], [], st['failures'][:2])
        return st

    def view(self, g, me):
        players, char, evs = seat_view(g.events, me)
        t = WorldTracker(players, me, char)
        for ev in evs:
            t.add_event(ev)
        return t

    def test_slayer_kills_the_recluse(self):
        chars = ['Imp', 'Poisoner', 'Slayer', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Recluse']
        g = scripted(chars, 1, {f'Slayer:{I}': {'yes': True}}, nights={1: {B: [B]}}, shots={1: (C, I)})
        self.assertFalse(g.g[I].alive)
        self.sound(g)
        seats = self.view(g, D).certain_facts()['seats']
        self.assertEqual(seats[C]['characters'], ['Slayer'])
        self.assertEqual(set(seats[I]['characters']), {'Recluse', 'Imp'})

    def test_slayer_kills_the_imp_and_the_scarlet_woman_takes_over(self):
        chars = ['Imp', 'Scarlet Woman', 'Slayer', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Saint']
        g = scripted(chars, 2, nights={2: {B: [D]}}, shots={1: (C, A)})
        self.assertEqual(g.g[B].character, 'Imp')
        self.sound(g)
        self.assertEqual(self.view(g, B).demon_candidates()['candidates'], [B])

    def test_starpass_to_the_scarlet_woman(self):
        names = ALL_NAMES[:12]
        chars = ['Imp', 'Poisoner', 'Scarlet Woman', 'Monk', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Mayor',
                 'Virgin', 'Butler', 'Saint']
        g = scripted(chars, 2, nights={1: {names[1]: [names[5]]}, 2: {names[0]: [names[0]], names[1]: [names[5]]}})
        self.assertEqual(g.g[names[2]].character, 'Imp')
        self.sound(g)
        self.assertEqual(self.view(g, names[1]).demon_candidates()['candidates'], [names[2]])

    def test_mayor_bounce_monk_and_soldier(self):
        chars = ['Imp', 'Poisoner', 'Mayor', 'Monk', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Saint']
        g = scripted(chars, 4, {f'Mayor:{C}': {'players': [Fr]}},
                     nights={1: {B: [B]}, 2: {A: [C], B: [B], D: [E]}, 3: {A: [E], B: [B], D: [E]},
                             4: {A: [G], B: [B], D: [H]}})
        self.assertFalse(g.g[Fr].alive)           # bounced
        self.assertTrue(g.g[E].alive and g.g[G].alive)  # protected; the Soldier
        self.sound(g)

    def test_virgin_and_a_spy_nominator(self):
        chars = ['Imp', 'Spy', 'Virgin', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Saint']
        g = scripted(chars, 1, {f'Virgin:{B}': {'yes': True}}, nights={1: {}}, noms={1: (B, C)})
        self.assertFalse(g.g[B].alive)
        self.sound(g)
        seats = self.view(g, D).certain_facts()['seats']
        self.assertEqual(seats[C]['characters'], ['Virgin'])

    def test_saint_execution_ends_the_game(self):
        chars = ['Imp', 'Poisoner', 'Virgin', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Saint']
        g = scripted(chars, 1, nights={1: {B: [B]}}, noms={1: (D, I)})
        self.assertEqual(g.g.winner, 'evil')
        self.sound(g)
        self.assertEqual(self.view(g, D).certain_facts()['seats'][I]['characters'], ['Saint'])

    # ---- poison interactions the random volume run rarely reaches (each checked against a deliberately
    # wrong rule: these tests fail if the solver ignores the poison or its clearing) ----
    NINE = ['Imp', 'Poisoner', 'Slayer', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Recluse']

    def test_poisoned_slayer_shoots_the_imp(self):
        g = scripted(self.NINE, 1, nights={1: {B: [C]}}, shots={1: (C, A)})
        self.assertTrue(g.g[A].alive)  # the engine: a poisoned Slayer's shot does nothing
        self.sound(g)
        slayer = self.view(g, C)
        self.assertIn(A, slayer.demon_candidates()['candidates'])
        # only a sober, healthy Slayer's miss clears the target (in this game the Slayer was poisoned)
        self.assertNotIn(A, slayer.demon_candidates(assume=unimpaired(C, 1))['candidates'])
        self.assertTrue(slayer.check([{'seat': A, 'demon': True}, {'seat': C, 'poisoned': True, 'night': 1}])
                        ['possible'])

    def test_poisoned_soldier_dies(self):
        g = scripted(self.NINE, 2, nights={1: {B: [B]}, 2: {B: [G], A: [G]}})
        self.assertFalse(g.g[G].alive)
        self.sound(g)

    def test_poisoner_killed_at_night_clears_the_poison(self):
        # night 2: the Slayer is poisoned, then the Imp kills the Poisoner; day 2 the Slayer's shot works
        g = scripted(self.NINE, 2, nights={1: {B: [B]}, 2: {B: [C], A: [B]}}, shots={2: (C, A)})
        self.assertEqual(g.g.winner, 'good')
        self.sound(g)

    def test_starpass_to_the_poisoner_clears_the_poison(self):
        names = ALL_NAMES[:12]
        chars = ['Imp', 'Poisoner', 'Spy', 'Slayer', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Monk', 'Virgin',
                 'Butler', 'Saint']
        a, b, d, e, i = names[0], names[1], names[3], names[4], names[8]
        g = scripted(chars, 2, {'starpass': {'players': [b]}},
                     nights={1: {b: [b]}, 2: {b: [d], a: [a], i: [e]}}, shots={2: (d, b)})
        self.assertEqual(g.g.winner, 'good')  # the new Imp (the old Poisoner) shot by a healthy Slayer
        self.sound(g)

    def test_poisoned_monk_protects_nobody(self):
        chars = ['Imp', 'Poisoner', 'Mayor', 'Monk', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Saint']
        g = scripted(chars, 2, nights={1: {B: [B]}, 2: {B: [D], A: [E], D: [E]}})
        self.assertFalse(g.g[E].alive)
        self.sound(g)

    def test_poisoned_scarlet_woman_does_not_take_over(self):
        chars = ['Imp', 'Poisoner', 'Scarlet Woman', 'Slayer', 'Empath', 'Chef', 'Washerwoman', 'Soldier', 'Monk',
                 'Virgin']
        g = scripted(chars, 1, nights={1: {B: [C]}}, shots={1: (D, A)})
        self.assertEqual(g.g.winner, 'good')
        self.sound(g)

    def test_undertaker_and_ravenkeeper(self):
        chars = ['Imp', 'Poisoner', 'Undertaker', 'Ravenkeeper', 'Chef', 'Washerwoman', 'Soldier', 'Butler', 'Saint']
        g = scripted(chars, 2, nights={1: {B: [B]}, 2: {A: [D], B: [B], D: [A]}}, noms={1: (E, H)})
        infos = [e['data']['text'] for e in g.events if e['kind'] == 'info']
        self.assertTrue(any(f'executed today ({H}) was the Butler' in x for x in infos))
        self.assertTrue(any(f'{A} is the Imp' in x for x in infos))
        self.sound(g)
        rk = self.view(g, D)
        self.assertIn('Chef', rk.certain_facts()['seats'][A]['characters'])  # the Ravenkeeper may be drunk or poisoned
        # sober, "Alex is the Imp" means the Imp, or the Recluse registering as the Imp
        self.assertEqual(rk.certain_facts(assume=unimpaired(D, 2))['seats'][A]['characters'], ['Recluse', 'Imp'])
        ut = self.view(g, C)
        # sober, "Harper was the Butler" means the Butler, or the Spy registering as an Outsider
        self.assertEqual(ut.certain_facts(assume=unimpaired(C, 2))['seats'][H]['characters'], ['Butler', 'Spy'])


if __name__ == '__main__':
    unittest.main()
