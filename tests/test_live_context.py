"""Regression tests for live IDE/terminal tracing, channel --since dates, native detection on large repos,
revisioned JSONL findings, native cards on the Dev Board, and AI-generated Ask Rihma answers."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_guided_journeys import adopted_project  # noqa: E402

from kernel import agent_channel as ch  # noqa: E402
from kernel import assistant, devboard, devtrace, local_agents  # noqa: E402
from kernel import journey_chat as jc  # noqa: E402
from kernel import native_detect as nd  # noqa: E402
from kernel import native_readers as nr  # noqa: E402
from kernel import native_sources as ns  # noqa: E402
from kernel.model import FakeModel  # noqa: E402


class _FakeSrc:
    """Minimal committed-revision source stand-in for testing native_detect without git overhead."""

    def __init__(self, texts: dict[str, str], dates: dict[str, int]) -> None:
        self.revision = "deadbeef1234"
        self.files = [(p, len(t)) for p, t in texts.items()]
        self.dates = dates
        self._texts = texts
        self.prefetched: list[str] = []

    def prefetch(self, rels: list[str]) -> None:
        self.prefetched.extend(rels)

    def read(self, rel: str) -> bytes | None:
        if rel not in self.prefetched:
            return None
        t = self._texts.get(rel)
        return t.encode("utf-8") if t is not None else None


class ChannelSinceDateTest(FactoryTestCase):
    def test_channel_since_plain_date_does_not_crash_on_timezone(self):
        p = self.new(title="Horizon")
        ch.post(p, author=ch.person("Elja", "developer"), kind="progress", text="Suo landed")
        rows = ch.messages(p, since="2026-11-20")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["text"], "Suo landed")
        future = ch.messages(p, since="2099-01-01")
        self.assertEqual(future, [])


class NativeDetectAndReadersTest(unittest.TestCase):
    def test_large_repo_does_not_starve_findings_or_newest_tasks(self):
        texts: dict[str, str] = {}
        dates: dict[str, int] = {}
        # 350 asset JSON files in separate folders would previously exhaust both prefetch and budget
        for i in range(350):
            rel = f"assets/pkg_{i:03d}/item.json"
            texts[rel] = json.dumps({"foo": i})
            dates[rel] = 1_700_000_000
        # 320 older build note markdown files sorted alphabetically before round37
        for i in range(320):
            rel = f"output/build_notes/2026-10-01/round{i:03d}/README.md"
            texts[rel] = "# Old note\n"
            dates[rel] = 1_700_000_000 + i
        # Newest round README with a status table
        r37 = "output/build_notes/2026-11-18/round37/README.md"
        texts[r37] = "# Round 37\n\n| Item | Status |\n|---|---|\n| Suo | done |\n| Ford | in progress |\n"
        dates[r37] = 1_795_000_000
        # Issues JSONL with revisioned rows
        issues = "docs/evidence/issues.jsonl"
        texts[issues] = "\n".join([
            json.dumps({"id": "r37.suo", "rev": 1, "summary": "Suo dip", "status": "open", "severity": "high"}),
            json.dumps({"id": "r37.suo", "rev": 2, "summary": "Suo dip", "status": "fixed", "severity": "high"}),
            json.dumps({"id": "r37.flake", "rev": 1, "summary": "Bot flake", "status": "open", "severity": "medium"}),
        ])
        dates[issues] = 1_795_000_000

        got = nd.detect(_FakeSrc(texts, dates))
        by_glob = {p["glob"]: p for p in got["proposals"]}
        self.assertIn(issues, by_glob)
        self.assertEqual(by_glob[issues]["kind"], "findings")
        self.assertIn(r37, by_glob)
        self.assertEqual(by_glob[r37]["kind"], "tasks")

    def test_jsonl_deduplicates_revisioned_issue_rows_by_latest_rev(self):
        raw = "\n".join([
            json.dumps({"id": "r37.suo", "rev": 1, "summary": "Suo off rules", "status": "open"}),
            json.dumps({"id": "r37.flake", "rev": 1, "summary": "Flake", "status": "open"}),
            json.dumps({"id": "r37.suo", "rev": 2, "summary": "Suo off rules", "status": "fixed"}),
        ])
        rows = nr.jsonl(raw, "docs/evidence/issues.jsonl")
        self.assertEqual(len(rows), 2)
        by_id = {r["id"]: r for r in rows}
        self.assertEqual(by_id["r37.suo"]["status"], "fixed")
        self.assertEqual(by_id["r37.flake"]["status"], "open")


class LocalAgentsAndBoardTest(FactoryTestCase):
    def _git_repo(self) -> Path:
        repo = self.tmp / "game_repo"
        repo.mkdir()
        (repo / "README.md").write_text("# Game\n", encoding="utf-8")
        for args in (["init", "-q"], ["add", "-A"],
                     ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-q", "-m", "init"]):
            subprocess.run(["git", *args], cwd=repo, check=True)
        return repo

    def test_local_agents_traces_claude_and_cursor_and_reports_honest_gaps(self):
        repo = self._git_repo()
        p = self.new(title="Game")
        p.update_meta(source_kind="adopted", upstream=str(repo))
        p.write("adopted.json", {"source": str(repo), "source_kind": "path"})

        fake_home = self.tmp / "home"
        fake_app = self.tmp / "appdata"
        # Fake Claude Code session JSONL
        cdir = fake_home / ".claude" / "projects" / local_agents._encode_claude(repo)
        cdir.mkdir(parents=True)
        sess = cdir / "abc-123.jsonl"
        sess.write_text("\n".join([
            json.dumps({"type": "user", "timestamp": "2026-11-28T15:00:00Z", "gitBranch": "main"}),
            json.dumps({"type": "ai-title", "aiTitle": "Ford yard settlement rules"}),
            json.dumps({"type": "last-prompt", "lastPrompt": "Run the Ford suite"}),
            json.dumps({"type": "assistant", "timestamp": "2026-11-28T15:40:00Z", "message": {"content": [
                {"type": "tool_use", "name": "Edit", "input": {"file_path": str(repo / "ford.gd")}},
                {"type": "tool_use", "name": "Bash", "input": {"command": "pytest"}},
            ]}}),
        ]) + "\n", encoding="utf-8")
        # Fake Cursor workspaceStorage
        ws = fake_app / "Cursor" / "User" / "workspaceStorage" / "ws123"
        ws.mkdir(parents=True)
        uri = repo.resolve().as_uri()
        (ws / "workspace.json").write_text(json.dumps({"folder": uri}), encoding="utf-8")
        (ws / "state.vscdb").write_bytes(b"")

        now = time.time()
        os.utime(sess, (now, now))
        os.utime(ws / "state.vscdb", (now, now))

        found = local_agents.scan(p, home=fake_home, appdata=fake_app, now=now, fresh=True)
        self.assertTrue(found["measured"])
        self.assertEqual(found["active_count"], 2)
        self.assertEqual(local_agents._norm(repo), local_agents._norm(repo.resolve()))
        by_h = {s["harness"]: s for s in found["sessions"]}
        self.assertEqual(by_h["claude-code"]["title"], "Ford yard settlement rules")
        self.assertEqual(by_h["claude-code"]["tools"], {"Edit": 1, "Bash": 1})
        self.assertIn("ford.gd", by_h["claude-code"]["files_touched"])
        self.assertTrue(by_h["cursor"]["active"])

        # Project without local working copy reports honest gap
        remote = self.new(title="RemoteOnly")
        remote.update_meta(source_kind="adopted")
        remote.write("adopted.json", {"source": "https://example.invalid/r.git", "source_kind": "url"})
        gap = local_agents.scan(remote, home=fake_home, appdata=fake_app, now=now, fresh=True)
        self.assertFalse(gap["measured"])
        self.assertTrue(gap["cannot_see"])

    def test_devboard_and_trace_include_native_sources_and_local_sessions(self):
        p = adopted_project(self)
        p.write(ns.FILE, {"n": 2, "sources": [
            {"id": "SRC-1", "kind": "tasks", "adapter": "markdown", "glob": "round37/README.md", "state": "mapped"},
            {"id": "SRC-2", "kind": "findings", "adapter": "jsonl", "glob": "docs/evidence/issues.jsonl",
             "state": "mapped"},
        ], "use_anyway": []})
        p.write(ns.READ, {
            "at": "2026-11-28T15:40:00Z", "revision": "abc123",
            "tasks": [
                {"ref": "suo", "title": "Stray Suo", "status": "done", "done": True, "path": "round37/README.md"},
                {"ref": "ford", "title": "Ford yard", "status": "in progress", "done": False,
                 "path": "round37/README.md"},
            ],
            "findings": [
                {"id": "r37.flake", "title": "Bot room flake", "severity": "high", "status": "open",
                 "path": "docs/evidence/issues.jsonl", "line": 42},
                {"id": "r37.done", "title": "Fixed issue", "severity": "high", "status": "fixed",
                 "path": "docs/evidence/issues.jsonl", "line": 10},
            ],
        })
        fake_local = {"measured": True, "working_copy": "C:/dev/game", "active_count": 1, "harnesses": {},
                      "cannot_see": [], "sessions": [{"id": "sess-9", "harness": "claude-code",
                                                      "harness_label": "Claude Code", "active": True,
                                                      "last_active_at": "2026-11-28T15:45:00Z", "branch": "main",
                                                      "title": "Ford yard work"}]}
        with mock.patch("kernel.agent_sessions.project_view", return_value=fake_local):
            b = devboard.board(p)
            tr = devtrace.trace(p)
        by_id = {c["id"]: c for c in b["cards"]}
        self.assertEqual(by_id["suo"]["lane"], "done")
        self.assertEqual(by_id["ford"]["lane"], "in_progress")
        self.assertEqual(by_id["r37.flake"]["lane"], "blocked")
        self.assertNotIn("r37.done", by_id)
        self.assertTrue(any(c["id"].startswith("local-claude-code-") and c["lane"] == "in_progress"
                            for c in b["cards"]))
        self.assertTrue(any(i["source"] == "local_agent" and "Ford yard work" in i["what"] for i in tr["items"]))


class AskRihmaLiveAiTest(FactoryTestCase):
    def _done_brownfield(self):
        p = adopted_project(self)
        c = p.read("contract.json") or {}
        c.setdefault("tasks", [])
        p.write("contract.json", c)
        p.log("watch_set", {"person": "Aino Example"})
        p.log("change_applied", {"person": "Aino Example"})
        return p

    def test_completed_required_brownfield_never_nags_about_optional_deploy(self):
        p = self._done_brownfield()
        # Without a model: falls through to persona_guide (not stuck on optional deploy!)
        out = jc.next_answer(self.factory, p, persona="developer")
        self.assertIsNotNone(out)
        self.assertNotIn("Decide where it runs", out["answer"])
        self.assertIn("As Developer on Orders", out["answer"])

    def test_FR_JRN1_AC_2_what_next_is_the_rule_guide_and_other_questions_get_the_live_snapshot(self):
        p = self._done_brownfield()
        ch.post(p, author=ch.agent("claude-code", "Elja", "developer", "claude-code"),
                kind="progress", text="Ford yard delivered; suite running.")
        captured: list[str] = []

        class _CapturingModel(FakeModel):
            def ask(self, prompt: str, *, role: str) -> str:
                captured.append(prompt)
                return json.dumps({
                    "answer": "Claude Code posted that Ford yard is delivered and the suite is running.",
                    "navigate": None, "propose": [], "sources": [p.pid],
                })

        fake_local = {"measured": True, "working_copy": "C:/dev/game", "active_count": 1, "harnesses": {},
                      "cannot_see": ["cursor: no Cursor workspace found"],
                      "sessions": [{"harness": "claude-code", "id": "s-ford-yard-1", "harness_label": "Claude Code",
                                    "active": True, "last_active_at": "2026-11-28T15:45:00Z", "title": "Ford yard"}]}
        with mock.patch("kernel.agent_sessions.project_view", return_value=fake_local), \
             mock.patch("kernel.mycelium._repo_files", return_value=[".github/workflows/ci.yml"]):
            nxt = assistant.ask(self.factory, "What should I do next?", persona="developer",
                                project_id=p.pid, model=_CapturingModel({}))
            self.assertIn(nxt["by"], ("map", "rule"))          # the next steps are the rule's, model or not
            self.assertIn("As Developer on Orders", nxt["answer"])
            self.assertFalse(captured)
            out = assistant.ask(self.factory, "What did Claude Code post about Ford yard?",
                                persona="developer", project_id=p.pid, model=_CapturingModel({}))
        self.assertEqual(out["by"], "assistant")
        self.assertIn("Ford yard", out["answer"])
        self.assertTrue(captured)
        self.assertIn("channel_recent", captured[0])
        self.assertIn("local_agents", captured[0])
        self.assertIn("visibility_gaps", captured[0])
        self.assertIn("origin_refs", captured[0])
        self.assertIn("Ford yard delivered", captured[0])

    def test_mycelium_graph_and_ci_pipeline_detection_with_origins(self):
        from kernel import mycelium

        p = self._done_brownfield()
        fake_files = [".github/workflows/ci.yml", "azure-pipelines.yml", "Dockerfile", "src/app.py"]
        with mock.patch("kernel.mycelium._repo_files", return_value=fake_files), \
             mock.patch("kernel.agent_sessions.project_view", return_value={"measured": False, "sessions": [],
                                                                  "cannot_see": ["no local checkout"]}):
            g = mycelium.graph(p)
        self.assertEqual(g["layers"], ["soil", "core", "canopy"])
        by_id = {n["id"]: n for n in g["nodes"]}
        self.assertIn("pipelines", by_id)
        self.assertIn("GitHub Actions", by_id["pipelines"]["sub"])
        self.assertTrue(any(o["ref"] == ".github/workflows/ci.yml" for o in by_id["pipelines"]["origins"]))
        self.assertIn("deploy_reach", by_id)
        self.assertIn("localhost", (by_id["deploy_reach"]["why_missing"] or "").lower())

    def test_observer_rich_panels_are_in_scope_and_secret_masked(self):
        from kernel import observe, observe_panels

        p = self._done_brownfield()
        other = self.new(title="Secret Other Project")
        fake_tok = "gh" + "p_" + "1234567890abcdefghijklmnopqrstuvwxyz"
        ch.post(p, author=ch.person("Elja", "developer"), kind="note", text=f"token {fake_tok}")
        made = observe.create(self.factory, scope="project", project=p.pid, hours=1, guest="Guest",
                              person="Elja", persona="developer")
        link = observe.find(self.factory, made["id"])
        for view in observe_panels.PANELS:
            out = observe_panels.panel(self.factory, link, other.pid, view)
            self.assertTrue(out["ok"], view)
            self.assertEqual(out["pid"], p.pid)
            raw = json.dumps(out)
            self.assertNotIn("Secret Other Project", raw)
            self.assertNotIn(fake_tok[:20], raw)
        map_out = observe_panels.panel(self.factory, link, p.pid, "map")
        self.assertEqual(map_out["data"]["layers"], ["soil", "core", "canopy"])
        self.assertTrue(all("route" not in n for n in map_out["data"]["nodes"]))

    def test_historical_job_logs_survive_restart_and_filter_by_project(self):
        from cockpit import job_logs

        jdir = self.factory.home / "jobs"
        jdir.mkdir(parents=True, exist_ok=True)
        (jdir / "20261128T100000Z-run-orders-123456-aa11.log").write_text("ok done\n", encoding="utf-8")
        (jdir / "20261128T100500Z-adopt-_factory-bb22.log").write_text("Error: refused\n", encoding="utf-8")
        all_rows = job_logs.historical(self.factory.home, set())
        self.assertEqual(len(all_rows), 2)
        only_orders = job_logs.historical(self.factory.home, set(), "orders-123456")
        self.assertEqual(len(only_orders), 1)
        self.assertEqual((only_orders[0]["kind"], only_orders[0]["state"]), ("run", "done"))
        deduped = job_logs.historical(self.factory.home, {"20261128T100000Z-run-orders-123456-aa11.log"})
        self.assertEqual(len(deduped), 1)
        self.assertEqual(deduped[0]["state"], "failed")

    def test_ui_focus_and_finding_explain_bypass_canned_handlers_and_ground_findings(self):
        from kernel import assess_headline, assistant_chain, assistant_live

        p = self._done_brownfield()
        fake_view = {"latest": {"checks": [{"id": "F-001", "verdict": "failed", "severity": "high",
                                            "perspective": "security", "title": "Hardcoded test token",
                                            "summary": "Found token in fixture", "suggestion": "Move to env var",
                                            "evidence": [{"file": "tests/x.py:12"}]}]}}
        with mock.patch("kernel.assess_cards.view", return_value=fake_view):
            live = assistant_live.gather(p)
            self.assertEqual(len(live["assessment_findings"]), 1)
            self.assertEqual(live["assessment_findings"][0]["id"], "F-001")
            # Explaining a specific finding or [UI focus] must route to the AI model, not canned headline
            self.assertIsNone(assess_headline.answer(
                self.factory, "Explain assessment finding F-001 and its impact", p, "developer", view="assessment"))
            self.assertIsNone(assess_headline.answer(
                self.factory, "[UI focus · Assessment] Explain F-001", p, "developer", view="assessment"))
            self.assertIsNone(assistant_chain.first(
                self.factory, "[UI focus · IT checks] Why did this run fail?", p, "developer", "Elja", "itops"))

    def test_agy_ide_handoff_and_telegram_signal_hitl_channels(self):
        from kernel import agent_bridge, hitl, hitl_links, hitl_send, ide

        p = self._done_brownfield()
        m = ide.mcp(self.factory, name="Elja", persona="developer")
        self.assertIn("antigravity", m)
        self.assertIn("agy mcp add rihma --", m["antigravity"]["command"])
        self.assertIn("agy", agent_bridge.AGENTS)
        b = agent_bridge.brief(p)
        use = agent_bridge.for_agent(self.factory, p, b, to="agy", operator="Elja", persona="developer")
        self.assertIn("agy -p", use["run"])
        self.assertIn("launched live in Console", agent_bridge.handoff_said("agy", "console", None, None, None))
        ask = hitl.ask(p, text="Does this preview match what you want?", kind="feedback", family="general",
                       to_persona="product_owner", person="Elja", persona="developer")
        made = hitl_links.create(p, asks=[ask["id"]], name="Telegram Reviewers", role="Beta group",
                                 persona="product_owner", channel="telegram", address="https://t.me/+example123",
                                 person="Elja", creator_persona="product_owner")
        sent = hitl_send.send_link(p, made, "https://example.test/r/#tok")
        self.assertEqual(sent["channel"], "telegram")
        self.assertEqual(sent["outcome"], "to copy")
        self.assertIn("Telegram", sent["said"])


if __name__ == "__main__":
    unittest.main()
