# Installing Maple Mono Nerd Font on Fedora

Homebrew supports Maple Mono Nerd Font on Linux. Install it and refresh the
fontconfig cache:

```bash
brew install --cask font-maple-mono-nf
fc-cache -f
```

Verify that fontconfig can find the font:

```bash
fc-match "Maple Mono NF"
```

Fully restart the terminal, then select **Maple Mono NF** in its font settings.

## Fallback fonts

Terminals pair **Maple Mono NF** (English and Nerd Font icons) with:

- **Jetendard** (Korean / Pretendard glyphs): download `Jetendard-TTF.zip` from
  [kuskhan/jetendard](https://github.com/kuskhan/jetendard/releases).
- **Flog Symbols** (lazygit detailed commit graph, `U+F5D0..U+F60D`): download
  `FlogSymbols.ttf` from
  [rbong/flog-symbols](https://github.com/rbong/flog-symbols).

Copy the `.ttf` files into `~/.local/share/fonts/` and run `fc-cache -f`.

References:

- [Maple Mono downloads](https://font.subf.dev/en/download/)
- [Homebrew package](https://formulae.brew.sh/cask/font-maple-mono-nf)
- [Jetendard releases](https://github.com/kuskhan/jetendard/releases)
- [Flog Symbols](https://github.com/rbong/flog-symbols)
