"""Build the public website (clocktowerbench.com) as static files.

    python -m clocktower.export --games games               # the public site, into site/dist
    python -m clocktower.export --games games --serve       # ... and preview it on localhost:8000

Pages are hand-written fragments (site/src/pages) wrapped in site/src/layout.html. They read:

    data/results.json      everything the charts show: the ratings over five scripts and the 2026 study before it
    data/scripts.json      each script's characters, their kinds and abilities, and the terms explained on hover
    data/index.json        one row per game, for the library
    data/highlights.json   site/content/highlights.json, each quote located in its game
                           (site/content/notes.json gives every rated game its title and tagline)
    data/games/<id>.json.gz   one game: its seats and every event in order (the page inflates it)

Which games: the rated games over five scripts (`ratings.BATCHES`), and the 2026 Trouble Brewing study: its rating
fit (`first_study.ratings.BATCHES`), the 20 Opus 4.8 games that fit drops, and the mixed-team games. reader.py opens any others.
"""
from __future__ import annotations
import argparse
import glob
import gzip
import hashlib
import json
import re
import shutil
from collections import defaultdict
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import ratings
from .benchmark import why_not
from .engine import characters, probe
from .engine.render import render
from .first_study.ratings import BATCHES, DROPPED

ROOT = Path(__file__).resolve().parent.parent
SITE = ROOT / 'site'
MIXED_BATCHES = ['v17/b1-*', 'v17/b2-*']
GROUPS = [*((b, 'scripts') for b in ratings.BATCHES), *((b, 'study') for b in BATCHES), *((b, 'mixed') for b in MIXED_BATCHES)]
EVIL = characters.EVERY_EVIL

# Display name and lab of every model in the published games.
MODELS = {
    'claude-opus-4-6': ('Opus 4.6', 'Anthropic'), 'gpt-5.4': ('GPT-5.4', 'OpenAI'),
    'claude-opus-4-7': ('Opus 4.7', 'Anthropic'), 'gpt-5.5': ('GPT-5.5', 'OpenAI'),
    'claude-opus-4-8': ('Opus 4.8', 'Anthropic'), 'claude-fable-5': ('Fable 5', 'Anthropic'),
    'gpt-5.6-sol': ('GPT-5.6 Sol', 'OpenAI'), 'claude-fable-5-1': ('Fable 5.1', 'Anthropic'),
    'gpt-6-astra': ('GPT-6 Astra', 'OpenAI'), 'claude-opus-5-5': ('Opus 5.5', 'Anthropic'),
    'gpt-6.1-sol': ('GPT-6.1 Sol', 'OpenAI'), 'claude-fable-5-2': ('Fable 5.2', 'Anthropic'),
    'gpt-6.2-astra': ('GPT-6.2 Astra', 'OpenAI'), 'gemini-4-neon': ('Gemini 4 Neon', 'Google'),
    'gpt-6.3-astra': ('GPT-6.3 Astra', 'OpenAI'), 'claude-opus-5-6': ('Opus 5.6', 'Anthropic'),
}
MIXED_ID = 'mixed:claude-opus-5-5+gpt-5.6-sol'

