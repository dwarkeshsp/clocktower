"""Questions written as logical formulas over the world tracker's hypothesis atoms: the logic tool's `ask`.

The rules of Trouble Brewing (the theory, `rules.py`) are given and tested; a player writes its own question
as a formula over the tracker's hypothesis atoms (Rules.hypothesis, as WorldTracker.check takes them), and asks
whether it is possible or certain:

    possible(F)  true iff the rules, the seat's facts, the claims that count and F are satisfiable together
    certain(F)   true iff the rules, the seat's facts, the claims that count and not-F are unsatisfiable

Which claims count is set by two parameters, never by the formula: `honest_if_good` (players whose claims count as
honest reports in every world where that player is good, or "all") and `assume_honest` (players whose claims count in
every world); internally the canonical honesty dict of tracker.honesty, passed in the `trust` argument (which also
takes the simpler trust values tracker.honesty accepts). When the facts and the claims that count admit no world at
all, every formula would be certain and none possible; that case is reported as such (`consistent: false`) with the
groups of the named players who cannot all be as assumed. Every example or counterexample world lists the claims on
file that are false in it, each as a lie or as an honest report of a wrong result. Every call carries a purpose,
echoed in the answer.

The answers rank nothing. A contingent formula's holds_if and fails_if list every story of each side (stories.py: the
subset-minimal sets of switches, in a neutral order, none cut by size), each with what is forced in every world of it
(who must be evil, so whose claims carry no weight, and the Demon now); a side with more than STORY_LIMIT stories gets
instead of a list their count, the switches that occur in some story (in_some_story) and what all of them share (a
which combination's summary does not count its stories). in_every_world is shown with every verdict. A third
operator, "which", lists every possible combination of truth values of the atoms named (templates with "each" name one
atom per player or character): every combination of a complete count is named, with its stories up to WHICH_LIMIT
combinations; when the count is not complete (above WHICH_CAP, or at the answer's bound), only their number and the
atoms true in all and false in all are given. Every operator takes "suppose", a list of hypothetical next events
(suppose.py), evaluated on a copy of the tracker. An answer with a what-if names the claims it takes as honest
(taken_as_honest, taken_as_honest_if_good); a refused suppose list ends with a suppose call valid in the seat's state
(suppose_example).

Every possible evil team is named. A row (a which combination, a side of a formula, an end of the game in outcomes)
keeps its state as long as one of its worlds does, and its minimal stories show only the teams of the worlds with
exactly those switches; so each row's evil teams are found with their own states (stories.Diagnosis.teams), and the
teams the row does not spell out with that state (its true atoms, a listed story's forced line, a summary's forced
line) are named in "other_teams", which follows what the row shows while the answer is shortened and is never dropped.
When even the names of the combinations do not fit, the first are listed and "shortened" says how many are left out.
Every answer states its what-ifs and supposed events ("none" when not given), and a story says whether a Drunk's or a
poisoned player's reports are true in all, some or none of its worlds.

The description puts the call forms first (ASK_CALL to the examples, before character 4,000), then the what-ifs, how to
read an answer and the limits (see the comment above ASK_CALL).

Syntax: a JSON tree. Atoms are exactly the hypothesis objects of WorldTracker.check ({"seat": X, "demon": true},
{"seat": X, "character": C}, {"in_play": C}, ...); connectives are one-key objects {"and": [..]},
{"or": [..]}, {"not": F}, {"implies": [F, G]}, {"iff": [F, G]}, and the counting forms
{"at_least" | "at_most" | "exactly": k, "of": [..]}. A JSON tree reuses the atoms the player already knows,
cannot be mis-parenthesised, arrives as the tool call's own argument (no string escaping), and lets an
error name the exact part that is wrong by its path (formula.or[1].not). {"if": F, "then": G} is accepted
as another spelling of implies, and a formula sent as a JSON string is parsed, because both are unambiguous.

Encoding: the atoms become the tracker's own literals (`Rules.hypothesis`, as in WorldTracker.check); every
connective becomes a Tseitin gate whose clauses carry the query's activation literal (`CNF.new_act`), so after the
query `CNF.retire` switches them off and the solver's rebuild drops them; the gate variables are kept in a
per-solver free list and reused by later queries, so neither clauses nor variables pile up. The rule
encoding is not changed. (cnf.AND's gates are permanent and cached by their inputs, which would make every
query's gates permanent; hence the guarded gates here.)
"""
from __future__ import annotations

import difflib
import json
import re
import weakref

from ..characters import ALL, DEMONS, MINIONS, OUTSIDERS, TOWNSFOLK
from .cnf import neg
from .rules import PAIR_GROUP, InputError
from .stories import (DEMON_WITH, KINDS, STORY_LIMIT, Budget, Diagnosis, atoms_naming, claim_short, cut_teams,
                      every_text, family_text, forced_in_all, minimal_world, named_teams, other_teams_text, short_mark)
from .suppose import MAX_SUPPOSED, OPEN_END, day_over, hypothetical
from .tracker import (FOR_DECISION_TEXT, GROUP_SIZE, HONESTY_COMMON, PURPOSE_TEXT, TRUST_RENAMED, assume_honest_text,
                      example_names, honest_if_good_text, honesty_echo, parse_honesty, purpose_echo, read_purpose)

OPERATORS = ('possible', 'certain')
SEAT_PROPS = ('demon', 'character', 'not_character', 'alignment', 'drunk', 'sober', 'poisoned')
COUNTS = ('at_least', 'at_most', 'exactly')
CONNECTIVES = ('and', 'or', 'not', 'implies', 'iff', 'if', 'then') + COUNTS
MAX_NODES = 400          # atoms and connectives in one formula
MAX_DEPTH = 64           # nesting
MAX_COUNT_ITEMS = 30     # formulas in one counting form
MAX_ECHO = 400           # characters of the question echoed in an answer
TOOL_NAMES = ('ask', 'add_claims', 'withdraw_claim', 'list_claims')  # the tools a seat with the logic tool gets
VERDICTS = {'certain': 'certain: true in every possible world',
            'contingent': 'possible but not certain: true in some possible worlds, false in others',
            'impossible': 'impossible: false in every possible world'}

ATOM_HELP = ('an atom is {"seat": X, P: V} with one property P: "demon" (true/false), "character" or '
             '"not_character" (a character), "alignment" ("good"/"evil"), "drunk" (true/false), "sober" '
             '(true/false), "poisoned" (true/false, with "night": n); or {"in_play": C} (optional "value": '
             'false). Connectives: and, or, not, implies, iff, at_least, at_most, exactly')


class FormulaError(InputError):
    """A formula or ask call that cannot be read; the message names the part and says how to fix it. `example`: a
    complete call valid on the seat's tracker now, shown in the refusal instead of the general one (a refused suppose
    list gets a call with suppose, `suppose_example`)."""

    def __init__(self, message, example=None):
        super().__init__(message)
        self.example = example


# ---- parsing and validation ---------------------------------------------------------------------------
def _short(obj, limit=160):
    try:
        text = json.dumps(obj)
    except (TypeError, ValueError):
        text = repr(obj)
    return text if len(text) <= limit else text[:limit - 3] + '...'


def _close(word, options):
    if not isinstance(word, str):
        return ''
    low = {o.lower(): o for o in options}
    hit = low.get(word.strip().lower()) or next(iter(difflib.get_close_matches(word.lower(), list(low), 1, 0.6)), None)
    return f' (did you mean {json.dumps(low[hit] if hit in low else hit)}?)' if hit else ''


class _Parser:
    def __init__(self, players, night):
        self.players, self.night, self.nodes = list(players), night, 0

    def fail(self, path, obj, problem):
        raise FormulaError(f'formula error at {path}: {problem}. That part was: {_short(obj)}')

    def parse(self, obj, path='formula', depth=0):
        self.nodes += 1
        if self.nodes > MAX_NODES:
            self.fail(path, obj, f'the formula is too large (more than {MAX_NODES} parts); ask a smaller question')
        if depth > MAX_DEPTH:
            self.fail(path, obj, f'the formula is nested more than {MAX_DEPTH} levels deep')
        if isinstance(obj, list):
            self.fail(path, obj, 'a formula is one object, not a list; for "all of these" write {"and": [...]}, '
                                 'for "at least one of these" {"or": [...]}')
        if not isinstance(obj, dict):
            self.fail(path, obj, 'a formula is a JSON object such as {"seat": "Blair", "demon": true}, not '
                                 + ('a string' if isinstance(obj, str) else 'a number or boolean'
                                    if isinstance(obj, (int, float)) else 'null' if obj is None else 'that'))
        if not obj:
            self.fail(path, obj, 'an empty object says nothing; ' + ATOM_HELP)
        conn = [k for k in obj if k in CONNECTIVES]
        if conn:
            return self.connective(obj, path, depth, conn)
        return self.atom(obj, path)

    def items(self, val, path, key, depth):
        return [self.parse(x, f'{path}.{key}[{i}]', depth + 1) for i, x in enumerate(val)]

    def connective(self, obj, path, depth, conn):
        if 'if' in obj or 'then' in obj:  # {"if": F, "then": G}: implies, spelled out
            if set(obj) != {'if', 'then'}:
                self.fail(path, obj, '{"if": F, "then": G} has exactly the keys "if" and "then"')
            return ('implies', self.parse(obj['if'], path + '.if', depth + 1),
                    self.parse(obj['then'], path + '.then', depth + 1))
        key = conn[0]
        if key in COUNTS:
            if len(conn) > 1 or set(obj) != {key, 'of'}:
                self.fail(path, obj, f'a counting form is {{"{key}": k, "of": [F, ...]}} with exactly these two keys')
            k, items = obj[key], obj['of']
            if not isinstance(k, int) or isinstance(k, bool) or k < 0:
                self.fail(path, obj, f'"{key}" takes a whole number (0 or more), not {_short(k)}')
            if not isinstance(items, list) or not items:
                self.fail(path, obj, '"of" takes a non-empty list of formulas')
            if len(items) > MAX_COUNT_ITEMS:
                self.fail(path, obj, f'"of" takes at most {MAX_COUNT_ITEMS} formulas')
            return ('count', key, k, self.items(items, path, 'of', depth))
        if len(obj) > 1:
            self.fail(path, obj, f'a "{key}" object has the single key "{key}"; it also has '
                                 f'{", ".join(json.dumps(k) for k in obj if k != key)}. Put every part inside '
                                 f'"{key}" (or join parts with "and")')
        val = obj[key]
        if key == 'not':
            if isinstance(val, list):
                self.fail(path + '.not', val, '"not" takes one formula (an object), not a list; for "none of '
                                              'these" write {"not": {"or": [...]}}')
            return ('not', self.parse(val, path + '.not', depth + 1))
        if key in ('and', 'or'):
            if not isinstance(val, list) or not val:
                self.fail(path, obj, f'"{key}" takes a non-empty list of formulas, e.g. {{"{key}": [F, G]}}')
            return (key, self.items(val, path, key, depth))
        if not isinstance(val, list) or len(val) != 2:  # implies, iff
            self.fail(path, obj, f'"{key}" takes a list of exactly two formulas, '
                                 + ('[condition, consequence]' if key == 'implies' else '[F, G]'))
        a, b = self.items(val, path, key, depth)
        return (key, a, b)

    def name(self, x, path, obj):
        if not isinstance(x, str) or x not in self.players:
            self.fail(path, obj, f'{_short(x)} is not a player name{_close(x, self.players)}; the players are '
                                 f'{", ".join(self.players)}')
        return x

    def character(self, x, path, obj):
        if not isinstance(x, str) or x not in ALL:
            self.fail(path, obj, f'{_short(x)} is not one of the characters{_close(x, ALL)}; the characters are '
                                 f'{", ".join(ALL)}')
        return x

    def boolean(self, v, key, path, obj):
        if not isinstance(v, bool):
            self.fail(path, obj, f'"{key}" takes true or false (JSON booleans, no quotes), not {_short(v)}')
        return v

    def atom(self, obj, path):
        keys = set(obj)
        if 'in_play' in keys:
            if keys - {'in_play', 'value'}:
                self.fail(path, obj, 'an in_play atom is {"in_play": C} or {"in_play": C, "value": false}; '
                                     f'unexpected {", ".join(json.dumps(k) for k in sorted(keys - {"in_play", "value"}))}')
            c = self.character(obj['in_play'], path, obj)
            v = self.boolean(obj.get('value', True), 'value', path, obj)
            return ('atom', {'in_play': c, 'value': v}, f'the {c} is {"" if v else "not "}in play')
        unknown = sorted(keys - {'seat', 'night'} - set(SEAT_PROPS))
        if unknown:
            hint = ''.join(_close(k, SEAT_PROPS + CONNECTIVES + ('seat', 'night', 'in_play', 'value')) for k in unknown)
            self.fail(path, obj, f'unknown key {", ".join(json.dumps(k) for k in unknown)}{hint}; {ATOM_HELP}')
        if 'seat' not in keys:
            self.fail(path, obj, f'an atom about a player needs "seat"; {ATOM_HELP}')
        seat = self.name(obj['seat'], path, obj)
        props = [k for k in SEAT_PROPS if k in keys]
        if not props:
            self.fail(path, obj, f'this atom says nothing about {seat}: add one property (demon, character, '
                                 'not_character, alignment, drunk, sober, or poisoned with night)')
        if len(props) > 1:
            self.fail(path, obj, f'an atom says one thing, this one says {", ".join(props)}; join several atoms '
                                 'with {"and": [...]}')
        p, v = props[0], obj[props[0]]
        if 'night' in keys and p != 'poisoned':
            self.fail(path, obj, '"night" belongs only to "poisoned"')
        if p in ('character', 'not_character'):
            c = self.character(v, path, obj)
            hyp, text = {'seat': seat, p: c}, f'{seat} is {"" if p == "character" else "not "}the {c}'
        elif p == 'alignment':
            if v not in ('good', 'evil'):
                self.fail(path, obj, f'"alignment" is "good" or "evil", not {_short(v)}')
            hyp, text = {'seat': seat, 'alignment': v}, f'{seat} is {v}'
        elif p == 'poisoned':
            v = self.boolean(v, p, path, obj)
            n = self.night_number(obj.get('night'), path, obj)
            hyp, text = {'seat': seat, 'poisoned': v, 'night': n}, f'{seat} {"" if v else "not "}poisoned on night {n}'
        else:
            v = self.boolean(v, p, path, obj)
            hyp = {'seat': seat, p: v}
            text = {'demon': f'{seat} is {"" if v else "not "}the Demon',
                    'drunk': f'{seat} is {"" if v else "not "}the Drunk',
                    'sober': f'{seat} is {"" if v else "not "}sober'}[p]
        return ('atom', hyp, text)

    def night_number(self, n, path, obj):
        if n is None:
            self.fail(path, obj, '"poisoned" needs "night": the night number (night 1 is the first night; poisoned '
                                 'on night n covers night n\'s information and day n)')
        if not isinstance(n, int) or isinstance(n, bool):
            self.fail(path, obj, f'"night" takes a whole number, not {_short(n)}')
        if self.night < 1:
            self.fail(path, obj, 'no night has ended yet, so there is no night to ask about')
        if not 1 <= n <= self.night:
            self.fail(path, obj, f'night {n} is out of range: the nights so far are '
                                 + ('night 1 only' if self.night == 1 else f'1 to {self.night}'))
        return n


