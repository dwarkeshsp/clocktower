# Five ghosts, in 3D

A 130-second animated film of `games/v17/f6b-fable52-v-gpt56sol/game-01`, drawn live in the browser with Three.js. Good
executes three innocents, then one living Mayor and five ghosts who saved their votes execute the Imp.

Serve this folder (`python -m http.server`) and open `index.html`. Drag to look around; space plays and pauses.

- `story.js`: the game. Votes, deaths, quotes and Demon estimates come from the game's `events.jsonl` and `probes.jsonl`; only the timing is made up.
- `film.js`: the village, the figures, the camera shots and the player. Each frame is a function of time, so scrubbing is exact.
- `score.js`: bells and chords, synthesised in the browser from the same timeline.

Opening `index.html#export` hides the controls and exposes `film.frame(seconds)`, for rendering frames to video with Playwright.
