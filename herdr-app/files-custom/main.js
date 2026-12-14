// Modified from the Herdr App files mod (Apache-2.0). See NOTICE.txt.
// A lazy file browser for the focused pane's folder, with bounded read-only previews, context menu, and directory creation.
import { View, div, svg } from "gpui-kit";
import { v_flex, h_flex, Editor, EditorState, InputState, Input } from "gpui-base";
import { run, spaces, panes, focused, exec, readTextFile, watchFolder, theme, settings, window, props, shared, setShared, openOverlay, closeOverlay, notify } from "herdr";

const MOD_NAME = "files-custom";
const REFRESH_KEY = `${MOD_NAME}.refresh`;
const PENDING_GROUP = `${MOD_NAME}.pendingGroup`;

function folderKey(path, on) {
  if (!on && window()?.platform === "windows") {
    return path.replaceAll("/", "\\").replace(/\\+$/, "").toLowerCase();
  }
  return path.replace(/\/+$/, "");
}

function matchesFolder(space, folder, on) {
  return (space.machine ?? null) === on && space.folder &&
    folderKey(space.folder, on) === folderKey(folder, on);
}

function openFolder(action, p) {
  const on = p.on ?? null;
  const folder = joinTargetPath(p.root, p.path, on);
  const list = spaces();
  if (action === "terminal") {
    if (!list.some(s => s.id === p.space && (s.machine ?? null) === on)) {
      notify({ title: "Открыть в терминале", body: "Исходный Space недоступен на этой машине.", level: "error" });
      return;
    }
    run("tab.new", { space: p.space, folder, focus: true });
    return;
  }

  const existing = list.find(s => matchesFolder(s, folder, on));
  if (existing) {
    run("space.select", { id: existing.id });
    return;
  }

  const group = shared("space-groups")?.groups?.find(g =>
    (g.machine ?? null) === on && g.spaces?.includes(p.space));
  run("space.new", { name: p.path.split("/").pop(), folder, machine: on ?? "", focus: true });
  // run returns no ID. The Files panel survives the popup and sees the new space on render.
  if (group) setShared(PENDING_GROUP, { group: group.id, folder, on, until: Date.now() + 15000 });
}

function finishGrouping() {
  const pending = shared(PENDING_GROUP);
  if (!pending) return;
  if (Date.now() >= pending.until) {
    setShared(PENDING_GROUP, null);
    return;
  }
  const target = spaces().find(s => s.active && matchesFolder(s, pending.folder, pending.on));
  if (!target) return;
  setShared(PENDING_GROUP, null);
  const state = shared("space-groups");
  const groups = state?.groups ?? [];
  if (groups.some(g => g.spaces?.includes(target.id))) return;
  const group = groups.find(g => g.id === pending.group && (g.machine ?? null) === pending.on);
  if (group) {
    setShared("space-groups", { ...state, groups: groups.map(g =>
      g === group ? { ...g, spaces: [...g.spaces, target.id] } : g) });
  }
}

function joinTargetPath(root, relPath, on) {
  if (!on && window()?.platform === "windows") {
    const base = root.replace(/[\\/]+$/, "");
    const rel = relPath ? relPath.replaceAll("/", "\\").replace(/^\\+/, "") : "";
    return rel ? `${base}\\${rel}` : base;
  }
  const base = root.replace(/\/+$/, "");
  const rel = relPath ? relPath.replace(/^\/+/, "") : "";
  return rel ? `${base}/${rel}` : base;
}

// Pass path data as UTF-16 code units, outside PowerShell's quoting rules.
function psPath(path) {
  const units = path.split("").map(char => char.charCodeAt(0));
  return `(-join [char[]]@(${units.join(",")}))`;
}

async function moveUnix(src, dest, on) {
  const script = `
    if [ -e "$2" ] || [ -L "$2" ]; then exit 2; fi
    if [ "$(uname -s)" = Linux ]; then
      mv -nT -- "$1" "$2" || exit
    else
      mv -n -- "$1" "$2" || exit
    fi
    if [ -e "$1" ] || [ -L "$1" ]; then exit 2; fi
  `;
  return exec("sh", ["-c", script, "move", src, dest], { on });
}

function fileParent(path) {
  const idx = path.lastIndexOf("/");
  return idx === -1 ? "" : path.slice(0, idx);
}

function canDrop(drag, destDir) {
  if (!drag || destDir === null || destDir === undefined) return false;
  if (fileParent(drag.path) === destDir) return false;
  if (drag.dir && (destDir === drag.path || destDir.startsWith(drag.path + "/"))) return false;
  return true;
}

async function moveEntry({ root, srcRel, destDir, on }) {
  const name = srcRel.split("/").pop();
  const destRel = destDir ? `${destDir}/${name}` : name;
  const srcFull = joinTargetPath(root, srcRel, on);
  const destFull = joinTargetPath(root, destRel, on);
  if (!on && window()?.platform === "windows") {
    const s = psPath(srcFull);
    const d = psPath(destFull);
    const r = await exec("powershell", [
      "-NoProfile",
      "-Command",
      `$ErrorActionPreference = "Stop"; [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); if (Test-Path -LiteralPath ${d}) { [Console]::Error.Write('EXISTS'); exit 2 }; if ([IO.Directory]::Exists(${s})) { [IO.Directory]::Move(${s}, ${d}) } else { [IO.File]::Move(${s}, ${d}) }`,
    ]);
    if (r.code === 2) throw new Error(`«${name}» уже существует в целевой папке`);
    if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось переместить");
    return destRel;
  }
  const r = await moveUnix(srcFull, destFull, on);
  if (r.code === 2) throw new Error(`«${name}» уже существует в целевой папке`);
  if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось переместить");
  return destRel;
}

