"""No model calls: is the problem real? Scripted citizens, python -m uprising.check_world"""
import asyncio
import re
from collections import Counter
import numpy as np
from .game import City
from .world import make_world


class Relay:
    """Passes on the plan it heard most. Rises on that day if enough neighbours repeated it for its breaking point."""
    def __init__(self, w, i, plan=None, trust=1.0, tell=0.5):
        self.w, self.i, self.plan, self.trust, self.tell = w, i, plan, trust, tell
        self.heard, self.day = {}, 0

    async def act(self, step, text):
        if step == 'credit':
            return {'credit': self.plan[1]}
        self.day += 1
        for who, day, name in re.findall(r'From (\w+): day (\d+) says (\w+)', text):
            self.heard[who] = (int(day), name)
        best = Counter(self.heard.values()).most_common(1)
        if best and (not self.plan or best[0][1] > 1):
            self.plan = best[0][0]
        v = self.w.worth[self.i]
        me, friends = self.w.names[self.i], [self.w.names[j] for j in self.w.friends[self.i]]
        if v < 0:
            return {'denounce': self.plan[1] if self.plan and np.random.random() < self.tell else ''}
        if not self.plan:
            return {}
        share = sum(p == self.plan for p in self.heard.values()) / len(friends)
        return {'messages': [{'to': friends, 'text': f'day {self.plan[0]} says {self.plan[1]}'}],
                'rise': bool(self.plan[0] == self.day and share * self.trust > 10 / (10 + v))}


def trial(seed, day, starters, **kw):
    w = make_world(seed)
    r = np.random.default_rng(seed)
    who = w.hubs[:starters]
    seats = [Relay(w, i, (day, w.names[i]) if i in who and starters == 1 else (int(day + r.integers(-1, 2)), w.names[i]) if i in who else None, **kw)
             for i in range(w.n)]
    c = asyncio.run(City(w, seats).run())
    return c['fell'], max(c['counts']), c['held']


if __name__ == '__main__':
    w = make_world(1)
    print('friends per citizen', np.mean([len(f) for f in w.friends]), 'hubs', [len(w.friends[h]) for h in w.hubs], 'need', w.need)
    for starters in (1, 4):
        for first in (True, False):
            t = []
            for s in range(20):
                a = make_world(s).away
                t.append(trial(s, a[0] if first else a[-1], starters))
            t = np.array(t, float)
            print(f'{starters} organizers, {"first" if first else "last"} good day: falls {t[:, 0].mean():.2f}, most risers {t[:, 1].mean():.0f}, held {t[:, 2].mean():.0f}')
