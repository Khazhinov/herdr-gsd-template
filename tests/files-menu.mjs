// Run with node tests/files-menu.mjs. Substitute the Herdr host for menu actions.
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";

const source = readFileSync(new URL("../herdr-app/files-custom/main.js", import.meta.url), "utf8");
const state = new Map();
const calls = [];
let list = [];
const p = { dir: true, space: "src", on: "remote", root: "/work", path: "sub/a 'b' $c" };
const host = {
  View: class {}, props: () => p, spaces: () => list, window: () => ({ platform: "windows" }),
  run: (...args) => calls.push(args), shared: key => state.get(key),
  setShared: (key, value) => state.set(key, value),
};
const { Files, finishGrouping } = Function(...Object.keys(host),
  source.replace(/^import .*$/gm, "").replace("export default class", "class") +
  "\nreturn { Files, finishGrouping };")(...Object.values(host));
const menu = new Files();
assert.deepEqual(menu.menuItems(false).map(i => i.id), ["reveal", "copy", "rename", "delete"]);
assert.deepEqual(menu.menuItems(true).map(i => i.id),
  ["terminal", "space", "reveal", "copy", "mkfile", "mkdir", "rename", "delete"]);

const folder = "/work/sub/a 'b' $c";
list = [{ id: "src", machine: "remote", folder: "/work" },
  { id: "other", machine: "another", folder }, { id: "case", machine: "remote", folder: folder.toUpperCase() }];
new Files().chooseMenu(0);
assert.deepEqual(calls.pop(), ["tab.new", { space: "src", folder, focus: true }]);
const groups = () => state.get("space-groups").groups;
state.set("space-groups", { groups: [{ id: "parent", machine: "remote", spaces: [] },
  { id: "child", parent: "parent", machine: "remote", spaces: ["src"] }] });
new Files().chooseMenu(1);
assert.deepEqual(calls.pop(), ["space.new", { name: "a 'b' $c", machine: "remote", folder, focus: true }]);
finishGrouping();
assert.deepEqual(groups()[1].spaces, ["src"]);
list.push({ id: "new", machine: "remote", folder: folder + "/", active: true });
finishGrouping();
finishGrouping();
assert.deepEqual(groups()[1].spaces, ["src", "new"]);
groups()[1].spaces.pop();
new Files().chooseMenu(1);
finishGrouping();
assert.deepEqual(calls.pop(), ["space.select", { id: "new" }]);
assert.deepEqual(groups()[1].spaces, ["src"]);

Object.assign(p, { root: "C:\\Work", path: "Sub/Folder", on: null, space: "local" });
list = [{ id: "local", machine: null, folder: "C:\\Work" }];
new Files().chooseMenu(1);
assert.deepEqual(calls.pop(), ["space.new", { name: "Folder", machine: "", folder: "C:\\Work\\Sub\\Folder", focus: true }]);
list.push({ id: "match", machine: null, folder: "c:/work/sub/folder/" });
new Files().chooseMenu(1);
assert.deepEqual(calls.pop(), ["space.select", { id: "match" }]);
assert.equal(calls.length, 0);
