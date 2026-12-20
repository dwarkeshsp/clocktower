"""Shared helpers of the logic tool's tests (tests/test_solver*.py): hand-written events, positions replayed from
simulated games with the truth at each, random formulas, and a check of an answer's stories that rebuilds every switch
without stories.py.

Not a test module: the test modules import it after their check that python-sat is installed.
"""
import itertools
import json
import random
import re
from pathlib import Path

from clocktower.characters import ALL, MINIONS, SETUPS, TOWNSFOLK
from clocktower.game import ALL_NAMES
from clocktower.solver import formula as F
from clocktower.solver import stories as ST
from clocktower.solver.cnf import neg
from clocktower.solver.engine_feed import seat_claims, seat_view, truth, truth_assumptions
from clocktower.solver.soundness import evil_bluffs, play
from clocktower.solver.tracker import WorldTracker

EVIL = set(MINIONS) | {'Imp'}
P9 = ALL_NAMES[:9]
P7 = P9[:7]
A, B, C, D, E, Fr, G, H, I = P9
EVIL_TEAMS = [{'seat': 'each', 'alignment': 'evil'}]
DEMONS = [{'seat': 'each living', 'demon': True}]


# ---- hand-written positions ------------------------------------------------------------------------------------------
def dawn(n, *deaths):
    return {'type': 'dawn', 'night': n, 'deaths': list(deaths)}


def info(n, role, **kw):
    return {'type': 'my_info', 'night': n, 'role': role, **kw}


def shot(shooter, target, died=False):
    return {'type': 'slayer_shot', 'shooter': shooter, 'target': target, 'died': died}


def tracker(me, char, players=P9, events=()):
    t = WorldTracker(players, me, char)
    for ev in events:
        t.add_event(ev)
    return t


def add_claims(t, claims):
    """Enter several claims on a tracker, in order; returns their ids."""
    return [t.add_claim(c)['id'] for c in claims]


def ask(t, **args):
    """formula.run_ask with a purpose."""
    return F.run_ask(t, {'purpose': 'test', **args})


# a day-1 position at seven players after the first round of claims: "which pairs can be the evil team" has 15
# combinations there, most of them summarised
DAY1_CLAIMS = [{'seat': G, 'info': {'role': 'Chef', 'night': 1, 'number': 0}},
               {'seat': B, 'info': {'role': 'Librarian', 'night': 1, 'players': []}},
               {'seat': A, 'character': 'Mayor'}, {'seat': E, 'character': 'Ravenkeeper'},
               {'seat': D, 'info': {'role': 'Empath', 'night': 1, 'number': 1}},
               {'seat': C, 'info': {'role': 'Investigator', 'night': 1, 'players': [G, A],
                                    'character': 'Scarlet Woman'}}]
PAIRS = [{'seat': p, 'alignment': 'evil'} for p in (A, B, C, D, E, G)]


def day1(me=Fr, char='Monk'):
    t = tracker(me, char, players=P7, events=[dawn(1)])
    add_claims(t, [c for c in DAY1_CLAIMS if c['seat'] != me])
    return t


def seat_folder(tmp, me, char, events, claims, players=P7):
    """A seat directory as the harness and the tool server write it: seat.json, events.jsonl, claims.jsonl (all claims
    after the events)."""
    d = Path(tmp) / me
    d.mkdir(parents=True)
    (d / 'seat.json').write_text(json.dumps({'me': me, 'players': players, 'character': char}))
    (d / 'events.jsonl').write_text(''.join(json.dumps(e) + '\n' for e in events))
    (d / 'claims.jsonl').write_text(''.join(json.dumps({'op': 'add', 'id': i + 1, 'claim': c,
                                                        'after_events': len(events)}) + '\n'
                                            for i, c in enumerate(claims)))
    return d


def calls_in(text):
    """Every complete call (a JSON object starting with "purpose") written in a text."""
    out, dec = [], json.JSONDecoder()
    for m in re.finditer(r'\{"purpose"', text):
        out.append(dec.raw_decode(text[m.start():])[0])
    return out


