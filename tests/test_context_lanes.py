"""Freshness lanes with repository drift (FR-CTX2-AC-2, kernel/context_drift.py and kernel/context_lanes.py).

A project adopted from a real repository: a source read at revision A while Rihmasto's copy is at A plus three
says "behind 3 commits since read"; two more commits in the adopted folder, not synced yet, say the folder is two
ahead; a folder that is not there says not reachable here. Git is asked only rev-list, rev-parse or merge-base,
and the answer is kept ten minutes. The lanes carry each read with its ledger seq and the repository's syncs; the
route reads and writes nothing; Ask Rihma answers with the counts and proposes the sync.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from alignment_fixture import git  # noqa: E402
from data_fixture import adopted  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import context_drift, context_lanes, knowledge_chat, material_git  # noqa: E402
from kernel.adopt import sync  # noqa: E402

ALLOWED = {"rev-list", "rev-parse", "merge-base"}


def commit(root: Path, n: int, word: str) -> None:
    for i in range(n):
        git(root, "commit", "-q", "--allow-empty", "-m", f"{word} {i}", when=f"2026-05-0{i + 1}T10:00:00+00:00")


def folder_of(p) -> Path:
    return Path(context_drift.local_folder(p))


class DriftCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        context_drift.forget()
        self.addCleanup(context_drift.forget)
        self.p = adopted(self)
        self.folder = folder_of(self.p)
        self.a = context_drift.mirror_rev(self.p)
        inv = self.p.read("inventory.json")
        self.p.write("inventory.json", dict(inv, revision=self.a))      # the folder map read at A
        self.p.write("material.json", {"totals": {"files": 3, "read": 2, "listed": 1}, "files": [], "cut": []})
        commit(self.folder, 3, "upstream")
        out = sync(self.p, timeout=60)
        self.assertEqual(out.get("verdict"), "passed", out)


class DriftTest(DriftCase):
    def test_FR_CTX2_AC_2_commits_since_read_and_the_folder_ahead_are_counted_read_only_and_kept(self):
        calls = []
        real = material_git.git

        def spy(cwd, *args, **kw):
            calls.append(args)
            return real(cwd, *args, **kw)

        commit(self.folder, 2, "local")              # in the folder, not synced yet
        with mock.patch.object(material_git, "git", spy):
            d = context_drift.drift(self.p)
            self.assertNotEqual(d["head"], self.a)
            self.assertEqual(d["sources"]["material"]["commits_since"], 3, d)
            self.assertEqual(d["sources"]["material"]["said"], "behind 3 commits since read")
            self.assertEqual(d["folder"]["ahead"], 2, d["folder"])
            self.assertIn("2 commits ahead", d["folder"]["said"])
            self.assertTrue(calls)
            self.assertEqual({a[0] for a in calls} - ALLOWED, set(), calls)
            n = len(calls)
            again = context_drift.drift(self.p)                    # kept: no rev-list runs again
            self.assertEqual(again, d)
            self.assertFalse([a for a in calls[n:] if a[0] == "rev-list"], calls[n:])
        # a folder that is not here is said, never an error
        a = self.p.read("adopted.json")
        self.p.write("adopted.json", dict(a, source=str(self.tmp / "gone")))
        self.assertIn("not reachable here", context_drift.drift(self.p, fresh=True)["folder"]["said"])
        self.p.write("adopted.json", dict(a, source="https://example.invalid/org/repo.git"))
        self.assertIn("not reachable here", context_drift.drift(self.p, fresh=True)["folder"]["said"])

    def test_FR_CTX2_AC_2_a_built_project_and_an_unknown_revision_are_said_not_failed(self):
        built = self.new(title="Built here")
        d = context_drift.drift(built)
        self.assertIn("built here", d["folder"]["said"])
        self.assertEqual(d["sources"], {})
        inv = self.p.read("inventory.json")
        self.p.write("inventory.json", dict(inv, revision="f" * 40))
        d = context_drift.drift(self.p, fresh=True)
        self.assertIsNone(d["sources"]["material"]["commits_since"])
        self.assertIn("not measured", d["sources"]["material"]["said"])


class LanesTest(DriftCase):
    def test_FR_CTX2_AC_2_each_source_has_a_lane_of_reads_and_the_repository_its_syncs(self):
        d = context_lanes.lanes(self.p)
        keys = [r["key"] for r in d["rows"]]
        self.assertEqual(keys[0], "repository")
        self.assertEqual(len(keys), len(set(keys)), keys)   # one lane per key
        material = next(r for r in d["rows"] if r["key"] == "material")
        self.assertEqual(material["chip"], "behind 3 commits since read")
        self.assertEqual(material["tone"], "warning")
        repo = d["repository"]
        ticks = [m for m in repo["marks"] if m["kind"] == "tick"]
        self.assertTrue(ticks and all(isinstance(m["seq"], int) for m in ticks))
        self.assertTrue(any("+3 commits" in m["label"] for m in ticks), ticks)
        reads = [m for r in d["rows"][1:] for m in r["marks"] if m["kind"] == "dot"]
        self.assertTrue(reads and all(m["id"] == f"L-{m['seq']}" for m in reads))
        self.assertIn("behind 3 commits", d["line"])
        self.assertTrue(d["from"] < d["now"])

    def test_FR_CTX2_AC_2_ask_rihma_answers_with_the_counts_and_proposes_the_sync(self):
        commit(self.folder, 2, "local")
        out = knowledge_chat.answer(self.factory, "has the code moved since Rihma read it?", self.p, "developer")
        self.assertEqual(out["navigate"], {"route": f"#/p/{self.p.pid}/context?lanes=1", "control": "context_lanes"})
        self.assertIn("behind 3 commits since read", out["answer"])
        self.assertIn("2 commits ahead", out["answer"])
        self.assertTrue(any(x.get("args", {}).get("op") == "sync_upstream" for x in out["propose"]), out["propose"])
        out = knowledge_chat.answer(self.factory, f"is {self.p.meta['title']}'s context behind the code?", None,
                                    "developer")
        self.assertEqual(out["navigate"]["control"], "context_lanes")


class RouteTest(CockpitTestCase):
    def test_FR_CTX2_AC_2_the_lanes_route_reads_and_writes_nothing(self):
        context_drift.forget()
        p = adopted(self)
        before = {str(f): f.stat().st_mtime_ns for f in p.dir.rglob("*") if f.is_file()}
        records = len(p.ledger().records())
        status, out, _ = self.call("GET", f"/api/projects/{p.pid}/context/lanes?persona=it")
        self.assertEqual(status, 200, out)
        self.assertEqual(out["explain"]["card"], "cx-lanes")
        self.assertTrue(out["rows"])
        self.assertEqual(len(p.ledger().records()), records)
        self.assertEqual({str(f): f.stat().st_mtime_ns for f in p.dir.rglob("*") if f.is_file()}, before)
        status, src, _ = self.call("GET", f"/api/projects/{p.pid}/data/source?source=material")
        self.assertEqual(status, 200, src)
        self.assertIn("drift", src)
        self.assertEqual(self.call("GET", "/api/projects/nope/context/lanes")[0], 404)
        json.dumps(out)


if __name__ == "__main__":
    unittest.main()
