"""FR-RPJ1-AC-30 and AC-31: an adopted project's origin sync is honest and idempotent (sweep SW-adopt-data-1 to 4).

A project adopted from a local clone whose origin is a machine over ssh: the origin's ssh address is rewritten by git
(``url.<folder>.insteadOf``) to a folder of the test, so nothing leaves this machine; every name is invented.

- when the machine does not answer, a sync is not measured with why, never "synced: 0 new commits" or passed; Ask
  Rihma and Start here say so and offer to test the connection;
- the polls fetch the origin at most once per interval, and the ledger records ``origin_fetched`` only when the
  origin's branches moved or whether it answers changed;
- one open "Upstream changed: review" card per project: a newer head supersedes the older ones;
- accepting it takes the commit in (main merges it, the kernel's own `.gnomon/` stays main's, the baseline moves), or
  says why not; Sync then opens no card again and Ask never claims it would.
"""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import adopt, adopt_origin, automations_actions, change_outcome, start_here, upstream_cards  # noqa: E402
from kernel import upstream_chat  # noqa: E402
from kernel.adopt import _upstream_head, sync  # noqa: E402
from kernel.canon import Canon  # noqa: E402
from kernel.change import submit  # noqa: E402

ADDRESS = "gpu-box:work/agents"
NOT_RUN = {"verdict": "not measured", "reason": "not run in this test", "meaning": "", "runs": []}
GIT = ["git", "-c", "user.name=Test", "-c", "user.email=test@example.invalid", "-c", "commit.gpgsign=false"]
OWNER = {"person": "Aino Example", "persona": "business_owner"}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run([*GIT, *args], cwd=cwd, check=True, capture_output=True, text=True).stdout.strip()


def commit(repo: Path, files: dict[str, str], message: str) -> str:
    for name, text in files.items():
        (repo / name).parent.mkdir(parents=True, exist_ok=True)
        (repo / name).write_text(text, encoding="utf-8")
    git(repo, "add", "-A")
    git(repo, "commit", "-q", "-m", message)
    return git(repo, "rev-parse", "HEAD")


