"""Trouble Brewing's cards, and the Storyteller choices behind them (weights in storyteller.POLICY)."""
from __future__ import annotations
from itertools import combinations, product

from ..characters import INFO_ROLES, kind
from ..state import ROLES
from ..storyteller import POLICY, Choice, norm, yes_choice
from . import Ask, Role


def drunk_as_choice(options):
    """The Townsfolk the Drunk believes they are (one not in play)."""
    w = [POLICY['drunk_info_weight'] if c in INFO_ROLES else 1 for c in options]
    return Choice('drunk_as', [{'character': c} for c in options], lambda r: {'character': r.choices(options, w)[0]})


def red_herring_choice(g):
    """A good player who registers as the Demon to the Fortune Teller: usually a Townsfolk other than
    the Fortune Teller (so a good player is framed), else any good player."""
    good = [p.name for p in g.players if not p.evil]
    townsfolk = [p.name for p in g.players if p.character in g.script.townsfolk and p.character != 'Fortune Teller']

    def style(r):
        pool = townsfolk if townsfolk and r.random() < POLICY['herring_townsfolk'] else good
        return {'players': [r.choice(pool)]}
    return Choice('red_herring', [{'players': [x]} for x in good], style)


def pick_bluffs(r, options, drunk, drunk_shown=None):
    """Three Demon bluffs that fit the setup's counts: an information role (so evil can invent checkable
    results), and one Outsider only when the Drunk is in play (the town sees one Outsider fewer than
    the setup has, so one evil Outsider claim fits; otherwise it would break the count). The Drunk's
    apparent character (a sure double claim) and the Drunk (unclaimable) are usually kept out."""
    avoid = {c for c, keep in ((drunk_shown, POLICY['bluff_drunk_role']), ('Drunk', POLICY['bluff_drunk']))
             if c and r.random() >= keep}
    if len([c for c in options if c not in avoid]) >= 3:
        options = [c for c in options if c not in avoid]
    townsfolk = [c for c in options if kind(c) != 'Outsider']
    outsiders = [c for c in options if kind(c) == 'Outsider']
    picks = []
    info = [c for c in townsfolk if c in INFO_ROLES]
    if info:
        picks.append(r.choice(info))
    if drunk and outsiders:
        picks.append(r.choice(outsiders))
    rest = [c for c in townsfolk if c not in picks]
    if len(rest) < 3 - len(picks):  # too few Townsfolk left (never at 10-12 players)
        rest = [c for c in options if c not in picks]
    return picks + r.sample(rest, 3 - len(picks))


def bluffs_choice(options, drunk, drunk_shown=None):
    """Three good characters not in play, shown to the Imp."""
    return Choice('bluffs', [{'characters': list(c)} for c in combinations(options, 3)],
                  lambda r: {'characters': pick_bluffs(r, options, drunk, drunk_shown)})


def _pair(r, first, others, avoid=()):
    """`first` and a second player from `others` (not in `avoid` if possible), in random order."""
    pool = [x for x in others if x != first and x not in avoid] or [x for x in others if x != first]
    pair = [first, r.choice(pool)]
    r.shuffle(pair)
    return pair


