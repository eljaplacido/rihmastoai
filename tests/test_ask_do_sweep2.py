"""Ask Rihma's proposals do exactly what their label says, on the project they name, and a read question proposes no
write (FR-ASK1; the second sweep of the owner's real home, SW-ask-do-1..9 and SW-status-5).

The fixtures are generic: projects made in a temporary home, a check enabled by hand, cards with plain titles. Nothing
here names a real project or machine.
"""

from __future__ import annotations

import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import PERSON  # noqa: E402
from test_ask_state import AskCase, props  # noqa: E402
from test_itdata import ItDataTestCase  # noqa: E402

from kernel import rule_propose  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402

OFFER = {"endpoint": "local", "model": "small-local", "host": "127.0.0.1", "roles": ["analyst", "builder"],
         "plan": {}, "left": {"verifier": "no local model of another family than the builder's"}}


def acts(out):
    return [p for p in out["propose"] if p["action"] != "open"]


class SettleTest(AskCase):
    def test_FR_ASK1_AC_32_settle_asked_inside_a_project_names_that_project_and_rihmasto_wide_says_every_project(self):
        p = self.new(title="Alpha")
        control = {"id": "decide_apply", "label": "Settle what Rihma can decide", "kind": "control"}
        inside, _ = rule_propose.for_control(self.factory, p, "product_owner", "settle the decisions", control)
        self.assertEqual([x["args"]["call"]["body"] for x in inside], [{"project": p.pid}])
        self.assertEqual([(x["project"], x["scope"]) for x in inside], [(p.pid, "project")])
        wide, _ = rule_propose.for_control(self.factory, None, "product_owner", "settle the decisions", control)
        self.assertEqual([(x["project"], x["scope"]) for x in wide], [(None, "platform")], "on Rihmasto, every project")
        for q in ("settle the decisions", "settle all decisions", "settle the open decisions"):
            out = self.ask(q, project=p.pid, persona="product_owner")
            self.assertEqual(out["by"], "rule", q)          # decide_chat's own answer, counted for this project
            for x in acts(out):
                self.assertEqual(x["args"]["call"]["body"].get("project"), p.pid, q)


class ReadOnlyTest(ItDataTestCase):
    def test_FR_ASK1_AC_15_a_read_question_says_the_local_model_offer_for_every_project_and_proposes_no_write(self):
        with mock.patch("kernel.confidential_local.offer", return_value=OFFER):
            for q in ("is it confidential?", "what connections does it have", "what does this project connect to?"):
                out = ask(self.factory, q, persona="it", project_id=self.notes.pid)
                self.assertEqual(acts(out), [], q)
                self.assertIn("Use my local model", out["answer"], q)
                self.assertIn("every project", out["answer"], q)
                self.assertIn("the reviewer stays", out["answer"], q)
            out = ask(self.factory, "use my local model for the blocked roles", persona="it", project_id=self.notes.pid)
        made = [p for p in acts(out) if p["args"]["op"] == "use_local_model"]
        self.assertEqual([(p["project"], p["scope"]) for p in made], [(None, "platform")])


