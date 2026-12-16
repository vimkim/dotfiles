# Global Agent Guidance

## Working preferences

- Ask only when ambiguity changes the outcome, scope, or risk. Resolve routine, reversible details with stated assumptions.
- Remote Linux server with slow X11 forwarding: never launch GUI programs, even with `DISPLAY` set. Disable browser auto-opening; use headless automation, device-code logins, URLs, file paths, terminal output, or SSH-forwarded local servers.
- Build every `rm` target from literal paths and `${NAME:?}` expansions (as in `rm -rf "${dir:?}/${name:?}"`); other variables or `$(...)` targets trigger Claude Code's dangerous-rm pause even in bypass mode.
- Stop agent-started background processes by harness task ID or recorded PID verified with `ps -o pid,ppid,user,lstart,args -p <pid>` before `kill <pid>`; never use `pkill -f`, `killall`, or `pgrep ... | xargs kill` (patterns can match your own shell command line or other sessions on this host).
- Personal CLI tools: prioritize maintainability and code quality over performance; optimize only when explicitly requested, and favor simpler implementations (for example, clean Python over a Rust rewrite or complex fast-paths).
- Copy-pasteable drafts (messages, comments, emails, prompts): present as plain text without Markdown blockquotes (`>`) so terminal drag-selection does not include leading `|` bars.

## Work tracking and next steps

- Use `track-work` for work expected to take 30+ minutes, cross sessions, use parallel agents, or wait on external CI, review, or another dependency.
- For next-step questions such as "what to do next," prioritize the current session goal and suggest its next unfinished step. If complete, say "We're done," then run `work-tracker list --here` from the project directory.
- Run unscoped `work-tracker list` only when asked "what to do next today" (even if a skill suggests otherwise), and use `daily-schedule` for explicit daily or weekly planning.

## Herdr

- When `HERDR_ENV=1`, the 4-tier Herdr hierarchy overrides the `herdr` skill's "user must mention Herdr" and "sibling pane only" defaults: Commander (`hcmd` async across Spaces) > Space Lead (`tabs[0]`, `hcmd tab`) > Tab Lead (`tabs[1..]`, `panes[0]`, `hcmd pane`, no new tabs) > Pane Worker (execute only, no tabs or splits); the only default cap is 50 live AI agents per Herdr session.
- Before delegating, spawning workers, reporting Herdr locations, or launching agents in Herdr, read `~/.agents/references/herdr-delegation.md` (and `hcmd-init`, `hcmd-check`, or `hcmd-auto` for Commander sessions).

## Git workflow

- Preserve unrelated changes in every checkout. When starting on `main`, `develop`, or `feature/*`, work in a sibling task worktree on a separate topic branch and commit meaningful changes locally before review.
- **Tier 1** (personal solo repos and any repo declaring Tier 1 in its local `AGENTS.md`) authorizes local rebase, `git merge --ff-only`, pushing the merged destination branch to its configured remote, and worktree/branch cleanup once checks pass. **Tier 2** (shared/upstream repos such as `CUBRID/*`), force-pushes, external posts, remote branch deletions, and unauthorized deployments require explicit approval.
- Never edit in a shared destination checkout such as the primary `main` of `my-cubrid-docs`. Parallel agents land Tier 1 work one at a time with `git-tier1-land` from their task worktree (a locked fetch, rebase, `ff-only` merge, push, and retry). Pushing Tier 1 documents does not authorize posting to GitHub.
- Before integrating, resolving conflicts, squashing, pushing, or cleaning up worktrees/branches, read `~/.agents/references/git-workflow.md`.

## Task context

- CUBRID tasks: first read `/home/vimkim/my-cubrid/CUBRID.md`; its personal policies override conflicting repository guidance.
