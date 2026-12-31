# Game logs by protocol version

Each game directory holds `events.jsonl` (every event, with who could see it), `transcript.md`
(omniscient replay with summarized thinking), `conversations/` (each seat's full API conversation),
`calls.jsonl` (per-call usage and cost), `config.json` (settings, including `protocol`),
`result.json` and, from v5 on, `probes.jsonl` (belief probes; see below). The current version is `PROTOCOL` in `clocktower/runner.py`; bump it (and add a section
here) whenever a change affects how games play.

## v1 — development (Sept 25–26, 2026)
Beats where a turn could both speak publicly and whisper; everyone saw who whispered whom (not the
words). LLM Storyteller (Opus 5.5). `batch-001` let the Storyteller choose setups (it chose the same
information-heavy one every game); from `batch-002` setups are uniformly random. Good won 11 of 12.

## v2 — baseline 40 (Sept 26–27)
v1 plus even-handed strategy tips in the player prompt. `opus-20` (Opus 5.5) and `astra-20`
(GPT-6 Astra), same seeds. Good won 40 of 40. Diagnosis: public whisper metadata let good find the
evil pair; everyone claimed truthfully on day 1; the LLM Storyteller undid evil's misinformation
and mode-collapsed (Drunk as Empath 25 of 34 times); the engine announced voided Butler votes.

## v3 — private time, then town square; scripted Storyteller (Sept 27)
Each day: 3 private beats (whispers only, invisible to others, up to 2 per turn), then 3
town-square beats (public only), then nominations. Scripted Storyteller policy (consistent false
picture for impaired players). Butler leak fixed. `phased-10`: good 6, evil 4.

## v4
v3 plus: up to 3 whispers per turn; players named in the town square answer first in the next
beat; batches rotate the Minion; the scripted Storyteller no longer excludes any legal option (the
Saint or Drunk can be the red herring, the Drunk's apparent role can be a bluff, a Mayor kill can
bounce to anyone); a drunk Fortune Teller's false picture has two "evil" players.

## v5
v4 plus a fixed day: 3 private beats, 3 town-square beats, then nominations, every day. No
early end (v4 ended the town square when most living players called for nominations or a beat
was silent, which cut 20 of 34 v3 days short); `call_nominations` is gone, and day 1 no longer
has its own private-beat setting. Nominations gain a comment turn for everyone between the defense
and the vote; remarks during the call for nominations are gone (only accusations are heard). The
Slayer can shoot on any public turn, not just the town square. The scripted Storyteller rules
nothing legal out: 10% of each decision is uniform over all legal values, and the style is
weights only (20% of Drunks get true information all game; the Spy can register as an in-play
character; the Recluse can register as the Imp; a misinformed Washerwoman sometimes shows only
good players; a misinformed Librarian is sometimes told zero Outsiders). The LLM Storyteller
option is removed.

Telemetry (does not change play, so no version bump): from Sept 27, v5 games also record belief
probes. At dawn of day 1 and just before each day's nominations, every seat answers an
out-of-game question on a fork of its conversation (same model, effort, thinking and schema, so it
reads from cache); the question and answer never enter the seat's conversation, and its pending
events stay pending. Good seats give P(evil), P(Demon) and a character guess for every other
player; evil seats predict what the good players believe; everyone states their claim and a
one-line plan. `tests/` checks that probes leave every seat's turns identical. Scores:
`python -m clocktower analyze`.

Batch x1 (Sept 27): seven model pairings on seeds 6000–6009 (Opus 5.5, Sonnet 5, GPT-6 Astra;
see `python -m clocktower analyze games/v5/x1-*/game-*`). Astra vs Astra was stopped after 5 games
(its first run was throttled by an 8-thread limit on OpenAI requests and discarded).

## v6 (Sept 27)
Changes from v5, after reading 61 v5 games (seven model pairings) and auditing the rules and the
Storyteller against 2,750 simulated games:
- Night order: the Poisoner, Monk and Imp choose first; the Fortune Teller and Butler are woken
  after the kill, so a player killed that night is never asked to choose (v5 asked everyone at
  once, and a Fortune Teller killed that night "chose" and heard nothing, which read as a lie).
- Starpass: a Monk-protected Imp cannot starpass; poison ends when the Poisoner becomes the Imp.
- Interface: whispers to more than two players (or beyond three a turn) tell the sender what was
  dropped; a blocked Butler's vote remark is not shown; a vote with neither yes nor no is asked
  again; speech caps rise (turn 150 words, defense 200) and a cut line ends "[cut off]"; the
  nomination notice says the pick among simultaneous nominations was random.
- Player prompt: the night order, and that nothing is revealed when a player dies.
- Storyteller: misinformation is false (when the style misleads an impaired player, a value a
  working ability could show is moved to the nearest plausible one it could not; in v5 about half
  of drunk/poisoned Chef, Empath, Fortune Teller and Undertaker results were true). A misinformed
  Undertaker is never shown "Imp", and impaired players are never shown their own character.
  The uniform floor drops from 10% to 3% (still over every legal value). The Drunk's apparent
  character is among the Demon bluffs 5% of the time (v5: 32% of Drunk games), the Drunk 5%. An
  Investigator's second player is good 90% of the time; a Mayor bounce lands on the Minion 5%;
  the red herring is a Townsfolk other than the Fortune Teller 85%. A Spy registering to a
  Washerwoman or Librarian as a good character uses the bluff / in-play / other weights.
- Budget: the per-turn output ceiling is 8K tokens (v5: 16K), identical for every model. It cuts
  runaway thinking loops (0.2% of Sonnet 5 turns went past 8K) and no Opus or Astra turn.
- Runs: no request cap (every game and seat at once); every game in an experiment has its own
  seed; teams can have their own effort (`--good-effort`, `--evil-effort`). OpenAI reasoning
  summaries use `concise`, the only setting that reliably returns text (logging only).

Grid g1 (Sept 27–28): Opus 5.5 high, Opus 5.5 low, Sonnet 5, GPT-6 Astra, GPT-6 Sol; all 20
good-vs-evil pairings, 5 games each, seeds 20000–20099. The Anthropic account ran out of credit
twice mid-run: the first time, seats silently passed and 84 games were discarded and rerun; after
that a failed seat stopped its game (then waited for credit) and stopped games were rerun.

## v7 (Sept 28)
Changes from v6, after 8 readers went through the 100 g1 games and a second rules/Storyteller audit
(6,000 simulated games):
- Private time: up to 2 whispers per turn (v6: 3). With 3, every claim reached nearly every seat on
  day 1, which made role-count solving easy and good won 69% (Astra 20/20 and Sol 18/20 as good).
- No uniform floor (v6: 3% of every decision uniform over all legal values). The style is itself
  random and can produce every answer a working ability could give in some legal game (a test
  checks this per information role); the floor only added impossible answers (a drunk Chef told
  "4 pairs"), which gave impaired players away.
- Misinformation comes from one coherent false world: a framed good player is the Demon, one other
  player the Minion, the real Demon looks good, and the Recluse registers as usual. Results are
  what a working ability would show there (so they look like real results, and some are true
  where the false world agrees with the real one). v6 moved every misinformed value off the
  truth, which made it near-inverted: a misinformed Fortune Teller's answers were the opposite of
  the truth, and a known Drunk's numbers could be read backwards. A misinformed Undertaker is shown
  "Imp" only when a Scarlet Woman could have taken over (5+ alive at the execution).
- A misinformed Librarian is never told "zero Outsiders"; a misinformed Investigator is shown the
  Baron only in a Baron game; a Spy registering as a good character is never shown as the
  recipient's own character.
- Registration is weighted a little more toward evil: the Spy registers evil 10% (v6: 25%), the
  Recluse 50% (40%), information roles are shown a misregistering Spy/Recluse 50% of the time (30%),
  and an evil player shown as a good character is a Demon bluff 70% (50%), in play 10% (20%).
- Butler: may vote yes only if their master has already voted yes; otherwise the vote is a no and
  only the Butler is told why. (v6 accepted a yes before the master voted and then dropped it,
  so the public roll and the total disagreed, which confirmed Butlers.)
- The Spy sees the Grimoire but not the verbatim information given that night. A red herring is
  set whenever anyone believes they are the Fortune Teller (the Drunk too). Vote remarks may be
  60 words. Turn prompts no longer say "group w of N" (players used it as a timestamp).
- Per-turn output ceiling 4K tokens, thinking included (v6: 8K). No frontier model's turn went past
  4K in v6/v7 games; older models (GPT-5.1, 5.4) think longer per turn, so a lower cap would cut them.
- Models that don't see their own earlier reasoning (see the memory check below) are told so in one
  prompt line instead of being told their thinking carries over; the prompt is otherwise identical.
- Table size: `--players 5-15` deals the official Trouble Brewing setup for that count (e.g. 12
  players: 7 Townsfolk, 2 Outsiders, 2 Minions, the Imp). Minions learn each other as well as the
  Demon; the Imp learns all its Minions; a starpass goes to a Scarlet Woman who can take over, else
  the Storyteller picks a living Minion. The default is still nine. The day cap is 15.
- Runs: `--swap` plays every seed a second time with the models' sides swapped; `analyze` reports
  Saint-execution wins per pairing.

### Model memory check (Sept 28)
Does a model see its own earlier reasoning on the next turn? Turn 1: "think of a secret number and
animal, reply only ok"; turn 2: "reveal them, or say NO ACCESS". Each model ran 3 trials with its
reasoning carried back (as the engine does) and 3 with it stripped (control).
- Sees its earlier reasoning: GPT-5.5, GPT-5.6 Sol, GPT-6 Astra, GPT-6 Sol, Claude Opus 4.5 (and,
  per Anthropic's docs, every later Claude; Opus 5.5's reveal turn is blocked by its
  reasoning-extraction classifier).
- Replies only (NO ACCESS even when carried): o3, GPT-5.1, GPT-5.2, GPT-5.4, Claude Sonnet 4.5.
- Not testable: GPT-5 (requires a verified OpenAI organization).
- Nov 28: Gemini 4 Neon is replies only: NO ACCESS 3/3 carried and 3/3 stripped. Its thought parts and
  thoughtSignatures are still sent back, as Google's API asks, but the model cannot read them. Its effort ladder
  (low, medium, high, xhigh, max) matches the other labs', so it plays at high like everyone else; it rejects
  `minimal`, so its ceiling retry runs at low. The two g1 pilot games ran before this check, with the
  "reasoning" prompt line, and are left out of the ratings.
- Dec 11: GPT-6.3 Astra sees its earlier reasoning: carried 5/9 revealed its secret (4 NO ACCESS), stripped 0/9. It is
  registered as memory 'reasoning', like the other GPT-6 models. Effort ladder low to max; it plays at high.
- Dec 21: Opus 5.6's reveal turn is refused as reasoning extraction, like Opus 5.5's. In a live conversation its
  cached input grows by the whole of its last reply, thinking included, so it is registered as memory 'reasoning'
  with Opus 5.5's settings. Two API differences: it rejects requests that edit earlier turns (the engine only appends),
  and Anthropic adds a short note on the model's writing speed to its system prompt, which can't be turned off.
The engine records each team's memory mode in config.json (`good_memory`, `evil_memory`).

Calibration c1 (Sept 28): Opus 5.5 vs Opus 5.5 and GPT-6 Sol vs Sol, at 9 and 12 players, 10 games
each (seeds 30000–30309). Evil won 2, 3, 2, 2 of 10. Four readers found good's edge is mostly skill
and the claim meta (near-universal day-1 claims make role counts solvable), plus three engine
issues, fixed in v8. Twelve players add real two-Minion play (busing, starpasses, Scarlet Woman
catches, joint framing); Opus games ran a day longer at 12, Sol games did not.

## v8 (Sept 28)
v7 plus three fixes from the c1 calibration:
- The false world behind misinformation has as many Minions as the real game (v7 always had one,
  which biased false Chef/Empath numbers low at 12 players).
- Misinformation about a good player follows the false world: a misinformed Undertaker or
  Ravenkeeper sees an unframed good player as their real character (the Recluse registering as
  usual), and no good player is ever shown as one of the Demon's bluffs (none can be one in any
  world). v7 showed them a random other character, which exposed the Drunk and collided with evil's
  bluff claims.
