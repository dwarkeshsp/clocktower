"""WorldTracker: the worlds still consistent with one seat's view of a Trouble Brewing game.

Plain JSON in and out (see README.md in this folder for the event and claim schema). Two kinds of
input are kept apart: events (hard facts: the seat's own character, night actions and information,
and everything public) and claims (soft facts: what other seats say). A claim binds only in worlds
where its seat is trusted; queries take the set of trusted seats as a parameter, so the same state
answers "who can be the Demon?" and "who can be the Demon if I believe Alex and Blair?".

Every answer is bounded by the number of players, characters or evil teams; no query lists worlds.

Which claims count. The model names players in two parameters: `assume_honest` (their claims count as honest reports
in every world) and `honest_if_good` (their claims count in every world where that player is good; "all" for every
player, the trust value "good"). Internally both travel as one canonical dict, {'assume_honest': [names],
'honest_if_good': 'all' | [names]} (`honesty`); the query methods take it in their `trust` argument, which also accepts
simpler forms for internal callers (None, a list of names, "all", "good").
A player X in honest_if_good is encoded as the literal (X is evil) or (X's trust switch), so good(X) implies that X's
claims bind under the same guards as a trusted player's; "all" is the existing literal `Rules.good_truthful()`.
"""
from __future__ import annotations

import difflib
import json
import re
from itertools import combinations

from ..characters import ALL
from .cnf import neg
from .rules import InputError, Rules

GROUP_SIZE = 3   # players in one group of not_all_honest at most (honesty_conflicts)
GROUPS_SHOWN = 6  # groups of not_all_honest listed at most (in seat order; above, an answer gives their number)
MAX_PURPOSE = 300  # characters of the purpose echoed in an answer

TRUST_RENAMED = ('"trust" was replaced by two parameters: "honest_if_good" (players whose claims count as honest '
                 'reports in every world where that player is good: a list of names, or "all" for every player; the '
                 'old "good" is "honest_if_good": "all") and "assume_honest" (players whose claims count as honest '
                 'reports in every world: a list of names, the old list)')
DECISION_KINDS = ('nominate', 'vote', 'shoot', 'night')
DECISION_RE = re.compile(r'^\s*(nominate|vote|shoot|night)\s*:\s*(\S.*?)\s*$', re.I | re.S)
DECISION_FORMS = ('"nominate: Gray", "nominate: nobody", "vote: yes on Ellis", "vote: no on Ellis", "shoot: Ellis" or '
                  '"night: Drew"')


def _did_you_mean(word, options):
    if not isinstance(word, str):
        return ''
    low = {o.lower(): o for o in options}
    hit = low.get(word.strip().lower()) or next(iter(difflib.get_close_matches(word.lower(), list(low), 1, 0.6)), None)
    return f' (did you mean {json.dumps(low.get(hit, hit))}?)' if hit else ''


def _names(players, value, param):
    if not isinstance(value, (list, tuple)) or not all(isinstance(x, str) for x in value):
        raise InputError(f'"{param}" is a list of player names, such as ["Blair"]'
                         + (', or "all"' if param == 'honest_if_good' else '')
                         + ('; for every player\'s claims read as honest reports where that player is good, use '
                            '"honest_if_good": "all"' if param == 'assume_honest' and value == 'all' else ''))
    bad = [x for x in value if x not in players]
    if bad:
        raise InputError(f'in {param}: {", ".join(json.dumps(x) for x in bad)} '
                         f'{"is not a player name" if len(bad) == 1 else "are not player names"}'
                         f'{_did_you_mean(bad[0], players)}; the players are {", ".join(players)}')
    return [p for p in players if p in set(value)]


