"""Look-ahead: hypothetical events supposed to happen next, evaluated on a copy of the tracker.

The `suppose` argument of `ask` is a list of events in the order they are supposed to happen. Each is an object with one
key:

    {"executed": X}              today's execution of the living player X (it ends today)
    {"no_execution": true}       today ends without an execution
    {"my_info": {...}}           your own information in the coming night, the result fields of your character (the
                                 Empath's {"number": 1}; the Fortune Teller's {"players": [A, B], "yes": false}; the
                                 Undertaker's {"player": X, "character": C}; the Ravenkeeper's {"player": X,
                                 "character": C}, only if you die that night)
    {"dies_at_night": X}         the living player X dies in the coming night (announced at its dawn; it ends the night)
    {"nobody_dies_at_night": true}   nobody dies in the coming night (it ends the night)
    {"claim": {...}}             a new claim by another player, as in add_claims ({"seat": X, "character": C} or
                                 {"seat": X, "info": {...}}); it counts like any claim, with its own bluff switch
    {"game_goes_on": true}       the game goes on after the events so far: the facts that hold once it is seen to go on
                                 are applied (a living Demon exists; an executed player was not a working Saint; at
                                 three alive after a day without execution, no working Mayor)

Order: the events follow the game's own order, day then night then day. While today is still on (its execution or its
end without one is not on file), the first event of the day kind must say how today ends (executed or no_execution);
night events come after it. A night is my_info (at most one) followed by exactly one of dies_at_night and
nobody_dies_at_night, which is its dawn. A claim and game_goes_on may come anywhere. At most MAX_SUPPOSED events. Any
later event also means the game went on after the earlier ones (as in the real feed).

How the game can end. After a supposed death (an execution, a night's death, or a day without execution with three
alive, the Mayor's moment) the game can end in some worlds: good wins when no Demon is left alive (the Demon executed
or killed with no Scarlet Woman or Minion to take over), or with a working Mayor; evil wins when a working Saint is
executed, or when only two players are left alive. Unless game_goes_on follows that death (before the next execution
or night event), the answer shows its outcomes ("ending points", endings.py): who wins in which worlds, and how the
game goes on in the others; the events after it, and the answer itself, are about the worlds where the game goes on
(`close`). {"executed": [X, Y, ...]} or {"executed": "each"} (every living player) compares several executions,
"nobody" in the list standing for a day without one: the answer gives each option's outcomes side by side
(endings.compare). At most one such list, or one "each" of a result (case_split.py), per question.

The real tracker is never changed: the events are applied to a copy rebuilt from its snapshot (WorldTracker.restore),
which keeps the claim ids and the names answers give them; a supposed claim is named "#S1", "#S2", ...
"""
from __future__ import annotations

import json

from .cnf import neg
from .rules import INFO_ROLES, InputError

EVENTS = ('executed', 'no_execution', 'my_info', 'dies_at_night', 'nobody_dies_at_night', 'claim', 'game_goes_on')
DEATHS = ('executed', 'no_execution', 'dies_at_night')  # events after which the game can end
FACTS = ('executed', 'no_execution', 'my_info', 'dies_at_night', 'nobody_dies_at_night')  # events that let the game go on
NOBODY = 'nobody'      # in a list of executions compared: today ends without one
MAX_SUPPOSED = 8
FORMS = ('{"executed": X}, {"no_execution": true}, {"my_info": {...}}, {"dies_at_night": X}, '
         '{"nobody_dies_at_night": true}, {"claim": {"seat": X, ...}} or {"game_goes_on": true}')
NIGHT_INFO = ('Empath', 'Fortune Teller', 'Undertaker', 'Ravenkeeper')  # characters told something after night 1


class SupposeError(InputError):
    """A suppose list that cannot be read or does not fit the game; the message says how to fix it."""


def _err(i, msg):
    return SupposeError(f'suppose[{i}]: {msg}')