def as_call(args, purpose='What does this formula say here?'):
    """An ask call from a test's shorthand: a purpose added, and `trust` written as the what-ifs (a list of names is
    assume_honest, "good" is honest_if_good "all", nothing is the default reading)."""
    out = {'purpose': purpose, **{k: v for k, v in args.items() if k != 'trust'}}
    trust = args.get('trust')
    if trust == 'good':
        out['honest_if_good'] = 'all'
    elif trust:
        out['assume_honest'] = trust
    return out


def poss(tr, fm, trust=None):
    """The verdict only (no world shown, so no explanation is searched for it)."""
    return F.evaluate(tr, fm, trust, want=('possible',), worlds=False)['possible']


def cert(tr, fm, trust=None):
    return F.evaluate(tr, fm, trust, want=('certain',), worlds=False)['certain']


# ---- simulated games and the truth at each position ------------------------------------------------------------------
def games(spec):
    """Games with at least three days from (first seed, players, biased) triples."""
    out = []
    for seed, players, biased in spec:
        out.append(next(g for g in (play(s, players, biased=biased) for s in range(seed, seed + 50)) if g.day >= 3))
    return out


DEFAULT_GAMES = [(6100, 7, False), (6200, 9, True), (6300, 12, True)]
_CACHE = {}


def default_games():
    if 'games' not in _CACHE:
        _CACHE['games'] = games(DEFAULT_GAMES)
    return _CACHE['games']


