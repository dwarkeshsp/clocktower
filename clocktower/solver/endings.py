"""How a supposed death can end the game, and executions compared.

After a supposed execution, a night's death, or a day without execution with three alive, the game ends in some worlds
and goes on in others, as the engine decides it (game.execute, state.check_victory, the Mayor at the end of a day):

    evil wins       the executed player was a working Saint; or only two players are left alive (the Demon alive)
    good wins       no Demon is left alive (the Demon executed, or killed at night, with no Scarlet Woman or Minion to
                    take over); or three are alive, nobody was executed today and a working Mayor lives
    goes on         the dead player was not the Demon; or was, and the Scarlet Woman (by day) or a Minion (at night) is
                    the Demon now; or nobody was executed and no working Mayor lives

Those outcomes depend on the world (the Saint, the Scarlet Woman, the Mayor, an Imp passing the role on, the Drunk and the
Poisoner), so an answer never gives one line per option: it gives each outcome with its worlds, as the rest of the tool
does: with its stories (one question), or with its state, "possible with no switch" or "possible only with a switch", and
the question's rows in its worlds (executions compared). Nothing is ranked or counted, and nothing is recommended.

One question (`single`): at each ending point of the suppose list (suppose.ending_points: a supposed death not followed by
game_goes_on), the outcomes there, each computed on a copy of the tracker with the list cut after that event (the same
call stopped there). The ends of the game get their stories (Diagnosis.data, shortened like every family of an answer,
marks kept); the ways it goes on get their state, since the answer itself is about the worlds where the game goes on
after every supposed event (suppose.hypothetical with close).

Executions compared (`compare`): {"executed": [X, Y, "nobody"]} or {"executed": "each"} (every living player) in place of
one execution; the call is asked once per option, the option written in, and each option shows its outcomes at every
ending point (states, and for each end of the game the question's rows in its worlds) and then, in the worlds where the
game goes on after every supposed event, the question's combinations (or the formula's two sides) with their states, as
a case split shows them. Within COMPARE_SECONDS; the options not reached are listed as not computed. At most one
comparison, or one "each" of a result, per question: a table of options by values would not fit an answer, and each can
be asked apart.

In a comparison, each end of the game lists the question's rows of its worlds ("rows"), read as the game stood when it
ended (demon_atom: "X is the Demon" names the one who was the Demon at the death that ended it); "each living" names the
players living now, in every option. A row whose atoms do not name every evil team of its worlds with its state is given
as its teams grouped by state, the first being the row's state (a comparison shows no stories). What every world of the
position compared needs is shown once (in_every_world), and the states are relative to it: "possible with no switch
beyond in_every_world" (Diagnosis.relative_state) for a row with a world whose switches are exactly one of the minimal
sets of every world. A single question's outcomes name, per end of the game, the teams its stories do not
name (other_teams). A long comparison keeps the names: each option keeps the same number of its first rows and says how
many it leaves out.
"""
from __future__ import annotations

import copy as _copy
import time

from .cnf import neg
from .stories import (STATE_TEXT, TOO_MANY_TEAMS, Budget, Diagnosis, atoms_naming, demon_label_lits, every_text,
                      family_text, forced_text, named_teams, other_teams_text)
from .suppose import (NOBODY, SupposeError, day_over, ending_points, hypothetical, options_index, outcome_lits, read)

COMPARE_SECONDS = 20.0   # seconds for all the options of one comparison (as case_split.SPLIT_SECONDS)
NOTE_OUTCOMES = ('outcomes: after each supposed death not followed by game_goes_on, the worlds where the game ends there, '
                 'by who wins, with their stories, and the ways it goes on, with their state; the rest of the answer is '
                 'about the worlds where the game goes on after every supposed event. A way of ending that is not named '
                 'cannot happen there')
NOTE_COMPARE = ('compare: the same question once per option, the option written in place of the list. For each option, '
                'outcomes gives, after each supposed death not followed by game_goes_on, the ways the game ends there '
                '(who wins: their state, and "rows", the rows of your question in which it ends so, read as the game '
                'stood then) and the ways it goes on (their state); "then" gives the rows where the game goes on after '
                'every supposed event. A row whose atoms do not name its evil teams gives them, by state, in place of '
                'its state. Only states: ask with one option to see the stories. Nothing here says how likely any '
                'world or option is, and nothing is ranked')
