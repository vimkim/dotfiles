<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/readme/hero-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/readme/hero-light.svg">
    <img src="./assets/readme/hero-light.svg" width="100%" alt="vimkim/dotfiles: Linux dotfiles managed by chezmoi">
  </picture>
</p>

<p align="center"><strong>English</strong> · <a href="./README.ko.md">한국어</a></p>

Personal Linux dotfiles managed with [chezmoi](https://www.chezmoi.io/). The repository sets up Nushell, Zsh, Bash, terminal tools, custom Python and shell helpers in `~/.config/my-scripts/`, and shared configuration for Claude Code, Codex, and Gemini. For native Windows setups, see the sibling repository [vimkim/dotfiles-windows](https://github.com/vimkim/dotfiles-windows).

## How it works

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/readme/how-it-works-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/readme/how-it-works-light.svg">
    <img src="./assets/readme/how-it-works-light.svg" width="100%" alt="Architecture of vimkim/dotfiles showing chezmoi templates, ignore guards, bootstrap hooks, deployed shell and agent configs, and daily-update">
  </picture>
</p>

`chezmoi apply` renders templates with machine-local values from `~/.config/chezmoi/chezmoi.toml`, skips documentation, tests, and secret token directories listed in `.chezmoiignore`, and deploys shells, scripts, and agent configs into `$HOME`. One-time scripts in `.chezmoiscripts/` install companion tools such as `gh-stack`, Dirpick, `html-serve`, `herdr-next-to-current`, `my-git-utils`, and `shell-live-complete`. After setup, `daily-update` refreshes tracked checkouts, CLIs, and skills against `daily-update.toml` and `skills.json`.

## Quickstart

Install Homebrew prerequisites (on Ubuntu, install `curl` and `git` first), then install core tools and apply the repository:

```bash
brew install zsh chezmoi nushell git uv just python
chezmoi init --apply vimkim
```

Optional: install recommended interactive tools (`starship`, `atuin`, `carapace`) and Neovim dotfiles:

```bash
brew install starship atuin carapace
git clone https://github.com/vimkim/nvim "$HOME/.config/nvim"
```

<details>
<summary>Install Homebrew, Nix, or system packages first</summary>

On Ubuntu:

```bash
sudo apt install curl git
```

Install Homebrew:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv bash)"
```

On macOS, run `eval "$(/opt/homebrew/bin/brew shellenv bash)"` instead.

Alternative: Nix Package Manager (chezmoi enables `nix-command` and `flakes`):

```bash
sh <(curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install)
# or inside a container:
sh <(curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install) --no-daemon
. $HOME/.nix-profile/etc/profile.d/nix.sh
nix --extra-experimental-features nix-command --extra-experimental-features flakes profile install nixpkgs#chezmoi
```

Alternative `zsh` via system package manager:

```bash
sudo pacman -S zsh   # Arch
sudo dnf install zsh # Fedora, Rocky, CentOS
sudo apt install zsh # Ubuntu
```

</details>

Initialization installs GitHub CLI with Homebrew when `gh` is missing, adds the `github/gh-stack` extension, and installs its skill for Codex and Claude Code at user scope. GitHub downloads require authentication (`GH_BROWSER=echo gh auth login --hostname github.com --web` or `GH_TOKEN`). After fixing a failed install, rerun `chezmoi apply`.

## Updating on an existing machine

`chezmoi init --apply` only clones when the source directory does not exist yet. Pull and apply updates in one command:

```bash
chezmoi update
```

Or check changes before applying:

```bash
chezmoi git pull -- --autostash --rebase
chezmoi diff
chezmoi apply
```

To apply managed files and symlinks while skipping locally modified targets, run `chezmoi-apply-unmodified` (in `~/.config/my-scripts/bin`). Pass `--source` to target another checkout; see [usage and verification](docs/chezmoi-apply-unmodified.md).

### Shell login files and DeepTutor

Chezmoi manages `.bash_profile`, `.profile`, `.zshenv`, and Nushell's DeepTutor autoload file. Bash loads the shared `.profile` before `.bashrc`. The `uv` and Cargo env files are loaded only when present, and `~/.local/bin` is added without duplicating it in `PATH`.

Store a machine's DeepTutor runtime home in `~/.config/chezmoi/chezmoi.toml` (never commit it):

```toml
[data]
    deeptutorHome = "/path/to/deeptutor-home"