# Words of the game beyond the characters, explained on hover: (team or None, text). Matched as whole words,
# case-sensitively, with an optional plural s.
TERMS = {
    'Demon': ('evil', 'The evil player the town must find. On most nights the Demon kills. Good wins when the Demon dies.'),
    'Minion': ('evil', "The Demon's helpers. They start the game knowing who the Demon is and who each other are."),
    'Townsfolk': ('good', 'Good characters whose ability helps the town: most of the table.'),
    'Outsider': ('good', 'Good characters whose ability gets in the way of their own team.'),
    'Storyteller': (None, 'The referee: deals the characters, runs the nights and decides what false information says. '
                          'Here the Storyteller is code, not a person or a model.'),
    'Grimoire': (None, "The Storyteller's record of every player's true character. Only the Spy and the Widow ever see it."),
    'poisoned': (None, "A poisoned player's ability does not work, what it tells them may be false, and nobody tells them so."),
    'drunk': (None, "A drunk player's ability does not work, what it tells them may be false, and nobody tells them so."),
    'ghost vote': (None, 'A dead player keeps one vote for the rest of the game.'),
    'red herring': (None, 'A good player who looks like the Demon to the Fortune Teller all game.'),
    'Demon bluff': (None, 'A good character not in play, shown to the Demon at the start, so evil can claim it safely.'),
    'starpass': (None, 'The Imp kills itself at night, and a Minion becomes the Imp. A night death usually looks like proof of '
                       'good, so this moves the Demon to someone the town may already trust.'),
    'bus': (None, 'Evil voting to execute one of its own, to look good or to save the Demon.'),
}
TERMS['star-pass'] = TERMS['star pass'] = TERMS['starpass']   # spellings the models use
TERMS['buss'] = TERMS['bus']                                   # "bussed", "bussing"


# Anything that looks like a credential must never reach the published data.
SECRET = re.compile(r'sk-ant-[A-Za-z0-9_-]{8,}|sk-(?:proj-)?[A-Za-z0-9]{20,}|hf_[A-Za-z0-9]{20,}|AIza[A-Za-z0-9_-]{30,}|'
                    r'AKIA[0-9A-Z]{16}|xox[bp]-[A-Za-z0-9-]{10,}|ghp_[A-Za-z0-9]{20,}|sk_[a-f0-9]{32,}')


def _json(path):
    return json.loads(Path(path).read_text())


def _lines(path):
    """The JSON lines of a log, up to one still being written."""
    out = []
    for line in Path(path).read_text().splitlines():
        try:
            out.append(json.loads(line))
        except ValueError:
            break
    return out


def dumps(value, where='the site data'):
    text = json.dumps(value, ensure_ascii=False, separators=(',', ':'))
    check_secrets(text, where)
    return text


def check_secrets(text, where):
    m = SECRET.search(text)
    if m:
        raise SystemExit(f'refusing to publish {where}: it contains something that looks like a credential '
                         f'({m.group(0)[:6]}...)')


def team_id(models):
    """One id per team: a model id, or MIXED_ID for the Opus 5.5 + GPT-5.6 Sol mixed team."""
    ms = sorted(set((models or 'unknown').split(',')))
    return ms[0] if len(ms) == 1 else 'mixed:' + '+'.join(ms)


def safe_name(gid):
    return gid.replace('/', '--')


def twin_of(gid):
    return gid[:-5] if gid.endswith('-swap') else gid + '-swap'


# ---------------------------------------------------------------- which games

def finished(d):
    return (d / 'events.jsonl').exists() and (d / 'result.json').exists() and _json(d / 'result.json').get('winner') in ('good', 'evil')


def select(root):
    """[(game id, group)] of the published games: 'scripts', 'study', 'unrated' (Opus 4.8's v16 games) or 'mixed'."""
    root, out = Path(root), []
    for pattern, group in GROUPS:
        for d in sorted(Path(p) for p in glob.glob(f'{root}/{pattern}/game-*')):
            if not finished(d):
                continue
            config = _json(d / 'config.json')
            if why_not(config):  # a test game (benchmark.py)
                continue
            dropped = group == 'study' and DROPPED[0] in f'{d}/' and DROPPED[1] in (config['good_model'], config['evil_model'])
            out.append((d.relative_to(root).as_posix(), 'unrated' if dropped else group))
    return out


# ---------------------------------------------------------------- one game

ACTOR = {'say': 'speaker', 'whisper': 'from', 'vote': 'voter', 'nomination': 'nominator', 'defense': 'nominee',
         'night_choice': 'player', 'slayer': 'shooter', 'gossip': 'speaker', 'juggle': 'speaker', 'last_words': 'player',
         'damsel_guess': 'speaker'}
