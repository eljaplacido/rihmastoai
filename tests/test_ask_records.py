"""Ask Rihma routes a question about how something stands to the record that answers it, never to a view's
description, in English and Finnish alike, inside a project and across projects (FR-ASK1, the owner's second sweep).

The fixtures are generic: an attached shop repository, projects made in a temporary home, a bare mirror with a sibling
branch. Nothing here names a real project.
"""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from console_fakes import PERSON  # noqa: E402
from test_ask_state import KEY, AskCase, props  # noqa: E402

from kernel.canon import Canon  # noqa: E402

DESCRIBED = ("shows ", " is in ", " are in ", "may hold more", "could not match")


def described(out):
    """Whether the answer is only a view's or a control's description from the map."""
    return out["by"] == "map" and any(w in out["answer"][:200] for w in DESCRIBED)


class RoutingTest(AskCase):
    def test_FR_ASK1_AC_18_a_state_question_naming_a_view_is_answered_from_its_record(self):
        p = self.shop({"settings.py": f'AWS_KEY_ID = "{KEY}"\n', "tests/test_ok.py": "def test_ok():\n    pass\n"})
        self.run_check(p, "secrets")
        card = Canon(p).card("change", "Take the export change")
        for q, persona, needle in (("any risks?", "business_owner", "Next:"),
                                   ("what is the posture", "developer", "No posture is chosen"),
                                   ("what should I decide", "product_owner", card["id"]),
                                   ("is the secret scan clean", "operations", "Secret scan"),
                                   ("which parts does it have?", "developer", "part"),
                                   ("what kind of project is this?", "developer", "kind of work")):
            out = self.ask(q, persona=persona, project=p.pid)
            self.assertFalse(described(out), (q, out["answer"][:120]))
            self.assertIn(needle, out["answer"], q)
            self.assertTrue(str((out["navigate"] or {}).get("route")).startswith(f"#/p/{p.pid}/"), (q, out["navigate"]))
        data = self.ask("what data does it use?", persona="it", project=p.pid)    # never a factory-wide page
        self.assertNotEqual((data["navigate"] or {}).get("route"), "#/data")

    def test_FR_ASK1_AC_19_no_record_says_what_rihma_can_answer_never_an_unrelated_control(self):
        p = self.new(title="Loans")
        out = self.ask("what is the weather like for this team?", project=p.pid)
        self.assertIn("I have no record that answers that directly", out["answer"])
        self.assertIn("I can answer", out["answer"])
        self.assertNotIn("may hold more", out["answer"])
        questions = self.ask("how many questions are open", persona="product_owner", project=p.pid)
        self.assertRegex(questions["answer"], r"\d+ answered, \d+ open")
        Canon(p).card("change", "Upstream changed: review")
        Canon(p).card("change", "Upstream changed: review")
        many = self.ask("why are there 2 decisions?", project=p.pid)
        self.assertIn("2 card(s) are open", many["answer"])
        who = self.ask("who decides the changes here?", project=p.pid)
        self.assertIn("change: business owner or product owner", who["answer"])

    def test_FR_ASK1_AC_20_factory_questions_are_answered_across_projects_from_the_records(self):
        from kernel import incidents, project_archive

        p, old = self.new(title="Loans"), self.new(title="Old notes")
        project_archive.archive(self.factory, old.pid, person=PERSON, persona="business_owner", reason="superseded")
        incidents.open_incident(self.factory, kind="check_failed", where="check:tests", message="tests failed",
                                project=p.pid, person=PERSON, persona="developer")
        archived = self.ask("which projects are archived?", persona="business_owner")
        self.assertIn("Old notes", archived["answer"])
        self.assertIn("superseded", archived["answer"])
        open_ = self.ask("any open incidents?", persona="operations")
        self.assertIn("Loans 1", open_["answer"])
        live = self.ask("how many projects are live?", persona="business_owner")
        self.assertRegex(live["answer"], r"^\d+ of \d+ project\(s\) live")
        machines = self.ask("mitä koneita on?", persona="it")
        self.assertIn("No machines yet", machines["answer"])
        for out in (archived, open_, live, machines):
            self.assertNotIn("could not match", out["answer"])

    def test_FR_ASK1_AC_21_a_card_named_by_its_id_says_what_it_asks_never_a_failed_job(self):
        p = self.shop()
        self.failed_job(p.pid)
        card = Canon(p).card("change", "Take the export change")
        out = self.ask(f"what does {card['id']} mean", project=p.pid)
        self.assertNotIn("newest failed job", out["answer"])
        self.assertIn(card["id"], out["answer"])
        self.assertIn("Choices:", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/inbox")

    def test_FR_ASK1_AC_22_rihmasto_itself_is_its_own_scope_and_the_product_name_names_no_project(self):
        from kernel.assistant_howto import scope_of
        from kernel.learn import factory_project

        named, other = self.new(title="Rihmasto"), self.new(title="Loans")
        self.assertEqual(scope_of(self.factory, "what does Rihmasto not see here?", other.pid), (other.pid, False))
        self.assertEqual(scope_of(self.factory, "what does rihmasto cost me per month?", None), (None, False))
        self.assertEqual(scope_of(self.factory, "how is the Rihmasto project doing?", None), (named.pid, True))
        fp = factory_project(self.factory)
        card = Canon(fp).card("change", "A default check for every new project")
        nxt = self.ask("what next?", persona="business_owner", project=fp.pid)
        self.assertIn(card["id"], nxt["answer"])
        self.assertIn("Health does not apply there", nxt["answer"])

    def test_FR_ASK1_AC_23_a_part_named_by_its_label_is_that_part_with_no_write_proposed(self):
        from kernel import project_parts

        p = self.shop()
        run = self.tmp / "build-run-2"
        run.mkdir()
        (run / "notes.md").write_text("# run\n", encoding="utf-8")
        project_parts.add(p, str(run), label="build run 2", person=PERSON, persona="developer")
        for q in ("what does the build run 2 part contain?", "what are the build runs?"):
            out = self.ask(q, project=p.pid)
            self.assertIn("build run 2", out["answer"], q)
            self.assertIn(str(run.resolve()), out["answer"], q)      # a short (8.3) temp path is said in full
            self.assertEqual(props(out), [], q)


class RequestTest(AskCase):
    def test_FR_ASK1_AC_24_read_questions_read_and_requests_name_their_check(self):
        p = self.shop({"tests/test_ok.py": "def test_ok():\n    pass\n"})
        scan = self.ask("what does the scan say?", project=p.pid)
        self.assertNotIn("I will read", scan["answer"])
        self.assertIn("never scanned", scan["answer"])
        dep = self.ask("add a dependencies check", project=p.pid)
        self.assertEqual([(x["args"].get("op"), (x["args"].get("args") or x["args"]).get("check"))
                          for x in dep["propose"] if x["action"] == "act"][:1], [("enable_check", "dependencies")])
        worst = self.ask("which project is in the worst shape?", persona="business_owner")
        self.assertNotIn("apply_fixes", props(worst))
        feedback = self.ask("what is my feedback status?", persona="business_owner")
        self.assertEqual(feedback["matches"], ["fb_loop"])


    def test_FR_ASK1_AC_25_a_map_answers_footer_names_the_map_not_the_records(self):
        from kernel import who_acted

        self.assertEqual(who_acted.for_answer(self.factory, None, {"by": "map"})["source"], "the cockpit map")
        self.assertEqual(who_acted.for_answer(self.factory, None, {"by": "rule"})["source"], "the records")


class WordingTest(unittest.TestCase):
    def test_FR_ASK1_AC_25_sentences_end_with_one_stop_and_a_place_is_not_spliced(self):
        from kernel.control_words import said
        from kernel.say_join import clause, sentence

        self.assertEqual(sentence("counted as leaks."), "counted as leaks.")
        self.assertEqual(sentence("so nothing was sent: "), "so nothing was sent.")
        self.assertEqual(clause("(confidential:console)."), "(confidential:console)")
        line = said({"label": "See the runs", "where": "Agent operations: any figure, bar or tool",
                     "does": "opens the agent runs behind that figure"})
        self.assertEqual(line, '"See the runs" is in the Agent operations (any figure, bar or tool): it opens the '
                               "agent runs behind that figure.")


class CutTest(AskCase):
    def test_FR_ASK1_AC_25_a_text_cut_to_fit_never_leaves_a_bracket_open(self):
        from kernel import heal_wiring, incidents
        from kernel.say_join import short, tidy

        self.assertEqual(short("3 need a look, 14 judged not secret (14 by rule) (900 of 950 files checked)", 45),
                         "3 need a look, 14 judged not secret…")
        self.assertEqual(short("fits whole", 40), "fits whole")
        self.assertEqual(short("Which rule does it break? (C-0006: a key in the source [AS-3])", 40),
                         "Which rule does it break?")
        p = self.shop()
        incidents.open_incident(self.factory, kind="check_failed", where="check:secrets",
                                message="failed: 3 need a look, 14 judged not secret (14 by rule) (900 of 950 files "
                                        "checked)", project=p.pid, person=PERSON, persona="developer")
        label = heal_wiring.next_actions(p)[0]["label"]
        self.assertEqual(label.count("("), label.count(")"), label)
        self.assertTrue(label.endswith("…"), label)
        status = self.ask("what is the status?", persona="business_owner", project=p.pid)["answer"]
        self.assertNotRegex(status, r"\(\d+\.", status)
        self.assertNotIn("….", status)
        self.assertIn("judged not secret…", status)              # the cut is still said
        health = self.ask("is it healthy?", project=p.pid)["answer"]
        opened = health.split("Open incidents: ", 1)[-1].split(". Next", 1)[0]
        self.assertEqual(opened.count("("), opened.count(")"), health)
        self.assertEqual(tidy("not secret…. Next: break?. Done."), "not secret… Next: break? Done.")

    def test_FR_ASK1_AC_31_a_check_that_is_not_on_has_no_last_run_to_report(self):
        p = self.shop({"tests/test_ok.py": "def test_ok():\n    pass\n"})
        self.run_check(p, "secrets")
        out = self.ask("what did the last test run say?", project=p.pid)
        self.assertIn("tests check is not on", out["answer"])
        self.assertNotIn("Secret scan", out["answer"])
        self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/checks")


class FinnishTest(AskCase):
    def test_FR_ASK1_AC_26_finnish_questions_route_through_the_same_answers_as_english(self):
        from kernel.ask_state_fi import english

        p = self.shop({"tests/test_ok.py": "def test_ok():\n    pass\n"})
        Canon(p).card("change", "Take the export change")
        for fi, en in (("onko CI kunnossa", "is CI set up?"), ("mitä taululla on", "what is on the board?"),
                       ("onko jotain rikki?", "is it healthy?"), ("mikä estää?", "what is blocking it?"),
                       ("onko salaisuuksia koodissa?", "are there secrets in the code?"),
                       ("korjaa testit", "fix the tests"), ("mitä minun pitää päättää?", "what is waiting on me?")):
            a, b = self.ask(fi, persona="product_owner", project=p.pid), self.ask(en, persona="product_owner",
                                                                                  project=p.pid)
            self.assertEqual((a["by"], a["navigate"], props(a)), (b["by"], b["navigate"], props(b)), fi)
            self.assertNotIn("I have no record", a["answer"], fi)
        self.assertIsNone(english("is CI green?"))                    # English words are never read as Finnish
        self.assertEqual(english("testaa yhteys gpu1"), "is gpu1 reachable?")


def _git(cwd, *args, when="2026-01-01T10:00:00"):
    env = dict(os.environ, GIT_AUTHOR_DATE=when, GIT_COMMITTER_DATE=when)
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, env=env)


