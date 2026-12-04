"""Ask Rihma answers state questions from the records with a next step, in English and Finnish alike, and a request
to do something gets a confirmable proposal by rule that does it when confirmed (FR-ASK1).

The fixtures are generic: an attached shop repository with a secret-shaped value, a failed job log, and projects made
in a temporary home. Nothing here names a real project.
"""

from __future__ import annotations

import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import PERSON, attached, git_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_itdata import ItDataTestCase  # noqa: E402

from kernel.assistant import ask  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

KEY = "AKIA" + "QWERTYUIOPASDF12"                      # an AWS-shaped key, not AWS's documented example
FAILED_LOG = "work: starting\nRuntimeError: 'list' object has no attribute 'get'\n[exit 1 after 2.0 s]\n"


class AskCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        patcher = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        patcher.start()
        self.addCleanup(patcher.stop)

    def shop(self, files=None, title="Shop"):
        repo = git_repo(self.tmp / title.lower().replace(" ", "-"), {"README.md": "# Shop\n", **(files or {})})
        return attached(self.factory, repo, title)

    def run_check(self, p, key, **config):
        cstore.enable(p, key, person=PERSON, persona="developer", config=config or None)
        return cstore.run(p, key, person=PERSON, persona="developer")

    def failed_job(self, pid):
        jobs = self.tmp / "home" / "jobs"
        jobs.mkdir(parents=True, exist_ok=True)
        (jobs / f"20261125T175039Z-run-{pid}-b64b.log").write_text(FAILED_LOG, encoding="utf-8")

    def ask(self, question, persona="developer", project=None, **kw):
        return ask(self.factory, question, persona=persona, project_id=project, **kw)


class FailureTest(AskCase):
    def test_FR_ASK1_AC_3_a_failing_check_is_answered_from_health_not_an_old_failed_job(self):
        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'})
        self.run_check(p, "secrets")
        self.failed_job(p.pid)
        for q in ("why is the secret scan failing?", "why are the checks failing?"):
            out = self.ask(q, project=p.pid)
            self.assertNotIn("newest failed job", out["answer"], q)
            self.assertIn("secrets", out["answer"], q)
            self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/checks?explain=secrets", q)
        out = self.ask("why did the job fail?", project=p.pid)        # a job named: the job's own log
        self.assertIn("newest failed job", out["answer"])
        out = self.ask("what fails?")                                 # across every project: Health's causes
        self.assertTrue(out["answer"].startswith("Across your projects"), out["answer"])


