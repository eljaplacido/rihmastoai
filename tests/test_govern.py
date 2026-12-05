"""Governance and delivery, now against what it should be per project (FR-GOV1; the owner's FB-0014 for Assessment,
IT checks, Gnomon safety, Enforcement, Releases and destinations, Ledger and evidence, and the Catalogue).

Each area's items say how the project is now and how it should be, with the record and file they rest on and the
fix Rihma proposes; the mode per area (audit and trace, or enforce and apply) is signed and recorded and, set to
enforce, makes what is not as it should be a finding of its family at the gate; the delivery trace follows a report
to its commit, CI run, release, deploy target and where it runs, and says the first hop it cannot know; the ledger
is filterable, each record naming what it signed, and anchoring it is signed; the scorecard's govern area and the
governance fixes go through apply_fixes; Ask Rihma answers the areas' questions from the same reads.
"""

import json
import subprocess
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import enforcement_guard, fixes_hub, scorecard  # noqa: E402
from kernel import govern as g  # noqa: E402
from kernel import govern_chat, govern_ledger, govern_scorecard, govern_trace  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402

AINO = "Aino Example"
ROOT = Path(__file__).resolve().parent.parent


def item(rows, key):
    return next(r for r in rows if r["key"] == key)


class AreasTest(FactoryTestCase):
    def test_FR_GOV1_AC_1_every_area_says_now_and_should_with_its_record_and_its_fix_on_a_real_shaped_project(self):
        p = adopted(self)
        v = g.project_view(self.factory, p)
        self.assertEqual([a["area"] for a in v["areas"]], list(g.AREAS))
        a = {x["area"]: x for x in v["areas"]}
        # never assessed: missing, with the Data area's fix (one owner of re-assessing) and an Ask Rihma line
        assessed = item(a["assessment"]["items"], "assessed")
        self.assertEqual((assessed["state"], assessed["fix"]), ("gap", "data.assessment.missing"))
        self.assertIn("assess", assessed["ask"])
        # the IT checks its type needs are off: missing, with the governance fix that turns them on
        cov = item(a["itops"]["items"], "coverage")
        self.assertEqual((cov["state"], cov["fix"]), ("gap", "govern.itops"))
        self.assertRegex(cov["now"], r"0 of \d+ on")
        # the record of events: intact, never anchored, a fix to anchor it; the witness is IT's setup, suggested
        led = a["ledger"]["items"]
        self.assertEqual(item(led, "chain")["state"], "ok")
        self.assertEqual(item(led, "chain")["ref"], f"L-{len(p.ledger().records()) - 1}")
        self.assertEqual((item(led, "anchored")["state"], item(led, "anchored")["fix"]), ("gap", "govern.anchor"))
        self.assertEqual(item(led, "witness")["state"], "suggested")
        # the catalogue: where it stands and why, said from what was delivered
        self.assertIn(":", item(a["catalogue"]["items"], "state")["why"])
        # the delivery trace: its commit is known from Rihmasto's copy of its code
        self.assertEqual(item(a["delivery"]["items"], "commit")["state"], "ok")
        # every item carries the words a person reads and where it shows
        for x in v["areas"]:
            for it in x["items"]:
                self.assertTrue(it["now"] and it["should"] and it["why"], (x["area"], it))
                self.assertTrue(it["href"] is None or it["href"].startswith("#/"), it)

    def test_FR_GOV1_AC_1_an_assessed_project_is_judged_by_age_revision_integrity_and_serious_findings(self):
        p = adopted(self)
        from kernel import assess

        with self.subTest("assessed now"):
            assess.assess(p, person=AINO, persona="developer")
            rows = g.items(self.factory, p, "assessment", fresh=True)
            self.assertEqual(item(rows, "assessed")["state"], "ok")
            self.assertEqual(item(rows, "assessed")["ref"], "AS-1")
            self.assertEqual(item(rows, "intact")["state"], "ok")
        with self.subTest("three weeks later: it needs a look, with the Data area's fix"):
            self.clock.advance(days=21)
            rows = g.items(self.factory, p, "assessment", fresh=True)
            self.assertEqual((item(rows, "assessed")["state"], item(rows, "assessed")["fix"]),
                             ("look", "data.assessment"))
            self.assertIn("21 days ago", item(rows, "assessed")["now"])
        with self.subTest("a record changed after it was written fails, against the ledger"):
            path = p.path("assessments", "AS-1.json")
            doc = json.loads(path.read_text(encoding="utf-8"))
            doc["notes"] = ["edited afterwards"]
            path.write_text(json.dumps(doc), encoding="utf-8")
            rows = g.items(self.factory, p, "assessment", fresh=True)
            self.assertEqual(item(rows, "intact")["state"], "failing")

    def test_FR_GOV1_AC_1_enforcement_in_production_and_the_posture_set_up_are_said_with_their_fixes(self):
        p = adopted(self)
        p.update_meta(maturity="production")
        rows = g.items(self.factory, p, "enforcement", fresh=True)
        prod = item(rows, "production")
        self.assertEqual((prod["state"], prod["fix"], prod["fix_args"]), ("gap", "govern.enforce", {"preset": "split"}))
        self.assertIn("advise", prod["now"])
        posture = g.items(self.factory, p, "posture", fresh=True)
        self.assertEqual(len(posture), 1)
        self.assertIn(posture[0]["state"], ("suggested", "unavailable"))
        if posture[0]["state"] == "suggested":
            self.assertEqual((posture[0]["fix"], posture[0]["fix_args"]), ("govern.posture.init", {"suggestion": "GP-init"}))


