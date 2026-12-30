<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/readme/hero-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/readme/hero-light.svg">
    <img src="./assets/readme/hero-light.svg" width="100%" alt="vimkim/dotfiles: chezmoi로 관리하는 Linux dotfiles">
  </picture>
</p>

<p align="center"><a href="./README.md">English</a> · <strong>한국어</strong></p>

[chezmoi](https://www.chezmoi.io/)로 관리하는 개인 Linux dotfiles 저장소입니다. Nushell, Zsh, Bash, 터미널 도구, `~/.config/my-scripts/` 아래 Python·셸 도우미, 그리고 Claude Code, Codex, Gemini 공용 설정을 한곳에서 배포합니다. 네이티브 Windows 환경은 자매 저장소 [vimkim/dotfiles-windows](https://github.com/vimkim/dotfiles-windows)에서 별도로 관리합니다.

## 동작 방식

<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="./assets/readme/how-it-works-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="./assets/readme/how-it-works-light.svg">
    <img src="./assets/readme/how-it-works-light.svg" width="100%" alt="vimkim/dotfiles 구조도: chezmoi 템플릿, ignore 가드, 부트스트랩 훅, 셸과 에이전트 설정, daily-update">
  </picture>
</p>

`chezmoi apply`는 `~/.config/chezmoi/chezmoi.toml`의 머신별 값을 템플릿에 반영하고, `.chezmoiignore`에 적힌 문서·테스트·인증 토큰 경로는 건너뛴 채 셸, 스크립트, 에이전트 설정을 `$HOME`에 배포합니다. `.chezmoiscripts/`의 일회성 스크립트가 `gh-stack`, Dirpick, `html-serve`, `herdr-next-to-current`, `my-git-utils`, `shell-live-complete` 같은 보조 도구를 설치합니다. 초기 설정 뒤에는 `daily-update`가 `daily-update.toml`과 `skills.json`을 기준으로 체크아웃, CLI, 스킬을 갱신합니다.

## 빠른 시작

Homebrew 필수 도구(Ubuntu에서는 먼저 `curl`과 `git` 설치)를 올린 다음 저장소를 초기화하고 적용합니다.

```bash
brew install zsh chezmoi nushell git uv just python
chezmoi init --apply vimkim
```

권장 대화형 도구(`starship`, `atuin`, `carapace`)와 Neovim 설정도 필요하면 이어서 설치합니다.

```bash
brew install starship atuin carapace
git clone https://github.com/vimkim/nvim "$HOME/.config/nvim"
```

<details>
<summary>Homebrew, Nix, 시스템 패키지 설치 방법</summary>

Ubuntu 사전 패키지:

```bash
sudo apt install curl git
```

Homebrew 설치:

```bash
/bin/bash -c "$(curl -fsSL https://raw.githubusercontent.com/Homebrew/install/HEAD/install.sh)"
eval "$(/home/linuxbrew/.linuxbrew/bin/brew shellenv bash)"
```

macOS에서는 `eval "$(/opt/homebrew/bin/brew shellenv bash)"`를 실행합니다.

대안: Nix 패키지 매니저(chezmoi 적용 시 `nix-command`와 `flakes`가 자동으로 켜집니다):

```bash
sh <(curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install)
# 컨테이너 내부 등 데몬 없이 설치할 때:
sh <(curl --proto '=https' --tlsv1.2 -L https://nixos.org/nix/install) --no-daemon
. $HOME/.nix-profile/etc/profile.d/nix.sh
nix --extra-experimental-features nix-command --extra-experimental-features flakes profile install nixpkgs#chezmoi
```

대안: 시스템 패키지 매니저로 `zsh` 설치:

```bash
sudo pacman -S zsh   # Arch
sudo dnf install zsh # Fedora, Rocky, CentOS
sudo apt install zsh # Ubuntu
```

</details>

초기화 과정에서 `gh`가 없으면 Homebrew로 GitHub CLI를 설치하고, `github/gh-stack` 확장과 Codex·Claude Code용 사용자 범위 스킬을 함께 설치합니다. GitHub 다운로드에는 인증이 필요합니다(`GH_BROWSER=echo gh auth login --hostname github.com --web` 또는 `GH_TOKEN`). 설치가 실패하면 원인을 고친 뒤 `chezmoi apply`를 다시 실행합니다.

## 기존 머신 업데이트

`chezmoi init --apply`는 소스 디렉터리가 없을 때만 저장소를 복제합니다. 이미 설정한 머신에서는 아래 한 줄로 내려받고 적용합니다.

```bash
chezmoi update
```

로컬 수정 여부를 먼저 확인하고 적용하려면 순서대로 실행합니다.

```bash
chezmoi git pull -- --autostash --rebase
chezmoi diff
chezmoi apply
```

로컬에서 수정한 대상은 건드리지 않고 나머지 관리 파일과 심볼릭 링크만 반영하려면 `chezmoi-apply-unmodified`(`~/.config/my-scripts/bin`)를 실행합니다. 다른 체크아웃을 쓰려면 `--source`를 넘기며, 자세한 내용은 [사용법과 검증](docs/chezmoi-apply-unmodified.md)에 정리되어 있습니다.

### 셸 로그인 파일과 DeepTutor

chezmoi는 `.bash_profile`, `.profile`, `.zshenv`, 그리고 Nushell용 DeepTutor 자동 로드 파일을 관리합니다. Bash는 `.bashrc` 전에 공용 `.profile`을 읽습니다. `uv`와 Cargo 환경 파일은 있을 때만 불러오고, `~/.local/bin`은 `PATH`에 중복 없이 추가합니다.

머신별 DeepTutor 런타임 홈은 커밋하지 말고 `~/.config/chezmoi/chezmoi.toml`에 적습니다.

```toml
[data]
    deeptutorHome = "/path/to/deeptutor-home"
```

`.chezmoi.toml.tmpl`은 `chezmoi init` 때 기존 값을 보존하며, 선택형 `profiles.cubrid` 불리언 값도 함께 저장합니다. 템플릿은 `DEEPTUTOR_HOME`이 비어 있거나 없을 때만 값을 채웁니다.

### `config.nu` 사전 도구

`config.nu`는 설치되지 않은 도구를 조용히 건너뜁니다. 프롬프트, 히스토리, 외부 명령 Tab 자동완성(`carapace` 필요)을 모두 쓰려면 아래 도구를 설치합니다.

```bash
brew install eza fzf fd ripgrep lazygit delta mise direnv zoxide fastfetch diffnav
```

터미널 설정은 Maple Mono 글꼴을 씁니다. Fedora에서는 [Maple Mono Nerd Font 설치 가이드](docs/maple-mono-nerd-font.md)를 참고하세요.

## 셸 단축 명령과 도우미

대화형 Bash와 Zsh는 `~/.config/my-scripts/shell/productivity.sh`를 불러오며, Nushell에도 같은 단축 명령이 있습니다.

| 명령 | 동작 |
| --- | --- |
| `c`, `i` | `dir-picker`로 디렉터리를 고른 뒤 내용을 나열합니다([디렉터리 선택기 문서](docs/directory-picker.md)). |
| `c DIR` | `DIR`로 바로 이동하고 내용을 나열합니다. |
| `c [DIR] --query TEXT` | 초기 검색어로 `DIR`(기본 현재 디렉터리)을 탐색합니다. |
| `bm`, `bm NAME`, `ba`, `bd`, `bl` | 공용 디렉터리 북마크(`dir-bookmark`)를 관리하고 이동합니다([디렉터리 북마크 문서](docs/directory-bookmark.md)). |
| `l`, `sl`, `ls-one-page` | 숨김 파일 포함, 최신 수정순 `eza` 그리드를 터미널 높이 70% 안에 표시합니다. |
| `ls-full`, `lsf` | 같은 정렬로 페이지 제한 없이 전체 목록을 표시합니다. |
| `ll` | 소유자와 권한을 포함한 `eza` 상세 목록입니다. |
| `h`, `up`, `back` | 상위 또는 이전 디렉터리로 이동하고 나열합니다. |
| `mc DIR` | 부모 디렉터리까지 만들고 바로 들어갑니다. |
| `gr`, `gcd`, `pcd` | Git 저장소 루트로 이동하고 나열합니다. |
| `cz` | zoxide 대화형 디렉터리 선택기(`zi`)를 엽니다. |
| `ch` | 공용 SQLite 히스토리에서 방문했던 디렉터리를 고릅니다. |
| `ch --forget`, `ch --delete`, `ch --prune` | 선택 항목 제거, 확인 후 휴지통 이동, 사라진 경로 정리를 수행합니다. |
| `chf`, `chd`, `chp`, `vh` | 제거, 휴지통, 정리, 히스토리 조회 단축 명령입니다. |
| `n`, `na` | `./justfile` 또는 `~/.config/my-scripts/justfile`에서 Just 레시피를 고릅니다. |
| `nr` | `$MY_REMOTES/justfile`(기본 `~/gh/my-remotes`)에서 레시피를 고릅니다. |
| `fp [QUERY]` | `file-picker.sh`로 고른 파일 경로를 출력합니다. |
| `cf [QUERY]` | 고른 파일이 있는 디렉터리로 이동합니다. |
| `vc [QUERY]` | 현재 디렉터리 기준으로 고른 파일을 편집합니다. |
| `y` | Yazi를 실행하고 종료 시 그 디렉터리로 이동합니다. |
| `fzfm`, `fda`, `rgall` | 퍼지 파인더, 숨김·무시 파일 포함 `fd` 및 `rg`입니다. |
| `conf`, `confd`, `mycub`, `nvimh` | 설정, CUBRID, Neovim 디렉터리로 이동합니다. |
| `lz`, `lj`, `lzd`, `v`, `py`, `sctl` | Lazygit, lazyjj, lazydocker, Neovim, Python 3, `systemctl`입니다. |
| `mysudo` | 호출자의 `PATH`를 기준으로 명령을 찾아 보존한 채 `sudo`로 실행합니다. |
| `lzds`, `lzp`, `lzps` | `lazydocker`를 `sudo`, 시스템 Podman 소켓, 또는 둘 다 적용해 실행합니다. |
| `ports [QUERY]` | 모든 사용자의 수신 TCP·UDP 포트를 검색합니다(`--tcp`, `--udp`, `--no-sudo`). |
| `ports-tcp`, `ports-all` | TCP 전용 목록 별칭 또는 `somo`입니다. |

`cd`는 셸 내장 명령 그대로 두고, 이동 후 목록 표시에는 `c`나 `cl`을 씁니다. `l`과 `c`는 공용 `ls-one-page` 도우미를 호출해 줄바꿈까지 계산한 뒤 넘친 항목 수(`ls-full`/`lsf` 안내)와 함께 터미널 높이의 70%로 제한합니다. 파이프와 리다이렉션에는 전체 항목을 내보냅니다. `ls-by-size`, `ls-by-name`, `ls-by-time`, `ls-by-extension`, `ls-tree`, `ls-dirs`, `ls-files`(`--no-pager`, `--reverse`)는 [목록 도우미 문서](docs/ls-helper-family.md)를 참고하세요.

디렉터리 히스토리는 `${XDG_STATE_HOME:-$HOME/.local/state}/dir-history/`의 SQLite DB를 쓰며 Python `dir-history` 명령으로 공유됩니다. 자세한 내용은 [디렉터리 히스토리 문서](docs/directory-history.md)를 참고하세요. `ports`는 다른 사용자의 PID와 프로세스 이름을 보려고 `sudo ss`를 쓰고(`--no-sudo` 가능) `/proc/PID/cmdline`에서 전체 프로세스 이름을 읽습니다. `mysudo`는 `sudo-path` 링크이며 `--` 앞의 `sudo` 옵션과 `VAR=VAL` 환경 변수를 전달합니다.

### 독립 CLI 도우미

- `handoff-dir`: `.handoff/`를 만들고 `.handoff/.gitignore`에 `*`를 기록합니다.
- `difpr <pr-url>`: `npx difit --pr <url> --no-open --host 192.168.4.2`를 실행합니다.
- `prv <pr-url> [mode]`: GitHub PR diff를 전체 파일 컨텍스트와 함께 `nvim`, `diffnav`, `delta`로 엽니다. [prv 문서](docs/prv.md) 참고.
- `gh-html <file-or-url>`: 공개 GitHub 저장소에 푸시된 파일의 githack 렌더링 URL을 출력합니다(`--cdn` 지원). [gh-html 문서](docs/gh-html.md) 참고.
- `html-serve`: 정렬 가능한 Title·Created·Modified 헤더로 현재 디렉터리를 서빙합니다(`--file`, `--port`). `~/gh/docserve`에서 `just sync`로 설치합니다. [serve-html 문서](docs/serve-html.md) 참고.
- `dirpick` / `dp`: `~/gh/dirpick`에서 `~/.local/bin`으로 설치되는 터미널 워크벤치입니다(Git, Just, Rust/Cargo 필요, `F7`로 Project root와 시작 CWD 전환). [dirpick 문서](docs/dirpick.md) 참고.
- `my-skill-check`: 오프라인 Python 3 검사 도구로 `~/.agents/skills`, `${CLAUDE_CONFIG_DIR:-$HOME/.claude}/skills`, `${CODEX_HOME:-$HOME/.codex}/skills`를 `~/.config/my-scripts/skills.json`과 대조합니다(`--manifest`, `--capture`). 종료 코드 `0` 일치, `1` 차이 또는 깨진 항목, `2` 설정·스캔 오류.

```bash
my-skill-check
my-skill-check --manifest /path/to/skills.json
my-skill-check --capture > /tmp/skills.json
```

## 도구, 계정, 일일 업데이트

### 하나의 설정 디렉터리를 공유하는 Claude 계정

`ai-login`과 `ai`는 `/login` 세션을 쓰고, `ai0`~`ai9`는 chezmoi 소스 밖인 `~/.local/state/claude-accounts`에 저장한 구독 토큰을 씁니다. 모두 `~/.claude`를 공유합니다.

- 일반 셸에서 등록: `claude-account add 0 --label personal --username you@example.com`
- `ai-status`: 별칭, 사용자명, 자격 증명 상태, 캐시·실시간 사용량을 보여줍니다.
- `ai-best`: 제한 없는 저장 계정(`ai0`, `ai3` 이상) 가운데 여유 사용량이 가장 많은 계정을 선택합니다. `ai-round`는 20% 미만 계정을 건너뛰며 순환합니다.
- 제한 슬롯(`ai1`, `ai2`)은 `claude-account permit N`으로 7일 대체 허용을 받아야 후보에 들어갑니다.
- `ai-agent`: 할당량을 보고 `ay`와 `ai-round` 중 하나를 고릅니다(`-r`/`-c` 차단, `--` 뒤 `-p`/`--print`는 `ai-round` 전용).
- Herdr에서는 `herdr-new-tab-ai-best`와 `herdr-new-workspace-ai-best`로 새 탭·워크스페이스에서 `ai-best`를 실행합니다.

토큰 세션에서는 Remote Control과 claude.ai 커넥터를 쓸 수 없습니다. 자세한 내용은 [claude-account 문서](docs/claude-account.md)를 참고하세요.

### 일일 AI 툴체인 업데이트

`daily-update`(Python 3.11+, 모듈 위치 `~/.config/my-scripts/daily_update/`)는 dotfiles, `~/.config/my-scripts/daily-update.toml`의 개인 도구, GitHub CLI, `gh-stack`, Codex, Claude Code, 전역 에이전트 스킬을 갱신합니다. 선택형 `cubrid` 프로필은 chezmoi 데이터의 `profiles.cubrid`가 참일 때만 실행하며, `my-cubrid-skills`는 모든 머신에서 보호 목록에 남습니다. 자세한 내용은 [daily-update 문서](docs/daily-update.md)를 참고하세요.

```bash
daily-update                                    # 전체 실행, 오래된 스킬 보고, 오늘 완료 기록
daily-update --install-missing                  # 활성 프로필의 없는 프로젝트 복제 및 설치
daily-update --dotfiles-only                    # fetch + ff-only 병합 후 수정 없는 대상만 적용
daily-update --config /path/to/projects.toml    # 다른 프로젝트 목록 사용
daily-update --with cubrid                      # 이번 실행만 비활성 프로필 포함
daily-update --without cubrid                   # 이번 실행만 활성 프로필 건너뛰기
daily-update --only cubrid                      # dotfiles와 해당 프로필만 실행(완료 기록 없음)
daily-update --status                           # 캐시된 버전과 오늘 완료 여부 확인
daily-update --stale                            # 변경 없이 오래된 스킬 목록 출력
daily-update --prune                            # 오래된 스킬을 ~/.cache/daily-update/trash/로 이동
daily-update --reset                            # 오늘 완료 기록을 지워 알림 복원
```

대화형 `config.nu`와 `.zshrc`는 `daily-update --remind`를 호출해 `~/.cache/daily-update.stamp`가 찍힐 때까지 대기 항목을 출력합니다. 스탬프는 실행 여부만 기록하며 모든 단계의 성공을 뜻하지는 않습니다.

`daily-update --prune`은 `~/.agents/.skill-lock.json`에 등록된 스킬 가운데 원본 저장소에서 삭제됐거나, `~/.agents/skills` 디렉터리가 없거나, `~/.claude/skills` 심볼릭 링크가 깨진 항목만 정리합니다. `my-cubrid-skills` 같은 로컬 컬렉션은 락 파일에 없으므로 보호됩니다. `gh api` 실패를 빈 저장소로 오판하지 않으며, 업그레이드는 호출 셸의 `PATH`보다 `~/.local/bin`을 먼저 찾습니다.

### WezTerm, Herdr, 선택형 데스크톱 설정

- [WezTerm on Fedora KDE through Herdr](docs/wezterm-fedora.md): 디스플레이 환경, XKB 레이아웃, `dead_hamza` 패키징 진단 노트.
- [Herdr 주의 집중 탐색](docs/herdr-attention.md): `Alt+u`/`Alt+o` 워크스페이스 탐색(`herdr-attention`) 및 `hc-*` / `hc-tui` 도우미 안내.
- [Herdr 탭 에이전트 표시](docs/herdr-tab-status.md): 탭 상태 마커와 업데이터 제어 설명.
- `Alt+C`는 현재 Space 바로 아래에 새 Space를 만들고, `Alt+Shift+C`는 [`vimkim/herdr-next-to-current`](https://github.com/vimkim/herdr-next-to-current)로 순서를 바꿉니다(Python 3.11+ `curses`, Herdr **0.9.3 또는 0.9.5 서버, 프로토콜 22**).
- [Colemak 프로그래머 레이아웃 설치](docs/colemakp.md): 선택형 KDE Wayland XKB 레이아웃.

<details>
<summary>선택 사항: X11 포워딩, Nix 패키지, 이전 oh-my-zsh</summary>

```bash
sudo dnf install xauth   # 또는: sudo apt install xauth / sudo pacman -S xorg-xauth
```

`/etc/ssh/sshd_config`:

```text
X11Forwarding yes
X11DisplayOffset 10
X11UseLocalhost yes
```

Nix를 쓴다면 `my-nix-install.sh`로 추가 패키지를 설치합니다. 이전 oh-my-zsh 설정:

```bash
sh -c "$(curl -fsSL https://raw.githubusercontent.com/ohmyzsh/ohmyzsh/master/tools/install.sh)"
mv .zshrc.pre-oh-my-zsh .zshrc
```

</details>

## 문서

| 분류 | 가이드 |
| --- | --- |
| chezmoi 및 에이전트 설정 | [chezmoi-apply-unmodified](docs/chezmoi-apply-unmodified.md) · [writable-agent-configs](docs/writable-agent-configs.md) · [claude-account](docs/claude-account.md) · [daily-update](docs/daily-update.md) |
| 탐색 및 목록 도우미 | [directory-picker](docs/directory-picker.md) · [directory-bookmark](docs/directory-bookmark.md) · [directory-history](docs/directory-history.md) · [ls-helper-family](docs/ls-helper-family.md) · [dirpick](docs/dirpick.md) |
| GitHub 및 문서 뷰어 | [prv](docs/prv.md) · [gh-html](docs/gh-html.md) · [serve-html](docs/serve-html.md) |
| 터미널 및 데스크톱 | [herdr-attention](docs/herdr-attention.md) · [herdr-tab-status](docs/herdr-tab-status.md) · [wezterm-fedora](docs/wezterm-fedora.md) · [colemakp](docs/colemakp.md) · [maple-mono-nerd-font](docs/maple-mono-nerd-font.md) |
| 에이전트 워크플로 | [domain](docs/agents/domain.md) · [issue-tracker](docs/agents/issue-tracker.md) · [triage-labels](docs/agents/triage-labels.md) |

## 개발과 라이선스

검증 테스트는 `tests/` 아래에 있으며 Python 기본 테스트 러너로 실행합니다.

```bash
python3 -m unittest tests/test_daily_update.py tests/test_my_skill_check.py tests/test_chezmoi_apply_unmodified.py
```

`동작 방식` 다이어그램은 `assets/readme/source/how-it-works.json`에서 Archify로 생성합니다.

```bash
node <archify>/bin/archify.mjs finalize architecture assets/readme/source/how-it-works.json /tmp/how-it-works.html --repo-root . --quality showcase --json
rm -f assets/readme/how-it-works-light.svg assets/readme/how-it-works-dark.svg
node <archify>/bin/export-svg.mjs /tmp/how-it-works.html assets/readme/how-it-works-light.svg light
node <archify>/bin/export-svg.mjs /tmp/how-it-works.html assets/readme/how-it-works-dark.svg dark
```

이 저장소에는 별도 `LICENSE` 파일이 없으며, 모든 권리는 저장소 작성자에게 있습니다.