def parse_honesty(players, assume_honest=None, honest_if_good=None):
    """The canonical honesty dict from the two model-facing parameters (None or [] means none). Raises InputError
    with a message that says how to fix the call."""
    ah = [] if assume_honest in (None, [], ()) else _names(players, assume_honest, 'assume_honest')
    if honest_if_good in (None, [], ()):
        hg = []
    elif honest_if_good == 'all':
        hg = 'all'
    else:
        hg = _names(players, honest_if_good, 'honest_if_good')
    return {'assume_honest': ah, 'honest_if_good': hg}


def honesty_echo(h):
    """The answer's record of the honesty what-ifs (model-facing keys): 'assuming_honest' and/or 'honest_if_good';
    nothing for the default reading (every claim counts unless its player is evil or a good player bluffing)."""
    h = h if isinstance(h, dict) else {'assume_honest': [], 'honest_if_good': 'all' if h == 'good' else []} \
        if h in ('good', None, []) else {'assume_honest': list(h), 'honest_if_good': []}
    out = {}
    if h['assume_honest']:
        out['assuming_honest'] = list(h['assume_honest'])
    if h['honest_if_good']:
        out['honest_if_good'] = h['honest_if_good'] if h['honest_if_good'] == 'all' else list(h['honest_if_good'])
    return out


def read_purpose(args, required=True):
    """(purpose, for_decision) of a query call: purpose is one plain sentence saying what the player wants to find
    out (required); for_decision, optional, names the decision and option the call weighs ("vote: yes on Ellis"),
    returned with its kind in lower case. Raises InputError with a message that says how to fix the call."""
    purpose = args.get('purpose')
    if purpose is None or not isinstance(purpose, str) or not purpose.strip():
        if required:
            raise InputError('"purpose" is required, and comes first: one plain sentence saying what you want to find '
                             'out with this call, for example "Is Ellis evil in every world where Drew is good?"')
        purpose = None
    decision = args.get('for_decision')
    if decision in (None, ''):
        decision = None
    else:
        m = DECISION_RE.match(decision) if isinstance(decision, str) else None
        if not m:
            raise InputError(f'"for_decision" names the decision and the option this call weighs, as {DECISION_FORMS}; '
                             'leave it out when the call does not weigh an option of a decision')
        decision = f'{m.group(1).lower()}: {m.group(2)}'
    return (purpose.strip() if purpose else None), decision


def purpose_echo(purpose, decision):
    """The answer's echo of a query's purpose (cut at MAX_PURPOSE characters) and for_decision."""
    out = {}
    if purpose:
        out['purpose'] = purpose if len(purpose) <= MAX_PURPOSE else purpose[:MAX_PURPOSE - 3] + '...'
    if decision:
        out['for_decision'] = decision
    return out


