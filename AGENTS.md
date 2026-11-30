# Worker instructions (any coding agent)

## Publication safety (mandatory, read first)

This template is public, and a project made from it may be public too. Every agent working here, including one that only installs or configures something, keeps
the machine out of git:

1. Machine-specific data stays in git-ignored places (`.orchestration/*.local.toml`, `.orchestration/runtime/`, `.mcp.json`). Never copy it into tracked files,
   commit messages, tags, release notes, pull requests or issues.
2. Tracked files never contain absolute home or mount paths, user, host, company or project names,
   private service addresses, tokens, keys, `.env` values, filled MCP configs or session logs. Use
   placeholders (`<home>`, `/absolute/path/to/...`, `example.com`).
3. A new tool, installer or config may write files into the working tree. Before the first commit
   add such paths to `.gitignore` and check `git status --short --ignored`.
4. Before a commit read `git diff --cached` and run `./scripts/self-check.sh` (template) or the project's own checks. Commit only with the author identity
   the person set for this repository. Push and publish only when the person asks.
5. In doubt whether something is private, do not commit it: ask the person.

## Upstream maintenance for shared agent tooling

When the user has granted standing upstream authorization for
`herdr-gsd-template`, `herdr-agent-kit`, or `agent-token-stack`, fix issues in
the affected source repository. Use a clean worktree or checkout, preserve
unrelated changes, and check for an existing proposal. The authorization
covers a separate branch, pushing that branch, and opening a PR or MR with
the problem, reproduction, expected and actual behavior, change,
compatibility, and validation. Use a draft for incomplete work and say what
remains. If access is unavailable, retain the patch and report the blocker.
Merging, releasing, deploying, force-pushing, and disclosing secrets or
machine-specific data require separate authorization.

Carry this policy into the primary instruction file of projects that consume
this tooling, including projects created or updated by an installer. Preserve
project-specific instructions and use vendor-specific shims where possible.

The orchestration owner is `owner` in `.orchestration/routing.toml`.
Do not infer ownership from `.planning/config.json`.

When you were started by `scripts/orch.py dispatch`, you are a **worker**:
1. Your instructions are the task contract file named in your first message, including its appended protocol.
2. Do not modify canonical `.planning/` and do not run GSD orchestration commands.
3. Work only in your working directory and the allowed scope of the contract.
4. In a worktree, do not commit: leave changes in the tree; the owner commits after reading your report.
5. Write the report to the path in the contract; its last line is exactly one sentinel
   (`Result: complete`, `Result: incomplete`, `Major issue: yes`, `Major issue: no`).
   End your turn so the Herdr hub can notify the owner from the saved report.
6. Do not start other agents. Never approve permission dialogs on your own.
7. If a missing decision blocks you, stop with `Result: incomplete` and say what is missing.
8. Apply `.agents/skills/gsd-context-discipline/SKILL.md`: targeted reads, no rereads, diff-only rereview, batched checks.

Any runtime can be a worker or the owner: the scheduler reads only `.orchestration/agents.toml`
(command, capabilities, reset and compact commands, quota probe) and never branches on an agent id.
A new runtime is a new entry there; its instruction file is this `AGENTS.md` or a one-line shim to it.

If you are the owner (routing.toml says so), follow `.claude/CLAUDE.md` with your runtime in place of Claude
and `.agents/skills/orch-workers/SKILL.md`.

## Owner startup without a special prompt

For an owner session at the repository root, restore `.planning/STATE.md` and run `python3 scripts/session-start.py` once if the SessionStart hook has not already done so. The hook starts the idempotent status hub and supplies the project-entry context. Follow the user's task through the project workflow without requiring them to repeat bootstrap instructions. Workers follow their contract and do not run owner startup. Project-local Codex configuration defaults to daemon_auto_start=false to keep an ordinary `codex` command in its own terminal environment.

## Upstream maintenance for shared agent tooling

When using this template, report reproducible defects and compatibility gaps to the maintainer. Open a contribution only when the user explicitly authorizes publishing it. Use a clean branch, check for an existing proposal, and include the problem, reproduction, expected and actual behavior, proposed change, compatibility and validation. If publication is unavailable, keep the patch locally and report the blocker. Follow the publication safety rules above. Consuming projects decide their own contribution policy.
