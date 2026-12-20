"""The solver is rebuilt from the clauses still in force once enough temporary clauses (the gates and blocking clauses
of the questions written as formulas, and of the search for their stories) have been switched off. A rebuild must not
change any answer, and with it the solver stops growing however many questions a seat asks.

The example worlds an answer shows are found by the SAT search, which depends on what the solver has learnt from
earlier calls: they differ between repeated identical calls even without a rebuild, so they are left out here. Every
other part of an answer is compared: the verdicts, the candidates and facts, the stories of each side (a complete
search finds exactly the minimal stories, listed in a fixed order) with what each forces, and the which
combinations."""
import importlib.util
import json
import unittest

if importlib.util.find_spec('pysat') is None:
    raise unittest.SkipTest('python-sat is not installed (pip install -e \'.[solver]\')')

from clocktower.characters import GOOD
from clocktower.solver import formula as F
from clocktower.solver.engine_feed import seat_claims, seat_view, truth
from clocktower.solver.soundness import evil_bluffs, play
from clocktower.solver.tracker import WorldTracker

try:  # run by discover (tests/ on the path) or as tests.test_solver_rebuild
    from solver_support import EVIL_TEAMS
except ImportError:  # pragma: no cover
    from tests.solver_support import EVIL_TEAMS

GAME = None


def position():
    """A tracker for a good seat of a simulated 9-player game at its last dawn, with every other seat's
    claims entered (good seats' real reports, one bluff per evil seat)."""
    global GAME
    if GAME is None:
        GAME = next(g for g in (play(s, 9, biased=True) for s in range(3000, 3100)) if g.day >= 3)
    game = GAME
    t = truth(game.events)
    good = [n for n in game.names if t['characters'][n] in GOOD]
    me = good[0]
    _, character, evs = seat_view(game.events, me)
    last = max(i for i, e in enumerate(evs) if e['type'] == 'dawn')
    tr = WorldTracker(game.names, me, character)
    for e in evs[:last]:  # up to the last dawn, so that the game is still going on
        tr.add_event(e)
    bluffs = evil_bluffs(game, t)
    for other in game.names:
        if other != me:
            for c in bluffs.get(other) or seat_claims(game.events, other):
                if c.get('info', {}).get('night', 0) <= tr.correct.night:
                    tr.add_claim(c)
    tr.game_goes_on = True
    return tr, [n for n in good if n != me]


def family(data):
    """What a side's stories say, without the solver's history: their count, whether listed, and each story's
    switches, forced line and reports."""
    if data is None:
        return None
    return [data['count'], data['listed'], data['complete'],
            [[s['keys'], s['line'], sorted(s.get('reports', {}).items())] for s in data.get('stories', [])]]


def battery(tr, honest):
    """Every query, with no what-if, with honest_if_good "all" and with the honest seats assumed honest, plus
    hypotheses; formulas with their stories, and the evil teams with theirs."""
    out = []
    a, b = honest[0], honest[1]
    formulas = [{'seat': a, 'demon': False}, {'seat': b, 'alignment': 'evil'}, {'in_play': 'Baron'},
                {'implies': [{'seat': a, 'alignment': 'good'}, {'seat': b, 'alignment': 'good'}]},
                {'exactly': 1, 'of': [{'seat': p, 'demon': True} for p in (a, b)]}]
    for trust in (None, 'good', honest):
        out.append(tr.demon_candidates(trust))
        out.append(tr.certain_facts(trust))
        for fm in formulas:
            res = F.evaluate(tr, fm, trust, want=('certain',), why_not=True, worlds=False)
            ex = res.get('explain') or {}
            out.append([res['consistent'], res.get('certain'), ex.get('forced'), family(ex.get('holds')),
                        family(ex.get('fails')), family(ex.get('every'))])
        w = F.evaluate_which(tr, EVIL_TEAMS, None, trust, why_not=True)
        out.append([w.get('combos'), w.get('true_in_all'), w.get('false_in_all'),
                    [family(s) for s in w.get('stories') or []]])
    out.append(tr.check([{'seat': a, 'sober': True}], honest))
    out.append(tr.demon_candidates(honest, assume=[{'seat': h, 'sober': True} for h in honest]))
    return json.dumps(out, sort_keys=True, default=sorted)


class RebuildTests(unittest.TestCase):
    def test_answers_are_identical_before_and_after_a_rebuild(self):
        tr, honest = position()
        before = battery(tr, honest)
        self.assertGreater(tr.correct.f.dead, 0)  # the questions left switched-off clauses behind
        tr.correct.f.rebuild()
        self.assertEqual(tr.correct.f.dead, 0)
        self.assertEqual(battery(tr, honest), before)

    def test_constant_rebuilds_give_the_same_answers_as_none(self):
        often, honest = position()
        never, _ = position()
        often.correct.f.rebuild_min, often.correct.f.rebuild_ratio = 1, 0.0   # rebuild after nearly every query
        never.correct.f.rebuild_min = 10 ** 9
        for _ in range(3):
            self.assertEqual(battery(often, honest), battery(never, honest))
        self.assertGreater(often.correct.f.rebuilds, 20)
        self.assertEqual(never.correct.f.rebuilds, 0)

    def test_the_solver_stops_growing(self):
        tr, honest = position()
        f = tr.correct.f
        f.rebuild_min, f.rebuild_ratio = 300, 0.0  # a low threshold: a few batteries show the bound
        battery(tr, honest)
        top0 = f.top
        for _ in range(6):
            battery(tr, honest)
        self.assertGreater(f.rebuilds, 2)
        self.assertLessEqual(f.top, top0 + 400)              # retired activation numbers are reused
        self.assertEqual(f._open, {})                         # no activation literal left open
        live = len(f.log) - f.dead
        battery(tr, honest)
        self.assertLess(len(f.log) - f.dead, live + 1000)     # the clauses in force do not pile up


if __name__ == '__main__':
    unittest.main()
