"""Characters from outside the three base sets, used by the mixed scripts, and the Storyteller choices behind them.

Several of these have an ability without being told which: the Cannibal, the Pixie and the Amnesiac. The engine
keeps who a player thinks they are (`shown`) apart from the part they play at night (`acting`), so they are woken
and told things exactly as that character would be, under their own name.
"""
from __future__ import annotations
import random
from itertools import combinations

from ..characters import INFO_ROLES, card, kind
from ..state import ROLES
from ..storyteller import POLICY, Choice, norm
from . import Ask, Role
from .bmr import living, names
from .info import inform, yes_no
from .sv import demons, transform
from .tb import grimoire_text


# ---- Townsfolk ------------------------------------------------------------------------------------

class Balloonist(Role):
    name = 'Balloonist'

    def inform(self, game, p, n):
        g = game.g
        last = p.memory.get('kind')
        others = [q for q in g.players if q is not p]
        kinds = {q.name: {kind(c) for c in g.registers_as(q)} - {last} for q in others}
        seen = p.memory.setdefault('seen', [])

        def read(r):
            by = {}
            for q in others:
                k = kind(g.sample_character(q, r))
                if k != last:
                    by.setdefault(k, []).append(q.name)
            if not by:
                return {'players': [r.choice([x for x in kinds if kinds[x]])]}
            k = r.choices(list(by), [POLICY['balloonist_demon'] if k == 'Demon' else 1 for k in by])[0]
            return {'players': [r.choice([x for x in by[k] if x not in seen] or by[k])]}

        value = inform(game, p, 'Balloonist', [{'players': [x]} for x in kinds if kinds[x]], [{'players': [x]} for x in kinds], read)
        x = value['players'][0]
        seen.append(x)
        real = kind(g[x].character)
        p.memory['kind'] = real if real in kinds[x] or not kinds[x] else sorted(kinds[x])[0]

    def tell(self, value, target):
        return f'you are shown {value["players"][0]}.'


class Cannibal(Role):
    """At the start of each night they take on whoever was executed that day. A real Storyteller plays along when it
    was an evil player, pretending the Cannibal has the ability that player had been claiming."""
    name = 'Cannibal'

    async def stir(self, game, p, n):
        g, name = game.g, game.g.executed_death
        if not name or p.memory.get('lunch') == n or not p.alive or p.name == name:
            return
        victim, real = g[name], p.base == 'Cannibal'
        g.remove_effects(p)
        if victim.evil:
            if real:
                g.add_effect('poisoned', p.name, p)
            claim = await game.referee.claimed(victim, game.speech(victim, all_days=True), game)
            if claim not in g.script.good or claim in ('Cannibal', 'Drunk', 'Lunatic'):
                claim = game.decide(Choice(f'Cannibal:{p.name}', [{'character': c} for c in g.script.townsfolk],
                                           lambda r: {'character': g.fake_good(r, avoid=('Cannibal',))}))['character']
            game.lend(p, None, claim)
        elif victim.character == 'Amnesiac':
            game.lend(p, victim.gained if real else None, victim.gained or victim.acts)
        else:
            game.lend(p, victim.character if real else None, victim.shown if victim.deluded else victim.character)
        p.memory['lunch'] = n


class Pixie(Role):
    name = 'Pixie'

    def inform(self, game, p, n):
        g = game.g
        truths = [{'character': q.character} for q in g.players if q is not p and q.character in g.script.townsfolk]
        absent = [c for c in g.script.townsfolk if c not in g.in_play() and c != 'Pixie']
        value = inform(game, p, 'Pixie', truths, [{'character': c} for c in g.script.townsfolk if c != 'Pixie'],
                       false=lambda r: {'character': r.choice(absent)})
        p.memory['mad'] = value['character']

    def tell(self, value, target):
        c = value['character']
        return (f'the {c} is in play. If you convince the town that you are the {c}, you will gain their ability when they die. '
                f'({c}: {card(c).split(": ", 1)[1]})')

    async def stir(self, game, p, n):
        """When the player they were copying has died: were they "mad" about it?"""
        g, c = game.g, p.memory.get('mad')
        original = next((q for q in g.players if q.character == c and not q.alive), None)
        if not original or not p.alive or p.ability != 'Pixie' or p.memory.get('judged'):
            return
        p.memory['judged'] = True
        if not g.works(p, 'Pixie'):
            return game.failed(p)
        if not await game.referee.broke_madness(p, c, True, game.speech(p, all_days=True), game, all_days=True):
            if c == 'Amnesiac':
                game.lend(p, original.gained)
            else:
                game.lend(p, c)


