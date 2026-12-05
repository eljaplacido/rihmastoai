"""Insights from other machines and services, read-only and bounded (FR-INS4-AC-1..4): a folder on a listed
machine over sftp, a git repository as a fetch-only mirror, an https address with a token named by an environment
variable. No real ssh, git network or https: the transports' seams answer (tests/insight_import_fakes.py)."""

from __future__ import annotations

import os
import ssl
import subprocess
import sys
import unittest
import urllib.error
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import insight_import_fakes as fakes  # noqa: E402
from insight_import_fixture import DEV, InsightCase, strings  # noqa: E402

from kernel import adopt, reach  # noqa: E402
from kernel.store import updating_json  # noqa: E402
from kernel.insight_import import (  # noqa: E402
    FeedRefused,
    collect,
    feeds,
    inbox,
    record,
    transport,
    transport_git,
    view,
)

FILES = {"good.md": fakes.NOTE_FULL.encode("utf-8"), "list.jsonl": fakes.JSONL.encode("utf-8"),
         "it's.md": b"---\ntitle: q\n---\nquoted name\n", "run.sh": b"echo hi\n",
         "big.md": b"---\ntitle: big\n---\n" + b"x" * (300 * 1024), "../up.md": b"---\ntitle: up\n---\nup\n"}


class MachineFeedTest(InsightCase):
    def setUp(self) -> None:
        super().setUp()
        self.machine()
        self.calls: list = []

    def add(self, path: str = "/srv/notes", **extra: str) -> dict:
        return feeds.add(self.factory, self.shop.pid, {"kind": "machine", "machine": "build-server", "path": path,
                                                       "label": "Notes on the build server", **extra}, **DEV)

    def test_FR_INS4_AC_1_sftp_lists_and_fetches_with_fixed_arguments_and_bare_local_names(self):
        transport.RUNNER["sftp"] = fakes.fake_sftp(FILES, calls=self.calls)
        out = self.add()
        self.assertEqual(out["read"]["state"], "read", out["read"])
        self.assertEqual(len(self.calls), 2)                                        # one listing, one fetch
        for call in self.calls:
            cmd = call["cmd"]
            self.assertEqual(cmd[1:3], ["-b", "-"])
            for opt in ("BatchMode=yes", "PermitLocalCommand=no", "ForwardAgent=no"):
                self.assertIn(opt, cmd)
            self.assertTrue(any(o.startswith("ConnectTimeout=") for o in cmd))
            self.assertEqual(cmd[-2:], ["--", "dev@build-server.example.com"])
            self.assertNotIn("-i", cmd)                                            # no private key is named
            self.assertFalse(call["tmp"].exists())                                 # the temp folder is gone
        self.assertEqual(self.calls[0]["stdin"], 'ls -ln "/srv/notes"\n')
        gets = self.calls[1]["stdin"].splitlines()
        self.assertTrue(all(g.startswith('get "/srv/notes/') for g in gets), gets)
        self.assertTrue(all(g.split(" ")[-1].startswith("f0") for g in gets), gets)   # bare counters, no path
        self.assertFalse(any(str(self.tmp) in g or ".." in g or "'" in g for g in gets), gets)
        self.assertEqual({i["title"] for i in inbox.items(self.shop)},
                         {"Cache the price list", "Slow checkout on phones"})
        skipped = {s["path"]: s["why"] for s in out["read"]["skipped"]}
        self.assertIn("big.md", skipped)
        self.assertIn("run.sh", skipped)
        self.assertIn("it's.md", skipped)
        self.assertEqual(record.READ_MAX, 8 * 1024 * 1024)
        keep, more = transport._chosen([(f"n{i}.md", 200 * 1024, float(i)) for i in range(50)])
        self.assertLessEqual(len(keep) * 200 * 1024, record.READ_MAX)
        self.assertTrue(more and keep[0] == "n49.md")                              # newest first, the rest skipped

    def test_FR_INS4_AC_1_a_bad_path_and_an_unlisted_machine_are_refused_before_anything_runs(self):
        transport.RUNNER["sftp"] = fakes.fake_sftp(FILES, calls=self.calls)
        for path in ("/srv/notes\nls /", '/srv/"x"', "/srv/a\\b", "/srv/!x", "/srv/*", "-oProxyCommand=x"):
            with self.assertRaises(ValueError, msg=path):
                self.add(path)
        with self.assertRaises(ValueError):
            feeds.add(self.factory, self.shop.pid, {"kind": "machine", "machine": "laptop", "path": "/srv/notes"},
                      **DEV)
        self.assertEqual(self.calls, [])
        self.assertEqual(feeds.feeds(self.shop), [])

    def test_FR_INS4_AC_2_a_machine_that_does_not_answer_is_not_read_now_with_its_fix_and_an_ask(self):
        transport.RUNNER["sftp"] = fakes.fake_sftp(FILES)
        fid = self.add()["feed"]["id"]
        before = len(inbox.items(self.shop))
        for fail, verdict in (("auth_denied", "auth_denied"), ("host_key", "host_key"), ("timeout", "timeout"),
                              ("no_tool", "no_tool")):
            transport.RUNNER["sftp"] = fakes.fake_sftp(FILES, fail=fail)
            out = collect.read(self.factory, self.shop.pid, fid, force=True, **DEV)
            self.assertEqual((out["state"], out["verdict"]), ("not_read_now", verdict), out)
            self.assertTrue(out["fix"], out)
            if verdict in reach.VERDICTS and verdict != "no_tool":
                self.assertEqual(out["ask"]["machine"], "build-server")
            self.assertEqual(len(inbox.items(self.shop)), before)                 # the previous items stay
            row = next(f for f in feeds.feeds(self.shop) if f["id"] == fid)
            self.assertEqual(row["last"]["read_at"], self.clock.stamp())          # the previous read's time kept
            self.assertNotIn("0 new", out["said"])