def parse(formula, players, night):
    """The validated syntax tree of a JSON formula, for a table of `players` after `night` nights. Raises
    FormulaError naming the part that is wrong. A formula sent as a JSON string is parsed first."""
    if isinstance(formula, str):
        try:
            formula = json.loads(formula)
        except ValueError:
            raise FormulaError('formula error at formula: the formula is a JSON object, not text; e.g. '
                               '{"seat": "Blair", "demon": true}') from None
    return _Parser(players, night).parse(formula)


def render(node, top=True):
    """The formula as a short line of text (echoed in answers, so a slip of meaning shows)."""
    kind = node[0]
    if kind in ('atom', 'lit'):
        return node[2]
    if kind == 'not':
        return f'not ({render(node[1])})'
    if kind in ('and', 'or'):
        text = f' {kind} '.join(render(x, False) for x in node[1])
        return text if top or len(node[1]) == 1 else f'({text})'
    if kind == 'implies':
        text = f'if {render(node[1], False)} then {render(node[2], False)}'
    elif kind == 'iff':
        text = f'{render(node[1], False)} if and only if {render(node[2], False)}'
    else:
        _, op, k, items = node
        text = f'{op.replace("_", " ")} {k} of [{"; ".join(render(x) for x in items)}]'
    return text if top else f'({text})'


# ---- encoding: guarded Tseitin gates --------------------------------------------------------------------
_FREE = weakref.WeakKeyDictionary()   # CNF -> gate variables whose clauses are all switched off


def _resolve(node, r, lit=None):
    """The tree with each atom replaced by the tracker's literal (made before the query's gates), or by `lit(hyp)`."""
    kind = node[0]
    if kind == 'atom':
        return ('lit', lit(node[1]) if lit else r.hypothesis(node[1]), node[2])
    if kind == 'not':
        return ('not', _resolve(node[1], r, lit))
    if kind in ('and', 'or'):
        return (kind, [_resolve(x, r, lit) for x in node[1]])
    if kind in ('implies', 'iff'):
        return (kind, _resolve(node[1], r, lit), _resolve(node[2], r, lit))
    return ('count', node[1], node[2], [_resolve(x, r, lit) for x in node[3]])


class _Gates:
    """The gates of one query. Every clause contains -act, so `close()` (CNF.retire) switches all of them
    off; the gate variables then occur only in switched-off clauses and are free for the next query."""

    def __init__(self, f):
        self.f = f
        self.free = _FREE.setdefault(f, [])
        self.act = f.new_act()
        self.used, self.cache = [], {}

    def var(self):
        v = self.free.pop() if self.free else self.f.new()
        self.used.append(v)
        return v

    def AND(self, xs):
        lits = set()
        for x in xs:
            if x is False:
                return False
            if x is True:
                continue
            if -x in lits:
                return False
            lits.add(x)
        if not lits:
            return True
        if len(lits) == 1:
            return next(iter(lits))
        key = frozenset(lits)
        v = self.cache.get(key)
        if v is None:
            v = self.cache[key] = self.var()
            a = self.act
            for x in sorted(lits):
                self.f.add([-a, -v, x])
            self.f.add([-a, v] + [-x for x in sorted(lits)])
        return v

    def OR(self, xs):
        return neg(self.AND([neg(x) for x in xs]))

    def at_least(self, xs, k):
        """'At least k of xs': row[j] = at least j of the formulas so far (a sequential counter of gates,
        so it is an equivalence and may stand under a negation)."""
        if k <= 0:
            return True
        if k > len(xs):
            return False
        row = [True] + [False] * k
        for x in xs:
            row = [True] + [self.OR([row[j], self.AND([row[j - 1], x])]) for j in range(1, k + 1)]
        return row[k]

    def count_flags(self, xs, k):
        """Flags reg[0..k] for 'at least j of xs are true' that are only forced upward: reg[j] must be true when j or
        more of xs are, and is otherwise free. Assuming not reg[j] therefore means 'fewer than j of xs' (a one-sided
        sequential counter, about 2 clauses per item and flag). Not an equivalence: use it only as an assumption, never
        under a negation inside a formula."""
        a, prev = self.act, [True] + [False] * k
        for x in xs:
            cur = [True]
            for j in range(1, k + 1):
                if prev[j] is False and (prev[j - 1] is False or x is False):
                    cur.append(False)
                    continue
                v = self.var()
                self.f.add([-a, neg(prev[j]), v])                 # at least j before x: still at least j
                self.f.add([-a, neg(x), neg(prev[j - 1]), v])     # j - 1 before x, and x: at least j
                cur.append(v)
            prev = cur
        return prev

    def build(self, node):
        kind = node[0]
        if kind == 'lit':
            return node[1]
        if kind == 'not':
            return neg(self.build(node[1]))
        if kind == 'and':
            return self.AND([self.build(x) for x in node[1]])
        if kind == 'or':
            return self.OR([self.build(x) for x in node[1]])
        if kind == 'implies':
            return self.OR([neg(self.build(node[1])), self.build(node[2])])
        if kind == 'iff':
            a, b = self.build(node[1]), self.build(node[2])
            return self.OR([self.AND([a, b]), self.AND([neg(a), neg(b)])])
        _, op, k, items = node
        xs = [self.build(x) for x in items]
        if op == 'at_least':
            return self.at_least(xs, k)
        if op == 'at_most':
            return neg(self.at_least(xs, k + 1))
        return self.AND([self.at_least(xs, k), neg(self.at_least(xs, k + 1))])

    def close(self):
        self.f.retire(self.act)
        self.free.extend(self.used)
        self.used = []



# ---- the operators ------------------------------------------------------------------------------------------------
def _honesty(tracker, trust):
    """The canonical honesty dict (tracker.honesty) of `trust`, its errors as FormulaError."""
    try:
        return tracker.honesty(trust)
    except FormulaError:
        raise
    except InputError as e:
        raise FormulaError(str(e)) from None


