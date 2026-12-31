# Test games on a subscription

For trying things out while developing, a seat can be played through the Claude Code or Codex program under a subscription login
instead of an API key. **These games never count for the benchmark:** the programs add context of their own, so the ratings, the
website and the published logs leave them out.

## Claude (`cc:`)

Put `cc:` before a Claude model (`--model cc:claude-opus-5-5`,
`--good-model cc:claude-sonnet-5-5`, ...) and its seats are played through the Claude Code command-line program,
`claude -p`, under the login Claude Code has saved on this computer (install Claude Code and log in once; it need not
be open, and the games share the account's limits with its other sessions). A game starts only if that login is a
Claude subscription (checked with `claude auth status` at every start, a resume included), and `ANTHROPIC_*`
variables are not passed on. `--claude-code-api-billing` plays the `cc:` seats on API billing instead (an
`ANTHROPIC_API_KEY`, or a Console login), and then a game starts only if Claude Code reports API billing. The
prompts, the reply schema, effort and the per-turn output limit are the benchmark's, but Claude Code adds context of
its own (about 500 tokens on a seat's first turn, the account's email address among them, and about 35 on each later
turn), so these games are not comparable with the API games behind the ratings; their logs name each model with its
`cc:` prefix, and the ratings leave them out. `cost` in the logs is the calls' price at API list prices: on API billing
roughly the bill, and it counts toward `--budget`; on a subscription an API-equivalent figure that does not count (the
ledger keeps it as `list_price`). `config.json` (`claude_code_billing`) and every call record (`billing`) say which.
This route is for running your own games on your own login. Every call in flight is one `claude` process (about 150 MB). Claude Code
keeps each seat's conversation in its own folder (`~/.claude/projects/`); those files hold the account's email
address, so the game folder gets no copy, and a stopped game resumes from Claude Code's files (same machine, account
and `CLOCKTOWER_CLAUDE_CWD`). Details and limits: [`clocktower/llm/claude_code.py`](../clocktower/llm/claude_code.py).

## ChatGPT (`codex:`)

Put `codex:` before an OpenAI model (`--model codex:gpt-6.1-sol`)
and its seats are played through the Codex command-line program, `codex exec`, under its saved login (`codex login`,
signed in with ChatGPT; a game starts on no other login, and `OPENAI_*` variables are not passed on). The prompts, the
reply schema and effort are the benchmark's; games run in a Codex home of their own (`~/.clocktower/codex`, linked to
your login), so your `AGENTS.md`, settings and memories stay out, and a game stops if Codex adds text; Codex adds one unused tool (about 400 tokens on a seat's first turn) and
cannot enforce the per-turn output limit, so a longer turn is only marked (`over_ceiling` in `calls.jsonl`). These games
too are left out of the ratings and of `--budget`. When the plan's allowance runs out the game stops, and the same
command resumes it from its last nightfall. Details and limits: [`clocktower/llm/codex.py`](../clocktower/llm/codex.py).
