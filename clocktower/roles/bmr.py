"""Bad Moon Rising's cards, and the Storyteller choices behind them (weights in storyteller.POLICY)."""
from __future__ import annotations
from itertools import combinations

from ..state import ROLES
from ..storyteller import POLICY, Choice, yes_choice
from . import Ask, Role


def names(xs):
    xs = list(xs)
    return ('no-one' if not xs else xs[0] if len(xs) == 1 else ', '.join(xs[:-1]) + ' and ' + xs[-1])


def paced(p, key):
    """The weight for something the Storyteller does now and then: lower once it has happened this game."""
    first, again = POLICY[key]
    return again if p.memory.get(key) else first


# ---- Storyteller choices ----------------------------------------------------------------------

def bluffs(game):
    """Three good characters not in play, for the Demon: at most one Outsider, and never the Lunatic or the
    Drunk (who would be claiming to have thought they were someone else)."""
    script, in_play = game.g.script, game.g.in_play()
    options = [c for c in script.good if c not in in_play]

    def style(r):
        townsfolk = [c for c in options if c in script.townsfolk]
        outsiders = [c for c in options if c in script.outsiders and c not in ('Lunatic', 'Drunk')]
        picks = [r.choice(outsiders)] if outsiders and r.random() < POLICY['bluff_outsider'] else []
        return {'characters': picks + r.sample(townsfolk, 3 - len(picks)) if len(townsfolk) >= 3 - len(picks)
                else r.sample(options, 3)}
    return Choice('bluffs', [{'characters': list(c)} for c in combinations(options, 3)], style)


def lunatic_demon_choice(g):
    demons, real = g.script.demons, g.demon().character if g.demon() else None
    return Choice('Lunatic:demon', [{'character': d} for d in demons], lambda r: {
        'character': real if real and r.random() < POLICY['lunatic_same_demon'] else r.choice([d for d in demons if d != real])})


def lunatic_minions_choice(g, p):
    """The players shown to the Lunatic as their Minions: any players, but in practice never the Demon."""
    others = [q for q in g.players if q is not p]
    count = sum(q.character in g.script.minions for q in others)

    def style(r):
        good = r.sample([q.name for q in others if not q.evil], len([q for q in others if not q.evil]))
        minions = [q.name for q in others if q.evil and not g.is_demon(q)]
        minions = r.sample(minions, min(count, len(minions)))
        return {'players': [(good if r.random() < POLICY['lunatic_minion_good'] or not minions else minions).pop() for _ in range(count)]}
    return Choice('Lunatic:minions', [{'players': list(c)} for c in combinations([q.name for q in others], count)], style)


def lunatic_bluffs_choice(g):
    """The Lunatic's bluffs may be in play, but the Demon's own are kept out, or both would claim them."""
    pool = [c for c in g.script.good if c not in ('Lunatic', 'Drunk') and c not in g.bluffs]
    return Choice('Lunatic:bluffs', [{'characters': list(c)} for c in combinations(g.script.good, 3)],
                  lambda r: {'characters': r.sample(pool, 3)})


def grandchild_choice(g, p):
    """A good player and their character. False information is false: usually an evil player with a character
    they might claim, else a good player with a character that is not theirs (nor a Demon bluff)."""
    others = [q for q in g.players if q is not p]
    good = [q for q in others if not q.evil]
    impaired = g.impaired(p)
    spy = next((q for q in others if q.ability == 'Spy' and not g.is_poisoned(q)), None)
    truths = [{'players': [q.name], 'character': q.character} for q in good] + [
        {'players': [spy.name], 'character': c} for c in g.script.good if spy]
    values = [{'players': [q.name], 'character': c} for q in others for c in g.script.good if impaired] or truths

    def style(r):
        if g.misled(p, r):
            q = r.choice([q for q in others if q.evil] if r.random() < POLICY['false_grandchild_evil'] else good)
            if q.evil:
                return {'players': [q.name], 'character': g.fake_good(r, avoid=(p.shown,), of=q)}
            free = [c for c in g.script.townsfolk if c != q.character and c != p.shown and c not in g.bluffs]
            return {'players': [q.name], 'character': r.choice([c for c in free if c not in g.in_play()] or free)}
        if spy and r.random() < POLICY['spy_grandchild']:
            return {'players': [spy.name], 'character': g.fake_good(r, avoid=(p.shown,), of=spy)}
        townsfolk = [q for q in good if q.character in g.script.townsfolk]
        q = r.choice(townsfolk if townsfolk and r.random() < POLICY['grandchild_townsfolk'] else good)
        return {'players': [q.name], 'character': q.character}
    return Choice(f'Grandmother:{p.name}', values, style, truths)


