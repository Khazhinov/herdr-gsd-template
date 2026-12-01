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