class ModeTest(FactoryTestCase):
    def test_FR_GOV1_AC_2_audit_or_enforce_is_signed_scoped_and_holds_at_the_gate_only_when_enforced(self):
        p = adopted(self)
        self.assertEqual(g.mode(self.factory, p, "ledger")["mode"], "audit")
        self.assertEqual(g.mode(self.factory, p, "ledger")["scope"], "default")
        self.assertEqual(enforcement_guard.findings(p)["governance"], [])        # audit: nothing reaches the gate
        with self.assertRaises(DecisionRefused):
            g.set_mode(self.factory, p, "ledger", "enforce", person=AINO, persona="end_user")
        with self.assertRaises(DecisionRefused):
            g.set_mode(self.factory, p, "ledger", "enforce", person="factory", persona="compliance")
        with self.assertRaises(ValueError):
            g.set_mode(self.factory, p, "ledger", "loudly", person=AINO, persona="compliance")
        before = len(p.ledger().records())
        out = g.set_mode(self.factory, p, "ledger", "enforce", person=AINO, persona="compliance", reason="audit due")
        self.assertEqual((out["mode"]["mode"], out["mode"]["scope"]), ("enforce", "project"))
        rec = p.ledger().records()[before]["event"]
        self.assertEqual((rec["kind"], rec["payload"]["area"], rec["payload"]["person"]), (g.KIND, "ledger", AINO))
        found = enforcement_guard.findings(p)["governance"]
        self.assertTrue(any("never anchored" in f for f in found), found)        # enforced: the gap is a finding
        # the platform's default reaches every project without its own choice, and says so
        other = adopted(self, title="Second desk")
        g.set_mode(self.factory, None, "itops", "enforce", person=AINO, persona="it")
        self.assertEqual((g.mode(self.factory, other, "itops")["mode"], g.mode(self.factory, other, "itops")["scope"]),
                         ("enforce", "platform"))
        # an enforced area's fixes lead: its own fix id, P1
        ids = {f.id: f for f in govern_scorecard.provide(self.factory)}
        self.assertEqual(ids["govern.anchor.enforced"].priority, "P1")
        self.assertIn(p.pid, ids["govern.anchor.enforced"].projects)
        self.assertNotIn(p.pid, ids["govern.anchor"].projects)

    def test_FR_GOV1_AC_2_the_enforcement_area_s_mode_is_its_levels_preset(self):
        p = adopted(self)
        g.set_mode(self.factory, p, "enforcement", "enforce", person=AINO, persona="compliance")
        m = g.mode(self.factory, p, "enforcement")
        self.assertEqual((m["mode"], m["scope"]), ("enforce", "project"))
        from kernel import enforcement as ke

        self.assertEqual(ke.cell(self.factory, p, "prod", "security")["level"], "enforce")
        self.assertEqual(ke.cell(self.factory, p, "dev", "security")["level"], "advise")


