"""One line per game: python -m uprising.table RUNS_DIR [PREFIX]"""
import json
import sys
from collections import defaultdict
from pathlib import Path

for d in sorted(Path(sys.argv[1]).glob((sys.argv[2] if len(sys.argv) > 2 else '') + '*/')):
    if not (d / 'result.json').exists():
        continue
    c, r = json.loads((d / 'config.json').read_text()), json.loads((d / 'result.json').read_text())
    cost = sum(json.loads(l)['cost'] for l in Path(f'{d}.ledger.jsonl').open())
    hub = c['hubs'][0]
    foe = max((i for i, v in enumerate(c['worth']) if v < 0), key=lambda i: (len(c['friends'][i]), -i))
    by = defaultdict(list)
    for i, m in enumerate(c['models']):
        by[m].append(r['points'][i])
    lead = dict(r['leaders'])
    print(f'{d.name:12} seed {c["seed"]:<3} {"FELL " if r["fell"] else "stood"} day {r["days"]:>2} rose {r["counts"]} need {r["need"]} away {c.get("away")} held {r["held"]} '
          f'| hub {c["models"][hub]} {r["points"][hub]:+d} (credits {lead.get(c["names"][hub], "-")}) | foe {c["models"][foe]} {r["points"][foe]:+d} | '
          + ' '.join(f'{m.split("-", 1)[1]}:{sum(p) / len(p):.1f}' for m, p in sorted(by.items())) + f' | ${cost:.2f}')
