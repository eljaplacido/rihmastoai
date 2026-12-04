"""FR-RCH2: a typed connection is tested before it is saved, read-only and safely (kernel/conn_test.py,
kernel/conn_policy.py, kernel/conn_test_git.py). No real ssh, git, https, TCP or name lookup runs: tests/conn_fakes.py
stands in for every way out of this computer, and no test writes anything under the home.
"""

import json
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import conn_fakes as cf  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import adopt, conn_places, conn_policy, conn_test, conn_test_git, machine_ssh, machines, reach  # noqa: E402
from kernel import source_guard  # noqa: E402
from kernel.conn_policy import ConnRefused  # noqa: E402
from kernel.learn import factory_project  # noqa: E402


class ConnCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        conn_test.forget()
        self.addCleanup(conn_test.forget)
        key = mock.patch.object(reach, "public_key", return_value=("/k.pub", cf.KEY))
        key.start()
        self.addCleanup(key.stop)

    def run_test(self, value, *, persona="developer", **kw):
        p, calls = cf.probes(**{k: kw.pop(k) for k in list(kw) if k in (
            "ssh", "git", "http", "location", "route", "ssh_config", "tcp", "clock", "git_raises")})
        return conn_test.test(self.factory, value, persona=persona, probes=p, **kw), calls


class DetectTest(ConnCase):
    def test_FR_RCH2_AC_1_every_kind_is_recognised_and_injection_or_a_credential_is_refused_unechoed(self):
        machines.add(self.factory, {"name": "laptop", "reach": "ssh", "address": "me@laptop", "os": "linux"},
                     **cf.DANA)
        kinds = {r"C:\code\webshop": "folder", "/srv/webshop": "folder", "https://shop.example.com": "https",
                 "http://shop.example.com/health": "https", "https://gitlab.example.com/org/app.git": "git",
                 "git@github.com:org/app.git": "git", "build-box:work/agents": "git", "me@build-box": "ssh",
                 "db.internal:5432": "tcp", "github": "github", "laptop": "machine", "upstream": "origin"}
        for value, kind in kinds.items():
            self.assertEqual(conn_policy.checked("auto", value, None, self.factory)[0], kind, value)
        self.assertEqual(conn_policy.detect("db.internal:5432", None, self.factory), "tcp")   # before the scp form
        refused = ["-oProxyCommand=calc", "me@build box", "me@build-box\nexit", "a\x00b", "ext::sh%20-c%20id",
                   "fd::17", "https://user:secret-pw@gitlab.example.com/org/app.git",
                   "https://gitlab.example.com/org/app.git?private_token=abc123",
                   "https://gitlab.example.com/org/app.git#frag", "", "x" * 2001]
        for value in refused:
            with self.assertRaises(ConnRefused, msg=value) as got:
                conn_policy.checked("auto", value, None, self.factory)
            if len(value) > 3:
                self.assertNotIn(value, str(got.exception))
            self.assertNotIn("secret-pw", str(got.exception))
            self.assertNotIn("abc123", str(got.exception))
        with self.assertRaises(ConnRefused):
            conn_policy.checked("git", "file:///srv/webshop", None, self.factory)
        p, calls = cf.probes()
        for value in refused[:3]:
            with self.assertRaises(ConnRefused):
                conn_test.test(self.factory, value, persona="developer", probes=p)
        self.assertEqual(calls.total(), 0)                       # refused before any process or connection
        for value in (r"C:\Users\Jane Doe\code", "/home/jane doe/My Projects"):   # a folder name may hold a space
            self.assertEqual(conn_policy.checked("auto", value, None, self.factory), ("folder", value))
        for kind, value in (("folder", "C:\\code\\a\tb"), ("ssh", "me@build box"), ("https", "https://a b.example")):
            with self.assertRaises(ConnRefused, msg=value):
                conn_policy.checked(kind, value, None, self.factory)

    def test_FR_RCH2_AC_1_a_network_share_is_refused_before_anything_resolves_it(self):
        shares = ("\\\\files.example\\share", "//files.example/share", "\\\\?\\UNC\\files.example\\share",
                  "/\\files.example\\share", "\\\\.\\pipe\\x", "\\??\\UNC\\files.example\\share")
        p, calls = cf.probes()
        with mock.patch.object(Path, "resolve") as resolved, \
                mock.patch.object(source_guard, "check_folder") as guard, \
                mock.patch.object(source_guard, "_allowable") as allow:
            for value in shares:
                for kind in ("auto", "folder"):
                    with self.assertRaises(ConnRefused, msg=value) as got:
                        conn_policy.checked(kind, value, None, self.factory)
                    self.assertIn("network share", str(got.exception))
                    self.assertNotIn("files.example", str(got.exception))
                for place in ("adopt.source", "roots.folder"):
                    with self.assertRaises(ConnRefused, msg=value):
                        conn_test.test(self.factory, value, kind="folder", place=place, persona="it", probes=p)
        self.assertFalse(resolved.called)                        # nothing opened the path: no SMB, no NTLM
        self.assertFalse(guard.called or allow.called)
        self.assertEqual(calls.total(), 0)


