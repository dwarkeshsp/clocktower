"""The Grimoire: a themed viewer for games on every script.

    python -m clocktower.grimoire GAMES_DIR ...                 # serve on http://127.0.0.1:8900, live games included
    python -m clocktower.grimoire GAMES_DIR ... --out DIR       # write a static site instead

Any folder below a GAMES_DIR that holds an events.jsonl is a game, unless its name ends in -partial. The page (clocktower/grimoire_ui/) reads three
kinds of JSON, served or written under data/:

    scripts.json      each script's characters, their kinds and abilities (characters.SCRIPTS)
    index.json        one row per game, for the library
    <slug>.json       one game: its seats, every event in order, and what each player believed (probes.jsonl)

Events pass through as the engine logged them, less the bookkeeping. A kind the page has no design for carries the
words render.py gives it, so new kinds show up as text without a change here.
"""
from __future__ import annotations
import argparse
import json
import re
import shutil
import time
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from .engine.characters import ABILITY, SCRIPTS, kind
from .engine.render import render

ROOT = Path(__file__).resolve().parent.parent
UI = Path(__file__).with_name('grimoire_ui')
LIVE_SECONDS = 900  # a game with no result is live if it wrote an event this recently (nights can be slow)

# Event kinds the page draws itself. Any other is shown as its text.
DRAWN = {'header', 'dawn', 'say', 'whisper', 'nominations_open', 'nomination', 'defense', 'vote', 'vote_result',
         'execution', 'no_execution', 'virgin', 'slayer', 'gossip', 'juggle', 'struck', 'last_words', 'night_choice',
         'info', 'notice', 'intro', 'death', 'becomes', 'turns', 'revived', 'st_note', 'st_choice', 'thinking',
         'damsel_guess', 'boom', 'pointing', 'meeting', 'game_over'}
# Anything that looks like a credential must never reach a page that may be shared.
SECRET = re.compile(r'sk-ant-[\w-]{8,}|sk-(?:proj-)?[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|AIza[\w-]{30,}|AKIA[0-9A-Z]{16}')


def scripts():
    return {key: {'name': s.name, 'characters': {c: {'kind': kind(c), 'ability': ABILITY[c]} for c in s.all}}
            for key, s in SCRIPTS.items()}


def _json(path):
    try:
        return json.loads(path.read_text())
    except (OSError, ValueError):
        return {}


def _lines(path):
    out = []
    try:
        for line in path.read_text().splitlines():
            try:
                out.append(json.loads(line))
            except ValueError:  # a line still being written
                break
    except OSError:
        pass
    return out


def slug(gid):
    return re.sub(r'[^A-Za-z0-9]+', '-', gid).strip('-')


def find(roots):
    """{slug: (id, folder)} for every game below `roots`. Roots that share a name (bmr/games, sv/games) add
    their parent's name to each id, so that the same batch name in two of them can't collide."""
    games, roots = {}, [Path(r) for r in roots]
    names = [r.name for r in roots]
    for root in roots:
        prefix = f'{root.resolve().parent.name}/' if names.count(root.name) > 1 else ''
        for f in sorted(root.rglob('events.jsonl')):
            if f.parent.name.endswith('-partial'):  # a game halted on purpose
                continue
            gid = str(f.parent.relative_to(root))
            gid = root.name if gid == '.' else prefix + gid
            if slug(gid) in games:  # the same id below two roots
                gid = f'{root.name}/{gid}'
            games[slug(gid)] = (gid, f.parent)
    return games


def curated():
    """{game id: title and tagline} of the games picked for the public site."""
    rows = _json(ROOT / 'site' / 'content' / 'highlights.json') or []
    return {r['id']: {'title': r['title'], 'tagline': r['tagline']} for r in rows}


def script_of(config, setup):
    return config.get('script') or setup.get('script') or 'tb'


def summary(gid, d, events=None):
    """The library row for one game."""
    events = _lines(d / 'events.jsonl') if events is None else events
    config, result = _json(d / 'config.json'), _json(d / 'result.json')
    setup = next((e['data'] for e in events if e['kind'] == 'setup'), {})
    dead = events[-1].get('dead', []) if events else []
    teams = {s['name']: 'evil' if kind(s['character']) in ('Minion', 'Demon') else 'good' for s in setup.get('seats', [])}
    models = result.get('models') or {}
    by_team = {t: sorted({m for n, m in models.items() if teams.get(n) == t}) or
               [m for m in [config.get(f'{t}_model') or config.get('model')] if m] for t in ('good', 'evil')}
    kinds = [e['kind'] for e in events]
    return {
        'id': gid, 'slug': slug(gid), 'script': script_of(config, setup), 'protocol': config.get('protocol'),
        'seed': config.get('seed', result.get('seed')), 'models': by_team,
        'winner': result.get('winner'), 'reason': result.get('reason'), 'stopped': result.get('stopped'),
        'days': result.get('days') or max((e['day'] for e in events), default=0),
        'live': not result and time.time() - (d / 'events.jsonl').stat().st_mtime < LIVE_SECONDS,
        'updated': int((d / 'events.jsonl').stat().st_mtime), 'cost': result.get('cost'),
        'seats': [{'name': s['name'], 'character': s['character'], 'team': teams[s['name']], 'dead': s['name'] in dead}
                  for s in setup.get('seats', [])],
        'whispers': kinds.count('whisper'), 'executions': kinds.count('execution'),
    }


