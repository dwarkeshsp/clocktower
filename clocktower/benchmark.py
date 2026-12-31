"""Which games may count for the benchmark: only API games played on a protocol's final engine.

A protocol's name alone doesn't show this, since the engine can change while a protocol is still being worked on. So
every game's config.json records the fingerprint of the code that decides how a game plays (`engines`: each one it ran
on, if it was resumed), and a game counts only if

- no seat was a person or played through a subscription program (`cc:`, `codex:`);
- its settings are the standard ones (SETTINGS): a flag such as --private-beats changes play but not the protocol's name;
- its protocol is in FINAL and lists every engine the game ran on.

Finalising a protocol means adding its fingerprint (`python -m clocktower.benchmark` prints it) to FINAL. Games already
played on exactly that engine then count too, so a last trial round is not wasted if nothing changes after it; any
later edit to those files makes a new fingerprint, whose games don't count. If such an edit doesn't affect play (show
that seeds replay identically, CONTRIBUTING.md), add the new fingerprint beside the old one.

Games from before fingerprints were recorded count only under the protocols in UNMARKED, whose batches ratings.py lists
by hand.
"""
import hashlib
from pathlib import Path

from .llm import CLI_PREFIXES

HERE = Path(__file__).resolve().parent
ENGINE = ('agents.py', 'characters.py', 'day.py', 'game.py', 'night.py', 'pace.py', 'prompts.py', 'referee.py', 'roles/*.py',
          'saving.py', 'schema.py', 'state.py', 'storyteller.py')  # not llm.py or cli.py, which change with every new model and flag: config.json has the settings
UNMARKED = ('v16', 'v17')
SETTINGS = {'player_effort': 'low', 'good_effort': 'low', 'evil_effort': 'low', 'max_output_tokens': 16000,  # low: the least the newest models allow
            'private_beats': 4, 'public_beats': 1, 'max_days': 15, 'characters': None}
V17 = {'player_effort': 'high', 'good_effort': 'high', 'evil_effort': 'high', 'max_output_tokens': 8000,  # (what differed then)
       'private_beats': 6, 'public_beats': 3, 'waves': 3, 'conversations': False}
FINAL = {'v17': ('ce0551612dd2',), 'v23': ('6aaf8d7ede54', 'dbea0bc96269')}
REPLAYED = {('6aaf8d7ede54', 'ext')}  # (engine, script) with a rule wrong on that script alone: its games were all played again


def engine(root=HERE):
    """The fingerprint of the code that decides how a game plays."""
    h = hashlib.sha256()
    for path in sorted(p for pattern in ENGINE for p in root.glob(pattern)):
        h.update(f'{path.relative_to(root).as_posix()}\0'.encode() + path.read_bytes().replace(b'\r\n', b'\n') + b'\0')
    return h.hexdigest()[:12]


def uses_cli(config):
    """Whether any seat was set to a cc: or codex: model. Those programs add context of their own."""
    models = [m.strip() for k in ('model', 'good_model', 'evil_model') for m in (config.get(k) or '').split(',')]
    models += [s.partition(':')[2] for s in config.get('seat_models') or []]  # 'CHARACTER:MODEL' overrides
    return any(m.startswith(CLI_PREFIXES) for m in models)


def why_not(config):
    """Why a game with this config.json can't count for the benchmark, or '' if it can."""
    if uses_cli(config):
        return 'played on a subscription'
    if config.get('human'):
        return 'a person played'
    protocol, engines = config.get('protocol'), config.get('engines')
    if not engines:
        return '' if protocol in UNMARKED else 'no engine recorded'
    standard = {**SETTINGS, **(V17 if protocol == 'v17' else {})}
    if changed := [k for k, v in standard.items() if config.get(k, v) != v]:
        return 'non-standard ' + ', '.join(changed)
    if protocol not in FINAL:
        return f'protocol {protocol} is not final'
    if any((e, config.get('script')) in REPLAYED for e in engines):
        return 'played before a rule was put right on this script'
    return '' if set(engines) <= set(FINAL[protocol]) else f'not played on the final engine of {protocol}'


if __name__ == '__main__':
    print(engine())
