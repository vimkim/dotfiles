# Shared interactive Bash/Zsh helpers, matching the everyday Nushell shortcuts.
# Clear old aliases before defining helpers (also permits re-sourcing).
unalias c l ll cl cv mc gr fp cf vc y ch chf chd chp vh bm n nr nre na ports \
    activate cla cyo cds dv dn dp fca he ji ni xe lf tsn hc-tui 2>/dev/null || :

l() {
    command ls-one-page "$@"
}

ll() {
    [ "$#" -gt 0 ] || set -- .
    if command -v eza >/dev/null 2>&1; then
        command eza --group-directories-first -alF --time-style=relative \
            --icons=auto --sort=modified "$@"
    else
        command ls -AlFt "$@"
    fi
}

# Keep the existing cd-and-list behavior; bare c opens the directory picker.
cl() { builtin cd "$@" && l; }

c() {
    local directory=. query='' browse=0 supplied=0 selected result
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --query)
                if [ "$#" -lt 2 ]; then
                    printf 'c: --query requires a value\n' >&2
                    return 2
                fi
                query=$2; browse=1; shift 2 ;;
            --query=*) query=${1#*=}; browse=1; shift ;;
            --) shift; break ;;
            *)
                [ "$supplied" -eq 0 ] || { printf 'Usage: c [DIR] [--query TEXT]\n' >&2; return 2; }
                directory=$1; supplied=1; shift ;;
        esac
    done
    if [ "$#" -gt 0 ]; then
        if [ "$supplied" -ne 0 ] || [ "$#" -ne 1 ]; then
            printf 'Usage: c [DIR] [--query TEXT]\n' >&2
            return 2
        fi
        directory=$1; supplied=1
    fi
    if [ "$supplied" -eq 1 ] && [ "$browse" -eq 0 ]; then
        cl -- "$directory"
        return
    fi

    # A sentinel preserves trailing newlines in paths and the picker's status.
    if selected=$(command dir-picker "--query=$query" -- "$directory" && printf '\001'); then
        selected=${selected%$'\n\001'}
        cl -- "$selected"
    else
        result=$?
        case "$result" in
            1|130) return 0 ;;
            *) return "$result" ;;
        esac
    fi
}

cv() { c "$@"; }
alias i='c'
alias h='cl ..'
alias up='cl ..'
alias back='cl -'
alias sl='l'
alias cz='zi'

# Storage and selection belong to the shared dir-history command.
ch() {
    local selected result option
    for option in "$@"; do
        case "$option" in
            -f|--forget|-d|--delete|-p|--prune) ;;
            -h|--help) command dir-history pick --help; return ;;
            *) printf 'Usage: ch [--forget|--delete|--prune]\n' >&2; return 2 ;;
        esac
    done
    if selected=$(command dir-history pick "$@" && printf '\001'); then
        selected=${selected%$'\001'}
        if [ -n "$selected" ]; then
            selected=${selected%$'\n'}
            cl -- "$selected"
        fi
    else
        result=$?
        case "$result" in
            130) return 0 ;;
            *) return "$result" ;;
        esac
    fi
}
alias chf='ch --forget'
alias chd='ch --delete'
alias chp='ch --prune'
alias vh='dir-history list --json'

# Python owns bookmark storage and selection; cd must run in this shell.
bm() {
    local selected result
    case "${1:-}" in
        add|a|-a) shift; command dir-bookmark add "$@"; return ;;
        del|delete|d|-d) shift; command dir-bookmark delete "$@"; return ;;
        list|l) shift; command dir-bookmark list "$@"; return ;;
        -h|--help) command dir-bookmark --help; return ;;
        pick) shift ;;
    esac
    if selected=$(command dir-bookmark pick "$@" && printf '\001'); then
        selected=${selected%$'\001'}
        if [ -n "$selected" ]; then
            selected=${selected%$'\n'}
            cl -- "$selected"
        fi
    else
        result=$?
        case "$result" in
            130) return 0 ;;
            *) return "$result" ;;
        esac
    fi
}
alias ba='bm add'
alias bd='bm del'
alias bl='bm list'

