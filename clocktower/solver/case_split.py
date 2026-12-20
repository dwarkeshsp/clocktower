"""The case split over one supposed result: the question asked once for every value that result can take.

In `suppose`, the value of one field of one result may be "each": your own coming information, {"my_info": {"number":
"each"}}, or a result a named player is supposed to claim for a named role and night, {"claim": {"seat": "Drew",
"info": {"role": "Empath", "night": 3, "number": "each"}}}. The question is then asked

- once without that result (the event left out; a claim left out keeps its "#S" number): `without_the_result`, the
  answer that call would get with the event deleted;
- once for every legal value of the field, each on its own copy of the tracker, exactly as the same call with that
  value would be asked (the same code: hypothetical, evaluate, evaluate_which).

For every combination of a which question (or the two sides of possible and certain: the formula true, the formula
false) each copy gives a state, computed apart from the stories (stories.Diagnosis.state): possible with no switch,
possible only with a switch, or impossible. Comparing the lists of combinations alone is not enough: in a recorded game,
supposing Ellis executed and Blair killed, an Empath number of 1 left Drew's six evil teams as they were, but moved Alex
with Casey from "no switch" to "only with a switch". The values are grouped by identical states (in the order of
their first value), and each group names only the combinations whose state differs from without_the_result
(now_impossible, now_only_with_a_switch), those whose state stays but whose stories differ (the switches, or what is
forced under them, as a separate question with that value would show them), and, when no combination is possible with
no switch, that every world then needs a switch (the switches of in_every_world). When every value falls in one group
with no change, the answer says that no value of this result excludes a combination or makes one need a switch, and
that how likely each combination is may still change, which the tool does not compute; it never says that the result
tells nothing.

Legal values: the values the rules let the Storyteller show at all (Rules._structure): the Empath 0 to 2, the Chef 0 to
4, the Fortune Teller's yes true or false, the Undertaker's and the Ravenkeeper's character every character, the
Washerwoman's, Librarian's and Investigator's character the characters of their group, and their two players every pair
of other players (the Librarian also "zero Outsiders", players []). A value of your own result that no world allows is
listed as one that cannot happen; a value with which no world fits the what-ifs (honest_if_good, assume_honest), as one
that no world fits with your what-ifs. "each" is never for what a player chooses (which character someone claims, whom
the Fortune Teller or the Ravenkeeper picks) nor for the Undertaker's player (the player executed that day), and stands
in one field of one result per question. Values are computed in order within SPLIT_SECONDS; those not reached, and those
whose combinations the answer budget could not all find, are listed as not computed, never left out silently.

Evil teams: a combination keeps its state as long as one of its worlds does, so the states alone could hide a value
that rules out the evil team of some of its worlds (asked by Demon only, "Casey executed, Drew dies, Frankie's night-3
number": a 0 rules out Gray as the Demon with Casey, while "Gray is the Demon" stays possible with no switch through
Gray with Frankie). So each copy also finds every row's evil teams with their states (states_of with teams), and a
group names the teams whose state the value changes inside rows that stay possible (teams_now_impossible,
teams_now_only_with_a_switch; a team in several rows is named with its row); values are grouped by those changes too.
"""
from __future__ import annotations

import copy as _copy
import json
import time
from itertools import combinations

from ..characters import ALL
from .rules import PAIR_GROUP, InputError
from .stories import DEMON_WITH, TEAM_CAP, Budget, _names, atoms_naming, every_text, family_text
from .suppose import SupposeError, hypothetical

EACH = 'each'
SPLIT_SECONDS = 20.0   # seconds for all the values of one case split: a bound for positions heavier than any measured
                       # (the slowest measured split took 7.4 seconds: 91 pairs at 15 players; under 1.5 at 10 players)
SPLIT_SHOWN = 2600     # characters of the case split at most before its rows are given as numbers
SHOWN_VALUES = 8       # values a group lists at most; the largest group with more is named by what it is not
WHICH_STORIES_SHOWN = 3  # stories listed per row of same_state_other_stories at most (formula.WHICH_STORIES)
EACH_FIELDS = {'Washerwoman': ('players', 'character'), 'Librarian': ('players', 'character'),
               'Investigator': ('players', 'character'), 'Chef': ('number',), 'Empath': ('number',),
               'Fortune Teller': ('yes',), 'Undertaker': ('character',), 'Ravenkeeper': ('character',)}