COMPARE_TEAMS = ('shortened to fit: each Demon of a row keeps at most its first {n} partners, and a row that lost some '
                 'says how many: compare fewer options, or name more atoms, to see them')
COMPARE_ROWS = ('shortened to fit: each option lists only the first {n} rows of "then" and of each end of the game, in '
                'the order of your list (rows_left_out: how many it leaves out): compare fewer options, or name fewer '
                'atoms, to see them')
COMPARE_WINNERS = ('shortened to fit: too long even with no row: each option\'s outcomes are given by who wins ("good '
                   'wins", "evil wins", "the game goes on"), each with the best state of its ways, and "then" by its '
                   'number of combinations: compare fewer options, or name fewer atoms, to see them')


def _clock():
    return time.perf_counter()


def _mark(state):
    return STATE_TEXT[state]


def with_forced(data, forced):
    """A family's data (Diagnosis.data of an outcome, whose switches leave out those on in every world of the
    question) with those switches put back into every story, so that an outcome's stories read in full."""
    if not forced:
        return data
    d = _copy.deepcopy(data)
    if d.get('listed'):
        for s in d['stories']:
            s['keys'] = list(forced) + [k for k in s['keys'] if k not in forced]
    else:
        if d.get('common') is not None:
            d['common'] = list(forced) + [k for k in d['common'] if k not in forced]
        if d.get('occurs') is not None:
            d['occurs'] = list(forced) + [k for k in d['occurs'] if k not in forced]
    return d


def _point(tracker, sup, events, i, h, stories, budget, omit=None, omit_text=None, teams=False, relative=None,
           forced=True):
    """The outcomes at the ending point i (the list cut after it): (text of the event, [{'text', 'winner', 'state',
    'data' (stories, or None), 'forced' (a forced line, or None), 'teams' (Diagnosis.teams of an end of the game, with
    `teams`), 'lit' (the outcome's literal on the copy)}], the copy), or None when the game cannot end there.
    `relative` (a comparison): states relative to what every world needs (Diagnosis.relative_state)."""
    from .formula import _Gates
    cut = sup[:i + 1]
    om = omit if omit is not None and omit <= i else None
    copy, texts, _ = hypothetical(tracker, cut, omit=om, omit_text=omit_text)
    kind, value = events[i]
    lits = outcome_lits(copy, kind, value)
    if not lits:
        return None
    r = copy.correct
    f = r.f
    g = _Gates(f)
    out = []
    try:
        base = copy._base(r, h)
        dd = Diagnosis(copy, g, base + [g.act], h, budget)
        for text, lit, winner in lits:
            if lit is False:
                continue
            extra = [] if lit is True else [lit]
            st = dd.relative_state(extra, relative)
            if st == 'impossible':
                continue
            data = line = tm = None
            if winner is not None:
                if teams:
                    tm = dd.teams(extra, relative)
                if stories:
                    data = with_forced(dd.data(extra, teams=tm), dd.forced)
                elif forced:
                    summ = dd.summary(extra)
                    line = forced_text(copy, summ['forced']) if summ.get('forced') is not None else None
            out.append({'text': text, 'winner': winner, 'state': st, 'data': data, 'forced': line, 'teams': tm,
                        'lit': lit})
    finally:
        g.close()
    return texts[i], out, copy


