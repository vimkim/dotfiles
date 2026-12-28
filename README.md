# vimkim's dotfiles

A reminder of how to set up my dotfiles on a new machine.

## Step 1: Install Homebrew

Prerequisite on Ubuntu (e.g. a fresh Docker container) — the Homebrew installer needs `curl` and `git`:

```bash
sudo apt install curl git
```

Follow the instructions at <https://brew.sh/>:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
```

After installing, if you want to use brew one time only (without polluting your rc files), load it into the current shell (Linux):

```bash
eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv bash)"
```

> On macOS, use `eval "$(/opt/homebrew/bin/brew shellenv bash)"` instead.

<details>
<summary>Alternative: Nix Package Manager</summary>

```bash
sh <(curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install)
```

or,

```bash
sh <(curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install) --no-daemon
```

> personal choice, especially inside a container

```bash
. $HOME/.nix-profile/etc/profile.d/nix.sh
```

Note: nix-command and flakes are automatically enabled with chezmoi apply.

</details>

## Step 2: Install zsh, chezmoi, and nushell, then apply dotfiles

```bash
brew install zsh chezmoi nushell
```

> Note: the package is `nushell`, not `nu`.

<details>
<summary>Alternative: zsh via system package manager</summary>

#### Arch

```bash
sudo pacman -S zsh
```

#### RHEL (Fedora, Rocky, CentOS)

```bash
sudo dnf install zsh
```

#### Ubuntu

```bash
sudo apt install zsh
```

</details>

<details>
<summary>Alternative: chezmoi via Nix</summary>

```bash
nix --extra-experimental-features nix-command --extra-experimental-features flakes profile install nixpkgs#chezmoi
```

</details>

The tool installers also require Git, `uv`, `just`, and Python 3.11+ on PATH:

```bash
brew install git uv just python
```

Then apply:

```bash
# github handle after --apply
chezmoi init --apply vimkim
```

Initialization installs GitHub CLI with Homebrew when `gh` is missing, installs
the `github/gh-stack` extension, and installs its skill for both Codex and Claude
Code at user scope. Homebrew and Python 3.11+ must be on PATH. GitHub downloads
require authentication: use
`GH_BROWSER=echo gh auth login --hostname github.com --web` and open the printed
URL on your local machine, or provide `GH_TOKEN`. After fixing a
failed installation, rerun `chezmoi apply` to retry.

### Updating on an existing machine

`chezmoi init --apply` only clones when the source directory does not exist
yet; it does not pull remote updates. To sync a patch made on another machine,
either pull-and-apply in one step:

```bash
chezmoi update
```

or, when the machine might have local edits worth checking first:

```bash
chezmoi git pull -- --autostash --rebase   # just pull the source repo
chezmoi diff                               # see what apply would change
chezmoi apply                              # apply when happy
```

### Shell login files and DeepTutor

Chezmoi manages `.bash_profile`, `.profile`, `.zshenv`, and Nushell's DeepTutor
autoload file. Bash loads the shared `.profile` before `.bashrc`. The uv and
Cargo installer environment files are loaded only when present, and the user
command directory is added without duplicating it in `PATH`.

Keep a machine's DeepTutor runtime home in the local chezmoi configuration,
normally `~/.config/chezmoi/chezmoi.toml`:

```toml
[data]
    deeptutorHome = "/path/to/deeptutor-home"
