# Herdr + GSD template

[Open WSL files and folders in Windows Explorer](docs/wsl-links.md) with Ctrl+click. The standalone agent guide includes optional link formats.

English | [Русский](README.ru.md)

A public template for orchestrating development with **GSD + herdr-core + several coding agents**.

The repository holds no application code and no ready `.planning/`. It supports two scenarios:

1. start a new project;
2. lay the orchestration layer over an existing Git repository.

The owner (**Antigravity CLI** by default) runs the GSD lifecycle and is the only writer of canonical `.planning/`.
All other work (review, plan execution, research, debugging) goes to **one-shot workers**,
which the scheduler picks by capability, live subscription quotas, reserves and review independence.
**Codex** is first for planning tasks, execution, review, research and debugging.
Routing still checks reserves, concurrency and review independence. Claude remains an optional fallback.
Select a Gemini model in `agy`. The owner budget uses the lower of the five-hour and weekly balances.
Claude/GPT limits and Flow credits are separate.

> The repository grew out of the talk **"Building an (almost) continuous cycle with blackjack and GSD"**.
> Talk context and announcement: [Thoughts and Bytes - conference post](https://t.me/thoughts_and_bytes/27) (in Russian).
> Author's channel: [Thoughts and Bytes](https://t.me/thoughts_and_bytes/).

## Projects used

- [Open GSD / GSD Core](https://github.com/open-gsd/gsd-core) - project lifecycle, planning artifacts, verification.
- [herdr-core](https://github.com/herdrdev/herdr-core) (`hc`) - long-lived terminals for programs and agents, parent-child links, events, machines.
- [Herdr App](https://github.com/herdrdev/herdr-app) - optional native UI; the Mission Control dashboard runs in it.
- Antigravity CLI (`agy`) - default owner.
- [Claude Code](https://github.com/anthropics/claude-code) - optional owner and fallback executor.
- [OpenAI Codex](https://github.com/openai/codex) - preferred executor and independent reviewer.

The template is not part of these projects and is not affiliated with their developers.

## Verified baseline

The runtime baseline was verified on **2026-11-02** (Windows 11, Herdr App 0.1.11 and WSL2 Ubuntu 24.04). GSD Core 1.26.0 was verified separately on **2026-12-30**.

| Component | Baseline |
|---|---:|
| GSD Core | `1.26.0` (pinned in bootstrap) |
| herdr-core `hc` | `>= 0.1.16` |
| Antigravity CLI | `>= 1.6.5` |
| Claude Code (optional) | `>= 2.1.316` |
| Codex CLI | `>= 0.165.0` |
| Node.js / npm | `>= 24` / `>= 10` (GSD requirement) |
| Python | `>= 3.11` (`tomllib`) |

The old Herdr terminal multiplexer (`herdr agent|pane|tab|workspace`) is not used: any instruction with a `herdr ...`
command is obsolete, and only herdr-core `hc` is required. Moving from v0.1: [MIGRATION](.orchestration/docs/MIGRATION.md).

```bash
./scripts/version-check.py --strict
./scripts/doctor.sh
```

[Runtime compatibility and upgrade notes](docs/compatibility.md)

## Quick start

### For a person

1. Install Git, Python, Node.js, herdr-core (`hc`), Antigravity CLI (`agy`) and Codex CLI
   (versions: Verified baseline above). Herdr App is optional: with it every worker gets its own tab.
2. Create the project (New project) or lay the template over a repository (Existing repository); both end
   with `./scripts/bootstrap.sh`.
3. Open a terminal inside the project in Herdr App and start `agy` there; the first prompt is in New project.
   A terminal opened from the App carries the `herdr.space` label, so workers land in the same space.
4. Workers appear as tabs `w-<id>` next to the owner (space rules: [OPERATIONS 3.2](.orchestration/docs/OPERATIONS.md)).
   Without the App: `hc ls`, `hc attach w-<id>`, `python3 scripts/orch.py watch`.
5. A worker that waits for a person (`blocked`, or `startup.ok: false` after `dispatch`) shows a dialog in its tab:
   answer it there. The owner never answers permission dialogs for you.
6. Results: the owner collects them with `orch.py collect <id>`; the report path is in the task contract,
   a copy goes to `.orchestration/runtime/reports/`.

### For the owner agent

1. Follow the start steps of `AGENTS.md` (owner check, skills, `doctor`, `hub start`, `status`).
2. Check the environment: `$HC_TERMINAL_ID` is set and `hc get "$HC_TERMINAL_ID"` shows the `herdr.space` label;
   without the label workers go to the project's space.
3. Start workers only with `orch.py dispatch`, never with a raw `hc run` and never with `herdr ...`. `dispatch`
   already does what herdr-core needs: background start under the owner terminal, `--outlive-parent`,
   the caller's environment through `env`, `codex --no-daemon`, the space label and the start check.
4. Launch independent workers in parallel as needed. Check startup, end the owner turn and
   leave the Herdr tab open. The hub resumes the owner when reports are ready.
   Use `orch.py wait` for manual diagnosis.
5. `orch.py collect <id>`: success is the report sentinel plus, for execution, commits on a clean branch;
   the worker status `done` or `idle` is not success. The full loop: [orch-workers](.agents/skills/orch-workers/SKILL.md).

The general scheme of launching agents through `hc` outside this template (environment check, space and tab
choice, start flags, start checks, waiting, cleanup) is described once in herdr-agent-kit:
[Launching agents in herdr-core](https://github.com/Khazhinov/herdr-agent-kit/blob/main/concepts/herdr-launch.md).

## Architecture

```text
Human ── Herdr App (Windows/macOS/Linux) ── Mission Control (mod + layout)
                    │ SSH machine or local core
                    ▼
               herdr-core (hc)
                    │
   Owner (agy) ─────┤ scripts/orch.py: route / dispatch / wait / collect
     GSD lifecycle  │      │
     .planning/     │      ├─ quotas: Gemini + 3P, Codex RPC, Claude statusline, static, unknown
                    │      ├─ policy: .orchestration/routing.toml (chains, reserves, independence)
                    │      └─ registry: .orchestration/agents.toml (antigravity, codex, claude, ...)
                    │
                    ├── w-<id>  Codex   execute  (worktree orch/<id>)
                    ├── w-<id>  Codex   review   (root, read-only)
                    ├── orch-<project>  hub: publishes state for the dashboard
                    └── tool-<module>   tool agents (herdr-agent-kit)
```

| Layer | Responsible for |
|---|---|
| GSD | lifecycle, plans, verifier, `planning.inspect` for the dashboard |
| `scripts/orch.py` | quotas, routing, task contract, worktrees, completion evidence |
| herdr-core | processes, terminals, parent-child links, OSC statuses, events, documents, machines |
| Herdr App | human interface: worker tabs, Mission Control |
| Git | execution evidence: branch, commits, clean tree |

Details: [ARCHITECTURE](.orchestration/docs/ARCHITECTURE.md), decisions: [DECISIONS](.orchestration/docs/DECISIONS.md).

## Invariants

- Durable state = GSD artifacts + `docs/orch/` reports + task records + Git, not chat history.
- Only the `owner` from `routing.toml` changes canonical `.planning/`.
- Worker status (`working/blocked/done/idle`) is a runtime signal, not task success.
- Task success = a report with the marker on its last line + (for execution) commits on the branch with a clean tree.
- An unknown or stale quota never counts as "available": heavy work moves further down the chain.
- Crossing a reserve does not move a task that is already running.
- The reserve must survive the task: the scheduler subtracts the measured spend of the task and the expected spend of running tasks on the same account.
- A worktree is not removed while a live terminal runs inside it (`orch.py` checks with `hc ls`).
- A worktree isolates files, but not databases, ports, caches and external APIs (`.orchestration/hooks/worktree-env`).
- Public defaults never enable unrestricted permissions or auto-approval.

## New project

```bash
git clone https://github.com/Khazhinov/herdr-gsd-template.git my-project
cd my-project
git remote set-url origin <your-repository-url>
./scripts/bootstrap.sh
```

Open the folder in Herdr App (or any terminal with `hc`) and start `agy`. First prompt:

```text
Initialize this repository according to AGENTS.md: run doctor,
start the orchestration hub, show quotas and routing, then wait for my GSD command.
```

Then `/gsd-new-project`, then `./scripts/apply-gsd-policy.py`.

## Existing repository

```bash
/path/to/herdr-gsd-template/scripts/install-into-repo.sh /path/to/repo
cd /path/to/repo
# resolve conflicts from .orchestration/merge-required/, if any
./scripts/bootstrap.sh
```

Existing files are never overwritten: the template version goes to `.orchestration/merge-required/`,
and bootstrap refuses to run until the conflicts are resolved. Then `/gsd-onboard` and `./scripts/apply-gsd-policy.py`.

## Owner work cycle

For Gate 2, review the plans with `python3 scripts/orch.py dispatch review.md --role review --id plans-14 --gate-phase 14`.
Collect the review and stop after independent approval. Show `/clear` and `/gsd-execute-phase 14`.
Only when the user requests execution run `python3 scripts/orch.py gate resume 14 --confirmed`.
Any change to the plan set requires a new review. Ordinary reviews do not activate this check.

Run `node scripts/phase-state.cjs` from the project root. With local GSD installed,
the owner can use `--repair --plans 4` for a four-plan phase to add a missing count
and refresh a stale snapshot. Review and commit the planning changes together.

For a sibling checkout, set `extra_write_roots = ["../peer"]` under `[agents.codex]` in
`.orchestration/agents.local.toml` and pass `--write-root ../peer` only to the execute
tasks that need it. Other CLIs need an equivalent `write_root_flag`.
With Agent Kit 0.2.0+, use `tool-ask MODULE "request" --async` followed by
`tool-wait MODULE ID --timeout 1800`. Resume a timeout by ID.

```bash
python3 scripts/orch.py quota                      # live quotas of all agents
python3 scripts/orch.py route execute              # who gets a heavy task and why
python3 scripts/orch.py dispatch task.md --role execute --id 14-01
# End the turn here. Herdr sends the dispatch ID when the report is ready.
python3 scripts/orch.py collect 14-01              # evidence, commit, stop the worker
python3 scripts/orch.py worktree merge 14-01
```

Mission Control links execute tasks such as `14-01`, `14-01-api` and `p14-01-api` to plan `14-01`.
Use `--id api --plan 14-01` to set the plan explicitly. This overrides the ID prefix.
Keep using the task ID for collect and merge. A review dispatched with `--role review --of api`
inherits the plan of the execute task `api`. Mission Control shows the latest attempt as running,
collected, reviewing, reviewed or needs fix (incomplete result or major issue). These plans stay
out of Up next. Only a plan summary marks completion. The dashboard leaves GSD files unchanged.

Step-by-step protocol for the owner agent, including GSD checkpoints: [orch-workers](.agents/skills/orch-workers/SKILL.md).

### Quotas

| Agent | Source | Confidence |
|---|---|---|
| Codex | `codex app-server` -> `account/rateLimits/read` (5h/7d windows, reset credits) | `official-rpc`; fallback: session logs |
| Antigravity | `agy usage --json` (Gemini Models, 5h/7d) | `official-cli` |
| Antigravity 3P | `agy usage --json` (Claude and GPT models, 5h/7d) | `official-cli` |
| Claude | statusline `rate_limits`, saved by `orch.py statusline-tap` and, when installed, herdr-agent-kit's global wrapper (any session) | `official-statusline`, stale after 30 min |
| Others | `quota = "static"` with a budget in `agents.local.toml`, or `none` | `configured-static` / `unknown` |

Role strategies: `ordered` (first suitable agent in the chain), `cheapest` (by `cost_tier`),
`use-or-lose` (the subscription whose quota burns first: remaining percent per hour until the narrowest window resets).

### Optional Opus researcher and agent badges

Codex remains first for research. When Codex is ineligible, the template can use
`antigravity-opus` via `agy --model claude-opus-5-5-high`. Check access with `agy models`.
Remove this entry from the research chain if the model is unavailable or you want to
disable it. To try Opus first, merge this example into `.orchestration/routing.local.toml`.

```toml
[roles.research]
chain = ["antigravity-opus", "codex", "claude"]
```

One `agy usage --json` snapshot supplies two separate budgets. Gemini belongs to the owner.
Opus uses the smaller of the five-hour and weekly balances in `Claude and GPT models`.
This pool is separate from Claude Code, Codex and Flow credits. An unused 100% window
can lack a reset time. Missing or stale readings skip Opus even for light work
(`require_known_quota = true`). Run `python3 scripts/orch.py route research` to check selection.

Mission Control displays configured labels. It cannot detect a model change in a live
terminal. Set the actual model and effort in each CLI. To label them, merge matching
values into `.orchestration/agents.local.toml`. These examples change only the badges.

```toml
[agents.antigravity]
model_label = "neon 4"
strength = "xhigh"

[agents.codex]
model_label = "astra 6.3"
strength = "high"
```

The examples produce `agy(neon 4 ●)` and `codex(astra 6.3 ◕)`. The Opus entry reads
`agy(opus 5.5 ◕)`. The symbols represent configured effort (low ◔, medium ◑, high ◕,
xhigh or max ●). Use `runtime_label` or `strength_icon` to customize a badge, or `display`
to replace it. Projects using older publishers fall back to agent IDs.

### Mission Control

Use the first line of `<objective>` in each PLAN.md for a short plain-text outcome,
such as `Restore saved filters after sign-in`. Keep task `<name>` values short and
put execution details on later lines. For older plans, the panel removes common
Markdown and wave/slot prefixes. If only a wave/slot label remains in the source
line, the panel uses the first named task.

After installing or updating in an already open owner session, run
`python3 scripts/session-start.py` once from the project root. Check for `"status": "ready"`.
New sessions use the SessionStart hook. This starts the publisher or replaces a stale one.
Back up custom mod edits before reinstalling the mod.

In WSL the panel matches a shortened path against a terminal ID on the same machine.
After a `cd`, the current folder takes priority. Recent includes project tools and external Kit
workers with a known project caller. A short project name alone is insufficient.
[Cross-review preset and strict independence](.orchestration/docs/REVIEW.md#3-independence).

```bash
python3 scripts/orch.py hub start        # state publisher in its own hc terminal
./scripts/herdr-app-install.sh           # mod + "GSD Mission Control" layout in Herdr App
```

The installer regenerates the layout from the app's `main` and keeps sidebar blocks that other
installers changed or added (for example herdr-agent-kit's space groups and agent limits).
It also preserves an existing Git Graph tab and panel. The Files panel supports copy path,
create, rename, confirmed deletion and drag-and-drop. On Windows it can reveal an entry in Explorer.

The panel appears only in an App space whose terminals run inside a project with a running hub;
in other spaces it collapses. Updates are reactive: the hub changes its terminal labels on every
change, the App redraws the mod, and worker statuses come straight from OSC 7501.

| Block | Content |
|---|---|
| Header | project, owner, milestone, phase, GSD status and stop point; Restart button for the hub |
| Advice | owner hints: compact or clear context, owner handoff, template update; click a command to copy it |
| Active | running workers: status, agent message, run time; Open, Peek, Stop |
| Up next | nearest plans not yet started |
| Plan | the whole milestone plan: ROADMAP phases, waves inside them, plans and tasks, as far as GSD knows them |
| Limits | quotas per pool (Gemini, Antigravity 3P, Codex, Claude) per window, with exact reset time in the system format; while herdr-agent-kit's `agent-limits` mod is on screen only the per-task quota cost stays here |
| Routing | next agent for each role, reason in the tooltip |
| Recent | latest finished tasks and tool agents |

![Mission Control in Herdr App](docs/images/mission-control-app.png)

| Advice and workers | Plan, limits, routing |
|---|---|
| ![Advice and active workers](docs/images/mission-control-top.png) | ![Plan, limits and routing](docs/images/mission-control-plan.png) |

Screenshots show a fictional demo project; quotas are real.

The hub exits on its own when no live terminal works inside the project for an hour (OPERATIONS, section 4).

Without Herdr App the same snapshot is available as `python3 scripts/orch.py watch` in any terminal.

## GSD policy

`apply-gsd-policy.py` applies `.orchestration/gsd-policy.overlay.json` to `.planning/config.json`:
the built-in `plan_check` and `code_review` are off (independent workers do them),
`verifier` is on, `cross_ai_command` points to the `orch.py gsd-cross-ai` bridge (off by default),
`review.default_reviewers = ["codex"]` for the strict profile via `/gsd-review`. Rationale: [REVIEW](.orchestration/docs/REVIEW.md).

## Multiple agents

An agent is added with an entry in `.orchestration/agents.toml` and its name in the role chains of `routing.toml`.
The scheduler code contains no agent identifiers (a test checks this).
Kimi Code, OpenCode and ZCode are listed as `candidate` / `experimental` and are never picked automatically
(`auto_stability` in `routing.toml`); an explicit `--agent <id>` is allowed. OpenCode passed the smoke test
for the `research` role (COMPATIBILITY); Kimi Code and ZCode have not passed it yet. Without a vendor quota API
they need a `static` budget in `agents.local.toml`, otherwise heavy work never reaches them.

The owner can be replaced: `orch.py owner set <agent> --launch` after `/gsd-pause-work` (OPERATIONS, section 5).
`orch.py advice` and Mission Control suggest when to compact or clear the owner context,
when to hand the role over and when a new template release is out.

## Optimization stack

The machine-wide stack (code graph, shell output filter, output sandbox, answer style, minimal code
rules, Codex permission profile) is set up per agent, not per project. Its description, configuration
examples with rationale, installers and journal live in a separate repository:
[agent-token-stack](https://github.com/Khazhinov/agent-token-stack). This template adds the
project-level part below.

Context economy rules are the same for the owner and the workers and live in
`.agents/skills/gsd-context-discipline/SKILL.md`: code graph search or `rg` before wide reads,
ranged reads, no rereading of unchanged files, re-review only of the diff,
deterministic checks in one batch with only the summary printed, large logs in files, not in chat.
The task contract (`.orchestration/templates/task.md`) adds quota spending rules: a long command is
one call with the maximum timeout, no polling with `ps`/`tail`. Owner context hygiene:
`orch.py advice` (OPERATIONS, section 5.1).

`.mcp.example.json` is a starter for project-level MCP code graph or repository search.
`.orchestration/versions.env` pins the verified versions of GSD, herdr-core, agent CLIs, Node.js and
Python; `scripts/version-check.py` compares the installed versions with them; the upgrade procedure is
in OPERATIONS, section 7.

## Security

- Agents start without sandbox or approval bypass flags; local relaxations go only into
  the git-ignored `.orchestration/agents.local.toml`.
- A Codex worker gets write access to the shared `.git` (`--add-dir`) and trust only for the worktree created for it.
- A worker never confirms permission dialogs itself: `blocked` is visible in the App and the dashboard.
- Tool agents keep secrets in their own environment; the owner gets a capability, not a token.

## Checks

```bash
./scripts/test-template.sh     # static checks, overlay, reconcile, routing, quotas, lifecycle
```

CI (`.github/workflows/template-self-check.yml`) runs the offline suite and installs the pinned GSD version,
checking overlay keys against the GSD schema manifest.

## Companion repository

[herdr-agent-kit](https://github.com/Khazhinov/herdr-agent-kit) (formerly herdr-tool-agents) - machine registry of MCP folders
and service repositories with visible worker agents, reusable from any project:
`orch.py tools`, `orch.py tools-link`, `orch.py tool-ask`; call services with
`orch.py tool-call MODULE FUNCTION --arg NAME=VALUE`. Repeat `--arg` for each parameter.
Use `--async` and `tool-wait` for longer calls. The service sets the default timeout.
With a Kit version supporting automatic cleanup, use `orch.py tool-ask --keep-open` for intermediate
requests only. The final call closes the worker.

## License

MIT. See [LICENSE](LICENSE).

## Automatic owner startup

After bootstrap, project-local Codex configuration defaults to `features.daemon_auto_start = false`; with that setting, users can run plain `codex` without adding `--no-daemon`. Antigravity, Codex and Claude SessionStart hooks preserve existing handlers, start the idempotent status hub from the project root, and supply the agent-entry context. Workers in nested worktrees skip owner startup. A disconnected core is recorded in ignored runtime state and does not prevent the agent from accepting a task. Install/show Mission Control once with `scripts/herdr-app-install.sh`; the hub then supplies its live data automatically.
