"""FR-CTX2-AC-6 (CO-9): `rihmasto context reach / lanes / depth / coverage` print the read models the cockpit's
routes serve (cockpit/knowledge_routes.py, FR-CTX2), as text or JSON (kernel/context_cli_more.py).

- each prints the same read model as its route (the JSON is the model, no more and no less);
- a text line says Not measured (or not read) with why where the model does, never a 0 in its place;
- each writes nothing: the project's ledger and Rihma's own are as long after as before.
"""

import contextlib
import io
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_context import planned  # noqa: E402

from kernel import context_coverage, context_depth, context_lanes, context_reach  # noqa: E402
from kernel.cli import build_parser, main  # noqa: E402
from kernel.store import Factory  # noqa: E402


class ContextCliMoreTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        lanes = mock.patch.dict(os.environ, {"GF_LANES": str(self.tmp / "lanes")})
        lanes.start()
        self.addCleanup(lanes.stop)
        self.p = planned(self)

    def run_cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--home", str(self.factory.home), *argv])
        self.assertEqual(code, 0, out.getvalue())
        return out.getvalue()

    def lengths(self):
        from kernel.learn import FACTORY_PID

        rihma = self.factory.project(FACTORY_PID) if (self.factory.projects_dir / FACTORY_PID).exists() else None
        return (len(self.p.ledger().records()), len(rihma.ledger().records()) if rihma else 0)

    def test_FR_CTX2_AC_6_reach_lanes_depth_and_coverage_print_the_routes_read_models_as_json(self):
        pid = self.p.pid
        reach = json.loads(self.run_cli("context", "reach", pid, "--json"))
        self.assertEqual(reach["gaps"], context_reach.reach(self.factory, self.p)["gaps"])
        self.assertEqual(reach["line"], context_reach.reach(self.factory, self.p)["line"])
        lanes = json.loads(self.run_cli("context", "lanes", pid, "--days", "7", "--json"))
        self.assertEqual(lanes["days"], 7)
        self.assertEqual([r["key"] for r in lanes["rows"]],
                         [r["key"] for r in context_lanes.lanes(self.p, days=7)["rows"]])
        depth = json.loads(self.run_cli("context", "depth", pid, "--json"))
        self.assertEqual(depth["state"], context_depth.depth(self.p)["state"])
        files = json.loads(self.run_cli("context", "depth", pid, "--action", "read", "--offset", "0", "--json"))
        self.assertEqual(files["action"], "read")
        cover = json.loads(self.run_cli("context", "coverage", "--json"))
        self.assertEqual([r["project"] for r in cover["rows"]],
                         [r["project"] for r in context_coverage.coverage(self.factory, wait=True)["rows"]])
        self.assertIn(self.p.pid, [r["project"] for r in cover["rows"]])

    def test_FR_CTX2_AC_6_text_lines_say_not_measured_with_why_and_never_a_zero_in_its_place(self):
        pid = self.p.pid
        depth = self.run_cli("context", "depth", pid)
        self.assertIn(context_depth.depth(self.p)["said"], depth)   # built here: nothing read from outside, said
        idea = self.factory.new_project("An idea only", mode="assume", maturity="demo")
        unread = self.run_cli("context", "depth", idea.pid)
        self.assertIn("Not read yet", unread)          # no folder map: not read, with why, never "0 files"
        self.assertNotIn(": 0", unread)
        lanes = self.run_cli("context", "lanes", pid)
        live = Factory(self.factory.home).project(pid)       # as the command reads it: this machine's clock
        self.assertIn(context_lanes.lanes(live)["line"], lanes)
        for row in context_lanes.lanes(live)["rows"]:
            if row["tone"] == "nm":
                self.assertIn(f"{row['label']}: not measured ({row['chip']})", lanes)
        reach = self.run_cli("context", "reach", pid)
        self.assertIn(context_reach.reach(self.factory, self.p)["line"], reach)
        for col in context_reach.reach(self.factory, self.p)["packs"]:
            if col.get("unavailable"):
                self.assertIn(f"{col['label']}: not measured ({col['unavailable']})", reach)
        cover = self.run_cli("context", "coverage")
        self.assertIn(self.p.meta["title"], cover)

    def test_FR_CTX2_AC_6_each_reads_and_writes_nothing(self):
        pid = self.p.pid
        before = self.lengths()
        for argv in (("context", "reach", pid), ("context", "lanes", pid), ("context", "depth", pid),
                     ("context", "depth", pid, "--action", "secrets"), ("context", "coverage", "--archived")):
            self.run_cli(*argv)
        self.assertEqual(self.lengths(), before)

    def test_FR_CTX2_AC_6_an_unknown_reading_action_is_refused_by_the_parser(self):
        with contextlib.redirect_stderr(io.StringIO()), self.assertRaises(SystemExit):
            build_parser().parse_args(["context", "depth", "x", "--action", "nope"])


if __name__ == "__main__":
    unittest.main()