```

Use the existing runtime home to retain model settings, provider login, and
learning data. This value is local to the machine; do not commit it. The
configuration template preserves an existing value during `chezmoi init`.
Other machines leave it unset until DeepTutor is configured there.

The shell templates set `DEEPTUTOR_HOME` only when it is empty or absent.
An explicit environment override keeps its value. With no `deeptutorHome` data,
the generated files leave the variable alone. These files do not install
DeepTutor, create its runtime home, or change `TMPDIR`.

### Prerequisites for config.nu

None of these are hard requirements — config.nu quietly skips every tool that
is not installed. Recommended for the interactive experience (prompt, history,
completions; without carapace, Tab-completion for external commands does not
work):

```bash
brew install starship atuin carapace
```

<details>
<summary>Optional tools</summary>

Optional tools used by aliases and helper commands (e.g. eza for `l`,
fzf/fd/ripgrep for the pickers, lazygit for `lz`, delta as the git/lazygit
pager):

```bash
brew install eza fzf fd ripgrep lazygit delta
```

Misc dependencies:

```bash
brew install mise direnv zoxide fastfetch diffnav
```

The terminal configuration uses Maple Mono. On Fedora, follow
[Installing Maple Mono Nerd Font](docs/maple-mono-nerd-font.md).

</details>

### Shared shell shortcuts

Interactive Bash and Zsh load `~/.config/my-scripts/shell/productivity.sh`.
These everyday shortcuts also exist in Nushell:

| Command | Behavior |
| --- | --- |
| `c`, `i` | Pick a directory with `dir-picker`, then list its contents. |
| `c DIR` | Change directly to DIR, then list its contents. |
| `c [DIR] --query TEXT` | Browse DIR (current directory by default) with an initial name query. |
| `l`, `sl`, `ls-one-page` | Detailed eza grid within 70% of the terminal height, most recently modified first, including hidden files. |
| `ls-full`, `lsf` | Complete listing in the same order, using an eza grid in terminals, without a page limit. |
| `ll` | Detailed eza rows with owners and permissions. |
| `h`, `up`, `back` | Go to the parent or previous directory and list it. |
| `mc DIR` | Create a directory, including parents, and enter it. |
| `gr`, `gcd`, `pcd` | Go to the Git repository root and list it. |
| `cz` | Open zoxide's interactive directory picker (`zi`). |
| `ch` | Pick a previously visited directory from the shared directory history. |
| `ch --forget`, `ch --delete`, `ch --prune` | Forget selected entries, confirm moving selected directories to trash, or prune missing paths. |
| `chf`, `chd`, `chp`, `vh` | Shortcuts for forget, trash, prune, and viewing history. |
| `n`, `na` | Pick a Just recipe from `./justfile` or `~/.config/my-scripts/justfile`. |
| `nr` | Pick from `$MY_REMOTES/justfile` (`MY_REMOTES` defaults to `~/gh/my-remotes`). |
| `fp [QUERY]` | Print a selected file's path using `file-picker.sh`. |
| `cf [QUERY]` | Enter the directory containing a selected file. |
| `vc [QUERY]` | Edit a selected file from the current directory. |
| `y` | Run Yazi and enter its exit directory. |
| `fzfm`, `fda`, `rgall` | Fuzzy finder, fd including hidden/ignored files, and ripgrep including hidden/ignored files. |
| `conf`, `confd`, `mycub`, `nvimh` | Jump to configuration, CUBRID, or Neovim directories. |
| `lz`, `lj`, `lzd`, `v`, `py`, `sctl` | Lazygit, lazyjj, lazydocker, Neovim, Python 3, and systemctl. |
| `mysudo` | Run a command with sudo while resolving it from and preserving the caller's `PATH`. |
| `lzds` | `sudo-path lazydocker`: run lazydocker with sudo. |
| `lzp` | `lazydocker-with-podman`: use the system Podman socket without sudo. |
| `lzps` | `sudo-path lazydocker-with-podman`: use the system Podman socket with sudo. |
| `ports [QUERY]` | Search listening TCP and bound UDP ports for all users; supports `--tcp` and `--udp`. |
| `ports-tcp`, `ports-all` | TCP-only port listing alias, or somo. |

`ports` is a CLI symlink in `~/.config/my-scripts/bin`. Run `ports 8443` to
search for that port. Socket collection uses `sudo ss` to show PID and
application details for other users' processes, prompting for your sudo password
when needed. The picker runs as your normal user. Use `ports --no-sudo` to
collect without elevation. A `-` in the PID or application column means process
metadata remains unavailable; the socket is still listed.

The application column reads the full process title from `/proc/PID/cmdline`
instead of the 15-byte name reported by `ss`. It displays only the first
command-line field, including titles set by applications, without command
arguments. Unreadable or empty titles fall back to the name from `ss`.

`cd` stays the shell builtin; use `c` or `cl` for change-and-list navigation.
In Nushell, Bash, and Zsh, `c` and `l` share the `ls-one-page` helper.
It uses eza when available and sorts files and directories together before
limiting output. The newest entries fill multiple columns when they fit,
reading down each column before the next. Narrow terminals use a single column.
It accounts for wrapped names and limits the listing and any
overflow notice to 70% of the terminal height, rounded down to whole rows.
Omitted entries produce this notice:
`... 700 entries skipped. Run ls-full or lsf to view all.`
The count includes omitted files, directories, and symlinks.
Use `ls-full [PATH ...]` or `lsf [PATH ...]` for the complete listing.
Pipes and redirection also receive all entries.
See [listing helper details](docs/ls-helper-family.md).

`l` and `ll` fall back to system `ls` when eza is unavailable. Pickers require
the existing managed `dir-picker` / `file-picker.sh` commands and their
dependencies (Python 3, fzf, and, for files, fd/eza). Cancelling a picker leaves
the current directory unchanged. Other shortcuts require their named tools;
they do not install them during shell startup.

`mysudo` (symlink to `sudo-path`) resolves an external executable from the
caller's `PATH`, then passes its absolute path and the caller's `PATH` to sudo.
Leading `sudo` options (such as `-E` or `-u`) and `VAR=VAL` environment
assignments are forwarded to sudo before `--`, while preserving `PATH` lets
wrapper scripts find their child commands after sudo starts them. It also
accepts explicit executable paths and forwards all command arguments and the
exit status. It requires only `sh` and sudo, with no Nix or Homebrew dependency.

`lazydocker-with-podman` sets `DOCKER_HOST=unix:///run/podman/podman.sock` and
executes lazydocker. It does not request sudo itself. The `lzd`, `lzds`, `lzp`,
and `lzps` aliases are available in Bash, Zsh, and Nushell; their `s` suffix
selects sudo. The retired `lzps` executable is removed by chezmoi.

