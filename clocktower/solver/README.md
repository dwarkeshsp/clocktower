# The logic tool

A seat whose team has the logic tool (`python -m clocktower run --good-solver formula`, or `--evil-solver formula`)
can call a private tool while it thinks. The tool keeps the set of worlds that are still consistent with what that
seat has seen in a Trouble Brewing game and answers questions about that set, written as logical formulas: is this
possible, is it certain, which combinations of these statements are still possible, and what follows if this happens
next. Each answer says what each side rests on (a player being the Drunk, poisoned, misregistering, the red herring,
or a good player bluffing), and never ranks one side above the other. The player enters the other players' claims
itself; the tool knows only the seat's own information and what is public.

A world is a complete hypothesis about everything hidden: each seat's starting character (so who is the Drunk, and
which Townsfolk the Drunk believes they are), the Fortune Teller's red herring, and for every night the Poisoner's
target, the Monk's protection, the Imp's target, a Mayor bounce and the new Imp after a starpass. Who is the living
Imp is tracked through every death (starpass, Scarlet Woman). The rules are the ones this repo's engine runs
(`state.py`, `game.py`); wherever its Storyteller has discretion, every value it may legally produce is allowed (every
value in the engine's `Choice.values`, not only what the scripted style tends to pick).

## Using it in a game

- `--good-solver formula` / `--evil-solver formula` (default `off`) give every seat of that team the tool and append a
  section about it to the team's system prompt (`prompt_sections.py`; one text for a good seat, one for an evil seat,
  whose tool also knows the evil team). With `--swap` the setting moves with the team's models to the other side.
- Every seat of such a team must play a `cc:` model: the claude CLI runs the tool's calls inside a turn (MCP), which
  the API routes do not. The command line refuses anything else before a game starts.
- It needs `python-sat` (`pip install -e '.[solver]'`; the `dev` extra includes it). A game without the tool runs
  without it.
- `config.json` records `good_solver`, `evil_solver` and the hash of each team's system prompt (`good_prompt_sha`,
  `evil_prompt_sha`); a game without the tool records none of these. A stopped game resumes only with the same
  settings (`cli.check_resume`).
- Answers rest on the rules, the seat's facts and the claims it entered; no answer uses what the seat cannot see.

What a game with the tool writes, besides the usual files:

- `solver/<player>/` for each seat with the tool: `seat.json` (the seat, the players in seat order, the character it
  was told), `events.jsonl` (its facts, written only by the harness), `claims.jsonl` (the claims it entered, written
  only by the tool server), `tool_calls.jsonl` (every call: arguments, the answer as the model saw it, the time taken),
  and, when they occur, `claims.dropped.jsonl` (claims of an attempt that was not used, or of turns that a resume from
  the checkpoint played again) and `events.rewound-<time>.jsonl` (the facts before such a resume).
- `calls.jsonl`: a turn with the tool lists its calls (`tool_calls`: tool, input, which request to the model made it,
  answer size, error) and each request's tools and input tokens (`requests`); a belief probe records `solver_cut`.