class EachKindTest(ConnCase):
    def test_FR_RCH2_AC_2_each_kind_runs_exactly_one_read_only_test_through_an_argument_list(self):
        r, calls = self.run_test("me@build-box")
        self.assertEqual((r["kind"], r["state"], r["ok"]), ("ssh", "works", True))
        self.assertEqual(len(calls.ssh), 1)
        argv = calls.ssh[0]
        self.assertIsInstance(argv, list)
        self.assertIn("BatchMode=yes", argv)
        self.assertIn("StrictHostKeyChecking=yes", argv)              # an unknown host key fails, never accepted
        self.assertEqual(argv[-3:], ["--", "me@build-box", "exit"])

        r, calls = self.run_test("https://shop.example.com", place="adopt.base_url")
        self.assertEqual((r["kind"], r["state"], r["status"], calls.http), ("https", "works", 200,
                                                                             ["https://shop.example.com"]))
        r, calls = self.run_test("https://shop.example.com/", place="adopt.base_url", http=302,
                                 location="https://login.example.com/sso?next=/secret")
        self.assertEqual((r["verdict"], r["state"]), ("redirect", "works"))
        self.assertIn("it redirects to login.example.com", r["notes"])
        self.assertNotIn("secret", json.dumps(r))                        # only the redirect's host
        self.assertEqual(len(calls.http), 1)                              # the redirect is not followed
        r, _ = self.run_test("https://api.example.com/v1", place="check.api", http=401)
        self.assertEqual((r["verdict"], r["state"]), ("asks_who", "works"))
        r, _ = self.run_test("https://shop.example.com", place="adopt.base_url", http=401)
        self.assertEqual(r["state"], "fix")                              # a site that refuses is not "up"

        url = "https://gitlab.example.com/org/app.git"
        r, calls = self.run_test(url)
        self.assertEqual((r["kind"], r["state"], r["branch"]), ("git", "works", "main"))
        (argv, env), = calls.git
        self.assertEqual(argv[-5:], ["ls-remote", "--symref", "--", url, "HEAD"][-5:])
        for pair in ("credential.helper=", "protocol.allow=never", "protocol.ext.allow=never",
                     "protocol.file.allow=never", "http.followRedirects=false"):
            self.assertIn(pair, argv)
        self.assertNotIn("credential.https://github.com.helper=!gh auth git-credential", argv)
        self.assertEqual(env.get("GIT_TERMINAL_PROMPT"), "0")
        self.assertIn("BatchMode=yes", env.get("GIT_SSH_COMMAND", ""))

        helper = ["-c", "credential.https://github.com.helper=!gh auth git-credential"]
        with mock.patch.object(adopt, "_github_sign_in", return_value=helper):
            _, saver = self.run_test("https://github.com/org/app.git", place="adopt.source", persona="developer")
            _, other = self.run_test("https://github.com/org/app.git", place="adopt.source", persona="operations")
        self.assertIn(helper[1], saver.git[0][0])                         # the gh helper only for a saver
        self.assertNotIn(helper[1], other.git[0][0])                      # not for one who may not save there
        no_helper = conn_test_git.argv("https://github.com/org/app.git", lend=False, cwd=Path("."))
        self.assertNotIn(helper[1], no_helper)

        seen = {}

        def run(cmd, *, cwd, env, timeout):
            seen["cwd"] = cwd
            seen["files"] = list(Path(cwd).iterdir())
            return cf.GIT_SAID["ok"]
        with mock.patch.object(adopt, "_run", run), mock.patch.object(conn_test_git.shutil, "which",
                                                                       return_value="git"):
            self.assertEqual(conn_test_git.test_git(url), ("ok", "main"))
        self.assertEqual(seen["files"], [])                               # an empty temporary folder
        self.assertNotEqual(Path(seen["cwd"]).resolve(), Path.cwd().resolve())

        r, calls = self.run_test("db.internal:5432", place="check.endpoint")
        self.assertEqual((r["kind"], r["state"], calls.tcp), ("tcp", "works", [("10.1.1.1", 5432)]))

        folder = self.tmp / "webshop"
        (folder / ".git").mkdir(parents=True)
        with mock.patch.object(source_guard, "check_folder", wraps=source_guard.check_folder) as guard:
            with mock.patch.object(source_guard, "roots", return_value=[self.tmp.resolve()]):
                r, calls = self.run_test(str(folder), place="adopt.source")
        self.assertTrue(guard.called)
        self.assertEqual((r["kind"], r["state"], calls.total()), ("folder", "works", 0))


