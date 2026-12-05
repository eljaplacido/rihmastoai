"""FR-CLD1 and FR-CLD2 in a real browser (headless Chrome over the DevTools protocol): the Cloud agents view.

A Webshop project attached to a working copy whose origin holds agents' commits and a pushed agent branch
(tests/cloud_fixture.py), with a fake gh in the server's own process answering four pull requests: a Copilot draft, a
pull request co-authored by Claude whose CI failed, one by Codex waiting for review, one merged. The view shows each
output with the rule that named its agent and whether it is certain or inferred, the counts the kernel gives, and a
row opens the drawer with its trail; a reply through the composer says first where it goes and is filed; a project
identity added shows under This project; the Review's item is marked Seen; the Swarm shows the cloud band. With gh
signed out, a second project says pull requests are not measured, with Test connection. Dark at 1440 px, light at
390 px; after every step no console error, failed request or CSP violation, every control named, nothing wider than
the screen. Skipped when Chrome is not installed.

Run alone: ``python -m unittest tests.test_ui_cloud_agents``.
"""

import contextlib
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import cloud_fixture as cf  # noqa: E402
import test_hitl_ui  # noqa: E402  (its helpers; imported as a module so its own test is not run twice)
from test_ui_drive import QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import adopt_origin, cloud_agents, cloud_follow, gh_run, review  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

OWNER = {"person": "Dana Example", "persona": "developer"}