def pair_choice(g, p, ability):
    """Washerwoman / Librarian / Investigator starting information."""
    script = g.script
    group = {'Washerwoman': script.townsfolk, 'Librarian': script.outsiders, 'Investigator': script.minions}[ability]
    others = [q.name for q in g.players if q is not p]
    impaired = g.impaired(p)
    truths = [{'players': [a, b], 'character': c} for a, b in combinations(others, 2) for c in group
              if any(c in g.registers_as(g[x]) for x in (a, b))]
    values = ([{'players': [a, b], 'character': c} for a, b in combinations(others, 2) for c in group] if impaired
              else list(truths))
    if (ability != 'Investigator' and (impaired or not any(g.registers_as(q) <= set(group) for q in g.players if q is not p))
            or not truths):  # (no Minion is left when a Scarlet Woman has become the Demon)
        none = {'players': [], 'character': None}  # "zero Outsiders" / "no other Townsfolk" in play
        values.append(none)
        if not any(g.registers_as(q) <= set(group) for q in g.players if q is not p):
            truths.append(none)

    def false_pair(r, first, pool):
        """A pair with `first` and a character from `pool` that neither player really is (nor believes
        they are), and never the recipient's own apparent character: false, and not self-revealing."""
        for _ in range(50):
            pair = _pair(r, first, others)
            c = r.choice(pool)
            if c != p.shown and all(c not in (g[x].character, g[x].shown) for x in pair):
                return {'players': pair, 'character': c}
        return {'players': pair, 'character': c}

    def style(r):
        if impaired and g.misinformed(p, r):
            framed, _ = g.decoy(p, r)
            evil = [q.name for q in g.players if q.evil and q is not p]
            if ability == 'Washerwoman':  # usually vouch for an evil player
                shown = r.choice(evil) if evil and r.random() < POLICY['false_vouch_evil'] else r.choice(others)
                return false_pair(r, shown, [g.fake_good(r, bluffs=g[shown].evil, of=g[shown]) for _ in range(6)])
            if ability == 'Librarian':
                if not any(q.character in script.outsiders for q in g.players):
                    return {'players': [], 'character': None}  # the false world has no Outsiders either
                shown = r.choice(evil + [framed])
                return false_pair(r, shown, [g.fake_good(r, (script.outsiders,), bluffs=g[shown].evil, of=g[shown]) for _ in range(6)])
            return false_pair(r, framed, g.minions_shown())  # frame a good player
        real = [(q.name, q.character) for q in g.players if q is not p and q.character in group]
        mis = []  # a misregistering Spy (as a Townsfolk or Outsider) or Recluse (as a Minion)
        for q in g.players:
            if q is p or q.ability not in ('Spy', 'Recluse') or q.character in group:
                continue
            options = g.registers_as(q) & set(group)
            if not options:
                continue
            if q.ability == 'Spy':  # never the recipient's own character (that would point at the Spy)
                mis.append((q.name, g.fake_good(r, (group,), avoid=(p.shown,), of=q)))
            else:
                mis.append((q.name, r.choice(sorted(options & set(g.minions_shown())))))
        pool = mis if mis and r.random() < POLICY['misregister_pair'] else real  # with no real one: 'zero'
        if not pool:
            return {'players': [], 'character': None}
        n, c = r.choice(pool)
        avoid = ()
        if ability == 'Investigator' and r.random() < POLICY['pair_partner_good']:
            avoid = {q.name for q in g.players if q.evil}  # the second player is a good one
        return {'players': _pair(r, n, others, avoid), 'character': c}
    return Choice(f'{ability}:{p.name}', values, style, truths)


def _pairs(ring, evil):
    return sum(1 for i in range(len(ring)) if ring[i].name in evil and ring[(i + 1) % len(ring)].name in evil)


def chef_choice(g, p):
    ring = g.players
    possible = set()
    for combo in product(*[sorted(g.registers_evil(q)) for q in ring]):
        possible.add(sum(1 for i in range(len(ring)) if combo[i] and combo[(i + 1) % len(ring)]))
    values = range(0, 5) if g.impaired(p) else sorted(possible)

    def style(r):
        if g.impaired(p) and g.misinformed(p, r):
            return {'number': g.false_result(p, r, lambda r: _pairs(ring, g.false_evil(p, r)), possible)}
        return {'number': _pairs(ring, g.sample_evil(r))}
    return Choice(f'Chef:{p.name}', [{'number': x} for x in values], style, [{'number': x} for x in possible])


def empath_choice(g, p):
    nb = g.neighbours(p)
    possible = {sum(c) for c in product(*[sorted(g.registers_evil(q)) for q in nb])}
    values = [0, 1, 2] if g.impaired(p) else sorted(possible)

    def style(r):
        if g.impaired(p) and g.misinformed(p, r):
            count = lambda r: sum(1 for q in nb if q.name in g.false_evil(p, r))
            return {'number': g.false_result(p, r, count, possible)}
        evil = g.sample_evil(r)
        return {'number': sum(1 for q in nb if q.name in evil)}
    return Choice(f'Empath:{p.name}', [{'number': x} for x in values], style, [{'number': x} for x in possible])