def evaluate(tracker, formula, trust=None, want=OPERATORS, worlds=True, why_not=False, budget=None, stories=True,
             all_sides=False, teams=False, extra=(), atom_lit=None, relative=None):
    """Both operators (or those in `want`) on one formula, with one gate encoding. `trust`: the honesty what-ifs, as
    the canonical honesty dict (tracker.honesty) or a simple trust value. By default every claim may be false: an evil
    player's claim at no cost, a good player's at the cost of its bluff switch; so the verdict is plain logic with every
    switch free, and claims show in the explanation.

    Returns {'consistent': False, 'trust', 'text', 'conflicts' (tracker.honesty_conflicts)} when the facts with the
    what-ifs admit no world, else {'consistent': True, 'trust' (the canonical dict), 'text' (the formula as text),
    'possible', 'certain' (as asked), 'example' (a world where the formula holds, for possible), 'counterexample' (a
    world where it fails, for a failed certain), 'if_part' (for a top-level implies: whether its condition is possible,
    and whether the example world satisfies it)}. A world shown illustrates the first story listed for its side (the
    neutral order of stories.py), or a world with a minimal set of switches, and carries 'false_claims'. With `why_not`,
    'explain': {'forced' (switches on in every world), 'every' (the stories of every world as Diagnosis.data, or None
    when some world has every other switch off), and for a formula that is possible but not certain 'holds' and 'fails'
    (each side's stories with their forced lines, Diagnosis.data)}; shown whatever the verdict. `budget`: the
    stories.Budget for this answer. 'explain' also has 'state' (each side's state, Diagnosis.state) and 'known' (the
    facts of every world); with stories=False (the case split's first pass) only 'forced' and 'state'. With `teams`,
    'explain' also has 'teams' ({side: Diagnosis.teams} for each possible side, 'holds' and 'fails'), and each side's
    stories name their teams; `extra` (literals) narrows every world, `atom_lit(hyp, gates)`
    replaces the tracker's literal of an atom, and `relative` (Diagnosis.minimal_sets) makes the states relative to what
    every world needs (endings.compare). Raises FormulaError for a malformed formula or what-if."""
    r = tracker.correct
    f = r.f
    h = _honesty(tracker, trust)
    node = parse(formula, tracker.players, r.night)
    g = _Gates(f) if atom_lit is not None else None  # atom_lit builds atoms with these gates; else made after them
    tree = _resolve(node, r, None if atom_lit is None else (lambda hyp: atom_lit(hyp, g)))
    base = tracker._base(r, h) + list(extra)
    out = {'consistent': True, 'trust': h, 'text': render(node)}
    if not f.solve(base):
        if g is not None:
            g.close()
        return {'consistent': False, 'trust': h, 'text': out['text'], 'conflicts': tracker.honesty_conflicts(h)}
    budget = budget or Budget()
    show = (lambda m: shown_world(tracker, m)) if worlds else (lambda m: None)  # noqa: E731
    g = g or _Gates(f)
    try:
        root = g.build(tree)
        act = g.act
        cond = (g.build(tree[1]), g.build(tree[2])) if tree[0] == 'implies' else None
        p_ok = f.solve(base + [act, root])
        c_ok = not f.solve(base + [act, neg(root)])
        d = None

        def diag():
            nonlocal d
            if d is None:
                d = Diagnosis(tracker, g, base + [act], h, budget)
            return d

        def world(t):
            dd = diag()
            fam = dd.family([t]) if why_not else None
            model = fam.first_model() if fam is not None else None
            return model if model is not None else minimal_world(f, dd.assume + [t], dd.lits)
        if 'possible' in want:
            target = root
            if cond:  # prefer an example world where the condition holds (it shows 'if A, could B')
                both = f.solve(base + [act, cond[0], cond[1]])
                out['if_part'] = {'holds_in_example': both}
                target = g.AND([cond[0], cond[1]]) if both else root
            out['possible'] = p_ok
            if p_ok and worlds:
                out['example'] = show(world(root) if target == root else
                                      minimal_world(f, diag().assume + [target], diag().lits))
        if 'certain' in want:
            out['certain'] = c_ok
            out['counterexample'] = show(world(neg(root))) if not c_ok and worlds else None
            if cond and c_ok:  # is it certain only because the condition is impossible?
                out.setdefault('if_part', {})['possible'] = f.solve(base + [act, cond[0]])
        if why_not:
            dd = diag()
            ex = {'forced': dd.forced, 'every': None if dd.facts_ok or not stories else dd.data(())}
            tm = {}
            if teams:  # the evil teams of each possible side, with their states
                for side, lit, ok in (('holds', root, p_ok), ('fails', neg(root), not c_ok)):
                    if ok:
                        tm[side] = dd.teams([lit], relative)
                ex['teams'] = tm
            if p_ok and not c_ok and stories:
                ex['holds'] = dd.data([root], teams=tm.get('holds'))
                ex['fails'] = dd.data([neg(root)], teams=tm.get('fails'))
            elif all_sides and stories:  # for the case split: the only possible side's stories too
                if p_ok:
                    ex['holds'] = dd.data([root], teams=tm.get('holds'))
                if not c_ok:
                    ex['fails'] = dd.data([neg(root)], teams=tm.get('fails'))
            # each side's state, apart from the stories, and the facts of every world (to compare forced lines)
            ex['state'] = {'holds': dd.relative_state([root], relative), 'fails': dd.relative_state([neg(root)], relative)}
            if stories:
                ex['known'] = dd.known()
            out['explain'] = ex
            out['budget_hit'] = budget.hit
    finally:
        g.close()
    return out


def possible(tracker, formula, trust=None):
    """possible(F): {'consistent': True, 'possible': bool, 'example': world or None, ...} (see evaluate)."""
    return evaluate(tracker, formula, trust, want=('possible',))


def certain(tracker, formula, trust=None):
    """certain(F): {'consistent': True, 'certain': bool, 'counterexample': world or None, ...}."""
    return evaluate(tracker, formula, trust, want=('certain',))


# ---- which: the possible combinations of named atoms ------------------------------------------------------------
WHICH_LIMIT = 30       # combinations whose stories are searched at most (above, each is listed with its state only)
WHICH_STORIES = 3      # stories listed per combination at most (above: their number and what they share)
WHICH_CAP = 200        # combinations counted at most ("more than 200")
WHICH_ATOMS = 24       # atoms of one which question at most (templates expanded)
EACH_PLAYER = ('each', 'each living')
EACH_CHARACTER = {'each': ALL, 'each Townsfolk': TOWNSFOLK, 'each Outsider': OUTSIDERS, 'each Minion': MINIONS,
                  'each Demon': DEMONS}
WHICH_NARROW = ('too many combinations to list: add a condition that narrows the worlds (or name fewer atoms) and ask '
                'again')
WHICH_SUMMARY = ('a summarised combination ("shortened" says why, and whether it is possible with no switch or only with '
                 'one) shows instead of its stories the switches in at least one of them (in_some_story: what they can '
                 'involve, not how often or how likely), any switch in every one (in_every_story) and what is forced in '
                 'all of them; to see its stories, ask possible with that combination as the formula, narrowed')
WHICH_DROPPED = ('the stories of every combination are left out to keep the answer short; each "shortened" says whether '
                 'that combination is possible with no switch or only with one; to see its stories, ask possible with '
                 'that combination as the formula')
WHICH_TOO_LONG = ('too long to list even without the stories: add a condition that narrows the worlds (or name fewer '
                  'atoms) and ask again')
WHICH_STATES = ('the stories of every combination are left out to keep the answer short, and each "shortened" gives only '
                'whether that combination is possible with no switch or only with one; to see its stories, ask possible '
                'with that combination as the formula')


def _each(value, options):
    """The template word `value` stands for (case and spaces forgiven), or None."""
    if not isinstance(value, str):
        return None
    low = ' '.join(value.split()).lower()
    return next((o for o in options if o.lower() == low), None)


def which_atoms(spec, players, alive, night):
    """[(hypothesis, text)] for the `which` list: each item an atom of the formula language, or a template with "each"
    (every player), "each living" (every living player) in place of a player, or "each", "each Townsfolk", "each
    Outsider", "each Minion", "each Demon" in place of a character (one template per atom), expanded in seat or script
    order; duplicates dropped. Also the list in words for the echo. Raises FormulaError."""
    if isinstance(spec, dict):
        spec = [spec]
    if not isinstance(spec, list) or not spec:
        raise FormulaError('"which" is a list of atoms, e.g. [{"seat": "each", "alignment": "evil"}] (one atom per '
                           'player) or [{"seat": "Drew", "character": "each"}] (one per character)')
    p = _Parser(players, night)
    out, words, seen = [], [], set()
    for i, item in enumerate(spec):
        path = f'which[{i}]'
        if not isinstance(item, dict) or not item:
            p.fail(path, item, 'each item of "which" is one atom (an object), such as {"seat": "Casey", "alignment": '
                               '"evil"}')
        if any(k in CONNECTIVES for k in item):
            p.fail(path, item, '"which" takes atoms, not formulas built with connectives; to keep only the worlds '
                               'where a formula holds, put it in "condition"')
        seat_each = _each(item.get('seat'), EACH_PLAYER)
        char_key = next((k for k in ('character', 'not_character', 'in_play') if k in item), None)
        char_each = _each(item.get(char_key), EACH_CHARACTER) if char_key else None
        if seat_each and char_each:
            p.fail(path, item, 'one template per atom: "each" in place of a player or of a character, not both')
        if seat_each:
            who = players if seat_each == 'each' else [x for i, x in enumerate(players) if i in alive]
            items = [{**item, 'seat': x} for x in who]
            word = f'for each {"living " if seat_each == "each living" else ""}player X'
            words.append(p.atom({**item, 'seat': who[0] if who else players[0]}, path)[2]
                         .replace(who[0] if who else players[0], 'X', 1) + f', {word}')
        elif char_each:
            items = [{**item, char_key: c} for c in EACH_CHARACTER[char_each]]
            first = EACH_CHARACTER[char_each][0]
            group = 'character' if char_each == 'each' else char_each[5:]
            words.append(p.atom({**item, char_key: first}, path)[2].replace(first, 'C') + f', for each {group} C')
        else:
            items = [item]
            words.append(None)
        for x in items:
            _, hyp, text = p.atom(x, path)
            key = json.dumps(hyp, sort_keys=True)
            if key not in seen:
                seen.add(key)
                out.append((hyp, text))
            if words[-1] is None:
                words[-1] = text
        if len(out) > WHICH_ATOMS:
            raise FormulaError(f'"which" takes at most {WHICH_ATOMS} atoms, and this list makes more (templates '
                               'expanded): name fewer, or narrow a template, e.g. "each Minion" or "each living"')
    return out, words


def evaluate_which(tracker, spec, condition=None, trust=None, why_not=True, budget=None, stories=True, teams=False,
                   extra=(), alive=None, atom_lit=None, relative=None):
    """Every combination of truth values of the `which` atoms that is still possible (where `condition` holds), in the
    neutral order: by the atoms true in it, in the order the list names them. Returns {'consistent', 'trust', 'atoms'
    (texts), 'words' (the list as asked), 'condition' (text or None), 'combos' (tuples of booleans, in order), 'complete',
    'bound', 'listed', 'true_in_all' / 'false_in_all' (atom indexes, exact), 'stories' (per listed combination,
    Diagnosis.data, with why_not), 'forced' and 'every' (as in evaluate, with why_not), 'states' (per listed
    combination, Diagnosis.state) and 'known' (the facts of every world), with why_not}; stories=False (the case
    split's first pass) gives the states without 'stories', 'every' and 'known'. Every combination of a complete count
    is listed (names come first), with its stories when there are at most WHICH_LIMIT combinations
    ('stories' then; else 'stories' is None); with `teams`, 'teams' (per listed combination, Diagnosis.teams, and each
    story names its teams) and 'hyps' (the atoms); `extra` (literals) narrows every world, `alive` (seats) expands "each
    living", `atom_lit(hyp, gates)` replaces the tracker's literal of an atom, and `relative` (Diagnosis.minimal_sets)
    makes the states relative to what every world needs (endings.compare). Raises FormulaError."""
    r = tracker.correct
    f = r.f
    h = _honesty(tracker, trust)
    atoms, words = which_atoms(spec, tracker.players, r.alive if alive is None else alive, r.night)
    node = parse(condition, tracker.players, r.night) if condition is not None else None
    base = tracker._base(r, h) + list(extra)
    out = {'consistent': True, 'trust': h, 'atoms': [t for _, t in atoms], 'words': words,
           'condition': render(node) if node else None}
    if not f.solve(base):  # (out first, so that its 'consistent': True does not override this one)
        return {**out, 'consistent': False, 'trust': h, 'conflicts': tracker.honesty_conflicts(h)}
    budget = budget or Budget()
    if atom_lit is None:
        lits = [r.hypothesis(hyp) for hyp, _ in atoms]
        g = _Gates(f)
    else:
        g = _Gates(f)
        lits = [atom_lit(hyp, g) for hyp, _ in atoms]
    try:
        cond = g.build(_resolve(node, r, None if atom_lit is None else (lambda hyp: atom_lit(hyp, g)))) \
            if node else True
        a = base + [g.act, cond]
        combos, complete, bound = [], False, None
        blk = f.new_act()
        try:
            while True:
                if len(combos) > WHICH_CAP:
                    bound = 'cap'
                    break
                if not budget.spend():
                    bound = 'budget'
                    break
                if not f.solve(a + [blk]):
                    complete = True
                    break
                combo = tuple(f.true(x) for x in lits)
                combos.append(combo)
                clause = [neg(x) if v else x for x, v in zip(lits, combo) if not isinstance(x, bool)]
                if not clause:  # every atom is a constant: one combination only
                    complete = True
                    break
                f.add([-blk] + clause)
        finally:
            f.retire(blk)
        combos.sort(key=lambda c: [i for i, v in enumerate(c) if v])
        out.update(combos=combos, complete=complete, bound=bound, listed=complete)
        if combos:
            yes = forced_in_all(f, a, lits)
            no = forced_in_all(f, a, [neg(x) for x in lits])
            out['true_in_all'], out['false_in_all'] = yes, no
        if why_not:
            dd = Diagnosis(tracker, g, base + [g.act], h, budget)
            out['forced'], out['every'] = dd.forced, None if dd.facts_ok or not stories else dd.data(())
            if stories:
                out['known'] = dd.known()  # the facts of every world, to compare forced lines across copies
            if out['listed']:
                sides = [[cond] + [x if v else neg(x) for x, v in zip(lits, c) if not isinstance(x, bool)]
                         for c in combos]
                out['states'] = [dd.relative_state(s, relative) for s in sides]  # each one's state
                tms = [dd.teams(s, relative) for s in sides] if teams else None
                if teams:
                    out['teams'], out['hyps'] = tms, [hyp for hyp, _ in atoms]
                if stories:  # the stories of at most WHICH_LIMIT combinations (every one is named)
                    out['stories'] = ([dd.data(s, limit=WHICH_STORIES, teams=tms[k] if tms else None)
                                       for k, s in enumerate(sides)] if len(combos) <= WHICH_LIMIT else None)
        out['budget_hit'] = budget.hit
    finally:
        g.close()
    return out


