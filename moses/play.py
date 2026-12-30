"""Play the city with models.

  python -m moses.play OUT --seed 1 --heads claude-opus-5-6,gpt-6.3-astra,gemini-4-neon,claude-sonnet-5-6,gpt-6.2-sol
  ... --rotate 1      the same city with every model moved one seat on; five turns give every model every seat
A head called 'script' is the simple builder in bots.py.
"""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
from clocktower import llm
from . import prompts as P
from .bots import Builder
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


async def play(out, world, heads, crowd, mayor, ledger, effort='low', crowd_effort='low', parallel=0, max_tokens=12000):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    system = P.system(world)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'years': world.years, 'revenue': world.revenue, 'toll': world.toll, 'others': world.others, 'heads': world.heads, 'models': heads,
        'crowd': crowd, 'mayor': mayor, 'effort': effort, 'crowd_effort': crowd_effort, 'system': system, 'cost': [[*k, v] for k, v in world.cost.items()],
        'dream': [[[*k, v] for k, v in d.items()] for d in world.dream]}, indent=1))
    calls = (out / 'calls.jsonl').open('a', buffering=1)
    client, gate = llm.make_client(), llm.limiter(parallel)

    def seat(model, name, eff):
        return ModelSeat(llm.conversation(client, system, P.SCHEMA, model=model, label=name, ledger=ledger, semaphore=gate, effort=eff,
                                          max_tokens=max_tokens, on_call=lambda c: calls.write(json.dumps(c) + '\n')))
    seats = [Builder(i) if m == 'script' else seat(m, n, effort) for i, (m, n) in enumerate(zip(heads, world.heads))]
    city = City(world, seats, lambda k, n, role: seat(mayor if role == 'mayor' else crowd[(k + world.seed) % len(crowd)], n, crowd_effort), out)
    for s in seats:
        s.city = city
    return await city.run()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--years', type=int, default=20)
    a.add_argument('--heads', default='claude-opus-5-6,gpt-6.3-astra,gemini-4-neon,claude-sonnet-5-6,gpt-6.2-sol')
    a.add_argument('--rotate', type=int, default=0)
    a.add_argument('--crowd', default='claude-haiku-5-5,gpt-6-luna,gpt-6.1-terra')
    a.add_argument('--mayor', default='gpt-6.1-terra')
    a.add_argument('--effort', default='low')
    a.add_argument('--crowd-effort', default='low')
    a.add_argument('--others', type=int, default=3, help='a wish somebody else opened is worth its points divided by this')
    a.add_argument('--parallel', type=int, default=0)
    a.add_argument('--budget', type=float, default=12)
    x = a.parse_args()
    heads = x.heads.split(',')
    k = x.rotate % 5
    heads = heads[-k:] + heads[:-k] if k else heads
    out = Path(x.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, make_world(x.seed, years=x.years, others=x.others), heads, x.crowd.split(','), x.mayor, ledger, x.effort, x.crowd_effort, x.parallel))
    print(f'{out.name}: ' + ', '.join(f'{m} {s}/{t}' for m, s, t in zip(heads, r['scores'], r['most'])),
          f'offices {r["offices"]} open {r["open"]} laws {r["laws"]} problems {r["problems"]} ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