def day_over(tracker):
    """Whether today has ended: an execution (the Virgin's included) or the end of the day without one is on file after
    the last dawn. Before the first dawn it is night 1."""
    if tracker.correct.night == 0:
        return True
    last = max(i for i, e in enumerate(tracker.events) if e.get('type') == 'dawn')
    return any(e.get('type') in ('execution', 'no_execution') for e in tracker.events[last + 1:])


def _short(obj, limit=160):
    text = json.dumps(obj)
    return text if len(text) <= limit else text[:limit - 3] + '...'


def read(suppose, players):
    """The validated list of (kind, value) from the `suppose` argument (shape only; order and fit are checked when the
    events are applied). Raises SupposeError."""
    if isinstance(suppose, dict):
        suppose = [suppose]
    if not isinstance(suppose, list) or not suppose:
        raise SupposeError(f'"suppose" is a list of events, each an object with one key: {FORMS}')
    if len(suppose) > MAX_SUPPOSED:
        raise SupposeError(f'"suppose" takes at most {MAX_SUPPOSED} events; this one has {len(suppose)}')
    out = []
    for i, ev in enumerate(suppose):
        if not isinstance(ev, dict) or len(ev) != 1:
            raise _err(i, f'each event is an object with exactly one key: {FORMS}; this one was {_short(ev)}')
        kind, value = next(iter(ev.items()))
        if kind not in EVENTS:
            raise _err(i, f'unknown event {json.dumps(kind)}; the events are {FORMS}')
        if kind == 'executed' and (isinstance(value, list) or (isinstance(value, str) and
                                                                ' '.join(value.split()).lower() == 'each')):
            bad = [x for x in value if not (isinstance(x, str) and (x in players or x == NOBODY))] \
                if isinstance(value, list) else []
            if isinstance(value, list) and (not value or bad or len(set(value)) != len(value)):
                raise _err(i, '"executed" with a list compares several executions: name each player once, and '
                              f'"{NOBODY}" for a day without one, e.g. {{"executed": ["Casey", "Gray", "{NOBODY}"]}}; the '
                              f'players are {", ".join(players)}' + (f'; not {_short(bad[0])}' if bad else ''))
            out.append((kind, value if isinstance(value, list) else 'each'))
            continue
        if kind in ('executed', 'dies_at_night') and (not isinstance(value, str) or value not in players):
            raise _err(i, f'"{kind}" takes a player name; the players are {", ".join(players)}'
                       + (' (or, to compare executions, a list of them or "each")' if kind == 'executed' else ''))
        if kind in ('no_execution', 'nobody_dies_at_night', 'game_goes_on') and value is not True:
            raise _err(i, f'write {{"{kind}": true}}')
        if kind in ('my_info', 'claim') and not isinstance(value, dict):
            raise _err(i, f'"{kind}" takes an object, e.g. ' + ('{"number": 1}' if kind == 'my_info' else
                                                                  '{"seat": "Blair", "character": "Empath"}'))
        out.append((kind, value))
    return out


