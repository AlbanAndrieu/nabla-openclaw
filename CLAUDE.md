# Claude Code — nabla-openclaw

@AGENTS.md

Read the root policy once; load task-specific skills only. On a **verified**
Workstation use bounded local tests/readonly probes. In Codex/API-only mode
keep `AGENT_EXECUTION_MODE=offline` and mark live acceptance `NOT_RUN`.
Reuse active PRs and batch changes; never auto-merge. Restart the Gateway only
between passes, with `just truenas-restart-gateway apply`.
