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
const element = new Proxy({}, { get: (_, key) => (v) => {
  if (key === "child" && typeof v === "string") text.push(v);
  return element;
} });
const host = {
  View: class {}, div: () => element, h_flex: () => element,
  spaces: () => [space], panes: () => [pane], terminals: () => [hub("other", root), first, second],
};
const MissionControl = Function(...Object.keys(host),
  source.replace(/^import .*$/gm, "").replace("export default class", "class") +
  "\nreturn MissionControl;")(...Object.values(host));
const panel = new MissionControl();
assert.equal(panel.currentHub(), first);
pane.cwd = "/other/app/src";
assert.equal(panel.currentHub(), second);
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
console.log("Mission Control: PASS");