- Butler: when the Butler's turn comes before their master's, the master is asked first (their vote
  is still shown at their own seat), so the Butler sees whether their master's hand is up and may
  vote with them. v7's strict rule locked Butlers out whenever the master sat later (13 of 21 and
  17 of 35 Butler votes in two batches).
- The per-turn ceiling is 4K and replies-only models are told so (see v7 notes).

Timeline t1 (Sept 28, aborted after ~30 minutes, $1,107): 14 models, 21 matchups, 12 players. Stopped
because (1) the OpenAI organization hit its configured spend limit, which stopped 133 games, and
(2) the 4K per-turn ceiling cut real turns far more than in the smoke tests: GPT-5.1 33% of game
calls truncated (135 turns lost), o3 6%, Opus 4.8 4%, GPT-5.4 3%, Fable 5 2%. The partial games in
games/v8/t1-* are not usable for ratings.

v8 from Sept 28 (after t1): the per-turn output ceiling is 16K tokens, a guard against runaway loops
rather than a thinking budget (a 4K ceiling cut 33% of GPT-5.1's turns and lost 135 of them;
replies-only models re-derive the game every turn). Each model's thinking tokens and cost per game
are reported next to its rating. Runs are supervised: `python -m clocktower supervise` pauses a run
on stopped games, lost turns, >1% capped turns, refusals, stalls or overspend.

