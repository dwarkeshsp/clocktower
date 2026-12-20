"""Bridges between the engine's event log (Game.events) and the solver.

seat_view(events, me) gives the solver events for one seat: only events that seat could see
(render.visible), plus its own night choices, which the seat made itself (the engine logs them as
audit events). The information texts are parsed back from the fixed formats in state.info_text.

truth(events) reads the hidden truth from the audit events of a finished game, and
truth_assumptions(rules, truth) turns it into solver literals, for the soundness tests: the true world
must stay consistent at every step.
"""
from __future__ import annotations

import re

from ..render import visible

NIGHT_INFO = re.compile(r'^Night (\d+) — ([A-Za-z ]+): (.*)$', re.S)
GRIM_LINE = re.compile(r'^\d+\. (\S+): (.+?) \((good|evil)\)(?: \[(.*)\])?$')


def parse_info(role, text):
    """An ability result, from the text the engine shows (state.info_text), as the solver's dict."""
    m = None
    if role in ('Washerwoman', 'Librarian', 'Investigator'):
        if 'zero Outsiders' in text:
            return {'players': []}
        m = re.match(r'You learn that either (\S+) or (\S+) is the (.+)\.$', text)
        return {'players': [m[1], m[2]], 'character': m[3]}
    if role == 'Chef':
        m = re.match(r'You learn that there (?:is|are) (\d+) pairs? of evil', text)
        return {'number': int(m[1])}
    if role == 'Empath':
        m = re.match(r'You learn that (\d+) of your living neighbours', text)
        return {'number': int(m[1])}
    if role == 'Fortune Teller':
        m = re.match(r'You chose (\S+) and (\S+): (YES|NO)', text)
        return {'players': [m[1], m[2]], 'yes': m[3] == 'YES'}
    if role == 'Undertaker':
        m = re.match(r'You learn that the player executed today \((\S+)\) was the (.+)\.$', text)
        return {'player': m[1], 'character': m[2]}
    if role == 'Ravenkeeper':
        m = re.match(r'You learn that (\S+) is the (.+)\.$', text)
        return {'player': m[1], 'character': m[2]}
    raise ValueError(f'no parser for {role} information: {text!r}')


def parse_grimoire(text, night):
    out = {'type': 'grimoire', 'night': night, 'characters': {}, 'drunk_as': None, 'poisoned': None,
           'protected': None, 'red_herring': None}
    for line in text.split('\n')[1:]:
        m = GRIM_LINE.match(line)
        if not m:
            continue
        name, char, tags = m[1], m[2], (m[4] or '').split('; ')
        out['characters'][name] = char
        for tag in tags:
            if tag.startswith('thinks they are the '):
                out['drunk_as'] = tag[len('thinks they are the '):]
            elif tag == 'POISONED':
                out['poisoned'] = name
            elif tag.startswith('protected by the Monk'):
                out['protected'] = name
            elif tag == "Fortune Teller's red herring":
                out['red_herring'] = name
    return out


def parse_intro(text):
    """(players in seat order, character, evil_team event or None) from a seat's intro."""
    players = re.search(r'The players, clockwise: (.+?) \(and back to', text)[1].split(', ')
    character = re.search(r'Your character: (.+?) \((?:Townsfolk|Outsider|Minion|Demon), ', text)[1]
    evil = None
    m = re.search(r'Your Minions?: (.+?) \(you do not know', text)
    if m:
        bluffs = re.search(r'for evil to bluff: (.+)\.', text)[1].split(', ')
        evil = {'type': 'evil_team', 'demon': None, 'minions': m[1].split(', '), 'bluffs': bluffs}
    m = re.search(r'The Demon is (\S+)\.', text)
    if m:
        f = re.search(r'Your fellow Minions?: (.+?) \(you do not', text)
        evil = {'type': 'evil_team', 'demon': m[1], 'minions': f[1].split(', ') if f else [], 'bluffs': []}
    return players, character, evil