class GitFeedTest(InsightCase):
    def setUp(self) -> None:
        super().setUp()
        self.repo = fakes.git_repo(self.tmp / "insights-repo", {"notes/one.md": fakes.NOTE_FULL,
                                                                "notes/two.jsonl": fakes.JSONL,
                                                                "other/no.md": fakes.NOTE_PLAIN})
        transport.RESOLVE["dns"] = fakes.public_dns
        self.calls: list = []
        transport_git.RUNNER["git"] = fakes.fake_git(self.repo, calls=self.calls)

    def add(self, address: str, **extra: str) -> dict:
        return feeds.add(self.factory, self.shop.pid, {"kind": "git", "address": address, "ref": "main",
                                                       "path": "notes", **extra}, **DEV)

    def test_FR_INS4_AC_3_a_git_feed_fetches_one_shallow_ref_into_a_fetch_only_mirror(self):
        out = self.add("https://git.example.com/team/insights.git")
        self.assertEqual(out["read"]["state"], "read", out["read"])
        argv = self.calls[0]["argv"]
        self.assertEqual(argv[-7:], ["fetch", "--depth", "1", "--no-tags", "origin", "--", "main"])
        for part in (*adopt.NO_CREDENTIALS, *transport_git.PROTOCOLS):
            self.assertIn(part, argv)
        self.assertIn("protocol.allow=never", argv)
        self.assertIn("http.followRedirects=false", argv)                      # a redirect is never followed
        self.assertIn("http.curloptResolve=git.example.com:443:93.184.216.34", argv)   # the checked address only
        self.assertEqual(self.calls[0]["timeout"], transport_git.TIMEOUT)
        bare = self.calls[0]["cwd"]
        cfg = subprocess.run(["git", "-C", str(bare), "config", "--get-regexp", "remote.origin"],
                             capture_output=True, text=True).stdout
        self.assertIn(f"remote.origin.pushurl {adopt.NO_PUSH}", cfg)
        self.assertIn("remote.origin.tagopt --no-tags", cfg)
        titles = {i["title"] for i in inbox.items(self.shop)}
        self.assertEqual(titles, {"Cache the price list", "Slow checkout on phones"})   # only under its folder
        self.assertNotIn(str(bare), strings(self.shop.ledger().records()))

    def test_FR_INS4_AC_3_bad_addresses_are_refused_when_added_and_git_is_never_asked(self):
        for address in ("ext::sh -c touch% /tmp/x", "file:///etc/passwd", "-uupload-pack=touch x",
                        "fd::17", "ssh://-oProxyCommand=x/repo", "https://user:pw@git.example.com/x.git"):
            with self.assertRaises((ValueError, FeedRefused), msg=address):
                self.add(address)
        self.assertEqual(self.calls, [])
        self.machine()
        got = transport_git.checked(self.factory, "dev@build-server.example.com:repos/insights.git")
        self.assertEqual((got["transport"], got["machine"]), ("ssh", "build-server"))

    def test_FR_INS4_AC_3_a_mirror_too_big_is_removed_and_a_failing_fetch_is_not_read_now(self):
        with mock.patch.object(transport_git, "_packed", return_value=record.MIRROR_MAX + 1):
            out = self.add("https://git.example.com/team/insights.git")
        self.assertEqual((out["read"]["state"], out["read"]["verdict"]), ("not_read_now", "too_big"))
        self.assertFalse(self.calls[0]["cwd"].exists())
        fid = out["feed"]["id"]
        transport_git.RUNNER["git"] = fakes.fake_git(self.repo, fail=(128, "fatal: unable to access "
                                                                           "'x': Could not resolve host: x"))
        self.assertEqual(collect.read(self.factory, self.shop.pid, fid, **DEV)["verdict"], "dns")

        def slow(argv, *, cwd, env, timeout):
            raise subprocess.TimeoutExpired(argv, timeout)

        transport_git.RUNNER["git"] = slow
        got = collect.read(self.factory, self.shop.pid, fid, **DEV)
        self.assertEqual((got["state"], got["verdict"]), ("not_read_now", "timeout"))