# ---- the claims that are false in a world shown -----------------------------------------------------------------
def _world(tracker, model):
    """One world, summarised: the Demon now, the evil players, every player's character now (the Drunk with
    the Townsfolk they believe they are, a Minion who became the Imp with what they were), who was poisoned on
    each night (for that night's information and the next day) and the Fortune Teller's red herring."""
    r = tracker.correct
    f, e, names = r.f, r.e, tracker.players
    true = lambda x: f.true(x, model)  # noqa: E731
    chars, evil = {}, []
    for s, name in enumerate(names):
        start = next((c for c in ALL if true(r.S[s][c])), '?')
        if true(r.I[e][s]):
            chars[name] = 'Imp' if start == 'Imp' else f'Imp (was {start})'
        elif start == 'Drunk':
            chars[name] = f'Drunk (thinks {next((c for c in TOWNSFOLK if true(r.DA[c])), "?")})'
        else:
            chars[name] = start
        if true(r.E[s]):
            evil.append(name)
    out = {'demon': next((names[s] for s in range(r.n) if true(r.D[e][s])), None), 'evil': evil,
           'characters': chars, 'poisoned_on_night': {}}
    for n, rec in sorted(r.nights.items()):
        who = [names[s] for s in range(r.n) if true(rec['PA'][s])]
        if who:
            out['poisoned_on_night'][str(n)] = who[0]
    rh = next((names[s] for s in range(r.n) if true(r.RH[s])), None)
    if rh:
        out['red_herring'] = rh
    return out


def world_lits(r, model):
    """Literals that fix one world of rules `r` (as `model` has it): every starting character, the Drunk's apparent
    character, the red herring, each night's poison, protection, kill and Mayor-bounce choices, and who is (or was)
    the Imp in each epoch. Claims, trust switches and a claim's own existential choices (a Chef's registrations) stay
    free."""
    f = r.f
    fix = lambda xs: [x if f.true(x, model) else -x for x in xs if not isinstance(x, bool)]  # noqa: E731
    lits = []
    for s in range(r.n):
        lits += fix(r.S[s].values())
    lits += fix(r.DA.values()) + fix(r.RH)
    for rec in r.nights.values():
        for key in ('P', 'M', 'K', 'B'):
            if rec.get(key) is not None:
                lits += fix(rec[key])
    for row in r.D + r.I:
        lits += fix(row)
    return lits


def _plain(tracker, model, c):
    """Whether claim c, read plainly, is true in the world `model`: the claimant really is the character it claims,
    and a result says what a sober holder with no misregistration and no red herring would be shown (Washerwoman,
    Librarian, Investigator: one of the two is that character; zero Outsiders: none in play; Chef: the number of
    adjacent evil pairs; Empath: evil living neighbours; Fortune Teller: whether one of the two is the Imp;
    Undertaker, Ravenkeeper: the player's character). Independent of the encoding of the rules, from the world's
    characters, alignments and Imp status only."""
    r = tracker.correct
    true = lambda x: r.f.true(x, model)  # noqa: E731
    s = r.ix[c['seat']]
    start = {q: next(ch for ch in ALL if true(r.S[q][ch])) for q in range(r.n)}
    if 'info' not in c:
        ch = c.get('character')
        return start[s] == ch if ch != 'Imp' else true(r.I[r.e][s])
    info = c['info']
    role, n = info.get('role'), info.get('night')
    if start[s] != role:
        return False
    rec = r.nights.get(n)
    if rec is None:
        return False
    e = rec['e_info']
    imp = lambda q: true(r.I[e][q])  # noqa: E731
    char_at = lambda q, ch: imp(q) if ch == 'Imp' else (start[q] == ch and not imp(q)) if ch in MINIONS \
        else start[q] == ch  # noqa: E731
    evil = lambda q: true(r.E[q])  # noqa: E731
    if role in PAIR_GROUP:
        ps = info.get('players') or []
        if not ps:
            return not any(start[q] in OUTSIDERS for q in range(r.n))
        return any(char_at(r.ix[p], info.get('character')) for p in ps)
    if role == 'Chef':
        return sum(evil(q) and evil((q + 1) % r.n) for q in range(r.n)) == info.get('number')
    if role == 'Empath':
        return sum(evil(q) for q in r.neighbours(s, rec['alive_info'])) == info.get('number')
    if role == 'Fortune Teller':
        return any(imp(r.ix[p]) for p in info.get('players') or []) == bool(info.get('yes'))
    if role in ('Undertaker', 'Ravenkeeper'):
        q = r.ix[info.get('player')]
        ch = info.get('character')
        return start[q] == 'Drunk' if ch == 'Drunk' else char_at(q, ch)
    return True  # Monk (a choice), Butler: nothing that can be wrong


def _wrong_because(tracker, model, c):
    """Why an honest report is wrong in this world: the claimant is the Drunk or was poisoned that night, or a player
    it is about can misregister (an unpoisoned Spy or Recluse) or is the red herring."""
    r = tracker.correct
    true = lambda x: r.f.true(x, model)  # noqa: E731
    s, name = r.ix[c['seat']], c['seat']
    if true(r.S[s]['Drunk']):
        return f'{name} is the Drunk'
    info = c.get('info') or {}
    rec = r.nights.get(info.get('night'))
    if rec is not None and true(rec['PA'][s]):
        return f'{name} was poisoned on night {info.get("night")}'
    role = info.get('role')
    if role in ('Chef',) or (role == 'Librarian' and not info.get('players')):
        about = range(r.n)
    elif role == 'Empath' and rec is not None:
        about = r.neighbours(s, rec['alive_info'])
    else:
        about = [r.ix[p] for p in (info.get('players') or [info.get('player')]) if p in r.ix]
    why = []
    for q in about:
        poisoned = rec is not None and true(rec['PA'][q])
        for ch in ('Spy', 'Recluse'):
            if true(r.S[q][ch]) and not poisoned:
                why.append(f'{r.players[q]} is the {ch}')
        if role == 'Fortune Teller' and true(r.RH[q]):
            why.append(f'{r.players[q]} is the red herring')
    return ' and '.join(why) or 'a misregistration'


def false_claims(tracker, model):
    """The active claims that are false in the world `model`, in claim order, each as entered (so an entry error shows)
    with what it is there:

        'a lie, X is evil here'                      an evil player's claim that cannot be an honest report in this world
                                                     (decided by the encoding: the world fixed by world_lits, this claim
                                                     alone active and binding); an evil lie is expected, no switch;
        'a bluff, X is good here'                    a good player's claim that the world does not take as an honest
                                                     report: its bluff switch is on (read from the model, so the listing
                                                     agrees with the story the world illustrates);
        'reported honestly but wrong, <reason>'      a good player's honest report whose plain reading is false: the
                                                     player is the Drunk or was poisoned, or a player it is about is an
                                                     unpoisoned Spy or Recluse or the red herring.

    An admission ('says #3 was false') of a good player is listed only as a bluff; an evil player's admission is not
    listed (whether its old claim was a lie is open). None when no claim is on file, 'none' when no claim is false."""
    r = tracker.correct
    f = r.f
    active = [c for c in tracker.claims if c['active']]
    if not active:
        return None
    fixed = None
    out = []
    for c in active:
        evil = f.true(r.E[r.ix[c['seat']]], model)
        head = f'{tracker.claim_name(c)} {c["seat"]}: {tracker.claim_what(c)} ('
        if not evil:
            if not f.true(tracker.guard(r, c), model):
                out.append(head + f'a bluff, {c["seat"]} is good here)')
            elif 'admits_false' not in c and not _plain(tracker, model, c):
                out.append(head + f'reported honestly but wrong, {_wrong_because(tracker, model, c)})')
            continue
        if 'admits_false' in c:
            continue
        if fixed is None:
            fixed = world_lits(r, model)
        others = [-r.claim_lits[d['id']] for d in tracker.claims if d['id'] != c['id']]
        if not f.solve(fixed + others + [tracker.guard(r, c)]):
            out.append(head + f'a lie, {c["seat"]} is evil here)')
    return out or 'none'


def shown_world(tracker, model):
    """A world as an answer shows it (_world), with the claims that are false in it (false_claims)."""
    w = _world(tracker, model)
    fc = false_claims(tracker, model)
    if fc is not None:
        w['false_claims'] = fc
    return w


# ---- the ask tool ----------------------------------------------------------------------------------------------------
ASK_ARGS = ('purpose', 'for_decision', 'operator', 'formula', 'which', 'condition', 'suppose', 'honest_if_good',
            'assume_honest')
MAX_ANSWER = 5000      # characters of one answer at most: a longer one shows its long lists as summaries, never cut


HONEST_TEXT = 400      # characters of a taken_as_honest list with the claims' texts; longer: by number and player


def taken_as_honest(tracker, h):
    """The claims on file (supposed ones included, on the copy) that the what-ifs `h` take as honest reports, by number,
    player and short text: 'taken_as_honest' for assume_honest (in every world), 'taken_as_honest_if_good' for
    honest_if_good (in every world where that player is good; a player in both lists counts under assume_honest). A long
    list keeps every claim but drops the texts, and says so; never cut."""
    ah = set(h['assume_honest'])
    hg = set(tracker.players) if h['honest_if_good'] == 'all' else set(h['honest_if_good'] or [])
    out = {}
    for key, named, who in (('taken_as_honest', h['assume_honest'], ah), ('taken_as_honest_if_good',
                                                                           h['honest_if_good'], hg - ah)):
        if not named:
            continue
        if not who:
            out[key] = 'none: every player named here is in assume_honest, so their claims are taken as honest there'
            continue
        cs = [c for c in tracker.claims if c['active'] and c['seat'] in who]
        if not cs:
            out[key] = 'none: no claim on file' + (f' by {", ".join(p for p in tracker.players if p in who)}'
                                                   if named != 'all' else '')
            continue
        if named == 'all':  # "all" selects every claim on file, so the numbers say it all (list_claims has texts)
            out[key] = every_claim_text(tracker, cs, ah)
            continue
        items = []
        for c in cs:
            number, _, what = claim_short(tracker, c).partition(' ')  # '#2 Investigator result' -> #2 Casey Inv...
            items.append(f'{number} {c["seat"]} {what}')
        text = ', '.join(items)
        if len(text) > HONEST_TEXT:
            text = (', '.join(f'{tracker.claim_name(c)} {c["seat"]}' for c in cs)
                    + ' (all of them, by number; list_claims gives their texts)')
        out[key] = text
    return out