class TraceTest(FactoryTestCase):
    def test_FR_GOV1_AC_3_the_trace_follows_a_change_hop_by_hop_and_names_the_first_it_cannot_know(self):
        p = adopted(self)
        t = govern_trace.trace(self.factory, p, deep=True)
        self.assertEqual([h["key"] for h in t["hops"]], [k for k, _ in govern_trace.HOPS])
        hops = {h["key"]: h for h in t["hops"]}
        self.assertEqual(hops["commit"]["state"], "ok")
        self.assertEqual(len(t["commit"]), 40)
        self.assertEqual(hops["ci"]["state"], "gap")                     # no CI check on: said, with Health's fix
        self.assertEqual(hops["ci"]["fix"], "health.enable.ci")
        self.assertEqual(t["gap"], "ci")
        self.assertIn("ci run", t["said"].lower())
        self.assertIn(hops["release"]["state"], ("na", "look"))
        self.assertIn(hops["running"]["state"], ("not_measured",))
        # a CI run Health read on that very commit makes the hop known, passing
        p.write("checks.json", {"enabled": {"ci": {"kind": "ci", "config": {}, "every": "1d"}}})
        p.write("checks/results.json", {"ci": [{"verdict": "passed", "summary": "verify on main: success (gh run "
                                                "list)", "commit": t["commit"], "at": "2026-11-22T11:00:00Z"}]})
        t2 = govern_trace.trace(self.factory, p)
        ci = next(h for h in t2["hops"] if h["key"] == "ci")
        self.assertEqual((ci["state"], ci["ref"]), ("ok", t["commit"][:12]))
        self.assertNotEqual(t2["gap"], "ci")

    def test_FR_GOV1_AC_3_rihmasto_s_own_feedback_is_followed_from_the_report_to_running_here(self):
        from kernel import feedback_loop

        head = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True,
                              cwd=Path(__file__).resolve().parent.parent).stdout.strip()
        if not head:
            self.skipTest("not a git checkout")
        from kernel.learn import factory_project

        home = factory_project(self.factory)
        item_ = feedback_loop.report(self.factory, words="The map shows nothing", person=AINO, persona="developer")
        feedback_loop.update(self.factory, item_["id"], state="fixed", by="Claude Code", commit=head,
                             summary="the map reads its records")
        t = govern_trace.trace(self.factory, home, item_["id"])
        hops = {h["key"]: h for h in t["hops"]}
        self.assertEqual((hops["report"]["state"], hops["report"]["ref"]), ("ok", item_["id"]))
        self.assertEqual(hops["commit"]["state"], "ok")
        self.assertEqual(hops["running"]["state"], "ok")                 # the commit is in the code this runs
        with self.assertRaises(KeyError):
            govern_trace.trace(self.factory, home, "FB-9999")


class LedgerTest(FactoryTestCase):
    def test_FR_GOV1_AC_4_the_ledger_filters_names_what_each_record_signed_and_anchoring_is_signed(self):
        p = adopted(self)
        out = govern_ledger.rows(p, limit=5)
        self.assertEqual(out["records"], len(p.ledger().records()))
        self.assertEqual(len(out["rows"]), min(5, out["records"]))
        self.assertTrue(out["kinds"] and out["people"])
        first = out["rows"][0]
        self.assertEqual(first["ref"], f"L-{first['seq']}")
        self.assertFalse(first["anchored"])
        kind = out["kinds"][0]["kind"]
        only = govern_ledger.rows(p, kind=kind)
        self.assertTrue(all(r["kind"] == kind for r in only["rows"]))
        self.assertEqual(only["matched"], out["kinds"][0]["count"])
        self.assertEqual(govern_ledger.rows(p, words="no such words anywhere")["rows"], [])
        older = govern_ledger.rows(p, limit=2, before=out["rows"][0]["seq"])
        self.assertTrue(all(r["seq"] < out["rows"][0]["seq"] for r in older["rows"]))
        with self.assertRaises(DecisionRefused):
            govern_ledger.anchor(p, person=AINO, persona="end_user")
        done = govern_ledger.anchor(p, person=AINO, persona="compliance")
        recs = p.ledger().records()
        self.assertEqual(recs[-1]["event"]["kind"], "ledger_anchored")        # who anchored, then the anchor
        self.assertEqual(done["anchor"]["seq"], recs[-1]["seq"])             # the anchor vouches for that record
        self.assertTrue(done["check"]["intact"])
        self.assertIn("Anchored at L-", done["said"])
        self.assertTrue(govern_ledger.rows(p, limit=1)["rows"][0]["anchored"])
        anchored = item(g.items(self.factory, p, "ledger", fresh=True), "anchored")
        self.assertEqual(anchored["state"], "ok")


