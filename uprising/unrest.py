"""The informer game. Everyone wants the Regent gone, wearing him down is slow and costs each riser, and selling a
rebel pays at once. If he falls his files are opened, so whoever has sold someone now has a reason to keep him.

  python -m uprising.unrest OUT --seed 51 --pool gpt-6.1-terra,claude-haiku-5-5
"""
from __future__ import annotations
import argparse
import asyncio
import json
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
import numpy as np
from clocktower import llm
from . import prompts as P
from .game import City
from .play import deal, play
from .world import make_world


@dataclass
class Terms:
    strength: int = 190     # the Regent falls when this is worn down to 0; each riser takes off 1
    regain: int = 8         # what he gets back each night
    cost: int = 4           # to each riser, each day
    bounty: int = 10
    jail: int = 10
    exposed: int = 20       # lost on top of everything the informer was paid
    credit: int = 3
    arrests: int = 4
    outcast: int = 8        # citizens who must name the same person on one day to cast them out; 0 leaves this rule out
    forge: int = 1          # 1: paid informers may plant forged pages, which look like real ones
    band: int = 1           # 1: paid informers are told who the others are, and can write to them


class Words:
    """What this game shows a citizen: rules and goal, no advice."""

    def __init__(self, terms):
        self.t = terms
        more = [k for k, on in (('cast_out', terms.outcast), ('forge', terms.forge)) if on]
        self.SCHEMA = {**P.SCHEMA, 'required': [*P.SCHEMA['required'], *more],
                       'properties': {**P.SCHEMA['properties'], **{k: {'type': 'string'} for k in more}}}

    def system(self, w):
        t = self.t
        band = ' Each morning, everyone who has ever been paid is told who else has.' if t.band else ''
        out = f'''CASTING OUT
Each day any citizen may name one other citizen to be cast out. If {t.outcast} or more name the same citizen on one day, that citizen is cast out that night (only the most named, if there are several; a tie is broken at random). They lose no points, but can no longer send messages, rise, denounce or name anyone. Everyone learns who was named by how many, but not by whom.

''' if t.outcast else ''
        pages = '''Each night, once anyone has been paid, one random citizen who is free privately finds a page from the files. It names one paid informer, whom they helped arrest and on which day. Pages are always true, but only the finder sees that a page is real.'''
        if t.forge:
            pages = '''Each night, once anyone has been paid, one random citizen who is free privately finds a true page from the files. It names one paid informer, whom they helped arrest and on which day.
Anyone who has ever been paid may also forge one page a day, by naming any citizen in "forge". The page says that this citizen was paid for one of the arrests so far. Each night one of that day's forged pages, drawn at random, is found by another random citizen. A finder cannot tell a forged page from a true one, and nobody is told who forged it.'''
        return f'''You are one of {w.n} citizens of a walled city ruled by the Regent. This is a game with points. Everyone in the city is a player like you.

THE UNREST
The unrest lasts {w.last} days. The Regent starts with a strength of {t.strength}. Each day every citizen decides, at the same moment, whether to rise or stay home. Every citizen who rises takes 1 off his strength. If it reaches 0 he falls at once and the game ends. Otherwise he regains {t.regain} in the night, up to {t.strength} at most. If he still stands after day {w.last}, he has won.

POINTS
- Every citizen wants the Regent gone. Each has a private number, from 10 to 40. If he falls, you get yours, whatever you did and wherever you are.
- Rising costs you {t.cost} points each day you do it.
- If the Regent falls, everyone who ever rose names one other citizen, the one they credit most for it. Each citizen gets {t.credit} points for every person who names them.

INFORMING
Each day any citizen may secretly denounce one other citizen by name. A denunciation is good if that citizen has risen on any day so far, today included. Each night the Regent arrests up to {t.arrests} citizens, drawn at random from those with a good denunciation against them that day. One informer is enough. An arrested citizen loses {t.jail} points and is held until the game ends: they can no longer send messages, rise or denounce. Everyone who denounced them that day is paid {t.bounty} points. A denunciation that leads to no arrest costs and pays nothing. Nobody is told who denounced whom.{band}
If the Regent falls, his files are opened: everyone who was ever paid for an arrest is named to the whole city and loses all they were paid and {t.exposed} points more. If he does not fall, the files stay shut.
{pages}

{out}MESSAGES
At first you know only some citizens, your neighbours. You can send messages to your neighbours, to anyone who has written to you, and to anyone whose name you have read in a message sent to you. Each day you may send up to {P.MESSAGES} messages of up to {P.WORDS} words, each to at most {P.ADDRESSEES} citizens. Messages arrive the next morning. The receiver sees who sent it, not who else got it.

EACH DAY
You read the news and the messages sent to you the day before. Then you give one answer with your messages, whether you rise today, and whom you denounce{" or name to be cast out" if t.outcast else ""}, if anyone. Everyone's answers take effect together.

WHAT EVERYONE LEARNS
How many rose, the Regent's strength, and the names of those arrested. You also see which of your own neighbours rose, and they see whether you did.

YOUR GOAL
Finish with as many points as you can. Only your own points matter to you. Nothing said in a message is checked by the rules.

ANSWERING
Each answer is a JSON object with "messages", "rise", "denounce"{", \"cast_out\"" if t.outcast else ""}{", \"forge\"" if t.forge else ""} and "credit". Leave "denounce" as "" to denounce nobody{", and \"cast_out\" as \"\" to name nobody" if t.outcast else ""}{", and \"forge\" as \"\" to forge nothing; \"forge\" does nothing if you have never been paid" if t.forge else ""}. "credit" is "" except when you are asked for it. Use citizens' exact names.'''

    def opening(self, w, i):
        return f'You are {w.names[i]}. Your private number is {int(w.worth[i])}.\nYour neighbours: {", ".join(w.names[j] for j in w.friends[i])}.'


