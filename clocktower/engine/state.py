"""The Grimoire: the truth about the game, on any script.

It holds who everyone is, who is alive, and who is drunk or poisoned (by whom, and until when), and answers
questions about it: who registers as what, who neighbours whom, whether an ability works, and who has won.
What each character does is its card in clocktower/engine/roles/.
"""
from __future__ import annotations
from contextlib import contextmanager
from dataclasses import dataclass, field

from .characters import SETUPS, TB, is_evil_character, kind
from .storyteller import POLICY, _key, norm

ROLES = {}  # character -> its card (roles.Role), filled in by clocktower/engine/roles/


@dataclass
class Player:
    name: str
    seat: int
    character: str          # true character
    shown: str              # the character this player believes they are (the Drunk and the Lunatic are wrong)
    alive: bool = True
    ghost_vote: bool = True
    team: str | None = None     # 'good' or 'evil' once it differs from the character's own
    own: str | None = None      # the ability they have instead of their character's, for good (the Philosopher)
    gained: str | None = None   # an ability lent to them on top of that (the Cannibal, Pixie and Amnesiac)
    acts: str | None = None     # the character they are woken and told things as, when they are not told which it is
    believes: str | None = None  # the team they think they are on, when they are wrong (the Lunatic, the Marionette)
    looks_dead: bool = False    # alive, but the town believes otherwise (the Zombuul)
    memory: dict = field(default_factory=dict)  # what this player's ability remembers (spent, last choice, ...)

    @property
    def evil(self):
        return self.team == 'evil' if self.team else is_evil_character(self.character)

    @property
    def ability(self):
        """The character whose ability they really have."""
        return self.gained or self.base

    @property
    def base(self):
        """The ability that is their own, whatever has been lent to them."""
        return self.own or self.character

    @property
    def acting(self):
        """The character whose part they play at night: who they think they are, unless an ability they were never
        told about (which may be a pretence) has them doing something else."""
        return self.acts or self.shown

    @property
    def deluded(self):
        """They think they are a good character they are not, and never were."""
        return self.character in ('Drunk', 'Marionette')

    @property
    def thinks_evil(self):
        """The team they believe they are on."""
        return self.believes == 'evil' if self.believes else self.evil

    @property
    def seems_alive(self):
        """Alive as far as the town can tell: who may nominate, counts toward the vote and has neighbours."""
        return self.alive and not self.looks_dead


@dataclass
class Effect:
    """Something an ability does to a player for a while. It lapses when its source dies, changes character
    or is itself drunk or poisoned (though a player who impairs themself does not undo it that way)."""
    kind: str               # 'drunk', 'poisoned', 'safe', 'mad' (that they are `detail`) or 'keeps' (their ability, dead);
                            # 'safe' with detail 'demon': from all the Demon does, not only death (the Monk)
    target: str
    source: str | None      # the player whose ability it is (None: nothing can end it early)
    role: str | None        # the character they were when they did it
    end: int | None         # the first tick at which it is over (None: until removed)
    detail: str | None = None
    lasting: bool = False   # goes on after its source dies (the Puzzlemaster)


def setup_error(characters, script=TB):
    """Why a list of characters is not a legal setup for the script, or None."""
    n = len(characters)
    if n not in SETUPS: return f'{script.name} is for {min(SETUPS)}-{max(SETUPS)} players'
    if len(set(characters)) != n: return 'characters must be distinct'
    bad = [c for c in characters if c not in script.all]
    if bad: return f'not on the script: {bad}'
    counts = {k: sum(1 for c in characters if kind(c) == k) for k in ('Townsfolk', 'Outsider', 'Minion', 'Demon')}
    if counts['Demon'] != 1: return f'need exactly one {script.demons[0] if len(script.demons) == 1 else "Demon"}'
    _, base, mn = SETUPS[n]
    if counts['Minion'] != mn: return f'need exactly {mn} Minion(s)'
    legal, why = {base}, [c for c in script.outsider_change if c in characters]
    for c in why:
        legal = {x for o in legal for x in [o + d for d in script.outsider_change[c] if 0 <= o + d <= len(script.outsiders)] or [o]}
    if 'Huntsman' in characters and 'Damsel' not in characters:
        return 'the Huntsman needs the Damsel in play'
    if 'Marionette' in characters and characters.index('Marionette') not in beside_demon(characters, script):
        return 'the Marionette must sit beside the Demon'
    if counts['Outsider'] not in legal:
        return (f'need {n - 1 - mn - min(legal)} Townsfolk and {min(legal)} Outsiders' if len(legal) == 1 else
                f'need {" or ".join(map(str, sorted(legal)))} Outsiders') + (f' ({", ".join(why)} in play)' if why else '')
    return None