class ScorecardAndFixesTest(FactoryTestCase):
    def test_FR_GOV1_AC_5_the_scorecard_s_govern_area_and_its_fixes_cover_every_project(self):
        p = adopted(self)
        built = self.new(title="Built here")
        grid = scorecard.grid(self.factory, "govern")
        self.assertEqual([c["key"] for c in grid["columns"]], list(g.AREAS))
        rows = {r["project"]: r for r in grid["rows"]}
        self.assertIn(p.pid, rows)
        self.assertIn(built.pid, rows)
        cell = rows[p.pid]["cells"]["ledger"]
        self.assertEqual((cell["state"], cell["fix"]), ("gap", "govern.anchor"))
        self.assertTrue(cell["evidence_href"].startswith(f"#/p/{p.pid}/ledger"))
        fx = {f["id"]: f for f in fixes_hub.suggest(self.factory) if f["area"] == "govern"}
        self.assertIn("govern.anchor", fx)
        self.assertIn(p.pid, fx["govern.anchor"]["projects"])
        # a project with no code held and a young ledger is not asked to anchor yet (it is said, and offered later)
        self.assertNotIn(built.pid, fx["govern.anchor"]["projects"])
        young = item(g.items(self.factory, built, "ledger"), "anchored")
        self.assertEqual((young["state"], young["fix"]), ("ok", None))
        self.assertIn("not anchored yet", young["now"])
        self.assertIsNone(rows[built.pid]["cells"]["ledger"].get("fix"))
        self.assertTrue(all(w.startswith("projects/") for ws in fx["govern.anchor"]["writes"].values() for w in ws))
        # the item's fix is resolved to the one the hub serves for the project (one per cause)
        rows_ = g.items(self.factory, p, "ledger")
        served = govern_scorecard.resolve(self.factory, p, rows_)
        self.assertEqual(item(rows_, "anchored")["fix"], "govern.anchor")
        self.assertIn("govern.anchor", served)


class ChatTest(FactoryTestCase):
    def test_FR_GOV1_AC_6_ask_rihma_answers_the_areas_questions_from_the_records(self):
        p = adopted(self)
        a = govern_chat.answer(self.factory, "how is Loans of the data desk governed?", None, "compliance")
        self.assertIn("Loans of the data desk", a["answer"])
        self.assertIn("governance areas need you", a["answer"])
        self.assertTrue(any(x.get("action") == "act" and x["args"]["op"] == "apply_fixes" for x in a["propose"]), a)
        m = govern_chat.answer(self.factory, "enforce the ledger on Loans of the data desk", None, "compliance")
        prop = next(x for x in m["propose"] if x.get("action") == "act")
        self.assertEqual((prop["args"]["op"], prop["args"]["mode"], prop["args"]["area"], prop["args"]["project"]),
                         ("set_govern_mode", "enforce", "ledger", p.pid))
        self.assertEqual(prop["args"]["call"]["path"], "/api/govern/mode")
        an = govern_chat.answer(self.factory, "is the ledger anchored?", p, "compliance")
        self.assertIn("0 anchor(s)", an["answer"])
        self.assertTrue(any(x.get("args", {}).get("op") == "anchor_ledger" for x in an["propose"]))
        tr = govern_chat.answer(self.factory, "trace the latest fix to production", p, "developer")
        self.assertIn("Followed from", tr["answer"])
        self.assertEqual(tr["navigate"]["route"], f"#/p/{p.pid}/releases")
        cat = govern_chat.answer(self.factory, "which projects are in use?", None, "business_owner")
        self.assertIn("Loans of the data desk", cat["answer"])
        self.assertIsNone(govern_chat.answer(self.factory, "how well is Gnomon governing this project?", p, "developer"))


