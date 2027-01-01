# Changelog

## 0.5.4 - 2027-01-01

- Keep collected plans visible in Mission Control and out of Up next while they await a summary. Show review progress, major findings and incomplete attempts for each plan in a wave.
- Link new reviews dispatched with `--of` to the execute task's plan. Only a GSD summary marks the plan complete.

## 0.5.3 - 2027-01-01

- Show the plan goal in Mission Control by removing common Markdown and wave/slot prefixes before truncation. Use the first named task when the prefix occupies the whole line.
- Ask planners and reviewers to keep the opening objective line and task names short and plain, with execution details below.

## 0.5.2 - 2027-01-01

- Link execute tasks to GSD plans by ID prefix or an explicit `--plan PP-NN`. Mission Control marks active plans as working and excludes them from Up next.
- Refresh the dashboard after dispatch, collection and GSD snapshot changes. Show parallel plans in the current phase and hide stale resume points during execution.

## 0.5.1 - 2027-01-01

- Keep the status hub alive across transient filesystem errors, including on Python 3.14. Publish the pending update after recovery and exit if the project directory is gone.
- Route Agent Kit service functions through `orch.py tool-call`. Owners can forward reproducible tooling incidents to a configured maintainer.

## 0.5.0 - 2026-12-31

- Bind Gate 2 reviews to the exact plan set and pause execution until the owner confirms the user requested that phase. Detect missing plan counts and stale GSD snapshots. Provide an explicit owner repair.
- Support per-task write roots from local settings, exact Codex worktree trust and long MCP requests with Agent Kit 0.2.0. Check local hooks and tool links.
- Keep Mission Control attached to WSL aliases and active external worktrees. Show busy routing and fallback decisions. Use high effort for the quota-checked Opus variant. Codex remains the default worker.

## 0.4.0 - 2026-12-31

- Keep Codex first for research and add an Antigravity Opus fallback with its own Claude and GPT quota. Skip it when the reading is missing or stale.
- Read Gemini and third-party limits in one CLI call. Accept unused full windows without inventing a reset time.
- Show configured model and effort badges and phase progress in Mission Control. Document the Opus-first preset and local labels.

## 0.3.1 - 2026-12-30

- Match Mission Control to live WSL panes on the correct machine. Prefer the current directory after a directory change. Explain how to start the publisher in an existing session.
- Limit Recent to project tools, including external Agent Kit workers with a known project caller.
- Add optional strict review independence across account variants, per-author routes and a local Antigravity and Codex cross-review preset. Keep default routing and commit ownership unchanged.

## 0.3.0 - 2026-12-30

- Default to Antigravity as the sole planning owner and Codex first for planning tasks, execution, review, research and debugging. Existing projects can keep their owner.
- Read the Gemini five-hour and weekly limits with `agy usage --json`. Keep third-party models and Flow credits separate. Handoff stays manual.
- Bootstrap the selected GSD runtime, preserve its hooks and use its dashboard tools. Stop applying Claude model names to other runtimes. Check existing model overrides when upgrading.
- Keep generated Antigravity settings and MCP data out of overlays. Test the three local installers and the 24 policy keys on GSD Core 1.26.0.

## 0.2.15 - 2026-12-30

- Pin GSD Core 1.26.0. Keep Herdr in charge of dispatch and run the GSD post-merge gate after every merge.
- Preserve the configured owner when applying policy. Reconcile duplicate Codex agent tables after installing both runtimes.
- Adapt the quota advice from PR #6. At 30% or less in the five-hour window, suggest a better eligible peer on another account. Reject unavailable, stale and exhausted peers. Keep static budgets comparable. Handoff remains manual.
- Pass tool worker lifetime options through to Agent Kit.

## 0.2.14 - 2026-12-01

- Notify an idle owner when a worker finishes a turn without a valid report. Group parallel worker notifications and archive a stale report before retrying.
- Start the project status hub from owner SessionStart, preserve existing hooks, and wait for interactive workers before sending contracts.
- Preserve Git Graph when reinstalling Mission Control and add a Files panel with file and folder actions. Protect existing files during creation and moves.
- Pin GSD Core 1.24.0 and update the hosted CI actions to v7. Validate the Claude installer and all 26 overlay keys on Node.js 24.

## 0.2.13 - 2026-11-09

- `doctor.sh` checks the agent environment (Codex daemon, writable cache) first, before the slow
  static checks.
- `doctor.sh` no longer fails when quota reserves admit no agent for `execute`: it reports it and
  still passes; before, it exited with code 4, the same code as a broken Codex sandbox, and printed no
  result line. Exit codes are listed at the top of the script.

## 0.2.12 - 2026-11-09