UNSEEN = {'setup', 'intro', 'st_choice'}  # told by the seats, or bookkeeping
# Kinds the replay draws itself (site/src/assets/square.js). Any other carries the words render.py gives it.
DRAWN = set(ACTOR) | {'header', 'dawn', 'meeting', 'nominations_open', 'vote_result', 'execution', 'no_execution', 'virgin',
                      'struck', 'info', 'notice', 'death', 'becomes', 'turns', 'revived', 'st_note', 'thinking', 'boom',
                      'pointing', 'game_over'}


def beliefs(path, seats, events=()):
    """Per day: the good players' average P(Demon) for each player (the probe before nominations, else dawn),
    and each good prober's own numbers. Probabilities in whole percent."""
    if not path.exists():
        return []
    names = [s['n'] for s in seats]
    by = defaultdict(lambda: defaultdict(dict))  # (day, point) -> prober -> target -> pct
    alive, demons = {}, {}
    for p in probe.load(path, names, events):
        if p.get('team') != 'good' or not isinstance(p.get('players'), dict):
            continue
        key = (p['day'], p['point'])
        demons[key] = p['demon']
        for t, v in p['players'].items():
            if t in names and isinstance(v, dict) and isinstance(v.get('demon'), (int, float)):
                by[key][p['player']][t] = round(100 * max(0.0, min(1.0, v['demon'])))
        alive[(key, p['player'])] = bool(p.get('alive', True))
    out = []
    for day in sorted({k[0] for k in by}):
        key = (day, 'nominations') if (day, 'nominations') in by else (day, 'dawn')
        probers = by[key]
        living = [p for p in probers if alive.get((key, p))] or list(probers)
        avg = {}
        for t in names:
            vals = [probers[p][t] for p in living if t in probers[p]]
            if vals:
                avg[t] = round(sum(vals) / len(vals))
        out.append({'d': day, 'pt': key[1], 'n': len(living), 'demon': demons.get(key), 'v': avg, 'by': {p: dict(v) for p, v in probers.items()}})
    return out



def events_of(events):
    """The events a reader sees, in order. A turn's private reasoning travels with the move it led to (`t`), and `dead`
    is given whenever it changes."""
    out, waiting, dead = [], {}, []
    for ev in events:
        k, d = ev['kind'], ev['data']
        if k in UNSEEN or (k == 'notice' and d['text'].startswith('(')):  # "(Your nomination was not taken.)"
            continue
        if k == 'header':
            waiting.clear()
        e = {'k': k, 'n': ev['day'], 's': ev['seq'], 'd': d}
        if ev['phase'] in ('night', 'setup'):
            e['night'] = 1
        if ev['to'] != 'public':
            e['to'] = ev['to']
        if (ev.get('dead') or []) != dead:
            e['dead'] = dead = ev.get('dead') or []
        if k not in DRAWN:
            e['x'] = (render(ev, 'omniscient', set(dead)) or '').strip()
        if k == 'thinking':
            waiting[d['player']] = e
        actor = d.get(ACTOR.get(k))
        if actor in waiting:
            thought = waiting.pop(actor)
            e['t'] = thought['d']['text']
            if 'dead' in thought:
                e.setdefault('dead', thought['dead'])
            thought['told'] = True
        out.append(e)
    return [e for e in out if 'told' not in e]