class DoRequestTest(AskCase):
    def checked(self):
        p = self.shop({"app.py": "print(1)\n", "tests/test_ok.py": "def test_ok():\n    pass\n"}, title="Lending desk")
        cstore.enable(p, "secrets", person=PERSON, persona="developer", every="1d")
        return p

    def test_FR_ASK1_AC_33_a_do_request_the_cockpit_does_by_a_click_gets_that_control_never_no_model(self):
        p = self.checked()
        cases = {"turn off the secret scan": "disable_check", "turn the secret scan off": "disable_check",
                 "rescan the secrets": "run_check", "file a change: the README is out of date": "report_change",
                 "turn on the recommended checks": "enable_check"}
        for q, op in cases.items():
            out = self.ask(q, project=p.pid)
            self.assertIn(op, props(out), (q, out["answer"]))
            self.assertNotIn("no model is set up", out["answer"], q)
        rec = [x for x in acts(self.ask("turn on the recommended checks", project=p.pid))]
        self.assertTrue(rec and all(x["args"]["every"] for x in rec), "each on its schedule")
        for q in ("export the evidence", "advance it"):
            out = self.ask(q, project=p.pid, persona="compliance" if "evidence" in q else "developer")
            self.assertEqual(out["by"], "rule", q)
            self.assertNotIn("no model is set up", out["answer"], q)

    def test_FR_ASK1_AC_33_an_archived_project_open_is_restored_or_removed_by_it_and_a_part_taken_out_by_its_name(self):
        from kernel import project_parts
        from kernel.project_archive import archive

        p = self.new(title="Old desk")
        folder = self.tmp / "desk-deploy"
        folder.mkdir()
        project_parts.add(p, str(folder), label="deploy", person=PERSON, persona="developer")
        out = self.ask("remove the deploy part", project=p.pid)
        self.assertEqual(acts(out)[0]["args"]["call"]["body"], {"remove": str(folder.resolve())}, out["answer"])
        archive(self.factory, p.pid, person=PERSON, persona="business_owner", reason="done")
        self.assertEqual(props(self.ask("restore it", project=p.pid, persona="business_owner")), ["restore_project"])
        gone = acts(self.ask("delete it", project=p.pid, persona="business_owner"))
        self.assertEqual([(x["args"]["op"], x["args"]["confirm"]) for x in gone], [("remove_project", p.pid)])

    def test_FR_ASK1_AC_33_tell_me_when_a_check_fails_takes_the_suggestion_and_a_failure_is_handed_with_its_evidence(self):
        p = self.checked()
        suggested = {"suggestions": [{"id": "check_failed", "state": "offered", "label": "Tell me when a check fails",
                                      "reason": "1 check runs on it: a failure should reach a person"}]}
        for q in ("tell me when a check fails", "let me know when a check fails"):
            with mock.patch("kernel.automation_suggest.scan", return_value=suggested):
                out = self.ask(q, project=p.pid)
            self.assertEqual([x["args"].get("suggestion") for x in acts(out)], ["check_failed"], (q, out["answer"]))
        row = {"check": "secrets", "kind": "secrets", "state": "failed",
               "cause": {"title": "A value that may be a real key", "means": "The scan found a key-shaped value."}}
        with mock.patch("kernel.health_causes.project_rows", return_value=[row]):
            out = self.ask("hand the secret scan failure to claude code", project=p.pid)
        nudge = acts(out)[0]["args"]
        self.assertEqual((nudge["op"], nudge["to"]), ("nudge_agent", "claude-code"))
        self.assertIn("A value that may be a real key", nudge["text"])
        out = self.ask("nudge claude code to fix the failing tests", project=p.pid)
        self.assertEqual(props(out), ["nudge_agent"], out["answer"])


class CardsTest(AskCase):
    def cards(self, p, titles, kind="change"):
        made = []
        for t in titles:
            made.append(Canon(p).card(kind, t)["id"])
            self.clock.advance(minutes=5)
        return made

    def test_FR_ASK1_AC_34_cards_named_in_words_are_decided_as_said_one_the_latest_or_all(self):
        p = self.new(title="Notes")
        up = self.cards(p, ["Upstream changed: review"] * 3)
        idea = self.cards(p, ["Validate as a concept? Offline sync"], kind="concept")[0]
        out = self.ask("park the offline sync idea", project=p.pid, persona="business_owner")
        self.assertEqual([(x["args"]["card"], x["args"]["verdict"]) for x in acts(out)], [(idea, "park")], out["answer"])
        out = self.ask("accept the latest upstream change", project=p.pid, persona="business_owner")
        self.assertEqual([x["args"]["card"] for x in acts(out)], [up[-1]], out["answer"])
        out = self.ask("defer all the old upstream cards", project=p.pid, persona="business_owner")
        self.assertEqual([(x["args"]["card"], x["args"]["verdict"]) for x in acts(out)], [(c, "defer") for c in up])
        out = self.ask("approve all the notes upstream changes", persona="business_owner")      # no project open
        self.assertEqual([(x["project"], x["args"]["verdict"]) for x in acts(out)], [(p.pid, "accept")] * 3)
        empty = self.new(title="Quiet")
        out = self.ask("approve the plan", project=empty.pid, persona="product_owner")
        self.assertIn("no card waits", out["answer"])

    def test_FR_ASK1_AC_34_a_word_no_card_says_never_falls_away_so_no_other_card_is_decided(self):
        p = self.new(title="Notes")
        self.cards(p, ["Upstream changed: review"] * 3)
        for q in ("approve all the security changes", "reject all the login changes",
                  "accept the latest security change"):
            out = self.ask(q, project=p.pid, persona="business_owner")
            self.assertEqual(acts(out), [], (q, out["answer"]))
            self.assertIn("Say which card", out["answer"], q)


