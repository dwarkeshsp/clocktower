"""Sects & Violets' cards, and the Storyteller choices behind them (weights in storyteller.POLICY).

Almost everyone here learns something, and almost everything they learn can be false, so all of it goes through
`inform`, which knows the three cases: a working ability gives a true answer, a drunk or poisoned one gives a
false one (usually) and, while a working Vortox is in play, a Townsfolk's is always false.
"""
from __future__ import annotations
import random
from itertools import combinations

from ..characters import card, kind
from ..state import ROLES
from ..storyteller import POLICY, Choice, norm, _key
from . import Ask, Role
from .bmr import names


# ---- information ---------------------------------------------------------------------------------

def vortox(g):
    return any(q.ability == 'Vortox' and g.works(q, 'Vortox') for q in g.players)


def answers(game, p, name, truths, everything, true, false, seen=None):
    """The Storyteller's choice of what p's ability tells them. `truths` are the values a working ability can
    give and `everything` all it could ever say; `true(r)` and `false(r)` pick one the way a person would. `seen(r)`
    reads the ability's answer off the Grimoire, so that a lie can usually be the answer in a false world where evil
    players are who they claim to be (Grimoire.imagined)."""
    g = game.g
    truths, everything = [norm(v) for v in truths], [norm(v) for v in everything]
    keys, legal = {_key(v) for v in truths}, {_key(v) for v in everything}
    wrong = [v for v in everything if _key(v) not in keys]
    always_false = wrong and p.acting in g.script.townsfolk and vortox(g)

    def lie(r):
        if seen and r.random() < POLICY['lie_backs_evil']:
            for _ in range(20):
                with g.imagined(p, r):
                    v = norm(seen(r))
                if _key(v) in legal - keys:
                    return v
                if p.deluded:  # (theirs is one false world all game)
                    break
                g.decoys.pop(p.name, None)
        for _ in range(50):
            v = norm(false(r))
            if _key(v) not in keys:
                return v
        return r.choice(wrong or everything)

    if always_false:
        return Choice(f'{name}:{p.name}', wrong, lie)
    if g.impaired(p):
        return Choice(f'{name}:{p.name}', everything, lambda r: lie(r) if g.misled(p, r) else true(r))
    return Choice(f'{name}:{p.name}', truths, true)


def inform(game, p, name, truths, everything, true=None, false=None, target=None, seen=None):
    """Tell p what their ability learned, and note it if another ability made it wrong (for the Mathematician)."""
    truths, everything = list(truths), list(everything)
    choice = answers(game, p, name, truths, everything, true or (lambda r: r.choice(truths)),
                     false or (lambda r: r.choice(everything)), seen)
    value = game.learn(p, choice, target, value=True)
    if _key(value) not in {_key(v) for v in truths}:
        game.failed(p)
    return value


def yes_no(game, p, name, truth, target=None, possible=True):
    """With `possible` false everyone knows the answer is no, so only a Vortox has the Storyteller say yes."""
    inform(game, p, name, [{'yes': truth}], [{'yes': True}, {'yes': False}] if possible or vortox(game.g) else [{'yes': False}], target=target)


def count(game, p, name, truth, most, target=None, span=0, true=None, seen=None):
    """A number: a false one is a near miss more often than a wild one. With a `span`, a working ability could give
    anything from `truth` to that much more (someone may misregister), and `true(r)` picks."""
    inform(game, p, name, [{'number': truth + k} for k in range(span + 1)], [{'number': x} for x in range(most + 1)],
           true=true if span else None,
           false=lambda r: {'number': max(0, min(most, truth + r.choice((-1, -1, 1, 1, 2))))}, target=target,
           seen=seen and (lambda r: {'number': seen(r)}))


def steps(g, a, b):
    d = abs(a.seat - b.seat)
    return min(d, len(g.players) - d)


def demons(g):
    return [q for q in g.players if q.alive and g.is_demon(q)]


def minions(g):
    return [q for q in g.players if q.character in g.script.minions]