function validateFolderName(raw) {
  const cleaned = String(raw ?? "").trim().replaceAll("\\", "/").replace(/\/+$/, "");
  if (!cleaned) return { error: "Введите имя папки" };
  if (cleaned.startsWith("/")) return { error: "Укажите относительное имя папки" };
  const parts = cleaned.split("/");
  if (parts.some(seg => !seg || seg === "." || seg === "..")) {
    return { error: "Недопустимое имя папки (без пустых сегментов и ..)" };
  }
  return { name: cleaned };
}

function validateFileName(raw) {
  const cleaned = String(raw ?? "").trim().replaceAll("\\", "/");
  if (!cleaned) return { error: "Введите имя файла с расширением" };
  if (cleaned.startsWith("/") || cleaned.endsWith("/")) {
    return { error: "Укажите относительное имя файла (не папку)" };
  }
  const parts = cleaned.split("/");
  if (parts.some(seg => !seg || seg === "." || seg === "..")) {
    return { error: "Недопустимое имя файла (без пустых сегментов и ..)" };
  }
  const base = parts[parts.length - 1];
  const dot = base.lastIndexOf(".");
  if (dot <= 0 || dot === base.length - 1) {
    return { error: "Укажите имя файла с расширением (например, index.ts)" };
  }
  return { name: cleaned };
}

async function createDirectory({ root, baseRelPath, name, on }) {
  const rel = baseRelPath ? `${baseRelPath}/${name}` : name;
  const fullPath = joinTargetPath(root, rel, on);
  if (!on && window()?.platform === "windows") {
    const r = await exec("powershell", [
      "-NoProfile",
      "-Command",
      `$ErrorActionPreference = "Stop"; [IO.Directory]::CreateDirectory(${psPath(fullPath)}) | Out-Null`,
    ]);
    if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось создать папку");
    return fullPath;
  }
  const r = await exec("mkdir", ["-p", "--", fullPath], { on });
  if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось создать папку");
  return fullPath;
}

async function createFile({ root, baseRelPath, name, on }) {
  const rel = baseRelPath ? `${baseRelPath}/${name}` : name;
  const fullPath = joinTargetPath(root, rel, on);
  if (!on && window()?.platform === "windows") {
    const p = psPath(fullPath);
    const r = await exec("powershell", [
      "-NoProfile",
      "-Command",
      `$ErrorActionPreference = "Stop"; [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); if (Test-Path -LiteralPath ${p}) { [Console]::Error.Write('EXISTS'); exit 2 }; [IO.Directory]::CreateDirectory([IO.Path]::GetDirectoryName(${p})) | Out-Null; [IO.File]::Open(${p}, [IO.FileMode]::CreateNew).Dispose()`,
    ]);
    if (r.code === 2) throw new Error("Файл или папка с таким именем уже существует");
    if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось создать файл");
    return fullPath;
  }
  const script = 'if [ -e "$1" ] || [ -L "$1" ]; then echo EXISTS >&2; exit 2; fi; mkdir -p -- "$(dirname "$1")" && (set -C; : > "$1")';
  const r = await exec("sh", ["-c", script, "touch", fullPath], { on });
  if (r.code === 2) throw new Error("Файл или папка с таким именем уже существует");
  if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось создать файл");
  return fullPath;
}

function openCreateDialog(kind, root, on, baseRelPath = "") {
  if (!root) return;
  openOverlay({
    mod: MOD_NAME,
    kind: "dialog",
    width: 400,
    height: 224,
    props: { role: "create", kind, root, on, baseRelPath },
  });
}

function validateRename(raw, dir) {
  const cleaned = String(raw ?? "").trim();
  if (!cleaned) return { error: dir ? "Введите имя папки" : "Введите имя файла с расширением" };
  if (cleaned.includes("/") || cleaned.includes("\\")) {
    return { error: "Имя не должно содержать / или \\" };
  }
  if (cleaned === "." || cleaned === "..") return { error: "Недопустимое имя" };
  if (!dir) {
    const dot = cleaned.lastIndexOf(".");
    if (dot <= 0 || dot === cleaned.length - 1) {
      return { error: "Укажите имя файла с расширением (например, index.ts)" };
    }
  }
  return { name: cleaned };
}

async function renameEntry({ root, oldRel, newName, on }) {
  const parent = fileParent(oldRel);
  const newRel = parent ? `${parent}/${newName}` : newName;
  if (newRel === oldRel) return newRel;
  const srcFull = joinTargetPath(root, oldRel, on);
  const destFull = joinTargetPath(root, newRel, on);
  if (!on && window()?.platform === "windows") {
    const s = psPath(srcFull);
    const d = psPath(destFull);
    const sameCaseInsensitive = oldRel.toLowerCase() === newRel.toLowerCase();
    const checkExists = sameCaseInsensitive ? "" : `if (Test-Path -LiteralPath ${d}) { [Console]::Error.Write('EXISTS'); exit 2 }; `;
    const r = await exec("powershell", [
      "-NoProfile",
      "-Command",
      `$ErrorActionPreference = "Stop"; [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); ${checkExists}Rename-Item -LiteralPath ${s} -NewName ${psPath(newName)} -ErrorAction Stop`,
    ]);
    if (r.code === 2) throw new Error(`«${newName}» уже существует`);
    if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось переименовать");
    return newRel;
  }
  const r = await moveUnix(srcFull, destFull, on);
  if (r.code === 2) throw new Error(`«${newName}» уже существует`);
  if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось переименовать");
  return newRel;
}

async function deleteEntry({ root, relPath, on }) {
  if (!root || !relPath) throw new Error("Не указан путь для удаления");
  const fullPath = joinTargetPath(root, relPath, on);
  if (!on && window()?.platform === "windows") {
    const p = psPath(fullPath);
    const r = await exec("powershell", [
      "-NoProfile",
      "-Command",
      `$ErrorActionPreference = "Stop"; [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); Remove-Item -LiteralPath ${p} -Recurse -Force -ErrorAction Stop`,
    ]);
    if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось удалить");
    return;
  }
  const r = await exec("rm", ["-rf", "--", fullPath], { on });
  if (r.code !== 0) throw new Error(r.stderr?.trim() || "Не удалось удалить");
}

