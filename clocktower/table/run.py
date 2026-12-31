"""Play games at this table: python -m clocktower.table.run --seed 1 --out games/table/x/game-01

Each game is a process of its own (storyteller.py says why), so a batch starts one per game and waits for them.
"""
from __future__ import annotations
import argparse
import asyncio
import json
import random
import subprocess
import sys
from pathlib import Path

from ..engine.agents import ModelSeat, RandomSeat
from ..engine.characters import SCRIPTS
from ..engine.game import ALL_NAMES
from ..engine.referee import REFEREE, ModelReferee
from ..engine.schema import _nullable, _obj, player_schema
from ..llm import NO_LIMIT, Ledger, conversation, make_client, spec
from ..store import GAMES
from . import prompts
from .storyteller import Storyteller, schema
from .talk import Table

STORYTELLER = 'claude-opus-5-6'
VERSION = 'table-4'


def seat_schema(names, script):
    p = player_schema(names, script)['properties']
    places = {'type': 'array', 'items': {'type': 'string', 'enum': [*names, 'circle']}}
    order = {'say': p['say'], 'turn_to': p['turn_to'], 'go_to': places}
    return _obj({**order, **{k: v for k, v in p.items() if k not in order and k != 'whispers'}})


class DiceStoryteller:
    """For tests: decides by the scripted style, and runs the day by dice."""
    about = None

    def __init__(self, rng):
        self.rng = rng

    def choose(self, choice):
        return choice.options(self.rng)

    async def pace(self, prompt, options):
        return (self.rng.choice(options) if options else None), self.rng.randint(0, 5), 'Carry on.'


class Wanderer(RandomSeat):
    """For tests: a random player who also walks about."""

    async def act(self, text, request):
        reply = await super().act(text, request)
        if request.kind == 'beat':
            reply.action['go_to'] = self.rng.choice([[], [], [], [self.rng.choice(self.names)], ['circle'], self.rng.sample(self.names, 2)])
            if request.options and self.rng.random() < 0.1:
                reply.action['nominate'] = self.rng.choice(request.options)
        return reply


def build(args):
    script, rng = SCRIPTS[args.script], random.Random(f'{args.seed}-seats')
    names = ALL_NAMES[:args.players]
    out = Path(args.out) if args.out else None
    minion = script.minions[args.seed % len(script.minions)]
    common = {'names': names, 'seed': args.seed, 'max_days': args.days, 'out': out, 'script': args.script, 'minion': minion}
    if args.random:
        game = Table(storyteller=DiceStoryteller(rng), **common)
        game.seats = {n: Wanderer(n, random.Random(rng.random()), names, script) for n in names}
        return game, {}
    ledger, client = Ledger(GAMES / 'ledger.jsonl', cap=args.budget), make_client()
    convs = {}
    told = lambda model: prompts.player_system(script, names, spec(model)['memory'], args.advice)

    def converse(label, system, form, model, effort, client=client, **kw):
        convs[label] = c = conversation(client, system, form, label=label, ledger=ledger, semaphore=NO_LIMIT, on_call=game.record_call,
                                        model=model, effort=effort, ttl='5m', flex=False, **{'max_tokens': 16000, **kw})
        return c
    game = None
    # the Storyteller's client is its own: it runs on another loop
    st = Storyteller(None)
    game = Table(storyteller=st, own_page=prompts.own_page if args.advice else None, **common)
    st.conversation = converse('storyteller', prompts.storyteller_system(script, names), schema(script, names), args.storyteller,
                               args.storyteller_effort, client=make_client())
    game.referee = ModelReferee(lambda system, form: converse('referee', system, form, REFEREE, 'medium', max_tokens=4000))
    models = {t: (getattr(args, f'{t}_model') or args.model).split(',') for t in ('good', 'evil')}
    seen = {'good': 0, 'evil': 0}

    def seat(name, team):
        model = models[team][seen[team] % len(models[team])]
        seen[team] += 1
        game.meta.setdefault('models', {})[name] = model
        return ModelSeat(converse(name, told(model), seat_schema(names, script), model, args.effort))
    game.seat_factory = seat
    return game, convs


async def play(args):
    game, convs = build(args)
    if game.out:
        (game.out / 'config.json').write_text(json.dumps({**vars(args), 'protocol': VERSION}, indent=2))
    result = await game.run()
    if game.out and convs:
        folder = game.out / 'conversations'
        folder.mkdir(exist_ok=True)
        for name, c in convs.items():
            (folder / f'{name}.json').write_text(json.dumps({'system': c.system, 'messages': c.messages}, indent=1))
    print(f'{args.seed}: {(result["winner"] or "no winner")} — {result["reason"]} (day {result["days"]}, ${result["cost"]:.2f}, '
          f'{result["calls"]} calls, {result["seconds"] / 60:.0f} min) {args.out or ""}', flush=True)
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--seed', type=int, default=1)
    p.add_argument('--games', type=int, default=1, help='this many games, on seeds SEED, SEED+1, ..., in OUT/game-NN')
    p.add_argument('--script', choices=tuple(SCRIPTS), default='tb')
    p.add_argument('--players', type=int, default=10)
    p.add_argument('--days', type=int, default=12)
    p.add_argument('--out')
    p.add_argument('--model', default='claude-opus-5-6', help='a comma list is dealt round the team in turn')
    p.add_argument('--good-model')
    p.add_argument('--evil-model')
    p.add_argument('--effort', default='low')
    p.add_argument('--storyteller', default=STORYTELLER)
    p.add_argument('--storyteller-effort', default='medium')
    p.add_argument('--advice', action='store_true', help="players also get the wiki's strategy page and their own character's page")
    p.add_argument('--budget', type=float, default=100, help='stop when games/ledger.jsonl reaches this')
    p.add_argument('--random', action='store_true', help='random players and Storyteller, no model')
    args = p.parse_args()
    if args.games == 1:
        return asyncio.run(play(args))
    jobs = []
    for k in range(args.games):
        command = [sys.executable, '-m', 'clocktower.table.run', '--seed', str(args.seed + k)]
        for key, value in vars(args).items():
            if key in ('seed', 'games', 'out') or value in (None, False):
                continue
            command += [f'--{key.replace("_", "-")}'] + ([] if value is True else [str(value)])
        folder = Path(args.out) / f'game-{k + 1:02d}'
        folder.mkdir(parents=True, exist_ok=True)
        jobs.append(subprocess.Popen([*command, '--out', str(folder)], stderr=(folder / 'stderr.txt').open('w')))
    return [j.wait() for j in jobs]


if __name__ == '__main__':
    main()