def a_false_good(g, p, q, r):
    """A good character to show wrongly for q: for an evil player often a Demon bluff, for a good one never."""
    if q.evil:
        return q.shown if q.deluded and q.shown != p.shown else g.fake_good(r, avoid=(p.shown,), of=q)
    free = [c for c in g.script.good if c not in (q.character, p.shown) and c not in g.bluffs]
    return r.choice([c for c in free if c not in g.in_play()] or free)


def a_false_evil(g, q, r):
    """An evil character to show wrongly for q: usually one that is in play, so that it could be true."""
    free = [c for c in g.script.evil if c != q.character]
    mine = [p.character for p in g.players if p.evil and p.character in free]
    return r.choice(mine if mine and r.random() < POLICY['false_evil_in_play'] else free)


# ---- changes ---------------------------------------------------------------------------------------

def transform(game, p, character, cause, team=None):
    """p becomes another character, keeping their team unless given a new one, and is told."""
    was = 'evil' if p.thinks_evil else 'good'
    game.become(p, character, cause, team=team or ('evil' if p.evil else 'good'))
    ROLES[character].disguise(game, p)
    team = 'evil' if p.thinks_evil else 'good'
    on = f' You are now on the {team.upper()} team.' if team != was else f' You are still {team}.'
    game.emit('notice', {'text': f'Night {game.day}: you are now a different character: {card(p.shown)}{on}'}, [p.name])
    if not p.believes:
        game.briefed(p)
    game.begin(p)


# ---- Townsfolk --------------------------------------------------------------------------------------

class Clockmaker(Role):
    name = 'Clockmaker'

    def inform(self, game, p, n):
        g = game.g
        # the Spy may not register as a Minion, and the Recluse may register as one
        real = [q for q in minions(g) if q.ability != 'Spy' or g.is_poisoned(q)]
        maybe = [q for q in g.players if q not in real and 'Minion' in {kind(c) for c in g.registers_as(q)}]
        nearest = lambda ms: {min(steps(g, d, m) for m in ms if m is not d) for d in demons(g) if ms}
        truths = set().union(*(nearest(real + list(some)) for k in range(len(maybe) + 1) for some in combinations(maybe, k)))
        most = len(g.players) // 2

        def true(r):
            seen = nearest(real + [q for q in maybe if kind(g.sample_character(q, r)) == 'Minion'])
            return {'number': r.choice(sorted(seen or truths))}
        if truths:
            inform(game, p, 'Clockmaker', [{'number': x} for x in sorted(truths)], [{'number': x} for x in range(1, most + 1)],
                   true=true if maybe else None, false=lambda r: {'number': max(1, min(most, min(truths) + r.choice((-1, 1, 1, 2))))},
                   seen=lambda r: {'number': min(nearest(minions(g)), default=0)})

    def tell(self, value, target):
        k = value['number']
        return f'it is {k} step{"" if k == 1 else "s"} from the Demon to its nearest Minion.'


class Dreamer(Role):
    name = 'Dreamer'

    def question(self, game, p, n):
        return Ask('Choose a player (not yourself): you learn one good and one evil character, and one of the two is '
                   'theirs.', options=game.others(p))

    def inform(self, game, p, n):
        if not game.chosen.get(p.name):
            return
        g, t = game.g, game.g[game.chosen[p.name][0]]
        good, evil = g.script.good, g.script.evil
        mine = t.character in good
        seen = g.registers_as(t)
        truths = [{'characters': [c, e]} for c in good for e in evil if c in seen or e in seen]

        def true(r):
            as_ = g.sample_character(t, r)
            if as_ != t.character:  # the Spy as a good character, or the Recluse as an evil one
                return {'characters': [as_, a_false_evil(g, t, r)] if as_ in good else [a_false_good(g, p, t, r), as_]}
            if mine:
                return {'characters': [t.character, a_false_evil(g, t, r)]}
            return {'characters': [a_false_good(g, p, t, r), t.character]}

        def false(r):
            return {'characters': [a_false_good(g, p, t, r), a_false_evil(g, t, r)]}
        inform(game, p, 'Dreamer', truths, [{'characters': [c, e]} for c in good for e in evil], true, false, t.name)

    def tell(self, value, target):
        good, evil = value['characters']
        return f'{target} is either the {good} or the {evil}.'


