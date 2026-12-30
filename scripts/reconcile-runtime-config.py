#!/usr/bin/env python3
"""Re-apply starter-owned runtime settings after the GSD installer rewrites
runtime files. Owns only marked blocks and one settings key:

  .claude/CLAUDE.md        <!-- GSD-HERDR-STARTER --> block
  .codex/config.toml       # GSD-HERDR-PEER-CONFIG block (worker fan-out off)
  .claude/settings.json    statusLine -> orch.py statusline-tap (Claude quota)

The tap chains to the user's global statusline, so nothing visible changes.
An existing project statusLine is kept and chained after the tap.
"""

import json
import re
import shlex
import sys
import tomllib
from pathlib import Path

root = Path(__file__).resolve().parents[1]

claude = root / ".claude/CLAUDE.md"
claude.parent.mkdir(parents=True, exist_ok=True)
block = (root / ".orchestration/claude-owner-block.md").read_text().strip()
text = claude.read_text() if claude.exists() else ""
pat = re.compile(r"<!-- GSD-HERDR-STARTER:BEGIN -->.*?<!-- GSD-HERDR-STARTER:END -->", re.S)
text = (
    pat.sub(lambda _m: block, text)
    if pat.search(text)
    else text.rstrip() + ("\n\n" if text.strip() else "") + block + "\n"
)
claude.write_text(text)

settings = root / ".claude/settings.json"
data = (
    json.loads(settings.read_text()) if settings.exists() and settings.read_text().strip() else {}
)
tap = 'python3 "${CLAUDE_PROJECT_DIR:-.}/scripts/orch.py" statusline-tap'
cur = (data.get("statusLine") or {}).get("command", "")
if "statusline-tap" not in cur:
    # Chain an existing project statusline after the tap; empty chain means
    # the tap runs the user's global statusline itself.
    cmd = tap + (" -- " + shlex.quote(cur) if cur else "")
    data["statusLine"] = {"type": "command", "command": cmd}
    settings.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")

codex = root / ".codex/config.toml"
codex.parent.mkdir(parents=True, exist_ok=True)
begin, end = "# GSD-HERDR-PEER-CONFIG:BEGIN", "# GSD-HERDR-PEER-CONFIG:END"
managed = f"""{begin}
[agents]
enabled = false
max_concurrent_threads_per_session = 1
max_depth = 0

[features.multi_agent_v2]
enabled = false
max_concurrent_threads_per_session = 1
{end}"""
if not codex.exists() or not codex.read_text().strip():
    codex.write_text(managed + "\n")
else:
    text = codex.read_text()
    installer = re.search(r"(?m)^# GSD Agent Configuration .*managed by gsd-core installer.*$",
                          text)
    if installer and re.search(r"(?m)^\[agents\]\s*$", text[installer.end():]):
        # GSD can append its own [agents] after the starter block. Keep the
        # feature guard and leave the installer's table and user settings alone.
        if begin in text and end in text:
            guard = managed[managed.index("[features.multi_agent_v2]"):]
            updated = re.sub(re.escape(begin) + r".*?" + re.escape(end),
                             lambda _: begin + "\n" + guard, text, flags=re.S)
            tomllib.loads(updated)
            codex.write_text(updated)
        # GSD is installed for Codex too (an owner-capable Codex). The GSD
        # installer owns [agents]; the worker contract forbids fan-out instead.
        print("note: [agents] managed by the GSD installer")
    elif begin not in text or end not in text:
        print(
            "Codex config exists but the starter marker block is missing.\n"
            "Merge the block from scripts/reconcile-runtime-config.py into .codex/config.toml "
            "(without duplicating [agents] tables), then rerun.",
            file=sys.stderr,
        )
        raise SystemExit(3)
    else:
        text = re.sub(
            re.escape(begin) + r".*?" + re.escape(end), lambda _m: managed, text, flags=re.S
        )
        codex.write_text(text.rstrip() + "\n")

# Prefer the terminal-local app server when the project has no explicit choice.
text = codex.read_text()
features = tomllib.loads(text).get("features", {})
if "daemon_auto_start" not in features:
    table = r'(?m)^\s*\[features\][ \t]*(?:#[^\n]*)?$'
    if re.search(table, text):
        updated = re.sub(table, lambda match: match.group() + "\ndaemon_auto_start = false", text, count=1)
    else:
        updated = text + "\n[features]\ndaemon_auto_start = false\n"
    try:
        tomllib.loads(updated)
    except tomllib.TOMLDecodeError:
        # An inline features table is already sealed in TOML. Keep it intact.
        print("note: set features.daemon_auto_start to false in the existing Codex config if needed")
    else:
        codex.write_text(updated)

# Preserve generated/vendor hooks and install our idempotent startup handler.
startup = "python3 " + shlex.quote(str(root / "scripts/session-start.py")) + " --hook"
def add_startup(data):
    groups = data.setdefault("hooks", {}).setdefault("SessionStart", [])
    for group in groups:
        group["hooks"] = [h for h in group.get("hooks", []) if h.get("command") != startup]
    groups[:] = [group for group in groups if group.get("hooks")]
    groups.append({"hooks": [{"type": "command", "command": startup, "timeout": 40}]})
    return data

hook_path = root / ".codex/hooks.json"
hook_data = json.loads(hook_path.read_text() or "{}") if hook_path.exists() else {}
hook_path.write_text(json.dumps(add_startup(hook_data), indent=2) + "\n")
data = json.loads(settings.read_text()) if settings.exists() else {}
settings.write_text(json.dumps(add_startup(data), indent=2) + "\n")

# Antigravity groups hooks by name, then by event.
if (root / ".agents/gsd-core").is_dir():
    hook_path = root / ".agents/hooks.json"
    data = json.loads(hook_path.read_text()) if hook_path.exists() else {}
    data["herdr-owner-start"] = {"SessionStart": [
        {"type": "command", "command": startup + " --antigravity", "timeout": 40}
    ]}
    hook_path.write_text(json.dumps(data, indent=2) + "\n")

print("runtime config reconciled")