def single(tracker, sup, h, why_not, omit=None, omit_text=None):
    """(entries, places): the "outcomes" of one question, one entry per ending point where the game can end, and the
    places (formula.fit) of the families of the ends of the game, so that a long answer shortens them like any family.
    [] when no supposed death is an ending point. An entry's other_teams names, per end of the game, the evil teams of
    its worlds that its stories do not name."""
    from .formula import teams_wanted
    events = read(sup, tracker.players)
    points = [i for i in ending_points(events) if i != omit]
    entries, places = [], []
    if not points:
        return entries, places
    budget = Budget()
    teams = why_not and teams_wanted(tracker)
    for i in points:
        res = _point(tracker, sup, events, i, h, why_not, budget, omit, omit_text, teams=teams)
        if res is None:
            continue
        after, outs, copy = res
        entry, box = {'after': after}, {}
        for it in outs:
            text, st, data, forced = it['text'], it['state'], it['data'], it['forced']
            if it['winner'] is None or data is None:
                entry[text] = _mark(st) if forced is None else {'state': _mark(st), 'forced_in_all': forced}
                continue
            entry[text] = family_text(copy, data, note=False, state=st)
            places.append({'box': entry, 'key': text, 'data': data, 'beyond': False, 'state': st, 'limit': None,
                           'note': False, 'count': True, 'tracker': copy,
                           'teams': None if it['teams'] is None else {'box': box, 'key': text, 'all': it['teams'],
                                                                      'state': st}})
        if any(pl.get('teams') for pl in places if pl['box'] is entry):
            entry['other_teams'] = box
        entries.append(entry)
    return entries, places


def _options(tracker, events, k):
    """The options of the comparison at event k: player names (and NOBODY), "each" as every living player."""
    value = events[k][1]
    if value == 'each':
        r = tracker.correct
        return [p for i, p in enumerate(tracker.players) if i in r.alive]
    return list(value)


def _option_list(sup, k, option):
    sup = _copy.deepcopy(sup if isinstance(sup, list) else [sup])
    sup[k] = {'no_execution': True} if option == NOBODY else {'executed': option}
    return sup


ENDS_TEXT = 'the game ends in every world after these events: no world goes on'


def demon_atom(copy):
    """The atoms' literals of a comparison's rows: as the tracker's, but "X is the Demon" names the Demon of the
    evil team (stories.demon_label_lits): where the game ended with the Demon's death, the one who was the Demon then,
    so that a row in which the game ends reads as the game stood when it ended."""
    r = copy.correct

    def lit(hyp, g):
        if 'demon' in hyp and 'seat' in hyp:
            x = demon_label_lits(r, g)[r.ix[hyp['seat']]]
            return x if hyp['demon'] else neg(x)
        return r.hypothesis(hyp)
    return lit


def _row_value(copy, st, tm, atoms):
    """A row of a comparison: its state; or, when its atoms do not spell out every evil team of its worlds with
    that state (a comparison shows no stories), all its teams grouped by state, the row's state being the first."""
    if tm is None or (tm['complete'] and set(tm['teams']) <= named_teams(tm, st, copy.players, atoms=atoms)):
        return _mark(st)
    if not tm['complete']:
        return {_mark(st): TOO_MANY_TEAMS}
    return other_teams_text(copy.players, tm, set()) or _mark(st)


def _rows(copy, op, args, h, extra, alive, relative, teams):
    """The question's rows in the worlds of `copy` where `extra` holds: {row text: _row_value}, or for formula
    operators also the verdict; the number of combinations and what is true and false in all when they cannot all be
    found; None when no world is there. `teams`: whether evil teams are named (formula.teams_wanted of the seat)."""
    from .formula import WHICH_CAP, evaluate, evaluate_which
    lit = demon_atom(copy)
    if op == 'which':
        res = evaluate_which(copy, args['which'], args.get('condition', args.get('formula')), h, True, Budget(),
                             stories=False, teams=teams, extra=extra, alive=alive, atom_lit=lit, relative=relative)
        if not res['consistent'] or not res.get('combos'):
            return None
        if not res['listed']:
            return {'combinations': f'more than {WHICH_CAP}' if res['bound'] == 'cap' else
                    f'at least {len(res["combos"])} (the count stopped at the tool\'s bound)',
                    'true_in_all': [res['atoms'][i] for i in res['true_in_all']],
                    'false_in_all': [res['atoms'][i] for i in res['false_in_all']]}
        out = {}
        for k, c in enumerate(res['combos']):
            row = ', '.join(x for x, v in zip(res['atoms'], c) if v) or 'no atom true'
            out[row] = _row_value(copy, res['states'][k], res['teams'][k] if teams else None,
                                  atoms_naming(res['hyps'], c) if teams else None)
        return out
    res = evaluate(copy, args['formula'], h, want=(op,), worlds=False, why_not=True, stories=False, all_sides=True,
                   teams=teams, extra=extra, atom_lit=lit, relative=relative)
    if not res['consistent']:
        return None
    ex = res['explain']
    st, tms = ex['state'], ex.get('teams') or {}
    if st['holds'] == 'impossible' and st['fails'] == 'impossible':
        return None
    out = {'verdict': ('impossible' if st['holds'] == 'impossible' else 'certain' if st['fails'] == 'impossible'
                       else 'possible but not certain')}
    for side, text in (('holds', 'the formula is true'), ('fails', 'the formula is false')):
        if st[side] != 'impossible':
            out[text] = _row_value(copy, st[side], tms.get(side), None)
    return out