class SnakeCharmer(Role):
    name = 'Snake Charmer'

    def question(self, game, p, n):
        return Ask('Choose a living player: if they are the Demon, you swap characters and teams with them, and they are '
                   'then poisoned.', options=[q.name for q in game.g.seeming_alive()])

    async def act(self, game, p, targets, character, n):
        g, t = game.g, game.g[targets[0]]
        if not g.is_demon(t) or not t.alive or t is p:
            return
        if not g.works(p, 'Snake Charmer'):
            return game.failed(p)
        demon, was, mine, theirs = t.character, p.character, 'evil' if p.evil else 'good', 'evil' if t.evil else 'good'
        transform(game, p, demon, 'snake charmer', team=theirs)
        transform(game, t, was, 'snake charmer', team=mine)
        g.add_effect('poisoned', t.name)  # for good, whatever becomes of anyone


class Mathematician(Role):
    name = 'Mathematician'

    def inform(self, game, p, n):
        count(game, p, 'Mathematician', len(game.abnormal - {p.name}), max(3, len(game.abnormal)),
              seen=lambda r: 0)  # (in the false world nobody's ability has gone wrong)

    def tell(self, value, target):
        k = value['number']
        return (f'{k} player{"" if k == 1 else "s"}\' abilities have worked abnormally since dawn because of another '
                "character's ability.").replace("player' abilities have", "player's ability has")


def happened(game, kind_):
    """Whether anyone voted yes, or nominated, on the day just gone."""
    return any(e['kind'] == kind_ and e['day'] == game.day - 1 and e['phase'] != 'night' and e['data'].get('yes', True) for e in game.events)


class Flowergirl(Role):
    name = 'Flowergirl'

    def inform(self, game, p, n):
        yes_no(game, p, 'Flowergirl', game.today.get('demon_voted', False), possible=happened(game, 'vote'))

    def tell(self, value, target):
        return f'a Demon {"voted" if value["yes"] else "did not vote"} today.'


class TownCrier(Role):
    name = 'Town Crier'

    def inform(self, game, p, n):
        yes_no(game, p, 'Town Crier', game.today.get('minion_nominated', False), possible=happened(game, 'nomination'))

    def tell(self, value, target):
        return f'a Minion {"nominated" if value["yes"] else "did not nominate"} today.'


class Oracle(Role):
    name = 'Oracle'

    def inform(self, game, p, n):
        dead = [q for q in game.g.players if not q.alive]
        if dead:
            unsure = [q for q in dead if len(game.g.registers_evil(q)) > 1]
            least = sum(q.evil for q in dead if q not in unsure)
            count(game, p, 'Oracle', least, len(dead), span=len(unsure),
                  true=lambda r: {'number': sum(q.name in game.g.sample_evil(r) for q in dead)},
                  seen=lambda r: sum(q.evil for q in dead))

    def tell(self, value, target):
        k = value['number']
        return f'{k} of the dead players {"is" if k == 1 else "are"} evil.'