class GitTest(ConnCase):
    def test_FR_RCH2_AC_3_gits_own_outputs_are_classified_with_words_and_steps(self):
        for verdict, (code, _, err) in cf.GIT_SAID.items():
            self.assertEqual(conn_test_git.classify_git(code, err, "https://x/"), verdict, verdict)
        self.assertEqual(conn_test_git.classify_git(128, "git@x: Permission denied (publickey).", "git@x:a/b.git"),
                         "auth_denied")
        self.assertEqual(conn_test_git.default_branch(cf.GIT_SAID["ok"][1]), "main")
        for verdict in ("repo_private", "not_repo", "dns", "refused", "timeout", "tls"):
            r, _ = self.run_test("https://gitlab.example.com/org/app.git", git=verdict)
            self.assertEqual((r["verdict"], r["state"]), (verdict, "fix"), verdict)
            self.assertTrue(r["fix"], verdict)
            self.assertTrue(r["said"].startswith("gitlab.example.com/org/app.git: ") or r["said"], verdict)
        ok, _ = self.run_test("https://gitlab.example.com/org/app.git")
        self.assertIn("its default branch is main", ok["said"])
        r, _ = self.run_test("git@github.com:org/app.git", place="adopt.source")
        self.assertIn(conn_test.NOTES["adopt_ssh"], r["notes"])
        self.assertIn("Another machine in this dialog", r["notes"][0])


class LoginFirstTest(ConnCase):
    def test_FR_RCH2_AC_4_a_machines_host_path_logs_in_first_then_reads_git(self):
        machines.add(self.factory, {"name": "build-box", "reach": "ssh", "address": "me@build-box", "os": "linux",
                                    "agents": ["claude-code"]}, **cf.DANA)
        r, calls = self.run_test("build-box:work/agents", ssh="auth_denied")
        self.assertEqual((r["verdict"], r["state"]), ("auth_denied", "fix"))
        self.assertEqual((len(calls.ssh), len(calls.git)), (1, 0))       # git only after the login works
        self.assertEqual([s["what"] for s in r["steps"]], ["ssh login"])
        self.assertEqual(r["fix"], reach.fix("auth_denied", "linux", address="build-box", key=cf.KEY))
        self.assertEqual((r["draft"]["machine"], r["draft"]["to"]), ("build-box", "claude-code"))
        r, calls = self.run_test("build-box:work/agents")
        self.assertEqual((r["state"], len(calls.ssh), len(calls.git)), ("works", 1, 1))
        self.assertEqual([s["what"] for s in r["steps"]], ["ssh login", "git repository"])
        r, _ = self.run_test("me@laptop", ssh="auth_denied", draft={"name": "laptop", "agents": "codex",
                                                                    "os": "windows"})
        self.assertEqual((r["draft"]["machine"], r["draft"]["to"], r["os"]), ("laptop", "codex", "windows"))

    def test_FR_RCH2_AC_4_an_ssh_config_alias_that_dns_does_not_know_is_judged_after_ssh_g(self):
        alias = {"hostname": "10.0.0.5", "user": "me"}            # "deploy-alias" exists only in ~/.ssh/config
        r, calls = self.run_test("deploy-alias:work/agents", ssh_config=alias)
        self.assertEqual((r["state"], len(calls.ssh), len(calls.git)), ("works", 1, 1))
        self.assertEqual([s["what"] for s in r["steps"]], ["ssh login", "git repository"])
        r, calls = self.run_test("ssh://me@deploy-alias:2222/work/agents.git", ssh_config=alias)
        self.assertEqual((r["state"], len(calls.ssh), len(calls.git)), ("works", 0, 1))  # a port given: git only
        r, calls = self.run_test("deploy-alias:work/agents", ssh_config={"hostname": "169.254.169.254"},
                                 persona="it")
        self.assertEqual((r["verdict"], calls.total()), ("metadata", 0))
        r, calls = self.run_test("ssh://deploy-alias:2222/work/agents.git", ssh_config={"hostname": "169.254.169.254"})
        self.assertEqual((r["verdict"], calls.total()), ("metadata", 0))
        r, calls = self.run_test("deploy-alias:work/agents", ssh_config=alias, persona="operations")
        self.assertEqual((r["verdict"], calls.total(), r["steps"]), ("keys_only_savers", 0, []))
        r, calls = self.run_test("deploy-alias:work/agents")            # no alias and no such name: dns, no git
        self.assertEqual((r["verdict"], len(calls.git)), ("dns", 0))


