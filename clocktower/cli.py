"""Command line: play games, look at them, rate models, and run whole experiments (`python -m clocktower --help`).

    python -m clocktower play                         # you and friends vs the AIs, in the browser
    python -m clocktower run                          # one game, Claude Opus 5.5 in every seat, scripted Storyteller
    python -m clocktower run --games 6 --parallel 3   # a batch, three games at a time
    python -m clocktower run --days 1                 # stop after the first day (smoke test)
    python -m clocktower sim --games 20 --script bmr  # random players, no API calls

    python -m clocktower fetch 'v23/l3-*'             # download game logs from the Hugging Face dataset
    python -m clocktower watch                        # read games in the browser, finished or still running
    python -m clocktower replay games/X --view Casey  # re-read a game from one seat (or public/omniscient)
    python -m clocktower report games/X games/Y       # outcome, cost and speech of finished games
    python -m clocktower analyze games/v23/*/game-*   # win rates and votes by model pairing

    python -m clocktower ratings                      # fit the published ratings from games/v23
    python -m clocktower verify                       # do the recorded games still play out the same on this code?
    python -m clocktower plan MODELS.json ... > P.json  # a tournament plan; `tournament P.json` runs it
    python -m clocktower supervise games/v23/l2       # watch running batches; pause them if something goes wrong
    python -m clocktower memory-check MODEL           # does a new model see its earlier reasoning? (llm/models.py)
"""
from __future__ import annotations
import argparse
import asyncio
import json
import os
import sys
from importlib import import_module
from pathlib import Path

from .engine import seating
from .engine.characters import SCRIPTS
from .llm import MODEL
from .runner import PROTOCOL, run_batch, simulate
from .store import GAMES

OWN_PARSER = {'ratings': 'fit the ratings from the rated games (clocktower/ratings.py)',
              'verify': 'play recorded games again from their recorded replies and compare (clocktower/verify.py)',
              'memory-check': 'does a model see its own earlier reasoning next turn? (llm/models.py `memory`)'}


