#!/usr/bin/env python3
"""Offline tests: routing matrix, quota normalization, config validation,
worker lifecycle on a fake herdr-core, GSD cross-AI bridge."""
import io
import json
import os
import shutil
import subprocess
import sys
import tempfile
import threading
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest import mock

SRC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SRC / "scripts"))
# Claude taps of herdr-agent-kit on this machine must not reach the tests.
os.environ["HERDR_AGENT_KIT_CACHE"] = tempfile.mkdtemp()
from orchlib import config, hc, quota, route, state, tasks  # noqa: E402

NOW = 1_800_000_000.0


def q(agent, remaining, stale=False, resets_in_h=48):
    return {"agent": agent, "available": True, "confidence": "official-rpc", "stale": stale,
            "observed_at": NOW, "effective_remaining_percent": remaining,
            "windows": [{"name": "7d", "remaining_percent": remaining, "used_percent": 100 - remaining,
                         "resets_at": NOW + resets_in_h * 3600, "window_minutes": 10080}]}


def cfg():
    return config.load(SRC)


class Routing(unittest.TestCase):
    """Test matrix B of the v0.2 migration pack."""

    def decide(self, role, quotas, **kw):
        kw.setdefault("installed", {"claude": True, "codex": True, "kimi": True, "zcode": True})
        return route.decide(cfg(), role, quotas, now=NOW, **kw)

    def test_default_roles(self):
        c = cfg()
        self.assertEqual(c["routing"]["owner"], "antigravity")
        self.assertEqual(c["agents"]["antigravity"]["capabilities"], ["owner"])
        for role in ("execute", "review", "research", "plan", "debug"):
            d = self.decide(role, {"codex": q("codex", 75), "claude": q("claude", 95)})
            self.assertEqual(d["selected"], "codex", role)

    def test_strict_review_rejects_author_account_even_with_override(self):
        c = cfg()
        c["agents"]["alternate"] = dict(c["agents"]["codex"])
        review = c["routing"]["roles"]["review"]
        review.update(chain=["alternate", "codex", "claude"], strict_independence=True)
        args = dict(exclude_account="codex", override="alternate")
        decision = route.decide(c, "review", {}, **args)
        self.assertEqual(decision["selected"], "claude")
        self.assertTrue(decision["independent"])
        alone = {"alternate": True, "codex": True}
        self.assertIsNone(route.decide(c, "review", {}, installed=alone, **args)["selected"])
        review["strict_independence"] = False
        self.assertFalse(route.decide(c, "review", {}, installed=alone, **args)["independent"])
        review["strict_independence"] = "false"
        with self.assertRaises(config.ConfigError):
            config.validate(c)

    def test_codex_first(self):
        d = self.decide("execute", {"codex": q("codex", 70), "claude": q("claude", 90)})
        self.assertEqual(d["selected"], "codex")
        self.assertIn("quota 70% (7d) - 15% this task = 55% > heavy reserve 30%", d["reason"])

    def test_reserve_must_survive_the_task(self):
        # Field case: 36% left, a heavy plan costs ~35%.
        qs = {"codex": q("codex", 36), "claude": q("claude", 80)}
        d = self.decide("execute", qs, costs={"codex/heavy": 35})
        self.assertEqual(d["selected"], "claude")
        self.assertIn("quota 36% (7d) - 35% this task = 1% <= heavy reserve 30%", d["reason"])
        # Field case: a second parallel heavy task sees the first one's spend.
        d = self.decide("execute", {"codex": q("codex", 77), "claude": q("claude", 80)},
                        costs={"codex/heavy": 35}, pending={"codex": 35})
        self.assertEqual(d["selected"], "claude")
        self.assertIn("- 35% running", d["reason"])

    def test_cost_is_capped_so_a_full_window_admits_one_task(self):
        d = self.decide("execute", {"codex": q("codex", 100), "claude": q("claude", 80)}, costs={"codex/heavy": 90})
        self.assertEqual(d["selected"], "codex")

    def test_codex_reserve_falls_back_to_claude(self):
        d = self.decide("execute", {"codex": q("codex", 25), "claude": q("claude", 80)})
        self.assertEqual(d["selected"], "claude")
        self.assertIn("codex (quota 25% (7d) - 15% this task = 10% <= heavy reserve 30%)", d["reason"])

    def test_codex_below_heavy_reserve_still_reviews(self):
        d = self.decide("review", {"codex": q("codex", 25), "claude": q("claude", 80)})
        self.assertEqual(d["selected"], "codex")

    def test_review_independence(self):
        d = self.decide("review", {"codex": q("codex", 60), "claude": q("claude", 90)})
        self.assertEqual(d["selected"], "codex")
        self.assertTrue(d["independent"])

    def test_review_falls_back_to_owner_marked_not_independent(self):
        c = cfg()
        c["routing"]["owner"] = "claude"
        d = route.decide(c, "review", {"codex": q("codex", 5), "claude": q("claude", 90)}, now=NOW)
        self.assertEqual(d["selected"], "claude")
        self.assertFalse(d["independent"])
        self.assertIn("NOT independent", d["reason"])

    def test_unknown_quota_fails_closed_for_heavy(self):
        d = self.decide("execute", {"codex": quota.unknown("codex", "x"), "claude": quota.unknown("claude", "x")})
        self.assertIsNone(d["selected"])
        self.assertIn("fails closed", d["reason"])

    def test_stale_quota_is_unknown(self):
        d = self.decide("execute", {"codex": q("codex", 90, stale=True), "claude": q("claude", 80)})
        self.assertEqual(d["selected"], "claude")
        self.assertIn("quota stale", d["reason"])

    def test_unknown_quota_allows_light(self):
        d = self.decide("review", {"codex": quota.unknown("codex", "x"), "claude": q("claude", 90)})
        self.assertEqual(d["selected"], "codex")

    def test_candidate_agents_not_auto_routed(self):
        d = self.decide("research", {"codex": q("codex", 0), "claude": q("claude", 60)})
        self.assertEqual(d["selected"], "claude")
        self.assertIn("kimi (stability candidate", d["reason"])

    def test_busy_primary_is_visible(self):
        d = self.decide("execute", {"codex": q("codex", 90), "claude": q("claude", 90)}, running={"codex": 2})
        route = state.summary(d)
        self.assertEqual((route["primary"], route["busy"], route["selected"]), ("codex", "busy 2/2", "claude"))

    def test_busy_agent_skipped(self):
        d = self.decide("execute", {"codex": q("codex", 70), "claude": q("claude", 90)}, running={"codex": 2})
        self.assertEqual(d["selected"], "claude")
        self.assertIn("busy 2/2", d["reason"])

    def test_not_installed_skipped(self):
        d = self.decide("execute", {"codex": q("codex", 70), "claude": q("claude", 90)},
                        installed={"codex": False, "claude": True})
        self.assertEqual(d["selected"], "claude")

    def test_override_and_ineligible_override(self):
        qs = {"codex": q("codex", 70), "claude": q("claude", 90)}
        self.assertEqual(self.decide("execute", qs, override="claude")["selected"], "claude")
        d = self.decide("execute", {"codex": q("codex", 70), "claude": q("claude", 10)}, override="claude")
        self.assertEqual(d["selected"], "codex")
        self.assertIn("override claude ignored", d["reason"])

    def test_use_or_lose_prefers_expiring_capacity(self):
        c = cfg()
        c["routing"]["roles"]["execute"]["strategy"] = "use-or-lose"
        qs = {"codex": q("codex", 40, resets_in_h=90), "claude": q("claude", 50, resets_in_h=10)}
        d = route.decide(c, "execute", qs, installed={"codex": True, "claude": True}, now=NOW)
        self.assertEqual(d["selected"], "claude")

    def test_deterministic(self):
        qs = {"codex": q("codex", 55), "claude": q("claude", 66)}
        a, b = self.decide("execute", qs), self.decide("execute", qs)
        self.assertEqual(a, b)

    def test_each_window_and_account_cap(self):
        c = cfg()
        c["routing"]["accounts"] = {"codex": {"max_parallel": 1}}
        x = q("codex", 90)
        x["windows"].append({"name": "5h", "remaining_percent": 31, "resets_at": NOW + 3600})
        d = route.decide(c, "execute", {"codex": x, "claude": q("claude", 80)},
                         costs={"codex/heavy/5h": 5, "codex/heavy/7d": 2}, now=NOW)
        self.assertEqual(d["selected"], "claude")
        self.assertIn("(5h)", d["reason"])
        d = route.decide(c, "execute", {"codex": q("codex", 90), "claude": q("claude", 80)},
                         running={"account:codex": 1}, now=NOW)
        self.assertIn("account busy 1/1", d["reason"])

    def test_owner_reserve_and_author_account(self):
        c = cfg()
        c["routing"]["owner"] = "claude"
        d = route.decide(c, "execute", {"codex": q("codex", 10), "claude": q("claude", 38)}, now=NOW)
        self.assertIsNone(d["selected"])
        self.assertEqual(d["owner_quota"], {"7d": 38})
        d = route.decide(c, "review", {"codex": q("codex", 90), "claude": q("claude", 90)},
                         exclude_account="codex", now=NOW)
        self.assertEqual(d["selected"], "claude")
        self.assertTrue(d["independent"])
        d = route.decide(c, "review", {"codex": q("codex", 90), "claude": q("claude", 90)},
                         exclude_account="codex", override="codex", now=NOW)
        self.assertFalse(d["independent"])

    def test_stale_low_light_is_denied(self):
        d = self.decide("review", {"codex": q("codex", 5, stale=True), "claude": q("claude", 90)})
        self.assertEqual(d["selected"], "claude")

    def test_no_agent_ids_in_scheduler(self):
        text = (SRC / "scripts/orchlib/route.py").read_text()
        for aid in ("codex", "claude", "kimi", "zcode"):
            self.assertNotIn(f'"{aid}"', text)