class ChecksTest(AskCase):
    def test_FR_ASK1_AC_6_turning_on_a_check_keeps_or_sets_its_schedule_and_one_on_already_is_offered_a_run(self):
        p = self.new(title="Desk")
        cstore.enable(p, "secrets", person=PERSON, persona="developer", every="1d")
        out = self.ask("turn on the secret scan check", project=p.pid)
        self.assertEqual(props(out), ["run_check"], out["answer"])
        self.assertIn("already on, every 1d", out["answer"])
        out = self.ask("turn on the tests check", project=p.pid)
        made = acts(out)
        self.assertEqual([(x["args"]["op"], x["args"]["call"]["body"].get("every")) for x in made],
                         [("enable_check", "1d")], out["answer"])
        control = {"id": "health_enable", "label": "Enable", "kind": "control"}
        _, why = rule_propose.for_control(self.factory, p, "developer", "enable secrets", control)
        self.assertIn("already on", why or "")


class FindingsTest(AskCase):
    ROWS = [{"id": "F-1", "severity": "high", "perspective": "cicd", "title": "A CI pipeline is defined",
             "summary": "no pipeline definition found", "verdict": "failed"},
            {"id": "F-10", "severity": "high", "perspective": "security", "title": "No HTML from values",
             "summary": "HTML written into the page from a value that is not a literal", "verdict": "failed"}]

    def test_FR_ASK1_AC_17_findings_come_in_start_heres_priority_order_each_said_by_what_fails(self):
        p = self.new(title="Desk")
        with mock.patch("kernel.assistant_live._open_rows", return_value=[dict(r) for r in self.ROWS]), \
                mock.patch("kernel.start_here_facts._headline", return_value=({"act_ids": ["F-10"]}, {})):
            listed = self.ask("show the open findings", project=p.pid)["answer"]
            top = self.ask("file the top finding as a change", project=p.pid)["answer"]
        self.assertLess(listed.index("F-10"), listed.index("F-1 "), listed)
        self.assertIn("no pipeline definition found", listed)
        self.assertNotIn("A CI pipeline is defined", listed)
        self.assertIn("F-10", top)
        self.assertIn("HTML written into the page", top)

    def test_FR_ASK1_AC_17_any_findings_compliance_and_fix_first_say_what_fails_not_what_should_hold(self):
        p = self.new(title="Desk")
        rows = [dict(r) for r in self.ROWS] + [{"id": "F-20", "severity": "medium", "perspective": "compliance",
                                                "title": "A licence file is present",
                                                "summary": "no licence file found", "verdict": "failed"}]
        view = {"latest": {"checks": [dict(r, key=f"rule.{r['id']}") for r in rows]}, "filed": {},
                "perspectives": {"cicd": "CI/CD", "security": "Security", "compliance": "Compliance"}}
        with mock.patch("kernel.assistant_live._open_rows", return_value=[dict(r) for r in rows]), \
                mock.patch("kernel.start_here_facts._headline", return_value=({"act_ids": ["F-10"]}, {})), \
                mock.patch("kernel.assess_cards.view", return_value=view):
            said = {q: self.ask(q, project=p.pid)["answer"] for q in ("any findings?", "how is compliance?",
                                                                      "what should I fix first?")}
        for q, text in said.items():
            self.assertNotIn("A CI pipeline is defined", text, q)
            self.assertNotIn("A licence file is present", text, q)
        self.assertIn("no pipeline definition found", said["any findings?"])
        self.assertIn("no licence file found", said["how is compliance?"])
        self.assertIn("no pipeline definition found", said["what should I fix first?"])


