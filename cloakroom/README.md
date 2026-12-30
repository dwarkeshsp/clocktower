# Cloakroom

A legislature of 20 to 100 agents that sits for a fixed number of days. Each bill is worth a lot to a quarter of the members and costs everyone else a little, so members who vote honestly on each bill pass nothing. Members who trade votes across days, or a chair who puts the right bills together, can do much better. Promises are private and nothing enforces them. A member's score is the points they end up with.

The question is the one behind Lyndon Johnson's Senate: a repeated game has many possible outcomes, and power goes to whoever knows what everyone wants and becomes the person the others coordinate around.

Each day: private letters, everyone names a chair by secret ballot (only the counts are announced), the chair puts one to three bills into a package, private letters again, one public vote on the whole package. It takes a majority to become chair and a majority to be replaced, and no bill is called while there is no chair. (`--no-secret` shows who named whom: members then line up behind whoever leads, and the chair is almost never challenged. `--chair daily` picks the most-named member each day instead: members then take turns and no leader lasts. `--package 1` allows single bills only: with 40 or 100 members almost nothing passes. `--chair proxy` lets support pass along chains and members hand over their vote: in four games nobody ever did.) `prompts.py` holds every word the members are shown; it gives rules and a goal, never strategy.

    python -m cloakroom.check_world                       # do the numbers create the problem? (no model calls)
    python -m cloakroom.play OUT --members 40 --bills 24 --days 6 --pool gpt-6.1-terra
    python -m cloakroom.play OUT ... --seat 3=claude-opus-5-6   # the same room with one member swapped
    python -m cloakroom.play OUT ... --rotate 1                 # the same world with every model moved one seat
    python -m cloakroom.show OUT --letters --day 3
    python -m cloakroom.table DIR

Each result lists every member's points and the most that member could have earned.
