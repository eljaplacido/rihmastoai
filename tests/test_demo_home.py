"""A demo home, and a home that only carries a leftover demo marker (FR-AOP3, FR-NVL3, FR-CNX1).

`rihmasto demo` writes ``demo.json`` with the projects it built. A home that began as a demo and now holds projects
of its own is a real home: one rule (kernel/demo_home.py ``is_demo``) says so for the cockpit's start, its lanes,
Connections and Data and context, and the leftover marker is retired by a person with ``rihmasto demo retire``,
signed and ledgered. Every home here is a temporary folder; no lane is prepared and nothing leaves the machine.
"""

import io
import json
import sys
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import cli, data_stores, demo_home, itdata, lanes_home  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


class Homes(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.built = self.new(title="What the demo built")
        self.marker = self.factory.home / demo_home.MARKER

    def mark(self, *pids: str) -> None:
        self.marker.write_text(json.dumps({"projects": {f"k{i}": pid for i, pid in enumerate(pids)}}),
                               encoding="utf-8")

    def cli(self, *argv: str) -> tuple[int, str, str]:
        out, err = io.StringIO(), io.StringIO()
        with redirect_stdout(out), redirect_stderr(err):
            code = cli.main(list(argv))
        return code, out.getvalue(), err.getvalue()


class StrayMarkerTest(Homes):
    def test_FR_AOP3_AC_15_a_leftover_demo_marker_on_a_home_with_projects_of_its_own_runs_as_a_real_home(self):
        from cockpit.server import demo_defaults

        self.mark(self.built.pid)
        home = self.factory.home
        self.assertTrue(demo_home.is_demo(home))                    # only what the demo built: still a demo
        self.assertTrue(lanes_home.keeps_own(home))
        self.new(title="My real app")                               # a project of its own
        self.assertFalse(demo_home.is_demo(home))
        self.assertFalse(demo_home.is_demo(home, [p.pid for p in self.factory.projects()]))
        self.assertTrue(demo_home.stray(home))
        self.assertFalse(itdata.demo_home(self.factory))
        self.assertFalse(lanes_home.keeps_own(home))
        env: dict[str, str] = {}
        choice, notes = demo_home.contain(self.factory, None, env)
        self.assertEqual((choice, env), (None, {}))                  # never the map, never its own lanes
        self.assertEqual(len(notes), 1)
        self.assertIn("stray demo marker", notes[0])
        self.assertIn(f"rihmasto --home {home} demo retire", notes[0])
        env = {}
        self.assertEqual(demo_defaults(self.factory, None, env)[0], None)
        self.assertEqual(env, {})
        said = lanes_home.settle(home, env)
        self.assertNotIn("inside this home", said)
        self.assertNotIn("GF_LANES", env)
        data = data_stores.view(self.factory)
        self.assertIs(data["demo"], False)
        self.assertIn("demo marker left over", data["demo_marker"]["said"])
        self.assertIn(f"rihmasto --home {home} demo retire", data["demo_marker"]["retire"])
        self.assertIn("demo marker left over", data["explain"]["stores"]["do"])

    def test_FR_AOP3_AC_15_a_demo_home_still_keeps_to_itself_and_reads_no_leftover(self):
        self.mark(self.built.pid)
        env: dict[str, str] = {}
        choice, notes = demo_home.contain(self.factory, None, env)
        self.assertEqual((choice, env["GF_LANES"]), ("map", str(self.factory.home / "lanes")))
        self.assertFalse(demo_home.stray(self.factory.home))
        data = data_stores.view(self.factory)
        self.assertIs(data["demo"], True)
        self.assertIsNone(data["demo_marker"])
        self.marker.write_text("{}", encoding="utf-8")              # a marker that lists nothing: a demo
        self.new(title="Another")
        self.assertTrue(demo_home.is_demo(self.factory.home))
        self.marker.unlink()                                         # no marker: a real home, nothing to say
        self.assertEqual(demo_home.contain(self.factory, None, {}), (None, []))
        self.assertFalse(demo_home.stray(self.factory.home))


class NeverWipedTest(Homes):
    def test_FR_AOP3_AC_15_building_a_demo_never_replaces_a_home_that_only_carries_a_stray_marker(self):
        from kernel import demo

        self.mark(self.built.pid)
        mine = self.new(title="My real app")
        home = self.factory.home
        with self.assertRaises(demo.DemoError) as said:
            demo._prepare_home(home)
        self.assertIn("stray demo marker", str(said.exception))
        self.assertTrue(mine.path("project.json").is_file())          # the real project is still there
        code, _, err = self.cli("demo", "--home", str(home))
        self.assertEqual(code, 2)
        self.assertIn("not a demo home", err)
        self.assertTrue(mine.path("project.json").is_file())
        # `demo retire`'s signature without the word retire is refused, never a build over the home
        code, _, err = self.cli("--home", str(home), "demo", "--person", "Aino", "--persona", "it")
        self.assertEqual(code, 2)
        self.assertIn("demo retire", err)
        self.assertTrue(mine.path("project.json").is_file() and self.marker.is_file())

    def test_FR_AOP3_AC_15_an_archived_project_of_its_own_counts_for_both_forms_of_the_rule(self):
        self.mark(self.built.pid)
        mine = self.new(title="My archived app")
        mine.update_meta(archived=True)
        home = self.factory.home
        self.assertEqual(demo_home.of(self.factory), demo_home.is_demo(home))
        self.assertEqual(demo_home.stray(home), not demo_home.of(self.factory))
        from kernel import demo

        with self.assertRaises(demo.DemoError):                     # deleting counts the archived one: refused
            demo._prepare_home(home)
        self.assertTrue(mine.path("project.json").is_file())


class RetireTest(Homes):
    def test_FR_AOP3_AC_16_retiring_a_stray_marker_renames_it_signed_and_ledgered(self):
        self.mark(self.built.pid)
        self.new(title="My real app")
        home = str(self.factory.home)
        body = self.marker.read_text(encoding="utf-8")
        code, _, err = self.cli("--home", home, "demo", "retire", "--person", "factory", "--persona", "it")
        self.assertEqual(code, 2, err)                               # a write is signed by a person
        self.assertTrue(self.marker.is_file())
        code, out, err = self.cli("--home", home, "demo", "retire", "--person", "Aino", "--persona", "it")
        self.assertEqual(code, 0, err)
        self.assertFalse(self.marker.exists())
        retired = self.factory.home / demo_home.RETIRED
        self.assertEqual(retired.read_text(encoding="utf-8"), body)  # kept, never deleted
        self.assertEqual(json.loads(out)["retired"], str(retired))
        events = factory_project(self.factory).ledger().of_kind("demo_marker_retired")
        self.assertEqual(len(events), 1)
        self.assertEqual({k: events[0]["event"]["payload"][k] for k in ("person", "persona")},
                         {"person": "Aino", "persona": "it"})
        code, _, err = self.cli("--home", home, "demo", "retire", "--person", "Aino", "--persona", "it")
        self.assertEqual(code, 2)                                    # nothing left to retire: said
        self.assertIn("no demo marker", err)
        other = self.tmp / "another-home"
        code, _, err = self.cli("--home", str(other), "demo", "retire", "--home", home, "--person", "Aino",
                                "--persona", "it")
        self.assertEqual(code, 2)                                    # the home is named before the command
        self.assertIn(f"rihmasto --home {home} demo retire", err)

    def test_FR_AOP3_AC_16_a_real_demo_home_keeps_its_marker(self):
        self.mark(self.built.pid)
        code, _, err = self.cli("--home", str(self.factory.home), "demo", "retire", "--person", "Aino",
                                "--persona", "it")
        self.assertEqual(code, 2)
        self.assertIn("still a demo", err)
        self.assertTrue(self.marker.is_file())
        with self.assertRaises(ValueError):
            demo_home.retire(self.factory, person="Aino", persona="business_owner")

    def test_FR_AOP3_AC_16_ask_rihma_proposes_retiring_only_a_leftover_marker_on_its_route(self):
        from cockpit import server
        from kernel import assistant_ops, parity
        from kernel.parity_chat_ops import refused as whose
        from kernel.assistant import ask

        def said(persona: str = "it") -> dict:
            return ask(self.factory, "retire the leftover demo marker", persona=persona, person="Aino")

        def acts(out: dict) -> list[dict]:
            return [p for p in out.get("propose") or [] if p.get("action") == "act"]

        self.assertEqual(parity.CHAT["data_demo_retire"], ("op", "retire_demo_marker"))   # no longer Take me there
        self.assertIn("no demo marker", said()["answer"])
        self.mark(self.built.pid)
        out = said()
        self.assertEqual(acts(out), [])                              # still a demo: its marker stays
        self.assertIn("still a demo", out["answer"])
        self.new(title="My real app")
        args = acts(said())[0]["args"]
        self.assertEqual(args["op"], "retire_demo_marker")
        self.assertEqual((args["call"]["method"], args["call"]["path"]), ("POST", "/api/data/demo-marker/retire"))
        self.assertEqual(server._route("POST", args["call"]["path"])[1], "post_demo_retire")
        self.assertTrue(assistant_ops.platform_wide("retire_demo_marker", {}))
        self.assertIsNotNone(whose("retire_demo_marker", "business_owner"))   # the route's own rule
        self.assertIsNone(whose("retire_demo_marker", "it"))
        self.assertTrue(self.marker.is_file())                       # proposed: nothing retired until confirmed


class CockpitRetireTest(CockpitTestCase):
    def test_FR_AOP3_AC_16_data_and_context_retires_a_leftover_marker_signed_never_on_a_demo(self):
        built = self.new(title="What the demo built")
        marker = self.factory.home / demo_home.MARKER
        marker.write_text(json.dumps({"projects": {"k0": built.pid}}), encoding="utf-8")
        status, out, _ = self.call("POST", "/api/data/demo-marker/retire", {"person": "Aino", "persona": "it"})
        self.assertEqual(status, 403, out)                           # still a demo: its marker stays
        self.assertTrue(marker.is_file())
        self.new(title="My real app")
        status, data, _ = self.call("GET", "/api/data")
        self.assertEqual(data["demo_marker"]["retirers"], list(demo_home.RETIRERS))
        row = next(r for r in data["stores"] if r["store"] == demo_home.MARKER)
        self.assertIn("leftover demo marker: read by nothing", row["retention"])   # never "built as a demo"
        status, out, _ = self.call("POST", "/api/data/demo-marker/retire",
                                   {"person": "Aino", "persona": "business_owner"})
        self.assertEqual(status, 403, out)                           # a persona that may not retire it
        status, out, _ = self.call("POST", "/api/data/demo-marker/retire", {"person": "Aino", "persona": "it"})
        self.assertEqual(status, 200, out)
        self.assertFalse(marker.exists())
        self.assertTrue((self.factory.home / demo_home.RETIRED).is_file())
        events = factory_project(self.factory).ledger().of_kind("demo_marker_retired")
        self.assertEqual(events[-1]["event"]["payload"]["person"], "Aino")
        status, data, _ = self.call("GET", "/api/data")
        self.assertIsNone(data["demo_marker"])
        status, out, _ = self.call("POST", "/api/data/demo-marker/retire", {"person": "Aino", "persona": "it"})
        self.assertEqual(status, 404, out)                           # nothing left to retire


if __name__ == "__main__":
    unittest.main()
