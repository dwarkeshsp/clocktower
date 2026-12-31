"""Playing games: deal one, seat the models, run it to the end, and run a batch side by side."""
from __future__ import annotations
import argparse
import asyncio
import hashlib
import json
import os
import random
import shutil
import sys
import time
from dataclasses import dataclass
from pathlib import Path

from . import benchmark
from .engine import seating
from .engine.agents import ModelSeat, RandomSeat
from .engine.characters import SCRIPTS
from .engine.game import ALL_NAMES, Game
from .engine.prompts import player_system
from .engine.referee import REFEREE, ModelReferee
from .engine.schema import player_schema
from .llm import CLAUDE_CODE_PREFIX, CLI_PREFIXES, CODEX_PREFIX, Ledger, conversation, limiter, make_client, spec
from .store import GAMES

PROTOCOL = 'v23'  # one version for the whole engine; a change that affects play bumps it and adds to docs/protocol-history.md


@dataclass
class Shared:
    """One client, spend ledger and request limit for every game in this process."""
    client: object
    ledger: Ledger
    semaphore: object  # an asyncio.Semaphore, or llm.NoLimit


def uses(args, prefix):
    """Whether a seat of this run may play a model with this prefix: a team's model or a per-seat override."""
    teams = [args.good_model or args.model, args.evil_model or args.model]
    return (any(m.strip().startswith(prefix) for t in teams for m in t.split(','))
            or any(f':{prefix}' in s for s in getattr(args, 'seat_model', None) or []))


def uses_claude_code(args):
    """Whether a seat of this run may play a cc: model (llm/claude_code.py)."""
    return uses(args, CLAUDE_CODE_PREFIX)


def check_codex_login(args):
    """Before anything is spent or written: codex: seats start only on a ChatGPT login (llm/codex.py)."""
    if uses(args, CODEX_PREFIX):
        from .llm.codex import LoginError, login
        try:
            login()
        except LoginError as e:
            raise SystemExit(str(e)) from None


def check_claude_code_login(args):
    """Before anything is spent or written: cc: seats run under Claude Code's saved login, so the run starts only if
    that login bills as asked (a subscription; the API with --claude-code-api-billing). Each start checks again with
    the option as given then. Without cc: seats the option means nothing and is ignored."""
    api = getattr(args, 'claude_code_api_billing', False)
    if not uses_claude_code(args):
        if api:
            print('--claude-code-api-billing ignored: no seat of this run plays a cc: model', file=sys.stderr)
        return
    from .llm.claude_code import LoginError, login
    try:
        login(api)
    except LoginError as e:
        raise SystemExit(str(e)) from None


def shared(args):
    if args.workspace:
        os.environ.setdefault('ANTHROPIC_WORKSPACE_ID', args.workspace)
    return Shared(make_client(), Ledger(GAMES / 'ledger.jsonl', cap=args.budget), limiter(args.concurrency))


def table_size(players, seed):
    """'12' is always 12 players; a range '10-12' picks one by seed (10 + seed % 3), so a side-swapped
    pair, which shares its seed, shares its table size too."""
    lo, _, hi = str(players).partition('-')
    lo, hi = int(lo), int(hi or lo)
    if not 5 <= lo <= hi <= 15:
        raise ValueError(f'--players must be within 5-15, got {players}')
    return lo + (seed or 0) % (hi - lo + 1)


def _model(text, effort):
    """'claude-opus-5-5@low' -> ('claude-opus-5-5', 'low'); no suffix keeps `effort`."""
    model, _, e = text.partition('@')
    return model, e or effort