def fortune_teller_choice(g, p, targets):
    ts = [g[t] for t in targets]
    possible = {any(c) for c in product(*[sorted(g.registers_demon_to_ft(q)) for q in ts])}
    impaired = g.impaired(p)
    values = [True, False] if impaired else sorted(possible)

    def style(r):
        if impaired and g.misinformed(p, r):  # in the false world the framed player is the Demon
            def yes(r):
                framed, _ = g.decoy(p, r)
                recluse = any(g[t].ability == 'Recluse' and r.random() < POLICY['recluse_evil'] for t in targets)
                herring = g.red_herring if p.deluded else None  # a poisoned FT's false world has none
                return recluse or any(t in (framed, herring) for t in targets)
            return {'yes': g.false_result(p, r, yes, possible)}
        if len(possible) == 1:
            return {'yes': next(iter(possible))}
        return {'yes': r.random() < POLICY['recluse_evil']}
    return Choice(f'Fortune Teller:{p.name}', [{'yes': x} for x in values], style, [{'yes': x} for x in possible])


def character_choice(g, p, ability, target):
    """Undertaker (executed player) and Ravenkeeper (chosen player)."""
    t = g[target]
    impaired = g.impaired(p)
    values = g.script.all if impaired else sorted(g.registers_as(t))

    def as_good(r):  # an evil player shown as a good character (usually a Demon bluff), never the recipient's
        for _ in range(30):
            c = g.fake_good(r, (g.script.townsfolk, g.script.outsiders), of=t)
            if c != p.shown:
                return c
        return c

    def style(r):
        if t is p:  # a Ravenkeeper who picks themselves learns what they think they are (a Drunk too)
            return {'character': p.shown}
        # "Imp" for an executed player is only consistent with the game going on if a Scarlet Woman
        # could have taken over (5+ alive at the execution)
        imp_ok = ability == 'Ravenkeeper' or g.alive_at_execution >= 5

        def false_world(r):  # what a working ability would show in the false world
            framed, evil = g.decoy(p, r)
            if t.name in evil:  # the framed player is the false world's Imp, the others its Minions
                return g.a_demon(r) if t.name == framed and imp_ok else r.choice(g.minions_shown())
            if t.evil:  # the real evil player is good in the false world
                return as_good(r)
            if t.ability == 'Recluse' and r.random() < POLICY['recluse_evil']:
                return g.evil_character(r, imp_ok)
            return t.character  # an unframed good player is who they are

        if impaired and g.misinformed(p, r):
            return {'character': g.false_result(p, r, false_world, set(g.registers_as(t)))}
        if t.ability == 'Spy' and len(values) > 1 and r.random() > POLICY['spy_evil']:
            return {'character': as_good(r)}
        if t.ability == 'Recluse' and len(values) > 1 and r.random() < POLICY['recluse_evil']:
            return {'character': g.evil_character(r, imp_ok)}
        return {'character': t.character}
    return Choice(f'{ability}:{p.name}', [{'character': c} for c in values], style,
                  [{'character': c} for c in ({p.shown} if t is p else g.registers_as(t))])


def heir_choice(minions):
    """Which living Minion becomes the Imp when the Imp kills themselves (no Scarlet Woman to take over)."""
    return Choice('starpass', [{'players': [m]} for m in minions], lambda r: {'players': [r.choice(minions)]})


def mayor_choice(game, mayor, demon):
    """Who dies when a Demon attacks a healthy Mayor: the Mayor, or someone else instead."""
    g = game.g
    victims = [q.name for q in g.living() if q is not demon and not game.saved(q, 'demon')]
    others = [n for n in victims if n != mayor.name]
    good = [n for n in others if not g[n].evil]

    def style(r):
        if not others or r.random() >= POLICY['mayor_bounce']:
            return {'players': [mayor.name]}
        pool = good if good and r.random() >= POLICY['bounce_evil'] else others
        return {'players': [r.choice(pool)]}
    return Choice(f'Mayor:{mayor.name}', [{'players': [x]} for x in victims], style)


