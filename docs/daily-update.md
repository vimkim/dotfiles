# Daily update

`daily-update` is a Python 3.11+ command. Its source launcher is
`private_dot_config/my-scripts/bin/executable_daily-update`, deployed to
`~/.config/my-scripts/bin/daily-update`. It imports the adjacent
`~/.config/my-scripts/daily_update/` package using its own location, so invocation
works from any directory. There are no third-party Python dependencies.

## Feature modules

The launcher delegates to `daily_update/cli.py`. The modules separate these jobs:

- `dotfiles.py`: refresh the configured chezmoi source and deploy through the helper.
- `tools.py`: resolve and upgrade Codex and Claude Code.
- `github.py`: install or upgrade GitHub CLI, gh-stack, and its Codex/Claude Code skills.
- `projects.py`: validate the TOML inventory, refresh checkouts, and run installation recipes.
- `profiles.py`: read this machine's profile choice, resolve `--with`/`--without`/`--only`, and print hints.
- `skills.py`: update eligible third-party skills, scan stale skills, and prune recoverably.
- `state.py`: maintain the daily stamp and produce offline reminder/status output.
- `common.py`: execute commands and collect independent step outcomes.

## Personal projects

Edit the managed source `private_dot_config/my-scripts/daily-update.toml`. Its
absolute deployed target is `~/.config/my-scripts/daily-update.toml`, or
`$XDG_CONFIG_HOME/my-scripts/daily-update.toml` when that variable is set.
`daily-update --config /path/to/projects.toml` selects another inventory.

```toml
[[projects]]
name = "my-skills"
path = "~/gh/my-skills"
github = "vimkim/my-skills"
kind = "collection"

[[projects]]
name = "dirpick"
path = "~/gh/dirpick"
github = "vimkim/dirpick"
primary_main = true
```

