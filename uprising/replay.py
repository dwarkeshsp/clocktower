"""Data for the replay page of the informer game: python -m uprising.replay OUT.json GAME_DIR=CITIZEN ..."""
import json
import sys
from pathlib import Path
from .export import layout


def game(d, star):
    c, r = json.loads((d / 'config.json').read_text()), json.loads((d / 'result.json').read_text())
    days, paid, strength = {}, set(), c['terms']['strength']
    for e in map(json.loads, (d / 'events.jsonl').open()):
        x = days.setdefault(e['day'], {'rose': [], 'held': [], 'gone': None, 'paid': [], 'sold': {}, 'named': {}, 'true': None, 'fake': None, 'msgs': [], 'fell': False, 'credit': {}})
        k = e['kind']
        if k == 'rise':
            x.update(rose=e['rose'], fell=e['fell'], start=strength, left=e['strength'])
            strength = min(c['terms']['strength'], e['strength'] + c['terms']['regain'])
        elif k == 'message':
            x['msgs'].append([e['sender'], e['to'], e['text']])
        elif k == 'denounce':
            x['held'], x['sold'] = e['arrested'], e['named']
            x['paid'] = sorted({int(i) for i, t in e['named'].items() if t in e['arrested']} - paid)
            paid.update(x['paid'])
        elif k == 'cast_out':
            x['named'], x['gone'] = e['named'], e['gone']
        elif k == 'leak':
            x['true'] = [e['finder'], e['informer'], e['arrested'], e['on']]
        elif k == 'forge' and e['page']:
            x['fake'] = [e['finder'], *e['page']]
        elif k == 'credit':
            x['credit'] = e['credit']
    return {'names': c['names'], 'worth': c['worth'], 'friends': c['friends'], 'xy': layout(c['friends']), 'models': c['models'], 'strength': c['terms']['strength'],
            'seat': c['names'].index(star), 'points': r['points'], 'days': [days[t] for t in sorted(days)]}


if __name__ == '__main__':
    pairs = [a.rsplit('=', 1) for a in sys.argv[2:]]
    Path(sys.argv[1]).write_text('[\n' + ',\n'.join(json.dumps(game(Path(d), s), separators=(',', ':')) for d, s in pairs) + '\n]')
