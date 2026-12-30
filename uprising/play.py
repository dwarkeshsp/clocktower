"""Play the city with models.

  python -m uprising.play OUT --seed 1 --citizens 200 --pool claude-haiku-5-5,gpt-6-luna
  ... --focal 0=claude-opus-5-6     the first well-connected citizen is played by another model, all else equal
  ... --focal foe=claude-opus-5-6   the same for the best-connected loyalist
"""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
import numpy as np
from clocktower import llm
from . import prompts as P
from .game import City
from .world import make_world

# List prices, USD per million tokens, checked 2026-12-29 by the parliament thread.
llm.PRICES.update({
    'claude-haiku-5-5': llm._price(0.10, 0.50, read=0.01),
    'claude-sonnet-5-6': llm._price(2, 10, read=0.10),
    'gpt-6-luna': llm._price(0.10, 0.50, read=0.01),
    'gpt-6.1-terra': llm._price(1, 5, read=0.05),
    'gpt-6.2-sol': llm._price(2, 10, read=0.10, write_5m=2.5, write_1h=2.5),
})
for m in ('claude-haiku-5-5', 'claude-sonnet-5-6'):
    llm.MODELS.setdefault(m, {'can_disable_thinking': False})


class ModelSeat:
    def __init__(self, conv):
        self.conv = conv

    async def act(self, step, text):
        return (await self.conv.send(text, {'step': step})).action


async def play(out, world, models, effort, ledger, client=None, parallel=0, max_tokens=8000, seat_effort=None, words=P, game=City, extra=None):
    seat_effort = seat_effort or {}
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    system = words.system(world)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'names': world.names, 'district': world.district, 'friends': world.friends,
        'worth': world.worth.tolist(), 'need': world.need, 'arrests': world.arrests, 'last': world.last, 'away': world.away, 'knows': world.knows,
        'hubs': world.hubs, 'reach': world.reach, 'files': world.files, 'leaks': world.leaks, 'models': models, 'effort': effort, 'seat_effort': seat_effort, 'system': system, **(extra or {})}))
    calls = (out / 'calls.jsonl').open('a', buffering=1)
    client = client or llm.make_client()
    gate = llm.limiter(parallel)
    seats = [ModelSeat(llm.conversation(client, system, words.SCHEMA, model=m, label=world.names[i], ledger=ledger,
                                        semaphore=gate, effort=seat_effort.get(i) or effort.get(m, effort['*']), max_tokens=max_tokens,
                                        on_call=lambda c: calls.write(json.dumps(c) + '\n')))
             for i, m in enumerate(models)]
    return await game(world, seats, out).run()


def deal(world, pool):
    r = np.random.default_rng([world.seed, 5])
    return [pool[k % len(pool)] for k in r.permutation(world.n)]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--citizens', type=int, default=200)
    a.add_argument('--need', type=float, default=0.4)
    a.add_argument('--reach', action='store_true', help='citizens may write to anyone whose name they have heard')
    a.add_argument('--files', choices=['sealed', 'opened'], help='the informer game: nobody is loyal, and snitching pays')
    a.add_argument('--leaks', action='store_true', help='with --files: each night a random citizen finds proof against one informer')
    a.add_argument('--pool', default='claude-haiku-5-5,gpt-6-luna')
    a.add_argument('--focal', action='append', default=[])
    a.add_argument('--focal-effort', help='effort for the --focal seats only, whatever the crowd uses')
    a.add_argument('--effort', default='low', help='e.g. low, or low,claude-opus-5-6=high')
    a.add_argument('--budget', type=float, default=5)
    a.add_argument('--parallel', type=int, default=0)
    x = a.parse_args()
    world = make_world(x.seed, x.citizens, x.need)
    world.reach = x.reach
    world.leaks = x.leaks
    if x.files:
        world.tempt(x.files)
    models = deal(world, x.pool.split(','))
    focal = {}
    for s in x.focal:
        k, m = s.split('=', 1)
        i = world.foe if k == 'foe' else world.hubs[int(k)]
        models[i] = m
        if x.focal_effort:
            focal[i] = x.focal_effort
    effort = {'*': 'low'}
    for e in x.effort.split(','):
        k, _, v = e.rpartition('=')
        effort[k or '*'] = v
    out = Path(x.out)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, world, models, effort, ledger, parallel=x.parallel, seat_effort=focal))
    hub = world.hubs[0]
    print(f'{out.name}: fell={r["fell"]} day {r["days"]}/{world.last} rose {r["counts"]} need {r["need"]} held {r["held"]} '
          f'leaders {r["leaders"]} hub {world.names[hub]} {r["points"][hub]:+d} mean {np.mean(r["points"]):.1f} '
          f'problems {r["problems"]} ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