class ReviewFindingsTest(FactoryTestCase):
    """What an adversarial review on a copy of a real home found (FR-GOV1), each kept from coming back."""

    def test_FR_GOV1_AC_3_a_ref_that_is_not_a_report_or_a_commit_never_reaches_git(self):
        p = adopted(self)
        out = p.path("written-by-git.txt")
        for ref in (f"--output={out}", "--output=../x.txt", "HEAD~1", "../../etc", "main"):
            with self.subTest(ref=ref), self.assertRaises(KeyError):
                govern_trace.trace(self.factory, p, ref)
        self.assertFalse(out.exists())
        self.assertFalse(p.path("x.txt").exists())
        head = govern_trace.trace(self.factory, p)["commit"]
        t = govern_trace.trace(self.factory, p, head[:10])                 # a commit by its hash is still followed
        self.assertEqual(next(h for h in t["hops"] if h["key"] == "commit")["state"], "ok")
        unknown = govern_trace.trace(self.factory, p, "deadbeef")          # a hash not in its code: no hop is known
        self.assertNotIn("known up to", unknown["said"])
        self.assertIn("fix commit: deadbeef", unknown["said"])

    def test_FR_GOV1_AC_3_a_project_without_code_says_so_and_never_shows_a_raw_error(self):
        built = self.new(title="Built here")
        t = govern_trace.trace(self.factory, built)
        hops = {h["key"]: h for h in t["hops"]}
        self.assertEqual(hops["commit"]["state"], "na")
        self.assertIn("Attach or adopt its repository", hops["commit"]["said"])
        self.assertEqual(hops["ci"]["state"], "na")
        for h in t["hops"]:
            self.assertNotRegex(h["said"], r"[A-Z][a-z]+(Refused|Error)\b", h)

    def test_FR_GOV1_AC_3_the_commit_hop_names_no_folder_of_this_machine(self):
        p = adopted(self)
        commit = next(h for h in govern_trace.trace(self.factory, p)["hops"] if h["key"] == "commit")
        self.assertEqual(commit["source"], "repo.git")
        self.assertNotIn(str(self.factory.home), json.dumps(commit))

    def test_FR_GOV1_AC_6_ask_rihma_acts_on_the_natural_questions_and_never_asks_to_type_a_command(self):
        from kernel.learn import factory_project

        p = adopted(self)
        cat = govern_chat.answer(self.factory, "what is in a pilot or proposed?", None, "business_owner")
        self.assertIsNotNone(cat)
        self.assertIn("Loans of the data desk", cat["answer"])
        live = govern_chat.answer(self.factory, "is my fix running in production?", p, "business_owner")
        self.assertIsNotNone(live)
        self.assertIn("Followed from", live["answer"])
        # the first unknown hop with a fix is proposed, not only described
        tr = govern_chat.answer(self.factory, "trace the latest fix to production", p, "developer")
        self.assertTrue(any(x.get("args", {}).get("op") == "apply_fixes" for x in tr["propose"]), tr)
        self.assertIn("confirm Rihma's fix", tr["answer"])
        an = govern_chat.answer(self.factory, "is the ledger anchored?", p, "compliance")
        self.assertNotIn("rihmasto ledger anchor", an["answer"])
        self.assertNotIn("`", an["answer"])
        factory_project(self.factory).log("note", {"what": "a record of Rihmasto's own"})
        own = govern_chat.answer(self.factory, "is the ledger anchored?", None, "compliance")
        prop = next(x for x in own["propose"] if x.get("action") == "act")        # Rihmasto's own: through its fix
        self.assertEqual((prop["args"]["op"], prop["args"]["fixes"]), ("apply_fixes", ["govern.anchor"]))

    def test_FR_GOV1_AC_6_enforce_governance_everywhere_proposes_each_area_s_mode(self):
        adopted(self)
        a = govern_chat.answer(self.factory, "enforce governance everywhere", None, "business_owner")
        props = [x for x in a["propose"] if x.get("action") == "act"]
        self.assertEqual({x["args"]["op"] for x in props}, {"set_govern_mode"})
        self.assertEqual({x["args"]["area"] for x in props}, set(g.AREAS) - {"delivery"})
        self.assertTrue(all(x["args"]["mode"] == "enforce" and "project" not in x["args"] for x in props))

    def test_FR_GOV1_AC_4_every_id_offered_as_a_link_opens_and_older_records_end(self):
        from kernel import record_trail

        p = adopted(self)
        p.log("incident_opened", {"id": "I-0042", "summary": "a check failed"})       # an id the trail does not hold
        out = govern_ledger.rows(p, limit=500)
        named = [s for r in out["rows"] for s in r["signed"]]
        self.assertTrue(named)
        for s in named:
            if s["opens"]:
                record_trail.record(p, s["id"])                        # never a 404 behind a link
            else:
                with self.assertRaises(KeyError):
                    record_trail.record(p, s["id"])
        self.assertIn("I-0042", [s["id"] for s in named if not s["opens"]])
        self.assertFalse(out["more"])
        first = govern_ledger.rows(p, limit=2)
        self.assertTrue(first["more"])
        rest = govern_ledger.rows(p, limit=500, before=first["rows"][-1]["seq"])
        self.assertFalse(rest["more"])
        self.assertEqual(len(rest["rows"]) + 2, out["matched"])

    def test_FR_GOV1_AC_2_the_enforcement_mode_reads_as_one_sentence(self):
        p = adopted(self)
        g.set_mode(self.factory, p, "enforcement", "enforce", person=AINO, persona="compliance")
        means = g.mode(self.factory, p, "enforcement")["means"]
        self.assertNotIn("; What", means)
        self.assertRegex(means, r"^\d+ of \d+ levels review or hold\. What is not")