def _then(copy, op, args, h, alive=None, relative=None, teams=False):
    """The question in the worlds where the game goes on after every supposed event: its rows' states (with
    other_teams, relative to what every world needs)."""
    from .formula import ends_everywhere
    if ends_everywhere(copy):
        return ENDS_TEXT
    r = copy.correct
    if not r.f.solve(copy._base(r, h)):
        return 'no world fits your what-ifs then'
    rows = _rows(copy, op, args, h, [], alive, relative, teams)
    if rows is None:
        return 'no combination is possible then'
    if op != 'which' and set(rows) == {'verdict'}:
        return 'no combination is possible then'
    return rows


def _base_position(tracker, sup, k, h):
    """What every world of the position compared needs: (in_every_world text or None, the minimal switch sets of
    every world, Diagnosis.minimal_sets, or None). The position is the tracker with the supposed events before the
    compared execution, the game going on after them."""
    from .formula import _Gates
    base = tracker
    if k:
        try:
            base = hypothetical(tracker, sup[:k], close=True)[0]
        except SupposeError:
            return None, None
    r = base.correct
    g = _Gates(r.f)
    try:
        a = base._base(r, h)
        if not r.f.solve(a):
            return None, None
        dd = Diagnosis(base, g, a + [g.act], h, Budget())
        data = dd.data(()) if not dd.facts_ok else None
        every = every_text(base, dd.forced, data)
        if every and isinstance(every.get('stories'), list):  # what a long comparison shows instead (_fit_compare)
            from .formula import summarised
            every['_short'] = family_text(base, summarised(data), beyond=bool(dd.forced), note=False, state='switch',
                                          why='length')
        return every, dd.minimal_sets()
    finally:
        g.close()