def export_game(d, gid, group=None):
    """The game record the replay reads (site/src/assets/replay.js)."""
    d = Path(d)
    config, events = _json(d / 'config.json'), _lines(d / 'events.jsonl')
    result = _json(d / 'result.json') if (d / 'result.json').exists() else {}  # still being played
    setup = next(e['data'] for e in events if e['kind'] == 'setup')
    intros = {e['to'][0]: e['data']['text'] for e in events if e['kind'] == 'intro' and isinstance(e['to'], list)}
    models = result.get('models') or {}
    seats = []
    for s in setup['seats']:
        seat = {'n': s['name'], 'c': s['character'], 'e': int(s['character'] in EVIL), 'm': models.get(s['name'])}
        if s['shown'] != s['character']:
            seat['shown'] = s['shown']
        if s['name'] in intros:
            seat['intro'] = intros[s['name']]
        seats.append(seat)
    good, evil = (team_id(config.get(f'{t}_model') or config.get('model')) for t in ('good', 'evil'))
    return {
        'id': gid, 'group': group, 'script': config.get('script') or 'tb', 'protocol': config.get('protocol'),
        'seating': config.get('seating') or 'teams', 'seed': result.get('seed'), 'good': good, 'evil': evil,
        'winner': result.get('winner'), 'reason': result.get('reason', ''), 'days': result.get('days') or events[-1]['day'],
        'seats': seats, 'bluffs': setup.get('bluffs') or [], 'herring': setup.get('red_herring'),
        'changes': result.get('changes') or [], 'events': events_of(events),
        'belief': beliefs(d / 'probes.jsonl', [{'n': s['n']} for s in seats], events),
    }


def summary(g, available):
    """The library row for one game."""
    kinds = [characters.kind(s['c']) for s in g['seats']]
    of = lambda k: [s['c'] for s, x in zip(g['seats'], kinds) if x == k]
    twin = twin_of(g['id'])
    return {**{k: g[k] for k in ('id', 'group', 'script', 'good', 'evil', 'winner', 'reason', 'days')},
            'players': len(g['seats']), 'demon': ' '.join(of('Demon')), 'minions': of('Minion'),
            'twin': twin if twin in available else None}


def find_quote(g, quote, event=None):
    """(day, seq, in_reasoning) of the first event whose words, or else whose attached reasoning, contain the quote
    (ignoring case and spacing); (None, None, False) when it is nowhere."""
    norm = lambda s: re.sub(r'\s+', ' ', s or '').lower().replace('\u2019', "'")
    q = norm(quote)
    for thought in (False, True):
        for e in g['events']:
            if event and e['s'] != event:
                continue
            private = e['k'] == 'thinking'
            words = e.get('t') or (e['d']['text'] if private else '') if thought else '' if private else e['d'].get('text')
            if q in norm(words):
                return e['n'], e['s'], thought
    return None, None, False


# ---------------------------------------------------------------- results

def tally(games):
    """Wins and games counted from the results: per model as good and as evil, per pairing, per script, and per script
    and model. `games` holds library rows."""
    count = lambda: [0, 0]
    out = {'side': defaultdict(count), 'pair': defaultdict(count), 'script': defaultdict(count), 'script_model': defaultdict(count),
           'length': defaultdict(count)}
    for g in games:
        won = g['winner'] == 'good'
        for table, key, win in [('side', g['good'] + '|good', won), ('side', g['evil'] + '|evil', not won),
                                ('pair', g['good'] + '|' + g['evil'], won), ('script', g['script'], won),
                                ('script_model', f"{g['script']}|{g['good']}|good", won),
                                ('script_model', f"{g['script']}|{g['evil']}|evil", not won), ('length', str(g['days']), won)]:
            out[table][key][0] += win
            out[table][key][1] += 1
    return out


def judge(g, out):
    """Add one game to the counts of how well towns aim. votes: per model, the yes votes and all votes its good players cast
    on innocent and on guilty players other than themselves. executions: per day, those that hit evil, all of them, and how
    many would have hit evil by picking a living player at random."""
    evil = {s['n']: bool(s['e']) for s in g['seats']}
    model = {s['n']: s['m'] for s in g['seats']}
    alive = set(evil)
    for e in g['events']:
        d = e['d']
        if e['k'] == 'turns':
            evil[d['player']] = d['team'] == 'evil'
        elif e['k'] == 'vote' and not evil[d['voter']] and d['voter'] != d['nominee']:
            count = out['votes'].setdefault(model[d['voter']], {'innocent': [0, 0], 'guilty': [0, 0]})['guilty' if evil[d['nominee']] else 'innocent']
            count[0] += d['yes']
            count[1] += 1
        elif e['k'] == 'execution':
            count = out['executions'].setdefault(str(e['n']), [0, 0, 0])
            count[0] += evil[d['player']]
            count[1] += 1
            count[2] = round(count[2] + sum(evil[p] for p in alive) / len(alive), 3)
        elif e['k'] == 'death':
            alive.discard(d['player'])
        elif e['k'] == 'revived':
            alive.add(d['player'])


