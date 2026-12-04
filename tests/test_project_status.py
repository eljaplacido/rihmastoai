"""The status area (FR-STA1): Scan this project, the organic board, the status scorecard and its fix, hand-off states,
model presets in one click, and Ask Rihma's answers about them.

Every repository, folder, session and endpoint here is invented in a temp folder (tests/status_fakes.py) or served
by a stub on this machine; nothing reads the person's own home or connects anywhere else.
"""

from __future__ import annotations

import datetime as dt
import http.server
import json
import os
import sys
import tempfile
import threading
from pathlib import Path
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

import status_fakes as sf  # noqa: E402
from factory_fakes import FactoryTestCase, isolated_routing  # noqa: E402
from test_project_origin import tree_hash  # noqa: E402

from kernel import (  # noqa: E402
    fixes,
    fixes_hub,
    handoff_state,
    lanes,
    machines,
    models_presets,
    organic_board,
    project_origin,
    project_scan,
    scorecard,
    status_area,
    status_chat,
)
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.store import FixedClock  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}


def console_handoff(project, task, to="claude-code"):
    """A brief launched live in the Console, as kernel/agent_bridge.py records one (via "console")."""
    from kernel import agent_channel as ch

    msg = ch.post(project, author=ch.person("Dana Example", "developer"), kind="handoff",
                  text=f"Handed off to {to} (launched live in Console)", refs={"tasks": [task]})
    project.log("agent_handoff", {"to": to, "via": "console", "person": "Dana Example", "persona": "developer",
                                  "change": task, "sha256": "0" * 64, "message": msg["id"]})
    return msg


class StatusCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        now = dt.datetime.now(dt.UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
        self.clock = FixedClock(now)
        self.factory.clock = self.clock
        project_origin.clear_cache()
        self.root = Path(tempfile.mkdtemp(dir=self.tmp))
        self.p, self.main, self.run, self.home = sf.project(self.factory, self.root)

    def scan(self, project=None):
        return project_scan.scan(project or self.p, home=self.home, **DANA)


class ScanTest(StatusCase):
    def test_FR_STA1_AC_1_a_scan_reads_the_main_folder_every_part_and_the_agents_and_writes_nothing_there(self):
        before = tree_hash(self.main, self.run)
        index = self.main / ".git" / "index"
        index_at = index.stat().st_mtime_ns
        out = self.scan()
        self.assertEqual(tree_hash(self.main, self.run), before)                 # not a byte in its folders
        self.assertEqual(index.stat().st_mtime_ns, index_at)                      # git's index not refreshed
        self.assertFalse((self.main / ".git" / "index.lock").exists())
        roots = {r["label"]: r for r in out["roots"]}
        self.assertEqual(set(roots), {"main", "run 2"})
        self.assertEqual(roots["main"]["activity"]["kind"], "git")
        self.assertEqual(len(roots["main"]["activity"]["daily"]), project_scan.DAYS)
        self.assertGreaterEqual(sum(roots["main"]["activity"]["daily"]), 1)       # today's commit
        self.assertEqual(roots["run 2"]["activity"]["kind"], "folder")
        st = out["structure"]
        self.assertEqual(st["items"], 4 + 3 + 3)                                  # backlog, TASKS.md, the manifest
        self.assertEqual({e["id"] for e in st["epics"]}, {"E-1", "E-2"})
        self.assertEqual(st["owners"][0]["codeowners"]["owners"], ["@mira", "@olli"])
        self.assertEqual(st["decisions"][0]["ids"], 2)
        self.assertEqual(st["boards"][0]["tracker"], "a Claude artifact")
        self.assertEqual(st["boards"][0]["path"], ".claude/skills/backlog-sync/SKILL.md")
        self.assertEqual([p["decision"] for p in st["checkpoints"][0]["phases"]], ["PASS", "CONDITIONAL PASS", ""])
        self.assertIn("AWS CDK", {d["label"] for d in out["deploy"]})
        self.assertEqual((out["sessions"]["found"], out["sessions"]["todos"], out["sessions"]["steps"]), (1, 2, 2))
        self.assertEqual(out["missing"], [])
        self.assertEqual(out["confidence"], "high")
        # kept in Rihmasto's own records, and the ledger says who scanned
        self.assertEqual(project_scan.latest(self.p)["id"], out["id"])
        rec = self.p.ledger().of_kind("project_scanned")[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["scan"], rec["cards"]), ("Dana Example", out["id"], 14))
        with self.assertRaises(DecisionRefused):
            project_scan.scan(self.p, person="factory", persona="developer", home=self.home)

    def test_FR_STA1_AC_1_a_project_without_its_own_structure_is_said_with_how_to_get_it(self):
        bare = self.root / "bare"
        bare.mkdir()
        (bare / "main.py").write_text("print(1)\n", encoding="utf-8")
        p = self.factory.new_project("Bare tool", mode="mixed", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(bare))
        p.write("adopted.json", {"source": str(bare), "source_kind": "path"})
        out = project_scan.scan(p, home=self.root / "nobody", **DANA)
        self.assertEqual({m["key"] for m in out["missing"]}, {"work", "owners", "decisions", "deploy", "sessions"})
        self.assertTrue(all(m["how"] for m in out["missing"]))
        self.assertIn("missing:", out["said"])

    def test_FR_STA1_AC_1_a_finished_run_an_old_plan_a_backup_copy_and_a_mirror_are_each_read_for_what_they_are(self):
        sf.write(self.run, {"specs/story_catalog.json": json.dumps({"stories": [
            {"id": "ST-1", "title": "A clerk imports a list", "acceptance_criteria": ["a", "b"]},
            {"id": "ST-2", "title": "A clerk sees the errors", "acceptance_criteria": ["c"]}]}),
            "specs/story_catalog.before-s1.json": json.dumps({"stories": [{"id": "ST-9", "title": "An old copy"}]}),
            "pipeline/checkpoint.json": json.dumps({"phases": {"0": {"status": "complete"},
                                                           "1": {"status": "complete"}}})})
        sf.write(self.main, {"demo/old-run1/specs/task_manifest.json": json.dumps({"tasks": [
            {"id": "T-901", "title": "A task of an earlier run"}]})})
        out = self.scan()
        cards = {c["code"]: c for c in organic_board.board(self.p, old=True)["cards"] if c["code"]}
        self.assertEqual((cards["ST-1"]["column"], cards["ST-1"]["criteria"]), ("done", 2))
        self.assertIn("run's checkpoint", cards["ST-1"]["status"])
        self.assertEqual(cards["T-002"]["column"], "in_progress")        # its own word still wins
        self.assertNotIn("ST-9", cards)                                   # a backup copy is never the list
        self.assertTrue(cards["T-901"]["old"])
        self.assertEqual(out["old"], 1)
        self.assertNotIn("T-901", {c["code"] for c in organic_board.board(self.p)["cards"]})
        self.assertIn("may be an old plan", out["said"])
        # a project whose folder is not here is read from Rihmasto's own mirror of it
        remote = self.factory.new_project("Remote bookings", mode="mixed", maturity="demo")
        remote.update_meta(source_kind="adopted", upstream="https://github.com/acme/bookings")
        remote.write("adopted.json", {"source": "https://github.com/acme/bookings", "source_kind": "url",
                                      "default_branch": "main"})
        sf.git(self.root, "clone", "-q", "--bare", str(self.main), str(remote.path("repo.git")))
        got = project_scan.scan(remote, home=self.root / "nobody", **DANA)
        self.assertEqual([r["label"] for r in got["roots"]], ["main (Rihmasto's copy)"])
        self.assertEqual(got["structure"]["items"], 4 + 3)
        self.assertIn("S1-2", {c["code"] for c in organic_board.board(remote)["cards"]})

    def test_FR_STA1_AC_1_a_session_keeps_only_its_open_to_dos_and_memory_says_its_next_steps(self):
        from kernel import session_work

        sess = next((self.home / ".claude" / "projects").glob("*/abc-session.jsonl"))
        todos = session_work.todos_of(sess)
        self.assertEqual([t["status"] for t in todos], ["in_progress", "pending"])     # completed left out
        steps = session_work.next_steps("# Notes\n\n## Next steps\n- Ship the device memory\n- [ ] Ask about the "
                                        "columns\n\n## Done\n- Old thing that was done\n")
        self.assertEqual([s for _, s in steps], ["Ship the device memory", "Ask about the columns"])


