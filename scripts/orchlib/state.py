"""One machine-readable snapshot for dashboards: routing, quotas, tasks, GSD.

Published three ways, all optional for orchestration itself:
  .orchestration/runtime/state.json   (files: Herdr App mod, TUI, humans)
  hc document orch-<project>          (herdr-core doc event for subscribers)
  labels on the watch terminal        (orch.rev, orch.q.*: re-render trigger
                                       for Herdr App mods without polling)
"""

import json
import re
import subprocess
import time
from pathlib import Path

from . import advice, hc, quota, tasks
from .config import project_name


def gsd_tools(root, runtime="antigravity"):
    directories = {"antigravity": ".agents", "claude": ".claude", "codex": ".codex"}
    preferred = directories.get(runtime)
    for directory in dict.fromkeys([preferred, *directories.values(), Path.home() / ".claude"]):
        if directory:
            tool = root / directory / "gsd-core/bin/gsd-tools.cjs"
            if tool.is_file():
                return str(tool)
    return None


def stopped_at(root):
    """GSD's own resume point from the STATE.md frontmatter."""
    try:
        head = (root / ".planning" / "STATE.md").read_text().split("---")[1]
    except (OSError, IndexError):
        return None
    m = re.search(r"^stopped_at:\s*(.+)$", head, re.M)
    return m.group(1).strip().strip('"') if m else None


def gsd_query(root, tool, *args):
    p = subprocess.run(
        ["node", tool, "query", *args], check=True, cwd=root, capture_output=True, text=True, timeout=30
    )
    out = p.stdout.strip()
    # Payloads over 50 KB spill to a temp file: "@file:<path>".
    return json.loads(Path(out[6:]).read_text() if out.startswith("@file:") else out)


def planning(cfg):
    """The whole milestone plan as GSD knows it: every ROADMAP phase
    (`roadmap analyze`) and, for phases already planned, their plans, waves and
    tasks (`planning.inspect`, schema v1, GSD >= 1.19). Read-only queries."""
    root = cfg["root"]
    if not (root / ".planning").exists():
        return {"available": False, "reason": "no .planning/"}
    owner = cfg["agents"][cfg["routing"]["owner"]]
    tool = gsd_tools(root, owner.get("gsd_runtime"))
    if not tool:
        return {"available": False, "reason": "GSD not installed in this project"}
    try:
        data = gsd_query(root, tool, "planning", "inspect")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError) as e:
        return {"available": False, "reason": f"planning.inspect unavailable: {e}"}
    if data.get("schema_version") != 1:
        return {
            "available": False,
            "reason": f"unsupported planning.inspect schema {data.get('schema_version')}",
        }
    try:
        roadmap = gsd_query(root, tool, "roadmap", "analyze")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        roadmap = {}
    summary = summarize(data, roadmap)
    resume = None if summary["status"] == "executing" else stopped_at(root)
    return {"available": True, "stopped_at": resume, **summary}


def live_planning(snapshot, workers):
    """Overlay current execution without changing the cached GSD snapshot."""
    if not snapshot.get("available"):
        return snapshot
    # Task files are ordered by ID. A retry supersedes older results for the same plan.
    statuses = {}
    for task in sorted(workers, key=lambda t: t.get("started_at") or 0):
        plan = task.get("plan")
        if not plan or task["state"] not in ("running", "complete", "incomplete"):
            continue
        review = task.get("role") == "review"
        if task["state"] == "running":
            statuses[plan] = "reviewing" if review else "running"
        elif task["state"] == "incomplete" or task.get("verdict") == "Major issue: yes":
            statuses[plan] = "needs-fix"
        else:
            statuses[plan] = "reviewed" if review else "collected"

    phases = snapshot["phases"].copy()
    live = {**snapshot, "phases": phases}
    for index, phase in enumerate(phases):
        active = [p["id"] for p in phase["plans"] if p["id"] in statuses and not p.get("complete")]
        if not active:
            continue
        plans = [{**p, "status": statuses[p["id"]]} if p["id"] in active else p
                 for p in phase["plans"]]
        phases[index] = {**phase, "plans": plans}
        if _phase_key(phase["id"]) == _phase_key(snapshot["phase"]):
            phases[index]["status"] = "executing"
            live.update(active_plans=active, plan=active[0], status="executing", stopped_at=None)
    return live