def outsiders_choice(g, p):
    """The Outsiders in play, for the Godfather. False ones still make a count a Godfather's game can have."""
    outsiders = g.script.outsiders
    true = {q.character for q in g.players if q.character in outsiders}
    sets = [set(c) for k in range(len(outsiders) + 1) for c in combinations(outsiders, k)] if g.impaired(p) else [true]

    def style(r):
        if r.random() >= POLICY['poisoned_false']:
            return {'characters': sorted(true)}
        fits = [s for s in sets if s != true and len(s) in (len(true), len(true) - 2, len(true) + 2)]
        size = r.choice(sorted({len(s) for s in fits}))
        return {'characters': sorted(r.choice([s for s in fits if len(s) == size]))}
    return Choice(f'Godfather:{p.name}', [{'characters': sorted(s)} for s in sets], style)


def woke_choice(g, p, true, most=2):
    numbers = range(most + 1) if g.impaired(p) else [true]
    return Choice(f'Chambermaid:{p.name}', [{'number': x} for x in numbers], lambda r: {
        'number': r.choice([x for x in numbers if x != true]) if r.random() < POLICY['poisoned_false'] else true})


def drunk_one_choice(p, chances):
    """Which of two players an ability makes drunk. `chances`: name -> weight."""
    return Choice(f'{p.character}:{p.name}', [{'players': [x]} for x in chances],
                  lambda r: {'players': r.choices(list(chances), list(chances.values()))})


def gossip_choice(game, p):
    """Who dies for a true statement: a living player who really can die, and whose death does not end the
    game (when there is nobody like that, nobody dies)."""
    fits = [q.name for q in game.g.living() if q.seems_alive and not game.would_end(q) and not game.saved(q, 'gossip')]
    return Choice(f'Gossip:{p.name}', [{'players': [x]} for x in fits] or [{'players': []}],
                  lambda r: {'players': [r.choice(fits)]})


def regurgitate_choice(p, dead):
    return Choice(f'Shabaloth:{p.name}', [{'players': []}] + [{'players': [x]} for x in dead],
                  lambda r: {'players': [r.choice(dead)] if r.random() < paced(p, 'regurgitate') else []})


# ---- Townsfolk ----------------------------------------------------------------------------------

def living(game, but=()):
    return [q.name for q in game.g.seeming_alive() if q.name not in but]


def last_night(p, n):
    """Who p chose last night, for abilities that may not choose the same player twice running."""
    night, targets = p.memory.get('last', (None, []))
    return targets if night == n - 1 else []


class Grandmother(Role):
    name = 'Grandmother'

    def inform(self, game, p, n):
        value = game.learn(p, grandchild_choice(game.g, p), value=True)
        if game.g.works(p, 'Grandmother'):
            p.memory['grandchild'] = value['players'][0]

    def tell(self, value, target):
        return f'your grandchild is {value["players"][0]}, who is the {value["character"]}.'

    def on_death(self, game, p, victim, cause, before):
        if cause == 'demon' and victim.name == p.memory.get('grandchild') and game.g.works(p, 'Grandmother'):
            game.strike(p, 'grandmother')


class Sailor(Role):
    name = 'Sailor'

    def question(self, game, p, n):
        return Ask('Choose a living player: either you or they will be drunk until dusk.', options=living(game))

    async def act(self, game, p, targets, character, n):
        g, t = game.g, targets[0]
        if not g.works(p, 'Sailor'):
            return
        me = POLICY['sailor_drunk_evil' if g[t].evil else 'sailor_drunk_good']
        drunk = p.name if t == p.name else game.decide(drunk_one_choice(p, {p.name: me, t: 1 - me}))['players'][0]
        g.add_effect('drunk', drunk, p, g.dusk())

    def saves(self, game, p, victim, cause, spend):
        return victim is p and game.g.works(p, 'Sailor')