_productivity_record_directory() {
    local previous_status=$?
    [ "$PWD" != "${_productivity_last_directory:-}" ] || return "$previous_status"
    if command dir-history record -- "$PWD"; then
        _productivity_last_directory=$PWD
    fi
    return "$previous_status"
}

# Preserve existing prompt and directory hooks, including when re-sourced.
if [ -n "${ZSH_VERSION:-}" ]; then
    case " ${chpwd_functions[*]} " in
        *' _productivity_record_directory '*) ;;
        *) chpwd_functions+=(_productivity_record_directory) ;;
    esac
    case " ${precmd_functions[*]} " in
        *' _productivity_record_directory '*) ;;
        *) precmd_functions+=(_productivity_record_directory) ;;
    esac
elif [ -n "${BASH_VERSION:-}" ]; then
    if ! declare -p PROMPT_COMMAND 2>/dev/null | command grep -q 'declare -a'; then
        PROMPT_COMMAND=("${PROMPT_COMMAND:-}")
    fi
    case " ${PROMPT_COMMAND[*]} " in
        *' _productivity_record_directory '*) ;;
        *) PROMPT_COMMAND+=(_productivity_record_directory) ;;
    esac
fi

# Zsh and attached ble.sh preload the next prompt. Plain Bash uses Readline.
_productivity_ble_apply_preload() {
    local previous_status=$?
    blehook PRECMD-=_productivity_ble_apply_preload 2>/dev/null || :
    if [ -n "${_PRODUCTIVITY_BLE_PRELOAD+x}" ]; then
        ble-edit/content/reset "$_PRODUCTIVITY_BLE_PRELOAD" newline
        _ble_edit_ind=${#_PRODUCTIVITY_BLE_PRELOAD}
        unset _PRODUCTIVITY_BLE_PRELOAD
    fi
    return "$previous_status"
}

_productivity_edit_command() {
    local edited
    if [ -n "${ZSH_VERSION:-}" ]; then
        print -z -- "$1"
    elif [[ -n "${BLE_VERSION:-}" && -n "${_ble_attached:-}" && $- == *i* ]] \
        && declare -F blehook >/dev/null 2>&1 \
        && declare -F ble-edit/content/reset >/dev/null 2>&1; then
        _PRODUCTIVITY_BLE_PRELOAD=$1
        blehook PRECMD-=_productivity_ble_apply_preload 2>/dev/null || :
        blehook PRECMD+=_productivity_ble_apply_preload
    elif [[ $- == *i* ]]; then
        IFS= read -er -i "$1" -p 'Run: ' edited || return
        [ -n "$edited" ] || return 0
        history -s -- "$edited"
        eval "$edited"
    else
        printf '%s\n' "$1"
    fi
}

_productivity_pick_recipe() {
    local justfile=$1 recipe prepared
    recipe=$(command just-pick-and-print.nu -f "$justfile" -d .) || return
    [ -n "$recipe" ] || return 0
    if [ "$justfile" = ./justfile ]; then
        printf -v prepared 'just %q' "$recipe"
    else
        printf -v prepared 'just -f %q -d . %q' "$justfile" "$recipe"
    fi
    _productivity_edit_command "$prepared"
}

n() { _productivity_pick_recipe ./justfile; }
na() { _productivity_pick_recipe "$HOME/.config/my-scripts/justfile"; }
nr() {
    local justfile="${MY_REMOTES:-$HOME/gh/my-remotes}/justfile"
    if [ "$#" -gt 0 ]; then
        command just -f "$justfile" -d . "$@"
    else
        _productivity_pick_recipe "$justfile"
    fi
}
nre() { "${EDITOR:-nvim}" "${MY_REMOTES:-$HOME/gh/my-remotes}/justfile"; }

mc() {
    [ "$#" -eq 1 ] || { printf 'Usage: mc DIR\n' >&2; return 2; }
    command mkdir -p -- "$1" && cl -- "$1"
}

gr() {
    local directory
    directory=$(command git rev-parse --show-toplevel) || return
    cl -- "$directory"
}
alias gcd='gr'
alias pcd='gr'

fp() { command file-picker.sh -- "$@"; }
cf() {
    local selected
    selected=$(fp "$@") || return
    [ -n "$selected" ] || return 0
    cl -- "$(command dirname -- "$selected")"
}
vc() {
    local selected
    selected=$(command file-picker.sh --max-depth 1 --no-ignore -- "$@") || return
    [ -n "$selected" ] || return 0
    "${EDITOR:-nvim}" "$selected"
}

y() {
    local temporary directory result
    temporary=$(command mktemp "${TMPDIR:-/tmp}/yazi-cwd.XXXXXX") || return
    command yazi "$@" --cwd-file="$temporary"
    result=$?
    directory=$(< "$temporary")
    command rm -f -- "$temporary"
    [ -z "$directory" ] || [ "$directory" = "$PWD" ] || cl -- "$directory"
    return "$result"
}

alias fzfm='fzf --height 60% --reverse'
alias fda='fd -H -I'
alias rgall='rg --hidden --no-ignore'
alias conf='cl ~/.config'
alias confd='cl ~/.config'
alias dir-chez='cl -- "$HOME/.local/share/chezmoi"'
alias dir-gh='cl -- "$HOME/gh"'
alias dir-works='cl -- "$HOME/works"'
alias dir-tmp='cl -- "$TMPDIR"'
alias tmpd='dir-tmp'
alias mycub='cl ~/my-cubrid'
alias nvimh='cl ~/.config/nvim'
alias lz='lazygit'
alias lj='lazyjj'
alias lzd='lazydocker'
alias lzds='sudo-path lazydocker'
alias lzp='lazydocker-with-podman'
alias lzps='sudo-path lazydocker-with-podman'
alias v='nvim'
alias py='python3'
alias sctl='systemctl'
alias ports-tcp='list-ports.py --tcp'
alias ports-all='somo'

###############################################################################
# Nushell parity: shortcuts that alias.nu defines, kept in step for Bash/Zsh.
# Long helpers live in ~/.config/my-scripts/bin (clip, gh-pr-dashboard,
# zellij-new, crc.sh, ...) so every shell runs the same script.
###############################################################################

# Python virtual environments
activate() { . ./.venv/bin/activate; }
alias dea='deactivate'

# Claude Code and Codex with the local settings file
_productivity_claude_local() {
    command claude --settings "${CLAUDE_CONFIG_DIR:-$HOME/.claude}/local-settings.json" "$@"
}
cla() { _productivity_claude_local "$@"; }
cyo() { _productivity_claude_local --dangerously-skip-permissions "$@"; }
cds() { cyo "$@"; }

# Directories
alias docs='cl -- "$HOME/gh/my-cubrid-docs"'
alias jira='cl -- "$HOME/gh/my-cubrid-jira"'

# Dirpick: cd to the directory chosen with Ctrl-G.
dp() {
    local action destination
    action=$(command dirpick --json) || return
    [ -n "$action" ] || return 0
    # A sentinel preserves trailing newlines in the path.
    destination=$(printf '%s' "$action" | command python3 -c '
import json, sys
action = json.load(sys.stdin)
if action.get("action") != "cd" or not str(action.get("path", "")).startswith("/"):
    sys.exit("dp: invalid Dirpick action")
sys.stdout.write(action["path"] + "\x01")') || return
    cl -- "${destination%$'\001'}"
}

# Files
fca() {
    local selected
    selected=$(command file-picker.sh --no-ignore -- "$@") || return
    [ -n "$selected" ] || return 0
    printf '%s' "$selected" | command clip
}
lf() {
    command eza "$@" -a -l --icons=always --color=always --sort=modified --only-files \
        --show-symlinks --width="$(command tput cols)" | command less -rXFS
}

# Help text through bat; with no argument, act as a pipe filter.
he() {
    local text
    if [ "$#" -eq 0 ]; then
        command bat -p -l help
        return
    fi
    text=$("$1" --help 2>/dev/null)
    if [ -z "$text" ]; then
        printf 'No help available for: %s\n' "$1"
        return 1
    fi
    printf '%s\n' "$text" | command bat -p -l help
}

# Git and GitHub
dv() {
    local prepared
    prepared=$(command git diffview -p "$@") || return
    [ -z "$prepared" ] || _productivity_edit_command "$prepared"
}
dn() {
    local prepared
    prepared=$(command git diffnav -p "$@") || return
    [ -z "$prepared" ] || _productivity_edit_command "$prepared"
}
alias chzdiff='chezmoi diff | diffnav'
alias chezdiff='chzdiff'
alias gfpa='git fetch --all --prune'
alias glp='git-log-pick'
alias glpr='git-log-pr'
alias grbpr='git-rebase-pr.sh'
alias gh_auth_login='BROWSER=echo gh auth login'
alias ghcf='gh-clone-fuzzy.sh'
alias ghcu='git-clone-user.sh'
alias ghmy='gh search prs --author=@me --state=open'
alias ghpd='gh-pr-dashboard'
alias ghpr='gh-pr-url'
alias ghrr='gh search prs --review-requested=@me --state=open'

# Just
ji() {
    if [ "$#" -eq 0 ]; then
        n
    else
        command just -f ./justfile -d . "$@"
    fi
}
ni() { _productivity_pick_recipe ./.just/justfile; }
xe() { nvim "$HOME/.local/share/chezmoi/private_dot_config/my-scripts/$(command detect-project.sh).just"; }
alias nn='n'
alias je='nvim ./justfile'
alias ne='je'
alias nie='nvim ./.just/justfile'
alias nae='nvim "$HOME/.local/share/chezmoi/private_dot_config/my-scripts/justfile"'
alias n1='just n1'
alias n2='just n2'
alias n3='just n3'
alias n4='just n4'
alias n5='just n5'
alias n6='just n6'
alias n7='just n7'
alias n8='just n8'
alias n9='just n9'
alias nb='just nb'
alias nbr='just build-run'
alias ncb='just cb'
alias nd='just nd'
alias ns='just ns'
alias np='just np'
alias nt='just nt'

# Tmux and Zellij
alias ta='tmux a'
tsn() {
    [ "$#" -eq 1 ] || { printf 'Usage: tsn NAME\n' >&2; return 2; }
    command tmux new -d -s "$1"
}
alias zs='zellij-new'
alias zn='zellij-new'
alias zv='SHELL=nu zellij-attach-or-new.sh vtabs'

# Misc
if command -v wslpath >/dev/null 2>&1; then
    alias ii='explorer.exe'
else
    alias ii='xdg-open'
fi
alias battery="upower -e | fzf --preview='upower -i {}'"
alias caps="gsettings set org.gnome.desktop.input-sources xkb-options \"['ctrl:nocaps']\""
alias caps_reset='gsettings reset org.gnome.desktop.input-sources xkb-options'
alias crc='crc.sh'
alias e='cargo-run-example.sh'
alias fm='fzf-make'
alias fmake='fzf-make'
alias hg='hgrep'
alias lzpu='DOCKER_HOST=unix:///run/user/1000/podman/podman.sock lazydocker'
alias mdsf='mdserve-fzf.sh'
alias my-cargo-install='my-cargo-install.nu'
alias perf-enable='sudo sysctl kernel.perf_event_paranoid=-1'
alias pf='ps-fuzzy.sh'
alias ppath='printf "%s\n" "$PATH" | tr ":" "\n"'
alias re='rerun-on-enter.nu'
alias rgf='rgf.sh'
alias starbucks_archlinux='curl -v http://gstatic.com/generate_204'
alias ts='tspin'
alias wa='which -a'

# Launch hc-tui with its own config so it does not collide with herdr's config.toml.
hc-tui() {
    if [ -n "${HERDR_CONFIG_PATH:-}" ]; then
        command hc-tui "$@"
    else
        HERDR_CONFIG_PATH="$HOME/.config/hc-tui/config.toml" command hc-tui "$@"
    fi
}

# Open the current editline in the configured buffer editor without executing it,
# matching Nushell's Ctrl-O OpenEditor ($env.config.buffer_editor = 'nvim-light').
_productivity_exec_editor() {
    local editor=$1 tmpfile=$2
    case "$editor" in
        *[[:space:]]*) command sh -c "exec $editor \"\$1\"" _ "$tmpfile" ;;
        *) command "$editor" "$tmpfile" ;;
    esac
}