def planning_stamp(root):
    # Task writes atomically replace files, changing the directory mtime even
    # when the last terminal event arrived before dispatch or collect saved.
    def stamp(path):
        try:
            return path.stat().st_mtime_ns
        except OSError:
            return 0

    folder = root / ".planning"
    markdown = max((stamp(p) for p in folder.rglob("*.md")), default=0)
    return markdown, stamp(folder / "state.json"), stamp(root / ".orchestration/runtime/tasks")


def _v(x):
    return x.get("value") if isinstance(x, dict) else x


def _first_line(text, n=None):
    return text.strip().splitlines()[0][:n] if isinstance(text, str) and text.strip() else None


def _plan_title(plan):
    # planning.inspect supplies only the first objective line, without a frontmatter title.
    line = _first_line(plan.get("objective"))
    if not line:
        return None
    line = re.sub(r"^(?:#{1,6}|[-*+])\s+", "", line)
    line = re.sub(r"(?<!\w)(`|\*\*|__|\*|_)(?=\S)(.+?)(?<!\s)\1(?!\w)", r"\2", line)
    # Require a slot or delimiter so ordinary goals like "Wave 2 support" survive.
    line = re.sub(
        r"^wave\s+\d+\b"
        r"(?:\s*(?:[,:/|·\u2013\u2014-]\s*)?slot\s+\d+(?:/\d+)?\b|(?=\s*[:|\u2013\u2014-]))"
        r"(?:\s*\([^)]*\))?\s*(?:[:|\u2013\u2014-]|\.(?=\s|$))?\s*",
        "", line, flags=re.I,
    )
    if line:
        return line[:140]
    # A metadata-only objective has no visible goal. Use the first named task.
    for task in plan.get("tasks") or []:
        if isinstance(task, dict) and (name := _first_line(task.get("name"), 140)):
            return name
    return None


def _phase_key(n):
    """GSD writes phase dirs zero-padded ("01", "03.1"), ROADMAP numbers are not ("1")."""
    return re.sub(r"^0+(?=\d)", "", str(n))


def summarize(d, roadmap=None):
    planned = {}
    for ph in d.get("phases", []):
        plans = []
        for p in ph.get("plans") or []:
            if not isinstance(p, dict) or p.get("superseded"):
                continue
            plans.append(
                {
                    "id": p.get("id"),
                    "complete": bool(p.get("hasSummary")),
                    "wave": p.get("wave"),
                    "title": _plan_title(p),
                    "tasks": [
                        {
                            "n": t.get("index"),
                            "name": _first_line(t.get("name"), 100)
                            or t.get("type")
                            or t.get("kind"),
                            "status": t.get("status") or "unknown",
                            "checkpoint": "checkpoint" in str(t.get("type") or t.get("kind") or ""),
                        }
                        for t in p.get("tasks") or []
                        if isinstance(t, dict)
                    ],
                }
            )
        planned[_phase_key(ph.get("phase_id"))] = {
            "dir": ph.get("dir"),
            "complete": ph.get("complete"),
            "goal": _v(ph.get("goal")),
            "verification": (ph.get("verification") or {}).get("status"),
            "plans": plans,
        }
    phases = []
    for rp in (roadmap or {}).get("phases", []):
        num = str(rp.get("number"))
        ph = planned.pop(_phase_key(num), {})
        phases.append(
            {
                "id": num,
                "name": rp.get("name"),
                "goal": rp.get("goal") or ph.get("goal"),
                "status": rp.get("disk_status"),
                "complete": bool(rp.get("roadmap_complete") or ph.get("complete")),
                "verification": ph.get("verification"),
                "plans": ph.get("plans", []),
            }
        )
    # Phases on disk that the ROADMAP no longer lists still show.
    for num, ph in planned.items():
        phases.append(
            {
                "id": num,
                "name": ph.get("dir"),
                "goal": ph.get("goal"),
                "status": None,
                "complete": ph.get("complete"),
                "verification": ph.get("verification"),
                "plans": ph["plans"],
            }
        )
    act = d.get("active") or {}
    return {
        "milestone": (d.get("milestone") or {}).get("version"),
        "milestone_name": (d.get("milestone") or {}).get("name"),
        "progress": (roadmap or {}).get("progress_percent"),
        "phase": _v(act.get("phase")),
        "plan": _v(act.get("plan")),
        "status": _v(act.get("status")),
        "phases": phases,
    }