class WorldTracker:
    def __init__(self, players, me, character, solver='g4'):
        self.players, self.me, self.character = list(players), me, character
        self.correct = Rules(players, me, character, solver=solver)
        self.events, self.claims = [], []
        self.claim_label = None  # how answers name a claim (the tool server sets the id the model sees)
        # The seat is asked while the game goes on: the facts that hold once the game is seen to go on (Rules.pending:
        # a living Demon after a death, the executed player not a working Saint, no working Mayor at the end of a
        # 3-alive day without execution) are applied to every query at once, instead of only when the next fact
        # arrives. The tool server sets it for every seat (a seat is only ever asked during the game); offline
        # replays of a finished game leave it off at points where the game may have ended.
        self.game_goes_on = False

    # ---- input ------------------------------------------------------------------------------
    def add_event(self, event):
        """A hard fact: see README.md for the event types."""
        event = dict(event)
        self.correct.event(event)
        self.events.append(event)
        return {'ok': True, 'events': len(self.events)}

    def add_claim(self, claim):
        """A soft fact: {"seat": X, "character": C} or {"seat": X, "info": {"role": R, "night": n, ...}}.
        Binds only when X is trusted. Returns the claim id."""
        if not isinstance(claim, dict):
            raise InputError('a claim is an object: {"seat": X, "character": C} or {"seat": X, "info": {...}}')
        claim = dict(claim)
        seat = claim.get('seat')
        if not isinstance(seat, str) or seat not in self.players:
            raise InputError(f'unknown player {seat!r}')
        if 'info' not in claim and 'character' not in claim:
            raise InputError('a claim needs "character" or "info"')
        if 'info' in claim and not isinstance(claim['info'], dict):
            raise InputError('"info" must be an object such as {"role": "Empath", "night": 2, "number": 1}')
        if 'info' in claim and 'character' in claim and claim['character'] != claim['info'].get('role'):
            raise InputError('an info claim already claims its role as the character')
        cid = len(self.claims) + 1
        body = {k: v for k, v in claim.items() if k in ('character', 'info')}
        if 'info' in body:
            body = {'info': dict(body['info'])}
        self.correct.claim(cid, seat, body)
        self.claims.append({'id': cid, 'seat': seat, **body, 'active': True, 'after_events': len(self.events)})
        return {'id': cid}

    def add_admission(self, claim_id):
        """The claimant says that one of its own claims was false ("I lied, I am really the Empath"). The admission is
        a statement by that player with its own switch, like any claim: if it is an honest report, the old claim was
        not one (its guard is off: a good player's admitted claim is a bluff); if it is a lie, the old claim may still
        have been true. The old claim stays on file and keeps its own switch; a new claim ("really the Empath") is an
        ordinary claim. Encoded as one clause, guard(admission) -> not guard(old claim); the rules are not
        changed. Returns the admission's id."""
        old = next((c for c in self.claims if c['id'] == claim_id), None)
        if old is None or 'admits_false' in old:
            raise InputError(f'no claim {claim_id!r} that can be admitted false (an admission is about a character or '
                             'result claim)')
        if not old['active']:
            raise InputError(f'claim {claim_id!r} is withdrawn')
        aid = len(self.claims) + 1
        r = self.correct
        r.claim_lits[aid] = r.f.new()
        r.f.add([neg(self.guard(r, {'id': aid, 'seat': old['seat']})), neg(self.guard(r, old))])
        self.claims.append({'id': aid, 'seat': old['seat'], 'admits_false': claim_id, 'active': True,
                            'after_events': len(self.events)})
        return {'id': aid}

    def withdraw_claim(self, claim_id):
        """The claim was entered wrongly (or is no longer to be used): it no longer binds and has no switch. A claim the
        player says was false is not withdrawn but admitted false (add_admission)."""
        for c in self.claims:
            if c['id'] == claim_id:
                c['active'] = False
                return {'ok': True}
        raise InputError(f'no claim {claim_id!r}')

    def list_claims(self):
        return {'claims': [dict(c) for c in self.claims]}

    def snapshot(self):
        """Everything needed to rebuild this tracker (plain JSON): its seat, events and claims."""
        return {'players': self.players, 'me': self.me, 'character': self.character,
                'events': [dict(e) for e in self.events], 'claims': [dict(c) for c in self.claims]}

    @classmethod
    def restore(cls, snap):
        """Rebuild a tracker from snapshot() by replaying it (claims keep their ids)."""
        t = cls(snap['players'], snap['me'], snap['character'])
        events = snap['events']
        for c in sorted(snap['claims'], key=lambda c: c['id']):  # in the original interleaving
            while len(t.events) < c['after_events']:
                t.add_event(events[len(t.events)])
            if 'admits_false' in c:
                t.add_admission(c['admits_false'])
            else:
                t.add_claim({k: v for k, v in c.items() if k in ('seat', 'character', 'info')})
            if not c.get('active', True):
                t.withdraw_claim(c['id'])
        for ev in events[len(t.events):]:
            t.add_event(ev)
        return t

    # ---- helpers ---------------------------------------------------------------------------------
    def claimants(self):
        seats = {c['seat'] for c in self.claims if c['active']}
        return [p for p in self.players if p in seats]

    def claim_name(self, c):
        """'#3': how answers name claim c (claim_label, set by the tool server to the id on file)."""
        return self.claim_label(c) if self.claim_label else f'#{c["id"]}'

    def claim_what(self, c):
        """What claim c says, as entered: 'Chef', 'Chef, night 1, number 1', 'says #3 was false'."""
        if 'admits_false' in c:
            old = next((d for d in self.claims if d['id'] == c['admits_false']), {'id': c['admits_false']})
            return f'says {self.claim_name(old)} was false'
        if isinstance(c.get('info'), dict):
            info = dict(c['info'])
            role, night = info.pop('role', '?'), info.pop('night', '?')
            rest = ', '.join(f'{k} {json.dumps(v)}' for k, v in info.items())
            return f'{role}, night {night}' + (f', {rest}' if rest else '')
        return str(c.get('character'))

    def bluff_text(self, c):
        """The bluff switch of claim c in words: 'Gray, good, bluffed in #3 (Chef)'."""
        what = c['info'].get('role') if isinstance(c.get('info'), dict) else (
            'the admission' if 'admits_false' in c else c.get('character'))
        return f'{c["seat"]}, good, bluffed in {self.claim_name(c)} ({what})'

    @staticmethod
    def guard(r, c):
        """The literal 'claim c binds' on rules `r`: its player's trust switch and its own activation switch (the
        gate rules.claim made, shared through the gate cache). In the default reading an active claim's activation
        switch is free, so the guard is the claim's own honesty switch."""
        return r.f.AND(r.trust_var(c['seat']), r.claim_lits[c['id']])

    def bluff_lit(self, r, c, f=None):
        """The literal 'c's player is good and c is not an honest report' (the claim's bluff switch); built with
        `f.AND` (permanent) or a query's guarded gates when `f` is given."""
        g = f or r.f
        return g.AND([neg(r.E[r.ix[c['seat']]]), neg(self.guard(r, c))]) if f else \
            g.AND(neg(r.E[r.ix[c['seat']]]), neg(self.guard(r, c)))

    def _trusted(self, trust):
        """The claims that count, as given: a simple trust value as it is (a list of names, "all" as every claimant,
        "good" for every good seat), and the canonical honesty dict for a dict (see `honesty`)."""
        if isinstance(trust, dict):
            return self.honesty(trust)
        if trust in (None, '', [], ()):
            return []
        if trust == 'all':
            return self.claimants()
        if trust == 'good':
            return 'good'
        if not isinstance(trust, (list, tuple)):
            raise InputError('trust must be a list of player names, "all" or "good"')
        bad = [t for t in trust if t not in self.players]
        if bad:
            raise InputError(f'unknown players in trust: {bad}')
        return [p for p in self.players if p in set(trust)]

    def honesty(self, trust):
        """The canonical honesty dict {'assume_honest': [names], 'honest_if_good': 'all' | [names]} (names in seat
        order) from any accepted form: the dict itself (validated), or a simple trust value (a list of names = assume
        honest; "all" = every claimant assumed honest; "good" = honest_if_good "all"; None = nobody)."""
        if isinstance(trust, dict):
            unknown = sorted(set(trust) - {'assume_honest', 'honest_if_good'})
            if unknown:
                raise InputError(f'unknown honesty keys {unknown}')
            return parse_honesty(self.players, trust.get('assume_honest'), trust.get('honest_if_good'))
        t = self._trusted(trust)
        if t == 'good':
            return {'assume_honest': [], 'honest_if_good': 'all'}
        return {'assume_honest': list(t), 'honest_if_good': []}

    def _player_lits(self, r, h):
        """{player: [literals]} for the players the honesty dict names who have active claims: for assume_honest every
        active claim's guard (each claim binds); for honest_if_good (every claimant for "all") each active claim's
        (player evil or guard), a permanent gate cached per claim, so good(X) implies X's claims bind exactly as an
        assumed-honest player's do (no bluff switch for X)."""
        ah = set(h['assume_honest'])
        hg = set(self.players) if h['honest_if_good'] == 'all' else set(h['honest_if_good'])
        out = {}
        for c in self.claims:
            if not c['active'] or c['seat'] not in ah | hg:
                continue
            x = self.guard(r, c) if c['seat'] in ah else r.f.OR(r.E[r.ix[c['seat']]], self.guard(r, c))
            out.setdefault(c['seat'], []).append(x)
        return {p: out[p] for p in self.players if p in out}

    @staticmethod
    def goes_on_lits(r):
        """The facts that hold once the game is seen to go on (`Rules.pending`), as assumptions (Rules._flush makes the
        same literals permanent when the next fact arrives)."""
        return [x if kind in ('imp', 'not_heir') else neg(x) for kind, x in r.pending]

    def _base(self, r, trust=None, assume=None):
        """The base assumptions of a query: a withdrawn claim never binds; an active claim's activation switch is free
        (each claim may be a lie, at the cost of a bluff switch when its player is good); the honesty what-ifs
        (`trust`) as _player_lits; the hypotheses in `assume`."""
        lits = [-r.claim_lits[c['id']] for c in self.claims if not c['active']]
        if self.game_goes_on:
            lits += self.goes_on_lits(r)
        for xs in self._player_lits(r, self.honesty(trust)).values():
            lits += xs
        if not isinstance(assume, (list, tuple, type(None))):
            raise InputError('assume must be a list of hypotheses')
        lits += [r.hypothesis(h) for h in assume or []]
        return lits

    def honesty_conflicts(self, trust, assume=None, max_size=GROUP_SIZE, limit=GROUPS_SHOWN):
        """When no world fits the facts (and `assume`) with the players named in `trust` as assumed: the groups of those
        players (up to max_size) who cannot all be as assumed (searched by size up to max_size; a superset of a group
        found is skipped, so each group is minimal), every one of them, in seat order (not by size). Returns
        {'facts_consistent': False} when the facts and hypotheses alone admit no world, else {'facts_consistent': True,
        'groups', 'more': there are more than `limit` (an answer then gives their number, not a part of the list),
        'larger': no group of max_size or fewer was found}."""
        r = self.correct
        f = r.f
        base0 = self._base(r, None, assume)
        if not f.solve(base0):
            return {'facts_consistent': False}
        sw = list(self._player_lits(r, self.honesty(trust)).items())
        found = []
        for size in range(1, max_size + 1):
            for combo in combinations(sw, size):
                names = {s for s, _ in combo}
                if any(set(g) <= names for g in found):
                    continue
                if not f.solve(base0 + [x for _, xs in combo for x in xs]):
                    found.append([s for s, _ in combo])
        order = {p: i for i, p in enumerate(self.players)}
        found.sort(key=lambda grp: [order[p] for p in grp])
        return {'facts_consistent': True, 'groups': found, 'more': len(found) > limit, 'larger': not found}

    @staticmethod
    def _possible(r, base, targets):
        """The keys whose literal holds in at least one world, or None if no world fits."""
        f = r.f
        if not f.solve(base):
            return None
        out, rest, m = set(), [], f.model
        for k, x in targets:
            if f.true(x, m):
                out.add(k)
            elif x is not False:
                rest.append((k, x))
        while rest:
            k, x = rest.pop()
            if f.solve(base + [x]):
                m = f.model
                out.add(k)
                keep = []
                for k2, x2 in rest:
                    if f.true(x2, m):
                        out.add(k2)
                    else:
                        keep.append((k2, x2))
                rest = keep
        return out

    def _facts(self, r, base):
        targets = []
        for s in range(r.n):
            for c in ALL:
                targets.append((('char', s, c), r.char_now(s, c)))
            targets += [(('evil', s), r.E[s]), (('good', s), neg(r.E[s])), (('demon', s), r.demon_now(s))]
        for c in ALL:
            targets += [(('in', c), r.U[c]), (('out', c), neg(r.U[c]))]
        return self._possible(r, base, targets)

    def _inconsistent(self, trust, assume=None):
        """No world fits: with the groups of the players named in trust who cannot all be as assumed (honesty_conflicts)."""
        return {'consistent': False, 'trust': self._trusted(trust),
                'note': 'no world fits these facts' + (' with these players assumed honest' if trust else ''),
                'honesty_conflicts': self.honesty_conflicts(trust, assume)}

    # ---- queries (a library API for the soundness checker and the tests; the model asks through formula.py) --------
    def demon_candidates(self, trust=None, assume=None):
        """Which seats can be the (living) Demon now."""
        r = self.correct
        base = self._base(r, trust, assume)
        poss = self._possible(r, base, [(s, r.demon_now(s)) for s in range(r.n)])
        if poss is None:
            return self._inconsistent(trust, assume)
        cands = [p for i, p in enumerate(self.players) if i in poss]
        return {'consistent': True, 'trust': self._trusted(trust), 'candidates': cands, 'count': len(cands)}

    def certain_facts(self, trust=None, assume=None):
        """What is true in every remaining world, and each seat's remaining characters."""
        r = self.correct
        poss = self._facts(r, self._base(r, trust, assume))
        if poss is None:
            return self._inconsistent(trust, assume)
        seats, certain, demons = {}, [], []
        for s, name in enumerate(self.players):
            chars = [c for c in ALL if ('char', s, c) in poss]
            align = [a for a in ('good', 'evil') if (a, s) in poss]
            demon = ('demon', s) in poss
            seats[name] = {'characters': chars, 'alignment': align, 'can_be_demon': demon,
                           'alive': s in r.alive}
            if len(chars) == 1:
                certain.append(f'{name} is the {chars[0]}')
            elif len(align) == 1:
                certain.append(f'{name} is {align[0]}')
            if demon:
                demons.append(name)
        in_play = [c for c in ALL if ('out', c) not in poss]
        not_in_play = [c for c in ALL if ('in', c) not in poss]
        certain += [f'the {c} is in play' for c in in_play]
        return {'consistent': True, 'trust': self._trusted(trust), 'certain': certain,
                'demon_candidates': demons, 'not_in_play': not_in_play,
                'you_may_be_the_drunk': ('char', r.me, 'Drunk') in poss, 'seats': seats}

    def check(self, assume, trust=None):
        """Is there a world where all these hypotheses hold? (hypothesis forms: README.md)"""
        r = self.correct
        return {'possible': r.f.solve(self._base(r, trust, assume)), 'trust': self._trusted(trust)}


