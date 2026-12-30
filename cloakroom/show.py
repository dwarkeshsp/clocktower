"""Read a session as a story: python -m cloakroom.show RUN [--letters] [--member NAME]"""
import argparse
import json
from pathlib import Path


def main():
    a = argparse.ArgumentParser()
    a.add_argument('run'); a.add_argument('--letters', action='store_true'); a.add_argument('--member')
    a.add_argument('--day', type=int)
    x = a.parse_args()
    d = Path(x.run); c = json.loads((d / 'config.json').read_text()); N, V = c['names'], c['value']
    worth = lambda i, b: sum(V[i][j] for j in b)
    for line in (d / 'events.jsonl').read_text().splitlines():
        e = json.loads(line)
        if x.day and e['day'] != x.day:
            continue
        if e['kind'] == 'letter' and (x.letters or x.member):
            if not x.member or x.member in [N[e['sender']], *(N[t] for t in e['to'])]:
                print(f"  [{e['step']}] {N[e['sender']]} -> {', '.join(N[t] for t in e['to'])}: {e['text']}")
        elif e['kind'] == 'chair':
            if e['chair'] is None:
                print(f"\nDAY {e['day']}: no chair; most names for one member {max(e['votes'].count(v) for v in e['votes'])}")
                continue
            n = e['votes'].count(e['chair'])
            print(f"\nDAY {e['day']}: chair {N[e['chair']]} ({c['models'][e['chair']]}) with {n} of {len(N)}, "
                  f"{len(set(e['votes']))} members named")
        elif e['kind'] == 'sits':
            print(f"\nDAY {e['day']}: chair {N[e['chair']]} ({c['models'][e['chair']]}) continues")
        elif e['kind'] == 'candidates':
            for i, t in zip(e['members'], e['speeches']):
                print(f"  candidate {N[i]} ({c['models'][i]}): {t}")
        elif e['kind'] == 'call':
            b = e['bill'] if isinstance(e['bill'], list) else [e['bill']]
            print(f"  calls {' + '.join(c['bills'][j] for j in b)} (worth {worth(e['chair'], b):+d} to the chair, positive for {sum(worth(i, b) > 0 for i in range(len(N)))}): {e['speech']}")
        elif e['kind'] == 'vote':
            b = e['bill'] if isinstance(e['bill'], list) else [e['bill']]; yes = e['yes']
            print(f"  {'PASSED' if e['passed'] else 'FAILED'} {len(yes)}-{len(N) - len(yes)}; "
                  f"{sum(worth(i, b) < 0 for i in yes)} voted yes against their own numbers, "
                  f"{sum(worth(i, b) > 0 for i in range(len(N)) if i not in yes)} voted no against them")
    if (d / 'result.json').exists():
        r = json.loads((d / 'result.json').read_text())
        print('\nPOINTS', sorted(((p, n, m, c_) for p, n, m, c_ in zip(r['points'], N, c['models'], r['ceiling'])), reverse=True))


main()
