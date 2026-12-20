"""Trouble Brewing as this repo's engine runs it, encoded as SAT clauses for one seat's point of view.

A satisfying assignment is a world: every seat's starting character, the Drunk's apparent character,
the Fortune Teller's red herring, and for each night the Poisoner's target, the Monk's protection, the
Imp's target, a Mayor bounce and the new Imp after a starpass. Who is the living Imp is tracked per
"epoch" (a new epoch starts at every death, the only moment the Demon can move). Everything public
(who is alive, how many) is a Python constant, so the clauses only carry what is hidden.

Each rule follows the engine (clocktower/state.py, clocktower/game.py), including where the
Storyteller has discretion: a Storyteller choice becomes an unconstrained variable or an existential
("some registration of the Spy/Recluse gives this number"), so every value the engine may produce is
allowed. A drunk or poisoned player's information is unconstrained.
"""
from __future__ import annotations

from ..characters import ALL, MINIONS, OUTSIDERS, SETUPS, TOWNSFOLK
from .cnf import CNF, neg

EVIL = MINIONS + ['Imp']
PAIR_GROUP = {'Washerwoman': TOWNSFOLK, 'Librarian': OUTSIDERS, 'Investigator': MINIONS}
FIRST_NIGHT_ONLY = ('Washerwoman', 'Librarian', 'Investigator', 'Chef')
INFO_ROLES = ('Washerwoman', 'Librarian', 'Investigator', 'Chef', 'Empath', 'Fortune Teller', 'Undertaker',
              'Ravenkeeper', 'Monk', 'Butler')


class InputError(ValueError):
    """An event or claim that does not fit the game so far (wrong name, night not reached, ...)."""


