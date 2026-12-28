"""Finish a subscription game on the API, for when the computer playing it is closed, offline or out of allowance.

    python -m clocktower takeover games/local/x        # a copy of the game's folder: checkpoint.pkl and config.json

The game continues from its last dusk with the same models, settings and seed, without the cc: and codex: prefixes. The
players keep every turn and reply; their earlier private reasoning, which the API cannot read, is given back as its
visible summaries (llm.cli_turns). The game stays marked as a test (benchmark.uses_cli).

Two copies must not play on at once, so the first one stops by itself: `stop_after_sleep` halts a subscription game that
finds the computer was asleep for SLEPT seconds. Take a game over only after longer than that without contact, or once
its folder shows that it stopped.
"""
import argparse
import asyncio
import json
import re
import time
from pathlib import Path

from . import benchmark

SLEPT = 300  # seconds
EVERY = 10


async def stop_after_sleep(out, slept=SLEPT, every=EVERY, clock=time.time):
    """Watch the clock beside a game: a jump means the computer slept, and the game may have been taken over."""
    last = clock()
    while True:
        await asyncio.sleep(every)
        now = clock()
        if now - last > slept + every:
            (Path(out) / 'STOP').write_text(f'the computer slept for {(now - last) / 60:.0f} minutes\n')
            return
        last = now


def api_argv(out):
    """The `run` command that continues the game in `out` on the API."""
    config = json.loads((out / 'config.json').read_text())
    argv = config.get('argv')
    if not argv:
        raise SystemExit(f'{out} is not a subscription game that can be taken over (no command in config.json)')
    if '--swap' in argv or any(a == '--games' or a.startswith('--games=') for a in argv):
        raise SystemExit('only a game started by itself can be taken over, not one of a batch')
    if not (out / 'checkpoint.pkl').exists():
        raise SystemExit(f'{out} has no checkpoint; run the same command with the API models instead')
    if benchmark.engine() not in config['engines']:
        raise SystemExit(f'this code\'s engine is {benchmark.engine()}, but the game was played on '
                         f'{", ".join(config["engines"])}; check out the same commit')
    argv = [re.sub(r'(^|[,:=])(?:cc|codex):', r'\1', a) for a in argv]
    return [*argv, '--seed', str(config['seed']), '--out', str(out)]  # the last value of an option wins


def main(argv=None):
    ap = argparse.ArgumentParser(prog='clocktower takeover', description=__doc__.split('\n\n')[0])
    ap.add_argument('folder', type=Path)
    ap.add_argument('--budget', help='cap on total spend in games/ledger.jsonl')
    args = ap.parse_args(argv)
    command = api_argv(args.folder) + (['--budget', args.budget] if args.budget else [])
    (args.folder / 'STOP').unlink(missing_ok=True)
    from .cli import main as run
    return run(command)