def compare(tracker, args, op, purpose, decision, h, why_not):
    """The answer of an ask call whose suppose list compares executions (module docstring)."""
    from .formula import MAX_ANSWER, FormulaError, _size, ask_head, suppose_example
    sup = args['suppose'] if isinstance(args['suppose'], list) else [args['suppose']]
    try:
        events = read(sup, tracker.players)
        k = options_index(events)
    except SupposeError as e:
        raise FormulaError(str(e), example=compare_example(tracker)) from None
    options = _options(tracker, events, k)
    r = tracker.correct
    today = not any(kind in ('dies_at_night', 'nobody_dies_at_night') for kind, _ in events[:k])
    if today and day_over(tracker):  # the compared execution would end today, which has ended
        raise FormulaError(f'suppose[{k}]: {"today" if r.night else "the game"} has no execution left to compare: '
                           'today\'s execution, or its end without one, is already on file; compare the executions '
                           'of a later day (after its night) instead', example=compare_example(tracker))
    t0 = _clock()
    budget = Budget()
    alive = set(r.alive)  # "each living" names the players living now, in every option and every row
    from .formula import _validate, teams_wanted
    every = minimal = teams = None
    head_copy, rows, not_computed, refused = None, [], [], []
    for option in options:
        if _clock() - t0 > COMPARE_SECONDS:
            not_computed.append(option)
            continue
        lst = _option_list(sup, k, option)
        try:
            main, texts, _ = hypothetical(tracker, lst, close=True)
        except SupposeError as e:
            refused.append({'option': option, 'does_not_fit': str(e)})
            continue
        if head_copy is None:
            head_copy, head_texts = main, texts
            _validate(main, args, op)  # the question read first, then the queries on the seat's facts
            every, minimal = _base_position(tracker, sup, k, h)
            teams = why_not and teams_wanted(tracker)  # from the seat's own facts
        entry = {'option': texts[k]}
        outs = []
        lev = read(lst, tracker.players)
        for i in ending_points(lev):
            res = _point(tracker, lst, lev, i, h, False, budget, relative=minimal, forced=False)
            if res is None:
                continue
            after, points, cut = res
            e = {'after': after}
            for it in points:
                v = {'state': _mark(it['state'])}
                if it['winner'] is not None:  # an end of the game: the question's rows in its worlds
                    ended = _rows(cut, op, args, h, [] if it['lit'] is True else [it['lit']], alive, minimal,
                                  teams)
                    if ended:  # the rows in which the game ends here, each with its state
                        v['rows'] = ended
                e[it['text']] = v if len(v) > 1 else v['state']
            outs.append(e)
        if outs:
            entry['outcomes'] = outs
        entry['then'] = _then(main, op, args, h, alive, minimal, teams)
        rows.append(entry)
    if head_copy is None:
        raise FormulaError('no option of the comparison fits the game: ' + '; '.join(
            f'{x["option"]}: {x["does_not_fit"]}' for x in refused), example=suppose_example(tracker))
    shown = [t if i != k else _compare_text(tracker, events, k, options) for i, t in enumerate(head_texts)]
    head = ask_head(head_copy, args, op, purpose, decision, h, shown, note_on=_note_on(tracker, sup, k))
    body = {}
    short_every = every.pop('_short', None) if every else None
    if every:  # what every world of the position needs, once; "beyond in_every_world" in the states refers to it
        body['in_every_world'] = every
    body['compare'] = rows
    if refused:
        body['options_that_do_not_fit'] = refused
    if not_computed:
        body['not_computed'] = not_computed
        body['note_on_bound'] = (f'the tool stopped the comparison at its bound ({COMPARE_SECONDS:g} seconds) before the '
                                 'options in not_computed: nothing is said about them; ask with one of them to see it')
    body['note'] = NOTE_COMPARE
    if short_every is not None and _size({**head, **body}) > MAX_ANSWER:  # its stories summarised first
        body['in_every_world']['stories'] = short_every
    _fit_compare(head, body, MAX_ANSWER, _size)
    return {**head, **body}


def _note_on(tracker, sup, k):
    """The copy the what-if note of a comparison is computed on: the supposed events without the compared execution,
    the game not required to go on after the last one; when they do not fit without it, those before it; none: the
    tracker itself."""
    for rest in (sup[:k] + sup[k + 1:], sup[:k]):
        if rest:
            try:
                return hypothetical(tracker, rest)[0]
            except SupposeError:
                continue
    return tracker


def _compare_text(tracker, events, k, options):
    names = [('nobody executed' if o == NOBODY else o) for o in options]
    when = 'today' if not any(kind in ('dies_at_night', 'nobody_dies_at_night') for kind, _ in events[:k]) else \
        'that day'
    return (f'the execution {when} compared: ' + ', '.join(names[:-1]) + (' or ' if len(names) > 1 else '') + names[-1]
            + ' (each in compare)')


def _row_boxes(entry):
    """The row dicts of one option (its "then" and the rows of each end of the game), in order."""
    boxes = []
    for e in entry.get('outcomes', []):
        for v in e.values():
            if isinstance(v, dict) and isinstance(v.get('rows'), dict):
                boxes.append(v['rows'])
    if isinstance(entry.get('then'), dict):
        boxes.append(entry['then'])
    return boxes


def _row_keys(box):
    return [k for k in box if k not in ('verdict', 'combinations', 'true_in_all', 'false_in_all')]


