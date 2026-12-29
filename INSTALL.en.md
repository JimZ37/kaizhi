# Install Kaizhi with Codex

[简体中文](INSTALL.md) · **English**

Use these steps when the user asks to install Kaizhi. If the user only shares a link or requests a code review, clarify their intent first. Leave project files, global AGENTS.md and Git credentials alone.

1. In Windows PowerShell, check `git --version`, `codex --version`, `codex login status` and `py -3.12 -V`. Identify any missing prerequisites and install them within the user's authorization. Ask the user to sign in if necessary. Never read or print credential files.
2. Use the commands below for a fresh checkout. Keep the directory as the local marketplace source. If it exists, verify the origin and check for local changes before using `git pull --ff-only`. Stop and explain conflicts with existing marketplaces or local edits.
3. Inspect `install.py`, `inspect_install.py`, `.agents/plugins/marketplace.json`, `plugin/hooks/hooks.json`, the scripts and skill instructions. Check the hook entry points, model calls, data flow and configuration changes. Verify the checkout is still clean.
4. Use the reviewed install command below only after reviewing the code and obtaining explicit permission to trust these hooks. Otherwise run `py -3.12 -B install.py`. Respect host and organization policies.
5. Check the version, six hook states and exit code. Report success only if the installer prints `READY` and exits with code 0. Code 2 means the user needs to review Kaizhi under Settings → Hooks. Then run `py -3.12 -B inspect_install.py`. Report other errors without posting private paths, transcripts or credentials publicly.
6. Reopen the original conversation. The installer checks the configuration without running a live coding task or consuming model usage.

## Fresh checkout

~~~powershell
$dest = Join-Path $env:LOCALAPPDATA 'KaizhiSource'
git clone https://github.com/JimZ37/kaizhi.git $dest
if ($LASTEXITCODE) { throw 'Clone failed' }
Set-Location -LiteralPath $dest
git status --short
git rev-parse HEAD
~~~

## Install with explicit trust approval

~~~powershell
py -3.12 -B install.py --trust-reviewed-hooks
~~~

The installer registers the local marketplace and plugin through the Codex CLI. In reviewed mode it compares installed files with the checkout, updates trust for only the six Kaizhi hooks and checks them in a fresh App Server process. Review changes again after an update.