def seat_models(g, args, seed):
    """Which model (and effort) plays each seat, once the characters are dealt.

    A team's model may be a comma list (`--good-model A,B,C`): the team's seats, in an order shuffled
    by the seed, take the models in turn, so a mixed team splits as evenly as it can. Then each
    `--seat-model` override applies, in order: `good:MODEL:N` / `evil:MODEL:N` gives N of that team's
    seats (picked by the seed; N defaults to 1) to MODEL, and `CHARACTER:MODEL` (e.g. `Imp:gpt-6-astra`)
    gives the seat dealt that character. Any model may carry an effort, `MODEL@low`."""
    rng = random.Random(f'{seed}-seats')
    out = {}
    for team in ('good', 'evil'):
        spec_ = {'good': args.good_model, 'evil': args.evil_model}[team] or args.model
        effort = {'good': args.good_effort, 'evil': args.evil_effort}[team] or args.effort
        models = [_model(m.strip(), effort) for m in spec_.split(',')]
        seats = [p.name for p in g.players if (p.evil) == (team == 'evil')]
        rng.shuffle(seats)
        for i, name in enumerate(seats):
            out[name] = models[i % len(models)]
    rule = getattr(args, 'seating', 'teams')
    if rule != 'teams':  # one model a side, seated by a named rule (engine/seating.py)
        teams = {t: [p.name for p in g.players if p.evil == (t == 'evil')] for t in ('good', 'evil')}
        one = {t: out[teams[t][0]] for t in teams}
        assert all(out[x] == one[t] for t in teams for x in teams[t]), '--seating needs one model a side'
        out = seating.seat(rule, teams['good'], teams['evil'], one['good'], one['evil'], seed)
    for override in getattr(args, 'seat_model', None) or []:
        who, _, rest = override.partition(':')
        if who in ('good', 'evil'):
            model, _, n = rest.rpartition(':') if rest.rpartition(':')[2].isdigit() else (rest, '', '')
            effort = {'good': args.good_effort, 'evil': args.evil_effort}[who] or args.effort
            seats = sorted(p.name for p in g.players if p.evil == (who == 'evil'))
            for name in rng.sample(seats, int(n or 1)):
                out[name] = _model(model, effort)
        else:
            p = next((q for q in g.players if q.character == who), None)
            if p is None:
                continue  # that character isn't in this game
            effort = (args.evil_effort if p.evil else args.good_effort) or args.effort
            out[p.name] = _model(rest, effort)
    return out


def random_seat(name, rng, names, script):
    return RandomSeat(name, random.Random(rng.random()), names, script)


