#!/usr/bin/env bash
set -euo pipefail
ROOT=$(git rev-parse --show-toplevel 2>/dev/null || pwd)
cd "$ROOT"

# shellcheck disable=SC1091
source "$ROOT/.orchestration/versions.env"

MR="$ROOT/.orchestration/merge-required"
if [[ -d "$MR" ]] && find "$MR" -type f -print -quit | grep -q .; then
  echo "unresolved orchestration overlay conflicts:" >&2
  find "$MR" -type f -print >&2
  echo "merge these files into the repository, remove merge-required copies, then rerun bootstrap" >&2
  exit 5
fi

need(){ command -v "$1" >/dev/null || { echo "missing dependency: $1" >&2; exit 2; }; }
for x in git node npm npx python3 hc; do need "$x"; done

runtime=$(PYTHONPATH=scripts python3 - <<'PYR'
from orchlib import config
cfg = config.load(".")
owner = cfg["agents"][cfg["routing"]["owner"]]
print(owner.get("gsd_runtime", ""))
PYR
)
case "$runtime" in
  antigravity) owner_cli=agy ;;
  claude|codex) owner_cli=$runtime ;;
  *) echo "unsupported GSD owner runtime: $runtime" >&2; exit 2 ;;
esac
need "$owner_cli"
./scripts/version-check.py ${BOOTSTRAP_STRICT:+--strict}

echo "Installing GSD Core $GSD_VERSION for $runtime (project-local)..."
npx --yes "@opengsd/gsd-core@$GSD_VERSION" "--$runtime" --local

# Workers are not GSD owners, so GSD is installed only for the owner runtime.
# Promoting another runtime to owner includes installing GSD for it.
./scripts/reconcile-runtime-config.py

mkdir -p docs/orch .orchestration/runtime
./scripts/self-check.sh --offline

cat <<TXT
Bootstrap complete.

  1. Open the repository in Herdr App (or any terminal with herdr-core hc).
  2. Start the owner: $owner_cli
     In an already open owner session, run python3 scripts/session-start.py from the root once.
  3. First prompt:
       Initialize this repository according to AGENTS.md: run doctor,
       start the orchestration hub, show quotas and routing, then wait for my GSD command.
  4. New project: /gsd-new-project      Existing code: /gsd-onboard
  5. Then: ./scripts/apply-gsd-policy.py

Mission Control in Herdr App: ./scripts/herdr-app-install.sh
TXT