NOT_EACH = {('Fortune Teller', 'players'): 'whom the Fortune Teller checks is their choice, not a result',
            ('Ravenkeeper', 'player'): 'whom the Ravenkeeper picks is their choice, not a result',
            ('Undertaker', 'player'): 'the Undertaker\'s player is the player executed that day, not a result',
            ('Monk', 'player'): 'whom the Monk protects is their choice, not a result'}
GROUP_KEYS = ('values', 'verdict', 'every_world_needs_a_switch', 'now_impossible', 'now_only_with_a_switch',
              'now_possible_with_no_switch', 'teams_now_impossible', 'teams_now_only_with_a_switch',
              'teams_now_possible_with_no_switch', 'same_state_other_stories', 'stories_not_compared',
              'teams_not_compared')
CHANGE_KEYS = {'impossible': 'now_impossible', 'switch': 'now_only_with_a_switch',
               'none': 'now_possible_with_no_switch'}
TEAM_KEYS = {'impossible': 'teams_now_impossible', 'switch': 'teams_now_only_with_a_switch',
             'none': 'teams_now_possible_with_no_switch'}
NOTE_WHICH = ('case_split: every value the result can take, grouped by what it changes against without_the_result (the '
              'answer without that result): now_impossible names the combinations no world allows with that value, '
              'now_only_with_a_switch those that then need a bluff, drunkenness, poisoning, misregistration or red '
              'herring; a combination not named keeps its state; teams_now_impossible and teams_now_only_with_a_switch '
              'name the evil teams that value rules out, or makes need a switch, inside combinations that stay '
              'possible; same_state_other_stories gives the combinations whose state stays but whose stories differ, '
              'with their stories under that value. The tool does not say how likely any value is.')
STORIES_AS_NAMES = ('too long to give the stories of same_state_other_stories: only the combinations (or sides) are '
                    'named; ask with that value to see their stories')
NOTE_SIDES = NOTE_WHICH.replace('combinations no world allows', 'sides (the formula true, the formula false) no world '
                                'allows').replace('a combination not named', 'a side not named').replace(
    'gives the combinations whose', 'gives the sides whose')
SAME_WHICH = ('no value of this result excludes a combination or an evil team, makes one need a switch or changes its '
              'stories; how likely each combination is may still change with the value, which the tool does not compute')
SAME_SIDES = ('no value of this result makes a side or an evil team impossible, makes it need a switch or changes its '
              'stories; how likely each side is may still change with the value, which the tool does not compute')
NOTE_COUNTS = ('case_split: every value the result can take, grouped by the number of combinations it leaves and the '
               'atoms true in all and false in all of them (too many combinations to list: add a condition, or name '
               'fewer atoms, to see them combination by combination). The tool does not say how likely any value is.')
ROWS_AS_NUMBERS = ('too long to name the combinations: each list is given as its number; ask with one value, or narrow '
                   'the question, to see them')


def _clock():
    """The case split's own clock (tests replace it to reach the bound without touching the answers' budgets)."""
    return time.perf_counter()


class Each:
    """Where the "each" stands: the event's index and kind, the field, the role and holder of the result, its values."""

    def __init__(self, index, kind, field, role, holder, values, night):
        self.index, self.kind, self.field, self.role, self.holder = index, kind, field, role, holder
        self.values, self.night = values, night


def _is_each(x):
    return isinstance(x, str) and ' '.join(x.split()).lower() == EACH


def _paths(obj, path):
    """The paths (lists of keys and indexes) where "each" stands in `obj`."""
    if _is_each(obj):
        return [path]
    if isinstance(obj, dict):
        return [p for k, v in obj.items() for p in _paths(v, path + [k])]
    if isinstance(obj, list):
        return [p for i, v in enumerate(obj) for p in _paths(v, path + [i])]
    return []


def _path_text(path):
    return f'suppose[{path[0]}]' + ''.join(f'[{x}]' if isinstance(x, int) else f'.{x}' for x in path[1:])