def providers(cfg, quotas, now, costs=None):
    """Group model variants by quota pool. One CLI can expose several pools."""
    out = {}
    for aid, a in cfg["agents"].items():
        kind = a.get("quota", "none")
        if kind == "none" or aid not in quotas:
            continue
        key = quota.account(cfg, aid)
        q = quotas[aid]
        if key not in out:
            out[key] = {
                k: q.get(k)
                for k in ("available", "confidence", "stale", "windows", "observed_at", "extra")
            }
            out[key]["agents"] = []
            # Measured spend of one task on this account (see tasks.costs).
            out[key]["task_cost"] = {w: (costs or {}).get(f"{key}/{w}") for w in ("heavy", "light")}
        out[key]["agents"].append(aid)
    return out


def project_tools(cfg, terms):
    """Kit workers run outside the project. Match their caller, never just a short name."""
    root = cfg["root"]
    project = project_name(cfg)
    callers = {t["address"] for t in terms if t.get("address") and t.get("state") == "live"
               and hc.in_project(t, root)}
    for term in terms:
        labels = term.get("labels") or {}
        if not labels.get("orch.tool") or labels.get("orch.project", project) != project:
            continue
        if labels.get("orch.root"):
            belongs = labels["orch.root"] == str(root)
        elif labels.get("orch.owner"):
            belongs = labels["orch.owner"] in callers
        else:
            belongs = hc.in_project(term, root)
        if belongs:
            yield term


def summary(d):
    result = {k: d[k] for k in ("selected", "weight", "strategy", "independent", "reason")}
    if d["strategy"] == "ordered" and d.get("candidates"):
        first = d["candidates"][0]
        busy = next((why for why in first["why"] if "busy " in why), None)
        if busy and first["agent"] != d["selected"]:
            result.update(primary=first["agent"], busy=busy)
    return result


def review_routes(cfg, quotas, override, data):
    roles = cfg["routing"].get("roles", {})
    if not roles.get("review", {}).get("strict_independence"):
        return {}
    authors = [cfg["routing"]["owner"]]
    for role, policy in roles.items():
        if role != "review":
            authors.extend(policy.get("chain", []))
    return {
        author: summary(tasks.decide(cfg, "review", quotas, override=override, ledger_data=data,
                                     exclude_account=quota.account(cfg, author)))
        for author in dict.fromkeys(authors)
    }


STRENGTH_ICONS = {"low": "◔", "medium": "◑", "high": "◕", "xhigh": "●", "max": "●"}


def _agent_meta(aid, a):
    strength = a.get("strength") or ""
    icon = a.get("strength_icon") or STRENGTH_ICONS.get(strength, "")
    runtime = a.get("runtime_label") or aid
    model = a.get("model_label") or ""
    if a.get("display"):
        display = a["display"]
    elif model or icon:
        inner = " ".join(part for part in (model, icon) if part)
        display = f"{runtime}({inner})"
    else:
        display = runtime
    return {
        "display": display,
        "runtime": runtime,
        "model": model,
        "strength": strength,
        "strength_icon": icon,
        "quota": a.get("quota", "none"),
    }


