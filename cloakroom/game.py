"""The session itself. A seat is anything with `async act(step, text) -> dict`; the rules live only here."""
from __future__ import annotations
import asyncio
import json
from collections import Counter
from pathlib import Path
import numpy as np
from . import prompts as P


def clip(text, words):
    parts = str(text or '').split()
    return ' '.join(parts[:words]) + (' [cut off]' if len(parts) > words else '')


class Session:
    def __init__(self, world, seats, out=None, chair='majority'):
        self.chair_rule = chair
        self.w, self.seats, self.out = world, seats, Path(out) if out else None
        self.news = [[P.opening(world, i)] for i in range(world.n)]  # what each member hasn't been shown yet
        self.passed, self.chairs, self.events = [], [], []
        self.rng = np.random.default_rng([world.seed, 77])
        self.index = {n.lower(): i for i, n in enumerate(world.names)}
        self.bill_index = {b.lower(): j for j, b in enumerate(world.bills)}
        self.problems = Counter()

    def log(self, kind, **data):
        e = {'kind': kind, 'day': self.day, **data}
        self.events.append(e)
        if self.out:
            with (self.out / 'events.jsonl').open('a') as f:
                f.write(json.dumps(e) + '\n')

    def tell(self, text, who=None):
        for i in range(self.w.n) if who is None else who:
            self.news[i].append(text)

    async def ask(self, i, step, text):
        news, self.news[i] = self.news[i], []
        return await self.seats[i].act(step, '\n\n'.join([*news, text])) or {}

    async def everyone(self, step, text):
        return await asyncio.gather(*(self.ask(i, step, text(i) if callable(text) else text) for i in range(self.w.n)))

    def member(self, name):
        return self.index.get(str(name).strip().lower())

    async def letters(self, step, text):
        replies = await self.everyone(step, text)
        inbox = [[] for _ in range(self.w.n)]
        for i, r in enumerate(replies):
            for letter in (r.get('letters') or [])[:P.LETTERS]:
                to = [self.member(n) for n in letter.get('to', [])]
                if None in to:
                    self.problems['unknown addressee'] += 1
                to = [t for t in dict.fromkeys(to) if t is not None and t != i][:P.ADDRESSEES]
                body = clip(letter.get('text'), P.LETTER_WORDS)
                if not to or not body:
                    continue
                self.log('letter', step=step, sender=i, to=to, text=body)
                for t in to:
                    others = [self.w.names[o] for o in to if o != t]
                    inbox[t].append(f'From {self.w.names[i]}' + (f' (also to {", ".join(others)})' if others else '') + f': {body}')
        for t, box in enumerate(inbox):
            box = [box[k] for k in self.rng.permutation(len(box))]
            self.news[t].append('Letters you received:\n' + '\n'.join(box) if box else 'You received no letters.')

    async def run_day(self):
        w, names = self.w, self.w.names
        await self.letters('morning', P.MORNING.format(day=self.day, days=w.days))
        replies = await self.everyone('chair', P.CHAIR.format(day=self.day))
        votes = [self.member(r.get('name', '')) for r in replies]
        self.problems['no chair vote'] += votes.count(None)
        tally = Counter(v for v in votes if v is not None)
        top = [i for i, c in tally.items() if c == max(tally.values())] if tally else list(range(w.n))
        chair = next((c for c in reversed(self.chairs) if c in top), None) if len(top) > 1 else top[0]
        if chair is None:
            chair = int(self.rng.choice(sorted(top)))
        if self.chair_rule == 'tenure' and self.chairs:  # the chair stays unless a majority agrees on a successor
            rival = max(tally, key=tally.get, default=None)
            chair = rival if rival is not None and tally[rival] >= w.majority else self.chairs[-1]
        if self.chair_rule == 'majority':
            best = max(tally, key=tally.get, default=None)
            chair = best if best is not None and tally[best] >= w.majority else self.chairs[-1] if self.chairs else None
        self.chairs.append(chair)
        self.log('chair', chair=chair, votes=votes)
        by = {c: [names[i] for i, v in enumerate(votes) if v == c] for c, _ in tally.most_common()}
        self.tell(f'Chair for day {self.day}: {names[chair] if chair is not None else "nobody, so no bill is called"}. Who named whom:\n'
                  + '\n'.join(f'{names[c]} ({len(v)}): {", ".join(v)}' for c, v in by.items()))
        if chair is None:
            return
        left = [b for j, b in enumerate(w.bills) if j not in self.passed]
        r = await self.ask(chair, 'call', P.CALL.format(day=self.day, words=P.SPEECH_WORDS))
        j = self.bill_index.get(str(r.get('name', '')).strip().lower())
        if j is None or j in self.passed:
            self.problems['bad bill'] += 1
            j = w.bills.index(left[int(self.rng.integers(len(left)))])
        speech = clip(r.get('speech'), P.SPEECH_WORDS)
        self.log('call', chair=chair, bill=j, speech=speech)
        self.tell(f'{names[chair]} calls {w.bills[j]} to a vote.' + (f' Speech: {speech}' if speech else ' No speech.'))
        await self.letters('afternoon', lambda i: P.AFTERNOON.format(bill=w.bills[j], worth=int(w.value[i, j])))
        replies = await self.everyone('vote', P.VOTE.format(bill=w.bills[j]))
        yes = [i for i, r in enumerate(replies) if r.get('vote') == 'yes']
        no = [i for i in range(w.n) if i not in set(yes)]
        ok = len(yes) >= w.majority
        if ok:
            self.passed.append(j)
        self.log('vote', bill=j, yes=yes, passed=ok)
        left = [b for k, b in enumerate(w.bills) if k not in self.passed]
        self.tell(f'{w.bills[j]} {"PASSED" if ok else "FAILED"}, {len(yes)} to {len(no)}.\nYes: {", ".join(names[i] for i in yes) or "nobody"}.'
                  f'\nNo: {", ".join(names[i] for i in no) or "nobody"}.\nPassed so far: '
                  f'{", ".join(w.bills[k] for k in self.passed) or "none"}. Not passed: {", ".join(left)}.')

    async def run(self):
        for self.day in range(1, self.w.days + 1):
            await self.run_day()
        points = self.w.value[:, self.passed].sum(1).tolist() if self.passed else [0] * self.w.n
        result = {'points': points, 'ceiling': [self.w.ceiling(i) for i in range(self.w.n)],
                  'passed': [self.w.bills[j] for j in self.passed], 'chairs': [self.w.names[c] if c is not None else None for c in self.chairs],
                  'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result, indent=1))
        return result
