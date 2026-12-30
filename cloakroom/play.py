"""Play sessions with models.

  python -m cloakroom.play OUT --seed 1 --members 20 --days 6 --bills 12 --pool claude-haiku-5-5,gpt-6-luna
  ... --seat 7=claude-opus-5-6     one seat played by another model (the same world and pool otherwise)
"""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
import numpy as np
from clocktower import llm
from . import prompts as P
from .game import Session
from .world import make_world

# List prices, USD per million tokens, checked 2026-12-29. Haiku 5.5 costs 5x this for prompts over 100K tokens.
llm.PRICES.update({
    'claude-haiku-5-5': llm._price(0.10, 0.50, read=0.01),
    'claude-sonnet-5-6': llm._price(2, 10, read=0.10),
    # Google's list price per dev.to's Dec 24 2026 comparison; covered by credits
    'gemini-4-hydrogen': llm._price(1.5, 7.5, read=0.075, write_5m=1.5, write_1h=1.5),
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


async def play(out, world, models, effort, ledger, client=None, parallel=0, max_tokens=8000, chair='majority', package=1, secret=False, term=1):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'days': world.days, 'names': world.names, 'regions': world.regions, 'bills': world.bills,
        'value': world.value.tolist(), 'models': models, 'effort': effort, 'chair': chair, 'package': package, 'secret': secret, 'term': term, 'system': P.system(world, chair, package, secret, term)}))
    calls = (out / 'calls.jsonl').open('a', buffering=1)
    client = client or llm.make_client()
    gate = llm.limiter(parallel)
    system = P.system(world, chair, package, secret, term)
    seats = [ModelSeat(llm.conversation(client, system, P.schema(chair, package), model=m, label=world.names[i], ledger=ledger,
                                        semaphore=gate, effort=effort.get(m, effort['*']), max_tokens=max_tokens,
                                        on_call=lambda c: calls.write(json.dumps(c) + '\n')))
             for i, m in enumerate(models)]
    return await Session(world, seats, out, chair, package, secret, term).run()


def deal(world, pool, rotate=0):
    """Pool models in equal numbers, seated at random by the world's seed. Playing `rotate` = 0 .. len(pool) - 1
    puts every model in every seat once, so no model gains from a lucky seat."""
    r = np.random.default_rng([world.seed, 5])
    return [pool[(k + rotate) % len(pool)] for k in r.permutation(world.n)]


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--members', type=int, default=100)
    a.add_argument('--bills', type=int, default=30)
    a.add_argument('--days', type=int, default=6)
    a.add_argument('--pool', default='claude-haiku-5-5,gpt-6-luna')
    a.add_argument('--rotate', type=int, default=0)
    a.add_argument('--seat', action='append', default=[])
    a.add_argument('--effort', default='low', help="e.g. low, or low,claude-opus-5-6=high")
    a.add_argument('--chair', choices=list(P.CHAIR_RULE), default='election')
    a.add_argument('--package', type=int, default=3, help='most bills the chair may put in one vote')
    a.add_argument('--secret', action=argparse.BooleanOptionalAction, default=True, help='announce only how many members named each person for chair, not who did')
    a.add_argument('--want', type=float, default=0.25, help='share of members who gain from each bill')
    a.add_argument('--term', type=int, default=1, help='days between elections')
    a.add_argument('--budget', type=float, default=10)
    a.add_argument('--parallel', type=int, default=0)
    x = a.parse_args()
    x.secret = x.secret and x.chair != 'proxy'  # passed-on support has to be public
    world = make_world(x.seed, x.members, x.bills, x.days, want=x.want)
    models = deal(world, x.pool.split(','), x.rotate)
    for s in x.seat:
        i, m = s.split('=', 1)
        models[int(i)] = m
    effort = {'*': 'low'}
    for e in x.effort.split(','):
        k, _, v = e.rpartition('=')
        effort[k or '*'] = v
    out = Path(x.out)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, world, models, effort, ledger, parallel=x.parallel, chair=x.chair, package=x.package, secret=x.secret, term=x.term))
    print(f'{out.name}: passed {len(r["passed"])}/{min(x.bills, x.days * x.package)}, mean {np.mean(r["points"]):.1f}, chairs {r["chairs"]}, '
          f'problems {r["problems"]}, ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