- `orch.py` and `doctor.sh` stop with exit code 6 when a command runs inside the shared Codex
  app-server daemon (a plain `codex` without `--no-daemon`), which carries another terminal's
  `HC_TERMINAL_ID`, sandbox and `PATH`.
- `doctor.sh` checks that the orchestration cache is writable, also through `codex sandbox`; inside a
  Codex session it skips the nested `codex sandbox` checks, which always fail there.
- `orch.py hub start` restarts a hub whose configuration or code changed after it started; before, a
  hub kept the old owner and routes after `owner set` or a template update.
- Mission Control runs `orch.py` through a login shell: a hub restarted from the App had no
  `~/.local/bin` in `PATH`, and every route showed NONE.
- OPERATIONS 3.3 and 5: the Codex daemon, the writable cache, a handoff with a plain agent start.

## 0.2.11 - 2026-11-09

- `orch-workers`: the end of a turn shows as `done` or as `idle` in any runtime; the 0.2.10 note that
  Codex always ends with `done` was wrong.

## 0.2.10 - 2026-11-09

- Owner switch: `owner set` keeps `routing.toml` and the GSD `runtime` in `.planning/config.json` in
  step (explicit `gsd_runtime` per agent), checks the caller's access to the core before the change
  and restores both files when the launch fails; a failed dispatch stays readable in `status`.
- Codex access to herdr-core: `hc` failing with `Operation not permitted` names the cause (the agent's
  sandbox has the network off, which blocks local sockets) and the fix (OPERATIONS 3.3);
  `doctor.sh` checks `codex sandbox -- hc ls` and fails when the core is unreachable.
- Workers get `HOME` with the passed variables.
- `orch-workers`: completion is decided by `orch collect` and the report sentinel, never by one
  status or a phrase; Codex ends a turn with `done`, others with `idle`.

## 0.2.9 - 2026-11-09

- Documentation: a quick start for a person and for the owner agent in both READMEs (what to install,
  first command, where worker tabs appear, how to wait and collect); the general launch scheme
  through `hc` is referenced in herdr-agent-kit (`concepts/herdr-launch.md`), not repeated.
- Documentation: the old Herdr multiplexer (`herdr agent|pane|tab|workspace`) is marked removed;
  OPERATIONS and orch-workers describe `foreground.cwd` versus `cwd`, the tab name and `where`
  caption, the manual start check (`state`, `status.state`, `herdr.space`, `first_message.sent`) and
  waiting only through `hc wait --children any`; SOURCES lists these facts.

## 0.2.8 - 2026-11-04

- Mission Control hides its per-window limits while herdr-agent-kit's `agent-limits` mod is shown
  in the layout (no duplicate); the per-task quota cost stays.
- Claude quota also merges the per-session taps of herdr-agent-kit's global statusLine wrapper
  (`~/.cache/herdr-agent-kit/limits/claude/`, `HERDR_AGENT_KIT_CACHE`), so sessions outside GSD
  projects count too. Tests isolate that folder.

## 0.2.7 - 2026-11-04