class OriginSyncTest(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.origin = self.tmp / "on-the-gpu-box"
        self.origin.mkdir()
        git(self.origin, "init", "-q", "-b", "main")
        self.first = commit(self.origin, {"README.md": "# Agents\n\nAgents that run on the box.\n",
                                          ".gnomon/config.toml": "[project]\nname = 'agents'\n"}, "start")
        self.clone = self.tmp / "clone-here"
        git(self.tmp, "clone", "-q", str(self.origin), str(self.clone))
        with mock.patch("kernel.adopt.characterise", return_value=NOT_RUN):
            self.p = adopt.adopt(self.factory, "Agents", source=str(self.clone), intent="maintain",
                                 person="Aino Example", persona="developer")
        self.p.write("adopted.json", self.p.read("adopted.json") | {"origin": ADDRESS})
        self.bare = self.p.path("repo.git")
        self.reach(self.origin)

    def reach(self, folder: Path) -> None:
        """git reads the box's ssh address as this folder (a folder that is not there: the box does not answer)."""
        for old in (self.origin, self.tmp / "gone"):
            subprocess.run(["git", "config", "--unset-all", f"url.{old}.insteadOf"], cwd=self.bare, check=False)
        git(self.bare, "config", f"url.{folder}.insteadOf", ADDRESS)

    def upstream_step(self) -> dict:
        return next(s for s in start_here.steps(self.p)[0] if s["id"].startswith("upstream"))

    def kinds(self, kind: str) -> int:
        return len(self.p.ledger().of_kind(kind))

    # -- SW-adopt-data-2 ---------------------------------------------------------------------------------------------

    def test_FR_RPJ1_AC_30_a_sync_whose_machine_does_not_answer_is_not_measured_and_says_why(self):
        self.reach(self.tmp / "gone")
        drift = sync(self.p)
        self.assertEqual(drift["verdict"], "not measured")
        self.assertIn("did not answer", drift["reason"])
        self.assertFalse(drift["origin"]["ok"])
        self.assertEqual(self.p.read("adopted.json")["last_sync"]["verdict"], "not measured")
        asked = upstream_chat.answer(self.factory, "is it up to date?", self.p, "developer")
        self.assertNotIn("0 new commit", asked["answer"])
        self.assertIn("not measured, its origin did not answer", asked["answer"])
        self.assertIn("Test connection", asked["answer"])
        self.assertNotIn("opens a change card", asked["answer"])
        self.assertEqual(asked["navigate"], {"route": "#/settings", "control": "reach_test"})
        first = self.upstream_step()
        self.assertEqual((first["id"], first["control"]), ("upstream_unreachable", "reach_test"))

    def test_FR_RPJ1_AC_30_the_data_sync_route_warns_when_the_machine_does_not_answer(self):
        from cockpit.context_routes import ContextRoutes

        self.reach(self.tmp / "gone")
        api = ContextRoutes.__new__(ContextRoutes)
        api._project = lambda pid: self.p
        api._who = lambda body, pid: ("Aino Example", "developer")
        status, out = api.post_data_sync(self.p.pid, {})
        self.assertEqual((status, out["verdict"], out["tone"]), (200, "not measured", "warning"))
        self.assertNotIn("synced: 0 new commits", out["said"])
        self.assertIn("did not answer", out["said"])

    # -- SW-adopt-data-4 ---------------------------------------------------------------------------------------------

    def test_FR_RPJ1_AC_30_polls_fetch_the_origin_once_per_interval_and_record_only_what_changed(self):
        real, fetched = adopt._net, []

        def counting(cwd, *args, **kw):
            if "fetch" in args and adopt_origin.REMOTE in args:
                fetched.append(args)
            return real(cwd, *args, **kw)

        with mock.patch("kernel.adopt._net", side_effect=counting):
            for _ in range(3):              # three automations polling the same repository in one round
                automations_actions.repo_head(self.p, None)
            self.assertEqual((len(fetched), self.kinds("origin_fetched")), (1, 1))
            self.clock.advance(seconds=adopt_origin.FETCH_S + 1)
            automations_actions.repo_head(self.p, None)            # the next round fetches, nothing moved
            self.assertEqual((len(fetched), self.kinds("origin_fetched")), (2, 1))
            newer = commit(self.origin, {"agent.py": "def run():\n    return 1\n"}, "agent")
            self.clock.advance(seconds=adopt_origin.FETCH_S + 1)
            self.assertEqual(automations_actions.repo_head(self.p, None), ("main", newer))
            self.assertEqual((len(fetched), self.kinds("origin_fetched")), (3, 2))   # it moved: recorded once
            self.reach(self.tmp / "gone")
            self.clock.advance(seconds=adopt_origin.FETCH_S + 1)
            automations_actions.repo_head(self.p, None)
            self.clock.advance(seconds=adopt_origin.RETRY_S + 1)
            automations_actions.repo_head(self.p, None)
        self.assertEqual(self.kinds("origin_unreachable"), 1)          # it stopped answering: recorded once
        self.assertEqual(_upstream_head(self.bare, "main"), newer)     # never back to the clone here

    # -- SW-adopt-data-3 ---------------------------------------------------------------------------------------------

    def test_FR_RPJ1_AC_31_one_upstream_card_per_new_head_and_the_older_ones_are_superseded(self):
        cards = []
        for i in range(3):
            commit(self.origin, {f"step{i}.py": f"STEP = {i}\n"}, f"step {i}")
            cards.append(sync(self.p)["card"])
        self.assertEqual([c["id"] for c in upstream_cards.open_cards(self.p)], [cards[-1]])
        closed = Canon(self.p).get_card(cards[0])
        self.assertEqual(closed["state"], "withdrawn")
        self.assertIn(f"superseded by {cards[1]}", closed["closed"]["why"])
        self.assertEqual(self.kinds("upstream_change_superseded"), 2)
        step = self.upstream_step()
        self.assertEqual(step["label"], f"Review the upstream change {cards[-1]}")       # one decision, no "(3 waiting)"
        # a pile left by earlier syncs is tidied on the next sync, even when nothing moved
        for _ in range(2):
            submit(self.p, persona="developer", person=upstream_cards.UPSTREAM, text="Upstream changed: review\n\nold")
        sync(self.p)
        self.assertEqual(len(upstream_cards.open_cards(self.p)), 1)

    # -- SW-adopt-data-1 ---------------------------------------------------------------------------------------------

    def test_FR_RPJ1_AC_31_accepting_the_upstream_change_takes_the_commit_in_and_sync_does_not_loop(self):
        main = git(self.bare, "rev-parse", "main")
        kernel_gnomon = git(self.bare, "rev-parse", "main:.gnomon")
        newer = commit(self.origin, {"agent.py": "def run():\n    return 1\n",
                                     ".gnomon/config.toml": "[project]\nname = 'agents2'\n"}, "agent and gnomon")
        card = sync(self.p)["card"]
        Canon(self.p).decide(card, "accept", **OWNER)
        history: list = []
        change_outcome.apply_accepted(self.p, None, history)          # the run after the decision
        self.assertEqual(list(history[0]), ["upstream_taken_in"])
        self.assertFalse(self.p.ledger().of_kind("change_not_applied"))
        merged = git(self.bare, "rev-parse", "main")
        self.assertEqual(git(self.bare, "rev-parse", f"{merged}^1"), main)
        self.assertEqual(git(self.bare, "rev-parse", f"{merged}^2"), newer)
        self.assertEqual(git(self.bare, "show", f"{merged}:agent.py"), "def run():\n    return 1")
        self.assertEqual(git(self.bare, "rev-parse", f"{merged}:.gnomon"), kernel_gnomon)   # the kernel's surface
        self.assertEqual(self.p.read("adopted.json")["baseline"], newer)
        self.assertEqual(change_outcome.said(self.p, card), "accepted and taken in")
        again = sync(self.p)                                            # nothing new: no card, no loop
        self.assertEqual((again["verdict"], again["new_commits"], again["card"]), ("passed", 0, None))
        asked = upstream_chat.answer(self.factory, "is it up to date?", self.p, "developer")
        self.assertIn(f"{card} was accepted and taken in", asked["answer"])
        self.assertIn("a change card opens only when the code moved", asked["answer"])

    def test_FR_RPJ1_AC_31_an_accepted_change_that_conflicts_says_why_and_what_next(self):
        work = self.tmp / "main-work"
        git(self.tmp, "clone", "-q", str(self.bare), str(work))
        git(work, "checkout", "-q", "main")
        commit(work, {"README.md": "# Agents\n\nBuilt here.\n"}, "factory work")
        git(work, "push", "-q", "origin", "main")
        commit(self.origin, {"README.md": "# Agents\n\nChanged on the box.\n"}, "box work")
        card = sync(self.p)["card"]
        Canon(self.p).decide(card, "accept", **OWNER)
        before = git(self.bare, "rev-parse", "main")
        change_outcome.apply_accepted(self.p, None, [])
        self.assertEqual(git(self.bare, "rev-parse", "main"), before)               # nothing moved
        got = change_outcome.outcome(self.p, card)
        self.assertEqual(got["state"], "not_applied")
        self.assertIn("conflicts with what main holds in 1 file(s): README.md", got["why"])
        step = self.upstream_step()
        self.assertEqual(step["label"], f"Take in the upstream change {card} by hand")
        self.assertIn("README.md", step["why"])
        self.assertEqual(step["control"], "handoff")                   # Hand off to an agent, the project's header
        self.assertIn(step["control"], control_ids())
        self.assertIn("Hand off to an agent", step["why"])
        asked = upstream_chat.answer(self.factory, "is it up to date?", self.p, "developer")
        self.assertIn(f"{card} was accepted but not taken in", asked["answer"])
        self.assertIsNone(sync(self.p)["card"])                       # Sync does not loop


def control_ids() -> set[str]:
    import json

    ui = json.loads((Path(__file__).resolve().parents[1] / "cockpit" / "ui_map.json").read_text(encoding="utf-8"))
    return {c["id"] for c in ui["controls"]}


class StartHereControlsTest(unittest.TestCase):
    def test_FR_RPJ1_AC_31_every_start_here_step_control_the_kernel_names_is_a_control_on_the_map(self):
        """Take me there highlights a step's control by its id in cockpit/ui_map.json: one missing there points at
        nothing (SW-adopt-data-1). Read from the kernel's Start here steps as written, never by running them."""
        import re

        kernel = Path(__file__).resolve().parents[1] / "kernel"
        files = [*sorted(kernel.glob("start_here*.py")), kernel / "upstream_cards.py", kernel / "next_order.py"]
        named = {(f.name, c) for f in files
                 for c in re.findall(r'"control":\s*"([\w.-]+)"', f.read_text(encoding="utf-8"))}
        self.assertTrue(named)
        ids = control_ids()
        self.assertEqual([x for x in sorted(named) if x[1] not in ids], [])


if __name__ == "__main__":
    unittest.main()
