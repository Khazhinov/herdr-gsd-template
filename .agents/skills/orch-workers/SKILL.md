---
name: orch-workers
description: How the GSD owner routes review, execution, research and debug work to other coding agents through herdr-core with quota-aware routing (scripts/orch.py). Use at every GSD gate that needs a second agent, before any heavy execution, and when resuming a session with unfinished tasks.
---

# Orchestrated workers over herdr-core

One command surface: `python3 scripts/orch.py <command>` (below: `orch`).
It owns routing, quotas, worker lifecycle and evidence. Do not start agents with raw
`hc run`, and never `herdr ...` (the old Herdr multiplexer is removed; only herdr-core `hc` exists).
`dispatch` already applies the herdr-core launch rules (background start under the owner terminal,
`--outlive-parent`, caller environment through `env`, `codex --no-daemon`, the `herdr.space` label,
the first message as an argument). The general scheme outside this template: herdr-agent-kit
`concepts/herdr-launch.md` (https://github.com/Khazhinov/herdr-agent-kit/blob/main/concepts/herdr-launch.md).


Before dispatch from a new owner runtime, run `hc get "$HC_TERMINAL_ID"` through that agent's
own shell tool, then `orch hub start` and `orch status --no-planning`. Terminal identity and
`--no-daemon` do not grant sandbox socket access. An inaccessible core blocks delegation;
preserve the worker flow and report the permission error. See OPERATIONS section 3.3 for
`gsd_runtime`, launch rollback, permission checks and the separate quota gate.

## 1. Facts you can rely on

- `orch quota` shows live quota per agent. Antigravity uses `agy usage --json` (Gemini Models, 5h and weekly).
  Other sources include Codex app-server RPC (`official-rpc`),
  Claude statusline snapshot (`official-statusline`), else `unknown`.
- `orch route <role>` is a dry run: the agent that would be chosen and why. No side effects.
- Routing is deterministic from `.orchestration/routing.toml`: chain order, reserves,
  independence, `unknown` quota fails closed for heavy work. The reason is recorded in
  `.orchestration/runtime/decisions.jsonl`.
- A running task is never migrated when a quota crosses a reserve.
- The reserve must survive the task: routing subtracts the measured cost of one task
  (`quota_burn` recorded by `collect`, median of solo runs) and the cost still ahead of
  running tasks on the same account. Parallel heavy tasks on one account are admitted
  only while the projection stays above the reserve.
- Worker terminal status (`working`, `blocked`, `done`, `idle`) is runtime information only.
  Task success = report sentinel + (execute) commits on a clean worktree branch.

## 2. The loop for one task

1. Write a task contract from `.orchestration/templates/task.md` (goal, inputs, allowed
   scope, required checks). Keep it self-contained: the worker has no chat history.
   Store it under `.orchestration/runtime/` (ignored) or `docs/orch/` (committed).
2. `orch dispatch <contract.md> --role <execute|review|research|debug|plan> --id <id>`
   - `execute` gets its own worktree and branch `orch/<id>` automatically.
   - `--heavy/--light` overrides the role default weight; `--agent X` demands an agent
     (fails if it is not eligible: no silent fallback).
   - Review of a worker's result: add `--of <task id>`. Routing then excludes the author's
     quota account, so the reviewer is independent of the author, not only of the owner.
   - A task id is used once. Rerun with `--replace` (archives the old record and report)
     or pick a new id.
   - The output shows the agent, terminal, report path and the routing reason.
   - `startup.ok: false` means the worker waits for a person (trust/login). Tell the user;
     do not press keys for them.
3. Launch ready, independent contracts in parallel where appropriate. Check their startup,
   then end the owner turn and leave the Herdr tab open. Waiting happens between turns,
   with no `orch wait`, `sleep`, polling or background agent work.
   Each worker saves its report and ends its turn. The Herdr hub delivers the ready
   dispatch IDs to the original owner terminal in one notification per check.
   Collect those reports and act on their findings. End the turn again if the remaining
   workers are still running and no owner action is due. If the owner terminal was
   unavailable, collect manually at resume.
4. `orch collect <id>`: judges evidence, commits a complete worktree on its branch, backs the
   report up to `.orchestration/runtime/reports/`, stops the worker.
   - `state: complete` -> read the report, decide.
   - `state: running` -> the worker is alive without a report. End the owner turn
     unless a reported blocker needs diagnosis.
   - `state: incomplete` -> read why; fix the contract or route again. Never resend blindly.
5. Execute tasks: review the branch diff (`git diff <base>..orch/<id>`), usually by a
   review task with `--of <id>`, then `orch worktree merge <id>` (requires a collected
   `complete` task; refuses while any terminal is inside the worktree, when the owner tree is
   dirty, when the merge would conflict, or when the branch changes `.planning/`). Abandon with `orch worktree remove <id>` (branch kept).

## 3. GSD gates (default lean profile)

| GSD step | Owner action | Role |
|---|---|---|
| after `/gsd-discuss-phase` | review CONTEXT.md | review |
| after `/gsd-plan-phase` | review PLAN files against CONTEXT and requirements | review |
| plan execution | one task per plan, waves in order, non-overlapping scopes in parallel | execute |
| after execution | code review of the merged diff | review |
| then | GSD verifier (`workflow.verifier = true`) and human acceptance | - |

After discussion, continue through planning and independent review unless the user
or project requires a pause. Correct findings and repeat focused checks until green.
If a decision reports `independent: false`, record the gap and obtain an independent review.

During planning and Gate 2 review, check each PLAN.md for a short plain-text goal on
the first line of `<objective>` and a concise plain-text action in each task `<name>`.
Move wave, slot, worktree and other execution details to later objective lines or
the task body. Keep both labels free of Markdown and technical prefixes.

For Gate 2 always dispatch the plan review with `--gate-phase N` and a fresh ID.
Collect its report. On `Major issue: no` stop, show `/clear` and `/gsd-execute-phase N`
on separate lines and end the turn. Never run those commands on the user's behalf.
Only after the user requests execution run `orch gate resume N --confirmed`.
Changed plans need a new review. Ordinary reviews do not arm this gate.

Before execution verify `node scripts/phase-state.cjs`. With the pinned local GSD,
the owner may run `node scripts/phase-state.cjs --repair --plans N` with the actual
plan count to insert a missing field and refresh the snapshot. Review the diff and
commit `.planning/state.json` with the planning files. Record estimates before work and
actual durations afterwards. Never invent missing estimates to populate calibration.

For multi-repository work, list absolute targets in the contract. Request only required
directories via repeatable `--write-root` from the agent's local `extra_write_roots`.
Keep each repository's commit and publication policy. For Windows interop problems
use an authorized `hc run` in the correct space and cwd. Prefer an approved Linux
filesystem for file-heavy temporary builds on WSL.

After resume, complete the authorized waves, verification and any explicitly approved
release. Report elapsed times per wave and release, incidents, fixes, evidence,
untested paths and repository status. A phase request alone grants no deploy rights.

Strict profile (optional): additionally run `/gsd-review` with native reviewer lanes
(`review.default_reviewers`). Cross-AI execution through GSD itself is available as
`workflow.cross_ai_execution` with `cross_ai_command = python3 scripts/orch.py gsd-cross-ai`:
it routes each delegated plan exactly like `orch dispatch` and blocks until the report.

## 4. Choosing weights and agents

- Execution, planning, debugging: heavy. Reviews and research: light.
- Prefer letting `orch` choose. Use `orch prefer execute <agent>` (or the dashboard button)
  only for a deliberate human/owner decision; `orch prefer execute -` clears it.
- Parallel writers: only with non-overlapping `Allowed scope`; shared migrations, lockfiles
  and generated files are serialized. If independence is uncertain, run sequentially.
- Worktrees isolate files, not databases, ports, caches or queues: use
  `.orchestration/hooks/worktree-env` for those.

## 5. Visibility

- `orch hub start` runs the publisher in its own terminal. Herdr App shows it through the
  `GSD Mission Control` layout or window (`scripts/herdr-app-install.sh`).
- `orch status` prints the same snapshot in the terminal; `--json` for tools.
- Workers appear as tabs in Herdr App, never hidden: the owner's space, or the project's space when
  the owner terminal has none or `[workers] space = "project"` (OPERATIONS 3.2). The project's
  space is found by `foreground.cwd` of its terminals (`hc get`), not by their start folder `cwd`.
- Start check by hand: `hc get w-<id>` shows `state = live`, `status.state` and the `herdr.space` label.

## 6. Reusable tool agents

The herdr-agent-kit hub is the machine registry of folders with MCP servers and of service
repositories (repositories whose functions other projects call). Do not load those MCP servers into
the owner session.

- The user names MCP the project needs: `orch tools` lists registered modules; pick the matching
  ones (ask the user if unsure), then `orch tools-link <module>...`. It writes the git-ignored
  `.agent-tools/TOOLS.md` (index of linked modules, how to call), `.agent-tools/<module>.md` (tools
  or functions of one module) and a one-line pointer in `AGENTS.md`.
- Call: `orch tool-ask <module> "<narrow request naming tool and parameters>"` returns a file path
  with the answer. Parameters of a tool: the `card` command named in `TOOLS.md`. Read-only by
  default; add `--write` only when the user explicitly allowed that change.
- For long MCP work with Kit 0.2.0+, use `orch tool-ask MODULE "request" --async`,
  then `orch tool-wait MODULE ID --timeout 1800` or `orch tool-result MODULE ID`.
  Continue a timed-out request by ID. Never resend while delivery is uncertain.
- Use `orch tool-call MODULE FUNCTION --arg NAME=VALUE` for services. Repeat `--arg` as needed.
  Check the service card for parameters, profiles and authority. Use `--async` and `tool-wait`
  for long requests. Only use `--write` for the specific external change authorized by the user.
- With automatic Kit cleanup, add `--keep-open` only for intermediate turns on the same module
  and profile. Omit it for the final call. If no follow-up is needed, check `orch tool-status <module>`
  then `orch tool-stop <module>` for your own idle worker. Use the same `--profile` on both.
- The hub refreshes `.agent-tools/` of linked projects itself (`sync`); do not edit it.