def legal_values(role, field, players, holder):
    """Every value the rules let the Storyteller show for that field of the role's result (Rules._structure)."""
    if field == 'number':
        return list(range(5)) if role == 'Chef' else [0, 1, 2]
    if field == 'yes':
        return [True, False]
    if field == 'character':
        return list(PAIR_GROUP[role]) if role in PAIR_GROUP else list(ALL)
    others = [p for p in players if p != holder]
    return [[a, b] for a, b in combinations(others, 2)] + ([[]] if role == 'Librarian' else [])


def find_each(tracker, suppose):
    """The Each of a suppose list, or None when no "each" stands in it. Raises SupposeError (an InputError) for an
    "each" in a place it cannot stand, or more than one."""
    events = suppose if isinstance(suppose, list) else [suppose]
    paths = [p for i, ev in enumerate(events) for p in _paths(ev, [i])]
    if not paths:
        return None
    if len(paths) > 1:
        raise SupposeError(f'"each" stands for the value of one result only, and this suppose list has it {len(paths)} '
                           f'times ({", ".join(_path_text(p) for p in paths)}): keep it in one result and give the '
                           'others a value, or ask once per result')
    path = paths[0]
    i, kind = path[0], path[1] if len(path) > 1 else None
    where = _path_text(path)
    if kind not in ('my_info', 'claim'):
        raise SupposeError(f'{where}: "each" stands for the value of a result, your own coming information '
                           '({"my_info": {"number": "each"}}) or a supposed claim\'s result ({"claim": {"seat": X, '
                           f'"info": {{"role": R, "night": n, "number": "each"}}}}); {json.dumps(kind)} is not a result')
    if kind == 'my_info':
        role, holder, rest = tracker.character, tracker.me, path[2:]
        ends = sum(1 for ev in events[:i] if isinstance(ev, dict) and set(ev) & {'dies_at_night', 'nobody_dies_at_night'})
        night = tracker.correct.night + 1 + ends  # the night it is told in (checked when the events are applied)
        what = f'your {role} information'
    else:
        claim = events[i]['claim']
        if path[2:3] == ['character']:
            raise SupposeError(f'{where}: which character a player claims is their choice, not a result, so it has no '
                               '"each"; "each" stands for the value in a claimed result, e.g. {"claim": {"seat": X, '
                               '"info": {"role": "Empath", "night": n, "number": "each"}}}')
        if path[2:3] != ['info'] or not isinstance(claim.get('info'), dict):
            raise SupposeError(f'{where}: "each" stands for a value in a claimed result, e.g. {{"claim": {{"seat": X, '
                               '"info": {"role": "Empath", "night": n, "number": "each"}}}; the player, the role and '
                               'the night are named')
        role, holder, rest = claim['info'].get('role'), claim.get('seat'), path[3:]
        night = claim['info'].get('night')
        what = f'{holder}\'s claimed {role} result'
    field = rest[0] if rest else None
    if field in ('role', 'night', 'seat'):
        raise SupposeError(f'{where}: the {field} of a result is named, not "each"; "each" stands for the value the '
                           'player is shown, e.g. "number": "each"')
    if len(rest) != 1:
        raise SupposeError(f'{where}: "each" stands for the whole value of one field, e.g. "players": "each" (every pair '
                           'of two other players) or "number": "each"')
    if (role, field) in NOT_EACH:
        fields = EACH_FIELDS.get(role)
        raise SupposeError(f'{where}: {NOT_EACH[(role, field)]}, so it has no "each"; '
                           + (f'give it, and put "each" in the result: "{fields[0]}": "each"' if fields else
                              f'the {role} is shown no result, so there is nothing for "each" to stand for'))
    if field not in EACH_FIELDS.get(role, ()):
        fields = EACH_FIELDS.get(role)
        raise SupposeError(f'{where}: {what} has no field {json.dumps(field)} that "each" can stand for'
                           + (f'; its result is {" or ".join(fields)}' if fields else
                              f'; the {role} is shown no result that varies'))
    if holder not in tracker.players:
        raise SupposeError(f'{where}: {json.dumps(holder)} is not a player; the players are {", ".join(tracker.players)}')
    box = events[i][kind] if kind == 'my_info' else events[i][kind]['info']
    if role in PAIR_GROUP and field == 'players' and box.get('character') not in ALL:
        raise SupposeError(f'{where}: with "players": "each", name the character shown with the pair, e.g. '
                           f'"character": "{PAIR_GROUP[role][0]}" (one "each" per question)')
    if role in PAIR_GROUP and field == 'character' and not (isinstance(box.get('players'), list)
                                                           and len(box['players']) == 2):
        raise SupposeError(f'{where}: with "character": "each", name the two players shown, e.g. "players": '
                           f'["{[p for p in tracker.players if p != holder][0]}", '
                           f'"{[p for p in tracker.players if p != holder][1]}"] (one "each" per question)')
    return Each(i, kind, field, role, holder, legal_values(role, field, tracker.players, holder), night)