class Rules:
    def __init__(self, players, me, character, solver='g4'):
        if len(set(players)) != len(players) or len(players) not in SETUPS:
            raise InputError(f'need {min(SETUPS)}-{max(SETUPS)} distinct player names')
        if me not in players:
            raise InputError(f'{me} is not a player')
        if character not in ALL or character == 'Drunk':
            raise InputError(f'{character} is not a character a player can be shown')
        f = self.f = CNF(solver)
        self.players, self.n = list(players), len(players)
        self.ix = {p: i for i, p in enumerate(players)}
        self.me, self.my_char = self.ix[me], character
        n = self.n
        seats = range(n)

        # ---- setup --------------------------------------------------------------------------
        self.S = [{c: f.new() for c in ALL} for _ in seats]          # starting (true) character
        for s in seats:
            f.exactly_one([self.S[s][c] for c in ALL])
        for c in ALL:
            f.at_most_one([self.S[s][c] for s in seats])
        self.U = {c: f.OR(*[self.S[s][c] for s in seats]) for c in ALL}  # in play
        tf, os_, mn = SETUPS[n]
        f.card_equals([self.S[s]['Imp'] for s in seats], 1)
        f.card_equals([self.U[c] for c in MINIONS], mn)
        f.card_equals([self.U[c] for c in OUTSIDERS], os_ + 2, guard=self.U['Baron'])
        f.card_equals([self.U[c] for c in OUTSIDERS], os_, guard=neg(self.U['Baron']))
        self.E = [f.OR(*[self.S[s][c] for c in EVIL]) for s in seats]  # alignment never changes here
        # the Drunk believes they are a Townsfolk that is not in play
        self.DA = {c: f.new() for c in TOWNSFOLK}
        f.exactly_one_if(list(self.DA.values()), self.U['Drunk'])
        for c in TOWNSFOLK:
            f.add([-self.DA[c], neg(self.U[c])])
        # a red herring exists iff someone is shown the Fortune Teller (the Drunk too); a good player
        self.RH = [f.new() for _ in seats]
        f.exactly_one_if(self.RH, self.shown_in_play('Fortune Teller'))
        for s in seats:
            f.add([-self.RH[s], neg(self.E[s])])
        f.require(self.shown(self.me, character))

        # ---- timeline state -------------------------------------------------------------------
        self.D = [[self.S[s]['Imp'] for s in seats]]   # per epoch: the living Imp
        self.I = [list(self.D[0])]                      # per epoch: has the Imp character (dead ones too)
        self.alive = set(seats)
        self.night = 0                                  # last night encoded (at its dawn)
        self.nights = {}                                # n -> record of that night's variables
        self.SU = False                                 # the Slayer has used their ability
        self.VU = False                                 # the Virgin has been nominated
        self.executed = {}                              # day -> seat executed (who died) that day
        self.executed_today = False
        self.pending = []                               # facts that hold once the game is seen to go on
        self.buffer = []                                # this seat's night items, waiting for their dawn
        self.shooters = set()
        self.ft_yes = set()                             # seats named in a YES Fortune Teller result
        self.over = False
        self.trust, self.claim_lits = {}, {}
        self.G = None                                   # 'every good seat is truthful' (good_truthful)
        # every place the rules let an impaired or misregistering player off the hook, as (key -> literals that are
        # true when that escape was used): the switches of the stories (stories.py)
        self.escapes = {}

    def _escape(self, key, lit):
        if lit is not False:
            self.escapes.setdefault(key, []).append(lit)

    def escape_text(self, key):
        kind, s = key[0], self.players[key[1]]
        if kind == 'drunk':
            return f'{s} is the Drunk'
        if kind == 'poison':
            return f'{s} was poisoned on night {key[2]} (and day {key[2]})'
        if kind == 'misreg':
            return f'{s} misregistered (the Spy or the Recluse)'
        return f"{s} is the Fortune Teller's red herring"

    # ---- basic predicates ---------------------------------------------------------------------
    @property
    def e(self):
        return len(self.D) - 1

    def char_at(self, s, c, e):
        """Seat s has character c in epoch e (a Minion who became the Imp is the Imp from then on)."""
        if c == 'Imp':
            return self.I[e][s]
        if c in MINIONS:
            return self.f.AND(self.S[s][c], neg(self.I[e][s]))
        return self.S[s][c]

    def shown(self, s, c):
        """Seat s believes they are c (only the Drunk believes something false, and only a Townsfolk)."""
        if c == 'Drunk':
            return False
        if c in TOWNSFOLK:
            return self.f.OR(self.S[s][c], self.f.AND(self.S[s]['Drunk'], self.DA[c]))
        return self.S[s][c]

    def shown_in_play(self, c):
        return self.f.OR(self.U[c], self.f.AND(self.U['Drunk'], self.DA[c])) if c in TOWNSFOLK else self.U[c]

    def holder(self, s, c, e):
        """Seat s holds ability c (as the engine checks it)."""
        return self.char_at(s, c, e)

    def works(self, s, c, e, poison):
        """s holds ability c and is not poisoned (the engine's `works`, minus the alive check)."""
        h = self.holder(s, c, e)
        if poison is None:
            return h
        return self.f.AND(h, neg(poison[s]))

    def impaired(self, s, poison):
        return self.f.OR(self.S[s]['Drunk'], poison[s] if poison else False)

    def spy_flex(self, s, e, poison):
        return self.f.AND(self.S[s]['Spy'], neg(self.I[e][s]), neg(poison[s]) if poison else True)

    def recluse_flex(self, s, poison):
        return self.f.AND(self.S[s]['Recluse'], neg(poison[s]) if poison else True)

    def can_reg_evil(self, s, e, poison):
        return self.f.OR(self.E[s], self.spy_flex(s, e, poison), self.recluse_flex(s, poison))

    def can_reg_good(self, s, e, poison):
        return self.f.OR(neg(self.E[s]), self.spy_flex(s, e, poison), self.recluse_flex(s, poison))

    def can_reg_as(self, s, c, e, poison):
        """Some legal registration shows seat s as character c (state.registers_as)."""
        return self.f.OR(self.true_as(s, c, e), self.flex_as(s, c, e, poison))

    def true_as(self, s, c, e):
        """Seat s registers as character c by being it (no misregistration): the part of can_reg_as that needs no
        Spy or Recluse registering as something they are not."""
        if c in TOWNSFOLK or c in OUTSIDERS:
            return self.S[s][c]
        if c in MINIONS:
            return self.char_at(s, c, e)
        return self.I[e][s]

    def flex_as(self, s, c, e, poison):
        """Seat s could register as c without being it: a Spy as a Townsfolk or an Outsider, a Recluse as a Minion or
        the Imp (the other part of can_reg_as)."""
        if c in TOWNSFOLK or c in OUTSIDERS:
            return self.spy_flex(s, e, poison)
        return self.recluse_flex(s, poison)

    def misreg_evil(self, s, reg):
        """Seat s's registration `reg` (true = counted as evil) is not what s is: a misregistration."""
        return self.f.OR(self.f.AND(reg, neg(self.E[s])), self.f.AND(neg(reg), self.E[s]))

    def must_demon_ft(self, s, e):
        return self.f.OR(self.I[e][s], self.RH[s])

    def can_demon_ft(self, s, e, poison):
        return self.f.OR(self.must_demon_ft(s, e), self.recluse_flex(s, poison))

    def living_imp(self, e=None):
        return self.f.OR(*self.D[self.e if e is None else e])

    def neighbours(self, s, alive):
        out = []
        for step in (-1, 1):
            i = s
            for _ in range(self.n - 1):
                i = (i + step) % self.n
                if i in alive and i != s:
                    out.append(i)
                    break
        if len(out) == 2 and out[0] == out[1]:
            out = out[:1]
        return out

    def seat(self, name):
        if name not in self.ix:
            raise InputError(f'unknown player {name!r}')
        return self.ix[name]

    # ---- events -------------------------------------------------------------------------------
    FIELDS = {'evil_team': (), 'my_action': ('night', 'role'), 'my_info': ('night', 'role'),
              'grimoire': ('night', 'characters'), 'dawn': ('night', 'deaths'), 'became_imp': (),
              'slayer_shot': ('shooter', 'target', 'died'), 'nomination': ('nominator', 'nominee'),
              'execution': ('player', 'died'), 'no_execution': (), 'game_over': ('reason',)}

    def validate(self, ev):
        """Raise InputError for an event that does not fit, before anything is changed."""
        t = ev.get('type')
        if self.over:
            raise InputError('the game is over')
        if t not in self.FIELDS:
            raise InputError(f'unknown event type {t!r}; one of {sorted(self.FIELDS)}')
        missing = [k for k in self.FIELDS[t] if k not in ev]
        if missing:
            raise InputError(f'{t} needs {missing}')
        if t != 'my_info':
            for k in ('shooter', 'target', 'nominator', 'nominee', 'player', 'demon'):
                if ev.get(k) is not None:
                    self.seat(ev[k])
        for k in ('deaths', 'targets', 'minions'):
            for x in ev.get(k) or []:
                self.seat(x)
        if t in ('slayer_shot', 'nomination', 'execution', 'no_execution') and self.night < 1:
            raise InputError('day events need the dawn of night 1 first')
        if t in ('my_info', 'my_action', 'grimoire') or (t == 'became_imp' and 'night' in ev):
            if not isinstance(ev['night'], int) or ev['night'] <= self.night:
                raise InputError(f'night {ev["night"]!r} is already over (its dawn came) or not a number')
        if t == 'evil_team':
            if self.my_char not in EVIL:
                raise InputError('evil_team is for an evil viewer')
            bad = [b for b in ev.get('bluffs') or [] if b not in ALL]
            if bad:
                raise InputError(f'unknown characters {bad}')
        if t == 'my_info':
            if ev['role'] not in INFO_ROLES or ev['role'] in ('Monk', 'Butler'):
                raise InputError(f'no ability result for {ev["role"]!r} (the Monk\'s choice is a my_action)')
            if ev['role'] != self.my_char:
                raise InputError(f'{self.players[self.me]} is shown {self.my_char}, not {ev["role"]}')
            why = self._malformed(ev['role'], ev) or self._structure(self.me, ev['role'], ev)
            if why:
                raise InputError(f'impossible {ev["role"]} result: {why}')
        if t == 'became_imp' and self.my_char not in EVIL:
            raise InputError('only an evil seat can become the Imp')
        if t == 'my_action' and not (ev['role'] == self.my_char or (ev['role'] == 'Imp' and self.my_char in EVIL)):
            raise InputError(f'{self.players[self.me]} is shown {self.my_char}, not {ev["role"]}')
        if t == 'my_action' and ev['role'] == 'Monk' and ev.get('targets'):
            info = {'role': 'Monk', 'night': ev['night'], 'player': ev['targets'][0]}
            rec = {'alive_start': self.alive}  # the night has not dawned yet: who is alive now
            why = (self._malformed('Monk', info) or self._timing(self.me, 'Monk', ev['night'], rec, info)
                   or self._structure(self.me, 'Monk', info))
            if why:
                raise InputError(f'{self.players[self.me]} cannot have made that Monk choice: {why}')
        if t == 'grimoire' and self.my_char != 'Spy':
            raise InputError('only the Spy sees the Grimoire')
        if t == 'grimoire':
            chars = ev['characters']
            if not isinstance(chars, dict) or any(not isinstance(c, str) or c not in ALL for c in chars.values()):
                raise InputError('grimoire characters must map player names to characters')
            for x in chars:
                self.seat(x)
            if ev.get('drunk_as') is not None and ev['drunk_as'] not in TOWNSFOLK:
                raise InputError('drunk_as must be a Townsfolk')
            for k in ('poisoned', 'protected', 'red_herring'):
                if ev.get(k) is not None:
                    self.seat(ev[k])
        if t == 'dawn':
            if ev['night'] != self.night + 1:
                raise InputError(f'expected the dawn of night {self.night + 1}, got night {ev["night"]}')
            deaths = [self.seat(x) for x in ev['deaths']]
            if len(deaths) > 1 or (ev['night'] == 1 and deaths) or any(d not in self.alive for d in deaths):
                raise InputError('at most one player dies at night (none on night 1), and only a living one')
            alive = self.alive - set(deaths)
            rec = {'alive_start': self.alive, 'alive_info': alive, 'death': deaths[0] if deaths else None}
            for x in self.buffer:  # this seat's own items for the night must fit its timing rules
                if x['night'] == ev['night'] and x['type'] == 'my_info':
                    why = self._timing(self.me, x['role'], x['night'], rec, x)
                    if why:
                        raise InputError(f'{self.players[self.me]} cannot have been shown that: {why}')
                if x['night'] == ev['night'] and x['type'] == 'became_imp' and not deaths:
                    raise InputError('became_imp without a death that night')
        if t in ('slayer_shot', 'execution') and ev['died']:
            victim = self.seat(ev.get('target', ev.get('player')))
            if victim not in self.alive:
                raise InputError('a dead player cannot die again')
        if t == 'slayer_shot' and ev['shooter'] == ev['target']:
            raise InputError('a Slayer shot needs a target other than the shooter')
        if t == 'became_imp' and 'night' not in ev and self.e == 0:
            raise InputError('became_imp without a death')

    def event(self, ev):
        t = ev.get('type')
        self.validate(ev)
        if t == 'game_over':
            return self._game_over(ev)
        if t == 'became_imp':
            return self._became_imp(ev)
        self._flush()  # any further event means the game went on
        if t in ('my_info', 'my_action', 'grimoire'):
            self.buffer.append(ev)
        elif t == 'evil_team':
            self._evil_team(ev)
        elif t == 'dawn':
            self._night(ev['night'], [self.seat(x) for x in ev['deaths']])
        elif t == 'slayer_shot':
            self._shot(self.seat(ev['shooter']), self.seat(ev['target']), bool(ev['died']))
        elif t == 'nomination':
            self._nomination(self.seat(ev['nominator']), self.seat(ev['nominee']), bool(ev.get('virgin_execution')))
        elif t == 'execution':
            self._execution(self.seat(ev['player']), bool(ev['died']))
        elif t == 'no_execution':
            self._no_execution()

    def _flush(self):
        for kind, lit in self.pending:
            self.f.require(lit if kind in ('imp', 'not_heir') else neg(lit))
        self.pending = []

    def _game_over(self, ev):
        reason = ev.get('reason') or ''
        kinds = dict(self.pending)
        if 'Demon is dead' in reason:
            self.f.require(neg(self.living_imp()))
        elif 'was the Saint' in reason and 'saint' in kinds:
            self.f.require(kinds['saint'])
        elif 'Mayor lives' in reason and 'mayor' in kinds:
            self.f.require(kinds['mayor'])
        elif 'two players remain' in reason:
            self.f.require(self.living_imp())
        self.pending = []
        self.over = True

    def _became_imp(self, ev):
        if 'night' in ev:  # a starpass: settled at that night's dawn
            if ev['night'] <= self.night:
                raise InputError('became_imp for a night already over')
            self.buffer.append(ev)
            return
        # the Scarlet Woman taking over by day: the latest death
        if self.e == 0:
            raise InputError('became_imp without a death')
        self.pending = [(k, x) for k, x in self.pending if k != 'not_heir']
        self.f.require(self.f.AND(self.D[self.e][self.me], neg(self.D[self.e - 1][self.me])))

    def _evil_team(self, ev):
        f = self.f
        me_evil = self.my_char in EVIL
        if not me_evil:
            raise InputError('evil_team is for an evil viewer')
        known = {self.me}
        if ev.get('demon'):
            d = self.seat(ev['demon'])
            f.require(self.S[d]['Imp'])
            known.add(d)
        for m in ev.get('minions', []):
            s = self.seat(m)
            f.require(f.OR(*[self.S[s][c] for c in MINIONS]))
            known.add(s)
        for s in range(self.n):  # the intro names the whole evil team
            if s not in known:
                f.require(neg(self.E[s]))
        for b in ev.get('bluffs', []):
            if b not in ALL:
                raise InputError(f'unknown character {b!r}')
            f.require(neg(self.U[b]))

    # ---- night ----------------------------------------------------------------------------------
    def _night(self, n, deaths):
        f = self.f
        if n != self.night + 1:
            raise InputError(f'expected the dawn of night {self.night + 1}, got night {n}')
        if len(deaths) > 1 or (n == 1 and deaths) or any(d not in self.alive for d in deaths):
            raise InputError('at most one player dies at night (none on night 1), and only a living one')
        e0, alive0 = self.e, set(self.alive)
        seats = range(self.n)
        rec = {'n': n, 'e_start': e0, 'alive_start': alive0, 'M': None, 'K': None, 'death': None}
        # the Poisoner (if a living one exists) poisons any player, the dead too
        poisoner = f.OR(*[self.char_at(s, 'Poisoner', e0) for s in alive0])
        P = [f.new() for _ in seats]
        f.exactly_one_if(P, poisoner)
        rec['P'] = P
        cleared = False
        if n >= 2:
            # the Monk (if working) protects another player
            monk = f.OR(*[self.works(s, 'Monk', e0, P) for s in alive0])
            M = [f.new() for _ in seats]
            f.exactly_one_if(M, monk)
            for s in seats:
                f.add([-M[s], neg(self.holder(s, 'Monk', e0))])
            # the Imp picks any player; a poisoned Imp does nothing
            K = [f.new() for _ in seats]
            f.exactly_one_if(K, self.living_imp(e0))
            D0 = self.D[e0]
            acts = f.OR(*[f.AND(D0[s], -P[s]) for s in alive0])
            soldier = {s: self.works(s, 'Soldier', e0, P) for s in alive0}
            mayor = {s: self.works(s, 'Mayor', e0, P) for s in alive0}
            starpass = f.AND(acts, f.OR(*[f.AND(K[s], D0[s], -M[s]) for s in alive0]))
            direct = {t: f.AND(acts, K[t], neg(D0[t]), neg(soldier[t]), -M[t], neg(mayor[t])) for t in alive0}
            bounce = f.AND(acts, f.OR(*[f.AND(K[m], neg(D0[m]), mayor[m], -M[m]) for m in alive0]))
            B = [f.new() for _ in seats]  # a Mayor bounce: anyone living but the Imp, a working Soldier, the protected
            f.exactly_one_if(B, bounce)
            for v in seats:
                if v in alive0:
                    f.add([-B[v], neg(D0[v])])
                    f.add([-B[v], neg(soldier[v])])
                    f.add([-B[v], -M[v]])
                else:
                    f.add([-B[v]])
            for t in alive0:
                died = f.OR(f.AND(starpass, D0[t]), direct[t], f.AND(bounce, B[t]))
                f.require(died if t in deaths else neg(died))
            for s in alive0:  # escapes: a poisoned Imp; a drunk or poisoned Monk, or targeted Soldier/Mayor
                self._escape(('poison', s, n), f.AND(D0[s], P[s]))
                self._escape(('drunk', s), f.AND(self.S[s]['Drunk'], self.DA['Monk']))
                self._escape(('poison', s, n), f.AND(self.S[s]['Monk'], P[s]))
                for role in ('Soldier', 'Mayor'):
                    self._escape(('drunk', s), f.AND(K[s], self.S[s]['Drunk'], self.DA[role]))
                    self._escape(('poison', s, n), f.AND(K[s], self.S[s][role], P[s]))
            rec.update(M=M, K=K, B=B)
            if deaths:
                d = deaths[0]
                rec['death'] = d
                was_poisoner = self.char_at(d, 'Poisoner', e0)
                heir_poisoner = self._death(d, 'night', poison=P, night=n)
                cleared = f.OR(was_poisoner, heir_poisoner)
        rec['PA'] = [f.AND(P[s], neg(cleared)) for s in seats]  # poison after the kill: info and the day
        rec['e_info'], rec['alive_info'] = self.e, set(self.alive)
        self.nights[n] = rec
        self.night = n
        self.executed_today = False
        # this seat's own night items
        items, self.buffer = [x for x in self.buffer if x['night'] == n], [x for x in self.buffer if x['night'] != n]
        became = any(x['type'] == 'became_imp' for x in items)
        if rec['death'] is not None and self.my_char in EVIL:  # the new Imp, and only they, is told
            newly = f.AND(self.D[self.e][self.me], neg(self.D[self.e - 1][self.me]))
            f.require(newly if became else neg(newly))
        elif became:
            raise InputError('became_imp without a death that night')
        for x in items:
            if x['type'] == 'my_info':
                self._info(self.me, x, True, hard=True)
            elif x['type'] == 'my_action':
                self._action(x)
            elif x['type'] == 'grimoire':
                self._grimoire(x)

    def _death(self, d, when, poison, night):
        """Seat d dies now. If d was the Imp, the Demon may move (starpass at night, the Scarlet Woman
        by day). Opens a new epoch. Returns the literal 'the new Imp was the Poisoner' (night only)."""
        f = self.f
        e0, before = self.e, len(self.alive)
        D0, seats = self.D[e0], range(self.n)
        was_imp = D0[d]
        living = [s for s in self.alive if s != d]
        sw = {s: f.AND(self.works(s, 'Scarlet Woman', e0, poison), before >= 5) for s in living}
        for s in living:
            self._escape(('poison', s, night), f.AND(was_imp, self.char_at(s, 'Scarlet Woman', e0), poison[s]))
        heir_poisoner = False
        if when == 'night':
            # the Scarlet Woman if she can, else the Storyteller picks any living Minion (else none)
            minion = {s: f.OR(*[self.char_at(s, m, e0) for m in MINIONS]) for s in living}
            H = {s: f.new() for s in living}
            f.at_most_one(list(H.values()))
            any_sw = f.OR(*sw.values())
            for s in living:
                f.add([-H[s], was_imp])
                f.add([-H[s], minion[s]])
                f.add([neg(was_imp), neg(any_sw), H[s], neg(sw[s])])
                f.add([neg(was_imp), neg(any_sw), -H[s], sw[s]])
            f.add([neg(was_imp), neg(f.OR(*minion.values()))] + list(H.values()))
            heir_poisoner = f.OR(*[f.AND(H[s], self.char_at(s, 'Poisoner', e0)) for s in living])
        else:
            H = {s: f.AND(was_imp, sw[s]) for s in living}
        D1 = [False] * self.n
        for s in living:
            D1[s] = f.OR(D0[s], H[s])
        self.D.append(D1)
        self.I.append([f.OR(self.I[e0][s], D1[s]) for s in seats])
        self.alive.discard(d)
        self.pending.append(('imp', self.living_imp()))
        if when != 'night' and self.my_char in EVIL:
            self.pending.append(('not_heir', neg(f.AND(D1[self.me], neg(D0[self.me])))))
        return heir_poisoner

    # ---- day ------------------------------------------------------------------------------------
    def _shot(self, a, t, died):
        f = self.f
        if a == t:
            raise InputError('a Slayer shot needs a target other than the shooter')
        PA, e = self.nights[self.night]['PA'], self.e
        self.shooters.add(a)
        uses = f.AND(a in self.alive, self.holder(a, 'Slayer', e), neg(self.SU))
        hits = f.AND(uses, -PA[a], t in self.alive)
        kill_imp = f.AND(hits, self.D[e][t])
        self._escape(('drunk', a), f.AND(self.S[a]['Drunk'], self.DA['Slayer']))
        self._escape(('poison', a, self.night), f.AND(uses, PA[a]))
        if died:
            if t not in self.alive:
                raise InputError('a dead player cannot die again')
            f.require(f.OR(kill_imp, f.AND(hits, self.recluse_flex(t, PA))))
            self._escape(('misreg', t), f.AND(hits, self.recluse_flex(t, PA)))
            self.SU = f.OR(self.SU, uses)
            self._death(t, 'day', poison=PA, night=self.night)
        else:
            f.require(neg(kill_imp))
            self.SU = f.OR(self.SU, uses)

    def _nomination(self, a, v, triggered):
        f = self.f
        PA, e = self.nights[self.night]['PA'], self.e
        is_virgin = self.holder(v, 'Virgin', e)
        townsfolk = f.OR(*[self.S[a][c] for c in TOWNSFOLK])
        base = f.AND(is_virgin, neg(self.VU), v in self.alive, -PA[v])
        must = f.AND(base, townsfolk)
        can = f.AND(base, f.OR(townsfolk, self.spy_flex(a, e, PA)))
        f.require(can if triggered else neg(must))
        first = f.AND(is_virgin, neg(self.VU))
        self._escape(('drunk', v), f.AND(neg(self.VU), self.S[v]['Drunk'], self.DA['Virgin']))
        self._escape(('poison', v, self.night), f.AND(first, PA[v]))
        self._escape(('drunk', a), f.AND(first, self.S[a]['Drunk']))
        if triggered:  # the Spy registered as a Townsfolk only if the Virgin fired; else it registered as itself
            self._escape(('misreg', a), f.AND(first, self.spy_flex(a, e, PA)))
        self.VU = f.OR(self.VU, is_virgin)

    def _execution(self, x, died):
        self.executed_today = True
        if not died:
            return
        if x not in self.alive:
            raise InputError('an execution that kills needs a living player')
        PA, e = self.nights[self.night]['PA'], self.e
        self.pending.append(('saint', self.works(x, 'Saint', e, PA)))
        self._escape(('poison', x, self.night), self.f.AND(self.S[x]['Saint'], PA[x]))
        self.executed[self.night] = x
        self._death(x, 'day', poison=PA, night=self.night)

    def _no_execution(self):
        if len(self.alive) == 3:  # the Mayor's win is checked at the end of a day without execution
            f, PA, e = self.f, self.nights[self.night]['PA'], self.e
            self.pending.append(('mayor', f.OR(*[self.works(s, 'Mayor', e, PA) for s in self.alive])))
            for s in self.alive:
                self._escape(('drunk', s), f.AND(self.S[s]['Drunk'], self.DA['Mayor']))
                self._escape(('poison', s, self.night), f.AND(self.S[s]['Mayor'], PA[s]))

    # ---- what a seat learns ------------------------------------------------------------------------
    def _action(self, ev):
        """The seat's own night choice (Monk, Poisoner, Imp; others add nothing)."""
        f, n, role = self.f, ev['night'], ev['role']
        rec = self.nights[n]
        t = [self.seat(x) for x in ev.get('targets', [])]
        if role == 'Poisoner' and t:
            f.require(self.char_at(self.me, 'Poisoner', rec['e_start']))
            f.require(rec['P'][t[0]])
        elif role == 'Imp' and t and rec['K'] is not None:
            f.require(self.D[rec['e_start']][self.me])
            f.require(rec['K'][t[0]])
        elif role == 'Monk' and t:
            self._info(self.me, {'role': 'Monk', 'night': n, 'player': self.players[t[0]]}, True, hard=True)

    def _grimoire(self, ev):
        """The Spy's look at the Grimoire at the end of a night: the whole truth at that moment."""
        f, rec = self.f, self.nights[ev['night']]
        e = rec['e_info']
        for name, c in ev['characters'].items():
            s = self.seat(name)
            f.require(self.char_at(s, c, e))
        if ev.get('drunk_as'):
            f.require(self.DA[ev['drunk_as']])
        for key, lits in (('poisoned', rec['PA']), ('protected', rec['M']), ('red_herring', self.RH)):
            if lits is None:
                continue
            who = ev.get(key)
            for s in range(self.n):
                f.require(lits[s] if who == self.players[s] else neg(lits[s]))

    def _info(self, s, info, guard, hard=False):
        """guard -> seat s was shown this ability result (`info`), with the rule's consequences."""
        f = self.f
        role, n = info.get('role'), info.get('night')
        if role not in INFO_ROLES:
            raise InputError(f'no ability result for {role!r}; use one of {INFO_ROLES}')
        if not isinstance(n, int) or isinstance(n, bool) or n < 1 or n > self.night:
            raise InputError(f'night {n!r} has not been reached (last dawn: night {self.night})')
        bad = self._malformed(role, info)
        if bad:  # refused, not taken as a lie (a typo should not make a seat a liar)
            raise InputError(f'malformed {role} result: {bad}')
        rec = self.nights[n]
        why = self._timing(s, role, n, rec, info)
        if why is None:
            why = self._structure(s, role, info)
        if why is not None:
            if hard:
                raise InputError(f'{self.players[s]} cannot have been shown this: {why}')
            f.add([neg(guard)])
            return
        f.add([neg(guard), self.shown(s, role)])
        PA, e = rec['PA'], rec['e_info']
        if role == 'Monk':  # a working Monk's choice is the protected player
            works = self.works(s, 'Monk', rec['e_start'], rec['P'])
            f.add([neg(guard), neg(works), rec['M'][self.seat(info['player'])]])
            self._escape(('drunk', s), f.AND(guard, self.S[s]['Drunk']))
            self._escape(('poison', s, n), f.AND(guard, self.S[s]['Monk'], rec['P'][s]))
            return
        if role == 'Butler':
            return
        ok = f.AND(guard, neg(self.impaired(s, PA)))
        if ok is False:
            return
        self._escape(('drunk', s), f.AND(guard, self.S[s]['Drunk']))
        self._escape(('poison', s, n), f.AND(guard, PA[s]))
        # A Spy or Recluse switch ('misreg') is on only where the result could not have been shown with that player
        # registering as what they are, and the red herring only where a "yes" could not have been shown without it.
        # Where the Storyteller's registration choice matters, the choice is a variable of the world (R: counted as
        # evil; Y: the player of a yes registering as the Demon), and the switch is that choice differing from the
        # truth; a choice that changes nothing is never in a minimal story.
        if role in PAIR_GROUP:
            ps = [self.seat(x) for x in info.get('players') or []]
            if not ps:  # "zero Outsiders": nobody registers only as an Outsider
                pure = [f.OR(self.S[q]['Butler'], self.S[q]['Drunk'], self.S[q]['Saint'],
                             f.AND(self.S[q]['Recluse'], PA[q]))
                        for q in range(self.n)]
                legal = neg(f.OR(*pure))
                for q in range(self.n):  # a healthy Recluse in play must register as no Outsider; a Spy is none
                    self._escape(('misreg', q), f.AND(ok, self.recluse_flex(q, PA)))
            else:
                c = info['character']
                legal = f.OR(self.can_reg_as(ps[0], c, e, PA), self.can_reg_as(ps[1], c, e, PA))
                # no switch when one of the two really is c; else the one who registers as c without being it. Only a
                # Spy registers as a Townsfolk or Outsider and only a Recluse as a Minion, and each is one player, so at
                # most one of the two can (flex_as), and the literal of each is exact
                real = f.OR(self.true_as(ps[0], c, e), self.true_as(ps[1], c, e))
                for q in ps:
                    self._escape(('misreg', q), f.AND(ok, neg(real), self.flex_as(q, c, e, PA)))
            f.add([neg(ok), legal])
        elif role == 'Chef':
            R = [f.new() for _ in range(self.n)]
            for q in range(self.n):
                f.add([neg(ok), -R[q], self.can_reg_evil(q, e, PA)])
                f.add([neg(ok), R[q], self.can_reg_good(q, e, PA)])
            pairs = [f.AND(R[i], R[(i + 1) % self.n]) for i in range(self.n)]
            f.card_equals(pairs, info['number'], guard=ok)
            for q in range(self.n):
                self._escape(('misreg', q), f.AND(ok, self.misreg_evil(q, R[q])))
        elif role == 'Empath':
            nb = self.neighbours(s, rec['alive_info'])
            R = [f.new() for _ in nb]
            for q, x in zip(nb, R):
                f.add([neg(ok), -x, self.can_reg_evil(q, e, PA)])
                f.add([neg(ok), x, self.can_reg_good(q, e, PA)])
            f.card_equals(R, info['number'], guard=ok)
            for q, x in zip(nb, R):
                self._escape(('misreg', q), f.AND(ok, self.misreg_evil(q, x)))
        elif role == 'Fortune Teller':
            a, b = (self.seat(x) for x in info['players'])
            if info['yes']:
                # the Imp and the red herring always register as the Demon, a healthy Recluse may (Y: who does)
                Y = {q: f.new() for q in (a, b)}
                for q in (a, b):
                    f.add([neg(ok), -Y[q], self.can_demon_ft(q, e, PA)])
                f.add([neg(ok), Y[a], Y[b]])
                self.ft_yes.update((a, b))
                for q in (a, b):
                    self._escape(('herring', q), f.AND(ok, Y[q], self.RH[q]))
                    self._escape(('misreg', q), f.AND(ok, Y[q], self.recluse_flex(q, PA), neg(self.RH[q])))
            else:  # nobody registers as the Demon: the Spy and the Recluse as what they are, so no switch
                f.add([neg(ok), f.AND(neg(self.must_demon_ft(a, e)), neg(self.must_demon_ft(b, e)))])
        elif role in ('Undertaker', 'Ravenkeeper'):
            t = self.seat(info['player'])
            f.add([neg(ok), self.can_reg_as(t, info['character'], e, PA)])
            self._escape(('misreg', t), f.AND(ok, neg(self.true_as(t, info['character'], e))))

    def _timing(self, s, role, n, rec, info):
        """Why seat s, as `role`, could not have been woken with information on night n (None if it could)."""
        if role in FIRST_NIGHT_ONLY:
            return None if n == 1 else f'{role} information comes on night 1 only'
        if role in ('Empath', 'Fortune Teller', 'Butler'):
            return None if s in rec['alive_info'] else f'dead on night {n}'
        if role == 'Undertaker':
            if n < 2 or s not in rec['alive_info']:
                return 'the Undertaker learns on nights 2+ while alive'
            x = self.executed.get(n - 1)
            if x is None or self.players[x] != info.get('player'):
                return f'nobody of that name died by execution on day {n - 1}'
            return None
        if role == 'Ravenkeeper':
            return None if rec['death'] == s else f'did not die on night {n}'
        if role == 'Monk':
            return None if n >= 2 and s in rec['alive_start'] else 'the Monk protects on nights 2+ while alive'
        return None

    def _malformed(self, role, info):
        """Why an ability result is not well-formed input (unknown names, missing or mistyped fields), or
        None. Such input is refused. A well-formed result the Storyteller could never give (_structure)
        is different: in a claim it is a lie, so it only rules out trusting the claimant."""
        def name(x):
            return isinstance(x, str) and x in self.ix

        def names(xs, k):
            return isinstance(xs, list) and len(xs) in k and all(name(x) for x in xs)

        def integer(x):
            return isinstance(x, int) and not isinstance(x, bool)

        if role in PAIR_GROUP:
            ps = info.get('players') or []
            if not names(ps, (0, 2)):
                return '"players" must be two player names (or [] for the Librarian\'s "zero Outsiders")'
            if ps and info.get('character') not in ALL:
                return '"character" must be a character on the script'
        elif role in ('Chef', 'Empath'):
            if not integer(info.get('number')):
                return '"number" must be an integer'
        elif role == 'Fortune Teller':
            if not names(info.get('players'), (2,)):
                return '"players" must be two player names'
            if not isinstance(info.get('yes'), bool):
                return '"yes" must be true or false'
        elif role in ('Undertaker', 'Ravenkeeper', 'Monk') or (role == 'Butler' and 'player' in info):
            if not name(info.get('player')):
                return '"player" must be a player name'
            if role in ('Undertaker', 'Ravenkeeper') and info.get('character') not in ALL:
                return '"character" must be a character on the script'
        return None

    def _structure(self, s, role, info):
        """Why this result is not a value the Storyteller could give at all (None if it could)."""
        try:
            if role in PAIR_GROUP:
                ps = info.get('players') or []
                if not ps:
                    return None if role == 'Librarian' else 'only the Librarian can learn "zero"'
                if len(ps) != 2 or ps[0] == ps[1] or self.players[s] in ps or any(p not in self.ix for p in ps):
                    return 'needs two other, distinct players'
                return None if info.get('character') in PAIR_GROUP[role] else f'{info.get("character")} is not in the {role} group'
            if role == 'Chef':
                return None if info.get('number') in range(5) else 'the Chef learns 0-4'
            if role == 'Empath':
                return None if info.get('number') in (0, 1, 2) else 'the Empath learns 0-2'
            if role == 'Fortune Teller':
                ps = info.get('players') or []
                if len(ps) != 2 or ps[0] == ps[1] or any(p not in self.ix for p in ps) or not isinstance(info.get('yes'), bool):
                    return 'needs two distinct players and yes true/false'
                return None
            if role in ('Undertaker', 'Ravenkeeper'):
                if info.get('player') not in self.ix or info.get('character') not in ALL:
                    return 'needs a player and a character'
                return None
            if role in ('Monk',):
                p = info.get('player')
                if p not in self.ix or p == self.players[s]:
                    return 'the Monk protects another player'
                return None
            return None
        except TypeError:
            return 'malformed result'

    # ---- claims (soft facts) ---------------------------------------------------------------------------
    def trust_var(self, seat_name):
        if seat_name not in self.trust:
            t = self.trust[seat_name] = self.f.new()
            if self.G is not None:
                self.f.add([-self.G, self.E[self.seat(seat_name)], t])
        return self.trust[seat_name]

    def good_truthful(self):
        """A literal meaning 'every good seat's claims are truthful reports' (evil seats' may be lies)."""
        if self.G is None:
            self.G = self.f.new()
            for name, t in self.trust.items():
                self.f.add([-self.G, self.E[self.seat(name)], t])
        return self.G

    def claim(self, cid, seat_name, claim):
        """Claim `cid` by seat_name binds when that seat is trusted and the claim is active."""
        f = self.f
        s = self.seat(seat_name)
        if s == self.me:
            raise InputError('claims are for other seats (your own facts are events)')
        a = self.claim_lits[cid] = f.new()
        guard = f.AND(self.trust_var(seat_name), a)
        if 'info' in claim:
            info = claim['info']
            self._info(s, info, guard)
        else:
            c = claim.get('character')
            if c not in ALL:
                raise InputError(f'unknown character {c!r}')
            what = (self.S[s]['Drunk'] if c == 'Drunk' else self.I[self.e][s] if c == 'Imp'
                    else self.shown(s, c))
            f.add([neg(guard), what])

    # ---- named literals for queries ----------------------------------------------------------------------
    def demon_now(self, s):
        return self.D[self.e][s]

    def char_now(self, s, c):
        return self.char_at(s, c, self.e)

    def hypothesis(self, h):
        """One literal for a hypothesis: {"seat": X, "character"|"not_character": C}, {"seat": X,
        "alignment": "good"|"evil"}, {"seat": X, "demon": bool}, {"seat": X, "drunk": bool},
        {"seat": X, "poisoned": bool, "night": n}, {"seat": X, "sober": bool}, {"in_play": C, "value": bool}."""
        if 'in_play' in h:
            if h['in_play'] not in ALL:
                raise InputError(f'unknown character {h["in_play"]!r}')
            x = self.U[h['in_play']]
            return x if h.get('value', True) else neg(x)
        s = self.seat(h.get('seat'))
        if 'character' in h or 'not_character' in h:
            c = h.get('character') or h.get('not_character')
            if c not in ALL:
                raise InputError(f'unknown character {c!r}')
            x = self.S[s]['Drunk'] if c == 'Drunk' else self.char_now(s, c)
            return x if 'character' in h else neg(x)
        if 'alignment' in h:
            if h['alignment'] not in ('good', 'evil'):
                raise InputError('alignment must be "good" or "evil"')
            return self.E[s] if h['alignment'] == 'evil' else neg(self.E[s])
        if 'demon' in h:
            return self.demon_now(s) if h['demon'] else neg(self.demon_now(s))
        if 'drunk' in h:
            return self.S[s]['Drunk'] if h['drunk'] else neg(self.S[s]['Drunk'])
        if 'sober' in h:  # never the Drunk and never poisoned so far: their ability always worked
            x = self.f.AND(neg(self.S[s]['Drunk']), *[-rec['P'][s] for rec in self.nights.values()])
            return x if h['sober'] else neg(x)
        if 'poisoned' in h:
            n = h.get('night')
            if n not in self.nights:
                raise InputError(f'night {n!r} has not been reached')
            x = self.nights[n]['PA'][s]
            return x if h['poisoned'] else neg(x)
        raise InputError(f'cannot read hypothesis {h!r}')
