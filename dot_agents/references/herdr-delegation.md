# Herdr & `hc-commander` (`hcc`) Delegation & Launchers

When `HC_TERMINAL_ID` or `HERDR_ENV=1` is set, coordinate persistent `herdr-core` (`hc`) terminals asynchronously through `hc-commander` (`hcc`, with `hc-commander-cubrid` plugin hooks).

## Flat/parented coordination model (`hcc`)

- **Terminal grouping & roles**: Identify work units with `hcc.group` (e.g., `CBRD-NNNNN-pr-N`), `hcc.role` (`lead` / `worker` / `review`), and `cubrid.*` labels (`cubrid.ticket`, `cubrid.pr`, `cubrid.kind`, `cubrid.worktree`).
- **Async by default**: Launch and instruct terminals with `hcc spawn --group <group> --cwd <dir> --launcher <name> --on-existing fail|reuse --json` and `hcc send <target> --text -`, then return control immediately. Collect state and outputs via `hcc status`, `hcc find`, `hcc read`, `hcc digest`, and `hcc check`. Use `hcc wait` only when explicitly needed.
- **Session agent cap**: Keep at most **100 live AI agents** across the `hc` session (`[core].max_session_agents = 100`). Close finished terminals with `hcc close <target>` (never bypass `CLOSE_GATE_HOLD` or `POLICY_BLOCKED`).
- **Launcher policy**: Default CUBRID worker launcher is `ai-agent` (never fall back to `codex` on `NO_ELIGIBLE_BACKEND`; pause and report instead). Use `--via-daemon` when sending from automation or subagents to preserve actor provenance.
- **Keep lead context lean**: Delegate exploratory, noisy (builds/tests/logs), or multi-step work to child `hcc` terminals (`--parent <self>`) or in-process subagents so the lead keeps its context focused on synthesis and decisions.

## Clean execution and evidence

- **Event waits, not sleep**: Wait on `hcc wait` or `hc` events rather than `sleep` polling loops; inspect asynchronously with `hcc digest` / `hcc status` / `hcc read`.
- **Single writer per worktree**: Keep same-worktree write operations to one agent at a time. Parallel agents writing to the same Tier 1 repository (such as `my-cubrid-docs`) each work in their own sibling task worktree and integrate with `git-tier1-land`. Never edit, merge, or push directly in a shared `main` checkout ([Git workflow](git-workflow.md#shared-destinations-and-parallel-agents)).
- **Worker evidence and provenance**: Worker briefs require a file for each decisive result (command + exit code, backtrace, or observed value). Save disposable scratch, logs, reproduction scripts, evidence files, and temporary DB volumes under a non-repo scratch root (`/tmp/<task>` or `${XDG_STATE_HOME:-~/.local/state}/<task>`), never inside an unrelated Git repository. Cite the saved file path in the report.

## Locations and direct launchers

- **Location format**: When reporting a terminal location, read `hcc status --json` and include `terminal_key`, `address`, `name`, `group`, `role`, and `cwd` (and `where` / `space_hint` when present).
- **`ai-round`**: When asked to use `ai-round`, launch with `ai-round` (supplies Claude's settings path and bypass flag).
- **Direct `codex` and `claude` launches**: Default to bypass mode unless the user requests another mode:
  - **Codex**: `--profile local --no-daemon --dangerously-bypass-approvals-and-sandbox`.
  - **Claude**: `--settings <absolute-path> --dangerously-skip-permissions`, resolving `<absolute-path>` to `local-settings.json` in `CLAUDE_CONFIG_DIR` when set and nonempty, or `~/.claude` otherwise, passed as one argument.
- **Verify permission mode**: Verify the running agent's permission mode via `hcc read` before sending work.
