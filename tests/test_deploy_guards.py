"""The guards a followed deployment's reading keeps (FR-DPL1 AC-9..12, FR-DPL2 AC-9, FR-DPL3 AC-9).

- A container's revision label is anyone's text: only a commit hash is kept, so a label such as ``--output=x`` never
  reaches git, the record of deploys seen or the ledger, and every git revision comes after ``--end-of-options``.
- An address is public only by what its name resolves to: a short or hex IPv4 form is refused when saved, and a name
  that resolves to loopback is never reached unless the deployment is marked private.
- A person's Check now tries a machine that did not answer a moment ago; a scheduled read does not.
- On a Windows machine whose ssh shell is Windows PowerShell 5.1, the docker logs are still read.
- Not measured is never "not live yet" on the governance trace.
- Suggestions say why GitHub was not asked; an edit with the address cleared removes it.

Fakes only: ssh and gh are faked, the site runs on 127.0.0.1, names are resolved by a patched resolver.
"""

import json
import socket
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_deploy_chat as served  # noqa: E402  (its Served cockpit; its tests are not collected here)
from deploy_fakes import (  # noqa: E402
    LOGS,
    PERSON,
    REPO,
    SHA,
    FakeGh,
    FakeSsh,
    Site,
    github,
    inspect_out,
    j,
    ssh_machine,
    with_history,
)
from factory_fakes import FactoryTestCase  # noqa: E402

from cockpit import deploy_routes  # noqa: E402
from kernel import (  # noqa: E402
    deploy_discover,
    deploy_drift,
    deploy_events,
    deploy_follow,
    deploy_readers,
    deploy_ssh,
    deploy_view,
    govern_trace,
    machine_seen,
)
from kernel import progress as kprogress  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.deploy_readers import DeploymentRefused  # noqa: E402
from mcp.server import RihmaMCP  # noqa: E402

BAD = "--output=pwned.txt"
DOCKER = {"kind": "ssh", "machine": "build-server", "template": "docker", "container": "web"}
GIT_HEAD = {"kind": "ssh", "machine": "build-server", "template": "git_head", "path": "/srv/app"}
GIT_LOG = f"commit {SHA}\nAuthor: Dana <dana@example.org>\nDate:   2026-11-22T09:00:00+00:00\n\n    change\n".encode()


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        deploy_discover.forget()
        self.addCleanup(deploy_discover.forget)
        self.p = self.factory.new_project("Webshop", mode="mixed", maturity="production")
        github(self)
        program = mock.patch("kernel.machine_ssh.ssh_program", return_value=["ssh"])
        program.start()
        self.addCleanup(program.stop)

    def follow(self, project=None, **fields):
        row = {"name": "web-prod", "environment": "production"} | fields
        return deploy_follow.follow(project or self.p, row, person=PERSON, persona="developer")

    def run_check(self, project=None, name="web-prod"):
        self.clock.advance(minutes=5)
        return cstore.run(project or self.p, f"deployment:{name}", person=PERSON, persona="developer")

    def spy_git(self):
        calls, real = [], deploy_drift._git

        def spy(where, *args):
            calls.append(list(args))
            return real(where, *args)

        patcher = mock.patch.object(deploy_drift, "_git", spy)
        patcher.start()
        self.addCleanup(patcher.stop)
        return calls


class RevisionLabelTest(Case):
    def test_FR_DPL1_AC_9_a_label_that_is_no_commit_never_reaches_git_the_seen_rows_or_the_ledger(self):
        self.assertIsNone(deploy_ssh.parse_inspect(inspect_out(revision=BAD))["commit"])
        self.assertIsNone(deploy_readers.reading("ssh", commit=BAD)["commit"])     # every reader's one shape
        shas = with_history(self, self.p, 3)
        ssh_machine(self.factory)
        FakeSsh([(("docker inspect",), 0, inspect_out(revision=BAD), b""), (("docker logs",), 0, LOGS, b"")]).use(self)
        calls = self.spy_git()
        self.follow(readers=[DOCKER])
        row = self.run_check()
        self.assertIsNone(row["commit"])
        self.assertEqual(row["deployed"]["version"], "1.4.2")                     # the image tag still reads
        # a seen row is kept only with a hash as its commit, whatever reaches it
        kept = deploy_events.observe(self.p, {"name": "other", "environment": "staging"},
                                     {"deployed": {"commit": BAD}, "verdict": "passed"}, None)
        self.assertIsNone(kept["seen"])
        # a stored row that is not a hash (written by an older build) is never handed to git by the promotion gap
        deploy_events._append(self.p, {"at": "2026-11-22T09:00:00Z", "deployment": "web-stage", "commit": BAD})
        gap = deploy_drift.gap(self.p, "web-stage", "web-prod")
        self.assertEqual(gap["state"], "not_measured")
        deploy_events._append(self.p, {"at": "2026-11-22T09:00:00Z", "deployment": "web-next", "commit": shas[2]})
        deploy_events._append(self.p, {"at": "2026-11-22T09:00:00Z", "deployment": "web-old", "commit": shas[0]})
        measured = deploy_drift.gap(self.p, "web-next", "web-old")
        self.assertEqual((measured["state"], len(measured["commits"])), ("measured", 2))
        for args in calls:
            self.assertFalse(any(BAD in a for a in args), args)
            revs = [a for a in args if ".." in a]
            for rev in revs:                                          # a revision always after --end-of-options
                self.assertLess(args.index("--end-of-options"), args.index(rev), args)
        self.assertTrue(any(a[:1] == ["log"] for a in calls))
        for entry in self.p.ledger().of_kind("check_ran", "deployment_seen"):
            self.assertNotIn(BAD, json.dumps(entry))
        seen = deploy_events.seen(self.p, "web-prod") + deploy_events.seen(self.p, "other")
        self.assertEqual([(r["commit"], r["version"]) for r in seen], [(None, "1.4.2")])   # the version, no label
        self.assertEqual([p for p in Path(self.tmp).rglob("pwned*")], [])


