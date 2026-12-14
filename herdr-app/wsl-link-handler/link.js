import { exec } from "herdr";

// The installer supplies these values locally.
const machine = "__MACHINE__";
const distro = "__DISTRO__";
const prefix = "https://wsl.localhost/" + distro;

function linuxPath(link, cwd) {
  let path = link.raw;
  if (link.kind === "url" || /^file:/i.test(path)) {
    if (link.kind === "url") {
      if (!link.url.startsWith(prefix + "/")) return null;
      path = link.url.slice(prefix.length);
    } else {
      if (!/^file:\/\/(?:localhost)?\//i.test(path)) return null;
      path = path.replace(/^file:\/\/(?:localhost)?/i, "");
    }
    try {
      return decodeURIComponent(path.split(/[?#]/)[0]);
    } catch { return null; }
  }
  if (link.path) return link.path;
  if (link.line) path = path.replace(/(?::\d+(?::\d+|-\d+)?|#L\d+(?:-L?\d+)?)$/, "");
  if (path.startsWith("/") || path.startsWith("~/")) return path;
  return path && cwd?.startsWith("/") ? cwd + "/" + path : null;
}

export async function handleLink({ link, source }) {
  if (source.machine !== machine) return "pass";
  const path = linuxPath(link, source.cwd);
  if (!path || !/^(?:~)?\/(?!\/)/.test(path) || /[\x00-\x1f\\"]/.test(path)) return "pass";

  // Only the fixed program is shell code. The clicked text is a single argument.
  const result = await exec("sh", ["-c", `
    case "$1" in "~/"*) set -- "$HOME/\${1#??}" ;; esac
    if [ -d "$1" ]; then echo dir
    elif [ -f "$1" ]; then echo file
    else exit 2
    fi
    wslpath -w "$1"
  `, "reveal", path], { on: machine });
  if (result.code !== 0) throw new Error("Cannot resolve WSL path: " + path);
  const [kind, target] = result.stdout.split(/\r?\n/);
  const local = ["wsl.localhost", "wsl$"].some(host => {
    const root = "\\\\" + host + "\\" + distro;
    return target === root || target?.startsWith(root + "\\");
  });
  if (!local && !/^[a-z]:\\/i.test(target)) throw new Error("Unexpected Windows path");
  const opened = await exec("explorer.exe", kind === "dir" ? [target] : ["/select,", target]);
  // Explorer may forward the request to an existing window and return 1.
  if (opened.code !== 0 && opened.code !== 1) throw new Error("Explorer exit " + opened.code);
  return "handled";
}