class FactsTest(AskCase):
    def mirrored(self):
        """An adopted project read from its mirror only: main, a sibling branch committed later, and Rihmasto's own
        commit on the mirror's local main."""
        src = self.tmp / "src"
        src.mkdir()
        _git(src, "init", "-q", "-b", "main")
        (src / "a.txt").write_text("a\n", encoding="utf-8")
        _git(src, "add", "-A")
        _git(src, "-c", "user.name=Dev", "-c", "user.email=d@x", "commit", "-q", "-m", "Main work")
        _git(src, "checkout", "-q", "-b", "other")
        (src / "b.txt").write_text("b\n", encoding="utf-8")
        _git(src, "add", "-A")
        _git(src, "-c", "user.name=Dev", "-c", "user.email=d@x", "commit", "-q", "-m", "Sibling work",
             when="2026-02-01T10:00:00")
        p = self.new(title="Mirrored")
        p.update_meta(source_kind="adopted", upstream="https://example.invalid/acme/mirrored")
        p.write("adopted.json", {"source": "https://example.invalid/acme/mirrored", "source_kind": "url",
                                 "default_branch": "main"})
        repo = p.path("repo.git")
        subprocess.run(["git", "clone", "-q", "--bare", str(src), str(repo)], check=True, capture_output=True)
        for ref in ("main", "other"):
            _git(repo, "update-ref", f"refs/remotes/upstream/{ref}", f"refs/heads/{ref}")
        _git(src, "checkout", "-q", "main")
        (src / "c.txt").write_text("c\n", encoding="utf-8")
        _git(src, "add", "-A")
        _git(src, "-c", "user.name=Rihma kernel", "-c", "user.email=k@x", "commit", "-q", "-m", "Own surface",
             when="2026-03-01T10:00:00")
        _git(repo, "fetch", "-q", str(src), "+main:refs/heads/main")
        return p

    def test_FR_ASK1_AC_27_what_changed_reads_only_the_branch_it_names(self):
        p = self.mirrored()
        out = self.ask("what changed lately?", persona="business_owner", project=p.pid)
        self.assertIn("is on main", out["answer"])
        self.assertIn("Main work", out["answer"])
        self.assertNotIn("Sibling work", out["answer"])
        self.assertNotIn("Own surface", out["answer"])

    def test_FR_ASK1_AC_28_a_duplicate_is_told_by_the_projects_views_rule(self):
        a, b = self.new(title="Translator"), self.new(title="Translator dialect")
        a.update_meta(upstream=str(self.tmp / "translator"))
        b.update_meta(upstream=str(self.tmp / "translator-dialect"))
        with mock.patch("kernel.project_origin.origin", return_value={"url": "https://example.invalid/acme/tr"}):
            out = self.ask("is this a duplicate of another project?", project=a.pid)
        self.assertIn("not a duplicate", out["answer"])
        self.assertNotIn("archive the copy", out["answer"])
        twin = self.new(title="Translator")
        same = self.ask("is this a duplicate of another project?", project=twin.pid)
        self.assertIn("shares its title", same["answer"])

    def test_FR_ASK1_AC_29_a_machine_asked_about_inside_a_project_is_registered_from_that_project(self):
        first, second = self.new(title="App one"), self.new(title="App two")
        for p in (first, second):
            p.update_meta(source_kind="adopted", upstream="gpubox:Desktop/app")
            p.write("adopted.json", {"source": "gpubox:Desktop/app", "source_kind": "path",
                                     "origin": "gpubox:Desktop/app", "default_branch": "main"})
        out = self.ask("is the gpubox reachable?", persona="it", project=second.pid)
        self.assertEqual(out["navigate"]["route"], f"#/p/{second.pid}/itdata")
        reg = next(x for x in out["propose"] if x["action"] == "act")
        self.assertEqual(reg["args"]["call"]["body"]["project"], second.pid)

    def test_FR_ASK1_AC_30_an_adopted_projects_spec_is_its_requirements_and_alignment_not_a_description(self):
        p = self.new(title="Adopted app")
        p.update_meta(source_kind="adopted")
        p.write("contract.json", {"requirements": [{"id": "R-1", "statement": "The existing behaviour is kept"}]})
        for q in ("what's the spec say", "what are the requirements?"):
            out = self.ask(q, persona="product_owner", project=p.pid)
            self.assertEqual(out["by"], "rule", q)
            self.assertIn("1 requirement(s): R-1", out["answer"], q)
            self.assertEqual(out["navigate"]["route"], f"#/p/{p.pid}/align", q)

    def test_FR_ASK1_AC_40_bare_state_phrases_about_tasks_environments_and_the_contract_get_their_records(self):
        p = self.shop()
        p.write("contract.json", {"requirements": [{"id": "R-1", "statement": "Orders are kept", "acceptance": []}],
                                  "tasks": [{"id": "T-001", "title": "Keep the orders", "requirement": "R-1"}]})
        for q, needle in (("open tasks", "task"), ("what are the open tasks?", "task"), ("list open tasks", "task"),
                          ("environments", "environment"), ("which environments?", "environment"),
                          ("the contract", "R-1"), ("what does the contract say?", "R-1"),
                          ("show me the contract", "R-1")):
            out = self.ask(q, persona="product_owner", project=p.pid)
            self.assertEqual(out["by"], "rule", (q, out["answer"][:160]))
            self.assertFalse(described(out), (q, out["answer"][:160]))
            self.assertNotIn("Open a task is in", out["answer"], q)
            self.assertNotIn("Spec & contract shows", out["answer"], q)
            self.assertIn(needle, out["answer"].lower() if needle.islower() else out["answer"], q)
        view = self.ask("what is Spec & contract?", persona="product_owner", project=p.pid)
        self.assertEqual(view["by"], "map")                  # what a view is stays the map's description
        for q in ("contract tests", "which contract checks fail?", "environment variables"):   # M-276: not those
            out = self.ask(q, persona="product_owner", project=p.pid)
            self.assertNotIn("1 requirement(s): R-1", out["answer"], q)
            self.assertNotIn("Enforcement for", out["answer"], q)


if __name__ == "__main__":
    unittest.main()