def build(args, seed, out, env: Shared | None = None, humans=None, minion=None, demon=None):
    """`humans(g)`, if given, is called once the characters are dealt and returns {seat name: HumanSeat}
    for the seats people play (the play table); the model 'random' is a free practice bot (RandomSeat)."""
    characters = args.characters.split(',') if args.characters else None
    script = SCRIPTS[getattr(args, 'script', 'tb')]
    names = ALL_NAMES[:len(characters) if characters else table_size(args.players, seed)]
    game = Game({}, None, names=names, seed=seed, private_beats=args.private_beats,
                public_beats=args.public_beats, max_days=args.days, characters=characters,
                minion=minion, out=out, probes=getattr(args, 'probes', False), script=script.key, demon=demon)
    if env is None:  # sim: random players, no API
        rng = random.Random(seed + 1)
        game.seats = {n: random_seat(n, rng, names, script) for n in names}
        return game, []
    ttl = '1h' if humans else '5m'  # a human can take longer than five minutes between turns
    convs = []
    game.meta['models'] = {}
    players = {m.strip() for x in (args.good_model or args.model, args.evil_model or args.model) for m in x.split(',')}
    players = {m for m in players | {x.partition(':')[2] for x in getattr(args, 'seat_model', None) or []} if m != 'random'}
    if players:  # (a free game stays free, and one played on subscriptions has its referee on one too)
        referee = (CLAUDE_CODE_PREFIX if all(m.startswith(CLI_PREFIXES) for m in players) else '') + REFEREE
        game.referee = ModelReferee(lambda system, schema: conversation(
            env.client, system, schema, label='referee', ledger=env.ledger, semaphore=env.semaphore,
            on_call=game.record_call, model=getattr(args, 'referee', None) or referee, effort='medium', max_tokens=4000))
    assigned, people = {}, {}  # seat -> (model, effort) and seat -> HumanSeat, fixed once the characters are dealt
    bots = random.Random(seed + 1)

    def seat(name, team):  # called once the characters are dealt
        if not assigned:
            assigned.update(seat_models(game.g, args, seed))
            people.update(humans(game.g) if humans else {})
        if name in people:
            game.meta['models'][name] = 'human'
            return people[name]
        model, effort = assigned[name]
        game.meta['models'][name] = model if effort == args.effort else f'{model}@{effort}'
        if model == 'random':
            return random_seat(name, bots, names, script)
        system = player_system(len(names), spec(model)['memory'], game.private_beats, script)
        billing = {'api_billing': getattr(args, 'claude_code_api_billing', False)} if model.startswith(
            CLAUDE_CODE_PREFIX) else {}
        c = conversation(env.client, system, player_schema(names, script), label=name, ledger=env.ledger,
                         semaphore=env.semaphore, on_call=game.record_call, model=model, effort=effort,
                         max_tokens=args.max_output, ttl=ttl, flex=args.flex, **billing)
        convs.append((name, c))
        return ModelSeat(c)

    game.seat_factory = seat
    config = {'protocol': PROTOCOL, 'script': script.key, 'demon': demon, 'model': args.model, 'good_model': args.good_model, 'evil_model': args.evil_model,
              'player_effort': args.effort, 'good_effort': args.good_effort or args.effort,
              'evil_effort': args.evil_effort or args.effort, 'max_output_tokens': args.max_output,
              'seat_models': getattr(args, 'seat_model', None) or [],
              'good_memory': spec(_model((args.good_model or args.model).split(',')[0], '')[0])['memory'],
              'evil_memory': spec(_model((args.evil_model or args.model).split(',')[0], '')[0])['memory'],
              'storyteller': 'scripted', 'seating': getattr(args, 'seating', 'teams'),
              'seed': seed,
              'private_beats': game.private_beats, 'public_beats': args.public_beats,
              'whispers': 'private', 'minion': minion,
              'max_days': args.days, 'human': bool(humans), 'characters': characters, 'probes': args.probes,
              'openai_tier': 'flex' if args.flex else 'default',
              'players': len(names), 'players_arg': str(args.players),
              'player_prompt_sha': hashlib.sha256(player_system(len(names), private_beats=game.private_beats, script=script).encode()).hexdigest()[:12]}
    if uses_claude_code(args):  # what `cost` means in this game's logs: this start's billing (run_batch checked it)
        from .llm.claude_code import login
        checked = login(getattr(args, 'claude_code_api_billing', False))
        config.update(claude_code_billing=checked['billing'], claude_code_login=checked['login'])
    if uses(args, CODEX_PREFIX):
        from .llm.codex import login
        checked = login()
        config.update(codex_billing=checked['billing'], codex_login=checked['login'], codex_version=checked['version'])
    path = out / 'config.json'
    before = json.loads(path.read_text()).get('engines', []) if path.exists() else []
    config['engines'] = sorted({*before, benchmark.engine()})  # which games may be rated: benchmark.py
    path.write_text(json.dumps(config, indent=2))
    return game, convs


def save_conversations(game, convs):
    if not game.out:
        return
    d = game.out / 'conversations'
    d.mkdir(exist_ok=True)
    for name, c in convs:
        (d / f'{name}.json').write_text(json.dumps({'system': c.system, 'messages': c.messages}, indent=1))


def summary(result, out):
    t = result['tokens']
    print(f"\n{(result['winner'] or 'no winner').upper()} — {result['reason']}  (days: {result['days']})")
    print(f"cost ${result['cost']:.2f} over {result['calls']} calls, {result['seconds'] / 60:.1f} min; tokens: "
          f"{t['cache_read'] / 1e6:.2f}M cached, {t['cache_write'] / 1e6:.2f}M written, {t['input'] / 1e3:.0f}K uncached, "
          f"{t['output'] / 1e3:.0f}K output")
    print(f'logs: {out}')


async def play_one(args, seed, out, env, humans=None, serve=None, minion=None, demon=None):
    game, convs = build(args, seed, out, env, humans, minion, demon)
    if serve:
        serve(game)
    try:
        result = await game.run()
    finally:
        save_conversations(game, convs)
    summary(result, game.out)
    return result


