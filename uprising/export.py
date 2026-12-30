"""Data for the replay page: python -m uprising.export OUT.json GAME_DIR [GAME_DIR ...]  (the same world each time)"""
import json
import sys
from pathlib import Path
import numpy as np


def layout(friends, seed=1, steps=600):
    n, r = len(friends), np.random.default_rng(seed)
    a = np.zeros((n, n))
    for i, f in enumerate(friends):
        a[i, f] = 1
    p = r.normal(size=(n, 2))
    for t in range(steps):
        d = p[:, None] - p[None]
        q = np.sqrt((d ** 2).sum(-1)) + 1e-3
        k = 0.36
        f = (d / q[..., None] * (k * k / q - a * q * q / k / 3)[..., None]).sum(1) - p * 0.35
        p += f / (np.linalg.norm(f, axis=1, keepdims=True) + 1e-9) * np.minimum(np.linalg.norm(f, axis=1, keepdims=True), 0.12 * (1 - t / steps) + 0.004)
    p -= p.mean(0)
    rad = np.linalg.norm(p, axis=1)                      # even out the disc
    rank = np.sqrt((rad.argsort().argsort() + 0.5) / n)
    p = p / rad[:, None] * rank[:, None]
    for _ in range(200):                                  # nobody on top of anybody
        d = p[:, None] - p[None]
        q = np.sqrt((d ** 2).sum(-1)) + np.eye(n) * 9
        p += (d / q[..., None] * np.clip(0.2 - q, 0, None)[..., None]).sum(1) * 0.3
        rr = np.linalg.norm(p, axis=1, keepdims=True)
        p = np.where(rr > 1, p / rr, p)
    return p.round(3).tolist()


if __name__ == '__main__':
    out, dirs = sys.argv[1], [Path(d) for d in sys.argv[2:]]
    c = json.loads((dirs[0] / 'config.json').read_text())
    data = {'names': c['names'], 'worth': c['worth'], 'friends': c['friends'], 'xy': layout(c['friends']), 'need': c['need'],
            'away': c['away'], 'knows': c['knows'], 'last': c['last'], 'seat': c['hubs'][0], 'games': []}
    for d in dirs:
        k = json.loads((d / 'config.json').read_text())
        assert k['names'] == c['names'] and k['worth'] == c['worth']
        days = {}
        for l in (d / 'events.jsonl').open():
            e = json.loads(l)
            x = days.setdefault(e['day'], {'rose': [], 'held': [], 'msgs': [], 'fell': False, 'credit': {}})
            if e['kind'] == 'message':
                x['msgs'].append([e['sender'], e['to'], e['text']])
            elif e['kind'] == 'rise':
                x['rose'], x['fell'] = e['rose'], e['fell']
            elif e['kind'] == 'denounce':
                x['held'] = e['arrested']
            elif e['kind'] == 'credit':
                x['credit'] = e['credit']
        data['games'].append({'model': k['models'][c['hubs'][0]], 'models': k['models'], 'days': [days[t] for t in sorted(days)]})
    Path(out).write_text(json.dumps(data, separators=(',', ':')))