class Quotas(unittest.TestCase):
    RPC = {"ordinaryUsageAllowed": True,
           "rateLimits": {"primary": {"usedPercent": 27, "windowDurationMins": 300, "resetsAt": NOW + 3600},
                          "secondary": {"usedPercent": 59, "windowDurationMins": 10080, "resetsAt": NOW + 86400},
                          "planType": "plus"},
           "rateLimitResetCredits": {"credits": [{"status": "available"}, {"status": "used"}]}}

    def test_codex_rpc(self):
        r = quota.probe_codex(NOW, 1800, rpc=lambda: self.RPC)
        self.assertEqual(r["confidence"], "official-rpc")
        self.assertEqual([w["name"] for w in r["windows"]], ["5h", "7d"])
        self.assertEqual(r["effective_remaining_percent"], 41.0)
        self.assertEqual(r["extra"]["reset_credits_available"], 1)

    def test_codex_rollout_fallback_and_reset_window(self):
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "2026/10/31/rollout-x.jsonl"
            f.parent.mkdir(parents=True)
            f.write_text(json.dumps({"timestamp": "2026-10-31T10:00:00Z", "payload": {"rate_limits": {
                "primary": {"used_percent": 80, "window_minutes": 300, "resets_at": NOW - 10},
                "secondary": {"used_percent": 30, "window_minutes": 10080, "resets_at": NOW + 999}}}}) + "\n")

            def broken():
                raise OSError("no codex")
            r = quota.probe_codex(NOW, 0, rpc=broken, sessions_root=td)
            self.assertEqual(r["confidence"], "parsed-local-telemetry")
            self.assertIsNone(r["windows"][0]["remaining_percent"])
            self.assertIsNone(r["effective_remaining_percent"])
            self.assertIn("rpc_error", r["extra"])

    def test_codex_nothing(self):
        def broken():
            raise OSError("no codex")
        with tempfile.TemporaryDirectory() as td:
            r = quota.probe_codex(NOW, 0, rpc=broken, sessions_root=td)
        self.assertFalse(r["available"])
        self.assertEqual(r["confidence"], "unknown")

    def test_claude_snapshot_and_stale(self):
        with tempfile.TemporaryDirectory() as td:
            snap = Path(td) / "s.json"
            snap.write_text(json.dumps({"observed_at": NOW - 60, "rate_limits": {
                "five_hour": {"used_percentage": 15, "resets_at": NOW + 3600},
                "seven_day": {"used_percentage": 41, "resets_at": NOW + 86400}}}))
            r = quota.probe_claude(NOW, 1800, snapshot=snap)
            self.assertEqual(r["effective_remaining_percent"], 59.0)
            self.assertFalse(r["stale"])
            self.assertTrue(quota.probe_claude(NOW + 3600, 1800, snapshot=snap)["stale"])
            snap.write_text(json.dumps({"observed_at": NOW, "rate_limits": None}))
            self.assertFalse(quota.probe_claude(NOW, 1800, snapshot=snap)["available"])

    def test_antigravity_pools_share_snapshot_and_fail_separately(self):
        c = cfg()
        opus = "antigravity-opus"
        c["agents"] = {k: c["agents"][k] for k in ("antigravity", opus)}
        reset = "2099-01-01T00:00:00Z"
        groups = [
            {"name": "Gemini Models", "buckets": [
                {"window": "5h", "remaining_fraction": .4, "reset_time": reset},
                {"window": "weekly", "remaining_fraction": .5, "reset_time": reset}]},
            {"name": "Claude and GPT models", "buckets": [
                {"window": "5h", "remaining_fraction": 1},
                {"window": "weekly", "remaining_fraction": .97, "reset_time": reset}]},
        ]
        with tempfile.TemporaryDirectory() as tmp, mock.patch.object(quota, "CACHE_DIR", Path(tmp)), \
                mock.patch.object(quota, "QUOTA_CACHE", Path(tmp) / "q.json"), \
                mock.patch.object(quota.subprocess, "run") as run:
            def read():
                run.return_value.stdout = json.dumps({"command": {"data": {"groups": groups}}})
                run.reset_mock()
                result = quota.all_quotas(c, refresh=True)
                run.assert_called_once()
                return result

            both = read()
            self.assertEqual(both["antigravity"]["effective_remaining_percent"], 40)
            self.assertEqual(both[opus]["effective_remaining_percent"], 97)
            self.assertIsNone(both[opus]["windows"][0]["resets_at"])
            self.assertEqual(set(state.providers(c, both, NOW)), {"antigravity", "antigravity-3p"})
            groups[1]["buckets"][0]["remaining_fraction"] = .8
            partial = read()
            self.assertTrue(partial["antigravity"]["available"])
            self.assertFalse(partial[opus]["available"])
            run.side_effect = FileNotFoundError()
            self.assertFalse(any(v["available"] for v in read().values()))

    def test_opus_research_fallback_requires_its_own_quota(self):
        c = cfg()
        opus = "antigravity-opus"
        quotas = {"codex": q("codex", 80), opus: q(opus, 90)}

        def choose():
            return route.decide(c, "research", quotas, installed={a: True for a in quotas}, now=NOW)["selected"]

        self.assertEqual(choose(), "codex")
        quotas["codex"] = q("codex", 0)
        self.assertEqual(choose(), opus)
        for reading in (quota.unknown(opus, "missing"), q(opus, 0), q(opus, 90, stale=True)):
            quotas[opus] = reading
            self.assertIsNone(choose())

    def test_badge_overrides(self):
        labels = dict(runtime_label="agy", model_label="neon 4", strength="max")
        self.assertEqual(state._agent_meta("a", labels)["display"], "agy(neon 4 ●)")
        self.assertEqual(state._agent_meta("a", dict(labels, display="custom"))["display"], "custom")
        c = cfg()
        c["agents"]["codex"]["model_label"] = []
        with self.assertRaises(config.ConfigError):
            config.validate(c)

    def test_variants_share_one_reading_and_gate_on_chosen_windows(self):
        c = cfg()
        c["agents"]["codex-exec"] = dict(c["agents"]["codex"], quota_windows=["5h"])
        calls = []
        orig = quota.probe_codex
        quota.probe_codex = lambda now, s: calls.append(1) or quota.finish(quota.codex_from_rpc(self.RPC, now), s, now)
        try:
            shared = {}
            a = quota.probe(c, "codex", NOW, shared)
            b = quota.probe(c, "codex-exec", NOW, shared)
        finally:
            quota.probe_codex = orig
        self.assertEqual(len(calls), 1)
        self.assertEqual(a["effective_remaining_percent"], 41.0)
        self.assertEqual(b["effective_remaining_percent"], 73.0)  # weekly window does not gate
        self.assertEqual(b["agent"], "codex-exec")

    def test_headroom(self):
        self.assertEqual(quota.headroom(q("x", 50, resets_in_h=10), NOW), 5.0)
        self.assertIsNone(quota.headroom(quota.unknown("x", "r"), NOW))

    def test_vendor_denial_and_static_reset(self):
        denied = dict(self.RPC, ordinaryUsageAllowed=False)
        r = quota.probe_codex(NOW, 1800, rpc=lambda: denied)
        self.assertEqual([w["remaining_percent"] for w in r["windows"]], [0.0, 0.0])
        denied = dict(self.RPC, rateLimits=dict(self.RPC["rateLimits"], rateLimitReachedType="primary"))
        self.assertEqual(quota.probe_codex(NOW, 1800, rpc=lambda: denied)["effective_remaining_percent"], 0)
        self.assertIsNone(quota.probe_static("x", {"remaining_percent": 50, "resets_at": NOW-1}, NOW)["effective_remaining_percent"])
        self.assertEqual(quota.probe_static("x", {"remaining_percent": 50, "resets_at": NOW-1,
                                                   "period_minutes": 60}, NOW)["effective_remaining_percent"], 50)

    def test_raw_cache_is_shared_but_gating_is_project_local(self):
        with tempfile.TemporaryDirectory() as td:
            old_dir, old_cache = quota.CACHE_DIR, quota.QUOTA_CACHE
            quota.CACHE_DIR = Path(td)
            quota.QUOTA_CACHE = Path(td) / "quotas.json"
            c = cfg()
            c["agents"] = {"codex": c["agents"]["codex"]}
            try:
                with mock.patch.object(quota, "probe_codex", return_value=quota.finish(quota.codex_from_rpc(self.RPC, NOW), 0, NOW)) as probe:
                    a = quota.all_quotas(c, max_age=9999999999)
                    c["agents"]["codex"]["quota_windows"] = ["5h"]
                    b = quota.all_quotas(c, max_age=9999999999)
                self.assertEqual(probe.call_count, 1)
                self.assertEqual(a["codex"]["effective_remaining_percent"], 41)
                self.assertEqual(b["codex"]["effective_remaining_percent"], 73)
            finally:
                quota.CACHE_DIR, quota.QUOTA_CACHE = old_dir, old_cache

    def test_rpc_multiple_lines_in_one_read(self):
        with tempfile.TemporaryDirectory() as td:
            script = Path(td) / "rpc.py"
            script.write_text('import json, sys\nsys.stdout.write(json.dumps({"id":1,"result":{}})+"\\n"+json.dumps({"id":2,"result":{"ok":1}})+"\\n")\nsys.stdout.flush()\nsys.stdin.read()\n')
            self.assertEqual(quota.codex_rpc(timeout=2, argv=[sys.executable, str(script)]), {"ok": 1})

    def test_rpc_constructor_closes_failed_process(self):
        with mock.patch.object(hc.subprocess, "Popen") as popen, mock.patch.object(hc.RPC, "call", side_effect=hc.HCError("hello")):
            with self.assertRaises(hc.HCError):
                hc.RPC()
            popen.return_value.kill.assert_called_once()