def seats_of(game):
    """A good seat and an evil seat (the evil seat's tracker knows the evil team)."""
    t = truth(game.events)
    good = [n for n in game.names if t['characters'][n] not in EVIL]
    evil = [n for n in game.names if t['characters'][n] in EVIL]
    return [good[len(good) // 2], evil[0]]


def true_world(game, t, r):
    """The hidden truth at the tracker's point in the game, read from the audit events: starting and current
    characters, the living Demon now, the Poisoner's target and the effective poisoning of each night so far
    (a Poisoner who dies at night or becomes the Imp that night ends the poison at once)."""
    start = t['characters']
    imps = {x for x in t['imps'][:r.e + 1] if x}
    cleared = {ev['day'] for ev in game.events if ev['kind'] in ('death', 'becomes') and ev.get('phase') == 'night'
               and start[ev['data']['player']] == 'Poisoner'}
    nights = range(1, r.night + 1)
    return {'start': dict(start), 'now': {n: 'Imp' if n in imps else c for n, c in start.items()},
            'demon': t['imps'][r.e] if r.e < len(t['imps']) else None,
            'targets': {n: t['poison'].get(n) for n in nights},
            'poisoned': {n: None if n in cleared else t['poison'].get(n) for n in nights},
            'in_play': set(start.values())}


def replay(game, me):
    """Yield (tracker, honest seats, true world) at each dawn of seat `me`'s replay. After each dawn the other
    seats' claims are entered as in soundness.check_played: a good seat's real reports, an evil seat's bluff."""
    t = truth(game.events)
    names = list(t['characters'])
    bluffs = evil_bluffs(game, t)
    claims = {s: bluffs.get(s) or seat_claims(game.events, s) for s in names}
    players, character, evs = seat_view(game.events, me)
    tr = WorldTracker(players, me, character)
    added = set()
    for ev in evs:
        tr.add_event(ev)
        if ev['type'] != 'dawn':
            continue
        for other in names:
            for c in claims[other] if other != me else []:
                key = json.dumps(c, sort_keys=True)
                if key not in added and c.get('info', {}).get('night', 0) <= ev['night']:
                    tr.add_claim(c)
                    added.add(key)
        yield tr, [c for c in tr.claimants() if c not in bluffs], true_world(game, t, tr.correct)


def position(game, me, k):
    """(tracker, honest, world) at the k-th dawn of the replay (0 = dawn 1), or the last dawn if fewer."""
    item = None
    for i, item in enumerate(replay(game, me)):
        if i == k:
            break
    return item


def replay_with_truth(game, me, bluff=True):
    """Yield (tracker, honest seats, true world, truth literals) at each dawn of seat `me`'s replay. After each dawn the
    other seats' claims are entered: a good seat's real reports, an evil seat's bluff, and (with `bluff`) one good seat
    that bluffs: it claims a Townsfolk it is not, and nothing else. The truth literals fix the true world
    (truth_assumptions) and each claim's true honesty: a good seat's real report binds (its guard on), a lie or bluff
    does not (its activation off)."""
    t = truth(game.events)
    names = list(t['characters'])
    bluffs = evil_bluffs(game, t)
    claims = {s: bluffs.get(s) or seat_claims(game.events, s) for s in names}
    good = [n for n in names if t['characters'][n] not in EVIL and n != me]
    liar = good[len(good) // 3] if bluff and good else None
    if liar:
        rng = random.Random(f'{game.seed}-{me}')
        claims[liar] = [{'seat': liar, 'character': rng.choice([c for c in TOWNSFOLK if c != t['characters'][liar]
                                                                and c != t['drunk_as']])}]
    players, character, evs = seat_view(game.events, me)
    tr = WorldTracker(players, me, character)
    added = set()
    for ev in evs:
        tr.add_event(ev)
        if ev['type'] != 'dawn':
            continue
        for other in names:
            for c in claims[other] if other != me else []:
                key = json.dumps(c, sort_keys=True)
                if key not in added and c.get('info', {}).get('night', 0) <= ev['night']:
                    tr.add_claim(c)
                    added.add(key)
        r = tr.correct
        lits = truth_assumptions(r, t)
        for c in tr.claims:
            honest = c['seat'] not in bluffs and c['seat'] != liar
            lits += [r.trust_var(c['seat']), r.claim_lits[c['id']]] if honest else [-r.claim_lits[c['id']]]
        yield tr, [c for c in tr.claimants() if c not in bluffs and c != liar], true_world(game, t, r), lits


def position_with_truth(game, me, k):
    item = None
    for i, item in enumerate(replay_with_truth(game, me)):
        if i == k:
            break
    return item


# ---- formulas: evaluated in the truth without a solver, and drawn at random ------------------------------------------
def holds(fm, w):
    """Whether a JSON formula is true in the world w (no solver involved)."""
    if 'and' in fm:
        return all(holds(x, w) for x in fm['and'])
    if 'or' in fm:
        return any(holds(x, w) for x in fm['or'])
    if 'not' in fm:
        return not holds(fm['not'], w)
    if 'implies' in fm:
        return not holds(fm['implies'][0], w) or holds(fm['implies'][1], w)
    if 'if' in fm:
        return not holds(fm['if'], w) or holds(fm['then'], w)
    if 'iff' in fm:
        return holds(fm['iff'][0], w) == holds(fm['iff'][1], w)
    for k in F.COUNTS:
        if k in fm:
            n = sum(holds(x, w) for x in fm['of'])
            return n >= fm[k] if k == 'at_least' else n <= fm[k] if k == 'at_most' else n == fm[k]
    if 'in_play' in fm:
        return (fm['in_play'] in w['in_play']) == fm.get('value', True)
    s = fm['seat']
    if 'alignment' in fm:
        return (w['start'][s] in EVIL) == (fm['alignment'] == 'evil')
    if 'character' in fm or 'not_character' in fm:
        c = fm.get('character') or fm.get('not_character')
        is_c = w['start'][s] == 'Drunk' if c == 'Drunk' else w['now'][s] == c
        return is_c == ('character' in fm)
    key = next(k for k in ('demon', 'drunk', 'sober', 'poisoned') if k in fm)
    value = {'demon': lambda: w['demon'] == s,
             'drunk': lambda: w['start'][s] == 'Drunk',
             'sober': lambda: w['start'][s] != 'Drunk' and s not in w['targets'].values(),
             'poisoned': lambda: w['poisoned'][fm['night']] == s}[key]()
    return value == fm[key]


def atom(rng, players, nights):
    s = rng.choice(players)
    kinds = ['demon', 'demon', 'character', 'not_character', 'alignment', 'alignment', 'drunk', 'sober', 'in_play']
    kind = rng.choice(kinds + (['poisoned', 'poisoned'] if nights else []))
    if kind == 'in_play':
        a = {'in_play': rng.choice(ALL)}
        if rng.random() < 0.5:
            a['value'] = rng.random() < 0.5
        return a
    if kind in ('character', 'not_character'):
        return {'seat': s, kind: rng.choice(ALL)}
    if kind == 'alignment':
        return {'seat': s, 'alignment': rng.choice(['good', 'evil'])}
    if kind == 'poisoned':
        return {'seat': s, 'poisoned': rng.random() < 0.7, 'night': rng.randint(1, nights)}
    return {'seat': s, kind: rng.random() < 0.7}


def rand_formula(rng, players, nights, depth=3):
    if depth == 0 or rng.random() < 0.3:
        return atom(rng, players, nights)
    sub = lambda: rand_formula(rng, players, nights, depth - 1)  # noqa: E731
    op = rng.choice(['and', 'or', 'not', 'implies', 'iff', 'if', 'count'])
    if op in ('and', 'or'):
        return {op: [sub() for _ in range(rng.randint(1, 3))]}
    if op == 'not':
        return {'not': sub()}
    if op in ('implies', 'iff'):
        return {op: [sub(), sub()]}
    if op == 'if':
        return {'if': sub(), 'then': sub()}
    items = [sub() for _ in range(rng.randint(1, 4))]
    return {rng.choice(F.COUNTS): rng.randint(0, len(items) + 1), 'of': items}


# ---- the switches, rebuilt independently of stories.switches --------------------------------------------------------
def order_key(k):
    return (k[1], ST.KINDS.index(k[0]), k[2:])


def switches(tr, h=None):
    """{key: literal}: the conditions of the escape registry (the 'misreg' key split by character), a Drunk's honest
    claim of a Townsfolk joined to that player's Drunk condition, and one bluff switch per active claim of a player the
    what-ifs `h` do not name, all as permanent gates on the tracker's solver (stories.py uses the query's guarded gates
    instead)."""
    r, f = tr.correct, tr.correct.f
    out, extra = {}, {}
    for c in tr.claims:
        if c['active'] and c.get('character') in TOWNSFOLK:
            s = r.ix[c['seat']]
            extra.setdefault(s, []).append(f.AND(f.AND(r.trust_var(c['seat']), r.claim_lits[c['id']]), r.S[s]['Drunk']))
    for key, lits in r.escapes.items():
        x = f.OR(*lits)
        if key[0] == 'drunk' and key[1] in extra:
            x = f.OR(x, *extra.pop(key[1]))
        if x is False:
            continue
        if key[0] == 'misreg':
            for c in ('Spy', 'Recluse'):
                y = f.AND(x, r.S[key[1]][c])
                if y is not False:
                    out[(c.lower(), key[1])] = y
        else:
            out[key] = x
    for s, xs in extra.items():
        out[('drunk', s)] = f.OR(*xs)
    named = set(tr._player_lits(r, tr.honesty(h)))
    for c in tr.claims:
        if c['active'] and c['seat'] not in named:
            out[('bluff', r.ix[c['seat']], c['id'])] = f.AND(neg(r.E[r.ix[c['seat']]]),
                                                            neg(f.AND(r.trust_var(c['seat']), r.claim_lits[c['id']])))
    return out


def plain(tr, key, sw):
    """The world fact a switch implies, as a variable of the rules: the starting character, the Poisoner's target on
    that night (before any clearing), the red herring; a bluff is its own plain reading (good, and not binding)."""
    r, kind, s = tr.correct, key[0], key[1]
    if kind == 'poison':
        return r.nights[key[2]]['P'][s]
    if kind == 'herring':
        return r.RH[s]
    if kind == 'bluff':
        return sw[key]
    return r.S[s][{'drunk': 'Drunk', 'spy': 'Spy', 'recluse': 'Recluse'}[kind]]


class Judge:
    """Solver calls for checking one answer: base assumptions (claims, what-ifs), the formula built with formula's gate
    encoding (checked against demon_candidates and certain_facts in test_solver_formula), and the switches from
    `switches`."""

    def __init__(self, tr, fm, h):
        r = tr.correct
        self.tr, self.r, self.f, self.sw = tr, r, r.f, switches(tr, h)
        self.base = tr._base(r, tr.honesty(h))
        self.g = F._Gates(self.f)
        self.root = self.g.build(F._resolve(F.parse(fm, tr.players, r.night), r)) if fm is not None else True
        self.calls = 0

    def target(self, side):
        return {'holds': self.root, 'fails': neg(self.root), None: True}[side]

    def sat(self, lits=(), clauses=(), side=None):
        a = self.f.new_act()
        for cl in clauses:
            self.f.add([-a] + list(cl))
        self.calls += 1
        ok = self.f.solve(self.base + [self.g.act, a, self.target(side)] + list(lits))
        self.f.retire(a)
        return ok

    def known_evil(self):
        """Players evil in every world of the question (not repeated in a forced line)."""
        return {p for s, p in enumerate(self.tr.players) if not self.sat([neg(self.r.E[s])])}

    def close(self):
        self.g.close()


def check_line(test, J, side, exact, line, known, msg):
    """The forced line of one story (or summary): exact for the alignment atoms and the Demon now, the players evil in
    every world of the question left out, the team pointer right."""
    r = J.r
    test.assertIsNotNone(line, msg)
    forced_evil = set()
    for s, p in enumerate(J.tr.players):
        forced = not J.sat(exact + [neg(r.E[s])], side=side)
        if forced:
            forced_evil.add(p)
        test.assertEqual(p in line['evil'], forced and p not in known, (msg, p, 'evil'))
    demons = [p for s, p in enumerate(J.tr.players) if s in r.alive and not isinstance(r.demon_now(s), bool)
              and not J.sat(exact + [neg(r.demon_now(s))], side=side)]
    known_demon = [p for s, p in enumerate(J.tr.players) if s in r.alive and not isinstance(r.demon_now(s), bool)
                   and not J.sat([neg(r.demon_now(s))])]
    test.assertEqual(line['demon'], next((p for p in demons if p not in known_demon), None), (msg, 'demon'))
    test.assertEqual(line['team_complete'], len(forced_evil) >= 1 + SETUPS[r.n][2], (msg, 'team'))
    test.assertEqual(line['some_evil'], bool(forced_evil), (msg, 'some evil'))


def check_family(test, J, data, forced, side, msg, limit=None):
    """The properties of one family's data (a side's, or with side None every world's). Returns whether it was listed.

    1. possible: each listed story, with every other switch off, admits a world on that side (its plain conditions too);
    2. minimal: dropping any switch of a story, with every other switch off, admits no world on that side;
    3. complete: that side together with 'no listed story holds entirely' has no world. With 1 and 2 this makes the list
       exactly the set of minimal stories;
    4. no ranking: the stories in the neutral order (switches by seat, kind, night or claim; stories by those lists),
       none cut by size; more than the limit, or an incomplete search, is never a partial list but a summary whose
       shared switches and forced facts are exact;
    5. the forced line of each story is exact (check_line)."""
    limit = ST.STORY_LIMIT if limit is None else limit
    sw = J.sw
    on = [sw[k] for k in forced]
    free = [k for k in sw if k not in forced]
    known = J.known_evil()
    if not data['listed']:
        test.assertTrue(data['count'] > limit or not data['complete'], msg)
        if data['bound'] == 'cap':
            test.assertEqual(data['count'], ST.STORY_CAP + 1, msg)
        if data.get('common') is not None:  # the switches in every story = on in every world of the side (exact)
            for k in free:
                test.assertEqual(k in data['common'], not J.sat(on + [neg(sw[k])], side=side), (msg, k))
        if data.get('forced') is not None:
            check_line(test, J, side, on, data['forced'], known, msg)
        return False
    stories = [tuple(s['keys']) for s in data['stories']]
    test.assertTrue(data['complete'], msg)
    test.assertLessEqual(len(stories), limit, msg)
    test.assertEqual(len(set(map(frozenset, stories))), len(stories), msg)
    test.assertEqual(stories, sorted(stories, key=lambda s: [order_key(k) for k in s]), msg)      # neutral order
    if () in stories:
        test.assertEqual(stories, [()], msg)                                                     # alone when present
    for s, item in zip(stories, data['stories']):
        test.assertEqual(list(s), sorted(s, key=order_key), msg)
        for s2 in stories:
            test.assertFalse(s != s2 and set(s) <= set(s2), msg)                                  # an antichain
        test.assertFalse(set(s) & set(forced), msg)
        exact = on + [sw[k] for k in s] + [neg(sw[k]) for k in free if k not in s]
        # (1) possible: exactly these switches (and the forced ones) on, every other off, and the side holds
        test.assertTrue(J.sat(exact, side=side), (msg, s))
        test.assertTrue(J.sat([plain(J.tr, k, sw) for k in s], side=side), (msg, s))
        # (2) minimal: without any one of them (every other switch off), the side cannot hold
        for x in s:
            test.assertFalse(J.sat(on + [neg(sw[k]) for k in free if k not in s or k == x], side=side), (msg, s, x))
            test.assertFalse(J.sat(on + [neg(plain(J.tr, k, sw)) for k in free if k not in s or k == x], side=side))
        # (5) the forced line, exact
        check_line(test, J, side, exact, item['line'], known, (msg, s))
    # (3) complete: no world on this side avoids every listed story (as switches, and as plain world facts)
    test.assertFalse(J.sat(on, clauses=[[neg(sw[k]) for k in s] for s in stories], side=side), msg)
    test.assertFalse(J.sat(clauses=[[neg(plain(J.tr, k, sw)) for k in s] for s in stories], side=side), msg)
    return True


# ---- the evil teams of a row, found by direct solver queries (not through the answers' own team enumeration) ---------
def groups(box):
    """{(Demon, frozenset of evil players): state} of a box of teams ({state: {"X (Demon) with": [partners]}})."""
    out = {}
    for state, group in (box or {}).items():
        if isinstance(group, dict):
            for key, partners in group.items():
                if key.endswith(ST.DEMON_WITH):
                    d = key[:-len(ST.DEMON_WITH)]
                    for p in partners:
                        out[(d, frozenset([d] + re.split(r', | and ', p)))] = state
    return out


def row_teams(t, h, extra_hyps, condition=None):
    """{team: 'none' | 'switch'} of the worlds of tracker `t` with what-ifs `h` where the hypotheses `extra_hyps` (list
    of (hyp, value)) hold: every candidate team (a living Demon and the right number of other evil players) tried as a
    solver query; its state from a query with every switch off (stories.switches). Not through the answers' own team
    enumeration."""
    r = t.correct
    f = r.f
    size = 1 + SETUPS[r.n][2]
    g = F._Gates(f)
    out = {}
    try:
        base = t._base(r, t.honesty(h)) + [g.act]
        for hyp, v in extra_hyps:
            x = r.hypothesis(hyp)
            base.append(x if v else neg(x))
        if condition is not None:
            base.append(g.build(F._resolve(F.parse(condition, t.players, r.night), r)))
        off = [neg(x) for _, x in ST.switches(t, g, t.honesty(h))]
        for d in sorted(r.alive):
            for rest in itertools.combinations([s for s in range(r.n) if s != d], size - 1):
                evil = {d, *rest}
                cube = [r.E[s] if s in evil else neg(r.E[s]) for s in range(r.n)] + [r.D[r.e][d]]
                if f.solve(base + cube):
                    out[(t.players[d], frozenset(t.players[s] for s in evil))] = \
                        'none' if f.solve(base + cube + off) else 'switch'
    finally:
        g.close()
    return out


def known_evil(t, h):
    """The players evil in every world of the question (forced lines leave them out), by our own queries."""
    r = t.correct
    base = t._base(r, t.honesty(h))
    return {t.players[s] for s in range(r.n) if not r.f.solve(base + [neg(r.E[s])])}


def named_in_row(row_true, stories, players, known=()):
    """The teams a which row spells out by its atoms or its listed stories or summary (complete forced lines, with
    `known`, the players evil in every world of the question, put back)."""
    out = []
    evil = {m[1] for x in row_true for m in [re.fullmatch(r'(\S+) is (evil|the Demon)', x)] if m}
    demon = next((m[1] for x in row_true for m in [re.fullmatch(r'(\S+) is the Demon', x)] if m), None)
    out.append((evil, demon, None))
    lines = stories if isinstance(stories, list) else [stories.get('forced_in_all', '')] if isinstance(stories, dict) \
        else []
    for s in lines:
        forced = s.partition(': ')[2] if isinstance(stories, list) else s
        if 'evil team is open' in forced or 'not computed' in forced:
            continue
        out.append((set(re.findall(r'(\S+) is evil', forced)) | set(known),
                    (re.findall(r'(\S+) is the Demon now', forced) or [None])[0],
                    'no switch' if isinstance(stories, list) and s.startswith(ST.NO_SWITCH) else None))
    return out


def team(demon, *others):
    return (demon, frozenset((demon,) + others))