async def run_batch(args):
    check_claude_code_login(args)
    check_codex_login(args)
    env = shared(args)
    base = args.seed if args.seed is not None else random.randrange(2 ** 32)
    stamp = time.strftime('%Y%m%d-%H%M%S')
    script, protocol = SCRIPTS[args.script], PROTOCOL
    runs, minions = GAMES / protocol, script.minions

    def listed(text, allowed, option):
        picks = [x.strip() for x in text.split(',')] if text else None
        assert not picks or all(x in allowed for x in picks), f'{option} must name: {allowed}'
        return picks
    forced = listed(getattr(args, 'minions', None), minions, '--minions')
    demons = listed(getattr(args, 'demons', None), script.demons, '--demons')
    if args.games == 1 and not args.swap:
        out = Path(args.out) if args.out else runs / f'{stamp}-{base}'
        return [await play_one(args, base, out, env, minion=forced and forced[0], demon=demons and demons[0])]
    root = Path(args.out) if args.out else runs / f'batch-{stamp}'
    limit = asyncio.Semaphore(args.parallel or 10 ** 6)  # 0 = every game of the batch at once (swaps included)
    numbers = parse_only(args.only) if args.only else range(1, args.games + 1)

    swapped = argparse.Namespace(**{**vars(args), 'good_model': args.evil_model or args.model,
                                    'evil_model': args.good_model or args.model,
                                    'good_effort': args.evil_effort, 'evil_effort': args.good_effort})

    async def one(k, a=args, suffix=''):  # game k gets seed base + k - 1, and a guaranteed Minion: the plan's
        # choice (--minions, one per game, so a batch can balance them) or else picked by the seed
        minion = None if args.characters else (forced[(k - 1) % len(forced)] if forced
                                               else minions[(base + k - 1) % len(minions)])
        # with several Demons on the script, each comes up equally often too, with every Minion in turn
        demon = None if args.characters or len(script.demons) == 1 else (
            demons[(k - 1) % len(demons)] if demons else
            script.demons[((base + k - 1) + (base + k - 1) // len(minions)) % len(script.demons)])
        out = root / f'game-{k:02d}{suffix}'
        done = out / 'result.json'
        cfg = out / 'config.json'
        if cfg.exists() and json.loads(cfg.read_text()).get('protocol') != protocol:
            raise SystemExit(f'{out} holds {json.loads(cfg.read_text()).get("protocol")} games; write {protocol} games '
                             f'to a new folder (games/{protocol}/...)')
        if done.exists() and json.loads(done.read_text()).get('winner'):
            return json.loads(done.read_text())  # finished earlier: keep it (so a batch can be resumed)
        if out.exists() and not (out / 'checkpoint.pkl').exists():
            shutil.rmtree(out)  # an unfinished game with no checkpoint restarts from scratch
        # otherwise it continues from its last dusk (Game.restore)
        async with limit:
            return await play_one(a, base + k - 1, out, env, minion=minion, demon=demon)

    side = getattr(args, 'side', 'both')
    jobs = [one(k) for k in numbers] if side != 'swap' else []
    if args.swap and side != 'normal':  # the same seed again with the models' sides swapped, so setup luck cancels
        jobs += [one(k, swapped, '-swap') for k in numbers]
    results = await asyncio.gather(*jobs)
    from .report import main as report
    report(sorted(str(p) for p in root.iterdir() if p.is_dir()))
    return results


def parse_only(spec):
    out = []
    for part in spec.split(','):
        a, _, b = part.partition('-')
        out += range(int(a), int(b or a) + 1)
    return out


def simulate(args):
    """`sim`: random players, no API calls."""
    base = args.seed if args.seed is not None else random.randrange(2 ** 32)
    results = [asyncio.run(build(args, base + i, None)[0].run()) for i in range(args.games)]
    wins = {w: sum(r['winner'] == w for r in results) for w in ('good', 'evil', None)}
    print(f'{args.games} random games: {wins}')