The Just pickers prepare an editable command: Zsh preloads the next prompt;
Bash opens a `Run:` Readline prompt where Enter runs the command and records it
in history. Noninteractive Bash prints the prepared command. They use the existing
`just-pick-and-print.nu` helper and require Nushell, Just, and fzf.
Directory history uses the shared Python `dir-history` command and a SQLite
database under `${XDG_STATE_HOME:-$HOME/.local/state}/dir-history/`. Bash records
directory changes before each prompt; Zsh and Nushell record them on directory
changes. The existing JSON history is imported once and left unchanged.
See [directory history](docs/directory-history.md) for commands, concurrency,
migration, and reloading existing sessions.

### Listing helpers

`ls-by-size`, `ls-by-name`, and `ls-by-time` provide detailed eza listings sorted
largest first, alphabetically, and newest first. `ls-by-extension`, `ls-tree`,
`ls-dirs`, and `ls-files` add extension sorting, a two-level tree, and filtered
views. All include hidden entries and accept paths and eza options.

In a terminal, long output opens in less; short output stays visible. Use
`--no-pager` to print directly and `--reverse` to reverse the default order.
Pipes and redirected output bypass paging. These Python 3 scripts work in
Nushell, Bash, and Zsh; see [usage and verification](docs/ls-helper-family.md).

### Handoff directory

Run `handoff-dir` to create `.handoff/` in the current directory and write `*`
to `.handoff/.gitignore`, ignoring everything inside. The Python 3 command lives
in `~/.config/my-scripts/bin`; running it again preserves the directory's other
contents and rewrites its `.gitignore`.
It reports `Created: .handoff/` or `Already exists: .handoff/` after completing
successfully.

### Apply dotfiles while preserving local changes

`chezmoi-apply-unmodified` (in `~/.config/my-scripts/bin`) applies managed files
and symlinks while reporting locally changed targets as successful skips.
Run it without arguments to use chezmoi's configured source checkout; `--source`
selects a different checkout. See [usage and verification](docs/chezmoi-apply-unmodified.md).

### View a pull request with difit

