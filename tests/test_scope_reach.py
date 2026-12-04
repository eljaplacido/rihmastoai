"""What a change for all projects would reach, and which projects keep their own (FR-TM3-AC-10): kernel/scope_reach.py,
its route, Ask Rihma and the command line. A preview: nothing is written."""

from __future__ import annotations

import contextlib
import io
import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_access import tree  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import confidential, scope_reach, scope_table  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.modules import set_modules  # noqa: E402
from kernel.project_archive import archive  # noqa: E402


def world(case: FactoryTestCase) -> dict:
    """Four projects: one inherits everything, one has its own module set, one is confidential, one is archived."""
    plain = case.new(title="Plain")
    own = case.new(title="Own modules")
    set_modules(own, person="Aino", persona="developer", preset="spec_only", reason="only the plan here")
    secret = case.new(title="Secret")
    confidential.mark(secret, person="Aino", persona="developer")
    gone = case.new(title="Archived one")
    archive(case.factory, gone.pid, person="Aino", persona="developer", reason="done")
    return {"plain": plain, "own": own, "secret": secret, "gone": gone}


class ScopeReachTest(FactoryTestCase):
    def test_FR_TM3_AC_10_a_change_for_all_projects_reaches_those_that_inherit_and_names_who_keeps_their_own(self):
        w = world(self)
        before = tree(self.factory.home)
        got = scope_reach.reach(self.factory, "modules")
        self.assertEqual((got["scope"], got["writes"]), ("platform", False))
        self.assertEqual({r["project"] for r in got["reached"]}, {w["plain"].pid, w["secret"].pid})
        self.assertEqual([k["project"] for k in got["kept"]], [w["own"].pid])
        self.assertIn("own module set", got["kept"][0]["why"])
        self.assertNotIn(w["gone"].pid, json.dumps(got))                    # archived: left out
        self.assertIn("reaches 2 project(s); 1 keep their own", got["said"])
        models = scope_reach.reach(self.factory, "models")
        self.assertEqual([k["project"] for k in models["kept"]], [w["secret"].pid])
        self.assertIn("confidential", models["kept"][0]["why"])
        self.assertEqual(tree(self.factory.home), before)                   # a preview writes nothing
        with self.assertRaises(ValueError):
            scope_reach.reach(self.factory, "people")

    def test_FR_TM3_AC_10_every_surface_set_for_all_projects_has_a_preview_and_the_scope_table_offers_it(self):
        world(self)
        for surface in scope_reach.SURFACES:
            got = scope_reach.reach(self.factory, surface)
            self.assertEqual(got["surface"], surface)
            self.assertEqual(len(got["reached"]) + len(got["kept"]), 3, surface)   # the three live projects
            row = next(s for s in scope_table.SURFACES if s[0] == surface)
            self.assertIn("home", row[2], surface)                                 # a platform-wide scope
        scope_row = next(s for s in scope_table.SURFACES if s[0] == "scope")
        self.assertIn("scope_reach", scope_row[3])

    def test_FR_TM3_AC_10_ask_rihma_and_the_command_line_say_the_reach(self):
        w = world(self)
        a = ask(self.factory, "Which projects would a change of modules for all projects reach?", persona="it")
        self.assertEqual((a["by"], a["navigate"]["control"]), ("rule", "scope_reach"))
        self.assertIn("Own modules", a["answer"])
        self.assertIn("Nothing is changed by this preview", a["answer"])
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(main(["--home", str(self.factory.home), "scope", "reach", "models"]), 0)
        self.assertEqual([k["project"] for k in json.loads(out.getvalue())["kept"]], [w["secret"].pid])


class ScopeReachRouteTest(CockpitTestCase):
    def test_FR_TM3_AC_10_the_cockpit_previews_a_change_for_all_projects_and_writes_nothing(self):
        w = world(self)
        before = tree(self.factory.home)
        status, got, _ = self.call("POST", "/api/scope/reach", {"surface": "modules", "value": "spec_only"})
        self.assertEqual(status, 200, got)
        self.assertEqual([k["project"] for k in got["kept"]], [w["own"].pid])
        self.assertIn("(spec_only)", got["said"])
        self.assertEqual(self.call("POST", "/api/scope/reach", {"surface": "people"})[0], 400)
        self.assertEqual(self.call("POST", "/api/scope/reach", {"surface": "modules", "value": "x" * 201})[0], 400)
        self.assertEqual(tree(self.factory.home), before)


if __name__ == "__main__":
    unittest.main()
