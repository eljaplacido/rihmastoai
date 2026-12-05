"""FR-MCH1: a project's official copy on another machine is read where it lives, read-only and honestly.

A "machine" is a folder of the test, reached through tests/fake_ssh.py as the person's ssh (tests/mch_fakes.py): the
reads, git's fetch over ssh and a machine that is off (host ``sleepy``) all run without a network. kernel/
machine_ssh.py's own criteria (AC-2, parts of AC-5) are proved in tests/test_machine_ssh*.py.
"""

import contextlib
import io
import json
import shutil
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import mch_fakes as F  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import machine_copy, machine_fetch, machine_source, machines, project_origin, wip  # noqa: E402
from kernel.adopt import AdoptionRefused  # noqa: E402
from kernel.cli import main  # noqa: E402

GAME = "machine:laptop:C:/work/game"


class MachineCase(FactoryTestCase):
    """A laptop (Windows, reached as dana@laptop) holding a game's working copy at C:/work/game."""

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "machines"
        F.fake_ssh(self, self.root)
        self.repo = F.machine_repo(self.root, "laptop", "C:/work/game")
        F.register(self.factory, "laptop", "dana@laptop", os_="windows", agents=["claude-code"])
        project_origin.clear_cache()
        wip._cache.clear()

    def adopted(self, title="Game", source=GAME):
        return F.adopt_from(self.factory, title, source)

    def cli(self, *argv):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            code = main(["--home", str(self.factory.home), *argv])
        return code, out.getvalue()

    def kinds(self, project, kind):
        return [r["event"]["payload"] for r in project.ledger().of_kind(kind)]

    def sleep(self, project):
        """The machine stops answering: its address becomes the host that times out."""
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "dana@sleepy", "os": "windows",
                                    "agents": ["claude-code"]}, person="Ilkka Example", persona="it")