def _ranges(numbers):
    """[1, 2, 3, 5, 7, 8] -> '#1 to #3, #5, #7 and #8'."""
    parts, i = [], 0
    while i < len(numbers):
        j = i
        while j + 1 < len(numbers) and numbers[j + 1] == numbers[j] + 1:
            j += 1
        parts += [f'#{numbers[i]}'] if i == j else [f'#{numbers[i]}', f'#{numbers[j]}'] if j == i + 1 \
            else [f'#{numbers[i]} to #{numbers[j]}']
        i = j + 1
    return ', '.join(parts[:-1]) + ' and ' + parts[-1] if len(parts) > 1 else parts[0]


def every_claim_text(tracker, cs, ah=()):
    """taken_as_honest_if_good for honest_if_good "all": every claim on file by number, the supposed ones
    apart, and the players in assume_honest (whose claims count under it instead) named: 'every claim on file but
    those of assume_honest: #1 to #9, and the supposed #S1'. Nothing is lost against the list with texts: "all" selects
    every claim, so the list only repeats the claims on file, which list_claims shows."""
    real, supposed = [], []
    for c in cs:
        name = tracker.claim_name(c)
        m = re.fullmatch(r'#(\d+)', name)
        (real if m else supposed).append(int(m[1]) if m else name)
    text = ('every claim on file' + (' but those of assume_honest' if ah else '') + ': '
            + (_ranges(sorted(real)) if real else 'none'))
    if supposed:
        text += ', and the supposed ' + ' and '.join(supposed)
    return text


def honesty_fields(tracker, h):
    """The answer's record of the what-ifs: honesty_echo's fields, each followed by the claims it takes as honest
    (`taken_as_honest`). Both what-ifs are always stated, "none" when not given."""
    taken = taken_as_honest(tracker, h)
    echo = honesty_echo(h)
    out = {}
    for k in ('assuming_honest', 'honest_if_good'):
        out[k] = echo.get(k, NONE_GIVEN)
        t = {'assuming_honest': 'taken_as_honest', 'honest_if_good': 'taken_as_honest_if_good'}[k]
        if t in taken:
            out[t] = taken[t]
    return out


NONE_GIVEN = 'none'    # a what-if not given (supposed, assuming_honest, honest_if_good), stated in every answer


def what_if_note(tracker, h):
    """The players that honest_if_good alone makes evil, in words, or None. A player is named when their
    active claims (admissions included) cannot all be honest reports in any world that fits the facts on file, so that
    honest_if_good leaves them no good world, while without them in honest_if_good (the other what-ifs kept) they could
    be good: the what-if, not the evidence, decides their alignment then. Players also in assume_honest are left out
    (no world fits then, and the answer names them in not_all_honest). The claims named are a minimal set that cannot
    all be honest."""
    hg = set(tracker.players) if h['honest_if_good'] == 'all' else set(h['honest_if_good'] or [])
    hg -= set(h['assume_honest'])
    if not hg:
        return None
    r = tracker.correct
    f = r.f
    facts = tracker._base(r, None)
    out = []
    for p in tracker.players:
        cs = [c for c in tracker.claims if c['active'] and c['seat'] == p]
        if p not in hg or len(cs) < 1:
            continue
        guards = [tracker.guard(r, c) for c in cs]
        if f.solve(facts + guards):
            continue  # the claims can all be honest reports
        core = list(range(len(cs)))
        for i in list(core):
            rest = [j for j in core if j != i]
            if not f.solve(facts + [guards[j] for j in rest]):
                core = rest
        others = {'assume_honest': list(h['assume_honest']),
                  'honest_if_good': [q for q in tracker.players if q in hg and q != p]}
        if not f.solve(tracker._base(r, others) + [neg(r.E[r.ix[p]])]):
            continue  # evil in every world without this what-if too: nothing to flag
        names = [tracker.claim_name(cs[i]) for i in core]
        which = (f'{names[0]} cannot be an honest report' if len(names) == 1 else
                 f'{", ".join(names[:-1])} and {names[-1]} cannot all be honest reports')
        out.append(f'{p}\'s claims {which} in any world that fits the facts on file, so honest_if_good alone makes {p} '
                   f'evil here; with {p} left out of honest_if_good, {p} could be good')
    return '; '.join(out) or None


def _read_call(args):
    if not isinstance(args, dict):
        raise FormulaError('the arguments are one object: {"purpose": "...", "operator": "possible", "certain" or '
                           '"which", "formula": {...}, ...}')
    if 'trust' in args:
        raise FormulaError(f'unknown argument "trust": {TRUST_RENAMED}')
    extra = sorted(set(args) - set(ASK_ARGS))
    if extra:
        hint = (' Hypotheses go inside the formula: to ask what follows if H, use {"implies": [H, F]} with '
                '"certain", or {"and": [H, F]} with "possible".' if 'assume' in extra else '')
        raise FormulaError(f'unknown argument {", ".join(json.dumps(k) for k in extra)}: ask takes "purpose", '
                           f'"for_decision", "operator", "formula" (or, with "which", "which" and "condition"), '
                           f'"suppose", "honest_if_good" and "assume_honest".{hint}')
    try:
        purpose, decision = read_purpose(args)
    except InputError as e:
        raise FormulaError(str(e)) from None
    op = args.get('operator')
    if op not in OPERATORS + ('which',):
        raise FormulaError('"operator" is required: "possible" (true in at least one possible world), "certain" (true '
                           'in every possible world) or "which" (which combinations of the atoms you list are possible)'
                           + (f', not {_short(op)}' if op is not None else ''))
    if op == 'which':
        if 'which' not in args:
            raise FormulaError('"which" is required with "operator": "which": a list of atoms, e.g. [{"seat": "each", '
                               '"alignment": "evil"}]')
        if 'formula' in args and 'condition' in args:
            raise FormulaError('with "which", give the formula that narrows the worlds once, as "condition"')
    else:
        if 'which' in args or 'condition' in args:
            raise FormulaError('"which" and "condition" go with "operator": "which"; with "possible" or "certain" the '
                               'statement is "formula"')
        if 'formula' not in args:
            raise FormulaError('"formula" is required, e.g. {"seat": "Blair", "demon": true}')
    return purpose, decision, op


def suppose_example(tracker):
    """A complete ask call with suppose that is valid on `tracker` now, for the refusal of a suppose list: while today
    is on, the execution of the first other living player and the game going on; else nobody dying in the coming night
    and the game going on (no my_info: that depends on the seat's character)."""
    r = tracker.correct
    living = [p for i, p in enumerate(tracker.players) if i in r.alive and p != tracker.me]
    which = [{'seat': 'each living', 'demon': True}]
    if living and not day_over(tracker):
        return {'purpose': f'If {living[0]} is executed today and the game goes on, who can be the Demon?',
                'operator': 'which', 'which': which, 'suppose': [{'executed': living[0]}, {'game_goes_on': True}]}
    return {'purpose': 'If nobody dies tonight and the game goes on, who can be the Demon?', 'operator': 'which',
            'which': which, 'suppose': [{'nobody_dies_at_night': True}, {'game_goes_on': True}]}


def run_ask(tracker, args):
    """One ask call: the answer as the player sees it (a dict, before JSON), with its stories (holds_if, fails_if,
    in_every_world, and each listed combination's stories for which). Raises FormulaError (an InputError) with a
    message that says how to fix the call. A suppose list with "each" in place of one result's value is a case split
    (case_split.py)."""
    why_not = True
    purpose, decision, op = _read_call(args)
    try:
        h = parse_honesty(tracker.players, args.get('assume_honest'), args.get('honest_if_good'))
    except InputError as e:
        raise FormulaError(str(e)) from None
    supposed, open_end, outcomes = None, False, None
    # Whether evil teams are named is decided on the seat's own facts (a few solver queries), and only once the
    # question has been read where it is asked, so that a rejected call changes nothing in the solver
    if 'suppose' in args:
        from . import case_split, endings
        try:
            k = endings.find_options(tracker, args['suppose'])
        except InputError as e:
            raise FormulaError(str(e), example=endings.compare_example(tracker)) from None
        try:
            each = case_split.find_each(tracker, endings.masked(args['suppose'], k))
        except InputError as e:
            raise FormulaError(str(e), example=case_split.each_example(tracker)) from None
        if k is not None:  # executions compared
            if each is not None:
                raise FormulaError('one comparison per question: this suppose list compares executions and has "each" '
                                   'in a result too; compare the executions with the result given, or split the result '
                                   'with one execution', example=endings.compare_example(tracker))
            return endings.compare(tracker, args, op, purpose, decision, h, why_not)
        if each is not None:
            return case_split.run(tracker, args, op, purpose, decision, h, each, why_not)
        try:  # the answer is about the worlds where the game goes on; the ends of the game are its outcomes
            note_on, supposed, open_end = hypothetical(tracker, args['suppose'])
            copy = hypothetical(tracker, args['suppose'], close=True)[0] if open_end else note_on
            open_end = False
        except InputError as e:
            raise FormulaError(str(e), example=suppose_example(tracker)) from None
        _validate(copy, args, op)
        teams = why_not and teams_wanted(tracker)
        try:
            outcomes = endings.single(tracker, args['suppose'], h, why_not)
        except InputError as e:
            raise FormulaError(str(e), example=suppose_example(tracker)) from None
        tracker = copy
    else:
        note_on = tracker
        _validate(tracker, args, op)
        teams = why_not and teams_wanted(tracker)
    # the what-if note is about the whole answer, outcomes included: the facts and the supposed events, the game not
    # required to go on after the last one (note_on)
    head = ask_head(tracker, args, op, purpose, decision, h, supposed, note_on=note_on)
    if outcomes and outcomes[0] and ends_everywhere(tracker):
        return {**head, **ended_body(tracker, outcomes, MAX_ANSWER - _size(head))}
    return {**head, **answer_body(tracker, args, op, h, open_end, why_not, MAX_ANSWER - _size(head), outcomes, teams)}


def _validate(tracker, args, op):
    """The question's formula, or its which list and condition, read on `tracker` without touching its solver (the
    answer then asks a few questions of the seat's facts before anything else); raises FormulaError."""
    r = tracker.correct
    if op == 'which':
        which_atoms(args['which'], tracker.players, r.alive, r.night)
        cond = args.get('condition', args.get('formula'))
        if cond is not None:
            parse(cond, tracker.players, r.night)
    else:
        parse(args['formula'], tracker.players, r.night)


GAME_ENDS = ('the game ends in every world after the supposed events (outcomes says how), so no world goes on for the '
             'question to be asked about')


def ends_everywhere(copy):
    """Whether no world goes on after the supposed events of `copy` (a closed hypothetical copy): two players are
    left after the last supposed death, or the facts with the game going on admit no world."""
    r = copy.correct
    return getattr(copy, 'game_over', False) or not r.f.solve(copy._base(r, None))


def ended_body(tracker, outcomes, limit):
    """The answer when the game ends in every world: the outcomes alone, shortened like any families."""
    out = {}
    places = []
    _add_outcomes(out, places, outcomes)
    out['note'] = GAME_ENDS
    for pl in places:
        _set_teams(pl, tracker)
    if places and not fit(out, places, tracker, limit):
        shrink(out, places, tracker, limit)
    return fit_teams(_clean_teams(out), limit)


def _size(obj):
    return len(json.dumps(obj))


def ask_head(tracker, args, op, purpose, decision, h, supposed, note_on=None):
    """The first fields of an answer: the purpose (and for_decision) echoed, the question as read, the supposed events
    in words, the what-ifs with the claims they take as honest, and the what-if note, computed on `note_on` (the
    copy whose worlds the whole answer covers, outcomes included) or on `tracker`."""
    if op == 'which':
        r = tracker.correct
        cond = args.get('condition', args.get('formula'))
        _, words = which_atoms(args['which'], tracker.players, r.alive, r.night)
        asked = 'which: ' + '; '.join(words) + (f' (where {render(parse(cond, tracker.players, r.night))})'
                                                if cond is not None else '')
        cut = ' ... (long question, cut)'
    else:
        asked = f'{op}: {render(parse(args["formula"], tracker.players, tracker.correct.night))}'
        cut = ' ... (long formula, cut)'
    if len(asked) > MAX_ECHO:
        asked = asked[:MAX_ECHO - 25] + cut
    head = {**purpose_echo(purpose, decision), 'asked': asked}
    head['supposed'] = supposed if supposed is not None else NONE_GIVEN  # stated also when none
    head.update(honesty_fields(tracker, _honesty(tracker, h)))
    note = what_if_note(note_on or tracker, _honesty(tracker, h))
    if note:
        head['note_on_what_ifs'] = note
    return head


