# Ctrl+click → Windows Explorer from Herdr on WSL

Give an agent a link to this revision and the request “Install WSL Explorer links, including my agent rules”. For a PR, check out its head or the exact commit, since the default branch may predate this feature. Read the installer and handler before running them. This is a standalone UI mod. Skip bootstrap, GSD, project overlays, Mission Control and other mods.

## 1. Identify the environment

Use Windows Herdr App with terminal link handlers (tested on 0.1.20), WSL2, Python 3.11+ and a Herdr machine connected to that local distro. An unrelated remote Linux server cannot be opened with local Explorer. On a clean installation, start Herdr, connect the WSL machine in Machines and focus its terminal. If the connection is missing, finish that setup first. Do not guess machine names or change SSH settings.

Run from the checked-out repository in the target WSL distro. Adjust paths for a nonstandard installation. Use the Windows profile, which may differ from the Linux user.

```bash
win_profile=$(cmd.exe /d /c 'echo %USERPROFILE%' | tr -d '\r')
local_app=$(cmd.exe /d /c 'echo %LOCALAPPDATA%' | tr -d '\r')
config="$(wslpath -u "$win_profile")/.config/herdr-app"
app="$(wslpath -u "$local_app")/Programs/herdr-app/herdr-app.exe"
"$app" status
wsl.exe --list --quiet
wslpath -w "$HOME"
```

Set `machine` to the machine prefix before the slash in the focused WSL space ID from status. Set `distro` to the exact registered distribution name shown by WSL. Confirm the home UNC path points to that distro. The installer accepts ASCII letters, digits, dots, underscores and hyphens, beginning with a letter or digit.

## 2. Install into a personal layout

Record the current layout and errors. On a fresh stock `main` layout, duplicate it first. For other stock layouts substitute their actual name. Choose an unused clone name. Skip cloning when already on a personal layout.

```bash
"$app" do layout.clone '{"name":"main","as":"explorer-links"}'
"$app" status
```

Back up the active personal layout JSON outside the layouts directory **before** installation. Herdr can register new handlers automatically. Preserve existing mods and choices.

```bash
python3 scripts/install-wsl-links.py --home "$config" --machine "$machine" --distro "$distro"
"$app" check "$(wslpath -w "$config/mods/wsl-link-handler")"
"$app" status
```

Stop on errors. Identical installs are safe to repeat. If the mod differs, compare it and back it up outside the mods directory before any replacement. Do not copy the source JS directly, as the installer renders local settings and creates the manifest.

Inspect the active personal layout under `layouts`. Ensure its root `link_handlers` array contains `wsl-link-handler` once, before handlers that would consume these URLs or paths. If missing, insert the name, preserving all other entries and fields. With no prior handlers the field is `"link_handlers": ["wsl-link-handler"]`. Check status again. Never edit shipped layouts or runtime state.

## 3. Required — update agent link rules

Installing the mod alone leaves ordinary named Markdown links subject to the agent's own preview. Update the global instructions of each requested agent in WSL. For Codex use `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`). For Antigravity CLI (agy) check `~/.gemini/GEMINI.md`. Verify the active instruction location if customized. Back up each file and reconcile conflicting file-link rules in place. Preserve unrelated guidance. Keep these user-specific changes outside this repository.

Replace DISTRO below with the exact local distro from the installer output. Insert the rule once, in the user's preferred language.

> In local Herdr chat on this WSL machine (HC_TERMINAL_ID is set), provide a named Markdown link for every local file or directory offered to open. Use `[label](https://wsl.localhost/DISTRO/absolute/path)` with the real absolute Linux path appended to the distro name. Encode each path segment as UTF-8 percent escapes, keeping slash separators. Encode spaces, #, ? and % as %20, %23, %3F and %25. Expand ~ first. Omit line and column suffixes and fragments from the URL. Show the full unencoded absolute path separately in inline code. Avoid file: URIs and plain Linux paths as Markdown destinations in Herdr. Keep normal links for web pages, other terminals and shared documents.

The HTTPS form is a local routing convention. No web server is required. Outside the configured terminal a browser may try to open the address. Never publish private paths.

## 4. Verify and roll back

Start a new agent session in the connected terminal. Ask it for named links to an existing file and its directory, plus their copyable paths. Ctrl+click both labels. Explorer must select the file and open the directory respectively. Also check a name containing spaces, an ordinary web link and an unlabelled Linux path. A syntax check cannot prove click routing. If the agent opens a preview, inspect the actual Markdown destination and loaded global rules. If a browser opens, check the exact distro, source machine, active layout and handler order. Report which tests were performed.

To undo, remove only the added handler entry from each affected personal layout and restore prior agent link rules. Switch back to the original layout if cloned. Move the installed mod outside the mods directory only after checking other layouts for references. Preserve subsequent edits.

For maintainers, run `bash tests/wsl-links.sh` with Node.js and Python. It creates a disposable configuration and mocks the Herdr execution boundary.
