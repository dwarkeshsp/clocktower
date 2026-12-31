# Experiments

One JSON plan per experiment, run with `python -m clocktower tournament experiments/NAME.json`. Every plan whose
games are in the published dataset is kept here, so each result can be traced to the exact matchups, seeds,
Minions and flags that produced it. Each game's `config.json` and `result.json` are in `games/<protocol>/`;
the full logs (transcripts, events, every API call, probes) are in the Hugging Face dataset
[`dwarkesh/clocktower-games`](https://huggingface.co/datasets/dwarkesh/clocktower-games)
(`python -m clocktower fetch v17/f3-*`).

The protocol is frozen per batch (see [`docs/PROTOCOL.md`](../docs/PROTOCOL.md) and
[`docs/protocol-history.md`](../docs/protocol-history.md)): the current code plays v23 only. Plans for earlier
versions record what was run; replaying them exactly needs the code as it was at that version.

## Plans

| Plan | Date (2026) | Games | Protocol | Purpose | Cost (USD) |
|---|---|---|---|---|---|
| [`w1-whispers.json`](w1-whispers.json) | Oct 1 | 50 | v14 | One whisper per private turn: does it tilt balance? 4 vs 6 private beats | — |
| [`c3-whisperlog.json`](c3-whisperlog.json) | Oct 2 | 40 | v15 | A public who-whispered-to-whom log, at 6 and 8 private beats (dropped afterwards) | — |
| [`c3h-loghint.json`](c3h-loghint.json) | Oct 2 | 10 | v15 | c3 plus a prompt hint that the whisper log is evidence | — |
| [`f2-2026.json`](f2-2026.json) | Oct 1 | 110 | v16 | Round robin of the 11 models released in 2026, one side-swapped pair per matchup | 4,369 |
| [`f3-2026-topup.json`](f3-2026-topup.json) | Oct 1–2 | 184 | v17 | Top-up of the 2026 round robin (bounded retries, balanced Minions) | 4,909 |
| [`f3b-2026-topup.json`](f3b-2026-topup.json) | Oct 2 | 78 | v17 | Second top-up, by information per dollar; replaces Opus 4.8's v16 games | 2,268 |
| [`f4-floor.json`](f4-floor.json) | Oct 7 | 16 | v17 | Floor: every model plays every other at least one pair (Opus 4.8's missing opponents) | 986 |
| [`f5-precision.json`](f5-precision.json) | Oct 7 | 18 | v17 | Precision top-up chosen by `allocate` to bring every rating within about ±100 | 649 |
| [`b1-mixed-pilot.json`](b1-mixed-pilot.json) | Oct 7 | 16 | v17 | Pilot: a team split between Opus 5.5 and GPT-5.6 Sol vs pure GPT-6.1 Sol | 118 |
| [`b2-mixed-rating.json`](b2-mixed-rating.json) | Oct 28 | 116 | v17 | Rate the mixed team on the 2026 scale and measure the mixing effect | 1,736 |
| [`f6-fable52-pilot.json`](f6-fable52-pilot.json) | Nov 9 | 12 | v17 | Fable 5.2, the day it came out: one pair against each of six rated models | 408 |
| [`f6b-fable52.json`](f6b-fable52.json) | Nov 9 | 36 | v17 | Fable 5.2: three more pairs per matchup, launched alongside the pilot | 1,061 |
| [`f6c-fable52.json`](f6c-fable52.json) | Nov 9 | 30 | v17 | Fable 5.2: two more pairs per matchup, and one pair each against Opus 4.6, Opus 4.7 and GPT-5.4 | 838 |
| [`f7-astra62.json`](f7-astra62.json) | Nov 17 | 44 | v17 | GPT-6.2 Astra, the day it came out: five pairs each against GPT-6.1 Sol, GPT-6 Astra, GPT-5.6 Sol and Opus 5.5, one each against Fable 5.2 and Fable 5.1 | 614 |
| [`f7b-astra62.json`](f7b-astra62.json) | Nov 17 | 48 | v17 | GPT-6.2 Astra: by information per dollar after a refit on the first 30 games (at most 10 pairs per opponent) | 723 |
| [`f7c-astra62.json`](f7c-astra62.json) | Nov 17 | 4 | v17 | GPT-6.2 Astra: the rest of its $1,500, two more pairs against Fable 5.2 | 109 |
| [`g1-neon-pilot.json`](g1-neon-pilot.json) | Nov 27 | 2 | v17 | Gemini 4 Neon pilot: one pair against GPT-6.1 Sol, to check the Gemini adapter and measure cost per game (not rated: played before the memory check, with the wrong memory prompt) | 32 |
| [`g1b-neon.json`](g1b-neon.json) | Dec 10 | 24 | v17 | Gemini 4 Neon, stage 1: four pairs each against GPT-6.1 Sol, Opus 5.5 and GPT-6.2 Astra; the rest allocated after a refit | 417 |
| [`g1c-neon.json`](g1c-neon.json) | Dec 10 | 48 | v17 | Gemini 4 Neon, stage 2: by information per dollar after a refit on g1b (at most 10 pairs per opponent), until ±60 | 818 |
| [`g1d-neon.json`](g1d-neon.json) | Dec 10 | 18 | v17 | Gemini 4 Neon, stage 3: the same rule after a refit on g1b+g1c left it at ±66 | 383 |
| [`f8-astra63.json`](f8-astra63.json) | Dec 11 | 38 | v17 | GPT-6.3 Astra, the day it came out: five pairs each against GPT-6.2 Astra, GPT-6 Astra and GPT-6.1 Sol, two each against Fable 5.2 and Gemini 4 Neon; the rest allocated after a refit | 706 |
| [`f8b-astra63.json`](f8b-astra63.json) | Dec 11 | 62 | v17 | GPT-6.3 Astra, stage 2, launched before f8 finished (no refit): every f8 opponent brought to ten pairs, 100 games in all | 1,103 |
| [`f8c-astra63.json`](f8c-astra63.json) | Dec 11 | 126 | v17 | GPT-6.3 Astra, stage 3: by information per dollar after a refit on the first 90 games (at most 20 pairs per opponent), until ±65 | 1,302 |
| [`f9-opus56.json`](f9-opus56.json) | Dec 21 | 62 | v17 | Opus 5.6, the day it came out: 8 pairs against GPT-6.1 Sol, 6 each against GPT-5.6 Sol and Opus 5.5, 5 against Gemini 4 Neon, 4 against GPT-6.2 Astra, 2 against Fable 5.2; the rest allocated after a refit | 884 |
| [`f9b-opus56.json`](f9b-opus56.json) | Dec 21 | 114 | v17 | Opus 5.6, stage 2: allocated after the f9 refit to a 90% half-width of about 65; 20 pairs against GPT-6.3 Astra, 16 against GPT-6.2 Astra, 12 against GPT-6.1 Sol, 4 against GPT-6 Astra, 3 against GPT-5.6 Sol, 2 against Opus 5.5 | 1,394 |
| [`d1-decoy-pilot.json`](d1-decoy-pilot.json) | Dec 27 | 36 | v17, bmr-1, sv-2 | Decoy seating (some good players on the evil team's model) on three scripts: GPT-6.1 Sol against Opus 5.6 and against Gemini 4 Neon. Test games, not rated. After 34 games, good players who were not on the evil team's model gave its good players a 27% chance of being evil and the rest 22% (difference per game 4.8 points, standard error 1.9), while almost never mentioning writing style | about 550 |
| [`h1-scripts.json`](h1-scripts.json) | Dec 29 | 30 | v23 | First round of the ratings over five scripts: Opus 5.6, GPT-6.3 Astra and Gemini 4 Neon, one side-swapped pair per matchup and script, decoy seating, at high effort. All 30 were read before v23 was made final. Not rated: the ratings are at low effort | 250, plus 241 in Google credits |
| [`h2-scripts.json`](h2-scripts.json) | Dec 29 | 300 | v23 | The rest of those ratings: 9 pairs per script for Opus 5.6 against GPT-6.3 Astra, 10 for Opus 5.6 against Gemini 4 Neon and 11 for GPT-6.3 Astra against Gemini 4 Neon, fixed before any were played. Paused with 48 finished when the ratings moved to low effort; not rated | 551, plus 474 in Google credits |
| [`l1-scripts.json`](l1-scripts.json) | Dec 30 | 30 | v23 | The ratings over five scripts again, at low effort: one side-swapped pair per matchup and script, all read before the rest were played: no bugs, and reasoning late in the game held up | 142, plus 92 in Google credits |
| [`l2-scripts.json`](l2-scripts.json) | Dec 30 | 300 | v23 | The rest of the low-effort ratings: 9 pairs per script for Opus 5.6 against GPT-6.3 Astra, 10 for Opus 5.6 against Gemini 4 Neon and 11 for GPT-6.3 Astra against Gemini 4 Neon, fixed before any were played. Its Extension Cord games, and those of l1, were replaced by l3 | 1,426, plus 978 in Google credits |
| [`l3-ext.json`](l3-ext.json) | Dec 30 | 66 | v23 | Extension Cord again, in full, after a rule was put right: the No Dashii no longer poisons a Soldier or whoever a Monk protects | 281, plus 179 in Google credits |

Costs are summed from each game's `calls.jsonl` (resumed games replay from their last dusk, so these slightly
undercount). The 2026 ratings use f2 (minus Opus 4.8's 20 v16 games), f3, f3b, f4, f5 (386 games, the original
11-model study), f6 (78 games, Claude Fable 5.2), f7 (96 games, GPT-6.2 Astra), g1b-g1d (90 games, Gemini 4
Neon; not the g1 pilot), f8 (226 games, GPT-6.3 Astra) and f9 (176 games, Claude Opus 5.6): 1,052 games. The f6 batches
were interrupted (the machine was suspended once and every game replayed from its last dusk; the last three games
were cut off by a time limit and resumed), so the amount billed for them was about $2,580.

Model lists, used by `plan`, `ratings` and `allocate`:

- [`models-2026.json`](models-2026.json): the models released in 2026, with lab and release date. The rating
  scale is centred so the 11 of the original study average 1500; a model added later (Claude Fable 5.2, Nov 9;
  GPT-6.2 Astra, Nov 17; Gemini 4 Neon, Nov 18; GPT-6.3 Astra, Dec 11; Claude Opus 5.6, Dec 21) is
  marked `"centre": false`, so the scale stays where that study put it and later models show how far play has risen.
- [`timeline-models.json`](timeline-models.json): 21 models from GPT-4o (May 2024) on, for a timeline experiment
  that has not been run (see [`docs/experiments.md`](../docs/experiments.md)).

## Earlier batches (no plan file)

These ran with `python -m clocktower run` during protocol development. Their configs and results are in
`games/`, their logs in the dataset; [`docs/protocol-history.md`](../docs/protocol-history.md) describes each.

| Batch | Protocol | Games | What it was |
|---|---|---|---|
| `v1/batch-*`, `v1/full-*` | v1 | 14 | Development; LLM Storyteller |
| `v2/opus-20`, `v2/astra-20` | v2 | 40 | Baseline (good won 40 of 40) |
| `v3/phased-10` | v3 | 10 | Private time, then town square; scripted Storyteller |
| `v5/x1-*` | v5 | 65 | Seven model pairings; first belief probes |
| `v6/g1-*` | v6 | 100 | 5×5 grid of model pairings |
| `v7/c1-*` | v7 | 40 | Calibration at 9 and 12 players |
| `v8/t1-*`, `v8/t2-*` | v8 | partial | Timeline attempts, aborted (not usable for ratings) |
| `v9/e1-*` | v9 | 60 | Old and new models plus an effort sweep |
| `v12/c2-*` | v12 | 12 | Calibration of the v12 Storyteller rules |
| `v13/f1-*` | v13 | partial | First timeline launch, stopped for the v14 redesign |