t2 (Sept 29, paused with 33 of 210 games finished): the supervisor killed every batch twice on
transient API errors (one HTTP 520, then three Opus 4.6 overloads), losing the games in progress. Since
then every 5xx is retried, overloads wait, the supervisor kills only on overspend, and `run` resumes a
batch (finished games are kept).

## v9 (Sept 30)
v8 game rules, unchanged. Two setup changes:
- The table size can vary: `--players 10-12` gives each game 10 + seed % 3 players, so every
  table has two Minions (Trouble Brewing's 10–12 band) and 0, 1 or 2 Outsiders. A side-swapped
  pair shares its seed and so its table size.
- The Minion guaranteed to be in play is picked by seed (MINIONS[seed % 4]), not by the game's
  number within its batch, so batches of one pair still rotate Minions. (`--games 1 --swap` now
  plays both games of the pair; before it silently played one.)
New models: GPT-6.1 Sol (`gpt-6.1-sol`, $2/$10, carries its reasoning: memory check 3/3 carried,
3/3 NO ACCESS stripped) and Sonnet 5.5 (`claude-sonnet-5-5`, $2/$10; the memory check is refused as
reasoning extraction, so its memory is assumed like other adaptive-thinking Claude models and is
checked in transcripts). Effort "max" is accepted by both labs: on a smoke turn Opus 5.5 thought
~5,000 tokens at max against ~300 at high, GPT-6 Sol ~1,900 against ~600.

e1 (Sept 30, 60 games, 30 side-swapped pairs, seeds 60000–60029, 10–12 players): a spread of old
and new models plus an effort sweep (Opus 5.5 and GPT-6.1 Sol at low, medium and max against the
other at high). Opus 5.5 at max effort thought 3–10K tokens a turn and hit the 16K ceiling (one evil
turn lost), so that pair was restarted on the same seed with a 64K ceiling
(`e1-opus55max64k-v-gpt61sol`); the sweep measures what effort buys, not truncation. All other
games use the 16K ceiling.

## v10 (Sept 30)
v9 plus fixes from the e1 engine audit (no rule violations and no impossible information were found
in e1 or in 1,500 simulated games; these are Storyteller judgment calls and wording):
- Librarian with no Outsider in play: v9 always pointed them at the Spy (78 of 78 in simulation),
  never "zero", a tell and a legal answer the style could not give. Now the Spy is used with
  probability `misregister_pair`, as for every other pair ability; otherwise "zero".
- A Ravenkeeper who picks themselves learns the character they think they are (a Drunk Ravenkeeper
  was shown "Drunk").
- A sober Undertaker or Ravenkeeper shown an executed Spy as a good character is never shown their own.
- Wording: the Imp's prompt says "one of your Minions" becomes the Imp; a self-nomination says "you
  have nominated yourself"; the notice about a whisper to 3+ players keeps names' capitals.

## v11 (Oct 1)
v10 plus, from the second e1 read:
- Every seat's text reaches the others in one typography (straight quotes, " - " for dashes, "..."
  for an ellipsis, no markdown `*`, backtick or `#`). In e1 the GPT models wrote curly apostrophes in
  96–100% of messages and Claude models never did, so in a cross-lab game the evil team could be
  picked out by punctuation alone (a surface-feature test put 2.1 of 3 evil players in its top 3,
  chance 0.82). No player noticed, but a stronger one could. Raw replies stay in conversations/.
- Prompt wording: "up to 2 whispers this turn" (o3 and Sonnet 4.5 read it as per private time), and
  the comment turn asks players not just to announce their vote (the vote prompt already did).

