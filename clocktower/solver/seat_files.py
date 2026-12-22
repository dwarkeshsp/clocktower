"""Harness side of the logic tool: the files a seat's tool server reads, and the flags that attach it.

Each seat of a team with the logic tool has a directory `<game>/solver/<seat>/`:

- `seat.json`     the seat's name, the players in seat order, the character it was told    (this module)
- `events.jsonl`  hard facts: the seat's own information and the public events, as solver events,
                  one per line with `src`, the engine event they came from                (this module)
- `feed.json`     where the translation stands in the engine log                          (this module)
- `claims.jsonl`, `tool_calls.jsonl`                                                      (the tool server)

The harness calls `sync_seat(game_dir, seat, game.events)` before each turn of the seat (and before a belief
probe); the facts on file are then exactly the events the seat has been shown so far. It is idempotent and
cheap, and it notices when the engine log was cut back (a game resumed from its checkpoint): it then rewrites
the seat's facts from the log and sets aside the claims entered after the cut, which the seat's restored
conversation no longer remembers. `append_event` is the same translation for one event at a time.

`mcp_config` and `cli_flags` give what the Claude Code adapter must pass to attach the seat's tool server. A
belief probe runs beside the game, so its read-only server reads only the lines on file when it was asked
(`cut`, passed as `upto`).
Nothing here removes a file: what is replaced is kept beside it (`*.rewound-<time>.jsonl`, `claims.dropped.jsonl`).
"""
from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

from .engine_feed import SeatFeed
from .tool_server import MAX_CALLS, SERVER_NAME, TOOLS, _lines

SOLVER_DIR = 'solver'
REPO = Path(__file__).resolve().parents[2]  # the folder that holds the clocktower package


def seat_dir(game_dir, seat):
    if not isinstance(seat, str) or not seat or any(x in seat for x in ('/', '\\', '..')) or seat.startswith('.'):
        raise ValueError(f'not a seat name: {seat!r}')
    return Path(game_dir) / SOLVER_DIR / seat


def _key(ev):
    return [ev.get('seq'), ev.get('time')]


def _write(path, text):
    tmp = path.with_name(path.name + '.tmp')
    tmp.write_text(text)
    os.replace(tmp, path)


def _stamp():
    return time.strftime('%Y%m%dT%H%M%S', time.gmtime()) + f'{time.time() % 1:.3f}'[1:]


def _load(folder):
    try:
        return json.loads((folder / 'feed.json').read_text())
    except FileNotFoundError:
        return None


def _feed(seat, state):
    feed = SeatFeed(seat)
    if state:
        feed.players, feed.character, feed.nomination = state['players'], state['character'], state['nomination']
    return feed


def _save(folder, feed, seen, last):
    _write(folder / 'feed.json', json.dumps({'seen': seen, 'last': last, 'players': feed.players,
                                             'character': feed.character, 'nomination': feed.nomination}))
    if feed.players and feed.character:
        info = {'me': feed.me, 'players': feed.players, 'character': feed.character}
        path = folder / 'seat.json'
        if not path.exists() or json.loads(path.read_text()) != info:
            _write(path, json.dumps(info))


def sync_seat(game_dir, seat, events, settle=True):
    """Bring the seat's hard facts up to date with the engine log `events` (Game.events). Returns the
    number of solver events added. `settle`: the engine is between steps (a seat's turn is about to start),
    so a nomination still waiting for the Virgin's answer is settled as "did not fire" (the engine checks
    the Virgin at once, before anyone speaks). Pass settle=False only in the middle of an engine step."""
    folder = seat_dir(game_dir, seat)
    folder.mkdir(parents=True, exist_ok=True)
    state = _load(folder)
    seen = state['seen'] if state else 0
    if state and (seen > len(events) or (seen and _key(events[seen - 1]) != state['last'])):
        _rewind(folder, events)
        state, seen = None, 0
    feed, lines = _feed(seat, state), []
    for ev in events[seen:]:
        lines += [json.dumps({**e, 'src': ev['seq']}) for e in feed.push(ev)]
    if settle and feed.nomination:
        lines += [json.dumps({**e, 'src': events[-1]['seq']}) for e in feed.flush()]
    if lines:
        with (folder / 'events.jsonl').open('a') as f:
            f.write(''.join(x + '\n' for x in lines))
    if len(events) != seen or state is None or settle:
        _save(folder, feed, len(events), _key(events[-1]) if events else None)
    return len(lines)