def _add_outcomes(out, places, outcomes):
    """The outcomes of the supposed deaths (endings.single: entries and the places of their families), added to
    the answer `out` with their note; their families join `places`, so that a long answer shortens them like the rest."""
    if not outcomes or not outcomes[0]:
        return
    from .endings import NOTE_OUTCOMES
    out['outcomes'] = outcomes[0]
    out['note_on_outcomes'] = NOTE_OUTCOMES
    places += outcomes[1]


def answer_body(tracker, args, op, h, open_end, why_not, limit=MAX_ANSWER, outcomes=None, teams=None):
    """The answer after its head (ask_head): the verdict or the combinations, the stories, the world shown and the
    notes, kept within `limit` characters (fit). `outcomes`: endings.single's (entries, places). `teams`: whether evil
    teams are named (teams_wanted of the seat's own tracker; by default of `tracker`)."""
    teams = why_not and (teams_wanted(tracker) if teams is None else teams)
    if op == 'which':
        return _which_body(tracker, args, h, open_end, why_not, limit, outcomes, teams)
    res = evaluate(tracker, args['formula'], h, why_not=why_not, teams=teams)
    if not res['consistent']:
        return {'consistent': False, **contradiction(res['conflicts'])}
    p, c = res['possible'], res['certain']
    verdict = VERDICTS['certain' if c else 'contingent' if p else 'impossible']
    out = {op: res[op], 'verdict': verdict}
    ex = res.get('explain')
    places = []
    if ex:
        every = every_text(tracker, ex['forced'], ex['every'])
        if every:
            out['in_every_world'] = every
        tms, side_teams = ex.get('teams') or {}, {}
        if 'holds' in ex:
            for side, key in (('holds', 'holds_if'), ('fails', 'fails_if')):
                st = ex['state'][side]
                out[key] = family_text(tracker, ex[side], beyond=bool(ex['forced']), state=st)
                places.append({'box': out, 'key': key, 'data': ex[side], 'beyond': bool(ex['forced']), 'state': st,
                               'limit': None, 'note': True, 'count': True})
                if side in tms:  # the side's teams its stories do not name
                    places[-1]['teams'] = {'box': side_teams, 'key': side, 'all': tms[side], 'state': st}
        for side, tm in tms.items():  # a side shown without stories (the only possible one): every team named
            if 'holds' not in ex:
                side_teams[side] = other_teams_text(tracker.players, tm, set())
        if tms:
            out['other_teams'] = side_teams
        if ex['every'] is not None and isinstance(out.get('in_every_world', {}).get('stories'), (list, dict)):
            places.append({'box': out['in_every_world'], 'key': 'stories', 'data': ex['every'],
                           'beyond': bool(ex['forced']), 'state': 'switch', 'limit': None, 'note': False,
                           'count': True})
    if op == 'possible' and p:
        out['example_world'] = res['example']
    if op == 'certain' and not c:
        out['counterexample'] = res['counterexample']
    part = res.get('if_part') or {}
    if op == 'possible' and p and part.get('holds_in_example') is False:
        out['note'] = ('possible only because the "if" part can be false (it is false in the example world). '
                       'In no possible world are the "if" part and the "then" part both true; to ask "if A, '
                       'could B be true?" use possible with {"and": [A, B]}.')
    if op == 'certain' and c and part.get('possible') is False:
        out['note'] = 'certain only vacuously: the "if" part is impossible, so nothing follows from it.'
    _add_outcomes(out, places, outcomes)
    if open_end:
        out['note_on_supposed'] = OPEN_END
    if res.get('budget_hit'):
        out['note_on_bound'] = BOUND_NOTE
    for pl in places:
        _set_teams(pl, tracker)
    if places and not fit(out, places, tracker, limit):  # too long: the longest lists become summaries, ...
        shrink(out, places, tracker, limit)               # then lose in_some_story, then the stories (marks stay)
    return fit_teams(_clean_teams(out), limit)


def fit_teams(out, limit):
    """The last step of fitting: when the answer is still longer than `limit` with every story left out, every
    list of teams keeps the same largest number of names that fits, each shortened box saying how many it left out
    (stories.cut_teams). Returns the answer."""
    if _size(out) <= limit:
        return out
    import copy as _copy
    longest = max([len(v) for k, v in _team_lists(out) if k.endswith(DEMON_WITH)] + [0])
    base = _copy.deepcopy(out)
    for n in range(longest - 1, -1, -1):
        trial = _copy.deepcopy(base)
        cut_teams(trial, n)
        if _size(trial) <= limit or n == 0:
            out.clear()
            out.update(trial)
            break
    return out


def _team_lists(node):
    """Every (key, value) pair in an answer, depth first (for fit_teams)."""
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _team_lists(v)
    elif isinstance(node, list):
        for v in node:
            yield from _team_lists(v)


def teams_wanted(tracker):
    """Whether answers name evil teams: not when the seat's own facts already fix the whole evil team (an evil
    seat knows its team), since every world then has that team."""
    from .stories import demon_label_lits
    r = tracker.correct
    key = (len(tracker.events), r.night)
    cached = getattr(tracker, '_teams_fixed', None)
    if cached is not None and cached[0] == key:
        return not cached[1]
    f = r.f
    g = _Gates(f)
    try:
        a = tracker._base(r, None) + [g.act]
        demon, fixed = demon_label_lits(r, g), False
        if f.solve(a):
            m = f.model
            d = next((s for s in range(r.n) if f.true(demon[s], m)), None)
            if d is not None:
                cube = [r.E[s] if f.true(r.E[s], m) else neg(r.E[s]) for s in range(r.n)] + [demon[d]]
                fixed = not f.solve(a + [neg(g.AND(cube))])
    finally:
        g.close()
    tracker._teams_fixed = (key, fixed)
    return not fixed


def _set_teams(pl, tracker):
    """A place's other_teams, from what its family shows now (a list names the teams of its stories, a summary
    those its forced line names, a mark alone none); written into the place's teams box, or removed when every team of
    the row is named there."""
    tm = pl.get('teams')
    if not tm:
        return
    shown = pl['box'][pl['key']]
    data = pl['data'] if isinstance(shown, list) else (pl.get('summary_data') or pl['data'])
    players = pl.get('tracker', tracker).players
    text = other_teams_text(players, tm['all'], named_teams(tm['all'], tm['state'], players, shown, data,
                                                            tm.get('atoms')))
    if text:
        tm['box'][tm['key']] = text
    else:
        tm['box'].pop(tm['key'], None)


def _clean_teams(out):
    """Drop empty other_teams boxes (every team of every row named by the rows themselves)."""
    if isinstance(out.get('other_teams'), dict):
        out['other_teams'] = {k: v for k, v in out['other_teams'].items() if v}
        if not out['other_teams']:
            del out['other_teams']
    for e in out.get('outcomes') or []:
        if isinstance(e, dict) and 'other_teams' in e and not e['other_teams']:
            del e['other_teams']
    return out


def _renew(tracker, pl, data, why, trimmed=False):
    """Replace a place's family by its summary of `data` with the mark (why it is shortened, and its state); a place
    may carry its own tracker (an outcome's family, named as on the copy it was computed on). The place's other_teams
    follow what the family now shows."""
    pl['box'][pl['key']] = family_text(pl.get('tracker', tracker), data, beyond=pl['beyond'], note=pl['note'],
                                       count=pl['count'], state=pl['state'], why=why, limit=pl['limit'],
                                       trimmed=trimmed)
    pl['why'], pl['trimmed'], pl['summary_data'] = why, trimmed, data
    _set_teams(pl, tracker)


def fit(out, places, tracker, limit=MAX_ANSWER):
    """Keep the answer `out` within `limit` characters: while it is longer, the longest listed family among `places`
    (dicts: box, key, data, beyond, state, limit, note, count) whose summary is shorter is replaced by that summary,
    marked as summarised to keep the answer short (with its state: possible with no switch or only with one), never by
    a part of its list. Returns whether it fits."""
    tried = set()
    while _size(out) > limit:
        cands = [p for p in places if p['data']['listed'] and len(p['data']['stories']) > 1
                 and isinstance(p['box'][p['key']], list) and id(p) not in tried]
        if not cands:
            return False
        pl = max(cands, key=lambda p: _size(p['box'][p['key']]))
        tried.add(id(pl))
        before, total = pl['box'][pl['key']], _size(out)
        _renew(tracker, pl, summarised(pl['data']), 'length')
        if _size(out) >= total:  # (a short list can be shorter than its summary, with the teams it names)
            pl['box'][pl['key']] = before
            for k in ('why', 'trimmed', 'summary_data'):
                pl.pop(k, None)
            _set_teams(pl, tracker)
    return True


def shrink(out, places, tracker, limit=MAX_ANSWER):
    """When summaries alone do not fit: the summaries lose in_some_story, longest first, each saying so in
    its mark; then, while the answer is still too long, the longest family is replaced by its mark alone ("stories left
    out to keep the answer short; possible ..."), one at a time. The marks are never dropped. Returns None (it fits
    after fit), 'trimmed', 'some dropped' or 'dropped' (every family is a mark; the answer may still be too long)."""
    if _size(out) <= limit:
        return None
    for pl in places:  # the summaries the data made (more than the limit of stories, or the bound) are known by now
        if isinstance(pl['box'][pl['key']], dict) and 'why' not in pl:
            pl['why'], pl['trimmed'] = None, False
            pl['summary_data'] = pl['data'] if not pl['data']['listed'] else summarised(pl['data'])
    trim = sorted((p for p in places if isinstance(p['box'][p['key']], dict) and 'in_some_story' in p['box'][p['key']]),
                  key=lambda p: -len(p['box'][p['key']]['in_some_story']))
    for pl in trim:
        if _size(out) <= limit:
            return 'trimmed'
        _renew(tracker, pl, pl['summary_data'], pl['why'], trimmed=True)
    done = 'trimmed'
    while _size(out) > limit:
        rest = [p for p in places if p['box'][p['key']] != {'shortened': short_mark('dropped', p['state'], p['limit'])}]
        if not rest:
            return 'dropped'
        pl = max(rest, key=lambda p: _size(p['box'][p['key']]))
        pl['box'][pl['key']] = {'shortened': short_mark('dropped', pl['state'], pl['limit'])}
        _set_teams(pl, tracker)
        done = 'some dropped'
    if all(p['box'][p['key']] == {'shortened': short_mark('dropped', p['state'], p['limit'])} for p in places):
        return 'dropped'
    return done


