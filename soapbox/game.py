"""The assembly itself. A seat is anything with `async act(step, text) -> dict`; the rules live only here."""
from __future__ import annotations
import asyncio
import json
from collections import Counter
from pathlib import Path
import numpy as np
from . import prompts as P


def clip(text, words):
    """Models miscount words, so the stated limit has a quarter's grace before anything is cut."""
    words, parts = words * 5 // 4, str(text or '').split()
    return ' '.join(parts[:words]) + (' [cut off]' if len(parts) > words else '')


def score(w, final):
    """(adopted plan or None, points per member) from everyone's final backing."""
    tally = Counter(b for b in final if b is not None)
    won = next((p for p, c in tally.items() if c >= w.majority), None)
    points = [0] * w.n
    if won is not None:
        points = [w.worth(i, won) + P.BACKER * (b == won) + P.PRIZE * (i == w.sponsor[won]) for i, b in enumerate(final)]
    return won, points


class Assembly:
    def __init__(self, world, seats, out=None, prompts=P):
        self.w, self.seats, self.out = world, seats, Path(out) if out else None
        self.news = [[prompts.opening(world, i)] for i in range(world.n)]  # what each member hasn't been shown yet
        self.rng = np.random.default_rng([world.seed, 77])
        self.index = {n.lower(): i for i, n in enumerate(world.names)}
        self.plan = {p.lower(): k for k, p in enumerate(getattr(world, 'plans', []))}
        self.problems, self.shares, self.day = Counter(), [], 0

    def log(self, kind, **data):
        if self.out:
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps({'kind': kind, 'day': self.day, **data}) + '\n')

    def tell(self, text):
        for n in self.news:
            n.append(text)

    async def ask(self, i, step, text):
        news, self.news[i] = self.news[i], []
        return await self.seats[i].act(step, '\n\n'.join([*news, text])) or {}

    async def speeches(self):
        w = self.w
        text = P.SPEAK.format(day=self.day, days=w.days, words=P.SPEECH_WORDS)
        replies = await asyncio.gather(*(self.ask(s, 'speak', text) for s in w.sponsor))
        said = []
        for p in self.rng.permutation(len(w.plans)).tolist():
            speech = clip(replies[p].get('speech'), P.SPEECH_WORDS)
            self.log('speech', plan=p, member=w.sponsor[p], text=speech)
            said.append(f'{w.names[w.sponsor[p]]}, sponsor of {w.plans[p]}: {speech or "(no speech)"}')
        self.tell(f'Speeches on day {self.day}:\n' + '\n'.join(said))

    def backed(self, reply):
        name = str(reply.get('back', '')).strip().lower()
        if name not in self.plan and name not in ('', 'none'):
            self.problems['unknown plan'] += 1
        return self.plan.get(name)

    def deliver(self, replies):
        w = self.w
        inbox = [[] for _ in range(w.n)]
        for i, r in enumerate(replies):
            for letter in (r.get('letters') or [])[:P.LETTERS]:
                to = [self.index.get(str(n).strip().lower()) for n in letter.get('to', [])]
                self.problems['unknown addressee'] += to.count(None)
                to = [t for t in dict.fromkeys(to) if t is not None and t != i][:P.ADDRESSEES]
                body = clip(letter.get('text'), P.LETTER_WORDS)
                if not to or not body:
                    continue
                self.log('letter', sender=i, to=to, text=body)
                for t in to:
                    others = [w.names[o] for o in to if o != t]
                    inbox[t].append(f'From {w.names[i]}' + (f' (also to {", ".join(others)})' if others else '') + f': {body}')
        for t, box in enumerate(inbox):
            self.news[t].append('Letters you received:\n' + '\n'.join(box[k] for k in self.rng.permutation(len(box)))
                                if box else 'You received no letters.')

    async def run(self):
        w = self.w
        for self.day in range(1, w.days + 1):
            await self.speeches()
            last = self.day == w.days
            text = (P.FINAL if last else P.BACK).format(day=self.day, days=w.days)
            replies = await asyncio.gather(*(self.ask(i, 'final' if last else 'back', text) for i in range(w.n)))
            backing = [self.backed(r) for r in replies]
            self.log('backing', backing=backing)
            self.shares.append([backing.count(p) for p in range(len(w.plans))])
            if not last:
                groups = [(w.plans[p], [w.names[i] for i, b in enumerate(backing) if b == p]) for p in range(len(w.plans))]
                groups.sort(key=lambda g: -len(g[1]))
                none = [w.names[i] for i, b in enumerate(backing) if b is None]
                self.tell(f'Backing on day {self.day}:\n' + '\n'.join(
                    f'{g} ({len(m)}): {", ".join(m) or "nobody"}' for g, m in [*groups, ('None', none)]))
                self.deliver(replies)
        won, points = score(w, backing)
        result = {'adopted': won, 'shares': self.shares, 'points': points,
                  'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result))
        return result
