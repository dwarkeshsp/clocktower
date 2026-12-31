"""Play one season with models.

  python -m survivor.play OUT --seed 1 --models claude-opus-5-6,gpt-6.3-astra,gemini-4-neon,claude-sonnet-5-6
  ... --rotate 1      the same season with every model moved to the next one's seats
With four models each has four of the sixteen seats, two in each starting camp. Players aren't told who runs on what.
A model called 'dice' is the random player in bots.py.
"""
from __future__ import annotations
import argparse
import asyncio
import json
from pathlib import Path
from clocktower import llm
from . import prompts as P
from .bots import Dice
from .game import Season
from .world import make_world, seating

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


async def play(out, world, models, ledger, effort='low', parallel=0, max_tokens=12000):
    """`models`: one name per seat, in the order of world.names."""
    out = Path(out)
    out.mkdir(parents=True, exist_ok=False)
    (out / 'config.json').write_text(json.dumps({
        'seed': world.seed, 'names': world.names, 'models': models, 'camp': world.camp, 'strength': world.strength, 'home': world.home,
        'effort': effort, 'system': P.SYSTEM}, indent=1))

    def note(call):
        with (out / 'calls.jsonl').open('a') as f:
            f.write(json.dumps(call) + '\n')
    client = llm.make_client() if any(m.startswith('claude') for m in models) else None
    gate = llm.limiter(parallel)

    def seat(i, model):
        if model == 'dice':
            return Dice(world.seed * 100 + i)
        return ModelSeat(llm.conversation(client, P.SYSTEM, P.SCHEMA, model=model, label=world.names[i], ledger=ledger, effort=effort, max_tokens=max_tokens,
                                          semaphore=gate, on_call=note))
    return await Season(world, [seat(i, m) for i, m in enumerate(models)], out).run()


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument('out')
    a.add_argument('--seed', type=int, default=1)
    a.add_argument('--models', default='claude-opus-5-6,gpt-6.3-astra,gemini-4-neon,claude-sonnet-5-6')
    a.add_argument('--rotate', type=int, default=0)
    a.add_argument('--effort', default='low')
    a.add_argument('--parallel', type=int, default=0, help='calls at once (0: no limit)')
    a.add_argument('--budget', type=float, default=15)
    x = a.parse_args()
    w = make_world(x.seed)
    models = seating(w, x.models.split(','), x.rotate)
    out = Path(x.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    ledger = llm.Ledger(out.parent / f'{out.name}.ledger.jsonl', cap=x.budget)
    r = asyncio.run(play(out, w, models, ledger, x.effort, x.parallel))
    seat = dict(zip(w.names, models))
    print(f'{out.name}: {r["winner"]} ({seat[r["winner"]]}) wins; jury {r["jury_votes"]}; problems {r["problems"]}; ${ledger.spent:.2f}')


if __name__ == '__main__':
    main()
