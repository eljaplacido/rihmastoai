"""FR-RPJ1-AC-13: a project adopted from a local clone whose origin is elsewhere is read from that origin too.

A project is often adopted from a clone on this computer whose origin is a folder on another machine over ssh. Nothing
updates that clone, so Rihmasto fetches the origin into its own mirror (read-only), moves the upstream forward to it,
and says everywhere when it last did, that it read only the local copy, or that the origin did not answer. Here the
origin's ssh address is rewritten by git (``url.<folder>.insteadOf``) to a folder of the test, so nothing leaves this
machine; every name is invented.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import adopt_origin, automation_map, automations_actions, data_sources, upstream_chat  # noqa: E402
from kernel.adopt import _upstream_head, adopt, sync  # noqa: E402
from kernel.adopted_state import state  # noqa: E402

ADDRESS = "gpu-box:work/agents"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}
GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]


def git(cwd: Path, *args: str) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, name: str, text: str) -> str:
    (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", f"add {name}")
    return git(repo, "rev-parse", "HEAD")


class OriginTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.origin = self.tmp / "on-the-gpu-box"
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        self.first = commit(self.origin, "README.md", "# Agents\n\nAgents that run on the box.\n")
        self.clone = self.tmp / "clone-here"
        git(self.tmp, "clone", "-q", str(self.origin), str(self.clone))
        with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
            self.p = adopt(self.factory, "Agents", source=str(self.clone), intent="maintain", person="Aino Example",
                           persona="developer")
        a = self.p.read("adopted.json")
        self.p.write("adopted.json", a | {"origin": ADDRESS})          # its clone's origin is on the box, over ssh
        self.reach(self.origin)

    def reach(self, folder: Path) -> None:
        """git reads the box's ssh address as this folder (a folder that is not there: the box does not answer)."""
        bare = self.p.path("repo.git")
        subprocess.run(["git", "config", "--unset-all", f"url.{self.origin}.insteadOf"], cwd=bare, check=False)
        subprocess.run(["git", "config", "--unset-all", f"url.{self.tmp / 'gone'}.insteadOf"], cwd=bare, check=False)
        git(bare, "config", f"url.{folder}.insteadOf", ADDRESS)

    def test_FR_RPJ1_AC_13_a_local_clone_s_origin_elsewhere_is_fetched_and_every_view_says_when(self):
        said = adopt_origin.said(self.p)
        self.assertEqual(said["state"], "never")
        self.assertIn("read only the local copy at", said["line"])
        self.assertIn("never fetched from there", said["line"])
        self.assertIn("never fetched from there", state(self.p)["origin_read"]["line"])
        row = data_sources.one(self.p, "repository")
        self.assertEqual((row["state"], row["cell"]), ("look", "only a local copy"))     # never called fresh
        org = automation_map._context(self.p)["origin"]
        self.assertEqual(automation_map._reads_of(org)[0]["words"], f"a local copy of {ADDRESS}")
        asked = upstream_chat.answer(self.factory, "is it up to date?", self.p, "developer")
        self.assertIn("never fetched from there", asked["answer"])
        self.assertEqual(asked["propose"][0]["args"]["op"], "sync_upstream")
        # new work on the box, never pulled into the clone here: a sync reads it from the box
        newer = commit(self.origin, "agent.py", "def run():\n    return 1\n")
        self.assertEqual(automations_actions.repo_head(self.p, None), ("main", newer))    # the watch's poll sees it
        drift = sync(self.p)
        self.assertEqual((drift["verdict"], drift["upstream"], drift["new_commits"]), ("passed", newer, 1))
        self.assertTrue(drift["card"])
        self.assertEqual(git(self.clone, "rev-parse", "HEAD"), self.first)        # the person's clone is untouched
        said = adopt_origin.said(self.p)
        self.assertEqual(said["state"], "fetched")
        self.assertIn(f"Read from its origin {ADDRESS} (gpu-box over ssh): last fetched 2026-11-22 12:00 UTC",
                      said["line"])
        self.assertNotIn("fresh", said["line"])
        row = data_sources.one(self.p, "repository")
        self.assertIn("last fetched", row["detail"])
        self.assertEqual(row["state"], "ok")
        bare = self.p.path("repo.git")
        self.assertEqual(git(bare, "config", "--get", "remote.origin.pushurl"), "rihma-never-pushes-upstream://read-only")
        # the box does not answer: said with when and why, the mirror keeps what it read and never moves back
        self.reach(self.tmp / "gone")
        self.clock.advance(hours=1)
        drift = sync(self.p)
        self.assertEqual(drift["verdict"], "not measured")            # never passed when the box did not answer
        self.assertEqual(_upstream_head(bare, "main"), newer)
        said = adopt_origin.said(self.p)
        self.assertEqual(said["state"], "unreachable")
        self.assertIn("did not answer at 2026-11-22 13:00 UTC", said["line"])
        self.assertIn("last fetched from there 2026-11-22 12:00 UTC", said["line"])
        self.assertEqual(data_sources.one(self.p, "repository")["state"], "look")
        # a poll does not try again within the wait; a person's sync always does
        fetched = len(self.p.ledger().of_kind("origin_unreachable"))
        self.assertTrue(adopt_origin.refresh(self.p)["skipped"])
        self.assertEqual(len(self.p.ledger().of_kind("origin_unreachable")), fetched)

    def test_FR_RPJ1_AC_13_a_project_adopted_from_its_address_or_a_folder_with_no_remote_has_no_origin_elsewhere(self):
        a = self.p.read("adopted.json")
        self.p.write("adopted.json", a | {"origin": a["source"]})
        self.assertIsNone(adopt_origin.said(self.p))
        self.assertIsNone(adopt_origin.refresh(self.p))
        self.p.write("adopted.json", a | {"source_kind": "url", "source": ADDRESS, "origin": ADDRESS})
        self.assertIsNone(adopt_origin.remote(self.p))
        self.assertIsNone(upstream_chat.answer(self.factory, "what is the weather?", self.p, "developer"))

    def test_FR_RPJ1_AC_13_a_read_of_its_own_sources_never_moves_its_code_back_to_the_stale_clone(self):
        from kernel import native_history

        newer = commit(self.origin, "agent.py", "def run():\n    return 1\n")
        sync(self.p)
        bare = self.p.path("repo.git")
        self.assertEqual(_upstream_head(bare, "main"), newer)
        got = native_history.fetch(self.p)          # Read again of its own sources fetches the upstream first
        self.assertEqual(_upstream_head(bare, "main"), newer)          # never back to what the clone here holds
        self.assertFalse(got["moved"], got)

    def test_FR_RPJ1_AC_13_only_a_question_about_its_code_gets_the_freshness_answer(self):
        for asked in ("is it up to date?", "Is this behind the GPU machine?", "is it behind its origin?"):
            self.assertIsNotNone(upstream_chat.answer(self.factory, asked, self.p, "developer"), asked)
        for asked in ("is this behind schedule?", "is it up to date with the spec?", "were there new commits in the "
                      "last week?"):
            self.assertIsNone(upstream_chat.answer(self.factory, asked, self.p, "developer"), asked)

    def test_FR_RPJ1_AC_13_a_hosted_origin_read_only_as_a_local_copy_is_said_so_on_the_map(self):
        hosted = "https://github.com/example-org/agents"
        self.p.write("adopted.json", self.p.read("adopted.json") | {"origin": hosted})
        said = adopt_origin.said(self.p)
        self.assertIn(f"Its origin is {hosted}, but Rihmasto has read only the local copy", said["line"])
        reads = automation_map._reads_of(automation_map._context(self.p)["origin"])
        self.assertEqual((reads[0]["place"], reads[0]["copy"]), ("github", True))
        self.assertEqual(reads[0]["words"], "a local copy of GitHub example-org/agents")
        band = {"kind": "cloud", "items": ["ci:1"], "reads": ["a", "b"], "copies": ["b"]}
        self.assertEqual(automation_map._note(band), "1 thing(s) run here; 2 project(s) come from here, 1 of them "
                         "read only from a local copy that was not fetched from here: sync them to read it.")
        # a private repository there: the signed-in GitHub CLI answers for the origin too, as for the upstream
        from kernel import adopt

        bare = self.p.path("repo.git")
        adopt_origin._set_remote(bare, hosted)
        with mock.patch("kernel.adopt.shutil.which", return_value="gh"):
            flags = adopt._github_sign_in(bare, ("fetch", "-q", "--prune", "origin"))
        self.assertEqual(flags, ["-c", "credential.https://github.com.helper=!gh auth git-credential"])


if __name__ == "__main__":
    unittest.main()