class Config(unittest.TestCase):
    def test_unknown_agent_in_chain(self):
        c = cfg()
        c["routing"]["roles"]["execute"]["chain"].append("ghost")
        with self.assertRaisesRegex(config.ConfigError, "unknown agent 'ghost'"):
            config.validate(c)

    def test_unknown_probe(self):
        c = cfg()
        c["agents"]["codex"]["quota"] = "magic"
        with self.assertRaisesRegex(config.ConfigError, "unknown probe"):
            config.validate(c)

    def test_owner_needs_capability(self):
        c = cfg()
        c["routing"]["owner"] = "kimi"
        with self.assertRaisesRegex(config.ConfigError, "owner"):
            config.validate(c)

    def test_public_defaults_are_safe(self):
        text = (SRC / ".orchestration/agents.toml").read_text()
        for bad in ("danger-full-access", "--ask-for-approval", "never", "--dangerously-skip-permissions",
                    "bypassPermissions"):
            cmds = [ln for ln in text.splitlines() if ln.startswith(("command", "worktree_args"))]
            self.assertFalse(any(bad in ln for ln in cmds), bad)

    def test_codex_runs_without_daemon(self):
        self.assertIn("--no-daemon", cfg()["agents"]["codex"]["command"])

    def test_account_cap_and_static_period_validate(self):
        c = cfg()
        c["routing"]["accounts"] = {"codex": {"max_parallel": 0}}
        with self.assertRaisesRegex(config.ConfigError, "max_parallel"):
            config.validate(c)
        c["routing"]["accounts"]["codex"]["max_parallel"] = 1
        c["agents"]["codex"]["quota_static"] = {"period_minutes": 0}
        with self.assertRaisesRegex(config.ConfigError, "period_minutes"):
            config.validate(c)