class OfficialCopyTest(MachineCase):
    def test_FR_MCH1_AC_1_the_official_copy_is_a_registered_ssh_machine_and_a_path_kept_per_project_and_the_ledger_never_holds_an_address(self):  # noqa: E501
        p = self.adopted()
        copy = machine_copy.official(p)
        self.assertEqual((copy["machine"], copy["path"], copy["recorded"]), ("laptop", "C:/work/game", True))
        d = machine_copy.describe(p)
        self.assertEqual((d["scope"], d["movers"]), ("project", ["developer", "it"]))
        self.assertEqual(d["machines"], [{"name": "laptop", "os": "windows"}])            # names, never an address
        # without a record, the official copy is the folder on this computer it was brought in from
        here = self.tmp / "orders"
        here.mkdir()
        F.git(here, "init", "-q", "-b", "main")
        F.commit(here, "README.md", "# Orders\n")
        local = F.adopt_local(self.factory, "Orders", here)
        copy = machine_copy.official(local)
        self.assertEqual((copy["machine"], copy["recorded"]), (None, False))
        self.assertEqual(Path(copy["path"]).resolve(), here.resolve())
        self.assertIsNone(machine_copy.on_machine(local))
        # an https or by-hand machine, an unknown machine and a malformed path are refused with why
        machines.add(self.factory, {"name": "web", "reach": "https", "address": "https://example.com"},
                     person="Ilkka Example", persona="it")
        machines.add(self.factory, {"name": "phone", "reach": "hand"}, person="Ilkka Example", persona="it")
        for name in ("web", "phone", "nowhere"):
            got = machine_source.probe(self.factory, name, "/srv/app")
            self.assertEqual(got["verdict"], "refused", name)
            self.assertTrue(got["said"], name)
            with self.assertRaises(machine_copy.CopyRefused):
                machine_copy.set_official(p, name, "/srv/app", **F.WHO)
        for bad in ('C:/a"b', "C:/a$b", "C:/a`b", "C:/a%b", "C:/a&b", "C:/a|b", "C:/a;b", "C:/a<b", "C:/a>b",
                    "-oProxyCommand=x", "/srv/../etc", "~/../x"):
            with self.assertRaises(AdoptionRefused, msg=bad) as caught:
                machine_source.parse("machine:laptop:" + bad)
            self.assertTrue(str(caught.exception), bad)
        # the ledger and every record name the machine and the path, never its address
        machine_fetch.refresh(p, force=True)
        records = "".join(p.path(n).read_text(encoding="utf-8") for n in
                          ("ledger.jsonl", "official_copy.json", "adopted.json", "machine_read.json", "project.json"))
        self.assertIn("laptop", records)
        self.assertNotIn("dana@", records)
        self.assertNotIn("dana@", json.dumps(machine_copy.describe(p)))

    def test_FR_MCH1_AC_3_branches_commits_and_the_copy_s_own_sources_are_fetched_into_the_mirror_and_polls_share_one_fetch(self):  # noqa: E501
        p = self.adopted()
        F.git(self.repo, "checkout", "-q", "-b", "feature")
        F.commit(self.repo, "src/level.py", "LEVEL = 2\n", "a second level")
        F.git(self.repo, "checkout", "-q", "main")
        F.commit(self.repo, "src/score.py", "SCORE = 3\n", "keep the score")
        with mock.patch("kernel.native_sources.reread") as reread:
            rec = machine_fetch.refresh(p, force=True)
        self.assertTrue(rec["ok"] and rec["moved"] and rec["branch_moved"], rec)
        reread.assert_called_once_with(p, "a new commit")                    # its own sources, read again
        st = machine_fetch.state(p)
        self.assertEqual(st["state"], "read")
        self.assertEqual(set(st["branches"]), {"main", "feature"})
        self.assertEqual(st["commits"][0]["subject"], "keep the score")
        self.assertEqual(st["head"]["oid"], F.git(self.repo, "rev-parse", "HEAD"))
        # fetch-only: the mirror's remote cannot push
        bare = p.path("repo.git")
        self.assertNotEqual(F.git(bare, "config", "--get", "remote.upstream.pushurl"), "")
        # polls share one fetch per FETCH_S; a person's Read now always tries
        calls = []
        real = machine_fetch._try

        def counted(*a, **kw):
            calls.append(1)
            return real(*a, **kw)
        with mock.patch.object(machine_fetch, "_try", counted):
            self.assertTrue(machine_fetch.refresh(p)["skipped"])
            self.clock.advance(seconds=machine_fetch._limits()[0] + 1)
            machine_fetch.refresh(p)
            machine_fetch.refresh(p)
            machine_fetch.refresh(p, force=True)
        self.assertEqual(len(calls), 2)
        # every existing fetch goes through that one read: sync, the own-sources read, the new-commits trigger
        with mock.patch.object(machine_fetch, "refresh", wraps=machine_fetch.refresh) as hook:
            from kernel import adopt_sync, automations_actions, native_history
            adopt_sync.sync(p)
            native_history.fetch(p)
            automations_actions.repo_head(p, None, fetch=True)
        self.assertGreaterEqual(hook.call_count, 3)
        # a changed address applies at the next read
        shutil.move(str(self.root / "laptop"), str(self.root / "laptop2"))
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "dana@laptop2", "os": "windows"},
                     person="Ilkka Example", persona="it")
        self.assertTrue(machine_fetch.refresh(p, force=True)["ok"])
        self.assertIn("laptop2", F.git(bare, "config", "--get", "remote.upstream.url"))

    def test_FR_MCH1_AC_3_own_sources_are_read_again_when_the_tracked_branch_moves_not_when_the_checkout_changes(self):  # noqa: E501
        p = self.adopted()
        F.git(self.repo, "checkout", "-q", "-b", "feature")
        feature = F.commit(self.repo, "src/level.py", "LEVEL = 2\n", "a second level")
        F.git(self.repo, "checkout", "-q", "main")
        machine_fetch.refresh(p, force=True)
        F.git(self.repo, "checkout", "-q", "feature")                       # switched there, no new commit
        with mock.patch("kernel.native_sources.reread") as reread:
            rec = machine_fetch.refresh(p, force=True)
        self.assertFalse(rec["branch_moved"], rec)
        reread.assert_not_called()
        head = machine_fetch.state(p)["head"]
        self.assertEqual((head["branch"], head["oid"]), ("feature", feature))  # the head of the branch shown
        tree = F.git(self.repo, "rev-parse", "main^{tree}")                 # a commit on main, feature checked out
        F.git(self.repo, "update-ref", "refs/heads/main", F.git(self.repo, "commit-tree", tree, "-p", "main", "-m",
                                                                 "on main"))
        with mock.patch("kernel.native_sources.reread") as reread:
            rec = machine_fetch.refresh(p, force=True)
        self.assertTrue(rec["branch_moved"], rec)
        reread.assert_called_once_with(p, "a new commit")

    def test_FR_MCH1_AC_4_work_in_progress_is_read_from_the_machine_and_said_the_same_on_the_card_the_command_line_and_ask_rihma(self):  # noqa: E501
        from kernel.assistant import ask

        p = self.adopted()
        F.uncommitted(self.repo, modified=1, untracked=2)
        machine_fetch.refresh(p, force=True)
        r = wip.read(p)
        self.assertTrue(r["measured"] and r["applies"], r)
        self.assertEqual((r["machine"], r["read_over"], r["branch"]), ("laptop", "ssh", "main"))
        self.assertEqual(r["changed"]["untracked"], 2)
        self.assertGreaterEqual(r["changed"]["modified"], 1)
        self.assertIsNone(r["oldest_change_at"])                              # not measured over ssh
        self.assertIn("not measured over ssh", r["said"])
        kept = p.path("machine_read.json").read_text(encoding="utf-8")
        self.assertNotIn("secret-level", kept)                                 # counts and areas only
        self.assertNotIn("secret-level", json.dumps(r))
        code, out = self.cli("wip", p.pid)
        self.assertEqual((code, out.splitlines()[0]), (0, r["said"]))
        said = ask(self.factory, "What am I in the middle of?", persona="developer", project_id=p.pid, model=None)
        self.assertTrue(said["answer"].startswith(r["said"]), said["answer"])
        # no GET runs ssh: a page load and ?fresh=1 return the kept reading
        with mock.patch("kernel.machine_ssh._attempt", side_effect=AssertionError("ssh ran")), \
                mock.patch("kernel.machine_ssh.fetch", side_effect=AssertionError("fetch ran")):
            self.assertEqual(wip.read(p, fresh=True)["said"], r["said"])
            self.assertEqual(machine_copy.describe(p)["read"]["state"], "read")

    def test_FR_MCH1_AC_5_a_machine_that_does_not_answer_is_not_measured_with_why_when_and_last_seen_never_failed_or_zero(self):  # noqa: E501
        p = self.adopted()
        F.machine_repo(self.root, "laptop", "C:/work/tools")
        self.tools = self.adopted("Tools", "machine:laptop:C:/work/tools")
        F.uncommitted(self.repo)
        machine_fetch.refresh(p, force=True)
        machine_fetch.refresh(self.tools, force=True)
        read_at = machine_fetch.state(p)["at"]
        self.clock.advance(seconds=3600)
        self.sleep(p)
        rec = machine_fetch.refresh(p, force=True)
        self.assertFalse(rec["ok"])
        self.assertEqual(rec["verdict"], "timeout")
        st = machine_fetch.state(p)
        self.assertEqual(st["state"], "unreachable")
        self.assertFalse(st["measured"])
        self.assertTrue(st["said"].startswith("Not measured: laptop did not answer"), st["said"])
        self.assertIn("last seen", st["said"])
        self.assertEqual(st["at"], read_at)                                    # the last reading, as of its time
        self.assertTrue(st["fix"])
        self.assertEqual(st["draft"]["machine"], "laptop")                    # a drafted ask, sent only on Confirm
        self.assertEqual(p.ledger().of_kind("ask_put"), [])
        r = wip.read(p)
        self.assertFalse(r["measured"])
        self.assertIn("did not answer", r["why"])
        self.assertEqual(r["last"]["as_of"], read_at)
        self.assertNotIn("changed", r)                                         # never zero
        # several projects on one sleeping machine cost one timeout per poll, also from another Factory (process)
        tries = []
        real = __import__("kernel.machine_ssh", fromlist=["x"])._attempt

        def counted(machine, cmd, *a, **kw):
            got = real(machine, cmd, *a, **kw)
            tries.append(got["verdict"])
            return got
        from kernel.store import Factory
        again = Factory(self.factory.home, clock=self.clock).project(self.tools.pid)
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        with mock.patch("kernel.machine_ssh._attempt", counted):
            machine_fetch.refresh(p)
            machine_fetch.refresh(again)
        self.assertEqual(tries, ["timeout", "not_tried"])                 # one timeout; the other waits on it
        st = machine_fetch.state(again)
        self.assertEqual((st["state"], st["verdict"]), ("unreachable", "timeout"))   # that try's verdict, kept
        self.assertTrue(st["fix"] and st["draft"], st)                     # with its fix and the drafted ask
        self.assertTrue(again.read(machine_fetch.FILE)["skipped"])
        tools_gone = len(self.kinds(self.tools, machine_fetch.UNREACHABLE))
        for _ in range(2):                          # polled in another order: nothing changed, nothing recorded
            self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
            with mock.patch("kernel.machine_ssh._attempt", counted):
                machine_fetch.refresh(again)
                machine_fetch.refresh(p)
        self.assertEqual(len(self.kinds(self.tools, machine_fetch.UNREACHABLE)), tools_gone)
        self.assertNotIn("not_tried", json.dumps(self.kinds(self.tools, machine_fetch.UNREACHABLE)))
        # the ledger records only a change, and never what ssh said
        gone = self.kinds(p, machine_fetch.UNREACHABLE)
        self.assertEqual(len(gone), 1)
        self.assertEqual(set(gone[0]), {"machine", "verdict"})
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        machine_fetch.refresh(p, force=True)
        self.assertEqual(len(self.kinds(p, machine_fetch.UNREACHABLE)), 1)
        self.assertNotIn("sleepy", p.path("ledger.jsonl").read_text(encoding="utf-8"))
        self.assertNotIn("Connection timed out", p.path("ledger.jsonl").read_text(encoding="utf-8"))

    def test_FR_MCH1_AC_6_the_official_copy_check_passes_when_read_lately_is_not_measured_offline_and_fails_only_on_what_it_measured(self):  # noqa: E501
        from kernel.checks import Ctx, catalogue

        check = catalogue()["official_copy"]
        p = self.adopted()

        def run():
            return check.run(Ctx(p, {}))
        self.assertEqual(run()["verdict"], "passed")
        self.clock.advance(seconds=machine_fetch._limits()[0] + 1)
        self.sleep(p)
        got = run()
        self.assertEqual(got["verdict"], "not measured", got)
        self.assertIn("did not answer", got["reason"] if "reason" in got else json.dumps(got))
        # the machine answers and the folder is gone: failed, with the fix
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "dana@laptop", "os": "windows"},
                     person="Ilkka Example", persona="it")
        shutil.move(str(self.repo), str(self.tmp / "gone"))     # the folder is gone there
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        got = run()
        self.assertEqual(got["verdict"], "failed", got)
        self.assertTrue(any(str(x).startswith("fix:") for x in got.get("lines") or got.get("evidence") or []), got)
        # the folder holds another repository now: failed, with the fix; the mirror keeps the last good branches
        bare = p.path("repo.git")
        good = F.git(bare, "rev-parse", "refs/remotes/upstream/main")
        other = F.there(self.root, "laptop", "C:/work/game")
        other.mkdir(parents=True)
        F.git(other, "init", "-q", "-b", "main")
        F.commit(other, "OTHER.md", "# Another project altogether\n", "unrelated")
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        got = run()
        self.assertEqual((got["verdict"], got.get("machine_verdict")), ("failed", "unrelated"), got)
        self.assertIn("another repository", json.dumps(got))
        self.assertTrue(any("put the project's own repository back" in str(x).lower()
                            for x in got.get("lines") or got.get("evidence") or []), got)
        self.assertEqual(machine_fetch.state(p)["state"], "broken")
        self.assertEqual(F.git(bare, "rev-parse", "refs/remotes/upstream/main"), good)
        self.assertNotIn("OTHER.md", F.git(bare, "ls-tree", "-r", "--name-only", "refs/remotes/upstream/main"))
        self.assertEqual(self.kinds(p, machine_fetch.UNREACHABLE)[-1]["verdict"], "unrelated")
        # it does not apply to a project built here, nor to one adopted from a remote address: not measured
        built = self.factory.new_project("Built here")
        from_url = self.factory.new_project("From an address", source_kind="adopted")
        from_url.write("adopted.json", {"source": "https://example.invalid/shop.git", "source_kind": "url",
                                        "default_branch": "main"})
        for project in (built, from_url):
            got = check.run(Ctx(project, {}))
            self.assertEqual(got["verdict"], "not measured", (project.meta["title"], got))
            self.assertIn("brought in from a folder or a machine", json.dumps(got))

    def test_FR_MCH1_AC_7_ask_rihma_the_command_line_and_mcp_say_where_it_lives_and_propose_by_rule(self):
        from kernel.assistant import ask

        p = self.adopted()
        said = ask(self.factory, "where does Game live?", persona="developer", project_id=p.pid, model=None)
        self.assertEqual(said["by"], "rule")
        self.assertIn("laptop", said["answer"])
        self.assertIn(said["navigate"]["control"], ("copy_card", "copy_read"))
        self.assertTrue(said["propose"], said)                                 # not read yet: Read now, proposed
        self.assertIn("read_machine_copy", json.dumps(said["propose"]))
        said = ask(self.factory, "read it from the laptop", persona="developer", project_id=p.pid, model=None)
        self.assertIn("read_machine_copy", json.dumps(said["propose"]))
        self.assertEqual(p.ledger().of_kind(machine_fetch.READ), [])           # a proposal, nothing ran
        code, out = self.cli("official-copy", "read", p.pid, "--person", "Dana Example", "--persona", "developer")
        self.assertEqual(code, 0, out)
        for step in machine_fetch.STEPS.values():
            self.assertIn(f"official-copy: {step}", out)
        code, out = self.cli("official-copy", "show", p.pid, "--json")
        shown = json.loads(out)
        self.assertEqual((shown["official"]["machine"], shown["read"]["state"]), ("laptop", "read"))
        said = ask(self.factory, "is the work on the laptop in rihmasto?", persona="developer", project_id=p.pid,
                   model=None)
        self.assertIn(shown["read"]["said"], said["answer"])
        code, out = self.cli("official-copy", "probe", "--machine", "laptop", "--path", "C:/work/game")
        self.assertEqual(code, 0)
        self.assertIn("is a git working copy on main", out)
        from mcp import machine_tools
        view = machine_tools._copy_view(p)
        self.assertEqual(view["read"]["said"], shown["read"]["said"])
        self.assertNotIn("draft", view["read"])
        listed = machine_tools.machines_view(self.factory)["machines"]
        self.assertEqual(listed[0]["official_copies"][0]["project"], p.pid)
        self.assertNotIn("dana@", json.dumps(listed))
        # offline: the next step is test the connection and a drafted ask
        self.sleep(p)
        self.clock.advance(seconds=machine_fetch._limits()[1] + 1)
        machine_fetch.refresh(p, force=True)
        said = ask(self.factory, "which machine is it on?", persona="developer", project_id=p.pid, model=None)
        self.assertIn("did not answer", said["answer"])
        self.assertIn("ask_put", json.dumps(said["propose"]))

    def test_FR_MCH1_AC_8_settings_machines_names_the_projects_each_machine_holds_and_a_holder_cannot_be_removed(self):
        from kernel import machine_parts

        p = self.adopted()
        machine_fetch.refresh(p, force=True)
        held = machine_copy.held_by(self.factory)
        self.assertEqual([h["project"] for h in held["laptop"]], [p.pid])
        rows = machine_parts.rows(self.factory, machines.listed(self.factory))
        parts = {x["key"]: x for x in rows[0]["parts"]}
        self.assertIn("Game", json.dumps(parts))
        self.assertIn("Last seen", json.dumps(parts))
        with self.assertRaises(ValueError) as caught:
            machines.remove(self.factory, "laptop", person="Ilkka Example", persona="it")
        self.assertIn("Game", str(caught.exception))
        self.assertIsNotNone(machines.get(self.factory, "laptop"))


