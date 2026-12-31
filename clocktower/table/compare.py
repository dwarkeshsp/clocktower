"""Which of two tables sounds more like people? Blind pairs of whole days, judged by models that didn't play in them.

    python -m clocktower.table.compare --new games/table/r2-sheet --old /mnt/project-files/tb/games/n22-opus --day 1
"""
from __future__ import annotations
import argparse
import asyncio
import json
from collections import Counter
from pathlib import Path

from ..engine.schema import _obj
from ..llm import NO_LIMIT, Ledger, conversation, make_client
from ..store import GAMES

ASK = """You know Blood on the Clocktower well and have sat at many real tables. Below are two transcripts, A and B, each of one day of a different game. The names are made up, and only what players said, who heard it and how they voted is shown. Judge how it is played and talked, not who plays well or how long the transcript is. For each question answer "A", "B" or "tie", then say why in a few sentences, quoting short examples.
- human: which sounds more like real people at a real table, in how they talk, whom they talk to and when?
- fresh: which has less repetition of the same points and phrases?
- tactics: which has more of the lying, trading, scheming and testing that real groups enjoy?
- score_a, score_b: how much each would pass for a real table's transcript, 1 (not at all) to 10 (completely)."""


def day_text(folder, day):
    out = []
    for line in (folder / 'events.jsonl').open():
        e = json.loads(line)
        d, k = e['data'], e['kind']
        if e['day'] != day or e['phase'] == 'night':
            continue
        if k == 'whisper': out.append(f'[{d["from"]} privately to {" and ".join(d["to"])}] {d["text"]}')
        elif k == 'say': out.append(f'{d["speaker"]}: {d["text"]}')
        elif k == 'nomination': out.append(f'{d["nominator"]} nominates {d["nominee"]}: {d["text"]}')
        elif k == 'defense': out.append(f'{d["nominee"]}, in defense: {d["text"]}')
        elif k == 'vote': out.append(f'({d["voter"]} votes {"yes" if d["yes"] else "no"}){" " + d["text"] if d.get("text") else ""}')
        elif k == 'execution': out.append(f'({d["player"]} is executed.)')
        elif k == 'dawn': out.append(f'(Died in the night: {", ".join(d["deaths"]) or "nobody"}.)')
        elif k == 'slayer': out.append(f'({d["shooter"]} shoots {d["target"]} as the Slayer.)')
    return '\n'.join(out)


async def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--new', required=True)
    p.add_argument('--old', required=True)
    p.add_argument('--day', type=int, default=1)
    p.add_argument('--judges', default='gpt-6.3-astra,gemini-4-neon')
    p.add_argument('--pairs', type=int, default=4)
    args = p.parse_args()
    client, ledger = make_client(), Ledger(GAMES / 'ledger.jsonl')
    pick = {'type': 'string', 'enum': ['A', 'B', 'tie']}
    form = _obj({'why': {'type': 'string'}, 'human': pick, 'fresh': pick, 'tactics': pick, 'score_a': {'type': 'integer'}, 'score_b': {'type': 'integer'}})
    days = {side: [t for f in sorted(Path(getattr(args, side)).iterdir()) if (f / 'events.jsonl').exists() and (t := day_text(f, args.day))]
            for side in ('new', 'old')}

    async def judge(model, i, flip):
        new, old = days['new'][i % len(days['new'])], days['old'][i % len(days['old'])]
        a, b = (old, new) if flip else (new, old)
        c = conversation(client, ASK, form, label='judge', ledger=ledger, semaphore=NO_LIMIT, model=model, effort='low', ttl='5m', flex=False, max_tokens=8000)
        r = (await c.send(f'TRANSCRIPT A\n{a}\n\nTRANSCRIPT B\n{b}')).action
        who = {'A': 'old' if flip else 'new', 'B': 'new' if flip else 'old', 'tie': 'tie'}
        return {'judge': model, **{k: who[r[k]] for k in ('human', 'fresh', 'tactics')}, 'new': r['score_b' if flip else 'score_a'],
                'old': r['score_a' if flip else 'score_b'], 'new_is': 'B' if flip else 'A', 'why': r['why']}
    out = await asyncio.gather(*(judge(m, i, f) for m in args.judges.split(',') for i in range(args.pairs) for f in (False, True)))
    for m in args.judges.split(','):
        mine = [r for r in out if r['judge'] == m]
        print(m, {k: dict(Counter(r[k] for r in mine)) for k in ('human', 'fresh', 'tactics')},
              {k: round(sum(r[k] for r in mine) / len(mine), 1) for k in ('new', 'old')})
    for r in out:
        print(json.dumps(r))


if __name__ == '__main__':
    asyncio.run(main())