def info_text(ability, value, target=None):
    """What the recipient is told."""
    v = norm(value)
    if ability in ('Washerwoman', 'Librarian', 'Investigator'):
        if not v['players']:
            if ability == 'Washerwoman':
                return 'You learn that there are no other Townsfolk in play.'
            return f'You learn that there are {"zero Outsiders" if ability == "Librarian" else "no Minions"} in play.'
        a, b = v['players']
        return f'You learn that either {a} or {b} is the {v["character"]}.'
    if ability == 'Chef':
        return f'You learn that there {"is" if v["number"] == 1 else "are"} {v["number"]} pair{"" if v["number"] == 1 else "s"} of evil players sitting next to each other.'
    if ability == 'Empath':
        return f'You learn that {v["number"]} of your living neighbours {"is" if v["number"] == 1 else "are"} evil.'
    if ability == 'Fortune Teller':
        return f'You chose {target[0]} and {target[1]}: {"YES, one of them is the Demon." if v["yes"] else "NO, neither is the Demon."}'
    if ability == 'Undertaker':
        return f'You learn that the player executed today ({target}) was the {v["character"]}.'
    if ability == 'Ravenkeeper':
        return f'You learn that {target} is the {v["character"]}.'
    raise KeyError(ability)


def tb_bluffs(game):
    """Three Demon bluffs, for a script with the Drunk."""
    g = game.g
    drunk = g.with_character('Drunk')
    in_play = {p.character for p in g.players}
    return bluffs_choice([c for c in g.script.good if c not in in_play], drunk is not None, drunk.shown if drunk else None)


ONCE = ('Slayer', 'Virgin', 'Artist', 'Seamstress', 'Courtier', 'Professor', 'Fool', 'Fisherman', 'Huntsman', 'Puzzlemaster', 'Assassin')


def grimoire_text(g):
    """The Grimoire as the Spy and the Widow see it, reminder tokens included."""
    drunk = {e.target for e in g.effects if e.kind == 'drunk' and g._sourced(e)}
    drunk |= {x for q in g.players for kind_, x in ROLES[q.ability].passive(g, q) if kind_ == 'drunk'}
    protected = {e.target: e.role for e in g.effects if e.kind == 'safe'}
    grandchildren = {p.memory['grandchild'] for p in g.players if p.character == 'Grandmother' and p.memory.get('grandchild')}
    masters = {p.memory['master'] for p in g.players if p.memory.get('master')}
    lines = []
    for p in g.players:
        tags = []
        if p.shown != p.character: tags.append(f'has chosen the ability of the {p.own}' if p.own else f'thinks they are the {p.shown}')
        if not p.alive: tags.append('DEAD' + ('' if p.ghost_vote else ', ghost vote used'))
        if g.is_poisoned(p): tags.append('DRUNK' if p.name in drunk else 'POISONED')
        if p.acts:
            tags.append(f'has the ability: {ROLES[p.gained].text}' if ROLES[p.acts].slot and p.gained else
                        f'has the ability of the {p.gained}' if p.gained else f'treated as the {p.acts}, falsely')
        if p.name in protected: tags.append(f'protected by the {protected[p.name]}' + (' tonight' if protected[p.name] == 'Monk' else ''))
        if p.name in grandchildren: tags.append("Grandmother's grandchild")
        if p.name == g.red_herring: tags.append("Fortune Teller's red herring")
        if p.name in masters: tags.append("Butler's master")
        team = 'evil' if p.evil else 'good'
        lines.append(f'{p.seat + 1}. {p.name}: {p.character} ({team})' + (f" [{'; '.join(tags)}]" if tags else ''))
    if g.bluffs: lines.append(f"Demon bluffs: {', '.join(g.bluffs)}")
    used = [c for c in ONCE if any(p.character == c and p.memory.get('used') for p in g.players)]
    if used: lines.append(f"Spent once-per-game abilities: {', '.join(used)}")
    return '\n'.join(lines + g.reminders)


# ---- the cards --------------------------------------------------------------------------------