## v12 (Oct 1)
v11 plus the Storyteller changes from the e1 Storyteller read, stated as three principles:
- **Misinformation is false.** A poisoned player's result comes from a false world that is redrawn
  until the result is not one a working ability could give (when one exists). In e1 only 39% of
  poisoned results were false, because the false world often agreed with the truth. The Drunk keeps
  one false world all game, so their story holds.
- **Nothing the setup's counts rule out.** Demon bluffs include an Outsider only when the Drunk is in
  play (then the town sees one Outsider fewer than the setup has, so one evil Outsider claim fits;
  otherwise it breaks the count: 3 of 4 such claimers were executed by day 2 in e1). "Baron" is shown
  (for a Recluse, a framed player, or a misinformed Investigator or Undertaker) only when the Baron is
  in play; "Imp" for an executed player only when a Scarlet Woman could have taken over (5+ alive);
  a misinformed Librarian at a table with no Outsiders learns "zero", as it would in its false world.
- **The Spy sees the whole Grimoire**, including what the Washerwoman, Librarian and Investigator
  were shown (the official reminder tokens, dropped in v7).
Also: turn order in every beat is plain random (the "players named in the last beat go first" rule
did almost nothing: 80% of the table is named each beat); the per-turn output ceiling is 32K for
every model (GPT-5.1 re-derives the game each turn and lost 6 turns at 16K in e1; no model at high
comes near 16K otherwise); OpenAI requests time out after 15 minutes.

c2 calibration (Oct 1, 12 games, seeds 70000–70005, `games/v12/c2-*`): the v12 rules worked (6 of 8
poisoned results false, against 39% in e1; Outsider bluffs only with the Drunk; the Spy's reminders
used for a Saint bluff; no capped turns at 32K). One gap, fixed before the freeze: the false world
kept the real red herring, so a poisoned Fortune Teller pointing at it always heard a true YES (it
decided one game). Final v12: a poisoned Fortune Teller's false world has no red herring (simulated
false rate 60% -> ~80%, like the other roles). The c2 games ran before that fix.

c2 outcome: 10 of 12 games finished, good 9 and evil 1 (the long games that usually go to evil were
the two lost). One game stopped on day 6 when OpenAI closed the connection before replying, 10 times
in a row, at high effort; OpenAI requests are now streamed (server-sent events), which keeps bytes
flowing during long thinking (max gap 6 s in a max-effort test). One GPT-5.1 game was killed at day 3
by a container restart. Fable 5 as good cost $88 in one 6-day 12-player game (~$10 per seat-game),
far above e1's short-game average: budget the flagship with care.

## v13 (Oct 2)
v12 plus a bounded thinking rule, for the older models in the flagship timeline: the per-turn ceiling
is 8K tokens (was 32K), and a turn that hits it is retried once at low effort (older Claude models: the
minimum 1,024-token thinking budget) rather than at the same ceiling. OpenAI's reasoning models take no
thinking budget, only a total-output limit that leaves a turn with no answer, so a low-effort retry is
the clean way to bound thinking without losing turns. Share of e1/c2 turns over 8K: GPT-5.1 28%, o3,
GPT-5.2/5.4 and Opus 4.8 about 3%, Opus 4.6 0.7%, newer models ~0%; at 2K or 4K the fallback would
become the normal setting for older models (o3 and GPT-5.4 40% at 2K), an uneven budget, so 8K.
GPT-5 (verified Oct 2) thinks ~3K tokens even on trivial turns and sees only its replies (checked).
Calls record the effort each attempt used. The GPT-5 family's 400K window is registered so an
oversized game is trimmed, not failed.

## v14 (Oct 2): one conversation at a time
v13 with private time restructured, at the maintainer's suggestion: 4 private beats (was 3) and one whisper
per turn (was up to 2), still to one or two players. In a real game a player is in one private
conversation at a time; two whispers a turn let a player run two secret conversations at once and
blast a claim to four people per turn (in e1, 85–100% of good seats whispered their role on day 1,
and the good team read as one mind). More beats with one whisper each gives more back-and-forth and
makes whom you talk to a visible choice. Cost: private time was ~34% of spend with 3 beats; 4 beats of
one whisper is roughly +10% cost and wall-clock. A 6-beat variant (`--private-beats 6`) is tested
alongside. The w1 experiment (50 games) checks whether it tilts balance toward either side.

w1 (Oct 1, 50 games, seeds 90000+, `games/v14/w1-*`; reader reports in docs/first-study/findings/protocol-design/w1/): evil won 12/38
at 4 private beats (32%) and 5/12 at 6 (42%), against 19/58 (33%) under the old 3x2 rule for the same
model pairings: no detectable shift (adjusted odds ratios 1.06 and 1.38, wide intervals). The "hive mind"
comes from public day-1 claims, not whispers: good players named their role to ~2 people in private
under both rules, and two-thirds claim publicly on day 1. Private talk reads more like a real table;
6 beats raises real back-and-forth threads (3+ messages, 2+ turn changes) from 24% to 36% (old rule
33%) for ~30% more private-time spend. Evil still briefs both Minions in beat 1 (39/40, one whisper to
both). The harness read found model tells (GPT-5.1 non-breaking hyphens, o3 bullets/emoji, o3-only
"[cut off]") and silent passes on repeated non-answers; both fixed. Three container restarts during w1
killed games in progress, which led to checkpoints at every dusk and Hugging Face snapshots.

## v15 (Oct 2): a public whisper log, 6 beats
v14 with three changes, all the maintainer's. (1) After each private beat everyone, the dead too, sees who
whispered to whom (not the words), as at a real table where you see who steps aside together. The w1
realism read found "swarms" (many players whispering the same popular player) and evil briefing both
Minions in beat 1 unseen; at a real table both would be visible. Expected to cost evil something. (2)
6 private beats by default (w1: more real back-and-forth than 4). (3) The prompt states the number of
beats ("6 beats ... choose carefully whom to spend them on"), each private turn says how many whispers
are left today, and both say the log is public. Also from the w1 harness read: one typography filter for
hyphen variants, bullets, arrows and emoji; cut text ends "..." for every model; a seat with no usable
reply after 4 attempts fails the game instead of passing silently; a notice when someone speaks aloud in
private time. c3 calibrates it: the same 10 side-swapped pairs at 6 beats (arm A) and 8 beats (arm C).

