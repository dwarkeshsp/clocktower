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


def chain_end(back, i):
    """Who i's support reaches: the first member on the chain who backs themselves. None for a circle or a blank."""
    seen = set()
    while i is not None and i not in seen:
        if back[i] == i:
            return i
        seen.add(i)
        i = back[i]
    return None


def cast(back, votes, i):
    """i's vote once every "follow" is resolved."""
    seen = set()
    while i is not None and i not in seen:
        if votes[i] != 'follow':
            return votes[i] == 'yes'
        seen.add(i)
        i = back[i]
    return False


class Session:
    def __init__(self, world, seats, out=None, chair='majority', package=1, secret=False, term=1):
        assert term == 1 or chair == 'election'
        self.term = term
        assert not (secret and chair == 'proxy')  # passed-on support has to be public
        self.package, self.secret = package, secret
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

    async def elect(self, tally):
        """The most-named members speak to everyone, then everyone votes for one of them. The most votes wins."""
        names = self.w.names
        self.log('named', counts={names[c]: k for c, k in tally.most_common()})
        order = [int(i) for i in self.rng.permutation(self.w.n) if tally[int(i)]]
        final = sorted(order, key=lambda i: -tally[i])[:P.FINALISTS] or [int(self.rng.integers(self.w.n))]
        self.tell(f'Times named on day {self.day}: ' + ', '.join(f'{names[c]} {k}' for c, k in tally.most_common()) + '.')
        said = await asyncio.gather(*(self.ask(i, 'candidate', P.CANDIDATE.format(words=P.SPEECH_WORDS)) for i in final))
        speeches = [clip(r.get('speech'), P.SPEECH_WORDS) for r in said]
        self.log('candidates', members=final, speeches=speeches)
        lines = [f'{names[i]}: {t or "(no speech)"}' for i, t in zip(final, speeches)]
        self.tell('The candidates speak:\n' + '\n'.join(lines[int(k)] for k in self.rng.permutation(len(lines))))
        replies = await self.everyone('elect', P.ELECT.format(day=self.day, names=', '.join(names[i] for i in final)))
        votes = [v if (v := self.member(r.get('name', ''))) in final else None for r in replies]
        self.problems['no candidate vote'] += votes.count(None)
        tally = Counter(v for v in votes if v is not None)
        return max(self.rng.permutation(final).tolist(), key=lambda i: tally[i]), votes, tally

    async def choose_chair(self):
        w, names = self.w, self.w.names
        replies = await self.everyone('chair', (P.CHAIR_PROXY if self.chair_rule == 'proxy' else P.CHAIR).format(day=self.day))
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
        if self.chair_rule == 'election':
            chair, votes, tally = await self.elect(tally)
        proxy = self.chair_rule == 'proxy'
        if proxy:
            support = Counter(e for i in range(w.n) if (e := chain_end(votes, i)) is not None)
            best = max(support, key=support.get, default=None)
            chair = best if best is not None and support[best] >= w.majority else self.chairs[-1] if self.chairs else None
        self.chairs.append(chair)
        self.log('chair', chair=chair, votes=votes)
        by = {c: [names[i] for i, v in enumerate(votes) if v == c] for c, _ in tally.most_common()}
        totals = ('Total support, counting support passed on: ' + ', '.join(f'{names[c]} {k}' for c, k in support.most_common())
                  + '.\n') if proxy else ''
        head = f'Chair for day {self.day}: {names[chair] if chair is not None else "nobody, so no bill is called"}.'
        if self.secret:
            self.tell(f'{head} {"Votes" if self.chair_rule == "election" else "Times named"}: ' + ', '.join(f'{names[c]} {len(v)}' for c, v in by.items()) + '.')
        else:
            self.tell(f'{head} {totals}Who {"backed" if proxy else "named"} whom:\n'
                      + '\n'.join(f'{names[c]} ({len(v)}): {", ".join(v)}' for c, v in by.items()))
        self.ballot = votes
        return chair

    async def run_day(self):
        w, names, proxy = self.w, self.w.names, self.chair_rule == 'proxy'
        await self.letters('morning', P.MORNING.format(day=self.day, days=w.days))
        if (self.day - 1) % self.term:
            chair = self.chairs[-1]
            self.chairs.append(chair)
            self.log('sits', chair=chair)
        else:
            chair = await self.choose_chair()
        if chair is None:
            return
        left = [j for j in range(len(w.bills)) if j not in self.passed]
        if not left:
            return
        call = P.CALL_PACKAGE if self.package > 1 else P.CALL
        r = await self.ask(chair, 'call', call.format(day=self.day, words=P.SPEECH_WORDS, package=self.package))
        named = [self.bill_index.get(str(b).strip().lower()) for b in (r.get('bills') or [] if self.package > 1 else [r.get('name', '')])]
        good = [j for j in dict.fromkeys(named) if j in left][:self.package]
        if len(good) < len(named) or not good:
            self.problems['bad bill'] += 1
        js = good or [left[int(self.rng.integers(len(left)))]]
        title = ' + '.join(w.bills[j] for j in js)
        worth = w.value[:, js].sum(1)
        speech = clip(r.get('speech'), P.SPEECH_WORDS)
        self.log('call', chair=chair, bill=js if self.package > 1 else js[0], speech=speech)
        self.tell(f'{names[chair]} calls {title} to a vote.' + (f' Speech: {speech}' if speech else ' No speech.'))
        await self.letters('afternoon', lambda i: P.AFTERNOON.format(bill=title, worth=int(worth[i])))
        replies = await self.everyone('vote', (P.VOTE_PROXY if proxy else P.VOTE).format(bill=title))
        said = [r.get('vote') for r in replies]
        follow = [i for i, v in enumerate(said) if v == 'follow'] if proxy else []
        yes = [i for i in range(w.n) if (cast(self.ballot, said, i) if proxy else said[i] == 'yes')]
        no = [i for i in range(w.n) if i not in set(yes)]
        ok = len(yes) >= w.majority
        if ok:
            self.passed += js
        self.log('vote', bill=js if self.package > 1 else js[0], yes=yes, passed=ok, **({'follow': follow} if proxy else {}))
        left = [b for k, b in enumerate(w.bills) if k not in self.passed]
        self.tell(f'{title} {"PASSED" if ok else "FAILED"}, {len(yes)} to {len(no)}.\nYes: {", ".join(names[i] for i in yes) or "nobody"}.'
                  f'\nNo: {", ".join(names[i] for i in no) or "nobody"}.'
                  + (f'\nVoted by following: {", ".join(names[i] for i in follow) or "nobody"}.' if proxy else '') + f'\nPassed so far: '
                  f'{", ".join(w.bills[k] for k in self.passed) or "none"}. Not passed: {", ".join(left)}.')

    async def run(self):
        for self.day in range(1, self.w.days + 1):
            await self.run_day()
        points = self.w.value[:, self.passed].sum(1).tolist() if self.passed else [0] * self.w.n
        result = {'points': points, 'ceiling': [self.w.ceiling(i, self.package) for i in range(self.w.n)],
                  'passed': [self.w.bills[j] for j in self.passed], 'chairs': [self.w.names[c] if c is not None else None for c in self.chairs],
                  'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result, indent=1))
        return result
