#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)
cd "$ROOT"

echo "== static =="
./scripts/self-check.sh --offline

echo "== overlay =="
./tests/test_overlay.sh

echo "== reconcile =="
python3 ./tests/test_reconcile.py
python3 ./tests/test_session_start.py

echo "== routing, quotas, worker lifecycle (fake herdr-core) =="
python3 ./tests/test_orch.py
python3 ./tests/test_advice.py
python3 -m unittest discover -s tests -p test_report_notifications.py

node tests/mission-control.mjs
echo "template test suite: PASS"