# ---- tool descriptions for a language model (offered by tool_server.py) ---------------------------------------
EXAMPLE_CLAIMANTS = ('Blair', 'Casey')  # the names the examples use for a player with claims, or a trusted one


def example_names(players, me, names=EXAMPLE_CLAIMANTS, avoid=()):
    """The names an example uses for claimants and trusted players: `names`, except that the seat's own name is
    replaced by the first other player not otherwise named (`names`, `avoid`), because a seat enters no claims about
    itself and trusting itself means nothing. Without the players, or when the seat is not among `names`, the names
    are returned unchanged, so every other seat's definitions stay as they were."""
    if not players or me not in names:
        return list(names)
    spare = [p for p in players if p != me and p not in names and p not in avoid]
    return [spare[0] if n == me and spare else n for n in names]


def honest_if_good_text(b='Blair', c='Casey'):
    return ('A what-if: players whose claims count as honest reports in every world where that player is good, which '
            'rules out their bluffs (where that player is evil, their claims may still be lies). A list of names, or '
            f'"all" for every player. Example: ["{b}", "{c}"].')


def assume_honest_text(b='Blair'):
    return ('A what-if: players whose claims count as honest reports in every world, whatever their alignment (so a '
            'player who claims a good character is then good). A list of names; use it to test one player\'s story. A '
            f'player in both lists counts as here. Example: ["{b}"].')


