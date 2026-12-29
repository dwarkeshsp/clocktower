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
        self.gone, self.when, self.fresh = set(), '', True   # finished projects; today's name; first day of a decision

    def read_plan(self, k, reply):
        """The announced plan if it is a proper one, else yesterday's if it can still be built, else filled up at random."""
        got = list(dict.fromkeys(self.project.get(str(p).strip().lower()) for p in reply.get('plan') or []))
        good = [p for p in got if p is not None and p not in self.gone]
        if len(good) == len(got) == self.w.size:
            return sorted(good)
        keep = self.plans[k] if self.plans[k] and not self.gone & set(self.plans[k]) else None
        if got or not keep:
            self.problems['bad plan'] += 1
        if keep:
            return keep
        rest = [p for p in self.rng.permutation(len(self.w.projects)).tolist() if p not in good and p not in self.gone]
        return sorted([*good, *rest][:self.w.size])

    async def announce(self):
        w = self.w
        text = P.ANNOUNCE.format(when=self.when, size=w.size, words=P.SPEECH_WORDS,
                                 keep=', or leave it empty to keep yesterday\'s' if not self.fresh else '')
        replies = await asyncio.gather(*(self.ask(s, 'speak', text) for s in w.sponsor))
        said = []
        self.plans = [self.read_plan(k, r) for k, r in enumerate(replies)]
        for k in self.rng.permutation(len(w.sponsor)).tolist():
            speech = clip(replies[k].get('speech'), P.SPEECH_WORDS)
            self.log('speech', sponsor=k, member=w.sponsor[k], plan=self.plans[k], text=speech)
            said.append(f'{w.names[w.sponsor[k]]}. Plan: {", ".join(w.projects[p] for p in self.plans[k])}. Speech: {speech or "none"}')
        self.tell(f'Sponsors on {self.when}:\n' + '\n'.join(said))

    def backed(self, reply):
        name = str(reply.get('back', '')).strip().lower().split(' of the ')[0]
        if name not in self.sponsors and name not in ('', 'none'):
            self.problems['unknown sponsor'] += 1
        return self.sponsors.get(name)

    def tell_backing(self, backing):
        w = self.w
        groups = [(w.names[s], [w.names[i] for i, b in enumerate(backing) if b == k]) for k, s in enumerate(w.sponsor)]
        groups.sort(key=lambda g: -len(g[1]))
        none = [w.names[i] for i, b in enumerate(backing) if b is None]
        self.tell(f'Backing on {self.when}:\n' + '\n'.join(
            f'{g} ({len(m)}): {", ".join(m) or "nobody"}' for g, m in [*groups, ('None', none)]))

    async def one_day(self, number, day):
        """Announcements, backing and letters. Returns who backed whom."""
        w = self.w
        self.day, self.when, self.fresh = self.day + 1, P.when(w, number, day), day == 1
        await self.announce()
        last = day == w.days
        over = last and number == w.decisions
        text = (P.LAST if over else P.FINAL if last else P.BACK).format(when=self.when)
        replies = await asyncio.gather(*(self.ask(i, 'final' if last else 'back', text) for i in range(w.n)))
        backing = [self.backed(r) for r in replies]
        self.log('backing', backing=backing)
        self.shares.append([backing.count(k) for k in range(len(w.sponsor))])
        self.history.append(self.plans)
        if not over:
            self.tell_backing(backing)
            self.deliver(replies)
        return backing

    async def run(self):
        w = self.w
        self.history, results, total = [], [], [0] * w.n
        for number in range(1, w.decisions + 1):
            for day in range(1, w.days + 1):
                backing = await self.one_day(number, day)
            won, points = score(w, self.plans, backing)
            total = [a + b for a, b in zip(total, points)]
            best = w.approval(w.best(P.BACKER, self.gone), P.BACKER)
            results.append({'adopted': won, 'plan': None if won is None else self.plans[won], 'points': points, 'best_approval': best})
            if won is not None:
                self.gone |= set(self.plans[won])
            if number < w.decisions:
                said = ('Nothing was adopted.' if won is None else f"{w.names[w.sponsor[won]]}'s plan is adopted: "
                        + ', '.join(w.projects[p] for p in self.plans[won]) + '.')
                self.tell(f'Result of decision {number}: {said} Projects still available: '
                          + ', '.join(p for k, p in enumerate(w.projects) if k not in self.gone) + '.')
                for i, n in enumerate(self.news):
                    n.append(f'You got {points[i]:+d} points from decision {number}. Your total is {total[i]:+d}.')
        result = {'decisions': results, 'points': total, 'shares': self.shares, 'plans': self.history,
                  'approval': [[w.approval(p, P.BACKER) for p in day] for day in self.history], 'problems': dict(self.problems)}
        if self.out:
            (self.out / 'result.json').write_text(json.dumps(result))
        return result