def statements(game, p, r):
    """Things the Storyteller might say to a Savant: about as strong as what other Townsfolk learn, never naming
    the Demon outright. Each is a template that draws an instance and gives a function saying whether it is true, which
    can also be asked of a false world (Grimoire.imagined)."""
    g = game.g
    others = [q for q in g.players if q is not p]
    living = [q for q in others if q.alive]
    now = lambda: demons(g) or [q for q in g.players if g.is_demon(q)]
    demon = now()
    pick = lambda k, pool=others: r.sample(pool, k)

    def same_team():
        a, b = pick(2)
        return f'{a.name} and {b.name} are on the same team.', lambda: a.evil == b.evil

    def one_of_three():
        trio = pick(3)
        return f'Exactly one of {names(q.name for q in trio)} is evil.', lambda: sum(q.evil for q in trio) == 1

    def demon_among():
        if len(living) < 5:  # (half of so few would all but name them)
            return same_team()
        some = pick(max(3, len(living) // 2), living)
        return f'The Demon is one of {names(sorted(q.name for q in some))}.', lambda: any(q in some for q in now())

    def in_play():
        c = r.choice([c for c in g.script.good + g.script.minions if c != p.shown])
        return f'The {c} is in play.', lambda: any(q.character == c for q in g.players)

    def beside():
        return 'The Demon and a Minion are sitting next to each other.', lambda: any(
            steps(g, d, m) == 1 for d in now() for m in minions(g) if m is not d)

    def which_demon():
        a, b = r.sample(g.script.demons, 2)
        return f'The Demon is the {a} or the {b}.', lambda: any(d.character in (a, b) for d in now())

    def closer():
        if not demon:  # (turned into something else, with the Evil Twin keeping the game going)
            return same_team()
        a, b = pick(2)
        near = lambda x: min(steps(g, x, d) for d in now())
        return f'{a.name} is sitting closer to the Demon than {b.name} is.', lambda: near(a) < near(b)

    def outsider():
        a, b, c = pick(3)
        return (f'At least one of {names(q.name for q in (a, b, c))} is an Outsider.',
                lambda: any(q.character in g.script.outsiders for q in (a, b, c)))

    def evil_side():
        a, b = pick(2)
        if (b.seat - a.seat) % len(g.players) > len(g.players) // 2:  # (all the way round would be true of any table)
            a, b = b, a
        between = [q for q in g.players if (q.seat - a.seat) % len(g.players) < (b.seat - a.seat) % len(g.players) and q is not a]
        return (f'Going clockwise from {a.name} to {b.name}, there is at least one evil player between them.', lambda: any(q.evil for q in between)) if between else same_team()

    def changed():
        if game.day < 2:  # (after one night, almost surely not)
            return one_of_three()
        return "Someone's character has changed since the game began.", lambda: any(c['character'] for c in game.changes)

    def evil_dead():
        dead = [q for q in g.players if not q.alive]
        return ('At least one dead player is evil.', lambda: any(q.evil for q in dead)) if dead else one_of_three()

    return [same_team, one_of_three, demon_among, in_play, beside, which_demon, closer, outsider, evil_side, changed, evil_dead]


class Savant(Role):
    """The visit to the Storyteller is made for them each morning."""
    name = 'Savant'

    def morning(self, game, p, n):
        r = random.Random(f'{game.seed}-savant-{n}-{p.name}')
        pools, backing = {True: {}, False: {}}, set()  # truth -> template -> statement, and the lies that back up evil's story
        said = p.memory.setdefault('said', [])
        for template in statements(game, p, r):
            for _ in range(20):
                text, truth = template()
                if text in said:
                    continue
                real = bool(truth())
                with game.g.imagined(p, r):
                    backs = not real and truth()
                if backs and pools[False].get(template.__name__) not in backing:
                    backing.add(text)
                    pools[False][template.__name__] = text
                pools[real].setdefault(template.__name__, text)
        def pairs(x, y):
            return [{'statements': [s, t]} for a, s in pools[x].items() for b, t in pools[y].items() if a != b]
        mixed = pairs(True, False) + pairs(False, True)
        def chosen(r, options):
            lies = lambda v: sum(s in backing for s in v['statements'])
            best = max(map(lies, options))
            return r.choice([v for v in options if lies(v) == best] if r.random() < POLICY['lie_backs_evil'] else options)
        value = inform(game, p, 'Savant', mixed, mixed + pairs(False, False) + ([] if vortox(game.g) else pairs(True, True)),
                       true=lambda r: chosen(r, mixed), false=lambda r: chosen(r, pairs(False, False)))
        said += value['statements']

    def tell(self, value, target):
        a, b = value['statements']
        return f'the Storyteller tells you two things, one true and one false. (1) {a} (2) {b}'


class Seamstress(Role):
    name = 'Seamstress'

    def question(self, game, p, n):
        if not p.memory.get('used'):
            return Ask('Once per game you may choose two players (not yourself): you learn whether they are on the same team. '
                       'Leave `targets` empty to wait.', 2, game.others(p), optional=True)

    async def act(self, game, p, targets, character, n):
        p.memory['used'] = bool(targets)

    def inform(self, game, p, n):
        if game.chosen.get(p.name):
            a, b = (game.g[x] for x in game.chosen[p.name])
            yes_no(game, p, 'Seamstress', a.evil == b.evil, [a.name, b.name])

    def tell(self, value, target):
        return f'{target[0]} and {target[1]} are {"on the same team" if value["yes"] else "not on the same team"}.'


class Philosopher(Role):
    """From then on the ability is theirs (Player.gained), and whoever has that character is drunk."""
    name = 'Philosopher'

    def question(self, game, p, n):
        return Ask('Once per game you may choose a good character and gain their ability from tonight; if that character is in '
                   'play, that player becomes drunk. Put it in `character`, or leave that null to wait.', 0, [], True,
                   [c for c in game.g.script.good if c != 'Philosopher'])

    async def act(self, game, p, targets, character, n):
        if not character:
            return
        works = game.g.works(p, 'Philosopher')
        if not works:
            game.failed(p)
        game.note(f'{p.name} (Philosopher) chooses the ability of the {character}' + ('.' if works else ', but gains nothing.'))
        if p.acts:  # (a Cannibal who ate the Philosopher)
            game.lend(p, character if works else None, character)
            for q in game.g.players:
                if works and q is not p and q.character == character:
                    game.g.add_effect('drunk', q.name, p)
            return
        p.own = character if works else None
        p.shown = character
        p.memory = {'new': n}
        game.chosen.pop(p.name, None)
        if works or character == 'Amnesiac':
            game.begin(p)

    def passive(self, g, p):
        return [('drunk', q.name) for q in g.players if p.own and q is not p and q.character == p.own]


class Artist(Role):
    """Anyone's question reaches the Storyteller; only the Artist's is answered."""
    name = 'Artist'

    async def confide(self, game, speaker, act):
        text = game.clip(act.get('ask_storyteller'), 60)
        if not text or not speaker.alive or speaker.acting != 'Artist' or speaker.memory.get('used'):
            return
        truth = await game.referee.answer(text, game)
        if truth is None:
            game.emit('info', {'text': f'Day {game.day} — Artist: you asked "{text}" The Storyteller says: I don\'t know. '
                                       '(Your question was not one they could answer, so you may ask another.)'}, [speaker.name])
        else:
            speaker.memory['used'] = True
            inform(game, speaker, 'Artist', [{'yes': truth}], [{'yes': True}, {'yes': False}], target=text)

    def tell(self, value, target):
        return f'you asked "{target}" The Storyteller says: {"YES" if value["yes"] else "NO"}.'


class Juggler(Role):
    """Anyone may juggle in public, once; only the Juggler's first day counts."""
    name = 'Juggler'

    async def claim(self, game, speaker, act):
        g, guesses = game.g, {}
        for x in act.get('juggle') or []:
            if isinstance(x, dict) and x.get('player') in game.names and x.get('character') in g.script.all:
                guesses.setdefault(x['player'], x['character'])
        guesses = dict(list(guesses.items())[:5])
        if not guesses or not speaker.alive or speaker.memory.get('juggled'):
            return
        speaker.memory['juggled'] = (game.day, sum(g[x].character == c for x, c in guesses.items()), len(guesses))
        speaker.memory['guesses'] = {x: (c, g[x].character == c) for x, c in guesses.items()}
        game.emit('juggle', {'speaker': speaker.name, 'guesses': guesses})

    def inform(self, game, p, n):
        day, right, of = p.memory.get('juggled') or (None, 0, 0)
        if day == n - 1 and day == p.memory.get('new', 1):
            g = game.g
            count(game, p, 'Juggler', right, of, of, seen=lambda r: sum(
                (not g[x].evil and ok) or c == g[x].character for x, (c, ok) in p.memory['guesses'].items()))

    def tell(self, value, target):
        return f'you got {value["number"]} of your {target} guess{"" if target == 1 else "es"} right.'


class Sage(Role):
    name = 'Sage'

    def on_death(self, game, p, victim, cause, before):
        if victim is p and cause == 'demon':
            p.memory['killer'] = game.g.demon().name if game.g.demon() else None

    async def after_night(self, game, p, n):
        g, killer = game.g, p.memory.get('killer')
        if not killer:
            return
        others = [x for x in game.names if x != p.name]
        everything = [{'players': list(c)} for c in combinations(others, 2)]

        def pair(r, first):
            both = [first, r.choice([x for x in others if x != first and not g[x].evil])]
            r.shuffle(both)
            return {'players': both}
        inform(game, p, 'Sage', [v for v in everything if killer in v['players']], everything,
               lambda r: pair(r, killer), lambda r: pair(r, r.choice([x for x in others if x != killer])))

    def tell(self, value, target):
        return f'the Demon killed you, and it is either {value["players"][0]} or {value["players"][1]}.'


# ---- Outsiders ----------------------------------------------------------------------------------------

class Mutant(Role):
    name = 'Mutant'

    def mad(self, game, p):
        if game.g.works(p, 'Mutant'):
            return 'an Outsider', False


class Sweetheart(Role):
    name = 'Sweetheart'

    def on_death(self, game, p, victim, cause, before):
        g = game.g
        if victim is not p or g.is_poisoned(p):
            return
        pool = [q.name for q in g.players if q is not p]
        likely = [q.name for q in g.living() if q.character in g.script.townsfolk] or pool

        def style(r):
            return {'players': [r.choice(likely if r.random() < POLICY['sweetheart_townsfolk'] else pool)]}
        g.add_effect('drunk', game.decide(Choice(f'Sweetheart:{p.name}', [{'players': [x]} for x in pool], style))['players'][0])


class Barber(Role):
    name = 'Barber'

    def on_death(self, game, p, victim, cause, before):
        if victim is p and not game.g.is_poisoned(p):
            p.memory['cut'] = game.day + (game.phase != 'night')  # the night the Demon may swap

    async def stir(self, game, p, n):
        g, demon = game.g, game.g.demon()
        if p.memory.pop('cut', None) != n or not demon:
            return
        options = [q.name for q in g.players if q is demon or not g.is_demon(q)]
        chosen = await game.ask_targets(demon, 'night', f'Night {n} — the Barber has died: you may choose two players (yourself '
                                        'included) to swap characters. Teams stay the same, and both are told their new '
                                        'character. Put your choice in `targets`, or leave it empty to change nothing.', 2, options,
                                        optional=True)
        game.emit('night_choice', {'player': demon.name, 'role': 'Barber', 'targets': chosen}, 'audit')
        if chosen:
            a, b = (g[x] for x in chosen)
            ca, cb = a.character, b.character
            transform(game, a, cb, 'barber')
            transform(game, b, ca, 'barber')


class Klutz(Role):
    name = 'Klutz'
    must_choose = True
    last_words = ('If you are the Klutz you must now publicly choose one living player (and if you want the town to think so, '
                  'you may): put their name in `targets`. Otherwise leave `targets` empty. Nothing else you write now is heard.')

    def on_last_words(self, game, p, target):
        g = game.g
        if not p.alive and not g.is_poisoned(p) and target.evil:
            g.winner = 'good' if p.evil else 'evil'
            g.reason = f'{p.name} was the Klutz, and chose {target.name}, who is evil.'


# ---- Minions --------------------------------------------------------------------------------------------

class EvilTwin(Role):
    name = 'Evil Twin'

    def pick(self, game, p):
        g = game.g
        pool = [q for q in g.players if q.evil != p.evil]
        likely = [q for q in pool if q.alive] or pool  # (a dead twin would do nothing)
        townsfolk = [q.name for q in likely if q.character in g.script.townsfolk]

        def style(r):
            return {'players': [r.choice(townsfolk if townsfolk and r.random() < POLICY['twin_townsfolk'] else [q.name for q in likely])]}
        p.memory['twin'] = game.decide(Choice(f'Evil Twin:{p.name}', [{'players': [q.name]} for q in pool], style))['players'][0]

    def setup(self, game, p):
        self.pick(game, p)

    def lines(self, game, p, reader):
        twin = game.g[p.memory['twin']]
        rule = 'If the good one of you is executed, evil wins, and good cannot win while you are both alive.'
        if reader is p:
            return f'Your twin is {twin.name}, the {twin.character}, who knows that you are the Evil Twin. {rule}'
        if reader is twin:
            return f'{p.name} is the Evil Twin, and you are their twin (they know you are the {twin.character}). {rule}'

    def intro(self, game, p, reader):
        line = self.lines(game, p, reader)
        return [line] if line else None

    def begin(self, game, p):
        self.pick(game, p)
        for q in (p, game.g[p.memory['twin']]):
            game.emit('notice', {'text': f'Night {game.day}: {self.lines(game, p, q)}'}, [q.name])

    def nightfall(self, game, p):
        if p.memory.get('twin') and game.g[p.memory['twin']].evil == p.evil:  # they are now on the same team: a new twin
            self.begin(game, p)

    def pair(self, g, p):
        return [p, g[p.memory['twin']]] if p.memory.get('twin') else []

    def on_death(self, game, p, victim, cause, before):
        g = game.g
        if cause == 'execution' and victim in self.pair(g, p) and not victim.evil and not g.winner and (
                g.active(p) or victim is p) and not g.is_poisoned(p):
            g.winner, g.reason = 'evil', f'{victim.name}, the good twin, was executed.'

    def holds_victory(self, g, p, winner):
        pair = self.pair(g, p)
        return winner == 'good' and bool(pair) and g.works(p, 'Evil Twin') and all(q.alive for q in pair) and pair[0].evil != pair[1].evil


class Witch(Role):
    name = 'Witch'

    def question(self, game, p, n):
        if game.g.alive_count() > 3:
            return Ask('Choose a player to curse: if they nominate tomorrow, they die.')

    async def act(self, game, p, targets, character, n):
        p.memory['curse'] = (n, targets[0])

    def on_nomination(self, game, p, nominator, nominee):
        g = game.g
        if p.memory.get('curse') == (game.day, nominator.name) and nominator.alive and g.alive_count() > 3 and g.active(p):
            if not g.works(p, 'Witch'):
                game.failed(p)
                return False
            game.emit('struck', {'player': nominator.name})
            game.kill(nominator, 'witch')
            g.check_victory()
        return False


class Cerenovus(Role):
    name = 'Cerenovus'

    def question(self, game, p, n):
        return Ask('Choose a player, and a good character (put it in `character`): tomorrow they must try to convince the town '
                   'that they are that character, or they might be executed.', characters=game.g.script.good)

    async def act(self, game, p, targets, character, n):
        g = game.g
        if not g.works(p, 'Cerenovus'):
            return game.failed(p)
        g.add_effect('mad', targets[0], p, g.dusk(), character)
        game.emit('notice', {'text': f'Night {n}: the Cerenovus has chosen you. Until tomorrow night you are "mad" that you are the '
                                     f'{character}: sincerely try to convince the town that you are the {character}, or the '
                                     'Storyteller might execute you. They hear everything said in town, and sometimes overhear a '
                                     'whisper.'}, [targets[0]])


class PitHag(Role):
    name = 'Pit-Hag'

    def question(self, game, p, n):
        if n > 1:
            return Ask('Choose a player, and a character for them to become (put it in `character`). Nothing happens if that '
                       'character is already in play. Their team does not change. If you make a Demon, the Storyteller decides '
                       'who dies tonight.', characters=game.g.script.all)

    async def act(self, game, p, targets, character, n):
        g, t = game.g, game.g[targets[0]]
        if any(q.character == character for q in g.players):
            return
        if not g.works(p, 'Pit-Hag'):
            return game.failed(p)
        was_demon = g.is_demon(t)
        transform(game, t, character, 'pit-hag')
        if character in g.script.demons:
            game.arbitrary = (n, t.name, was_demon)

    async def stir(self, game, p, n):
        """A Demon was made tonight, so the Storyteller decides who dies (no Demon's attack counts), and never
        ends the game with it. A new evil Demon usually takes over from the old one; a Demon who only changed kind
        usually kills no one, which is a clue."""
        g = game.g
        if not game.arbitrary or game.arbitrary[0] != n:
            return
        _, new, was_demon = game.arbitrary
        game.arbitrary = None
        old = [q.name for q in demons(g) if q.name != new]
        room = max(0, g.alive_count() - 3)
        others = [q.name for q in g.living() if not g.is_demon(q)]
        values = [{'players': list(c)} for k in range(3) for c in combinations(old + others, k) if k <= room]

        def style(r):
            if was_demon:
                deaths = [r.choice(others)] if r.random() >= POLICY['new_kind_quiet'] else []
            else:
                deaths = [r.choice(old)] if old and r.random() < POLICY['old_demon_dies' if g[new].evil else 'old_demon_dies_good'] else []
                deaths += [r.choice(others)] if r.random() < 0.5 or not deaths else []
            return {'players': deaths[:room]}
        for x in game.decide(Choice(f'Pit-Hag:{p.name}', values, style))['players']:
            if g[x].alive:
                game.kill(g[x], 'pit-hag')


# ---- Demons -----------------------------------------------------------------------------------------------

class Killer(Role):
    """A Demon who chooses one player each night but the first."""
    ask = 'Choose a player: they die.'

    def question(self, game, p, n):
        if n > 1:
            return Ask(self.ask)

    async def act(self, game, p, targets, character, n):
        t = game.g[targets[0]]
        if game.arbitrary and game.arbitrary[0] == n:
            return
        if not game.g.works(p, self.name):
            return game.failed(p) if t.alive and p.ability == self.name else None
        if t.alive:
            self.kill(game, p, t)

    def kill(self, game, p, t):
        game.attack(p, t)


class FangGu(Killer):
    name = 'Fang Gu'
    ask = ('Choose a player: they die. (The first time this is an Outsider, they become the Fang Gu instead, on the evil team, and '
           'you die.)')

    def kill(self, game, p, t):
        if t.character in game.g.script.outsiders and not any(c['cause'] == 'fang gu' for c in game.changes):
            transform(game, t, 'Fang Gu', 'fang gu', team='evil')
            game.kill(p, 'fang gu')
        else:
            game.attack(p, t)


class Vigormortis(Killer):
    name = 'Vigormortis'
    ask = ('Choose a player: they die. (A Minion you kill keeps their ability, and one of their Townsfolk neighbours is poisoned.)')

    def kill(self, game, p, t):
        g = game.g
        minion = t.character in g.script.minions
        if game.attack(p, t) and minion:
            g.add_effect('keeps', t.name, p)
            near = [q.name for q in townsfolk_beside(g, t)]
            if near:
                pick = Choice(f'Vigormortis:{t.name}', [{'players': [x]} for x in near], lambda r: {'players': [r.choice(near)]})
                g.add_effect('poisoned', game.decide(pick)['players'][0], p)


class NoDashii(Killer):
    name = 'No Dashii'

    def passive(self, g, p):
        return [('poisoned', q.name) for q in townsfolk_beside(g, p)]


class Vortox(Killer):
    name = 'Vortox'

    def day_end(self, game, p):
        if not game.executed_today and game.g.works(p, 'Vortox') and not game.g.winner:
            game.g.winner, game.g.reason = 'evil', 'Nobody was executed today, and the Demon is the Vortox.'


def townsfolk_beside(g, p):
    """The nearest Townsfolk on each side of p, dead or alive."""
    n, out = len(g.players), []
    for step in (-1, 1):
        for k in range(1, n):
            q = g.players[(p.seat + step * k) % n]
            if q.character in g.script.townsfolk:
                out += [q] if q not in out else []
                break
    return out