def each_example(tracker):
    """A complete ask call with one "each", valid on `tracker` now (for a refusal): another living player's claimed
    Empath number for the last night, or, before the first night, a Chef number for night 1."""
    r = tracker.correct
    other = next((p for i, p in enumerate(tracker.players) if i in r.alive and p != tracker.me),
                 next(p for p in tracker.players if p != tracker.me))
    which = [{'seat': 'each living', 'demon': True}]
    if r.night >= 1:
        return {'purpose': f'What would each Empath number {other} could claim for night {r.night} mean for who can be '
                           'the Demon?', 'operator': 'which', 'which': which,
                'suppose': [{'claim': {'seat': other, 'info': {'role': 'Empath', 'night': r.night, 'number': EACH}}}]}
    return {'purpose': f'What would each Chef number {other} could claim mean for who can be the Demon?',
            'operator': 'which', 'which': which,
            'suppose': [{'nobody_dies_at_night': True},
                        {'claim': {'seat': other, 'info': {'role': 'Chef', 'night': 1, 'number': EACH}}}]}


def _with_value(suppose, each, value):
    events = _copy.deepcopy(suppose if isinstance(suppose, list) else [suppose])
    ev = events[each.index][each.kind]
    box = ev if each.kind == 'my_info' else ev['info']
    box[each.field] = value
    return events


def _value_text(each, v):
    if each.field == 'players':
        return '[] (zero Outsiders)' if v == [] else ' and '.join(v)
    return json.dumps(v)


def _event_text(events, each):
    """The each-event in words, for "supposed" (a supposed claim with its name: the claims are named "#S1", "#S2", ...
    in the order of the list)."""
    events = events if isinstance(events, list) else [events]
    ev = events[each.index][each.kind]
    if each.kind == 'my_info':
        rest = ', '.join(f'{k} {json.dumps(v)}' for k, v in ev.items() if k not in ('role', 'night', each.field))
        return (f'your {each.role} information on night {each.night}: ' + (rest + ', ' if rest else '')
                + f'{each.field} "each" (every value: see case_split)')
    info = ev['info']
    rest = ', '.join(f'{k} {json.dumps(v)}' for k, v in info.items() if k not in ('role', 'night', each.field))
    return (f'{_claim_name(events, each)} {ev.get("seat")}: {info.get("role")}, night {info.get("night")}, '
            + (rest + ', ' if rest else '') + f'{each.field} "each" (a supposed claim; every value: see case_split)')


def _claim_name(events, each):
    return f'#S{1 + sum(1 for ev in events[:each.index] if isinstance(ev, dict) and "claim" in ev)}'


def _result_text(events, each):
    if each.kind == 'my_info':
        return f'your {each.role} information on night {each.night}: {each.field}'
    events = events if isinstance(events, list) else [events]
    return f'{_claim_name(events, each)} {each.holder}: {each.role}, night {each.night}: {each.field}'


# ---- the states of one copy ------------------------------------------------------------------------------------------
def _norm(tracker, keys):
    """Switch keys made comparable across copies: a bluff by the claim's name ("#3", "#S1"), not its internal id."""
    out = []
    for k in keys:
        if k[0] == 'bluff':
            c = next(c for c in tracker.claims if c['id'] == k[2])
            out.append(('bluff', k[1], tracker.claim_name(c)))
        else:
            out.append(tuple(k))
    return tuple(out)


def _absolute(line, known, names):
    """A forced line with the facts true in every world of its question put back (lines leave those out), so that lines
    of different copies compare by what they force."""
    if line is None:
        return None
    evil = set(line['evil']) | {names[k[1]] for k in known or () if k[0] == 'evil'}
    demon = line['demon'] or next((names[k[1]] for k in known or () if k[0] == 'demon'), None)
    return (frozenset(evil), demon, line['team_complete'])