class Lifecycle(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.mkdtemp()
        self.repo = Path(self.td) / "proj"
        shutil.copytree(SRC, self.repo, ignore=shutil.ignore_patterns(".git", "runtime", "worktrees", "__pycache__", "docs"))
        (self.repo / ".orchestration/agents.local.toml").write_text(
            '[agents.antigravity-opus]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.antigravity]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.codex]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.claude]\nquota = "static"\nquota_static = {remaining_percent = 90}\n')
        g = ["git", "-C", str(self.repo)]
        subprocess.run(g + ["init", "-q", "-b", "main"], check=True)
        subprocess.run(g + ["config", "user.email", "t@example.invalid"], check=True)
        subprocess.run(g + ["config", "user.name", "T"], check=True)
        subprocess.run(g + ["add", "-A"], check=True)
        subprocess.run(g + ["commit", "-qm", "init"], check=True)
        self.env = {"ORCH_HC": f"{sys.executable} {SRC / 'tests/fake_hc.py'}",
                    "FAKE_HC_STATE": str(Path(self.td) / "hc.json"),
                    "ORCH_CACHE_DIR": str(Path(self.td) / "cache"),
                    "HC_TERMINAL_ID": "", "FAKE_HC_WORKER": "none"}
        self.old = {k: os.environ.get(k) for k in self.env}
        os.environ.update(self.env)
        quota.CACHE_DIR = Path(self.env["ORCH_CACHE_DIR"])
        quota.QUOTA_CACHE = quota.CACHE_DIR / "quotas.json"
        installed = mock.patch.object(tasks, "installed", side_effect=lambda cfg: {
            aid: aid in ("codex", "claude") for aid in cfg["agents"]
        })
        installed.start()
        self.addCleanup(installed.stop)
        import orch
        self.orch = orch

    def test_send_worker_waits_for_ready_status(self):
        cfg_data = config.load(self.repo)
        cfg_data["agents"]["codex"]["prompt"] = "send"
        idle = {"state": "live", "status": {"state": "idle"}}
        blocked = {"state": "live", "status": {"state": "blocked", "msg": "folder trust"}}
        with mock.patch.object(hc, "get", return_value=blocked), mock.patch.object(hc, "send") as send:
            task = tasks.dispatch(cfg_data, self.task(), "review", "blocked-tui")
            send.assert_not_called()
        self.assertFalse(task["startup"]["ok"])
        self.assertEqual(task["startup"]["why"], "folder trust")
        self.assertIn("Read the task contract", task["startup"]["prompt"])
        with mock.patch.object(hc, "get", return_value=idle), mock.patch.object(hc, "send") as send:
            task = tasks.dispatch(cfg_data, self.task(), "review", "ready-tui")
            send.assert_called_once()
        self.assertTrue(task["startup"]["ok"])

    def tearDown(self):
        for k, v in self.old.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        shutil.rmtree(self.td, ignore_errors=True)

    def run_orch(self, *args):
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = self.orch.main(["--root", str(self.repo), *args])
        return rc, buf.getvalue()

    def task(self, name="t.md", text="# Task\nDo it.\n"):
        p = Path(self.td) / name
        p.write_text(text)
        return str(p)

    def calls(self):
        return json.loads(Path(self.env["FAKE_HC_STATE"]).read_text())["calls"]

    def test_gate_requires_matching_green_review(self):
        plan = self.repo / ".planning/phases/02-demo/02-01-PLAN.md"
        plan.parent.mkdir(parents=True)
        plan.write_text("approved")
        t = json.loads(self.run_orch("dispatch", self.task(), "--role", "review", "--id", "gate",
                                     "--gate-phase", "2", "--json")[1])
        resume = ("gate", "resume", "2", "--confirmed")
        with self.assertRaisesRegex(SystemExit, "green review"):
            self.run_orch(*resume)
        Path(t["report"]).parent.mkdir(parents=True, exist_ok=True)
        Path(t["report"]).write_text("Major issue: no\n")
        result = json.loads(self.run_orch("collect", "gate")[1])
        self.assertIn("/gsd-execute-phase 2", result["stop"])
        with self.assertRaisesRegex(SystemExit, "Gate 2 pending"):
            self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "early")
        plan.write_text("changed")
        with self.assertRaisesRegex(SystemExit, "plans changed"):
            self.run_orch(*resume)
        plan.write_text("approved")
        self.assertEqual(self.run_orch(*resume)[0], 0)
        self.assertFalse((self.repo / ".orchestration/runtime/gate.json").exists())

    def test_explicit_extra_roots(self):
        local = self.repo / ".orchestration/agents.local.toml"
        local.write_text(local.read_text().replace("[agents.codex]", '[agents.codex]\nextra_write_roots=["../peer",".."]'))
        peer = self.repo.parent / "peer"
        peer.mkdir()
        args = ("dispatch", self.task(), "--role", "execute", "--id", "extra", "--json", "--write-root")
        for name in ("../other", ".."):
            with self.assertRaisesRegex(SystemExit, "write root"):
                self.run_orch(*args, name)
        t = json.loads(self.run_orch(*args, "../peer")[1])
        self.assertIn(str(peer), Path(t["contract"]).read_text())
        self.assertIn(str(peer), next(c for c in self.calls() if c[0] == "run"))

    def test_tools_link_persists_hub_and_forwards_wait(self):
        kit = self.repo.parent / "kit"
        kit.mkdir()
        (kit / "tool_ask.py").touch()
        with mock.patch.dict(os.environ, HERDR_AGENT_KIT=str(kit)), mock.patch("subprocess.call", return_value=0) as call:
            self.run_orch("tools-link", "example")
            self.assertEqual(config.load(self.repo)["routing"]["tools"]["hub"], str(kit))
            self.run_orch("tool-ask", "example", "request", "--async")
            self.assertIn("--async", call.call_args.args[0])
            args = ["example", "incident", "--arg", "repo=example", "--arg", "report=a = b"]
            self.run_orch("tool-call", *args)
            self.assertEqual(call.call_args.args[0][2:], ["call", *args])
            flags = ["--profile", "review", "--write", "--timeout", "900", "--async", "--keep-open"]
            self.run_orch("tool-call", *args, *flags)
            self.assertEqual(call.call_args.args[0][2:], ["call", *args, *flags])
            self.run_orch("tool-wait", "example", "id", "--timeout", "600")
            self.assertEqual(call.call_args.args[0][-5:], ["wait", "example", "id", "--timeout", "600"])

    def test_execute_lifecycle(self):
        rc, out = self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "p1-exec", "--json")
        self.assertEqual(rc, 0, out)
        t = json.loads(out)
        self.assertEqual(t["agent"], "codex")
        wt = Path(t["cwd"])
        self.assertTrue(wt.exists())
        self.assertEqual(wt, self.repo / ".orchestration/worktrees/p1-exec")
        run = next(c for c in self.calls() if c[0] == "run")
        argv = run[run.index("--") + 1:]
        self.assertEqual(argv[0], "env")
        self.assertTrue(any(a.startswith("PATH=") for a in argv))
        self.assertIn("--no-daemon", argv)
        self.assertIn("--add-dir", argv)
        import tomllib
        trust = tomllib.loads(next(x for x in argv if x.startswith("projects=")))
        self.assertEqual(trust["projects"], {str(wt): {"trust_level": "trusted"}})
        self.assertIn("orch.task=p1-exec", run)
        contract = Path(t["contract"]).read_text()
        self.assertIn("Do not run git commit", contract)
        self.assertIn(t["report"], contract)

        # The worker's terminal is live inside the worktree: removal refused.
        with self.assertRaises(SystemExit) as e:
            self.run_orch("worktree", "remove", "p1-exec")
        self.assertIn("live terminals still inside", str(e.exception))

        # No report yet: still running, worker kept.
        rc, out = self.run_orch("collect", "p1-exec")
        self.assertEqual(json.loads(out)["state"], "running")

        (wt / "feature.txt").write_text("x\n")
        Path(t["report"]).parent.mkdir(parents=True, exist_ok=True)
        Path(t["report"]).write_text("# Report\n\nResult: complete\n")
        rc, out = self.run_orch("collect", "p1-exec")
        r = json.loads(out)
        self.assertEqual(r["state"], "complete", r)
        self.assertEqual(r["evidence"]["commits"], 1)
        self.assertTrue(Path(r["backup"]).exists())
        rc, _ = self.run_orch("worktree", "merge", "p1-exec")
        self.assertEqual(rc, 0)
        self.assertTrue((self.repo / "feature.txt").exists())
        self.assertTrue((self.repo / "docs/orch/p1-exec.md").exists())
        self.assertFalse(wt.exists())

    def test_quota_burn_is_measured_per_task(self):
        rc, out = self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "b1", "--json")
        t = json.loads(out)
        self.assertEqual(t["quota_start"], 80)
        (self.repo / ".orchestration/agents.local.toml").write_text(
            '[agents.antigravity-opus]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.antigravity]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.codex]\nquota = "static"\nquota_static = {remaining_percent = 62}\n'
            '[agents.claude]\nquota = "static"\nquota_static = {remaining_percent = 90}\n')
        Path(t["report"]).parent.mkdir(parents=True, exist_ok=True)
        Path(t["report"]).write_text("# Report\n\nResult: complete\n")
        self.run_orch("collect", "b1")
        from orchlib import tasks
        c = config.load(self.repo)
        done = tasks.load_task(c, "b1")
        self.assertEqual((done["quota_burn"], done["quota_shared"]), ({"budget": 18.0}, False))
        self.assertEqual(tasks.costs(c), {"codex/heavy/budget": 18.0})
        rc, out = self.run_orch("route", "execute", "--json")
        self.assertIn("quota 62% (budget) - 18% this task = 44% > heavy reserve 30%", json.loads(out)["reason"])

    def test_report_is_committed_with_branch(self):
        rc, out = self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "p2", "--json")
        t = json.loads(out)
        Path(t["report"]).parent.mkdir(parents=True, exist_ok=True)
        Path(t["report"]).write_text("Result: complete\n")
        r = json.loads(self.run_orch("collect", "p2")[1])
        # The report itself is committed, so check the claim needs real work too.
        self.assertEqual(r["evidence"]["commits"], 1)

    def test_review_runs_in_root_and_records_decision(self):
        rc, out = self.run_orch("dispatch", self.task(), "--role", "review", "--id", "r1", "--json")
        t = json.loads(out)
        self.assertEqual(Path(t["cwd"]), self.repo)
        self.assertIsNone(t["branch"])
        self.assertTrue(t["independent"])
        log = (self.repo / ".orchestration/runtime/decisions.jsonl").read_text().splitlines()
        self.assertEqual(json.loads(log[-1])["task"], "r1")

    def hc_state(self, seed=None):
        p = Path(self.td) / "hc.json"
        if seed is not None:
            p.write_text(json.dumps({"n": 0, "calls": [], "docs": {}, **seed}))
        return json.loads(p.read_text())

    def worker_space(self, tid):
        t = next(x for x in self.hc_state()["terms"].values() if x["name"] == f"w-{tid}")
        return t["labels"].get("herdr.space")

    def test_worker_shown_without_caller_space(self):
        # no owner terminal in the App: the worker gets the project's space, created here
        self.run_orch("dispatch", self.task(), "--role", "review", "--id", "v1")
        spaces = self.hc_state()["docs"]["herdr-app"]["value"]["spaces"]
        self.assertEqual(len(spaces), 1)
        self.assertEqual(spaces[0]["folder"], os.path.realpath(self.repo))
        self.assertEqual(self.worker_space("v1"), spaces[0]["id"])

    def test_strict_review_dispatch_and_dashboard(self):
        (self.repo / ".orchestration/routing.local.toml").write_text(
            '[roles.review]\nchain = ["codex", "claude"]\nstrict_independence = true\n')
        c = config.load(self.repo)
        tasks.override_set(c, "review", "codex")
        with mock.patch.object(tasks, "ledger", wraps=tasks.ledger) as read:
            snap = state.compose(c, with_planning=False, terminals=[])
            self.assertEqual(read.call_count, 1)
        self.assertEqual(snap["routing"]["review"]["selected"], "codex")
        reviews = snap["reviews_by_author"]
        self.assertEqual(reviews["antigravity"]["selected"], "codex")
        self.assertEqual(reviews["claude"]["selected"], "codex")
        self.assertEqual(reviews["codex"]["selected"], "claude")
        tasks.save_task(c, {"id": "author", "agent": "codex", "state": "complete"})
        args = ("dispatch", self.task(), "--role", "review", "--id", "peer", "--of", "author")
        with self.assertRaisesRegex(SystemExit, "not eligible"):
            self.run_orch(*args, "--agent", "codex")
        peer = json.loads(self.run_orch(*args, "--json")[1])
        self.assertEqual(peer["agent"], reviews["codex"]["selected"])
        self.assertTrue(peer["independent"])

    def test_worker_in_caller_space(self):
        self.hc_state({"terms": {"t0": {"address": "t0", "name": "me", "state": "live", "cwd": "/x",
                                        "labels": {"herdr.space": "spCALLER"}}}})
        os.environ["HC_TERMINAL_ID"] = "t0"
        self.run_orch("dispatch", self.task(), "--role", "review", "--id", "v2")
        self.assertEqual(self.worker_space("v2"), "spCALLER")

    def test_project_space_by_live_folder(self):
        routing = self.repo / ".orchestration/routing.toml"
        routing.write_text(routing.read_text().replace('space = "caller"', 'space = "project"'))
        # `folder` is where a space was created; the live folder of its tab decides
        self.hc_state({"terms": {"t0": {"address": "t0", "name": "me", "state": "live",
                                        "cwd": str(self.repo / "docs"), "labels": {"herdr.space": "spCALLER"}}},
                       "docs": {"herdr-app": {"version": 4, "value": {"spaces": [
                           {"id": "spSTALE", "folder": str(self.repo), "tabs": []},
                           {"id": "spLIVE", "folder": "/elsewhere", "tabs": [{"root": {"children": [
                               {"type": "block", "content": {"terminal": "t0"}}]}}]}]}}}})
        os.environ["HC_TERMINAL_ID"] = "t0"
        self.run_orch("dispatch", self.task(), "--role", "review", "--id", "v3")
        self.assertEqual(self.worker_space("v3"), "spLIVE")
        self.assertEqual(self.hc_state()["docs"]["herdr-app"]["version"], 4)  # nothing created

    def test_demanded_agent_must_be_eligible(self):
        (self.repo / ".orchestration/agents.local.toml").write_text(
            '[agents.antigravity-opus]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.antigravity]\nquota = "static"\nquota_static = {remaining_percent = 80}\n'
            '[agents.codex]\nquota = "static"\nquota_static = {remaining_percent = 5}\n'
            '[agents.claude]\nquota = "static"\nquota_static = {remaining_percent = 90}\n')
        with self.assertRaises(SystemExit) as e:
            self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "x1", "--agent", "codex")
        self.assertIn("not eligible", str(e.exception))

    def test_running_task_not_redispatched(self):
        self.run_orch("dispatch", self.task(), "--role", "review", "--id", "dup")
        with self.assertRaises(SystemExit):
            self.run_orch("dispatch", self.task(), "--role", "review", "--id", "dup")

    def test_gsd_cross_ai_bridge(self):
        os.environ["FAKE_HC_WORKER"] = "complete"
        os.environ["FAKE_HC_TOUCH"] = "plan-output.txt"
        try:
            sys.stdin = io.StringIO("<objective>Do the plan</objective>\n")
            rc, out = self.run_orch("gsd-cross-ai")
        finally:
            sys.stdin = sys.__stdin__
            os.environ.pop("FAKE_HC_TOUCH")
        self.assertEqual(rc, 0, out)
        self.assertIn("# Summary", out)
        self.assertTrue((self.repo / "plan-output.txt").exists())

    def test_execute_plan_snapshot(self):
        args = ("dispatch", self.task(), "--role", "execute", "--no-worktree", "--json")
        task = json.loads(self.run_orch(*args, "--id", "p04-01-foo")[1])
        self.assertEqual(task.get("plan"), "04-01")
        with mock.patch.object(state, "planning", return_value={
            "available": True, "phase": "4", "status": "planned", "stopped_at": "old",
            "phases": [{"id": "4", "status": "planned", "plans": [{"id": "04-01"}]}],
        }) as cached:
            snap = json.loads(self.run_orch("status", "--json")[1])
            self.assertEqual(snap["tasks"][0]["plan"], "04-01")
            self.assertEqual(snap["planning"]["plan"], "04-01")
            self.assertEqual(snap["planning"]["status"], "executing")
            self.assertEqual(snap["planning"]["phases"][0]["status"], "executing")
            self.assertIsNone(snap["planning"]["stopped_at"])
            Path(task["report"]).parent.mkdir(parents=True, exist_ok=True)
            Path(task["report"]).write_text("Result: complete\n")
            self.run_orch("collect", task["id"])
            def check_plan(status):
                planning = json.loads(self.run_orch("status", "--json")[1])["planning"]
                self.assertEqual(planning.get("active_plans"), ["04-01"])
                self.assertEqual(planning["phases"][0]["plans"][0]["status"], status)

            check_plan("collected")
            peer = json.loads(self.run_orch("dispatch", self.task(), "--role", "review",
                                            "--id", "peer", "--of", task["id"], "--json")[1])
            self.assertEqual(peer["plan"], "04-01")
            check_plan("reviewing")
            Path(peer["report"]).write_text("Major issue: yes\n")
            self.run_orch("collect", peer["id"])
            check_plan("needs-fix")
            self.assertEqual(cached.return_value["phases"][0]["plans"], [{"id": "04-01"}])
            self.assertEqual(cached.return_value["status"], "planned")
            self.assertEqual(cached.return_value["phases"][0]["status"], "planned")

    def test_explicit_plan(self):
        args = ("dispatch", self.task(), "--role", "execute", "--no-worktree", "--json")
        with self.assertRaisesRegex(SystemExit, "--plan"):
            self.run_orch(*args, "--id", "bad", "--plan", "04-02-extra")
        self.run_orch(*args, "--id", "p04-01-foo", "--plan", "04-02")
        s = json.loads(self.run_orch("status", "--json", "--no-planning")[1])
        self.assertEqual(s["tasks"][0]["plan"], "04-02")

    def test_status_snapshot(self):
        self.run_orch("dispatch", self.task(), "--role", "review", "--id", "s1")
        rc, out = self.run_orch("status", "--json", "--no-planning")
        s = json.loads(out)
        self.assertEqual(s["routing"]["execute"]["selected"], "codex")
        self.assertEqual(s["tasks"][0]["id"], "s1")
        self.assertEqual(s["tasks"][0]["live"]["state"], "live")
        # Limits are shown per agent environment / quota pool, keeping Gemini and 3P separate.
        self.assertEqual(sorted(s["providers"]), ["antigravity", "antigravity-opus", "claude", "codex"])
        self.assertEqual(s["providers"]["codex"]["agents"], ["codex"])
        self.assertEqual(s["providers"]["antigravity-opus"]["agents"], ["antigravity-opus"])
        self.assertEqual(s["agents"]["antigravity-opus"]["display"], "agy(opus 5.5 ◕)")
        self.assertEqual(s["agents"]["antigravity-opus"]["strength"], "high")
        self.assertEqual(s["agents"]["antigravity-opus"]["strength_icon"], "◕")

    def test_account_ledger_serializes_concurrent_admission(self):
        c = config.load(self.repo)
        c["routing"]["accounts"] = {"codex": {"max_parallel": 1}}
        started, release = threading.Event(), threading.Event()
        results = []
        def launch(*args, **kwargs):
            if not started.is_set():
                started.set()
                release.wait(5)
            return {"address": "fake-admission"}
        def first():
            try:
                results.append(tasks.dispatch(c, self.task("one.md"), "review", "one"))
            except BaseException as e:
                results.append(e)
        with mock.patch.object(hc, "run", side_effect=launch), mock.patch.object(tasks, "startup_check", return_value={"ok": True}):
            worker = threading.Thread(target=first)
            worker.start()
            self.assertTrue(started.wait(5))
            second = tasks.dispatch(c, self.task("two.md"), "review", "two")
            release.set()
            worker.join(5)
        self.assertFalse(worker.is_alive())
        self.assertEqual(results[0]["agent"], "codex")
        self.assertEqual(second["agent"], "claude")
        self.assertEqual({results[0]["agent"], second["agent"]}, {"codex", "claude"})

    def test_launch_failure_cleans_ledger_worktree_and_marks_failed(self):
        c = config.load(self.repo)
        with mock.patch.object(hc, "run", side_effect=hc.HCError("failed")):
            with self.assertRaises(hc.HCError):
                tasks.dispatch(c, self.task(), "execute", "bad-launch")
        self.assertEqual(tasks.load_task(c, "bad-launch")["state"], "failed")
        self.assertFalse(tasks.wt_paths(c, "bad-launch")[0].exists())
        self.assertEqual(tasks.ledger()["entries"], [])
        self.assertIsNone(next(t for t in tasks.refresh(c, []) if t["id"] == "bad-launch")["sentinel"])
        legacy = tasks.load_task(c, "bad-launch")
        legacy.pop("report")
        tasks.save_task(c, legacy)
        self.assertIsNone(next(t for t in tasks.refresh(c, []) if t["id"] == "bad-launch")["sentinel"])

    def test_pending_uses_earliest_account_start_once(self):
        c = config.load(self.repo)
        data = {"entries": [
            {"account": "codex", "project_root": str(self.repo), "task_id": "a", "agent": "codex",
             "started_at": 1, "quota_start": {"budget": 80}, "cost_estimate": {"budget": 15}},
            {"account": "codex", "project_root": "/other", "task_id": "b", "agent": "codex",
             "started_at": 2, "quota_start": {"budget": 75}, "cost_estimate": {"budget": 15}}], "samples": {}}
        quotas = {"codex": {"windows": [{"name": "budget", "remaining_percent": 65}]}}
        self.assertEqual(tasks.pending(c, quotas, {}, data), {"codex": {"budget": 15}})

    def test_window_burn_survives_other_window_reset_and_solo_median(self):
        c = config.load(self.repo)
        t = {"agent": "codex", "quota_start_windows": {"5h": 80, "7d": 60},
             "quota_resets": {"5h": NOW - 1, "7d": NOW + 1000}}
        reading = {"codex": {"windows": [{"name": "5h", "remaining_percent": None},
                                          {"name": "7d", "remaining_percent": 50}]}}
        with mock.patch.object(quota, "all_quotas", return_value=reading):
            self.assertEqual(tasks.quota_burn(c, t, NOW), {"7d": 10})
        data = {"entries": [], "samples": {"codex/heavy/7d": [1, 2, 3, 4, 5, 20]}}
        self.assertEqual(tasks.costs(c, data), {"codex/heavy/7d": 4})

    def test_collect_keep_worker_never_commits_and_planning_is_guarded(self):
        t = json.loads(self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "guard", "--json")[1])
        wt = Path(t["cwd"])
        report = Path(t["report"])
        report.parent.mkdir(parents=True, exist_ok=True)
        report.write_text("Result: complete\n")
        (wt / "feature.txt").write_text("x\n")
        r = json.loads(self.run_orch("collect", "guard", "--keep-worker")[1])
        self.assertEqual(r["state"], "running")
        self.assertEqual(subprocess.check_output(["git", "-C", str(wt), "rev-list", "--count", "HEAD"], text=True).strip(), "1")
        (wt / ".planning").mkdir(exist_ok=True)
        (wt / ".planning" / "bad.md").write_text("bad")
        with self.assertRaisesRegex(SystemExit, "bad.md"):
            self.run_orch("collect", "guard")
        (wt / ".planning" / "bad.md").unlink()
        self.assertEqual(json.loads(self.run_orch("collect", "guard")[1])["state"], "complete")
        (self.repo / "feature.txt").write_text("untracked")
        with self.assertRaisesRegex(SystemExit, "untracked files"):
            self.run_orch("worktree", "merge", "guard")

    def test_replace_archives_collected_task_and_review_of_author(self):
        c = config.load(self.repo)
        author = json.loads(self.run_orch("dispatch", self.task(), "--role", "review", "--id", "author", "--json")[1])
        Path(author["report"]).parent.mkdir(parents=True, exist_ok=True)
        Path(author["report"]).write_text("Result: complete\n")
        self.run_orch("collect", "author")
        with self.assertRaisesRegex(SystemExit, "already exists"):
            self.run_orch("dispatch", self.task(), "--role", "review", "--id", "author")
        t = json.loads(self.run_orch("dispatch", self.task(), "--role", "review", "--id", "author", "--replace", "--of", "author", "--json")[1])
        self.assertEqual(t["agent"], "claude")
        self.assertTrue(t["independent"])
        self.assertTrue(list((tasks.runtime(c) / "archive").glob("author-*/author.json")))
        self.assertTrue(list((tasks.runtime(c) / "archive").glob("author-*/author.md")))
        self.assertFalse(Path(t["report"]).exists(), "retry can see the previous run's report")
        self.assertTrue(list((tasks.runtime(c) / "archive").glob("author-*/author.backup.md")))
        self.assertEqual(json.loads(self.run_orch("collect", "author")[1])["state"], "running")

    def test_merge_preflight_rejects_conflicts_and_branch_planning(self):
        t = json.loads(self.run_orch("dispatch", self.task(), "--role", "execute", "--id", "merge-guard", "--json")[1])
        wt = Path(t["cwd"])
        (wt / "shared.txt").write_text("branch\n")
        Path(t["report"]).parent.mkdir(parents=True, exist_ok=True)
        Path(t["report"]).write_text("Result: complete\n")
        self.run_orch("collect", "merge-guard")
        (self.repo / "shared.txt").write_text("owner\n")
        subprocess.run(["git", "-C", str(self.repo), "add", "shared.txt"], check=True)
        subprocess.run(["git", "-C", str(self.repo), "commit", "-qm", "owner"], check=True)
        with self.assertRaisesRegex(SystemExit, "merge conflict"):
            self.run_orch("worktree", "merge", "merge-guard")
        self.assertTrue(wt.exists())
        (wt / ".planning").mkdir(exist_ok=True)
        (wt / ".planning" / "changed.md").write_text("bad")
        subprocess.run(["git", "-C", str(wt), "add", ".planning/changed.md"], check=True)
        subprocess.run(["git", "-C", str(wt), "commit", "-qm", "bad"], check=True)
        with self.assertRaisesRegex(SystemExit, "changed.md"):
            self.run_orch("worktree", "merge", "merge-guard")

    def test_ledger_prunes_missing_and_old_terminals(self):
        c = config.load(self.repo)
        with tasks.admission():
            data = tasks.ledger()
            data["entries"] = [
                {"account": "codex", "agent": "codex", "project_root": "/other", "task_id": "gone",
                 "started_at": NOW, "state": "running", "terminal": "absent"},
                {"account": "codex", "agent": "codex", "project_root": "/other", "task_id": "old",
                 "started_at": 1, "state": "starting"}]
            tasks.save_ledger(data)
        self.assertEqual(tasks.running_counts(c), {})


