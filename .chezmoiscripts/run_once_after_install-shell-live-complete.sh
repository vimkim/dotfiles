#!/bin/bash
# Bootstrap vimkim/shell-live-complete (live-filtering Carapace completion for
# Bash and Zsh). Idempotent and never fails chezmoi on offline machines.
set -u
dir="$HOME/gh/shell-live-complete"

if [ ! -d "$dir/.git" ]; then
    mkdir -p "$(dirname "$dir")"
    git clone --quiet https://github.com/vimkim/shell-live-complete.git "$dir" || {
        echo "shell-live-complete: clone failed; retry: git clone https://github.com/vimkim/shell-live-complete.git $dir" >&2
        exit 0
    }
fi
exit 0
