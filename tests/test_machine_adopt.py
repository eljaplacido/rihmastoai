"""FR-MCH2: a project is adopted, attached, watched and moved between machines.

Machines are folders of the test reached through tests/fake_ssh.py (tests/mch_fakes.py); host ``sleepy`` is a
machine that is off. No network, no real ssh.
"""

import contextlib
import io
import json
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import mch_fakes as F  # noqa: E402
from test_machine_copy import GAME, MachineCase  # noqa: E402

from kernel import machine_copy, machine_fetch, machine_source, machines  # noqa: E402
from kernel.adopt import AdoptionRefused  # noqa: E402


def config(bare: Path, key: str) -> str:
    got = subprocess.run(["git", "config", "--get", key], cwd=bare, capture_output=True, text=True, check=False)
    return got.stdout.strip()


class AdoptFromMachineTest(MachineCase):
    def test_FR_MCH2_AC_1_adopt_from_a_machine_checks_it_read_only_first_and_records_the_machine_not_its_address(self):
        F.git(self.repo, "remote", "add", "origin", "https://dana:s3cret@github.com/example/game.git")
        order = []
        real_probe, real_fetch = machine_source.probe, __import__("kernel.machine_ssh", fromlist=["x"]).fetch

        def probe(*a, **kw):
            order.append("probe")
            return real_probe(*a, **kw)

        def fetch(*a, **kw):
            order.append("fetch")
            return real_fetch(*a, **kw)
        with mock.patch("kernel.machine_source.probe", probe), mock.patch("kernel.machine_ssh.fetch", fetch):
            p = self.adopted()
        self.assertEqual(order[:2], ["probe", "fetch"])                       # checked read-only first
        a = p.read("adopted.json")
        self.assertEqual((a["source"], a["source_kind"]), ("laptop:C:/work/game", "machine"))
        self.assertEqual(p.meta["upstream"], "laptop:C:/work/game")
        self.assertEqual(a["origin"], "https://github.com/example/game")  # credentials taken out
        self.assertEqual(machine_copy.official(p)["machine"], "laptop")
        everything = "".join(p.path(n).read_text(encoding="utf-8") for n in ("adopted.json", "project.json",
                                                                             "ledger.jsonl"))
        self.assertNotIn("dana@", everything)
        self.assertNotIn("s3cret", everything)
        # an ssh address is still refused, with the way to adopt from the machine
        with self.assertRaises(AdoptionRefused) as caught:
            F.adopt_from(self.factory, "Raw", "dana@laptop:C:/work/game")
        self.assertIn("register the machine", str(caught.exception))
        # a folder inside the repository, a snapshot of its working copy, documents only: refused with why
        with self.assertRaises(AdoptionRefused) as caught:
            F.adopt_from(self.factory, "Inside", "machine:laptop:C:/work/game/src")
        self.assertIn("top", str(caught.exception))
        for how in ({"working_copy": True}, {"documents": True}):
            with self.assertRaises(AdoptionRefused, msg=how) as caught:
                F.adopt_from(self.factory, "Snapshot", GAME, **how)
            self.assertIn("commit it there", str(caught.exception))
        self.assertEqual([x.meta["title"] for x in self.factory.projects() if not x.pid.startswith("_")], ["Game"])

    def test_FR_MCH2_AC_2_nothing_is_written_on_the_machine_and_attach_points_to_adopt_instead(self):
        from kernel import wip
        from kernel.attach import AttachRefused, attach
        from kernel.cli import main

        F.uncommitted(self.repo, modified=1, untracked=2)
        before = F.tree(self.repo)
        p = self.adopted()
        machine_fetch.refresh(p, force=True)
        wip.read(p)
        self.assertEqual(F.tree(self.repo), before)                          # byte-identical, .git included
        # the scans and checks judge the fetched commits: the mirror holds the copy's last commit
        head = F.git(self.repo, "rev-parse", "HEAD")
        self.assertEqual(p.read("adopted.json")["baseline"], head)
        self.assertIn("src/game.py", F.git(p.path("repo.git"), "ls-tree", "-r", "--name-only", head))
        # the work left out is said from the machine
        a = p.read("adopted.json")
        self.assertEqual(a["left_out"], {"uncommitted": 2, "untracked": 2})
        with self.assertRaises(AttachRefused) as caught:
            attach(self.factory, "Game here", repo=GAME, **F.WHO)
        self.assertIn("adopt it from the machine instead", str(caught.exception))
        err = io.StringIO()
        with contextlib.redirect_stderr(err), contextlib.redirect_stdout(io.StringIO()):
            code = main(["--home", str(self.factory.home), "repo", "attach", "Game here", "--repo", GAME,
                         "--person", "Dana Example", "--persona", "developer"])
        self.assertEqual(code, 2)
        self.assertIn("adopt it from the machine instead", err.getvalue())


