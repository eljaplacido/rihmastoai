"""Reading which version runs (FR-DPL1 AC-4..8): GitHub through the person's own gh sign-in, a version address, and
fixed read-only commands over SSH on a registered machine. Every call is an argument list with checked values; no
token is handed to gh; a key in a container's environment never surfaces; a machine or tool that cannot be read is
"not read" with its fix, never failed. No real gh, ssh or internet: fakes and a server on 127.0.0.1.
"""

import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
from deploy_fakes import (  # noqa: E402
    FAKE_KEY,
    LOGS,
    PERSON,
    REPO,
    SHA,
    FakeGh,
    FakeSsh,
    Site,
    gh_answers,
    github,
    inspect_out,
    ssh_machine,
)
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel import deploy_follow, deploy_readers, deploy_ssh, machine_ssh  # noqa: E402
from kernel.checks import store as cstore  # noqa: E402
from kernel.deploy_readers import DeploymentRefused  # noqa: E402

SPEC = {"name": "web-prod", "environment": "production"}
PRIVATE = SPEC | {"private": True}          # the fake site is on 127.0.0.1: read only for a private deployment


class Case(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.p = self.factory.new_project("Webshop", mode="mixed", maturity="production")
        github(self)
        program = mock.patch("kernel.machine_ssh.ssh_program", return_value=["ssh"])
        program.start()
        self.addCleanup(program.stop)

    def read(self, reader):
        checked = deploy_readers.validate(reader, project=self.p, persona="developer")
        return deploy_readers.read(self.p, checked, SPEC)


class GitHubReadersTest(Case):
    def test_FR_DPL1_AC_4_each_gh_reader_gives_its_commit_time_state_and_link_from_argument_lists_without_a_token(self):
        gh = FakeGh(gh_answers()).use(self)
        with mock.patch.dict(os.environ, {"GH_TOKEN": "ghp_fake_env_token", "GITHUB_TOKEN": "ci-fake-token"}):
            dep = self.read({"kind": "gh_deployments", "environment": "production"})
            act = self.read({"kind": "gh_actions", "workflow": "deploy.yml", "branch": "main"})
            rel = self.read({"kind": "gh_release"})
            pages = self.read({"kind": "gh_pages"})
        self.assertEqual((dep["state"], dep["commit"], dep["deploy"]), ("read", SHA, "success"))
        self.assertEqual(dep["at"], "2026-11-22T10:00:00Z")
        self.assertEqual(dep["link"], "https://github.com/owner/website/actions/runs/7")
        self.assertEqual((act["commit"], act["deploy"]), (SHA, "failure"))       # the last good run's commit
        self.assertEqual(act["failures"][0]["url"], "https://github.com/owner/website/actions/runs/9")
        self.assertEqual(act["link"], "https://github.com/owner/website/actions/runs/9")
        self.assertEqual((rel["version"], rel["commit"], rel["deploy"]), ("v1.4.2", "c" * 40, "success"))
        self.assertEqual(rel["at"], "2026-11-20T08:00:00Z")
        self.assertEqual((pages["commit"], pages["deploy"]), ("d" * 40, "failure"))
        self.assertIn("Page build failed", pages["failures"][0]["what"])
        for argv in gh.calls:
            self.assertIsInstance(argv, list)
            self.assertTrue(all(isinstance(a, str) for a in argv))
            self.assertEqual(argv[0], "gh")
        self.assertIn(["gh", "api", "-X", "GET", "-f", "environment=production", "-f", "per_page=5", "--",
                       f"repos/{REPO}/deployments"], gh.calls)
        self.assertIn(f"--repo={REPO}", next(c for c in gh.calls if c[1:3] == ["run", "list"]))
        for env in gh.envs:
            self.assertNotIn("GH_TOKEN", env)
            self.assertNotIn("GITHUB_TOKEN", env)
            self.assertNotIn("ghp_fake_env_token", json.dumps(env))

    def test_FR_DPL1_AC_4_an_option_looking_value_never_reaches_gh(self):
        gh = FakeGh(gh_answers()).use(self)
        for reader in ({"kind": "gh_release", "tag": "--web"}, {"kind": "gh_deployments", "environment": "-x"},
                       {"kind": "gh_actions", "workflow": "deploy.yml", "repo": "-owner/name"}):
            with self.assertRaises(DeploymentRefused):
                deploy_readers.validate(reader, project=self.p, persona="developer")
        self.assertEqual(gh.calls, [])


class VersionAddressTest(Case):
    def test_FR_DPL1_AC_5_a_version_address_gives_its_commit_by_key_and_by_default_and_a_redirect_is_not_followed(self):
        site = Site(self)
        by_key = deploy_readers.read(self.p, {"kind": "version_url", "url": site.url("/version.json"),
                                              "key": "build.commit"}, PRIVATE)
        self.assertEqual((by_key["state"], by_key["commit"]), ("read", SHA))
        default = deploy_readers.read(self.p, {"kind": "version_url", "url": site.url("/version.json")}, PRIVATE)
        self.assertEqual(default["commit"], SHA)
        site.version = json.dumps({"commit": "e" * 40, "version": "2.0.1"}).encode()
        flat = deploy_readers.read(self.p, {"kind": "version_url", "url": site.url("/version.json")}, PRIVATE)
        self.assertEqual((flat["commit"], flat["version"]), ("e" * 40, "2.0.1"))
        moved = deploy_readers.read(self.p, {"kind": "version_url", "url": site.url("/moved")}, PRIVATE)
        self.assertEqual(moved["state"], "not_read")
        self.assertIn("redirects elsewhere", moved["why"])
        self.assertIsNone(moved["commit"])
        # a version address on a private network is followed only when the deployment is marked private
        with self.assertRaises(DeploymentRefused):
            deploy_readers.validate({"kind": "version_url", "url": site.url("/version.json")}, project=self.p)
        ok = deploy_readers.validate({"kind": "version_url", "url": site.url("/version.json")}, project=self.p,
                                     private=True)
        self.assertEqual(ok["url"], site.url("/version.json"))


class SshReaderTest(Case):
    def test_FR_DPL1_AC_6_docker_over_ssh_is_machine_ssh_hardened_quoted_parsed_and_never_shows_the_key(self):
        ssh_machine(self.factory)
        fake = FakeSsh([(("docker inspect",), 0, inspect_out(), b""), (("docker logs",), 0, LOGS, b"")]).use(self)
        out = self.read({"kind": "ssh", "machine": "build-server", "template": "docker", "container": "web"})
        self.assertEqual(out["state"], "read")
        first = fake.calls[0]
        self.assertEqual(first[0], "ssh")
        self.assertEqual(first[-3:], ["--", "deploy@build-server.example.org", 'docker inspect "web"'])
        opts = first[1:-3]
        self.assertEqual(tuple(opts), machine_ssh.SSH_OPTS)
        for opt in ("BatchMode=yes", "StrictHostKeyChecking=yes", "ConnectTimeout=10", "ForwardAgent=no"):
            self.assertIn(opt, opts)
        self.assertEqual(fake.calls[1][-1], 'docker logs --since 24h --tail 400 "web" 2>&1')
        self.assertEqual((out["commit"], out["version"], out["deploy"]), (SHA, "1.4.2", "success"))
        self.assertEqual(out["at"], "2026-11-22T09:00:00Z")
        self.assertEqual(out["detail"]["state"], "running")
        self.assertEqual(out["logs"]["errors"], 4)
        self.assertEqual(len(out["logs"]["lines"]), 3)
        self.assertNotIn("abcdef0123456789abcdef0123456789", json.dumps(out))   # masked
        self.assertNotIn(FAKE_KEY, json.dumps(out))
        # followed and checked: the key is in no result, evidence, ledger record or channel post
        deploy_follow.follow(self.p, {"name": "web-prod", "environment": "production", "readers": [
            {"kind": "ssh", "machine": "build-server", "template": "docker", "container": "web"}]},
            person=PERSON, persona="developer")
        fake.answers.insert(0, (("docker inspect",), 0, inspect_out(status="exited"), b""))
        row = cstore.run(self.p, "deployment:web-prod", person=PERSON, persona="developer")
        self.assertEqual(row["verdict"], "failed")
        self.assertIn("exited", row["summary"] + " ".join(row["evidence"]))
        files = [p for p in Path(self.factory.home).rglob("*") if p.is_file()]
        self.assertTrue(any(p.name.endswith(".jsonl") for p in files))            # the ledger is among them
        for path in files:                                                         # results, ledger, channel posts
            self.assertNotIn(FAKE_KEY, path.read_text(encoding="utf-8", errors="replace"), path)


class RefusedParamsTest(Case):
    def test_FR_DPL1_AC_7_a_shell_looking_param_or_a_secret_file_is_refused_before_anything_runs(self):
        ssh_machine(self.factory)
        fake = FakeSsh().use(self)
        bad = [{"template": "docker", "container": "web; rm -rf /"}, {"template": "docker", "container": "$(id)"},
               {"template": "docker", "container": 'a"b'}, {"template": "systemd", "unit": "web`id`"},
               {"template": "version_file", "path": "/srv/app/.env"},
               {"template": "version_file", "path": "/srv/app/id_rsa"},
               {"template": "git_head", "path": "/srv/app; reboot"}]
        for params in bad:
            with self.subTest(params):
                with self.assertRaises(DeploymentRefused):
                    deploy_readers.validate({"kind": "ssh", "machine": "build-server", **params}, project=self.p,
                                            persona="developer")
                with self.assertRaises(DeploymentRefused):
                    deploy_ssh.command(params["template"], params, "linux")
                # even read with a reader that skipped validation, nothing runs
                got = deploy_readers.read(self.p, {"kind": "ssh", "machine": "build-server", **params}, SPEC)
                self.assertEqual(got["state"], "not_read")
        self.assertEqual(fake.calls, [])
        with patch_run() as run:
            deploy_ssh.command("docker", {"container": "web"}, "linux")
        run.assert_not_called()

    def test_FR_DPL1_AC_7_an_allowed_param_is_double_quoted_the_same_for_sh_cmd_and_powershell(self):
        for system in ("linux", "windows"):
            [inspect, logs] = deploy_ssh.command("docker", {"container": "web-1.2_x"}, system)
            self.assertEqual(inspect, 'docker inspect "web-1.2_x"')
            self.assertIn('"web-1.2_x"', logs)
        quoted = deploy_ssh._q("web-1.2_x")
        self.assertRegex(quoted, r'\A"[A-Za-z0-9_.-]+"\Z')          # nothing in it that sh, cmd or PowerShell expands
        for special in ("$", "`", "%", "!", "^", "&", "|", ";", "<", ">", "'", "(", ")"):
            self.assertNotIn(special, quoted)
        [head] = deploy_ssh.command("git_head", {"path": "/srv/app"}, "linux")
        self.assertEqual(head, 'git --no-optional-locks -C "/srv/app" log -1 --date=iso-strict')
        self.assertNotIn("%", head)
        with self.assertRaises(DeploymentRefused):
            deploy_ssh.command("systemd", {"unit": "web.service"}, "windows")


def patch_run():
    return mock.patch.object(subprocess, "run")


class NotReadTest(Case):
    def test_FR_DPL1_AC_8_gh_missing_or_signed_out_and_ssh_key_or_host_key_refused_are_not_read_with_their_fix(self):
        FakeGh(missing=True).use(self)
        missing = self.read({"kind": "gh_pages"})
        self.assertEqual((missing["state"], missing["reach"]), ("not_read", "no_tool"))
        self.assertTrue(missing["fix"])
        FakeGh([(("auth", "status"), 1, b"", b"You are not logged into any GitHub hosts."),
                (("api",), 1, b"", b"gh: To get started with GitHub CLI, please run:  gh auth login")]).use(self)
        out = self.read({"kind": "gh_pages"})
        self.assertEqual((out["state"], out["reach"]), ("not_read", "gh_signed_out"))
        self.assertTrue(any("gh auth login" in s for s in out["fix"]))
        ssh_machine(self.factory, agents=["claude-code"])
        reader = {"kind": "ssh", "machine": "build-server", "template": "git_head", "path": "/srv/app"}
        fake = FakeSsh([(("git",), 255, b"", b"deploy@build-server: Permission denied (publickey).")]).use(self)
        denied = self.read(reader)
        self.assertEqual((denied["state"], denied["reach"]), ("not_read", "auth_denied"))
        self.assertTrue(denied["fix"])
        self.assertEqual(denied["draft"]["to"], "claude-code")
        self.assertEqual(denied["draft"]["machine"], "build-server")
        self.assertNotIn("deploy@", denied["why"])
        fake.answers[:] = [(("git",), 255, b"", b"Host key verification failed.")]
        hostkey = deploy_readers.read(self.p, deploy_readers.validate(reader, project=self.p, persona="developer"),
                                      SPEC)
        self.assertEqual((hostkey["state"], hostkey["reach"]), ("not_read", "host_key"))
        self.assertTrue(hostkey["fix"])
        for argv in fake.calls:
            self.assertIn("StrictHostKeyChecking=yes", argv)
            self.assertFalse(any("accept-new" in a or a == "StrictHostKeyChecking=no" for a in argv))
        for got in (missing, out, denied, hostkey):
            self.assertNotEqual(got["deploy"], "failure")


if __name__ == "__main__":
    unittest.main()