class Planning(unittest.TestCase):
    def test_legacy_tasks_only_match_execute_plan_prefixes(self):
        ids = ["04-01", "p04-02-bar", "04.1-03-fix", "other-04-02", "04-012", "p04-01x"]
        old = [{"id": tid, "role": "execute", "state": "running"} for tid in ids]
        old.append({"id": "04-03", "role": "review", "state": "running"})
        with mock.patch.object(tasks, "all_tasks", return_value=old):
            workers = tasks.refresh({}, [])
        self.assertEqual([t["plan"] for t in workers],
                         ["04-01", "04-02", "04.1-03", None, None, None, None])
        snapshot = {"available": True, "phase": "04", "phases": [
            {"id": "4", "plans": [{"id": tid} for tid in ("04-01", "04-02", "04-03")]},
            {"id": "4.1", "plans": [{"id": "04.1-03"}]}]}
        self.assertEqual(state.live_planning(snapshot, workers)["active_plans"], ["04-01", "04-02"])

    def test_wave_waits_for_summaries_and_uses_latest_attempt(self):
        plans = [{"id": f"04-0{i}", "complete": i == 5} for i in range(1, 7)]
        snapshot = {"available": True, "phase": "04", "phases": [{"id": "4", "plans": plans}]}
        workers = [
            {"plan": "04-01", "role": "execute", "state": "incomplete"},
            {"plan": "04-02", "role": "review", "state": "complete", "verdict": "Major issue: no"},
            {"plan": "04-03", "role": "execute", "state": "running", "started_at": 3},
            {"plan": "04-03", "role": "review", "state": "complete", "started_at": 2,
             "verdict": "Major issue: yes"},
            {"plan": "04-04", "role": "review", "state": "incomplete"},
            {"plan": "04-05", "role": "execute", "state": "complete"},
        ]
        live = state.live_planning(snapshot, workers)
        self.assertEqual(live["active_plans"], ["04-01", "04-02", "04-03", "04-04"])
        self.assertEqual([p.get("status") for p in live["phases"][0]["plans"]],
                         ["needs-fix", "reviewed", "running", "needs-fix", None, None])
        self.assertTrue(all("status" not in p for p in plans))
        self.assertEqual(state.live_planning(snapshot, workers[-1:]), snapshot)

    def test_execution_hides_old_resume_point_and_watches_non_markdown_changes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            folder = root / ".planning"
            folder.mkdir()
            (folder / "STATE.md").write_text("---\nstopped_at: planned\n---\n")
            c = cfg()
            c["root"] = root
            data = {"schema_version": 1, "active": {"status": {"value": "executing"}}}
            with mock.patch.object(state, "gsd_tools", return_value="fake"), mock.patch.object(
                    state, "gsd_query", return_value=data):
                self.assertIsNone(state.planning(c)["stopped_at"])
                data["active"]["status"]["value"] = "paused"
                self.assertEqual(state.planning(c)["stopped_at"], "planned")
            before = state.planning_stamp(root)
            (folder / "state.json").write_text("{}")
            after = state.planning_stamp(root)
            self.assertNotEqual(before, after)
            tasks.save_task(c, {"id": "p04-01-foo", "state": "running"})
            self.assertNotEqual(after, state.planning_stamp(root))

    def test_plan_titles_show_the_goal_before_truncation(self):
        plans = [
            {"objective": "**Wave 1 Slot 1/6 (isolated worktree, parallel execution):** Restore saved filters"},
            {"objective": "## Wave 2 - Slot 3/6 (" + "x" * 150 + ") - **Export** `saved_items`"},
            {"objective": "**Wave 3 Slot 2/4 (isolated worktree)**", "tasks": [{"name": "Import items"}]},
            {"objective": "Wave 1: Keep starred items\nUse a separate worktree"},
            {"objective": "Wave 2 support for read_only mode"},
            {"objective": "Fix slot 1/6 in the **calendar**"},
            {"objective": "**Wave 1 Slot 2/3** \u2014 _Keep_ .gitignore"},
            {"objective": "Wave 1 Slot 1/2", "tasks": [{}]},
            {"objective": "x" * 141},
            {"objective": None},
        ]
        data = {"phases": [{"phase_id": "01", "plans": plans}]}
        rows = state.summarize(data)["phases"][0]["plans"]
        self.assertEqual([row["title"] for row in rows], [
            "Restore saved filters", "Export saved_items", "Import items", "Keep starred items",
            "Wave 2 support for read_only mode", "Fix slot 1/6 in the calendar",
            "Keep .gitignore", None, "x" * 140, None,
        ])

    def test_padded_phase_dirs_merge_with_roadmap_numbers(self):
        inspect = {"phases": [{"phase_id": "01", "plans": [{"id": "01-01", "hasSummary": True}]},
                              {"phase_id": "03.1", "plans": []}]}
        roadmap = {"phases": [{"number": "1", "name": "Core"}, {"number": "3.1", "name": "Fix"}]}
        phases = state.summarize(inspect, roadmap)["phases"]
        self.assertEqual([p["id"] for p in phases], ["1", "3.1"])
        self.assertEqual(len(phases[0]["plans"]), 1)


