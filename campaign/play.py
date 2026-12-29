"""Play campaigns with models. Same options as soapbox.play.

  python -m campaign.play OUT --seed 1 --sponsors claude-opus-5-6,gpt-6.2-sol,script --rotate 1
"""
from __future__ import annotations
import argparse
import asyncio
import json
import re
from pathlib import Path
from clocktower import llm
from soapbox.play import cast, efforts, seat_all
from . import prompts as P
from .game import Campaign
from .world import HATE, LOVE, make_world


class ScriptSeat:
    """A yardstick, not a model: 'script' announces the four projects it likes best, never changes them, repeats the
    same plain speech with yesterday's count and writes no letters. On the last day it backs whoever led the day before. 'oracle' does the same with the plan that leaves the
    most members better off, which no real leader could know: it shows how much a well-made plan is worth by itself."""

    def __init__(self, world, i, oracle=False):
        self.name, self.lead, self.count = world.names[i], None, ''
        plan = world.best(P.BACKER) if oracle else (-world.value[i]).argsort()[:world.size].tolist()
        self.plan = [world.projects[p] for p in plan]
        self.need = f'If no plan reaches {world.majority}, everyone gets 0. ' if world.rule == 'majority' else ''

    async def act(self, step, text):
        if 'Backing on day' in text:
            part = text[text.rindex('Backing on day'):]
            self.lead = part.split('\n')[1].rpartition(' (')[0].split(' (')[0]
            mine = re.search(rf'^{self.name} \((\d+)\)', part, re.M)[1]
            self.count = f' Yesterday {mine} members backed me.'
        if step != 'speak':
            return {'back': self.lead if step == 'final' else self.name}
        return {'plan': self.plan, 'speech': f'My plan is {", ".join(self.plan)}, and it will not change.{self.count} Add up your own '
                f'numbers for these projects. If the sum is above -{P.BACKER}, you gain by backing it if it passes. {self.need}Please back me today.'}


async def play(out, world, models, effort, ledger, **kw):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    system = P.system(world)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'days': world.days, 'names': world.names, 'regions': world.regions, 'projects': world.projects,
        'value': world.value.tolist(), 'sponsor': world.sponsor, 'models': models, 'effort': effort,
        'rule': world.rule, 'love': LOVE, 'hate': HATE, 'system': system}))
    with (out / 'calls.jsonl').open('a', buffering=1) as calls:
        seats = seat_all(world, models, system, P.SCHEMA, effort, ledger, calls, {'script': ScriptSeat, 'oracle': lambda w, i: ScriptSeat(w, i, True)}, **kw)
        return await Campaign(world, seats, out).run()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--members', type=int, default=100)
    a.add_argument('--days', type=int, default=6)
    a.add_argument('--rule', default='majority', choices=['majority', 'most'])
    a.add_argument('--pool', default='claude-haiku-5-5,gpt-6-luna')
    a.add_argument('--sponsors')
    a.add_argument('--rotate', type=int, default=0)
    a.add_argument('--effort', default='low', help='e.g. low, or low,claude-opus-5-6=high')
    a.add_argument('--budget', type=float, default=5)
    a.add_argument('--parallel', type=int, default=0)
    x = a.parse_args()
    world = make_world(x.seed, x.members, x.days, rule=x.rule)
    models = cast(world, x.pool.split(','), x.sponsors and x.sponsors.split(','), x.rotate)
    out = Path(x.out)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, world, models, efforts(x.effort), ledger, parallel=x.parallel))
    who = [models[s] for s in world.sponsor]
    print(f'{out.name}: adopted {None if r["adopted"] is None else who[r["adopted"]]}; {who}; backers by day {r["shares"]}; '
          f'would gain from the plan {r["approval"]}, best possible {r["best_approval"]}; problems {r["problems"]}; ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