def compose(cfg, quotas=None, with_planning=True, terminals=None):
    quotas = quotas or quota.all_quotas(cfg)
    now = time.time()
    try:
        terms = terminals if terminals is not None else hc.ls(all_=True)
    except Exception:
        terms = []
    tools = [
        {
            "name": t.get("name"),
            "address": t.get("address"),
            "tool": (t.get("labels") or {}).get("orch.tool"),
            "status": (t.get("status") or {}).get("state")
            if isinstance(t.get("status"), dict)
            else t.get("status"),
            "state": t.get("state"),
        }
        for t in project_tools(cfg, terms)
    ]
    overrides = tasks.override_get(cfg)
    with tasks.admission():
        data = tasks.ledger()
    routes = tasks.preview(cfg, quotas, overrides=overrides, ledger_data=data)
    workers = tasks.refresh(cfg, terms)
    return {
        "schema": 1,
        "project": project_name(cfg),
        "root": str(cfg["root"]),
        "owner": cfg["routing"]["owner"],
        "agents": {aid: _agent_meta(aid, a) for aid, a in cfg["agents"].items()},
        "updated_at": now,
        "quotas": {
            a: {
                k: q.get(k)
                for k in (
                    "available",
                    "confidence",
                    "stale",
                    "windows",
                    "effective_remaining_percent",
                    "observed_at",
                    "extra",
                    "source",
                )
            }
            | {"headroom": quota.headroom(q, now)}
            for a, q in quotas.items()
        },
        "providers": providers(cfg, quotas, now, tasks.costs(cfg, data)),
        "routing": {role: summary(d) for role, d in routes.items()},
        "reviews_by_author": review_routes(cfg, quotas, overrides.get("review"), data),
        "override": overrides,
        "tasks": [
            {
                k: t.get(k)
                for k in (
                    "id",
                    "role",
                    "plan",
                    "agent",
                    "state",
                    "terminal",
                    "parent",
                    "notify_owner",
                    "name",
                    "branch",
                    "report",
                    "started_at",
                    "finished_at",
                    "verdict",
                    "live",
                    "sentinel",
                    "independent",
                    "reason",
                )
            }
            | {"startup_ok": (t.get("startup") or {}).get("ok")}
            for t in workers
        ],
        "tools": tools,
        "advice": advice.compute(
            cfg, quotas, sum(1 for t in workers if t.get("state") == "running")
        ),
        "planning": live_planning(planning(cfg), workers) if with_planning else None,
    }


def publish(cfg, state, hub=None, rev=None, terminals=()):
    path = tasks.runtime(cfg) / "state.json"
    tasks.write_json(path, state)
    hc.doc_put_once(f"orch-{state['project']}"[:32], state)
    if hub:
        workers = hc.active_workers(state.get("tasks", ()))
        panes = {
            t["address"]: (t.get("foreground") or {}).get("cwd") or t.get("cwd")
            for t in terminals
            if t.get("state") == "live" and t.get("address") and t["address"] != hub
            and hc.in_project(t, cfg["root"], workers)
        }
        labels = {
            "orch.hub": state["project"],
            "orch.state": str(path),
            "orch.panes": " ".join(panes),
            "orch.paths": json.dumps({tid: cwd for tid, cwd in panes.items()
                                      if cwd and not Path(cwd).is_relative_to(cfg["root"])}),
            "orch.rev": str(rev or int(state["updated_at"])),
        }
        for a, q in state["quotas"].items():
            eff = q.get("effective_remaining_percent")
            labels[f"orch.q.{a}"] = "?" if eff is None or q.get("stale") else f"{eff:.0f}"
        for role, d in state["routing"].items():
            labels[f"orch.route.{role}"] = d["selected"] or "-"
        try:
            hc.label(hub, labels)
        except hc.HCError:
            pass
    return path