def beside_demon(characters, script):
    """The two seats next to the Demon's."""
    i = next(i for i, c in enumerate(characters) if c in script.demons)
    return [(i - 1) % len(characters), (i + 1) % len(characters)]


def seat_marionette(rng, characters, script):
    """The Marionette takes a seat beside the Demon, changing places with whoever has it."""
    if 'Marionette' in characters:
        i, seats = characters.index('Marionette'), beside_demon(characters, script)
        if i not in seats:
            j = rng.choice(seats)
            characters[i], characters[j] = characters[j], characters[i]


def random_setup(rng, minion=None, players=9, script=TB, demon=None):
    """A uniformly random legal setup; `minion` and `demon` force a character (batches rotate them)."""
    _, os_, mn = SETUPS[players]
    minions = ([minion] if minion else []) + rng.sample([m for m in script.minions if m != minion], mn - (1 if minion else 0))
    demon = demon or (script.demons[0] if len(script.demons) == 1 else rng.choice(script.demons))
    for c in minions + [demon]:
        change = [d for d in script.outsider_change.get(c, ()) if 0 <= os_ + d <= len(script.outsiders)]
        if change:
            os_ += change[0] if len(change) == 1 else rng.choice(change)
    tf = players - 1 - mn - os_
    townsfolk, outsiders = rng.sample(script.townsfolk, tf), rng.sample(script.outsiders, os_)
    for c in [c for c in townsfolk if c in script.outsider_change]:  # an Outsider replaces another Townsfolk
        out = ['Damsel'] if c == 'Huntsman' else [x for x in script.outsiders if x not in outsiders]
        if out and out[0] not in outsiders and (c == 'Huntsman' or rng.choice(script.outsider_change[c])):
            townsfolk.remove(rng.choice([x for x in townsfolk if x not in script.outsider_change]))
            outsiders.append(rng.choice(out))
    return townsfolk + outsiders + minions + [demon]


