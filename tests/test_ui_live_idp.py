"""The identity test's browser part, live (FR-LIVE1-AC-2; docs/acceptance.md, L7, step 4).

Each test user signs in through oauth2-proxy and Keycloak's own sign-in page, and the cockpit's header says
"enforced: signed in as" their name; dark at 1440 px and light at 390 px, nothing sideways. It runs only when
tests/test_live_idp.py's gate lets it (``RIHMA_LIVE_IDP=1``, every address on loopback, tools/live_acid.py has started
the services) and the users' passwords are in ``RIHMA_LIVE_PASSWORD_<USER>``; otherwise it is skipped with why.

Written for the integrator; skipped when Chrome is not installed.
"""

import os
import shutil
import sys
import tempfile
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from test_live_idp import live_idp  # noqa: E402
from test_ui_drive import Browser, find_chrome  # noqa: E402

CFG, WHY = live_idp()
FITS = "document.documentElement.scrollWidth <= window.innerWidth"


@unittest.skipIf(CFG is None, WHY)
class LiveIdpUiTest(unittest.TestCase):
    def setUp(self):
        chrome = find_chrome()
        if chrome is None:
            self.skipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-live-idp-ui-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.chrome = chrome

    def sign_in(self, user: str) -> Browser:
        var = "RIHMA_LIVE_PASSWORD_" + user.upper().replace("-", "_")
        if not os.environ.get(var):
            self.skipTest(f"{var} names {user}'s password")
        b = Browser(self.chrome, self.tmp / f"chrome-{user}")
        self.addCleanup(b.close)
        b.cmd("Page.navigate", {"url": CFG["RIHMA_LIVE_PROXY"] + "/"})
        b.wait("!!document.querySelector('#username')", "Keycloak's sign-in page", 60)
        b.type("#username", user)
        b.type("#password", os.environ[var])
        b.click("#kc-login", what="Sign in")
        b.wait("document.body.innerText.includes('enforced: signed in as')", "the enforced header", 60)
        return b

    def test_FR_LIVE1_AC_2_each_user_sees_enforced_signed_in_as_dark_wide_and_light_narrow(self):
        for user in ("test-owner", "test-it", "test-dev"):
            b = self.sign_in(user)
            b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "dark"}]})
            b.cmd("Emulation.setDeviceMetricsOverride", {"width": 1440, "height": 1000, "deviceScaleFactor": 1,
                                                         "mobile": False})
            time.sleep(0.3)
            self.assertTrue(b.eval(FITS), f"{user}: sideways at 1440")
            b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "light"}]})
            b.cmd("Emulation.setDeviceMetricsOverride", {"width": 390, "height": 800, "deviceScaleFactor": 1,
                                                         "mobile": True})
            time.sleep(0.3)
            self.assertTrue(b.eval(FITS), f"{user}: sideways at 390")
            self.assertIn("enforced: signed in as", b.eval("document.body.innerText"))


if __name__ == "__main__":
    unittest.main()