class LedgerActivityTest(FactoryTestCase):
    """M-211, M-244: the ledger's activity by day and by kind of actor, and a deep link lands on its record."""

    @staticmethod
    def counted(p):
        """The records by day, the undated ones, and by kind of actor, counted here from the ledger itself."""
        from collections import Counter

        from kernel.run_events import normalise

        evs = [e for e in (normalise(r, p.pid) for r in p.ledger().records()) if e is not None]
        days = Counter(str(e["ended"])[:10] for e in evs if e.get("ended"))
        actors = Counter(str((e["who"] or {}).get("kind") or "system") for e in evs)
        return dict(days), len(evs) - sum(days.values()), dict(actors)

    def test_FR_GOV1_AC_9_activity_by_day_and_actor_kind_match_the_records_and_seq_lands_on_the_record(self):
        p = adopted(self)
        self.factory.clock.advance(days=2)
        p.log("note_added", {"person": AINO, "persona": "developer", "text": "a later day"})
        self.factory.clock.advance(days=1)
        p.log("note_added", {"person": AINO, "persona": "developer", "text": "and another"})
        by_day, undated, by_actor = self.counted(p)
        out = govern_ledger.rows(p, limit=500)
        self.assertEqual({d["day"]: d["count"] for d in out["days"] if d["count"]}, by_day)
        self.assertGreaterEqual(len(by_day), 3)
        self.assertEqual(out["undated"], undated)
        self.assertEqual({a["kind"]: a["count"] for a in out["actors"]}, by_actor)
        people = govern_ledger.rows(p, actor="person", limit=500)
        self.assertEqual(people["matched"], by_actor["person"])
        self.assertTrue(people["rows"] and all(r["who"]["kind"] == "person" for r in people["rows"]))
        self.assertEqual(people["filter"]["actor"], "person")
        # a deep link to record 1 (?seq=1 or /L-1) pages to it, however many records are newer
        at = govern_ledger.rows(p, seq=1, limit=3)
        self.assertEqual((at["focus"], at["rows"][0]["seq"], at["rows"][0]["ref"]), (1, 1, "L-1"))
        self.assertIsNone(govern_ledger.rows(p, limit=3).get("focus"))

    def test_FR_GOV1_AC_9_the_ledger_items_link_to_the_record_they_rest_on(self):
        p = adopted(self)
        led = g.items(self.factory, p, "ledger", fresh=True)
        head = len(p.ledger().records()) - 1
        self.assertEqual(item(led, "chain")["href"], f"#/p/{p.pid}/ledger?seq={head}")
        self.assertIn("kind=ledger_anchored", item(led, "anchored")["href"])
        self.assertIn("kind=ledger_anchored", item(led, "witness")["href"])

    def test_FR_GOV1_AC_9_the_ledger_activity_and_every_governance_control_are_in_the_ui_map(self):
        """UI and chat parity: Ask Rihma and the parity map can point at every control the governance views carry,
        the ledger's activity strip and kind-of-actor filter among them; the governance areas are named in full."""
        import re

        ui = json.loads((ROOT / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))
        controls = {c["id"]: c for c in ui["controls"]}
        js = (ROOT / "cockpit" / "static" / "govern.js").read_text(encoding="utf-8")
        used = set(re.findall(r'"data-control":\s*"([a-z0-9_]+)"', js))
        self.assertIn("ledger_activity", used)
        self.assertEqual(sorted(used - set(controls)), [])
        act = controls["ledger_activity"]
        self.assertIn("Ledger", act["where"])
        for words in ("per day", "kind of actor", "?seq=", "/L-"):
            self.assertIn(words, act["does"])
        self.assertTrue({"ledger activity", "who acted", "link to a ledger record"} <= set(act["synonyms"]))
        views = {v["id"]: v for v in ui["views"]}
        for meta in g.AREAS.values():
            self.assertIn(meta["title"].lower(), views["govern_all"]["purpose"].lower(), meta["title"])
            self.assertIn(meta["title"].lower(), controls["govern_mode"]["where"].lower(), meta["title"])
        self.assertIn("people in the loop", views["govern_all"]["synonyms"])
        from kernel.assistant import ask

        p = adopted(self)
        for question in ("Where do I filter the ledger by kind of actor?", "Where do I see the records per day in the ledger?"):
            out = ask(self.factory, question, persona="compliance", project_id=p.pid)
            self.assertEqual(out["navigate"], {"route": f"#/p/{p.pid}/ledger", "control": "ledger_activity"}, question)


