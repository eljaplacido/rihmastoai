"""Rihmasto tracks Gnomon's latest release (FR-TM3-AC-9): kernel/gnomon_latest.py, the doctor, the help, the scope
table, the cockpit's routes and Ask Rihma. Not measured is said with why, never a failure or a guess."""

from __future__ import annotations

import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_access import tree  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import assistant_help, doctor, gnomon_latest, scope_sources  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402

LISTING = ("abc\trefs/tags/v0.6.5\nabd\trefs/tags/v0.6.7\nabe\trefs/tags/v0.6.8\nabe\trefs/tags/v0.6.8^{}\n"
           "abf\trefs/tags/v0.7.0-rc.1\nab0\trefs/heads/main\n")
INSTALLED = {"found": True, "version": "0.6.7", "build": "npm", "command": ["gnomon"], "raw": "gnomon/0.6.7+npm"}


def offline(src: str) -> str:
    raise OSError("could not resolve host")


def released(root: Path, *tags: str) -> Path:
    """A local repository with release tags: what `git ls-remote --tags` reads, no network."""
    root.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=root, check=True)
    (root / "README.md").write_text("gnomon", encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=root, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "release"], cwd=root, check=True)
    for t in tags:
        subprocess.run(["git", "tag", t], cwd=root, check=True)
    return root


class GnomonLatestTest(FactoryTestCase):
    def test_FR_TM3_AC_9_the_latest_release_is_read_from_the_tags_kept_and_said_with_when_and_where(self):
        home = self.factory.home
        before = tree(home)
        got = gnomon_latest.latest(self.factory)                 # never read here: not measured, and nothing written
        self.assertEqual((got["version"], got["measured"]), (None, False))
        self.assertIn("Not measured", got["line"])
        self.assertEqual(tree(home), before)
        got = gnomon_latest.check(self.factory, fetch=lambda src: LISTING)
        self.assertEqual((got["version"], got["measured"], got["scope"]), ("0.6.8", True, "platform"))  # no rc
        self.assertEqual(got["source"], gnomon_latest.DEFAULT_SOURCE)
        self.assertIn("0.6.8", got["line"])
        self.assertIn(got["read_at"], got["line"])
        self.assertEqual(gnomon_latest.latest(self.factory)["version"], "0.6.8")   # kept: read without the network
        got = gnomon_latest.check(self.factory, fetch=offline)                     # offline: the last value, said
        self.assertEqual((got["version"], got["measured"]), ("0.6.8", False))
        self.assertIn("could not resolve host", got["why"])
        self.assertIn("Not measured just now", got["line"])

    def test_FR_TM3_AC_9_the_doctor_and_the_help_recommend_the_latest_read_never_below_the_floor(self):
        home = self.factory.home
        fake = [sys.executable, "-c", "print('gnomon/0.6.7+npm')"]
        rep = doctor.doctor(home, gnomon=fake, routing={}, lanes_root=self.tmp / "lanes", environ={}, harnesses=[])
        self.assertEqual(rep["gnomon"]["recommended"], doctor.RECOMMENDED_GNOMON)    # nothing read: the floor
        self.assertFalse(rep["gnomon"]["latest"]["measured"])
        gnomon_latest.check(self.factory, fetch=lambda src: LISTING)
        rep = doctor.doctor(home, gnomon=fake, routing={}, lanes_root=self.tmp / "lanes", environ={}, harnesses=[])
        self.assertEqual(rep["gnomon"]["recommended"], "0.6.8")
        self.assertFalse(rep["gnomon"]["is_recommended"])
        self.assertTrue(any("0.6.8 is recommended (the latest release, read" in w for w in rep["warnings"]),
                        rep["warnings"])
        project = self.new()
        self.assertIn("gnomon-0.6.8-linux-x64.tar.gz", str(assistant_help.verify_answer(project)))
        gnomon_latest.check(self.factory, fetch=lambda src: "x\trefs/tags/v0.6.1\n")   # older than the floor
        self.assertEqual(gnomon_latest.recommended(home, doctor.RECOMMENDED_GNOMON)[0], doctor.RECOMMENDED_GNOMON)

    def test_FR_TM3_AC_9_the_projects_that_ran_an_older_gnomon_and_the_platform_scope_are_said(self):
        old, new = self.new(title="Old runs"), self.new(title="New runs")
        old.log("gnomon_run", {"harness": "gnomon/0.6.5+v0.6.5-53f83bd"})
        new.log("gnomon_run", {"harness": "gnomon/0.6.8+npm"})
        self.assertEqual([b["project"] for b in gnomon_latest.behind(self.factory, "0.6.8")], [old.pid])
        self.assertEqual(gnomon_latest.compare("0.6.7", "0.6.8")["state"], "behind")
        self.assertEqual(gnomon_latest.compare("0.6.8", "0.6.8")["state"], "up_to_date")
        self.assertEqual(gnomon_latest.compare(None, "0.6.8")["state"], "not_measured")
        self.assertEqual(scope_sources.gnomon(self.factory, None), "default")
        with mock.patch.dict(os.environ, {gnomon_latest.SOURCE_ENV: str(self.tmp / "mirror")}):
            self.assertEqual(scope_sources.gnomon(self.factory, None), "home")
            self.assertEqual(gnomon_latest.source(self.factory.home), str(self.tmp / "mirror"))

    def test_FR_TM3_AC_9_ask_rihma_says_whether_gnomon_is_the_latest_and_the_next_step(self):
        old = self.new(title="Old runs")
        old.log("gnomon_run", {"harness": "gnomon/0.6.5+x"})
        with mock.patch("kernel.doctor.gnomon_version", return_value=INSTALLED), \
                mock.patch.object(gnomon_latest, "ls_remote", side_effect=offline):
            a = ask(self.factory, "Is Gnomon up to date?", persona="developer")
            self.assertEqual((a["by"], a["navigate"]["control"]), ("rule", "gnomon_latest_check"))
            self.assertIn("Not measured", a["answer"])                      # never read: said, never "0" or failed
            self.assertIn("Check now", str(a))
            gnomon_latest.check(self.factory, fetch=lambda src: LISTING)
            a = ask(self.factory, "is gnomon the latest release?", persona="it")
        self.assertIn("0.6.8 is the latest", a["answer"])
        self.assertIn("gnomon update", str(a))
        self.assertIn("Old runs (0.6.5)", str(a))
        self.assertIn("every project on this machine", a["answer"])