class ResolvedAddressTest(Case):
    def test_FR_DPL1_AC_10_a_name_that_resolves_to_loopback_is_not_reached_unless_private(self):
        for host in ("127.1", "0177.0.0.1", "0x7f.0.0.1", "10.1", "2130706433"):
            with self.subTest(host), self.assertRaises(DeploymentRefused):
                deploy_readers.checked_url(f"http://{host}/", False)
        site = Site(self)
        port = site.server.server_address[1]
        url = f"http://shop.example.org:{port}/"
        self.assertEqual(deploy_readers.checked_url(url, False), url)       # its text alone cannot tell
        real = socket.getaddrinfo

        def resolve(host, *args, **kwargs):
            return real("127.0.0.1" if host == "shop.example.org" else host, *args, **kwargs)

        with mock.patch("socket.getaddrinfo", resolve):
            up = deploy_readers.up({"url": url})
            self.assertEqual((up["state"], up["reach"]), ("not_measured", "private"))
            self.assertIn("mark the deployment private", up["why"])
            got = deploy_readers.read(self.p, {"kind": "version_url", "url": url + "version.json"},
                                      {"name": "web-prod", "environment": "production"})
            self.assertEqual((got["state"], got["reach"], got["commit"]), ("not_read", "private", None))
            self.assertEqual(site.hits, 0)                                  # never reached
            self.assertEqual(deploy_readers.up({"url": url, "private": True})["state"], "up")
            self.assertEqual(site.hits, 1)
        # a name with only global addresses is connected at the address that was checked, never resolved again
        connect = deploy_readers._guarded({"private": False})
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with mock.patch("socket.getaddrinfo", return_value=public), \
                mock.patch("socket.create_connection") as opened:
            connect(("www.example.org", 443), 5)
        opened.assert_called_once_with(("93.184.216.34", 443), 5, None)
        mixed = public + [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))]
        guard = {"private": False}
        with mock.patch("socket.getaddrinfo", return_value=mixed), \
                mock.patch("socket.create_connection") as opened, self.assertRaises(deploy_readers.AddressRefused):
            deploy_readers._guarded(guard)(("www.example.org", 443), 5)
        opened.assert_not_called()
        self.assertTrue(guard["refused"])

    def test_FR_DPL1_AC_10_the_certificate_read_goes_through_the_same_guard_as_the_get(self):
        rebound = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("169.254.169.254", 443))]
        with mock.patch("socket.getaddrinfo", return_value=rebound), \
                mock.patch("socket.create_connection") as opened:
            self.assertIsNone(deploy_readers._tls_days("https://www.example.org/", False))   # not measured
        opened.assert_not_called()                     # the name now answers link-local: never connected to
        public = [(socket.AF_INET, socket.SOCK_STREAM, 6, "", ("93.184.216.34", 443))]
        with mock.patch("socket.getaddrinfo", return_value=public), \
                mock.patch("socket.create_connection", side_effect=ConnectionRefusedError("no")) as opened:
            self.assertIsNone(deploy_readers._tls_days("https://www.example.org/", False))
        opened.assert_called_once_with(("93.184.216.34", 443), deploy_readers.HTTP_S, None)