class HitlAreaTest(FactoryTestCase):
    """M-244: People in the loop is a governance area: who must answer answers in time, at the level the stages
    need."""

    def test_FR_GOV1_AC_1_people_in_the_loop_says_late_required_answers_advised_families_and_not_measured(self):
        from kernel import enforcement as ke
        from kernel import hitl

        self.assertIn("hitl", g.AREAS)
        self.assertEqual((g.AREAS["hitl"]["title"], g.AREAS["hitl"]["view"]), ("People in the loop", "loop"))
        p = adopted(self)
        none = g.items(self.factory, p, "hitl", fresh=True)
        self.assertEqual([r["state"] for r in none], ["not_measured"])         # nothing set: never a zero
        ke.set_levels(self.factory, p, preset="split", person=AINO, persona="compliance", reason="stages")
        gaps = [r for r in g.items(self.factory, p, "hitl", fresh=True) if r["state"] == "gap"]
        self.assertEqual(sorted(r["fix_args"]["family"] for r in gaps), sorted(hitl.CHECK_FAMILIES))
        self.assertTrue(all(r["fix"] == f"govern.hitl.{r['fix_args']['family']}"
                            and r["fix_args"]["level"] == "require" for r in gaps))
        for fam in hitl.CHECK_FAMILIES:
            hitl.set_level(p, fam, "require", person=AINO, persona="compliance")
        hitl.ask(p, text="May we keep the loan history for five years?", kind="decision", family="legal",
                 options=["Yes", "No"], to_persona="compliance", person=AINO, persona="developer")
        rows = g.items(self.factory, p, "hitl", fresh=True)
        self.assertFalse([r for r in rows if r["state"] == "gap"])
        self.assertEqual(item(rows, "answers:legal")["state"], "ok")           # asked just now: in time
        self.factory.clock.advance(hours=30)
        late = item(g.items(self.factory, p, "hitl", fresh=True), "answers:legal")
        self.assertEqual(late["state"], "look")
        self.assertIn("compliance", late["now"])
        self.assertEqual(late["href"], f"#/p/{p.pid}/loop")
        self.factory.clock.advance(hours=60)
        self.assertEqual(item(g.items(self.factory, p, "hitl", fresh=True), "answers:legal")["state"], "failing")
        for r in g.items(self.factory, p, "hitl", fresh=True):
            self.assertTrue(r["now"] and r["should"] and r["why"], r)
        grid = scorecard.grid(self.factory, "govern")
        self.assertIn("hitl", [c["key"] for c in grid["columns"]])
        self.assertEqual(govern_chat._area_named("who must answer here?"), "hitl")
        self.assertEqual(govern_chat._area_named("is the hitl enforced?"), "hitl")
        self.assertEqual(govern_chat._area_named("audit people in the loop"), "hitl")

    def test_FR_GOV1_AC_5_each_family_left_at_advise_has_its_own_require_fix(self):
        """Every gap row's fix requires that row's family: several families advised on one project never share one
        fix whose arguments name only the last of them."""
        from kernel import enforcement as ke
        from kernel import hitl

        p = adopted(self)
        ke.set_levels(self.factory, p, preset="split", person=AINO, persona="compliance", reason="stages")
        fx = {f["id"]: f for f in fixes_hub.suggest(self.factory, p) if f["area"] == "govern"}
        rows = [r for r in g.items(self.factory, p, "hitl", fresh=True) if r["state"] == "gap"]
        self.assertEqual(len(rows), len(hitl.CHECK_FAMILIES))
        served = govern_scorecard.resolve(self.factory, p, rows)
        for r in rows:
            fam = r["key"].split(":", 1)[1]
            with self.subTest(row=r["key"]):
                self.assertEqual(r["fix"], f"govern.hitl.{fam}")
                self.assertIn(r["fix"], fx)
                self.assertEqual(served[r["fix"]]["op"], "hitl_enforce")
                self.assertEqual(served[r["fix"]]["args"][p.pid], {"family": fam, "level": "require"})
                self.assertIn(fam, r["why"])