HONESTY_COMMON = (' Without either, every claim counts unless its player is evil or a good player bluffing, and nothing '
                  'is assumed about who is honest. An honest report is what the player was shown: their ability result '
                  'counts only if they were also sober and not poisoned that night. Set it here, never inside the '
                  'formula.')
PURPOSE_TEXT = ('Required, and written first: one plain sentence saying what you want to find out with this call, as a '
                'question, for example "Is Ellis evil if Drew is good?". It is repeated in the answer, so you can check '
                'that the answer is to that question.')
FOR_DECISION_TEXT = ('Only when the call weighs an option of a decision you are about to take: the decision and the '
                     f'option, as {DECISION_FORMS}. It is repeated in the answer.')
_INFO_TEXT = ('An ability result: "role", "night" (the night it was given: night 1 is the first night, day n '
              'follows night n; Washerwoman, Librarian, Investigator and Chef learn on night 1), and by role: '
              'Washerwoman, Librarian, Investigator: "players" [2 names] and "character" (Librarian "zero '
              'Outsiders": "players" []); Chef, Empath: "number"; Fortune Teller: "players" [2 names] and "yes" '
              'true/false; Undertaker: "player" (the executed player) and "character"; Ravenkeeper: "player" (the '
              'one chosen) and "character"; Monk: "player" (the one protected).')