class CloudAgentsUiTest(test_hitl_ui.LoopUiTest):
    test_FR_HITL1_AC_8_one_asks_gives_a_link_and_the_person_outside_answers_dark_light_wide_narrow = None

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-cloud-")).resolve()
        cls.env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(cls.tmp / "person")})
        cls.env.start()
        repo = cf.repos(cls.tmp / "src")
        cls.gh = cf.FakeGh(cf.four_prs(repo["shas"]))
        cls.gh_patch = mock.patch.dict(gh_run.RUNNER, {"gh": cls.gh})
        cls.gh_patch.start()
        cls.no_refresh = mock.patch.object(adopt_origin, "refresh", lambda *a, **k: None)
        cls.no_refresh.start()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock("2026-11-22T12:00:00Z"))   # the fixture's day
        cls.project = cf.attach(cls.factory.new_project("Webshop", mode="assume", maturity="demo"), repo["wc"])
        cls.other = cf.attach(cls.factory.new_project("Orders", mode="assume", maturity="demo"), repo["wc"])
        cloud_follow.follow(cls.project, **OWNER)
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "server", None):
            cls.server.shutdown()
            cls.server.server_close()
            cls.thread.join(5)
        for p in ("env", "gh_patch", "no_refresh"):
            if getattr(cls, p, None):
                getattr(cls, p).stop()
        cloud_agents.clear_cache()
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        super().setUp()
        self.bootstrap = self.server.issue_link(600)      # each test signs in with its own one-use link

    def as_developer(self) -> None:
        """The persona becomes developer: who may say who counts as an agent for a project (a business owner may
        not, and is told who may)."""
        b = self.browser
        b.click("#person-chip", what="the person chip")
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done in the person menu")
        b.wait("(document.querySelector('#person-chip') || {}).textContent.includes('Developer')", "the developer")

    def open_cloud(self, pid: str, ready: str) -> None:
        cloud_agents.clear_cache()
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/cloud"})
        self.browser.wait(ready, "the Cloud agents view")

    def test_FR_CLD1_AC_9_outputs_with_their_rule_counts_drawer_and_not_measured_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("each output with its agent, rule and confidence, dark and wide")
        self.open_cloud(pid, "!!document.querySelector('[data-key=\"cl-open:pr-14\"]')")
        view = cloud_agents.view(self.project, "24h")
        row14 = b.eval("document.querySelector('.cl-row[data-id=\"pr-14\"]').textContent")
        self.assertIn("Waits for your review", row14)
        self.assertIn("its session link", row14)
        branch = b.eval("document.querySelector('.cl-row[data-id=\"branch-claude/fix-login\"]').textContent")
        self.assertIn("(inferred)", branch)
        kpis = b.eval("document.querySelector('.cl-kpis').textContent")
        self.assertIn(f"{view['kpis']['waiting_on_you']}wait on you", kpis)
        self.assertIn(f"{view['kpis']['ci_failing']}failed CI", kpis)
        self.assertEqual(b.eval("document.querySelector('.cl-row[data-id=\"pr-14\"] a[target=\"_blank\"]').rel"),
                         "noopener noreferrer")
        needs = b.eval("document.querySelector('[data-control=\"cloud_waiting\"]').textContent")
        self.assertIn("PR #14", needs)                                          # Needs you: your turn first
        self.assertTrue(b.eval("!!document.querySelector('.cl-need[data-id=\"pr-14\"] [data-key=\"cl-seen:pr-14\"]')"))
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"cl-ask\"]')"))
        b.wait("!!document.querySelector('[data-key=\"cl-schedule\"]')", "Follow every 15 minutes (nothing follows yet)")
        self.fits()
        self.step("a row opens the drawer with its trail")
        b.click('[data-key="cl-open:pr-14"]', what="PR #14")
        b.wait("(document.querySelector('#td-drawer') || {}).textContent?.includes('cloud output seen')",
               "the trail in the drawer")
        b.click('[data-key="td:close"]', what="Close")
        self.step("gh signed out: the second project says not measured, with Test connection, light and narrow")
        self.gh.signed_in = False
        self.theme("light", "Light")
        self.size(390, 844)
        self.open_cloud(self.other.pid, "!!document.querySelector('[data-key=\"cl-fix:reach\"]')")
        said = b.eval("document.querySelector('.cl-view').textContent")
        self.assertIn("Pull requests not measured", said)
        self.assertIn("not measured", b.eval("document.querySelector('.cl-kpis').textContent"))
        self.fits()
        self.gh.signed_in = True
        self.check()

    def test_FR_CLD2_AC_9_reply_identity_review_seen_and_the_swarm_band_dark_light_wide_narrow(self):
        b, pid = self.browser, self.project.pid
        self.step("sign in")
        self.sign_in()
        self.theme("dark", "Dark")
        self.step("reply to the agent on PR #14: the preview says where it goes, then the row is the agent's turn")
        self.open_cloud(pid, "!!document.querySelector('[data-key=\"cl-reply:pr-14\"]')")
        self.assertIn("Your turn", b.eval("document.querySelector('.cl-row[data-id=\"pr-14\"]').textContent"))
        b.click('[data-key="cl-reply:pr-14"]', what="Reply to the agent")
        b.wait("(document.querySelector('.cl-reply') || {}).textContent?.includes('posted as a comment on PR #14 as "
               "dana-example')", "where the reply goes")
        b.type('[data-key="cl-reply-text"]', "Please name the export column")
        b.click('[data-key="cl-reply-send"]', what="Send the reply")
        b.wait("(document.querySelector('#status') || {}).textContent.includes('your reply is posted on PR #14')",
               "the reply posted")                    # said under the open drawer, which stays on top of it
        self.assertEqual(len(self.gh.of("pr comment")), 1)
        b.wait("(document.querySelector('.cl-row[data-id=\"pr-14\"]') || {}).textContent?.includes(\"The agent's turn\")",
               "the row turned to the agent's turn")
        self.assertFalse(b.eval("!!document.querySelector('.cl-need[data-id=\"pr-14\"]')"))   # no longer needs you
        b.click('[data-key="td:close"]', what="Close")
        self.step("a project identity shows under This project")
        self.as_developer()
        b.type('[data-key="cl-id-name"]', "labelled")
        self.choose('[data-key="cl-id-key"]', "labels")
        b.type('[data-key="cl-id-value"]', "ai-generated")
        b.click('[data-key="cl-id-add"]', what="Count it as an agent")
        self.toast("counts as an agent for this project", "the identity added")
        b.wait("(document.querySelector('[data-id=\"project:labelled\"]') || {}).textContent?.includes('ai-generated')",
               "the identity under This project")
        self.fits()
        self.step("the Review's From agents: Seen")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/review"})
        listed = review.review(self.factory, person="Dana Example", persona="developer")
        iid = next(i["id"] for g in listed["groups"] for i in g["items"] if i["kind"].startswith("cloud_"))
        b.wait(f"!!document.querySelector('.rv-row[data-id=\"{iid}\"]')", "a cloud agent's item on the Review")
        b.click(f'.rv-row[data-id="{iid}"] [data-key^="rv:reviewed:"]', what="Seen")
        b.wait(f"!!document.querySelector('.rv-row.done[data-id=\"{iid}\"]')", "the item reviewed")
        self.step("the Swarm shows the cloud band, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/swarm"})
        b.wait("!!document.querySelector('.tl-track[data-row^=\"cloud:\"]')", "a cloud lane on the Swarm")
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