class Hub(unittest.TestCase):
    def test_watch_retries_io_error_and_publishes_after_recovery(self):
        import errno
        import orch
        from types import SimpleNamespace

        args = SimpleNamespace(hub=True, interval=60, quiet=True, once=False)
        folder = SRC / ".orchestration"
        gone = FileNotFoundError(errno.ENOENT, "gone")
        for outcome, publishes in [(folder.stat(), 2), (gone, 1),
                                   (NotADirectoryError(errno.ENOTDIR, "gone"), 1), (Path(__file__).stat(), 1)]:
            # Warm the caches, lose an event to EIO, then recover without another event.
            probes = [folder.stat(), OSError(errno.EIO, "I/O error"), outcome]
            if publishes == 2:
                probes.append(gone)
            with (self.subTest(outcome=outcome), mock.patch.object(hc, "RPC"),
                  mock.patch.object(threading.Event, "wait", side_effect=[True, True, False, False]),
                  mock.patch.object(orch, "state") as snapshot, mock.patch.object(orch, "advice"),
                  mock.patch.object(orch, "tasks"), mock.patch.object(hc, "ls", return_value=[]),
                  mock.patch.object(quota, "all_quotas", return_value={}),
                  mock.patch.object(Path, "rglob", return_value=[]),
                  mock.patch("os.stat", side_effect=probes) as probe):
                snapshot.compose.return_value = {"tasks": []}
                self.assertEqual(orch.cmd_watch({"root": SRC, "routing": {}}, args), 0)
                self.assertEqual(probe.call_count, len(probes))
                self.assertEqual(snapshot.publish.call_count, publishes)

    def test_wsl_launch_panes_and_project_tools(self):
        c = cfg()
        root = "/mnt/" + "x/work/app"
        c["root"] = Path(root)
        tab = dict(address="tab", state="live", cwd=root, foreground={"cwd": "/work/app/src"})
        other = dict(tab, address="other", cwd="/other/app", foreground={"cwd": "/other/app"})
        terms = [tab, other, dict(tab, address="hub"), dict(tab, state="exited", address="old")]
        self.assertTrue(hc.in_project(tab, root))
        self.assertFalse(hc.in_project(dict(tab, foreground={"cwd": "/work/app2"}), root))
        with tempfile.TemporaryDirectory() as d, mock.patch.object(tasks, "runtime", return_value=Path(d)), \
                mock.patch.object(hc, "doc_put_once"), mock.patch.object(hc, "label") as label:
            state.publish(c, dict(project="app", quotas={}, routing={}, updated_at=1), hub="hub", terminals=terms)
            self.assertEqual(label.call_args.args[1]["orch.panes"], "tab")
            terms += [dict(tab, address="bind", cwd="/bind/app"),
                      dict(tab, address="left", foreground={"cwd": "/elsewhere"}),
                      dict(other, address="external")]
            snap = dict(project="app", quotas={}, routing={}, updated_at=1,
                        tasks=[{"terminal": "external", "state": "running"}])
            state.publish(c, snap, hub="hub", terminals=terms)
            self.assertEqual(label.call_args.args[1]["orch.panes"], "tab bind external")
            self.assertEqual(json.loads(label.call_args.args[1]["orch.paths"])["external"], "/other/app")
        with mock.patch("os.path.samefile", side_effect=lambda p, r: str(p) == "/bind/app"):
            self.assertTrue(hc.in_project({"cwd": "/bind/app/src"}, root))

        def tool(name, cwd, **labels):
            return dict(cwd=cwd, labels={"orch.tool": name, **labels})

        terms += [tool("direct", root), tool("foreign", root, **{"orch.project": "other"}),
                  tool("kit", "/external", **{"orch.owner": "tab"}),
                  tool("external", "/external"), tool("same", "/other/app", **{"orch.project": "app"}),
                  tool("wrong", root, **{"orch.owner": "other"}),
                  tool("by-root", "/external", **{"orch.root": root})]
        self.assertEqual([t["labels"]["orch.tool"] for t in state.project_tools(c, terms)],
                         ["direct", "kit", "by-root"])

    def test_project_busy_ignores_hub_dead_and_foreign_terminals(self):
        import importlib.util
        spec = importlib.util.spec_from_file_location("orch_cli", SRC / "scripts/orch.py")
        orch = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(orch)
        root = "/p/app"
        idle = [{"address": "t1", "state": "live", "cwd": root},          # the hub itself
                {"address": "t2", "state": "finished", "cwd": root},
                {"address": "t3", "state": "live", "cwd": "/p/app-other"},
                {"address": "t4", "state": "live", "cwd": "/home"}]
        self.assertFalse(orch.project_busy(idle, root, "t1"))
        worker = {"address": "t5", "state": "live", "cwd": root + "/.orchestration/worktrees/x"}
        self.assertTrue(orch.project_busy(idle + [worker], root, "t1"))


