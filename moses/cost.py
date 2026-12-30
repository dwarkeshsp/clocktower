"""Money and waiting time by model and step: python -m moses.cost GAME_DIR ..."""
import json
import sys
from collections import defaultdict
from pathlib import Path

for d in map(Path, sys.argv[1:]):
    by = defaultdict(list)
    for r in map(json.loads, (d / 'calls.jsonl').open()):
        by[r['model']].append((r['cost'] or 0, r['latency'] or 0))
    print(d.name, f'${sum(c for v in by.values() for c, _ in v):.2f}')
    for m, v in sorted(by.items(), key=lambda x: -sum(c for c, _ in x[1])):
        print(f'  {m:20} {len(v):4} calls ${sum(c for c, _ in v):.2f}  mean {sum(s for _, s in v) / len(v):.0f}s  max {max(s for _, s in v):.0f}s')