class NotMeasuredTest(ConnCase):
    def test_FR_RCH2_AC_5_offline_demo_no_tool_or_by_hand_is_not_measured_and_never_failed(self):
        def nm(r, why):
            self.assertEqual((r["state"], r["ok"]), ("not_measured", None), why)
            self.assertNotIn("fail", (r["said"] + r["state_word"]).lower(), why)
        r, calls = self.run_test("https://shop.example.com", place="adopt.base_url", route=False)
        nm(r, "offline")
        self.assertEqual((r["verdict"], calls.total()), ("offline", 0))
        r, _ = self.run_test("https://gitlab.example.com/org/app.git", git_raises=OSError("no git"))
        nm(r, "no git")
        p, calls = cf.probes()
        p.ssh = None
        with mock.patch.object(machine_ssh, "ssh_program", return_value=None):
            nm(conn_test.test(self.factory, "me@build-box", persona="developer", probes=p), "no ssh")
        machines.add(self.factory, {"name": "tablet", "reach": "hand"}, **cf.DANA)
        r, calls = self.run_test("tablet")
        nm(r, "by hand")
        self.assertEqual(calls.total(), 0)
        (self.factory.home / "demo.json").write_text("{}", encoding="utf-8")
        r, calls = self.run_test("https://shop.example.com", place="adopt.base_url")
        nm(r, "demo")
        (self.factory.home / "demo.json").unlink()
        r, _ = self.run_test("https://gitlab.example.com/org/app.git", git_raises=cf.TIMEOUT)
        self.assertEqual((r["verdict"], r["state"]), ("timeout", "fix"))
        self.assertTrue(r["fix"])


