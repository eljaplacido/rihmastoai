"""What a project's code connects to that its plan does not declare (FR-ITD1-AC-9): kernel/integration_detect.py,
its routes, Ask Rihma and the command line."""

from __future__ import annotations

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from factory_fakes import SPEC, FactoryTestCase, script  # noqa: E402
import platform_fakes  # noqa: E402
from platform_fakes import attach, orders_code  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import integration_detect as detect  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.compile import compile_project  # noqa: E402
from kernel.intake import intake  # noqa: E402
from kernel.model import FakeModel  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402
from kernel.spec import make_spec  # noqa: E402

IDEA = "Show the picking team which customer orders are open, read from our orders database."


def analyst() -> FakeModel:
    def answer(prompt: str, role: str) -> str:
        if "You turn a brief into a software specification" in prompt:
            return "```json\n" + json.dumps(dict(SPEC)) + "\n```"
        return script(prompt, role)
    return FakeModel(answer)


def planned(case: FactoryTestCase) -> object:
    """A planned project whose code (a part, read where it is) connects to a database its plan does not declare."""
    case.enterContext(mock.patch.dict(os.environ, {ROOTS_ENV: str(case.tmp)}))
    p = case.new(mode="assume")
    intake(p, IDEA, model=analyst(), requested_by="Aino")
    make_spec(p, model=analyst())
    attach(p, orders_code(case.tmp / "orders-code"))
    return p


def events(p: object, kind: str) -> list:
    return [r["event"]["payload"] for r in p.ledger().records() if r["event"]["kind"] == kind]


class IntegrationDetectTest(FactoryTestCase):
    def test_FR_ITD1_AC_9_the_code_shows_a_database_the_plan_does_not_declare_with_its_evidence(self):
        p = planned(self)
        got = detect.compare(p)
        keys = {i["key"]: i for i in got["detected_not_declared"]}
        self.assertTrue({"image:postgres", "driver:postgres", "setting:ORDERS_DB", "image:redis"} <= set(keys), keys)
        orders = keys["setting:ORDERS_DB"]
        self.assertEqual((orders["kind_guess"], orders["proposal"]["name"]), ("postgres", "orders_db"))
        self.assertEqual(orders["proposal"]["credentials"], ["ORDERS_DB_PASSWORD"])     # a name, never its value
        self.assertIn("orders-code/.env.example:1", orders["evidence"])
        self.assertIn("orders-code/docker-compose.yml:3", keys["image:postgres"]["evidence"])
        self.assertIn("orders-code/requirements.txt:1", keys["driver:postgres"]["evidence"])
        self.assertEqual(keys["image:postgres"]["proposal"]["name"], "orders_db")       # one database, one name
        self.assertIsNone(keys["image:redis"]["proposal"])                              # not a declarable kind yet
        self.assertEqual(keys["image:redis"]["note"], "not a declarable kind yet")
        self.assertNotIn("setting:POSTGRES", keys)          # the database container's own settings are not the app's
        text = json.dumps(got)
        self.assertNotIn("change-me", text)                 # a setting's value is never read into what is said
        self.assertNotIn("postgres://db/orders", text)
        self.assertTrue(got["plan_open"])
        self.assertTrue(got["not_measured_why"])            # no assessment yet: its routes are not measured, said why

    def test_FR_ITD1_AC_9_declaring_on_the_open_plan_adds_its_requirement_and_matches_the_code(self):
        p = planned(self)
        with self.assertRaises(DecisionRefused):
            detect.declare_from(p, "setting:ORDERS_DB", person="assistant", persona="developer")
        out = detect.declare_from(p, "setting:ORDERS_DB", person="Aino", persona="developer")
        self.assertEqual((out["how"], out["requirement"]), ("declared", "INT-ORDERS-DB"))
        spec = p.read("spec.json")
        self.assertEqual([d["name"] for d in spec["integrations"]], ["orders_db"])
        self.assertTrue(any(r["id"] == "INT-ORDERS-DB" for r in spec["requirements"]))
        got = detect.compare(p)
        matched = {i["key"] for i in got["matched"]}
        self.assertTrue({"setting:ORDERS_DB", "image:postgres", "driver:postgres"} <= matched, got["matched"])
        self.assertEqual(got["declared_not_seen"], [])
        with self.assertRaises(KeyError):
            detect.declare_from(p, "image:nothing", person="Aino", persona="developer")
        with self.assertRaises(ValueError):
            detect.declare_from(p, "image:redis", person="Aino", persona="developer")

    def test_FR_ITD1_AC_9_on_a_compiled_plan_it_is_filed_as_a_change_and_a_dismissal_stays(self):
        p = planned(self)
        compile_project(p)
        out = detect.declare_from(p, "setting:ORDERS_DB", person="Aino", persona="developer")
        self.assertEqual(out["how"], "change")
        self.assertEqual(events(p, "change_submitted")[-1]["person"], "Aino")
        self.assertFalse(any(d.get("name") == "orders_db" for d in p.read("spec.json").get("integrations") or []))
        with self.assertRaises(ValueError):
            detect.dismiss(p, "image:redis", reason=" ", person="Aino", persona="developer")
        detect.dismiss(p, "image:redis", reason="a cache, not a data source", person="Aino", persona="developer")
        got = detect.compare(p)
        self.assertNotIn("image:redis", {i["key"] for i in got["detected_not_declared"]})
        self.assertEqual([i["key"] for i in got["dismissed"]], ["image:redis"])
        rec = events(p, "integration_detected_dismissed")[-1]
        self.assertEqual((rec["key"], rec["by"]), ("image:redis", "Aino"))

    def test_FR_ITD1_AC_9_a_second_database_of_a_declared_kind_is_still_offered_for_declaration(self):
        p = planned(self)
        detect.declare_from(p, "setting:ORDERS_DB", person="Aino", persona="developer")
        code = self.tmp / "orders-code"
        (code / ".env.example").write_text(platform_fakes.ENV_EXAMPLE + "BILLING_DB_URL=postgres://x/billing\n",
                                           encoding="utf-8")
        got = detect.compare(p)
        todo = {i["key"]: i for i in got["detected_not_declared"]}
        self.assertIn("setting:BILLING_DB", todo, got["matched"])           # not hidden by orders_db, also postgres
        self.assertEqual(todo["setting:BILLING_DB"]["proposal"]["name"], "billing_db")
        self.assertIn("setting:ORDERS_DB", {i["key"] for i in got["matched"]})
        billing = {"key": "setting:BILLING_DB", "kind_guess": "postgres", "proposal": {"name": "billing_db"}}
        self.assertIsNone(detect._match(billing, [{"name": "orders_db", "kind": "postgres"}]))
        image = {"key": "image:postgres", "kind_guess": "postgres", "proposal": {"name": "postgres_db"}}
        self.assertEqual(detect._match(image, [{"name": "orders_db", "kind": "postgres"}]), "orders_db")

    def test_FR_ITD1_AC_9_nothing_read_is_not_measured_never_everything_declared(self):
        p = self.new(mode="assume", title="Nowhere")
        got = detect.compare(p)
        self.assertFalse(got["measured"])
        a = ask(self.factory, "What does the code connect to that is not declared?", persona="developer",
                project_id=p.pid)
        self.assertTrue(a["answer"].startswith("Nowhere: not measured:"), a["answer"])
        self.assertNotIn("is declared or dismissed", a["answer"])
        self.assertTrue(detect.compare(planned(self))["measured"])

    def test_FR_ITD1_AC_9_ask_rihma_and_the_command_line_say_the_same_and_propose_the_declaration(self):
        p = planned(self)
        a = ask(self.factory, "What does the code connect to that is not declared?", persona="developer",
                project_id=p.pid)
        self.assertEqual((a["by"], a["navigate"]["control"]), ("rule", "integrations_detected_declare"))
        self.assertIn("orders_db", a["answer"])
        ops = [(x["args"]["op"], x["args"].get("item"), x["args"].get("name")) for x in a["propose"]]
        self.assertIn(("declare_detected_integration", "setting:ORDERS_DB", "orders_db"), ops)
        self.assertIn(("dismiss_detected_integration", "image:redis", None), ops)
        self.assertEqual(sum(1 for o in ops if o[2] == "orders_db"), 1)    # one database seen three ways: one
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--home", str(self.factory.home), "integration", "detected", p.pid]), 0)
        self.assertIn("rihmasto integration declare", out.getvalue())
        self.assertIn("--name orders_db --kind postgres", out.getvalue())
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            main(["--home", str(self.factory.home), "integration", "detected", p.pid, "--json"])
        self.assertEqual(json.loads(out.getvalue())["project"], p.pid)


