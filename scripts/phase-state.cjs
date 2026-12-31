// Check the installed GSD contract. Repairs are explicit owner actions.
const fs = require("node:fs");
const path = require("node:path");
const { isDeepStrictEqual } = require("node:util");
const root = process.cwd();
const args = process.argv.slice(2);
const repair = args[0] === "--repair";
if (args.length && !(repair && (args.length === 1 ||
    (args.length === 3 && args[1] === "--plans" && /^[1-9][0-9]*$/.test(args[2]))))) {
  throw Error("usage: node scripts/phase-state.cjs [--repair [--plans N]]");
}
if (repair && process.env.ORCH_WORKER === "1") throw Error("owner only");
if (process.env.GSD_PROJECT || process.env.GSD_WORKSTREAM) throw Error("select the main planning root first");
const lib = [".agents", ".claude", ".codex"].map(d => path.join(root, d, "gsd-core/bin/lib"))
  .find(d => fs.existsSync(path.join(d, "state-contract.cjs")));
if (!lib) throw Error("install the pinned local GSD Core first");
const ctx = require(lib + "/project-context.cjs").resolveProjectContext(root);
const { transitionCore } = require(lib + "/state-transition.cjs");
const { stateCurrentPositionSection } = require(lib + "/state-document.cjs");
const { buildStateContract, publishStateContract } = require(lib + "/state-contract.cjs");
const state = path.join(root, ".planning/STATE.md");
const snapshot = path.join(root, ".planning/state.json");

function acceptsCount(text) {
  // Probe a first entry in memory. Resuming a live phase skips the count check.
  try {
    transitionCore(text, { kind: "beginPhase", phaseNumber: "999999", planCount: 1 },
      { clock: { localToday: () => "2000-01-01" } });
    return true;
  } catch (error) {
    if (error.name !== "StatePlansNoLineError") throw error;
    return false;
  }
}

if (repair && args[2]) {
  // The full Markdown writer also normalizes YAML and can truncate a literal hash.
  require(lib + "/state.cjs").withStateLock(state, () => {
    const text = fs.readFileSync(state, "utf8");
    if (acceptsCount(text)) return;
    const section = stateCurrentPositionSection(text);
    if (!section) throw Error("missing Current Position section");
    const i = section.bodyStart;
    const newline = text.includes("\r\n") ? "\r\n" : "\n";
    const next = text.slice(0, i) + "Total Plans in Phase: " + args[2] + newline + text.slice(i);
    if (!acceptsCount(next)) throw Error("GSD rejected the count field");
    require(lib + "/shell-command-projection.cjs").platformWriteSync(state, next, { verbatim: true });
  });
}

if (!acceptsCount(fs.readFileSync(state, "utf8"))) {
  console.error("Missing plan count field. Owner: --repair --plans N before begin-phase.");
  process.exitCode = 1;
}
function current() {
  if (!fs.existsSync(snapshot)) return false;
  const actual = JSON.parse(fs.readFileSync(snapshot, "utf8"));
  return isDeepStrictEqual(actual, { ...buildStateContract(ctx), updated_at: actual.updated_at });
}
if (!current() && repair && !publishStateContract(ctx).published) throw Error("snapshot publication failed");
if (!current()) {
  console.error("Missing or stale .planning/state.json. Owner: --repair and commit with planning.");
  process.exitCode = 1;
}
const calibration = ".planning/estimation-calibration.json";
if (fs.existsSync(calibration) && !JSON.parse(fs.readFileSync(calibration)).samples?.length)
  console.warn("No calibration samples. Record estimates before execution and actual durations afterwards.");
if (!process.exitCode) console.log("GSD plan count field and snapshot: OK");