class PolicyTest(ConnCase):
    def test_FR_RCH2_AC_6_private_metadata_savers_and_the_rate_limit(self):
        r, calls = self.run_test("https://intranet.example", place="check.url", persona="developer")
        self.assertEqual((r["state"], len(calls.http)), ("works", 1))     # a checker may save a private address
        r, calls = self.run_test("https://intranet.example", place="check.url", persona="business_owner")
        self.assertEqual((r["verdict"], calls.total()), ("not_allowed", 0))
        self.assertIn("add it as a machine", r["fix"][0])
        r, calls = self.run_test("https://127.0.0.1:8080", place="check.url", persona="business_owner")
        self.assertEqual((r["verdict"], calls.total()), ("not_allowed", 0))
        for value in ("https://169.254.169.254/latest", "https://metadata.example/x",
                      "https://[::ffff:169.254.169.254]/latest/meta-data", "https://[::ffff:a9fe:a9fe]/latest",
                      "https://[2002:a9fe:a9fe::1]/latest", "https://[64:ff9b::a9fe:a9fe]/latest",
                      "https://[64:ff9b:1::a9fe:a9fe]/latest", "https://169.254.170.2/v2/credentials",
                      "https://169.254.10.1/x", "https://[fd00:ec2::254]/latest", "https://[fd00:ec2::23]/x"):
            r, calls = self.run_test(value, place="check.url", persona="it")
            self.assertEqual((r["verdict"], calls.total()), ("metadata", 0), value)
        import socket
        mapped = [(socket.AF_INET6, socket.SOCK_STREAM, 6, "", ("::ffff:169.254.169.254", 0, 0, 0))]
        self.assertEqual(conn_policy.judge("aaaa.example", may_private=True, resolver=lambda *a: mapped),
                         ("metadata", None))                       # a name whose AAAA is the mapped metadata address
        r, calls = self.run_test("https://[::ffff:10.1.1.1]/", place="check.url", persona="business_owner")
        self.assertEqual((r["verdict"], calls.total()), ("not_allowed", 0))   # a mapped private address is private
        self.assertEqual(conn_policy.address_class(conn_policy.ipaddress.ip_address("::ffff:93.184.216.34")),
                         "public")
        r, calls = self.run_test("me@build-box", ssh_config={"hostname": "169.254.169.254"}, persona="it")
        self.assertEqual((r["verdict"], len(calls.ssh)), ("metadata", 0))
        r, calls = self.run_test("me@build-box", persona="business_owner")
        self.assertEqual((r["verdict"], r["state"], len(calls.ssh)), ("keys_only_savers", "fix", 0))

        clock = cf.Clock()
        p, _ = cf.probes(clock=clock)
        for _ in range(conn_policy.PER_PERSON):
            conn_test.test(self.factory, "https://shop.example.com", persona="developer", probes=p, key="person:Dana")
        with self.assertRaises(ConnRefused) as got:
            conn_test.test(self.factory, "https://shop.example.com", persona="developer", probes=p, key="person:Dana")
        self.assertIn("wait", str(got.exception))
        self.assertRegex(str(got.exception), r"wait \d+ s")
        project = self.new()
        project.write("adopted.json", {"base_url": "https://shop.example.com"})
        out = conn_places.test_all(self.factory, project, persona="developer", key="person:Dana", probes=p)
        self.assertEqual([x["state"] for x in out["rows"]], ["works"])   # Test all is not counted toward it
        clock.t += 61
        conn_test.test(self.factory, "https://shop.example.com", persona="developer", probes=p, key="person:Dana")


class PinnedTest(ConnCase):
    """DNS rebinding: the GET and git's read go to the address the policy judged, never to a second answer."""

    def rebinding(self):
        answers = iter(["93.184.216.34", "169.254.169.254", "169.254.169.254"])

        def resolve(host, *a, **k):
            import socket

            return [(socket.AF_INET, socket.SOCK_STREAM, 6, "", (next(answers), 0))]
        return resolve

    def test_FR_RCH2_AC_6_an_https_test_connects_to_the_judged_address_with_no_proxy(self):
        import socket

        p, _ = cf.probes()
        p.opener, p.resolve = None, self.rebinding()       # the real opener: only the socket is a fake
        connected = []

        def connect(where, *a, **k):
            connected.append(where)
            raise ConnectionRefusedError("refused")
        with mock.patch.dict("os.environ", {"HTTPS_PROXY": "http://proxy.example:3128",
                                            "https_proxy": "http://proxy.example:3128"}), \
                mock.patch.object(socket, "create_connection", connect), \
                mock.patch.object(socket, "getaddrinfo", side_effect=AssertionError("resolved again")):
            r = conn_test.test(self.factory, "https://rebind.example/health", persona="business_owner", probes=p,
                               place="check.url")
        self.assertEqual(connected, [("93.184.216.34", 443)])   # the judged address: not the proxy, not the name
        self.assertEqual(r["verdict"], "refused")

    def test_FR_RCH2_AC_6_a_git_test_pins_git_to_the_judged_address_and_turns_proxies_off(self):
        p, calls = cf.probes()
        p.resolve = self.rebinding()
        with mock.patch.dict("os.environ", {"HTTPS_PROXY": "http://proxy.example:3128"}):
            r = conn_test.test(self.factory, "https://rebind.example/org/app.git", persona="business_owner",
                               probes=p, place="adopt.source")
        self.assertEqual(r["state"], "works")
        argv, env = calls.git[0]
        self.assertIn("http.curloptResolve=rebind.example:443:93.184.216.34", argv)
        self.assertIn("http.proxy=", argv)
        self.assertNotIn("HTTPS_PROXY", env)
        self.assertEqual(argv[-2], "https://rebind.example/org/app.git")    # TLS still names the host
        argv = conn_test_git.argv("git://rebind.example:9418/org/app.git", lend=False, cwd=Path("."),
                                  ip="93.184.216.34")
        self.assertEqual(argv[-2], "git://93.184.216.34:9418/org/app.git")  # no TLS: the address itself


