# config.nu
#
# Installed by:
# version = "0.104.0"
#
# This file is used to override default Nushell settings, define
# (or import) custom commands, or run any other startup tasks.
# See https://www.nushell.sh/book/configuration.html
#
# This file is loaded after env.nu and before login.nu
#
# You can open this file in your default editor using:
# config nu
#
# See `help config nu` for more options
#
# You can remove these comments if you want or leave
# them for future reference.

# source ~/.config/nushell/zshrc.nu
# source ~/.config/nushell/zalias.nu

use std "path add"
# Merge inherited "dir/" and "dir" entries. Add entries below without a trailing
# slash: `path add` and the other shells compare them as plain strings.
$env.PATH = ($env.PATH | split row (char esep) | str trim --right --char '/' | uniq)
path add /nix/var/nix/profiles/default/bin
path add ~/.nix-profile/bin
path add /home/linuxbrew/.linuxbrew/bin
path add ~/.config/my-scripts/bin
path add ~/my-cubrid/bin
path add ~/mybin
path add ~/.local/bin
path add /opt/bison-3.0.5/bin
path add ~/.cargo/bin

# Keep mise from snapshotting project-local PATH entries managed by direnv.
# Shims resolve the configured tool version without rewriting PATH on each
# prompt or directory change.
let mise_shims = ($env.HOME | path join ".local/share/mise/shims")
if ($mise_shims | path exists) {
  path add $mise_shims
}

# In SSH sessions, keep X11 forwarding available while preventing browser-open
# helpers from launching a local GUI browser.
if (($env.SSH_CONNECTION? | is-not-empty) or ($env.SSH_CLIENT? | is-not-empty) or ($env.SSH_TTY? | is-not-empty)) {
  $env.BROWSER = ($env.HOME | path join ".local/bin/no-browser")
  $env.CLAUDE_CODE_ARTIFACT_AUTO_OPEN = "0"
}

if (sys host | get name | str lowercase | str contains 'fedora') and ('/usr/lib64/ccache' | path exists) {
  path add /usr/lib64/ccache
  $env.LANG = 'en_US.utf8'
}

if (sys host | get name | str lowercase | str contains 'rocky') {
  $env.LANG = 'en_US.UTF-8'
  echo $env.LANG
}

if (sys host | get name | str lowercase | str contains 'rocky') and ('/usr/lib64/ccache' | path exists) {
  # path add /usr/lib64/ccache
}

if (sys host | get name | str lowercase | str contains 'arch') and ('/usr/lib/ccache/bin' | path exists) {
  # path add /usr/lib/ccache/bin
}

if (sys host | get name | str lowercase | str contains 'rocky') and (sys host | get os_version | str contains '8') {
  $env.NIX_SSL_CERT_FILE = '/etc/ssl/certs/ca-bundle.crt'
}

if ($env.WT_SESSION? | is-not-empty) {
  $env.TERM = "xterm-256color"
}

$env.SYSTEMD_EDITOR = 'nvim'

# `source` and `use` resolve their arguments while this file is parsed.  Select
# either an existing file or `null` at parse time; both keywords treat `null`
# as a no-op.
const atuin_init = if ('~/.local/share/atuin/init.nu' | path expand | path exists) {
  '~/.local/share/atuin/init.nu'
} else {
  null
}
source $atuin_init

const zoxide_init = if ('~/.zoxide.nu' | path expand | path exists) {
  '~/.zoxide.nu'
} else {
  null
}
source $zoxide_init

const eza_init = if (($nu.default-config-dir | path join 'eza.nu') | path exists) {
  ($nu.default-config-dir | path join 'eza.nu')
} else {
  null
}
source $eza_init

let os_name = (sys host | get name)
if $os_name == "Arch Linux" {
  source ~/.config/nushell/archlinux.nu
}

source ~/.config/nushell/alias.nu
source ~/.config/nushell/clip.nu
source ~/.config/nushell/file-picker.nu
source ~/.config/nushell/dir-history.nu
const dirpick_module = if ('~/.config/nushell/dirpick.nu' | path expand | path exists) {
  '~/.config/nushell/dirpick.nu'
} else {
  null
}
use $dirpick_module *
const my_cubrid_aliases = if ('~/my-cubrid/aliases.nu' | path expand | path exists) {
  '~/my-cubrid/aliases.nu'
} else {
  null
}
source $my_cubrid_aliases
source ~/.config/nushell/completions.nu
source ~/.config/nushell/zellij.nu

