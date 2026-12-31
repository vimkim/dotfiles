# Tiered Git Workflow

Apply these rules to every repository you change. Preserve unrelated changes in every checkout throughout.

## Tiers and authorization

- **Tier 1** covers solo personal repositories such as `my-cubrid-docs`, `my-cubrid-jira`, `my-cubrid-schedule`, `my-cubrid-skills`, `my-skills`, `my-cubrid-workflow`, `chezmoi`, personal tools, and any repository declaring Tier 1 in its local `AGENTS.md`. Once checks pass, local rebase, `git merge --ff-only`, pushing the merged destination branch to its configured remote (for `main` or any destination branch with a configured remote or upstream), and cleanup of the merged task worktree and branch are authorized.
- **Tier 2** covers shared and upstream repositories such as `CUBRID/*`. Obtain explicit human approval before integration or push.
- **Always require explicit approval (both tiers)**: force-pushes, external posts, remote branch deletions, and deployments (unless repository guidance authorizes them).

## Shared destinations and parallel agents

Several agents, such as parallel Herdr Spaces, can integrate into the same Tier 1 destination at once (for example, `main` of `my-cubrid-docs`).

- Edit only in your own sibling task worktree. Never edit, commit, stash, reset, or clean in the shared destination checkout, even for a one-line fix. If it has tracked changes, stop and report them; they belong to another agent or the user.
- Land Tier 1 work one integration at a time: from the task worktree, run `git-tier1-land` (it pushes to the destination's configured remote). It takes an exclusive `flock` on `tier1-land.lock` in the repository's common Git directory. Then it fetches, fast-forwards the local destination to the remote, rebases the task branch, rechecks the incoming paths, runs `--check '<cmd>'` when given, pushes the rebased commit without force, and fast-forwards the destination checkout. When the remote advances during the push, it repeats these steps. Add `--no-pull` where repository guidance forbids taking remote commits.
- Do not run `git merge`, `git pull`, `git rebase`, or `git push` on the shared destination outside `git-tier1-land`.
- Exit status 1 means blocked, with the destination unchanged. After a rebase conflict, resolve it in the task worktree and rerun. Report a dirty destination, diverged history, unpushed local destination commits (`--allow-outgoing` only after you review them), or a lock timeout. Never pull-merge, force-push, or delete the lock file to get past a block.
- If `git-tier1-land` is unavailable, run steps 5 and 7 as one shell command under `flock <git-common-dir>/tier1-land.lock`: fetch, fast-forward the destination, rebase, `git merge --ff-only`, then an ordinary push.
- Tier 1 authorization covers only the Git destination. Posting to GitHub, JIRA, or chat about the landed work stays an external post.

## Step-by-step procedure

1. **Inspect**: Check branch, worktrees, and status; preserve unrelated changes throughout.
2. **Select checkout (before any file edit)**:
   - Starting on `main`, `develop`, or `feature/*`: never edit, create, or commit files directly in that checkout—not even for a one-line, README, or docs edit, and even in a solo personal repo. Create or reuse a sibling task worktree on a separate topic branch based on it, make all edits there, and record the starting branch as the merge destination.
   - Starting on another named branch: use the current checkout and the repository's documented or agreed integration destination.
3. **Commit locally before review**: Run focused checks, review the diff, and commit all meaningful task changes locally (local task commits are authorized). Stage only task files; ignore only disposable outputs with narrow `.gitignore` rules. Report checkout, branch, commit, checks, limitations, and unrelated dirt. Grilling sessions or errors may leave work uncommitted — report remaining changes and next step.
4. **Approve integration (Tier 2)**: Ask once for approval to rebase onto the current local destination and merge locally (with squash as a fallback), including pushing the merged destination branch when applicable.
5. **Rebase and fast-forward merge**: Verify the destination checkout is clean and on the expected branch. Rebase the task branch onto the destination tip, resolve conflicts, review the diff, run proportionate checks, then merge with `git merge --ff-only <rebased-task-commit>`. For a Tier 1 destination, run this step and the push in step 7 through `git-tier1-land` (see [Shared destinations and parallel agents](#shared-destinations-and-parallel-agents)). Repeat under the same authorization if the destination advances; ask again only if the result or a failure's impact is uncertain, and report understood failures.
6. **Squash fallback**: If rebase and fast-forward are impractical, abort any active rebase and obtain explicit approval for a squash if not already granted. Run `git merge --squash <task-branch>` in the destination checkout, resolve conflicts, review the staged diff, run proportionate checks, and commit.
7. **Post-merge verification, push, and cleanup**:
   - Verify the destination includes the task tip (or the squash commit preserves all task changes).
   - If push is authorized and the merged destination branch has a configured upstream or remote (such as `main` with `origin`), run `git push <remote> <destination>` (pushing unmerged or other branches still requires an explicit request).
   - Preserve valuable uncommitted or ignored files before cleanup.
   - From outside any merged linked task worktree, run `git worktree remove <task-worktree>`, then `git branch -d <task-branch>` without force; report any obstacles and finish with a clean destination.
   - Remote branch deletion requires an explicit request.