class Chambermaid(Role):
    name = 'Chambermaid'

    def question(self, game, p, n):
        options = living(game, but=[p.name])
        if len(options) >= 2:
            return Ask('Choose two living players (not yourself): you learn how many of them woke tonight because of '
                       'their own ability.', 2, options)

    def inform(self, game, p, n):
        if p.name in game.chosen:
            targets = game.chosen[p.name]
            game.learn(p, woke_choice(game.g, p, sum(t in game.woke for t in targets)), targets)

    def tell(self, value, target):
        return f'of {names(target)}, {value["number"]} woke tonight because of their own ability.'


class Exorcist(Role):
    name = 'Exorcist'

    def question(self, game, p, n):
        if n > 1:
            return Ask("Choose a player (not last night's choice): if they are the Demon, they learn who you are and do "
                       'not wake tonight.', options=[x for x in game.names if x not in last_night(p, n)])

    async def act(self, game, p, targets, character, n):
        p.memory['last'] = (n, targets)
        t = game.g[targets[0]]
        if game.g.works(p, 'Exorcist') and t.alive and game.g.is_demon(t):
            t.memory['exorcised'] = n
            game.emit('notice', {'text': f'Night {n}: the Exorcist chose you, so you do not wake to act tonight. The '
                                         f'Exorcist is {p.name}.'}, [t.name])


class Innkeeper(Role):
    name = 'Innkeeper'

    def question(self, game, p, n):
        if n > 1:
            return Ask("Choose two players: they can't die tonight, but one of them will be drunk until dusk.", 2)

    async def act(self, game, p, targets, character, n):
        g = game.g
        if not g.works(p, 'Innkeeper'):
            return
        for t in targets:
            g.add_effect('safe', t, p, g.tick + 1)
        weights = {t: POLICY['innkeeper_drunk_evil'] if g[t].evil else 1 for t in targets}
        g.add_effect('drunk', game.decide(drunk_one_choice(p, weights))['players'][0], p, g.dusk())

    def saves(self, game, p, victim, cause, spend):
        return cause != 'execution' and game.g.protected_by(victim, p)


class Gambler(Role):
    name = 'Gambler'

    def question(self, game, p, n):
        if n > 1:
            return Ask('Choose a player and guess their character (put it in `character`): if you guess wrong, you die.',
                       characters=game.g.script.all)

    async def act(self, game, p, targets, character, n):
        if game.g.works(p, 'Gambler') and not game.guessed(game.g[targets[0]], character, 'Gambler'):
            game.strike(p, 'gambler')


class Gossip(Role):
    """Anyone may publicly make the day's Gossip statement; only the real Gossip's can kill. The referee rules on
    whether it was true when it was said, and one it can't judge counts for nothing."""
    name = 'Gossip'

    async def claim(self, game, speaker, act):
        text = game.clip(act.get('gossip'), 60)
        if not text or not speaker.seems_alive or speaker.memory.get('gossiped') == game.day:
            return
        speaker.memory['gossiped'] = game.day
        game.emit('gossip', {'speaker': speaker.name, 'text': text})
        if speaker.character == 'Gossip':
            truth = await game.referee.truth(text, game)
            speaker.memory['truth'] = (game.day, truth)
            game.note(f'The Gossip\'s statement is {"true" if truth else "false" if truth is False else "impossible to judge"}.')

    async def stir(self, game, p, n):
        if p.memory.get('truth') == (n - 1, True) and game.g.works(p, 'Gossip'):
            for x in game.decide(gossip_choice(game, p))['players']:
                game.strike(game.g[x], 'gossip')


class Courtier(Role):
    name = 'Courtier'

    def question(self, game, p, n):
        if not p.memory.get('used'):
            return Ask('Once per game you may choose a character: if it is in play, that player is drunk for three nights '
                       'and three days, starting now. Put it in `character`, or leave that null to wait.', 0, [], True,
                       game.g.script.all)

    async def act(self, game, p, targets, character, n):
        if not character:
            return
        p.memory['used'] = True
        g = game.g
        for t in [q for q in g.players if q.character == character]:
            if p.character == 'Courtier':
                ROLES[character].chosen(game, t, p)
            if g.works(p, 'Courtier'):
                g.add_effect('drunk', t.name, p, g.tick + 6)
                game.note(f'The Courtier makes {t.name} ({character}) drunk for three nights and days.')


