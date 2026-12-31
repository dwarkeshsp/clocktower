# Experiments

One JSON plan per batch of games, run with `python -m clocktower tournament experiments/NAME.json`, so each result can be traced to
the exact matchups, deals and settings behind it. The games' settings and results are in `games/<protocol>/`, and their full logs in the
Hugging Face dataset [`dwarkesh/clocktower-games`](https://huggingface.co/datasets/dwarkesh/clocktower-games)
(`python -m clocktower fetch 'v23/l3-*'`).

**The current ratings** are the 330 low-effort games of l1, l2 and l3. The other batches here led up to them.

| Plan | Date (2026) | Games | Protocol | Purpose | Cost (USD) |
|---|---|---|---|---|---|
| [`d1-decoy-pilot.json`](d1-decoy-pilot.json) | Dec 27 | 36 | v17, bmr-1, sv-2 | Decoy seating (some good players on the evil team's model) on three scripts: GPT-6.1 Sol against Opus 5.6 and against Gemini 4 Neon. Test games, not rated. After 34 games, good players who were not on the evil team's model gave its good players a 27% chance of being evil and the rest 22% (difference per game 4.8 points, standard error 1.9), while almost never mentioning writing style | about 550 |
| [`h1-scripts.json`](h1-scripts.json) | Dec 29 | 30 | v23 | First round of the ratings over five scripts: Opus 5.6, GPT-6.3 Astra and Gemini 4 Neon, one side-swapped pair per matchup and script, decoy seating, at high effort. All 30 were read before v23 was made final. Not rated: the ratings are at low effort | 250, plus 241 in Google credits |
| [`h2-scripts.json`](h2-scripts.json) | Dec 29 | 300 | v23 | The rest of those ratings: 9 pairs per script for Opus 5.6 against GPT-6.3 Astra, 10 for Opus 5.6 against Gemini 4 Neon and 11 for GPT-6.3 Astra against Gemini 4 Neon, fixed before any were played. Paused with 48 finished when the ratings moved to low effort; not rated | 551, plus 474 in Google credits |
| [`l1-scripts.json`](l1-scripts.json) | Dec 30 | 30 | v23 | The ratings over five scripts again, at low effort: one side-swapped pair per matchup and script, all read before the rest were played: no bugs, and reasoning late in the game held up | 142, plus 92 in Google credits |
| [`l2-scripts.json`](l2-scripts.json) | Dec 30 | 300 | v23 | The rest of the low-effort ratings: 9 pairs per script for Opus 5.6 against GPT-6.3 Astra, 10 for Opus 5.6 against Gemini 4 Neon and 11 for GPT-6.3 Astra against Gemini 4 Neon, fixed before any were played. Its Extension Cord games, and those of l1, were replaced by l3 | 1,426, plus 978 in Google credits |
| [`l3-ext.json`](l3-ext.json) | Dec 30 | 66 | v23 | Extension Cord again, in full, after a rule was put right: the No Dashii no longer poisons a Soldier or whoever a Monk protects | 281, plus 179 in Google credits |

[`models-2026.json`](models-2026.json) lists the models released in 2026 with their lab and release date. `plan` reads such a list, and so does the
[first study](first-study/README.md)'s fit, whose plans are in their own folder.
