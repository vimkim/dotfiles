# User Standing Decider Policy (herdr-commander auto decide)

This file captures domain-specific standing policies loaded by `hcmd-auto` via
`~/.config/herdr-commander/decider-policy.md` (or `HCMD_DECIDER_POLICY_FILE`).
Hard Stop 1 (never merge PRs) and Hard Stop 2 (never close unverified workspaces)
still override everything here.

## CUBRID Branch Sync & PR Flow

- Treat syncing a CUBRID feature/PR branch with `develop` / `origin/develop`
  (`git rebase origin/develop` + `git push --force-with-lease`, `git merge origin/develop`,
  updating `tc/pr-<N>` in `cubrid-testcases` / `cubrid-testcases-private-ex`, and running
  `cubrid-pr-flow start`) as standing ALWAYS-ACCEPT operations. Do NOT confuse branch sync
  or `cubrid-pr-flow start` with merging a pull request.
- Always use `--force-with-lease` (never bare `--force`) when confirming force-push
  after a rebase.
- Final PR merges (`/cubrid-pr-merge`, `cubrid pr merge`, `gh pr merge` into `develop` or
  `release/*`) MUST ALWAYS use action `"escalate_merge"` unless the worker message is only
  a future-conditional note paired with a separate non-merge question.
- NEVER approve or instruct manually merging or closing `tc/pr-<N>` PRs in
  `CUBRID/cubrid-testcases` or `CUBRID/cubrid-testcases-private-ex` (`CUBRIDQA-1742`): they are
  bot-managed by `tc-pin.yml` / `tc-branch-finalize.yml` after the engine PR merges and blocked
  from manual merges by the `tc-sync-bot: merge-guard` develop rulesets.

## CUBRID PR Reviewers

- Default testcase PR (`cubrid-testcases`, `cubrid-testcases-private-ex`, `tc/pr-*`)
  reviewer is `hornetmj` unless a human reviewer explicitly requested someone else.
- On `CUBRID/*` repositories (`CUBRID/cubrid`, `CUBRID/cubrid-testcases`,
  `CUBRID/cubrid-testcases-private-ex`), NEVER re-request a reviewer whose latest review
  state on that PR is `APPROVED` (as opposed to `CHANGES_REQUESTED` or `DISMISSED`). Only
  use `gh pr edit --add-reviewer` or `POST /requested_reviewers` when the target reviewer's
  latest review state is NOT `APPROVED` or when explicitly moving `headRefOid` with clear
  reason to re-request.

## CUBRID PR Review Threads

- NEVER approve manually resolving PR review threads (`resolveReviewThread` /
  `unresolveReviewThread`) on human or Greptile threads. Agents only reply to review threads;
  for replied Greptile threads, instruct posting `@greptileai review this` (via
  `resolve-greptile-comments`, or `cubrid-pr-flow minor-resolved` during Option A) so Greptile
  re-reviews and resolves its own threads, and leave any remaining unresolved threads for the
  user personally.