class BoardTest(StatusCase):
    def test_FR_STA1_AC_2_the_board_puts_each_card_in_its_column_by_its_own_word_with_its_source(self):
        b = organic_board.board(self.p)
        self.assertFalse(b["scanned"])
        self.assertIn("Scan this project", b["empty"]["how"])
        self.scan()
        b = organic_board.board(self.p)
        self.assertEqual(b["by"], "part")                                       # work in more than one folder
        cards = {c["code"]: c for c in b["cards"] if c["code"]}
        self.assertEqual({k: cards[k]["column"] for k in ("S1-1", "S1-2", "S1-3", "S1-4")},
                         {"S1-1": "done", "S1-2": "in_progress", "S1-3": "review", "S1-4": "backlog"})
        self.assertEqual(cards["S1-2"]["status"], "doing")                      # its own word kept
        self.assertTrue(cards["S1-4"]["blocked"])
        self.assertEqual(cards["S1-4"]["blocked_reason"], "waits for the data model")
        self.assertEqual(cards["S1-2"]["branches"], ["s1-2-remember-device"])   # the branch carrying its code
        self.assertEqual((cards["S1-2"]["source"]["path"], cards["S1-2"]["owner"]), ("backlog.json", "Mira"))
        self.assertTrue(cards["S1-2"]["source"]["line"])
        self.assertEqual(cards["T-002"]["part"], "run 2")                       # the part's own manifest
        self.assertEqual(cards["T-002"]["column"], "in_progress")
        self.assertEqual(cards["S1-2"]["confidence"], "high")
        kinds = {c["source"]["kind"] for c in b["cards"]} - {"commit", "rihma_proposal"}   # beside the scan's (OBD1)
        self.assertEqual(kinds, {"own", "session_todo", "agent_memory"})
        groups = {g["key"]: g for g in b["groups"]}
        self.assertEqual(groups["run 2"]["counts"], {"backlog": 1, "in_progress": 1, "review": 0, "done": 1})
        by_owner = {g["key"]: g["total"] for g in organic_board.board(self.p, "owner")["groups"]}
        self.assertEqual((by_owner["Mira"], by_owner["Olli"]), (2, 2))
        self.assertEqual(len(b["cards"]), len({(c["code"], c["title"]) for c in b["cards"]}))   # one per title

    def test_FR_STA1_AC_2_an_approved_finding_of_a_mapped_source_is_not_open_work(self):
        self.p.update_meta(source_kind="adopted")
        self.p.write("native_sources.json", {"sources": [{"id": "SRC-1", "state": "mapped", "kind": "findings"}]})
        self.p.write("native_read.json", {"at": self.clock.stamp(), "tasks": [], "findings": [
            {"id": "C-1", "title": "Bridge feels right", "status": "supported", "path": "claims.jsonl", "line": 1},
            {"id": "I-1", "title": "Stone floats", "status": "open", "severity": "high", "path": "issues.jsonl",
             "line": 3}]})
        self.scan()
        titles = {c["title"] for c in organic_board.board(self.p)["cards"] if c["source"]["kind"] == "own_source"}
        self.assertEqual(titles, {"Stone floats"})


class ScorecardAndFixTest(StatusCase):
    def test_FR_STA1_AC_3_the_status_scorecard_says_now_against_should_and_offers_the_scan_as_a_fix(self):
        other = sf.project(self.factory, self.root / "two", title="Rentals")[0]
        idea = self.factory.new_project("An idea", mode="mixed", maturity="demo")
        self.assertEqual(status_area.columns(idea), [])                         # no folder: does not apply
        row = scorecard.grid(self.factory, area="status", project=self.p.pid)["rows"][0]
        self.assertEqual(row["cells"]["scan"]["state"], "not_measured")
        self.assertEqual(row["cells"]["scan"]["fix"], status_area.FIX_ID)
        hub = {f["id"]: f for f in fixes_hub.suggest(self.factory)}
        self.assertEqual(set(hub[status_area.FIX_ID]["projects"]), {self.p.pid, other.pid})
        self.assertEqual(hub[status_area.FIX_ID]["op"], "scan_project")
        ran = []

        def run(op, pid, args, person, persona):
            ran.append((op, pid))
            return project_scan.scan(self.factory.project(pid), person=person, persona=persona, home=self.home)

        out = fixes.apply(self.factory, [status_area.FIX_ID], run=run, **DANA)
        self.assertEqual(sorted(ran), sorted([("scan_project", self.p.pid), ("scan_project", other.pid)]))
        self.assertEqual(len(out["applied"]), 2)
        self.assertNotIn(status_area.FIX_ID, {f["id"] for f in fixes_hub.suggest(self.factory)})
        cells = scorecard.grid(self.factory, area="status", project=self.p.pid)["rows"][0]["cells"]
        self.assertEqual({k: cells[k]["state"] for k in ("scan", "work", "owners", "decisions", "deploy", "sessions")},
                         dict.fromkeys(("scan", "work", "owners", "decisions", "deploy", "sessions"), "ok"))
        self.assertEqual(cells["work"]["label"], "11 open of 14")
        self.assertTrue(cells["work"]["evidence_href"].endswith("/board"))
        # a week later the picture is old: needs a look, and the fix is offered again
        self.clock.advance(days=8)
        self.assertEqual(scorecard.grid(self.factory, area="status", project=self.p.pid)["rows"][0]["cells"]["scan"]
                         ["state"], "not_measured")
        self.assertIn(status_area.FIX_ID, {f["id"] for f in fixes_hub.suggest(self.factory)})

    def test_FR_STA1_AC_3_missing_structure_is_a_gap_that_says_how(self):
        bare = self.root / "bare"
        bare.mkdir()
        (bare / "app.py").write_text("x = 1\n", encoding="utf-8")
        p = self.factory.new_project("Bare", mode="mixed", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(bare))
        p.write("adopted.json", {"source": str(bare), "source_kind": "path"})
        project_scan.scan(p, home=self.root / "nobody", **DANA)
        cells = scorecard.grid(self.factory, area="status", project=p.pid)["rows"][0]["cells"]
        self.assertEqual(cells["owners"]["state"], "gap")
        self.assertIn("CODEOWNERS", cells["owners"]["why"])
        self.assertEqual(cells["deploy"]["state"], "gap")