class PersonAskedTest(Case):
    def test_FR_DPL1_AC_11_a_persons_check_now_tries_a_machine_that_did_not_answer_a_moment_ago(self):
        ssh_machine(self.factory)
        fake = FakeSsh([(("git",), 0, GIT_LOG, b"")]).use(self)
        self.follow(readers=[GIT_HEAD])

        def down():
            machine_seen.mark(self.factory, "build-server", False, "timeout")
            self.assertTrue(machine_seen.down(self.factory, "build-server"))

        down()
        scheduled = cstore.run(self.p, "deployment:web-prod", person=PERSON, persona="developer", via="schedule")
        self.assertEqual(fake.calls, [])                                     # skipped: not tried, not failed
        self.assertNotEqual(scheduled["verdict"], "failed")
        web = served.Served(self, self.factory)
        status, ran = web.call("POST", f"/api/projects/{self.p.pid}/deployments/web-prod/check",
                               {"person": PERSON, "persona": "developer"})
        self.assertEqual((status, len(fake.calls)), (200, 1), ran)
        self.assertEqual(ran["commit"], SHA[:12])
        down()
        rep = kprogress.Reporter(deploy_routes.KIND, "Reading", stamp=self.factory.clock.stamp)
        rep.plan([kprogress.group("followed", "Followed deployments", [kprogress.step("web-prod", "web-prod")])])
        deploy_routes.check_all(self.p, ["web-prod"], rep, PERSON, "developer")   # Check all's job
        self.assertEqual(len(fake.calls), 2)
        down()
        code, _, err = served.Case.cli(self, "deployments", "check", self.p.pid, "web-prod", "--person", PERSON,
                                       "--persona", "developer")
        self.assertEqual((code, len(fake.calls)), (0, 3), err)
        down()
        mcp = RihmaMCP(self.factory, person=PERSON, persona="developer", lanes_root=self.tmp / "no-lanes")
        got = mcp.handle({"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                          "params": {"name": "rihma_running_check", "arguments": {"pid": self.p.pid,
                                                                                  "name": "web-prod"}}})
        self.assertFalse(got["result"]["isError"], got)
        self.assertEqual(len(fake.calls), 4)
        self.assertFalse(deploy_ssh.ASKED.get())                             # only for the asked read


class PowerShell51(FakeSsh):
    """sshd on Windows with Windows PowerShell 5.1 as its shell: a native command's stderr redirected by PowerShell
    (``2>&1``) becomes an error record and exit 1; inside ``cmd /c "..."`` cmd joins the streams itself."""

    def __call__(self, argv, stdin, timeout):
        self.calls.append(list(argv))
        remote = argv[-1]
        if remote.startswith("docker inspect"):
            return 0, inspect_out(), b""
        if remote.startswith('cmd /c "docker logs ') and remote.endswith(' 2>&1"'):
            return 0, LOGS, b""
        if "docker logs" in remote and "2>&1" in remote:
            return 1, b"GET / 200\n", (b"docker : ERROR upstream timed out\n"
                                         b"    + FullyQualifiedErrorId : NativeCommandError")
        return 127, b"", b"not recognized"


class WindowsLogsTest(Case):
    def test_FR_DPL1_AC_12_docker_logs_on_windows_powershell_5_1_are_read_inside_cmd(self):
        ssh_machine(self.factory, os_name="windows")
        fake = PowerShell51().use(self)
        got = deploy_readers.read(self.p, deploy_readers.validate(DOCKER, project=self.p, persona="developer"),
                                  {"name": "web-prod", "environment": "production"})
        self.assertEqual(got["state"], "read")
        self.assertEqual(fake.calls[1][-1], 'cmd /c "docker logs --since 24h --tail 400 "web" 2>&1"')
        self.assertEqual((got["logs"]["errors"], len(got["logs"]["lines"])), (4, 3))
        self.assertEqual(deploy_ssh.command("docker", {"container": "web"}, "linux")[1],
                         'docker logs --since 24h --tail 400 "web" 2>&1')        # sh joins them itself


class RunningHopTest(Case):
    def test_FR_DPL2_AC_9_a_fix_whose_containment_cannot_be_told_is_not_measured_never_not_live_yet(self):
        site = Site(self)
        self.follow(url=site.url("/"), private=True,
                    readers=[{"kind": "version_url", "url": site.url("/version.json")}])
        self.run_check()
        self.assertIsNone(deploy_drift.folder(self.p))                     # no copy of the code here
        state, words, record = deploy_view.running_hop(self.p, "b" * 40)
        self.assertEqual(state, "not_measured")
        self.assertIn("no copy of the code here to tell", words)
        self.assertNotIn("not live yet", words)
        hop = govern_trace._running_hop(self.p, "b" * 40)
        self.assertEqual(hop["state"], "not_measured")
        other = self.factory.new_project("Orders", mode="mixed", maturity="production")
        versioned = Site(self)
        versioned.version = json.dumps({"version": "2.0.1"}).encode()
        self.follow(other, url=versioned.url("/"), private=True,
                    readers=[{"kind": "version_url", "url": versioned.url("/version.json")}])
        self.run_check(other)
        with_history(self, other, 2)
        state, words, _ = deploy_view.running_hop(other, "c" * 40)
        self.assertEqual(state, "not_measured")
        self.assertIn("no commit read there yet", words)
        # with a copy here and a deployed commit that lacks the fix: fixed, not live yet
        shas = with_history(self, self.p, 3)
        site.version = json.dumps({"commit": shas[0]}).encode()
        self.run_check()
        state, words, record = deploy_view.running_hop(self.p, shas[2])
        self.assertEqual(state, "look")
        self.assertIn("Fixed, not live yet", words)
        self.assertEqual(deploy_drift.placed(self.p, shas[2])["not_in"][0]["deployment"], "web-prod")


