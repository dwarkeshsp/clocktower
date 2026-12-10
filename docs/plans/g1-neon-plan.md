# Gemini 4 Neon: rating plan (done: 1753 ±56 on 90 games)

Status, Nov 27: the pilot has run (one pair vs GPT-6.1 Sol, 1-1). The adapter works against the live API with no
changes: schema honoured, thought parts and `thoughtSignature`s carried across turns, no errors. Model id
`gemini-4-neon`. Neon does not accept `thinkingLevel: minimal`, so the ceiling retry stays at `low`.

Status, Dec 10: stage 1 (`g1b`, 24 games) is done and refit: **Neon 1692, 90% interval [1593, 1794] (±100)**.
Stage 2 (`g1c`, 48 games chosen by `allocate`) was launched the same day.

Status, Dec 10 (later): stage 2 is done: **Neon 1746, 90% interval [1690, 1821] (±66) on 72 games** (detection 1847,
deception 1655). That is wider than the ±60 target (the allocator's Fisher estimate was ±59; Neon's rating rose
toward Astra, where each game tells less), so the same rule was rerun: stage 3 (`g1d`, 18 games, about $307).

**Final, Dec 10: Gemini 4 Neon 1753, 90% interval [1709, 1822] (±56) on 90 rated games** (detection 1833
[1738, 1962], deception 1671 [1580, 1790]). Level with GPT-6.1 Sol (1753) and Fable 5.2 (1756), below GPT-6 Astra
(1928) and GPT-6.2 Astra (1968). Stage 3: 3-7 vs GPT-6.2 Astra, 1-1 each vs GPT-6 Astra, GPT-6.1 Sol and Opus 5.5,
2-0 vs GPT-5.6 Sol; cost $383 (Gemini $248, OpenAI $126, Anthropic $8).

Total spend on this container's ledger, everything included (pilot, memory checks, the two short aborted launches):
**$1,743**, of which about $1,170 Gemini, $450 OpenAI and $125 Anthropic. The rated games alone: Gemini $1,056,
OpenAI $441, Anthropic $120.

## Stage 2 results (Dec 10)

| Opponent | Neon's record |
|---|---|
| GPT-5.6 Sol | 13-5 |
| GPT-6.1 Sol | 5-5 |
| Opus 5.5 | 8-2 |
| GPT-5.5 | 6-2 |
| Fable 5.1 | 1-1 |

Neon won all 24 games as good and 9 of 24 as evil. Cost $818: Gemini $496, OpenAI $240 (GPT-5.5 $126, GPT-5.6 Sol
$93, GPT-6.1 Sol $21), Anthropic $81 (Opus 5.5 $47, Fable 5.1 $34). No errors, no stopped games.

## Stage 1 results (Dec 10)

| Opponent (rating) | Neon's record | Neon good | Neon evil |
|---|---|---|---|
| GPT-6.2 Astra (1955) | 1-7 | 1-3 | 0-4 |
| GPT-6.1 Sol (1742) | 4-4 | 3-1 | 1-3 |
| Opus 5.5 (1536) | 6-2 | 4-0 | 2-2 |

Cost $417: Gemini $312 (about $13 a game), OpenAI $75 (Astra $56, Sol $19), Anthropic $31. Games took 0.3-1.9 h.
No errors and no passes from errors; 74 turns hit the 8,000-token ceiling and were retried at low. The run stopped
once on Google's monthly spending cap (HTTP 429), and the stopped games were resumed from their checkpoints after
the cap was raised. The opponents' intervals barely move with 8 extra games each (GPT-6.1 Sol ±58 to ±56, Opus 5.5
±56 to ±55, GPT-6.2 Astra ±72 to ±75, within bootstrap noise).

## Standardization (Nov 28)

Neon is driven by the same rules as every other model (docs/PROTOCOL.md): its lab's "high" effort (Neon's ladder is
low/medium/high/xhigh/max, like Anthropic's and OpenAI's), an 8,000-token ceiling per turn with thinking included,
one retry with the least thinking it allows (low; it rejects `minimal`), the same typography normalization. The
memory check (`python -m clocktower memory-check gemini-4-neon`) found it **replies only**: it cannot read its
earlier thoughts even when they are sent back, so it is registered as memory 'replies' and told so in its system
prompt, like o3 and GPT-5.1 to 5.4. The two pilot games were played before this, with the "your thinking carries
over" line, so they measure cost and time but are **not rated**. Stage 1 was launched once for about a minute
(~$7) before this check, stopped, and discarded; it is relaunched from the same seeds.