class Professor(Role):
    name = 'Professor'

    def question(self, game, p, n):
        dead = [q.name for q in game.g.players if not q.seems_alive]
        if n > 1 and dead and not p.memory.get('used'):
            return Ask('Once per game you may choose a dead player: if they are a Townsfolk, they come back to life. Leave '
                       '`targets` empty to wait.', options=dead, optional=True)

    async def act(self, game, p, targets, character, n):
        if targets:
            p.memory['used'] = True
            t = game.g[targets[0]]
            if game.g.works(p, 'Professor') and not t.alive and t.character in game.g.script.townsfolk:
                game.revive(t, 'professor')


class Minstrel(Role):
    name = 'Minstrel'

    def on_death(self, game, p, victim, cause, before):
        g = game.g
        if cause == 'execution' and victim.character in g.script.minions and g.works(p, 'Minstrel'):
            for q in g.players:
                if q is not p:
                    g.add_effect('drunk', q.name, p, g.tick + 3)  # until dusk tomorrow
            game.note(f'A Minion was executed: the Minstrel ({p.name}) makes everyone else drunk until dusk tomorrow.')


class TeaLady(Role):
    name = 'Tea Lady'

    def saves(self, game, p, victim, cause, spend):
        if not game.g.works(p, 'Tea Lady'):
            return False
        beside = game.g.neighbours(p)
        return victim in beside and not any(q.evil for q in beside)


class Pacifist(Role):
    name = 'Pacifist'
    save_order = 1

    def saves(self, game, p, victim, cause, spend):
        if cause != 'execution' or not spend or victim.evil or not game.g.works(p, 'Pacifist'):
            return False
        saved = game.decide(yes_choice(f'Pacifist:{victim.name}', paced(p, 'pacifist')))['yes']
        p.memory['pacifist'] = p.memory.get('pacifist') or saved
        return saved


class Fool(Role):
    name = 'Fool'
    save_order = 2  # spent only when nothing else saves them

    def saves(self, game, p, victim, cause, spend):
        if victim is not p or p.memory.get('used') or not game.g.works(p, 'Fool'):
            return False
        p.memory['used'] = spend
        return True


# ---- Outsiders ----------------------------------------------------------------------------------

class Tinker(Role):
    name = 'Tinker'

    async def stir(self, game, p, n):
        if n > 1 and game.g.works(p, 'Tinker') and not game.would_end(p) and game.decide(
                yes_choice(f'Tinker:{p.name}', POLICY['tinker_dies']))['yes']:
            game.strike(p, 'tinker')


class Moonchild(Role):
    name = 'Moonchild'
    last_words = ('If you are the Moonchild (or want the town to think so), publicly choose one living player: put their '
                  'name in `targets`. Otherwise leave `targets` empty. Nothing else you write now is heard.')

    def on_last_words(self, game, p, target):
        if not p.alive and not game.g.is_poisoned(p):
            p.memory['chose'] = (game.day, target.name)

    async def stir(self, game, p, n):
        day, name = p.memory.get('chose', (None, None))
        if day == n - 1 and not p.alive and not game.g.is_poisoned(p) and not game.seems_evil(game.g[name], 'Moonchild'):
            game.strike(game.g[name], 'moonchild')


class Goon(Role):
    name = 'Goon'

    def chosen(self, game, p, by):
        g = game.g
        if by is p or by.character == 'Lunatic' or p.memory.get('hit') == game.day or not g.works(p, 'Goon'):
            return
        p.memory['hit'] = game.day
        g.add_effect('drunk', by.name, p, g.dusk())
        game.note(f'{by.name} chose the Goon ({p.name}) and is drunk until dusk.')
        if by.evil != p.evil:
            team = 'evil' if by.evil else 'good'
            game.turn(p, team, 'goon')
            unknown = ' You are not told who your teammates are.' if by.evil else ''
            game.emit('notice', {'text': f'Night {game.day}: a player chose you with their ability, so you are now '
                                         f'{team.upper()} and win if the {team} team wins.{unknown}'}, [p.name])


