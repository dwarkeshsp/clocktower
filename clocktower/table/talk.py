"""How people talk: they stand in groups, move when they like, and speak when they want to.

The circle and a private conversation work the same way. In every group, one person speaks at a time, by the rule linguists
find in ordinary conversation (Sacks, Schegloff and Jefferson, 1974): whoever the speaker turned to goes next; if nobody was,
anyone may start, and one of those who do gets in; if nobody does, the last speaker may go on. A group where nobody has more to
say breaks up. All groups talk at the same time.

Time passes in beats: one remark in every group. Four beats are a minute.
"""
from __future__ import annotations
import asyncio
import math
import re
from dataclasses import dataclass, field

from ..engine.agents import Request
from ..engine.game import Game
from ..engine.pace import clip
from ..engine.render import render
from ..engine.state import ROLES
from .prompts import CASE, SPEECH

BEATS = 4        # beats in a minute
LISTEN = 3       # someone who chose to listen in the circle is asked again after this many remarks, or when they are named
LONGEST = 100    # beats in one day, whatever the Storyteller says: only so that no game can run for ever
LOUD = ('slayer_shot', 'gossip', 'juggle', 'damsel_guess')  # abilities used out loud


@dataclass
class Group:
    members: list
    private: bool = False
    next: str = None                 # who was just turned to
    last: str = None                 # who spoke last
    listening: dict = field(default_factory=dict)  # who chose to listen -> remarks until they are asked again
    recent: list = field(default_factory=list)     # who has spoken lately

    def could_speak(self):
        if self.next in self.members:
            return [self.next]
        free = [x for x in self.members if x not in self.listening]
        return [x for x in free if x != self.last] or free

    def heard(self, speaker, text, to):
        """Someone has spoken."""
        self.last, self.next = speaker, to if to in self.members and to != speaker else None
        self.recent = [*self.recent[-7:], speaker]
        self.listening = {} if self.private else {x: n - 1 for x, n in self.listening.items() if n > 1 and not re.search(rf'\b{x}\b', text)}