function openRenameDialog(root, on, path, dir) {
  if (!root || !path) return;
  openOverlay({
    mod: MOD_NAME,
    kind: "dialog",
    width: 400,
    height: 224,
    props: { role: "rename", root, on, path, dir },
  });
}

function openDeleteDialog(root, on, path, dir) {
  if (!root || !path) return;
  openOverlay({
    mod: MOD_NAME,
    kind: "dialog",
    width: 400,
    height: dir ? 186 : 168,
    props: { role: "delete", root, on, path, dir },
  });
}

async function revealInExplorer({ root, path, on }) {
  if (!root) return;
  if (window()?.platform !== "windows") {
    notify({ title: "Показать в Проводнике", body: "Доступно только в Windows-версии Herdr.", level: "warning" });
    return;
  }
  try {
    const fullPath = joinTargetPath(root, path, on);
    let winPath = fullPath;
    if (on) {
      const converted = await exec("wslpath", ["-w", fullPath], { on });
      if (converted.code !== 0 || !converted.stdout.trim()) {
        notify({
          title: "Не удалось преобразовать путь",
          body: converted.stderr?.trim() || "wslpath не вернул Windows-путь (возможно, это не WSL-машина).",
          level: "error",
        });
        return;
      }
      winPath = converted.stdout.trim();
    }
    // explorer.exe often exits with code 1 even when it succeeds; only surface spawn errors.
    await exec("explorer.exe", ["/select,", winPath]);
  } catch (e) {
    notify({ title: "Не удалось открыть Проводник", body: String(e), level: "error" });
  }
}

function location() {
  const space = spaces().find(s => s.active), f = focused();
  const pane = f?.pane ? panes().find(p => p.pane === f.pane) : null;
  const on = f?.pane === null ? (f.terminal?.includes("/") ? f.terminal.split("/")[0] : null) : space?.machine ?? null;
  return { cwd: pane?.cwd || f?.cwd || space?.folder, on, space: space?.id };
}
const key = () => JSON.stringify(location());
const LANG = { ts: "js", tsx: "js", mts: "js", cts: "js", jsx: "js", mjs: "js", toml: "yaml", jsonc: "json", svelte: "html", vue: "html" };
const PER_FOLDER = 500, TOTAL = 5000;

async function directory(path, on) {
  if (!on && window()?.platform === "windows") {
    // Windows PowerShell otherwise uses the console code page; exec decodes UTF-8.
    // Reparse points keep directory attributes even when dangling; check their target.
    const r = await exec("powershell", ["-NoProfile", "-Command", "[Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false); & { param($p) @(Get-ChildItem -LiteralPath $p -Force -ErrorAction Stop | Where-Object Name -ne '.git' | Select-Object -First 501 | ForEach-Object { @{ name=$_.Name; dir=($_.PSIsContainer -and (-not ($_.Attributes -band [IO.FileAttributes]::ReparsePoint) -or ($_.Target -and [IO.Directory]::Exists(([IO.Path]::Combine([IO.Path]::GetDirectoryName($_.FullName), $_.Target[0])))))) } }) | ConvertTo-Json -Compress } " + psPath(path)]);
    if (r.code !== 0) throw new Error(r.stderr || "Cannot list this folder");
    const result = JSON.parse(r.stdout || "[]");
    return Array.isArray(result) ? result : [result];
  }
  const script = 'n=0; for p in "$1"/* "$1"/.[!.]* "$1"/..?*; do [ -e "$p" ] || [ -L "$p" ] || continue; name=${p##*/}; [ "$name" = .git ] && continue; if [ -d "$p" ]; then kind=d; else kind=f; fi; printf "%s\\0%s\\0" "$kind" "$name"; n=$((n+1)); [ "$n" -gt 500 ] && break; done; test -d "$1"';
  const r = await exec("sh", ["-c", script, "files", path], { on });
  if (r.code !== 0) throw new Error(r.stderr || "Cannot list this folder");
  const fields = r.stdout.split("\0"), out = [];
  for (let i = 0; i + 1 < fields.length; i += 2) out.push({ name: fields[i + 1], dir: fields[i] === "d" });
  return out;
}

export default class Files extends View {
  init(_props, cx) {
    const role = props()?.role;
    if (role === "menu") {
      this.busy = false;
      this.at = -1;
      this.handle = cx.focus_handle();
      this.handle.focus();
      return;
    }
    if (role === "create") {
      const isFile = props()?.kind === "file";
      this.text = "";
      this.busy = false;
      this.createError = null;
      this.inputFocused = true;
      this.input = InputState.new({
        value: "",
        placeholder: isFile ? "например, index.ts или notes.md" : "например, components или a/b",
      });
      this.input.on("change", (_e, cx) => {
        this.text = this.input.value();
        this.createError = null;
        cx.notify();
      });
      this.input.on("submit", (_e, cx) => this.submitCreate(cx));
      this.input.on("focus", (_e, cx) => { this.inputFocused = true; cx.notify(); });
      this.input.on("blur", (_e, cx) => { this.inputFocused = false; cx.notify(); });
      this.input.focus();
      cx.timer.after(200, () => this.input?.focus());
      this.handle = cx.focus_handle();
      return;
    }
    if (role === "rename") {
      const p = props() ?? {};
      const currentName = (p.path || "").split("/").pop() || "";
      this.text = currentName;
      this.busy = false;
      this.createError = null;
      this.inputFocused = true;
      this.input = InputState.new({ value: currentName });
      if (currentName) {
        const dot = !p.dir ? currentName.lastIndexOf(".") : -1;
        this.input.set_selected_range({ start: 0, end: dot > 0 ? dot : currentName.length });
      }
      this.input.on("change", (_e, cx) => {
        this.text = this.input.value();
        this.createError = null;
        cx.notify();
      });
      this.input.on("submit", (_e, cx) => this.submitRename(cx));
      this.input.on("focus", (_e, cx) => { this.inputFocused = true; cx.notify(); });
      this.input.on("blur", (_e, cx) => { this.inputFocused = false; cx.notify(); });
      this.input.focus();
      cx.timer.after(200, () => this.input?.focus());
      this.handle = cx.focus_handle();
      return;
    }
    if (role === "delete") {
      this.busy = false;
      this.createError = null;
      this.handle = cx.focus_handle();
      this.handle.focus();
      return;
    }
    this.saved = new Map();
    this.entries = new Map(); this.folders = new Set(); this.pending = new Set(); this.marks = {};
    this.drag = null; this.dropTarget = null; this.moving = false;
    this.lastRefreshTs = shared(REFRESH_KEY)?.ts ?? null;
    this.refresh(cx);
    cx.timer.every(10000, cx => this.refresh(cx));
  }

