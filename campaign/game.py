"""The assembly itself. A seat is anything with `async act(step, text) -> dict`; the rules live only here."""
from __future__ import annotations
import asyncio
import json
from collections import Counter
from soapbox.game import Assembly, clip
from . import prompts as P


def score(w, plans, final):
    """(winning sponsor's number or None, points per member) from the last day's plans and backing."""
    tally = Counter(b for b in final if b is not None)
    top = [k for k, c in tally.items() if c == max(tally.values())]
    won = top[0] if len(top) == 1 and (w.rule == 'most' or tally[top[0]] >= w.majority) else None
    if won is None:
        return None, [0] * w.n
    return won, [w.worth(i, plans[won]) + P.BACKER * (b == won) + P.PRIZE * (i == w.sponsor[won]) for i, b in enumerate(final)]


class Campaign(Assembly):
    """Soapbox's assembly (news, letters, logging), with plans that their sponsors can rewrite every day."""

    def __init__(self, world, seats, out=None):
        super().__init__(world, seats, out, prompts=P)
        self.project = {p.lower(): k for k, p in enumerate(world.projects)}
        self.sponsors = {world.names[s].lower(): k for k, s in enumerate(world.sponsor)}
        self.plans = [None] * len(world.sponsor)

    def read_plan(self, k, reply):
        got = list(dict.fromkeys(self.project.get(str(p).strip().lower()) for p in reply.get('plan') or []))
        if len(got) == self.w.size and None not in got:
            return sorted(got)
        if self.plans[k] is None or got:
            self.problems['bad plan'] += 1
        if self.plans[k] is not None:
            return self.plans[k]
        got = [p for p in got if p is not None][:self.w.size]     # day 1: fill up at random
        rest = [p for p in self.rng.permutation(len(self.w.projects)).tolist() if p not in got]
        return sorted([*got, *rest][:self.w.size])

    async def announce(self):
        w = self.w
        text = P.ANNOUNCE.format(day=self.day, days=w.days, size=w.size, words=P.SPEECH_WORDS,
                                 keep=', or leave it empty to keep yesterday\'s' if self.day > 1 else '')
        replies = await asyncio.gather(*(self.ask(s, 'speak', text) for s in w.sponsor))
        said = []
        self.plans = [self.read_plan(k, r) for k, r in enumerate(replies)]
        for k in self.rng.permutation(len(w.sponsor)).tolist():
            speech = clip(replies[k].get('speech'), P.SPEECH_WORDS)
            self.log('speech', sponsor=k, member=w.sponsor[k], plan=self.plans[k], text=speech)
            said.append(f'{w.names[w.sponsor[k]]}. Plan: {", ".join(w.projects[p] for p in self.plans[k])}. Speech: {speech or "none"}')
        self.tell(f'Sponsors on day {self.day}:\n' + '\n'.join(said))

    def backed(self, reply):
        name = str(reply.get('back', '')).strip().lower()
        if name not in self.sponsors and name not in ('', 'none'):
            self.problems['unknown sponsor'] += 1
        return self.sponsors.get(name)

    async def run(self):
        w, K = self.w, len(self.w.sponsor)
        history = []
        for self.day in range(1, w.days + 1):
            await self.announce()
            last = self.day == w.days
            text = (P.FINAL if last else P.BACK).format(day=self.day, days=w.days)
            replies = await asyncio.gather(*(self.ask(i, 'final' if last else 'back', text) for i in range(w.n)))
            backing = [self.backed(r) for r in replies]
            self.log('backing', backing=backing)
            self.shares.append([backing.count(k) for k in range(K)])
            history.append(self.plans)
            if not last:
                groups = [(w.names[w.sponsor[k]], [w.names[i] for i, b in enumerate(backing) if b == k]) for k in range(K)]
                groups.sort(key=lambda g: -len(g[1]))
                none = [w.names[i] for i, b in enumerate(backing) if b is None]
                self.tell(f'Backing on day {self.day}:\n' + '\n'.join(
                    f'{g} ({len(m)}): {", ".join(m) or "nobody"}' for g, m in [*groups, ('None', none)]))
                self.deliver(replies)
        won, points = score(w, self.plans, backing)
        result = {'adopted': won, 'shares': self.shares, 'plans': history, 'points': points,
                  'approval': [[w.approval(p, P.BACKER) for p in day] for day in history],
                  'best_approval': w.approval(w.best(P.BACKER), P.BACKER), 'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result))
        return result