def _signature(tracker, data, forced, known):
    """A family's stories as a separate question would show them, in a form that compares across copies: the listed
    stories (switches, with the switches of in_every_world, and the absolute forced line of each) or the summary."""
    names = tracker.players
    base = _norm(tracker, forced or ())
    if data['listed']:
        return ('listed', base, frozenset((_norm(tracker, s['keys']), _absolute(s['line'], known, names))
                                          for s in data['stories']))
    return ('summary', base, data['count'] if data['complete'] else None, _norm(tracker, data.get('occurs') or ()),
            _norm(tracker, data.get('common') or ()), _absolute(data.get('forced'), known, names))


def states_of(tracker, op, args, h, stories=True, teams=False):
    """The rows of one copy: {'status': 'ok' | 'cannot happen' | 'no world' | 'not computed', 'rows': {row: state},
    'sigs': {row: signature}, 'text': {row: words}, 'order': [rows], 'every': in_every_world, 'stories_ok', 'listed',
    'count'}. Rows are the which combinations (tuples of truth values) or the sides 'true' and 'false'. With
    stories=False only the states (the first pass): no signatures, stories_ok False. With `teams`, also 'teams' ({row:
    Diagnosis.teams}, the evil teams of each row with their states)."""
    from .formula import evaluate, evaluate_which
    r = tracker.correct
    if not r.f.solve(tracker._base(r, h)):
        return {'status': 'no world' if r.f.solve(tracker._base(r, None)) else 'cannot happen'}
    budget = Budget()
    if op == 'which':
        res = evaluate_which(tracker, args['which'], args.get('condition', args.get('formula')), h, True, budget,
                             stories=stories, teams=teams)
        if res.get('bound') == 'budget':
            return {'status': 'not computed'}
        searched = stories and res.get('stories') is not None  # no stories past WHICH_LIMIT combinations
        out = {'status': 'ok', 'listed': res['listed'], 'count': len(res['combos']),
               'every': every_text(tracker, res.get('forced'), res.get('every')), 'stories_ok': searched and not
               budget.hit, 'order': list(res['combos']), 'rows': {}, 'sigs': {}, 'text': {}, 'shown': {},
               'teams': {}, 'players': tracker.players, 'hyps': res.get('hyps'),
               'true_in_all': [res['atoms'][i] for i in res.get('true_in_all') or []],
               'false_in_all': [res['atoms'][i] for i in res.get('false_in_all') or []]}
        for k, c in enumerate(res['combos']):
            out['text'][c] = ', '.join(t for t, v in zip(res['atoms'], c) if v) or 'no atom true'
            if res['listed']:
                out['rows'][c] = res['states'][k]
                if teams:
                    out['teams'][c] = res['teams'][k]
                if searched:
                    out['sigs'][c] = _signature(tracker, res['stories'][k], res.get('forced'), res.get('known'))
                    out['shown'][c] = family_text(tracker, res['stories'][k], beyond=bool(res.get('forced')), note=False,
                                                  count=False, state=res['states'][k], limit=WHICH_STORIES_SHOWN)
        return out
    res = evaluate(tracker, args['formula'], h, want=(op,), worlds=False, why_not=True, budget=budget,
                   stories=stories, all_sides=True, teams=teams)
    ex = res['explain']
    st = ex['state']
    tms = ex.get('teams') or {}
    out = {'status': 'ok', 'listed': True, 'count': 2, 'every': every_text(tracker, ex['forced'], ex['every']),
           'stories_ok': stories and not budget.hit, 'order': ['true', 'false'],
           'rows': {'true': st['holds'], 'false': st['fails']}, 'sigs': {}, 'shown': {},
           'text': {'true': 'the formula is true', 'false': 'the formula is false'}, 'players': tracker.players,
           'teams': {row: tms[side] for row, side in (('true', 'holds'), ('false', 'fails')) if side in tms}}
    if stories:
        every = _signature(tracker, ex['every'], ex['forced'], ex.get('known')) if ex['every'] is not None else \
            ('none', _norm(tracker, ex['forced']))
        beyond = bool(ex['forced'])
        for side, key in (('true', 'holds'), ('false', 'fails')):
            if key in ex:
                out['sigs'][side] = _signature(tracker, ex[key], ex['forced'], ex.get('known'))
                out['shown'][side] = family_text(tracker, ex[key], beyond=beyond, note=False, state=st[key])
            elif out['rows'][side] != 'impossible':
                out['sigs'][side] = every  # the only side: its stories are those of every world
                out['shown'][side] = (family_text(tracker, ex['every'], beyond=beyond, note=False, state='switch')
                                      if ex['every'] is not None else
                                      [('with no bluff, drunkenness, poisoning, misregistration or red herring'
                                        + (' beyond in_every_world' if beyond else ''))])
    return out


