"""What each side of a question rests on, as stories.

A switch is one source of unreliable information in the seat's encoding: a condition where it mattered (a player is the
Drunk, was poisoned on night n, is the Spy or the Recluse and misregistered where a result could not have been shown
otherwise, is the Fortune Teller's red herring where a "yes" needed it), or a good player's bluff in one claim (the
player is good and the claim is not an honest report). An evil player's lie is
no switch: the tracker puts no constraint on an evil player's claims, so they carry no weight in a world where that
player is evil.

A story of a side of a question (the formula holding, or failing; or every world) is a subset-minimal set of switches
under which that side can hold: some world on that side has exactly those switches on (and every other off), and no
world on that side has only a proper part of them on. That is logic, not a ranking: every story is listed (or, when
there are more than STORY_LIMIT, counted), in a fixed neutral order (the switches of a story in seat order, then kind,
then night or claim; the stories by those lists), and none is called stronger, likelier or better than another. The
story with no switch at all ("with no bluff, drunkenness, poisoning, misregistration or red herring") is the only story
of a side that holds with every switch off, because every other set contains it.

For each story listed, `forced_line` says what is true in every world of that side under that story (the side holds
and no switch outside the story is on): which players must be evil (players evil in every world of the question are not
repeated), and so whose claims on file carry no weight there, and the Demon now if it is forced. That is how an evil
player's dishonesty shows: as a consequence of a story, never as a switch.

Search: find a world on the side, shrink its switches to a minimal set (turning them off one at a time), block every
superset of the set found, repeat until no world is left (the list is complete) or a bound is hit: at most STORY_CAP
stories counted per side, and one Budget of solver calls and seconds per answer. A list that is not complete, or longer
than STORY_LIMIT, is never shown in part: the answer gives the count (or "more than N", or "at least N" when the budget
stopped the search), the switches that occur in at least one story of that side ("in_some_story": what the side's
stories can involve, never how often), the switches in every story of that side, and what is forced in every
world of that side. The switches in some story are exact: the union of a complete list, or, past STORY_CAP, completed by
`occurring` (solver queries, at most OCCUR_CALLS); when that or the answer's budget runs out first, the text says that
the list covers only the stories found.

Evil teams: a row of an answer (a which combination, a side of a formula, an outcome) keeps its state as long as one
of its worlds does, and its minimal stories name only the evil teams of the worlds with exactly those switches on; a
team that needs more switches, or a team of a summarised row, would be named nowhere. So `Diagnosis.teams` lists every
evil team of a row's worlds (the Demon, the living one, or where the game ended with its death the one who was the
Demon then, and the other evil players, dead ones included) with its own state; `named_teams` says which of them the
row itself spells out with that state (its true atoms, a listed story's forced line, a summary's forced line), and the
answer names the others (`other_teams_text`).

A story with a Drunk or a poisoning says whether that player's reports are true in all, some or none of its worlds
(plainly read: what a sober holder with no misregistration would be shown), `Diagnosis.reports`. A comparison's states
can be relative to what every world needs (`Diagnosis.relative_state`, 'least').
"""
from __future__ import annotations

import time

from ..characters import MINIONS, OUTSIDERS, SETUPS, TOWNSFOLK
from .cnf import neg

NO_SWITCH = 'with no bluff, drunkenness, poisoning, misregistration or red herring'
STORY_LIMIT = 8        # stories listed per side at most (in a recorded game's 72 questions, 3 of 140 sides had more)
STORY_CAP = 32         # stories counted per side at most ("more than 32" beyond; that game's maximum was 21)
BUDGET_CALLS = 6000    # solver calls for one answer's explanation at most
BUDGET_SECONDS = 6.0   # ... and seconds
KINDS = ('drunk', 'poison', 'spy', 'recluse', 'herring', 'bluff')  # the order of switches inside a story, per seat
OCCUR_CALLS = 2000     # solver calls at most to complete "in_some_story" for a side past STORY_CAP (and at most half
                       # of what is left of the answer's Budget): 0.3 s at 15 players, where 1,678 were needed
NARROW = ('in_some_story names each switch that occurs in at least one of these stories, which is what they can '
          'involve, not how often or how likely; to see the stories, narrow the question with a what-if, a hypothesis in '
          'the if part, or a condition, and ask again')
PARTIAL = 'covers only the stories found (the search stopped before finding them all), so others may involve more'
# Every shortened family says itself that it is shortened, why, and whether its side (or combination) is possible
# with no switch or only with one. That state is computed apart from
# the stories (Diagnosis.state: one or two solver calls, outside the answer's budget), so it is exact even when the
# stories were not all found, and the mark is never dropped, however long the answer.
STATE_TEXT = {'none': 'possible with no switch', 'switch': 'possible only with a switch', 'impossible': 'impossible',
              'least': 'possible with no switch beyond in_every_world'}  # 'least': comparisons only
SHORT_WHY = {'count': 'more than {limit} stories',
             'bound': 'the search stopped at the tool\'s bound',
             'length': 'to keep the answer short',
             'dropped': 'stories left out to keep the answer short',
             'rows': 'stories not searched: more than {limit} combinations'}  # every combination is still named
TRIMMED = ', in_some_story left out too'
TEAM_CAP = 60          # evil teams counted per row at most (a good seat at 7 players can face at most 30)


def short_mark(why, state, limit=None, trimmed=False):
    """The "shortened" mark of a family: why it is shortened ('count', 'bound', 'length', 'dropped' or 'rows'),
    and its state ('none', 'switch'): 'more than 3 stories; possible only with a switch'."""
    limit = STORY_LIMIT if limit is None else limit  # read at call time (tests patch the module value)
    return SHORT_WHY[why].format(limit=limit) + (TRIMMED if trimmed else '') + '; ' + STATE_TEXT[state]