class MachineAndKindTest(AskCase):
    def test_FR_ASK1_AC_35_test_a_registered_machine_by_its_name_or_as_the_machine(self):
        from kernel import machines

        p = self.new(title="Trainer")
        machines.add(self.factory, {"name": "buildbox", "reach": "ssh", "address": "me@buildbox"}, person=PERSON,
                     persona="it")
        doctor = {"said": "buildbox answered over ssh.", "ok": True}
        with mock.patch("kernel.reach.doctor", return_value=doctor) as tested:
            for q in ("test buildbox", "test the machine"):
                out = self.ask(q, project=p.pid, persona="it")
                self.assertIn("buildbox answered", out["answer"], q)
        self.assertEqual([c.args[1] for c in tested.call_args_list], ["buildbox", "buildbox"])

    def test_FR_ASK1_AC_39_a_machine_named_to_register_is_that_machine_never_another_one(self):
        p = self.new(title="Trainer")
        waiting = [{"id": "connect.register-machine.buildbox", "projects": [p.pid],
                    "title": "Register the machine buildbox"}]
        with mock.patch("kernel.fixes_hub.suggest", return_value=waiting):
            for q in ("register the buildbox machine", "add the buildbox as a machine", "add the GPU machine"):
                out = self.ask(q, persona="it")
                self.assertEqual([x["args"]["fixes"] for x in acts(out)], [["connect.register-machine.buildbox"]],
                                 (q, out["answer"]))
            for q in ("register the gpubox machine", "add the gpubox as a machine"):
                out = self.ask(q, persona="it")
                self.assertEqual(acts(out), [], (q, out["answer"]))
                self.assertIn("a machine called gpubox", out["answer"], q)

    def test_FR_ASK1_AC_36_the_kind_of_work_is_said_with_its_basis_and_changed_by_a_signed_settings_change(self):
        p = self.new(title="Parser")
        out = self.ask("what kind of project is this?", project=p.pid)
        self.assertIn("kind of work", out["answer"])
        self.assertEqual(acts(out), [], "a read question proposes nothing")
        for q in ("it's a python library, not a mobile app", "set the kind to library"):
            made = acts(self.ask(q, project=p.pid))
            self.assertEqual([(x["args"]["op"], x["args"]["call"]["method"], x["args"]["call"]["body"]["kind"])
                              for x in made], [("set_kind", "PUT", "library_cli")], q)
        for q in ("it is not a game", "it is failing on the api", "this is the data I need",
                  "it's slow when the backend restarts"):
            self.assertNotIn("set_kind", props(self.ask(q, project=p.pid)), q)
        p.update_meta(profile="library_cli")
        p.write("adopted.json", {"profile": {"profile": "mobile_prototype", "confidence": "uncertain", "by": "rule"}})
        from kernel.start_here import _kind_of_work

        self.assertEqual(_kind_of_work(p), ("library cli", False), "a kind chosen since is no longer a guess")