# ---- the answer ------------------------------------------------------------------------------------------------------
def _verdict(rows):
    return ('impossible' if rows['true'] == 'impossible' else 'certain' if rows['false'] == 'impossible'
            else 'possible but not certain')


def _every_world(case):
    e = case.get('every') or {}
    return e.get('always') or 'each world needs at least one switch, not always the same one'


def _changed(case, free):
    """The rows whose state is the same as in `free` (and not impossible) but whose stories differ (a grouping key, and
    what the group shows); None when the stories of this value or of free were not compared."""
    if not (case['stories_ok'] and free['stories_ok']):
        return None
    return frozenset((r, case['sigs'].get(r)) for r in case['order']
                     if free['rows'].get(r, 'impossible') == case['rows'].get(r, 'impossible') != 'impossible'
                     and case['sigs'].get(r) != free['sigs'].get(r))


def _team_changes(case, free):
    """The evil teams whose state differs from `free` inside rows possible in both, as a frozenset of (row, team,
    state now); None when the teams were not computed, or a row has more than TEAM_CAP of them. A team the row's atoms
    spell out, whose state is the row's both without and with the value, is left out: the row's own change says it."""
    if 'teams' not in case or 'teams' not in free or (not case['teams'] and not free['teams']):
        return None
    out = set()
    for row in free['order']:
        before, after = free['rows'].get(row, 'impossible'), case['rows'].get(row, 'impossible')
        if 'impossible' in (before, after):
            continue
        ft, ct = free['teams'].get(row), case['teams'].get(row)
        if ft is None or ct is None or not (ft['complete'] and ct['complete']):
            return None
        named = (atoms_naming(free['hyps'], row) if isinstance(row, tuple) and free.get('hyps') else None)
        for team, st in ft['teams'].items():
            now = ct['teams'].get(team, 'impossible')
            if now == st:
                continue
            if named is not None and st == before and now == after and {free['players'][s] for s in team[1]} == \
                    named[0] and (named[1] is None or free['players'][team[0]] == named[1]):
                continue
            out.add((row, team, now))
    return frozenset(out)


def _team_lists(changes, free):
    """{teams_now_...: {'<Demon> (Demon) with': [partners]}} of a group's team changes, as other_teams names teams (by
    Demon, stories.teams_by_state), in the order of the rows and the teams; a team that lies in more than one row
    (without the result) is named with its row."""
    where = {}
    for row in free['order']:
        for team in (free['teams'].get(row) or {}).get('teams', {}):
            where.setdefault(team, []).append(row)
    out = {}
    rank = {row: i for i, row in enumerate(free['order'])}
    players = free['players']
    for row, team, now in sorted(changes, key=lambda x: (x[1][0], rank.get(x[0], 0), x[1])):
        partners = _names(players[s] for s in team[1] if s != team[0])
        if len(where.get(team, ())) > 1:
            partners += f' (where {free["text"][row]})'
        out.setdefault(TEAM_KEYS[now], {}).setdefault(players[team[0]] + DEMON_WITH, []).append(partners)
    return out


