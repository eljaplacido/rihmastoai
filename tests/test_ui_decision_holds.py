"""FR-QRM1, FR-PTH1 and FR-DEO1 in a real browser: a change card the project's quorum holds says 'Held: needs 1 more
approval' with Endorse in the project's Inbox; endorsed, the line goes; on Releases the Decision Evidence Object says
whether it is signed, offers the verifier to copy, the quorum to set and whether the path guard is enforced. Dark at
1440 px, light at 390 px; no console error, failed request or CSP violation. Skipped when Chrome is not installed.
Written for the integrator: run with the browser suites.
"""

import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_ui import AgentConnectUi  # noqa: E402

from kernel import path_guard, quorum  # noqa: E402
from kernel.canon import Canon  # noqa: E402


class DecisionHoldsUiTest(AgentConnectUi):
    @classmethod
    def more_world(cls) -> None:
        cls.team = mock.patch("kernel.teams.is_solo", return_value=False)       # a team: the quorum acts
        cls.team.start()
        quorum.set_policy(cls.project, required_approvals=2, person="Aino Example", persona="business_owner")
        path_guard.set_policy(cls.project, forbidden_paths=["secrets/**"], person="Aino Example", persona="developer")
        cls.cid = Canon(cls.project).card("change", "Show overdue loans first",
                                          payload={"person": "Sanna Example"})["id"]

    @classmethod
    def tearDownClass(cls):
        if getattr(cls, "team", None):
            cls.team.stop()
        super().tearDownClass()

    def test_FR_QRM1_AC_1_a_held_card_says_what_it_needs_and_the_deo_shows_signing_quorum_and_guard_dark_light(self):
        b, pid = self.browser, self.project.pid
        held = f'[data-key="{self.cid}:held"]'
        self.sign_in("business_owner")
        self.theme("dark", "Dark")
        self.step("the held card in the Inbox, with Endorse")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/inbox"})
        b.wait(f"(document.querySelector({held!r}) || {{}}).textContent?.includes('needs 1 more approval')",
               "the held line")
        b.click(f'[data-key="{self.cid}:endorse"]', what="Endorse")
        self.toast("Endorsed", "endorsed")
        self.switch_person("Mikko Example", "business_owner")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/home"})
        b.wait("!!document.querySelector('#grid')", "Home")
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/inbox"})
        b.wait(f"!!document.querySelector({held!r}) && document.querySelector({held!r}).hidden", "the held line gone")
        self.step("the Decision Evidence Object on Releases, light and narrow")
        self.theme("light", "Light")
        self.size(390, 844)
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{pid}/releases"})
        b.wait("!!document.querySelector('[data-key=\"deploy-deo\"]')", "the DEO button")
        b.click('[data-key="deploy-deo"]', what="Decision Evidence Object")
        b.wait("!!document.querySelector('[data-key=\"deo-copy-verify\"]')", "Copy the verifier")
        b.wait("(document.querySelector('[data-key=\"deo-path-guard\"]') || {}).textContent?.includes('Path guard')",
               "the path guard line")
        b.wait("!!document.querySelector('[data-key=\"quorum-set\"]')", "the quorum line")
        self.assertIn("signed", b.eval("document.querySelector('[data-key=\"deo-signing\"]').textContent").lower())
        self.fits()
        self.check()


if __name__ == "__main__":
    unittest.main()
