"""No model calls: do the numbers create the intended problem? python -m cloakroom.check_world"""
import numpy as np
from .world import make_world

def summary(seeds=200, **kw):
    out = []
    for s in range(seeds):
        w = make_world(s, **kw); v = w.value; r = np.random.default_rng(s)
        sincere = ((v > 0).sum(0) >= w.majority).sum()
        rand = v[:, r.choice(v.shape[1], w.days, replace=False)].sum(1)
        me = 0
        mine = np.argsort(-v[me])[:w.days]; mine = mine[v[me][mine] > 0]
        best = np.argsort(-v.sum(0))[:w.days]
        # the bills that leave the most members ahead, chosen greedily
        chosen, tot = [], np.zeros(w.n)
        for _ in range(w.days):
            b = max((b for b in range(v.shape[1]) if b not in chosen), key=lambda b: np.minimum(tot + v[:, b], 8).sum())
            chosen.append(b); tot = tot + v[:, b]
        out.append([sincere, rand.mean(), (rand > 0).mean(), v[:, best].sum(1).mean(), (tot > 0).mean(),
                    v[me, mine].sum(), v[me, best].sum(), v[me].clip(0).astype(bool).sum()])
    return dict(zip(['bills passing sincerely', 'mean if random bills pass', 'share ahead, random', 'mean, best bills',
                     'share ahead, widest deal', 'one member, all own bills', 'one member, best-for-all bills',
                     'bills a member wants'], np.round(np.mean(out, 0), 2)))

if __name__ == '__main__':
    for kw in (dict(), dict(members=21, bills=16, days=8), dict(want=.3), dict(want=.2), dict(days=8)):
        print(kw, *(f'\n   {k}: {v}' for k, v in summary(**kw).items()))