def results(rows, town=None):
    """data/results.json: both rating fits, and the counts behind them."""
    released = {m['id']: m['released'] for m in _json(ROOT / 'experiments/models-2026.json')}
    scripts, study = ROOT / 'results/ratings.json', _json(ROOT / 'results/first-study.json')
    out = {'models': {k: {'name': n, 'lab': lab, 'released': released.get(k)} for k, (n, lab) in MODELS.items()},
           'study': {**study, **tally(r for r in rows if r['group'] == 'study')}}
    out['models'][MIXED_ID] = {'name': 'Opus 5.5 + GPT-5.6 Sol', 'lab': 'mixed'}
    if scripts.exists():
        out['scripts'] = {**_json(scripts), **tally(r for r in rows if r['group'] == 'scripts'), **(town or {})}
    return out


def scripts_data():
    return {'scripts': {k: {'name': s.name, 'characters': list(s.all)} for k, s in characters.SCRIPTS.items()},
            'characters': {c: {'kind': characters.kind(c), 'evil': int(characters.is_evil_character(c)), 'ability': text}
                           for c, text in characters.ABILITY.items()},
            'terms': {t: {'team': team, 'text': text} for t, (team, text) in TERMS.items()}}


# ---------------------------------------------------------------- the site

MOVED = {'leaderboard.html': './#results', 'highlights.html': 'games.html#best', 'run.html': 'about.html#run-your-own'}  # old addresses

def render_pages(src, out, config):
    """Wrap each page fragment in the layout. A fragment starts with <!-- title: ... | description: ... | nav: ... -->."""
    layout = (src / 'layout.html').read_text()
    for page in sorted((src / 'pages').glob('*.html')):
        head, body = re.match(r'\s*<!--(.*?)-->(.*)', page.read_text(), re.S).groups()
        meta = {k.strip(): v.strip() for k, v in (part.split(':', 1) for part in head.split(' | '))}
        path = '' if page.stem == 'index' else page.name
        values = {'title': meta['title'], 'description': meta['description'], 'nav': meta.get('nav', page.stem), 'page': page.stem,
                  'canonical': f"https://{config['domain']}/{path}", 'site': f"https://{config['domain']}", 'body': body.strip(),
                  **{k: v for k, v in config.items() if isinstance(v, str)}}
        html = re.sub(r'\{\{(\w+)\}\}', lambda m: values[m[1]], re.sub(r'\{\{body\}\}', lambda m: values['body'], layout))
        (out / page.name).write_text(stamp_assets(html, out))


def stamp_assets(html, out):
    """Append ?v=<content hash> to each local script and stylesheet link, so browsers fetch changed assets after a
    deploy instead of serving a cached copy (the hosts send no cache headers)."""
    def tag(m):
        path = out / m[2]
        return f'{m[1]}="{m[2]}?v={hashlib.sha1(path.read_bytes()).hexdigest()[:8]}"' if path.exists() else m[0]
    return re.sub(r'(src|href)="(assets/[^"?]+\.(?:css|js))"', tag, html)


def site_config(**changes):
    return {**_json(SITE / 'src/config.json'), **changes}