Run `difpr https://github.com/CUBRID/cubrid/pull/8299` to view a pull request
with difit. The wrapper runs `npx difit --pr <url> --no-open --host 192.168.4.2`,
so the server listens on that address without opening a browser.
It requires Node.js and `npx` and lives in `~/.local/bin`.

### Share HTML from GitHub

Run `gh-html /path/to/repository/report.html` to print a rendered githack URL.
It infers the GitHub remote, repository path, and current commit from a local
file, or converts a GitHub blob/raw URL directly. `--cdn` selects the CDN host.
The file must already be committed and pushed to a public GitHub repository.
The Python 3 command lives in `~/.config/my-scripts/bin`; see
[usage and verification](docs/gh-html.md).

### HTML review from a remote server

Run `html-serve` from any directory to serve it until Ctrl+C. It shows a directory
listing with clickable Title, Created, and Modified column headers. Add `--file review.html` to
link directly to an HTML file, or `--port 8080` to choose a port.
The standalone project in `~/gh/html-serve` installs the command with
`just sync`. It prefers memorable four-digit free ports and prints Tailscale/VPN
and LAN links for opening from your PC. Bootstrap and `daily-update` maintain
the installation; old script paths forward to it. See [usage and verification](docs/serve-html.md).

### Dirpick

Chezmoi installs [Dirpick](https://github.com/vimkim/dirpick) from `~/gh/dirpick`
into `~/.local/bin`, which Bash, Zsh, and Nushell already include on PATH.
Git, Just, and a current Rust/Cargo toolchain are prerequisites. The first
`chezmoi init --apply` installs it once. `daily-update` maintains the installation
through the checkout's `just sync` recipe.

Run `dirpick` to open the terminal workbench. In Nushell, run `dp` to also change
the shell directory with Ctrl-G. The default scope is Project root. F7 switches
between Project root and the launch CWD. See [installation and updates](docs/dirpick.md).

### Compare installed skills across computers

Run `my-skill-check` after applying these dotfiles on another computer. It compares
installed user skills with `~/.config/my-scripts/skills.json` and reports missing,
extra, and broken entries by skill name and location. It uses Python 3 and its
standard library, stays offline, and leaves files unchanged.

```bash
my-skill-check
my-skill-check --manifest /path/to/skills.json
my-skill-check --capture > /tmp/skills.json
```

The inventory records direct skill directories in `~/.agents/skills`,
`${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills`, and
`${CODEX_HOME:-$HOME/.codex}/skills`. Each directory needs a readable `SKILL.md`.
The checker preserves separate locations for shared skills and Claude symlinks,
so a missing Claude link is reported even when its shared skill still exists.
Hidden directories, nested collections, the `synced` container, bundled skills,
and plugin caches are excluded. Skill contents and versions are outside this check.

Exit code `0` means every location matches, `1` means differences or broken
entries, and `2` means invalid configuration or a scan failure. A missing skills
root counts as empty. An unreadable root or skill file fails the scan.
`--capture` prints sorted JSON and refuses broken entries. Configuration defaults
to `${XDG_CONFIG_HOME:-$HOME/.config}/my-scripts/skills.json`, with a relative
`XDG_CONFIG_HOME` treated as unset.

To change the saved inventory, capture it into `/tmp/skills.json` on the computer
with your intended skill collection. Review it against
`private_dot_config/my-scripts/skills.json` in your task checkout, then copy the
reviewed file into that source path. Commit, merge, and deploy through the normal
chezmoi workflow. Keep the deployed inventory unchanged until deployment.
`daily-update` maintains installations independently of this saved list.

### Claude accounts that share one config directory

`ai-login` and `ai` use the login stored by `/login`. `ai0` through `ai9` use saved
subscription tokens. All accounts share `~/.claude`. The shortcuts are on `PATH`
and work as commands for new Herdr tabs. Add your personal token with
`claude-account add 0 --label personal --username you@example.com`.
The command runs `claude setup-token` and saves the token outside the chezmoi
source in `~/.local/state/claude-accounts`. Run setup in a normal shell.
`ai-status` shows every account's nickname, username, credential state, and
available usage, including cached readings for saved tokens.
`ai-best` compares unrestricted saved accounts (`ai0`, `ai3`, and up) by
available usage first and starts Claude in the current terminal (forwarding
prompts, `-r`, and `-c` directly without `--`). `ai-round`
rotates through unrestricted saved accounts first, skipping any with a current
reading below 20%. Both pickers, and `ai-agent`, leave `ai-login` for launches
by name, and keep restricted slots (`ai1`, `ai2`) out unless granted a
temporary 7-day fallback permit with `claude-account permit N`. `ai-agent`
chooses between `ay` and `ai-round` by quota (preferring `ay` over fallback
slots) and accepts positional prompts without `--` (translating them to `-i`
for `ay`), while blocking `-r`/`-c` because sessions are backend-specific.
With `-p` or `--print` after `--`, it runs `ai-round` only, because
`ay` does not support script mode. In Herdr, use
`herdr-new-tab-ai-best` or `herdr-new-workspace-ai-best` to run `ai-best` in a
new tab or workspace.
Token sessions lose Remote Control and claude.ai connectors. See
[usage and limits](docs/claude-account.md).

### Daily AI-toolchain upkeep

`daily-update` (Python 3.11+, in `~/.config/my-scripts/bin`) updates dotfiles,
personal tools including Dirpick, GitHub CLI, gh-stack, Codex, Claude Code, and
globally installed agent skills. Feature modules live in
`~/.config/my-scripts/daily_update/`. Personal
GitHub checkouts are listed in `~/.config/my-scripts/daily-update.toml`; add or
reorder projects there. Each checkout is refreshed before its `just sync` recipe
runs. The `my-cubrid` entry refreshes and installs `daily-update-cubrid`, then
runs CUBRID upkeep, including `my-cubrid-skills` and `cubrid-tc-chronicle`.
That entry belongs to the opt-in `cubrid` profile: it runs only on machines
where `chezmoi init` recorded "Enable the cubrid profile" as true.
The protection-only `my-cubrid-skills` entry stays protected on every machine.
See [configuration and refresh policy](docs/daily-update.md).

```bash
daily-update            # run everything, report stale skills, mark today done
daily-update --install-missing  # also clone missing active-profile projects and install them
daily-update --dotfiles-only  # fetch + ff-only merge, then apply unchanged targets; no daily stamp
daily-update --config /path/to/projects.toml  # use another project inventory
daily-update --with cubrid     # also upkeep a disabled profile, this run only
daily-update --without cubrid  # skip an enabled profile, this run only
daily-update --only cubrid     # dotfiles + that profile only; no daily stamp
daily-update --status   # show cached versions and whether today is done
daily-update --stale    # list stale skills, changing nothing
daily-update --prune    # delete the stale skills that --stale listed
daily-update --reset    # clear today's mark so the reminder comes back
```

Both `config.nu` and `.zshrc` call `daily-update --remind` at the end of
interactive startup. That prints a pending block on *every* new shell and keeps
printing until `daily-update` actually runs; the run writes today's date to
`~/.cache/daily-update.stamp`, which silences the reminder for the rest of the
calendar day. Seeing the reminder never dismisses it, which is the difference
from the PR digest above.

The stamp records that a run happened, not that every step succeeded. A failed
step is listed at the end of the run and left for a deliberate re-run, so a
network blip cannot trap the reminder in a loop.

The gh-stack skills are refreshed explicitly for each agent with `gh skill
install github/gh-stack gh-stack --agent AGENT --scope user --force`. This
replaces the previous release without prompting and also repairs missing installs.
The extension uses `gh extension upgrade gh-stack`; Homebrew-managed GitHub CLI
uses `brew upgrade gh`. Other GitHub CLI installations are preserved and reported
as skipped for CLI upgrades; their extensions and skills are still maintained.

Other third-party skills come from the `skills` CLI and are tracked in
`~/.agents/.skill-lock.json`.
Because `~/.claude/skills/*` symlinks into `~/.agents/skills`, the single
filtered third-party skill update covers both Claude Code and Codex; personal
collections reconcile through their own `just sync` recipes.

#### Pruning stale skills

`skills update` never removes anything, and the CLI has no prune command, so a
skill deleted from its source repository stays installed and active forever.
Each run therefore reports what has gone stale and points at `--prune`. The
startup reminder then names those skills, reading them from cache so it stays
offline and fast; past eight names it summarises the remainder as a count.

A skill is stale only if the lock file claims it *and* one of these holds:

- it no longer exists in its source repository,
- its directory under `~/.agents/skills` is gone, or
- its `~/.claude/skills` symlink is broken.

Everything else is left alone. This matters because the lock file records only
GitHub-sourced installs: the whole `my-cubrid-skills` collection is installed
from a local path and never appears in it, so treating the lock as an allowlist
would delete every personal skill. Names present in `~/gh/my-cubrid-skills` are
additionally protected even if a source repo later publishes the same name.

Two failure modes are guarded explicitly. A `gh` failure is never read as "the
repository is empty", and because `gh api` prints its 404 body to stdout, the
upstream list is accepted only when the command succeeds *and* every line looks
like a bare directory name. `--prune` moves what it removes into
`~/.cache/daily-update/trash/<timestamp>/`, with a copy of the lock file, rather
than deleting outright.

Upgrades always resolve `~/.local/bin` first rather than trusting the calling
shell's PATH, because the two disagree on this host: zsh finds a mise-managed
npm `codex` and a stale root-owned `/usr/bin/claude` (npm global, 2.0.25) that
the nushell login shell never sees. Without the pin, running `daily-update`
from zsh would upgrade a different install than the one you actually use.

### WezTerm on Fedora KDE through Herdr

The display-environment, XKB layout, and `dead_hamza` packaging diagnosis is
recorded in [WezTerm on Fedora KDE through Herdr](docs/wezterm-fedora.md),
including verification and rollback commands.

For Herdr's tab agent markers and updater controls, see
[Herdr tab agent indicators](docs/herdr-tab-status.md).

Alt+C creates a Space immediately below the current one; Alt+Shift+C opens the
numbered Space reorder popup. Both use
[`vimkim/herdr-next-to-current`](https://github.com/vimkim/herdr-next-to-current),
which chezmoi clones into `~/gh/herdr-next-to-current` and installs with
`just sync`. `daily-update` refreshes that checkout alongside `my-git-utils`.

These shortcuts require Linux/WSL, Python 3.11+ with `curses`, and a Herdr
**0.9.3 server using protocol 22**. There are no third-party Python runtime
dependencies. `uv` selects a compatible Python during installation; the installer
checks that installed interpreter, rather than the system `python3`.
Missing Git, `uv`, or `just`, failed installation, or an unusable Python runtime
produces an error and leaves installation eligible to retry with `chezmoi apply`.
Missing Herdr, an unreadable version, or a different installed Herdr version
produces a warning without blocking the other dotfiles. The helper also checks
the actual server version and protocol when a shortcut runs. The installer runs
once per script revision; it does not check dependencies at every shell startup.

### Optional: Install the Colemak programmer layout

The KDE Wayland configuration includes a standalone Colemak layout with
programming symbols on the unshifted number row. Follow
[Installing the Colemak Programmer Layout](docs/colemakp.md) to validate and
apply it without shadowing the system US XKB symbols file.

<details>
<summary>Optional Step: Install oh-my-zsh</summary>

I now use nushell instead, by the way.

```bash
sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)"
mv .zshrc.pre-oh-my-zsh .zshrc
```

</details>

<details>
<summary>Optional Step: Other nix packages</summary>

Only if you installed Nix. This might take some time and disk spaces.

```bash
my-nix-install.sh
```

</details>

## Step 3: Install nvim dotfiles

```bash
cd $HOME/.config
git clone https://github.com/vimkim/nvim
```

## Step 4: X11 Forwarding

```bash
sudo dnf install xauth
sudo apt install xauth
sudo pacman -S xorg-xauth
```

```bash
# /etc/ssh/sshd_config
X11Forwarding yes
X11DisplayOffset 10
X11UseLocalhost yes
```

## Daily tool and personal collection upkeep

See [daily-update](docs/daily-update.md) for refresh policy, partial results,
third-party boundaries, and isolated verification.