  close() {
    this.input?.release();
    this.code?.release();
  }

  openMenu(path, dir) {
    if (!this.root) return;
    const count = this.menuItems(dir).length;
    openOverlay({
      mod: MOD_NAME,
      kind: "popup",
      at: "pointer",
      width: 232,
      height: count * 30 + (count - 1) * 2 + 10,
      props: { role: "menu", root: this.root, path, on: this.on, dir, space: this.context.space },
    });
  }

  menuItems(dir = Boolean(props()?.dir)) {
    return [
      ...(dir ? [
        { id: "terminal", icon: "terminal", label: "Открыть в терминале" },
        { id: "space", icon: "space", label: "Открыть в новом Space" },
      ] : []),
      { id: "reveal", icon: "folder", label: this.busy ? "Открытие…" : "Показать в Проводнике" },
      { id: "copy", icon: "copy", label: "Копировать путь" },
      ...(dir
        ? [
            { id: "mkfile", icon: "file-plus", label: "Создать файл…" },
            { id: "mkdir", icon: "folder-plus", label: "Создать папку…" },
          ]
        : []),
      { id: "rename", icon: "pencil", label: "Переименовать…" },
      { id: "delete", icon: "trash", label: "Удалить…", danger: true },
    ];
  }

  chooseMenu(index, cx) {
    const item = this.menuItems()[index];
    if (!item || this.busy) return;
    const p = props() ?? {};
    if (item.id === "terminal" || item.id === "space") {
      this.busy = true;
      if (p.overlay) closeOverlay(p.overlay);
      openFolder(item.id, p);
      return;
    }
    if (item.id === "reveal") {
      this.busy = true;
      cx.notify();
      cx.spawn(async () => {
        await revealInExplorer(p);
        if (p.overlay) closeOverlay(p.overlay);
      });
      return;
    }
    if (item.id === "copy") {
      const fullPath = joinTargetPath(p.root, p.path, p.on);
      cx.write_to_clipboard(fullPath);
      if (p.overlay) closeOverlay(p.overlay);
      notify({ title: "Путь скопирован", body: fullPath, level: "info", timeout: 2000 });
      return;
    }
    if (item.id === "mkfile") {
      if (p.overlay) closeOverlay(p.overlay);
      openCreateDialog("file", p.root, p.on, p.path);
      return;
    }
    if (item.id === "mkdir") {
      if (p.overlay) closeOverlay(p.overlay);
      openCreateDialog("folder", p.root, p.on, p.path);
      return;
    }
    if (item.id === "rename") {
      if (p.overlay) closeOverlay(p.overlay);
      openRenameDialog(p.root, p.on, p.path, p.dir);
      return;
    }
    if (item.id === "delete") {
      if (p.overlay) closeOverlay(p.overlay);
      openDeleteDialog(p.root, p.on, p.path, p.dir);
    }
  }

  submitCreate(cx) {
    if (this.busy) return;
    const p = props() ?? {};
    const isFile = p.kind === "file";
    const check = isFile ? validateFileName(this.text) : validateFolderName(this.text);
    if (check.error) {
      this.createError = check.error;
      cx.notify();
      return;
    }
    this.busy = true;
    this.createError = null;
    cx.notify();
    cx.spawn(async cx => {
      try {
        if (isFile) {
          await createFile({ root: p.root, baseRelPath: p.baseRelPath || "", name: check.name, on: p.on });
        } else {
          await createDirectory({ root: p.root, baseRelPath: p.baseRelPath || "", name: check.name, on: p.on });
        }
        setShared(REFRESH_KEY, { ts: Date.now(), root: p.root, on: p.on ?? null, expand: p.baseRelPath || "" });
        if (p.overlay) closeOverlay(p.overlay);
      } catch (e) {
        this.busy = false;
        this.createError = String(e?.message || e);
        cx.notify();
      }
    });
  }

  submitRename(cx) {
    if (this.busy) return;
    const p = props() ?? {};
    const check = validateRename(this.text, Boolean(p.dir));
    if (check.error) {
      this.createError = check.error;
      cx.notify();
      return;
    }
    const oldName = (p.path || "").split("/").pop();
    if (check.name === oldName) {
      if (p.overlay) closeOverlay(p.overlay);
      return;
    }
    this.busy = true;
    this.createError = null;
    cx.notify();
    cx.spawn(async cx => {
      try {
        const newRel = await renameEntry({ root: p.root, oldRel: p.path, newName: check.name, on: p.on });
        setShared(REFRESH_KEY, {
          ts: Date.now(),
          root: p.root,
          on: p.on ?? null,
          renamed: { from: p.path, to: newRel, dir: Boolean(p.dir) },
        });
        if (p.overlay) closeOverlay(p.overlay);
      } catch (e) {
        this.busy = false;
        this.createError = String(e?.message || e);
        cx.notify();
      }
    });
  }

  submitDelete(cx) {
    if (this.busy) return;
    const p = props() ?? {};
    this.busy = true;
    this.createError = null;
    cx.notify();
    cx.spawn(async cx => {
      try {
        await deleteEntry({ root: p.root, relPath: p.path, on: p.on });
        setShared(REFRESH_KEY, {
          ts: Date.now(),
          root: p.root,
          on: p.on ?? null,
          deleted: { path: p.path, dir: Boolean(p.dir) },
        });
        if (p.overlay) closeOverlay(p.overlay);
      } catch (e) {
        this.busy = false;
        this.createError = String(e?.message || e);
        cx.notify();
      }
    });
  }

