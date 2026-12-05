"""FR-AUM1-AC-16: the lines of "Where it runs": what each place's automations read (dashed) and act on (solid).

The fixture (tests/automation_fixture.py) has Loans on GitHub and Rooms read from build-server over ssh; here Loans
also has a deploy workflow to production and an automation that notifies a relay subscription, and Rooms an
automation of its own. Nothing is reached: the lines come from what the map already read.
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

import automation_fixture as fx  # noqa: E402
from console_fakes import PERSON  # noqa: E402
from test_automation_map import World  # noqa: E402

from kernel import automation_chat as chat  # noqa: E402
from kernel import automation_links  # noqa: E402
from kernel import automation_map as amap  # noqa: E402
from kernel import automations as au  # noqa: E402
from kernel import relay  # noqa: E402

DEPLOY = """name: Deploy
on: workflow_dispatch
jobs:
  deploy:
    runs-on: ubuntu-latest
    environment: production
    steps:
      - run: ./deploy.sh
"""


def files_of(root: Path) -> dict[str, int]:
    return {str(p): p.stat().st_size for p in root.rglob("*") if p.is_file()}


class LinksTest(World):
    def setUp(self):
        super().setUp()
        repo = self.w["repo"]
        (repo / ".github" / "workflows" / "deploy.yml").write_text(DEPLOY, encoding="utf-8", newline="\n")
        for args in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@example.invalid", "commit", "-qm",
                                     "deploy"]):
            subprocess.run(["git", *args], cwd=repo, check=True, capture_output=True)
        sub = relay.subscribe(self.factory, sink="webhook", url="http://127.0.0.1:9/hook", secret_env="HOOK_SECRET",
                              person="Ilkka Example",
                              persona="it")
        self.sub = sub["id"]
        trig = {"kind": "event", "types": ["material_added"]}
        self.notify = au.add(self.factory, {"name": "Tell the team", "trigger": trig,
                                            "action": {"kind": "notify", "subscription": self.sub},
                                            "scope": {"kind": "project", "projects": [self.loans.pid]}},
                             person=PERSON, persona="developer")["id"]
        self.rooms_au = au.add(self.factory, dict(fx.AUTOMATION, scope={"kind": "project", "projects": [self.rooms.pid]}),
                               person=PERSON, persona="developer")["id"]
        amap.clear_cache()

    def test_FR_AUM1_AC_16_reads_are_dashed_lines_to_where_code_comes_from_acts_solid_lines_to_sinks(self):
        v = amap.view(self.factory)
        ln = v["links"]
        nodes = {n["key"]: n for n in ln["nodes"]}
        pairs = {(x["from"], x["to"], x["kind"]): x for x in ln["links"]}
        gh = "read:github:example/loans"
        self.assertEqual(nodes[gh]["side"], "reads")
        self.assertEqual(nodes[gh]["label"], "GitHub example/loans")
        on_this = pairs[("this", gh, "reads")]
        self.assertEqual(sorted(on_this["items"]), sorted(["AU-001", self.notify]))
        self.assertEqual(on_this["count"], 2)
        self.assertEqual(on_this["words"], "2 automations on " + nodes["this"]["label"] + " read GitHub example/loans")
        self.assertIn(("github", gh, "reads"), pairs)                            # the CI workflows read it too
        sub = pairs[("this", f"sub:{self.sub}", "acts")]
        self.assertEqual((sub["items"], nodes[f"sub:{self.sub}"]["label"]),
                         ([self.notify], f"the relay subscription {self.sub}"))
        prod = pairs[("github", "env:production", "acts")]
        self.assertEqual([x.split(":ci:")[1] for x in prod["items"]], [".github/workflows/deploy.yml"])
        rih = pairs[("this", "rihmasto", "acts")]
        self.assertEqual((sorted(rih["items"]), rih["count"]), (sorted(["AU-001", self.rooms_au]), 2))   # aggregated
        ssh = [k for k in nodes if k.startswith("read:m:build-server")]
        self.assertEqual(len(ssh), 1)
        self.assertIn("build-server", nodes[ssh[0]]["label"])
        self.assertEqual(nodes[ssh[0]]["copy"], "local copy" in nodes[ssh[0]]["label"])
        self.assertEqual(pairs[("this", ssh[0], "reads")]["items"], [self.rooms_au])
        self.assertTrue(all(x["kind"] in ("reads", "acts") for x in ln["links"]))

    def test_FR_AUM1_AC_16_the_lines_write_nothing_and_reach_nothing(self):
        got = amap.items(self.factory)
        placed = amap.bands(self.factory, got)
        before = files_of(Path(self.factory.home))
        with self.subTest("no network"):
            import socket
            from unittest import mock

            with mock.patch.object(socket, "create_connection", side_effect=AssertionError("no network")):
                out = automation_links.links(self.factory, got, placed)
        self.assertTrue(out["links"])
        self.assertEqual(files_of(Path(self.factory.home)), before)

    def test_FR_AUM1_AC_16_ask_rihma_says_what_is_read_and_acted_on_for_the_map_and_one_item(self):
        out = chat.answer(self.factory, "What runs where?", None, "developer")
        self.assertIn("Together they read ", out["answer"])
        self.assertNotIn("Together they reads", out["answer"])
        self.assertIn("; act on ", out["answer"])
        self.assertNotIn("; acts on ", out["answer"])
        self.assertIn("GitHub example/loans", out["answer"])
        self.assertIn(f"the relay subscription {self.sub}", out["answer"])
        self.assertIn("the production environment", out["answer"])
        out = chat.answer(self.factory, f"What does {self.notify} read?", None, "developer")
        self.assertIn(f"It reads GitHub example/loans; acts on the relay subscription {self.sub}.", out["answer"])
        self.assertEqual(out["navigate"]["control"], "automations_open")
        named = chat.answer(self.factory, "What does Tell the team read?", None, "developer")
        self.assertIsNotNone(named)
        self.assertIn("It reads GitHub example/loans", named["answer"])
        auto = chat.answer(self.factory, "What do the automations read?", None, "developer")
        self.assertIsNotNone(auto)
        self.assertIn("Together they read ", auto["answer"])
        self.assertIsNone(chat.answer(self.factory, "What does the agent read?", None, "developer"))
        self.assertIsNone(chat.answer(self.factory, "Where does Rihmasto write its data?", None, "developer"))
