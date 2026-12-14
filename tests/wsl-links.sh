#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
mkdir "$tmp/mods" "$tmp/layouts"
install_links() {
  python3 scripts/install-wsl-links.py --home "$tmp" --machine test-host --distro Test-1.0
}
install_links
install_links
mod="$tmp/mods/wsl-link-handler"
node --input-type=module - "$mod" <<'JS'
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
const read = name => readFileSync(process.argv[2] + "/" + name, "utf8");
const rule = new RegExp(JSON.parse(read("mod.json")).link_handlers[0].pattern);
const prefix = "https://wsl.localhost/Test-1.0";
assert(rule.test(prefix + "/file"));
assert(!rule.test("https://wsl.localhost/Test-1x0/file"));
let path, opened;
const exec = async (cmd, args, options) => {
  if (cmd === "sh") {
    assert.equal(options.on, "test-host");
    path = args.at(-1);
    assert(!args[1].includes(path));
    return {code: 0, stdout: (path.endsWith("/") ? "dir" : "file") + "\n\\\\wsl.localhost\\Test-1.0\\item\n"};
  }
  assert.equal(cmd, "explorer.exe");
  opened = args;
  return {code: 1};
};
const handle = Function("exec", read("link.js").replace(/^import .*$/m, "")
  .replace("export async", "return async"))(exec);
const click = (link, machine = "test-host") => handle({link, source: {machine}});
const url = {kind: "url", url: prefix + "/a%20%23%24%28x%29"};
assert.equal(await click(url, "other"), "pass");
assert.equal(await click({...url, url: prefix + "/%00"}), "pass");
assert.equal(await click(url), "handled");
assert.equal(path, "/a #$(x)");
assert.equal(opened[0], "/select,");
assert.equal(await click({kind: "url", url: prefix + "/folder/"}), "handled");
assert.equal(opened.length, 1);
assert.equal(await click({kind: "file", raw: "~/file:12", line: 12}), "handled");
assert.equal(path, "~/file");
JS
echo custom >> "$mod/link.js"
if install_links 2>/dev/null; then exit 1; fi
grep -qx custom "$mod/link.js"
echo "WSL links: PASS"