def hypothetical(tracker, suppose, omit=None, omit_text=None, close=False):
    """(copy, texts, open_end): a copy of `tracker` with the supposed events applied, the events in words (echoed in the
    answer), and whether the game may have ended after the last supposed death (some fact that holds only once the game
    is seen to go on is still pending). The tracker itself is not changed. Raises SupposeError. With `close` the
    facts still pending at the end are applied (the copy holds the worlds where the game goes on; open_end is False).

    `omit` (for the case split): the index of one my_info or claim event to leave out, in words `omit_text`; a
    claim left out keeps its number ("#S1"), so the supposed claims after it are named as in the copies with it."""
    from .tracker import WorldTracker
    events = read(suppose, tracker.players)
    copy = WorldTracker.restore(tracker.snapshot())
    copy.game_goes_on = tracker.game_goes_on
    real = {c['id'] for c in tracker.claims}
    supposed = {}
    label = tracker.claim_label
    copy.claim_label = lambda c: (f'#S{supposed[c["id"]]}' if c['id'] in supposed
                                  else label(c) if label else f'#{c["id"]}')
    r = copy.correct
    me = tracker.me
    today = tracker.correct.night  # the real day: a later day's execution is "on day n", not "today"
    texts, night_info, open_end = [], None, False
    numbered = 0  # supposed claims so far, the one left out included
    over = None  # the index of a supposed death after which only two players are left (the game ends there)

    def apply(i, ev):
        nonlocal open_end
        try:
            copy.add_event(ev)
        except InputError as e:
            raise _err(i, str(e)) from None
        copy.game_goes_on = False  # what the real game's going on settled is now permanent; what follows is supposed
        open_end = bool(r.pending)

    for i, (kind, value) in enumerate(events):
        night = r.night + 1
        if over is not None and kind != 'claim':
            raise _err(i, f'only two players are left alive after suppose[{over}], so the game ends there in every world '
                          '(evil wins with the Demon alive, good wins without): nothing can follow it but a claim')
        if i == omit:
            numbered += kind == 'claim'
            texts.append(omit_text)
            continue
        if kind in ('executed', 'no_execution'):
            if day_over(copy):
                raise _err(i, f'{"today" if r.night else "the game"} has no day to end now: '
                              + ('today\'s execution, or its end without one, is already on file, so the next events are '
                                 f'night {night}\'s' if r.night else 'it is night 1, before the first day')
                              + ': {"my_info": ...}, then {"dies_at_night": X} or {"nobody_dies_at_night": true}')
            if night_info is not None:
                raise _err(i, 'my_info belongs to the night after today; put it after today\'s end')
            if kind == 'executed':
                if not isinstance(value, str) or value not in r.ix:
                    raise _err(i, 'one execution at a time here: the list of executions compared is read by '
                                  'endings.compare')
                if r.ix[value] not in r.alive:
                    raise _err(i, f'{value} is dead already; executions are of living players')
                apply(i, {'type': 'execution', 'player': value, 'died': True})
                when = f'today (day {r.night})' if r.night == today else f'on day {r.night}'
                texts.append(f'{value} is executed {when}')
                if len(r.alive) <= 2:
                    over = i
            else:
                apply(i, {'type': 'no_execution'})
                when = f'today (day {r.night})' if r.night == today else f'on day {r.night}'
                texts.append(f'nobody is executed {when}')
        elif kind in ('my_info', 'dies_at_night', 'nobody_dies_at_night'):
            if not day_over(copy):
                raise _err(i, f'today (day {r.night}) has not ended yet: suppose first how it ends, {{"executed": X}} '
                              'or {"no_execution": true}, then the night')
            if kind == 'my_info':
                role = tracker.character
                if role not in NIGHT_INFO and not (role in INFO_ROLES and night == 1):
                    raise _err(i, f'as the {role} you are told nothing at night {night}, so there is no my_info to '
                                  'suppose')
                if night_info is not None:
                    raise _err(i, 'one my_info per night')
                fields = {k: v for k, v in value.items() if k not in ('role', 'night')}
                night_info = {'type': 'my_info', 'night': night, 'role': role, **fields}
                try:
                    copy.correct.validate(night_info)
                except InputError as e:
                    raise _err(i, str(e)) from None
                what = ', '.join(f'{k} {json.dumps(v)}' for k, v in fields.items())
                texts.append(f'your {role} information on night {night}: {what}')
                continue
            if kind == 'dies_at_night' and r.ix[value] not in r.alive:
                raise _err(i, f'{value} is dead already')
            if night_info is not None:
                apply(i, night_info)
                night_info = None
            apply(i, {'type': 'dawn', 'night': night, 'deaths': [value] if kind == 'dies_at_night' else []})
            texts.append(f'{value} dies in night {night}' if kind == 'dies_at_night' else f'nobody dies in night {night}')
            if kind == 'dies_at_night' and len(r.alive) <= 2:
                over = i
        elif kind == 'claim':
            body = {k: v for k, v in value.items() if k in ('seat', 'character', 'info')}
            if body.get('seat') == me:
                raise _err(i, f'a claim is about another player; {me} is you')
            try:
                cid = copy.add_claim(body)['id']
            except InputError as e:
                raise _err(i, f'claim refused: {e}') from None
            numbered += 1
            supposed[cid] = numbered
            c = next(c for c in copy.claims if c['id'] == cid)
            texts.append(f'#S{supposed[cid]} {c["seat"]}: {copy.claim_what(c)} (a supposed claim)')
        else:  # game_goes_on
            r._flush()
            open_end = False
            texts.append('the game goes on')
    if night_info is not None:
        raise SupposeError('suppose: my_info needs its night to end: add {"dies_at_night": X} or '
                           '{"nobody_dies_at_night": true} after it')
    assert real <= {c['id'] for c in copy.claims}
    if close and open_end:
        r._flush()
        open_end = False
    copy.game_over = over is not None  # two players left: the game ends after the last supposed death everywhere
    return copy, texts, open_end


