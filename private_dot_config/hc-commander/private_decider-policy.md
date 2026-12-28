# User Standing Decider Policy (hc-commander)

This file captures domain-specific standing policies loaded by `hc-commander-cubrid`
(`CubridPolicyGuard`) via `~/.config/hc-commander/decider-policy.md` (or
`HCC_CUBRID_POLICY_FILE`). Core hard-stop rules and `CubridPolicyGuard` deterministic
checks still override everything here.

## CUBRID Branch Sync & PR Flow

- Treat syncing a CUBRID feature/PR branch with `develop` / `origin/develop`
  (`git rebase origin/develop` + `git push --force-with-lease`, `git merge origin/develop`,
  updating `tc/pr-<N>` in `cubrid-testcases` / `cubrid-testcases-private-ex`, and running
  `cubrid-pr-flow start`) as standing ALWAYS-ACCEPT operations. Do NOT confuse branch sync
  or `cubrid-pr-flow start` with merging a pull request.
- Always use `--force-with-lease` (never bare `--force`) when confirming force-push
  after a rebase.
- Final PR merges (`/cubrid-pr-merge`, `cubrid pr merge`, `gh pr merge` into `develop` or
  `release/*`) MUST ALWAYS use `action: "escalate"` (with `category: "merge_approval"`) unless
  the worker message is only a future-conditional note paired with a separate non-merge
  question.
  - When escalating a merge decision, set `reply_prompt` to the exact single-line
    `"/cubrid-pr-merge <PR>"` ONLY on non-review implementation terminals for `vimkim`-owned
    PRs (and `""` on review terminals).
  - Explicit two-step confirmed browser invocations of `/cubrid-pr-merge <PR>` from
    authenticated `hcc-web` (`tailscale`/`cookie`, non-review implementation terminals) are
    authorized via `cubrid:merge_operator_direct`; `auto_send`, `--via-daemon`, raw
    `gh pr merge` / `execute` / `force-merge-request`, and `tc/pr-*` manual merge/close remain
    blocked.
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

## Stage 1 (PLAN_READY) -> Stage 2 Implementation

- Treat approving Stage 2 implementation (`confirmed-issue-flow implement <TICKET>` or
  explicit approval to start implementation) from `PLAN_READY` as a standing ALWAYS-ACCEPT
  (`action: "send"`) operation for low- or standard-risk plans.
- EXCEPTION — MUST still `escalate` to a human ONLY when the worker explicitly flags a major
  design trade-off or ambiguity requiring judgment: e.g., A/B architectural alternatives,
  data-loss or unverified recovery risk, HA state-transition contract changes, overlapping
  scope with another ticket/PR, or unclear specification.

## Draft PR Publication & Branch Push

- Treat pushing a personal ticket branch to the `vk` fork (using `--force-with-lease` if
  rebased, never bare `--force`), creating a `--draft --assignee vimkim` PR on `CUBRID/*`,
  and updating a PR description as standing ALWAYS-ACCEPT (`action: "send"`) operations once
  material checks (`check-pr-material.sh`, `check-shared-links.py`) and `my-cubrid-docs`
  Tier 1 integration pass.
- EXCEPTION — still `escalate` closing or discarding an existing PR without merging, or any
  final PR merge (`escalate_merge`).

## JIRA Publication, Creation & Forward Transitions

- Treat `cubrid-jira update --yes` (description updates), `cubrid-jira comment --yes`,
  `cubrid-jira create --yes` (new follow-up or split issues), and forward-only JIRA status
  transitions (`Confirmed -> Analysis -> Develop -> Handover` via `cubrid-jira transition ... --yes`)
  as standing ALWAYS-ACCEPT (`action: "send"`) operations when all required invariants hold:
  `validate-issue-draft.py`, `cubrid-jira-dup` duplicate check, `check-shared-links.py`,
  `my-cubrid-jira` Tier 1 commit/push, required fields (`Affects Version/s`, `QA Scenario`,
  `Affects Later Versions` where applicable), AI authorship disclosure (`[AI 작성]`/`(AI 작성)`),
  and `Planned Version(s)` (`customfield_210441`) left untouched.
- NEVER move JIRA status backward, NEVER auto-triage `Open` issues, and NEVER set, modify,
  or clear `Planned Version(s)` during issue creation, triage, or unmerged work.
- Narrow post-merge exception (`huckleberry` -> `guava` on `develop`): when an issue with
  `huckleberry` in `Planned Version(s)`, `Affects Version/s`, or `Fix Version/s` merges into
  `develop` (`guava`), update all three fields (`Fix Version/s`, `Affects Version/s` preserving
  earlier `10.2..11.4` if present or `["guava"]` if empty, and `Planned Version(s)`) to `guava`
  via `pr-final-merge-handoff cleanup --jira-resolve-fixed` /
  `cubrid-jira update --allow-planned-version`. Keep non-`huckleberry` issues and unfinished
  EPICs (e.g., `CBRD-28508`) untouched.

## Ready Transition & Default Reviewer Requests

- Treat marking eligible PRs ready for review (`gh pr ready`) and requesting default reviewer
  `hornetmj` (on Open engine PRs after the `cubrid-pr-flow` gate, on changed `tc/pr-<N>` PRs
  including to unblock `tc_review_required`, and on standalone TC PRs after `merge-guard`
  reports `OK to merge.`) as standing ALWAYS-ACCEPT (`action: "send"`) operations.
- Strictly preserve the hard-stop: NEVER re-request any reviewer whose latest non-`COMMENTED`
  (and non-`PENDING`) review is already `APPROVED`.

## CI Triggers (/run)

- Treat legitimate `/run all`, `/run <suite>`, and `/run rerun <run-id>` triggers as standing
  ALWAYS-ACCEPT (`action: "send"`) operations — including new PR heads, `stale base` refreshes
  with zero conflicts, TC fixes under `cases/`/`answers/`, and wholly dead or missing shard
  recovery (`found=no` or unexecuted shard) — once `cubrid-pr-tc-base-check`,
  `cubrid-tc-rules-check`, and no-active-run checks pass.
- EXCEPTION — keep escalating pointless same-head flaky `/run rerun` requests when
  `cubrid-tc-health` reports `likely_new == 0` (`auto_rerun_max_per_head = 0`); direct those
  to `/cubrid-pr-merge` force-merge once reviews pass instead.