def _group(values, cases, free, op, why_not):
    """One group's entry: its values and what they change against `free` (`cases`: by json.dumps of the value). The
    values of a group share their states and the stories of every row whose state stays but whose stories differ
    (`_changed`), so those stories are shown once, as a separate question with the first value would show them."""
    first = cases[json.dumps(values[0])]
    g = {'values': values}
    if op != 'which':
        g['verdict'] = _verdict(first['rows'])
    rows = [r for r in free['order'] if r in free['rows']] + [r for r in first['order'] if r not in free['rows']]
    for row in rows:
        before, after = free['rows'].get(row, 'impossible'), first['rows'].get(row, 'impossible')
        if before != after:
            text = first['text'].get(row) or free['text'].get(row)
            g.setdefault(CHANGE_KEYS[after], []).append(text if before != 'impossible' else f'{text} (was impossible)')
    tch = _team_changes(first, free)  # what the value does to the evil teams inside rows that stay possible
    if tch:
        g.update(_team_lists(tch, free))
    elif tch is None and first.get('teams') is not None and free.get('teams'):
        g['teams_not_compared'] = f'more than {TEAM_CAP} evil teams in a combination'
    if why_not:
        changed = _changed(first, free)
        if changed is None:  # the time bound, or the answer's budget, stopped the stories of these values (a group
            g['stories_not_compared'] = 'all of these values'  # holds only such values: _changed is in its key)
        elif changed:
            names = {r for r, _ in changed}
            g['same_state_other_stories'] = {first['text'].get(r) or free['text'].get(r): first['shown'].get(r)
                                             for r in rows if r in names}
    if any(s == 'none' for s in free['rows'].values()) and not any(s == 'none' for s in first['rows'].values()) \
            and any(s != 'impossible' for s in first['rows'].values()):  # a change: without the result, some world had none
        texts = {json.dumps(v): _every_world(cases[json.dumps(v)]) for v in values}
        g['every_world_needs_a_switch'] = next(iter(texts.values())) if len(set(texts.values())) == 1 else texts
    return {k: g[k] for k in GROUP_KEYS if k in g}


def _as_numbers(split):
    for g in split.get('groups', [split]):
        for k in list(g):
            if k.startswith('now_') or k == 'same_state_other_stories':
                g[k] = len(g[k])
            elif k.startswith('teams_now_'):  # the number of teams
                g[k] = sum(len(v) for v in g[k].values())
    if 'groups' in split:  # groups that now read alike are one group: each of its values does what it says
        merged = []
        for g in split['groups']:
            same = next((m for m in merged if {k: v for k, v in m.items() if k != 'values'} ==
                         {k: v for k, v in g.items() if k != 'values'} and isinstance(m['values'], list)
                         and isinstance(g['values'], list)), None)
            if same is None:
                merged.append(dict(g))
            else:
                same['values'] = same['values'] + g['values']
        split['groups'] = merged
    split['rows'] = ROWS_AS_NUMBERS
    return split


