"""Play assemblies with models.

  python -m soapbox.play OUT --seed 1 --pool claude-haiku-5-5,gpt-6-luna
  ... --sponsors claude-opus-5-6,claude-haiku-5-5     sponsors played by these models in turn (default: the pool)
  ... --rotate 1                                      the same world with the sponsors' models moved on one plan
"""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
import numpy as np
from clocktower import llm
from . import prompts as P
from .game import Assembly
from .world import make_world

# List prices, USD per million tokens, checked 2026-12-29. Haiku 5.5 costs 5x this for prompts over 100K tokens.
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


def cast(world, pool, sponsors=None, rotate=0):
    """The pool's models in equal numbers, seated at random by the world's seed; then the sponsors' models."""
    r = np.random.default_rng([world.seed, 5])
    models = [pool[k % len(pool)] for k in r.permutation(world.n)]
    for p, s in enumerate(world.sponsor):
        if sponsors:
            models[s] = sponsors[(p + rotate) % len(sponsors)]
    return models


async def play(out, world, models, effort, ledger, client=None, parallel=0, max_tokens=8000):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    system = P.system(world)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'days': world.days, 'names': world.names, 'plans': world.plans, 'table': world.table.tolist(),
        'sponsor': world.sponsor, 'regions': world.regions, 'knows': world.knows, 'models': models, 'effort': effort,
        'system': system}))
    client = client or llm.make_client()
    gate = llm.limiter(parallel)
    with (out / 'calls.jsonl').open('a', buffering=1) as calls:
        seats = [ModelSeat(llm.conversation(client, system, P.SCHEMA, model=m, label=world.names[i], ledger=ledger,
                                            semaphore=gate, effort=effort.get(m, effort['*']), max_tokens=max_tokens,
                                            on_call=lambda c: calls.write(json.dumps(c) + '\n')))
                 for i, m in enumerate(models)]
        return await Assembly(world, seats, out).run()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--members', type=int, default=100)
    a.add_argument('--days', type=int, default=6)
    a.add_argument('--facts', type=int, default=2)
    a.add_argument('--pool', default='claude-haiku-5-5,gpt-6-luna')
    a.add_argument('--sponsors')
    a.add_argument('--rotate', type=int, default=0)
    a.add_argument('--effort', default='low', help='e.g. low, or low,claude-opus-5-6=high')
    a.add_argument('--budget', type=float, default=5)
    a.add_argument('--parallel', type=int, default=0)
    x = a.parse_args()
    world = make_world(x.seed, x.members, x.days, x.facts)
    models = cast(world, x.pool.split(','), x.sponsors and x.sponsors.split(','), x.rotate)
    effort = {'*': 'low'}
    for e in x.effort.split(','):
        k, _, v = e.rpartition('=')
        effort[k or '*'] = v
    out = Path(x.out)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, world, models, effort, ledger, parallel=x.parallel))
    lead = [f'{world.plans[p]} {models[s]}' for p, s in enumerate(world.sponsor)]
    print(f'{out.name}: adopted {None if r["adopted"] is None else lead[r["adopted"]]}; {lead}; backers by day {r["shares"]}; '
          f'problems {r["problems"]}; ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