class SyncRouteTest(AskCase):
    def test_FR_ASK1_AC_37_sync_from_upstream_opens_context_with_its_repository_source_where_its_sync_is(self):
        from kernel import ask_do_more
        from kernel.assistant_rules import route_ok

        p = self.new(title="Mirror")
        with mock.patch("kernel.adopt.is_adopted", return_value=True), \
                mock.patch("kernel.project_origin.origin", return_value={"kind": "forge", "url": "https://x/y"}):
            out = ask_do_more.sync(self.factory, p, "developer")
        self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/context?source=repository", "control": "data_sync"})
        self.assertTrue(route_ok(out["navigate"]["route"].partition("?")[0], self.factory))   # the view, its drawer


class CiReadTest(AskCase):
    SAID = ("Read the automatic checks from GitHub", "read the CI checks from GitHub",
            "read the checks from GitHub Actions", "import the GitHub checks", "pull the CI results from GitHub")

    def checks_of(self, out):
        return [(x["args"]["op"], x["args"].get("check") or x["args"].get("fixes")) for x in acts(out)]

    def test_FR_ASK1_AC_33_reading_the_checks_from_github_proposes_healths_fix_else_the_ci_check(self):
        from kernel import ask_do_more, ask_do_verbs

        p = self.shop(title="Shop")
        with mock.patch("kernel.health_fixes.provide", return_value=[]):
            for q in self.SAID:
                out = self.ask(q, project=p.pid)
                self.assertEqual(self.checks_of(out), [("enable_check", "ci")], (q, out["answer"]))
                self.assertIn("no GitHub repository", out["answer"], q)
                self.assertNotIn("no upstream to sync", out["answer"], q)
            cstore.enable(p, "ci", person=PERSON, persona="developer", every="1h")
            for q in self.SAID:
                out = self.ask(q, project=p.pid)
                self.assertEqual(self.checks_of(out), [("run_check", "ci")], (q, out["answer"]))
        fix = SimpleNamespace(id="health.ci.read", title="Read the automatic checks from GitHub", projects=[p.pid],
                              op="enable_check", evidence={"said": "acme/shop is on GitHub"},
                              args={p.pid: {"check": "ci"}}, args_for=lambda pid: {"check": "ci"})
        with mock.patch("kernel.health_fixes.provide", return_value=[fix]):
            out = self.ask(self.SAID[0], project=p.pid)
        self.assertEqual(self.checks_of(out), [("apply_fixes", ["health.ci.read"])], out["answer"])
        self.assertIsNotNone(ask_do_verbs.CI_READ.search("pull the CI results from GitHub"))     # not a code sync
        self.assertIsNotNone(ask_do_more.SYNC.search("pull from github"))


class FailureFixTest(AskCase):
    def test_FR_ASK1_AC_38_a_failure_question_proposes_the_named_checks_own_fix_never_another_checks(self):
        from kernel import health_chat

        p = self.new(title="Desk")
        rows = [{"check": "tests", "kind": "tests", "state": "gap",
                 "cause": {"title": "A check its kind should have is off", "realness_said": "setup gap",
                           "means": "It is not enabled.", "fix": "Enable it"}},
                {"check": "secrets", "kind": "secrets", "state": "failed",
                 "cause": {"title": "Values to look at", "realness_said": "needs a look", "means": "", "fix": "Look"}}]

        def fix(fid, check):
            return SimpleNamespace(id=fid, title=f"Fix {check}", projects=[p.pid], op="run_check",
                                   args_for=lambda pid, c=check: {"check": c})
        fixes = [fix("health.secrets.rejudge", "secrets"), fix("health.enable.tests", "tests")]
        with mock.patch("kernel.health_causes.project_rows", return_value=rows), \
                mock.patch("kernel.health_fixes.provide", return_value=fixes):
            out = health_chat._project_causes(self.factory, p, "developer", "why are the tests failing?")
        self.assertEqual([x["args"]["fixes"] for x in acts(out)], [["health.enable.tests"]])
        self.assertIn("Next step: confirm \"Fix tests\"", out["answer"])
        self.assertEqual(acts(out)[0]["args"]["summary"], "Fix tests", "said by what it does, never its id")


if __name__ == "__main__":
    unittest.main()