_productivity_run_buffer_editor() {
    local tmpfile=$1 editor
    if [ -z "${BUFFER_EDITOR:-}" ] && command -v nvim-light >/dev/null 2>&1; then
        editor='nvim-light'
    else
        editor=${BUFFER_EDITOR:-${VISUAL:-${EDITOR:-nvim}}}
    fi
    if { true </dev/tty >/dev/null; } 2>/dev/null; then
        _productivity_exec_editor "$editor" "$tmpfile" </dev/tty >/dev/tty
    else
        _productivity_exec_editor "$editor" "$tmpfile"
    fi
}

_productivity_edit_buffer_via_editor() {
    local content=$1 tmpfile editor_status=0 edited
    tmpfile=$(command mktemp "${TMPDIR:-/tmp}/editline.XXXXXX") || return 1
    if [ -n "$content" ]; then
        printf '%s\n' "$content" > "$tmpfile"
    else
        : > "$tmpfile"
    fi
    _productivity_run_buffer_editor "$tmpfile" || editor_status=$?
    if [ "$editor_status" -eq 0 ]; then
        edited=$(command cat -- "$tmpfile"; printf '\001')
        edited=${edited%$'\001'}
        edited=${edited%$'\n'}
        _PRODUCTIVITY_EDITED_LINE=$edited
    fi
    command rm -f -- "$tmpfile"
    return "$editor_status"
}

