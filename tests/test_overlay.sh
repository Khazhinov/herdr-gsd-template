#!/usr/bin/env bash
set -euo pipefail
SOURCE=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
TMP=$(mktemp -d)
trap 'rm -rf "$TMP"' EXIT

target="$TMP/existing"
mkdir -p "$target"
git -C "$target" init -q
git -C "$target" config user.email test@example.invalid
git -C "$target" config user.name "Template Test"

mkdir -p "$target/.claude" "$target/.codex" "$target/.agents/skills/gsd-context-discipline" "$target/scripts"
printf 'existing agents\n' >"$target/AGENTS.md"
printf 'existing claude\n' >"$target/.claude/CLAUDE.md"
printf 'existing codex\n' >"$target/.codex/config.toml"
printf 'existing skill\n' >"$target/.agents/skills/gsd-context-discipline/SKILL.md"
printf '#!/bin/sh\necho existing\n' >"$target/scripts/bootstrap.sh"
chmod +x "$target/scripts/bootstrap.sh"

"$SOURCE/scripts/install-into-repo.sh" "$target" >/dev/null

grep -qx 'existing agents' "$target/AGENTS.md"
grep -qx 'existing claude' "$target/.claude/CLAUDE.md"
grep -qx 'existing codex' "$target/.codex/config.toml"
grep -qx 'existing skill' "$target/.agents/skills/gsd-context-discipline/SKILL.md"
grep -q 'echo existing' "$target/scripts/bootstrap.sh"

test -f "$target/.orchestration/versions.env"
test -f "$target/.orchestration/agents.toml"
test -f "$target/.orchestration/routing.toml"
test -f "$target/scripts/orch.py"
test -f "$target/scripts/orchlib/route.py"
test -f "$target/herdr-app/gsd-mission-control/main.js"
test -f "$target/herdr-app/files-custom/main.js"
test -f "$target/herdr-app/files-custom/mod.json"
grep -qxF '.orchestration/worktrees/' "$target/.gitignore"
grep -qxF '.orchestration/runtime/' "$target/.gitignore"
git -C "$target" check-ignore -q .agents/hooks.json
git -C "$target" check-ignore -q .agents/mcp_config.json
! git -C "$target" check-ignore -q .agents/skills/gsd-context-discipline/SKILL.md
! git -C "$target" check-ignore -q .agents/skills/project/SKILL.md
# second install must not duplicate ignore lines
"$SOURCE/scripts/install-into-repo.sh" "$target" >/dev/null
[[ $(grep -cxF '.orchestration/worktrees/' "$target/.gitignore") -eq 1 ]]
test -f "$target/.orchestration/merge-required/AGENTS.md"
test -f "$target/.orchestration/merge-required/.claude/CLAUDE.md"
test -f "$target/.orchestration/merge-required/.codex/config.toml"
test -f "$target/.orchestration/merge-required/.agents/skills/gsd-context-discipline/SKILL.md"
test -f "$target/.orchestration/merge-required/scripts/bootstrap.sh"

# bootstrap must fail closed while conflicts remain (before reaching runtime tools).
set +e
( cd "$target" && ./.orchestration/merge-required/scripts/bootstrap.sh >/dev/null 2>"$TMP/bootstrap.err" )
rc=$?
set -e
[[ $rc -eq 5 ]]
grep -q 'unresolved orchestration overlay conflicts' "$TMP/bootstrap.err"

# Reinstalling Mission Control from a fresh main layout keeps both pieces of Git Graph.
python3 - "$SOURCE" "$TMP" <<'PY'
import json
import os
import subprocess
import sys
from pathlib import Path

source, temp = map(Path, sys.argv[1:])
home = temp / "app"
layouts = home / "layouts"
layouts.mkdir(parents=True)

def block(id, mod):
    return {"id": id, "type": "block", "content": {"mod": mod}}

main = {"id": "root", "type": "column", "children": [
    block("tabs", "tabs"),
    {"id": "work-body", "type": "row", "children": [
        {"id": "panel", "type": "column", "children": [
            {"id": "panel-body", "type": "stack", "children": [block("files", "files")]}
        ]}
    ]}
]}
(layouts / "main.json").write_text(json.dumps(main))
mission = layouts / "gsd-mission-control.json"
env = dict(os.environ, HERDR_APP_HOME=str(home), HERDR_APP_BIN=str(temp / "no-herdr"))

def install():
    subprocess.run([source / "scripts/herdr-app-install.sh"], env=env, check=True,
                   capture_output=True, text=True)
    tabs, body = json.loads(mission.read_text())["children"]
    panel, dashboard = body["children"]
    assert dashboard["content"]["mod"] == "gsd-mission-control"
    return tabs, panel["children"][0]["children"]

tabs, panels = install()
assert tabs == block("tabs", "tabs")
assert panels == [block("files", "files-custom")]

previous = json.loads(mission.read_text())
tabs, body = previous["children"]
tabs["content"]["mod"] = "tabs-graph"
graph = block("graph", "git-graph")
body["children"][0]["children"][0]["children"].append(graph)
mission.write_text(json.dumps(previous))
for _ in range(2):
    tabs, panels = install()
    assert tabs == block("tabs", "tabs-graph")
    assert panels == [block("files", "files-custom"), graph]
PY

# herdr-app-install.sh must install files-custom and wire it into gsd-mission-control.json
herdr_home="$TMP/herdr-home"
mkdir -p "$herdr_home/layouts"
cat >"$herdr_home/layouts/main.json" <<'JSON'
{
  "id": "root",
  "type": "row",
  "children": [
    { "id": "sidebar", "type": "column", "children": [] },
    {
      "id": "work-body",
      "type": "row",
      "children": [
        { "id": "files", "type": "block", "content": { "mod": "files" } }
      ]
    }
  ]
}
JSON
HERDR_APP_HOME="$herdr_home" HERDR_APP_BIN="/nonexistent/herdr-app" \
  "$SOURCE/scripts/herdr-app-install.sh" >/dev/null 2>&1
test -f "$herdr_home/mods/files-custom/main.js"
test -f "$herdr_home/mods/files-custom/mod.json"
test -f "$herdr_home/mods/files-custom/file-plus.svg"
test -f "$herdr_home/mods/files-custom/NOTICE.txt"
python3 - "$herdr_home/layouts/gsd-mission-control.json" <<'PY'
import json, sys
layout = json.load(open(sys.argv[1]))
def find(n, i):
    if n.get("id") == i:
        return n
    for c in n.get("children", []):
        r = find(c, i)
        if r:
            return r
files = find(layout, "files")
assert files and files["content"]["mod"] == "files-custom", files
PY

echo "overlay test: PASS"
