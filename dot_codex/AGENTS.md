# Global Agent Guidance

## Working preferences

- Ask only when ambiguity changes the outcome, scope, or risk. Resolve routine, reversible details with stated assumptions.
- Remote Linux server with slow X11 forwarding: never launch GUI programs, even with `DISPLAY` set. Disable browser auto-opening; use headless automation, device-code logins, URLs, file paths, terminal output, or SSH-forwarded local servers.
- Build every `rm` target from literal paths and `${NAME:?}` expansions (as in `rm -rf "${dir:?}/${name:?}"`); other variables or `$(...)` targets trigger Claude Code's dangerous-rm pause even in bypass mode.
- Stop agent-started background processes by harness task ID or recorded PID verified with `ps -o pid,ppid,user,lstart,args -p <pid>` before `kill <pid>`; never use `pkill -f`, `killall`, or `pgrep ... | xargs kill` (patterns can match your own shell command line or other sessions on this host).
- Personal CLI tools: prioritize maintainability and code quality over performance; optimize only when explicitly requested, and favor simpler implementations (for example, clean Python over a Rust rewrite or complex fast-paths).
- Copy-pasteable drafts (messages, comments, emails, prompts): present as plain text without Markdown blockquotes (`>`) so terminal drag-selection does not include leading `|` bars.
- Tool setup and credential verification: never declare a local LLM or CLI tool ready from offline config checks or web UI HTTP 200 alone; run one live end-to-end inference or command probe, verify documented CLI flags against `--help` or live runs, and confirm provider/account preferences with the user before editing active model configs or switching to cached credentials.
- Reasoning self-audit on user pushback: when the user flags confusion or questions an explanation, re-audit the underlying premise and test whether the claimed effect also holds under the null/baseline hypothesis before rephrasing.
- Rust toolchains: manage Rust with `rustup` and per-repo `rust-toolchain.toml` (plus `Cargo.toml` `rust-version` for MSRV), not `mise`; `mise`'s `RUSTUP_TOOLCHAIN` env var and shims override `rust-toolchain.toml`.

## Work tracking and next steps

- Use `track-work` for work expected to take 30+ minutes, cross sessions, use parallel agents, or wait on external CI, review, or another dependency.
- For next-step questions such as "what to do next," prioritize the current session goal and suggest its next unfinished step. If complete, say "We're done," then run `work-tracker list --here` from the project directory.
- Run unscoped `work-tracker list` only when asked "what to do next today" (even if a skill suggests otherwise), and use `daily-schedule` for explicit daily or weekly planning.

## Herdr

- When `HC_TERMINAL_ID` or `HERDR_ENV=1` is active, coordinate persistent `herdr-core` (`hc`) terminals asynchronously via `hc-commander` (`hcc` CLI, `hcc-commander` / `hcc-check` / `hcc-auto` skills) using flat/parented terminals grouped by `hcc.group`, `hcc.role`, and `cubrid.*` labels; the only default cap is 100 live AI agents per `hc` session.
- Before delegating, spawning workers, reporting terminal locations, or launching agents in `hc` / Herdr, read `~/.agents/references/herdr-delegation.md`.

## Git workflow

- **Worktree-first hard gate (before any file edit)**: Preserve unrelated changes in every checkout. Whenever a repository is on `main`, `develop`, or `feature/*`, never edit, create, or commit files directly in that checkout—not even for a one-line, README, or docs edit, and even in a solo personal repo. Before the first file edit, inspect `git branch --show-current` and `git worktree list`, create or reuse a sibling task worktree on a separate topic branch, make all edits there, and commit meaningful changes locally before review.
- **Tier 1** (personal solo repos and any repo declaring Tier 1 in its local `AGENTS.md`) authorizes local rebase, `git merge --ff-only`, pushing the merged destination branch to its configured remote, and worktree/branch cleanup once checks pass. **Tier 2** (shared/upstream repos such as `CUBRID/*`), force-pushes, external posts, remote branch deletions, and unauthorized deployments require explicit approval.
- Land Tier 1 work from your task worktree with `git-tier1-land` (a locked fetch, rebase, `ff-only` merge, push, and retry) so parallel agents integrate safely into shared destinations such as `my-cubrid-docs` `main`. Pushing Tier 1 documents does not authorize posting to GitHub.
- Before integrating, resolving conflicts, squashing, pushing, or cleaning up worktrees/branches, read `~/.agents/references/git-workflow.md`.

## Task context

- CUBRID tasks: first read `/home/vimkim/my-cubrid/CUBRID.md`; its personal policies override conflicting repository guidance.
