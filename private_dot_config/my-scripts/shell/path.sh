# Shared POSIX PATH helper for .profile and .bashrc. Zsh uses `typeset -U path`.

# Keep the first occurrence of each PATH entry. "dir/" and "dir" are the same
# directory, so trailing slashes are dropped before comparing.
path_dedupe() {
    _path_rest="$PATH:"
    _path_result=
    while [ -n "$_path_rest" ]; do
        _path_dir=${_path_rest%%:*}
        _path_rest=${_path_rest#*:}
        [ "$_path_dir" = / ] || _path_dir=${_path_dir%/}
        [ -n "$_path_dir" ] || continue
        case ":$_path_result:" in
            *":$_path_dir:"*) ;;
            *) _path_result="${_path_result:+$_path_result:}$_path_dir" ;;
        esac
    done
    export PATH="$_path_result"
    unset _path_rest _path_result _path_dir
}
