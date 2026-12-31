# Contributing

Thanks for helping. Useful contributions, roughly in order of how easy they are to review:

- **Analyses of the existing games** (new questions answered from the logs, no API spend): add a report under
  `docs/findings/` with its scripts, and link it from the README.
- **New models**: the `llm/models.py` entry plus a smoke test and memory check (see "Adding a model" in the README).
- **New experiments**: a plan in `experiments/` and, once run, its results, logs and a report. See
  [`docs/experiments.md`](docs/experiments.md) for open questions.
- **Engine, harness and tooling fixes**, with tests.
- **Rule changes**: possible, but they go through the process below.

## Development setup

```sh
python -m venv .venv && . .venv/bin/activate     # Python 3.11+
pip install -e '.[dev]'
python -m unittest discover -s tests             # must pass; makes no API calls and needs no keys
python -m clocktower run --model random --seed 1 --out games/demo/random   # a whole game with random bots
```

Tests cover the rules and the Storyteller (`tests/test_rules.py`, `test_bmr.py`, `test_sv.py` and `test_mixed.py`, including checks that
the Storyteller can give every legal answer and never an impossible one), replaying games (`test_replay.py`, `test_verify.py`), the
tools, the command line, the play table (`test_web.py`) and the docs (`test_docs.py`). CI runs them on every push and pull request. Never
add a test that calls a paid API.

To check the rating code against the published numbers, refit; the output must match byte for byte. (The first study's fit needs its
logs: [`docs/first-study/README.md`](docs/first-study/README.md).)

```sh
python -m clocktower ratings --out /tmp/r.json && cmp /tmp/r.json results/ratings.json
```

## Style

- Plain Python 3.11, standard library first; the only runtime dependencies are `anthropic`, `huggingface_hub` and
  `numpy` (and `tzdata`). Ask before adding one.
- Small functions, short docstrings that say *why*; comments for anything a reader would otherwise have to
  rediscover. Match the surrounding code (single quotes, 120-column lines). `pyflakes clocktower tests` should be clean.
- Every rule should be explainable in one line, with no special cases. Storyteller choices are weights in
  `storyteller.POLICY`, not branches scattered through the engine.
- Docs and reports: lead with the answer, plain words, numbers with intervals, and say how many games are behind a
  claim. Quotes from games must be verbatim from `events.jsonl`.
- Commits: one logical change each, with a message that says what changed and why.

## Changing the rules (the protocol)

The rules are versioned (`PROTOCOL` in `clocktower/runner.py`, currently v23, for every script) and **frozen per batch**: every game in a
batch, and every game behind a published rating, is played under the same version. Ratings compare models only
because they played the same game; a change to prompts, word limits, turn order, Storyteller weights, retries or
anything else that affects play would make new games incomparable with old ones. Even "fixes" shift balance:
[`docs/protocol-history.md`](docs/protocol-history.md) records how small-looking changes moved balance: with up to three
whispers a turn good won 69% of games (v6), and a public who-whispered-to-whom log cut evil from about a third of
games to about a fifth (v15).

So a rule change is a proposal, not a patch:

1. **Open an issue** (template "Rule change proposal") saying what to change, what problem in real games it
   fixes (cite games or a reader report), and what it may cost each side.
2. **Calibrate.** Implement it behind a flag, run a small side-swapped batch against the current rules on the same
   seeds, and compare balance (evil win rate), realism and cost. The `c`- and `w`-batches in `experiments/first-study/` are
   examples, and `docs/first-study/findings/protocol-design/` shows what the readers checked.
3. **Bump the version.** If adopted, the change becomes the default, `PROTOCOL` goes up by one, `docs/PROTOCOL.md`
   is updated, and `docs/protocol-history.md` gets a section saying what changed and why. New games go to
   `games/<new version>/`. A change to play starts a new fit: its games are never pooled with older ones.

Only API games played on a protocol's final engine count for the benchmark. Every game records a fingerprint of the engine
it ran on, and the ratings and the site leave out any game whose fingerprint isn't listed for its protocol in
[`clocktower/benchmark.py`](clocktower/benchmark.py), as well as games with non-standard settings or on a subscription. To
finalise a protocol, add its fingerprint there. Trial games played on that same engine then count.

Any edit to `clocktower/engine/` changes that fingerprint, even one that doesn't affect play. Then no version bump is needed, but show that
play is the same: `python -m clocktower verify` plays all 330 rated games again from their recorded replies (after
`python -m clocktower fetch 'v23/*'`; it takes seconds and costs nothing). Every game must match, and the digest it prints must be the same
before and after your change. Then add the new fingerprint (`python -m clocktower.benchmark`) to `FINAL` beside the old ones.

## Scripts and characters

There are six scripts under one set of rules: Trouble Brewing (`tb`), Bad Moon Rising (`bmr`), Sects & Violets (`sv`, not rated), and three that
mix characters from several sets, Everyone Can Play (`ecp`), Catfishing (`cat`) and Extension Cord (`ext`). They play with `run --script bmr` or, free, `sim --script bmr`. Travellers and Fabled
(such as Extension Cord's Sentinel) are left out.

A script is data (`characters.Script`): its characters, the rounds of the night, and what changes its Outsider count. A
character is a card in `clocktower/engine/roles/`, which fills in only the moments that matter to it (`roles/__init__.py` lists
them). The engine never names a character. To keep the rules coherent as characters are added:

- **Follow the official rule wherever code can.** A stand-in is only for something physical at a real table, fits in one
  sentence, is told to the players, and is the same in every game.
- **Drunkenness, poison and protection are effects with a source and an end** (`Grimoire.add_effect`). They lapse by
  themselves when the source dies, changes or is impaired. Nothing else tracks them.
- **Every death goes through `Game.strike`, `attack` or `kill`,** so every protection applies to every cause.
- **Every bit of Storyteller discretion is a `Choice`** listing all legal values, with its weight in `POLICY`. It never
  looks at which team is winning. Information that is meant to be false is actually false.
- **Who a player thinks they are, the ability they have and the part they play at night are three things**
  (`Player.shown`, `ability`, `acting`). The Drunk, Lunatic, Marionette, Philosopher, Cannibal, Pixie and Amnesiac are all
  just different combinations of them, so any of them works with any other character.
- **The referee answers one narrow question about words.** It never decides who dies.
- Each character gets a rule test on a forced setup, and a few thousand random games check that nothing breaks.

`tests/test_replay.py` holds fingerprints of games on every script: a change that alters them changes the rated game.

## Running experiments that cost money

Every game costs from about $2 (cheap models) to $50+ (the largest models, 12 players, long games). Set
`--budget` or a plan's `budget`; it caps the all-time spend in `games/ledger.jsonl`. Start with one side-swapped
pair, read a transcript, then scale. Use fresh seeds (blocks of 100 per matchup, not overlapping existing batches
in `experiments/`), and decide in advance how many games you will run and how you will allocate extra ones
(`python -m clocktower.first_study.allocate`): never add games because results lean one way.

If you'd like your games in the shared dataset, open a pull request with the plan, each game's `config.json` and
`result.json`, and a link to the logs (or ask in the pull request how to upload them).
