#!/usr/bin/env python3
"""Install the standalone Explorer link handler into a Windows Herdr home."""
import argparse
import json
from pathlib import Path
import re
import tempfile


def identifier(value):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*", value):
        raise argparse.ArgumentTypeError("Expected a simple machine or distro name")
    return value


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--home", type=Path, required=True)
    parser.add_argument("--distro", type=identifier, required=True)
    parser.add_argument("--machine", type=identifier, required=True)
    args = parser.parse_args()
    mods = args.home / "mods"
    if not mods.is_dir() or not (args.home / "layouts").is_dir():
        parser.error("Start Herdr first and supply its Windows configuration directory")
    name = "wsl-link-handler"
    source = Path(__file__).resolve().parents[1] / "herdr-app" / name / "link.js"
    code = source.read_text(encoding="utf-8")
    code = code.replace("__DISTRO__", args.distro).replace("__MACHINE__", args.machine)
    prefix = "https://wsl.localhost/" + args.distro + "/"
    manifest = {
        "place": "none", "title": "WSL Explorer",
        "link_handlers": [
            {"kind": "url", "pattern": "^" + re.escape(prefix)},
            {"kind": "file", "pattern": ".+"},
        ],
    }
    files = {"link.js": code, "mod.json": json.dumps(manifest, indent=2) + "\n"}
    dest = mods / name
    if dest.is_symlink():
        parser.error("Refusing a symlink destination")
    if dest.exists():
        for key, value in files.items():
            path = dest / key
            if not path.is_file() or path.read_text(encoding="utf-8") != value:
                parser.error(f"Existing mod differs at {path}. Back it up and compare first.")
    else:
        with tempfile.TemporaryDirectory(dir=args.home) as tmp:
            stage = Path(tmp) / name
            stage.mkdir()
            for key, value in files.items():
                (stage / key).write_text(value, encoding="utf-8")
            stage.rename(dest)
    print("Check:", dest)
    print("Link prefix:", prefix)


if __name__ == "__main__":
    main()
