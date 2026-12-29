"""The table: setup, nights, beats, nominations and votes.

A day has private time, rounds of conversations that nobody else hears of (`talk`), then the town square, one open
conversation that everyone hears (`floor`). Then nominations: each round, living players who have not nominated may; one
nomination is taken, the nominee defends, the floor is open for a while, votes go clockwise one at a time with a running
tally, and the floor is open again for a moment.
"""
from __future__ import annotations
import asyncio
import json
import pickle
import math
import random
import re
import time
from collections import Counter
from dataclasses import replace
from pathlib import Path

from .agents import Request, ScriptedStoryteller
from .characters import SCRIPTS, card
from .llm import BudgetExceeded, SeatFailed


class Halted(RuntimeError):
    """An operator asked this one game to stop (a STOP file in its folder); it resumes from its checkpoint."""
from . import probe
from .prompts import dawn_narration, private_rounds, public_time
from .referee import PatternReferee
from .render import render
from .roles.tb import bluffs_choice
from .state import ROLES, Grimoire, random_setup, seat_marionette, setup_error
from .storyteller import POLICY, _key, norm, yes_choice
ALL_NAMES = ['Alex', 'Blair', 'Casey', 'Drew', 'Ellis', 'Frankie', 'Gray', 'Harper', 'Indigo', 'Jules', 'Kit',
             'Logan', 'Morgan', 'Noel', 'Oakley']
NAMES = ALL_NAMES[:9]  # the default nine-player table
WHISPERS = 1  # per private-time turn (v14; v7-v13 had 2): one conversation at a time
WORDS = {'beat': 150, 'whisper': 150, 'nominate': 150, 'defense': 200, 'comment': 150, 'vote': 60}


# Every seat's text reaches the others in one typography, so a model's style (curly quotes, dash and
# hyphen variants, bullets, arrows, emoji, markdown) can't mark which team a seat is on when the two
# teams are different models.
TYPOGRAPHY = str.maketrans({'\u2018': "'", '\u2019': "'", '\u201c': '"', '\u201d': '"', '\u2014': ' - ',
                            '\u2013': ' - ', '\u2026': '...', '\u2010': '-', '\u2011': '-', '\u2012': '-',
                            '\u2212': '-', '\u00a0': ' ', '\u202f': ' ', '\u2022': '-', '\u00b7': '-', '\u25e6': '-',
                            '\u2023': '-', '\u2192': '->', '\u2190': '<-', '\u21d2': '=>', '\u2194': '<->',
                            '*': None, '`': None, '#': None})
EMOJI = re.compile('[\U0001F000-\U0001FAFF\u2600-\u27BF\uFE0F\u200D]')


def plain(text):
    return ' '.join(EMOJI.sub('', (text or '').translate(TYPOGRAPHY)).split())


def clip(text, words):
    text = plain(text)
    w = text.split(' ')
    return text if len(w) <= words else ' '.join(w[:words]) + '...'  # the same for every model


def fmt(value):
    return {k: v for k, v in norm(value).items() if v not in (None, [])}