ROOT = Path(__file__).resolve().parent.parent
FLOWS = [{"file": ".github/workflows/deploy.yml", "environments": ["production"], "deploy_jobs": ["deploy"]}]
SIGNED_OUT = [(("auth", "status"), 1, b"", b"You are not logged into any GitHub hosts."),
              (("api",), 1, b"", b"gh: To get started with GitHub CLI, please run:  gh auth login")]


class SuggestAndEditTest(Case):
    def test_FR_DPL3_AC_9_suggestions_say_why_github_was_not_asked_and_a_cleared_address_is_removed(self):
        with mock.patch.object(deploy_discover, "_workflows", return_value=FLOWS):
            FakeGh(missing=True).use(self)
            missing = deploy_discover.suggest(self.p, refresh=True)
            self.assertFalse(missing["github"])
            self.assertIn("(gh) installed", missing["note"])
            self.assertEqual(missing["suggestions"][0]["fields"]["environment"], "production")   # its own files
            FakeGh(SIGNED_OUT).use(self)
            out = deploy_discover.suggest(self.p, refresh=True)
            self.assertEqual(out["github"], False)
            self.assertIn("gh auth login", out["note"])
            self.assertEqual(deploy_discover.suggest(self.p)["note"], out["note"])     # kept with the answer
            pages = j({"html_url": "https://owner.github.io/website/", "build_type": "workflow"})
            FakeGh([(("api", "/pages"), 0, pages, b""),
                    (("api", "/environments"), 0, j({"environments": [{"name": "staging"}]}), b"")]).use(self)
            asked = deploy_discover.suggest(self.p, refresh=True)
            self.assertEqual((asked["github"], asked["note"]), (True, None))
            self.assertEqual({s["source"] for s in asked["suggestions"]}, {"workflow", "pages", "environment"})
        # an edit that clears the address removes it; one that leaves it out keeps it
        self.follow(url="https://www.example.org/", readers=[{"kind": "gh_pages"}])
        self.follow(readers=[{"kind": "gh_pages"}])
        self.assertEqual(deploy_follow.get(self.p, "web-prod")["url"], "https://www.example.org/")
        self.follow(url="")
        kept = deploy_follow.get(self.p, "web-prod")
        self.assertEqual((kept["url"], kept["readers"][0]["kind"], kept["readers"][0]["repo"]),
                         (None, "gh_pages", REPO))
        with self.assertRaises(DeploymentRefused):                         # neither an address nor a reader left
            self.follow(readers=[])
        # the cockpit's faces of the same: the panel reads /suggest with Look again and says the note; the form starts
        # with no reader row, sends a cleared address empty and leaves out a row with no reader chosen; Destinations'
        # Check now says a refusal for the followed part in words after the roads' own words
        panel = (ROOT / "cockpit/static/deployments.js").read_text(encoding="utf-8")
        for words in ('base(pid) + "/suggest" + (refresh ? "?refresh=1" : "")', '"dpl-suggest-refresh"',
                      '"dpl-suggest-note"', "export async function checkFollowed", "e instanceof AuthError",
                      '"/progress").then'):
            self.assertIn(words, panel)
        form = (ROOT / "cockpit/static/deployments_form.js").read_text(encoding="utf-8")
        self.assertIn('url: v("dpl-url"),', form)
        self.assertIn(".filter((r) => r)", form)
        self.assertNotIn(": [{}]).forEach", form)
        dest = (ROOT / "cockpit/static/destinations.js").read_text(encoding="utf-8")
        self.assertIn("await checkFollowed(pid, view)", dest)
        self.assertLess(dest.index('"/destinations/check"'), dest.index("await checkFollowed(pid, view)"))
        self.assertNotIn('await api("POST", base(pid) + "/deployments/check"', dest)


if __name__ == "__main__":
    unittest.main()
