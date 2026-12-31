## What and why

## Checklist

- [ ] `python -m unittest discover -s tests` passes (no test calls a paid API)
- [ ] Does this change how games play? If yes, it follows "Changing the rules" in CONTRIBUTING.md (protocol bump,
      `docs/PROTOCOL.md`, `docs/protocol-history.md`, calibration batch). If no but `clocktower/engine/` changed, give the result of
      `python -m clocktower verify`.
- [ ] Rating code untouched, or `python -m clocktower ratings` still reproduces `results/ratings.json`
- [ ] Docs updated (README, `docs/`, `experiments/README.md`) where relevant
- [ ] For new games: plan in `experiments/`, configs and results included, cost stated