class SeatFeed:
    """Live translation for one seat: push() each engine event as it is emitted and get back the solver
    events now due. Only events the seat could see are used, plus its own night choices. A nomination
    is held until the next public event, which says whether the Virgin's ability fired."""

    def __init__(self, me):
        self.me, self.players, self.character = me, None, None
        self.nomination = None

    def push(self, ev):
        k, d, out = ev['kind'], ev['data'], []
        if self.nomination and ev['to'] == 'public':
            fired = k == 'virgin' and d['nominator'] == self.nomination['nominator']
            out.append({**self.nomination, 'virgin_execution': fired})
            self.nomination = None
        if k == 'night_choice' and d['player'] == self.me:  # the seat's own choice
            if d['role'] in ('Monk', 'Poisoner', 'Imp'):
                out.append({'type': 'my_action', 'night': ev['day'], 'role': d['role'], 'targets': d['targets']})
            return out
        if not visible(ev, self.me):
            return out
        if k == 'intro':
            self.players, self.character, evil = parse_intro(d['text'])
            if evil:
                out.append(evil)
        elif k == 'info':
            m = NIGHT_INFO.match(d['text'])
            night, role, text = int(m[1]), m[2], m[3]
            if role == 'Spy':
                out.append(parse_grimoire(text, night))
            else:
                out.append({'type': 'my_info', 'night': night, 'role': role, **parse_info(role, text)})
        elif k == 'notice' and 'you are now the Imp' in d['text']:
            out.append({'type': 'became_imp', 'night': ev['day']} if ev['phase'] == 'night' else {'type': 'became_imp'})
        elif k == 'dawn':
            out.append({'type': 'dawn', 'night': d['day'], 'deaths': list(d['deaths'])})
        elif k == 'slayer':
            out.append({'type': 'slayer_shot', 'shooter': d['shooter'], 'target': d['target'], 'died': d['died']})
        elif k == 'nomination':
            self.nomination = {'type': 'nomination', 'nominator': d['nominator'], 'nominee': d['nominee']}
        elif k == 'execution':
            out.append({'type': 'execution', 'player': d['player'], 'died': d['died']})
        elif k == 'no_execution':
            out.append({'type': 'no_execution'})
        elif k == 'game_over':
            out.append({'type': 'game_over', 'winner': d['winner'], 'reason': d['reason']})
        return out

    def flush(self):
        """A nomination still held when the log ends (no later public event)."""
        out = [{**self.nomination, 'virgin_execution': False}] if self.nomination else []
        self.nomination = None
        return out


def seat_view(events, me):
    """(players, character, [solver events]) for seat `me` from a whole event log, in the order seen."""
    feed, out = SeatFeed(me), []
    for ev in events:
        out += feed.push(ev)
    return feed.players, feed.character, out + feed.flush()


def seat_claims(events, seat):
    """What `seat` really saw, as claims: their apparent character and every ability result (and Monk
    choice). Entered as trusted claims, the true world must stay consistent."""
    claims = []
    for ev in events:
        k, d = ev['kind'], ev['data']
        if k == 'intro' and seat in ev['to']:
            claims.append({'seat': seat, 'character': parse_intro(d['text'])[1]})
        elif k == 'info' and seat in ev['to']:
            m = NIGHT_INFO.match(d['text'])
            if m[2] != 'Spy':
                claims.append({'seat': seat, 'info': {'role': m[2], 'night': int(m[1]), **parse_info(m[2], m[3])}})
        elif k == 'night_choice' and d['player'] == seat and d['role'] == 'Monk':
            claims.append({'seat': seat, 'info': {'role': 'Monk', 'night': ev['day'], 'player': d['targets'][0]}})
    return claims


def truth(events):
    """The hidden facts of a finished game, from its audit events."""
    setup = next(e for e in events if e['kind'] == 'setup')['data']
    chars = {s['name']: s['character'] for s in setup['seats']}
    t = {'characters': chars, 'red_herring': setup['red_herring'],
         'drunk_as': next((s['shown'] for s in setup['seats'] if s['character'] == 'Drunk'), None),
         'poison': {}, 'kill': {}, 'monk': {}, 'imps': []}
    monk = next((n for n, c in chars.items() if c == 'Monk'), None)
    alive, imp = set(chars), next(n for n, c in chars.items() if c == 'Imp')
    t['imps'].append(imp)
    for ev in events:
        k, d = ev['kind'], ev['data']
        if k == 'night_choice':
            if d['role'] == 'Poisoner':
                t['poison'][ev['day']] = d['targets'][0]
            elif d['role'] == 'Imp':
                t['kill'][ev['day']] = d['targets'][0]
            elif d['role'] == 'Monk' and d['player'] == monk:
                t['monk'][ev['day']] = d['targets'][0]
        elif k == 'death':
            alive.discard(d['player'])
            if d['player'] == imp:
                imp = None
            t['imps'].append(imp)
        elif k == 'becomes':
            imp = d['player']
            t['imps'][-1] = imp
    return t


def truth_assumptions(r, t):
    """Literals of Rules `r` that pin the true world as far as the solver has seen the game."""
    lits = []
    for name, c in t['characters'].items():
        lits.append(r.S[r.ix[name]][c])
    if t['drunk_as']:
        lits.append(r.DA[t['drunk_as']])
    for s in range(r.n):
        lits.append(r.RH[s] if t['red_herring'] == r.players[s] else -r.RH[s])
    for n, rec in r.nights.items():
        target = t['poison'].get(n)
        lits += [rec['P'][s] if r.players[s] == target else -rec['P'][s] for s in range(r.n)]
        if rec['K'] is not None and n in t['kill']:
            lits.append(rec['K'][r.ix[t['kill'][n]]])
        if rec['M'] is not None:
            m = t['monk'].get(n)
            works = m is not None and t['poison'].get(n) != _monk(t)
            lits += [rec['M'][s] if works and r.players[s] == m else -rec['M'][s] for s in range(r.n)]
    for e, D in enumerate(r.D):
        imp = t['imps'][e] if e < len(t['imps']) else None
        for s in range(r.n):
            x = D[s]
            want = r.players[s] == imp
            if isinstance(x, bool):
                if x != want:
                    lits.append(False)
            else:
                lits.append(x if want else -x)
    return lits


def _monk(t):
    return next((n for n, c in t['characters'].items() if c == 'Monk'), None)