class HandoffTest(StatusCase):
    def test_FR_STA1_AC_4_copies_merge_an_inferred_answer_is_marked_and_a_person_links_it(self):
        for _ in range(3):
            sf.handoff(self.p, "T-002", self.clock.stamp())
            self.clock.advance(seconds=4)
        first = handoff_state.states(self.p)[0]
        self.assertEqual((first["copies"], first["current"]), (3, "copied"))
        self.clock.advance(minutes=8)
        reply = sf.agent_reply(self.p, "Round 38 committed")
        rows = handoff_state.states(self.p)
        self.assertEqual(len(rows), 1)
        h = rows[0]
        self.assertEqual((h["current"], h["inferred"], h["stale"]), ("answered", True, False))
        self.assertEqual([a["id"] for a in h["next"]][:1], ["link_reply"])
        handoff_state.link(self.p, h["handoff"], reply["id"], **DANA)
        h = handoff_state.states(self.p)[0]
        self.assertEqual((h["current"], h["inferred"]), ("answered", False))
        with self.assertRaises(ValueError):
            handoff_state.link(self.p, h["handoff"], "M-9999", **DANA)

    def test_FR_STA1_AC_4_nothing_back_is_stale_with_the_next_steps_and_a_named_reply_is_certain(self):
        sf.handoff(self.p, "T-003", self.clock.stamp())
        self.clock.advance(minutes=31)
        h = handoff_state.states(self.p)[0]
        self.assertTrue(h["stale"])
        self.assertEqual([a["id"] for a in h["next"]], ["copy_again", "launch_console", "ask_agent"])
        self.assertIn("nothing came back yet", h["said"])
        sf.agent_reply(self.p, "T-003 done, tests pass", task="T-003")
        h = handoff_state.states(self.p)[0]
        self.assertEqual((h["current"], h["inferred"], h["stale"]), ("answered", False, False))
        cell = scorecard.grid(self.factory, area="status", project=self.p.pid)["rows"][0]["cells"]["handoffs"]
        self.assertEqual(cell["state"], "ok")

    def test_FR_STA1_AC_4_a_brief_launched_live_in_the_console_is_said_launched_never_copied(self):
        console_handoff(self.p, "T-002")
        h = handoff_state.states(self.p)[0]
        self.assertEqual((h["via"], h["current"]), ("console", "copied"))     # the first step's id keeps its order
        self.assertEqual(h["steps"][0]["word"], "Launched live")
        self.assertEqual(h["via_word"], "Launched live")
        self.assertEqual(h["said"], "Handed T-002 to Claude Code: launched live.")
        self.clock.advance(minutes=31)
        h = handoff_state.states(self.p)[0]
        self.assertTrue(h["stale"])
        self.assertIn("nothing came back yet since launched live", h["said"])
        labels = [a["label"] for a in h["next"]]
        self.assertNotIn("Copy the brief again", labels)
        self.assertNotIn("Launch it in the Console", labels)
        self.assertEqual([a["id"] for a in h["next"]], ["open_console", "ask_agent"])
        self.assertEqual(h["next"][0]["href"], f"#/p/{self.p.pid}/console")
        sf.handoff(self.p, "T-003", self.clock.stamp())                       # a copied brief is still "Copied"
        self.assertEqual(handoff_state.states(self.p)[0]["steps"][0]["word"], "Copied")


