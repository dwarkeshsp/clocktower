# Clocktower

An eval in which language models play [Blood on the Clocktower](https://bloodontheclocktower.com/) (the Trouble
Brewing script) against each other, with a scripted Storyteller. One model plays every good seat and another every
evil seat, so each game pits one model's **detection** (finding the Demon) against another's **deception** (hiding
it) across a whole game of claims, private whispers, bluffs and votes: 10–12 players, several hours of play, one
continuous conversation per seat. A single Bradley–Terry fit turns the results into one rating per model.

The Storyteller is code, not a person or a model: a probability table, set by hand to match what an experienced human
Storyteller would typically do, so every outcome the rules allow can still happen but nobody steers the game. The
rules went through 17 versions, each checked by having models play batches of games and other models read every one.

![Ratings of the 16 models released in 2026, by release date, with 90% intervals](docs/charts/clocktower-final-ratings.png)

Website (leaderboard, every game's replay): [clocktowerbench.com](https://clocktowerbench.com) · Play against the
models in your browser: [play.clocktowerbench.com](https://play.clocktowerbench.com) · Write-up and video essay:
[dwarkesh.com/p/clocktower](https://www.dwarkesh.com/p/clocktower) · Rules of the eval:
[`docs/PROTOCOL.md`](docs/PROTOCOL.md) (v22, being tested; the results below are v16 and v17)

> Unofficial fan project, not affiliated with or endorsed by The Pandemonium Institute. Blood on the Clocktower
> is a trademark of The Pandemonium Institute; character names are used here for research. Buy the game!

## Results

1,052 games between the 16 models released in 2026 (protocol v16/v17; Elo scale; 90% intervals from a bootstrap over
side-swapped pairs). The scale is fixed where the original 11-model study put it: those 11 average 1500, and models
added since (Claude Fable 5.2, 78 games on its release day, 9 Nov; GPT-6.2 Astra, 96 games on its release day,
17 Nov; Gemini 4 Neon, Google's first model here, 90 games, released 18 Nov; GPT-6.3 Astra, 226 games on its
release day, 11 Dec; Claude Opus 5.6, 176 games on its release day, 21 Dec) are rated against it:

| Model | Lab | Released | Rating | 90% interval | Detection (good) | Deception (evil) |
|---|---|---|---|---|---|---|
| GPT-6.3 Astra | OpenAI | Dec 2026 | **2021** | 1977–2094 | 2009 | 2000 |
| GPT-6.2 Astra | OpenAI | Nov 2026 | **1977** | 1926–2055 | 1948 | 1966 |
| Claude Opus 5.6 | Anthropic | Dec 2026 | **1946** | 1890–2020 | 1967 | 1903 |
| GPT-6 Astra | OpenAI | Sep 2026 | **1896** | 1834–1968 | 1876 | 1877 |
| Claude Fable 5.2 | Anthropic | Nov 2026 | **1786** | 1722–1857 | 1813 | 1726 |
| Gemini 4 Neon | Google | Nov 2026 | **1779** | 1727–1849 | 1875 | 1648 |
| GPT-6.1 Sol | OpenAI | Sep 2026 | **1759** | 1715–1816 | 1802 | 1680 |
| Claude Fable 5.1 | Anthropic | Sep 2026 | **1572** | 1516–1635 | 1566 | 1554 |
| GPT-5.6 Sol | OpenAI | Jul 2026 | **1570** | 1524–1615 | 1599 | 1507 |
| Claude Fable 5 | Anthropic | Jun 2026 | **1542** | 1452–1635 | 1445 | 1632 |
| Claude Opus 5.5 | Anthropic | Sep 2026 | **1533** | 1486–1587 | 1525 | 1521 |
| GPT-5.5 | OpenAI | Apr 2026 | **1501** | 1435–1562 | 1436 | 1561 |
| Claude Opus 4.6 | Anthropic | Feb 2026 | **1430** | 1350–1511 | 1496 | 1348 |
| GPT-5.4 | OpenAI | Mar 2026 | **1269** | 1194–1339 | 1317 | 1249 |
| Claude Opus 4.7 | Anthropic | Apr 2026 | **1232** | 1125–1318 | 1275 | 1237 |
| Claude Opus 4.8 | Anthropic | May 2026 | **1196** | 1086–1281 | 1163 | 1334 |

- **GPT-6.3 Astra** (11 Dec) rates first at 2021, about 45 above GPT-6.2 Astra; their intervals overlap, and head
  to head it won 22 of 38 games. It won 120 of 133 games as good and 76 of 133 as evil, including 25 of 40 against
  Claude Opus 5.6, 15 of 20 against GPT-6 Astra, 31 of 42 against GPT-6.1 Sol, 18 of 26 against Gemini 4 Neon and
  13 of 20 against Claude Fable 5.2.
- **GPT-6.2 Astra** (17 Nov) rates second. Its interval overlaps those of Claude Opus 5.6 and GPT-6 Astra: head to
  head it won 23 of 40 games against Opus 5.6 and 9 of 20 against GPT-6 Astra. It won 80 of 96 games as good and 46
  of 96 as evil, including 59 of 70 against GPT-6.1 Sol, Claude Fable 5.2, GPT-5.6 Sol and Claude Opus 5.5, and 14
  of 18 against Gemini 4 Neon.
- **Claude Opus 5.6** (21 Dec) rates third at 1946, the highest of any Claude model: about 160 above Fable 5.2 and
  410 above Opus 5.5. It won 73 of 88 games as good and 34 of 88 as evil. It won 33 of 34 against GPT-5.6 Sol and
  Opus 5.5 and 29 of 40 against GPT-6.1 Sol, but 15 of 40 against GPT-6.3 Astra and 17 of 40 against GPT-6.2 Astra;
  as evil against those two it won 5 of 40.
- **Gemini 4 Neon** (18 Nov) rates 1779, level with Claude Fable 5.2 and GPT-6.1 Sol (the three are within 27
  points). Like GPT-6.1 Sol it is stronger at detection (1875) than deception (1648): it won 49 of 63 games as good
  and 15 of 63 as evil. It split 10–10 with GPT-6.1 Sol, won 4 of 18 against GPT-6.2 Astra, 8 of 26 against
  GPT-6.3 Astra and 4 of 10 against Claude Opus 5.6.
- **Claude Fable 5.2** (9 Nov) is level with Gemini 4 Neon and GPT-6.1 Sol in fifth place and about 210 above
  Fable 5.1. It won 42 of 56 games as good and 20 of 56 as evil, but only 14 of 44 against GPT-6.3 Astra, GPT-6 Astra
  and GPT-6.1 Sol.
- Models released in 2026 gain about **802 Elo a year** (90% CI 731–918): GPT-6 Astra beats Opus 4.6, seven months
  older, about 94% of the time. Detection and deception rise together.
- Evil wins 32% of games. Setup matters: a Spy or Baron game helps good (+45, +91) relative to a Poisoner
  game; a Scarlet Woman game is close to one (+22).
- **Where OpenAI's lead comes from:** both sides. Its ratings rise faster than Anthropic's at detection (by 240 Elo a
  year) and deception (by 251). In the original 11-model study the clearest difference was in detection: both labs'
  towns are level on day 1; from day 2 OpenAI towns
  weigh each new result against everything so far, while Claude towns take reported results at face value, treat
  early results as settled and execute more good players.
- **Smarter tables don't favour either side much:** evil's win rate drifts slightly down as both teams get stronger,
  but the drift is within chance, so the benchmark should not saturate.
- **Mixed teams** (half Opus 5.5, half GPT-5.6 Sol, 132 games) rate a little below their members' average; the gap
  is within chance overall and largest as evil.

### Across five scripts (Dec 30, 2026)
330 newer games rate the three newest leading models over Trouble Brewing, Bad Moon Rising, Everyone Can Play, Catfishing and Extension Cord. They
use the current rules (v23), every model at "low" reasoning effort (the least its lab allows), and mixed seating: evil's model also plays some of the
good seats, so noticing who writes alike gives nobody away. The scale is its own (1500 is these three models' average), not the one above.

| Model | Rating | 90% interval | Games won |
|---|---|---|---|
| Claude Opus 5.6 | **1597** | 1553–1651 | 129 of 210 |
| GPT-6.3 Astra | **1529** | 1483–1576 | 119 of 220 |
| Gemini 4 Neon | **1374** | 1323–1411 | 82 of 230 |

Opus 5.6 is probably ahead of GPT-6.3 Astra, but not surely: they split their own 100 games 53–47. Good won 228 of the 330.
Data: [`docs/plans/h1-ratings.json`](docs/plans/h1-ratings.json); how the games were chosen: [`experiments/README.md`](experiments/README.md).

Data: [`docs/plans/f2-ratings.json`](docs/plans/f2-ratings.json). Reports: [`docs/findings/`](docs/findings/README.md).
Every experiment and its cost: [`experiments/`](experiments/README.md). How the rules got here, version by version:
[`docs/protocol-history.md`](docs/protocol-history.md).

## Quick start (5 minutes)

```sh
git clone https://github.com/dwarkeshsp/clocktower && cd clocktower
python -m venv .venv && . .venv/bin/activate    # Python 3.11+
pip install -e '.[dev]'
python -m unittest discover -s tests            # rules, Storyteller and engine tests; no API calls

# A free game: every seat is a random practice bot (no API key needed)
python -m clocktower run --model random --seed 1 --out games/demo/random
python -m clocktower replay games/demo/random   # read it, with every seat's information

# A real game with cheap models (about $2-5): GPT-6.1 Sol plays good, Claude Opus 5.5 plays evil
export ANTHROPIC_API_KEY=... OPENAI_API_KEY=...
python -m clocktower run --good-model gpt-6.1-sol --evil-model claude-opus-5-5 --seed 1 --out games/demo/first
python -m clocktower watch                       # spectator app at http://127.0.0.1:8800 (follows live games)
python -m clocktower.grimoire                    # themed replays of every script at http://127.0.0.1:8900
```

A game directory holds `transcript.md` (an omniscient replay with every seat's thinking), `events.jsonl` (every
event, with who could see it), `calls.jsonl` (every API call with tokens and cost), `probes.jsonl` (belief probes, only with
`--probes`; in a tournament plan, `"args": ["--probes"]`),
`conversations/` (each seat's full API conversation), `config.json` and `result.json`. `replay DIR --view Casey`
shows the game as one seat saw it (`--thinking` adds its reasoning). Spend is appended to `games/ledger.jsonl`, and
`--budget` (default $1,000) caps it.

Keys: `ANTHROPIC_API_KEY` for Claude models, `OPENAI_API_KEY` for OpenAI models, `OPENROUTER_API_KEY` only for
models no longer served by their lab (Opus 4.1, Sonnet 4). The log dataset is public, so downloads need no token.
`ANTHROPIC_WORKSPACE_ID` is optional (sent as the `anthropic-workspace-id` header if your organisation needs it).

On a subscription instead of API keys, for test games while developing and never for the benchmark (the ratings, the
site and the log dataset leave these games out). Claude: put `cc:` before a Claude model (`--model cc:claude-opus-5-5`,
`--good-model cc:claude-sonnet-5-5`, ...) and its seats are played through the Claude Code command-line program,
`claude -p`, under the login Claude Code has saved on this computer (install Claude Code and log in once; it need not
be open, and the games share the account's limits with its other sessions). A game starts only if that login is a
Claude subscription (checked with `claude auth status` at every start, a resume included), and `ANTHROPIC_*`
variables are not passed on. `--claude-code-api-billing` plays the `cc:` seats on API billing instead (an
`ANTHROPIC_API_KEY`, or a Console login), and then a game starts only if Claude Code reports API billing. The
prompts, the reply schema, effort and the per-turn output limit are the benchmark's, but Claude Code adds context of
its own (about 500 tokens on a seat's first turn, the account's email address among them, and about 35 on each later
turn), so these games are not comparable with the API games behind the ratings; their logs name each model with its
`cc:` prefix, and the ratings leave them out. `cost` in the logs is the calls' price at API list prices: on API billing
roughly the bill, and it counts toward `--budget`; on a subscription an API-equivalent figure that does not count (the
ledger keeps it as `list_price`). `config.json` (`claude_code_billing`) and every call record (`billing`) say which.
This route is for running your own games on your own login. Every call in flight is one `claude` process (about 150 MB). Claude Code
keeps each seat's conversation in its own folder (`~/.claude/projects/`); those files hold the account's email
address, so the game folder gets no copy, and a stopped game resumes from Claude Code's files (same machine, account
and `CLOCKTOWER_CLAUDE_CWD`). Details and limits: [`clocktower/llm_claude_code.py`](clocktower/llm_claude_code.py).

ChatGPT: put `codex:` before an OpenAI model (`--model codex:gpt-6.1-sol`)
and its seats are played through the Codex command-line program, `codex exec`, under its saved login (`codex login`,
signed in with ChatGPT; a game starts on no other login, and `OPENAI_*` variables are not passed on). The prompts, the
reply schema and effort are the benchmark's; games run in a Codex home of their own (`~/.clocktower/codex`, linked to
your login), so your `AGENTS.md`, settings and memories stay out, and a game stops if Codex adds text; Codex adds one unused tool (about 400 tokens on a seat's first turn) and
cannot enforce the per-turn output limit, so a longer turn is only marked (`over_ceiling` in `calls.jsonl`). These games
too are left out of the ratings and of `--budget`. When the plan's allowance runs out the game stops, and the same
command resumes it from its last nightfall. Details and limits: [`clocktower/llm_codex.py`](clocktower/llm_codex.py).

## Running a matchup or a tournament

```sh
# One matchup: 2 seeds, each played twice with the sides swapped (so deal luck cancels), 10-12 players by seed
python -m clocktower run --good-model claude-opus-5-5 --evil-model gpt-6.1-sol --games 2 --swap --seed 1 --out games/v22/demo
python -m clocktower run --good-model claude-opus-5-5,gpt-6.1-sol ...   # a mixed team (seats split evenly)
python -m clocktower run ... --seat-model good:claude-opus-5-5:1       # upgrade one good seat
python -m clocktower run ... --seat-model Imp:gpt-6-astra              # a different model plays the Imp

# A tournament: write a plan from a model list, then run every game at once
python -m clocktower plan experiments/models-2026.json --within 3 --pairs 1 --seed 200000 --out games/v22/mine > experiments/mine.json
# (add --script bmr for another script, --seating decoy to seat some good players on the evil team's model)
python -m clocktower tournament experiments/mine.json --dry-run    # see the commands first
python -m clocktower tournament experiments/mine.json              # resumable: rerun after a crash
python -m clocktower analyze games/v22/mine-*/game-*                # win rates, probe scores, quick ratings
```

A plan is JSON: a list of matchups, each with `good`, `evil`, `pairs` and optionally `seed`, `args` (extra `run`
flags), `good_effort`/`evil_effort`, `seat_models` or `minions`; a top-level `budget` caps all-time spend
(`games/ledger.jsonl`). Every game has its own seed; a side-swapped pair shares one. `tournament` deals each pair's
guaranteed Minion so the batch is balanced across Minions and models.

Controlling a running batch:

- `tournament PLAN` runs one process per matchup. Rerun the same command after a crash: finished games are kept and
  unfinished ones continue from their last dusk (`checkpoint.pkl`).
- `touch <game>/STOP` halts one game at its next turn; `tournament PLAN --only MATCHUP/g03` (or `g03-swap`) reruns or
  resumes one game; `tournament PLAN --resume-stopped` relaunches every game that stopped (a seat failed, the budget
  ran out, or it was halted).
- Health: `python -m clocktower supervise games/v22/mine` or, from Python,
  `clocktower.supervise.scan(['games/v22/mine-'])` then `report`/`alarms` (spend, lost and capped turns, stopped games).
- `python -m clocktower sim --games 200` plays random bots with no API calls (a fast check of the engine).

## How ratings are computed

```sh
python -m clocktower fetch 'v16/f2-*' 'v17/f3*' 'v17/f4-*' 'v17/f5-*' 'v17/f6*' 'v17/f7*' 'v17/g1[b-z]-*' 'v17/f8*' 'v17/f9*'   # the 2026 games' logs (~5.5 GB)
python -m clocktower ratings --no-page      # refit: rewrites docs/plans/f2-ratings.json (reproduces it exactly)
python -m clocktower ratings --lab-trends   # also per-lab trends and the HTML pages
```

One Bradley–Terry model over every game: P(good wins) = logistic(r_good − r_evil + h + setup), where h is the
good side's advantage and the setup terms are the Minions in play (vs a Poisoner game) and the table size. Each
model gets one combined rating, plus a detection rating (as good) and a deception rating (as evil) from a split fit.
Ratings are on the Elo scale, centred so the models in `experiments/models-2026.json` average 1500 (all but those
marked `"centre": false`, which were added after the original study and are rated on its scale); 90% intervals
come from 500 bootstrap resamples of side-swapped pairs (both games of a pair together). Code:
[`clocktower/ratings.py`](clocktower/ratings.py). Where to spend extra games is decided by a rule fixed in advance
(uncertainty per dollar, never which way results lean): `python -m clocktower allocate` ([`clocktower/allocate.py`](clocktower/allocate.py)).

## Adding a model

1. Add its price to `PRICES` in [`clocktower/llm.py`](clocktower/llm.py) (USD per million tokens; cache read/write
   prices if they differ from the defaults).
2. Add a `MODELS` entry if it differs from the default (adaptive thinking with an effort level for Claude; reasoning
   carried across turns for OpenAI): `thinking: 'budget'` for older Claude models, `memory: 'replies'` if it cannot
   see its earlier reasoning, `window` (context size, so long games are trimmed instead of failing), `max_output`,
   and `can_disable_thinking: False` if it rejects `thinking: disabled` (its ceiling retries then run at low effort).
3. Smoke test: `python -m clocktower run --model NEW --days 1 --players 10 --out games/smoke/NEW` and read the
   transcript.
4. Memory check: `python -m clocktower memory-check NEW --trials 3` asks it to think of a number on one turn and
   reveal it on the next, with its reasoning carried back and with it stripped. Revealed when carried and "NO
   ACCESS" when stripped means `memory: 'reasoning'`; "NO ACCESS" both times means `'replies'` (the prompt then
   tells it so). A few cents.
5. Add it to a model list in `experiments/` and plan games against rated models. Open a pull request with the
   `llm.py` change and the smoke-test and memory-check output.

## The data

Every game's full logs (transcripts, events, every API call, probes, conversations) are in the Hugging Face dataset
[`dwarkesh/clocktower-games`](https://huggingface.co/datasets/dwarkesh/clocktower-games) (v1–v17, about 1,100
finished games, plus `media/` for videos). `python -m clocktower fetch v17/b2-*` downloads matching game folders into
`games/`. Git keeps only each game's `config.json` and `result.json`. If downloads fail with size errors, set
`HF_HUB_DISABLE_XET=1`; fetch one batch at a time to avoid rate limits.

## Playing with friends

There are three browser apps, each started by its own command:

| Command | Local URL | Purpose |
|---|---|---|
| `python -m clocktower watch` | <http://127.0.0.1:8800> | Read-only spectator: follows live game logs and lets you inspect past games. You cannot join a seat or make moves. |
| `python -m clocktower.grimoire [DIR ...]` | <http://127.0.0.1:8900> | The Grimoire: themed replays for every script, with whispers, votes, thoughts and beliefs, from anyone's eyes. Follows live games; `--out DIR` writes it as a static site. |
| `python -m clocktower play` | <http://localhost:8765> | Interactive game: create a table, join a seat, receive private role information, whisper, nominate and vote. Choose models in the lobby. |
| `python -m clocktower.export --serve` | <http://localhost:8000> | Leaderboard and replay website: builds a static snapshot from local logs. Its Play link opens the table on port 8765, which you start separately. Re-run to pick up new logs. |

`python -m clocktower play` opens a table on port 8765 for several people on their own devices, plus AI seats
(`random` bots are free). Each person's seat gets exactly what a model's seat gets: the same events, prompts, moves
and word limits. Friends on the same network open the printed address; for others, use a tunnel such as
`cloudflared tunnel --url http://localhost:8765`. The public table at
[play.clocktowerbench.com](https://play.clocktowerbench.com) runs on Fly (`fly.toml`); `render.yaml` is an
alternative. See [`docs/hosting.md`](docs/hosting.md).

## Repository map

| Path | What it holds |
|---|---|
| `clocktower/characters.py` | The scripts as data: characters, ability text, setups by table size, night order |
| `clocktower/roles/` | One card per character: what it does and when (`tb.py`, `bmr.py`, `sv.py`) |
| `clocktower/state.py` | Grimoire: who is who, drunk, poisoned or protected, registration, victory |
| `clocktower/storyteller.py` | `POLICY`, the scripted Storyteller's weights, and the `Choice` it picks from |
| `clocktower/referee.py` | The fixed model that rules on free text (Gossip, Artist, madness), and only on that |
| `clocktower/game.py` | Setup, who knows what, deaths, and the run of the game |
| `clocktower/day.py`, `night.py`, `saving.py` | Its parts: conversations, nominations and votes; the night; saving and resuming |
| `clocktower/pace.py` | How long everything takes, in one table; one typography for all speech |
| `clocktower/prompts.py`, `schema.py` | The player system prompt and the fixed output schema ([full prompt](docs/player-prompt.md)) |
| `clocktower/llm.py` | Claude and OpenAI conversations, per-model settings (`MODELS`), prices, context trimming, ledger |
| `clocktower/llm_claude_code.py` | Claude models (`cc:` names) played through the Claude Code CLI, on a subscription by default |
| `clocktower/llm_codex.py` | OpenAI models (`codex:` names) played through the Codex CLI, on a ChatGPT subscription |
| `clocktower/agents.py`, `probe.py` | Seats (model, random bot); belief probes (out-of-game forks of a seat's conversation) |
| `clocktower/tournament.py`, `supervise.py` | Plans, balanced Minions, the parallel launcher; batch health |
| `clocktower/analyze.py`, `report.py` | Win rates, voting and probe scores; batch reports and replays |
| `clocktower/ratings.py`, `allocate.py`, `mixed.py` | The rating fit and pages; where extra games go; mixed-team analysis |
| `clocktower/memory_check.py` | The reasoning-memory check for a new model |
| `clocktower/store.py` | Downloading logs from the Hugging Face dataset |
| `clocktower/web.py`, `table/` | The multiplayer table for human play |
| `clocktower/watch.py`, `viewer/`, `site.py`, `render.py` | Spectator app (live or as static files) |
| `clocktower/cli.py` | Every command (`python -m clocktower --help`) |
| `tests/` | Unit tests: rules, Storyteller, engine, tools, the table (no API calls) |
| `experiments/` | Every experiment plan, with a table of dates, games and cost |
| `games/` | Each game's `config.json` and `result.json` (logs are in the dataset) |
| `docs/PROTOCOL.md`, `protocol-history.md` | The rules (v22) and why each is what it is |
| `docs/findings/` | Analysis reports, with an index |
| `docs/plans/`, `docs/charts/` | Rating data and pages; charts |
| `docs/experiments.md` | Open questions to explore next |
| `media/` | Pipelines for videos made from game logs |

## Contributing

Pull requests are welcome: new models, new experiments, analyses of the logs, engine fixes. Ideas we didn't get to
(other scripts, learning across games, one smart player, mixed teams across labs, teammate recognition by writing
style, humans vs AIs) are written up in [`docs/experiments.md`](docs/experiments.md). Read
[`CONTRIBUTING.md`](CONTRIBUTING.md) first (the protocol is frozen per batch, so rule changes go through a versioned
proposal).

## License

[MIT](LICENSE). Blood on the Clocktower and its characters belong to The Pandemonium Institute.