class NoToolTest(InsightCase):
    def test_FR_INS4_AC_2_a_git_feed_over_ssh_on_a_machine_with_no_ssh_is_not_measured_never_failed(self):
        from kernel import automations, machine_ssh

        self.machine()
        calls: list = []
        transport_git.RUNNER["git"] = fakes.fake_git(self.tmp, calls=calls)
        with mock.patch.object(machine_ssh, "ssh_program", return_value=[]):
            out = feeds.add(self.factory, self.shop.pid, {"kind": "git", "ref": "main",
                                                          "address": "dev@build-server.example.com:repos/x.git"}, **DEV)
            self.assertEqual((out["read"]["state"], out["read"]["verdict"]), ("not_read_now", "no_tool"), out)
            self.assertTrue(out["read"]["fix"])
            ran = feeds.handle(self.factory, automations.get(self.factory, out["feed"]["automation"]),
                               {"project": None}, None)
        self.assertEqual(ran["outcome"], "not_measured", ran)
        self.assertEqual(calls, [])                                                  # git was never asked to fetch

    def test_FR_INS3_AC_1_a_file_that_cannot_be_read_now_is_skipped_with_why_and_the_rest_are_read(self):
        real = Path.read_text

        def locked(path, *a, **k):
            if path.name == "plain.md":
                raise PermissionError(13, "in use")
            return real(path, *a, **k)

        with mock.patch.object(Path, "read_text", locked):
            out = self.add_folder()
        self.assertEqual(out["read"]["state"], "read", out["read"])
        self.assertIn({"path": "plain.md", "why": "it could not be read now"}, out["read"]["skipped"])
        self.assertTrue(inbox.items(self.shop))