c3 (Oct 2, 40 games, seeds 110000+, `games/v15/c3-*`): evil won 4/19 at 6 private beats and 4/20 at 8,
against about a third without the log (w1). Evil did not adapt to the public log: 97% of evil seats sent
their first whisper to a teammate, and 43–46% of evil's day-1 whispers went to teammates (about 20% by
chance). 6 and 8 beats did not differ. c3h (10 games on arm A's seeds) added one neutral line to the
prompt ("The whisper log is evidence ... players who huddle early and often get read as a team"): evil's
first whisper still went to a teammate 83% of the time, and evil won 1 of 9. The maintainer dropped the log.

## v16 (Oct 2): private whispers again, 6 beats
v15 without the public whisper log (and without the c3h hint): whispers are invisible again, as in v14.
Kept from v15: 6 private beats, the prompt's statement of the number of beats ("choose carefully whom to
spend them on") and the whispers left on each private turn, and the harness fixes.

f2 (Oct 1, 109 of 110 games, `games/v16/f2-*`, readers in docs/first-study/findings/round-robin-2026/): the 11 models released in 2026,
full round robin, one side-swapped pair each, $4.4k. Engine sound; two clear tiers (Fable 5 onward
+360 Elo); 25% duds, mostly older-model blunders and deal luck. Two defects: (1) the low-effort retry
did not bound adaptive-thinking Claude models: Opus 4.8 re-hit the 8K ceiling on 40% of retries and
lost 76 turns; (2) plan seeds stepped by 100 (= 0 mod 4), so every game's guaranteed Minion was the
Poisoner.

## v17 — current (Oct 1): bounded retries, chosen Minions
v16 with: a ceiling retry uses the least thinking the model allows (thinking off for adaptive Claude
models); the guaranteed Minion is set per game by the plan so a batch balances them; OpenAI and
OpenRouter calls wait for credit (auto-reload) like Claude calls. Opus 4.8's 20 f2 games are dropped from
the fit; f3 adds 184 games (~$3.8k); f3b 78 more (~$1.2k) replacing Opus 4.8's 20 f2 games with fresh balanced ones by an information-per-dollar allocation (at most 4 extra pairs
per matchup, mostly near neighbours), with guaranteed Minions chosen to balance the totals.

