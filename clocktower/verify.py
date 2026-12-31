"""Play recorded games again and check that they come out the same.

Each model turn is answered with the reply recorded in calls.jsonl, so nothing is spent. The engine deals the same
characters from the same seed and must then produce the recorded events, one for one, and the same winner. This is how a
change to clocktower/engine/ is shown to leave play alone (benchmark.py): every game must match, and the digest of
everything the players were shown must be the same before and after the change.

    python -m clocktower fetch 'v17/f9*'               # the logs (events.jsonl and calls.jsonl are not in git)
    python -m clocktower verify                        # every rated game whose logs are here
    python -m clocktower verify games/v17/f9b-*/game-*  # or some of them
"""
from __future__ import annotations
import argparse
import asyncio
import glob
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .engine.agents import ModelSeat
from .engine.game import ALL_NAMES, Game
from .engine.prompts import player_system
from .engine.schema import player_schema
from .llm import Reply, spec
from .ratings import BATCHES
from .store import GAMES

class Recorded:
    """A seat's conversation that answers with the replies in the game's log."""

    def __init__(self, name, calls, shown):
        self.name, self.calls, self.shown = name, calls, shown

    async def send(self, text, meta=None):
        self.shown.append((self.name, text, meta))
        while True:  # a turn may have taken several attempts: the last one is what the game used
            call = self.calls.pop(0)
            if [call.get(k) for k in ('kind', 'day', 'beat')] != [meta.get(k) for k in ('kind', 'day', 'beat')]:
                raise ValueError(f'{self.name} was asked for {meta}, but the log has {call["kind"]} on day {call["day"]}')
            if not self.calls or self.calls[0]['attempt'] <= call['attempt']:
                break
        try:
            action = {} if call['stop'] in ('max_tokens', 'refusal') else json.loads(call['output'])
        except ValueError:
            action = {}
        return Reply(action, call['thinking'])


def comparable(events):
    """The events in order, without times and thinking."""
    return [json.dumps([e['day'], e['phase'], e['kind'], e['data'], e['to'], e['dead']], sort_keys=True)
            for e in events if e['kind'] != 'thinking']


def verify(path):
    """(what differs, or '' if nothing does; a digest of all text shown to the players)."""
    path = Path(path)
    config, result = (json.loads((path / f'{x}.json').read_text()) for x in ('config', 'result'))
    events, log = ([json.loads(line) for line in (path / f'{x}.jsonl').read_text().splitlines()] for x in ('events', 'calls'))
    calls, shown = {}, []
    for call in log:
        if call['kind'] != 'probe':
            calls.setdefault(call['label'], []).append(call)
    names = ALL_NAMES[:config['players']]
    game = Game({}, None, names=names,
                **{k: config[k] for k in ('seed', 'private_beats', 'public_beats', 'waves', 'max_days', 'characters', 'minion')})

    def seat(name, team):
        memory = spec(result['models'][name].partition('@')[0])['memory']
        shown.append((name, player_system(len(names), memory, config['private_beats']), player_schema(names)))
        return ModelSeat(Recorded(name, calls.get(name, []), shown))

    game.seat_factory = seat
    try:
        again = asyncio.run(game.run())
    except Exception as e:  # e.g. the engine asked something the log has no reply for
        return f'stopped: {e!r}', ''
    old, new, wrong = comparable(events), comparable(game.events), []
    if old != new:
        i = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
        wrong.append(f'event {i} of {len(old)}: recorded {old[i:i + 1]}, now {new[i:i + 1]}')
    if unused := sum(map(len, calls.values())):
        wrong.append(f'{unused} recorded replies never asked for')
    if any(again[k] != result[k] for k in ('winner', 'reason')):
        wrong.append(f'{again["winner"]} wins ({again["reason"]}), not {result["winner"]} ({result["reason"]})')
    return '; '.join(wrong), hashlib.sha256(json.dumps(shown, sort_keys=True).encode()).hexdigest()


def main(argv=None):
    ap = argparse.ArgumentParser(prog='clocktower verify', description=__doc__.split('\n\n')[0])
    ap.add_argument('paths', nargs='*', help='game folders (globs); every rated game if none are given')
    args = ap.parse_args(argv)
    games = sorted({p for pattern in args.paths or [f'{GAMES}/{b}/game-*' for b in BATCHES] for p in glob.glob(str(pattern))})
    games = [g for g in games if (Path(g) / 'result.json').exists() and json.loads((Path(g) / 'result.json').read_text()).get('winner')]
    missing = [g for g in games if not (Path(g) / 'calls.jsonl').exists()]
    if missing or not games:
        raise SystemExit(f'{len(missing)} of {len(games)} games have no logs here: python -m clocktower fetch \'v17/f9*\'')
    with ProcessPoolExecutor() as pool:
        out = dict(zip(games, pool.map(verify, games, chunksize=4)))
    different = {g: why for g, (why, _) in out.items() if why}
    for g, why in different.items():
        print(f'{g}: {why[:600]}')
    digest = hashlib.sha256(''.join(d for _, (_, d) in sorted(out.items(), key=lambda x: Path(x[0]).parts[-2:])).encode())
    print(f'{len(games)} games played again, {len(different)} differ; text shown to players: {digest.hexdigest()[:16]}')
    if different:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
