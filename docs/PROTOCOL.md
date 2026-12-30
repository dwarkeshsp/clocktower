# The Clocktower protocol (v22, being tested)

The published ratings are from v16 and v17 games ([v17's rules](https://github.com/dwarkeshsp/clocktower/blob/5b70e94/docs/PROTOCOL.md)). v22 is one set
of rules for six scripts and has no rated games yet.

Language models play Blood on the Clocktower against each other. One model (or a set
of models) plays every good seat and another every evil seat, so each game rates a detection skill
(good) against a deception skill (evil). Every rule below is one line; the code is the reference
(`clocktower/game.py`, `day.py`, `night.py`, `state.py`, `prompts.py`; how long everything takes is all in `pace.py`), and `docs/protocol-history.md` says why each rule is
what it is. A change that affects play bumps `PROTOCOL` in `cli.py` and adds a section to the history.

## Setup
- 10, 11 or 12 players, picked by the seed (10 + seed % 3): always 2 Minions, and 0, 1 or 2 Outsiders.
- A script (`--script`): Trouble Brewing, Bad Moon Rising, Sects & Violets, Everyone Can Play, Catfishing or Extension
  Cord. A script is a list of characters and the order they act in at night; it changes no other rule.
- The official setup for the table size, dealt uniformly at random; one Minion is guaranteed to be in play: the plan's
  choice per game (`--minions`, balanced across a batch), or else by the seed. The same for the Demon, on scripts with several.
- Seats are named Alex, Blair, Casey, … in seating order.
- Every game has its own seed; a side-swapped pair plays one seed twice with the teams' models swapped.

## A day
- Night, then day. Abilities act in the script's night order; whoever only learns something is told after the kill (so
  a player killed tonight gets nothing).
- Private time: rounds of conversations, four on day 1, then three, two, two, and one from day 5. A player (the dead too)
  is in one conversation at a time. Those still free, one by one in a random order, see who else is free and may whisper to one or two of
  them; whoever is approached can answer, and whoever started it has the last word of the round. The
  two may then stay together for the next round, which costs them the chance to meet anyone else in it, or walk away, straight to someone else if they like; when three talk, one can speak to just one of the others; players are
  told this tradeoff.
- Everyone sees who is talking to whom, though not the words, and everyone is told so, with a plain warning to evil that going straight
  to a teammate is seen.
- **The open floor**: everyone hears everything, and one person speaks at a time. A speaker may turn to someone, who goes next;
  otherwise the floor is offered to whoever has had it least. Passing takes no time. After four remarks in a row between the same
  two, someone else gets in. It ends when time is up (whoever was just turned to may still answer) or nobody has more to add. Players are told all of this.
- Town square: one open floor, of one and a half remarks per player on day 1, one on day 2, three quarters on days 3 and 4, and half from
  day 5. No whispers.
- Nominations: every living player who hasn't nominated today is asked at once; one nomination is taken at random; the nominee
  defends; the floor is open for half a remark per player (a quarter after the day's first nomination); then a clockwise vote with a running tally, and the floor is open again
  for a fifth of a remark per player. When nobody nominates there is one last call, and if nobody does then
  either, the day ends. So a day can pass without a nomination.
- Abilities used out loud, such as the Slayer's, can be used on any public turn.
- Standard rules for thresholds, ties, ghost votes and every character (`clocktower/roles/`).
- Word limits per turn: 150 for speech, whispers, accusations and comments, 200 for a defense, 60
  for a vote remark. Players are told so; longer text is cut and ends in "...", the same for every model.

## The Storyteller (scripted, no LLM)
- Every decision is a choice over all legal values, picked by a random style whose weights are all
  in `storyteller.POLICY` (each weight is a judgment call about what an experienced Storyteller does).
- The style can produce every answer a working ability could give in some legal game allowed by the
  public counts, and never an impossible one (tests check both).
- **One rule for information** (`roles/info.py`). An ability shows what it reads off the Grimoire. A drunk or poisoned
  player is told something false 95% of the time (the Drunk: all game, in 95% of games), and a Townsfolk under a Vortox always.
- **Lies back up evil's story.** 95% of false answers are what the ability would show in a false world, where every evil
  player is the good character they claim to be and good players are framed as the evil team. The rest are just wrong, so
  that being cleared proves nothing. Whom evil claims to be is noted each night by the referee, from what they said in town and
  in whispers to good players. A Drunk who learns something every night keeps one false world all game.
- **It is the same whoever is ahead.** Nothing looks at who is winning.
- **Nothing that gives itself away.** One of the Demon's bluffs learns something, and half the time one is an Outsider;
  "Baron" is shown only with a Baron in play; an executed player is falsely shown as the Demon only if a Scarlet Woman could
  have taken over.
- **A referee** (one fixed model for every game) answers narrow questions about free text: whom someone claimed to be,
  whether they kept to their madness, whether a statement is true.
- **The Spy sees the whole Grimoire**, including what each pair ability (Washerwoman, Librarian,
  Investigator) was shown.

## Players
- Every seat is one model conversation. Each turn adds only what that seat saw since its last turn;
  the model's own replies (and, where the API allows, its reasoning) carry its memory. No notes,
  no state re-sent.
- Models whose API cannot carry reasoning across turns ("replies only": Gemini 4 Neon, Sonnet 4.5, o1, o3, GPT-5.1,
  5.2, 5.4, GPT-4o) are told so in their system prompt.
- Every seat's text reaches the others in one typography (straight quotes, plain dashes and hyphens,
  no bullets, arrows, emoji or markdown), so writing style can't mark a team.
- Every model plays at "low" effort ("high" before the rated games of Dec 30, 2026), the least thinking its lab
  allows for the newest models, with the same per-turn output ceiling of 16K tokens (8K up to v21)
  (thinking included). A turn that hits the ceiling is retried once with the least thinking the
  model allows (thinking off for adaptive Claude models that allow it, else low effort; a 1K budget
  for older Claude models; low effort for OpenAI), so thinking stays bounded without losing the turn. Out of credit (auto-reload lagging), a
  call waits up to 30 minutes and retries. A turn cut
  off twice or refused twice passes; a turn with no usable reply after four attempts stops the game,
  which resumes from its last checkpoint.
- When a game outgrows a model's context window, its oldest turns are dropped, never the first
  (its character and setup): the model sees its setup and as much of the recent game as fits.

## Measurement
- Winner, day and reason for every game; every call's tokens and cost; every seat's thinking.
- Belief probes, only with `--probes` (out-of-game forks that leave the game untouched; off by default since
  Dec 27, 2026, to save about 12% of a game's cost; every rated v17 game before that has them): at dawn of day 1 and before each
  day's nominations, good seats give P(evil), P(Demon) and a guess for every player; evil seats
  predict what the town believes.
- Ratings: one Bradley–Terry fit with a detection rating (as good) and a deception rating (as evil)
  per entrant and a good-side advantage, in Elo points; probe scores are reported beside them.
