"""Exercise the installed GSD CLI against a disposable project."""
import json
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

src = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(src / "scripts"))
from orchlib import config, state

with tempfile.TemporaryDirectory() as td:
    root = Path(td)
    for name in ("scripts", ".orchestration"):
        shutil.copytree(src / name, root / name, ignore=shutil.ignore_patterns("runtime", "*.local.toml"))
    (root / ".agents").mkdir()
    (root / ".agents/gsd-core").symlink_to(src / ".agents/gsd-core")
    tool = root / ".agents/gsd-core/bin/gsd-tools.cjs"
    assert state.gsd_tools(root) == str(tool)
    hooks = json.loads((src / ".agents/hooks.json").read_text())
    assert "gsd-check-update" in hooks
    startup, = hooks["herdr-owner-start"]["SessionStart"]
    assert startup["command"].endswith("--hook --antigravity")
    planning = root / ".planning"
    phase = planning / "phases/01-demo"
    phase.mkdir(parents=True)
    (planning / "ROADMAP.md").write_text(
        "# Roadmap\n## Phases\n- [ ] **Phase 1: Demo** - Show one task\n"
        "### Phase 1: Demo\n**Goal**: Show one task\n")
    (phase / "01-01-PLAN.md").write_text("""---
phase: 01-demo
plan: 01
type: execute
wave: 1
depends_on: []
files_modified: [a.txt]
autonomous: true
---
<objective>
**Wave 1 Slot 1/6 (isolated worktree):** Save the first file
Run the test in isolation.
</objective>
<tasks>
<task type="auto">
<name>First task</name>
<files>a.txt</files>
<action>Write a</action>
<verify>test -f a.txt</verify>
<done>File exists</done>
</task>
</tasks>
""")
    target = planning / "config.json"
    target.write_text('{"workflow":{"custom":true,"cross_runtime_execution":true}}')
    for index, owner in enumerate(("antigravity", "claude", "codex", "antigravity")):
        if index:
            (root / ".orchestration/routing.local.toml").write_text(f'owner = "{owner}"\n')
        subprocess.run([sys.executable, "scripts/apply-gsd-policy.py"], cwd=root, check=True)
        data = json.loads(target.read_text())
        assert data["runtime"] == owner and data["workflow"]["custom"]
    assert "models" not in data
    (root / ".codex").mkdir()
    (root / ".codex/gsd-core").symlink_to(src / ".agents/gsd-core")
    assert state.gsd_tools(root, "codex") == str(root / ".codex/gsd-core/bin/gsd-tools.cjs")
    assert state.gsd_query(root, tool, "config-get", "runtime") == "antigravity"
    for key, value in (("cross_ai_execution", False), ("cross_runtime_execution", False),
                       ("post_merge_gate", "always")):
        assert state.gsd_query(root, tool, "config-get", "workflow." + key) == value, key
    result = state.planning(config.load(root))
    first = result["phases"][0]
    assert first["plans"][0]["title"] == "Save the first file", result
    assert first["goal"] == "Show one task" and first["plans"][0]["tasks"][0]["name"] == "First task", result
    md = planning / "STATE.md"
    original = ("---\nstopped_at: release #42\n---\n## Current Position\n\nPhase: 1\n"
                "Status: Planned\n\n```\nPlan: 7 of 8\n```\n")
    md.write_text(original)
    command = ["node", "scripts/phase-state.cjs"]
    assert subprocess.run(command, cwd=root, capture_output=True).returncode == 1
    assert md.read_text() == original
    for _ in range(2):
        subprocess.run(command + ["--repair", "--plans", "1"], cwd=root, check=True)
        assert md.read_text().replace("Total Plans in Phase: 1\n", "") == original
    subprocess.run(command, cwd=root, check=True)
    assert (planning / "state.json").exists()
    subprocess.run(["node", str(tool), "query", "state.begin-phase", "--phase", "1",
                    "--name", "Demo", "--plans", "1"], cwd=root, check=True)
    assert "Executing Phase 1" in md.read_text()
    snapshot = state.planning(config.load(root))
    assert snapshot["status"] == "executing" and snapshot["stopped_at"] is None
    live = state.live_planning(snapshot, [{"state": "running", "plan": "01-01"}])
    assert live["active_plans"] == ["01-01"] and live["phases"][0]["status"] == "executing"
    print("GSD policy, phase state and dashboard: PASS")