def _fit_compare(head, body, limit, size):
    """Shorten a comparison that is too long, names first: every option keeps the same number of its first rows
    (of "then" and of each end of the game, each row with its state or its teams) and says how many it leaves out; when
    even no row fits, each option's outcomes are given by who wins and its rows by their number."""
    def total():
        return size({**head, **body})
    if total() <= limit:
        return
    from .stories import DEMON_WITH, cut_teams
    longest = max([len(v) for k, v in _pairs(body) if k.endswith(DEMON_WITH) and isinstance(v, list)] + [0])
    keep = _copy.deepcopy(body)
    for n in range(longest - 1, -1, -1):  # first the team lists of the rows, all alike, with how many are left out
        trial = _copy.deepcopy(keep)
        if cut_teams(trial, n):
            trial['shortened'] = COMPARE_TEAMS.format(n=n)
        body.clear()
        body.update(trial)
        if total() <= limit:
            return
    full = [[dict(b) for b in _row_boxes(entry)] for entry in body['compare']]
    most = max([len(_row_keys(b)) for bs in full for b in bs] + [0])
    for n in range(most - 1, -1, -1):
        for entry, boxes in zip(body['compare'], full):
            left = 0
            for box, orig in zip(_row_boxes(entry), boxes):
                keys = _row_keys(orig)
                box.clear()
                box.update({k2: v for k2, v in orig.items() if k2 not in keys or keys.index(k2) < n})
                left += max(0, len(keys) - n)
            if left:
                entry['rows_left_out'] = left
            else:
                entry.pop('rows_left_out', None)
        body['shortened'] = COMPARE_ROWS.format(n=n)
        if total() <= limit:
            return
    for entry in body['compare']:  # each option's outcomes by who wins: the best state of each winner
        merged = {}
        for e in entry.get('outcomes', []):
            for key, v in e.items():
                if key == 'after':
                    continue
                who = key.split(':', 1)[0]
                st = v['state'] if isinstance(v, dict) else v
                merged[who] = st if who not in merged else _better(st, merged[who])
        if 'outcomes' in entry:
            entry['outcomes'] = merged
        then = entry.get('then')
        if isinstance(then, dict):
            entry['then'] = {**({'verdict': then['verdict']} if 'verdict' in then else {}),
                             'combinations': len(_row_keys(then)) + entry.pop('rows_left_out', 0)}
    body['shortened'] = COMPARE_WINNERS


def _pairs(node):
    if isinstance(node, dict):
        for k, v in node.items():
            yield k, v
            yield from _pairs(v)
    elif isinstance(node, list):
        for v in node:
            yield from _pairs(v)


def _better(a, b):
    order = [STATE_TEXT[s] for s in ('none', 'least', 'switch')]
    return min(a, b, key=lambda s: order.index(s) if s in order else len(order))


def compare_example(tracker):
    """A complete ask call comparing executions, valid on `tracker` now (for a refusal): the first two other living
    players, while today is on; otherwise after the coming night."""
    r = tracker.correct
    living = [p for i, p in enumerate(tracker.players) if i in r.alive and p != tracker.me]
    which = [{'seat': 'each living', 'demon': True}]
    pair = living[:2] if len(living) >= 2 else living + [NOBODY]
    if not day_over(tracker):
        sup = [{'executed': pair}]
    else:
        sup = [{'nobody_dies_at_night': True}, {'executed': pair}]
    return {'purpose': f'How would executing {" or ".join(pair)} end, and who could be the Demon if the game goes on?',
            'operator': 'which', 'which': which, 'suppose': sup}


def find_options(tracker, sup):
    """The index of a comparison of executions in the raw suppose list, or None. Shape errors are left to the caller
    (hypothetical reports them with their own example); more than one comparison raises SupposeError."""
    try:
        events = read(sup, tracker.players)
    except SupposeError:
        return None
    return options_index(events)


def masked(sup, k):
    """The suppose list with the comparison's event replaced by a plain execution of nobody in particular, for the
    search of a result's "each" (case_split.find_each), which must not see the comparison's "each"."""
    sup = _copy.deepcopy(sup if isinstance(sup, list) else [sup])
    if k is not None:
        sup[k] = {'executed': '-'}
    return sup