class CockpitRoutesTest(CockpitTestCase):
    """The cockpit's routes (cockpit/machine_copy_routes.py): a GET never runs ssh, Read now is a signed job."""

    def setUp(self):
        super().setUp()
        self.root = self.tmp / "machines"
        F.fake_ssh(self, self.root)
        self.repo = F.machine_repo(self.root, "laptop", "C:/work/game")
        F.register(self.factory, "laptop", "dana@laptop", os_="windows")
        project_origin.clear_cache()
        wip._cache.clear()
        self.p = F.adopt_from(self.factory, "Game", GAME)
        machine_fetch.refresh(self.p, force=True)

    def test_FR_MCH1_AC_4_the_cockpit_reads_the_kept_reading_and_read_now_is_a_signed_job(self):
        pid = self.p.pid
        with mock.patch("kernel.machine_ssh._attempt", side_effect=AssertionError("ssh ran")), \
                mock.patch("kernel.machine_ssh.fetch", side_effect=AssertionError("fetch ran")):
            for path in (f"/api/projects/{pid}/copy", f"/api/projects/{pid}/wip", f"/api/projects/{pid}/wip?fresh=1"):
                status, body, _ = self.call("GET", path)
                self.assertEqual(status, 200, (path, body))
            self.assertEqual(body["machine"], "laptop")
        status, card, _ = self.call("GET", f"/api/projects/{pid}/copy")
        self.assertEqual((card["official"]["machine"], card["read"]["state"], card["scope"]),
                         ("laptop", "read", "project"))
        self.assertNotIn("dana@", json.dumps(card))
        who = {"person": "Dana Example", "persona": "stakeholder"}
        status, out, _ = self.call("POST", f"/api/projects/{pid}/copy/read", who)
        self.assertEqual(status, 201, out)
        self.assertEqual(out["steps"][0], "testing the connection")
        self.assertIn("--asked-on-record", self.runner.started[-1][1])
        asked = self.p.ledger().of_kind(machine_fetch.ASKED)[-1]["event"]["payload"]
        self.assertEqual(asked["person"], "Dana Example")
        status, out, _ = self.call("POST", f"/api/projects/{pid}/copy/read", who)
        self.assertEqual(status, 409, out)                                    # a job runs for it
        body = {"machine": "laptop", "path": "C:/work/game", **who}
        status, out, _ = self.call("POST", f"/api/projects/{pid}/copy", body)
        self.assertEqual(status, 403, out)                                    # a developer or IT moves it
        dev = {"person": "Dana Example", "persona": "developer"}
        status, out, _ = self.call("POST", "/api/machines/laptop/probe", {"path": "C:/work/game", **dev})
        self.assertEqual((status, out["verdict"], out["branch"]), (200, "ok", "main"))
        status, out, _ = self.call("POST", "/api/machines/laptop/probe", {"path": "C:/work/a;b", **dev})
        self.assertEqual((status, out["verdict"]), (200, "refused"))

    def test_FR_MCH2_AC_6_checking_or_adopting_a_folder_on_a_machine_is_a_developer_s_or_it_s_and_on_record(self):
        from cockpit import solo_routes
        from kernel.learn import factory_project

        probed = factory_project(self.factory).ledger().of_kind
        started = len(self.runner.started)
        with mock.patch("kernel.machine_source.probe", side_effect=AssertionError("probed")):
            for persona in ("business_owner", "product_owner", "stakeholder", "end_user", "compliance"):
                who = {"person": "Dana Example", "persona": persona}
                status, out, _ = self.call("POST", "/api/machines/laptop/probe", {"path": "C:/work/game", **who})
                self.assertEqual(status, 403, (persona, out))
                self.assertIn("developer or IT", json.dumps(out))
                status, out, _ = self.call("POST", "/api/adopt", {"title": "Again", "source": GAME, "again": True,
                                                                  "intent": "maintain", **who})
                self.assertEqual(status, 400, (persona, out))
                self.assertIn("developer or IT", json.dumps(out))
        self.assertEqual(len(self.runner.started), started)                    # no adoption job ran
        self.assertEqual(probed("machine_copy_probed"), [])
        needs = solo_routes.NEEDS["post_adopt"]
        self.assertEqual(needs(self.factory, {}, {"source": GAME}), ("developer", "it"))   # solo signs as one of them
        self.assertIn("business_owner", needs(self.factory, {}, {"source": "C:/work/folder"}))
        self.assertEqual(solo_routes.NEEDS["post_machine_probe"](self.factory, {}, {}), ("developer", "it"))
        dev = {"person": "Dana Example", "persona": "it"}
        status, out, _ = self.call("POST", "/api/machines/laptop/probe", {"path": "C:/work/game", **dev})
        self.assertEqual((status, out["verdict"]), (200, "ok"))
        rec = probed("machine_copy_probed")[-1]["event"]["payload"]
        self.assertEqual((rec["machine"], rec["person"], rec["persona"]), ("laptop", "Dana Example", "it"))
        self.assertEqual(rec["path_sha"], machine_copy.path_sha("C:/work/game"))
        self.assertNotIn("work/game", json.dumps(rec))                         # a path can name an account

    def test_FR_MCH2_AC_4_a_person_s_sync_reads_the_machine_at_once_where_a_poll_shares_the_last_read(self):
        from kernel import adopt

        bare = self.p.path("repo.git")
        new = F.commit(self.repo, "src/now.py", "NOW = 1\n", "made a minute ago")
        self.clock.advance(seconds=60)                                       # within the polls' shared window
        adopt.sync(self.p)                                                   # a poll: the last read is shared
        self.assertNotEqual(F.git(bare, "rev-parse", "refs/remotes/upstream/main"), new)
        status, out, _ = self.call("POST", f"/api/projects/{self.p.pid}/data/sync",
                                   {"person": "Dana Example", "persona": "developer"})
        self.assertEqual(status, 200, out)
        self.assertEqual(F.git(bare, "rev-parse", "refs/remotes/upstream/main"), new)   # read there, now
        self.assertEqual(out["verdict"], "passed", out)


if __name__ == "__main__":
    unittest.main()
