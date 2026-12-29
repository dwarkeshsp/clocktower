"""One game as compact JSON for the replay page: python -m campaign.export GAME_FOLDER game.json "Title" "Subtitle" """
import json
import sys
from pathlib import Path
from .world import REGIONS

LABEL = {'claude-opus-5-6': 'Claude Opus 5.6', 'claude-sonnet-5-6': 'Claude Sonnet 5.6', 'claude-haiku-5-5': 'Claude Haiku 5.5',
         'claude-fable-5-2': 'Claude Fable 5.2', 'gpt-6-luna': 'GPT-6 Luna', 'gpt-6.2-sol': 'GPT-6.2 Sol',
         'gpt-6.3-astra': 'GPT-6.3 Astra', 'gemini-4-neon': 'Gemini 4 Neon', 'script': 'Fixed script'}


def export(folder, title, sub):
    c = json.loads((folder / 'config.json').read_text())
    P, models = c['projects'], [LABEL.get(m, m) for m in c['models']]
    days = [{'speech': [None] * len(c['sponsor']), 'letters': []} for _ in range(c['days'] * c.get('decisions', 1))]
    for line in (folder / 'events.jsonl').read_text().splitlines():
        e = json.loads(line)
        d = days[e['day'] - 1]
        if e['kind'] == 'speech':
            d['speech'][e['sponsor']] = {'plan': [P[p] for p in e['plan']], 'text': e['text']}
        elif e['kind'] == 'letter':
            d['letters'].append([e['sender'], e['to'], e['text']])
        else:
            d['backing'] = e['backing']
    want = [[f'{P[p]} {v[p]:+d}' for p in sorted(range(len(P)), key=lambda p: -v[p])[:3]] for v in c['value']]
    return {'decision': c['days'], 'most': c.get('rule') == 'most', 'title': title, 'sub': sub, 'names': c['names'], 'region': [REGIONS[g] for g in c['regions']], 'sponsor': c['sponsor'],
            'model': [models[s] for s in c['sponsor']], 'models': models, 'want': want, 'days': days}


if __name__ == '__main__':
    Path(sys.argv[2]).write_text(json.dumps(export(Path(sys.argv[1]), *sys.argv[3:5]), ensure_ascii=False))