class Budget:
    """Solver calls and seconds one answer may spend on its explanation (stories, forced lines, combinations)."""

    def __init__(self, calls=None, seconds=None):
        self.calls = BUDGET_CALLS if calls is None else calls  # read at call time (tests patch the module values)
        self.seconds = BUDGET_SECONDS if seconds is None else seconds
        self.deadline = time.perf_counter() + self.seconds
        self.used = 0
        self.hit = False

    def spend(self, n=1):
        """Whether n more solver calls are allowed (after the bound is hit, never again)."""
        if not self.hit and (self.used + n > self.calls or time.perf_counter() > self.deadline):
            self.hit = True
        if not self.hit:
            self.used += n
        return not self.hit

    def text(self):
        return f'{self.calls} solver calls or {self.seconds:g} seconds'


# ---- the switches ----------------------------------------------------------------------------------------------------
def conditions(tracker, g):
    """The fixed vocabulary of conditions, as [(key, literal)] in display order (seat, kind, night). A condition's
    literal is true in a world exactly when that source of unreliable information was used somewhere in the seat's
    encoding: the escapes the rules register (`Rules._escape`), one condition per registered key:

        ('drunk', s)       s is the Drunk, where it mattered (their own or a claimed result, a Drunk who thinks they
                           are the Monk, Soldier, Mayor, Slayer or Virgin, a Drunk nominating the Virgin)
        ('poison', s, n)   s was the Poisoner's target on night n, where it mattered (that night's result, the night's
                           ability: Imp, Monk, Soldier, Mayor; the day's: Slayer, Virgin, Saint, Scarlet Woman, the Mayor
                           at the final three)
        ('spy', s)         s is the Spy and registered as good, a Townsfolk or an Outsider where a result could not
                           have been shown with s registering as the Spy, or the Virgin's ability fired on s's
                           nomination
        ('recluse', s)     s is the Recluse and registered as evil, a Minion or the Imp where a result could not have
                           been shown with s registering as the Recluse, or a Slayer's shot killed s
        ('herring', s)     s is the Fortune Teller's red herring and a "yes" result named s that could not have been
                           shown without it, the other player being no Imp

    The registry's 'misreg' key is split into 'spy' and 'recluse' (s cannot be both, and spy_flex / recluse_flex imply
    the character, so the two literals together are exactly the registered one). The literals are built with the
    query's guarded gates `g`, so nothing permanent is added."""
    r = tracker.correct
    out = []
    for key, lits in r.escapes.items():
        x = g.OR(lits)
        if x is False:
            continue
        if key[0] == 'misreg':
            for c in ('Spy', 'Recluse'):
                y = g.AND([x, r.S[key[1]][c]])
                if y is not False:
                    out.append(((c.lower(), key[1]), y))
        else:
            out.append((key, x))
    out.sort(key=lambda kx: (kx[0][1], KINDS.index(kx[0][0]), kx[0][2:]))
    return out


def switches(tracker, g, h):
    """The switches of a query, [(key, literal)] in display order (seat, kind, then night or claim): the conditions
    (`conditions`), and one bluff switch ('bluff', seat, claim id) per active claim of a player the honesty what-ifs `h`
    do not name: 'the player is good and this claim is not an honest report' (tracker.bluff_lit, with the query's
    guarded gates). An evil player's lie is expected and is no switch."""
    r = tracker.correct
    out = conditions(tracker, g)
    # a Drunk's honest claim of the Townsfolk they believe they are is a wrong result too (the registry has no escape
    # for a character claim): it joins that player's Drunk condition
    drunk = {}
    for c in tracker.claims:
        if c['active'] and c.get('character') in TOWNSFOLK:
            s = r.ix[c['seat']]
            drunk.setdefault(s, []).append(g.AND([tracker.guard(r, c), r.S[s]['Drunk']]))
    for i, (key, x) in enumerate(out):
        if key[0] == 'drunk' and key[1] in drunk:
            out[i] = (key, g.OR([x] + drunk.pop(key[1])))
    out += [(('drunk', s), g.OR(xs)) for s, xs in drunk.items()]
    named = set(tracker._player_lits(r, h))
    for c in tracker.claims:
        if c['active'] and c['seat'] not in named:
            out.append((('bluff', r.ix[c['seat']], c['id']), tracker.bluff_lit(r, c, g)))
    out.sort(key=lambda kx: (kx[0][1], KINDS.index(kx[0][0]), kx[0][2:]))
    return out


def condition_text(tracker, key):
    name, kind = tracker.players[key[1]], key[0]
    if kind == 'poison':
        return f'{name} was poisoned on night {key[2]}'
    if kind == 'bluff':
        return tracker.bluff_text(next(c for c in tracker.claims if c['id'] == key[2]))
    return f'{name} is the ' + {'drunk': 'Drunk', 'spy': 'Spy', 'recluse': 'Recluse', 'herring': 'red herring'}[kind]


def switches_text(tracker, keys, reports=None):
    """Switches in words, joined by 'and': a seat's poisoned nights joined ('Alex was poisoned on nights 1 and 2') and
    a seat's bluffs joined ('Blair, good, bluffed in #1 and #2 (Librarian)'); each still counts as one switch.
    `reports` (a story's 'reports', Diagnosis.story_reports) adds after a Drunk or a poisoning whether that
    player's reports are true in all, some or none of the story's worlds ('Casey is the Drunk (#3 Librarian result true
    in all its worlds)')."""
    parts, i = [], 0
    keys = list(keys)
    while i < len(keys):
        k = keys[i]
        j = i + 1
        while k[0] in ('poison', 'bluff') and j < len(keys) and keys[j][:2] == k[:2]:
            j += 1
        if j - i > 1 and k[0] == 'poison':
            ns = [str(x[2]) for x in keys[i:j]]
            parts.append(f'{tracker.players[k[1]]} was poisoned on nights {", ".join(ns[:-1])} and {ns[-1]}')
        elif j - i > 1:
            cs = [next(c for c in tracker.claims if c['id'] == x[2]) for x in keys[i:j]]
            whats = list(dict.fromkeys(tracker.bluff_text(c).rsplit(' (', 1)[1][:-1] for c in cs))
            parts.append(f'{tracker.players[k[1]]}, good, bluffed in {" and ".join(tracker.claim_name(c) for c in cs)} '
                         f'({", ".join(whats)})')
        else:
            parts.append(condition_text(tracker, k))
        if reports:
            items = [x for key in keys[i:j] for x in reports.get(tuple(key), ())]
            if items:
                parts[-1] += ' (' + reports_text(items) + ')'
        i = j
    return ' and '.join(parts)