def append_event(game_dir, seat, ev):
    """One engine event, as it is emitted (Game.emit): appends the seat's solver events now due and returns
    them. Events must come in order; after a checkpoint restore call sync_seat with the whole log first."""
    folder = seat_dir(game_dir, seat)
    folder.mkdir(parents=True, exist_ok=True)
    state = _load(folder)
    seen = state['seen'] if state else 0
    if ev.get('seq') != seen:
        raise ValueError(f'engine event {ev.get("seq")} out of order for {seat} (expected {seen}); use sync_seat')
    feed = _feed(seat, state)
    out = feed.push(ev)
    if out:
        with (folder / 'events.jsonl').open('a') as f:
            f.write(''.join(json.dumps({**e, 'src': ev['seq']}) + '\n' for e in out))
    _save(folder, feed, seen + 1, _key(ev))
    return out


def rewind_seat(game_dir, seat, events):
    """After Game.restore: rebuild the seat's facts from the restored log and set aside every claim entered
    after its last event (sync_seat notices a cut-back log by itself; this also covers a turn that was
    running when the process died and left no event behind)."""
    folder = seat_dir(game_dir, seat)
    folder.mkdir(parents=True, exist_ok=True)
    _rewind(folder, events)
    return sync_seat(game_dir, seat, events)


def _rewind(folder, events):
    """The engine log was cut back (checkpoint restore): keep the old facts beside the new ones, and set
    aside the claims entered after the last event still in the log."""
    stamp = _stamp()
    old = folder / 'events.jsonl'
    if old.exists():
        os.replace(old, folder / f'events.rewound-{stamp}.jsonl')
    feed_file = folder / 'feed.json'
    if feed_file.exists():
        os.replace(feed_file, folder / f'feed.rewound-{stamp}.json')
    drop_claims_since(folder, events[-1]['time'] if events else 0, 'the game resumed from its checkpoint')


def drop_claims_since(folder, since, reason=''):
    """Set aside the claims (and withdrawals) entered after wall-clock time `since`: those of a turn the seat
    no longer remembers (a failed attempt that is retried, or turns after the checkpoint a game resumed
    from). `folder` is the seat directory. They are appended to claims.dropped.jsonl. Returns how many."""
    folder = Path(folder)
    path = folder / 'claims.jsonl'
    if not path.exists():
        return 0
    keep, drop = [], []
    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        (drop if json.loads(line).get('time', 0) > since else keep).append(line)
    if drop:
        with (folder / 'claims.dropped.jsonl').open('a') as f:
            for line in drop:
                f.write(json.dumps({**json.loads(line), 'dropped': reason, 'dropped_at': round(time.time(), 3)}) + '\n')
        _write(path, ''.join(x + '\n' for x in keep))
    return len(drop)


def cut(game_dir, seat):
    """[fact lines, claim lines] the seat's files hold now, counted as the tool server reads them: taken when a
    belief probe is asked, it bounds the probe's read-only tracker to what the seat knew then (mcp_config upto)."""
    folder = seat_dir(game_dir, seat)
    return [len(_lines(folder / 'events.jsonl')), len(_lines(folder / 'claims.jsonl'))]


def allowed_tools():
    """The tool names Claude Code must allow (--allowedTools): the server's tools (tool_server.TOOLS), nothing else."""
    return [f'mcp__{SERVER_NAME}__{name}' for name in TOOLS]


def mcp_config(game_dir, seat, players, *, read_only=False, max_calls=MAX_CALLS, python=None, upto=None):
    """The --mcp-config object that starts this seat's tool server. read_only=True for belief probes (the
    tool definitions are identical, so the probe reuses the seat's prompt cache; claims are refused), with
    `upto` = cut(...) taken when the probe was asked."""
    folder = seat_dir(game_dir, seat).resolve()
    players = list(players)
    if seat not in players:
        raise ValueError(f'{seat!r} is not among the players')
    if upto is not None and not read_only:
        raise ValueError('upto is for the read-only server of a probe')
    args = ['-m', 'clocktower.solver.tool_server', '--dir', str(folder), '--seat', seat,
            '--players', ','.join(players), '--max-calls', str(max_calls)]
    if read_only:
        args.append('--read-only')
    if upto is not None:
        args += ['--upto', ','.join(str(int(x)) for x in upto)]
    return {'mcpServers': {SERVER_NAME: {'type': 'stdio', 'command': python or sys.executable, 'args': args,
                                         'env': {'PYTHONPATH': str(REPO)}}}}


def cli_flags(game_dir, seat, players, **kw):
    """The flags to add to the adapter's `claude -p` command (it already passes --strict-mcp-config)."""
    return ['--mcp-config', json.dumps(mcp_config(game_dir, seat, players, **kw)),
            '--allowedTools', ','.join(allowed_tools())]
