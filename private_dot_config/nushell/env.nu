# Keep env.nu free of generated shell state. Mise is exposed through its
# stable shim directory in config.nu; direnv owns project-local environment
# changes, including PATH entries.

$env.TMPDIR = ($env.HOME | path join 'tmp')
# Prefer the allocated NVMe directory when its tmp directory can be created.
if ('/mnt/nvme/data-5' | path type) == 'dir' {
    try {
        mkdir /mnt/nvme/data-5/tmp
        $env.TMPDIR = '/mnt/nvme/data-5/tmp'
    } catch { }
}

# Claude Code cannot run its Bash tool in nu, so it auto-picks zsh before bash.
# Pin bash for Claude Code only; SHELL and the login shell stay nu.
$env.CLAUDE_CODE_SHELL = (
    ['/home/linuxbrew/.linuxbrew/bin/bash' '/bin/bash']
    | where {|p| $p | path exists }
    | first
)

# CUBRID engine checkout that cubrid-tcr check reads for fix commits.
$env.TCR_ENGINE_REPO = ($env.HOME | path join gh/cb/develop)

# Bun global tools (omp, ...). Appended so mise's bun wins over ~/.bun/bin/bun.
use std "path add"
if ('~/.bun/bin' | path expand | path exists) {
    path add --append ~/.bun/bin
}

# Share a single Playwright-cached Chromium binary across docserve-check and archify.
let pw_chromium_wrapper = ($env.HOME | path join '.local/bin/playwright-chromium')
let pw_browsers_dir = ($env.PLAYWRIGHT_BROWSERS_PATH? | default ($env.HOME | path join '.cache/ms-playwright'))
if ($pw_chromium_wrapper | path exists) and ($pw_browsers_dir | path exists) and (
    (glob ($pw_browsers_dir | path join 'chromium-*/chrome-linux64/chrome') | is-not-empty)
    or (glob ($pw_browsers_dir | path join 'chromium-*/chrome-linux/chrome') | is-not-empty)
) {
    if ($env.SERVE_HTML_CHROMIUM_EXECUTABLE? | is-empty) {
        $env.SERVE_HTML_CHROMIUM_EXECUTABLE = $pw_chromium_wrapper
    }
    if ($env.ARCHIFY_CHROME? | is-empty) {
        $env.ARCHIFY_CHROME = $pw_chromium_wrapper
    }
}