REPORT_WORDS = {'all': 'all its worlds', 'some': 'some of its worlds', 'none': 'none of its worlds'}


def reports_text(items):
    """'#7 Empath result true in all its worlds; #8 Empath result true in none of its worlds': the reports grouped by
    whether they are true in all, some or none of a story's worlds, a player's own results of one role joined
    ('your night 1 and 2 Empath results', '#7 and #8 Empath results')."""
    import re
    groups = {}
    for name, q in items:
        groups.setdefault(q, [])
        if name not in groups[q]:
            groups[q].append(name)
    out = []
    for q, names in groups.items():
        joined, rest = [], list(names)
        while rest:
            m = re.fullmatch(r'(your night |#)(\S+) (.+) result', rest[0])
            if not m:
                joined.append(rest.pop(0))
                continue
            same = [x for x in rest if re.fullmatch(re.escape(m[1]) + r'(\S+) ' + re.escape(m[3]) + ' result', x)]
            ids = [re.fullmatch(re.escape(m[1]) + r'(\S+) ' + re.escape(m[3]) + ' result', x)[1] for x in same]
            rest = [x for x in rest if x not in same]
            sep = ' and ' if m[1] == 'your night ' else ' and #'
            label = (', ' + ('' if m[1] == 'your night ' else '#')).join(ids[:-1]) + sep + ids[-1] if len(ids) > 1 \
                else ids[0]
            joined.append(f'{m[1]}{label} {m[3]} result' + ('s' if len(ids) > 1 else ''))
        out.append(f'{_names(joined)} true in {REPORT_WORDS[q]}')
    return '; '.join(out)


# ---- solver searches -------------------------------------------------------------------------------------------------
def forced_in_all(f, assume, lits, budget=None):
    """The indexes of `lits` true in every model of `assume` (exactly; None if the budget ran out first): the candidates
    start as those true in one model, and each candidate shown false in some model is dropped together with every other
    candidate false in that model, so the number of solver calls is at most one more than the candidates."""
    if budget is not None and not budget.spend():
        return None
    if not f.solve(assume):
        return list(range(len(lits)))  # no model at all: vacuously true everywhere (callers never ask this)
    cand, forced = [i for i, x in enumerate(lits) if f.true(x)], []
    while cand:
        i = cand.pop()
        if budget is not None and not budget.spend():
            return None
        if f.solve(assume + [neg(lits[i])]):
            m = f.model
            cand = [j for j in cand if f.true(lits[j], m)]
        else:
            forced.append(i)
    return sorted(forced)


class Family:
    """The stories of one side: `stories` (tuples of switch indexes, sorted: the neutral order), `models` (story -> a
    model with exactly those switches on), `complete` (every story was found), `bound` (None, or why the search stopped
    early: 'cap' when more than STORY_CAP exist, 'budget' when the answer's budget ran out)."""

    def __init__(self, stories, models, complete, bound):
        self.stories, self.models, self.complete, self.bound = sorted(stories), models, complete, bound

    def listed(self, limit=None):
        return self.complete and len(self.stories) <= (STORY_LIMIT if limit is None else limit)

    def first_model(self):
        return self.models[self.stories[0]] if self.stories else None


def search(f, assume, lits, budget, cap=None):
    """Every subset-minimal set of `lits` that can be on together with `assume` while every other literal of `lits` is
    off (a minimal correction set), by find and shrink: a world is found, its switches are turned off one at a time as
    long as the side still holds, the minimal set left is recorded and every superset of it blocked. A set shrunk this
    way is minimal even with the blocking clauses in force (a world with fewer of its switches contains no blocked set,
    since the set itself contains none). Stops when no world is left (complete), after cap + 1 stories ('cap'), or when
    the budget runs out ('budget': a set whose shrink was interrupted is dropped, so every story kept is minimal)."""
    cap = STORY_CAP if cap is None else cap
    off = [neg(x) for x in lits]
    if not budget.spend():
        return Family([], {}, False, 'budget')
    if f.solve(assume + off):
        return Family([()], {(): f.model}, True, None)
    blk = f.new_act()
    stories, models, complete, bound = [], {}, False, None
    try:
        while True:
            if len(stories) > cap:
                bound = 'cap'
                break
            if not budget.spend():
                bound = 'budget'
                break
            if not f.solve(assume + [blk]):
                complete = True
                break
            model = f.model
            cand = [i for i, x in enumerate(lits) if f.true(x, model)]
            for i in list(cand):
                if i not in cand:
                    continue
                if not budget.spend():
                    bound = 'budget'
                    break
                keep = set(cand) - {i}
                if f.solve(assume + [blk] + [off[j] for j in range(len(lits)) if j not in keep]):
                    model = f.model
                    cand = [j for j in cand if j in keep and f.true(lits[j], model)]
            if bound:
                break
            stories.append(tuple(cand))
            models[tuple(cand)] = model
            f.add([-blk] + [off[j] for j in cand])
    finally:
        f.retire(blk)
    return Family(stories, models, complete, bound)


