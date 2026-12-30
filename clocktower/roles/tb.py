"""Trouble Brewing's cards, and the Storyteller choices behind them (weights in storyteller.POLICY)."""
from __future__ import annotations
from itertools import combinations, product

from ..characters import INFO_ROLES, SETUPS
from ..state import ROLES
from ..storyteller import POLICY, Choice, norm, yes_choice
from . import Ask, Role
from .info import answers, number, vortox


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


def bluffs_choice(g):
    """Three good characters not in play, for the Demon: one that learns something (so evil can invent checkable results),
    and sometimes an Outsider. Not one that nobody would claim to be (the Drunk doesn't know), and rarely the one the
    Drunk believes they are, a sure double claim."""
    in_play = {p.character for p in g.players}
    options = [c for c in g.script.good if c not in in_play]
    believed = {p.shown for p in g.players}

    def style(r):
        avoid = {'Drunk', 'Lunatic'} | (set() if r.random() < POLICY['bluff_drunk_role'] else believed)
        fits = [c for c in options if c not in avoid]
        fits = fits if len(fits) >= 3 else options
        townsfolk = [c for c in fits if c in g.script.townsfolk]
        outsiders = [c for c in fits if c in g.script.outsiders]
        informed = [c for c in townsfolk if c in INFO_ROLES]
        picks = [r.choice(informed)] if informed else []
        if outsiders and r.random() < POLICY['bluff_outsider']:
            picks.append(r.choice(outsiders))
        rest = [c for c in townsfolk if c not in picks]
        if len(rest) < 3 - len(picks):  # too few Townsfolk left
            rest = [c for c in fits if c not in picks]
        return {'characters': picks + r.sample(rest, 3 - len(picks))}
    return Choice('bluffs', [{'characters': list(c)} for c in combinations(options, 3)], style)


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
    others = [q for q in g.players if q is not p]
    names, none = [q.name for q in others], {'players': [], 'character': None}  # "zero Outsiders" / "no other Townsfolk" in play
    pairs = [{'players': [a, b], 'character': c} for a, b in combinations(names, 2) for c in group]
    truths = [v for v in pairs if any(v['character'] in g.registers_as(g[x]) for x in v['players'])]
    if not any(g.registers_as(q) <= set(group) for q in others):
        truths.append(none)  # (no Minion is left when a Scarlet Woman has become the Demon)
    # "Zero Outsiders" is a lie only at a table whose setup has none: anywhere else the count gives it away
    fits = none in truths or (ability == 'Librarian' and not SETUPS[len(g.players)][1])
    everything = pairs + [none] if fits else pairs

    def read(r):
        real = [(q.name, q.character) for q in others if q.character in group and q.character != p.shown]
        mis = []  # a misregistering Spy (as a Townsfolk or Outsider) or Recluse (as a Minion)
        for q in others:
            options = g.registers_as(q) & set(group)
            if q.character in group:
                continue
            if options and q.ability == 'Spy':  # never the recipient's own character (that would point at the Spy)
                mis.append((q.name, g.fake_good(r, (group,), avoid=(p.shown,), of=q)))
            elif options:
                mis.append((q.name, r.choice(sorted(options & set(g.minions_shown())))))
        pool = mis if mis and r.random() < POLICY['misregister_pair'] else real  # with no real one: 'zero'
        if not pool:
            return none
        n, c = r.choice(pool)
        avoid = ()
        if ability == 'Investigator' and r.random() < POLICY['pair_partner_good']:
            avoid = {q.name for q in others if q.evil}  # the second player is a good one
        return {'players': _pair(r, n, names, avoid), 'character': c}

    def false(r):  # not a character either of them is or believes they are, nor the recipient's: that would give it away
        pair = r.sample(names, 2)
        known = {p.shown, *(c for x in pair for c in (g[x].character, g[x].shown))}
        if ability == 'Investigator':
            shown = g.minions_shown()
            return {'players': pair, 'character': r.choice([c for c in shown if c not in known] or shown)}
        return {'players': pair, 'character': g.fake_good(r, (group,), avoid=known, bluffs=any(g[x].evil for x in pair))}
    return answers(g, p, ability, truths, everything, read, false)


def _pairs(ring, evil):
    return sum(1 for i in range(len(ring)) if ring[i].name in evil and ring[(i + 1) % len(ring)].name in evil)


def chef_choice(g, p):
    ring = g.players
    possible = {_pairs(ring, {q.name for q, evil in zip(ring, combo) if evil})
                for combo in product(*[sorted(g.registers_evil(q)) for q in ring])}
    most = max(sum(q.evil for q in ring), *possible)  # (more would give it away)
    return number(g, p, 'Chef', possible, most, lambda r: _pairs(ring, g.sample_evil(r)))


def empath_choice(g, p):
    near = g.neighbours(p)
    possible = {sum(c) for c in product(*[sorted(g.registers_evil(q)) for q in near])}

    def read(r):
        evil = g.sample_evil(r)
        return sum(q.name in evil for q in near)
    return number(g, p, 'Empath', possible, 2, read)


def fortune_teller_choice(g, p, targets):
    ts = [g[t] for t in targets]
    possible = {any(c) for c in product(*[sorted(g.registers_demon_to_ft(q)) for q in ts])}

    def read(r):  # the Recluse might register as the Demon
        seen = [g.registers_demon_to_ft(q) for q in ts]
        return {'yes': any(s == {True} or (len(s) == 2 and r.random() < POLICY['recluse_evil']) for s in seen)}
    return answers(g, p, 'Fortune Teller', [{'yes': x} for x in possible], [{'yes': True}, {'yes': False}], read)


def character_choice(g, p, ability, target):
    """Undertaker (executed player) and Ravenkeeper (chosen player)."""
    t, script = g[target], g.script
    everything = [{'character': c} for c in script.all]
    if t is p:  # a Ravenkeeper who picks themselves learns what they think they are (a Drunk too)
        return answers(g, p, ability, [{'character': p.shown}], everything if vortox(g) else [{'character': p.shown}])
    # Showing an executed player falsely as the Demon only fits with the game going on if a Scarlet Woman could have
    # taken over (5+ alive at the execution)
    demon_fits = ability == 'Ravenkeeper' or g.alive_at_execution >= 5 or g.is_demon(t)

    def read(r):
        c = g.sample_character(t, r)
        if c in script.demons and not demon_fits:
            return {'character': r.choice(g.minions_shown())}
        if c == p.shown:  # (evil claims to be what the recipient is)
            c = g.fake_good(r, (script.townsfolk, script.outsiders), avoid=(p.shown,))
        return {'character': c}

    def false(r):
        return {'character': r.choice([g.fake_good(r, (script.townsfolk, script.outsiders), avoid=(p.shown,), bluffs=t.evil),
                                       g.evil_character(r, demon_fits)])}
    # (a good character is true of a healthy Undertaker's Spy, but it is also the lie that helps evil most)
    truths = {t.character} if t.evil and g.impaired(p) and not vortox(g) else g.registers_as(t)
    return answers(g, p, ability, [{'character': c} for c in truths], everything, read, false)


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
        out = {q.character for q in game.g.players} | {p.memory.get('was')}  # (told they are something new, if they changed)
        p.shown = game.decide(drunk_as_choice([c for c in game.g.script.townsfolk if c not in out]))['character']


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
            game.g.add_effect('safe', targets[0], p, game.g.tick + 1, detail='demon')  # from its poison too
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
        if g.misregisters(nominator, 'Spy'):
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
                elif g.misregisters(t, 'Recluse'):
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