OPEN_END = ('the game may already have ended after the last supposed death in some of these worlds (for example the '
            'Demon died); add {"game_goes_on": true} at the end to leave those worlds out')


# ---- where the game can end, and how --------------------------------------------------------------------------------
def options_index(events):
    """The index of the one executed event whose value is a list or "each" (executions compared), or None. Raises
    SupposeError for more than one."""
    found = [i for i, (kind, value) in enumerate(events) if kind == 'executed' and not isinstance(value, str)
             or (kind == 'executed' and value == 'each')]
    if len(found) > 1:
        raise _err(found[1], 'one list of executions compared per question (the comparison stands in one event); give '
                             'the other execution one player, or ask once per comparison')
    return found[0] if found else None


def ending_points(events):
    """The indexes of the supposed deaths after which the answer shows how the game can end: an execution, a night's
    death or a day without execution, unless game_goes_on comes after it before the next fact event (a claim in
    between does not count). Whether the game can really end there is decided on the copy (outcome_lits)."""
    out = []
    for i, (kind, _) in enumerate(events):
        if kind not in DEATHS:
            continue
        nxt = next((k for k, _ in events[i + 1:] if k in FACTS or k == 'game_goes_on'), None)
        if nxt != 'game_goes_on':
            out.append(i)
    return out


def outcome_lits(copy, kind, value):
    """[(text, literal, winner)] the outcomes of the supposed death just applied to `copy` (its facts still pending):
    the worlds where the game ends there (winner 'good' or 'evil') and those where it goes on (winner None), as the
    engine decides them (game.execute, state.check_victory, the Mayor at the end of a day): the Saint's loss first, then
    no living Demon, then two players left. [] when the game cannot end there (a day without execution with more than
    three alive)."""
    r = copy.correct
    f = r.f
    pend = dict(r.pending)
    if not pend:
        return []
    li = pend.get('imp', True)
    stays = f.AND(pend['not_heir']) if 'not_heir' in pend else True  # an evil seat told nothing is not the new Imp
    left = len(r.alive)
    if kind == 'no_execution':
        mayor = pend.get('mayor', False)
        return [('good wins: the Mayor lives (three alive and no execution)', mayor, 'good'),
                ('the game goes on', neg(mayor), None)]
    d = r.ix[value]
    was = r.D[r.e - 1][d]
    saint = pend.get('saint', False)
    out = []
    if kind == 'executed':
        out.append((f'evil wins: {value} was the Saint', saint, 'evil'))
        out.append((f'good wins: the Demon is dead ({value} was the Demon)', f.AND(neg(saint), neg(li)), 'good'))
    else:
        out.append((f'good wins: the Demon is dead ({value} was the Demon, and no Minion could take over)', neg(li),
                    'good'))
    if left <= 2:
        out.append(('evil wins: only two players are left alive', f.AND(neg(saint), li), 'evil'))
    else:
        heir = 'the Scarlet Woman' if kind == 'executed' else 'a Minion'
        out.append((f'the game goes on: {value} was not the Demon', f.AND(neg(saint), neg(was), stays), None))
        out.append((f'the game goes on: {value} was the Demon, and {heir} is the Demon now', f.AND(was, li, stays),
                    None))
    return out
