# Chezmoi Dotfiles

Follow `dot_codex/AGENTS.md` for checkout selection and the Git workflow (`chezmoi` is a Tier 1 repository).
Preserve unrelated source and deployed changes; edit sources only.

## Workflow

1. Map affected sources to absolute deployed targets and inspect both. Review each target with `chezmoi --source <absolute-task-checkout> diff -- <absolute-target>` and run focused checks.
2. Commit task changes, then integrate using the Tier 1 Git workflow in `dot_codex/AGENTS.md`: from the task worktree, run `git-tier1-land --no-pull` (it serializes the rebase onto the destination branch, `git merge --ff-only`, and the push to the configured remote with concurrent agents).
3. After merging into the configured source checkout, run `chezmoi-apply-unmodified` once for all managed files and symlinks. Tier 1 integration authorizes this deployment. See [helper usage and fallback](docs/chezmoi-apply-unmodified.md).
4. Verify affected targets with `chezmoi diff -- <absolute-target>`; an empty diff confirms deployment. Preserve and report helper skips and their remaining differences. Report command failures as blockers.
5. Complete Git cleanup (remove the merged task worktree and delete the local topic branch). Report the checkout, branch, commit, push, checks, applied and skipped targets, and remaining dirt or blockers. Completion requires every affected target verified or explicitly skipped and reported, plus push (when a remote is configured) and cleanup.

Use `chezmoi-apply-unmodified` for deployments. Pulling or syncing unrelated remote changes (`chezmoi update`, `git pull`, etc.) still requires an explicit request.

## Repository layout & checks

- `dot_*`, `private_dot_config/`, `private_dot_local/`: managed home sources (see [shared and local agent configuration](docs/writable-agent-configs.md) for Claude, Codex, and Antigravity CLI config boundaries).
- `.chezmoiscripts/`: `run_once_*` bootstrap installers; `.chezmoiignore` / `.chezmoiremove`: non-deployed paths and retired target cleanup.
- `docs/`: operational guides for helpers and integrations (indexed in `README.md`).
- `tests/`: Python `unittest` suite; run `python3 -B -m unittest discover -s tests` (plus `bash -n` / `zsh -n` when editing shell files).

## Nushell config rules

In Nushell, `source` and `use` are parser-time keywords: any referenced file must exist when `config.nu` is parsed. Select optional files at parse time with a `const` returning an existing path or `null` (verified with Nushell 0.114.1):

```nu
const optional_init = if ('~/.config/nushell/optional.nu' | path expand | path exists) {
  '~/.config/nushell/optional.nu'
} else {
  null
}
source $optional_init
```

## Guidance sources

- Keep root `CLAUDE.md` identical to this file; both are repository-only guidance.
- Global guidance lives in `dot_codex/AGENTS.md`, deployed to `$HOME/.codex/AGENTS.md`, `$HOME/.claude/CLAUDE.md`, and `$HOME/.gemini/AGENTS.md`. Edit only that source; `dot_claude/CLAUDE.md.tmpl` and `dot_gemini/AGENTS.md.tmpl` include it.

## Context

- Before codebase exploration, read `docs/agents/domain.md`.
- For specs, tickets, or triage, use GitHub Issues in `vimkim/dotfiles`; first read `docs/agents/issue-tracker.md`.
- When assigning triage roles, read `docs/agents/triage-labels.md`.
- Native Windows sibling repository: `vimkim/dotfiles-windows` (`https://github.com/vimkim/dotfiles-windows`). When changing cross-platform preferences (fonts, WezTerm, Nushell, shared agent rules/settings), check whether `vimkim/dotfiles-windows` should stay aligned while keeping Linux and Windows implementations separate.