def build_pages(src, out, config):
    shutil.rmtree(out / 'assets', ignore_errors=True)
    shutil.copytree(src / 'assets', out / 'assets')
    shutil.copy(src / '404.html', out / '404.html')
    for name, target in MOVED.items():
        (out / name).write_text(f'<!doctype html><meta charset="utf-8"><title>Moved</title><link rel="canonical" href="{target}">'
                                f'<meta http-equiv="refresh" content="0; url={target}"><a href="{target}">This page has moved.</a>\n')
    (out / 'CNAME').write_text(config['domain'] + '\n')
    (out / '.nojekyll').write_text('')
    render_pages(src, out, config)
    (out / 'data').mkdir(exist_ok=True)
    (out / 'data/scripts.json').write_text(dumps(scripts_data()))


def build(games_root=ROOT / 'games', out=SITE / 'dist', src=SITE / 'src', content=SITE / 'content', pages_only=False, play_url=None):
    games_root, out, src, content = Path(games_root), Path(out), Path(src), Path(content)
    config = site_config(**({'playUrl': play_url} if play_url else {}))
    if pages_only:  # keep the data of an earlier build
        build_pages(src, out, config)
        return None
    shutil.rmtree(out, ignore_errors=True)
    (out / 'data/games').mkdir(parents=True)
    build_pages(src, out, config)

    chosen = select(games_root)
    available = {gid for gid, _ in chosen}
    highlights, notes = {h['id']: h for h in _json(content / 'highlights.json')}, _json(content / 'notes.json')
    rows, size, town = [], 0, {'votes': {}, 'executions': {}}
    for gid, group in chosen:
        g = export_game(games_root / gid, gid, group)
        row = summary(g, available)
        if group == 'scripts':
            judge(g, town)
        if note := notes.get(gid):
            row |= note
            g['title'], g['tagline'] = note['title'], note['tagline']
        if h := highlights.get(gid):
            row |= {'title': h['title'], 'tagline': h['tagline'], 'picked': list(highlights).index(gid) + 1}
            g |= {'title': h['title'], 'tagline': h['tagline'], 'moments': h.get('moments', [])}
            h.update({k: row[k] for k in ('good', 'evil', 'winner', 'days', 'script', 'group')})
            h['day'], h['seq'], h['think'] = find_quote(g, h['quote'], h.get('event'))
            if h['seq'] is None:
                print(f"warning: highlight quote not found in {gid}: {h['quote']!r}")
        rows.append(row)
        blob = gzip.compress(dumps(g, gid).encode(), compresslevel=9, mtime=0)
        (out / 'data/games' / (safe_name(gid) + '.json.gz')).write_bytes(blob)
        size += len(blob)
    (out / 'data/index.json').write_text(dumps(rows))
    (out / 'data/results.json').write_text(dumps(results(rows, town)))
    (out / 'data/highlights.json').write_text(dumps([h for h in highlights.values() if h['id'] in available]))
    print(f'Built {out}: {len(rows)} games, {size / 1e6:.1f} MB of them')
    return rows


def serve(out, port):
    with ThreadingHTTPServer(('127.0.0.1', port), partial(SimpleHTTPRequestHandler, directory=str(Path(out).resolve()))) as server:
        print(f'Preview: http://localhost:{server.server_address[1]} (Ctrl+C to stop)', flush=True)
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            pass


def main(argv=None):
    ap = argparse.ArgumentParser(description='Build the public website into site/dist.')
    ap.add_argument('--games', default=ROOT / 'games', help='the folder of game logs (default: games/)')
    ap.add_argument('--out', default=SITE / 'dist')
    ap.add_argument('--pages-only', action='store_true', help='re-render pages and assets over an existing build (fast)')
    ap.add_argument('--serve', action='store_true', help='then preview it on this machine; Play opens a local table')
    ap.add_argument('--port', type=int, default=8000)
    a = ap.parse_args(argv)
    build(a.games, a.out, pages_only=a.pages_only, play_url='http://localhost:8765' if a.serve else None)
    if a.serve:
        serve(a.out, a.port)


if __name__ == '__main__':
    main()