class ScanTest(AskCase):
    def adopted_from_address(self, title="Remote shop"):
        import subprocess

        src = git_repo(self.tmp / "src", {"README.md": "# Shop\n", "app.py": "print(1)\n"})
        p = self.new(title=title)
        p.update_meta(source_kind="adopted", upstream="https://github.com/acme/shop")
        p.write("adopted.json", {"source": "https://github.com/acme/shop", "source_kind": "url",
                                 "default_branch": "main"})
        subprocess.run(["git", "clone", "-q", "--bare", str(src), str(p.path("repo.git"))], check=True,
                       capture_output=True)
        return p

    def test_FR_ASK1_AC_12_a_project_read_from_rihmastos_mirror_is_offered_the_scan_the_board_runs(self):
        p = self.adopted_from_address()
        out = self.ask("scan this project", project=p.pid)
        self.assertNotIn("no folder on this computer", out["answer"])
        self.assertIn("Rihmasto's copy", out["answer"])
        prop = [x for x in out["propose"] if (x.get("args") or {}).get("op") == "scan_project"]
        self.assertEqual(prop[0]["args"]["call"]["path"], f"/api/projects/{p.pid}/scan", out["propose"])

    def test_FR_ASK1_AC_13_the_board_of_a_project_never_scanned_says_so_proposes_the_scan_and_names_its_tasks(self):
        p = self.adopted_from_address(title="Never scanned")      # something to scan (with no folder: FR-STA1-AC-13)
        p.write("tasks.json", {"T-001": {"status": "done", "rounds": []}})
        out = self.ask("what's on the board", project=p.pid, view="board")
        self.assertIn("not scanned yet", out["answer"])
        self.assertIn("T-001 done", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/board")
        self.assertTrue(any((x.get("args") or {}).get("op") == "scan_project" for x in out["propose"]), out)


def props(out, key="op"):
    """The operations (or actions) an answer proposes, in order."""
    return [(p.get("args") or {}).get("op") or p["action"] for p in out["propose"] if p["action"] != "open"] \
        if key == "op" else [p["action"] for p in out["propose"]]


class StateTest(AskCase):
    """FR-ASK1-AC-1, AC-2, AC-10, AC-14: state questions get the records' answer and a next step, in English and
    Finnish alike, never a view's description; the health line agrees with Health."""

    # A view's description opens the answer: "<View> shows ...", "<Control> is in the ...".
    DESCRIBED = re.compile(r"^[A-Z][\w ()&,'-]{0,60} (?:shows|is in|are in) |I can only point the way")

    def assert_from_state(self, out, *needles):
        self.assertIsNone(self.DESCRIBED.search(out["answer"]), out["answer"])
        for n in needles:
            self.assertIn(n, out["answer"])
        self.assertIsNotNone(out["navigate"], out["answer"])

    def test_FR_ASK1_AC_1_state_questions_are_answered_from_the_records_with_a_next_step(self):
        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n', "tests/test_ok.py": "def test_ok():\n    pass\n"})
        self.run_check(p, "secrets")
        cases = {"how many requirements are covered by tests?": ("Test suite", "Next:"),
                 "which branch is it on?": ("Latest commits",), "what changed lately": ("Latest commits",),
                 "where does this project come from?": ("on this computer",),
                 "is it confidential? what models may it use": ("not confidential",),
                 "any security problems?": ("Secret scan",), "any incidents?": ("Shop",),
                 "is this a duplicate of another project?": ("not a duplicate",),
                 "who approved things here?": ("Shop",)}
        for q, needles in cases.items():
            self.assert_from_state(self.ask(q, project=p.pid), *needles)
        out = self.ask("is the coffee machine warm?", project=p.pid)      # nothing records it: said plainly
        self.assertIn("I have no record that answers that directly", out["answer"])
        self.assertIn("Health:", out["answer"])

    def test_FR_ASK1_AC_2_finnish_questions_get_the_answer_the_english_one_gets(self):
        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'})
        self.run_check(p, "secrets")
        pairs = (("mikä on testien tila?", "what is the state of the tests?"),
                 ("mistä koodi tulee?", "where does the code come from?"),
                 ("onko koodi ajan tasalla?", "what changed lately?"),
                 ("mitä minun pitää päättää?", "what is waiting on me?"),
                 ("onko tässä projektissa jotain mikä vaatii minua?", "what is waiting on me?"))
        for fi, en in pairs:
            self.assertEqual(self.ask(fi, project=p.pid)["answer"], self.ask(en, project=p.pid)["answer"], fi)
        nxt = self.ask("mikä on seuraava askel?", project=p.pid)
        self.assertEqual(nxt["answer"], self.ask("what should I do next?", project=p.pid)["answer"])
        self.assertIsNotNone(nxt["navigate"])
        across = self.ask("mikä on projektin tila?")
        self.assertNotIn("Open a project first", across["answer"])
        self.assertNotIn("Incidents shows", across["answer"])
        same = (("kuka muutti tätä?", "who changed this?"), ("kuka on muuttanut tätä viimeksi?", "who changed this?"),
                ("mitä yhteyksiä on?", "what is connected vs needed?"),
                ("mitkä yhteydet on?", "what is connected vs needed?"),
                ("sammuta salaisuusskannaus", "turn off the secret scan"),
                ("poista testit käytöstä", "turn off the tests check"), ("kytke testit pois", "turn off the tests check"),
                ("vie todisteet", "export the evidence"), ("vie tiedot ulos", "export the evidence"))

        def shape(out):
            return out["by"], out["matches"], props(out)
        for fi, en in same:
            self.assertEqual(shape(self.ask(fi, project=p.pid)), shape(self.ask(en, project=p.pid)), fi)
        self.assertEqual(props(self.ask("sammuta salaisuusskannaus", project=p.pid)), ["disable_check"])

    def test_FR_ASK1_AC_10_the_status_line_reads_health_as_the_health_tab_does(self):
        from kernel import ask_health_line

        p = self.shop()
        self.assertIn("Health: not measured", ask_health_line.said(p))     # no check enabled
        self.assertIn("not measured", self.ask("status?", project=p.pid)["answer"])
        q = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'}, title="Shop two")
        self.run_check(q, "secrets")
        said = self.ask("status?", project=q.pid)["answer"]
        self.assertNotIn("Health: on track", said)
        self.assertIn("Health: nothing at risk; 1 check to look at (not a failure): Secret scan", said)

    def test_FR_ASK1_AC_14_the_spec_of_a_project_built_here_is_summarised_not_sent_to_alignment(self):
        p = self.new(title="Notes app")
        out = self.ask("what's the spec say", persona="product_owner", project=p.pid)
        self.assertEqual(out["by"], "rule")
        self.assertIn("spec", out["answer"])
        self.assertIn("Questions:", out["answer"])
        self.assertNotIn("/align", out["navigate"]["route"])


class DoTest(AskCase):
    """FR-ASK1-AC-4..9: a request the cockpit does by a click gets its own signed write, for a persona that may."""

    def test_FR_ASK1_AC_4_run_all_checks_runs_each_enabled_check_and_only_for_a_persona_that_may(self):
        from kernel import assistant_ops, itops

        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'})
        self.run_check(p, "secrets")
        cstore.enable(p, "dependencies", person=PERSON, persona="developer")
        out = self.ask("run all checks", project=p.pid)
        self.assertEqual(props(out), ["run_check", "run_check"])
        self.assertEqual({x["args"]["check"] for x in out["propose"] if x["action"] == "act"},
                         {"secrets", "dependencies"})
        boss = self.ask("run the health checks", persona="business_owner", project=p.pid)
        self.assertEqual(props(boss), [])
        self.assertIn("not business owner", boss["answer"])
        why = assistant_ops.check(self.factory, p, "business_owner", {"op": "run_check", "check": "secrets"})
        self.assertIn("developer", why)
        if not any(r["enabled"] and r["infra"] for r in itops.check_set(p)["checks"]):
            said = self.ask("run the IT checks", persona="it", project=p.pid)
            self.assertIn("nothing to run", said["answer"])
            self.assertNotIn("run_it_checks", props(said))

    def test_FR_ASK1_AC_5_do_requests_get_the_cockpits_own_write_by_rule(self):
        from kernel.canon import Canon

        p = self.shop({"tests/test_ok.py": "def test_ok():\n    pass\n"})
        cases = {"add an automation that runs the tests every night": "add_automation",
                 "run the secret scan again": "enable_check",                 # not on yet: turned on first
                 "create a task to add a requirements doc": "report_change"}
        for words, op in cases.items():
            out = self.ask(words, project=p.pid)
            self.assertIn(op, props(out), (words, out["answer"]))
            self.assertNotIn("no model is set up", out["answer"], words)
        nightly = next(x for x in self.ask(next(iter(cases)), project=p.pid)["propose"] if x["action"] == "act")
        self.assertEqual(nightly["args"]["automation"]["trigger"], {"kind": "schedule", "daily": "02:00"})
        card = Canon(p).card("change", "Take the upstream export change", body="the upstream moved")
        listed = self.ask("show me open decisions", persona="business_owner", project=p.pid)
        self.assertIn(card["id"], listed["answer"])
        approve = self.ask("approve the upstream export change", persona="business_owner", project=p.pid)
        self.assertEqual([(x["args"]["card"], x["args"]["verdict"]) for x in approve["propose"]],
                         [(card["id"], "accept")])
        watch = self.ask("set up a watch", project=p.pid)
        self.assertNotIn("set_watch", props(watch))                   # attached, not adopted: said, no failing write

    def test_FR_ASK1_AC_5_finnish_requests_and_requests_with_no_project_open_get_the_same_write(self):
        p = self.shop({"tests/test_ok.py": "def test_ok():\n    pass\n"})
        pairs = {"aja salaisuusskannaus uudelleen": "run the secret scan again",
                 "käynnistä salaisuusskannaus uudestaan": "run the secret scan again",
                 "kytke testit päälle": "turn on the tests check", "ota testit käyttöön": "turn on the tests check",
                 "luo tehtävä vaatimusdokumentista": "create a task to add a requirements doc"}
        for fi, en in pairs.items():
            want = props(self.ask(en, project=p.pid))
            self.assertTrue(want, en)
            out = self.ask(fi, project=p.pid)
            self.assertEqual(props(out), want, (fi, out["answer"]))
        for q in ("miksi CI ei aja testejä?", "miksi testit pitää ajaa uudelleen?",      # a question, not a request
                  "luo automaatio, joka ajaa salaisuusskannauksen joka yö"):          # an automation, not a check
            out = self.ask(q, project=p.pid)
            self.assertNotIn("enable_check", props(out), (q, out["answer"]))
        out = self.ask("luo automaatio, joka ajaa testit öisin", project=p.pid)
        self.assertEqual(props(out), ["add_automation"], out["answer"])
        alone = ("run the secret scan again", "turn on the tests check", "run all checks",
                 "create a task to add a requirements doc", "aja salaisuusskannaus uudelleen", "kytke testit päälle")
        for q in alone:          # no project open, one project live: as for that project
            out = self.ask(q)
            self.assertEqual(props(out), props(self.ask(q, project=p.pid)), (q, out["answer"]))
            self.assertEqual({x["project"] for x in out["propose"] if x["action"] != "open"}, {p.pid}, q)
        two = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n'}, title="Shop two")
        self.run_check(two, "secrets")
        out = self.ask("run the secret scan again")          # the one project whose secret scan is on
        self.assertEqual([(x["args"]["op"], x["project"]) for x in out["propose"] if x["action"] == "act"],
                         [("run_check", two.pid)], out["answer"])
        out = self.ask("turn on the tests check")             # each project it applies to, with its own write
        self.assertEqual(sorted((x["args"]["op"], x["project"]) for x in out["propose"] if x["action"] == "act"),
                         sorted([("enable_check", p.pid), ("enable_check", two.pid)]), out["answer"])
        self.assertIn("Shop two", out["answer"])
        self.assertNotIn("no project is open", out["answer"])
        cstore.enable(p, "tests", person=PERSON, persona="developer")
        out = self.ask("turn on the tests check")             # only where it is off
        self.assertEqual([(x["args"]["op"], x["project"]) for x in out["propose"] if x["action"] == "act"],
                         [("enable_check", two.pid)], out["answer"])
        out = self.ask("Read the automatic checks from GitHub")     # a request about checks, not an automation
        self.assertTrue({x["args"]["op"] for x in out["propose"] if x["action"] == "act"} <= {"enable_check",
                        "run_check", "apply_fixes"}, out["answer"])
        self.assertTrue([x for x in out["propose"] if x["action"] == "act"], out["answer"])
        self.assertNotIn("Enforcement view", out["answer"])

    def test_FR_ASK1_AC_6_a_show_question_never_proposes_a_write_and_turn_on_names_its_check(self):
        from kernel import rule_propose

        p = self.shop()
        hits = [{"kind": "view", "id": "assessment", "label": "Assessment"},
                {"kind": "control", "id": "sources_map", "label": "Use it as the project's own source"}]
        self.assertEqual(rule_propose.offered(self.factory, p, "developer", "show the open findings", hits)[0], [])
        self.assertEqual(rule_propose.offered(self.factory, p, "developer", "map it now", hits)[0], [])
        out = self.ask("turn on the tests check", project=p.pid)
        self.assertEqual([(x["args"]["op"], x["args"]["check"]) for x in out["propose"] if x["action"] == "act"],
                         [("enable_check", "tests")])
        self.assertEqual(props(self.ask("show the open findings", project=p.pid)), [])

    def adopted_on_machine(self, title="Remote app"):
        p = self.new(title=title)
        p.update_meta(source_kind="adopted", upstream="gpubox:Desktop/app")
        p.write("adopted.json", {"source": "gpubox:Desktop/app", "source_kind": "path", "origin": "gpubox:Desktop/app",
                                 "default_branch": "main"})
        return p

    def test_FR_ASK1_AC_7_machine_sync_and_hand_off_requests_get_their_own_place_not_a_goal_plan(self):
        p = self.adopted_on_machine()
        gpu = self.ask("connect it to the GPU machine", persona="it", project=p.pid)
        self.assertNotEqual(gpu["by"], "goal")
        self.assertEqual(props(gpu), ["register_machine"])
        sync = self.ask("sync from upstream", project=p.pid)
        self.assertNotEqual(sync["by"], "goal")
        self.assertEqual(props(sync), ["sync_upstream"])
        self.assertIn("gpubox", sync["answer"])
        hand = self.ask("hand it to a coding agent", project=p.pid)
        self.assertEqual(hand["matches"], ["handoff"])
        self.assertIn("handoff", hand["navigate"])

    def test_FR_ASK1_AC_8_the_machine_this_comes_from_is_its_origins_never_one_named_this(self):
        p = self.adopted_on_machine()
        out = self.ask("add the machine this comes from", persona="it", project=p.pid)
        self.assertNotIn("machine_add", props(out))
        reg = next(x for x in out["propose"] if x["action"] == "act")
        self.assertEqual((reg["args"]["op"], reg["args"]["name"], reg["args"]["address"]),
                         ("register_machine", "gpubox", "gpubox"))

    def test_FR_ASK1_AC_9_add_a_named_machine_registers_it_with_its_project_never_an_empty_body(self):
        from kernel import assistant_ops

        p = self.adopted_on_machine()
        out = self.ask("add the gpubox as a machine", persona="it", project=p.pid)
        reg = next(x for x in out["propose"] if x["action"] == "act")
        self.assertEqual(reg["args"]["call"]["body"]["project"], p.pid)
        self.assertEqual(reg["args"]["call"]["path"], "/api/connect/machine")
        self.assertIn("missing project", assistant_ops.check(self.factory, None, "it", {"op": "register_machine"}))


class NextTest(AskCase):
    def test_FR_ASK1_AC_11_what_next_comes_from_the_current_state_not_an_old_journey_event(self):
        from kernel import start_here
        from kernel.canon import Canon
        from kernel.journey_state import Seen, _changed

        p = self.shop()
        card = Canon(p).card("change", "Add an export")
        p.log("change_submitted", {"card": card["id"]})
        self.assertIn("under way", str(_changed(Seen(self.factory, p))))
        Canon(p).decide(card["id"], "accept", person=PERSON, persona="business_owner")
        said = _changed(Seen(self.factory, p))
        self.assertNotIn("under way", str(said))
        self.assertIn("accepted and waiting to be built or applied", str(said))
        out = self.ask("what should I do next", project=p.pid)
        picked, _ = start_here.steps(p)
        self.assertTrue(picked)
        self.assertIn(picked[0]["label"], out["answer"])
        self.assertEqual(out["navigate"]["route"], picked[0]["route"])


FINDINGS = [{"id": "F-1", "severity": "medium", "perspective": "cicd", "title": "Actions are not pinned",
             "verdict": "failed"},
            {"id": "F-7", "severity": "high", "perspective": "security", "title": "SQL built by string formatting",
             "verdict": "failed"},
            {"id": "F-2", "severity": "critical", "perspective": "security", "title": "A key in the source",
             "verdict": "failed"}]


class NarrowTest(AskCase):
    """FR-ASK1-AC-16, AC-17: the state and do rules read narrowly, so words that name a thing of their own are not
    taken for something else; automations are drafted in Finnish and across projects; findings rank by severity."""

    def test_FR_ASK1_AC_16_words_naming_a_thing_of_their_own_are_not_taken_by_a_nearby_rule(self):
        from kernel import ask_do_more
        from kernel.canon import Canon

        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n', "tests/test_ok.py": "def test_ok():\n    pass\n"})
        self.run_check(p, "secrets")
        self.run_check(p, "dependencies")
        self.failed_job(p.pid)
        square = self.ask("what is the square?", project=p.pid)          # a definition: the map's description
        self.assertNotIn("I have no record", square["answer"])
        self.assertEqual(square["navigate"]["route"], "#/square")
        deploy = self.ask("why did the deploy fail?", project=p.pid)    # not a check: never Health's causes
        self.assertNotIn("On Shop:", deploy["answer"])
        console = props(self.ask("run the tests in the console", project=p.pid))
        self.assertFalse({"run_check", "enable_check"} & set(console), console)      # the Console keeps its tests
        card = Canon(p).card("change", "Take the export change")
        waits = self.ask("which cards wait on the business owner?", project=p.pid)
        self.assertNotIn("CODEOWNERS", waits["answer"])
        self.assertIn(card["id"], waits["answer"])
        self.assertNotIn("evidence pack", self.ask("what evidence does the secret scan have?", project=p.pid)["answer"])
        changed = self.ask("what changed in T-001?", project=p.pid)["answer"]      # the task's, not the commits
        self.assertNotRegex(changed, r"^Shop(?: is on|'s branch)")
        self.assertIsNone(ask_do_more.SYNC.search("update its code to log errors"))
        self.assertIsNotNone(ask_do_more.SYNC.search("sync it with the latest commits"))
        rows = [{"id": "I-0001", "state": "open", "where": "check:secrets", "summary": "Secret scan failed"},
                {"id": "I-0002", "state": "open", "where": "check:dependencies", "summary": "Audit failed"}]
        with mock.patch("kernel.incidents.incidents", return_value=rows):
            one = self.ask("mark I-0002 fixed", project=p.pid)
        self.assertEqual([x["args"]["check"] for x in one["propose"] if x["action"] == "act"], ["dependencies"])
        with mock.patch("kernel.assistant_live._open_rows", return_value=[dict(f) for f in FINDINGS]):
            named = self.ask("file F-1 as a change", project=p.pid)
        self.assertIn("That finding is F-1", named["answer"])

    def test_FR_ASK1_AC_17_automations_in_finnish_and_across_projects_and_findings_by_severity(self):
        p = self.shop({"tests/test_ok.py": "def test_ok():\n    pass\n"})
        fi = self.ask("tee automaatio joka ajaa testit", project=p.pid)
        self.assertEqual(fi["by"], "rule", fi["answer"])
        self.assertIn("ests on every commit", fi["answer"])
        self.assertNotEqual(fi["navigate"]["route"], f"#/p/{p.pid}/console")     # never "run them by hand"
        every = self.ask("add an automation that runs the tests every night", persona="operations")
        draft = next(x for x in every["propose"] if x["action"] == "act")
        self.assertEqual(draft["args"]["op"], "add_automation")
        self.assertEqual(draft["args"]["automation"]["scope"], {"kind": "factory"})
        self.assertEqual(draft["args"]["automation"]["name"], "Add an automation to run the tests every night")
        with mock.patch("kernel.assistant_live._open_rows", return_value=[dict(f) for f in FINDINGS]):
            listed = self.ask("show the open findings", project=p.pid)["answer"]
        self.assertTrue(listed.startswith("3 open finding(s)"), listed)
        self.assertLess(listed.index("F-2"), listed.index("F-7"))
        self.assertLess(listed.index("F-7"), listed.index("F-1"))


class ConnectionsTest(ItDataTestCase):
    def test_FR_ASK1_AC_15_confidential_connections_say_the_hosted_endpoint_is_refused_and_roles_blocked(self):
        out = ask(self.factory, "what connections does it have", persona="it", project_id=self.notes.pid)
        self.assertIn("refused here: confidential", out["answer"])
        self.assertNotIn("(on, outside)", out["answer"])
        self.assertIn("blocked here", out["answer"].split("connections")[0], "the blocked roles lead")
        self.assertIn("Use my local model", out["answer"])


if __name__ == "__main__":
    unittest.main()
