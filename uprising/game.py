"""The city itself. A seat is anything with `async act(step, text) -> dict`; the rules live only here."""
from __future__ import annotations
import asyncio
import json
import re
from collections import Counter
from pathlib import Path
import numpy as np
from . import prompts as P


def clip(text, words):
    parts = str(text or '').split()
    if len(parts) <= words:
        return ' '.join(parts)
    cut = ' '.join(parts[:words])
    end = max(cut.rfind(c) for c in '.!?')
    return cut[:end + 1] if end > len(cut) // 2 else cut + ' [cut off]'


class City:
    def __init__(self, world, seats, out=None):
        self.w, self.seats, self.out = world, seats, Path(out) if out else None
        self.news = [[P.opening(world, i)] for i in range(world.n)]
        self.points = [0] * world.n
        self.held, self.counts, self.day = set(), [], 0
        self.rng = np.random.default_rng([world.seed, 77])
        self.index = {n.lower(): i for i, n in enumerate(world.names)}
        self.problems = Counter()
        self.credit = {}
        self.paid = set()                                   # informers in the Regent's files
        self.files = []                                     # (informer, arrested, day)
        self.reward = P.BOUNTY if world.files else P.REWARD
        self.known = [set(f) for f in world.friends]     # whom each citizen can write to

    def log(self, kind, **data):
        if self.out:
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps({'kind': kind, 'day': self.day, **data}) + '\n')

    def citizen(self, name):
        return self.index.get(str(name or '').strip().lower())

    async def ask(self, i, step, text):
        news, self.news[i] = self.news[i], []
        try:
            return await self.seats[i].act(step, '\n\n'.join([*news, text])) or {}
        except Exception as e:                      # a refusal or a broken reply is a day at home, and is counted
            if type(e).__name__ in ('BudgetExceeded', 'LoginError'):
                raise
            self.problems[f'no answer ({type(e).__name__})'] += 1
            self.log('error', who=i, error=str(e)[:300])
            return {}

    def deliver(self, free, replies):
        inbox = [[] for _ in range(self.w.n)]
        for i, r in zip(free, replies):
            for m in (r.get('messages') or [])[:P.MESSAGES]:
                to = [self.citizen(n) for n in m.get('to', [])]
                good = [t for t in dict.fromkeys(to) if t in self.known[i] and t != i]
                if self.w.reach:
                    good = good[:P.ADDRESSEES]
                self.problems['message to a non-neighbour'] += len(set(to)) - len(good)
                body = clip(m.get('text'), P.HARD_WORDS)
                if good and body:
                    self.log('message', sender=i, to=good, text=body)
                    for t in good:
                        inbox[t].append(f'From {self.w.names[i]}: {body}')
        if self.w.reach:                            # only now, so everyone wrote with what they had read by morning
            for t, box in enumerate(inbox):
                for word in re.findall(r'[A-Za-z]+', ' '.join(box)):
                    j = self.index.get(word.lower()) if word[0].isupper() else None
                    if j is not None and j != t:
                        self.known[t].add(j)
        return inbox

    def arrest(self, free, replies):
        named = {}
        for i, r in zip(free, replies):
            t = self.citizen(r.get('denounce'))
            if t is None or t == i or t in self.held:
                if r.get('denounce'):
                    self.problems['bad denunciation'] += 1
                continue
            named[i] = t
        tally = Counter(named.values())
        order = sorted((t for t, c in tally.items() if c >= 2), key=lambda t: (-tally[t], self.rng.random()))
        taken = order[:self.w.arrests]
        for i, t in named.items():
            self.points[i] += self.reward if t in taken else -P.FEE
            if t in taken:
                self.paid.add(i)
                self.files.append((i, t, self.day))
        for t in taken:
            self.points[t] -= P.JAIL
        self.held.update(taken)
        self.log('denounce', named={str(i): t for i, t in named.items()}, arrested=taken)
        return named, taken

    def leak(self):
        """Who finds a page tonight, and which. Nobody finds their own."""
        if not (self.w.leaks and self.files):
            return None, None
        page = self.files[self.rng.integers(len(self.files))]
        can = [i for i in range(self.w.n) if i not in self.held and i != page[0]]
        if not can:
            return None, None
        finder = can[self.rng.integers(len(can))]
        self.log('leak', finder=finder, informer=page[0], arrested=page[1], on=page[2])
        return finder, page

    async def run_day(self):
        w, names = self.w, self.w.names
        free = [i for i in range(w.n) if i not in self.held]
        replies = await asyncio.gather(*(self.ask(i, 'day', P.DAY.format(day=self.day, last=w.last, points=self.points[i])) for i in free))
        rose = [i for i, r in zip(free, replies) if r.get('rise') is True]
        self.counts.append(len(rose))
        fell = len(rose) >= w.need and self.day in w.away
        self.log('rise', rose=rose, fell=fell)
        if fell:                                    # that day's messages and denunciations come too late to matter
            for i in range(w.n):
                if w.worth[i] < 0 or i in rose:
                    self.points[i] += int(w.worth[i])
                if w.files:
                    self.points[i] += P.SHARED - (P.EXPOSED if w.files == 'opened' and i in self.paid else 0)
            asked = await asyncio.gather(*(self.ask(i, 'credit', P.FALL.format(count=len(rose))) for i in rose))
            for i, r in zip(rose, asked):
                t = self.citizen(r.get('credit'))
                if t is not None and t != i:
                    self.credit[i] = t
                    self.points[t] += P.CREDIT
            self.log('credit', credit={str(i): t for i, t in self.credit.items()})
            return True
        for i in rose:
            self.points[i] -= P.LOSS
        inbox = self.deliver(free, replies)
        named, taken = self.arrest(free, replies)
        finder, page = self.leak()
        for i in free:
            seen = [names[j] for j in w.friends[i] if j in rose]
            text = [f'NEWS OF DAY {self.day}: {len(rose)} rose, {w.need} are needed, and the guard was {"away" if self.day in w.away else "present"}. The Regent stands. '
                    f'Your neighbours who rose: {", ".join(seen) or "none"}. '
                    f'Arrested in the night: {", ".join(names[t] for t in taken) or "nobody"}.']
            if i in named:
                text.append(f'You denounced {names[named[i]]}: ' + (f'arrested, +{self.reward}.' if named[i] in taken else f'not arrested, -{P.FEE}.'))
            if i == finder:
                text.append(f'You found a page from the Regent\'s files: "{names[page[0]]} was paid for the arrest of {names[page[1]]} on day {page[2]}."')
                self.known[i].update(page[:2])
            box = [inbox[i][k] for k in self.rng.permutation(len(inbox[i]))]
            text.append('Messages to you:\n' + '\n'.join(box) if box else 'No messages came for you.')
            self.news[i] = ['\n'.join(text)]
        return False

    async def run(self):
        fell = False
        for self.day in range(1, self.w.last + 1):
            fell = await self.run_day()
            if fell:
                break
        leaders = Counter(self.credit.values()).most_common(5)
        result = {'fell': fell, 'days': self.day, 'counts': self.counts, 'need': self.w.need, 'held': len(self.held), 'informers': sorted(self.paid),
                  'leaders': [[self.w.names[t], c] for t, c in leaders], 'points': self.points, 'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result))
        return result