class IntegrationDetectRoutesTest(CockpitTestCase):
    def test_FR_ITD1_AC_9_the_cockpit_reads_declares_and_dismisses_signed(self):
        p = planned(self)
        base = f"/api/projects/{p.pid}/integrations/detected"
        status, got, _ = self.call("GET", base)
        self.assertEqual(status, 200, got)
        self.assertIn("setting:ORDERS_DB", {i["key"] for i in got["detected_not_declared"]})
        status, out, _ = self.call("POST", f"{base}/setting:ORDERS_DB/declare", {"person": "assistant",
                                                                                 "persona": "developer"})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("POST", f"{base}/setting:ORDERS_DB/declare", {"person": "Aino",
                                                                                 "persona": "developer"})
        self.assertEqual((status, out["how"]), (200, "declared"), out)
        status, out, _ = self.call("POST", f"{base}/image:nothing/dismiss", {"reason": "x", "person": "Aino",
                                                                            "persona": "developer"})
        self.assertEqual(status, 404, out)
        status, out, _ = self.call("POST", f"{base}/image:redis/dismiss", {"reason": "a cache", "person": "Aino",
                                                                          "persona": "developer"})
        self.assertEqual(status, 200, out)
        status, out, _ = self.call("POST", f"{base}/driver%3Apostgres/dismiss", {"reason": "the same database",
                                                                              "person": "Aino",
                                                                              "persona": "developer"})
        self.assertEqual((status, out["key"]), (200, "driver:postgres"), out)   # the cockpit's encoded key
        got = self.call("GET", base)[1]
        self.assertEqual([i["key"] for i in got["dismissed"]], ["driver:postgres", "image:redis"])
        self.assertIn("orders_db", {i["declared"] for i in got["matched"]})


if __name__ == "__main__":
    unittest.main()