def claim_tool_specs(players=None, me=None):
    """The claim tools (add_claims, withdraw_claim, list_claims) in the Anthropic tool format (name, description,
    input_schema). With the game's players, names are listed in the schema, so the definitions are fixed for a whole
    game (they are part of the cached prompt). The examples' claimants are never the seat itself (example_names)."""
    others = [p for p in players or [] if p != me]
    b, c = example_names(players, me)
    seat = {'type': 'string', **({'enum': others} if others else {})}
    claim = {'type': 'object', 'properties': {
        'seat': seat, 'character': {'type': 'string', 'enum': list(ALL)},
        'info': {'type': 'object', 'description': _INFO_TEXT}}, 'required': ['seat']}
    return [
        {'name': 'add_claims', 'description':
            'Enter what other players said about themselves, as soon as they say it; one or more claims per '
            f'call. A claim is a character, {{"seat": "{b}", "character": "Empath"}}, or an ability result, '
            f'{{"seat": "{b}", "info": {{"role": "Empath", "night": 2, "number": 1}}}} (it also claims the role). '
            'Every claim counts, unless its player is evil or a good player bluffing (answers say which bluffs a '
            'conclusion rests on), and an ability result only if that player was also sober and healthy that night. '
            f'Not for your own information: the tracker has it already. Example: {{"claims": [{{"seat": "{b}", "character": "Empath"}}, {{"seat": "{c}", '
            '"info": {"role": "Chef", "night": 1, "number": 0}}]}. Returns the new claim ids.',
         'input_schema': {'type': 'object', 'properties': {'claims': {'type': 'array', 'items': claim}},
                          'required': ['claims']}},
        {'name': 'withdraw_claim', 'description':
            'Take a claim back, by its id, for one of two reasons. "entered wrongly": you entered it by mistake, so it '
            'stops counting. "admitted false": its player now says it was not true ("I lied, I am really the '
            'Empath"); the claim stays on file and the admission is entered as that player\'s statement, which may '
            'itself be a bluff (enter the new claim, if any, with add_claims). Example: {"id": 3, "reason": '
            '"admitted false"}.',
         'input_schema': {'type': 'object', 'properties': {
             'id': {'type': 'integer'},
             'reason': {'type': 'string', 'enum': ['entered wrongly', 'admitted false']}},
             'required': ['id', 'reason']}},
        {'name': 'list_claims', 'description':
            'The claims entered so far, one per line with its id; withdrawn ones are marked. Example: {}.',
         'input_schema': {'type': 'object', 'properties': {}}},
    ]


