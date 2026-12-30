# Cloakroom

A legislature of 20 to 100 agents that sits for a fixed number of days. Each bill is worth a lot to about a third of the members and costs everyone else a little, so members who vote honestly on each bill pass nothing. Members who trade votes across days can do much better. Promises are private and nothing enforces them. A member's score is the points they end up with.

The question is the one behind Lyndon Johnson's Senate: a repeated game has many possible outcomes, and power goes to whoever knows what everyone wants and becomes the person the others coordinate around.

Each day: private letters, an election for chair, the chair calls one bill, private letters again, a public vote. The election has two secret ballots. Everyone names one member, the four most-named members each give a speech to all, and everyone votes for one of the four. The most votes wins the chair for that day.

Other rules can be switched on to compare. `--chair majority` keeps a chair in office until a majority names someone else: with 40 members that gives lasting leaders and coups, but 100 members rush to whoever leads on day one. `--no-secret` shows who named whom, and members line up behind the leader. `--package 3` lets the chair put several bills into one vote: laws pass, but members then vote only by their own numbers and trading stops. `--want 0.25` makes each bill need more favors, and almost nothing passes. `--term 3` elects a chair for three days. `--chair proxy` lets support pass along chains and members hand over their vote, which nobody did in four games.

`prompts.py` holds every word the members are shown; it gives rules and a goal, never strategy.

    python -m cloakroom.check_world                       # do the numbers create the problem? (no model calls)
    python -m cloakroom.play OUT --members 40 --bills 18 --pool gpt-6.1-terra
    python -m cloakroom.play OUT ... --seat 3=claude-opus-5-6   # the same room with one member swapped
    python -m cloakroom.play OUT ... --rotate 1                 # the same world with every model moved one seat
    python -m cloakroom.show OUT --letters --day 3
    python -m cloakroom.table DIR

Each result lists every member's points and the most that member could have earned.