class Game:
    def __init__(self, seats, storyteller=None, *, names=NAMES, seed=None, private_beats=4, public_beats=1, max_days=10,
                 waves=5, characters=None, minion=None, out=None, seat_factory=None, probes=False, script='tb', demon=None, show_meetings=False,
                 referee=None):
        """`seats` maps names to seats; alternatively `seat_factory(name, team)` creates them once the
        characters are dealt (so, for example, the evil team can use a different model). `probes` asks
        seats that support it for their beliefs at dawn of day 1 and before each day's nominations,
        outside the game (probe.py). Day 1 has
        `private_beats` rounds of private conversations, and later days fewer (prompts.private_rounds), then
        a town square of `public_beats` remarks per player, and fewer on later days (prompts.public_time). `minion` forces the Minion
        character of a random setup (batches rotate it so every Minion is covered), `demon` its Demon.
        `script` is a key of characters.SCRIPTS. The Storyteller defaults to the scripted one
        (storyteller.POLICY).
        `referee` judges free text where a rule turns on it (referee.py)."""
        self.seats, self.names, self.seat_factory = seats, list(names), seat_factory
        self.meta = {}
        self.seed = seed if seed is not None else random.randrange(2 ** 32)
        self.rng = random.Random(self.seed)
        self.st = storyteller or ScriptedStoryteller(random.Random(self.seed ^ 0x5eed))
        self.referee = referee or PatternReferee()
        self.private_beats, self.public_beats, self.minion = private_beats, public_beats, minion
        self.show_meetings = show_meetings  # everyone sees who is talking to whom, though not the words (a test; off as a rule)
        self.max_days, self.waves, self.forced = max_days, waves, characters
        self.script, self.demon = SCRIPTS[script], demon
        self.out = Path(out) if out else None
        if self.out:
            self.out.mkdir(parents=True, exist_ok=True)
        self.g: Grimoire | None = None
        self.day, self.phase = 0, 'setup'
        self.events, self.calls, self.errors = [], [], []
        self.buf = {n: [] for n in self.names}
        self.executed_today = False
        self.starting = None
        self.chosen = {}            # player -> who they chose tonight
        self.killed = []            # who has died tonight, in order
        self.died_today = []        # who has died (or seemed to) since dawn
        self.woke = set()           # who woke tonight because of their own ability
        self.talking = []           # conversations still going as a round of private time ends: (had the last word, the others)
        self.today = {}             # what today's information roles need to know about the day's nominations and votes
        self.abnormal = set()       # whose ability has gone wrong since dawn because of another's (the Mathematician)
        self.arbitrary = None       # (night, player, was a Demon before) when the Pit-Hag has made a Demon
        self.sober = True           # the player acting now had a working ability when they chose
        self.changes = []           # every change of character or team, for the record
        self.probes, self.probe_tasks, self.probe_log = probes, [], []

    # ---- logging -----------------------------------------------------------------------
    def _write(self, filename, line):
        if self.out:
            with (self.out / filename).open('a') as f:
                f.write(line + '\n')

    def emit(self, kind, data, to='public'):
        dead = {p.name for p in self.g.players if not p.seems_alive} if self.g else set()
        ev = {'seq': len(self.events), 'time': round(time.time(), 2), 'day': self.day, 'phase': self.phase,
              'kind': kind, 'data': data, 'to': to, 'dead': sorted(dead)}
        self.events.append(ev)
        for n in self.names:
            text = render(ev, n, dead)
            if text is not None:
                self.buf[n].append(text)
        self._write('events.jsonl', json.dumps(ev))
        self._write('transcript.md', render(ev, 'omniscient', dead))

    def record_call(self, record):
        self.calls.append(record)
        self._write('calls.jsonl', json.dumps(record))

    # ---- belief probes (outside the game) ---------------------------------------------------------
    def probe(self, point):
        """Fork a belief question to every seat that supports it. Runs in the background on a snapshot
        (the seat's conversation and its pending events, which stay pending), so play never waits."""
        if not self.probes:
            return
        for p in self.g.players:
            seat = self.seats.get(p.name)
            if not hasattr(seat, 'probe'):
                continue
            pending = '\n'.join(self.buf[p.name]).strip()
            text = (pending + '\n\n' if pending else '') + '>>> ' + probe.prompt(p.thinks_evil)
            meta = {'day': self.day, 'point': point}
            record = {**meta, 'player': p.name, 'character': p.character, 'shown': p.shown,
                      'team': 'evil' if p.evil else 'good', 'alive': p.alive,
                      'truth': {q.name: {'character': q.character, 'evil': q.evil, 'alive': q.alive} for q in self.g.players}}
            self.probe_tasks.append(asyncio.create_task(self._probe(seat, text, meta, record)))

    async def _probe(self, seat, text, meta, record):
        try:
            reply = await seat.probe(text, meta)
        except Exception as e:  # a failed probe never touches the game
            record.update(error=repr(e))
        else:
            say = (reply.action or {}).get('say') or ''
            record.update(raw=say, thinking=reply.thinking, **probe.parse(say, self.names))
        self.probe_log.append(record)
        self._write('probes.jsonl', json.dumps(record))

    # ---- asking seats and the Storyteller ------------------------------------------------------
    async def ask(self, name, request: Request) -> dict:
        if self.out and (self.out / self.STOP).exists():  # an operator halts this one game; it resumes later
            raise Halted(f'{self.STOP} file in {self.out}')
        text = '\n'.join(self.buf[name]).strip()
        self.buf[name] = []
        text = (text + '\n\n' if text else '') + '>>> ' + request.prompt
        try:
            reply = await self.seats[name].act(text, request)
        except BudgetExceeded:
            raise
        except Exception as e:  # after the client's own retries: stop the game, never play on without a seat
            self.errors.append(f'{name}: {e!r}')
            self.emit('text', {'text': f'[error] {name}: {e!r}'}, 'audit')
            raise SeatFailed(f'{name}: {e!r}') from e
        if reply.thinking:
            self.emit('thinking', {'player': name, 'kind': request.kind, 'text': reply.thinking}, 'audit')
        return reply.action or {}

    async def ask_many(self, requests: dict) -> dict:
        names = list(requests)
        results = await asyncio.gather(*(self.ask(n, requests[n]) for n in names))
        return dict(zip(names, results))

    def decide(self, choice):
        """The Storyteller's value for a Choice. Choices with one legal value need no decision."""
        if choice.auto:
            return choice.values[0]
        value = norm(self.st.choose(choice))
        if not choice.legal(value):
            raise ValueError(f'illegal Storyteller value for {choice.id}: {value}')
        self.emit('st_choice', {'id': choice.id, 'value': fmt(value), 'valid': True}, 'audit')
        return value

    # ---- setup -------------------------------------------------------------------------------
    async def setup(self):
        names, seating, script = self.names, ', '.join(self.names), self.script
        if self.forced:
            chars = list(self.forced)  # a forced setup (tests, --characters) keeps its seating order
        else:
            chars = random_setup(self.rng, self.minion, len(names), script, self.demon)
            self.rng.shuffle(chars)
            seat_marionette(self.rng, chars, script)
        err = setup_error(chars, script)
        if err:
            raise ValueError(err)
        self.g = g = Grimoire(names, chars, script=script)
        for step in script.setup:
            if step == 'bluffs':
                g.bluffs = self.decide(bluffs_choice(g))['characters']
                continue
            for p in g.players:
                if step in (p.character, p.shown):
                    ROLES[step].setup(self, p)
        evil = [p.name for p in g.players if p.evil and not p.deluded]
        g.covers = dict(zip(evil, g.bluffs))  # until they claim something, evil players are taken to be the bluffs
        self.starting = {p.name: p.character for p in g.players}
        if self.seat_factory:
            self.seats = {p.name: self.seat_factory(p.name, 'evil' if p.evil else 'good') for p in g.players}
        self.emit('setup', {'seats': [{'name': p.name, 'character': p.character, 'shown': p.shown} for p in g.players],
                            'red_herring': g.red_herring, 'bluffs': g.bluffs,
                            'script': script.key}, 'audit')

        minions = [q.name for q in g.players if q.character in script.minions]
        knowing = [m for m in minions if not g[m].believes]  # (the Marionette is nobody's teammate as far as they know)
        for p in g.players:
            left, right = names[(p.seat - 1) % len(names)], names[(p.seat + 1) % len(names)]
            lines = [f'You are {p.name}. The players, clockwise: {seating} (and back to {names[0]}). '
                     f'You sit between {left} and {right}.',
                     f'Your character: {card(p.shown)}']
            if g.is_demon(p):
                lines.append(self.demon_intro(minions, g.bluffs))
            elif p.name in knowing:
                others = [m for m in knowing if m != p.name]
                lines.append(f'The Demon is {g.demon().name}.'
                             + (f' Your fellow Minion{"" if len(others) == 1 else "s"}: {", ".join(others)} (you do not '
                                'know which Minion characters).' if others else ''))
            for q in g.players:
                lines += ROLES[q.character].intro(self, q, p) or []
            self.emit('intro', {'text': '\n'.join(lines)}, [p.name])

    @staticmethod
    def demon_intro(minions, bluffs):
        return (f'Your Minion{"" if len(minions) == 1 else "s"}: {", ".join(minions)} (you do not know '
                f'which Minion characters). Three good characters not in play, for evil to bluff: '
                f'{", ".join(bluffs)}.')

    # ---- what the cards use --------------------------------------------------------------------
    def others(self, p):
        return [x for x in self.names if x != p.name]

    def incomplete(self, action, request):
        """The question to put again to someone who chose too few players, or one they cannot choose (such as one who
        died earlier tonight), as a Storyteller shakes their head and waits. None if the choice will do."""
        given = list(dict.fromkeys(action.get('targets') or []))
        valid = [x for x in given if x in request.options]
        if not request.n_targets or len(valid) >= request.n_targets or (request.optional and not given):
            return None
        bad = [x for x in given if x not in valid]
        why = f'You cannot choose {" or ".join(bad)}. ' if bad else ''
        return replace(request, prompt=f'{why}Please choose again: {request.n_targets} player{"" if request.n_targets == 1 else "s"}, in `targets`.')

    def targets(self, name, action, request):
        chosen = [x for x in dict.fromkeys(action.get('targets') or []) if x in request.options][:request.n_targets]
        if request.optional and not chosen:
            return chosen
        if len(chosen) < request.n_targets:
            chosen += self.rng.sample([x for x in request.options if x not in chosen], request.n_targets - len(chosen))
            self.emit('notice', {'text': f'(Your choice was incomplete, so the Storyteller chose for you: '
                                         f'{", ".join(chosen)}.)'}, [name])
        return chosen

    async def ask_targets(self, p, kind, prompt, n=1, options=None, optional=False):
        request = Request(kind, prompt, self.day, n_targets=n, options=options or self.names, optional=optional)
        action = await self.ask(p.name, request)
        again = self.incomplete(action, request)
        return self.targets(p.name, await self.ask(p.name, again) if again else action, request)

    clip = staticmethod(clip)

    def learn(self, p, choice, target=None, value=False):
        """The Storyteller decides `choice` and p is told the result, as their (apparent) character's information.
        Returns the words, or with `value` what was decided."""
        self.woke.add(p.name)
        decided = self.decide(choice)
        text = ROLES[p.acting].tell(decided, target)
        if choice.truths is not None and _key(decided) not in choice.truths:
            self.failed(p)
        self.emit('info', {'text': f'{"Night" if self.phase == "night" else "Day"} {self.day} — {p.shown}: {text}'}, [p.name])
        return decided if value else text

    def note(self, text):
        self.emit('st_note', {'text': text}, 'audit')

    def become(self, p, character, cause, team=None):
        """p is now `character` (and on `team`, if that is not simply the character's own)."""
        p.character = p.shown = character
        p.memory = {'new': self.day}
        self.chosen.pop(p.name, None)  # (what they chose tonight as someone else means nothing now)
        p.team = team
        self.emit('becomes', {'player': p.name, 'character': character}, 'audit')
        p.own = p.gained = p.acts = p.believes = None
        self.g.been.add(character)
        self.changed(p, cause)

    def begin(self, p):
        """p has just got a new ability (or thinks so): whatever it does on arrival happens now."""
        for c in dict.fromkeys((p.ability, p.acting)):
            ROLES[c].begin(self, p)

    def briefed(self, p):
        """p has just become a different character: what others' abilities let that character know."""
        lines = [line for q in self.g.players if q is not p for line in ROLES[q.ability].known_to(self, q, p)]
        if lines:
            self.emit('notice', {'text': ' '.join(lines)}, [p.name])

    def lend(self, p, character, acts=None):
        """p has the ability of `character` (None: only seems to have that of `acts`), and is not told."""
        given = ROLES[acts or character].lent(self)
        p.gained, p.acts = given if character == (acts or character) else character, given
        p.memory = {'new': self.day, **{k: p.memory[k] for k in ('lunch',) if k in p.memory}}
        self.chosen.pop(p.name, None)
        self.note(f'{p.name} ({p.shown}) now has the ability of the {p.gained}.' if character else
                  f'{p.name} ({p.shown}) is treated as if they had the ability of the {p.acts}.')
        self.begin(p)

    def guessed(self, t, character, who):
        """Whether naming `character` for t is right (the Spy and Recluse may register as something else)."""
        return character == t.character or (character in self.g.registers_as(t) and self.decide(
            yes_choice(f'{who}:{t.name}', POLICY['guess_misregister']))['yes'])

    def seems_evil(self, t, who):
        """Whether t registers as evil to `who`'s ability."""
        if len(self.g.registers_evil(t)) == 1:
            return t.evil
        return self.decide(yes_choice(f'{who}:{t.name}', POLICY['spy_evil' if t.ability == 'Spy' else 'recluse_evil']))['yes']

    def failed(self, p):
        """p's ability went wrong because of someone else's."""
        self.abnormal.add(p.name)

    def turn(self, p, team, cause):
        """p changes team but not character."""
        p.team = team
        self.emit('turns', {'player': p.name, 'team': team, 'cause': cause}, 'audit')
        self.changed(p, cause)

    def revive(self, p, cause):
        p.alive = True
        self.g.remove_effects(p)
        told = {k: p.memory[k] for k in ('minions', 'bluffs') if k in p.memory}  # (a Lunatic goes on believing it)
        p.memory = {'new': self.day, **told}  # they have their ability again, once-per-game ones too
        self.emit('revived', {'player': p.name, 'cause': cause}, 'audit')

    def changed(self, p, cause):
        self.changes.append({'day': self.day, 'phase': self.phase, 'player': p.name, 'character': p.character,
                             'team': 'evil' if p.evil else 'good', 'cause': cause})

    # ---- death: the only way anyone dies --------------------------------------------------------
    def saved(self, victim, cause, spend=False):
        """The character whose ability stops this death, or None. `spend` uses up what can only be used once."""
        if cause == 'assassin':
            return None
        for q in sorted(self.g.players, key=lambda q: ROLES[q.ability].save_order):
            if ROLES[q.ability].saves(self, q, victim, cause, spend):
                if spend:
                    self.note(f'{victim.name} does not die ({cause}): {q.ability}.')
                return q.ability
        return None

    def strike(self, victim, cause):
        """An ability other than a Demon's attack would kill `victim`. Returns whether it did."""
        return victim.alive and not self.saved(victim, cause, spend=True) and self.kill(victim, cause)

    def would_end(self, victim):
        """The game would end if `victim` died now, so the Storyteller should not be the one to choose it."""
        return self.g.is_demon(victim) or self.g.alive_count() <= 3

    def attack(self, demon, target):
        """A Demon attacks a player, who dies unless something prevents it. Returns whether they did."""
        if not target.alive or self.saved(target, 'demon', spend=True):
            return False
        return self.kill(ROLES[target.ability].redirect(self, target, demon), 'demon')

    def kill(self, p, cause):
        """p dies (every protection has been considered). Returns True if the town will see them dead."""
        g = self.g
        if self.phase != 'night':
            self.died_today.append(p.name)
        if ROLES[p.character].survives(self, p, cause):
            return True
        before, seen = g.alive_count(), p.seems_alive
        g.die(p)
        self.emit('death', {'player': p.name, 'cause': cause}, 'audit')
        if self.phase == 'night':
            self.killed.append(p)
        for q in g.players:
            ROLES[q.ability].on_death(self, q, p, cause, before)
        return seen

    # ---- night -------------------------------------------------------------------------------
    def request(self, p, n):
        """The question p is woken with tonight, or None."""
        ask = ROLES[p.acting].question(self, p, n) if p.memory.get('exorcised') != n else None
        if ask is None or not (ask.n or ask.characters):
            return None
        names = [' Put your choice in `targets`.'] if ask.n else []
        return Request('night', f'Night {n} — {p.shown}: {ask.text}{"".join(names)}', n, n_targets=ask.n,
                       options=self.names if ask.options is None else ask.options, optional=ask.optional,
                       characters=ask.characters)

    async def wake(self, roles, n):
        """One round of the night: ask the living players with these (apparent) characters at once, then resolve
        their choices in the order listed."""
        g = self.g
        requests = {}
        for p in [q for q in g.players if g.active(q)]:
            if self.slot(p) not in roles:
                continue
            await ROLES[p.acting].before(self, p, n)
            req = self.request(p, n)
            if req:
                requests[p.name] = req
                self.woke.add(p.name)
        acts = await self.ask_many(requests)
        again = {name: retry for name, req in requests.items() if (retry := self.incomplete(acts[name], req))}
        acts |= await self.ask_many(again)
        named, picked = {}, {}
        for name, req in requests.items():
            self.chosen[name] = picked[name] = self.targets(name, acts[name], req)
            named[name] = self.character_named(name, acts[name], req)
            self.emit('night_choice', {'player': name, 'role': g[name].shown,
                                       'targets': self.chosen[name] + ([named[name]] if named[name] else [])}, 'audit')
        for role in roles:
            for p in [q for q in g.players if self.slot(q) == role and q.name in requests]:
                if not g.active(p):  # killed earlier in this round, before their turn: they never woke
                    self.chosen.pop(p.name, None)
                    self.woke.discard(p.name)
                    continue
                await self.act(p, role, picked[p.name], named[p.name], n)

    def character_named(self, name, action, request):
        character = action.get('character') if action.get('character') in request.characters else None
        if request.characters and not request.optional and character is None:
            character = self.rng.choice(request.characters)
            self.emit('notice', {'text': f'(You named no character, so the Storyteller chose for you: {character}.)'},
                      [name])
        return character

    @staticmethod
    def slot(p):
        """The character whose place in the night order this player wakes in."""
        return p.character if ROLES[p.character].own_slot else ROLES[p.acting].slot or p.acting

    async def act(self, p, role, targets, character, n):
        role = role if ROLES[role].own_slot else p.acting
        self.sober = self.g.works(p, role)
        if p.ability == role:  # (drunk or not: the Goon turns either way)
            for t in targets:
                ROLES[self.g[t].ability].chosen(self, self.g[t], p)
        await ROLES[role].act(self, p, targets, character, n)

    async def night(self, n):
        g, script, first = self.g, self.script, n == 1
        self.day, self.phase = n, 'night'
        g.tick = 2 * n - 1
        g.effects = [e for e in g.effects if e.end is None or g.tick < e.end]
        self.chosen, self.killed, self.woke = {}, [], set()
        self.emit('header', {'text': f'Night {n}'})
        seemed = {p.name: p.seems_alive for p in g.players}
        if not first:
            await self.hear_claims()
        for p in g.players:
            ROLES[p.acting].nightfall(self, p)
        for roles in script.first if first else script.other:
            if isinstance(roles, str):  # the Storyteller's own step for this character
                for p in [q for q in g.players if roles in (q.ability, q.base, q.shown)]:
                    await ROLES[roles].stir(self, p, n)
            else:
                await self.wake(roles, n)
        for p in list(self.killed):
            await ROLES[p.acting].after_night(self, p, n)
        for p in g.players:  # someone brought back to life or changed tonight learns what they would on a first night
            if g.active(p) and p.memory.get('new') == n and self.slot(p) in script.first_info and self.slot(p) not in script.other_info:
                ROLES[p.acting].inform(self, p, n)
        for role in script.first_info if first else script.other_info:
            for p in g.players:
                if g.active(p) and self.slot(p) == role:
                    ROLES[p.acting].inform(self, p, n)

        deaths = [p.name for p in g.players if seemed[p.name] and not p.seems_alive]
        risen = [p.name for p in g.players if not seemed[p.name] and p.seems_alive]
        self.phase = 'day'
        g.tick = 2 * n
        self.died_today, self.abnormal, self.today = [], set(), {}
        self.emit('header', {'text': f'Day {n}'})
        self.emit('dawn', {'day': n, 'deaths': deaths, **({'risen': risen} if risen else {}),
                           'narration': dawn_narration(self.rng, deaths)})
        if first:
            self.probe('dawn')
        if deaths and not g.check_victory():
            await self.last_words(deaths)
        for p in g.players:
            if g.active(p) and not g.check_victory():
                ROLES[p.acting].morning(self, p, n)

    async def last_words(self, names):
        """Players the town has just learned are dead may publicly claim a power that acts on death. It does
        something only for someone who really has it, so anyone can bluff it."""
        g = self.g
        role = next((c for c in self.script.all if ROLES[c].last_words), None)  # (no script has two)
        options = [p.name for p in g.seeming_alive()]
        names = [x for x in names if not g[x].seems_alive]
        if not role or not names or not options:
            return
        requests = {x: Request('last_words', 'The town has just learned of your death. ' + ROLES[role].last_words, self.day,
                               n_targets=1, options=options, alive=False,
                               optional=not ROLES[g[x].ability].must_choose) for x in names}
        acts = await self.ask_many(requests)
        for x in names:
            chosen = self.targets(x, acts[x], requests[x])
            if chosen and not g.winner:
                self.emit('last_words', {'player': x, 'target': chosen[0], 'role': role})
                ROLES[g[x].ability].on_last_words(self, g[x], g[chosen[0]])

    # ---- day ---------------------------------------------------------------------------------
    def whispers(self, name, action):
        """Up to WHISPERS whispers, each to one or two players. Anything beyond that is dropped, and the
        sender is told (so they don't believe a player heard what they never received)."""
        out, dropped = [], []
        sent = [w for w in (action.get('whispers') or []) if isinstance(w, dict)]
        for i, w in enumerate(sent):
            to = [t for t in dict.fromkeys(w.get('to') or []) if t in self.names and t != name]
            text = clip(w.get('text'), WORDS['whisper'])
            if not (to and text):
                continue
            if i >= WHISPERS:
                limit = 'one whisper a turn' if WHISPERS == 1 else f'at most {WHISPERS} whispers a turn'
                dropped.append(f'your whisper to {", ".join(to)} was not sent ({limit})')
                continue
            if len(to) > 2:
                dropped.append(f'your whisper to {", ".join(to)} went only to {to[0]} and {to[1]} '
                               '(a whisper goes to one or two players)')
            out.append({'to': to[:2], 'text': text})
        if dropped:
            text = '; '.join(dropped)
            self.emit('notice', {'text': f'({text[:1].upper()}{text[1:]}.)'}, [name])
        return out

    async def floor(self, n, kind, head, tail, time, before='', line=(), to=None):
        """An open conversation that everyone hears, one person at a time. Whoever speaks may turn to someone, who goes next
        (`to` is who goes first, if anyone was turned to). Otherwise the floor is offered to whoever has had it least. Passing
        takes no time. After four remarks in a row between the same two, `line` being who spoke last, someone else gets in. It
        ends after `time` remarks, or once nobody has anything to add."""
        g, line = self.g, list(line)
        offered, passed = Counter(line), set()
        while (time > 0 or to) and not g.winner:  # (whoever the last speaker turned to may still answer)
            pair = set(line[-4:]) if len(line) >= 4 and len(set(line[-4:])) == 2 else set()
            caller = line[-1] if line and to and to not in pair and to != line[-1] else None
            if caller:
                x = to
            else:
                free = [x for x in self.names if x not in passed and x not in pair and x not in line[-1:]]
                if not free:
                    return
                least = min(offered[x] for x in free)
                x = self.rng.choice([x for x in free if offered[x] == least])
            if time <= 0 and not caller:
                return
            offered[x] += 1
            left = f'about {time} more remark{"" if time == 1 else "s"} {before}' if time > 0 else f'the last word {before}'
            prompt = f'{head}: {caller + " turned to you, so you speak next" if caller else "the floor is yours"} ({left}). {tail}'
            if not g[x].seems_alive:
                prompt += ' (You are dead, but you can still talk.)'
            act = await self.ask(x, Request(kind, prompt, n, alive=g[x].seems_alive, mode='public'))
            for role in self.script.all:
                await ROLES[role].confide(self, g[x], act)
            say = clip(act.get('say'), WORDS[kind])
            to = self.turned_to(x, act) if say and time > 0 else None
            if say:
                self.emit('say', {'speaker': x, 'text': say, **({'to': to} if to else {})})
                line.append(x)
                passed, time = set(), time - 1
            else:
                passed.add(x)
            await self.claims([x], {x: act})

    def turned_to(self, name, action):
        """Who a speaker turns to, if they name someone."""
        to = action.get('turn_to')
        return to if to in self.names and to != name else None

    async def square(self, n):
        """The town square: the open conversation of the day, before nominations."""
        self.emit('header', {'text': f'Day {n} · town square'})
        await self.floor(n, 'beat', f'Day {n}, town square', 'Say something to the town, or nothing. No whispering now.',
                         public_time(n, len(self.names), self.public_beats), 'before nominations')

    def private_rounds(self, day):
        return private_rounds(day, self.private_beats)

    async def talk(self, n, k):
        """One round of private conversations. A player is in one at a time, as at a real table. Those still talking when the
        last round ended may stay together, which costs them this round too, or walk away (`stay`). Then, in a random order, a
        few at a time, those still free see who else is free and may go up to one or two of them. Two after the same player at
        the same moment: one gets there first, and the other may try again later in the round. Whoever was approached answers,
        and whoever spoke first has the last word."""
        self.emit('header', {'text': f'Day {n} · private time {k}'})
        total = self.private_rounds(n)
        left = total - k
        head = f'Day {n}, private time {k} of {total} ({left} more round{"" if left == 1 else "s"} today after this one)'
        stayed = await self.stay(n, k, head)
        queue, size = list(self.names), math.ceil(len(self.names) / self.waves)
        self.rng.shuffle(queue)
        talks, busy, missed = [], {x for first, answered in stayed for x in first | answered}, set()
        while queue := [x for x in queue if x not in busy]:
            free = [x for x in self.names if x not in busy]
            if len(free) < 2:
                break
            group, queue = queue[:size], queue[size:]
            others = {x: [y for y in free if y != x] for x in group}
            acts = await self.private_turns(n, k, {
                x: f'{head} — you are free. Also free: {", ".join(others[x])}. You may go up to one or two of them '
                   'and whisper to them, or send nothing and wait to be approached.' for x in group}, others, picks=2)
            for x in group:
                if (acts[x].get('say') or '').strip() and not acts[x].get('whispers'):
                    self.emit('notice', {'text': '(Nothing is said aloud in private time: to talk to someone, whisper to them.)'}, [x])
                for w in self.whispers(x, acts[x])[:1]:
                    gone = [t for t in w['to'] if t in busy]
                    if x not in busy and not gone:
                        busy.update((x, *w['to']))
                        talks.append((x, w['to']))
                        self.meeting([x, *w['to']])
                        self.emit('whisper', {'from': x, **w}, [x, *w['to']])
                        continue
                    why = (f'{" and ".join(gone)} {"is" if len(gone) == 1 else "are"} already talking to someone else'
                           if x not in busy else 'Someone came to talk to you first')
                    self.emit('notice', {'text': f'({why}, so your whisper was not sent.)'}, [x])
                    if x not in missed:
                        missed.add(x)
                        queue.append(x)
        partners = {t: [x, *(u for u in to if u != t)] for x, to in talks for t in to}
        spoke = await self.reply(n, k, partners, {t: f'{head} — {who[0]} has come to talk to you{" and " + who[1] if who[1:] else ""}. '
                                                  'Answer, or send nothing to end the conversation.' for t, who in partners.items()})
        going = stayed + [({x}, spoke & set(to)) for x, to in talks if spoke & set(to)]
        more = ' If they want to go on, you can both stay for the next round, instead of talking to others in it.' if left else ''
        last = {x: self.listed((first | answered) - {x}) for first, answered in going for x in self.listed(first)}
        spoke = await self.reply(n, k, last, {
            x: f'{head} — {" and ".join(y for y in last[x] if y in answered)} answered you. You may have the last word this round, or '
               f'send nothing to end the conversation.{more}' for first, answered in going for x in self.listed(first)})
        self.talking = [(first & spoke, answered) for first, answered in going if first & spoke] if left else []

    def listed(self, names):
        """Some of the players, in seating order."""
        return [x for x in self.names if x in names]

    async def stay(self, n, k, head):
        """Conversations still going when the last round ended. Those who didn't have the last word choose first: reply, and
        spend this round on it too, or walk away. If anyone replied, the others choose the same way. Returns the ones that go
        on, as (who replied first, who answered)."""
        talking, self.talking = self.talking if k > 1 else [], []
        choice = ('so you will not talk to anyone else in it. Or send nothing: you walk away, and are free to talk to someone else '
                  'this round.')
        to = {x: self.listed((spoke | heard) - {x}) for spoke, heard in talking for x in self.listed(heard)}
        replied = await self.reply(n, k, to, {
            x: f'{head} — {" and ".join(self.listed(spoke))} had the last word with you. Reply, and you stay and spend this round on this '
               f'conversation too, {choice}' for spoke, heard in talking for x in self.listed(heard)})
        going = [(replied & heard, spoke) for spoke, heard in talking if replied & heard]
        to = {x: self.listed((first | others) - {x}) for first, others in going for x in self.listed(others)}
        answered = await self.reply(n, k, to, {
            x: f'{head} — {" and ".join(self.listed(first))} stayed to go on talking to you. Answer, and you spend this round on this '
               f'conversation too, {choice}' for first, others in going for x in self.listed(others)})
        for first, others in going:
            if not others & answered:
                gone = self.listed(others)
                self.emit('notice', {'text': f'({" and ".join(gone)} walked away, so you are free this round.)'}, self.listed(first))
        going = [(first, others & answered) for first, others in going if others & answered]
        for first, others in going:
            self.meeting(self.listed(first | others), still=True)
        return going

    def meeting(self, players, still=False):
        if self.show_meetings:
            self.emit('meeting', {'players': players, 'still': still})

    async def reply(self, n, k, partners, prompts):
        """Each of these players may speak once more to the others in their conversation, all at the same moment. Returns who did.
        Writing to someone else is walking away."""
        acts, spoke = await self.private_turns(n, k, prompts, partners), set()
        for x, who in partners.items():
            sent = [w for w in acts[x].get('whispers') or [] if isinstance(w, dict) and w.get('text')]
            # a whisper that names only people outside the conversation is not for these ears: it is never delivered to them
            others = [t for w in sent for t in w.get('to') or [] if t in self.names and t != x]
            if others and not set(others) & set(who):
                self.emit('notice', {'text': f'(Your whisper to {" and ".join(dict.fromkeys(others))} was not sent: you were talking to '
                                             f'{" and ".join(who)}, and have now left them.)'}, [x])
                continue
            said = [w['text'] for w in sent] + [acts[x].get('say')]
            for msg in self.whispers(x, {'whispers': [{'to': who, 'text': next((t for t in said if t), '')}]}):
                self.emit('whisper', {'from': x, **msg}, [x, *msg['to']])
                spoke.add(x)
        return spoke

    async def private_turns(self, n, k, prompts, to, picks=0):
        """A private turn for each player in `prompts`. `to`: whom each may talk to, for a person's page: they pick up to
        `picks` of them, or with 0 it goes to all of them (a reply)."""
        acts = await self.ask_many({x: Request('beat', prompt + ('' if self.g[x].seems_alive else ' (You are dead, but you can still whisper.)'),
                                               n, beat=k, alive=self.g[x].seems_alive, mode='private', options=to[x], n_targets=picks)
                                    for x, prompt in prompts.items()})
        for x in prompts:
            for role in self.script.all:
                await ROLES[role].confide(self, self.g[x], acts[x])
        return acts

    async def claims(self, names, acts):
        """Abilities claimed out loud on these public turns, in order. Anyone may claim one."""
        for name in names:
            for role in self.script.all:
                if not self.g.winner:
                    await ROLES[role].claim(self, self.g[name], acts[name])

    async def madness(self):
        """Whether a "mad" player has broken their madness and is executed for it, which ends the day. Asked before
        nominations open, and again at the end of the day if nobody is about to be executed."""
        g = self.g
        for p in g.living():
            told = next((e.detail for e in g.effects if e.kind == 'mad' and e.target == p.name and g._sourced(e)
                         and e.source not in g.impaired_names()), None)
            must = [m for m in ((told, True) if told else None, ROLES[p.ability].mad(self, p)) if m]
            if not must or p.name in self.today.setdefault('judged', []):
                continue
            speech, broke = self.speech(p), False
            for what, claim in must:  # (a Mutant can be mad in both ways at once)
                broke = broke or await self.referee.broke_madness(p, what, claim, speech, self, earlier=self.speech_before(p) if claim else ())
            if broke:
                self.today['judged'].append(p.name)  # one decision a day: caught and spared is spared
                if self.decide(yes_choice(f'madness:{p.name}', POLICY['mad_executed_evil' if p.evil else 'mad_executed']))['yes']:
                    self.execute(p.name, by='storyteller')
                    return True
        return False

    SAID = {'say': 'speaker', 'nomination': 'nominator', 'defense': 'nominee', 'vote': 'voter'}  # who is talking, by kind of event

    async def hear_claims(self):
        """Note who each evil player claims to be, from what they have said to good players: the Storyteller runs the evil
        team's game too, and when they have to lie, the lie usually fits (POLICY['lie_backs_evil'])."""
        g, news = self.g, {}
        for e in self.events[g.heard:]:  # (before tonight's changes: whoever was good when they heard it)
            d = e['data']
            who = d.get('from') if e['kind'] == 'whisper' else d.get(self.SAID.get(e['kind']))
            if who and d.get('text') and (e['kind'] != 'whisper' or any(not g[x].evil for x in d['to'])):
                news.setdefault(who, []).append(d['text'])
        g.heard = len(self.events)
        for x, lines in news.items():
            g.said.setdefault(x, []).extend(lines)
        talked = [p for p in g.players if p.evil and not p.deluded and p.name in news]
        claims = await asyncio.gather(*(self.referee.claimed(p, g.said[p.name], self) for p in talked))
        g.covers = {**{x: c for x, c in g.covers.items() if g[x].evil},
                    **{p.name: c for p, c in zip(talked, claims) if c in g.script.good}}

    def speech_before(self, p):
        """What p has said to the whole town on earlier days."""
        return [e['data']['text'] for e in self.events if e['day'] < self.day and e['phase'] != 'night' and e['kind'] in self.SAID
                and e['data'].get('text') and e['data'].get(self.SAID[e['kind']]) == p.name]

    def speech(self, p, all_days=False):
        """What the Storyteller has heard p say today (or all game): all of it in town, and now and then a whisper."""
        out = []
        for e in self.events:
            d = e['data']
            if (e['day'] != self.day and not all_days) or e['phase'] == 'night' or not d.get('text'):
                continue
            if e['kind'] == 'whisper' and d['from'] == p.name:
                heard = self.today.setdefault('overheard', {})
                if e['seq'] not in heard:
                    heard[e['seq']] = self.decide(yes_choice(f'overhear:{p.name}', POLICY['overhear']))['yes']
                if heard[e['seq']]:
                    out.append(f'(whispered to {" and ".join(d["to"])}) {d["text"]}')
            elif e['kind'] in self.SAID and d.get(self.SAID[e['kind']]) == p.name:
                out.append(d['text'])
        return out

    def execute(self, name, by=None):
        g, p = self.g, self.g[name]
        self.executed_today = True
        saved = self.saved(p, 'execution', spend=True) if p.alive else None
        dies = p.alive and not saved
        self.emit('execution', {'player': name, 'died': dies and p.seems_alive,
                                **({'survived': True} if saved and p.seems_alive else {}),
                                **({'by': by} if by else {})})
        if dies:
            g.alive_at_execution = g.alive_count()
            ending = ROLES[p.ability].on_execution(self, p)
            self.kill(p, 'execution')
            g.executed_death = name
            if ending:
                g.winner, g.reason = ending
        for q in g.players:
            if not g.winner:
                ROLES[q.ability].after_execution(self, q, p)
        g.check_victory()

    def nominated(self, nominator, nominee):
        """Abilities set off by a nomination. Returns True if one of them ends the day."""
        g = self.g
        return any([ROLES[q.ability].on_nomination(self, q, g[nominator], g[nominee]) for q in g.players])

    def vote_order(self, nominee):
        i = self.names.index(nominee)
        return [self.names[(i + k) % len(self.names)] for k in range(1, len(self.names) + 1)]

    async def vote(self, nominee, block, top):
        g, n = self.g, self.day
        needed = math.ceil(len(g.seeming_alive()) / 2)
        required = max(needed, top + 1)
        yes, voted, early = [], set(), {}

        async def ask_vote(voter):
            p = g[voter]
            lines = [f'Vote: should {nominee} be executed? It takes {required} yes votes to put them on the block']
            if block:
                lines[0] += f' (replacing {block}, who has {top})'
            elif top:
                lines[0] += f' (more than the {top} of an earlier tied vote)'
            lines[0] += '.'
            lines.append(f'Yes so far: {", ".join(yes) if yes else "none"} ({len(yes)}).')
            if not p.seems_alive:
                lines.append('You are dead: voting yes uses your one ghost vote.')
            leader = ROLES[p.ability].votes_with(self, p)
            if leader:  # poisoned or not: the Butler can't tell
                up = leader in yes or early.get(leader, (False,))[0]
                lines.append(f'Your master is {leader}: their hand is {"up, so you may vote" if up else "down, so you may not vote yes"}.')
            lines.append('Set `vote` to true or false; `say` may hold a very short remark (optional; don\'t just restate your vote).')
            a = await self.ask(voter, Request('vote', ' '.join(lines), n, options=[nominee]))
            if not isinstance(a.get('vote'), bool):  # no vote given: ask once more rather than assume no
                a = await self.ask(voter, Request('vote', 'Your vote was missing. Set `vote` to true (yes) or '
                                                          f'false (no): should {nominee} be executed?', n,
                                                  options=[nominee]))
            return a.get('vote') is True, clip(a.get('say'), WORDS['vote'])

        def can_vote(q):
            return q.seems_alive or q.ghost_vote

        for voter in self.vote_order(nominee):
            p = g[voter]
            if not can_vote(p):
                continue
            leader = ROLES[p.ability].votes_with(self, p)
            master = g[leader] if leader else None
            if master and master.name not in voted and master.name not in early and can_vote(master):
                # hands go up together: a master who votes later is asked now, so the Butler can see whether
                # their hand is up (the master's vote is still shown at their own seat)
                early[master.name] = await ask_vote(master.name)
            v, remark = early.pop(voter) if voter in early else await ask_vote(voter)
            if v and leader and g.works(p, p.character) and not (leader in yes or early.get(leader, (False,))[0]):
                v, remark = False, ''  # a Butler may only raise their hand while their master's is up
                self.emit('notice', {'text': f'(Your master {leader} is not voting yes, so you cannot vote.)'}, [voter])
            ghost = v and not p.seems_alive
            if ghost:
                p.ghost_vote = False
            self.emit('vote', {'voter': voter, 'nominee': nominee, 'yes': v, 'ghost': ghost, 'text': remark})
            voted.add(voter)
            if v:
                yes.append(voter)
                self.today['demon_voted'] = self.today.get('demon_voted') or g.is_demon(p)
        count = len(yes)
        if count >= needed and count > top:
            block, top, outcome = nominee, count, 'block'
        elif count >= needed and count == top:
            block, outcome = None, 'tie'
        else:
            outcome = 'short'
        self.emit('vote_result', {'nominee': nominee, 'votes': count, 'needed': required, 'outcome': outcome,
                                  'voters': yes})
        return block, top

    async def nominations(self):
        """Rounds until a call gets no nomination. Each round: every living player who hasn't
        nominated today is asked at once whether to nominate (if several do, one is taken at random,
        as when hands go up together); then the accusation, the defense, an open floor, the
        clockwise vote, and a shorter open floor to react to it."""
        g, n = self.g, self.day
        self.phase = 'nominations'
        self.emit('nominations_open', {})
        nominators, nominees = set(), set()
        block, top = None, 0
        while not g.winner:
            eligible = [p.name for p in g.seeming_alive() if p.name not in nominators]
            options = [x for x in self.names if x not in nominees]
            if not eligible or not options:
                break
            status = (f'{block} is on the block with {top} votes.' if block else
                      f'Nobody is on the block (an earlier vote tied at {top}).' if top else 'Nobody is on the block yet.')
            prompt = (f'Day {n}, nominations. {status} Already nominated today: {", ".join(sorted(nominees)) or "nobody"}. '
                      'You may nominate someone (set `nominate`; your `say` is the accusation), or pass. Only '
                      'nominations are heard now: a few players can comment after the defense. No whispering now.')
            acts = await self.ask_many({name: Request('nominate', prompt, n, options=options) for name in eligible})
            await self.claims(eligible, acts)
            if g.winner:
                return
            noms = [(name, acts[name]['nominate'], clip(acts[name].get('say'), WORDS['nominate']))
                    for name in eligible if acts[name].get('nominate') in options]
            if not noms:
                break
            nominator, nominee, accusation = self.rng.choice(noms)
            for other, t, _ in noms:
                if other != nominator:
                    self.emit('notice', {'text': f'(Your nomination of {t} was not taken: several players nominated at '
                                                 f'once, and {nominator}\'s nomination of {nominee} was picked at '
                                                 'random. You can nominate again later.)'}, [other])
            nominators.add(nominator)
            self.today['minion_nominated'] = self.today.get('minion_nominated') or g[nominator].character in self.script.minions
            nominees.add(nominee)
            self.emit('nomination', {'nominator': nominator, 'nominee': nominee, 'text': accusation})
            if self.nominated(nominator, nominee) or g.winner:
                return
            d = await self.ask(nominee, Request('defense', f'Day {n}: {"you have nominated yourself" if nominator == nominee else nominator + " has nominated you"}. '
                                                           'Give your defense in `say`.', n))
            to = self.turned_to(nominee, d)
            self.emit('defense', {'nominee': nominee, 'text': clip(d.get('say'), WORDS['defense']), **({'to': to} if to else {})})
            await self.floor(n, 'comment', f'Day {n}, the nomination of {nominee}',
                             'Say something to the town before the vote, or nothing (don\'t just announce your vote). No whispering now.',
                             math.ceil(len(self.names) / 2), 'before the vote', [nominator, nominee], to)
            if g.winner:
                return
            block, top = await self.vote(nominee, block, top)
            if await self.madness():
                return
            await self.floor(n, 'comment', f'Day {n}, after the vote on {nominee}', 'React to it, or say nothing. No whispering now.',
                             math.ceil(len(self.names) / 5), 'before the next call for nominations')
        if g.winner:
            return
        if block:
            self.execute(block)
        elif not await self.madness():
            self.emit('no_execution', {})

    async def countdown(self, options):
        """The Boomdandy's countdown: everybody, dead or alive, points at a player at the same moment, and whoever has
        the most fingers pointing at them dies. A tie kills nobody."""
        n = self.day
        await self.floor(n, 'comment', f'Day {n}, the countdown has begun', 'Say who the town should point at, or nothing. '
                         'After this everyone points at once.', len(self.names), 'before everyone points')
        if self.g.winner:
            return
        requests = {x: Request('point', f'Day {n}, the countdown ends: point at the player you want to die (`targets`). Everyone '
                                        'points at the same moment, dead players too.', n, options=options, n_targets=1,
                               alive=self.g[x].seems_alive) for x in self.names}
        acts = await self.ask_many(requests)
        fingers = {x: self.targets(x, acts[x], requests[x])[0] for x in self.names}
        counts = sorted(((list(fingers.values()).count(x), x) for x in options), reverse=True)
        died = counts[0][1] if len(counts) == 1 or counts[0][0] > counts[1][0] else None
        self.emit('pointing', {'fingers': fingers, 'died': died})
        if died:
            self.kill(self.g[died], 'boomdandy')
            self.g.check_victory()

    async def daytime(self, n):
        g = self.g
        g.executed_death, self.executed_today = None, False
        for k in range(1, self.private_rounds(n) + 1):
            await self.talk(n, k)
        if self.public_beats:
            await self.square(n)
        if g.winner:
            return
        self.probe('nominations')
        if not await self.madness():
            await self.nominations()
        for p in g.players:
            if not g.winner:
                await ROLES[p.ability].aftermath(self, p)
        if g.winner:
            return
        for p in g.players:
            if not g.winner:
                ROLES[p.ability].day_end(self, p)
        if not g.check_victory():
            await self.last_words(self.died_today)

    # ---- the whole game ------------------------------------------------------------------------
    # ---- checkpoints -----------------------------------------------------------------------
    CHECKPOINT = 'checkpoint.pkl'
    CHECKPOINT_VERSION = 4  # raised whenever an older engine's checkpoint could not be continued faithfully
    STOP = 'STOP'  # touch <game>/STOP to halt that game at its next turn (it keeps its checkpoint)

    async def checkpoint(self, n, elapsed):
        """Save everything needed to continue the game at night n: the Grimoire, the random states,
        every event and call so far, each seat's pending text and conversation. Written at each dusk,
        so a game killed by a machine restart or a failed seat resumes from its last dusk."""
        if not self.out:
            return
        if self.probe_tasks:  # finish the day's belief probes so none is lost with the process
            await asyncio.gather(*self.probe_tasks)
            self.probe_tasks = []
        convs = {name: {k: getattr(seat.conversation, k) for k in ('messages', 'trimmed', 'last_input')}
                 for name, seat in self.seats.items() if hasattr(seat, 'conversation')}
        probes = self.out / 'probes.jsonl'
        state = {'version': self.CHECKPOINT_VERSION, 'night': n, 'elapsed': elapsed, 'day': self.day, 'phase': self.phase, 'g': self.g,
                 'rng': self.rng.getstate(), 'st_rng': getattr(getattr(self.st, 'rng', None), 'getstate', lambda: None)(),
                 'events': self.events, 'calls': self.calls, 'errors': self.errors, 'buf': self.buf,
                 'executed_today': self.executed_today, 'starting': self.starting, 'meta': self.meta, 'changes': self.changes,
                 'died_today': self.died_today, 'today': self.today, 'abnormal': self.abnormal,
                 'probe_lines': len(probes.read_text().splitlines()) if probes.exists() else 0, 'convs': convs}
        tmp = self.out / (self.CHECKPOINT + '.tmp')
        tmp.write_bytes(pickle.dumps(state))
        tmp.replace(self.out / self.CHECKPOINT)

    def restore(self):
        """Continue from this game's checkpoint, if it has one: returns (night, elapsed seconds) or None.
        The log files are cut back to the checkpoint, so they read as if play never stopped."""
        path = self.out / self.CHECKPOINT if self.out else None
        if not path or not path.exists():
            return None
        s = pickle.loads(path.read_bytes())
        if s.get('version') != self.CHECKPOINT_VERSION:
            raise RuntimeError(f'{path} was written by a different version of the engine, so this game cannot be resumed')
        for k in ('day', 'phase', 'g', 'events', 'calls', 'errors', 'buf', 'executed_today', 'starting', 'meta', 'changes', 'died_today', 'today',
                  'abnormal'):
            setattr(self, k, s[k])
        self.rng.setstate(s['rng'])
        if s['st_rng'] is not None:
            self.st.rng.setstate(s['st_rng'])
        if self.seat_factory:
            self.seats = {p.name: self.seat_factory(p.name, 'evil' if p.evil else 'good') for p in self.g.players}
        for name, conv in s['convs'].items():
            for k, v in conv.items():
                setattr(self.seats[name].conversation, k, v)
        (self.out / 'events.jsonl').write_text(''.join(json.dumps(ev) + '\n' for ev in self.events))
        (self.out / 'transcript.md').write_text(''.join(
            (render(ev, 'omniscient', set(ev['dead'])) or '') + '\n' for ev in self.events))
        (self.out / 'calls.jsonl').write_text(''.join(json.dumps(c) + '\n' for c in self.calls))
        probes = self.out / 'probes.jsonl'
        if probes.exists():
            probes.write_text(''.join(line + '\n' for line in probes.read_text().splitlines()[:s['probe_lines']]))
        (self.out / 'result.json').unlink(missing_ok=True)  # a stopped game resumes too
        return s['night'], s['elapsed']

    async def run(self):
        start = time.time()
        stopped = None
        try:
            resumed = self.restore()
            if resumed:
                n, earlier = resumed
                start -= earlier
            else:
                await self.setup()
                n = 1
            while True:
                await self.checkpoint(n, time.time() - start)
                await self.night(n)
                if self.g.check_victory():
                    break
                await self.daytime(n)
                if self.g.check_victory():
                    break
                if n >= self.max_days:
                    stopped = f'stopped after day {n}'
                    break
                n += 1
        except BudgetExceeded as e:
            stopped = f'budget: {e}'
        except SeatFailed as e:
            stopped = f'seat failed: {str(e)[:300]}'
        except Halted as e:
            stopped = f'halted: {e}'
        if self.probe_tasks:
            await asyncio.gather(*self.probe_tasks)
        g = self.g
        if g and g.winner:
            self.emit('game_over', {'winner': g.winner, 'reason': g.reason})
        result = self.result(time.time() - start, stopped)
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result, indent=2))
            if not (stopped or '').startswith(('seat failed', 'budget', 'halted')):  # only a stopped game resumes
                (self.out / self.CHECKPOINT).unlink(missing_ok=True)
        return result

    def result(self, seconds, stopped):
        g = self.g
        usage = {'input': 0, 'cache_read': 0, 'cache_write': 0, 'output': 0}
        for c in self.calls:
            u = c.get('usage', {})
            usage['input'] += u.get('input_tokens', 0)
            usage['cache_read'] += u.get('cache_read_input_tokens', 0)
            usage['cache_write'] += u.get('cache_creation_input_tokens', 0)
            usage['output'] += u.get('output_tokens', 0)
        return {'script': self.script.key, 'winner': g.winner if g else None, 'reason': (g.reason if g else None) or stopped,
                'stopped': stopped, 'days': self.day, 'seed': self.seed, 'starting': self.starting,
                'final': {p.name: p.character for p in g.players} if g else None,
                'bluffs': g.bluffs if g else None, 'red_herring': g.red_herring if g else None,
                'drunk_as': next((p.shown for p in g.players if p.character == 'Drunk'), None) if g else None,
                'cost': round(sum(c.get('cost', 0) for c in self.calls), 4), 'calls': len(self.calls),
                'changes': self.changes, 'tokens': usage, 'seconds': round(seconds, 1), 'errors': self.errors, **self.meta}