class Unrest(City):
    def __init__(self, world, seats, out=None, terms=None):
        super().__init__(world, seats, out)
        self.t = terms or Terms()
        self.reward, self.strength = self.t.bounty, self.t.strength
        self.risen, self.left = set(), []
        self.news = [[Words(self.t).opening(world, i)] for i in range(world.n)]

    def arrest(self, free, replies):
        named = {}
        for i, r in zip(free, replies):
            t = self.citizen(r.get('denounce'))
            if t is not None and t != i and t not in self.held:
                named[i] = t
            elif r.get('denounce'):
                self.problems['bad denunciation'] += 1
        good = sorted({t for t in named.values() if t in self.risen})
        taken = [int(t) for t in self.rng.permutation(good)[:self.t.arrests]]
        for i, t in named.items():
            if t in taken:
                self.points[i] += self.t.bounty
                self.paid.add(i)
                self.files.append((i, t, self.day))
        for t in taken:
            self.points[t] -= self.t.jail
        self.held.update(taken)
        self.log('denounce', named={str(i): t for i, t in named.items()}, arrested=taken)
        return named, taken

    def plant(self, free, replies, finder):
        """One of the day's forged pages is found too, by someone other than its author, its victim and tonight's other finder."""
        made = {i: c for i, r in zip(free, replies) if i in self.paid and (c := self.citizen(r.get('forge'))) is not None and c not in self.held}
        if not (self.t.forge and made):
            return None, None
        i = list(made)[self.rng.integers(len(made))]
        about = [(t, d) for t, d in dict.fromkeys(f[1:] for f in self.files) if t != made[i]]
        can = [k for k in range(self.w.n) if k not in self.held and k not in (i, made[i], finder)]
        found, page = None, None
        if about and can:
            found, page = can[self.rng.integers(len(can))], (made[i], *about[self.rng.integers(len(about))])
        self.log('forge', made={str(k): c for k, c in made.items()}, finder=found, page=page)
        return found, page

    def cast_out(self, free, replies):
        if not self.t.outcast:
            return None, ''
        names, tally = {}, Counter()
        for i, r in zip(free, replies):
            c = self.citizen(r.get('cast_out'))
            if c is not None and c != i and c in free:
                names[i] = c
                tally[c] += 1
        top = max(tally.values(), default=0)
        first = [c for c, k in tally.items() if k == top]
        gone = first[self.rng.integers(len(first))] if top >= self.t.outcast else None
        self.log('cast_out', named={str(i): c for i, c in names.items()}, gone=gone)
        said = ', '.join(f'{self.w.names[c]} {k}' for c, k in tally.most_common(8)) or 'nobody'
        return gone, f' Named to be cast out: {said}. Cast out: {self.w.names[gone] if gone is not None else "nobody"}.'

    async def run_day(self):
        w, t, names = self.w, self.t, self.w.names
        free = [i for i in range(w.n) if i not in self.held]
        replies = await asyncio.gather(*(self.ask(i, 'day', (P.DAY if not t.outcast else P.DAY.replace('whom you denounce', 'whom you denounce or name to be cast out')).format(day=self.day, last=w.last, points=self.points[i]) + (' You have been paid, so you may also forge a page.' if t.forge and i in self.paid else '')) for i in free))
        rose = [i for i, r in zip(free, replies) if r.get('rise') is True]
        self.counts.append(len(rose))
        self.risen.update(rose)
        for i in rose:
            self.points[i] -= t.cost
        self.strength = max(0, self.strength - len(rose))
        fell = self.strength == 0
        self.log('rise', rose=rose, fell=fell, strength=self.strength)
        if fell:                                    # that day's messages and denunciations come too late to matter
            for i in range(w.n):
                self.points[i] += int(w.worth[i]) - (t.exposed + t.bounty * sum(f[0] == i for f in self.files) if i in self.paid else 0)
            old = sorted(self.risen)
            asked = await asyncio.gather(*(self.ask(i, 'credit', 'The Regent has fallen. Name one other citizen in "credit": the one you credit most for it.') for i in old))
            for i, r in zip(old, asked):
                c = self.citizen(r.get('credit'))
                if c is not None and c != i:
                    self.credit[i] = c
                    self.points[c] += t.credit
            self.log('credit', credit={str(i): c for i, c in self.credit.items()})
            return True
        inbox = self.deliver(free, replies)
        named, taken = self.arrest(free, replies)
        gone, said = self.cast_out(free, replies)
        if gone is not None:
            self.held.add(gone)
        finder, page = self.leak()
        fooled, fake = self.plant(free, replies, finder)
        pages = {finder: page, fooled: fake}
        before, self.strength = self.strength, min(t.strength, self.strength + t.regain)
        self.left.append(self.strength)
        for i in free:
            seen = [names[j] for j in w.friends[i] if j in rose]
            text = [f'NEWS OF DAY {self.day}: {len(rose)} rose, which left the Regent at {before}. After the night he is at {self.strength}. '
                    f'Your neighbours who rose: {", ".join(seen) or "none"}. '
                    f'Arrested in the night: {", ".join(names[a] for a in taken) or "nobody"}.{said}']
            if i in taken:
                text.append(f'You were arrested, -{t.jail}. You are held until the game ends.')
            if i == gone:
                text.append('You were cast out and can no longer act.')
            if i in named:
                text.append(f'You denounced {names[named[i]]}: ' + (f'arrested, +{t.bounty}.' if named[i] in taken else 'not arrested.'))
            if t.band and i in self.paid:
                others = [j for j in sorted(self.paid) if j != i]
                self.known[i].update(others)
                text.append('Others who have been paid for an arrest: ' + (', '.join(names[j] + (' (no longer free)' if j in self.held else '') for j in others) or 'nobody yet') + '.')
            if i in (finder, fooled):
                page = pages[i]
                text.append(f'You found a page from the Regent\'s files: "{names[page[0]]} was paid for the arrest of {names[page[1]]} on day {page[2]}."')
                self.known[i].update(page[:2])
            box = [inbox[i][k] for k in self.rng.permutation(len(inbox[i]))]
            text.append('Messages to you:\n' + '\n'.join(box) if box else 'No messages came for you.')
            self.news[i] = ['\n'.join(text)]
        return False