  renderMenu(cx) {
    const t = theme();
    const list = this.menuItems();
    return v_flex()
      .id("files-context-menu")
      .track_focus(this.handle)
      .w_full()
      .p(5)
      .gap(2)
      .text_size(12)
      .text_color(t.foreground)
      .on_key_down((e, cx) => {
        if (e.key === "arrowdown" || e.key === "down") {
          this.at = this.at < 0 ? 0 : (this.at + 1) % list.length;
          cx.notify();
        } else if (e.key === "arrowup" || e.key === "up") {
          this.at = this.at < 0 ? list.length - 1 : (this.at - 1 + list.length) % list.length;
          cx.notify();
        } else if (e.key === "enter") {
          this.chooseMenu(this.at < 0 ? 0 : this.at, cx);
        }
      })
      .children(
        list.map((item, i) =>
          h_flex()
            .id(`files-menu-${item.id}`)
            .when(Boolean(props()?.dir) && ["reveal", "mkfile", "rename"].includes(item.id),
              el => el.border_t(1).border_color(t.border))
            .h(30)
            .px(8)
            .gap(8)
            .items_center()
            .rounded(6)
            .cursor_pointer()
            .when(this.at === i, el => el.bg(t.hover))
            .hover(s => s.bg(t.hover))
            .on_mouse_move((_e, cx) => {
              if (this.at !== -1) {
                this.at = -1;
                cx.notify();
              }
            })
            .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
            .on_click((_e, cx) => this.chooseMenu(i, cx))
            .when(Boolean(item.danger), el => el.text_color(t.ansi1))
            .child(svg(`mods/${MOD_NAME}/${item.icon}.svg`).size(14).flex_none().text_color(item.danger ? t.ansi1 : t.muted))
            .child(div().flex_1().min_w(0).truncate().child(item.label))
        )
      );
  }

