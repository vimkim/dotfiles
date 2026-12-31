local wezterm = require("wezterm")

-- This will hold the configuration.
local config = wezterm.config_builder()

-- Match Windows Terminal "Ghostty Default" scheme from dotfiles-windows
config.color_schemes = {
	["Ghostty Default"] = {
		foreground = "#FFFFFF",
		background = "#282C34",
		cursor_bg = "#FFFFFF",
		cursor_fg = "#282C34",
		cursor_border = "#FFFFFF",
		selection_bg = "#FFFFFF",
		selection_fg = "#282C34",
		ansi = {
			"#1D1F21",
			"#CC6666",
			"#B5BD68",
			"#F0C674",
			"#81A2BE",
			"#B294BB",
			"#8ABEB7",
			"#C5C8C6",
		},
		brights = {
			"#666666",
			"#D54E53",
			"#B9CA4A",
			"#E7C547",
			"#7AA6DA",
			"#C397D8",
			"#70C0B1",
			"#EAEAEA",
		},
		tab_bar = {
			background = "#1E2228",
			inactive_tab_edge = "#343A46",
			active_tab = {
				bg_color = "#282C34",
				fg_color = "#FFFFFF",
			},
			inactive_tab = {
				bg_color = "#1E2228",
				fg_color = "#9DA5B4",
			},
			inactive_tab_hover = {
				bg_color = "#2C313C",
				fg_color = "#EAEAEA",
			},
			new_tab = {
				bg_color = "#1E2228",
				fg_color = "#9DA5B4",
			},
			new_tab_hover = {
				bg_color = "#2C313C",
				fg_color = "#FFFFFF",
			},
		},
	},
}
config.color_scheme = "Ghostty Default"
-- config.color_scheme = "Catppuccin Mocha"
-- config.color_scheme = "Catppuccin Frappe"
-- config.color_scheme = "Catppuccin Macchiato"
-- config.color_scheme = "Catppuccin Latte"

config.font = wezterm.font_with_fallback({
	"Maple Mono NF",
	"Jetendard",
	"Flog Symbols",
	"JetBrains Mono",
})
config.font_size = 14.0
-- WT cellHeight "1.4" resolves to 1.4 * fontSizeInPx; Maple Mono NF natural advance
-- height is (1020 + 300) / 1000 = 1.32 * fontSizeInPx, so 1.32 * 1.06 ~= 1.4.
config.line_height = 1.06
config.bold_brightens_ansi_colors = "BrightAndBold"

config.enable_tab_bar = true
config.hide_tab_bar_if_only_one_tab = false
config.use_fancy_tab_bar = true
config.tab_bar_at_bottom = false
config.show_new_tab_button_in_tab_bar = true
config.show_close_tab_button_in_tabs = true
config.window_frame = {
	active_titlebar_bg = "#1E2228",
	inactive_titlebar_bg = "#181B20",
}

-- Start every new window maximized (not fullscreen)
-- Refer to: https://wezterm.org/config/lua/gui-events/gui-startup.html
local maximized_windows = wezterm.GLOBAL.maximized_windows or {}
wezterm.GLOBAL.maximized_windows = maximized_windows

local function maximize_once(gui_window)
	if not gui_window then
		return
	end
	local id = gui_window:window_id()
	if not maximized_windows[id] then
		maximized_windows[id] = true
		gui_window:maximize()
	end
end

local mux = wezterm.mux
wezterm.on("gui-startup", function(cmd)
	local _, _, window = mux.spawn_window(cmd or {})
	maximize_once(window:gui_window())
end)

wezterm.on("window-config-reloaded", function(window, _pane)
	maximize_once(window)
end)

config.window_padding = {
	left = 4,
	right = 4,
	top = 4,
	bottom = 4,
}

-- For Presentation on Screen
-- config.window_padding = {
-- 	left = "3%",
-- 	right = "3%",
-- 	top = "0%",
-- 	bottom = "3%",
-- }

return config