- `herdr-app-install.sh` keeps sidebar blocks of `gsd-mission-control` that other installers changed
  or added (herdr-agent-kit's `space-groups` and `agent-limits`) when it regenerates the layout from
  `main`; before, a reinstall dropped them.

## 0.2.6 - 2026-11-04

- Workers and a launched owner are always shown in Herdr App. `[workers] space = "caller"` (default)
  keeps the owner's space and falls back to the project's space when the owner terminal is not in
  the App, where workers used to stay hidden; `"project"` uses the space whose tabs work inside the
  repository (matched by the live folder of its terminals, as Mission Control does) and creates one
  when none exists. `orch.py owner set --launch --space caller|project`.

## 0.2.5 - 2026-11-04

- The tool hub is renamed herdr-agent-kit: `HERDR_AGENT_KIT` names its folder (the old
  `HERDR_TOOL_AGENTS` is still read and passed to workers); the owner skill describes linked service
  repositories and the per-module files under `.agent-tools/`.

## 0.2.4 - 2026-11-04

- `orch tools-link <module>...` links modules of the herdr-tool-agents MCP registry to the project:
  git-ignored `.agent-tools/TOOLS.md` plus a pointer line in `AGENTS.md`; the owner skill describes
  picking modules, calling them and that the hub keeps `TOOLS.md` current.
- `AGENTS.md` and `.claude/CLAUDE.md` start with mandatory publication safety rules.

## 0.2.3 - 2026-11-03

- `doctor.sh` checks that the Codex sandbox can run a command (`codex sandbox -- /bin/true`) when the
  registry has a Codex agent; OPERATIONS, section 3.1 explains `bwrap: execvp .../codex` and its fix.
- README links the machine-wide optimization stack repository.

## 0.2.2 - 2026-11-02

- The hub exits on its own when the project folder is gone or no live terminal works inside the project
  for `watch.idle_exit_minutes` (60 by default).

- Mission Control offers a hub restart button.
- Advice commands copy to the clipboard on click.
- Documentation is in English; Russian copies live next to it as `*.ru.md`.
- Mission Control no longer lists phases below 10 twice (GSD pads phase dirs, ROADMAP does not).
- The template update hint is a command that runs as copied (temporary clone of the release tag).
- Owner handoff advice shows a conditional warning when the last low quota reading is stale but its window has not reset.
- Offline lifecycle tests no longer depend on Claude or Codex CLI being installed on the runner.

## 0.2.1 - 2026-11-02

- Mission Control wraps long advice and displays the full command in a compact panel.
- Script execute modes are recorded in Git and checked by the offline suite.
- Template update advice refreshes at hub startup, phase changes and explicit `orch.py advice` calls.

## 0.2.0 - 2026-11-02

Known limitations: the hub, its herdr-core document and the `orch.project` label derive from the
project folder name, so two checkouts with the same folder name on one machine share them (review C17).
Kimi Code and ZCode are not smoke-tested; OpenCode is verified for `research` only.

- Owner advice (`orch.py advice`, Mission Control): context size with compact/clear hints, owner switch
  suggestion when the owner vendor runs low, template update check (`.orchestration/template.toml`).
- `orch.py owner set <agent> [--launch]`: owner handoff on top of GSD pause-work/resume-work.
- OpenCode adapter (candidate): research smoke test passed; herdr-core status plugin in `.orchestration/adapters/opencode`.

- Account-wide admission ledger with locked dispatch, per-window quota projections and cost samples,
  owner reserve, vendor denial handling, and unknown post-reset windows.
- Collect stops workers before committing; merge preflights conflicts and protects `.planning/`.
  Duplicate task ids require `--replace`; `dispatch --of` routes reviews away from the author account.
- Quota-aware admission: the reserve is checked against the projection after the task
  (measured per-task spend, spend still ahead of running tasks on the same account).
  `collect` records `quota_burn`; Mission Control shows the per-task cost under Limits.
- Task contract gains "Quota discipline": one long call instead of polling `ps`/`tail`.

- Execution substrate moved from the legacy Herdr TUI to herdr-core (`hc`); Herdr App is the optional UI.
- Agent registry (`.orchestration/agents.toml`) and routing policy (`routing.toml`) replace hard-coded Claude/Codex peers.
- Deterministic scheduler with recorded reasons: capability, live quota, reserves, review independence,
  stability gate, per-agent parallelism, manual override; strategies `ordered`, `cheapest`, `use-or-lose`.
- Live quotas: Codex app-server RPC (`account/rateLimits/read`), Claude statusline `rate_limits` tap;
  unknown or stale quota fails closed for heavy work.
- Disposable workers per task (`orch.py dispatch/wait/collect`), worktrees inside the repository,
  owner-side commit, guard against removing a worktree with a live terminal.
- GSD Mission Control: Herdr App mod and layout, reactive through hub terminal labels; terminal dashboard `orch.py watch`.
- GSD 1.19.0: overlay validated by GSD's own key validator, `cross_ai_command` bridge, native reviewer lanes for the strict profile.
- Tool-agent hub integration (`orch.py tools`, `orch.py tool-ask`).
- Removed v0.1 peer scripts, `owner.env`, `config.env`, `codex-limits.py`, skill `herdr-peer`.

## 0.1.0 - 2026-10-16

Initial public template.

- Updated compatibility baseline to GSD Core 1.17.0, Herdr 0.9.3, Claude Code 2.1.301 and Codex 0.163.0.
- Raised GSD runtime requirement to Node.js 24 / npm 10.
- Decoupled orchestration ownership from GSD runtime/model settings.
- Added public README, upstream links, talk/channel references and MIT license.
- Removed per-process Codex reasoning-effort CLI overrides.
- Disabled recursive Codex native subagents for default peer roles.
- Extended quota estimator to primary + secondary visible windows.
- Clarified the Codex-first quota strategy in README: consume Codex capacity first, fall back to Claude for new heavy tasks near the reserve threshold.
- Added `doctor.sh`, explicit version compatibility checks, fail-closed overlay conflict handling and credential-free GitHub Actions regression tests, including a pinned GSD installer smoke-test.
- Revalidated worktree root-before-remove lifecycle and overlay installation; fixed machine-readable worktree path output.

## Unreleased - automatic owner startup

- Start the status hub from additive Codex/Claude SessionStart hooks and guide owners to restore project state without a special prompt. Keep nested workers out of owner startup.
- Set project-local daemon_auto_start=false so ordinary Codex launches preserve their terminal environment without a CLI argument.