class GnomonLatestDailyTest(FactoryTestCase):
    def test_FR_TM3_AC_9_a_value_older_than_a_day_is_read_again_and_a_fresh_one_is_not(self):
        calls = []

        def fetch(src: str) -> str:
            calls.append(src)
            return LISTING

        gnomon_latest.check(self.factory, fetch=lambda src: "x\trefs/tags/v0.6.7\n")
        self.clock.advance(hours=23)
        self.assertEqual(gnomon_latest.latest(self.factory, fetch, refresh=True)["version"], "0.6.7")
        self.assertEqual(calls, [])                                         # read within the day: kept
        self.clock.advance(hours=2)
        self.assertEqual(gnomon_latest.latest(self.factory, fetch, refresh=True)["version"], "0.6.8")
        self.assertEqual(len(calls), 1)                                     # a day old: read again
        self.clock.advance(hours=30)
        got = gnomon_latest.latest(self.factory, offline, refresh=True)     # offline: tried, the last value kept
        self.assertEqual((got["version"], got["measured"]), ("0.6.8", False))
        self.clock.advance(minutes=30)
        gnomon_latest.latest(self.factory, fetch, refresh=True)
        self.assertEqual(len(calls), 1)                                     # tried within the hour: not again yet
        self.assertEqual(gnomon_latest.latest(self.factory, fetch)["version"], "0.6.8")   # no refresh: no read
        self.assertEqual(len(calls), 1)

    def test_FR_TM3_AC_9_ask_rihma_reads_a_stale_latest_and_never_promises_a_check_that_does_not_run(self):
        with mock.patch("kernel.doctor.gnomon_version", return_value=INSTALLED), \
                mock.patch.object(gnomon_latest, "ls_remote", return_value="x\trefs/tags/v0.6.7\n") as read:
            a = ask(self.factory, "Is Gnomon up to date?", persona="developer")
        read.assert_called_once()
        self.assertIn("0.6.7 is the latest", a["answer"])
        self.assertNotIn("within a day", str(a))
        self.assertIn("read again when", str(a["steps"]))


class GnomonLatestRoutesTest(CockpitTestCase):
    def test_FR_TM3_AC_9_the_cockpit_reads_the_kept_value_and_check_now_reads_the_tags_again(self):
        src = released(self.tmp / "gnomon-releases", "v0.6.7", "v0.6.9", "v0.7.0-beta.1")
        self.enterContext(mock.patch.dict(os.environ, {gnomon_latest.SOURCE_ENV: str(src)}))
        self.enterContext(mock.patch("kernel.doctor.gnomon_version", return_value=INSTALLED))
        status, got, _ = self.call("GET", "/api/gnomon/latest")      # never read here: read now, unasked
        self.assertEqual((status, got["latest"]["measured"], got["latest"]["version"]), (200, True, "0.6.9"))
        self.assertEqual(got["compare"]["state"], "behind")
        released(self.tmp / "newer", "v0.7.1")
        self.enterContext(mock.patch.dict(os.environ, {gnomon_latest.SOURCE_ENV: str(self.tmp / "newer")}))
        self.assertEqual(self.call("GET", "/api/gnomon/latest")[1]["latest"]["version"], "0.6.9")   # read today
        status, got, _ = self.call("POST", "/api/gnomon/latest/check", {})
        self.assertEqual((status, got["latest"]["version"]), (200, "0.7.1"), got)       # Check now reads again
        self.enterContext(mock.patch.dict(os.environ, {gnomon_latest.SOURCE_ENV: str(src)}))
        status, got, _ = self.call("POST", "/api/gnomon/latest/check", {})
        self.assertEqual(status, 200, got)
        self.assertEqual((got["latest"]["version"], got["installed"], got["compare"]["state"], got["scope"]),
                         ("0.6.9", "0.6.7", "behind", "platform"))
        self.assertEqual(self.call("GET", "/api/gnomon/latest")[1]["latest"]["version"], "0.6.9")


if __name__ == "__main__":
    unittest.main()
