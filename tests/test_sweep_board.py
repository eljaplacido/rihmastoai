"""The board sweep (2026-12-01): the Board, Swarm, Decide and Feedback said truly on an owner's real home.

Every case runs over invented repositories and records (tests/native_fixture.py helpers); nothing here reads a real
project. Each test names the criterion it checks.
"""

import datetime as dt
import json
import os
import shutil
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import native_fixture as fx  # noqa: E402
from factory_fakes import FixedClock  # noqa: E402

from kernel.store import Factory  # noqa: E402

WHO = {"person": "Aino Example", "persona": "developer"}


def lines(*rows):
    return "\n".join(json.dumps(r) for r in rows) + "\n"


class _Home(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="gf-sweep-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.factory = Factory(self.tmp / "home", clock=FixedClock())

    def attached(self, files: dict, name: str = "Ledger app"):
        from kernel.attach import attach

        root = self.tmp / name.lower().replace(" ", "-")
        root.mkdir(parents=True)
        fx.git(root, "init", "-q", "-b", "main")
        fx.write(root, {"README.md": f"# {name}\n", **files})
        fx.git(root, "add", "-A")
        fx.git(root, "commit", "-q", "-m", "First", when="2026-11-20T10:00:00+00:00")
        return attach(self.factory, name, repo=root, **WHO)


class OwnFindingsTest(_Home):
    """SW-board-1: one rule says what is open; a source with no status is not open work."""

    def test_FR_SRC2_AC_10_one_open_rule_and_records_with_no_status_are_not_open(self):
        from kernel import devboard, finding_state, native_apply, native_guide, native_readers, native_sources
        from kernel import project_scan

        p = self.attached({
            "evidence/claims.jsonl": lines({"id": "CL-1", "title": "Saves work", "status": "supported"},
                                           {"id": "CL-2", "title": "Old claim", "status": "superseded"},
                                           {"id": "CL-3", "title": "Loads fast", "status": "open"}),
            "evidence/issues.jsonl": lines({"id": "I-1", "title": "Crash on save", "status": "open", "rev": 1},
                                           {"id": "I-1", "title": "Crash on save", "status": "fixed", "rev": 2},
                                           {"id": "I-2", "title": "Slow load", "status": "open"}),
            "evidence/changes.jsonl": lines({"by": "a", "date": "2026-11-01", "files": ["x"], "why": "a rule changed"},
                                            {"by": "b", "date": "2026-11-02", "files": ["y"], "why": "another"})})
        for glob in ("evidence/claims.jsonl", "evidence/issues.jsonl", "evidence/changes.jsonl"):
            native_sources.map_source(p, spec={"kind": "findings", "adapter": "jsonl", "glob": glob}, **WHO)
        rows = native_readers.jsonl(lines({"by": "a", "why": "x"}), "c.jsonl")
        self.assertEqual(rows[0]["status"], finding_state.NO_STATUS)
        health = native_guide.health_findings(p)
        self.assertEqual(sorted(f["id"] for f in health["findings"]), ["CL-3", "I-2"])
        self.assertEqual(health["open"], 2)
        self.assertIn("2 in evidence/changes.jsonl", health["no_status"])
        board = [c["id"] for c in devboard._native_cards(p) if c["kind"] == "finding"]
        self.assertEqual(sorted(board), ["CL-3", "I-2"])
        scan = [c["code"] for c in project_scan._native_cards(p, dt.datetime.now(dt.timezone.utc))
                if c.get("item_kind") == "finding" and c["column"] == "backlog"]
        self.assertEqual(sorted(scan), ["CL-3", "I-2"])
        last = native_sources.latest_read(p)
        self.assertEqual(native_apply._native(native_sources.active(p), last, {"line": ""})["open_findings"], 2)


class TrackerFolderTest(_Home):
    """SW-board-4: a tracker kept in a dot-folder (.beads) reaches the organic Board."""

    def test_FR_STA1_AC_8_an_in_repo_tracker_in_a_dot_folder_is_read_as_work(self):
        from kernel import work_structures

        root = self.tmp / "tracked"
        fx.write(root, {"README.md": "# Tracked\n", ".beads/issues.jsonl": lines(
            {"id": "bd-1", "title": "Wire the queue", "status": "open", "issue_type": "task"},
            {"id": "bd-2", "title": "Retry failed jobs", "status": "in_progress", "issue_type": "task"},
            {"id": "bd-3", "title": "First page", "status": "closed", "issue_type": "task"}),
            ".secret/tasks.json": json.dumps({"tasks": [{"id": "X-1", "title": "never read", "status": "open"}]})})
        got = work_structures.detect(root)
        by = {i["code"] or i["title"]: i["column"] for i in got["items"]}
        self.assertEqual(by, {"bd-1": "backlog", "bd-2": "in_progress", "bd-3": "done"}, got["items"])
        self.assertTrue(all(i["path"] == ".beads/issues.jsonl" for i in got["items"]))


class ScanSaysRecentWorkTest(_Home):
    """SW-board-2: a scan finds root hand-over notes, reads the sessions of the folder above that touched the
    project, takes Pending lines as next steps, puts lately closed findings in Done and says why sessions gave
    nothing."""

    def test_FR_STA1_AC_9_a_scan_finds_handovers_parent_sessions_pending_steps_and_recent_done_work(self):

        from kernel import project_origin, project_scan

        project_origin.clear_cache()
        main = self.tmp / "work" / "bookings"
        main.mkdir(parents=True)
        fx.git(main, "init", "-q", "-b", "main")
        fx.write(main, {"README.md": "# Bookings\n", "HANDOVER.md": "# Hand-over\n\nWhere we are.\n",
                        "src/app.py": "x = 1\n"})
        fx.git(main, "add", "-A")
        fx.git(main, "commit", "-q", "-m", "first", when="2026-11-20T10:00:00+00:00")
        p = self.factory.new_project("Bookings", mode="mixed", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(main))
        p.write("adopted.json", {"source": str(main), "source_kind": "path", "default_branch": "main"})
        home = self.tmp / "person"
        above = self.tmp / "work"
        enc = "".join(c if c.isalnum() else "-" for c in str(above))
        d = home / ".claude" / "projects" / enc
        (d / "memory").mkdir(parents=True)

        def session(name, touched):
            rows = [{"type": "user", "cwd": str(above), "message": {"role": "user", "content": "go"}},
                    {"type": "assistant", "cwd": str(above), "message": {"role": "assistant", "content": [
                        {"type": "tool_use", "name": "Edit", "input": {"file_path": str(touched)}}]}}]
            (d / f"{name}.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")

        session("s-bookings", main / "src" / "app.py")
        (d / "memory" / "deploy.md").write_text("# Deploy\n\n- **Pending:** the owner confirms the sandbox URL\n",
                                                encoding="utf-8")
        out = project_scan.scan(p, home=home, **WHO)
        self.assertNotIn("decisions", {m["key"] for m in out["missing"]})          # the root HANDOVER.md counts
        self.assertEqual(out["structure"]["decisions"][0]["handovers"], ["HANDOVER.md"])
        self.assertEqual((out["sessions"]["found"], out["sessions"]["steps"]), (1, 1))
        steps = [c for c in project_scan.latest(p)["cards"] if c["source"]["kind"] == "agent_memory"]
        self.assertEqual(steps[0]["title"], "the owner confirms the sandbox URL")
        # a memory note of another project's session in the same folder above never reaches this Board
        (d / "memory" / "other.md").write_text("---\nmetadata:\n  originSessionId: s-other-project\n---\n"
                                               "- **Pending:** the other project's sandbox URL\n", encoding="utf-8")
        (d / "memory" / "ours.md").write_text("---\nmetadata:\n  originSessionId: s-bookings\n---\n"
                                              "- **Pending:** the bookings release note\n", encoding="utf-8")
        project_scan.scan(p, home=home, **WHO)
        steps = {c["title"] for c in project_scan.latest(p)["cards"] if c["source"]["kind"] == "agent_memory"}
        self.assertIn("the bookings release note", steps)
        self.assertNotIn("the other project's sandbox URL", steps)
        (d / "memory" / "other.md").unlink()
        (d / "memory" / "ours.md").unlink()
        # a session above that touched nothing of the project is not read, and the scan says why nothing was taken
        (d / "memory" / "deploy.md").unlink()
        (d / "s-bookings.jsonl").unlink()
        session("s-other", self.tmp / "work" / "elsewhere" / "x.py")
        out = project_scan.scan(p, home=home, **WHO)
        how = next(m["how"] for m in out["missing"] if m["key"] == "sessions")
        self.assertIn("none of its sessions touched the project's files", how)

    def test_FR_STA1_AC_9_findings_closed_within_the_window_are_done_cards_with_when(self):
        from kernel import native_sources, project_scan

        p = self.attached({"evidence/issues.jsonl": lines(
            {"id": "I-1", "title": "Crash on save", "status": "open"},
            {"id": "I-2", "title": "Slow load", "status": "open"},
            {"id": "I-3", "title": "Old bug", "status": "fixed", "fixed_at": "2026-06-01T10:00:00Z"})})
        root = self.tmp / "ledger-app"
        fx.write(root, {"evidence/issues.jsonl": lines(
            {"id": "I-1", "title": "Crash on save", "status": "open"},
            {"id": "I-2", "title": "Slow load", "status": "open"},
            {"id": "I-3", "title": "Old bug", "status": "fixed", "fixed_at": "2026-06-01T10:00:00Z"},
            {"id": "I-2", "title": "Slow load", "status": "fixed"})})
        fx.git(root, "add", "-A")
        fx.git(root, "commit", "-q", "-m", "I-2 fixed", when="2026-11-28T10:00:00+00:00")
        native_sources.map_source(p, spec={"kind": "findings", "adapter": "jsonl", "glob": "evidence/issues.jsonl"},
                                  **WHO)
        now = dt.datetime(2026, 11, 30, 12, tzinfo=dt.UTC)
        cards = {c["code"]: c for c in project_scan._native_cards(p, now)}
        self.assertEqual(cards["I-1"]["column"], "backlog")
        self.assertEqual((cards["I-2"]["column"], cards["I-2"]["status"]), ("done", "fixed"))
        self.assertTrue(cards["I-2"]["at"].startswith("2026-11-28"))                 # when its fixed line was written
        self.assertNotIn("I-3", cards)                                                # closed long before the window


PARTS = ("ledger_store", "intake_parser", "gate_verifier", "release_canary", "feedback_triage", "cockpit_views",
         "workspace_guard", "phase_machine", "envelope_builder", "contract_hasher", "signal_router", "price_meter")
BUILT_PLAN = "# Tasks\n\n" + "".join(f"- [ ] The {p.split('_')[0]} {p.split('_')[1]} keeps its records\n"
                                     for p in PARTS)


class OrganicBoardTest(_Home):
    """FB-0020: the Board shows organic current work; an old plan that is already built is an old plan."""

    def repo(self, name):
        root = self.tmp / name
        root.mkdir()
        fx.git(root, "init", "-q", "-b", "main")
        return root

    def scan_of(self, root):
        from kernel import organic_board, project_origin, project_scan

        project_origin.clear_cache()
        p = self.factory.new_project(root.name.title(), mode="mixed", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(root))
        p.write("adopted.json", {"source": str(root), "source_kind": "path", "default_branch": "main"})
        project_scan.scan(p, home=self.tmp / "nobody", **WHO)
        return {c["source"]["path"]: c for c in organic_board.board(p, old=True)["cards"]}

    def test_FR_STA1_AC_10_an_old_built_plan_is_an_old_plan_and_current_work_stays_on_the_board(self):
        # an exported copy: the plan came in one commit with the code it names, and ticks none of its items
        imported = self.repo("imported")
        fx.write(imported, {"specs/001-initial/tasks.md": BUILT_PLAN,
                            **{f"src/{p}.py": "x = 1\n" for p in PARTS}})
        fx.git(imported, "add", "-A")
        fx.git(imported, "commit", "-q", "-m", "Import", when="2026-11-27T10:00:00+00:00")
        card = self.scan_of(imported)["specs/001-initial/tasks.md"]
        self.assertTrue(card["old"])
        self.assertIn("likely built", card["old_why"])
        # a new plan written after the code is current work, though its items name the same parts
        fresh = self.repo("fresh")
        fx.write(fresh, {f"src/{p}.py": "x = 1\n" for p in PARTS})
        fx.git(fresh, "add", "-A")
        fx.git(fresh, "commit", "-q", "-m", "Code", when="2026-11-20T10:00:00+00:00")
        fx.write(fresh, {"TASKS.md": BUILT_PLAN, ".beads/issues.jsonl": lines(
            {"id": "bd-1", "title": "An old open issue", "status": "open"})})
        fx.git(fresh, "add", "-A")
        fx.git(fresh, "commit", "-q", "-m", "Plan", when="2026-08-01T10:00:00+00:00")
        fx.write(fresh, {"src/ledger_store.py": "x = 2\n"})
        fx.git(fresh, "add", "-A")
        fx.git(fresh, "commit", "-q", "-m", "Later work", when="2026-11-28T10:00:00+00:00")
        cards = self.scan_of(fresh)
        self.assertFalse(cards[".beads/issues.jsonl"]["old"])             # an open issue stays open, however old
        self.assertTrue(cards["TASKS.md"]["old"])                           # far older than the latest commit
        self.assertIn("days before the folder's latest commit", cards["TASKS.md"]["old_why"])
        fx.git(fresh, "commit", "-q", "--allow-empty", "-m", "noop", when="2026-11-29T10:00:00+00:00")
        fx.write(fresh, {"TASKS.md": BUILT_PLAN + "- [ ] One more thing to do\n"})
        fx.git(fresh, "add", "-A")
        fx.git(fresh, "commit", "-q", "-m", "Plan again", when="2026-11-30T10:00:00+00:00")
        self.assertFalse(self.scan_of(fresh)["TASKS.md"]["old"])            # changed lately: current work


from test_swarm import SID, SwarmCase  # noqa: E402


class OneSessionSourceTest(SwarmCase):
    """SW-swarm-1: the Board, the Trace, the briefing, the live map and Ask read the sessions the Swarm reads."""

    def test_FR_SWM1_AC_10_every_view_counts_the_sessions_the_swarm_sees_in_parts_and_the_folder_above(self):
        from kernel import agent_sessions, devask, devbrief, devtrace, mycelium

        self.session(self.part, "9c9c9c9c-0000-4000-8000-000000000001", minutes_ago=5)
        self.session(self.work, "7d7d7d7d-0000-4000-8000-000000000002", touched=[self.main / "app.py"])
        agent_sessions.clear_cache()
        seen = len(agent_sessions.sessions(self.p)["sessions"])
        self.assertEqual(seen, 2)
        items = [i for i in devtrace.trace(self.p, window="7d")["items"] if i["source"] == "local_agent"]
        self.assertEqual(len(items), seen)
        self.assertEqual(devbrief.briefing(self.p, person="Aino", persona="developer")["by_harness"],
                         {"claude-code": seen})
        nodes = mycelium._soil_agents(self.p, self.p.pid)
        self.assertNotEqual(nodes[0]["sub"], "No local trace found")
        said = devask.answer(self.factory, self.p, "what did the agents do this week?")["answer"]
        self.assertIn(f"claude-code {seen}", said)
        self.assertNotIn("No agent worked", said)


class PostedJsonTest(_Home):
    """SW-board-7: an agent's JSON post reads as words in the Board's latest sessions, never raw JSON."""

    def test_FR_DEV1_AC_7_a_json_post_is_said_by_its_title_and_counts_with_its_message(self):
        from kernel import agent_channel as ch
        from kernel import devbrief

        p = self.attached({})
        payload = {"title": "Audit, revision 0123abcd", "findings": [
            {"severity": "critical", "title": "a"}, {"severity": "high", "title": "b"},
            {"severity": "high", "title": "c"}, {"severity": "medium", "title": "d"},
            {"severity": "low", "title": "e"}]}
        m = ch.post(p, author=ch.agent("claude-code", "Aino Example", "developer", "claude-code"), kind="progress",
                    text=json.dumps(payload))
        said = [s["what"] for s in devbrief.briefing(p, person="Aino Example", persona="developer")["sessions"]]
        self.assertIn(f"Audit, revision 0123abcd: 5 findings (1 critical, 2 high, 1 medium, 1 low) (the full message: "
                      f"{m['id']})", said)                      # every level, the worst first
        self.assertFalse(any(w.startswith("{") for w in said))


class SuiteSaidOnceTest(_Home):
    """SW-board-5: the briefing, Health and Ask say the latest scheduled Test suite run, not an older picture."""

    def test_FR_HLT1_AC_11_a_measured_suite_run_is_said_in_the_briefing_and_status_instead_of_the_baseline(self):
        from kernel import assess_cards, assess_headline, status, suite_latest

        p = self.factory.new_project("Game", mode="mixed", maturity="demo")
        p.update_meta(source_kind="adopted", upstream=str(self.tmp))
        p.write("baseline.json", {"verdict": "failed", "runs": [{"counts": {"errors": 2}}]})
        view = {"latest": {"checks": [{"key": "maintenance.tests_measured", "verdict": "not measured",
                                       "reason": "no runner"}]}, "runner": None, "priority": []}
        self.assertIn("not measured by Rihmasto yet", assess_headline.headline(view)["gaps"])
        self.assertIn("could not run at the baseline", status.failed_baseline(p))
        p.write("checks/results.json", {"tests": [{"verdict": "failed", "at": "2026-11-30T19:21:16Z",
                                                   "via": "schedule", "evidence": ["$ python -m pytest -q",
                                                   "17 failed, 581 passed, 9 skipped in 240.08s"]}]})
        view["suite"] = suite_latest.latest(p)
        said = "the latest scheduled Test suite run failed (17 failed, 581 passed) at 2026-11-30 19:21 UTC"
        head = assess_headline.headline(view)
        self.assertIn(said, head["gaps"])
        self.assertNotIn("not measured by Rihmasto yet", head["gaps"])
        self.assertNotIn("map_runner", [s["do"] for s in head["next"]])
        self.assertTrue(status.failed_baseline(p).startswith(said))
        self.assertEqual(assess_cards.view(p)["suite"]["counts"], "17 failed, 581 passed")
        # a baseline taken after that run is the newer picture: the status says the baseline, never "older"
        errs = [{"counts": {"errors": 2}}]
        p.write("baseline.json", {"verdict": "failed", "at": "2026-12-01T09:00:00Z", "runs": errs})
        self.assertIn("could not run at the baseline", status.failed_baseline(p))
        p.write("baseline.json", {"verdict": "failed", "at": "2026-11-29T09:00:00Z", "runs": errs})
        self.assertTrue(status.failed_baseline(p).startswith(said))
        p.write("checks/results.json", {"tests": [{"verdict": "passed", "at": "2026-12-01T08:00:00Z",
                                                   "via": "schedule", "evidence": ["40 passed"]}]})
        self.assertEqual(status.failed_baseline(p), "")


class OneHoldingRuleTest(_Home):
    """SW-decide-1: Decide and Track use one rule for what holds work up."""

    def test_FR_AP3_AC_6_a_road_card_holds_the_run_in_track_only_when_decide_says_it_blocks(self):
        from kernel import decide_queue, track
        from kernel.canon import Canon
        from kernel.store import FixedClock as Clock

        p = self.factory.new_project("Shop", mode="mixed", maturity="demo")
        canon = Canon(p)
        infra = canon.card("road", "Open egress to the payment host", body="an IT change")      # not blocking
        self.factory.clock = Clock("2026-11-28T12:00:00Z")                                     # five days later
        p = self.factory.project(p.pid)

        def track_cards():
            return [c["card"] for c in track.blocking(p)["cards"]]

        def decide_blocks(card):
            return decide_queue._card_cause(card) not in ("other", "change", "question_open")

        self.assertEqual(track_cards(), [])
        self.assertFalse(decide_blocks(infra))
        self.assertFalse(any(r["key"] == "blocking" for r in track.track(p)["reasons"]))
        held = Canon(p).card("road", "The release road is not configured", blocking=True)
        self.assertEqual(track_cards(), [held["id"]])
        self.assertTrue(decide_blocks(held))


class FeedbackKeepsTheQuestionTest(_Home):
    """SW-feedback-2: feedback on an answer keeps the question, the route and the project."""

    def test_FR_FBL1_AC_5_feedback_on_an_answer_keeps_what_was_asked_where_and_groups_by_question(self):
        from kernel import feedback, feedback_loop

        p = self.factory.new_project("Translator", mode="mixed", maturity="demo")
        canned = "People in the loop shows who decides what"
        one = feedback.give(self.factory, kind="wrong", project=p.pid, words="it did not answer",
                            where={"view": "assistant", "text": canned, "question": "any security problems?",
                                   "route": f"#/p/{p.pid}/overview"}, **WHO)
        two = feedback.give(self.factory, kind="wrong", project=p.pid, words="not this either",
                            where={"view": "assistant", "text": canned, "question": "who deploys it?",
                                   "route": f"#/p/{p.pid}/overview"}, **WHO)
        self.assertEqual(one["where"]["question"], "any security problems?")
        self.assertEqual(one["where"]["route"], f"#/p/{p.pid}/overview")
        self.assertEqual(one["project"], p.pid)
        self.assertNotEqual(one["key"], two["key"])            # two questions, one canned answer: not one group
        row = next(r for r in feedback_loop.items(self.factory) if r["id"] == one["id"])
        self.assertEqual(row["where"]["question"], "any security problems?")
        js = (Path(__file__).parent.parent / "cockpit" / "static" / "assistant.js").read_text(encoding="utf-8")
        self.assertIn("question: String((item.asked || {}).question", js)
        self.assertIn("asked: { project: job.project, view: job.view, question: job.q }", js)


class FeedbackFromCommitsTest(_Home):
    """SW-feedback-1: an item a commit names reads fixed in that commit and live here, until a person says else."""

    def test_FR_FBL1_AC_4_items_named_by_commits_read_fixed_and_live_and_stray_controls_are_said_as_escapes(self):
        from unittest import mock

        from kernel import feedback_commits, feedback_loop

        code = self.tmp / "cockpit-code"
        code.mkdir()
        fx.git(code, "init", "-q", "-b", "main")
        fx.write(code, {"a.py": "x = 1\n"})
        fx.git(code, "add", "-A")
        fx.git(code, "commit", "-q", "-m", "Health by cause (FR-HLT1, FB-0001)", when="2026-11-29T10:00:00+00:00")
        fx.write(code, {"b.py": "y = 1\n"})                 # made before FB-0002 was given here: another home's FB-0002
        fx.git(code, "add", "-A")
        fx.git(code, "commit", "-q", "-m", "Vault path (FB-0002)", when="2026-11-01T10:00:00+00:00")
        one = feedback_loop.report(self.factory, words="Health says nothing useful", **WHO)
        two = feedback_loop.report(self.factory, words="The vault is at C:\\dev\vault", **WHO)   # \v: a control char
        self.assertEqual(two["words"], "The vault is at C:\\dev\\vault")      # said as the escape it came from
        from kernel.kept_answers import head

        with mock.patch.object(feedback_loop, "REPO_ROOT", code), \
                mock.patch.object(feedback_loop, "STARTED", head(code)):     # the cockpit started on this code
            feedback_commits._cache.clear()
            rows = {r["id"]: r for r in feedback_loop.items(self.factory)}
            self.assertEqual(rows[one["id"]]["state"], "fixed")
            fix = rows[one["id"]]["fix"]
            self.assertEqual((fix["confirmed"], fix["summary"]), (False, "Health by cause (FR-HLT1, FB-0001)"))
            self.assertTrue(rows[one["id"]]["live"])
            self.assertIn("from its commit message, not confirmed yet", feedback_loop.said(rows[one["id"]]))
            self.assertEqual(rows[two["id"]]["state"], "received")
            self.assertEqual(feedback_loop.counts(self.factory)["live"], 1)
            # a person who moves it on after the commit has the last word
            self.factory.clock = FixedClock("2026-11-30T12:00:00Z")
            feedback_loop.update(self.factory, one["id"], state="being fixed", by="Aino Example")
            self.assertEqual(next(r for r in feedback_loop.items(self.factory) if r["id"] == one["id"])["state"],
                             "being fixed")


class AcceptedNotAppliedTest(_Home):
    """SW-board-6: an accepted change that changed nothing is said as not applied, and its hand-off leaves In
    progress when its run ends."""

    def test_FR_BRG1_AC_5_an_accepted_change_not_applied_blocks_its_hand_off_with_next_steps(self):
        from unittest import mock

        from kernel import agent_channel as ch
        from kernel import change_outcome, devboard
        from kernel.canon import Canon

        p = self.factory.new_project("Agents", mode="mixed", maturity="demo")
        canon = Canon(p)
        change = canon.card("change", "Turn on the audit log")
        canon.decide(change["id"], "accept", person="Aino Example", persona="business_owner")
        msg = ch.post(p, author=ch.person("Aino Example", "developer"), kind="handoff", text="Run it with Gnomon")
        p.log("agent_handoff", {"to": "gnomon", "via": "run", "person": "Aino Example", "persona": "developer",
                                "change": None, "filed": change["id"], "runner": "gnomon", "message": msg["id"]})

        def lane():
            return next(c for c in devboard.board(p)["cards"] if c["id"] == msg["id"])

        self.assertEqual(lane()["lane"], "planned")                    # accepted, no run yet: the next run builds it
        with mock.patch("kernel.change.apply_change", side_effect=ValueError(f"the amendment for {change['id']} "
                                                                              "changed nothing")):
            for _ in range(2):                                         # every run tries again; the ledger says it once
                change_outcome.apply_accepted(p, None, [])
        self.assertEqual(len(p.ledger().of_kind("change_not_applied")), 1)
        card = lane()
        self.assertEqual(card["lane"], "blocked")
        self.assertIn("accepted but not applied: the amendment", card["why"])
        self.assertIn("hand it to a coding agent", card["why"])
        self.assertTrue(change_outcome.said(p, change["id"]).startswith("accepted, not applied"))
        p.log("change_applied", {"card": change["id"], "class": "change_request", "changed": ["R-1"]})
        self.assertEqual(lane()["lane"], "planned")
        p.log("confidential_refused", {"where": "console", "hosted": [], "guide": "docs/guides/local-models.md"})
        self.assertEqual(lane()["lane"], "planned")                    # the console refused, not the run
        p.log("confidential_refused", {"where": "build", "hosted": [], "guide": "docs/guides/local-models.md"})
        card = lane()
        self.assertEqual(card["lane"], "blocked")                     # the run after it ended refused: not In progress
        self.assertIn("route that role to a model on this machine", card["why"])
        p.log("cell_ran", {"task": "T-001", "requirements": ["R-1"]})  # a later run built it: no longer blocked
        card = lane()
        self.assertEqual(card["lane"], "review")
        self.assertIn("built it", card["why"])


class HandOffTakenTest(SwarmCase):
    """FB-0024: after a brief is copied, the Board and the Swarm say whether an agent took it up, from its session."""

    def test_FR_STA1_AC_11_a_copied_brief_is_taken_up_by_the_session_that_holds_it_on_the_board_and_the_swarm(self):
        import status_fakes as sf

        from kernel import agent_sessions, handoff_state, swarm_tracker
        from kernel.store import FixedClock as Clock

        copied = self.now - dt.timedelta(minutes=90)
        self.factory.clock = Clock(copied.strftime("%Y-%m-%dT%H:%M:%SZ"))
        p = self.factory.project(self.p.pid)
        sf.handoff(p, "T-001", copied.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory.clock = self.clock
        p = self.factory.project(self.p.pid)

        def both():
            agent_sessions.clear_cache()
            board = handoff_state.states(p)[0]
            return board, swarm_tracker.handoffs(p, self.clock.stamp())[0]

        board, swarm = both()
        self.assertEqual((board["current"], swarm["state"]), ("copied", "copied"))    # no session yet
        path = self.session(self.main, SID, minutes_ago=1, started_hours_ago=1)
        board, swarm = both()
        self.assertEqual(board["current"], "working")
        picked = next(s for s in board["steps"] if s["id"] == "picked_up")
        self.assertTrue(picked["inferred"])                                         # started after it, says nothing
        self.assertIn("inferred", board["said"])
        self.assertEqual(swarm["state"], "picked up")
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines()]
        rows[0]["message"]["content"] = f"# Hand-off: Shop (`{p.pid}`)\n\nGoverned in Rihmasto: stage 1."
        path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
        os.utime(path, ((self.now - dt.timedelta(minutes=1)).timestamp(),) * 2)
        board, swarm = both()
        picked = next(s for s in board["steps"] if s["id"] == "picked_up")
        self.assertFalse(picked["inferred"])
        self.assertIn("took the brief: a prompt there holds its heading", picked["evidence"])
        self.assertIn("took the brief", swarm["steps"][1]["said"])
        self.assertTrue(swarm["steps"][1]["done"])