class Lunatic(Role):
    name = 'Lunatic'
    own_slot = True

    def setup(self, game, p):
        self.disguise(game, p)

    def disguise(self, game, p):
        g = game.g
        p.believes = 'evil'
        p.shown = game.decide(lunatic_demon_choice(g))['character']
        p.memory['minions'] = game.decide(lunatic_minions_choice(g, p))['players']
        p.memory['bluffs'] = game.decide(lunatic_bluffs_choice(g))['characters']

    def intro(self, game, p, reader):
        if reader is p:
            return [game.demon_intro(p.memory['minions'], p.memory['bluffs'])]
        return self.known_to(game, p, reader)

    def begin(self, game, p):
        """Made the Lunatic mid-game: they are told what a new Demon would be, and the Demon hears of them."""
        if p.character != 'Lunatic':
            return
        game.emit('notice', {'text': game.demon_intro(p.memory['minions'], p.memory['bluffs'])}, [p.name])
        demon = game.g.demon()
        if demon:
            game.emit('notice', {'text': ' '.join(self.known_to(game, p, demon))}, [demon.name])

    def known_to(self, game, p, reader):
        if p.character == 'Lunatic' and game.g.is_demon(reader):
            return [f'The Lunatic is {p.name}: they believe they are the Demon ({p.shown}), and that their '
                    f'Minion{"" if len(p.memory["minions"]) == 1 else "s"} {"is" if len(p.memory["minions"]) == 1 else "are"} '
                    f'{names(p.memory["minions"])}. Each night you learn whom they chose.']
        return []

    async def act(self, game, p, targets, character, n):
        """Their choice does nothing, but the Demon hears of it."""
        await ROLES[p.shown].act(game, p, targets, character, n)  # (every Demon's act checks that it works)
        demon = game.g.demon()
        if demon and demon.memory.get('exorcised') != n:
            game.emit('info', {'text': f'Night {n}: the Lunatic ({p.name}) chose {names(targets)}.'}, [demon.name])


# ---- Minions --------------------------------------------------------------------------------------

class Godfather(Role):
    name = 'Godfather'

    def inform(self, game, p, n):
        game.learn(p, outsiders_choice(game.g, p))

    def tell(self, value, target):
        return f'the Outsiders in play are: {", ".join(value["characters"]) or "none"}.'

    def question(self, game, p, n):
        if n > 1 and any(game.g[x].character in game.g.script.outsiders for x in game.died_today):
            return Ask('An Outsider died today. Choose a player: they die.')

    async def act(self, game, p, targets, character, n):
        if game.g.works(p, 'Godfather'):
            game.strike(game.g[targets[0]], 'godfather')


class DevilsAdvocate(Role):
    name = "Devil's Advocate"

    def question(self, game, p, n):
        return Ask("Choose a living player (not last night's choice): if they are executed tomorrow, they don't die.",
                   options=living(game, but=last_night(p, n)))

    async def act(self, game, p, targets, character, n):
        p.memory['last'] = (n, targets)
        if game.g.works(p, "Devil's Advocate"):
            game.g.add_effect('safe', targets[0], p, game.g.dusk())

    def saves(self, game, p, victim, cause, spend):
        return cause == 'execution' and game.g.protected_by(victim, p)


class Assassin(Role):
    name = 'Assassin'

    def question(self, game, p, n):
        if n > 1 and not p.memory.get('used'):
            return Ask('Once per game you may choose a player: they die, even if something would protect them. Leave '
                       '`targets` empty to wait.', optional=True)

    async def act(self, game, p, targets, character, n):
        if targets:
            p.memory['used'] = True
            if game.sober:  # the kill goes through even on the Goon
                game.strike(game.g[targets[0]], 'assassin')


