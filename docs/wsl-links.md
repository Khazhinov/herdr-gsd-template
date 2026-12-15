# Open WSL paths in Windows Explorer with Ctrl+click

English | [Русский](wsl-links.ru.md)

Give an agent a link to this revision and the request “Install WSL Explorer links”. For a PR, check out its head or the exact commit, since the default branch may predate this feature. Read the installer and handler before running them. This is a standalone UI mod. Skip bootstrap, GSD, project overlays, Mission Control and other mods.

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

## 3. Optional agent link formats

The handler works without changing agent instructions. Keep existing output conventions, including copyable Windows paths. Use the examples below only when the user explicitly requests different formatting and the active rules permit it. Back up any instructions before editing. Keep changes local. For Codex check `$CODEX_HOME/AGENTS.md` (default `~/.codex/AGENTS.md`). For Antigravity CLI check `~/.gemini/GEMINI.md`. Other clients can use the same formats if they pass the click to Herdr.

**Codex.** Replace DISTRO below with the exact local distro from the installer output. Insert the rule once, in the user's preferred language.

~~~text
In local Herdr chat on this WSL machine (HC_TERMINAL_ID is set), always show each local file or directory offered to open as a complete, unencoded absolute Linux path in inline code on its own line. Keep line numbers, columns and ranges in separate prose.

When allowed, also include a named Markdown link using [label](https://wsl.localhost/DISTRO/absolute/path). Expand ~ first, percent-encode each UTF-8 path segment, preserve slashes and omit coordinates, query strings and fragments. If the active model or client forbids or cannot render the HTTPS form, use just the standalone path. Avoid substituting a Markdown link to a Linux path or file: URI. Apply this fallback after model switches and session resumes too. Keep ordinary links for web pages, shared documents and other terminals.
~~~

**Antigravity CLI (agy).** Use this rule instead in its global instructions. In agy 1.5.30 a named HTTPS link can display the label followed by the entire URL, even with OSC 8 enabled. A file URI renders as one clickable path, which can be relative to the workspace. The client chooses the displayed path.

~~~text
In local agy replies inside Herdr (HC_TERMINAL_ID set), use one compact Markdown link per local file or folder, e.g. [name](file:///absolute/path/name). Expand ~ and percent-encode each UTF-8 segment of the absolute Linux path. Preserve slashes. Keep line numbers separate and links outside code spans. Do not repeat the path or URL unless requested. If file URIs are unavailable, use just the absolute path in inline code on its own line. Preserve normal web links, shared documents and other terminals.
~~~

Check each client independently. Codex can change formatting rules on model switches. A click consumed by a client's preview never reaches the mod. A standalone path remains copyable even when the terminal cannot detect it as a whole (for example, a path containing spaces).

The handler first tests the literal filesystem path. If missing, it retries without a trailing `:81`, `:81:15`, `:81-95`, `#L81`, `#L81-95` or `#L81-L95`, even without line metadata. URL fragments are discarded before decoding. Encode a literal hash as `%23`. Explorer selects the file without jumping to a line.

The HTTPS form is a local routing convention. No web server is required. Outside the configured terminal a browser may try to open the address. Never publish private paths.

## 4. Verify and roll back

Start a fresh session for each configured agent in the connected terminal. Repeat after resume or a model switch. When testing the optional formats, in Codex ask for a reference to line 81 with HTTPS links explicitly disabled and verify that the path stands alone with coordinates in separate prose. In agy verify that a workspace file appears as one clickable path without a trailing URL. Ask both agents for links to a file and its directory. Ctrl+click both labels. Explorer must select the file and open the directory respectively. Also check a name containing spaces, an ordinary web link and an unlabelled Linux path. A syntax check cannot prove click routing. If the agent opens a preview, inspect the actual Markdown destination and loaded global rules. If a browser opens, check the exact distro, source machine, active layout and handler order. Report which tests were performed.

To undo, remove only the added handler entry from each affected personal layout and restore any agent link rules you changed. Switch back to the original layout if cloned. Move the installed mod outside the mods directory only after checking other layouts for references. Preserve subsequent edits.

For maintainers, run `bash tests/wsl-links.sh` with Node.js and Python. It uses a temporary filesystem and runs the handler shell with a stub for wslpath and a simulated Explorer.
