"""Store budgets (FR-DAT2-AC-4..6, kernel/store_budgets.py, kernel/store_budgets_chat.py): every store of the home and
every project's folder against its budget, each said platform-wide or this project only; a budget set only by IT or
operations, signed and recorded where it is kept; no budget is said as none set, never as over.
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import store_budgets as sb  # noqa: E402
from kernel import store_budgets_chat  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

IDA, IT, DEV = "Ida Example", "it", "developer"
MB = 1024 * 1024


def jobs(case, size: int) -> None:
    folder = Path(case.factory.home) / "jobs"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "J-0001.log").write_bytes(b"x" * size)


class BudgetsTest(FactoryTestCase):
    def test_FR_DAT2_AC_4_stores_and_projects_against_their_budget_platform_wide_or_per_project(self):
        from kernel import data_stores

        jobs(self, 3 * MB)
        data_stores.forget_sizes()
        a = self.new(title="Equipment loans")
        b = self.new(title="Harbour tickets")
        sb.set_budget(self.factory, size=2 * MB, person=IDA, persona=IT, store="jobs")
        sb.set_budget(self.factory, size=100 * MB, person=IDA, persona=IT, store="projects_each")
        sb.set_budget(self.factory, size=1, person=IDA, persona=IT, project=b.pid)
        data_stores.forget_sizes()
        d = sb.against(self.factory)
        rows = {r["key"]: r for r in d["rows"]}
        self.assertEqual((rows["jobs"]["state"], rows["jobs"]["scope"]), ("over", "platform"))
        self.assertIn("platform-wide", rows["jobs"]["said"])
        self.assertEqual((rows[a.pid]["scope"], rows[a.pid]["state"]), ("platform", "ok"))
        self.assertEqual((rows[b.pid]["scope"], rows[b.pid]["state"]), ("project", "over"))
        self.assertIn("this project only", rows[b.pid]["said"])
        self.assertEqual(d["rows"][0]["state"], "over")                 # worst first
        self.assertGreaterEqual(d["counts"]["over"], 2)
        a = store_budgets_chat.answer(self.factory, "is any project over its store budget?", None, DEV)
        self.assertEqual(a["navigate"]["control"], "store_budgets")
        self.assertIn("over", a["answer"])

    def test_FR_DAT2_AC_5_a_budget_is_set_by_it_or_operations_signed_and_ledgered(self):
        p = self.new(title="Equipment loans")
        with self.assertRaises(DecisionRefused):
            sb.set_budget(self.factory, size=MB, person=IDA, persona=DEV, store="jobs")
        with self.assertRaises(DecisionRefused):
            sb.set_budget(self.factory, size=MB, person="assistant", persona=IT, store="jobs")
        with self.assertRaises(ValueError):
            sb.set_budget(self.factory, size=0, person=IDA, persona=IT, store="jobs")
        sb.set_budget(self.factory, size=MB, person=IDA, persona="operations", store="jobs")
        rec = factory_project(self.factory).ledger().of_kind("store_budget_set")[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["scope"], rec["store"]), (IDA, "platform", "jobs"))
        sb.set_budget(self.factory, size=MB, person=IDA, persona=IT, project=p.pid)
        rec = p.ledger().of_kind("store_budget_set")[-1]["event"]["payload"]
        self.assertEqual((rec["person"], rec["scope"]), (IDA, "project"))
        self.assertEqual(sb.of_project(p), MB)
        # Ask Rihma proposes it for IT, scoped as said; a developer is told who may
        a = store_budgets_chat.answer(self.factory, "set the jobs budget to 500 MB", None, IT)
        args = a["propose"][0]["args"]
        self.assertEqual((args["op"], args["call"]["method"], args["call"]["path"]), ("set_store_budget", "PUT",
                                                                                     "/api/data/budgets"))
        self.assertEqual(args["call"]["body"], {"bytes": 500 * MB, "store": "jobs"})
        a = store_budgets_chat.answer(self.factory, "set the store budget to 2 GB for every project", None, IT)
        self.assertEqual(a["propose"][0]["args"]["call"]["body"]["store"], "projects_each")
        a = store_budgets_chat.answer(self.factory, "set the store budget for Equipment loans to 1 GB", None, IT)
        self.assertEqual(a["propose"][0]["args"]["call"]["body"]["project"], p.pid)
        self.assertIn("this project only", a["answer"])
        a = store_budgets_chat.answer(self.factory, "set the jobs budget to 500 MB", None, DEV)
        self.assertEqual([x for x in a["propose"] if x["action"] == "act"], [])   # Take me there only
        self.assertIn("IT or operations persona", a["answer"])

    def test_FR_DAT2_AC_5_rejects_traversal_stores_and_negative_sizes_and_defaults_this_project(self):
        from kernel import assistant

        p = self.new(title="Equipment loans")
        # Finding 1: path traversal and filesystem existence oracle rejected
        for bad in ("../..", "C:/Windows", "a/b", r"a\b", "..", "."):
            with self.assertRaises(ValueError, msg=bad):
                sb.set_budget(self.factory, size=MB, person=IDA, persona=IT, store=bad)
        # Immediate child of home (even if not in STORE_INFO) is accepted
        (Path(self.factory.home) / "custom_store").mkdir(exist_ok=True)
        out = sb.set_budget(self.factory, size=MB, person=IDA, persona=IT, store="custom_store")
        self.assertEqual(out["store"], "custom_store")
        # Finding 5: negative size strings rejected by parse_size, CLI, and chat
        for neg in ("-500 MB", "-0.5 GB", "-0,5 GB", "-100B", "set the jobs budget to -500 MB"):
            self.assertIsNone(sb.parse_size(neg), neg)
        code, _, _ = self.cli("data", "budget", "--size=-500MB", "--store", "jobs", "--person", IDA, "--persona", IT)
        self.assertEqual(code, 2)
        a = store_budgets_chat.answer(self.factory, "set the jobs budget to -500 MB", None, IT)
        self.assertEqual([x for x in a["propose"] if x["action"] == "act"], [])
        # Finding 10: open project defaults when user refers to "this project"
        a = assistant.ask(self.factory, "set this project's store budget to 500 MB", persona=IT, project_id=p.pid,
                          person=IDA)
        act_props = [x for x in a["propose"] if x.get("action") == "act"]
        self.assertTrue(act_props, a)
        self.assertEqual(act_props[0]["args"]["op"], "set_store_budget")
        self.assertEqual(act_props[0]["args"]["call"]["body"], {"bytes": 500 * MB, "project": p.pid})
        self.assertIn("this project only", a["answer"])
        # Naming a specific store still sets platform-wide even when a project is open
        a = assistant.ask(self.factory, "set the jobs budget to 500 MB", persona=IT, project_id=p.pid, person=IDA)
        self.assertEqual(a["propose"][0]["args"]["call"]["body"], {"bytes": 500 * MB, "store": "jobs"})

    def test_FR_DAT2_AC_6_no_budget_is_said_as_none_set_never_over(self):
        jobs(self, 5 * MB)
        self.new(title="Equipment loans")
        d = sb.against(self.factory)
        self.assertEqual({r["state"] for r in d["rows"]}, {"no_budget"})
        self.assertEqual(d["counts"]["over"], 0)
        self.assertTrue(all("no budget set" in r["said"] for r in d["rows"]))
        self.assertIn("nothing is judged against a limit", d["tells"])

    def cli(self, *argv: str) -> tuple:
        import contextlib
        import io

        from kernel.cli import main

        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            code = main(["--home", str(self.factory.home), *argv])
        return code, out.getvalue(), err.getvalue()

    def test_FR_DAT2_AC_5_the_command_line_sets_a_budget_signed_and_reads_them(self):
        import json

        jobs(self, MB)
        p = self.new(title="Equipment loans")
        code, out, err = self.cli("data", "budget", "--size", "500MB", "--store", "jobs", "--person", IDA,
                                  "--persona", DEV)
        self.assertEqual(code, 2, (out, err))
        self.assertEqual(factory_project(self.factory).ledger().of_kind("store_budget_set"), [])
        code, out, err = self.cli("data", "budget", "--size", "500MB", "--store", "jobs", "--person", IDA,
                                  "--persona", IT)
        self.assertEqual(code, 0, err)
        self.assertEqual(json.loads(out)["bytes"], 500 * MB)
        code, out, err = self.cli("data", "budget", "--size", "1GB", "--project", p.pid, "--person", IDA,
                                  "--persona", "operations")
        self.assertEqual((code, json.loads(out)["scope"]), (0, "project"), err)
        code, out, err = self.cli("data", "budget", "--size", "lots", "--person", IDA, "--persona", IT)
        self.assertEqual(code, 2, out)
        code, out, err = self.cli("data", "budgets")
        rows = {r["key"]: r for r in json.loads(out)["rows"]}
        self.assertEqual((rows["jobs"]["budget"], rows[p.pid]["scope"]), (500 * MB, "project"))


class BudgetRoutesTest(CockpitTestCase):
    def test_FR_DAT2_AC_5_the_routes_read_budgets_and_set_one_signed(self):
        status, out, _ = self.call("GET", "/api/data/budgets")
        self.assertEqual(status, 200, out)
        self.assertIn("setters", out)
        status, out, _ = self.call("PUT", "/api/data/budgets", {"bytes": "500 MB", "store": "jobs", "person": IDA,
                                                                "persona": DEV})
        self.assertEqual(status, 403, out)
        status, out, _ = self.call("PUT", "/api/data/budgets", {"bytes": "500 MB", "store": "jobs", "person": IDA,
                                                                "persona": IT})
        self.assertEqual(status, 200, out)
        self.assertEqual(out["bytes"], 500 * MB)
        status, out, _ = self.call("PUT", "/api/data/budgets", {"bytes": "-1", "store": "jobs", "person": IDA,
                                                                "persona": IT})
        self.assertEqual(status, 400, out)
        status, out, _ = self.call("PUT", "/api/data/budgets", {"bytes": "-500 MB", "store": "jobs", "person": IDA,
                                                                "persona": IT})
        self.assertEqual(status, 400, out)
        for bad_store in ("../..", "C:/Windows"):
            status, out, _ = self.call("PUT", "/api/data/budgets", {"bytes": "500 MB", "store": bad_store,
                                                                    "person": IDA, "persona": IT})
            self.assertEqual(status, 400, (bad_store, out))
        # Findings 2 & 3: JS guards for null row, ?store= deep link, and kept-on-disk home store mapping
        root = Path(__file__).resolve().parents[1] / "cockpit/static"
        budgets_js = (root / "data_budgets.js").read_text(encoding="utf-8")
        self.assertIn('k === "projects_each"', budgets_js)
        self.assertIn("row && s ===", budgets_js)
        data_view_js = (root / "data_view.js").read_text(encoding="utf-8")
        self.assertIn('.get("store")', data_view_js)
        self.assertIn("if (qStore) openStore(qStore);", data_view_js)
        drill_js = (root / "drill_tables.js").read_text(encoding="utf-8")
        self.assertIn('store === "holdout custody" ? "holdouts" : "projects"', drill_js)


if __name__ == "__main__":
    unittest.main()
