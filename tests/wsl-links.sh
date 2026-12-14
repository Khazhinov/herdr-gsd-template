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
cat > "$tmp/wslpath" <<'SH'
#!/bin/sh
[ "$1" = "-w" ] || exit 1
printf 'C:\\test%s\n' "$2"
SH
chmod +x "$tmp/wslpath"
node --input-type=module - "$mod" "$tmp" <<'JS'
import assert from "node:assert/strict";
import { spawnSync } from "node:child_process";
import { readFileSync, writeFileSync } from "node:fs";
const read = name => readFileSync(process.argv[2] + "/" + name, "utf8");
const rule = new RegExp(JSON.parse(read("mod.json")).link_handlers[0].pattern);
const prefix = "https://wsl.localhost/Test-1.0";
assert(rule.test(prefix + "/file"));
assert(!rule.test("https://wsl.localhost/Test-1x0/file"));
const tmp = process.argv[3];
const file = tmp + "/a #$(x)";
writeFileSync(file, "");
let opened;
const exec = async (cmd, args, options) => {
  if (cmd === "sh") {
    assert.equal(options.on, "test-host");
    const run = spawnSync(cmd, args, {
      encoding: "utf8", env: { HOME: tmp, PATH: tmp + ":" + process.env.PATH }
    });
    assert.equal(run.stderr, "");
    return {code: run.status, stdout: run.stdout};
  }
  assert.equal(cmd, "explorer.exe");
  opened = args;
  return {code: 1};
};
const handle = Function("exec", read("link.js").replace(/^import .*$/m, "")
  .replace("export async", "return async"))(exec);
const click = (link, machine = "test-host") => handle({link, source: {machine}});
const url = {kind: "url", url: prefix + tmp + "/a%20%23%24%28x%29"};
const selected = path => assert.deepEqual(opened, ["/select,", "C:\\test" + path]);
assert.equal(await click(url, "other"), "pass");
assert.equal(await click({...url, url: prefix + "/%00"}), "pass");
assert.equal(await click({...url, url: prefix + "/%zz"}), "pass");
assert.equal(await click(url), "handled");
selected(file);
assert.equal(await click({kind: "url", url: prefix + tmp + "/"}), "handled");
assert.deepEqual(opened, ["C:\\test" + tmp + "/"]);
for (const suffix of [":81", ":81:15", ":81-95", "#L81", "#L81-95", "#L81-L95"]) {
  await click({kind: "file", raw: file + suffix});
  selected(file);
  await click({...url, url: url.url + encodeURIComponent(suffix)});
  selected(file);
}
await click({kind: "file", raw: "file://" + tmp + "/a%20%23%24%28x%29%23L81"});
selected(file);
await click({kind: "file", raw: "~/a #$(x):81", line: 81});
selected(file);
for (const suffix of [":81", "#L81"]) {
  writeFileSync(file + suffix, "");
  await click({kind: "file", raw: file + suffix, line: 81});
  selected(file + suffix);
  await click({...url, url: url.url + encodeURIComponent(suffix)});
  selected(file + suffix);
}
await assert.rejects(click({kind: "file", raw: tmp + "/missing:81"}), /Cannot resolve/);
JS
echo custom >> "$mod/link.js"
if install_links 2>/dev/null; then exit 1; fi
grep -qx custom "$mod/link.js"
echo "WSL links: PASS"
