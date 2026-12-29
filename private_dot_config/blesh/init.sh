# Minimal ble.sh config: Readline-like quietness with live editline and
# live-filtering completion menu (Carapace descriptions via bash-ble).

# Disable syntax, filename, and variable highlighting
bleopt highlight_syntax=
bleopt highlight_filename=
bleopt highlight_variable=

# Disable as-you-type ghost suggestions; open live-filtering menu on Tab
bleopt complete_auto_complete=
bleopt complete_auto_history=
bleopt complete_ambiguous=1
bleopt complete_menu_complete=1
bleopt complete_menu_filter=1
bleopt complete_menu_style=desc
bleopt complete_menu_maxlines=12
bleopt complete_menu_color=on
bleopt complete_menu_color_match=on

# Disable noisy ble.sh exit/elapsed/EOF/edit markers
bleopt prompt_eol_mark=''
bleopt exec_errexit_mark=
bleopt exec_elapsed_mark=
bleopt exec_exit_mark=
bleopt edit_marker=
bleopt edit_marker_error=

# Case-insensitive matching and Readline-like single-line Enter in emacs mode
bind 'set completion-ignore-case on'
blehook/eval-after-load keymap_emacs '
  ble-bind -f "C-m" "accept-line syntax"
  ble-bind -f "RET" "accept-line syntax"
'
