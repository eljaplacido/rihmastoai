"""A home with an attached repository whose secret scan found a key-shaped value in a fixtures folder, for the Health
acts browser tests (FR-HLT2): rotations, paths left out, Open in IDE, the CI repository, imported results, the
timeline, checks as one job and the hand-off. Not a test module itself (tests/ui_w4_base.py starts the cockpit and
Chrome; nothing reaches GitHub: the GitHub command line is a fake runner)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from console_fakes import PERSON, attached, git_repo  # noqa: E402
from ui_w4_base import W4UiCase, q  # noqa: E402,F401  (q: the tests quote with it)

from kernel.checks import store as cstore  # noqa: E402

PLANTED = "AKIA" + "QWERTYUIOPASDF12"   # built at run time, so no key-shaped literal ships
WHO = {"person": PERSON, "persona": "developer"}
DRAWER = "#td-drawer"


def fake_gh(args, values):
    """The GitHub command line, answering one repository with the project's name (nothing reaches GitHub)."""
    if args[:2] == ["api", "user/orgs"]:
        return {"code": 0, "out": "", "err": "", "verdict": "ok"}
    rows = [{"nameWithOwner": "example/shop", "name": "shop", "isArchived": False}]
    return {"code": 0, "out": json.dumps(rows), "err": "", "verdict": "ok"}


class HealthActsUiCase(W4UiCase):
    PREFIX = "rihma-ui-hlt2-"

    def fill(self) -> None:
        repo = git_repo(self.tmp / "shop", {"README.md": "# Shop\n", "src/app.py": "print('hi')\n",
                                            "fixtures/keys.py": f'\n\nAWS_KEY_ID = "{PLANTED}"\n'})
        self.shop = attached(self.factory, repo, "Shop")
        for key in ("secrets", "ci"):
            cstore.enable(self.shop, key, **WHO)
        cstore.run(self.shop, "secrets", **WHO)

    def explain(self, key: str, ready: str, what: str) -> None:
        self.open(f"#/p/{self.shop.pid}/checks?explain={key}", f"!!document.querySelector('{DRAWER} {ready}')", what)

    def press(self, selector: str, what: str) -> None:
        self.browser.click(f"{DRAWER} {selector}", what=what)