- When the game ends or stops: `tool_calls.jsonl` (all players' calls in one file, in the order of time) and
  `transcript-with-tool.md`, which is `transcript.md` with every call shown inside the thinking of the turn that made
  it, the full answer folded below it (`merged_transcript.py`; `python -m clocktower.solver.merged_transcript GAME`
  writes them again). Every line of `transcript.md` is kept, in order; `transcript.md` itself is unchanged. An error
  there is reported and changes nothing else.

## How a seat's tool runs

`seat_files.py` is the harness side. Before each turn and each belief probe of a seat with the tool, the game brings
`solver/<player>/events.jsonl` up to exactly the events the seat has been shown (`sync_seat`; `engine_feed.py` turns
the engine's events into the tool's facts, using only events that seat could see and its own night choices; the
information texts are parsed back from the fixed formats of `state.info_text`). After a resume from the checkpoint,
the facts are rewritten from the restored log and the claims entered after it are set aside (`rewind_seat`), because
the seats' restored conversations do not remember entering them.

The claude CLI starts the seat's tool server (`tool_server.py`, a hand-written stdio MCP server: initialize, ping,
tools/list, tools/call) on every turn, from `--mcp-config`, with `--allowedTools` naming its four tools only. The
server keeps no state of its own: before each call it rereads the seat's two files and brings its tracker up to date
(rebuilding it on the first call of a process). A turn has at most `MAX_CALLS` (8) calls. An answer is compact JSON of
at most 5,000 characters (`formula.MAX_ANSWER`: a longer one shows its longest lists as summaries; the server cuts at
6,000 as a last guard); an error comes back as text that says how to fix the call, with a valid example. A belief probe gets a read-only server (`--read-only`: the claim tools are refused, the tool list is the same,
so the probe reuses the seat's prompt cache) that reads only the lines on file when the probe was asked (`--upto`),
since the game goes on while it runs. When an attempt of a turn is not used (it hit the output limit, or Claude Code
stepped in), the claims it entered are set aside, because the retried turn does not remember them
(`llm_claude_code.py`, `seat_files.drop_claims_since`).

## The tools

`ask` (`formula.py`) takes `purpose` (one plain sentence, echoed first in the answer), `operator` and the question:

- `possible` / `certain` with `formula`: a JSON tree whose atoms are statements about the hidden state (`{"seat": X,
  "demon": true}`, `{"seat": X, "character": C}`, `{"seat": X, "alignment": "evil"}`, `{"seat": X, "drunk": true}`,
  `{"seat": X, "poisoned": true, "night": n}`, `{"seat": X, "sober": true}`, `{"in_play": C}`, ...) joined by `and`,
  `or`, `not`, `implies`, `iff`, `at_least`, `at_most`, `exactly`. `possible(F)` holds iff the rules, the seat's facts,
  the claims that count and F are satisfiable together; `certain(F)` iff they are unsatisfiable with not-F.
- `which` with a list of atoms (templates with "each" stand for one atom per player or character) and an optional
  `condition`: every combination of their truth values still possible.
- `suppose` (with any operator): events supposed to happen next, applied in order to a copy of the tracker (an
  execution or a day without one, the seat's own information in the coming night, a night death or none, a claim, "the
  game goes on"). After a supposed death the answer gives its `outcomes` (how the game can end there, as the engine
  decides it: a working Saint executed, no living Demon, two players left, the Mayor at three alive), and the rest of
  the answer is about the worlds where it goes on (`endings.py`). A list of executions compares them; "each" in place
  of one result's value is a case split over every value it can take (`case_split.py`).
- The what-ifs `honest_if_good` (names or "all": their claims count as honest reports wherever that player is good)
  and `assume_honest` (names: their claims count as honest reports outright), set in the call, never in the formula.
  Without them every claim on file counts, and may be false: an evil player's lie costs nothing, a good player's lie
  is a bluff switch.

An answer gives the verdict (certain, possible but not certain, impossible), the question and the supposed events in
words, an example or counterexample world with the claims that are false in it, and for each side its stories
(`stories.py`): every subset-minimal set of switches (a good player's bluff in a given claim, a player being the Drunk
or poisoned on a night where it mattered, a Spy or Recluse registering as what they are not where a result could not
have been shown otherwise, the red herring where a yes needed it) under which that side can hold, in a neutral order,
each with what is forced in every world of it (who must be evil, the Demon now if fixed). Every possible evil team is
named (`other_teams`). Lists are complete or replaced by their count and what all their members share ("shortened");
nothing is a sample. An answer whose search hit its budget says so.
The tool's description (`formula.ask_description`, about 10,500 characters at 7 players) is the full reference the
model reads; `CLAUDE_CODE_MAX_MCP_DESCRIPTION_LENGTH` makes the claude CLI pass it whole.

`add_claims` enters what other players said, a list entered whole or not at all: a character (`{"seat": "Blair",
"character": "Empath"}`) or an ability result (`{"seat": "Blair", "info": {"role": "Empath", "night": 2, "number":
1}}`); a claim identical to one on file is not entered twice. `withdraw_claim` takes a claim back by its id, as
"entered wrongly" (it stops counting) or "admitted false" (its player said it was not true: the claim stays and the
admission is entered as that player's statement, with its own switch). `list_claims` lists them.

## Facts and claims

Facts are fed in the order the seat saw them (`tracker.WorldTracker.add_event`). The seat's own night items for night
n may come before that night's `dawn`; day events belong to the day after the last dawn. An event that does not fit
raises `InputError` and changes nothing.

| type | fields | meaning |
|---|---|---|
| `evil_team` | `demon` (name or null), `minions` [names], `bluffs` [characters] | an evil seat's intro: the whole evil team; the Imp's three bluffs are not anyone's true character (the Drunk may believe they are one) |
| `my_action` | `night`, `role` (`Monk`/`Poisoner`/`Imp`), `targets` [name] | this seat's own night choice |
| `my_info` | `night`, `role`, result fields (below) | what the Storyteller showed this seat |
| `grimoire` | `night`, `characters` {name: character}, `drunk_as`, `poisoned`, `protected`, `red_herring` | the Spy's look at the Grimoire (end of that night; the engine shows the Spy the truth even when poisoned) |
| `dawn` | `night`, `deaths` [0 or 1 name] | the night's deaths, announced at dawn |
| `became_imp` | `night` (starpass) or nothing (Scarlet Woman by day, right after the death) | this seat was told it is now the Imp; an evil seat that is not told is not the new Imp |
| `slayer_shot` | `shooter`, `target`, `died` | a public shot (anyone may shoot; only a living, sober, healthy Slayer's first shot at a living target can kill: the Imp, or a healthy Recluse at the Storyteller's choice) |
| `nomination` | `nominator`, `nominee`, `virgin_execution` (bool) | a nomination, and whether the Virgin's ability executed the nominator |
| `execution` | `player`, `died` | the day's execution (`died` false if they were already dead) |
| `no_execution` | | the day ended without one (with 3 alive this rules out a working Mayor if the game goes on) |
| `game_over` | `winner`, `reason` (the engine's text) | the end; the reason is used (Demon dead, Saint executed, Mayor, two left) |

Any event after a death also says "the game went on": a Demon is still alive, the executed player was not a working
Saint, and at the end of a 3-alive day without execution there was no working Mayor. The tool server sets
`game_goes_on` on every seat's tracker, because a seat is only asked while the game goes on: those facts then hold in
every answer at once.

Ability results (the `my_info` fields, and the `info` of a claim):

| role | fields |
|---|---|
| Washerwoman, Librarian, Investigator | `players` [a, b], `character`; Librarian "zero Outsiders": `players` [] |
| Chef, Empath | `number` |
| Fortune Teller | `players` [a, b], `yes` (bool) |
| Undertaker | `player` (the executed player), `character` |
| Ravenkeeper | `player` (the one chosen), `character` |
| Monk | `player` (protected; claims only, the seat's own is a `my_action`) |
| Butler | `player` (the master, optional; constrains nothing) |

Each result binds only unless the recipient was drunk or poisoned. Information is also checked for timing:
Washerwoman, Librarian, Investigator and Chef on night 1 only; Empath and Fortune Teller while alive after the night's
kill; Undertaker on nights 2+ about the player executed the day before; Ravenkeeper only on the night they died; Monk
on nights 2+.

A claim says "this seat reports honestly what it was shown". It binds only where its guard (the seat's trust switch
and the claim's own switch) is on, and only through the rules: a trusted Empath claim means Blair believes she is the
Empath (she may be the Drunk) and was shown 1 on night 2, which is true information only if she was sober and healthy
that night. A character claim means the seat believes it is that character; claiming the Drunk means the seat is the
Drunk; claiming the Imp means it is the Imp now. A malformed claim (unknown player, missing or mistyped field, a night
not yet reached) is refused; a well-formed result the Storyteller could never have given (an Empath "3", a
Washerwoman pair that includes the claimant) is accepted: it is a lie, so it only rules out trusting that seat.

## Technique

SAT (python-sat, Glucose 4). The rules and events become clauses in one incremental solver (`rules.py`, on the small
CNF builder `cnf.py`); public facts (who is alive, how many) are Python constants, so only hidden things are variables.
Questions are assumption-based solver calls; nothing enumerates raw worlds. A formula's connectives become guarded
Tseitin gates that are switched off after the question. Temporary clauses hang on an activation literal; once the
switched-off clauses pass a threshold (`cnf.REBUILD_MIN`, `cnf.REBUILD_RATIO`) the solver is rebuilt from the clauses
still in force and the retired activation numbers are reused, so neither clauses nor variables pile up however many
questions a seat asks. In the one recorded 7-player game with the tool, a server process rebuilt the seat's tracker
from its files in at most 30 ms and a question took 17 ms at the median and 0.11 s at most; an answer's explanation
has a budget (6,000 solver calls or 6 s), and the values of a case split or the options of a comparison are checked
within 20 seconds.

For tests and checks the tracker also answers plain queries from Python: `demon_candidates`, `certain_facts` and
`check(assume)` (`tracker.py`; `assume` is a list of the same atoms `ask` takes), and `formula.possible`,
`formula.certain` and `formula.evaluate`.

## Modules

| Module | What it holds |
|---|---|
| `rules.py`, `cnf.py` | Trouble Brewing as SAT clauses for one seat's point of view; the incremental CNF builder |
| `tracker.py` | `WorldTracker`: facts, claims and admissions, the what-ifs, plain queries; the claim tools' definitions |
| `formula.py` | `ask`: reading and checking a question, evaluating it, the answer, the tool's description |
| `stories.py` | The stories of each side, what each forces, evil teams, summaries |
| `suppose.py`, `endings.py`, `case_split.py` | Supposed events on a copy; how a supposed death can end the game and executions compared; "each" |
| `engine_feed.py`, `seat_files.py` | The engine's events as one seat's facts; the seat's files and the flags that attach its server |
| `tool_server.py` | The stdio MCP server one seat's model talks to |
| `prompt_sections.py` | The section added to the system prompt of a team with the tool |
| `merged_transcript.py` | `transcript-with-tool.md` and the merged `tool_calls.jsonl` (no python-sat needed) |
| `soundness.py` | The soundness check on simulated games |

## Testing

`python -m unittest discover -s tests` runs the tool's tests with the rest (they need python-sat and are skipped
without it; no test calls a model):

- `tests/test_solver.py`: the rules, hand cases, and scripted engine games for rare mechanisms (poison interactions
  among them), each replayed from every seat; `test_solver_soundness.py`: one simulated game per table size 5-15;
  `test_solver_rebuild.py`: answers unchanged by rebuilds, bounded growth
- `test_solver_formula.py`: formulas against the plain queries, the truth and logical laws, the what-ifs; `test_solver_stories.py`: the
  stories (possible, minimal, complete, in a neutral order, the forced line exact), summaries, the budget, evil teams;
  `test_solver_which_suppose.py`: which against brute force, suppose leaving the tracker and the files unchanged, the
  case split, outcomes, executions compared
- `test_solver_tool_server.py`: the server over stdio, the seat's files, the probe cut, a seat's facts unchanged when
  other seats' private events change, and the game syncing each seat before every turn and probe;
  `test_solver_prompt.py`: the section texts and the tool descriptions, pinned; `test_solver_recorded.py`: recorded
  calls of the game with the tool (`tests/data/solver/`), whose answers must come back character for character
- `test_claude_code_route.py` (against a fake `claude` that starts the real tool server: rounds of tool calls in a
  turn, probes, discarded attempts, whole games, a resume), `test_merged_transcript.py`, `test_cli.py`

Volume (minutes): `python -m clocktower.solver.soundness --games 600 --players 7-12 --jobs 8`, or
`CLOCKTOWER_SOLVER_VOLUME=600 python -m unittest tests.test_solver_soundness` (`=1` runs 60 games). It plays games
with random seats (and, every other game, random seats that steer toward rare interactions, on setups that favour the
rarely exercised characters), replays each from every seat feeding only what that seat saw, and checks after every
event that the true world (every hidden variable the engine set) is still consistent, also with the other good seats'
real reports trusted by name and with every good seat trusted; at each dawn the plain queries' answers are checked
against the truth. `CLOCKTOWER_FORMULA_VOLUME` and `CLOCKTOWER_STORIES_VOLUME` run the formula and story checks on
more simulated games the same way.

## Not modelled

The Butler's voting restriction (votes are ignored entirely), vote counts and ghost votes, anything said in town or in
whispers (only what is entered as a claim), the scripted Storyteller's habits (the tool allows every legal value, so it
never uses that the Drunk's false information follows one fixed false world, or that poisoned information is usually
false), and probabilities: worlds are possible or not, never more or less likely.