## Pilot: what a Neon game costs

| Game | Neon plays | Result | Neon | GPT-6.1 Sol | Total | Time |
|---|---|---|---|---|---|---|
| game-01 | good (8 seats) | good, day 4 | $19.64 | $0.99 | $20.64 | 62 min |
| game-01-swap | evil (3 seats) | evil, day 5 | $7.94 | $3.44 | $11.38 | 60 min |
| **Pair** | | | **$27.58** | **$4.43** | **$32.02** | **~1 h (parallel)** |

- Caching works: 87-92% of Neon's input was read from Gemini's implicit cache, so explicit caching isn't needed.
- Passes: 3 of 586 Neon turns hit the 8,000-token ceiling, and all 3 recovered on the low-effort retry. **No turn
  passed** (Carbon passed 2.4% of its turns in Google's games).
- Time: about an hour a game, like the other frontier models, not the 3-7 hours of Google's Carbon games.

## Target

Match the other ratings rather than beat them. On the current fit, 90% intervals are ±50 to ±110, with the recent
additions at ±70 (Fable 5.2, 88 games) and ±72 (GPT-6.2 Astra, 96 games). **Target: ±60 (90%)** (set Dec 10, raised
from ±70 after the go-ahead; ±50 would need about twice the games).

## Stages

| Stage | Plan | Games | What |
|---|---|---|---|
| 0 | `g1-neon-pilot.json` | 2 | One side-swapped pair vs GPT-6.1 Sol: adapter end to end, real cost and time per game |
| 1 | `g1b-neon.json` | 24 | Four pairs each vs GPT-6.1 Sol (1745), Opus 5.5 (1540), GPT-6.2 Astra (1945) |
| — | refit | | `python -m clocktower ratings`, then `allocate --only gemini-4-neon --floor 0 --target 60 --cap 10` |
| 2 | `g1c-neon.json` (from `allocate`) | 48 | By information per dollar, at most 10 pairs per opponent, until ±60 (estimated ±59, $865): 9 pairs vs GPT-5.6 Sol, 5 vs GPT-6.1 Sol, 5 vs Opus 5.5, 4 vs GPT-5.5, 1 vs Fable 5.1; Neon plays evil first in each pair |
| 3 | `g1d-neon.json` (from `allocate`) | 18 | Top-up after Neon came in at ±66: 5 pairs vs GPT-6.2 Astra, 1 each vs GPT-6 Astra, GPT-6.1 Sol, GPT-5.6 Sol, Opus 5.5 |

Stop after stage 0 to check the cost, time and pass rate (see Risks) before launching stage 1.

## Cost (estimated from the pilot, before stage 1; see stage 1 results for actuals)

Neon is about $14 a game (average of the two sides). The opponents' seats are estimated from whole-game totals in
f6/f7: about $2 a game for GPT-6.1 Sol (as measured), about $5 for Opus 5.5 or GPT-6.2 Astra. Stage 2's split
across opponents is set by `allocate`, so its OpenAI/Anthropic share is assumed to be similar to stage 1's.

| | Games | Gemini | OpenAI | Anthropic |
|---|---|---|---|---|
| Pilot (done) | 2 | $28 | $4 | — |
| Stage 1 | 24 | ~$330 | ~$60 | ~$40 |
| Stage 2 | ~70 | ~$970 | ~$170 | ~$110 |
| **Total for ±70** | **~96** | **~$1,350** | **~$230** | **~$150** |

With room for longer games (the pilot's two games ran 4-5 days; some games go to 8+), budget **up to ~$2,000
Gemini, ~$350 OpenAI, ~$250 Anthropic**. For ±50 instead (~190 games), roughly double all of it: ~$2,700 Gemini
(up to ~$4,000), still under the $7,500 cap.

## Risks to check in the pilot

1. **Passes on the ceiling.** (Pilot: 0 passes.) Carbon's low-effort retry often still spent all 8,000 tokens thinking: 2.4% of its
   turns (6.3% in one game) passed with no action. The adapter does the same (high, then low, then pass). If Neon
   passes on more than ~1% of turns, consider a lower retry level (if Neon accepts `minimal`) before stage 1, since
   passes cost Neon Elo for an API reason.
2. **Schema.** If Neon rejects `responseJsonSchema`, the adapter falls back to stating the schema in the prompt.
   Check which path the pilot took.
3. **Pricing.** Check the $3/$15 list price and the cached rate against Google's pricing page and against the
   AI Studio bill after the pilot.