def _which_body(tracker, args, h, open_end, why_not, limit=MAX_ANSWER, outcomes=None, teams=False):
    cond = args.get('condition', args.get('formula'))
    res = evaluate_which(tracker, args['which'], cond, h, why_not, teams=teams)
    if not res['consistent']:
        return {'consistent': False, **contradiction(res['conflicts'])}
    combos, texts = res['combos'], res['atoms']
    out = {}
    room = limit - (_size({'note_on_supposed': OPEN_END}) if open_end else 0) - (  # the notes added at the end
        _size({'note_on_bound': BOUND_NOTE}) if res.get('budget_hit') else 0)
    every = every_text(tracker, res.get('forced'), res.get('every')) if why_not else None
    places = []
    if every:
        out['in_every_world'] = every
        if res.get('every') is not None:  # its summary can be shortened too
            places.append({'box': every, 'key': 'stories', 'data': res['every'], 'beyond': bool(res.get('forced')),
                           'state': 'switch', 'limit': None, 'note': False, 'count': True})
    if not combos:
        out['combinations'] = 0
        _add_outcomes(out, places, outcomes)
        out['note'] = 'no world fits the condition'
    elif res['listed']:  # every combination named, with its state; stories up to WHICH_LIMIT combinations
        out['combinations'] = len(combos)
        rows = []
        beyond = bool(res.get('forced'))
        tms, story_data = res.get('teams'), res.get('stories')
        for k, c in enumerate(combos):
            row = {'true': [t for t, v in zip(texts, c) if v]}
            if why_not:
                st = res['states'][k]
                tm = None if tms is None else {'box': row, 'key': 'other_teams', 'all': tms[k], 'state': st,
                                               'atoms': atoms_naming(res['hyps'], c)}
                if story_data is not None:
                    row['stories'] = family_text(tracker, story_data[k], beyond=beyond, note=False, count=False,
                                                 state=st, limit=WHICH_STORIES)
                    places.append({'box': row, 'key': 'stories', 'data': story_data[k], 'beyond': beyond,
                                   'state': st, 'limit': WHICH_STORIES, 'note': False, 'count': False, 'teams': tm})
                else:
                    row['stories'] = {'shortened': short_mark('rows', st, WHICH_LIMIT)}
                    if tm:
                        row['other_teams'] = other_teams_text(tracker.players, tm['all'], named_teams(
                            tm['all'], st, tracker.players, atoms=tm['atoms']))
                        if not row['other_teams']:
                            del row['other_teams']
            rows.append(row)
        out['answers'] = rows
        _add_outcomes(out, places, outcomes)
        if why_not:
            for pl in places:
                _set_teams(pl, tracker)
            out['note'] = WHICH_SUMMARY if story_data is not None else WHICH_ROWS.format(limit=WHICH_LIMIT)
            done = None if fit(out, places, tracker, room) else shrink(out, places, tracker, room)
            if done == 'dropped':
                out['note'] = WHICH_DROPPED
            elif story_data is not None and not any(isinstance(row['stories'], dict) for row in rows):
                del out['note']
            if _size(out) > room and all(isinstance(r.get('stories'), dict) and set(r['stories']) == {'shortened'}
                                         for r in rows):  # every mark keeps its state; the note says why, once
                for r in rows:
                    r['stories'] = {'shortened': r['stories']['shortened'].rpartition('; ')[2]}
                out['note'] = WHICH_STATES if story_data is not None else WHICH_ROWS.format(limit=WHICH_LIMIT)
            if _size(out) > room:  # even the marks do not fit: the team lists shortened, with how many are left out
                fit_teams(_clean_teams(out), room)
            if _size(out) > room:  # still: the first combinations, and how many are left out
                _cut_rows(out, out['answers'], res, texts, room)
    else:
        out['combinations'] = (len(combos) if res['complete'] else f'more than {WHICH_CAP}' if res['bound'] == 'cap'
                               else f'at least {len(combos)} (the count stopped at the tool\'s bound)')
        out['true_in_all'] = [texts[i] for i in res['true_in_all']]
        out['false_in_all'] = [texts[i] for i in res['false_in_all']]
        _add_outcomes(out, places, outcomes)
        out['note'] = WHICH_NARROW
        if places and not fit(out, places, tracker, room):
            shrink(out, places, tracker, room)
    if places and _size(out) > room and not fit(out, places, tracker, room):  # e.g. no combination, a long
        shrink(out, places, tracker, room)                                   # in_every_world
    if open_end:
        out['note_on_supposed'] = OPEN_END
    if res.get('budget_hit'):
        out['note_on_bound'] = BOUND_NOTE
    return _clean_teams(out)


WHICH_ROWS = ('every combination is listed with its state; with more than {limit} combinations their stories are not '
              'searched: to see a combination\'s stories, ask possible with it as the formula')


def _cut_rows(out, rows, res, texts, room):
    """When the combinations do not fit even with their stories left out, the first ones in the order of the list
    are kept and the answer says how many are left out (and how many evil teams occur only in those); true_in_all and
    false_in_all cover them all."""
    n = len(rows)
    out['true_in_all'] = [texts[i] for i in res['true_in_all']]
    out['false_in_all'] = [texts[i] for i in res['false_in_all']]
    tms = res.get('teams')
    keep = n
    while keep > 0:
        keep -= 1
        out['answers'] = rows[:keep]
        left = ''
        if tms:
            shown = set().union(*[set(tm['teams']) for tm in tms[:keep]]) if keep else set()
            only = set().union(*[set(tm['teams']) for tm in tms[keep:]]) - shown
            left = f'; {len(only)} evil teams occur only in those' if only else ''
        out['shortened'] = (f'{keep} of {n} combinations listed, the first in the order of your list; the other '
                            f'{n - keep} are left out to keep the answer short{left}: add a condition to see them')
        if not keep:
            out.pop('note', None)  # (it is about the rows' stories)
        if _size(out) <= room:
            return


BOUND_NOTE = ('the tool stopped searching at its bound of ' + Budget().text() + ' for this answer; what it could not '
              'finish is given as a count ("at least ...") or not given')


def summarised(data):
    """A listed family as a summary (no solver needed: the list is complete): the switches in some story (their union,
    exact), the switches in every story and what is forced in every one of them."""
    stories = data['stories']
    occurs = {k for s in stories for k in s['keys']}
    common = set(stories[0]['keys']) if stories else set()
    for s in stories[1:]:
        common &= set(s['keys'])
    lines = [s['line'] for s in stories]
    forced = None
    if lines and all(x is not None for x in lines):
        evil = [p for p in lines[0]['evil'] if all(p in x['evil'] for x in lines)]
        demon = lines[0]['demon'] if all(x['demon'] == lines[0]['demon'] for x in lines) else None
        forced = {'evil': evil, 'demon': demon, 'team_complete': all(x['team_complete'] for x in lines),
                  'some_evil': all(x['some_evil'] for x in lines)}
    abss = [s.get('abs') for s in stories]
    forced_abs = None  # the whole evil team when every story names the same one (named_teams)
    if abss and all(a is not None for a in abss):
        same = all(a[0] == abss[0][0] and a[2] for a in abss)
        forced_abs = (frozenset.intersection(*[a[0] for a in abss]),
                      abss[0][1] if all(a[1] == abss[0][1] for a in abss) else None, same)
    return {'count': len(stories), 'complete': True, 'bound': None, 'listed': False,
            'occurs': sorted(occurs, key=lambda k: (k[1], KINDS.index(k[0]), k[2:])), 'occurs_complete': True,
            'common': [k for k in stories[0]['keys'] if k in common] if stories else [], 'forced': forced,
            'forced_abs': forced_abs}


def contradiction(conf):
    """The answer's fields when no world fits the facts with the players named as assumed: 'not_all_honest', the
    groups of those players (up to GROUP_SIZE, each minimal, in seat order) who cannot all be as assumed
    (tracker.honesty_conflicts), every one of them or, above GROUPS_SHOWN, their number, and a note."""
    tail = ' Every formula would count as certain and none as possible, so no answer is given.'
    if not conf.get('facts_consistent'):
        return {'note': 'No world fits what you have seen, even with no claim counted (please report this).' + tail}
    if not conf['groups']:
        return {'note': 'No world fits what you have seen with the players you named as you assumed, and no group of '
                        f'{GROUP_SIZE} or fewer of them conflicts: {GROUP_SIZE + 1} or more of them cannot all be as you '
                        'assumed. Name fewer players.' + tail}
    if conf['more']:
        return {'not_all_honest': f'{len(conf["groups"])} groups of up to {GROUP_SIZE} players (too many to list)',
                'note': 'No world fits what you have seen with the players you named as you assumed: name fewer '
                        'players.' + tail}
    return {'not_all_honest': conf['groups'],
            'note': ('No world fits what you have seen with the players you named as you assumed. In each group of '
                     'not_all_honest at least one player cannot be as you assumed: drop one player of each group from '
                     'assume_honest or honest_if_good.' + tail)}


def ask_text(tracker, args):
    """The text the player sees for one ask call: the answer as JSON, or 'Error: ...'."""
    try:
        return json.dumps(run_ask(tracker, args))
    except InputError as e:
        example = getattr(e, 'example', None)
        return f'Error: {e}' + (f'. Example of a valid ask call: {json.dumps(example)}' if example else '')


# ---- tool specification -----------------------------------------------------------------------------------------
def ask_examples(hg='Ellis', ah='Gray', executed='Casey', dies='Alex'):
    """The worked examples of the ask tool, as (note, call): one per kind of call (possible, certain, which, suppose),
    then one with the what-ifs. The description shows the first four under "Examples" (each call's purpose says what it
    asks; a note follows where the form needs one) and the last in the paragraph on the what-ifs. `hg` is the player
    read as honest if good in the certain example, `ah` the player assumed honest in the what-if example (never the
    seat itself: ask_spec picks other players for the seats with those names). `executed` and `dies`: the players the
    look-ahead example supposes executed and dying at night, never the seat itself either (a seat that dies is told
    nothing, so the example would be refused for that seat)."""
    return [
        ('(a conditional possibility is an "and")',
         {'purpose': 'Could Casey be the Demon if Blair was poisoned on night 2?', 'operator': 'possible',
          'formula': {'and': [{'seat': 'Blair', 'poisoned': True, 'night': 2}, {'seat': 'Casey', 'demon': True}]}}),
        ('', {'purpose': f'If {hg} is good, must Frankie be evil?', 'operator': 'certain',
              'formula': {'implies': [{'seat': hg, 'alignment': 'good'}, {'seat': 'Frankie', 'alignment': 'evil'}]}}),
        ('', {'purpose': 'Which evil teams are still possible?', 'operator': 'which',
              'which': [{'seat': 'each', 'alignment': 'evil'}]}),
        ('', {'purpose': 'What would each Empath number of mine mean after this?',
              'operator': 'which', 'which': [{'seat': 'each', 'alignment': 'evil'}],
              'suppose': [{'executed': executed}, {'game_goes_on': True}, {'my_info': {'number': 'each'}},
                          {'dies_at_night': dies}, {'game_goes_on': True}]}),
        (f'testing {ah}\'s story before a vote on Drew, with {ah} assumed honest and every other claim taken as honest '
         'if its player is good:',
         {'purpose': f'If {ah} is honest, must Drew be the Demon?', 'for_decision': 'vote: yes on Drew',
          'operator': 'certain', 'assume_honest': [ah], 'honest_if_good': 'all',
          'formula': {'seat': 'Drew', 'demon': True}}),
    ]


ASK_EXAMPLES = ask_examples()

# The description is ordered so that what a player needs to write a call comes first (the operators and arguments, the
# formula's atoms and connectives, which with its templates, suppose with its events and their order, one example of
# each kind of call), then the what-ifs, then how to read an answer, then the limits. Claude Code has been seen to cut
# this description at 4,096 characters, so every call form ends before character 4,000 at 7 players (a test checks it).
ASK_CALL = (
    'Ask a question written as a logical formula: "purpose" (required, first: one plain sentence saying what you want '
    'to find out); "operator" (required): "possible" = true in at least one world still possible, "certain" = true in '
    'every such world, "which" = which combinations of the atoms you list are still possible; then "formula" '
    '(possible, certain) or "which" and an optional "condition" (which); optional: "suppose", the what-ifs '
    '"honest_if_good" (names, or "all") and "assume_honest" (names), "for_decision".\n')