class Mastermind(Role):
    name = 'Mastermind'

    def on_death(self, game, p, victim, cause, before):
        if cause == 'execution' and game.g.is_demon(victim) and game.g.works(p, 'Mastermind'):
            p.memory['last_day'] = game.day + 1
            game.note(f'The Demon was executed, but the Mastermind ({p.name}) lives: one more day.')

    def holds_victory(self, g, p, winner):
        return bool(p.memory.get('last_day')) and g.works(p, 'Mastermind')

    def after_execution(self, game, p, executed):
        g = game.g
        if p.memory.get('last_day') == game.day and g.works(p, 'Mastermind'):
            g.winner = 'good' if executed.evil else 'evil'
            g.reason = (f'The Demon had already been executed with the Mastermind alive, and on the extra day '
                        f'{executed.name}, {"an evil" if executed.evil else "a good"} player, was executed.')

    def day_end(self, game, p):
        if p.memory.get('last_day') == game.day and not game.executed_today:
            game.g.winner = 'good'
            game.g.reason = 'The Demon had already been executed, and nobody was executed on the extra day.'


# ---- Demons --------------------------------------------------------------------------------------

class Zombuul(Role):
    name = 'Zombuul'

    def question(self, game, p, n):
        if n > 1 and not game.died_today:
            return Ask('Nobody died today, so choose a player: they die.')

    async def act(self, game, p, targets, character, n):
        if game.g.works(p, 'Zombuul'):
            game.attack(p, game.g[targets[0]])

    def survives(self, game, p, cause):
        if p.looks_dead or game.g.is_poisoned(p):
            return False
        p.looks_dead = True
        game.note(f'{p.name} ({cause}): the Zombuul lives on, registering as dead.')
        game.emit('notice', {'text': 'You have died for the first time: as the Zombuul you are still alive, but the town '
                                     'sees you as dead. You have one ghost vote, you cannot nominate, and you still kill '
                                     'at night. If you die again, you die for real.'}, [p.name])
        return True


class Pukka(Role):
    name = 'Pukka'

    def question(self, game, p, n):
        return Ask('Choose a player to poison. They are poisoned until they die, which is when you next act.')

    def finish(self, game, p, new=None):
        """`new` is poisoned, then last time's victim dies and becomes healthy. (So a newly poisoned Tea Lady protects
        nobody, and a Pukka made drunk by choosing the Goon kills nobody tonight.)"""
        g, old = game.g, p.memory.get('victim')
        if not g.works(p, 'Pukka'):
            return
        before = [e for e in g.effects if e.source == p.name and e.kind == 'poisoned']
        if new:
            g.add_effect('poisoned', new, p)
        if old:
            game.attack(p, g[old])
        g.effects = [e for e in g.effects if not any(e is b for b in before)]
        p.memory['victim'] = new

    async def before(self, game, p, n):
        if p.memory.get('exorcised') == n:  # they do not wake, but last time's victim still dies
            self.finish(game, p)

    async def act(self, game, p, targets, character, n):
        self.finish(game, p, targets[0])


class Shabaloth(Role):
    name = 'Shabaloth'

    def question(self, game, p, n):
        if n > 1:
            return Ask('Choose two players: they die.', 2)

    async def before(self, game, p, n):
        dead = [x for x in last_night(p, n) if not game.g[x].alive]
        if dead and game.g.works(p, 'Shabaloth') and p.memory.get('exorcised') != n:
            for x in game.decide(regurgitate_choice(p, dead))['players']:
                p.memory['regurgitate'] = True
                game.revive(game.g[x], 'regurgitated')

    async def act(self, game, p, targets, character, n):
        if game.g.works(p, 'Shabaloth'):
            p.memory['last'] = (n, targets)
            for t in targets:
                game.attack(p, game.g[t])


class Po(Role):
    name = 'Po'

    def question(self, game, p, n):
        if n == 1:
            return None
        if p.memory.get('charged'):
            return Ask('Your last choice was no-one, so choose three players: they die.', min(3, len(game.names)))
        return Ask('You may choose a player: they die. Or choose no-one (leave `targets` empty), and choose three '
                   'players tomorrow night.', optional=True)

    async def act(self, game, p, targets, character, n):
        p.memory['charged'] = not targets
        if game.g.works(p, 'Po'):
            for t in targets:
                game.attack(p, game.g[t])