Projects run in file order. Each entry requires a unique `name`, an absolute
`path` (with `~` expansion), and a GitHub `owner/repository` identity. `kind`
defaults to `tool`; `collection` also protects that project's GitHub identity,
local path, and current skill names from third-party maintenance.
`recipe` defaults to `sync`; `work-tracker` selects its existing `install` recipe.
Recipe names must be single Just identifiers; they are passed as an argument,
never evaluated as shell text. `primary_main` defaults to `false`. When true,
it requires a primary checkout
on `main` tracking `origin/main` with the configured GitHub origin; linked
worktrees and symlinks are skipped. Unknown fields, malformed entries, and
duplicate names or paths reject the entire inventory before updates or pruning.
An empty inventory uses `projects = []`.
`update` defaults to `true`. With `update = false`, the project is never
fetched or installed, while collection identities and skill names remain
protected from third-party updates and pruning.
`profile` is optional. Entries without it run on every machine. An entry with
`profile = "NAME"` (lowercase letters, digits and hyphens) runs only when that
profile is enabled; see [Machine profiles](#machine-profiles).

The supplied list updates `my-skills` and personal tools, including
`work-tracker` and, in the `cubrid` profile, the `my-cubrid` updater checkout.
`my-cubrid-skills` has `update = false` because `daily-update-cubrid` owns its
synchronization. Its entry keeps the collection protected.
Add a project by editing TOML; Python code needs no project-specific entry.
The legacy `DAILY_UPDATE_COLLECTION_ORDER=cubrid-first` override reverses
collection order while retaining their slots in the inventory.

Each project must be an independent Git checkout with no tracked or untracked
changes and a published upstream. Refresh fetches that upstream's remote,
requires HEAD to be an ancestor of the newly fetched upstream, and fast-forwards
with `git merge --ff-only`. Primary-main projects fetch `main` explicitly, so a
deleted remote branch fails instead of authorizing stale installation.
Dirty, ahead, diverged, detached, missing, nested non-checkout and untracked-branch
checkouts are preserved and skipped. Inspection, fetch and merge failures stop
that project's sync while independent work continues.

After refresh, the runner requires a local `justfile` and executes
`just --justfile ./justfile RECIPE` inside that project. The recipe owns installation
and reconciliation. Skill ownership, pruning and recovery stay in the collection
sync engines.

The `my-cubrid` entry uses `just daily-update`. This installs the freshly
fetched updater (a uv tool in `my-cubrid/tools/daily-update-cubrid`) through
`just sync`, then runs `daily-update-cubrid update --skip-dotfiles` (adding
`--install-missing` when `DAILY_UPDATE_INSTALL_MISSING=1`, set by
`daily-update --install-missing`) and
`daily-update-cubrid-dev2 update` (dev2 sites and services; same tool, separate
inventory, no dotfiles step, never receiving `--install-missing` from
`daily-update`). The second runs even when the first fails, and
the recipe reports the worse result. Dotfiles are handled once by the outer run. Missing CUBRID checkouts are reported as not
installed; `daily-update-cubrid setup` (or `daily-update-cubrid update --install-missing`)
clones and installs them, and
`daily-update-cubrid status` reports them offline. Neither runs automatically unless `--install-missing` is given. CUBRID skips and failures reach the general summary, and remaining
maintenance continues. `--dotfiles-only`, `--remind`, `--status`, `--stale`,
and `--prune` never invoke CUBRID upkeep.
Both CUBRID entries carry `profile = "cubrid"`. To stop automatic CUBRID
upkeep after leaving CUBRID, disable the profile on that machine. Keep the
protection-only `my-cubrid-skills` entry.

### Machine profiles

A profile is an opt-in group of inventory entries (see `GLOSSARY.md`). Each
machine records its choice in chezmoi data, and normal runs read it from
`daily-update-profiles.toml` next to the inventory
(`~/.config/my-scripts/daily-update-profiles.toml`):

| Machine state | Profiles file | Effect |
| --- | --- | --- |
| Undetermined | absent | Disabled. One stderr hint per profile whose upkept checkout exists. |
| Disabled | `profiles = []` | Disabled, silently. |
| Enabled | `profiles = ["cubrid"]` | Its entries run in inventory order. |

`.chezmoi.toml.tmpl` asks once with `promptBoolOnce`, storing the answer as
`[data.profiles] cubrid` in the chezmoi config. The managed source
`private_dot_config/my-scripts/daily-update-profiles.toml.tmpl` renders the
enabled names, and renders nothing until the question is answered. The prompt
text is also the non-interactive key:

```sh
chezmoi init --promptBool 'Enable the cubrid profile=true'   # or =false
chezmoi-apply-unmodified
```

A new profile needs its own `promptBoolOnce` line using the prompt
`Enable the NAME profile`; the hint prints that command. The presence of a
checkout never enables a profile.

Flags override the machine choice for one normal run:

- `--with NAME` adds a profile, and `--without NAME` removes one.
- `--only NAME` refreshes dotfiles, then runs only that profile's entries. It
  skips tool upgrades, third-party skill maintenance and the stale scan, and it
  does not stamp the day.

Each flag is repeatable. Unknown names, a name in both `--with` and
`--without`, `--only` combined with either, and profile flags outside a normal
run are usage errors (exit 2). They are rejected before any work starts.
A malformed profiles file is a configuration error (exit 1) and stops all work.
Enabled names absent from the inventory produce a warning and are ignored.
Profiles gate fetching, installing and recipes only. Collection protection and
pruning always use the full inventory.

Python CLI recipes use regular `uv tool install --reinstall .` installations.
Source changes reach installed commands on the next sync, including changes without a version bump.
Use each project's `uv run` workflow to run the current source during development.
Primary-main checkout protections remain in force for the configured tools.

### Personal workflow decisions

On 2026-10-22, the owner explicitly chose to exclude `grill-tui`,
`gh-pr-comments-fetch`, `cubrid-dev2-pr`, and `volmap` from both `daily-update`
and `daily-update-cubrid`. These are personal workflow decisions, not findings
about project quality, maturity, maintenance, or deprecation. Keep these
repositories out of both default inventories unless the owner explicitly
changes the decision. Their entries can remain in the public profile catalog.

`work-tracker`, `failure-tracker`, and `my-skills` are updated here. As of 2026-11-16,
`my-cubrid-skills` and `cubrid-tc-chronicle` are updated only by
`daily-update-cubrid`, which the general updater invokes through `my-cubrid`.
Chronicle's sync reinstalls its CLI. Collecting CI evidence still requires
an explicit `cubrid-tcc sync-data` invocation.

Both updaters fetch and fast-forward eligible source checkouts before running
installation commands. The accepted tools use their existing Cargo/Just and uv
installation interfaces; their source repositories need no changes.
The companion updater's behavior is documented in `vimkim/my-cubrid`'s
`CUBRID.md`; its checkout list is the TOML inventory bundled with that tool.

## Dotfiles, tools and third-party skills

Normal runs first resolve the dotfiles source with `chezmoi source-path`. It must
be a clean independent checkout on `main` tracking `origin/main` from
`vimkim/dotfiles`. Fetch requests remote `main` explicitly, then an ancestor check
and fast-forward precede `chezmoi-apply-unmodified --source SOURCE`. The helper
runs even when Git is unchanged. Local target edits, deletions and existing files
without last-write history remain preserved and count as partial work. See
[helper behavior](chezmoi-apply-unmodified.md).

The runner prints each `git fetch`, `git merge --ff-only` and
`chezmoi-apply-unmodified --source SOURCE` command to stdout before starting it.
This also makes project fetches and fast-forwards visible when Git has no changes.
`daily-update --dotfiles-only` runs just this guarded dotfiles refresh and apply,
without loading the project inventory, upgrading other tools or stamping the day.
It uses the same success, partial and failure exit codes as a normal run.
By default, `daily-update-cubrid` calls this mode before updating its CUBRID tools, including
when positional directories replace its default tool inventory. A dotfiles skip
or failure is reported while independent tool updates continue. Its `--list`
and `--dry-run` modes never run the dotfiles updater. `--skip-dotfiles`
omits that step when the general updater has already handled dotfiles.

GitHub tools, Codex and Claude upgrades follow. Resolution prefers `~/.local/bin`
across shells.
Missing GitHub CLI is installed with `brew install gh`; an existing
Homebrew-owned formula is updated with `brew upgrade gh`. A CLI installed by
another package manager is preserved and reported as skipped, while extension
and skill maintenance still runs. Homebrew must be on PATH for CLI maintenance.
The extension is installed with `gh extension install github/gh-stack` when
missing, otherwise updated with `gh extension upgrade gh-stack`. An extension
named `gh stack` from a different repository is preserved and reported as a failure.

Each user skill is refreshed with `gh skill install github/gh-stack gh-stack
--agent AGENT --scope user --force`, once for `codex` and once for `claude-code`.
This installs the latest released skill without prompting, including on machines
that lack the bootstrap installs. It affects these two user skills regardless of
the directory from which `daily-update` runs. See the
[GitHub CLI installation options](https://cli.github.com/manual/gh_skill_install).
Legacy `skills` lock entries named `gh-stack` are excluded from both the npm
updater and pruning so that only the GitHub CLI flow maintains these installs.
GitHub CLI, extension and each agent skill have independent results; failures
do not prevent remaining upkeep. GitHub downloads require an authenticated CLI
or `GH_TOKEN`; these flows never launch authentication or a browser themselves.

The run-once after-script `install-github-tools.sh` uses this same module after
chezmoi deploys it, installing missing CLI/extension and refreshing both skills.
An existing Homebrew CLI is upgraded during bootstrap if it lacks `gh skill`.
Failures and missing prerequisites leave bootstrap retryable on the next
`chezmoi apply`. Python 3.11+ is required for bootstrap as well as daily upkeep.

A Codex executable inside Homebrew's prefix is upgraded with Homebrew only when
its package database confirms the installed cask or formula. Personal projects
then run, followed by third-party maintenance and a stale scan.

Third-party updates use `skills@1.7.0 update NAME ... --global --yes` with an
explicit eligible list. An empty list never becomes a bulk update. Personal
collection identities and name collisions are excluded even when a checkout is
dirty or missing. Invalid lock entries or unreadable source inventories block
maintenance and pruning. Skills absent from the installer lock remain outside
legacy pruning, including dangling unowned links.

A lock-backed skill is stale when its installed directory is missing, its Claude
symlink is broken, or a successful upstream tree query shows that its name was
removed. Failed or unexpected API responses cannot authorize removal. `--prune`
moves installed directories into a unique dated cache trash directory and saves
the original lock file there before updating it. Collection sync remains
responsible for personal installs.

## CLI and results

`--remind`, `--status` and `--reset` use local state without reading project
configuration or invoking update commands. Shell startup stays offline.
`--stale` scans and caches stale skills; `--prune` performs recoverable removal.
`--run` is the default, `--install-missing` clones missing active-profile
inventory checkouts on `main` and runs their recipe while preserving existing,
dirty, occupied, and symlinked paths (compatible with `--run`, `--with`,
`--without`, and `--only`, and rejected on non-run modes), and `--help` lists
the options.

| Exit | Meaning |
| --- | --- |
| 0 | All requested work completed. |
| 2 | A step skipped or sync returned partial success, with no failures. |
| 1 | At least one step failed; independent steps were still attempted. |

Normal runs stamp the day even when a step fails, so reminders stay silent until
tomorrow. Configuration errors and interrupted runs do not stamp the day. Retry
intentionally after fixing failures; `--reset` restores the startup reminder.
The existing XDG cache stamp and stale cache locations remain compatible.

## Review, deployment and verification

Use a topic worktree and review every affected deployed target, including the
launcher, TOML file and each Python module:

```sh
chezmoi --source /absolute/task/worktree diff -- /absolute/deployed/target
python3 -B -m unittest discover -s tests -p 'test_daily_update*.py' -v
```

After merging into the configured source checkout (following the Tier 1 workflow
in `AGENTS.md`), deploy through `chezmoi-apply-unmodified` and verify each target
with `chezmoi diff -- /absolute/deployed/target`. Pulling or syncing unrelated
remote changes still requires an explicit request.

Tests use disposable homes, real Git/Just and local bare remotes, with contained
Codex, Claude, npm, GitHub and Homebrew substitutes. A real helper/chezmoi test
verifies deployment while preserving local edits and deletions. Configuration,
checkout guards, failure isolation, personal-source protection, reminders,
recoverable pruning and tool resolution are verified without live upgrades or
changes to installed skills.