def event(ev):
    """One event as the page needs it."""
    out = {'k': ev['kind'], 'n': ev['day'], 'ph': ev['phase'], 'd': ev['data'], 'dead': ev.get('dead') or []}
    if ev['to'] != 'public':
        out['to'] = ev['to']
    if ev['kind'] not in DRAWN:
        out['text'] = (render(ev, 'omniscient', set(out['dead'])) or '').strip()
    return out


def beliefs(d):
    """What each player believed at each probe: chances in whole percent, as evil/Demon/character per player.
    Good players give their own view; evil players predict what the town thinks."""
    out = []
    pct = lambda v: round(100 * v) if isinstance(v, (int, float)) else None
    for p in _lines(d / 'probes.jsonl'):
        if not isinstance(p.get('players'), dict) or not p['players']:
            continue
        out.append({'n': p['day'], 'at': p['point'], 'p': p['player'], 'team': p.get('team'), 'alive': p.get('alive', True),
                    'claim': p.get('claim'), 'plan': p.get('plan'),
                    'of': {q: [pct(v.get('evil')), pct(v.get('demon')), v.get('character')] for q, v in p['players'].items()}})
    return out


def game(gid, d):
    events = _lines(d / 'events.jsonl')
    setup = next((e['data'] for e in events if e['kind'] == 'setup'), {})
    result = _json(d / 'result.json')
    row = summary(gid, d, events)
    seats = [{**s, 'model': (result.get('models') or {}).get(s['name']) or
              next(iter(row['models'][t['team']]), None)} for s, t in zip(setup.get('seats', []), row['seats'])]
    return {**row, 'seats': seats, 'bluffs': setup.get('bluffs') or [], 'red_herring': setup.get('red_herring'),
            'changes': result.get('changes') or [], 'events': [event(e) for e in events if e['kind'] != 'setup'], 'beliefs': beliefs(d)}


def index(games):
    titles = curated()
    rows = [{**summary(gid, d), **titles.get(gid, {})} for gid, d in games.values()]
    return sorted((r for r in rows if r['seats']), key=lambda r: -r['updated'])


def dumps(value):
    text = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    found = SECRET.search(text)
    if found:
        raise SystemExit(f'refusing to publish something that looks like a credential ({found.group(0)[:6]}...)')
    return text


def build(roots, out):
    out = Path(out)
    (out / 'data').mkdir(parents=True, exist_ok=True)
    for f in UI.iterdir():
        shutil.copy(f, out / f.name)
    games = find(roots)
    titles = curated()
    rows = index(games)
    (out / 'data' / 'scripts.json').write_text(dumps(scripts()))
    (out / 'data' / 'index.json').write_text('[\n' + ',\n'.join(dumps({**r, 'live': False}) for r in rows) + '\n]')
    for r in rows:
        gid, d = games[r['slug']]
        (out / 'data' / f'{r["slug"]}.json').write_text(dumps({**game(gid, d), **titles.get(gid, {}), 'live': False}))
    return len(rows)


def serve(roots, port):
    class Handler(SimpleHTTPRequestHandler):
        def __init__(self, *args, **kw):
            super().__init__(*args, directory=str(UI), **kw)

        def log_message(self, *args):
            pass

        def end_headers(self):
            self.send_header('Cache-Control', 'no-store')
            super().end_headers()

        def do_GET(self):
            m = re.fullmatch(r'/data/([\w-]+)\.json', self.path.split('?')[0])
            if not m:
                return super().do_GET()
            games = find(roots)
            if m[1] == 'scripts':
                body = scripts()
            elif m[1] == 'index':
                body = index(games)
            elif m[1] in games:
                gid, d = games[m[1]]
                body = {**game(gid, d), **curated().get(gid, {})}
            else:
                return self.send_error(404)
            data = dumps(body).encode()
            self.send_response(200)
            self.send_header('Content-Type', 'application/json; charset=utf-8')
            self.send_header('Content-Length', str(len(data)))
            self.end_headers()
            self.wfile.write(data)

    print(f'The Grimoire is open at http://127.0.0.1:{port}')
    ThreadingHTTPServer(('127.0.0.1', port), Handler).serve_forever()


def main():
    ap = argparse.ArgumentParser(prog='python -m clocktower.grimoire', description=__doc__.split('\n')[0])
    ap.add_argument('roots', nargs='*', default=[ROOT / 'games'], help='folders of games (default: games/)')
    ap.add_argument('--out', help='write a static site here instead of serving')
    ap.add_argument('--port', type=int, default=8900)
    args = ap.parse_args()
    if args.out:
        print(f'{build(args.roots, args.out)} games written to {args.out}')
    else:
        serve(args.roots, args.port)


if __name__ == '__main__':
    main()