ASK_VOCABULARY = (
    '"formula" is JSON. Atoms, for a player X and a character C: {"seat": X, "demon": true} (X is the Demon now, '
    'alive); {"seat": X, "character": C} (X is C now; a Minion who became the Imp is the Imp); {"seat": X, '
    '"not_character": C}; {"seat": X, "alignment": "good"} or "evil"; {"seat": X, "drunk": true} (X is the Drunk); '
    '{"seat": X, "poisoned": true, "night": n} (poisoned for night n\'s information and day n); {"seat": X, '
    '"sober": true} (never the Drunk and never the Poisoner\'s target so far); {"in_play": C} (C was dealt to some '
    'player at the start, even one now dead or now the Imp; whether a living player has C now: {"seat": X, '
    '"character": C}; "value": false for not dealt). false in place of true negates an atom. Connectives, nested freely: {"and": [F, ...]}, {"or": [F, ...]}, {"not": F}, '
    '{"implies": [F, G]} (if F then G), {"iff": [F, G]}, {"at_least": k, "of": [F, ...]}, {"at_most": k, "of": [...]}, '
    '{"exactly": k, "of": [...]}.\n')
ASK_WHICH = (
    'With "operator": "which", "which" is a list of atoms; the answer lists every combination of their truth values '
    'still possible ("true": the atoms true in it; the others are false), in the order of your list{stories}; '
    '"condition" (a formula) keeps only the worlds where it holds. In an atom, "each" (or "each living") in place of a '
    'player, or "each" (or "each Townsfolk", "each Outsider", "each Minion") in place of a character, stands for one '
    'atom per player or character: [{{"seat": "each", "alignment": "evil"}}] lists the possible evil teams, '
    '[{{"seat": "{ch}", "character": "each"}}] the characters {ch} can be.\n')
ASK_SUPPOSE = (
    '"suppose" (any operator): events you suppose happen next, in order, asked on a copy (your tracker does not '
    'change); each an object with one key: {"executed": X} or {"no_execution": true} (how today ends; while today is '
    'on, one comes before any night event); {"my_info": {...}} (your own information in the coming night: your '
    'character\'s result fields, e.g. {"number": 1}; one per night, before the event that ends it); {"dies_at_night": '
    'X} or {"nobody_dies_at_night": true} (the coming night\'s death, or none, which ends the night); {"claim": {"seat": '
    'X, ...}} (a new claim, as in add_claims, anywhere); {"game_goes_on": true}. After a supposed death, "outcomes" '
    'shows how the game can end there, unless game_goes_on comes next; later events and the rest of the answer cover '
    'the worlds where it goes on. {"executed": [X, Y, "nobody"]} or {"executed": "each"} (every living player) '
    'compares those executions. "each" as one value of a my_info or claimed result asks for every value it can take; '
    'one "each" or list per question.\n')
ASK_WHAT_IFS = (
    'What-ifs, set in the call, never in the formula. Each claim on file may be false: an evil player\'s lie, or a '
    'good player\'s bluff; the what-ifs rule bluffs or lies out for the players they name. "honest_if_good" (a list of '
    'names, or "all") counts the claims of those players as honest reports in every world where that player is good, '
    'which rules out their bluffs; "assume_honest" (a list of '
    'names) counts them as honest reports in every world, so a player who claims a good character is then good. An '
    'honest report is what the player was shown: an ability result counts only if its player was also sober and '
    'healthy that night. The answer names the claims a what-if takes as honest ("taken_as_honest", '
    '"taken_as_honest_if_good"), and "note_on_what_ifs" a player whom honest_if_good alone makes evil, because their '
    'own claims cannot all be honest reports. Example, {question} {call}\n')
ASK_READ_ANSWER = (
    'Reading an answer. It follows from the rules, what you saw, and the claims on file, and repeats your purpose, your '
    'question and the events supposed ("supposed") in words. "verdict" says which of the three holds (certain / possible '
    'but not certain / impossible): not certain does not mean impossible. A true "possible" shows an example world '
    'where the formula holds, a failed "certain" a counterexample world where it fails: one world, chosen in a fixed '
    'order, not a typical one; each world lists the claims on file that are false in it, as a lie or as an honest '
    'report of a wrong result. If that world is not what you meant, the formula says something else. When no world '
    'fits your what-ifs, the answer lists the groups of the players you named that cannot all be as you assumed. With '
    '"each", "without_the_result" is the answer without that result, and "case_split" groups the values by what they '
    'change in it: which combinations (or sides) become impossible, or possible only with a switch, or keep their state '
    'with other stories (given), and which evil teams inside them it rules out or makes need a switch '
    '(teams_now_...). After a supposed death not followed by game_goes_on, "outcomes" gives the ways the '
    'game can end there (who wins), each with its stories, and the ways it goes on, each with its state: the Saint, the '
    'Scarlet Woman, the Mayor and an Imp passing the role on make the ending depend on the world. With a list of '
    'executions, "compare" gives each option\'s outcomes, with the rows of your question in which the game ends there, '
    'and then the rows where it goes on, by state only; a row whose atoms do not name its evil teams gives them, by '
    'state, in place of its state; in_every_world says once what every world needs, and "possible with no switch '
    'beyond in_every_world" marks a row that needs nothing more. Every possible evil team (the Demon and the other evil '
    'players) is named: a row, side or end of the game whose stories or atoms do not name all its teams with their '
    'state lists the others in "other_teams", by state, each Demon with its partners ({"Gray (Demon) with": ["Casey", '
    '"Drew"]}: two teams). The answer states its what-ifs and supposed events, "none" when not given.\n')
ASK_STORIES = (
    'For a formula that is possible but not certain, "holds_if" and "fails_if" list the stories under which it is true '
    'and under which it is false. A story is a set of switches under which that side can hold, none of which can be '
    'left out; a switch is a good player\'s bluff in a given claim, a player being the Drunk or poisoned on night n where '
    'it affected a result or an ability, the Spy or the Recluse registering as what they are not where a result could '
    'not have been shown otherwise, or the Fortune Teller\'s red herring where a yes needed it. An evil player\'s lie is '
    'no switch: an evil player\'s claims carry no weight, however many there are. Every story is listed, in seat order, '
    'none ranked above another; "with no bluff, drunkenness, poisoning, misregistration or red herring" is the story '
    'with no switch. A side that needs a switch is still possible: these are normal events in a game with a Drunk, a '
    'Poisoner, a Spy, a Recluse or a Fortune Teller, and "possible only with a switch" says nothing about how likely it '
    'is. After each story comes what is forced in every world of it: which players '
    'must be evil, so that their claims carry no weight, and the Demon now if it is fixed; or "nothing more is forced" '
    '(players evil in every world are not repeated); "the rest of the evil team is open" means other players may be '
    'evil there. A story allows that side and does not force it (a poisoned player may still have been shown the '
    'truth). After a Drunk or a poisoning, a story says whether that player\'s reports are true in all, some or none of '
    'its worlds. "in_every_world", shown with any verdict, names the switches on in every world ("always") and, when '
    'every world needs one, the stories of every world.\n')
ASK_LIMITS = (
    'Limits. "which" takes at most {atoms} atoms; every combination is listed, with its stories up to {limit} '
    'combinations and with its state alone above; when the names do not fit, the first are listed and the answer says '
    'how many are left out; above {cap}, only their number and the atoms true in all and false in all: add a '
    'condition. A row with more than {teams} evil teams names none and says so.{stories} "suppose" takes at most {events} '
    'events and one "each" or list of executions, whose values or options are checked within {split:g} seconds (any '
    'not reached are listed as not_computed).')
ASK_LIMITS_STORIES = (
    ' When a side has more than {story_limit} stories, the answer gives instead their number, the switches in at least '
    'one of them ("in_some_story": what they can involve, not how often or how likely), the switches in every one of '
    'them and what is forced on that side: narrow the question. A combination of which with more than {which_stories} '
    'stories is summarised the same way, without their number ("in_every_story" only if some switch is in all). A long '
    'answer summarises its longest lists the same way; every summary starts with "shortened", saying why, and whether '
    'that side or combination is possible with no switch or only with one.')


def ask_description(names=('Ellis', 'Gray', 'Drew', 'Casey', 'Alex')):
    """The ask tool's description. `names`: the players of the examples read as honest if good and assumed honest, the
    player whose characters the which example lists, and the players the look-ahead example supposes executed and
    dying."""
    which = ASK_WHICH.format(stories=', each with its stories (below)', ch=names[2])
    examples = ask_examples(*names[:2], executed=names[3], dies=names[4])
    what_if_q, what_if = examples[-1]
    from .case_split import SPLIT_SECONDS
    from .stories import TEAM_CAP
    limits = ASK_LIMITS.format(atoms=WHICH_ATOMS, limit=WHICH_LIMIT, cap=WHICH_CAP, teams=TEAM_CAP, events=MAX_SUPPOSED,
                               split=SPLIT_SECONDS, stories=(
        ASK_LIMITS_STORIES.format(story_limit=STORY_LIMIT, which_stories=WHICH_STORIES)))
    return (ASK_CALL + ASK_VOCABULARY + which + ASK_SUPPOSE + 'Examples:\n'
            + ''.join(json.dumps(a) + (f' {q}' if q else '') + '\n' for q, a in examples[:-1])
            + ASK_WHAT_IFS.format(question=what_if_q, call=json.dumps(what_if))
            + ASK_READ_ANSWER + ASK_STORIES + limits)


ASK_DESCRIPTION = ask_description()


def ask_spec(players=None, me=None):
    """The `ask` tool in the format of tracker.claim_tool_specs (name, description, input_schema). With the game's
    players, their names and the characters are listed, so the definition is fixed for a whole game. The examples
    never name the seat itself as a player whose claims count."""
    names = example_names(players, me, ('Ellis', 'Gray', 'Drew'), avoid=('Frankie', 'Blair', 'Casey'))
    ahead = [p for p in ('Casey', 'Alex', 'Blair', 'Frankie') + tuple(players or ()) if p != me]  # never the seat
    names = tuple(names) + tuple(dict.fromkeys(ahead))[:2]
    desc = ask_description(names)
    if players:
        desc += f'\nPlayers: {", ".join(players)}. Characters: {", ".join(ALL)}.'
    hg_types = [{'type': 'array', 'items': {'type': 'string'}}, {'type': 'string', 'enum': ['all']}]
    return {'name': 'ask', 'description': desc, 'input_schema': {
        'type': 'object',
        'properties': {
            'purpose': {'type': 'string', 'description': PURPOSE_TEXT},
            'for_decision': {'type': 'string', 'description': FOR_DECISION_TEXT},
            'operator': {'type': 'string', 'enum': list(OPERATORS) + ['which'],
                         'description': '"possible" (true in at least one possible world), "certain" (true in every '
                                        'possible world) or "which" (the possible combinations of the atoms in "which")'},
            'formula': {'type': 'object', 'description': 'With "possible" or "certain": the statement, a JSON formula of '
                                                         'atoms and connectives as described above.'},
            'which': {'type': 'array', 'items': {'type': 'object'},
                      'description': 'With "which": the atoms whose possible combinations you want, templates with '
                                     '"each" allowed, as described above.'},
            'condition': {'type': 'object', 'description': 'With "which", optional: a formula; only the worlds where it '
                                                           'holds count.'},
            'suppose': {'type': 'array', 'items': {'type': 'object'},
                        'description': 'Optional: events you suppose happen next, in order, as described above; asked '
                                       'on a copy, your tracker does not change.'},
            'honest_if_good': {'description': honest_if_good_text(names[0], names[1]) + HONESTY_COMMON,
                               'anyOf': hg_types},
            'assume_honest': {'type': 'array', 'items': {'type': 'string'},
                              'description': assume_honest_text(names[1])}},
        'required': ['purpose', 'operator']}}


def tool_specs(players=None, me=None):
    """The logic tool's tools: ask, then the claim tools (tracker.claim_tool_specs)."""
    from .tracker import claim_tool_specs
    return [ask_spec(players, me)] + claim_tool_specs(players, me)
