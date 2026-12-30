#!/usr/bin/env python3
import json
import sys
from pathlib import Path

from orchlib import config

root = Path(__file__).resolve().parents[1]
target = root / ".planning/config.json"
overlay = root / ".orchestration/gsd-policy.overlay.json"

if not target.exists():
    print("missing .planning/config.json; run GSD new-project/onboard first", file=sys.stderr)
    raise SystemExit(2)


data = json.loads(target.read_text())
policy = json.loads(overlay.read_text())
cfg = config.load(root)
owner = cfg["routing"]["owner"]
runtime = cfg["agents"][owner].get("gsd_runtime")
if not runtime:
    raise SystemExit(f"owner {owner} needs an explicit gsd_runtime")
policy["runtime"] = runtime
config.merge(data, policy)
target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n")
print("GSD orchestration policy applied")
print("ownership remains controlled by .orchestration/routing.toml, not by GSD runtime")