class RoutesTest(CockpitTestCase):
    def test_FR_GOV1_AC_7_the_routes_read_every_project_and_the_writes_are_signed(self):
        p = adopted(self)
        status, out, _ = self.call("GET", "/api/govern")
        self.assertEqual(status, 200, out)
        self.assertEqual([a["area"] for a in out["areas_said"]], list(g.AREAS))
        self.assertIn(p.pid, [r["project"] for r in out["rows"]])
        status, one, _ = self.call("GET", f"/api/projects/{p.pid}/govern?area=ledger")
        self.assertEqual(status, 200, one)
        self.assertIn("govern.anchor", one["fixes"])
        status, _, _ = self.call("GET", f"/api/projects/{p.pid}/govern?area=nowhere")
        self.assertEqual(status, 404)
        status, t, _ = self.call("GET", f"/api/projects/{p.pid}/govern/trace")
        self.assertEqual((status, len(t["hops"])), (200, 6), t)
        status, led, _ = self.call("GET", f"/api/projects/{p.pid}/govern/ledger?limit=3&q=adopt")
        self.assertEqual(status, 200, led)
        self.assertLessEqual(len(led["rows"]), 3)
        self.assertIn("check", led["anchors"])
        status, out, _ = self.call("POST", "/api/govern/mode", {"area": "ledger", "mode": "enforce", "project": p.pid,
                                                                "person": "factory", "persona": "compliance"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", "/api/govern/mode", {"area": "ledger", "mode": "enforce", "project": p.pid,
                                                                "person": AINO, "persona": "compliance"})
        self.assertEqual(status, 200, out)
        self.assertIn("enforce and apply", out["said"])
        status, out, _ = self.call("POST", f"/api/projects/{p.pid}/ledger/anchor", {"person": AINO,
                                                                                    "persona": "compliance"})
        self.assertEqual(status, 201, out)
        self.assertTrue(out["check"]["intact"])
        # the fix applies through the project's own route, signed once
        status, out, _ = self.call("POST", "/api/fixes/apply", {"fixes": ["govern.itops"], "projects": [p.pid],
                                                                "person": AINO, "persona": "it"})
        self.assertEqual(status, 200, out)
        self.assertEqual([a["project"] for a in out["applied"]], [p.pid])
        self.assertEqual(item(g.items(self.factory, p, "itops", fresh=True), "coverage")["state"], "ok")


if __name__ == "__main__":
    unittest.main()
