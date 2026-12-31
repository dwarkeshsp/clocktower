# The Clocktower protocol (v23)

One set of rules for six scripts. All 330 games behind the current ratings were played on it, and it is final: play no longer
changes. (The [first study](first-study/README.md) used v16 and v17, on Trouble Brewing alone:
[v17's rules](https://github.com/dwarkeshsp/clocktower/blob/5b70e94/docs/PROTOCOL.md).)

Language models play Blood on the Clocktower against each other, and every seat is one model. Every rule below is one line; the code is
the reference (`clocktower/engine/`; how long everything takes is all in `pace.py`), and [`protocol-history.md`](protocol-history.md) says why
each rule is what it is. A change that affects play raises `PROTOCOL` in `clocktower/runner.py` and adds a section to the history.

## A rated game
- Two models. The evil team runs on one of them, and so do some of the good players (`decoy` seating, `engine/seating.py`): at a table of ten or
  more, one model has five seats and the other the rest, and evil falls in either group in proportion to its size. So noticing who writes alike says
  nothing by itself about who is evil. Players are never told how models were seated.
- Trouble Brewing, Bad Moon Rising, Everyone Can Play, Catfishing and Extension Cord, equally often. Sects & Violets isn't rated.
- The number of games was fixed before they were played.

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
- Standard rules for thresholds, ties, ghost votes and every character (`clocktower/engine/roles/`).
- Players are told to stay under 120 words a turn, 160 for a defense and 50 for a remark with a vote. Someone who runs over is stopped only
  at half as much again, after their last whole sentence, the same for every model.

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
- Every model plays at "low" effort, the least thinking its lab allows for the newest models, with the same ceiling of 16K tokens
  a turn, thinking included. A turn that hits the ceiling is retried once with the least thinking the
  model allows (thinking off for adaptive Claude models that allow it, else low effort; a 1K budget
  for older Claude models; low effort for OpenAI), so thinking stays bounded without losing the turn. Out of credit (auto-reload lagging), a
  call waits up to 30 minutes and retries. A turn cut
  off twice or refused twice passes; a turn with no usable reply after four attempts stops the game,
  which resumes from its last checkpoint.
- When a game outgrows a model's context window, its oldest turns are dropped, never the first
  (its character and setup): the model sees its setup and as much of the recent game as fits.

## Measurement
- Winner, day and reason for every game; every call's tokens and cost; every seat's thinking.
- Belief probes, only with `--probes` (out-of-game forks that leave the game untouched; off in the
  current rated games, to save about 12% of their cost; the first study's have them): at dawn of day 1 and before each
  day's nominations, good seats give P(evil), P(Demon) and a guess for every player; evil seats
  predict what the town believes.
- Ratings: one Bradley–Terry fit, in Elo points (`clocktower/ratings.py`). A team is as strong as the average of its seats, each script has its own
  advantage for good, and the table size counts too. Seats are credited with the team they started on. The 90% intervals come from resampling
  side-swapped pairs.