def occurring(f, assume, lits, found, budget, limit=None):
    """(indexes, complete): the indexes of `lits` that occur in at least one subset-minimal set (story) of the worlds
    of `assume`, given `found`, some of those stories already known (each a tuple of indexes). Exact when `complete`.

    Switch i occurs in some minimal story iff some world with i on avoids every superset of the known stories that lack
    i and leads to a minimal story containing i. For each i not yet in a known story: block every superset of the known
    stories (none contains i); find a world with i on (none: i occurs in no story, because the world with exactly a
    minimal story M containing i on contains no known story, which would be a proper part of M); shrink its other
    switches with i kept on; then try i off: if no world fits, the set is a minimal story with i; else the shrink goes
    on to a new minimal story without i, which is blocked in turn. Each round finds a new story, so it ends; at most
    `limit` (OCCUR_CALLS) solver calls, each also charged to `budget`; when either runs out, complete is False and the
    indexes are those of the stories found."""
    limit = OCCUR_CALLS if limit is None else limit
    occ = {i for s in found for i in s}
    off = [neg(x) for x in lits]
    used = 0

    def spend():
        nonlocal used
        used += 1
        return used <= limit and budget.spend()

    blk = f.new_act()
    try:
        for s in found:
            f.add([-blk] + [off[j] for j in s])
        for i in range(len(lits)):
            while i not in occ:
                if not spend():
                    return sorted(occ), False
                if not f.solve(assume + [blk, lits[i]]):
                    break  # i occurs in no minimal story
                model = f.model
                cand = [j for j, x in enumerate(lits) if f.true(x, model)]
                for j in [j for j in cand if j != i] + [i]:  # shrink the others with i on, then try i off
                    if j not in cand:
                        continue
                    if not spend():
                        return sorted(occ), False
                    keep = set(cand) - {j}
                    if f.solve(assume + [blk] + ([] if j == i else [lits[i]])
                               + [off[k] for k in range(len(lits)) if k not in keep]):
                        model = f.model
                        cand = [k for k in cand if k in keep and f.true(lits[k], model)]
                        if j == i:  # i could go: shrink what is left to a minimal story without i
                            for k in list(cand):
                                if k not in cand:
                                    continue
                                if not spend():
                                    return sorted(occ), False
                                rest = set(cand) - {k}
                                if f.solve(assume + [blk] + [off[m] for m in range(len(lits)) if m not in rest]):
                                    cand = [m for m in cand if m in rest and f.true(lits[m], f.model)]
                occ.update(cand)
                f.add([-blk] + [off[j] for j in cand])
    finally:
        f.retire(blk)
    return sorted(occ), True


