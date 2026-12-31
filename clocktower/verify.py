"""Play recorded games again and check that they come out the same.

Each model turn is answered with the reply recorded in calls.jsonl, so nothing is spent. The engine deals the same
characters from the same seed and must then produce the recorded events, one for one, and the same winner. This is how a
change to clocktower/engine/ is shown to leave play alone (benchmark.py): every game must match, and the digest of
everything the players and the referee were shown must be the same before and after the change.

    python -m clocktower fetch 'v23/*'                 # the logs (events.jsonl and calls.jsonl are not in git)
    python -m clocktower verify                        # every rated game
    python -m clocktower verify games/v23/l3-*/game-*  # or some of them
"""
from __future__ import annotations
import argparse
import asyncio
import glob
import hashlib
import json
import re
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

from .engine.agents import ModelSeat
from .engine.characters import SCRIPTS
from .engine.game import ALL_NAMES, Game
from .engine.prompts import player_system
from .engine.referee import ModelReferee
from .engine.schema import player_schema
from .llm import Reply, spec
from .ratings import BATCHES
from .store import GAMES

RULING = 'Referee: '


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


class RecordedReferee:
    """The referee, answering from its rulings in the event log. Several questions can be open at once, so a ruling is
    found by the question it quotes, not by its place in the log."""

    def __init__(self, rulings, shown):
        self.rulings, self.shown = rulings, shown

    async def send(self, text, meta=None):
        self.shown.append(('referee', text, meta))
        end = f'({text.splitlines()[-1]})'
        i = next(i for i, (day, ruling) in enumerate(self.rulings) if day == meta['day'] and ruling.endswith(end))
        verdict, _, say = self.rulings.pop(i)[1][len(RULING):-len(end)].partition('. ')
        return Reply({'verdict': None if verdict == 'None' else verdict, 'say': say.rstrip()})


def ruling(event):
    return event['kind'] == 'st_note' and event['data']['text'].startswith(RULING)


def comparable(events):
    """The events in order, without times and thinking; and the rulings, whose order depends on timing, sorted."""
    line = lambda e: json.dumps([e['day'], e['phase'], e['kind'], e['data'], e['to'], e['dead']], sort_keys=True)
    return ([line(e) for e in events if e['kind'] != 'thinking' and not ruling(e)],
            sorted((e['day'], re.sub(r'\s+', ' ', e['data']['text'])) for e in events if ruling(e)))


def verify(path):
    """(what differs, or '' if nothing does; a digest of all text shown to the players and the referee)."""
    path = Path(path)
    config, result = (json.loads((path / f'{x}.json').read_text()) for x in ('config', 'result'))
    events, log = ([json.loads(line) for line in (path / f'{x}.jsonl').read_text().splitlines()] for x in ('events', 'calls'))
    calls, shown = {}, []
    for call in log:
        if call['kind'] != 'probe' and call['label'] != 'referee':
            calls.setdefault(call['label'], []).append(call)
    rulings = [(e['day'], e['data']['text']) for e in events if ruling(e)]
    script, names = SCRIPTS[config['script']], ALL_NAMES[:config['players']]
    game = Game({}, None, names=names, script=script.key,
                **{k: config[k] for k in ('seed', 'private_beats', 'public_beats', 'max_days', 'characters', 'minion', 'demon')})

    def referee(system, schema):
        shown.append(('referee', system, schema))
        return RecordedReferee(rulings, shown)

    def seat(name, team):
        memory = spec(result['models'][name].partition('@')[0])['memory']
        shown.append((name, player_system(len(names), memory, game.private_beats, script), player_schema(names, script)))
        return ModelSeat(Recorded(name, calls.get(name, []), shown))

    game.referee, game.seat_factory = ModelReferee(referee), seat
    try:
        again = asyncio.run(game.run())
    except Exception as e:  # e.g. the engine asked something the log has no reply for
        return f'stopped: {e!r}', ''
    (old, old_rulings), (new, new_rulings) = comparable(events), comparable(game.events)
    wrong = []
    if old != new:
        i = next((i for i, (a, b) in enumerate(zip(old, new)) if a != b), min(len(old), len(new)))
        wrong.append(f'event {i} of {len(old)}: recorded {old[i:i + 1]}, now {new[i:i + 1]}')
    if old_rulings != new_rulings:
        wrong.append('different rulings')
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
    games = [g for g in games if (Path(g) / 'result.json').exists()]
    missing = [g for g in games if not (Path(g) / 'calls.jsonl').exists()]
    if missing or not games:
        raise SystemExit(f'{len(missing)} of {len(games)} games have no logs here: python -m clocktower fetch \'v23/*\'')
    with ProcessPoolExecutor() as pool:
        out = dict(zip(games, pool.map(verify, games, chunksize=4)))
    different = {g: why for g, (why, _) in out.items() if why}
    for g, why in different.items():
        print(f'{g}: {why[:600]}')
    digest = hashlib.sha256(''.join(d for _, (_, d) in sorted(out.items(), key=lambda x: Path(x[0]).parts[-2:])).encode())
    print(f'{len(games)} games played again, {len(different)} differ; text shown to players and referee: {digest.hexdigest()[:16]}')
    if different:
        raise SystemExit(1)


if __name__ == '__main__':
    main()
