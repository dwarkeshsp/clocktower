# clocktowerbench.com

A static site: plain HTML, CSS and JavaScript, no framework and no server. One Python command builds it from the game logs.

```
site/
  src/layout.html     the <head>, masthead and footer around every page
  src/pages/          one fragment per page; its first line gives title, description and menu item
  src/assets/         site.css, and one script per page over the shared ones below
  src/config.json     addresses: domain, video, play table, write-up, code, dataset
  content/            highlights.json (the picked games) and notes.json (a title and tagline for every rated game)
  dist/               the build (git-ignored): the folder to deploy
```

| Page | Script | What |
|---|---|---|
| `index.html` | `home.js` | a real scene replayed, the ratings, the five scripts, the best games |
| `games.html` | `library.js` | the picked games, then every game with filters |
| `game.html?g=<id>` | `replay.js` | one game; `&e=<event>` opens at a line, `&as=<player>` sees only what that player saw |
| `findings.html` | `findings.js` | what we learned |
| `about.html` | `about.js` | rules, characters, how the AIs play, the ratings, running your own |
| `play.html` | | the play table |
| `study.html` | `study.js` | the 2026 study of 16 models on Trouble Brewing |

Shared: `common.js` (data, names, hover explanations), `square.js` (the town square, and the words for each event),
`tales.js` (cards for the picked games), `icons.js` and `art.js` (drawings).

## Build

```sh
python -m clocktower.site_build               # the full site: every published game, from the public dataset (about a minute)
python -m clocktower.export --serve           # from the logs in games/, then preview at http://localhost:8000
python -m clocktower.export --pages-only      # after editing src/: pages and assets again, over the last build's data
python -m clocktower watch my-games           # the same replay viewer over your own games, live ones too
```

`clocktower/export.py` says which games are published and what each data file holds. The build stops if anything looks
like an API key. A push to `main` deploys to Cloudflare Pages once the tests pass: see [docs/deployment.md](../docs/deployment.md).

## Picked games and notes

`content/highlights.json` is in order, best first. A `quote` must appear in its game (at `event`, when given), or the build
warns. `moments` become the jump buttons on the replay, and the first entry with a `scene` plays on the home page.
`notes.json` was written by an AI reader; who won is checked, its account of why isn't, so pages say so.

## Look

- Day is white paper, night is ink, and the masthead is blood red. Blue always means the good team and red the evil one.
- Fonts are self-hosted (SIL Open Font License, `src/assets/fonts/OFL.txt`): Grenze Gotisch for titles, Hanken Grotesk for
  the interface, Literata for what players say.
- No official Blood on the Clocktower artwork is used. Character icons are from game-icons.net (CC BY 3.0).