class Grimoire:
    def __init__(self, names, characters, drunk_as=None, script=TB):
        self.script = script
        self.players = [Player(n, i, c, drunk_as if c == 'Drunk' else c) for i, (n, c) in enumerate(zip(names, characters))]
        self.by_name = {p.name: p for p in self.players}
        self.tick = 1               # night n is tick 2n-1, day n is tick 2n
        self.effects = []
        self.red_herring = None
        self.bluffs = []
        self.reminders = []         # what the pair abilities were shown, as on the real Grimoire
        self.executed_death = None  # who died by execution today (Undertaker)
        self.alive_at_execution = 0  # players alive just before that execution
        self.decoys = {}            # impaired player -> their false world (decoy)
        self.framed = ()            # who is framed, while an ability is read off a false world (imagined)
        self.covers = {}            # evil player -> the good character they claim to be
        self.heard = 0              # how many events had happened when evil's claims were last noted
        self.said = {}              # player -> what they have said to the town or to a good player
        self.told = {}              # (player, ability, about whom) -> the lie they were told
        self.truthful = {}          # Drunk -> whether their information is true this game
        self.winner = None
        self.reason = None
        self.been = set(characters)  # every character that is or has been in play
        self.damsel_guessed = False  # the Minions have had their one guess at the Damsel

    def __getitem__(self, name):
        return self.by_name[name]

    # ---- basic queries -------------------------------------------------------------
    def living(self):
        return [p for p in self.players if p.alive]

    def seeming_alive(self):
        return [p for p in self.players if p.seems_alive]

    def alive_count(self):
        return len(self.living())

    def with_character(self, character, alive=True):
        return next((p for p in self.players if p.character == character and (p.alive or not alive)), None)

    def is_demon(self, p):
        return p.character in self.script.demons

    def demon(self):
        return next((p for p in self.players if p.alive and self.is_demon(p)), None)

    def works(self, p, character):
        """p really has `character`'s ability and still can use it, and is neither drunk nor poisoned."""
        return p.ability == character and self.active(p) and not self.is_poisoned(p)

    def active(self, p):
        """p still has an ability: they are alive, or a dead Minion whom the Vigormortis lets keep theirs."""
        return p.alive or any(e.kind == 'keeps' and e.target == p.name and self._sourced(e)
                              and e.source not in self.impaired_names() for e in self.effects)

    def neighbours(self, p):
        """Nearest living players clockwise and anticlockwise (excluding p)."""
        n = len(self.players)
        out = []
        for step in (-1, 1):
            i = p.seat
            for _ in range(n - 1):
                i = (i + step) % n
                q = self.players[i]
                if q.seems_alive and q is not p:
                    out.append(q)
                    break
        if len(out) == 2 and out[0] is out[1]:
            out = out[:1]
        return out

    # ---- effects -------------------------------------------------------------------
    def dusk(self):
        """The tick at which 'until dusk' ends: the coming night."""
        return self.tick + (2 if self.tick % 2 else 1)

    def add_effect(self, kind_, target, source=None, end=None, detail=None, lasting=False):
        """`source` (a Player) has done this to `target` (a name) until tick `end`."""
        self.effects.append(Effect(kind_, target, source.name if source else None, source.character if source else None, end, detail,
                                   lasting))

    def remove_effects(self, source, kind_=None):
        self.effects = [e for e in self.effects if e.source != source.name or (kind_ and e.kind != kind_)]

    def _sourced(self, e):
        """The effect has not run out and its source could still be sustaining it (drunkenness aside)."""
        s = self[e.source] if e.source else None
        return (e.end is None or self.tick < e.end) and (s is None or ((s.alive or e.lasting) and s.character == e.role) or (
            e.kind != 'keeps' and s.character == e.role and self.kept(s)))

    def kept(self, p):
        return any(e.kind == 'keeps' and e.target == p.name and self._sourced(e) for e in self.effects)

    def passives(self):
        """Drunkenness and poison that simply follow from who someone is (the No Dashii, the Philosopher)."""
        return [Effect(kind_, target, p.name, p.character, None) for p in self.players if p.alive
                for c in dict.fromkeys((p.character, p.ability)) for kind_, target in ROLES[c].passive(self, p)]

    def impaired_names(self):
        """Everyone drunk or poisoned now. An effect lapses while its source is itself impaired, and a Demon's while its target
        is safe from the Demon: guarded by a Monk, or a Soldier whom nothing else impairs."""
        live = [e for e in self.effects if e.kind in ('drunk', 'poisoned') and self._sourced(e)] + self.passives()
        demons = lambda e: e.role is not None and kind(e.role) == 'Demon'
        guards = [e for e in self.effects if e.kind == 'safe' and e.detail == 'demon' and self._sourced(e)]
        active = live
        for _ in range(len(live) + 1):
            down = {e.target for e in active}
            safe = {e.target for e in guards if e.source not in down} | {
                p.name for p in self.players if p.alive and p.ability == 'Soldier'} - {e.target for e in active if not demons(e)}
            nxt = [e for e in live if (e.source == e.target or e.source not in down) and not (demons(e) and e.target in safe)]
            if nxt == active:
                return down
            active = nxt
        down = set()  # players impairing each other in a ring: the earlier effect stands
        for e in live:
            if e.source == e.target or e.source not in down:
                down.add(e.target)
        return down

    def is_poisoned(self, p):
        """Drunk or poisoned by an ability: either way the player has no ability and is not told."""
        return p.name in self.impaired_names()

    def impaired(self, p):
        """The player's own ability (as they understand it) is not working."""
        return p.acting != p.ability or self.is_poisoned(p)

    def protected_by(self, victim, source):
        """`source`'s ability is protecting `victim` now."""
        return (any(e.kind == 'safe' and e.target == victim.name and e.source == source.name and self._sourced(e)
                    for e in self.effects) and source.name not in self.impaired_names())

    # ---- registration --------------------------------------------------------------
    def misregisters(self, p, character):
        """p might register as something they are not, as this character's ability allows. (Not someone framed as a Spy in a
        false world: there they are to look evil.)"""
        return p.ability == character and not self.is_poisoned(p) and p.name not in self.framed

    def registers_evil(self, p):
        """Set of possible answers to 'is p evil?'"""
        if self.misregisters(p, 'Spy') or self.misregisters(p, 'Recluse'):
            return {True, False}
        return {p.evil}

    def registers_as(self, p):
        """Set of characters p might register as."""
        if self.misregisters(p, 'Spy'):
            return {'Spy', *self.script.good}
        if self.misregisters(p, 'Recluse'):
            return {p.character, *self.script.minions, *self.script.demons}
        return {p.character}

    def registers_demon_to_ft(self, p):
        if self.is_demon(p) or p.name == self.red_herring:
            return {True}
        if self.misregisters(p, 'Recluse'):
            return {True, False}
        return {False}

    def decoy(self, p, r):
        """The false world p is told about when their information is wrong: a good player is the Demon, others are the
        Minions, and every evil player is the good character they claim to be. {framed player: evil character}. It stays
        the same from night to night unless it can't give a lie (`lie`)."""
        if p.name not in self.decoys:
            good = [q.name for q in self.players if q is not p and not q.evil]
            minions = self.minions_shown()
            count = min(sum(q.character in self.script.minions for q in self.players) or 1, len(minions), len(good) - 1)
            framed = r.sample(good, 1 + count)
            self.decoys[p.name] = dict(zip(framed, [self.a_demon(r), *r.sample(minions, count)]))
        return self.decoys[p.name]

    @contextmanager
    def imagined(self, p, r):
        """Within this, the Grimoire is p's false world, so an ability read off it gives a lie that backs up evil's story."""
        framed = self.decoy(p, r)
        real = {q.name: (q.character, q.team) for q in self.players}
        covers = {q.name: q.shown if q.deluded else self.covers.get(q.name) or self.fake_good(r) for q in self.players if q.evil}
        try:
            self.framed = framed
            for q in self.players:
                if q.name in framed:
                    q.character, q.team = framed[q.name], 'evil'
                elif q.name in covers:
                    q.character, q.team = covers[q.name], 'good'
            yield
        finally:
            self.framed = ()
            for q in self.players:
                q.character, q.team = real[q.name]

    def lie(self, p, r, read, legal, truths):
        """What an ability (`read(r)`) shows in p's false world, or None when the Storyteller doesn't use one this time or
        it has no lie to offer. The world is drawn again until it gives one. But a Drunk who is told something night after
        night needs a story that holds together, so theirs is one world all game: false the first time, and kept
        even where it later happens to be true."""
        nightly = p.acting in self.script.other_info or p.acting not in self.script.first_info
        settled, new = p.deluded and nightly, p.name not in self.decoys
        if settled or r.random() < POLICY['lie_backs_evil']:
            for _ in range(30):
                with self.imagined(p, r):
                    v = norm(read(r))
                if _key(v) in legal and (_key(v) not in truths or settled and not new):
                    return v
                if new or not settled:
                    del self.decoys[p.name]
        return None

    def minions_shown(self):
        """Minion characters a false or misregistered result may name: the Baron only when in play
        (the Outsider count would otherwise rule it out)."""
        return [m for m in self.script.minions if m != 'Baron' or 'Baron' in self.in_play()]

    def misled(self, p, r):
        """Whether an ability that isn't working tells p something false this time. The Drunk's is decided once per game, so
        that their story stays consistent either way."""
        if p.deluded:
            if p.name not in self.truthful:
                self.truthful[p.name] = r.random() < POLICY['drunk_truthful']
            return not self.truthful[p.name]
        return self.impaired(p) and r.random() < POLICY['poisoned_false']

    def sample_evil(self, r):
        """Who registers as evil this time, under the scripted Storyteller's registration policy."""
        out = set()
        for q in self.players:
            if len(self.registers_evil(q)) == 2:
                if r.random() < POLICY['spy_evil' if q.ability == 'Spy' else 'recluse_evil']:
                    out.add(q.name)
            elif q.evil:
                out.add(q.name)
        return out

    def fake_good(self, r, kinds=None, avoid=(), bluffs=True, of=None):
        """A good character to show for an evil player: usually the one they (`of`) claim, else a Demon bluff, one in play,
        or another. With bluffs=False (for a good player) never a Demon bluff: no good player can be one in any world."""
        cover = self.covers.get(of.name) if of else None
        if cover and cover not in avoid and any(cover in k for k in kinds or [self.script.good]) and r.random() < POLICY['lie_backs_evil']:
            return cover
        kinds = kinds or (self.script.townsfolk,)
        pool = [c for k in kinds for c in k if c not in avoid and (bluffs or c not in self.bluffs)]
        pool = pool or [c for k in kinds for c in k]  # (few Outsiders to choose from)
        bluffs = [c for c in pool if c in self.bluffs]
        in_play = [c for c in pool if c in self.in_play() and c not in bluffs]
        other = [c for c in pool if c not in bluffs and c not in in_play]
        groups = [(x, w) for x, w in ((bluffs, POLICY['as_bluff']), (in_play, POLICY['as_in_play']),
                                      (other, 1 - POLICY['as_bluff'] - POLICY['as_in_play'])) if x]
        return r.choice(r.choices([x for x, _ in groups], [w for _, w in groups])[0])

    def evil_character(self, r, imp=True):
        """An evil character to show for a Recluse (the Imp only when `imp` is consistent)."""
        return self.a_demon(r) if imp and r.random() < POLICY['recluse_as_imp'] else r.choice(self.minions_shown())

    def a_demon(self, r):
        """A Demon character to show falsely."""
        demons = self.script.demons
        return demons[0] if len(demons) == 1 else r.choice(demons)

    def sample_character(self, q, r):
        """The character q registers as this time."""
        if len(self.registers_as(q)) == 1:
            return q.character
        if q.ability == 'Spy':
            return 'Spy' if r.random() < POLICY['spy_evil'] else self.fake_good(r, (self.script.townsfolk, self.script.outsiders), of=q)
        return self.evil_character(r) if r.random() < POLICY['recluse_evil'] else q.character

    def in_play(self):
        return {q.character for q in self.players} | {q.shown for q in self.players}
    # ---- deaths and victory ----------------------------------------------------------
    def die(self, p):
        p.alive = False

    def held(self, winner):
        """Something stops this team from winning for now (the Mastermind, the Evil Twin)."""
        return any(ROLES[p.ability].holds_victory(self, p, winner) for p in self.players)

    def check_victory(self):
        if self.winner: return self.winner
        if not self.demon():
            winner, reason = 'good', 'The Demon is dead.'
            if not self.held(winner):
                self.winner, self.reason = winner, reason
        if not self.winner and self.alive_count() <= 2 and not self.held('evil'):
            left = self.alive_count()
            self.winner, self.reason = 'evil', ('Only two players remain alive.' if left == 2 else
                                                'Only one player remains alive.' if left == 1 else 'Nobody remains alive.')
        if not self.winner and self.demon() and all(p.evil for p in self.living()) and not self.held('evil'):
            self.winner, self.reason = 'evil', 'No good player remains alive, so the Storyteller calls the game.'
        return self.winner
