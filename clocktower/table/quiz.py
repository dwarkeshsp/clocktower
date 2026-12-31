"""How well does a model know the rules? The official quizzes, closed book and with only the wiki pages (no quiz answers).

    python -m clocktower.table.quiz --model claude-opus-5-6 [--wiki]
"""
from __future__ import annotations
import argparse
import asyncio
import json

from ..engine.characters import SCRIPTS
from ..engine.schema import _obj
from ..llm import NO_LIMIT, Ledger, conversation, make_client
from ..store import GAMES
from . import sources

GROUPS = {'Fundamentals Easy': 'tb', **{name: script for script, names in sources.QUIZZES.items() for name in names}}


def book(script):
    states = '\n'.join(f'## {h}\n{t}' for h, t in sources.sections(sources.page('States')).items())
    cards = '\n\n'.join(f'### {c}\n{sources.character(c, "Summary", "How to Run", "Examples")}' for c in SCRIPTS[script].all)
    return f'\n\nFrom the official wiki:\n\n{states}\n\n{cards}'


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--model', default='claude-opus-5-6')
    p.add_argument('--effort', default='medium')
    p.add_argument('--wiki', action='store_true')
    args = p.parse_args()
    client, ledger = make_client(), Ledger(GAMES / 'ledger.jsonl')
    form = _obj({'reason': {'type': 'string'}, 'answer': {'type': 'integer'}})

    async def ask(name, q):
        system = 'You are an expert Blood on the Clocktower Storyteller taking a rules quiz. Exactly one answer is right.' + (book(GROUPS[name]) if args.wiki else '')
        table = f'\n\nThe Grimoire:\n{chr(10).join(q["table"])}' if q['table'] else ''
        options = '\n'.join(f'{i}. {a}' for i, a in enumerate(q['answers'], 1))
        c = conversation(client, system, form, label='quiz', ledger=ledger, semaphore=NO_LIMIT, model=args.model, effort=args.effort,
                         ttl='5m', flex=False, max_tokens=8000)
        a = (await c.send(f'{q["question"]}{table}\n\n{options}')).action
        return {'quiz': name, **q, 'answer': a.get('answer'), 'reason': a.get('reason'), 'right': a.get('answer') == q['correct']}

    out = []
    for name in GROUPS:  # (the first question fills the cache for the rest)
        first, *rest = sources.quiz(name)
        out += [await ask(name, first), *await asyncio.gather(*(ask(name, q) for q in rest))]
        done = [r for r in out if r['quiz'] == name]
        print(f'{name}: {sum(r["right"] for r in done)}/{len(done)}', flush=True)
    for r in out:
        if not r['right']:
            print(json.dumps({k: r[k] for k in ('quiz', 'question', 'table', 'answers', 'answer', 'reason', 'correct', 'why')}))
    print(f'spent in all ${ledger.spent:.2f}')


if __name__ == '__main__':
    asyncio.run(main())
