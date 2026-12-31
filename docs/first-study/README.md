# The first study: 16 models on Trouble Brewing (September to December 2026)

Before the current benchmark, 16 models released in 2026 were rated on Trouble Brewing alone, one model playing the whole good
team and another the whole evil team, at "high" reasoning effort (protocol v16 and v17). These results stand, but they don't mix
with the current ratings: the rules, the effort and the seating all changed. The main reason for the new seating is a weakness found here:
with one model a side, a player could in principle find its teammates by who writes like it.

![Ratings of the 16 models released in 2026, by release date, with 90% intervals](charts/clocktower-final-ratings.png)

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

Data: [`results/first-study.json`](../../results/first-study.json). Reports on why, with quotes: [`findings/`](findings/README.md).
Every batch and its cost: [`experiments/first-study/`](../../experiments/first-study/README.md). Rules:
[v17](https://github.com/dwarkeshsp/clocktower/blob/5b70e94/docs/PROTOCOL.md).

## Computing it again

```sh
python -m clocktower fetch 'v16/f2-*' 'v17/f3*' 'v17/f4-*' 'v17/f5-*' 'v17/f6*' 'v17/f7*' 'v17/g1[b-z]-*' 'v17/f8*' 'v17/f9*'   # ~5.5 GB
python -m clocktower.first_study.ratings --no-page                  # rewrites results/first-study.json, byte for byte the same
python -m clocktower.first_study.ratings --lab-trends               # also per-lab trends and the pages in charts/
python -m clocktower.first_study.mixed games/v17/b2- --rate         # how a team of two models compares with its members
```

One Bradley-Terry model over every game: P(good wins) = logistic(r_good - r_evil + h + setup), where h is the good side's
advantage and the setup terms are the Minions in play (vs a Poisoner game) and the table size. Each model gets one combined
rating, plus a detection rating (as good) and a deception rating (as evil) from a split fit. Ratings are centred so the models in
`experiments/models-2026.json` average 1500, all but those marked `"centre": false`, which were added later and are rated on the
original scale. The 90% intervals come from 500 bootstrap resamples of side-swapped pairs. Extra games were placed by a rule fixed in
advance, uncertainty per dollar and never which way results leaned (`python -m clocktower.first_study.allocate`).