const cargo_env = if ('~/.cargo/env.nu' | path expand | path exists) {
  '~/.cargo/env.nu'
} else {
  null
}
source $cargo_env
if (which cargo | is-empty) {
  print --stderr "warning: cargo is not available; install Rust and Cargo with rustup: https://rustup.rs"
}

# wezterm fix: https://github.com/nushell/nushell/issues/5585
# no need for wezterm nightly build after 2025
$env.config.shell_integration.osc133 = false

$env.config.rm.always_trash = true

$env.config.show_banner = false

# completion config lives in completions.nu (carapace external completer)

###############################################################################
# Topiary
###############################################################################
# Set environment variables according to the path of the clone
$env.XDG_CONFIG_HOME = $env.XDG_CONFIG_HOME? | default ($env.HOME | path join .config)
$env.TOPIARY_CONFIG_FILE = ($env.XDG_CONFIG_HOME | path join topiary languages.ncl)
$env.TOPIARY_LANGUAGE_DIR = ($env.XDG_CONFIG_HOME | path join topiary languages)

###############################################################################
# direnv
###############################################################################
# https://github.com/nushell/nushell.github.io/pull/1878

use std/config *

$env.DIRENV_FROZEN = "0"

def --env direnv-freeze [directory?: path] {
  if (which direnv | is-empty) { return }

  let target = if $directory == null {
    $env.PWD
  } else {
    $directory | path expand
  }

  let direnv_exports = do {
    cd $target
    direnv export json
  }

  $direnv_exports | from json | default {} | load-env
  $env.PATH = do (env-conversions).path.from_string $env.PATH
  $env.DIRENV_FROZEN = "1"
  print $"direnv: frozen from ($target) — pre_prompt hook will skip until thaw"
}

# Keep this in Nushell: a just recipe cannot export its environment to its parent.
alias direnv-freeze-cubrid-select = do --env {
  let selection = (
    glob ($nu.home-dir | path join "gh/cb/*")
    | where { |entry| ($entry | path type) == dir }
    | sort
    | str join (char nl)
    | fzf --height 60% --reverse
    | complete
  )
  let selected = ($selection.stdout | str trim)

  if ($selected | is-not-empty) {
    direnv-freeze $selected
  }
}

def --env direnv-thaw [] {
  $env.DIRENV_FROZEN = "0"
  print "direnv: thawed — pre_prompt hook re-enabled"
}

$env.config.hooks.pre_prompt ++= [
  {||
    if ($env.DIRENV_FROZEN? == "1") { return }
    if (which direnv | is-empty) {
      # If direnv isn't installed, do nothing
      return
    }

    direnv export json | from json | default {} | load-env
    # If direnv changes the PATH, it will become a string and we need to re-convert it to a list
    $env.PATH = do (env-conversions).path.from_string $env.PATH
  }
]

###############################################################################
# misc
###############################################################################

$env.config.hooks.env_change.PWD = (
  $env.config.hooks.env_change.PWD | append {|before after|
    zellij-update-tabname-git
  }
)

$env.EDITOR = 'nvim'
$env.config.buffer_editor = 'nvim-nu.sh' # at ~/.config/my-scripts/bin
export-env { $env.MAKEFLAGS = $"-j(nproc)" }
$env.CMAKE_EXPORT_COMPILE_COMMANDS = 'ON'

if (which sccache | is-not-empty) {
  export-env {
    $env.RUSTC_WRAPPER = 'sccache'
    # $env.CC = 'sccache cc'
    # $env.CXX = 'sccache cpp'
  }
}

###############################################################################
# Zellij
###############################################################################

# https://www.grailbox.com/2023/07/autostart-zellij-in-nushell/
# $env.ZELLIJ_AUTO_ATTACH = 'true'

def start_zellij [] {
  if 'ZELLIJ' not-in ($env | columns) {
    if 'ZELLIJ_AUTO_ATTACH' in ($env | columns) and $env.ZELLIJ_AUTO_ATTACH == 'true' {
      ~/.config/my-scripts/bin/zellij-attach-or-new.sh
    } else {
      zellij
    }

    if 'ZELLIJ_AUTO_EXIT' in ($env | columns) and $env.ZELLIJ_AUTO_EXIT == 'true' {
      exit
    }
  }
}

# start_zellij

