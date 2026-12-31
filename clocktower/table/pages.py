"""Games as a page to read: every private conversation in one piece, instead of the order in which remarks were made.

    python -m clocktower.table.pages games/table/r4-tb/game-01 ... --out DIR     then open DIR/index.html over http
"""
from __future__ import annotations
import argparse
import json
import re
import shutil
from pathlib import Path

from ..engine.characters import SCRIPTS
from .storyteller import short

LABEL = {'drunk_as': 'Who the Drunk thinks they are', 'red_herring': "The Fortune Teller's red herring", 'bluffs': "The Demon's bluffs",
         'starpass': 'Who inherits the Imp'}


def game(folder):
    """One game: who is who, how it ended, and its scenes in order."""
    events = [json.loads(line) for line in (folder / 'events.jsonl').open()]
    script = None
    out = {'scenes': [], 'seats': [], 'deaths': {}}
    scene, huddles, why = None, [], ''

    def add(**item):
        scene['items'].append(item)

    def leave(x):
        for h in huddles:
            if x in h['now']:
                h['now'].remove(x)
                if h['said'] and len(h['now']) > 1:
                    h['lines'].append({'move': f'{x} leaves'})
        huddles[:] = [h for h in huddles if len(h['now']) > 1]

    for e in events:
        k, d = e['kind'], e['data']
        if k in ('setup', 'header') or scene is None:
            if k == 'setup':
                script = SCRIPTS[d['script']]
                out['script'] = script.name
                out['seats'] = [{**s, 'evil': s['character'] in (*script.minions, *script.demons)} for s in d['seats']]
                continue
            name = d['text'] if k == 'header' else 'Setting up'
            huddles, scene = [], {'name': name, 'night': not name.startswith('Day'), 'items': []}
            out['scenes'].append(scene)
        if k == 'st_note':
            why = d['text'].partition(': ')[2] if d['text'].startswith(('Day', *LABEL)) or ':' in d['text'] else d['text']
            what, _, rest = d['text'].partition(': ')
            if what == 'Day':
                why = rest
            else:  # "Empath:Gray: because ..."
                m = re.match(r'([^:]+(?::[^: ][^:]*)?): (.*)', d['text'], re.S)
                why = m[2] if m else d['text']
                if not m or ' ' in m[1] and 'does not die' in m[1]:
                    add(t='note', text=d['text'])
        elif k == 'st_choice':
            role, _, who = d['id'].partition(':')
            add(t='ruling', what=LABEL.get(role, role), who=who, value=short(d['value']) if isinstance(d['value'], dict) else str(d['value']), why=why)
            why = ''
        elif k == 'night_choice':
            add(t='night', who=d['player'], role=d.get('role') or '', text=' and '.join(d.get('targets') or []) or 'no one')
        elif k == 'info':
            add(t='info', who=e['to'][0] if isinstance(e['to'], list) else '', text=d['text'].partition(': ')[2] or d['text'])
        elif k == 'dawn':
            add(t='event', text=f'Died in the night: {", ".join(d["deaths"])}' if d['deaths'] else 'Nobody died in the night')
        elif k == 'storyteller':
            add(t='st', text=d['text'], why=why)
            why = ''
        elif k == 'say':
            add(t='say', who=d['speaker'], text=d['text'])
        elif k == 'meeting':
            for x in d['players']:
                leave(x)
            h = {'t': 'huddle', 'now': list(d['players']), 'who': list(d['players']), 'lines': [], 'said': False}
            huddles.append(h)
            scene['items'].append(h)
        elif k == 'joins':
            leave(d['player'])
            h = next((h for h in huddles if set(h['now']) & set(d['group'])), None)
            if h:
                h['now'].append(d['player'])
                h['who'] += [d['player']] if d['player'] not in h['who'] else []
                h['lines'].append({'move': f'{d["player"]} joins'})
        elif k == 'drift':
            for x in d['players']:
                leave(x)
        elif k == 'whisper':
            h = next((h for h in huddles if d['from'] in h['now']), None)
            if h:
                h['said'] = True
                h['lines'].append({'who': d['from'], 'text': d['text']})
        elif k == 'nominations_open':
            huddles = []
            add(t='event', text='Nominations open')
        elif k in ('nomination', 'defense'):
            who = d['nominator'] if k == 'nomination' else d['nominee']
            add(t=k, who=who, target=d['nominee'], text=d['text'])
        elif k == 'vote':
            if scene['items'][-1].get('t') != 'votes':
                add(t='votes', target=d['nominee'], votes=[])
            scene['items'][-1]['votes'].append([d['voter'], bool(d['yes']), d.get('text') or ''])
        elif k == 'vote_result':
            add(t='event', text=f'{d["votes"]} {"vote" if d["votes"] == 1 else "votes"} for executing {d["nominee"]}, {d["needed"]} needed')
        elif k == 'execution':
            add(t='event', text=f'{d["player"]} is executed' + ('' if d['died'] else ' but does not die'))
        elif k == 'virgin':
            add(t='event', text=f'{d["nominee"]} is the Virgin, and {d["nominator"]} is a Townsfolk: executed at once')
        elif k == 'slayer':
            add(t='event', text=f'{d["shooter"]} claims to be the Slayer and shoots {d["target"]}. ' + (f'{d["target"]} dies' if d['died'] else 'Nothing happens'))
        elif k == 'becomes':
            add(t='note', text=f'{d["player"]} is now the {d["character"]}')
        elif k == 'death':
            out['deaths'].setdefault(d['player'], scene['name'])
            if scene['night']:
                add(t='event', text=f'{d["player"]} dies')
        elif k == 'game_over':
            out['winner'], out['reason'] = d['winner'], d['reason']
            add(t='event', text=f'{(d["winner"] or "nobody").capitalize()} wins. {d["reason"]}')
    for s in out['scenes']:
        s['items'] = [{a: b for a, b in i.items() if a not in ('now', 'said')} for i in s['items'] if i['t'] != 'huddle' or i['lines']]
    out['scenes'] = [s for s in out['scenes'] if s['items']]
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('games', nargs='+', type=Path)
    p.add_argument('--titles', nargs='*', default=[])
    p.add_argument('--out', type=Path, required=True)
    args = p.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    index = []
    for i, folder in enumerate(args.games, 1):
        g = game(folder)
        g['title'] = args.titles[i - 1] if i <= len(args.titles) else f'{g["script"]} {i}'
        (args.out / f'game-{i}.json').write_text(json.dumps(g, ensure_ascii=False))
        index.append({'file': f'game-{i}.json', 'title': g['title'], 'winner': g.get('winner')})
    (args.out / 'games.json').write_text(json.dumps(index))
    shutil.copy(Path(__file__).with_name('pages.html'), args.out / 'index.html')


if __name__ == '__main__':
    main()