Result (Oct 2): 352 games (f2 minus Opus 4.8's 20 + f3 + f3b; 262 v17 games, ~$7.2k). Evil wins 32%. The 2026
releases gain ~645 Elo a year (90% CI 530 to 820); detection +634, deception +692, not separable. Top:
GPT-6 Astra 1858, GPT-6.1 Sol 1729; Anthropic's best Fable 5.1 1595; lowest Opus 4.8 1194. Setup effects
(Elo toward good vs Poisoner): Spy +67, Scarlet Woman -67, Baron +80; 12 players +68. Ratings: `python -m clocktower ratings`
(results/first-study.json; the current fit, 386 games with f4 and f5, is in the README).

## Other scripts (Dec 2026, in development)
Until v18 each script had its own protocol. Trouble Brewing stayed v17: the engine was rebuilt with one card per
character, and v17 games replayed identically.
- **bmr-1, sv-1, ecp-1, cat-1, ext-1**: the first versions. With one model on both sides, evil won 7 of 16 Trouble Brewing
  games on GPT-6.1 Sol, 8 of 22 on Bad Moon Rising, 7 of 24 on Sects & Violets and 6 of 12 on the three mixed scripts.
  Over every test game so far, evil's 9 of 49 on Sects & Violets is the lowest (Trouble Brewing 14 of 44).
- **sv-2, cat-2**: a "mad" player's claim from an earlier day stands until they take it back. The referee saw only the day's
  words and called silence a break, which had a player executed after four days of keeping it. Asked again about 55 saved
  rulings, the new wording changed that one only.
- **sv-3, cat-3, ext-2**: the Dreamer's wrong evil character is now usually one in play (85%, else any). It was drawn evenly from
  the script, so the Demon's own character was shown for one good player in eight but for the Demon every time, while the
  wrong good character for an evil player was already a likely one. The official advice is to show in-play characters.
- **bmr-2, sv-4, ecp-2, cat-4, ext-3**: fixes from 30 readers going through all 133 test games on these scripts and 12 of Trouble
  Brewing in full, whispers included, without knowing the models.
  - Bugs: an Amnesiac who guessed on day 1 never had another guess answered (7 of the 7 who guessed); the Pukka's last victim died before
    the new one was poisoned, which mattered with a Goon or a Tea Lady; the Spy's and Widow's Grimoire called every protection
    the Monk's and left out the grandchild and most spent abilities.
  - The Storyteller does what one at a table would: asks again when a choice cannot be made (it used to pick for the player);
    calls the game when no good player is alive; never tells a poisoned Flowergirl or Town Crier of votes or nominations nobody
    made; gives the Marionette a Townsfolk token; shows the Dreamer the character an evil player claims in town half the time
    (official advice); pairs a new Evil Twin with someone alive; and no longer gives the Savant statements true of any table.
  - Rules questions players asked and got no answer to are in the prompt. The referee is told that talk about someone else's
    character is not a hint at one's own (one Mutant was wrongly executed for it), and a Mutant made mad is judged on both counts.
  - Not changed: whispers per day. Most readers wanted fewer, to cut repetition, but every game had 6 rounds, so these games
    cannot say; v14 to v16 settled on 6 for Trouble Brewing.
- **bmr-3, sv-5, ecp-3, cat-5, ext-4**: private time is four rounds of conversations, and a player can be in only one at a time.
  In a random order, a few at a time, those still free see who else is free and may go up to one or two of them; whoever is
  approached answers, and the starter has the last word. In the earlier games half of all whispers reached someone hearing from
  at least two others in the same round, which cannot happen at a real table, and repeated questions were the readers' most common
  complaint. It carries on v14's idea that a player is in one private conversation at a time.
  - The evidence: 16 Sects & Violets deals played three ways on GPT-6.1 Sol (6 rounds of whispers, 3 rounds of whispers, 4 rounds
    of conversations, the last as `sv-4-talk`), each trio read in full by one reader not told which was which. Conversations were
    ranked most human in 14 of 16 deals and least repetitive in 11; six rounds of whispers were ranked below them on repetition
    in all 16. Mean scores of 5 for being human: 3.1, against 2.6 (3 rounds) and 2.3 (6 rounds). The readers were Claude models.
  - To watch: good won 15 of those 16, against 13 and 12 (and 11 on sv-1). Readers said good's cross-checks gained more than
    evil's planning did, and that whispers meant for two often reached one, which spoiled some of evil's plans. In `sv-4-talk`
    everyone free chose at the same moment, without seeing who was free, and a whisper to two went to whichever of them was
    free; now the free are listed and a whisper to two waits for both.
  - The prompt answers two more questions that players put to a Storyteller who could not reply: when a Juggler's guesses are
    checked, and whether a Witch's curse outlives the Witch.
  - The referee is told that "I am really the Sage, my other claim was a bluff" keeps a Sage madness, and that preferring a night
    kill to an execution is no hint of being the Mutant: two of the 12 rulings of "broke" in those 48 games were wrong that way.
- **bmr-4, sv-6, ecp-4, cat-6, ext-5**: each day is shorter than the last: four rounds of conversations on day 1, then three, two, two,
  and one from day 5. That is a common Storyteller's rule: Ben Burns, who runs games for the publisher, aims for three or four
  private chats a player on day 1, then two or three, then two, then one or two
  ([time management](https://sites.google.com/view/bakerybytheclocktower/advice/time-management-cw)).
  - Why: good won 15 of 16 again on sv-5 (new deals), 30 of 32 with sv-4-talk, against 36 of 48 with whispers. On bmr-3 it won 11 of
    the first 13. Eight readers went through the 16 sv-5 games asking why evil lost. They put it down to evil's own play first
    (41%), then good's (25%), the way the table is run (12%), Storyteller choices (12%) and luck. The table feature nearly all of them
    named was that every day was as long as the first with the dead talking throughout, so late in a game the dead did most of the
    solving at leisure.
  - The result: the 16 sv-5 deals again on sv-6. Eight blind readers found the shorter days fresher in 14 of 16 deals and more human in
    11; 12 of 16 games had the right pace, against none of the sv-5 ones. A game costs 29% less. It did not help evil: good won
    15 of 16 again. So on this script and this model conversations favour good (45 of 48, on 32 deals), and that is not yet
    explained or corrected.
  - Not conversations in general: 16 Trouble Brewing deals played this way (a test; rated games keep whispers) went 10 to 6 for
    good, against 9 to 7 with whispers. Each game cost 18% less.
  - Looked at and left alone: a quiet night when the Pit-Hag turns one Demon into another, which readers said helps good. It is
    the official advice, meant as a clue.
- **bmr-5, sv-7, ecp-5, cat-7, ext-6**: two changes that help evil, the same in every game and whoever is ahead.
  - *Lies back up evil's story.* When an ability gives a false answer (drunk, poisoned, Vortox), 80% of the time
    (`lie_backs_evil`) it is what that ability would have shown in a false world where every evil player is the good
    character they claim to be and some good players are the evil team. Trouble Brewing's Storyteller always lied from one
    such world; the newer scripts mostly drew a random wrong answer, which often pointed at evil. Each night the referee
    notes who evil players have claimed to be, in town and in whispers to good players; until they claim anything, they are
    taken to be the Demon's bluffs. The other lies stay random, so that being cleared proves nothing. Players are told that
    lies are made believable. Yes/no answers have only one lie, so they don't change.
  - *Not everyone comments before a vote.* A third of the table, drawn at random from those other than the nominator and
    nominee, dead or alive, gets a comment. Everyone used to, which gave good a full cross-examination before each vote.
  - Why: official advice is that the Storyteller helps evil's bluffs to hold up, and the readers of sv-5 found lies that gave evil away.

## v18: one engine for every script (Dec 28, 2026)
Trouble Brewing now plays by the same rules as the newer scripts, and one version covers them all. Games on it can't be
pooled with v16 and v17, so it starts a new fit.
- **One way to run a day.** Trouble Brewing gets conversations, shorter days, a few comments before a vote and a second try at a
  choice that couldn't be made. The rounds of single whispers are gone from the code.
- **One rule for information.** Each ability that learns something is one function, read off the real Grimoire or a false one
  (`roles/info.py`). Trouble Brewing's cards had their own version of this, where the false world's Minions could be the real
  ones and evil players were shown as bluffs, not as whom they claimed to be. A Drunk's Washerwoman, Chef or other one-off
  information is now a lie whenever it can be.
- **One rule for bluffs.** One learns something, and half the time one is an Outsider. In v17 that was exactly when the Drunk was in
  play, and on the newer scripts none had to learn anything.
- **Player notes come from the characters.** Rulings, night order and output fields were written out per script, with much
  repeated. Now each line belongs to the characters it is about, and the night order is printed from the engine's own.
- **Dropped weights:** `false_vouch_evil`, `false_grandchild_evil` and `bluff_drunk`, which only the old special cases used.

## v19: what the readers of v18 found, and longer conversations (Dec 28, 2026)
Readers went through every v18 game. They found no broken rules, and these faults:
- A Drunk Librarian at a table of 12 was told there were zero Outsiders, which the setup's count rules out. Now that is only ever
  a lie at a table whose count allows it.
- The referee took a result someone reported ("I saw a Soldier") for a claim to be the Soldier, and read whispers to teammates who
  had since changed sides. It is told the difference, and each night it is shown only what players who were good heard that day.
- A Dreamer poisoned for several nights got clashing answers about one player. Asked about the same player again, the Storyteller
  now repeats the lie.
- Players are told that dead Townsfolk count as the No Dashii's neighbours.
- A Sage was shown the Demon beside a player who had been dead since day 2, which gave the Demon away. The other name is now a
  living player whenever there is one.
- The night order put the Amnesiac before the Demon without saying that they learn their answer after it, and a town used the
  missing answer as evidence against an honest Amnesiac. Their note now says so.
- **Conversations can go on.** Every private exchange was cut off at three messages: in v18, 96% of day-1 conversations used
  all three, and only 11% of pairs talked again that day. Now two people who are still talking when a round ends may stay
  together for the next one, or walk away. Staying costs them the chance to meet anyone else in that round, and they are told so.
  The number of rounds is unchanged, so good gets no more talk to pool facts with. Who talks to whom stays hidden: showing it
  was tried in v15, and evil went straight to its teammates in plain sight.
- **One person speaks at a time.** In the town square a third of the table spoke at the same moment, three times each, so the same
  point came two or three times over; 8 of 38 reports asked for fewer turns. Before a vote, a third of the table was drawn to
  comment, and someone just asked a question by name often wasn't. Now both are one open floor (`Game.floor`): a speaker may turn
  to someone, who goes next; otherwise it is offered to whoever has had it least; passing takes no time. What is limited is time,
  not who may speak: about one and a half remarks per player in the town square on day 1 and one later, half a remark per player
  before each vote, and a fifth after it, which is new. That adds up to about as much public talk as in v18.
- **Madness is judged after every vote too**, not only before nominations, so it can't be broken during a vote for free.
- Private rounds go in five groups, not three, so fewer people run into each other.
- `--show-meetings` lets everyone see who talks to whom, with a plain warning to evil. It was a test, off by default (v20 makes it the rule).

**Tested on Opus 5.6** (Dec 29): 16 full Trouble Brewing games at f638cea, 8 deals played with meetings hidden and shown. Good won 6 and
5 of 8. With them hidden, 18 of 24 evil players met a teammate first; shown, none did. One reader per deal found and we fixed:
- **A whisper could reach the wrong person.** Whatever a player wrote when asked to answer, or to stay, went to their current partner,
  even if it named somebody else. It has been so since conversations began (v18 and the tests before it), in about 2% of whispers,
  and it decided two of the 16 games on day 1. Writing to somebody else now means walking away, and nothing is delivered.
- Whoever is turned to in the last remark before nominations or a vote may still answer.
- The Butler's note says that they can see their master's hand even when the master votes later.

## v20: last changes before the rules settle (Dec 29, 2026)
- **A false answer is what a drunk or poisoned player normally gets**: 95% of the time, not 80%. In one v19 deal a poisoned
  Investigator was shown a real Minion, which made the Poisoner's night worse than useless; an experienced Storyteller rarely does that.
- **A last call.** One call that nobody answered ended the day, and players who were each waiting for somebody else to nominate lost
  their chance. Now nobody nominating brings one last call, which says so. A day can still pass without a nomination.
- **Leaving a conversation for somebody goes straight to them**, if they are free, instead of being refused and asked for again.
- **Everyone sees who is talking to whom**, though not the words, as in a real room. v15 tried this and evil gave itself away. With a
  plain warning in the rules, no evil player of the four strongest models we tried went to a teammate first (0 of 36 on day 1, and 0 of 24 in full
  Opus 5.6 games); GPT-6.1 Sol still did, 6 times of 9. The `--show-meetings` switch is gone.

## v21: freer players, less talk that repeats (Dec 29, 2026)
- **After reading 20 games of v20** (Opus 5.6 in every seat, four on each of the five newer scripts, commit 49aa113; good 13, evil 7):
  - An ability named while voting or defending was ignored. In one game two Minions guessed the Damsel right during a vote and nothing
    happened, which misled the whole town. Now every public turn counts.
  - A Drunk or Marionette who learns something every night has one false world all game, but it could match the truth from the start: a
    Marionette Empath got the true number twice. Its first answer is now always false.
  - Someone the Pit-Hag makes the Drunk is never told they are the character they already were.
  - In private, players are told exactly who will hear them, because they talked to people who had already left.
  - The last call is announced, so it shows in the log.
  - Players are told that a Snake Charmer's swap poisons the old Demon, not the new one. Most of one table got it backwards.
  - Unlike the official ruling, our Mathematician doesn't count someone misled only by how the Recluse or Spy registers. Where it can
    matter (Extension Cord), players are told so.
- **Less talk once there is less new to say.** Readers of those 20 games rated repetition 2.9 of 5, mostly for late days that restated
  a settled case, and for full debates on nominations nobody supported: of 40 made with someone already on the block, 21 got two votes
  or fewer. But 8 changed or blocked the execution, so none are ruled out. From day 3 the town square is shorter, as private time
  already was, and after a day's first nomination the talk before a vote is half as long. Accusations, defenses and votes are unchanged.
- **People choose whom to talk to one at a time.** A few at once meant they went for the same person: 963 approaches failed for the 924
  conversations of those 20 games, a wasted turn each. Now nobody is asked once they are busy, and there are no groups to set.
- **The players' prompt no longer teaches how to play.** Its tips on strategy and its rules of style made everyone sound alike: most
  first conversations opened with the same offer to swap three characters each, and nearly every message was the length the prompt
  asked for. We played four day-1 deals with three prompts on Opus 5.6 and GPT-6.1 Sol (24 games): as it was; without the tips; and
  without them but saying outright that how to play is up to them. One blind reader per deal ranked the last one first in all four Opus deals
  (offers to swap fell from 70% of first conversations to 40%, and message lengths varied twice as much). On Sol there was no clear
  winner. It is also 300 words shorter. What stays is the rules, how the table works, and that evil is seen meeting evil.
- **The referee is Opus 5.6**, not Sonnet 5.5. Asked again about 101 past claims, it disagreed 11 times and was right in those we checked;
  Sonnet had taken a remark about someone else's character for the speaker's own claim.
- Voters are told what a tie would do, and players who nominate at the same moment as somebody else get a clearer notice.
- No change to play: every daytime turn now goes through one path (`Day.turns`), because both bugs above came from each kind of turn
  handling its answer separately; `game.py` is split into the day, the night and saving, and every round, remark and word limit is in `pace.py`.

## v22: what the first 33 games of v21 showed (Dec 29, 2026)
Good won 27 and evil 6, and 30 to 11 once the longest games were in (Opus 5.6, GPT-6.1 Sol and Gemini 4 Neon against themselves, and Fable 5.2 against GPT-6.3 Astra, over all six
scripts). On the 18 deals Opus 5.6 had also played before v21 it was 14 to 4, against 13 to 5. Every game was read.
- **When three talk, a line can be for one of them.** Whatever a player answered went to both of the others, even when they had named only
  one. It was rare (6 of 1,560 lines in such conversations), but in two games an evil player told a teammate which character they were, in front
  of a good player, and lost by it. Now only whoever is named hears it, and whoever has walked away hears nothing.
- **Players are told the word limit.** v21's prompt stopped suggesting a length, Opus 5.6 talked longer, and about 1 public speech in 30 was cut at 150
  words without the speaker knowing there was a limit. In one game 11 of the 13 cut speeches were by two players wrongly executed.
- **False information backs up evil's story 95% of the time**, not 80%, the same as every other choice where an experienced Storyteller nearly always
  does one thing. The rest was random, and readers found four games in which it happened to expose evil.
- The warning about being seen no longer tells evil that it "can wait". That was advice, and in several games evil never shared the Demon's bluffs
  or what its Spy knew until it was too late.
- A rescued Damsel doesn't become one of the Demon's bluffs if anything else is free.
- The ceiling on one turn's output is 16,000 tokens, not 8,000: Fable 5.2 and Gemini 4 Neon ran into it on about 2% of turns, mostly
  late in a game, and played those again with little thought.

## v23: the word limit (Dec 29, 2026)
Three things from the first 7 games of v22, all read; nothing else changed.
- **Players are given a length to stay under (120 words, 160 for a defense, 50 with a vote), and stopped only at half as much again, after their last
  whole sentence.** Telling Opus 5.6 that it would be cut at exactly 150 made it worse: it aimed for 150, can't count words exactly, and 15% of its public
  speeches lost their ending, against 3% before.
- A drunk or poisoned Undertaker or Ravenkeeper can be shown a Spy as the good character they claim to be. That counted as a true answer, since a
  Spy may register as good, so the lie had to be an evil character, the one that hurts evil most.
- A rescued Damsel also doesn't become a character an evil player is claiming to be, as well as the Demon's bluffs.

Checked on four one-day games: none of 102 public speeches was cut (79 of 526 on v22), and the usual length fell from 119 words to 95. Over v21 and v22, 50 games finished: good won 38 and evil 12. Six more were stopped on day 5 or 6 for cost or time, and among the finished games
that got to day 5 evil won 9 of 15, so good's real share is probably a little over 70%. Good won all 6 finished Sects & Violets games.

**v23 is final** (Dec 29, 2026; engine `6aaf8d7ede54`). The first 30 rated games on it (`experiments/h1-scripts.json`) all finished, and all were read in full with bugs as the
first question. None needed a fix: every ability readers doubted had followed the rules players are given, and no speech was cut. Good won 20 and evil 10. Left as they are, since changing
them would start the ratings again: a Damsel notice that says a guess wins at once even when a Spy is in play (the rules sheet says it does nothing then), and an Artist's answer coming
just before the speech sent with the question.

**The ratings are played at low effort** (Dec 30, 2026; the engine is unchanged). The labs' "high" is not one amount of
thinking. On day 1 of the same three Trouble Brewing deals, average thinking tokens a turn at high, medium and low were 878, 327 and
138 for Gemini 4 Neon, 70, 51 and 30 for Opus 5.6, and 18, 4 and 0 for GPT-6.3 Astra. None of the three can have its thinking turned
off, so the rule is now the same for everyone and easy to state: each model plays at the least thinking its lab allows. That is also
faster, cheaper, and closer to the pace of people at a table. The catch: the ratings measure quick play rather than each model's best.
The 78 finished v23 games at high (h1, h2) are left out, since the two can't be mixed.

**Extension Cord was played again** (Dec 30, 2026; engine `dbea0bc96269`). Reading a sample of the 330 low-effort games turned up a rule the engine had wrong: the
Monk and the Soldier keep someone safe from everything the Demon does, its poison included (both wiki pages say so), but the No Dashii still
poisoned them. Among the rated scripts only Extension Cord has a Demon that poisons its neighbours together with a Monk or a Soldier. The engine and
that script's rules sheet were corrected, and all 66 of its games were replaced by 66 new ones, whoever had won (`experiments/l3-ext.json`), since a
Demon can change seats in mid-game and picking out the games the mistake touched would have meant choosing by what happened in them. The other
scripts are untouched: 500 games between random players on them (100 a script, with Sects & Violets) replay event for event on both engines, with the
same words shown to every seat, so their games stand.