###############################################################################
# Starship
###############################################################################
mkdir ($nu.data-dir | path join "vendor/autoload")

# `tty` exits 1 off a terminal (nu -c with stdin redirected); that must not
# abort the whole config, so a failed probe just means "not a console".
let tty_probe = (^tty | complete)
let tty_name = if $tty_probe.exit_code == 0 { $tty_probe.stdout | str trim } else { "" }

if ($tty_name | str starts-with "/dev/tty") {
    $env.STARSHIP_CONFIG = $"($env.HOME)/.config/starship-console.toml"
}

if (which starship | is-not-empty) {
    ^starship init nu | save -f ($nu.data-dir | path join "vendor/autoload/starship.nu")
}

###############################################################################
# Wayland WSLg wl-copy & wl-paste fix for Neovim
###############################################################################

export-env {
  # Detect if we're running inside WSL
  if ($env.WSL_DISTRO_NAME? | is-not-empty) or (sys host | get name | str contains 'Microsoft') {
    # Wayland/WSLg environment variables
    $env.WAYLAND_DISPLAY = "wayland-0"
    $env.DISPLAY = ":0"
    $env.XDG_RUNTIME_DIR = "/mnt/wslg/runtime-dir"
    $env.PULSE_SERVER = "/mnt/wslg/PulseServer"
  }
}

###############################################################################
# USERPROFILE for Claude Code on WSL
###############################################################################
# Workaround for https://github.com/anthropics/claude-code/issues/29672
# Claude Code fails to open on WSL when USERPROFILE is not set to the Windows
# home path. wslpath -w ~ converts the Linux home to a Windows-style path.

if (which wslpath | is-not-empty) {
  $env.USERPROFILE = (wslpath -w ~ | str trim)
}

###############################################################################
# Shell Startup Decoration
###############################################################################

if ("CLAUDE" not-in $env) and (which fastfetch | is-not-empty) {
  fastfetch
}

# let host = (sys host | get hostname)
# let shell = $env.SHELL
# let ip_a = (hostname --ip-addresses)
# let disp = $env.DISPLAY? | default "unset"

# print $"╔══════════════════════════════╗
# ║   DISPLAY → ($disp)
# ║   SHLVL → ($env.SHLVL)
# ╚══════════════════════════════╝"

if ("CLAUDE" not-in $env) and (which zellij | is-not-empty) {
  let sessions = (^zellij ls | complete)
  if $sessions.exit_code == 0 {
    print ($sessions.stdout | str trim)
  }
}

ulimit -c unlimited

###############################################################################
# Vcpkg
###############################################################################

let v = ($env.HOME | path join "vcpkg")
if ($v | path exists) {
  $env.VCPKG_ROOT = $v
  path add $v
}

###############################################################################
# Cursor
###############################################################################

if $env.TERM_PROGRAM? == "cursor" {
  $env.EDITOR = "cursor"
  $env.VISUAL = "cursor"
} else if $env.TERM_PROGRAM? == "vscode" {
  $env.EDITOR = "code"
  $env.VISUAL = "code"
}

###############################################################################
# Claude renewal reminders share a daily acknowledgement with Bash.
###############################################################################

if $nu.is-interactive and (which claude-auth-renewal | is-not-empty) {
  do { ^claude-auth-renewal } err> /dev/null
}

###############################################################################
# Daily PR focus digest — printed once per day on first interactive shell.
# Source file refreshed by systemd timer ~/.config/systemd/user/pr-digest.timer.
###############################################################################

if $nu.is-interactive {
  let digest = ($env.HOME | path join ".cache" "pr-digest.md")
  let ack    = ($env.HOME | path join ".cache" "pr-digest.ack")
  if ($digest | path exists) {
    let digest_mtime = (ls $digest | get 0.modified)
    let ack_mtime    = (if ($ack | path exists) { ls $ack | get 0.modified } else { null })
    if $ack_mtime == null or $digest_mtime > $ack_mtime {
      print (open --raw $digest)
      touch $ack
    }
  }
}

###############################################################################
# Daily toolchain upkeep — codex, claude, and the global agent skills.
# Unlike the PR digest above, this reminder is not acknowledged by being seen:
# it reprints on every interactive shell until `daily-update` actually runs,
# and that run stamps the day silent. The probe is stats and readlinks only.
###############################################################################

if $nu.is-interactive and ("CLAUDE" not-in $env) and (which daily-update | is-not-empty) {
  ^daily-update --remind
}
