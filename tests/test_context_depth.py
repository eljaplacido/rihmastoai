"""Reading depth (FR-CTX2-AC-3, kernel/context_depth.py): how much of a project's folder Rihma read.

The folder map's files by what was done with each (read, summarised, listed, skipped, never looked at, may hold
secrets), summing to the whole repository; each cut file with how much of it was given; a project built here and
one never read say so with their step; a segment's files page stably; a secret's row never carries more than its
path and why; the routes read (400 for an unknown action); Ask Rihma answers with the numbers.
"""

import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import context_depth, knowledge_chat  # noqa: E402
from kernel.assistant import ask  # noqa: E402

SECRET_TEXT = "zq-secret-value-5531"


def material():
    files = [{"path": "README.md", "size": 900, "kind": "doc", "action": "read", "why": "read in full", "chars": 900,
              "of": 900},
             {"path": "AGENTS.md", "size": 7000, "kind": "doc", "action": "summarised",
              "why": "the budget: its first 4,970 of 7,000 characters", "chars": 4970, "of": 7000},
             {"path": "docs/guide.md", "size": 3000, "kind": "doc", "action": "summarised",
              "why": "the budget: its first 1,500 of 3,000 characters", "chars": 1500, "of": 3000},
             {"path": ".env", "size": 40, "kind": "other", "action": "skipped", "why": "may hold secrets: never read",
              "chars": 0},
             {"path": "build/out.bin", "size": 99, "kind": "other", "action": "skipped", "why": "a build output",
              "chars": 0}]
    files += [{"path": f"src/m{i:03d}.py", "size": 10 + i, "kind": "code", "action": "listed",
               "why": "code: listed, read by rule", "chars": 0} for i in range(120)]
    return {"files": files, "not_looked_at": 30, "budget": 40000, "cut": ["AGENTS.md: the budget"],
            "totals": {"files": len(files), "read": 1, "summarised": 2, "listed": 120, "skipped": 2, "secrets": 1,
                       "chars": 7370, "budget": 40000}}


class DepthTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.new(title="Deep reads")
        self.p.write("material.json", material())
        self.p.write("inventory.json", {"files": 400, "revision": "a" * 40})

    def test_FR_CTX2_AC_3_segments_sum_to_the_whole_and_each_cut_file_says_how_much_was_given(self):
        d = context_depth.depth(self.p)
        self.assertEqual(d["state"], "read")
        seg = {s["key"]: s["count"] for s in d["segments"]}
        self.assertEqual(seg, {"read": 1, "summarised": 2, "listed": 120, "skipped": 1, "never_looked": 30 + 400 - 155,
                               "secrets": 1})
        self.assertEqual(sum(seg.values()), d["whole"])
        self.assertEqual(d["whole"], 400)
        self.assertEqual([c["path"] for c in d["cut"]], ["docs/guide.md", "AGENTS.md"])
        self.assertEqual({c["path"]: c["given_pct"] for c in d["cut"]}, {"docs/guide.md": 50, "AGENTS.md": 71})
        self.assertIn("1 read, 2 summarised, 120 listed, 275 never looked at of 400 files", d["said"])
        self.assertIn("1 that may hold secrets never read", d["said"])
        self.assertEqual([h["label"] for h in d["how"]], ["Open the folder map's source", "Give a cut file in full"])

    def test_FR_CTX2_AC_3_a_file_summarised_by_its_kind_is_not_cut_and_no_share_is_over_whole(self):
        mp = material()
        mp["files"].append({"path": "api/openapi.yaml", "size": 1000, "kind": "api", "action": "summarised",
                            "why": "an API description", "chars": 1100, "of": 1000})
        self.p.write("material.json", mp)
        d = context_depth.depth(self.p)
        self.assertNotIn("api/openapi.yaml", [c["path"] for c in d["cut"]])
        self.assertEqual([c["path"] for c in d["cut"]], ["docs/guide.md", "AGENTS.md"])
        self.assertTrue(all(c["given_pct"] <= 100 for c in d["cut"]), d["cut"])
        self.assertNotIn("110%", d["said"])
        out = knowledge_chat.answer(self.factory, "was api/openapi.yaml cut?", self.p, "developer")
        self.assertNotIn("was cut", out["answer"])
        self.assertNotIn("110%", out["answer"])
        self.assertIn("api/openapi.yaml was not cut: it was summarised whole for its kind (an API description)",
                      out["answer"])
        # a row cut for the budget whose characters reach past the file (the heading's cost) stays at 100%
        self.assertEqual(context_depth._cut([{"path": "x.md", "action": "summarised", "chars": 1010, "of": 1000,
                                              "why": "the budget: its first 990 of 1,000 characters"}])[0]["given_pct"],
                         100)

    def test_FR_CTX2_AC_3_files_page_stably_and_a_secret_row_is_its_path_and_why_only(self):
        first = context_depth.files(self.p, "listed", offset=0, limit=50)
        second = context_depth.files(self.p, "listed", offset=50, limit=50)
        self.assertEqual((first["total"], first["more"], len(first["files"])), (120, True, 50))
        self.assertEqual(first["files"][0]["path"], "src/m000.py")
        self.assertEqual(second["files"][0]["path"], "src/m050.py")
        self.assertEqual(context_depth.files(self.p, "listed", offset=50, limit=50), second)
        secrets = context_depth.files(self.p, "secrets")
        self.assertEqual(secrets["files"], [{"path": ".env", "why": "may hold secrets: never read"}])
        self.assertNotIn(SECRET_TEXT, json.dumps(secrets))
        with self.assertRaises(ValueError):
            context_depth.files(self.p, "nonsense")

    def test_FR_CTX2_AC_3_built_here_and_not_read_say_so_with_their_step_never_zero(self):
        built = self.new(title="Made here")
        built.path("repo.git").mkdir(parents=True)
        d = context_depth.depth(built)
        self.assertEqual(d["state"], "built_here")
        self.assertIn("Rihmasto built this repository itself; nothing was read from outside", d["said"])
        fresh = self.new(title="Not read")
        d = context_depth.depth(fresh)
        self.assertEqual(d["state"], "not_read")
        self.assertIn("Not read yet", d["said"])
        self.assertTrue(d["how"])
        self.assertIsNone(d["whole"])

    def test_FR_CTX2_AC_3_ask_rihma_answers_with_the_numbers_and_the_next_step(self):
        out = ask(self.factory, "How much of Deep reads did Rihma read?", persona="developer")
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/context?depth=1", "control": "context_depth"},
                         out)
        self.assertIn("275 never looked at of 400 files", out["answer"])
        self.assertIn("Next step: Give a cut file in full", out["answer"])
        out = knowledge_chat.answer(self.factory, "was AGENTS.md cut?", self.p, "developer")
        self.assertIn("yes, AGENTS.md was cut: 71% of it was given", out["answer"])
        out = knowledge_chat.answer(self.factory, "was README.md cut?", self.p, "developer")
        self.assertIn("README.md was read in full", out["answer"])


class RouteTest(CockpitTestCase):
    def test_FR_CTX2_AC_3_the_routes_read_and_an_unknown_action_is_400(self):
        p = self.new(title="Deep reads")
        p.write("material.json", material())
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/context/depth?persona=it")
        self.assertEqual(status, 200, out)
        self.assertEqual((out["state"], out["explain"]["card"]), ("read", "cx-depth"))
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/context/depth/files?action=listed&offset=100")
        self.assertEqual((status, out["offset"], len(out["files"]), out["more"]), (200, 100, 20, False))
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/context/depth/files?action=everything")
        self.assertEqual(status, 400, out)
        self.assertEqual(self.call("GET", "/api/projects/nope/context/depth")[0], 404)


if __name__ == "__main__":
    unittest.main()
