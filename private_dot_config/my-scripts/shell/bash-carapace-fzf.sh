# Interactive fzf Tab completion for Bash:
# Uses Carapace `export` JSON (colored candidates + descriptions, incl. Bash
# aliases) when available, and delegates everything else to fzf_bash_completion.

[ -n "${BASH_VERSION:-}" ] || return 0
case $- in
    *i*) ;;
    *) return 0 ;;
esac

if [ -r "$HOME/.config/bash/fzf-bash-completion.sh" ]; then
    . "$HOME/.config/bash/fzf-bash-completion.sh"
fi

# Snapshot commands bound to _carapace_completer after dot_bashrc and wt init
# finish, so commands with dedicated completers (like wt and cd) stay on fallback.
_BASH_CARAPACE_FZF_CMDS=""
while IFS= read -r _bcf_line; do
    case "$_bcf_line" in
        *" -F _carapace_completer "*)
            _bcf_cmd="${_bcf_line##* _carapace_completer }"
            [ -n "$_bcf_cmd" ] && _BASH_CARAPACE_FZF_CMDS+=$'C\t'"$_bcf_cmd"$'\n'
            ;;
    esac
done < <(complete -p 2>/dev/null)
unset _bcf_line _bcf_cmd

_bash_fzf_tab_complete() {
    if [[ -n "${_BASH_CARAPACE_FZF_CMDS:-}" ]] \
        && command -v carapace >/dev/null 2>&1 \
        && command -v fzf >/dev/null 2>&1 \
        && command -v carapace-fzf-complete >/dev/null 2>&1; then
        local _bcf_ctx="${_BASH_CARAPACE_FZF_CMDS}"
        local _bcf_alias _bcf_val _bcf_result _bcf_rc
        for _bcf_alias in "${!BASH_ALIASES[@]}"; do
            _bcf_val="${BASH_ALIASES[$_bcf_alias]//[$'\r\n']/ }"
            _bcf_ctx+=$'A\t'"$_bcf_alias"$'\t'"$_bcf_val"$'\n'
        done

        _bcf_result=$(command carapace-fzf-complete \
            --line "$READLINE_LINE" \
            --point "$READLINE_POINT" <<<"$_bcf_ctx")
        _bcf_rc=$?
        if (( _bcf_rc == 0 )); then
            if [[ "$_bcf_result" == *$'\001' ]]; then
                _bcf_result="${_bcf_result%$'\001'}"
                READLINE_POINT="${_bcf_result%%$'\n'*}"
                READLINE_LINE="${_bcf_result#*$'\n'}"
            fi
            return 0
        fi
        if (( _bcf_rc != 10 )); then
            return 0
        fi
    fi

    if declare -F fzf_bash_completion >/dev/null 2>&1; then
        # Keep FZF_TMUX_HEIGHT non-empty so fzf-bash-completion skips its \e[6n DSR probe.
        FZF_TMUX_HEIGHT="${FZF_TMUX_HEIGHT:-40%}" fzf_bash_completion
    fi
}

if [[ -t 0 ]] && [[ -o emacs || -o vi ]] && command -v fzf >/dev/null 2>&1; then
    bind -m emacs -x '"\t": _bash_fzf_tab_complete'
    bind -m vi-insert -x '"\t": _bash_fzf_tab_complete'
fi