def game_options(sub):
    """`run`, `play` and `sim`: everything that sets up a game."""
    helps = {'run': 'play one game or a batch with AI seats (the eval)',
             'play': 'host a table in the browser: you and friends vs AI seats',
             'sim': 'random players, no API calls (an engine check)'}
    for name in ('run', 'play', 'sim'):
        p = sub.add_parser(name, help=helps[name])
        p.add_argument('--seed', type=int)
        p.add_argument('--private-beats', type=int, default=4, help='rounds of private conversations on day 1 (fewer on later days)')
        p.add_argument('--script', choices=tuple(SCRIPTS), default='tb',
                       help=', '.join(f'{k}: {s.name}' for k, s in SCRIPTS.items()))
        p.add_argument('--demons', help='comma-separated Demon for game 1, 2, ... (scripts with several; default: in rotation)')
        p.add_argument('--minions', help='comma-separated guaranteed Minion for game 1, 2, ... (tournament passes a balanced choice; '
                                            'default for a bare run: by seed)')
        p.add_argument('--public-beats', type=int, default=1, help='town-square remarks per player (half as many again on day 1)')
        p.add_argument('--days', type=int, default=15, help='stop after this many days')
        p.add_argument('--players', default='10-12', metavar='N or A-B',
                       help='table size, 5-15 (official Trouble Brewing setup for that count); a range such as '
                            '10-12 picks each game\'s size from its seed')
        p.add_argument('--characters', help='comma-separated forced setup, in seating order (tests)')
        p.add_argument('--out')
        if name in ('run', 'sim'):
            p.add_argument('--games', type=int, default=1)
        if name != 'sim':
            p.add_argument('--model', default=MODEL, help='player model')
            p.add_argument('--good-model', help='model for the good team (default --model)')
            p.add_argument('--evil-model', help='model for the evil team (default --model)')
            p.add_argument('--effort', default='low', help='player reasoning effort (same for every model; the ratings are at low)')
            p.add_argument('--good-effort', help='reasoning effort for the good team (default --effort)')
            p.add_argument('--evil-effort', help='reasoning effort for the evil team (default --effort)')
            p.add_argument('--seat-model', action='append', metavar='SPEC',
                           help='per-seat override, repeatable: good:MODEL[:N], evil:MODEL[:N] (N seats of that '
                                'team, picked by seed) or CHARACTER:MODEL (e.g. Imp:gpt-6-astra); MODEL@effort ok')
            p.add_argument('--seating', choices=seating.RULES, default='teams',
                           help='teams: one model a side; decoy: some good players also run on the evil model; random (engine/seating.py)')
            p.add_argument('--max-output', type=int, default=16000,
                           help='per-turn output ceiling, thinking included, identical for every model')
            p.add_argument('--budget', type=float, default=1000.0, help='cap on total spend in games/ledger.jsonl')
            p.add_argument('--concurrency', type=int, default=0,
                           help='cap on API requests in flight (0 = no cap: every game and seat runs at once; '
                                'rate limits are handled by retries)')
            p.add_argument('--flex', action='store_true',
                           help='OpenAI Flex tier (half price, but throttled under load: calls can take minutes)')
            p.add_argument('--probes', action=argparse.BooleanOptionalAction, default=False,
                           help='also ask the out-of-game belief probes (probes.jsonl): who each seat suspects. They leave '
                                'the game unchanged and add about 12%% to its cost, so they are off unless asked for')
            p.add_argument('--workspace', default=os.environ.get('ANTHROPIC_WORKSPACE_ID', ''),
                           help='Anthropic workspace id sent with every request (default: $ANTHROPIC_WORKSPACE_ID; '
                                'only needed if your organisation requires one)')
        if name == 'run':
            p.add_argument('--claude-code-api-billing', action='store_true',
                           help='cc: models: play through Claude Code on API billing (ANTHROPIC_API_KEY, or a Console '
                                'login) instead of a Claude subscription; the run starts only if Claude Code reports '
                                'that billing')
            p.add_argument('--parallel', type=int, default=0, help='games at once in a batch (0 = all)')
            p.add_argument('--only', help='run just these game numbers of the batch, e.g. 13,14,16-20')
            p.add_argument('--side', choices=('both', 'normal', 'swap'), default='both',
                           help='with --swap: play only the original game or only the swapped one (one process per game)')
            p.add_argument('--swap', action='store_true',
                           help='also play every seed with the good and evil models swapped (game-NN-swap)')
        if name == 'play':
            p.add_argument('--port', type=int, default=int(os.environ.get('PORT', 8765)))
            p.add_argument('--host', default='0.0.0.0', help='address to listen on (127.0.0.1: this computer only)')
            # for play: spend allowed this session, on top of the ledger; and no effort unless one is given,
            # so a table's AI seats use the play server's own default (play/settings.py; PLAY_EFFORT)
            p.set_defaults(budget=100.0, effort=None)