_productivity_open_editor_bash() {
    if _productivity_edit_buffer_via_editor "${READLINE_LINE:-}"; then
        READLINE_LINE=$_PRODUCTIVITY_EDITED_LINE
        READLINE_POINT=${#READLINE_LINE}
    fi
    unset _PRODUCTIVITY_EDITED_LINE
}

_productivity_open_editor_zsh() {
    local edited has_tty=0
    { true >/dev/tty; } 2>/dev/null && has_tty=1
    if [ "$has_tty" -eq 1 ] && [ -n "${zle_bracketed_paste[2]:-}" ]; then
        print -r -n -- "${zle_bracketed_paste[2]}" >/dev/tty
    fi
    if _productivity_edit_buffer_via_editor "${PREBUFFER:-}${BUFFER:-}"; then
        edited=$_PRODUCTIVITY_EDITED_LINE
        unset _PRODUCTIVITY_EDITED_LINE
        if [ "$has_tty" -eq 1 ] && [ -n "${zle_bracketed_paste[1]:-}" ]; then
            print -r -n -- "${zle_bracketed_paste[1]}" >/dev/tty
        fi
        if [ -z "${PREBUFFER:-}" ]; then
            BUFFER=$edited
            CURSOR=${#BUFFER}
            zle redisplay
        else
            print -Rz -- "$edited"
            zle send-break
        fi
    else
        unset _PRODUCTIVITY_EDITED_LINE
        if [ "$has_tty" -eq 1 ] && [ -n "${zle_bracketed_paste[1]:-}" ]; then
            print -r -n -- "${zle_bracketed_paste[1]}" >/dev/tty
        fi
        zle redisplay
    fi
}

if [ -n "${ZSH_VERSION-}" ]; then
    if command -v compdef >/dev/null 2>&1; then
        compdef _sudo sudo-path mysudo
    fi
    if [[ $- == *i* && -o zle ]]; then
        [ -t 0 ] && command stty discard undef 2>/dev/null || :
        zle -N _productivity_open_editor _productivity_open_editor_zsh
        bindkey '^O' _productivity_open_editor
        bindkey -M emacs '^O' _productivity_open_editor
        bindkey -M viins '^O' _productivity_open_editor
        bindkey -M vicmd '^O' _productivity_open_editor
    fi
elif [ -n "${BASH_VERSION-}" ]; then
    if declare -F _command >/dev/null 2>&1; then
        complete -F _command sudo-path mysudo
    else
        complete -c sudo-path mysudo
    fi
    if [[ $- == *i* && -t 0 ]] && [[ -o emacs || -o vi ]]; then
        command stty discard undef 2>/dev/null || :
        bind -m emacs -x '"\C-o": _productivity_open_editor_bash'
        bind -m vi-insert -x '"\C-o": _productivity_open_editor_bash'
        bind -m vi-command -x '"\C-o": _productivity_open_editor_bash'
    fi
fi