def run(tracker, args, op, purpose, decision, h, each, why_not):
    """The answer of an ask call whose suppose list has one "each" (module docstring)."""
    from .formula import MAX_ANSWER, FormulaError, _size, answer_body, ask_head, suppose_example
    sup = args['suppose'] if isinstance(args['suppose'], list) else [args['suppose']]
    t0 = _clock()
    try:  # the list with the first value: the events, their order and the result's role and night must fit the game
        first, _, _ = hypothetical(tracker, _with_value(sup, each, each.values[0]), close=True)
    except InputError as e:
        raise FormulaError(str(e), example=suppose_example(tracker)) from None
    # Every copy holds the worlds where the game goes on after the supposed events; the ends of the game (endings)
    # are shown without the result, in without_the_result, and the values are compared on the worlds that go on
    from .formula import _validate, teams_wanted
    _validate(first, args, op)  # the question read where it is asked, before the teams query on the seat's facts
    teams = why_not and teams_wanted(tracker)  # decided on the seat's own facts
    free, texts, open_end = hypothetical(tracker, sup, omit=each.index, omit_text=_event_text(sup, each), close=True)
    from .endings import single
    outcomes = single(tracker, sup, h, why_not, omit=each.index, omit_text=_event_text(sup, each))
    note_on = hypothetical(tracker, sup, omit=each.index, omit_text=_event_text(sup, each))[0]  # without the result,
    head = ask_head(first, args, op, purpose, decision, h, texts, note_on=note_on)  # game not required to go on
    split = {'result': _result_text(sup, each)}
    free_case = states_of(free, op, args, h, teams=teams)
    if free_case['status'] != 'ok':  # no world fits even without the result: nothing to split
        body = answer_body(free, args, op, h, open_end, why_not, MAX_ANSWER - _size(head), outcomes, teams)
        return {**head, 'without_the_result': body,
                'case_split': {**split, 'note': 'not computed: no world fits without this result either'}}
    cases, not_computed = {}, []
    stories = why_not and free_case['stories_ok']
    for v in each.values:  # the states of every value within the bound; their stories while half of it is left
        spent = _clock() - t0
        if spent > SPLIT_SECONDS:
            not_computed.append(v)
            continue
        c = states_of(hypothetical(tracker, _with_value(sup, each, v), close=True)[0], op, args, h,
                      stories=stories and spent < SPLIT_SECONDS / 2, teams=teams)
        if c['status'] == 'not computed':
            not_computed.append(v)
        else:
            cases[json.dumps(v)] = c
    for status, key in (('cannot happen', 'cannot_happen'), ('no world', 'no_world_with_your_what_ifs')):
        vs = [v for v in each.values if cases.get(json.dumps(v), {}).get('status') == status]
        if vs:
            split[key] = vs
    if not_computed:
        split['not_computed'] = not_computed
    ok = [v for v in each.values if cases.get(json.dumps(v), {}).get('status') == 'ok']
    listed = free_case['listed'] and all(cases[json.dumps(v)]['listed'] for v in ok)
    sides = op != 'which'

    def grouped(names_only):
        """The values grouped by their states and by the rows whose state stays but whose stories change: by
        those stories, or, with names_only (when the stories do not fit), by those rows' names alone."""
        out = {}
        for v in ok:
            c = cases[json.dumps(v)]
            if not listed:
                key = (c['count'], tuple(c['true_in_all']), tuple(c['false_in_all']))
            else:
                ch = _changed(c, free_case) if why_not else None
                if names_only and ch is not None:
                    ch = frozenset(r for r, _ in ch)
                key = (tuple(sorted((json.dumps(r), s) for r, s in c['rows'].items())), ch,
                       _team_changes(c, free_case))  # and what the value does to the evil teams
            out.setdefault(key, []).append(v)
        return out

    def listed_split(names_only):
        part = dict(split)
        entries = [_group(vs, cases, free_case, op, why_not) for vs in grouped(names_only).values()]
        if names_only:
            for e in entries:
                if isinstance(e.get('same_state_other_stories'), dict):
                    e['same_state_other_stories'] = list(e['same_state_other_stories'])
        big = max(entries, key=lambda e: len(e['values']), default=None)
        if big is not None and len(big['values']) > SHOWN_VALUES:  # the largest group by what it is not
            big['values'] = (f'every value of this result not named elsewhere in case_split ({len(big["values"])} of '
                             f'{len(each.values)})') if len(big['values']) < len(each.values) else \
                f'all {len(each.values)} values'
        if len(entries) == 1 and not any(k.startswith('now_') or k.startswith('teams_now_') or k in (
                'every_world_needs_a_switch', 'same_state_other_stories') for k in entries[0]):
            e = entries[0]
            part['values'] = e.pop('values')
            same = SAME_SIDES if sides else SAME_WHICH
            part['states'] = same if len(ok) == len(each.values) else same.replace('no value of this result',
                                                                                    'no value in values', 1)
            part.update(e)
        elif entries:
            part['groups'] = entries
        part['note'] = NOTE_SIDES if sides else NOTE_WHICH
        if names_only and any(isinstance(g.get('same_state_other_stories'), list)
                              for g in part.get('groups', [part])):
            part['stories'] = STORIES_AS_NAMES
        return part

    if listed:
        split = listed_split(False)
        if _size(split) > SPLIT_SHOWN:  # the stories do not fit: the rows by name, the values grouped by those names
            split = listed_split(True)
        if _size(split) > SPLIT_SHOWN:
            split = _as_numbers(split)
    else:  # more combinations than are listed: per group, their number and what is true or false in all of them
        split['groups'] = [{'values': vs, 'combinations': cases[json.dumps(vs[0])]['count'],
                            'true_in_all': cases[json.dumps(vs[0])]['true_in_all'],
                            'false_in_all': cases[json.dumps(vs[0])]['false_in_all']} for vs in grouped(True).values()]
        split['note'] = NOTE_COUNTS
    if not_computed:
        split['note_on_bound'] = (f'the tool stopped the case split at its bound ({SPLIT_SECONDS:g} seconds, or one '
                                  'answer\'s search) before the values in not_computed: nothing is said about them; ask '
                                  'with one of them to see it')
    body = answer_body(free, args, op, h, open_end, why_not, MAX_ANSWER - _size(head) - _size(split) - 40, outcomes,
                       teams)
    return {**head, 'without_the_result': body, 'case_split': split}