class Drunk(Role):
    name = 'Drunk'

    def setup(self, game, p):
        self.disguise(game, p)

    def disguise(self, game, p):
        in_play = {q.character for q in game.g.players}
        p.shown = game.decide(drunk_as_choice([c for c in game.g.script.townsfolk if c not in in_play]))['character']


class Info(Role):
    def tell(self, value, target):
        return info_text(self.name, value, target)


class PairRole(Info):
    """Starts knowing that one of two players is a particular character."""
    name = ('Washerwoman', 'Librarian', 'Investigator')

    def inform(self, game, p, n):
        text = game.learn(p, pair_choice(game.g, p, self.name))
        game.g.reminders.append(f'{p.name} ({self.name}) was shown: {text}')


class Chef(Info):
    name = 'Chef'

    def inform(self, game, p, n):
        game.learn(p, chef_choice(game.g, p))


class Empath(Info):
    name = 'Empath'

    def inform(self, game, p, n):
        game.learn(p, empath_choice(game.g, p))


class FortuneTeller(Info):
    name = 'Fortune Teller'

    def setup(self, game, p):
        game.g.red_herring = game.decide(red_herring_choice(game.g))['players'][0]

    def begin(self, game, p):
        if not game.g.red_herring:
            self.setup(game, p)

    def question(self, game, p, n):
        return Ask('Choose two players: you learn whether either of them is the Demon.', 2)

    def inform(self, game, p, n):
        if p.name in game.chosen:
            targets = game.chosen[p.name]
            game.learn(p, fortune_teller_choice(game.g, p, targets), targets)


class Undertaker(Info):
    name = 'Undertaker'

    def inform(self, game, p, n):
        t = game.g.executed_death
        if t:
            game.learn(p, character_choice(game.g, p, 'Undertaker', t), t)


class Monk(Role):
    name = 'Monk'

    def question(self, game, p, n):
        if n > 1:
            return Ask('Choose a player (not yourself) to protect from the Demon tonight.', options=game.others(p))

    async def act(self, game, p, targets, character, n):
        if game.g.works(p, 'Monk'):
            game.g.add_effect('safe', targets[0], p, game.g.tick + 1)
        else:
            game.failed(p)

    def saves(self, game, p, victim, cause, spend):
        return cause == 'demon' and game.g.protected_by(victim, p)


class Ravenkeeper(Info):
    name = 'Ravenkeeper'

    async def after_night(self, game, p, n):
        targets = await game.ask_targets(p, 'ravenkeeper', f'Night {n}: you were killed in the night. {p.shown}: '
                                         'choose a player to learn their character (`targets`).')
        game.learn(p, character_choice(game.g, p, 'Ravenkeeper', targets[0]), targets[0])


class Virgin(Role):
    name = 'Virgin'

    def on_nomination(self, game, p, nominator, nominee):
        g = game.g
        if nominee is not p or p.memory.get('used'):
            return False
        p.memory['used'] = True
        if not g.works(p, 'Virgin'):
            return False
        townsfolk = nominator.character in g.script.townsfolk
        if nominator.ability == 'Spy' and not g.is_poisoned(nominator):
            townsfolk = game.decide(yes_choice(f'Virgin:{nominator.name}', POLICY['spy_virgin']))['yes']
        if townsfolk:
            game.emit('virgin', {'nominator': nominator.name, 'nominee': p.name})
            game.execute(nominator.name)
        return townsfolk


class Slayer(Role):
    """Anyone may publicly claim a shot; only the real Slayer's first one can do anything."""
    name = 'Slayer'

    async def claim(self, game, speaker, act):
        g, target = game.g, act.get('slayer_shot')
        if target not in game.names or target == speaker.name:
            return
        t, died = g[target], False
        if speaker.alive and speaker.ability == 'Slayer' and not speaker.memory.get('used'):
            speaker.memory['used'] = True
            if not g.is_poisoned(speaker) and t.alive:
                if g.is_demon(t):
                    died = True
                elif t.ability == 'Recluse' and not g.is_poisoned(t):
                    died = game.decide(yes_choice(f'Slayer:{t.name}', POLICY['recluse_slain']))['yes']
        game.emit('slayer', {'shooter': speaker.name, 'target': target, 'died': died})
        if died:
            game.kill(t, 'slayer')
            g.check_victory()


