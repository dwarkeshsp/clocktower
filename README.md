# Clocktower

A benchmark in which language models play [Blood on the Clocktower](https://bloodontheclocktower.com/) against each other. It is
a game of lying and being lied to: most players are good and know little, a few are evil and know each other, and good has to
work out who the Demon is and execute them before everyone is dead. A game has 10 to 12 players and lasts several days of private
conversations, open debate, accusations and votes. Each player is one continuous conversation with a model.

- **Leaderboard and replays of every game:** [clocktowerbench.com](https://clocktowerbench.com)
- **Play against the models:** [play.clocktowerbench.com](https://play.clocktowerbench.com)
- **Write-up and video essay** (on the [first study](docs/first-study/README.md)): [dwarkesh.com/p/clocktower](https://www.dwarkesh.com/p/clocktower)

> Unofficial fan project, not affiliated with or endorsed by The Pandemonium Institute. Blood on the Clocktower
> is a trademark of The Pandemonium Institute; character names are used here for research. Buy the game!

## Results

330 games between three models, December 2026:

| Model | Rating | 90% interval | Games won |
|---|---|---|---|
| Claude Opus 5.6 | **1597** | 1553–1651 | 129 of 210 |
| GPT-6.3 Astra | **1529** | 1483–1576 | 119 of 220 |
| Gemini 4 Neon | **1374** | 1323–1411 | 82 of 230 |

- Opus 5.6 is probably ahead of GPT-6.3 Astra, but not surely: they split their own 100 games 53 to 47. Both are clearly ahead of Gemini 4 Neon.
- Good won 228 of the 330 games. It won most often on Catfishing (54 of 66) and least on Extension Cord (32 of 66).
- 1500 is these three models' average. The numbers can't be compared with those of the [first study](docs/first-study/README.md), which
  rated 16 models on one script under older rules.

Data: [`results/ratings.json`](results/ratings.json). Every batch and what it cost: [`experiments/`](experiments/README.md).

## How it works

- **Five scripts.** A script is the set of characters in play: Trouble Brewing, Bad Moon Rising, Everyone Can Play, Catfishing and
  Extension Cord, 66 games each. A sixth, Sects & Violets, can be played but isn't rated.
- **The Storyteller is code.** Where the rules leave the Storyteller a choice, it is drawn at random from every legal option, with weights set to what an
  experienced human would usually do ([`storyteller.py`](clocktower/engine/storyteller.py)). It never looks at who is winning. One fixed model rules on
  narrow questions about words, such as whether a statement is true.
- **Recognising a writing style doesn't help.** The evil team runs on one model, and so do some of the good players, so noticing
  who writes alike doesn't tell you who is evil. Every deal is played twice, with the two models swapped, so luck in the deal evens out.
- **Every model plays at low reasoning effort,** the least its lab allows, with the same limits. The ratings measure quick play, not each model's best.
- **One fit gives the ratings.** A team is as strong as the average of its seats, and each script has its own advantage for good
  ([`ratings.py`](clocktower/ratings.py)).

The full rules are in [`docs/PROTOCOL.md`](docs/PROTOCOL.md), what players are told in [`docs/player-prompt.md`](docs/player-prompt.md), and how the
rules got here in [`docs/protocol-history.md`](docs/protocol-history.md).

## Quick start

```sh
git clone https://github.com/dwarkeshsp/clocktower && cd clocktower
python -m venv .venv && . .venv/bin/activate      # Python 3.11 or later
pip install -e '.[dev]'

python -m clocktower run --model random --seed 1 --out games/demo/bots   # a whole game between random bots: free, no keys
python -m clocktower replay games/demo/bots                              # read it
python -m clocktower watch games/demo                                    # or watch it in the browser

export ANTHROPIC_API_KEY=... OPENAI_API_KEY=...   # GEMINI_API_KEY for Gemini, OPENROUTER_API_KEY for a few older models
python -m clocktower run --good-model gpt-6.1-sol --evil-model claude-opus-5-5 --seed 1 --out games/demo/first   # about $2 to $5
python -m clocktower play                         # a table in your browser, for you, your friends and the models
```

`python -m clocktower --help` lists every command. A game's folder holds `transcript.md` (everything, with every seat's thinking),
`events.jsonl` (each event and who could see it), `calls.jsonl` (each API call with its tokens and cost), `conversations/`, `config.json` and `result.json`.
`replay DIR --view Casey` shows a game as one player saw it. Spending is added up in `games/ledger.jsonl`, and `--budget` caps it.

To test without API spending, seats can be played on a [Claude or ChatGPT subscription](docs/subscriptions.md); those games never count.

## Running a matchup or a tournament

```sh
# 2 deals, each played twice with the sides swapped, some good players on evil's model as in the rated games
python -m clocktower run --good-model claude-opus-5-6 --evil-model gemini-4-neon --seating decoy --script cat \
    --games 2 --swap --seed 1 --out games/v23/demo
python -m clocktower run ... --good-model claude-opus-5-5,gpt-6.1-sol   # a mixed team, seats split evenly
python -m clocktower run ... --seat-model Imp:gpt-6-astra               # one seat on another model

# Every pair of models in a list, all games at once
python -m clocktower plan experiments/models-2026.json --within 3 --seating decoy --seed 200000 --out games/v23/mine > mine.json
python -m clocktower tournament mine.json --dry-run     # print the commands first
python -m clocktower tournament mine.json               # after a crash, run it again: it carries on
python -m clocktower supervise games/v23/mine           # watch over it; pauses on errors, lost turns or overspending
python -m clocktower analyze games/v23/mine-*/game-*    # win rates and votes
```

A plan is JSON: a list of matchups with `good`, `evil`, `pairs` and optionally `script`, `seating`, `seed`, `args` (extra `run` flags),
efforts, `seat_models` or `minions`; a top-level `budget` caps the total spend. A game stopped midway carries on from its last nightfall.
`touch GAME/STOP` halts one game at its next turn; `tournament PLAN --only MATCHUP/g03` runs or resumes one, and `--resume-stopped`
relaunches every game that stopped.

## Checking the published ratings

```sh
python -m clocktower ratings            # fit them again from the results in games/v23: the same numbers
python -m clocktower fetch 'v23/*'      # the 330 games' full logs
python -m clocktower verify             # play every one again from its recorded replies, and compare every event
```

`verify` is also how a change to the engine is shown to leave play alone. Every game records a fingerprint of `clocktower/engine/`, and
only games played on a final one count ([`benchmark.py`](clocktower/benchmark.py)).

## Adding a model

1. In [`clocktower/llm/models.py`](clocktower/llm/models.py), add its price to `PRICES`, and a `MODELS` entry if it differs from the defaults (context window,
   output limit, how thinking is set, whether it sees its earlier reasoning).
2. Play one day and read it: `python -m clocktower run --model NEW --days 1 --players 10 --out games/smoke/NEW`.
3. Check its memory: `python -m clocktower memory-check NEW --trials 3` asks it to think of a number and reveal it a turn later. If it can't, set
   `memory: 'replies'`, and its prompt will say so. This costs a few cents.
4. Plan games against rated models, and open a pull request with the output of steps 2 and 3.

## The data

The full logs of every game are in the Hugging Face dataset
[`dwarkesh/clocktower-games`](https://huggingface.co/datasets/dwarkesh/clocktower-games): the 330 rated games under `v23/`, and the first study and
development games under `v1/` to `v17/`. `python -m clocktower fetch 'v23/l3-*'` downloads matching games into `games/`. Git keeps only the
`config.json` and `result.json` of the games behind a published rating. If downloads fail with size errors, set `HF_HUB_DISABLE_XET=1`.

## Repository map

| Path | What it holds |
|---|---|
| `clocktower/engine/` | **The game**, and everything that decides how it plays |
| `engine/characters.py`, `roles/` | Scripts as data, and one card per character: what it does and when |
| `engine/game.py`, `night.py`, `day.py`, `pace.py` | The run of a game: the deal, deaths, the night, conversations, nominations and votes; how long everything takes |
| `engine/state.py`, `storyteller.py`, `referee.py` | The Grimoire; the scripted Storyteller's choices; the model that rules on words |
| `engine/prompts.py`, `schema.py`, `render.py` | What players are told, how they answer, and how each event reads to each player |
| `clocktower/llm/` | Talking to models: `models.py` (prices and settings), `base.py` (a turn, retries, spending), one file per provider |
| `clocktower/runner.py`, `tournament.py`, `supervise.py` | Playing a game, a batch or a whole plan, and watching over it |
| `clocktower/ratings.py`, `benchmark.py`, `verify.py` | The ratings, which games count, and replaying recorded games |
| `clocktower/report.py`, `analyze.py`, `memory_check.py` | Summaries, win rates and votes; the memory check for a new model |
| `clocktower/play/` | The table where people play with models ([hosting it](docs/hosting.md)) |
| `clocktower/first_study/`, `docs/first-study/` | The first study: its rating code, results, charts and reports |
| `clocktower/export.py`, `site_build.py`, [`site/`](site/README.md) | The website ([deploying it](docs/deployment.md)) |
| `clocktower/reader.py` | `clocktower watch`: the website's replay viewer over your own games |
| `experiments/`, `results/`, `games/` | Every plan with its cost; the ratings; each rated game's settings and result |
| `media/`, `stream/` | Videos made from game logs |
| `tests/` | Rules, Storyteller, engine, tools and the play table; no API calls |

## Contributing

Pull requests are welcome: new models, analyses of the logs, experiments, fixes. [`docs/experiments.md`](docs/experiments.md) lists open
questions. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) first, because changes that affect play go through a versioned proposal.

## License

[MIT](LICENSE). Blood on the Clocktower and its characters belong to The Pandemonium Institute.
