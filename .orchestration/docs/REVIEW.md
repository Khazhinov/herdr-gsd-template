# Review and verification

English | [Русский](REVIEW.ru.md)

## 1. Profiles

| Profile | CONTEXT and PLAN review | Code review | Verification |
|---|---|---|---|
| lean (default) | review worker `orch.py dispatch --role review` | review worker on the branch diff | GSD verifier |
| strict | the same + `/gsd-plan-review-convergence` | worker + `/gsd-review` with `review.default_reviewers` | GSD verifier + human |

## 2. Why the built-in GSD lanes are not the main path

GSD Core supports reviewer lanes (`codex`, `claude`, `kimi-code`, `opencode` and others) and
`review.reviewer_instances`. A lane calls a CLI once and knows nothing about quotas and reserves. The scheduler
picks a reviewer with quotas and independence in mind and records the reason. So the GSD lanes are kept
for the strict profile as a confirmation, not as the main path.

## 3. Independence

Pass the original task ID when reviewing a worker result.

```sh
python3 scripts/orch.py dispatch review.md --role review --id check-1 --of build-1
```

Here `review.md` holds the review contract and `build-1` identifies the author's task.
Without `--of`, the owner is the author. With `independent = true` the scheduler prefers
another account. Fallback or a manual selection can yield `independent: false`. Record
that outcome as an unmet independence condition.

For mandatory independence set `strict_independence = true` under `[roles.review]`.
This excludes every agent variant sharing the author's quota account, even with an override.
If no peer qualifies, the panel shows `none` and dispatch stops. Wait for quota or add an
eligible reviewer. This switch is separate from GSD's strict profile. Omitting it preserves
the previous behavior.

### Cross-review preset

For an Antigravity-owned project, merge these sections into the local overrides.
Choose an available Gemini model. Keep model and effort settings local.
Antigravity plans and reviews Codex work. Opus handles research when its separate quota permits.
Codex executes, debugs, reviews Antigravity work and covers research when Opus is unavailable. Remove the added overrides to restore the defaults.

`.orchestration/agents.local.toml`

```toml
[agents.antigravity]
capabilities = ["owner", "plan", "review"]
```

`.orchestration/routing.local.toml`

```toml
[roles.plan]
chain = ["antigravity"]

[roles.execute]
chain = ["codex"]

[roles.research]
chain = ["antigravity-opus", "codex"]

[roles.debug]
chain = ["codex"]

[roles.review]
chain = ["codex", "antigravity"]
independent = true
strict_independence = true
```

Run `python3 scripts/session-start.py` from the project root after editing. In strict mode
Mission Control shows author-to-reviewer routes from `reviews_by_author`. The regular
`routing.review` field and `python3 scripts/orch.py route review` still describe reviews of
the owner's work. Actual dispatch depends on current availability and quota.

## 4. Cycle

One independent review, one owner fix, a repeat review only of the changed areas.
Before the repeat review the worker gets the previous findings and the fix diff, not the whole context.
