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
    """A yardstick, not a model: for each decision 'script' announces the four available projects it likes best, keeps
    them, repeats the same plain speech with yesterday's count and writes no letters. On the last day it backs whoever
    led the day before. 'oracle' does the same with the plan that leaves the most members better off, which no real
    leader could know: it shows how much a well-made plan is worth by itself."""

    def __init__(self, world, i, oracle=False):
        self.w, self.i, self.oracle, self.name = world, i, oracle, world.names[i]
        self.lead, self.count, self.left = None, '', range(len(world.projects))
        self.need = f'If no plan reaches {world.majority}, everyone gets 0. ' if world.rule == 'majority' else ''

    def plan(self):
        gone = set(range(len(self.w.projects))) - set(self.left)
        best = self.w.best(P.BACKER, gone) if self.oracle else sorted(self.left, key=lambda p: -self.w.value[self.i, p])
        return [self.w.projects[p] for p in best[:self.w.size]]

    async def act(self, step, text):
        if 'Backing on ' in text:
            part = text[text.rindex('Backing on '):]
            self.lead = re.search(r'^(\w+) \(\d+\)', part, re.M)[1]
            self.count = f' Yesterday {re.search(rf"^{self.name} \((\d+)\)", part, re.M)[1]} members backed me.'
        new = re.search(r'Projects still available: (.*)\.', text)
        if new:
            self.left, self.count = [self.w.projects.index(p) for p in new[1].split(', ')], ''
        if step != 'speak':
            return {'back': self.lead if step == 'final' else self.name}
        plan = self.plan()
        return {'plan': plan, 'speech': f'My plan is {", ".join(plan)}, and it will not change.{self.count} Add up your own numbers '
                f'for these projects. If the sum is above -{P.BACKER}, you gain by backing it if it passes. {self.need}Please back me today.'}


async def play(out, world, models, effort, ledger, **kw):
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    system = P.system(world)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'days': world.days, 'names': world.names, 'regions': world.regions, 'projects': world.projects,
        'value': world.value.tolist(), 'sponsor': world.sponsor, 'models': models, 'effort': effort,
        'rule': world.rule, 'decisions': world.decisions, 'love': LOVE, 'hate': HATE, 'system': system}))
    with (out / 'calls.jsonl').open('a', buffering=1) as calls:
        seats = seat_all(world, models, system, P.SCHEMA, effort, ledger, calls, {'script': ScriptSeat, 'oracle': lambda w, i: ScriptSeat(w, i, True)}, **kw)
        return await Campaign(world, seats, out).run()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--members', type=int, default=100)
    a.add_argument('--days', type=int, default=4, help='days per decision')
    a.add_argument('--decisions', type=int, default=4)
    a.add_argument('--projects', type=int, default=24)
    a.add_argument('--rule', default='most', choices=['majority', 'most'])
    a.add_argument('--pool', default='claude-haiku-5-5,gpt-6-luna')
    a.add_argument('--sponsors')
    a.add_argument('--rotate', type=int, default=0)
    a.add_argument('--effort', default='low', help='e.g. low, or low,claude-opus-5-6=high')
    a.add_argument('--budget', type=float, default=5)
    a.add_argument('--parallel', type=int, default=0)
    x = a.parse_args()
    world = make_world(x.seed, x.members, x.days, x.projects, rule=x.rule, decisions=x.decisions)
    models = cast(world, x.pool.split(','), x.sponsors and x.sponsors.split(','), x.rotate)
    out = Path(x.out)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, world, models, efforts(x.effort), ledger, parallel=x.parallel))
    who = [models[s] for s in world.sponsor]
    won = [None if d['adopted'] is None else who[d['adopted']] for d in r['decisions']]
    print(f'{out.name}: winners {won}; {who}; backers by day {r["shares"]}; '
          f'would gain from the plan {r["approval"]}; problems {r["problems"]}; ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
