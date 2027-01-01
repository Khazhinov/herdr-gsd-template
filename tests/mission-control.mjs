// Run the mod's hub selection and review rows with a simulated Herdr App.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../herdr-app/gsd-mission-control/main.js", import.meta.url), "utf8");
const space = { active: true, machine: "remote", tabs: [{ id: "one" }] };
const pane = { tab: "one", cwd: "/work/app", terminal: "remote/t1" };
function hub(machine, root) {
  return { address: machine + "/hub", state: "live", labels: {
    "orch.hub": "app", "orch.state": root + "/.orchestration/runtime/state.json", "orch.panes": "t1 t2",
  } };
}
const root = "/mnt/" + "x/work/app";
const first = hub("remote", root);
const second = hub("remote", "/other/app");
const text = [];
const element = new Proxy({}, { get: (_, key) => (v, callback) => {
  if (key === "when" && v) callback(element);
  if (key === "child" && typeof v === "string") text.push(v);
  return element;
} });
const host = {
  v_flex: () => element, View: class {}, div: () => element, h_flex: () => element,
  spaces: () => [space], panes: () => [pane], terminals: () => [hub("other", root), first, second],
};
const MissionControl = Function(...Object.keys(host),
  source.replace(/^import .*$/gm, "").replace("export default class", "class") +
  "\nreturn MissionControl;")(...Object.values(host));
const panel = new MissionControl();
assert.equal(panel.currentHub(), first);
pane.cwd = "/other/app/src";
assert.equal(panel.currentHub(), second);
first.labels["orch.paths"] = JSON.stringify({ t1: "/bind/project", t2: "/work/app-elsewhere" });
pane.cwd = "/bind/project";
assert.equal(panel.currentHub(), first);
pane.cwd = "/work/app-elsewhere";
assert.equal(panel.currentHub(), null);
pane.cwd = "/work/app";
pane.terminal = "other/t1";
assert.equal(panel.currentHub(), null);
pane.terminal = "remote/t1";
space.tabs = [{ id: "two" }];
assert.equal(panel.currentHub(), null);
space.folder = root;
assert.equal(panel.currentHub(), first);
const routing = { review: { selected: "codex" } };
panel.routing({ routing }, null, {});
assert.deepEqual(text, ["review", "codex"]);
text.length = 0;
panel.routing({ routing, reviews_by_author: { codex: { selected: "antigravity" }, antigravity: {} } }, null, {});
assert.deepEqual(text, ["review codex ->", "antigravity", "review antigravity ->", "none"]);
text.length = 0;
const agents = { codex: { display: "codex(astra 6.3 ◕)" }, opus: { display: "agy(opus 5.5 ◑)" } };
panel.routing({ agents, routing, reviews_by_author: { opus: { selected: "codex" } } }, null, {});
assert.deepEqual(text, ["review agy(opus 5.5 ◑) ->", "codex(astra 6.3 ◕)"]);
text.length = 0;
panel.routing({ agents, routing: { research: { primary: "opus", busy: "busy 1/1", selected: "codex" } } }, null, {});
assert.ok(text.includes("agy(opus 5.5 ◑) [busy 1/1 -> codex(astra 6.3 ◕)]"));
text.length = 0;
const snapshot = { project: "demo", owner: "codex", agents, updated_at: Date.now() / 1000 };
panel.header(snapshot, { phase: "01", phases: [{ id: 1, plans: [{ complete: true }, {}] }] }, first, {});
assert.ok(text.includes("owner codex(astra 6.3 ◕)"));
assert.ok(text.includes("Phase 01 · 1/2") && text.includes("50%"));
text.length = 0;
panel.header(snapshot, { phase: "01", phases: [] }, first, {});
assert.ok(!text.some(s => s.includes("%")));
const planning = { phase: "04", status: "executing", active_plans: ["04-01", "04-02"],
  phases: [{ id: "4", plans: ["04-01", "04-02", "04-03"].map(id => ({ id })) }] };
const running = [{ role: "execute", id: "p04-01-foo", plan: "04-01" },
  { role: "execute", id: "04-02" }, { role: "review", id: "04-03" }];
assert.deepEqual(panel.upNext(planning, running).map(x => x.plan.id), ["04-03"]);
text.length = 0;
panel.open = {};
panel.planTree(planning, running, {}, null);
assert.equal(text.filter(s => s === "◐").length, 2);
panel.header(snapshot, planning, first, {});
assert.ok(text.some(s => s.includes("executing") && s.includes("04-01, 04-02")));
text.length = 0;
const wave = { phase: "4", phases: [{ id: "4", plans:
  ["collected", "reviewing", "needs-fix", "reviewed", null, null].map((status, i) =>
    ({ id: `04-0${i + 1}`, wave: 1, status, complete: i === 4, tasks: [{}] })) }] };
assert.deepEqual(panel.upNext(wave, []).map(x => x.plan.id), ["04-06"]);
panel.planTree(wave, [], {}, null);
for (const label of ["collected", "reviewing", "needs fix", "reviewed", "✓", "○"]) {
  assert.equal(text.filter(s => s === label).length, 1, label);
}
assert.equal(text.filter(s => s === "0/1").length, 1);
text.length = 0;
panel.limits({ providers: { "antigravity-3p": { available: true, windows: [
  { name: "5h", remaining_percent: 100, used_percent: 0 }, { name: "7d", remaining_percent: null },
] } } }, {}, false);
assert.ok(text.includes("100%") && text.includes("7d unknown") && !text.includes("0%"));
console.log("Mission Control: PASS");
