"""What each agent knows (FR-CTX2-AC-1, kernel/context_reach.py): kinds of project knowledge x context packs.

The kinds a project's records hold, the kinds each pack's parts carry, and per cell given, cut, held (a gap), none,
not needed, on request through the MCP tools, or not built yet; every part of every pack is classified; the route
shows names and sizes only and writes nothing; Ask Rihma says what an agent misses, with Take me there.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from data_fixture import adopted  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402
from test_context import ContextCase  # noqa: E402

from kernel import context_packs, context_reach, knowledge_chat  # noqa: E402
from kernel import context_reach_kinds as rk  # noqa: E402
from kernel.assistant import ask  # noqa: E402

NATIVE = {"at": "2026-11-20T00:00:00Z", "revision": "a" * 40, "requirements": [{"id": "R-1"}, {"id": "R-2"}],
          "findings": [], "tasks": [], "results": []}


def files_of(folder):
    return {str(p): p.stat().st_mtime_ns for p in Path(folder).rglob("*") if p.is_file()}


class ReachTest(ContextCase):
    def test_FR_CTX2_AC_1_own_plans_held_but_not_given_is_a_gap_for_the_agents_that_need_them(self):
        self.p.write("native_read.json", NATIVE)
        r = context_reach.reach(self.factory, self.p)
        self.assertEqual([k["kind"] for k in r["kinds"]], list(rk.KIND_IDS))
        own = r["cells"]["own_plans"]
        for pack in ("builder", "spec", "handoff"):
            self.assertEqual(own[pack]["state"], "held", (pack, own[pack]))
            self.assertIn("native_read.json", own[pack]["why"])
        self.assertEqual(own["verifier"]["state"], "na")          # not needed: never a gap
        self.assertEqual(own["mcp"]["state"], "tool")
        held = next(k for k in r["kinds"] if k["kind"] == "own_plans")
        self.assertEqual(held["held"], {"count": 2, "path": "native_read.json"})
        gap = next(g for g in r["gaps"] if g["kind"] == "own_plans")
        self.assertTrue({"builder", "spec", "handoff"} <= set(gap["packs"]))
        self.assertIn("own plans and requirements", r["line"])
        # Ask Rihma is given its own plans when its snapshot carries them, and only then
        snapshot = r["cells"]["own_plans"]["assistant"]["state"]
        assistant = next(p for p in context_packs.every(self.factory, self.p) if p["id"] == "assistant")
        carries = any(rk.snapshot_kinds(x["content"]) >= {"own_plans"} for x in assistant["parts"]
                      if x["source"].startswith("kernel/assistant_snapshot.py"))
        self.assertEqual(snapshot, "given" if carries else "held")
        # not needed is never a gap, and a kind the records do not hold is none
        for g in r["gaps"]:
            for pack in g["packs"]:
                self.assertEqual(r["cells"][g["kind"]][pack]["state"], "held")
        self.assertTrue(all(c["state"] != "held" for row in r["cells"].values() for c in row.values()
                            if c["state"] == "na"))
        self.assertEqual(r["cells"]["incidents"]["assistant"]["state"], "none")

    def test_FR_CTX2_AC_1_a_cut_part_shows_cut_and_the_snapshot_says_what_reaches_ask_rihma(self):
        pack = {"id": "handoff", "label": "Hand-off brief", "parts": [
            {"name": "Criteria to meet", "source": "contract.json", "chars": 400, "tokens": 100, "cut": "first 10"},
            {"name": "The project and the goal", "source": "source.json", "chars": 40, "tokens": 10}],
            "compressed": [{"what": "the request", "how": "cut", "why": "budget"}]}
        got = context_reach.given(pack)
        self.assertTrue(got["tasks"]["cut"] and got["spec"]["cut"])
        self.assertTrue(got["goal"]["cut"])                       # its compressed entry names the request
        cell = context_reach._cell("tasks", pack, got, {"count": 3, "path": "contract.json"})
        self.assertEqual((cell["state"], cell["part"], cell["chars"]), ("cut", "Criteria to meet", 400))
        self.assertNotIn("content", cell)
        snap = "Snapshot (JSON):\n" + json.dumps({"project": {"id": "x", "native_sources": [{"id": "SRC-1"}],
                                                              "open_questions": [], "decided_cards": [{"id": "C"}]}})
        self.assertEqual(rk.snapshot_kinds(snap), {"goal", "own_plans", "decisions"})
        unbuilt = {"id": "builder", "label": "Builder envelope", "unavailable": "there is no contract yet"}
        cell = context_reach._cell("own_plans", unbuilt, {}, {"count": 2, "path": "native_read.json"})
        self.assertEqual(cell["state"], "unbuilt")
        self.assertIn("not built yet: there is no contract yet", cell["why"])

    def test_FR_CTX2_AC_1_every_part_of_every_pack_is_classified(self):
        sources = set()
        for project in (self.p, adopted(self)):
            for pack in context_packs.every(self.factory, project):
                for x in ([pack["system"]] if pack.get("system") else []) + list(pack.get("parts") or []):
                    sources.add(x["source"])
        unmapped = sorted(s for s in sources if rk.classify(s) is None)
        self.assertEqual(unmapped, [], "classify these part sources in kernel/context_reach_kinds.py SOURCE_KIND")
        self.assertIsNone(rk.classify("a source nobody named"))
        self.assertEqual(rk.classify("native_read.json"), ("own_plans",))
        self.assertEqual(rk.classify("kernel/dispatch.py envelope"), ())
        for pack in context_packs.PACKS:
            self.assertIn(pack, rk.NEEDS)

    def test_FR_CTX2_AC_1_an_unbuilt_pack_is_never_a_gap(self):
        p = adopted(self)
        p.write("native_read.json", NATIVE)
        r = context_reach.reach(self.factory, p)
        unbuilt = [c["id"] for c in r["packs"] if c.get("unavailable")]
        self.assertTrue(unbuilt)
        for pid in unbuilt:
            self.assertTrue(all(r["cells"][k][pid]["state"] == "unbuilt" for k in rk.KIND_IDS))
            self.assertFalse(any(pid in g["packs"] for g in r["gaps"]))


class ChatTest(ContextCase):
    def test_FR_CTX2_AC_1_ask_rihma_says_what_the_builder_misses_with_take_me_there(self):
        self.p.write("native_read.json", NATIVE)
        out = ask(self.factory, "What does the builder miss in Equipment loans?", persona="developer")
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/context?reach=own_plans",
                                           "control": "context_reach"}, out)
        self.assertIn("own plans and requirements (2 held in native_read.json)", out["answer"])
        out = knowledge_chat.answer(self.factory, "which agents know the requirements?", self.p, "developer")
        self.assertIn("Held but not given to", out["answer"])
        self.assertEqual(out["navigate"]["control"], "context_reach")
        out = knowledge_chat.answer(self.factory, "what does each agent know about Equipment loans?", None,
                                    "product_owner")
        self.assertIn("not given to", out["answer"])
        self.assertIsNone(knowledge_chat.answer(self.factory, "pause the project", self.p, "developer"))

    def test_FR_CTX2_AC_1_the_held_cells_ask_how_to_give_it_is_answered_from_the_reach_row(self):
        self.p.write("native_read.json", NATIVE)
        for wording, pack in (("How do I give own plans and requirements to the Builder envelope?", "Builder envelope"),
                              ("How do I give own plans and requirements to the Hand-off brief?", "Hand-off brief")):
            out = ask(self.factory, wording, persona="developer", project_id=self.p.pid, view="context")
            self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/context?reach=own_plans",
                                               "control": "context_reach"}, (wording, out))
            self.assertIn("native_read.json", out["answer"])
            self.assertIn(pack, out["answer"])
            self.assertIn("Next step", out["answer"])
            self.assertIn("signed", out["answer"])
        # a kind it is given already says so, and the answer still opens its row
        r = context_reach.reach(self.factory, self.p)
        given = next(k for k in rk.KIND_IDS if r["cells"][k]["builder"]["state"] in ("given", "cut"))
        label = rk.LABEL[given].lower()
        out = knowledge_chat.answer(self.factory, f"How do I give {label} to the Builder envelope?", self.p,
                                    "developer")
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/context?reach={given}",
                                           "control": "context_reach"}, out)
        self.assertIn("already", out["answer"])
        # the button's words for every kind and every built pack name that cell, its row and its state
        for k, label in rk.KINDS:
            for col in r["packs"]:
                if col.get("unavailable"):
                    continue
                q = f"How do I give {label.lower()} to the {col['label']}?"
                out = knowledge_chat.answer(self.factory, q, self.p, "developer")
                self.assertEqual(out["navigate"]["route"], f"#/p/{self.p.pid}/context?reach={k}", q)
                self.assertIn(f"{label.lower()} to the {col['label']}: {r['states'][r['cells'][k][col['id']]['state']]}",
                              out["answer"], q)


class RouteTest(CockpitTestCase):
    def test_FR_CTX2_AC_1_the_route_shows_names_and_sizes_never_content_and_writes_nothing(self):
        p = self.new(title="Read only")
        context_packs.every(self.factory, p)
        before = files_of(p.dir)
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/context/reach?persona=developer")
        self.assertEqual(status, 200, out)
        self.assertEqual({k["kind"] for k in out["kinds"]}, set(rk.KIND_IDS))
        self.assertNotIn('"content"', json.dumps(out))
        self.assertEqual(out["explain"]["card"], "cx-reach")
        self.assertEqual(files_of(p.dir), before)
        status, _, _ = self.call("GET", "/api/projects/no-such-project/context/reach")
        self.assertEqual(status, 404)


if __name__ == "__main__":
    unittest.main()