class Soldier(Role):
    name = 'Soldier'

    def saves(self, game, p, victim, cause, spend):
        return cause == 'demon' and victim is p and game.g.works(p, 'Soldier')


class Mayor(Role):
    name = 'Mayor'

    def redirect(self, game, p, by):
        if not game.g.works(p, 'Mayor'):
            return p
        return game.g[game.decide(mayor_choice(game, p, by))['players'][0]]

    def day_end(self, game, p):
        g = game.g
        if not game.executed_today and g.alive_count() == 3 and g.works(p, 'Mayor'):
            g.winner, g.reason = 'good', 'Three players remain, there was no execution, and the Mayor lives.'


class Butler(Role):
    name = 'Butler'

    def nightfall(self, game, p):
        p.memory.pop('master', None)

    def question(self, game, p, n):
        return Ask('Choose your master (not yourself): tomorrow you may only vote if they vote too.', options=game.others(p))

    async def act(self, game, p, targets, character, n):
        p.memory['master'] = targets[0]

    def votes_with(self, game, p):
        return p.memory.get('master') if p.alive else None


class Saint(Role):
    name = 'Saint'

    def on_execution(self, game, p):
        if game.g.works(p, 'Saint'):
            return 'evil', f'{p.name} was the Saint, and the Saint was executed.'


class Passive(Role):
    """Characters whose whole ability is in the setup, or in how they register (state.Grimoire)."""
    name = ('Recluse', 'Baron')


class Poisoner(Role):
    name = 'Poisoner'

    def question(self, game, p, n):
        return Ask('Choose a player to poison tonight and tomorrow.')

    async def act(self, game, p, targets, character, n):
        if p.character == 'Poisoner':
            game.g.add_effect('poisoned', targets[0], p, game.g.dusk())


class Spy(Role):
    name = 'Spy'

    def inform(self, game, p, n):
        if p.character == 'Spy':
            game.emit('info', {'text': f'Night {n} — Spy: you look at the Grimoire.\n' + grimoire_text(game.g)}, [p.name])


class ScarletWoman(Role):
    name = 'Scarlet Woman'

    def can_inherit(self, game, p, before):
        return game.g.works(p, 'Scarlet Woman') and before >= 5

    def on_death(self, game, p, victim, cause, before):
        if game.g.is_demon(victim) and cause != 'starpass' and p is not victim and self.can_inherit(game, p, before):
            game.become(p, victim.character, 'Scarlet Woman', team=p.team)
            game.briefed(p)
            game.emit('notice', {'text': f'The Demon has died — and because you are the Scarlet Woman, you are now the '
                                         f'{victim.character}! From the next night you choose who dies.'}, [p.name])


class Imp(Role):
    name = 'Imp'

    def question(self, game, p, n):
        if n > 1:
            return Ask('Choose a player to kill. (Choosing yourself kills you and makes one of your Minions the new Imp.)')

    async def act(self, game, p, targets, character, n):
        g, target = game.g, game.g[targets[0]]
        if game.arbitrary and game.arbitrary[0] == n:  # (the Pit-Hag made a Demon tonight)
            return
        if not g.works(p, 'Imp'):
            return game.failed(p) if target.alive else None
        if target is not p or game.saved(p, 'demon'):  # a Monk-protected Imp cannot die, so no starpass
            if target is not p:
                game.attack(p, target)
            return
        before = g.alive_count()
        game.kill(p, 'starpass')
        # a Scarlet Woman who can take over does; otherwise the Storyteller picks a living Minion
        living = [q.name for q in g.living() if q.character in g.script.minions]
        sw = g.with_character('Scarlet Woman')
        heir = (sw if sw and ROLES['Scarlet Woman'].can_inherit(game, sw, before) else
                g[game.decide(heir_choice(living))['players'][0]] if living else None)
        if heir:
            game.become(heir, 'Imp', 'starpass', team=heir.team)
            game.briefed(heir)
            game.emit('notice', {'text': f'Night {n}: the Imp killed themselves, and you are now the Imp! '
                                         'From tomorrow night you choose who dies.'}, [heir.name])
