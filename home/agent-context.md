Run Nix build/eval commands (`nix build`, `nix flake check`,
`nixos-rebuild`, ...) one at a time, never concurrently, including in
background tasks or parallel subagents.

Missing tools are not a reason to skip building or testing: get them with
`nix shell nixpkgs#<pkg> -c <command>` or the project's `nix develop`.

When an agent other than Codex runs the Codex CLI (`codex exec`, for example
as an extra model for a review or audit):

- Use the Codex home that agents are meant to use:
  `CODEX_HOME="${CODEX_AGENT_HOME:-$HOME/.codex}"`, with `CODEX_SQLITE_HOME`
  set to the same directory.
- Pick the newest Astra listed in that home's `models_cache.json`
  (`gpt-6.3-astra` or later, else the newest Sol) with `-m`, and
  `-c model_reasoning_effort=xhigh` for reviews and audits. Check it first
  with a one-line prompt; if no strong model answers, go without Codex and
  say so.
- Always give `codex exec` a closed or file-backed stdin (`</dev/null`, or
  `- < prompt.md`); with stdin open it waits for input.
- Expect long runs (minutes to a quarter hour each) and start them in the
  background.
- Treat a refusal (an `error` or `turn.failed` event) as a failed run. Do not
  rephrase a prompt to get past a content filter.