class NothingWrittenTest(ConnCase):
    def test_FR_RCH2_AC_7_no_test_changes_the_home_writes_a_record_or_returns_raw_output(self):
        machines.add(self.factory, {"name": "build-box", "reach": "ssh", "address": "me@build-box", "os": "linux",
                                    "agents": ["claude-code"]}, **cf.DANA)
        project = self.new()
        factory_project(self.factory)
        before = cf.home_files(self.factory.home)
        results = [self.run_test(v, **kw)[0] for v, kw in (
            ("me@build-box", {"ssh": "auth_denied"}), ("build-box", {"ssh": "auth_denied"}),
            ("https://gitlab.example.com/org/app.git", {"git": "repo_private"}),
            ("https://shop.example.com", {"place": "adopt.base_url", "http": 500}),
            ("db.internal:5432", {"place": "check.endpoint", "tcp": "refused"}),
            ("upstream", {"project": project}))]
        self.assertEqual(cf.home_files(self.factory.home), before)
        for r in results:
            text = json.dumps(r)
            for raw in ("debug1", "Permission denied", "fatal:", "Repository not found", "Offering public key"):
                self.assertNotIn(raw, text)


class KeepOnSaveTest(CockpitTestCase):
    def setUp(self):
        super().setUp()
        conn_test.forget()
        self.addCleanup(conn_test.forget)
        self.clock = cf.Clock()
        p, self.calls = cf.probes(ssh="auth_denied", clock=self.clock)
        for patcher in (mock.patch.object(conn_test, "PROBES", p),
                        mock.patch.object(reach, "public_key", return_value=("/k.pub", cf.KEY))):
            patcher.start()
            self.addCleanup(patcher.stop)

    def _test(self, value):
        status, r, _ = self.call("POST", "/api/connections/test", {"value": value, "place": "machine.address",
                                                                   "persona": "developer"})
        self.assertEqual(status, 200, r)
        return r

    def _add(self, name, address, test_id):
        status, out, _ = self.call("POST", "/api/machines", {"name": name, "reach": "ssh", "address": address,
                                                             "os": "linux", "test_id": test_id, **cf.DANA})
        self.assertEqual(status, 200, out)
        return out

    def test_FR_RCH2_AC_8_add_keeps_the_test_of_the_same_address_as_the_machines_last_signed(self):
        from kernel import itdata

        r = self._test("me@laptop")
        self.assertEqual(r["state"], "fix")
        out = self._add("laptop", "me@laptop", r["test_id"])
        self.assertTrue(out["kept"])
        row = itdata.kept(self.factory, "health.json")["machine:laptop"]
        self.assertEqual((row["ok"], row["why"], row["person"]), (False, conn_test.words("auth_denied"), "Dana Example"))
        rec = factory_project(self.factory).ledger().of_kind("connection_tested")[-1]
        pl = rec["event"]["payload"]
        self.assertEqual((pl["before_save"], pl["place"], pl["person"], pl["persona"]),
                         (True, "machine.address", "Dana Example", "developer"))
        self.assertNotIn("me@laptop", json.dumps(rec))

        other = self._test("me@build-box")
        self.assertFalse(self._add("tablet", "me@tablet", other["test_id"])["kept"])    # another address
        late = self._test("me@desk")
        self.clock.t += conn_test.TTL_S + 1
        self.assertFalse(self._add("desk", "me@desk", late["test_id"])["kept"])         # after 15 minutes
        status, d, _ = self.call("GET", "/api/machines")
        parts = {m["name"]: {p["key"]: p for p in m.get("parts") or []} for m in d["machines"]}
        self.assertIn("needs a fix", parts["laptop"]["conn:tested"]["value"])
        self.assertEqual(parts["tablet"]["conn:tested"]["value"], "not tested yet")
        self.assertEqual(parts["desk"]["conn:tested"]["value"], "not tested yet")


if __name__ == "__main__":
    unittest.main()