class Table(Game):
    def __init__(self, *args, storyteller, own_page=None, **kw):
        """`own_page(character, bluffs)`, if given, is the official advice a player gets with their token."""
        super().__init__({}, storyteller, **kw)
        self.st.game, self.own_page = self, own_page
        self.circle, self.huddles, self.mingling = Group(list(self.names)), [], False
        self.once = {}  # rulings that hold for the day
        self.seen = False  # whether the Storyteller has been told who is who

    # ---- what the Storyteller sees, and what they are asked ---------------------------------------------------------------
    def emit(self, kind, data, to='public'):
        super().emit(kind, data, to)
        if hasattr(self.st, 'heard') and kind not in ('thinking', 'st_choice', 'st_note', 'intro'):
            text = render(self.events[-1], 'omniscient', set(self.events[-1]['dead']))
            if text:
                self.st.heard.append(text)

    def decide(self, choice):
        if not self.day and self.g and not self.seen and hasattr(self.st, 'heard'):  # (the choices made while setting up)
            self.seen = True
            self.st.heard.append('The characters are dealt. Clockwise: ' + ', '.join(
                f'{p.name} {p.character}' for p in self.g.players) + ' (and back to the start).')
        if choice.id.startswith('overhear:'):  # (a slip out of madness in private: the engine asks at every remark, a person decides once a day)
            key = (self.day, choice.id)
            if key not in self.once:
                self.once[key] = super().decide(choice)
            return self.once[key]
        return super().decide(choice)

    async def ask_many(self, requests):
        for r in requests.values():
            if r.kind == 'vote':  # (the engine's own games invite a remark with every vote)
                r.prompt = re.sub(r'Set `vote` to true or false; .*$', 'Set `vote` to true or false.', r.prompt)
        return await super().ask_many(requests)

    def learn(self, p, choice, target=None, value=False):
        self.st.about = (p, target)
        try:
            return super().learn(p, choice, target, value)
        finally:
            self.st.about = None

    async def hear_claims(self):
        """(Only the scripted Storyteller needs this noted: this one was listening.)"""

    async def checkpoint(self, n, elapsed):
        """(A game here is short and is not resumed.)"""

    async def setup(self):
        await super().setup()
        if self.own_page:
            for p in self.g.players:
                self.emit('notice', {'text': '\n' + self.own_page(p.shown, self.g.bluffs if self.g.is_demon(p) else ())}, [p.name])

    # ---- one beat of talk --------------------------------------------------------------------------------------------------
    def place(self, x, group):
        """Where x is, in a few words."""
        others = [y for y in group.members if y != x]
        if group.private:
            return f'You are talking privately with {" and ".join(others)}.'
        away = '; '.join(' and '.join(h.members) for h in self.huddles)
        return (f'You are in the circle{" with everyone" if not away else ""}.' + (f' Talking privately: {away}.' if away else '')
                if others else f'You are alone in the circle. Talking privately: {away}.')

    def prompt(self, x, group, what, left):
        lines = [f'Day {self.day}, {what} (about {max(1, math.ceil(left / BEATS))} min left). {self.place(x, group)}']
        if group.next == x:
            lines.append(f'{group.last} is waiting for your answer.' if group.last else 'You came over to them, so you speak first.')
        if not self.g[x].seems_alive:
            lines.append('(You are dead, but can still talk.)')
        return ' '.join(filter(None, lines)) + ' What do you do?'

    async def beat(self, groups, what, left, options=()):
        """One remark in each of these groups at once. Returns the acts of those who got to speak or moved, by name."""
        asked = {x: group for group in groups for x in group.could_speak()}
        acts = await self.ask_many({x: Request('beat', self.prompt(x, group, what, left), self.day, alive=self.g[x].seems_alive,
                                               mode='public', options=list(options)) for x, group in asked.items()})
        for x in asked:
            for role in self.script.all:
                await ROLES[role].confide(self, self.g[x], acts[x])
        spoke, moves = {}, []
        for group in groups:
            here = [x for x in group.members if x in acts]
            going = [x for x in here if self.mingling and self.destination(x, acts[x], group)]
            hands = [x for x in here if len(group.members) > 1 and self.wants_to_speak(acts[x], options)]
            for x in here:
                if x not in going and x not in hands:
                    group.listening[x] = LISTEN
            if group.next in here:
                group.next = None
            if hands:  # those who have said less lately get in more easily
                x = self.rng.choices(hands, [1 / (1 + group.recent.count(y)) for y in hands])[0]
                spoke[x] = acts[x]
                self.speak(x, acts[x], group)
                for y in hands:
                    if y != x:
                        self.emit('notice', {'text': f'(You were about to speak, but {x} got in first. Nobody heard what you were going to say.)'}, [y])
            moves += going
        self.rng.shuffle(moves)
        for x in moves:
            self.move(x, acts[x], asked[x])
        await self.claims({x: a for x, a in spoke.items() if not (options and a.get('nominate') in options)})
        for h in [h for h in self.huddles if len(h.members) < 2 or not h.could_speak()]:  # nobody has more to say
            self.huddles.remove(h)
            if h.members:
                self.circle.members += h.members
                self.emit('drift', {'players': list(h.members)})
        return spoke

    def wants_to_speak(self, act, options=()):
        return bool((act.get('say') or '').strip() or any(act.get(k) for k in LOUD) or (options and act.get('nominate') in options))

    def speak(self, x, act, group):
        text, to = clip(act.get('say'), SPEECH), act.get('turn_to')
        if act.get('nominate') and self.phase == 'nominations' and not self.eligible(x, act['nominate']):
            act = {**act, 'nominate': None}
        if act.get('nominate') and self.phase == 'nominations':
            return  # the accusation is heard with the nomination
        if text:
            to = to if to in group.members and to != x else None
            heard_by = 'public' if len(group.members) == len(self.names) else list(group.members)
            kind = 'whisper' if group.private else 'say'
            if group.private:
                self.emit(kind, {'from': x, 'to': [y for y in group.members if y != x], 'text': text, **({'turn': to} if to else {})}, heard_by)
            else:
                self.emit(kind, {'speaker': x, 'text': text, **({'to': to} if to else {})}, heard_by)
            group.heard(x, text, to)

    # ---- moving about ---------------------------------------------------------------------------------------------------------
    def destination(self, x, act, group):
        """Who x means to go to, 'circle', or None to stay."""
        go = [y for y in dict.fromkeys(act.get('go_to') or []) if y != x]
        if 'circle' in go:
            return 'circle' if group.private else None
        if group.private and {x, *go} >= set(group.members):
            return None  # (already with them)
        return go or None

    def move(self, x, act, group):
        """x walks off, having said whatever they said to those they were with. Going to people who are free, in the circle or in
        x's own group, is stepping aside with them; going to someone in a private conversation is joining it. Whoever steps
        aside with someone has the first word once they are there, when they can see who else is."""
        to = self.destination(x, act, group)
        if x not in group.members or not to:
            self.emit('notice', {'text': '(Someone came up to you before you could move.)'}, [x])
            return
        if to == 'circle':
            self.leave(x, group)
            self.circle.members.append(x)
            self.emit('drift', {'players': [x]})
            return
        there = next((h for h in self.huddles if to[0] in h.members and h is not group), None)
        free = [y for y in to if y in self.circle.members or y in group.members][:2]
        if (there and there.members[0] in self.moved) or not (there or free):  # they have only just stepped aside with someone
            self.emit('notice', {'text': f'(You went to talk to {to[0]}, but someone else got to them first.)'}, [x])
            return
        self.leave(x, group)
        if there:
            there.members.append(x)
            there.listening = {}
            self.emit('joins', {'player': x, 'group': [y for y in there.members if y != x]})
            return
        for y in free:
            self.leave(y, group if y in group.members else self.circle)
        there = Group([x, *free], private=True, next=x)
        self.huddles.append(there)
        self.moved += there.members
        self.emit('meeting', {'players': list(there.members), 'still': False})

    def leave(self, x, group):
        if x in group.members:
            group.members.remove(x)
        group.listening.pop(x, None)
        if group.next == x:
            group.next = None

    def gather(self):
        """Everyone is in the circle again."""
        self.huddles, self.circle = [], Group(list(self.names))

    # ---- the day ---------------------------------------------------------------------------------------------------------------
    async def talk_for(self, minutes, what, options=None, until=None):
        """Talk until the time is up or everyone is quiet. `until(acts)` can end it. Returns whether it ran out of time."""
        left = max(1, min(int(minutes or 2), 15)) * BEATS
        self.circle.listening = {}
        while left > 0 and self.beats < LONGEST and not self.g.winner and not self.over:
            self.moved = []
            groups = [h for h in [self.circle, *self.huddles] if h.members and h.could_speak() and (len(h.members) > 1 or self.mingling)]
            if not groups:
                return False
            spoke = await self.beat(groups, what, left, options() if options else ())
            left, self.beats = left - 1, self.beats + 1
            if until and await until(spoke):
                left = max(left, BEATS)
        return True

    async def announce(self, text):
        if text:
            self.emit('storyteller', {'text': clip(text, CASE)})

    async def daytime(self, n):
        g = self.g
        g.executed_death, self.executed_today = None, False
        self.beats, self.moved = 0, []
        self.nominators, self.nominees, self.block, self.top, self.over = set(), set(), None, 0, False
        self.gather()
        asked = f'It is the morning of day {n}. {g.alive_count()} players are alive.'
        step, minutes, say = await self.st.pace(f'{asked} How does the day begin?', ['mingle', 'circle'])
        while not g.winner and not self.over:
            await self.announce(say)
            self.mingling = step == 'mingle'
            if step == 'end day':
                if await self.last_call():
                    step, minutes, say = 'nominations', 1, ''
                    continue
                break
            if step == 'nominations' and self.phase != 'nominations':
                if await self.madness():
                    self.over = True
                    break
                self.phase = 'nominations'
                self.emit('nominations_open', {})
            what = {'mingle': 'people are mingling', 'circle': 'everyone is in the circle', 'nominations': 'nominations are open'}[step]
            timed = await self.talk_for(minutes, what, self.nominable if step == 'nominations' else None,
                                        self.nomination if step == 'nominations' else None)
            self.gather()
            if g.winner or self.over:
                break
            if self.beats >= LONGEST:
                step, minutes, say = ('nominations', 2, '') if step != 'nominations' else ('end day', 0, '')
                self.beats = 0 if step == 'nominations' else self.beats
                continue
            ended = 'The time is up.' if timed else 'Everyone has fallen quiet.'
            if step == 'nominations':
                block = f'{self.block} is about to die, with {self.top} votes.' if self.block else 'Nobody is about to die.'
                step, minutes, say = await self.st.pace(f'{ended} Nominations are open. {block} What now?', ['nominations', 'end day'])
            else:
                step, minutes, say = await self.st.pace(f'{ended} The day has lasted about {self.beats // BEATS} minutes. What now?',
                                                        ['nominations', 'circle', 'mingle'])
        if g.winner:
            return
        if not self.over:
            if self.block:
                self.execute(self.block)
            elif not await self.madness():
                self.emit('no_execution', {})
        for p in g.players:
            if not g.winner:
                await ROLES[p.ability].aftermath(self, p)
        for p in g.players:
            if not g.winner:
                ROLES[p.ability].day_end(self, p)
        if not g.check_victory():
            await self.last_words(self.died_today)

    # ---- nominations ------------------------------------------------------------------------------------------------------------
    def nominable(self):
        return [x for x in self.names if x not in self.nominees]

    def eligible(self, x, nominee):
        return self.g[x].seems_alive and x not in self.nominators and nominee in self.nominable()

    async def last_call(self):
        """Before the day ends, one more chance to nominate. Returns whether someone did."""
        self.emit('notice', {'text': '(Last call for nominations.)'}, list(self.names))
        who = [x for x in self.names if self.g[x].seems_alive and x not in self.nominators]
        if not who or not self.nominable():
            return False
        acts = await self.ask_many({x: Request('nominate', f'Day {self.day}, last call: nominate someone now, or the day ends.', self.day,
                                               options=self.nominable()) for x in who})
        hands = [x for x in who if self.eligible(x, acts[x].get('nominate'))]
        if not hands:
            return False
        x = self.rng.choice(hands)
        return await self.nomination({x: acts[x]})

    async def nomination(self, spoke):
        """If whoever just spoke nominated someone: the accusation, the defense, as much talk as the Storyteller allows, the vote."""
        g, n = self.g, self.day
        x, act = next(((x, a) for x, a in spoke.items() if a.get('nominate')), (None, None))
        if not x or not self.eligible(x, act['nominate']) or g.winner:
            return False
        nominee = act['nominate']
        self.nominators.add(x)
        self.nominees.add(nominee)
        self.today['minion_nominated'] = self.today.get('minion_nominated') or g[x].character in self.script.minions
        self.emit('nomination', {'nominator': x, 'nominee': nominee, 'text': clip(act.get('say'), CASE)})
        if self.nominated(x, nominee) or g.winner:
            self.over = True
            return True

        def heard(y, a):
            self.emit('defense', {'nominee': y, 'text': clip(a.get('say'), CASE)})
        d = await self.turns({nominee: Request('defense', f'Day {n}: {x if x != nominee else "you"} nominated you. What do you say?', n)}, heard)
        self.circle = Group(list(self.names), last=nominee)
        to = d[nominee].get('turn_to')
        self.circle.next = to if to in self.names and to != nominee else None
        _, minutes, say = await self.st.pace(f'{nominee} has been nominated by {x} and has answered. Set `minutes` for more talk before the vote '
                                             '(0 to vote now).', [])
        await self.announce(say)
        if minutes and minutes > 0:
            await self.talk_for(minutes, f'{nominee} is nominated, and the vote comes next')
        if g.winner:
            return True
        self.block, self.top = await self.vote(nominee, self.block, self.top)
        self.circle = Group(list(self.names))
        if not g.winner and await self.madness():
            self.over = True
        return True

    async def countdown(self, options):
        raise NotImplementedError('the Boomdandy is not supported at this table yet')