class MoveTest(MachineCase):
    def setUp(self):
        super().setUp()
        self.p = self.adopted()
        server = F.there(self.root, "build-server", "/srv/game")
        server.parent.mkdir(parents=True)
        subprocess.run(["git", "clone", "-q", str(self.repo), str(server)], check=True, capture_output=True)
        F.commit(server, "src/server.py", "PORT = 80\n", "serve it")
        F.register(self.factory, "build-server", "ci@build-server")

    def test_FR_MCH2_AC_3_moving_the_official_copy_is_signed_checked_first_keeps_every_record_and_its_history(self):
        p = self.p
        contract = p.path("contract.json").read_bytes() if p.path("contract.json").exists() else None
        baseline, records = p.read("adopted.json")["baseline"], len(p.ledger().records())
        with self.assertRaises(machine_copy.CopyRefused) as caught:                    # who may move it
            machine_copy.set_official(p, "build-server", "/srv/game", person="Bea Example", persona="business_owner")
        self.assertIn("a developer or IT moves", str(caught.exception))
        other = F.there(self.root, "build-server", "/srv/other")
        other.mkdir(parents=True)
        F.git(other, "init", "-q", "-b", "main")
        F.commit(other, "README.md", "# Something else\n")
        with self.assertRaises(machine_copy.CopyRefused) as caught:                    # another repository
            machine_copy.set_official(p, "build-server", "/srv/other", **F.WHO)
        self.assertIn("shares nothing", str(caught.exception))
        F.register(self.factory, "sleepy-box", "sleepy")
        with self.assertRaises(machine_copy.CopyRefused) as caught:                    # does not answer
            machine_copy.set_official(p, "sleepy-box", "/srv/game", **F.WHO)
        self.assertIn("checked first", str(caught.exception))
        self.assertEqual(machine_copy.official(p)["machine"], "laptop")                # nothing moved
        d = machine_copy.set_official(p, "build-server", "/srv/game", why="the work moved", **F.WHO)
        self.assertEqual((d["official"]["machine"], d["official"]["path"]), ("build-server", "/srv/game"))
        self.assertEqual(d["read"]["state"], "read")
        self.assertEqual(d["read"]["commits"][0]["subject"], "serve it")
        self.assertEqual(d["official"]["history"][-1]["machine"], "laptop")
        rec = p.ledger().of_kind("official_copy_set")[-1]["event"]["payload"]
        self.assertEqual((rec["previous"]["machine"], rec["why"], rec["person"]), ("laptop", "the work moved",
                                                                                   "Dana Example"))
        self.assertEqual((rec["path_sha"], rec["previous"]["path_sha"]),
                         (machine_copy.path_sha("/srv/game"), machine_copy.path_sha("C:/work/game")))
        self.assertNotIn("srv/game", json.dumps(rec))                           # the ledger keeps no path
        self.assertNotIn("work/game", json.dumps(rec))
        self.assertEqual(p.read("adopted.json")["baseline"], baseline)                # every record kept
        self.assertGreater(len(p.ledger().records()), records)
        if contract is not None:
            self.assertEqual(p.path("contract.json").read_bytes(), contract)
        self.assertNotIn("ci@", p.path("ledger.jsonl").read_text(encoding="utf-8"))
        # and back to this computer: a clone here; the ssh settings of the mirror are taken out
        here = self.tmp / "here-game"
        subprocess.run(["git", "clone", "-q", str(self.repo), str(here)], check=True, capture_output=True)
        bare = p.path("repo.git")
        self.assertTrue(config(bare, "core.sshCommand"))
        d = machine_copy.set_official(p, None, str(here), why="back home", **F.WHO)
        self.assertIsNone(d["official"]["machine"])
        self.assertEqual(Path(d["official"]["path"]).resolve(), here.resolve())
        self.assertEqual((config(bare, "core.sshCommand"), config(bare, "remote.upstream.uploadpack")), ("", ""))
        self.assertEqual([h["machine"] for h in d["official"]["history"]], ["laptop", "build-server"])
        self.assertIsNone(machine_copy.on_machine(p))

    def test_FR_MCH2_AC_3_a_refused_move_leaves_the_mirror_s_settings_as_they_were(self):
        here = self.tmp / "orders-here"
        here.mkdir()
        F.git(here, "init", "-q", "-b", "main")
        F.commit(here, "README.md", "# Orders\n")
        local = F.adopt_local(self.factory, "Orders", here)
        bare = local.path("repo.git")
        before = {key: config(bare, key) for key in machine_copy.MIRROR_KEYS}
        with self.assertRaises(machine_copy.CopyRefused) as caught:         # the game on the server: another history
            machine_copy.set_official(local, "build-server", "/srv/game", **F.WHO)
        self.assertIn("shares nothing", str(caught.exception))
        self.assertEqual({key: config(bare, key) for key in machine_copy.MIRROR_KEYS}, before)
        self.assertEqual(config(bare, "protocol.allow"), "")               # an https upstream would still fetch
        self.assertEqual(config(bare, "remote.candidate.url"), "")
        self.assertIsNone(machine_copy.on_machine(local))

    def test_FR_MCH2_AC_4_rihmasto_sync_is_a_person_s_and_reads_the_machine_at_once(self):
        bare = self.p.path("repo.git")
        machine_fetch.refresh(self.p, force=True)
        new = F.commit(self.repo, "src/now.py", "NOW = 1\n", "made a minute ago")
        self.clock.advance(seconds=60)                                       # within the polls' shared window
        with mock.patch.object(machine_fetch, "upstream_fetch", wraps=machine_fetch.upstream_fetch) as hook:
            code, out = self.cli("sync", self.p.pid)
        self.assertEqual(code, 0, out)
        self.assertTrue(hook.call_args.kwargs["asked"])                     # a person's: never throttled like a poll
        self.assertEqual(F.git(bare, "rev-parse", "refs/remotes/upstream/main"), new)

    def test_FR_MCH2_AC_6_ask_rihma_checks_a_folder_on_a_machine_only_for_whom_the_route_lets_and_on_record(self):
        from kernel.assistant import ask
        from kernel.learn import factory_project

        def probed():
            return factory_project(self.factory).ledger().of_kind("machine_copy_probed")
        with mock.patch("kernel.machine_source.probe", side_effect=AssertionError("probed")):
            for persona in ("stakeholder", "business_owner", "product_owner"):    # C14: a developer or IT only
                for q in ("check C:/work/game on laptop", "adopt C:/work/game from laptop"):
                    got = ask(self.factory, q, persona=persona, project_id=None, model=None, person="Dana Example")
                    self.assertIn(f"developer or IT does that, not {persona.replace('_', ' ')}", got["answer"], q)
                    self.assertNotIn("adopt_from_machine", json.dumps(got["propose"]), q)
                with self.assertRaises(AdoptionRefused) as caught:     # the kernel refuses it too (CLI, cockpit job)
                    F.adopt_from(self.factory, "Again", "machine:laptop:C:/work/game", persona=persona)
                self.assertIn("developer or IT", str(caught.exception))
        self.assertEqual(probed(), [])
        got = ask(self.factory, "check C:/work/game on laptop", persona="developer", project_id=None, model=None,
                  person="Dana Example")
        self.assertIn("Checked now, read-only", got["answer"])
        rec = probed()[-1]["event"]["payload"]
        self.assertEqual((rec["machine"], rec["person"], rec["persona"], rec["via"], rec["verdict"]),
                         ("laptop", "Dana Example", "developer", "chat", "ok"))
        self.assertNotIn("dana@", json.dumps(rec))
        self.assertNotIn("work/game", json.dumps(rec))                         # a short hash, never the path

    def test_FR_MCH2_AC_4_the_watch_sync_sources_and_repo_trigger_read_the_machine_and_offline_records_no_failure(self):
        from kernel import adopt_watch, automations_run, native_history
        from kernel.store import Factory

        p = self.p
        machine_fetch.refresh(p, force=True)
        F.commit(self.repo, "src/new.py", "NEW = 1\n", "a new feature")
        self.clock.advance(seconds=machine_fetch._limits()[0] + 1)
        got = adopt_watch.fire(p, "commits")
        self.assertEqual(got["outcome"], "done", got)
        self.assertTrue(got.get("ref"), got)                                   # "Upstream changed: review"
        # the machine stops answering: not measured, no failure recorded, no notice
        self.sleep(p)
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        with mock.patch("kernel.automations_actions.send_notice") as notice:
            got = adopt_watch.fire(p, "commits")
            fetched = native_history.fetch(p)
        self.assertEqual(got["outcome"], "nothing", got)
        self.assertEqual(got["verdict"], "not measured")
        self.assertFalse(fetched["ok"])
        self.assertIn("not measured", fetched["line"])
        notice.assert_not_called()
        for kind in ("upstream_sync_failed", "watch_check_failed", "native_sources_fetch_failed"):
            self.assertEqual(p.ledger().of_kind(kind), [], kind)
        # the new-commits trigger keeps polling the other projects
        here = self.tmp / "orders"
        here.mkdir()
        F.git(here, "init", "-q", "-b", "main")
        F.commit(here, "README.md", "# Orders\n")
        local = F.adopt_local(self.factory, "Orders", here)
        a = {"scope": {"kind": "projects", "projects": [p.pid, local.pid]}, "trigger": {"kind": "repo"}}
        state = {}
        import datetime as dt
        automations_run._repo(Factory(self.factory.home, clock=self.clock), a, state,
                              dt.datetime(2026, 12, 2, tzinfo=dt.UTC), True)
        self.assertEqual(set(state["heads"]), {p.pid, local.pid})
        # it resumes when the machine answers
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "dana@laptop", "os": "windows"},
                     person="Ilkka Example", persona="it")
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        self.assertTrue(native_history.fetch(p)["ok"])

    def test_FR_MCH2_AC_5_ask_rihma_proposes_adopting_moving_and_moving_back_by_rule_and_says_who_may(self):
        from kernel.assistant import ask

        def said(q, persona="developer", pid=None):
            return ask(self.factory, q, persona=persona, project_id=pid, model=None)
        F.machine_repo(self.root, "laptop", "C:/work/shop")
        count = len(self.factory.projects())
        got = said("adopt C:/work/shop from laptop")
        self.assertEqual(got["by"], "rule")
        self.assertIn("adopt_from_machine", json.dumps(got["propose"]))
        self.assertIn("machine:laptop:C:/work/shop", json.dumps(got["propose"]))
        self.assertEqual(len(self.factory.projects()), count)                   # a proposal: nothing adopted yet
        got = said("make build-server the official copy at /srv/game", pid=self.p.pid)
        self.assertIn("set_official_copy", json.dumps(got["propose"]))
        self.assertIn("It was read from laptop:C:/work/game", got["answer"])
        got = said("make build-server the official copy at /srv/game", persona="business_owner", pid=self.p.pid)
        self.assertNotIn("set_official_copy", json.dumps(got["propose"]))
        self.assertIn("a developer's or IT's act", got["answer"])
        machine_copy.set_official(self.p, None, str(self._local_clone()), **F.WHO)
        machine_copy.set_official(self.p, "build-server", "/srv/game", **F.WHO)
        got = said("move the official copy back to this computer", pid=self.p.pid)
        self.assertIn("set_official_copy", json.dumps(got["propose"]))
        self.assertIn("this computer at", got["answer"])
        self.assertEqual(machine_copy.official(self.p)["machine"], "build-server")   # unchanged until confirmed
        # a project adopted from a clone whose origin is a registered machine: make that machine its official copy
        clone = self.tmp / "clone-of-shop"
        subprocess.run(["git", "clone", "-q", str(F.there(self.root, "laptop", "C:/work/shop")), str(clone)],
                       check=True, capture_output=True)
        F.git(clone, "remote", "set-url", "origin", "dana@laptop:C:/work/shop")
        shop = F.adopt_local(self.factory, "Shop", clone)
        got = said("which machine is it on?", pid=shop.pid)
        self.assertIn("make laptop:C:/work/shop its official copy", got["answer"])
        self.assertIn("set_official_copy", json.dumps(got["propose"]))

    def _local_clone(self):
        here = self.tmp / "here-game"
        if not here.exists():
            subprocess.run(["git", "clone", "-q", str(self.repo), str(here)], check=True, capture_output=True)
        return here

    def test_FR_MCH2_AC_6_the_copy_is_per_project_the_machines_platform_wide_moving_needs_a_developer_or_it(self):
        from cockpit import solo_routes
        from kernel import parity, scope_table

        self.assertEqual(machine_copy.describe(self.p)["scope"], "project")
        rows = {r["id"]: r for r in scope_table.rows(self.factory, self.p)}
        self.assertEqual(rows["official_copy"]["source"], "project")
        self.assertTrue(rows["official_copy"]["set_per_project"])
        self.assertEqual(rows["machines"]["set_per_project"], False)
        from kernel import scope_sources
        self.assertEqual(scope_sources.official_copy(self.factory, self.p), "project")
        self.assertEqual(scope_sources.official_copy(self.factory, None), "per_project")
        self.assertEqual(machines.describe(self.factory)["scope"], "platform")
        needs = {k: set(v(self.factory, {}, {})) for k, v in solo_routes.NEEDS.items()}
        self.assertEqual(needs["post_copy_set"], {"developer", "it"})
        self.assertIn("stakeholder", needs["post_copy_read"])                  # reading: any persona held
        self.assertNotIn("stakeholder", needs["post_machine_probe"])
        for control in ("copy_read", "copy_set", "adopt_machine"):
            self.assertIn(control, parity.CHAT)
        for control in ("copy_card", "copy_check", "copy_history"):
            self.assertIn(control, parity.READS)
        self.assertEqual(parity.CLI_ROUTES["official-copy set"], "post_copy_set")
        self.assertEqual(parity.CLI_ROUTES["official-copy read"], "post_copy_read")


if __name__ == "__main__":
    unittest.main()