class StubModels(http.server.BaseHTTPRequestHandler):
    def do_GET(self):  # noqa: N802
        if self.headers.get("Authorization") != "Bearer good-key":
            self.send_response(401)
            self.end_headers()
            self.wfile.write(b'{"error":"bad key"}')
            return
        ids = ["qwen/qwen3-32b", "z-ai/glm-4.6", "qwen/qwen3-8b"]
        body = json.dumps({"data": [{"id": i} for i in ids]}).encode()
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.end_headers()
        self.wfile.write(body)

    def log_message(self, *a):
        pass


class PresetTest(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        isolated_routing(self, self.tmp)   # a preset writes the overlay: here, never the shared "no overlay" file
        self.enterContext(mock.patch.dict(os.environ, {"RIHMASTO_SECRETS_FILE": str(self.tmp / "secrets.json")}))
        self.srv = http.server.HTTPServer(("127.0.0.1", 0), StubModels)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.addCleanup(self.srv.shutdown)
        self.base = f"http://127.0.0.1:{self.srv.server_port}/v1"

    def test_FR_STA1_AC_5_find_models_lists_the_endpoints_models_and_never_echoes_the_key(self):
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "good-key"}):
            got = models_presets.list_models("openrouter", self.factory, base_url=self.base)
        self.assertTrue(got["ok"], got)
        self.assertEqual(got["models"], ["qwen/qwen3-32b", "qwen/qwen3-8b", "z-ai/glm-4.6"])
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": "wrong-key-123"}):
            bad = models_presets.list_models("openrouter", self.factory, base_url=self.base)
        self.assertEqual(bad["error"], "the key was refused")
        self.assertNotIn("wrong-key-123", json.dumps(bad))
        with mock.patch.dict(os.environ, {"OPENROUTER_API_KEY": ""}):
            none = models_presets.list_models("openrouter", self.factory, base_url=self.base)
        self.assertIn("OPENROUTER_API_KEY", none["error"])
        gone = models_presets.list_models("llama_cpp", self.factory, base_url="http://127.0.0.1:9/v1", timeout=1)
        self.assertIn("not reachable", gone["error"])

    def test_FR_STA1_AC_5_a_preset_for_every_role_keeps_the_verifier_on_another_family(self):
        routing = lanes.read_routing() or {}
        main, other = models_presets.choose(models_presets.preset("openrouter"), ["qwen/qwen3-32b", "qwen/qwen3-8b",
                                                                                 "deepseek/v3"], routing)
        self.assertEqual((main, other), ("qwen/qwen3-32b", "deepseek/v3"))   # its own second model is not offered
        out = models_presets.apply(self.factory, "openrouter", **DANA)
        self.assertEqual(out["roles"]["builder"], "qwen/qwen3-32b")
        self.assertEqual(out["roles"]["verifier"], "z-ai/glm-4.6")
        merged = lanes.read_routing()
        fam = {r: merged["models"][merged["roles"][r]["model"]]["family"] for r in ("builder", "verifier")}
        self.assertNotEqual(fam["builder"], fam["verifier"])
        self.assertTrue(all("openrouter.ai" in merged["endpoints"][merged["roles"][r]["endpoint"]]["url"]
                            for r in merged["roles"]))
        from kernel.learn import factory_project

        rec = factory_project(self.factory).ledger().of_kind("models_preset_applied")[-1]["event"]["payload"]
        self.assertEqual((rec["preset"], rec["host"], rec["person"]), ("openrouter", "openrouter.ai", "Dana Example"))
        local = models_presets.apply(self.factory, "llama_cpp", **DANA)       # one model there: the verifier keeps
        self.assertEqual(local["kept"], ["holdout_author", "verifier"])
        self.assertIn("kept what they had", local["said"])

    def test_FR_STA1_AC_5_the_gpu_machine_preset_uses_the_machines_address(self):
        self.assertEqual(models_presets.preset("gpu_machine", self.factory)["base_url"], "http://gpu:8080/v1")
        machines.add(self.factory, {"name": "gpu", "reach": "ssh", "address": "me@100.64.0.7"}, **DANA)
        self.assertEqual(models_presets.preset("gpu_machine", self.factory)["base_url"], "http://100.64.0.7:8080/v1")