```

`.chezmoi.toml.tmpl` preserves an existing value during `chezmoi init` and also stores the opt-in `profiles.cubrid` boolean. Templates set `DEEPTUTOR_HOME` only when it is empty or absent and leave it alone when unset.

### Prerequisites for `config.nu`

`config.nu` skips any missing tool. Install these for prompt, history, and completions (without `carapace`, Tab completion for external commands does not work):

```bash
brew install eza fzf fd ripgrep lazygit delta mise direnv zoxide fastfetch diffnav
```

The terminal config uses Maple Mono. On Fedora, see [Installing Maple Mono Nerd Font](docs/maple-mono-nerd-font.md).

## Shell shortcuts and helpers

Interactive Bash and Zsh load `~/.config/my-scripts/shell/productivity.sh`. Nushell provides the same everyday shortcuts:

| Command | Behavior |
| --- | --- |
| `c`, `i` | Pick a directory with `dir-picker`, then list its contents (see [directory picker](docs/directory-picker.md)). |
| `c DIR` | Change directly to `DIR`, then list its contents. |
| `c [DIR] --query TEXT` | Browse `DIR` (current directory by default) with an initial name query. |
| `bm`, `bm NAME`, `ba`, `bd`, `bl` | Manage and jump to shared directory bookmarks (`dir-bookmark`; see [directory bookmarks](docs/directory-bookmark.md)). |
| `l`, `sl`, `ls-one-page` | Detailed `eza` grid within 70% of terminal height, newest first, including hidden files. |
| `ls-full`, `lsf` | Complete listing in the same order without a page limit. |
| `ll` | Detailed `eza` rows with owners and permissions. |
| `h`, `up`, `back` | Go to the parent or previous directory and list it. |
| `mc DIR` | Create a directory (including parents) and enter it. |
| `gr`, `gcd`, `pcd` | Go to the Git repository root and list it. |
| `cz` | Open zoxide's interactive directory picker (`zi`). |
| `ch` | Pick a previously visited directory from shared SQLite history. |
| `ch --forget`, `ch --delete`, `ch --prune` | Forget selected entries, move directories to trash after confirmation, or prune missing paths. |
| `chf`, `chd`, `chp`, `vh` | Shortcuts for forget, trash, prune, and viewing history. |
| `n`, `na` | Pick a Just recipe from `./justfile` or `~/.config/my-scripts/justfile`. |
| `nr` | Pick from `$MY_REMOTES/justfile` (defaults to `~/gh/my-remotes`). |
| `fp [QUERY]` | Print a selected file path using `file-picker.sh`. |
| `cf [QUERY]` | Enter the directory containing a selected file. |
| `vc [QUERY]` | Edit a selected file from the current directory. |
| `y` | Run Yazi and enter its exit directory. |
| `fzfm`, `fda`, `rgall` | Fuzzy finder, `fd` with hidden/ignored files, and `rg` with hidden/ignored files. |
| `conf`, `confd`, `mycub`, `nvimh` | Jump to configuration, CUBRID, or Neovim directories. |
| `lz`, `lj`, `lzd`, `v`, `py`, `sctl` | Lazygit, lazyjj, lazydocker, Neovim, Python 3, and `systemctl`. |
| `mysudo` | Run a command with `sudo` while resolving and preserving caller `PATH`. |
| `lzds`, `lzp`, `lzps` | Run `lazydocker` with `sudo`, system Podman socket, or both. |
| `ports [QUERY]` | Search listening TCP and bound UDP ports for all users (`--tcp`, `--udp`, `--no-sudo`). |
| `ports-tcp`, `ports-all` | TCP-only listing alias, or `somo`. |

`cd` remains the shell builtin; use `c` or `cl` to change directory and list. `l` and `c` share `ls-one-page`, which counts wrapped names and caps output (including the overflow notice pointing to `ls-full`/`lsf`) at 70% of terminal height. Pipes and redirection receive all entries. See [listing helper details](docs/ls-helper-family.md) for `ls-by-size`, `ls-by-name`, `ls-by-time`, `ls-by-extension`, `ls-tree`, `ls-dirs`, and `ls-files` (`--no-pager`, `--reverse`).

Directory history uses the shared Python `dir-history` command backed by SQLite under `${XDG_STATE_HOME:-$HOME/.local/state}/dir-history/`. See [directory history](docs/directory-history.md) for commands, migration, and reloading sessions. `ports` uses `sudo ss` for other users' PID and process metadata (or `--no-sudo`) and reads full titles from `/proc/PID/cmdline`. `mysudo` wraps `sudo-path`, forwarding leading `sudo` options and `VAR=VAL` assignments before `--`.

### Standalone CLI helpers

- `handoff-dir`: creates `.handoff/` and writes `*` to `.handoff/.gitignore`.
- `difpr <pr-url>`: runs `npx difit --pr <url> --no-open --host 192.168.4.2`.
- `prv <pr-url> [mode]`: opens a GitHub pull request diff with full file context in `nvim`, `diffnav`, or `delta`. See [prv](docs/prv.md).
- `gh-html <file-or-url>`: prints a rendered githack URL for a pushed file in a public GitHub repo (`--cdn` selects the host). See [gh-html](docs/gh-html.md).
- `html-serve`: serves the current directory with sortable Title, Created, and Modified headers (`--file`, `--port`), installed from `~/gh/docserve` via `just sync`. See [serve-html](docs/serve-html.md).
- `dirpick` / `dp`: terminal workbench installed from `~/gh/dirpick` into `~/.local/bin` (Git, Just, and Rust/Cargo required; `F7` switches Project root vs launch CWD). See [dirpick](docs/dirpick.md).
- `my-skill-check`: offline Python 3 check comparing `~/.agents/skills`, `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills`, and `${CODEX_HOME:-$HOME/.codex}/skills` against `~/.config/my-scripts/skills.json` (`--manifest`, `--capture`). Exit `0` matches, `1` reports drift/broken entries, `2` reports config/scan errors.

```bash
my-skill-check
my-skill-check --manifest /path/to/skills.json
my-skill-check --capture > /tmp/skills.json
```

## Tools, accounts, and daily upkeep

### Claude accounts sharing one config directory

`ai-login` and `ai` use the `/login` session; `ai0` through `ai9` use saved subscription tokens stored outside the chezmoi source in `~/.local/state/claude-accounts`. All share `~/.claude`.

- Register a slot in a normal shell: `claude-account add 0 --label personal --username you@example.com`.
- `ai-status` shows nicknames, usernames, credential states, and cached/live usage.
- `ai-best` picks the unrestricted saved account (`ai0`, `ai3`+) with the most available usage; `ai-round` rotates through unrestricted slots skipping readings below 20%.
- Restricted slots (`ai1`, `ai2`) require a 7-day fallback permit via `claude-account permit N`.
- `ai-agent` chooses between `ay` and `ai-round` by quota (blocking `-r`/`-c`; using `ai-round` for `-p`/`--print` after `--`).
- In Herdr, `herdr-new-tab-ai-best` and `herdr-new-workspace-ai-best` launch `ai-best` in a new tab or workspace.

Token sessions lose Remote Control and claude.ai connectors. See [claude-account](docs/claude-account.md).

### Daily AI-toolchain upkeep

`daily-update` (Python 3.11+, modules in `~/.config/my-scripts/daily_update/`) updates dotfiles, personal tools listed in `~/.config/my-scripts/daily-update.toml`, GitHub CLI, `gh-stack`, Codex, Claude Code, and globally installed agent skills. The opt-in `cubrid` profile runs only when `profiles.cubrid` is true in chezmoi data; `my-cubrid-skills` stays protected on every machine. See [daily-update](docs/daily-update.md).

```bash
daily-update                                    # run everything, report stale skills, mark today done
daily-update --install-missing                  # clone missing active-profile projects and install them
daily-update --dotfiles-only                    # fetch + ff-only merge, apply unchanged targets; no stamp
daily-update --config /path/to/projects.toml    # use another project inventory
daily-update --with cubrid                      # enable a disabled profile for this run
daily-update --without cubrid                   # skip an enabled profile for this run
daily-update --only cubrid                      # dotfiles + that profile only; no stamp
daily-update --status                           # show cached versions and today's stamp
daily-update --stale                            # list stale skills without modifying files
daily-update --prune                            # move stale skills into ~/.cache/daily-update/trash/
daily-update --reset                            # clear today's stamp so the reminder returns
```

Interactive `config.nu` and `.zshrc` call `daily-update --remind`, printing pending work until a run writes `~/.cache/daily-update.stamp`. The stamp records that a run happened, not that every step succeeded.

`daily-update --prune` removes only skills recorded in `~/.agents/.skill-lock.json` that are gone upstream, missing under `~/.agents/skills`, or have broken `~/.claude/skills` symlinks. Local collections such as `my-cubrid-skills` are never in the lock file and stay protected. `gh api` failures are never treated as empty repositories, and upgrades resolve `~/.local/bin` before the calling shell's `PATH`.

### WezTerm, Herdr, and optional desktop setup

- [WezTerm on Fedora KDE through Herdr](docs/wezterm-fedora.md) documents display-environment, XKB layout, and `dead_hamza` packaging notes.
- [Herdr attention navigation](docs/herdr-attention.md) documents `Alt+u`/`Alt+o` workspace attention navigation (`herdr-attention`) alongside `hc-*` / `hc-tui` helpers.
- [Herdr tab agent indicators](docs/herdr-tab-status.md) documents tab markers and updater controls.
- `Alt+C` creates a Space below the current one and `Alt+Shift+C` reorders Spaces using [`vimkim/herdr-next-to-current`](https://github.com/vimkim/herdr-next-to-current) (Python 3.11+ with `curses`, Herdr **0.9.3 or 0.9.5 server, protocol 22**).
- [Installing the Colemak Programmer Layout](docs/colemakp.md) covers the optional KDE Wayland XKB layout.

<details>
<summary>Optional: X11 forwarding, Nix packages, and legacy oh-my-zsh</summary>

```bash
sudo dnf install xauth   # or: sudo apt install xauth / sudo pacman -S xorg-xauth
```

In `/etc/ssh/sshd_config`:

```text
X11Forwarding yes
X11DisplayOffset 10
X11UseLocalhost yes
```

If using Nix, `my-nix-install.sh` installs extra packages. Legacy oh-my-zsh:

```bash
sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)"
mv .zshrc.pre-oh-my-zsh .zshrc
```

</details>

## Documentation

| Category | Guides |
| --- | --- |
| Chezmoi & agent configs | [chezmoi-apply-unmodified](docs/chezmoi-apply-unmodified.md) · [writable-agent-configs](docs/writable-agent-configs.md) · [claude-account](docs/claude-account.md) · [daily-update](docs/daily-update.md) |
| Navigation & listings | [directory-picker](docs/directory-picker.md) · [directory-bookmark](docs/directory-bookmark.md) · [directory-history](docs/directory-history.md) · [ls-helper-family](docs/ls-helper-family.md) · [dirpick](docs/dirpick.md) |
| GitHub & viewing | [prv](docs/prv.md) · [gh-html](docs/gh-html.md) · [serve-html](docs/serve-html.md) |
| Terminals & desktop | [herdr-attention](docs/herdr-attention.md) · [herdr-tab-status](docs/herdr-tab-status.md) · [wezterm-fedora](docs/wezterm-fedora.md) · [colemakp](docs/colemakp.md) · [maple-mono-nerd-font](docs/maple-mono-nerd-font.md) |
| Agent workflows | [domain](docs/agents/domain.md) · [issue-tracker](docs/agents/issue-tracker.md) · [triage-labels](docs/agents/triage-labels.md) |

## Development and license

Verification scripts live in `tests/` and run with Python's standard test runner, for example:

```bash
python3 -m unittest tests/test_daily_update.py tests/test_my_skill_check.py tests/test_chezmoi_apply_unmodified.py
```

The `How it works` diagram is generated from `assets/readme/source/how-it-works.json` with Archify:

```bash
node <archify>/bin/archify.mjs finalize architecture assets/readme/source/how-it-works.json /tmp/how-it-works.html --repo-root . --quality showcase --json
rm -f assets/readme/how-it-works-light.svg assets/readme/how-it-works-dark.svg
node <archify>/bin/export-svg.mjs /tmp/how-it-works.html assets/readme/how-it-works-light.svg light
node <archify>/bin/export-svg.mjs /tmp/how-it-works.html assets/readme/how-it-works-dark.svg dark
```

This repository has no `LICENSE` file; all rights remain with the repository author.
