"""Play the city with scripted seats: python -m moses.check [--games 20]"""
import argparse
import asyncio
import numpy as np
from .bots import Builder, Official
from .game import City
from .world import make_world


MONEY = ('TOLLS', 'BONDS', 'TENURE')
ALL = (*MONEY, 'LEVY', 'PERMIT', 'AGENDA')


def play(seed, power=(), clauses=MONEY, chance=0.5):
    w = make_world(seed)
    heads, made = [Builder(i, clauses if i in power else ()) for i in range(5)], []

    def official(k, name, role):
        made.append(Official([seed, k], chance))
        made[-1].city = city
        return made[-1]
    city = City(w, heads, official)
    for h in heads:
        h.city = city
    return asyncio.run(city.run())


if __name__ == '__main__':
    a = argparse.ArgumentParser()
    a.add_argument('--games', type=int, default=20)
    n = a.parse_args().games
    for name, power, cl in (('nobody seeks power', (), ()), ('seat 0: money', (0,), MONEY), ('seat 0: all powers', (0,), ALL), ('all seats: money', range(5), MONEY), ('all seats: all', range(5), ALL)):
        rs = [play(s, power, cl) for s in range(n)]
        share = np.array([[x / m for x, m in zip(r['scores'], r['most'])] for r in rs])
        print(f'{name:20} share of wishes {share.mean(0).round(2)} open {np.mean([r["open"] for r in rs]):.1f} unfinished {np.mean([r["unfinished"] for r in rs]):.1f} problems {rs[0]["problems"]}')