  renderCreate(cx) {
    const t = theme();
    const p = props() ?? {};
    const isFile = p.kind === "file";
    const where = p.baseRelPath ? p.baseRelPath : (p.root?.split(/[\\/]/).pop() || "корень проекта");
    const button = (id, text, primary, action) =>
      h_flex()
        .id(id)
        .h(32)
        .px(14)
        .items_center()
        .rounded(8)
        .border_1()
        .border_color(primary ? t.solid : t.input)
        .bg(primary ? t.solid : t.raised)
        .text_color(primary ? t.solid_foreground : t.foreground)
        .text_size(12.5)
        .font_medium()
        .cursor_pointer()
        .hover(s => s.opacity(0.88))
        .on_click(action)
        .child(text);
    return v_flex()
      .id("files-create-dialog")
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        if (e.key === "escape") {
          if (p.overlay) closeOverlay(p.overlay);
          cx.stop_propagation();
        }
      })
      .w_full()
      .min_h(0)
      .p(18)
      .bg(t.popover)
      .text_color(t.foreground)
      .child(
        h_flex()
          .items_center()
          .child(div().flex_1().text_size(15).font_semibold().child(isFile ? "Новый файл" : "Новая папка"))
          .child(div().text_size(11).text_color(t.dim).child("Esc"))
      )
      .child(div().pt(10).pb(7).text_size(11.5).text_color(t.dim).truncate().child(`Внутри: ${where}`))
      .child(
        Input.new(this.input)
          .h(36)
          .px(10)
          .rounded(9)
          .border_1()
          .border_color(this.createError ? t.ansi1 : this.inputFocused ? t.accent : t.input)
          .bg(t.background)
          .text_size(12.8)
          .text_color(t.foreground)
      )
      .when(Boolean(this.createError), el =>
        el.child(div().pt(6).text_size(11.5).text_color(t.ansi1).truncate().child(this.createError))
      )
      .child(
        h_flex()
          .pt(16)
          .gap(8)
          .justify_end()
          .child(button("create-cancel", "Отмена", false, () => p.overlay && closeOverlay(p.overlay)))
          .child(button("create-submit", this.busy ? "Создание…" : "Создать", true, (_e, cx) => this.submitCreate(cx)))
      );
  }

  renderRename(cx) {
    const t = theme();
    const p = props() ?? {};
    const button = (id, text, primary, action) =>
      h_flex()
        .id(id)
        .h(32)
        .px(14)
        .items_center()
        .rounded(8)
        .border_1()
        .border_color(primary ? t.solid : t.input)
        .bg(primary ? t.solid : t.raised)
        .text_color(primary ? t.solid_foreground : t.foreground)
        .text_size(12.5)
        .font_medium()
        .cursor_pointer()
        .hover(s => s.opacity(0.88))
        .on_click(action)
        .child(text);
    return v_flex()
      .id("files-rename-dialog")
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        if (e.key === "escape") {
          if (p.overlay) closeOverlay(p.overlay);
          cx.stop_propagation();
        }
      })
      .w_full()
      .min_h(0)
      .p(18)
      .bg(t.popover)
      .text_color(t.foreground)
      .child(
        h_flex()
          .items_center()
          .child(div().flex_1().text_size(15).font_semibold().child(p.dir ? "Переименовать папку" : "Переименовать файл"))
          .child(div().text_size(11).text_color(t.dim).child("Esc"))
      )
      .child(div().pt(10).pb(7).text_size(11.5).text_color(t.dim).truncate().child(p.path || ""))
      .child(
        Input.new(this.input)
          .h(36)
          .px(10)
          .rounded(9)
          .border_1()
          .border_color(this.createError ? t.ansi1 : this.inputFocused ? t.accent : t.input)
          .bg(t.background)
          .text_size(12.8)
          .text_color(t.foreground)
      )
      .when(Boolean(this.createError), el =>
        el.child(div().pt(6).text_size(11.5).text_color(t.ansi1).truncate().child(this.createError))
      )
      .child(
        h_flex()
          .pt(16)
          .gap(8)
          .justify_end()
          .child(button("rename-cancel", "Отмена", false, () => p.overlay && closeOverlay(p.overlay)))
          .child(button("rename-submit", this.busy ? "Сохранение…" : "Сохранить", true, (_e, cx) => this.submitRename(cx)))
      );
  }

  renderDelete(cx) {
    const t = theme();
    const p = props() ?? {};
    const name = (p.path || "").split("/").pop() || p.path || "";
    const button = (id, text, danger, action) =>
      h_flex()
        .id(id)
        .h(32)
        .px(14)
        .items_center()
        .rounded(8)
        .border_1()
        .border_color(danger ? t.ansi1 : t.input)
        .bg(danger ? t.ansi1 : t.raised)
        .text_color(danger ? "#ffffff" : t.foreground)
        .text_size(12.5)
        .font_medium()
        .cursor_pointer()
        .hover(s => s.opacity(0.88))
        .on_click(action)
        .child(text);
    return v_flex()
      .id("files-delete-dialog")
      .track_focus(this.handle)
      .on_key_down((e, cx) => {
        if (e.key === "escape") {
          if (p.overlay) closeOverlay(p.overlay);
          cx.stop_propagation();
        } else if (e.key === "enter") {
          this.submitDelete(cx);
        }
      })
      .w_full()
      .min_h(0)
      .p(18)
      .bg(t.popover)
      .text_color(t.foreground)
      .child(
        h_flex()
          .items_center()
          .child(div().flex_1().text_size(15).font_semibold().child(p.dir ? "Удалить папку?" : "Удалить файл?"))
          .child(div().text_size(11).text_color(t.dim).child("Esc"))
      )
      .child(
        div()
          .pt(10)
          .text_size(12.5)
          .text_color(t.muted)
          .child(p.dir ? `Папка «${name}» и все файлы внутри неё будут удалены безвозвратно.` : `Файл «${name}» будет удалён безвозвратно.`)
      )
      .when(Boolean(this.createError), el =>
        el.child(div().pt(6).text_size(11.5).text_color(t.ansi1).truncate().child(this.createError))
      )
      .child(
        h_flex()
          .pt(16)
          .gap(8)
          .justify_end()
          .child(button("delete-cancel", "Отмена", false, () => p.overlay && closeOverlay(p.overlay)))
          .child(button("delete-confirm", this.busy ? "Удаление…" : "Удалить", true, (_e, cx) => this.submitDelete(cx)))
      );
  }

  watch(root, cx) {
    if (this.on || this.watched === root) return;
    this.watched = root;
    const context = this.context;
    cx.spawn(async cx => {
      try { while (this.context === context) { await watchFolder(root); if (this.current(context)) this.refresh(cx); } }
      catch { if (this.context === context) this.watched = null; }
    });
  }

  current(context) {
    return this.context === context && key() === context.key;
  }

  async loadFolder(path, context) {
    const { on, cwd: root } = context;
    const entries = await directory(path ? `${root}/${path}` : root, on);
    if (!this.current(context) || (path && !this.folders.has(path))) return;
    const used = [...this.entries.entries()].filter(([p]) => p !== path).reduce((n, [, e]) => n + e.length, 0);
    this.entries.set(path, entries.slice(0, Math.max(0, Math.min(PER_FOLDER, TOTAL - used))).sort((a, b) => Number(b.dir) - Number(a.dir) || a.name.localeCompare(b.name)));
    if (entries.length > PER_FOLDER || used + entries.length > TOTAL) this.limited = true;
  }

  refresh(cx) {
    const { cwd, on, space } = location(), next = key();
    if (next !== this.context?.key) {
      if (this.context) this.saved.set(this.context.key, { folders: this.folders, file: this.file });
      const saved = this.saved.get(next);
      this.context = { key: next, cwd, on, space }; this.root = cwd; this.on = on; this.entries = new Map(); this.folders = new Set(saved?.folders);
      this.pending = new Set(); this.marks = {}; this.show(null); this.watched = null; this.error = null; this.limited = false;
      this.loading = false;
      if (saved?.file) this.show(saved.file, cx);
    }
    if (!cwd || this.loading) return;
    const context = this.context;
    this.loading = true;
    this.limited = false;
    cx.spawn(async cx => {
      try {
        for (const path of ["", ...this.folders]) {
          if (!this.current(context)) return;
          await this.loadFolder(path, context);
        }
        const top = await exec("git", ["rev-parse", "--show-toplevel"], { cwd, on }).catch(() => null);
        const marks = {};
        if (top?.code === 0) {
          // Writes nothing under .git (index lock, fsmonitor cookie): the folder watch would refresh again.
          const status = await exec("git", ["--no-optional-locks", "-c", "core.fsmonitor=false", "status", "--porcelain=v1", "-z", "--no-renames", "--untracked-files=all"], { cwd, on }).catch(() => null);
          if (status?.code === 0) for (const entry of status.stdout.split("\0").filter(Boolean).slice(0, TOTAL)) {
            const xy = entry.slice(0, 2);
            marks[`${top.stdout.trim()}/${entry.slice(3)}`] = xy === "??" || xy.includes("A") ? "A" : xy.includes("U") ? "U" : xy.includes("D") ? "D" : "M";
          }
        }
        if (!this.current(context)) return;
        this.marks = marks; this.error = null; this.watch(cwd, cx);
      } catch (e) { if (this.current(context)) this.error = String(e); }
      finally { if (this.context === context) this.loading = false; cx.notify(); }
    });
  }

  toggle(path, cx) {
    if (this.folders.has(path)) {
      for (const folder of [...this.folders]) if (folder === path || folder.startsWith(path + "/")) {
        this.folders.delete(folder);
        this.entries.delete(folder);
      }
    } else {
      this.folders.add(path);
      if (!this.entries.has(path) && !this.pending.has(path)) {
        const context = this.context;
        this.pending.add(path);
        cx.spawn(async cx => {
          try { await this.loadFolder(path, context); }
          catch (e) { if (this.current(context)) this.error = String(e); }
          finally { if (this.context === context) this.pending.delete(path); cx.notify(); }
        });
      }
    }
    cx.notify();
  }

  show(path, cx) {
    this.code?.release(); this.code = null; this.file = path; this.fileError = null;
    if (!path || !cx) return;
    const context = this.context, root = this.root, on = this.on;
    cx.spawn(async cx => {
      try {
        const text = await readTextFile(`${root}/${path}`, { on });
        if (this.file !== path || !this.current(context)) return;
        if (text === null) { this.fileError = "This file is no longer available"; return; }
        if (text.includes("\0")) { this.fileError = "Binary file · no text preview"; return; }
        const t = theme(), ext = path.includes(".") ? path.split(".").pop() : "txt";
        this.code = EditorState.new({ language: LANG[ext] ?? ext, readonly: true,
          value: text.length > 400000 ? text.slice(0, 400000) + "\n… (file truncated)" : text,
          font_family: settings().font_family, font_size: 12,
          syntax: { keyword: t.ansi5, string: t.ansi2, comment: t.dim, function: t.ansi4, type: t.ansi3, number: t.ansi1, constant: t.ansi6 } });
      } catch { if (this.file === path && this.current(context)) this.fileError = "Cannot preview this file (binary, too large, or unreadable)"; }
      finally { cx.notify(); }
    });
  }

  hoverDrop(destDir, cx) {
    if (!this.drag || this.moving) return;
    if (!this.drag.moved && destDir !== this.drag.path) this.drag.moved = true;
    const next = this.drag.moved && canDrop(this.drag, destDir) ? destDir : null;
    if (this.dropTarget !== next) {
      this.dropTarget = next;
      cx.notify();
    }
  }

  cancelDrop(cx) {
    if (!this.drag && this.dropTarget === null) return;
    this.drag = null;
    this.dropTarget = null;
    cx.notify();
  }

  finishDrop(destDir, cx) {
    const drag = this.drag;
    this.drag = null;
    this.dropTarget = null;
    if (!drag || !drag.moved || !canDrop(drag, destDir) || this.moving) {
      cx.notify();
      return;
    }
    const root = this.root, on = this.on, context = this.context;
    this.moving = true;
    cx.notify();
    cx.spawn(async cx => {
      try {
        const destRel = await moveEntry({ root, srcRel: drag.path, destDir, on });
        if (!this.current(context)) return;
        if (drag.dir) {
          const updated = new Set();
          for (const folder of this.folders) {
            if (folder === drag.path) updated.add(destRel);
            else if (folder.startsWith(drag.path + "/")) updated.add(destRel + folder.slice(drag.path.length));
            else updated.add(folder);
          }
          this.folders = updated;
        }
        if (destDir) {
          const parts = destDir.split("/");
          for (let i = 1; i <= parts.length; i++) this.folders.add(parts.slice(0, i).join("/"));
        }
        const where = destDir || (root?.split(/[\\/]/).pop() || "корень");
        notify({ title: "Перемещено", body: `${drag.name} → ${where}`, level: "info", timeout: 2000 });
        this.refresh(cx);
      } catch (e) {
        notify({ title: "Не удалось переместить", body: String(e?.message || e), level: "error" });
      } finally {
        this.moving = false;
        cx.notify();
      }
    });
  }

  rows(prefix, depth, out, t) {
    if (out.length >= TOTAL || depth > 40) return out;
    for (const entry of this.entries.get(prefix) ?? []) {
      if (out.length >= TOTAL) break;
      const path = prefix ? `${prefix}/${entry.name}` : entry.name, open = this.folders.has(path), mark = this.marks[`${this.root}/${path}`];
      const rowDest = entry.dir ? path : prefix;
      const isDragging = Boolean(this.drag?.moved && this.drag.path === path);
      const isDropHere = Boolean(this.drag?.moved && entry.dir && this.dropTarget === path);
      out.push(h_flex().id(`file-${path}`).h(28).flex_none().pl(8 + depth * 18).pr(8).gap(7).items_center().rounded(7).cursor_pointer()
        .when(isDropHere, el => el.bg(t.selected).border_1().border_color(t.accent))
        .when(!isDropHere, el => el.hover(s => s.bg(t.hover)))
        .when(isDragging, el => el.opacity(0.45))
        .on_mouse_down("left", (_e, cx) => {
          cx.stop_propagation();
          if (this.moving) return;
          this.drag = { path, dir: entry.dir, name: entry.name, moved: false };
          this.dropTarget = null;
        })
        .on_mouse_move((_e, cx) => {
          if (!this.drag) return;
          cx.stop_propagation();
          if (this.drag.path !== path) this.drag.moved = true;
          this.hoverDrop(rowDest, cx);
        })
        .on_mouse_up("left", (_e, cx) => {
          cx.stop_propagation();
          const drag = this.drag;
          if (drag && drag.moved) {
            this.finishDrop(rowDest, cx);
          } else if (drag && drag.path === path) {
            this.drag = null;
            this.dropTarget = null;
            if (entry.dir) this.toggle(path, cx);
            else this.show(path, cx);
          } else {
            this.cancelDrop(cx);
          }
        })
        .on_mouse_down("right", (_e, cx) => { cx.stop_propagation(); this.cancelDrop(cx); this.openMenu(path, entry.dir); })
        .child(entry.dir ? svg(`mods/${MOD_NAME}/chevron-${open ? "down" : "right"}.svg`).size(12).flex_none().text_color(t.dim) : div().w(12).flex_none())
        .child(svg(`mods/${MOD_NAME}/${entry.dir ? "folder" : "file"}.svg`).size(14).flex_none().text_color(isDropHere ? t.accent : t.muted))
        .child(div().flex_1().min_w(0).truncate().child(entry.name))
        .when(Boolean(mark), el => el.child(div().text_size(11).text_color(mark === "A" ? t.ansi2 : mark === "D" || mark === "U" ? t.ansi1 : t.blocked).child(mark))));
      if (entry.dir && open) this.rows(path, depth + 1, out, t);
    }
    return out;
  }

  render(cx) {
    const role = props()?.role;
    if (role === "menu") return this.renderMenu(cx);
    if (role === "create") return this.renderCreate(cx);
    if (role === "rename") return this.renderRename(cx);
    if (role === "delete") return this.renderDelete(cx);
    finishGrouping();
    if (key() !== this.context?.key) this.refresh(cx);
    const sig = shared(REFRESH_KEY);
    if (sig && sig.ts && sig.ts !== this.lastRefreshTs) {
      this.lastRefreshTs = sig.ts;
      if (sig.root === this.root && (sig.on ?? null) === (this.on ?? null)) {
        if (sig.expand) {
          const parts = sig.expand.split("/");
          for (let i = 1; i <= parts.length; i++) this.folders.add(parts.slice(0, i).join("/"));
        }
        if (sig.renamed) {
          const { from, to, dir } = sig.renamed;
          if (dir) {
            const updated = new Set();
            for (const folder of this.folders) {
              if (folder === from) updated.add(to);
              else if (folder.startsWith(from + "/")) updated.add(to + folder.slice(from.length));
              else updated.add(folder);
            }
            this.folders = updated;
          }
          if (this.file === from) this.show(to, cx);
        }
        if (sig.deleted) {
          const { path: delPath } = sig.deleted;
          for (const folder of [...this.folders]) {
            if (folder === delPath || folder.startsWith(delPath + "/")) {
              this.folders.delete(folder);
              this.entries.delete(folder);
            }
          }
          if (this.file === delPath || this.file?.startsWith(delPath + "/")) this.show(null);
        }
        this.refresh(cx);
      }
    }
    const t = theme();
    const dropRoot = Boolean(this.drag?.moved && this.dropTarget === "");
    const headerRight = this.drag?.moved
      ? (this.dropTarget !== null
        ? `${this.drag.name} → ${this.dropTarget || "корень"}`
        : `Перетаскивание: ${this.drag.name}`)
      : (this.file ?? this.root?.split(/[\\/]/).pop() ?? "");
    return v_flex().id("files").size_full().min_h(0).rounded(10).overflow_hidden().bg(t.background).border_1().border_color(dropRoot ? t.accent : t.border).text_color(t.foreground).text_size(13)
      .on_mouse_up("left", (_e, cx) => this.cancelDrop(cx))
      .child(h_flex().id("files-header").h(42).flex_none().px(14).gap(8).items_center().border_b(1).border_color(dropRoot ? t.accent : t.border)
        .when(dropRoot, el => el.bg(t.selected))
        .on_mouse_move((_e, cx) => {
          if (!this.drag || this.file) return;
          cx.stop_propagation();
          this.drag.moved = true;
          this.hoverDrop("", cx);
        })
        .on_mouse_up("left", (_e, cx) => {
          if (!this.drag || this.file) return;
          cx.stop_propagation();
          this.finishDrop("", cx);
        })
        .when(Boolean(this.file), el => el.child(div().id("files-back").w(20).cursor_pointer().text_color(t.muted).on_click((_e, cx) => { this.show(null); cx.notify(); }).child("←")))
        .child(div().font_semibold().child("Files"))
        .child(div().flex_1().min_w(0).truncate().text_right().text_size(12).text_color(this.drag?.moved ? t.accent : t.dim).child(headerRight))
        .when(!this.file && Boolean(this.root), el => el.child(
          h_flex()
            .gap(2)
            .flex_none()
            .items_center()
            .child(
              h_flex()
                .id("files-new-file")
                .size(26)
                .flex_none()
                .items_center()
                .justify_center()
                .rounded(6)
                .cursor_pointer()
                .text_color(t.muted)
                .hover(s => s.bg(t.hover).text_color(t.foreground))
                .tooltip("Новый файл")
                .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
                .on_click(() => openCreateDialog("file", this.root, this.on, ""))
                .child(svg(`mods/${MOD_NAME}/file-plus.svg`).size(14).flex_none())
            )
            .child(
              h_flex()
                .id("files-new-folder")
                .size(26)
                .flex_none()
                .items_center()
                .justify_center()
                .rounded(6)
                .cursor_pointer()
                .text_color(t.muted)
                .hover(s => s.bg(t.hover).text_color(t.foreground))
                .tooltip("Новая папка")
                .on_mouse_down("left", (_e, cx) => cx.stop_propagation())
                .on_click(() => openCreateDialog("folder", this.root, this.on, ""))
                .child(svg(`mods/${MOD_NAME}/folder-plus.svg`).size(14).flex_none())
            )
        )))
      .when(!this.file, el => el.child(v_flex().id("files-tree").flex_1().min_h(0).overflow_y_scrollbar().p(6)
        .on_mouse_move((_e, cx) => {
          if (!this.drag) return;
          this.drag.moved = true;
          this.hoverDrop("", cx);
        })
        .on_mouse_up("left", (_e, cx) => {
          if (!this.drag) return;
          cx.stop_propagation();
          this.finishDrop("", cx);
        })
        .children(this.rows("", 0, [], t))
        .when(Boolean(this.error) || !this.entries.get("")?.length, el => el.child(div().p(8).text_size(12).text_color(t.dim).child(this.error || (this.loading ? "Loading files…" : this.root ? "No files" : "No folder"))))
        .when(this.limited, el => el.child(div().p(8).text_size(11).text_color(t.dim).child("File list limited to 500 entries per folder and 5,000 total")))))
      .when(Boolean(this.file), el => el.child(this.code ? Editor.new(this.code).flex_1().min_h(0) : div().p(12).text_color(t.dim).child(this.fileError || "Loading file…")));
  }
}