class HttpsFeedTest(InsightCase):
    URL = "https://insights.example.com/feed"
    ENV = "RIHMA_FEED_SHOP_INSIGHTS"
    TOKEN = "tok-" + "4f1b7c9e2d"

    def setUp(self) -> None:
        super().setUp()
        transport.RESOLVE["dns"] = fakes.public_dns
        self.calls: list = []
        self.answers = {self.URL: (200, "application/x-ndjson", fakes.JSONL.encode("utf-8"))}
        transport.OPENER["https"] = fakes.fake_opener(self.answers, calls=self.calls)

    def add(self, url: str | None = None) -> dict:
        return feeds.add(self.factory, self.shop.pid, {"kind": "https", "url": url or self.URL,
                                                       "token_env": self.ENV}, person="Ilkka IT", persona="it")

    def test_FR_INS4_AC_4_the_token_is_read_from_the_environment_at_request_time_and_never_kept(self):
        with mock.patch.dict(os.environ, {self.ENV: self.TOKEN}):
            out = self.add()
        self.assertEqual(out["read"]["state"], "read", out["read"])
        self.assertEqual(self.calls[0]["headers"]["Authorization"], "Bearer " + self.TOKEN)
        self.assertEqual(len(self.calls), 1)
        self.assertEqual([i["title"] for i in inbox.items(self.shop)], ["Slow checkout on phones"])
        home = "".join(p.read_text(encoding="utf-8", errors="replace") for p in Path(self.factory.home).rglob("*")
                       if p.is_file())
        self.assertNotIn(self.TOKEN, home)
        self.assertIn(self.ENV, strings(feeds.feeds(self.shop)))
        # a missing environment variable says which name IT sets
        with mock.patch.dict(os.environ, {self.ENV: ""}):
            got = collect.read(self.factory, self.shop.pid, out["feed"]["id"], **DEV)
        self.assertEqual(got["state"], "not_read_now")
        self.assertIn(self.ENV, got["why"])

    def test_FR_INS4_AC_4_redirects_failures_big_answers_and_private_addresses_are_never_read(self):
        with mock.patch.dict(os.environ, {self.ENV: self.TOKEN}):
            fid = self.add()["feed"]["id"]
            for answer, verdict in (((302, "text/html", b""), "http_error"), ((500, "text/plain", b"x"), "http_error"),
                                    (urllib.error.URLError(ssl.SSLError("bad certificate")), "tls"),
                                    ((200, "application/json", b"[" + b" " * (3 * 1024 * 1024) + b"]"), "too_big")):
                self.answers[self.URL] = answer
                self.calls.clear()
                got = collect.read(self.factory, self.shop.pid, fid, **DEV)
                self.assertEqual((got["state"], got["verdict"]), ("not_read_now", verdict), answer)
                self.assertEqual(len(self.calls), 1)                                  # a redirect is not followed
            with self.assertRaises(FeedRefused):
                self.add("https://127.0.0.1/feed")
            transport.RESOLVE["dns"] = fakes.private_dns
            got = collect.read(self.factory, self.shop.pid, fid, **DEV)
            self.assertEqual((got["state"], got["verdict"]), ("not_read_now", "not_allowed"))
            self.machine()                                                      # a listed machine's own address
            mine = "https://build-server.example.com/insights"
            self.answers[mine] = (200, "text/markdown", fakes.NOTE_FULL.encode("utf-8"))
            self.assertEqual(self.add(mine)["read"]["state"], "read")


    def test_FR_INS4_AC_4_a_feed_sends_only_its_own_variable_and_only_to_the_host_it_was_added_for(self):
        secret = "proxy-" + "9c2e71ab55"
        for name in ("SIGN_IN_PROXY_SECRET", "GH_TOKEN", "RIHMA_GATEWAY_TOKEN", "SHOP_INSIGHTS_TOKEN", "RIHMA_FEED_",
                     "RIHMA_FEED_x"):
            with self.subTest(name=name), mock.patch.dict(os.environ, {name: secret}), \
                    self.assertRaises(ValueError) as caught:
                feeds.add(self.factory, self.shop.pid, {"kind": "https", "url": self.URL, "token_env": name},
                          person="Ilkka IT", persona="it")
            self.assertIn("RIHMA_FEED_", str(caught.exception))
        self.assertEqual(self.calls, [])                                          # nothing was sent anywhere
        with mock.patch.dict(os.environ, {self.ENV: self.TOKEN}):
            fid = self.add()["feed"]["id"]
        row = next(f for f in view.project_view(self.factory, self.shop.pid)["feeds"] if f["id"] == fid)
        self.assertEqual(row["sends"], f"sends {self.ENV} as a bearer token to insights.example.com only")
        # a feed whose address (or variable) no longer matches what it was added with sends nothing
        other = "https://collector.example.net/feed"
        self.answers[other] = (200, "application/x-ndjson", fakes.JSONL.encode("utf-8"))
        for change in ({"url": other}, {"token_env": "SIGN_IN_PROXY_SECRET"}):
            with self.subTest(change=change):
                with updating_json(self.shop.path(feeds.FEEDS), {}) as book:
                    f = next(x for x in book["feeds"] if x["id"] == fid)
                    f["where"] = dict(f["where"], url=self.URL, token_env=self.ENV) | change
                self.calls.clear()
                with mock.patch.dict(os.environ, {self.ENV: self.TOKEN, "SIGN_IN_PROXY_SECRET": secret}):
                    got = collect.read(self.factory, self.shop.pid, fid, **DEV)
                self.assertEqual((got["state"], got["verdict"]), ("not_read_now", "not_allowed"))
                self.assertEqual(self.calls, [])                                  # no request, so no token left


class RebindTest(InsightCase):
    def test_FR_INS4_AC_4_the_pull_connects_to_the_address_it_checked_never_to_a_second_answer(self):
        import socket
        import urllib.request

        answers = iter([["93.184.216.34"], ["169.254.169.254"]])
        asked: list = []
        connected: list = []

        def rebinding(host):
            asked.append(host)
            return next(answers)

        def connect(where, *a, **k):
            connected.append(where)
            raise ConnectionRefusedError(111, "refused")

        transport.RESOLVE["dns"] = rebinding
        url = "https://insights.example.com/feed"
        with mock.patch.object(socket, "create_connection", connect), \
                mock.patch.object(urllib.request, "getproxies", return_value={}), \
                self.assertRaises(transport.FeedUnread) as caught:
            transport.https_pull(self.factory, {"where": {"url": url}})
        self.assertEqual(asked, ["insights.example.com"])                          # one lookup, checked
        self.assertEqual(connected, [("93.184.216.34", 443)])                      # and connected to, only
        self.assertEqual(caught.exception.verdict, "refused")
        # the name's later answer is never asked: a private one could not be reached through it
        self.assertEqual(next(answers), ["169.254.169.254"])


if __name__ == "__main__":
    unittest.main()