class Huntsman(Role):
    name = 'Huntsman'

    def question(self, game, p, n):
        if not p.memory.get('used'):
            return Ask('Once per game you may choose a living player: if they are the Damsel, they become a Townsfolk who is not '
                       'in play. Leave `targets` empty to wait.', options=living(game), optional=True)

    async def act(self, game, p, targets, character, n):
        if not targets:
            return
        p.memory['used'] = True
        g, t = game.g, game.g[targets[0]]
        if t.character != 'Damsel':
            return
        if not g.works(p, 'Huntsman'):
            return game.failed(p)
        unused = [c for c in g.script.townsfolk if c not in g.in_play()]
        taken = {*g.bluffs, *g.covers.values()}  # (a real one would expose the evil player who claims to be it)
        free = [c for c in unused if c not in taken] or unused
        transform(game, t, game.decide(Choice(f'Huntsman:{p.name}', [{'character': c} for c in unused],
                                              lambda r: {'character': r.choice(free)}))['character'], 'huntsman')


def advice(game, p, r):
    """Things the Storyteller might advise a Fisherman: what to do, never a bare fact, and never the Demon's name."""
    g = game.g
    others = [q for q in g.players if q is not p]
    alive = [q for q in others if q.seems_alive]
    sound = lambda q: not q.evil and not g.impaired(q)  # (each `truth` is a function, as for the Savant)

    def rely():
        q = r.choice(others)
        return f'Rely on what {q.name} tells you.', lambda: sound(q)

    def doubt():
        q = r.choice(others)
        return f"Don't rely on what {q.name} tells you.", lambda: not sound(q)

    def spare():
        q = r.choice(alive)
        return f"Don't let the town execute {q.name}.", lambda: not q.evil

    def look():
        some = r.sample(alive, max(2, len(alive) // 2))
        return f'Look for the Demon among {names(sorted(q.name for q in some))}.', lambda: any(g.is_demon(q) for q in some)

    return [rely, doubt, spare] + ([look] if len(alive) >= 4 else [])


class Fisherman(Role):
    """One piece of advice, drawn evenly from the true ones by the same fixed list in every game."""
    name = 'Fisherman'

    async def confide(self, game, speaker, act):
        text = game.clip(act.get('ask_storyteller'), 60)
        if not text or not speaker.alive or speaker.acting != 'Fisherman' or speaker.memory.get('used'):
            return
        speaker.memory['used'] = True
        r = random.Random(f'{game.seed}-fisherman-{game.day}-{speaker.name}')
        pools, backing = {True: {}, False: {}}, []
        for template in advice(game, speaker, r):
            for _ in range(20):
                words, truth = template()
                real = bool(truth())
                pools[real].setdefault(template.__name__, words)
                with game.g.imagined(speaker, r):
                    if not real and truth():
                        backing.append({'statements': [words]})
        good, bad = ([{'statements': [s]} for s in pools[k].values()] for k in (True, False))
        bad += [v for v in backing if v not in bad]
        inform(game, speaker, 'Fisherman', good, good + bad, false=lambda r: r.choice(
            backing if backing and r.random() < POLICY['lie_backs_evil'] else bad or good))

    def tell(self, value, target):
        return f'the Storyteller advises you: "{value["statements"][0]}"'


# ---- the Amnesiac -----------------------------------------------------------------------------------

AMNESIAC = []  # the abilities the Storyteller picks from, one per game


class Hidden(Role):
    """An ability the Amnesiac might have. They only see what the Storyteller does: a gesture, a nod, a number."""
    slot = 'Amnesiac'
    text = ''
    wakes = 'the Storyteller wakes you and gestures for you to choose '

    def __init_subclass__(cls, **kw):
        super().__init_subclass__(**kw)
        AMNESIAC.append(cls.name)

    def tell(self, value, target):
        v = norm(value)
        shown = ('nods: YES' if v['yes'] else 'shakes their head: NO') if v['yes'] is not None else (
            f'holds up {v["number"]} finger{"" if v["number"] == 1 else "s"}' if v['number'] is not None else
            f'shows you a character token: the {v["character"]}')
        return (f'you chose {names(target)}, and ' if target else '') + f'the Storyteller {shown}.'


class MinionPair(Hidden):
    name, text = 'Amnesiac/minions', 'Each night, choose 2 players: you learn if either is a Minion.'

    def question(self, game, p, n):
        return Ask(self.wakes + 'two players.', 2)

    def inform(self, game, p, n):
        targets = game.chosen.get(p.name)
        if targets:
            kinds = [{kind(c) for c in game.g.registers_as(game.g[t])} for t in targets]
            can = [any('Minion' in k for k in kinds)] + [False] * all(k != {'Minion'} for k in kinds)
            inform(game, p, 'Amnesiac', [{'yes': x} for x in set(can)], [{'yes': True}, {'yes': False}], lambda r: {
                'yes': any(kind(game.g.sample_character(game.g[t], r)) == 'Minion' for t in targets)}, target=targets)


class SameTeam(Hidden):
    name, text = 'Amnesiac/teams', 'Each night, choose 2 players: you learn if they are on the same team.'

    def question(self, game, p, n):
        return Ask(self.wakes + 'two players, not yourself.', 2, game.others(p))

    def inform(self, game, p, n):
        targets = game.chosen.get(p.name)
        if targets:
            a, b = (game.g.registers_evil(game.g[t]) for t in targets)
            can = {x == y for x in a for y in b}

            def true(r):
                evil = game.g.sample_evil(r)
                return {'yes': (targets[0] in evil) == (targets[1] in evil)}
            inform(game, p, 'Amnesiac', [{'yes': x} for x in can], [{'yes': True}, {'yes': False}], true, target=targets)


class SameType(Hidden):
    name = 'Amnesiac/type'
    text = 'Each night, choose a player: you learn a different character of the same type (Townsfolk, Outsider, Minion or Demon).'

    def question(self, game, p, n):
        return Ask(self.wakes + 'a player, not yourself.', options=game.others(p))

    def inform(self, game, p, n):
        targets = game.chosen.get(p.name)
        if targets:
            t, script = game.g[targets[0]], game.g.script
            kinds = {kind(c) for c in game.g.registers_as(t)}
            fits = lambda ks: [{'character': c} for c in script.all if kind(c) in ks and c not in (t.character, p.shown)]
            inform(game, p, 'Amnesiac', fits(kinds), [{'character': c} for c in script.all if c != p.shown],
                   lambda r: r.choice(fits({kind(game.g.sample_character(t, r))})), target=targets)


class TownsfolkBeside(Hidden):
    name, text = 'Amnesiac/neighbours', 'Each night, you learn how many of your 2 living neighbours are Townsfolk.'

    def inform(self, game, p, n):
        beside = lambda r=None: {'number': sum(q.character in game.g.script.townsfolk for q in game.g.neighbours(p))}
        inform(game, p, 'Amnesiac', [beside()], [{'number': x} for x in range(3)], beside)


class EvilVotes(Hidden):
    name, text = 'Amnesiac/votes', 'Each night*, you learn how many evil players voted yes at least once today.'

    def inform(self, game, p, n):
        if n > 1:
            voters = {e['data']['voter'] for e in game.events if e['kind'] == 'vote' and e['day'] == n - 1 and e['data']['yes']}
            k = sum(game.g[x].evil for x in voters)
            most = max(1, min(len(voters), 4))
            inform(game, p, 'Amnesiac', [{'number': k}], [{'number': x} for x in range(max(k, most) + 1)],
                   lambda r: {'number': sum(game.g[x].evil for x in voters)}, true=lambda r: {'number': k})


class Guarded(Hidden):
    name = 'Amnesiac/guard'
    text = 'Each night*, choose a player (not yourself): they are safe from the Demon tonight, and you learn if the Demon chose them.'

    def question(self, game, p, n):
        if n > 1:
            return Ask(self.wakes + 'a player, not yourself.', options=game.others(p))

    async def act(self, game, p, targets, character, n):
        if game.g.works(p, self.name):
            game.g.add_effect('safe', targets[0], p, game.g.tick + 1)

    def saves(self, game, p, victim, cause, spend):
        return cause == 'demon' and game.g.protected_by(victim, p)

    def inform(self, game, p, n):
        targets = game.chosen.get(p.name)
        if targets:
            hit = any(e['kind'] == 'night_choice' and e['day'] == n and targets[0] in e['data']['targets'] and
                      game.g.is_demon(game.g[e['data']['player']]) for e in game.events)
            yes_no(game, p, 'Amnesiac', hit, targets)


class Amnesiac(Role):
    """Their guess, once a day, is graded cold, warm, hot or bingo, as at a real table."""
    name = 'Amnesiac'

    def setup(self, game, p):
        self.begin(game, p)

    def lent(self, game):
        return game.decide(Choice('Amnesiac', [{'character': c} for c in AMNESIAC], lambda r: {'character': r.choice(AMNESIAC)}))['character']

    def begin(self, game, p):
        if p.gained or p.acts:  # (someone who has been given a particular one)
            return
        p.acts = self.lent(game)
        if p.base == 'Amnesiac':
            p.gained = p.acts
        game.note(f'{p.name} (Amnesiac) has the ability: {ROLES[p.acts].text}')

    async def confide(self, game, speaker, act):
        text = game.clip(act.get('ask_storyteller'), 60)
        if not text or not speaker.alive or ROLES[speaker.acting].slot != 'Amnesiac' or speaker.memory.get('guessed') in (game.day, 'bingo'):
            return
        verdict = await game.referee.accuracy(text, ROLES[speaker.acting].text, game) or 'cold'
        speaker.memory['guessed'] = 'bingo' if verdict == 'bingo' else game.day
        game.emit('info', {'text': f'Day {game.day} — {speaker.shown}: you guessed that your ability is "{text}" The Storyteller says: '
                                   + {'cold': 'cold.', 'warm': 'warm.', 'hot': 'hot.', 'bingo': 'BINGO! That is your ability.'}[verdict]},
                  [speaker.name])


# ---- Outsiders ----------------------------------------------------------------------------------------

class Damsel(Role):
    """Minions share one public guess. Anyone may call one out, but only a Minion's can do anything."""
    name = 'Damsel'

    def known_to(self, game, p, reader):
        if kind(reader.character) == 'Minion' and not reader.believes and not game.g.damsel_guessed:
            return ['A Damsel is in play. If a Minion publicly guesses who (`damsel_guess`), evil wins at once, but the Minions '
                    'have only one guess between them.']
        return []

    def begin(self, game, p):
        for q in game.g.players:
            if q is not p and p.ability == 'Damsel' and self.known_to(game, p, q):
                game.emit('notice', {'text': self.known_to(game, p, q)[0]}, [q.name])

    def passive(self, g, p):
        return [('poisoned', p.name)] if p.ability == 'Damsel' and {'Spy', 'Widow'} & g.been else []  # (official rulings)

    async def claim(self, game, speaker, act):
        g, target = game.g, act.get('damsel_guess')
        if target not in game.names or target == speaker.name or speaker.memory.get('damsel'):
            return
        speaker.memory['damsel'] = True
        minion = kind(speaker.character) == 'Minion' and not g.damsel_guessed
        t = g[target]
        right = minion and t.ability == 'Damsel' and t.alive and not g.is_poisoned(t)
        g.damsel_guessed = g.damsel_guessed or minion
        game.emit('damsel_guess', {'speaker': speaker.name, 'target': target, 'right': right})
        if right:
            g.winner = 'good' if t.evil else 'evil'
            g.reason = f'{speaker.name}, a Minion, publicly guessed that {target} was the Damsel.'


class Puzzlemaster(Role):
    name = 'Puzzlemaster'

    def setup(self, game, p):
        self.begin(game, p)

    def begin(self, game, p):
        g = game.g
        if p.ability != 'Puzzlemaster':
            return
        good = [q.name for q in g.players if q is not p and not q.evil]
        townsfolk = [x for x in good if g[x].character in g.script.townsfolk]

        def style(r):
            rest = [x for x in good if x not in townsfolk]
            return {'players': [r.choice(rest if rest and (not townsfolk or r.random() >= POLICY['puzzle_townsfolk']) else townsfolk)]}
        p.memory['drunk'] = game.decide(Choice(f'Puzzlemaster:{p.name}', [{'players': [x]} for x in good], style))['players'][0]
        g.add_effect('drunk', p.memory['drunk'], p, lasting=True)

    async def confide(self, game, speaker, act):
        g, guess = game.g, act.get('puzzle_guess')
        if guess not in game.names or not speaker.alive or speaker.acting != 'Puzzlemaster' or speaker.memory.get('used'):
            return
        speaker.memory['used'] = True
        everyone = [{'players': [q.name]} for q in g.players if q is not speaker]
        demon = [{'players': [q.name]} for q in demons(g)]
        wrong = [v for v in everyone if v not in demon]

        def false(r):
            good = [v for v in wrong if not g[v['players'][0]].evil]
            evil = [v for v in wrong if v not in good]
            return r.choice(good if not evil or r.random() < POLICY['puzzle_frames_good'] else evil)
        right = guess == speaker.memory.get('drunk')
        game.note(f'{speaker.name} (Puzzlemaster) guesses {guess}: {"right" if right else "wrong"}.')
        inform(game, speaker, 'Puzzlemaster', demon if right else wrong, everyone if right else wrong,
               true=None if right else false, false=false, target=guess)

    def tell(self, value, target):
        return (f'you guessed that {target} is the drunk player. The Storyteller answers: the Demon is {value["players"][0]}. '
                '(If your guess was wrong, so is this.)')


# ---- Minions --------------------------------------------------------------------------------------------

class Widow(Role):
    name = 'Widow'

    def first(self, p, n):
        return p.memory.get('new', 1) == n

    async def before(self, game, p, n):
        if self.first(p, n):
            game.emit('info', {'text': f'Night {n} — Widow: you look at the Grimoire.\n' + grimoire_text(game.g)}, [p.name])

    def question(self, game, p, n):
        if self.first(p, n):
            return Ask('Choose a player to poison, for as long as you live. (One good player will learn that a Widow is in play.)')

    async def act(self, game, p, targets, character, n):
        g = game.g
        if not g.works(p, 'Widow'):
            return game.failed(p)
        g.add_effect('poisoned', targets[0], p)
        good = [q.name for q in g.players if not q.evil and q.alive]
        told = game.decide(Choice(f'Widow:{p.name}', [{'players': [x]} for x in good], lambda r: {'players': [r.choice(good)]}))
        game.emit('notice', {'text': f'Night {n}: you learn that a Widow is in play.'}, told['players'])


class Marionette(Role):
    name = 'Marionette'

    def setup(self, game, p):
        p.believes = 'good'
        self.disguise(game, p)

    def disguise(self, game, p):
        """The good character they think they are: a Townsfolk not in play, as the official rules set it up (the number
        of Outsiders is known, so one too many would give it away). Not the Huntsman, who would add a Damsel."""
        options = [c for c in game.g.script.townsfolk if c not in game.g.in_play() and c != 'Huntsman']

        def style(r):
            return {'character': r.choices(options, [POLICY['drunk_info_weight'] if c in INFO_ROLES else 1 for c in options])[0]}
        p.shown = game.decide(Choice('marionette_as', [{'character': c} for c in options], style))['character']

    def begin(self, game, p):
        demon = game.g.demon()
        if p.character == 'Marionette' and demon and demon is not p:
            game.emit('notice', {'text': self.known_to(game, p, demon)[0]}, [demon.name])

    def known_to(self, game, p, reader):
        if not game.g.is_demon(reader):
            return []
        return [f'{p.name} is the Marionette: your Minion, but they believe they are a good character and do not know '
                'you are the Demon. Your other Minions are not told.']


class Boomdandy(Role):
    name = 'Boomdandy'

    def after_execution(self, game, p, executed):
        """Everyone but three players dies, the Demon among the survivors. Who the others are is a fair draw."""
        g = game.g
        if executed is not p or g.is_poisoned(p):
            return
        others = [q.name for q in g.living() if not g.is_demon(q) and q is not p]
        keep = max(0, 3 - sum(g.is_demon(q) for q in g.living()))
        if len(others) > keep:
            left = game.decide(Choice(f'Boomdandy:{p.name}', [{'players': list(c)} for c in combinations(others, keep)],
                                      lambda r: {'players': r.sample(others, keep)}))['players']
            dead = [x for x in others if x not in left]
            for x in dead:
                game.kill(g[x], 'boomdandy')
        else:
            dead = []
        game.emit('boom', {'player': p.name, 'dead': dead, 'left': [q.name for q in g.seeming_alive()]})
        p.memory['boom'] = game.day

    async def aftermath(self, game, p):
        """The countdown: a last word from everybody, then they all point at once."""
        g = game.g
        if p.memory.get('boom') == game.day and not g.winner:
            await game.countdown([q.name for q in g.seeming_alive()])
