"""Play against the AI players with friends: `python -m clocktower play`, then open the link it prints.
The same server hosts the public tables at play.clocktowerbench.com (docs/hosting.md).

One server holds many tables. Each table has a lobby and plays one game at a time; anyone with a table's
link can join it, and joining gives that browser a private, unguessable token for its seat (a personal
rejoin link carries it to another device). A person's seat sees exactly what a model in that seat would
see (the same rendered events, the same prompts) and answers the same requests (whispers, speech,
nominations, votes, night choices, Slayer shots) under the same word limits. Each person's allegiance
choice, and which seat they were dealt, stays secret from everyone else until the Grimoire is opened.

What survives a restart: every table, its people and their tokens, and each game, which continues from
its last dusk (the engine's checkpoint.pkl), all kept in one SQLite file (`Store`). AI seats cost money,
so a game is paid either by the house (only the free models, within a daily and a per-game cap) or by
the host's own API keys, which live in this process's memory only and are never written anywhere.

settings.py has the limits, the models on offer and the API keys; store.py the SQLite file and the spending caps;
table.py one table and its game (one thread with its own event loop per game, so the HTTP server stays responsive
while games wait on people and models); server.py every table together and the JSON API; page/ the web page itself;
check.py tries a live server out after a deploy.
"""