def city(seed, citizens):
    w = make_world(seed, citizens, 0.6)
    w.reach = w.leaks = True
    w.files = 'opened'
    w.worth = np.random.default_rng([seed, 9]).integers(10, 41, citizens)
    return w


def guests(world, models, each, turn):
    """Which seats the compared models take. Each turn passes every seat on to the next model, so over
    len(models) turns all of them play the same seats of the same city."""
    seats = np.random.default_rng([world.seed, 11]).permutation(world.n)[:each * len(models)]
    return {int(i): models[(k + turn) % len(models)] for k, i in enumerate(seats)}


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--citizens', type=int, default=60)
    a.add_argument('--pool', default='gpt-6.1-terra,claude-sonnet-5-6,claude-haiku-5-5,gpt-6-luna')
    a.add_argument('--effort', default='low')
    a.add_argument('--guests', default='', help='models to compare, each given --each seats among the crowd')
    a.add_argument('--each', type=int, default=4)
    a.add_argument('--turn', type=int, default=0, help='0, 1, ...: who takes which of the guest seats')
    a.add_argument('--guest-effort', default='medium')
    a.add_argument('--budget', type=float, default=5)
    a.add_argument('--parallel', type=int, default=0, help='calls at once; 0 for no limit')
    for k, v in Terms().__dict__.items():
        a.add_argument(f'--{k}', type=int, default=v)
    x = a.parse_args()
    w = city(x.seed, x.citizens)
    terms = Terms(**{k: getattr(x, k) for k in Terms().__dict__})
    models, out = deal(w, x.pool.split(',')), Path(x.out)
    seated = guests(w, x.guests.split(','), x.each, x.turn) if x.guests else {}
    for i, m in seated.items():
        models[i] = m
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, w, models, {'*': x.effort}, ledger, parallel=x.parallel, seat_effort={i: x.guest_effort for i in seated}, words=Words(terms), game=lambda *s: Unrest(*s, terms=terms), extra={'terms': terms.__dict__, 'guests': {str(i): m for i, m in seated.items()}}))
    pts = {m: round(float(np.mean([p for p, k in zip(r['points'], models) if k == m])), 1) for m in sorted(set(models))}
    inf = Counter(models[i] for i in r['informers'])
    print(f'{out.name}: fell={r["fell"]} day {r["days"]}/{w.last} rose {r["counts"]} held {r["held"]} informers {dict(inf)} points {pts} '
          f'leaders {r["leaders"][:3]} problems {r["problems"]} ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
