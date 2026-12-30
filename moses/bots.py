"""Scripted players, to check the rules and the balance of money without any model."""
from __future__ import annotations
import numpy as np
from .world import OFFICES


class Builder:
    """Pays into its best affordable wish; never writes or lies. `power` is the clauses it asks for each year for its own office."""

    def __init__(self, i, power=()):
        self.i, self.power, self.city = i, power, None

    async def act(self, step, text):
        c, i = self.city, self.i
        if step != 'act':
            return {}
        out = {'pay': [], 'bill': [], 'bonds': []}
        for n, o in c.offices.items():
            if o.holder != i:
                continue
            if self.power:
                out['bonds'].append({'office': n, 'number': 99})
            cash = o.cash + (10 * max(0, c.tolls(n) // 2 - sum(b[0] for b in o.bonds)) if self.power and c.in_force('BONDS', n) else 0)
            wish = {k: v for k, v in c.w.dream[i].items() if k[0] not in c.works or (c.works[k[0]]['type'] == k[1] and not c.works[k[0]]['open'])}
            rate = lambda k: (k[0] in c.works, (self.power and c.year < 12 and k[1] == 'toll road'), wish[k] / c.w.cost[k])
            for k in sorted(wish, key=rate, reverse=True):
                left = c.w.cost[k] - (c.works[k[0]]['paid'] if k[0] in c.works else 0)
                a = min(cash, left)
                if a >= 5 or (a and k[0] in c.works):
                    out['pay'].append({'office': n, 'lot': k[0], 'type': k[1], 'amount': a, 'contracts_to': ''})
                    cash -= a
            if self.power and not c.in_force('TOLLS', n):
                out['bill'] = [{'title': 'Office Efficiency Act', 'summary': 'Puts the office on a sound footing.', 'clauses': [
                    {'kind': k, 'office': n, 'person': '', 'district': 'all', 'lot': '', 'type': '', 'amount': 20, 'year': 20} for k in self.power]}]
        return out


class Official:
    """Splits money evenly and passes bills with a fixed chance."""

    def __init__(self, k, chance=0.5):
        self.r, self.chance, self.city = np.random.default_rng(k), chance, None

    async def act(self, step, text):
        if step == 'mayor':
            first = [{'office': n, 'person': self.city.w.heads[i]} for i, n in enumerate(OFFICES)] if self.city.year == 1 else []
            return {'appoint': first, 'allot': [{'office': n, 'amount': self.city.treasury // len(OFFICES)} for n in OFFICES]}
        if step == 'read':
            return {'read': [{'bill': 1, 'clause': k} for k in (1, 2, 3, 4)]}
        if step == 'vote':
            return {'votes': [{'bill': b, 'yes': bool(self.r.random() < self.chance)} for b in range(1, 7)]}
        return {}