class ShellChecks(unittest.TestCase):
    def test_hub_restart_replaces_publisher(self):
        import orch
        from types import SimpleNamespace

        c = config.load(SRC)
        old = {"name": f"orch-{config.project_name(c)}"[:32], "address": "old-hub"}
        with mock.patch.object(hc, "ls", return_value=[old]), \
             mock.patch.object(hc, "kill") as kill, \
             mock.patch.object(hc, "rm") as rm, \
             mock.patch.object(hc, "run", return_value={"address": "new-hub"}) as run:
            self.assertEqual(orch.cmd_hub(c, SimpleNamespace(op="restart")), 0)
        kill.assert_called_once_with("old-hub")
        rm.assert_called_once_with("old-hub")
        run.assert_called_once()

    def test_hub_start_restarts_only_a_stale_publisher(self):
        import orch
        from types import SimpleNamespace

        c = config.load(SRC)
        old = {"name": f"orch-{config.project_name(c)}"[:32], "address": "old-hub"}
        for created, restarted in ((0, True), (4e12, False)):
            with mock.patch.object(hc, "ls", return_value=[old]), \
                 mock.patch.object(hc, "get", return_value={"created_ms": created}), \
                 mock.patch.object(hc, "kill") as kill, mock.patch.object(hc, "rm"), \
                 mock.patch.object(orch.advice, "update"), \
                 mock.patch.object(hc, "run", return_value={"address": "new-hub"}) as run, \
                 redirect_stdout(io.StringIO()):
                self.assertEqual(orch.cmd_hub(c, SimpleNamespace(op="start")), 0)
            self.assertEqual(kill.called, restarted)
            self.assertEqual(run.called, restarted)

    def test_codex_daemon_is_found_among_ancestors(self):
        probe = f"import sys; sys.path.insert(0, {str(SRC / 'scripts')!r}); from orchlib import hc; print(hc.codex_daemon())"
        inner = f"{sys.executable} -c {json.dumps(probe)}; true"
        for argv0, expected in (("codex app-server --listen unix://", "True"), ("codex --no-daemon", "False")):
            out = subprocess.run(["bash", "-c", f'exec -a "{argv0}" bash -c {json.dumps(inner)}'],
                                 capture_output=True, text=True).stdout.strip()
            self.assertEqual(out, expected)

    def test_self_check_preserves_pycache_and_installer_accepts_worktree(self):
        script = (SRC / "scripts/self-check.sh").read_text()
        self.assertIn("PYTHONDONTWRITEBYTECODE=1", script)
        self.assertNotIn("cleanup_pycache", script)
        with tempfile.TemporaryDirectory() as td:
            root, wt = Path(td) / "repo", Path(td) / "wt"
            root.mkdir()
            subprocess.run(["git", "-C", str(root), "init", "-q", "-b", "main"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.email", "t@example.invalid"], check=True)
            subprocess.run(["git", "-C", str(root), "config", "user.name", "T"], check=True)
            (root / "seed").write_text("x")
            subprocess.run(["git", "-C", str(root), "add", "seed"], check=True)
            subprocess.run(["git", "-C", str(root), "commit", "-qm", "seed"], check=True)
            subprocess.run(["git", "-C", str(root), "worktree", "add", "-qb", "test", str(wt)], check=True)
            p = subprocess.run([str(SRC / "scripts/install-into-repo.sh"), str(wt)],
                               capture_output=True, text=True)
            self.assertEqual(p.returncode, 0, p.stderr)
            self.assertTrue((wt / "scripts/orch.py").exists())


if __name__ == "__main__":
    unittest.main(verbosity=1)