class ChatTest(StatusCase):
    def ask(self, question, project=None):
        return status_chat.answer(self.factory, question, project, "developer")

    def test_FR_STA1_AC_6_ask_rihma_scans_says_the_status_the_board_and_the_hand_offs_from_the_records(self):
        out = self.ask("scan Bookings")
        self.assertEqual(out["propose"][0]["args"]["op"], "scan_project")
        self.assertEqual(out["propose"][0]["project"], self.p.pid)
        self.assertIn("Nothing is written into its folders", out["answer"])
        never = self.ask("what's the status of this project?", self.p)
        self.assertIn("never scanned", never["answer"])
        self.assertEqual(never["propose"][0]["args"]["op"], "scan_project")
        self.scan()
        said = self.ask("What's the status of this project?", self.p)
        self.assertIn("2 folders read", said["answer"])
        self.assertIn("run 2", said["answer"])
        self.assertEqual(said["propose"], [])
        board = self.ask("what is in progress on the board?", self.p)
        self.assertIn("4 in progress", board["answer"])
        self.assertIn("S1-2 Remember the device", board["answer"])
        sf.handoff(self.p, "T-002", self.clock.stamp())
        ho = self.ask("did my hand-off work?", self.p)
        self.assertIn("Copied", ho["answer"])
        self.assertIsNone(self.ask("how many tests failed?", self.p))

    def test_FR_STA1_AC_6_hand_off_questions_in_other_words_get_the_hand_off_answer_for_the_task_named(self):
        from kernel import assistant

        self.assertIsNone(self.ask("is T-002 done?", self.p))       # no hand-off yet: not the hand-off answer's
        console_handoff(self.p, "T-002")
        self.clock.advance(minutes=2)
        sf.handoff(self.p, "T-003", self.clock.stamp(), to="codex")
        for q in ("did Claude Code pick up T-002?", "has Claude Code answered?", "is the agent working on T-002?",
                  "what happened to my hand-off?", "status of the handoff", "did the brief reach the agent?",
                  "what did Claude Code do with T-002?", "is T-002 done?"):
            out = assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid)
            self.assertEqual(out["by"], "rule", q)
            self.assertIn("Handed T-002 to Claude Code: launched live", out["answer"], q)
            if "T-002" in q or "Claude Code" in q:          # narrowed to the task or agent named
                self.assertNotIn("T-003", out["answer"], q)
        both = assistant.ask(self.factory, "what happened to my hand-off?", persona="developer",
                             project_id=self.p.pid)
        self.assertIn("Handed T-003 to", both["answer"])

    def test_FR_STA1_AC_6_questions_of_an_agent_or_a_task_never_handed_off_are_not_the_hand_off_answer(self):
        from kernel import assistant

        sf.handoff(self.p, "T-003", self.clock.stamp())                       # one hand-off: T-003 to Claude Code
        for q in ("is codex working?", "is cursor working?", "is Claude Code working?", "has claude code started?",
                  "is t-002 done?", "has the agent got access to the repo?", "what did Claude Code do with my files?"):
            self.assertIsNone(self.ask(q, self.p), q)                         # M-275: not the hand-off's question
            out = assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid)
            self.assertNotIn("Handed T-003", out["answer"], q)
        for q in ("is t-003 done?", "did claude code pick up T-003?", "has Claude Code answered?",
                  "is the agent working on t-003?", "what did Claude Code do with it?"):
            self.assertIn("Handed T-003 to Claude Code", self.ask(q, self.p)["answer"], q)

    def test_FR_ASK1_AC_13_whats_on_the_board_without_an_apostrophe_proposes_the_scan(self):
        from kernel import assistant

        for q in ("what's on the board", "whats on the board", "Whats on the board?"):
            out = assistant.ask(self.factory, q, persona="developer", project_id=self.p.pid, view="board")
            self.assertIn("scan_project", [p["args"]["op"] for p in out["propose"]], q)

    def test_FR_STA1_AC_6_ask_rihma_proposes_a_model_preset_for_every_role(self):
        out = self.ask("use OpenRouter for every role")
        p = out["propose"][0]
        self.assertEqual((p["args"]["op"], p["args"]["preset"]), ("set_models_preset", "openrouter"))
        self.assertIn("verifier: z-ai/glm-4.6", out["answer"])
        self.assertEqual(out["navigate"]["control"], "models_preset_all")
        self.assertIn("Name the preset", self.ask("switch the models to something else")["answer"])