# ---- the diagnosis of one query --------------------------------------------------------------------------------------
class Diagnosis:
    """The switches of one query (conditions and bluffs) with its base assumptions `assume` (the facts, the what-ifs, the
    query's activation literal), and its stories:

        forced      switches on in every world (listed once, as in_every_world's 'always', and assumed on for the rest);
        facts_ok    some world has every other switch off;
        family(x)   the stories of the worlds where the literals x hold (x = [] for every world; [t] for a side);
        line(x, s)  what is forced in every world of x under story s;
        summary(x)  for a family too long to list: the switches in every story, and what is forced in every world of x.

    Every solver call is charged to `budget`."""

    def __init__(self, tracker, g, assume, h, budget):
        self.tracker, self.g, self.budget = tracker, g, budget
        r = self.r = tracker.correct
        f = self.f = r.f
        sw = switches(tracker, g, h)
        keys, lits = [k for k, _ in sw], [x for _, x in sw]
        self.base_assume, self.all_off = list(assume), [neg(x) for x in lits]  # for state(): every switch, forced too
        self.sw_all = list(sw)  # every switch with its literal (relative_state)
        self._team_lits, self._teams, self._reports = None, {}, None
        self.forced = []
        if lits and not f.solve(assume + [neg(x) for x in lits]):
            forced = forced_in_all(f, assume, lits) or []
            if forced:
                self.forced = [keys[i] for i in forced]
                assume = assume + [lits[i] for i in forced]  # true in every world: assuming them changes no answer
                keys = [k for i, k in enumerate(keys) if i not in forced]
                lits = [x for i, x in enumerate(lits) if i not in forced]
        self.assume, self.keys, self.lits = assume, keys, lits
        self.off = [neg(x) for x in lits]
        self.facts_ok = f.solve(assume + self.off)
        # the facts a forced line reports: each player evil; each living player the Demon now
        self.atoms = [(('evil', s), r.E[s]) for s in range(r.n)]
        self.atoms += [(('demon', s), r.demon_now(s)) for s in sorted(r.alive)]
        self.atoms = [(k, x) for k, x in self.atoms if not isinstance(x, bool)]
        self.team = 1 + SETUPS[r.n][2]
        self._known, self._families = False, {}

    def state(self, extra=()):
        """The state of the worlds where the literals `extra` hold (a side, or a which combination), computed apart from
        the stories and outside the budget: 'impossible' (no world), 'none' (some world has every switch
        off, those of in_every_world too) or 'switch' (every world has some switch on)."""
        a = self.base_assume + list(extra)
        if not self.f.solve(a):
            return 'impossible'
        return 'none' if self.f.solve(a + self.all_off) else 'switch'

    def known(self):
        """The atoms true in every world of the question (not repeated in a forced line), or None (budget)."""
        if self._known is False:
            fz = forced_in_all(self.f, self.assume, [x for _, x in self.atoms], self.budget)
            self._known = None if fz is None else {self.atoms[i][0] for i in fz}
        return self._known

    def family(self, extra=()):
        key = tuple(extra)
        if key not in self._families:
            self._families[key] = search(self.f, self.assume + list(extra), self.lits, self.budget)
        return self._families[key]

    def every(self):
        """None when some world has every switch (but the forced ones) off; else the stories of every world."""
        return None if self.facts_ok else self.family(())

    def _with_story(self, extra, story):
        inside = set(story)
        return self.assume + list(extra) + [x if i in inside else neg(x) for i, x in enumerate(self.lits)]

    def _facts(self, assume):
        """What is forced under `assume`, as {'evil': [names], 'demon': name or None, 'team_complete': bool}, the facts
        true in every world of the question left out; None when the budget ran out."""
        known = self.known()
        fz = forced_in_all(self.f, assume, [x for _, x in self.atoms], self.budget)
        if fz is None or known is None:
            return None
        keys = {self.atoms[i][0] for i in fz}
        evil = [s for s in range(self.r.n) if ('evil', s) in keys]
        demon = next((s for s in range(self.r.n) if ('demon', s) in keys), None)
        names = self.tracker.players
        return {'evil': [names[s] for s in evil if ('evil', s) not in known],
                'demon': names[demon] if demon is not None and ('demon', demon) not in known else None,
                'team_complete': len(evil) >= self.team, 'some_evil': bool(evil)}

    def line(self, extra, story):
        """What is forced in every world of `extra` under `story` (the side holds, exactly the story's switches on)."""
        return self._facts(self._with_story(extra, story))

    def summary(self, extra=()):
        """For a family too long to list: the switches on in every world of `extra` (so in every story of it), and what
        is forced in every world of it. None for a part the budget did not allow."""
        a = self.assume + list(extra)
        common = forced_in_all(self.f, a, self.lits, self.budget)
        return {'common': None if common is None else [self.keys[i] for i in common], 'forced': self._facts(a)}

    def occurs(self, extra, fam):
        """(keys, complete): the switches in at least one story of the family `fam` of `extra`: the union of its
        stories when the list is complete; past STORY_CAP completed by `occurring`; after the budget stopped the
        search, only those of the stories found (complete False). `occurring` gets at most OCCUR_CALLS solver calls
        and at most half of the calls left in the answer's budget."""
        idx, complete = sorted({i for s in fam.stories for i in s}), fam.complete
        if fam.bound == 'cap':  # never more than half of the budget left, so the rest of the answer is not starved
            room = min(OCCUR_CALLS, max(0, (self.budget.calls - self.budget.used) // 2))
            idx, complete = occurring(self.f, self.assume + list(extra), self.lits, fam.stories, self.budget, room)
        return [self.keys[i] for i in idx], complete

    def data(self, extra=(), limit=None, teams=None):
        """A family as plain data for the answer: {'count', 'complete', 'bound', 'listed', 'stories': [{'keys', 'line'}]
        when it is complete and has at most `limit` stories, else 'occurs' and 'occurs_complete' (the switches in some
        story, `occurs`), 'common' and 'forced' (summary)}. Each story also has 'abs' (its forced line with
        the facts of every world put back, `absolute`) and 'reports' (`reports`), and with `teams` (the row's teams,
        `teams`) the teams its forced line names ('teams'); a summary has 'forced_abs'."""
        fam = self.family(extra)
        out = {'count': len(fam.stories), 'complete': fam.complete, 'bound': fam.bound, 'listed': fam.listed(limit)}
        if out['listed']:
            out['stories'] = []
            for s in fam.stories:
                line = self.line(extra, s)
                st = {'keys': [self.keys[i] for i in s], 'line': line, 'abs': self.absolute(line),
                      'reports': self.story_reports(extra, s)}
                if teams is not None:
                    st['teams'] = self.story_teams(extra, s, st['abs'], teams)
                out['stories'].append(st)
        else:
            out.update(self.summary(extra))
            out['occurs'], out['occurs_complete'] = self.occurs(extra, fam)
            out['forced_abs'] = self.absolute(out.get('forced'))
        return out

    # ---- evil teams --------------------------------------------------------------------------------------------------
    def absolute(self, line):
        """A forced line with the facts true in every world of the question put back (lines leave those out): (evil
        seats as a frozenset, the Demon's seat or None, whether that is the whole evil team), or None."""
        known = self.known()
        if line is None or known is None:
            return None
        ix = self.r.ix
        evil = frozenset({ix[p] for p in line['evil']} | {k[1] for k in known if k[0] == 'evil'})
        demon = ix[line['demon']] if line['demon'] else next((k[1] for k in known if k[0] == 'demon'), None)
        return evil, demon, len(evil) >= self.team

    def team_lits(self):
        """([literal 'seat s is evil'], [literal 'seat s is the Demon of the evil team']) per seat: the living Demon
        now; where no Demon lives (the game ended with the Demon's death at the last event, an ending point of
        endings.py) the one who was the Demon before that death (demon_label_lits)."""
        if self._team_lits is None:
            r = self.r
            self._team_lits = ([r.E[s] for s in range(r.n)], demon_label_lits(r, self.g))
        return self._team_lits

    def team_cube(self, team):
        evil, demon = self.team_lits()
        d, es = team
        return [evil[s] if s in es else neg(evil[s]) for s in range(self.r.n)] + [demon[d]]

    def teams(self, extra=(), relative=None):
        """The evil teams of the worlds where the literals `extra` hold: {'teams': {team: state}, 'complete':
        bool}, a team being (the Demon's seat, the evil seats as a sorted tuple), its state 'none' (some world of it has
        every switch off) or 'switch' (or, with `relative`, 'least': relative_state). At most TEAM_CAP are found
        (complete False past it, and then no state is computed). Outside the answer's budget, like the states: teams are
        names, which come first."""
        key = (tuple(extra), None if relative is None else id(relative))
        if key in self._teams:
            return self._teams[key]
        f, n = self.f, self.r.n
        evil, demon = self.team_lits()
        a = self.base_assume + list(extra)
        found, complete = [], False
        blk = f.new_act()
        try:
            while True:
                if len(found) >= TEAM_CAP:
                    complete = not f.solve(a + [blk])
                    break
                if not f.solve(a + [blk]):
                    complete = True
                    break
                m = f.model
                d = next((s for s in range(n) if f.true(demon[s], m)), None)
                es = tuple(s for s in range(n) if f.true(evil[s], m))
                if d is None:  # no Demon in this world (never in the copies the tool asks about): not a team
                    clause = [neg(x) if f.true(x, m) else x for x in evil + demon if not isinstance(x, bool)]
                else:
                    found.append((d, es))
                    clause = [neg(x) for x in self.team_cube((d, es)) if not isinstance(x, bool)]
                if not clause:
                    complete = True
                    break
                f.add([-blk] + clause)
        finally:
            f.retire(blk)
        states = {}
        for t in (found if complete else ()):
            cube = self.team_cube(t)
            states[t] = 'none' if f.solve(a + cube + self.all_off) else (
                self.relative_state(list(extra) + cube, relative, 'switch') if relative else 'switch')
        out = self._teams[key] = {'teams': states, 'complete': complete}
        return out

    def story_teams(self, extra, story, abs_line, teams):
        """The teams of `teams` (a teams() result) that a listed story names: its forced line has the whole evil team
        (and the Demon, if it names one), and the team is possible under that story (one solver call each)."""
        if not abs_line or not abs_line[2]:
            return set()
        evil, demon, _ = abs_line
        out = set()
        for t in teams['teams']:
            if frozenset(t[1]) == evil and (demon is None or t[0] == demon):
                if self.f.solve(self._with_story(extra, story) + self.team_cube(t)):
                    out.add(t)
        return out

    # ---- what every world needs, for a comparison ----------------------------------------------------------------
    def exact(self, keys):
        """The literals 'exactly these switches on' (normalized keys, norm_keys), or None if one of them is no switch of
        this question."""
        names = norm_keys(self.tracker, [k for k, _ in self.sw_all])
        if not set(keys) <= set(names):
            return None
        return [x if k in keys else neg(x) for k, (_, x) in zip(names, self.sw_all)]

    def relative_state(self, extra, minimal, state=None):
        """'least' when the worlds where `extra` holds include one whose switches are exactly one of `minimal` (the
        minimal switch sets of every world of the position compared, normalized), else their state (state())."""
        st = state or self.state(extra)
        if st != 'switch' or not minimal:
            return st
        for m in minimal:
            lits = self.exact(m)
            if lits is not None and self.f.solve(self.base_assume + list(extra) + lits):
                return 'least'
        return st

    def minimal_sets(self):
        """The minimal switch sets of every world (normalized keys), or None when some world needs no switch or their
        list is not complete: the forced switches with each story of every world."""
        if self.state() != 'switch':
            return None
        forced = list(self.forced)
        if self.facts_ok:
            return [frozenset(norm_keys(self.tracker, forced))]
        fam = self.family(())
        if not fam.listed():
            return None
        return [frozenset(norm_keys(self.tracker, forced + [self.keys[i] for i in s])) for s in fam.stories]

    # ---- whether an impaired player's report is true -----------------------------------------------------------------
    def story_reports(self, extra, story):
        """{switch key: [(report name, 'all' | 'some' | 'none')]} for the Drunk and poisoning switches of a listed story
        (the forced ones too, which some answers put back into a story): whether each report of that player (their
        claimed results, the seat's own information when it is the seat) is true, plainly read, in all, some or none of
        the worlds of the story (the side holds, exactly the story's switches on). A claim the story makes a bluff is
        no report there. Two solver calls per report, charged to the budget; {} when it runs out."""
        keys = [self.keys[i] for i in story] + list(self.forced)
        wanted = [k for k in keys if k[0] in ('drunk', 'poison')]
        if not wanted:
            return {}
        bluffed = {k[2] for k in keys if k[0] == 'bluff'}
        reports = self.reports()
        a = self._with_story(extra, story)
        out = {}
        for k in wanted:
            items = []
            for name, night, cid, lit in reports.get(k[1], []):
                if cid in bluffed or (k[0] == 'poison' and night != k[2]):
                    continue
                if not self.budget.spend(2):
                    return out
                can_true, can_false = self.f.solve(a + [lit]), self.f.solve(a + [neg(lit)])
                items.append((name, 'all' if not can_false else 'none' if not can_true else 'some'))
            if items:
                out[k] = items
        return out

    def reports(self):
        """{seat: [(name, night, claim id or None, literal 'its plain reading is true')]}: every active result claim, and
        the seat's own information (named 'your night n <role> result'), built once with the query's gates."""
        if self._reports is None:
            t, r, out = self.tracker, self.r, {}
            for ev in t.events:
                if ev.get('type') == 'my_info' and ev.get('night') in r.nights:
                    info = {k: v for k, v in ev.items() if k not in ('type', 'src')}
                    lit = plain_lit(r, self.g, r.me, info)
                    if lit is not None:
                        out.setdefault(r.me, []).append((f'your night {ev["night"]} {ev.get("role")} result',
                                                         ev['night'], None, lit))
            for c in t.claims:
                if c['active'] and isinstance(c.get('info'), dict) and 'admits_false' not in c:
                    lit = plain_lit(r, self.g, r.ix[c['seat']], c['info'])
                    if lit is not None:
                        out.setdefault(r.ix[c['seat']], []).append((f'{t.claim_name(c)} {c["info"].get("role")} result',
                                                                    c['info'].get('night'), c['id'], lit))
            self._reports = out
        return self._reports


def demon_label_lits(r, g):
    """Per seat, 'this player is the Demon of the evil team': the living Demon now; in a world with no living
    Demon (only on a copy cut at a death that ends the game, endings.py) the one who was the Demon before the last
    death. Built with the query's gates `g`. On a copy where the game goes on it is exactly the living Demon."""
    e = r.e
    now = [r.D[e][s] for s in range(r.n)]
    if e == 0:
        return now
    nobody = neg(g.OR(now))
    return [g.OR([now[s], g.AND([nobody, r.D[e - 1][s]])]) for s in range(r.n)]


def plain_lit(r, g, s, info):
    """The literal 'the result `info` of seat s, read plainly, is true': what a sober holder with no misregistration
    and no red herring would have been shown, as formula._plain reads a world (pair results: one of the two is that
    character, a Minion who became the Imp counting as the Imp; zero Outsiders: none in play; Chef: the number of
    adjacent evil pairs; Empath: evil living neighbours that night; Fortune Teller: one of the two has the Imp
    character; Undertaker, Ravenkeeper: the player's character). None for a result with nothing to be wrong (Monk,
    Butler) or a night not on file."""
    from .rules import PAIR_GROUP
    rec = r.nights.get(info.get('night'))
    role = info.get('role')
    if rec is None:
        return None
    e = rec['e_info']

    def char_at(q, ch):
        if ch == 'Imp':
            return r.I[e][q]
        if ch in MINIONS:
            return g.AND([r.S[q][ch], neg(r.I[e][q])])
        return r.S[q][ch]

    def count_is(xs, k):
        return g.AND([g.at_least(xs, k), neg(g.at_least(xs, k + 1))])
    if role in PAIR_GROUP:
        ps = info.get('players') or []
        if not ps:
            return neg(g.OR([r.U[c] for c in OUTSIDERS]))
        ch = info.get('character')
        if ch not in r.S[0]:
            return None
        return g.OR([char_at(r.ix[p], ch) for p in ps if p in r.ix])
    if role == 'Chef' and isinstance(info.get('number'), int):
        return count_is([g.AND([r.E[q], r.E[(q + 1) % r.n]]) for q in range(r.n)], info['number'])
    if role == 'Empath' and isinstance(info.get('number'), int):
        return count_is([r.E[q] for q in r.neighbours(s, rec['alive_info'])], info['number'])
    if role == 'Fortune Teller' and isinstance(info.get('yes'), bool):
        x = g.OR([r.I[e][r.ix[p]] for p in info.get('players') or [] if p in r.ix])
        return x if info['yes'] else neg(x)
    if role in ('Undertaker', 'Ravenkeeper') and info.get('player') in r.ix and info.get('character') in r.S[0]:
        q, ch = r.ix[info['player']], info['character']
        return r.S[q]['Drunk'] if ch == 'Drunk' else char_at(q, ch)
    return None


def norm_keys(tracker, keys):
    """Switch keys made comparable across copies of a tracker: a bluff by the claim's name ("#3", "#S1"), not its
    internal id (case_split.py compares copies the same way)."""
    out = []
    for k in keys:
        if k[0] == 'bluff':
            c = next(c for c in tracker.claims if c['id'] == k[2])
            out.append(('bluff', k[1], tracker.claim_name(c)))
        else:
            out.append(tuple(k))
    return out


def _names(xs):
    xs = list(xs)
    return xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1]


def team_name(players, team):
    """'Gray (Demon) with Casey': the Demon first, then the other evil players in seat order."""
    d, es = team
    others = [players[s] for s in es if s != d]
    return f'{players[d]} (Demon)' + (f' with {_names(others)}' if others else '')


def atoms_naming(hyps, values):
    """(seats named evil, seat named the Demon or None) by the true atoms of a which combination: an evil
    alignment, the Demon, or an evil character."""
    from ..characters import DEMONS
    evil, demon = set(), None
    for h, v in zip(hyps, values):
        if not v or 'seat' not in h:
            continue
        if h.get('alignment') == 'evil' or h.get('demon') is True or h.get('character') in MINIONS + DEMONS:
            evil.add(h['seat'])
        if h.get('demon') is True:
            demon = h['seat']
    return evil, demon


def named_teams(teams, row_state, players, shown=None, data=None, atoms=None):
    """The teams of a row (a teams() result) that the row spells out with the state they have: those whose whole
    evil team the row's true atoms name (`atoms`, atoms_naming, by player name; and its Demon, if they name one), with
    the row's state; those a listed story names (`data` listed and shown as a list: its stories' 'teams'); those whose
    whole evil team (and Demon, if named) a summary's forced line names (`shown` a summary), with the row's state."""
    out = set()
    sts = teams['teams']
    if atoms is not None:
        evil, demon = atoms
        for t, st in sts.items():
            if st == row_state and {players[s] for s in t[1]} == evil and (demon is None or players[t[0]] == demon):
                out.add(t)
    if data is None:
        return out
    if isinstance(shown, list) and data.get('listed'):
        for s in data['stories']:
            out |= s.get('teams') or set()
    elif isinstance(shown, dict) and 'forced_in_all' in shown:
        fa = data.get('forced_abs')
        if fa and fa[2]:
            for t, st in sts.items():
                if st == row_state and frozenset(t[1]) == fa[0] and (fa[1] is None or t[0] == fa[1]):
                    out.add(t)
    return out


DEMON_WITH = ' (Demon) with'


def teams_by_state(players, teams):
    """{state text: {'<Demon> (Demon) with': [the other evil players of each team]}} of a teams() mapping (team ->
    state), in a neutral order (the Demons in seat order, then their partners): 'Gray (Demon) with': ['Casey', 'Drew']
    names the teams Gray (Demon) with Casey and Gray (Demon) with Drew; a team of three or more is 'Casey and Drew'."""
    out = {}
    for st in ('none', 'least', 'switch'):
        group = {}
        for t in sorted((t for t, s in teams.items() if s == st), key=lambda t: (t[0], t[1])):
            group.setdefault(players[t[0]] + DEMON_WITH, []).append(_names(players[s] for s in t[1] if s != t[0]))
        if group:
            out[STATE_TEXT[st]] = group
    return out


TOO_MANY_TEAMS = (f'more than {TEAM_CAP} evil teams in these worlds, too many to name: narrow the question (a '
                  'condition or a what-if) to see them')


def other_teams_text(players, teams, named):
    """The answer's other_teams of a row: its teams not in `named`, by state and Demon (teams_by_state); None when
    every team is named. With more than TEAM_CAP teams, none is named and it says so (a part found first would be an
    arbitrary choice)."""
    if teams is None:
        return None
    if not teams['complete']:
        return {'more': TOO_MANY_TEAMS}
    return teams_by_state(players, {t: st for t, st in teams['teams'].items() if t not in named}) or None


def cut_teams(answer, n):
    """The last step when an answer does not fit even with its stories left out: every list of teams (the
    partners of one Demon, in other_teams or a comparison's row) keeps at most its first n, and each box that lost some
    says how many (its "shortened"). Returns the number of teams left out. Works on the answer as it stands."""
    lost = 0

    def walk(node):
        nonlocal lost
        if isinstance(node, dict):
            here = 0
            for k, v in list(node.items()):
                if k.endswith(DEMON_WITH) and isinstance(v, list):
                    if len(v) > n:
                        here += len(v) - n
                        node[k] = v[:n]
                        if not node[k]:
                            del node[k]
                else:
                    walk(v)
            if here:
                lost += here
                node['shortened'] = (f'{here} more teams with this state left out to keep the answer short; ask a '
                                     'narrower question to see them')
        elif isinstance(node, list):
            for v in node:
                walk(v)
    walk(answer)
    return lost


def minimal_world(f, assume, lits, budget=None):
    """A model of `assume` whose switches (`lits`) form a minimal set (one find and shrink), or None if there is none."""
    if not f.solve(assume):
        return None
    model = f.model
    cand = [i for i, x in enumerate(lits) if f.true(x, model)]
    for i in list(cand):
        if i not in cand or (budget is not None and not budget.spend()):
            continue
        keep = set(cand) - {i}
        if f.solve(assume + [neg(x) for j, x in enumerate(lits) if j not in keep]):
            model = f.model
            cand = [j for j in cand if j in keep and f.true(lits[j], model)]
    return model


# ---- texts -----------------------------------------------------------------------------------------------------------
def claim_short(tracker, c):
    """'#2 Investigator', '#6 Investigator result', '#7 admission': a claim by number and short text."""
    if 'admits_false' in c:
        return f'{tracker.claim_name(c)} admission'
    if isinstance(c.get('info'), dict):
        return f'{tracker.claim_name(c)} {c["info"].get("role")} result'
    return f'{tracker.claim_name(c)} {c.get("character")}'


OPEN = ' evil team is open (a which question lists it)'


def forced_text(tracker, line):
    """A story's forced line: 'Casey is evil (#2 Investigator carries no weight); Ellis is the Demon now; the rest of the
    evil team is open (a which question lists it)', or 'nothing more is forced; ...'. Players evil in every world of the
    question are not repeated; 'the rest' counts them."""
    if line is None:
        return 'what is forced was not computed (the tool\'s bound was reached)'
    parts = []
    for name in line['evil']:
        claims = [claim_short(tracker, c) for c in tracker.claims if c['active'] and c['seat'] == name]
        text = f'{name} is evil'
        if claims:
            text += f' ({", ".join(claims[:-1]) + " and " if len(claims) > 1 else ""}{claims[-1]} '
            text += ('carry' if len(claims) > 1 else 'carries') + ' no weight)'
        parts.append(text)
    if line['demon']:
        parts.append(f'{line["demon"]} is the Demon now')
    if not parts:
        parts.append('nothing more is forced')
    if not line['team_complete']:
        parts.append(('the rest of the' if line['some_evil'] else 'the whole') + OPEN)
    return '; '.join(parts)


KIND_WORDS = {'drunk': 'Drunk', 'poison': 'poisoned', 'spy': 'Spy', 'recluse': 'Recluse', 'herring': 'red herring',
              'bluff': 'bluff'}


def occurs_text(tracker, keys, complete=True):
    """The switches that occur in some story, grouped by kind (in KINDS order; poisoning by night), players in seat
    order: 'Drunk: Casey, Drew; poisoned on night 1: Drew, Gray; Recluse: Ellis; bluff: Casey #6, Ellis #4 and #7'.
    No counts. When the list is not complete, it says that it covers only the stories found."""
    parts = []
    for kind in KINDS:
        ks = [k for k in keys if k[0] == kind]
        if not ks:
            continue
        if kind == 'poison':
            for n in sorted({k[2] for k in ks}):
                parts.append(f'poisoned on night {n}: ' + ', '.join(tracker.players[k[1]] for k in ks if k[2] == n))
        elif kind == 'bluff':
            by = {}
            for k in ks:
                c = next(c for c in tracker.claims if c['id'] == k[2])
                by.setdefault(k[1], []).append(tracker.claim_name(c))
            parts.append('bluff: ' + ', '.join(f'{tracker.players[s]} {" and ".join(ns)}' for s, ns in by.items()))
        else:
            parts.append(f'{KIND_WORDS[kind]}: ' + ', '.join(tracker.players[k[1]] for k in ks))
    text = '; '.join(parts) or 'none found'
    return text if complete else f'{text}; this {PARTIAL}'


def story_text(tracker, keys, beyond=False, reports=None):
    """A story in words: the switches joined by 'and' (with what its `reports` say), or the story with no switch."""
    if not keys:
        return NO_SWITCH + (' beyond in_every_world' if beyond else '')
    return switches_text(tracker, keys, reports)


def family_text(tracker, data, beyond=False, note=True, count=True, state=None, why=None, limit=None,
                trimmed=False):
    """The answer's value for a family: a list of '<story>: <forced line>' strings when it is listed; else a summary
    object: first (given its `state`) "shortened", the mark saying why it is shortened (`why`: 'length'
    for a summary made only to keep the answer short; by default 'count', more than `limit` stories, or 'bound') and
    whether it is possible with no switch or only with one; then the count (left out with count=False, for a which
    combination, whose stories are never counted), the switches in at least one story (`occurs_text`; left out with
    `trimmed`), the switches in every story ('none' when no switch is in all of them; with count=False shown only when
    some switch is), what is forced in every world of it, and (with `note`) what in_some_story means and how to
    narrow."""
    if data['listed']:
        return [f'{story_text(tracker, s["keys"], beyond, s.get("reports"))}: {forced_text(tracker, s["line"])}'
                for s in data['stories']]
    out = {}
    if state is not None:
        why = why or ('bound' if data['bound'] == 'budget' else 'count')
        out['shortened'] = short_mark(why, state, limit, trimmed)
    if count:
        if data['bound'] == 'budget':
            out['stories'] = f'at least {data["count"]} (the search stopped at the tool\'s bound)'
        elif data['bound'] == 'cap':
            out['stories'] = f'more than {STORY_CAP}'
        else:
            out['stories'] = data['count']
    if data.get('occurs') is not None and not trimmed:
        out['in_some_story'] = occurs_text(tracker, data['occurs'], data.get('occurs_complete', True))
    if data.get('common') is not None and (data['common'] or count):  # a combination shows it only when not none
        out['in_every_story'] = switches_text(tracker, data['common']) if data['common'] else 'none'
    if data.get('forced') is not None:
        out['forced_in_all'] = forced_text(tracker, data['forced'])
    if note:
        out['note'] = NARROW
    return out


def every_text(tracker, forced, every):
    """The answer's in_every_world (None when nothing has to have gone wrong in every world): 'always', the switches on
    in every world; 'stories', the stories of every world when every world needs a switch beyond those (so a summary of
    them is marked as possible only with a switch)."""
    out = {}
    if forced:
        out['always'] = switches_text(tracker, forced)
    if every is not None:
        out['stories'] = family_text(tracker, every, beyond=bool(forced), state='switch')
    return out or None