def parser():
    ap = argparse.ArgumentParser(prog='clocktower', description='Blood on the Clocktower played by language models: '
                                 'run games and experiments, rate models, watch or play.')
    sub = ap.add_subparsers(dest='command', required=True, metavar='COMMAND')
    game_options(sub)
    p = sub.add_parser('fetch', help='download game logs from the Hugging Face dataset (e.g. v23/l3-*)')
    p.add_argument('patterns', nargs='+')
    p = sub.add_parser('watch', help='read games in the browser, finished or still running')
    p.add_argument('roots', nargs='*', default=[GAMES], help='folders of games (default: games/)')
    p.add_argument('--port', type=int, default=8800)
    p = sub.add_parser('replay', help='re-read a game from one seat, the public view or omniscient')
    p.add_argument('path')
    p.add_argument('--view', default='omniscient', help='a player name, public, or omniscient')
    p.add_argument('--thinking', action='store_true', help='include thinking (omniscient or that player)')
    p = sub.add_parser('report', help='summarise finished games (win rates, days, cost)')
    p.add_argument('paths', nargs='+')
    p = sub.add_parser('analyze', help='win rates, voting and belief-probe scores by model pairing')
    p.add_argument('paths', nargs='+')
    for name, text in OWN_PARSER.items():
        sub.add_parser(name, help=text)  # dispatched in main, before parsing
    p = sub.add_parser('plan', help='write a tournament plan (JSON) for a list of models')
    p.add_argument('models', help='JSON file: a list of model ids, or of {id, short, ...}, in release order')
    p.add_argument('--within', type=int, help='only pairs at most this many places apart (default: all pairs)')
    p.add_argument('--pairs', type=int, default=1, help='side-swapped pairs per matchup')
    p.add_argument('--seed', type=int, default=80000)
    p.add_argument('--out', default=f'games/{PROTOCOL}/f1', help='default: %(default)s')
    p.add_argument('--players', default='10-12')
    p.add_argument('--script', choices=tuple(SCRIPTS), help='the script to play (default: Trouble Brewing)')
    p.add_argument('--seating', choices=seating.RULES, help='who sits where (engine/seating.py; default: teams)')
    p = sub.add_parser('tournament', help='run every matchup of a plan at once (resumable)')
    p.add_argument('plan')
    p.add_argument('--dry-run', action='store_true', help='print the commands instead')
    p.add_argument('--only', help='comma-separated matchup names: run just these (same seeds as in the full plan)')
    p.add_argument('--resume-stopped', action='store_true',
                   help='relaunch, one process each, every game that stopped (seat failed, budget, halted) and is not running')
    p.add_argument('--claude-code-api-billing', action='store_true',
                   help='pass --claude-code-api-billing to every run the plan launches')
    p = sub.add_parser('supervise', help='watch running batches; pause them on errors, lost turns or overspend')
    p.add_argument('roots', nargs='+', help='batch directory prefixes, e.g. games/v23/l2')
    p.add_argument('--max-spend', type=float, help='pause if these games cost more than this (USD)')
    p.add_argument('--review-after', type=float, help='exit (without pausing) after this many minutes')
    sub.add_parser('gemini-models', help='list the Gemini models your GEMINI_API_KEY can call')
    return ap


def tournament(args):
    from . import tournament
    only = set(args.only.split(',')) if args.only else None
    if args.resume_stopped:
        only = set(names := tournament.stopped(args.plan))
        print(len(names), 'stopped games:', ' '.join(names), flush=True)
        if not names:
            return
    extra = ['--claude-code-api-billing'] if args.claude_code_api_billing else []
    raise SystemExit(tournament.run(args.plan, args.dry_run, only, extra))


def plan(args):
    from .tournament import make_plan
    out = make_plan(json.loads(Path(args.models).read_text()), args.within, args.pairs, args.seed, args.out, args.players)
    out.update({k: v for k, v in (('script', args.script), ('seating', args.seating)) if v})
    print(json.dumps(out, indent=1))


def gemini_models():
    from .llm import list_gemini_models
    for name, display, inp, out in list_gemini_models():
        print(f'{name:40} {display:32} in {inp}  out {out}')


def main(argv=None):
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in OWN_PARSER:
        return import_module(f'.{argv[0].replace("-", "_")}', __package__).main(argv[1:])
    args = parser().parse_args(argv)
    match args.command:  # each command's module is imported only when it runs
        case 'run':
            asyncio.run(run_batch(args))
        case 'sim':
            simulate(args)
        case 'play':
            from .play import server  # spend and caps: PLAY_* environment variables (docs/hosting.md)
            server.main(args)
        case 'fetch':
            from .store import fetch
            print(fetch(args.patterns))
        case 'watch':
            from .grimoire import serve
            serve(args.roots, args.port)
        case 'replay':
            from .report import replay
            replay(args.path, args.view, args.thinking)
        case 'report':
            from .report import main as report
            report(args.paths)
        case 'analyze':
            from .analyze import main as analyze
            analyze(args.paths)
        case 'plan':
            plan(args)
        case 'tournament':
            tournament(args)
        case 'supervise':
            from .supervise import main as supervise
            raise SystemExit(supervise(args.roots, args.max_spend, args.review_after))
        case 'gemini-models':
            gemini_models()
