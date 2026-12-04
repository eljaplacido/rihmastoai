"""FR-INS3-AC-10 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

A home with a folder feed, a feed whose folder is gone (not read now) and a push feed. Insights for all projects
shows the project's count; the project's Insights tab shows the head line, the sources and the items; a person
filters, opens an item's drawer, accepts two in one batch, dismisses one with a reason, pastes an insight, adds a
folder feed and reads it; a project with none shows the empty state. Dark at 1440 px, then light at 390 px; after
every step no console error, failed request or CSP violation, every control named, nothing wider than the screen.
No real remote: the feeds are folders under the test's temp folder. Skipped when Chrome is not installed.
"""

import json
import os
import shutil
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

import insight_import_fakes as fakes  # noqa: E402
import test_ui_shape_models as shaped  # noqa: E402  (a module: its own test class is not run from here)
from factory_fakes import isolated_routing  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import source_guard  # noqa: E402
from kernel.insight_import import collect, feeds, inbox  # noqa: E402
from kernel.store import Factory  # noqa: E402

WHO = {"person": "Dana Developer", "persona": "developer"}
DRAWER = ("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !d.innerText.includes('Reading')"
          " ? d.innerText : ''; })()")
PASTED = json.dumps({"title": "Gift cards at checkout", "text": "Shoppers ask for gift cards when they pay."})


def has(selector: str, text: str) -> str:
    return f"(document.querySelector({json.dumps(selector)}) || {{}}).textContent?.includes({json.dumps(text)})"


def key(name: str) -> str:
    return f'[data-key="{name}"]'


class InsightImportUiTest(unittest.TestCase):
    UI = shaped.ShapeModelsUiTest
    step, sign_in, theme, narrow, check = UI.step, UI.sign_in, UI.theme, UI.narrow, UI.check

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-ui-ins-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        isolated_routing(self, self.tmp)
        roots = mock.patch.dict(os.environ, {source_guard.ROOTS_ENV: str(self.tmp)})
        roots.start()
        self.addCleanup(roots.stop)
        self.factory = Factory(self.tmp / "home")
        self.shop = self.factory.new_project("Webshop", maturity="demo", mode="mixed")
        self.orders = self.factory.new_project("Orders", maturity="demo", mode="mixed")
        self.seed()
        self.server, self.bootstrap = make_server(self.factory, 0, runner=QuietRunner())
        thread = threading.Thread(target=self.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        thread.start()
        self.addCleanup(lambda: (self.server.shutdown(), self.server.server_close(), thread.join(5)))
        self.browser = Browser(self.chrome, self.tmp / "chrome")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def seed(self) -> None:
        """A folder feed with items, a feed whose folder is then removed and read again, and a push feed."""
        pid = self.shop.pid
        notes = fakes.write_notes(self.tmp / "notes")
        self.notes = feeds.add(self.factory, pid, {"kind": "folder", "label": "Notes", "path": str(notes)}, **WHO)
        gone = self.tmp / "gone"
        gone.mkdir()
        (gone / "one.md").write_text("---\ntitle: Slow search\n---\nThe search takes four seconds.\n",
                                     encoding="utf-8")
        self.gone = feeds.add(self.factory, pid, {"kind": "folder", "label": "Old notes", "path": str(gone)},
                              **WHO)["feed"]
        shutil.rmtree(gone)
        collect.read(self.factory, pid, self.gone["id"], force=True, **WHO)
        self.push = feeds.add(self.factory, pid, {"kind": "push", "label": "Research job"},
                              person="Ilkka IT", persona="it")["feed"]
        self.later = fakes.write_notes(self.tmp / "later")

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def choose(self, selector: str, value: str) -> None:
        self.browser.eval(f"(() => {{ const s = document.querySelector({json.dumps(selector)}); s.value = "
                          f"{json.dumps(value)}; s.dispatchEvent(new Event('change', {{bubbles: true}})); "
                          "return true; })()")

    def project(self) -> None:
        self.go(f"#/p/{self.shop.pid}/insights", has(key("ins-in-head"), "This project's feeds"),
                "the project's Insights from elsewhere")       # not the all-projects card still on the page

    def unvetted(self) -> list:
        return [i["id"] for i in inbox.items(self.shop, state="unvetted")]

    def tick(self, iid: str) -> None:
        self.browser.click(f'{key("ins-in-item-" + iid)} input[type="checkbox"]', what=f"choose {iid}")

    def test_FR_INS3_AC_10_insights_from_elsewhere_in_chrome_dark_wide_and_light_narrow(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("developer")
        self.theme("dark", "Dark")
        self.step("all projects, dark, 1440")
        self.go("#/insights", f"!!document.querySelector('{key('ins-in-card')}')", "Insights for all projects")
        b.wait(has(key("ins-in-card"), "Webshop"), "the project's count across projects")
        self.step("the project's card, dark, 1440")
        self.project()
        head = b.eval(f"document.querySelector('{key('ins-in-head')}').textContent")
        self.assertIn("to vet", head)
        self.assertIn("This project's feeds", head)
        for feed in (self.notes["feed"]["id"], self.gone["id"], self.push["id"]):
            b.wait(f"!!document.querySelector('{key('ins-in-feed-' + feed)}')", f"the source {feed}")
        self.assertIn("not read now", b.eval(f"document.querySelector('{key('ins-in-feed-' + self.gone['id'])}')"
                                             ".textContent").lower())
        b.click(key("ins-in-fix-" + self.gone["id"]), what="Fix on the source not read now")
        b.wait(f"document.querySelector('{key('ins-in-notread-' + self.gone['id'])}').open", "how to fix it")
        self.step("filter and the drawer, dark, 1440")
        b.click(key("ins-in-filter:dismissed"), what="Show dismissed")
        b.wait(has(key("ins-in-items"), "Nothing here"), "no dismissed items yet")
        b.click(key("ins-in-filter:unvetted"), what="Show to vet")
        ids = self.unvetted()
        self.assertGreaterEqual(len(ids), 3)
        b.click(f'{key("ins-in-item-" + ids[0])} .insin-title', what="the item's title")
        self.assertTrue(b.wait(DRAWER, "the item's drawer"))
        b.eval("document.querySelector('#td-drawer').close()")
        b.wait("!document.querySelector('#td-drawer[open]')", "the drawer closed")
        time.sleep(0.4)
        self.step("accept two in one batch, dark, 1440")
        self.tick(ids[0])
        self.tick(ids[1])
        b.wait(f"!document.querySelector('{key('ins-in-batch')}').hidden", "the batch bar")
        b.click(key("ins-in-accept"), what="Accept as changes")
        b.wait(f"!document.querySelector('{key('ins-in-item-' + ids[0])}')", "the accepted items leave To vet")
        accepted = {i["id"]: i for i in inbox.items(self.shop, state="accepted")}
        self.assertEqual(set(accepted), {ids[0], ids[1]})
        b.click(key("ins-in-filter:accepted"), what="Show accepted")
        card = accepted[ids[0]]["accepted"]["card"]
        b.wait(has(key("ins-in-item-" + ids[0]), card), "the accepted row shows its card")
        b.click(key("ins-in-filter:unvetted"), what="Show to vet")
        self.step("dismiss one with a reason, dark, 1440")
        self.tick(ids[2])
        self.choose(f'{key("ins-in-batch")} select[aria-label="Why dismiss"]', "duplicate")
        b.click(key("ins-in-dismiss"), what="Dismiss")
        b.wait(f"!document.querySelector('{key('ins-in-item-' + ids[2])}')", "the dismissed item leaves To vet")
        self.assertEqual(inbox.get(self.shop, ids[2])["dismissed"]["reason"], "duplicate")
        self.step("paste an insight, dark, 1440")
        b.click(f'{key("ins-in-paste")} summary', what="Paste an insight")
        b.type(f'{key("ins-in-paste")} textarea', PASTED)
        b.click(key("ins-in-import"), what="Import")
        b.wait(has(key("ins-in-items"), "Gift cards at checkout"), "the pasted insight, unvetted")
        self.step("add a folder feed and read it, dark, 1440")
        before = {f["id"] for f in feeds.feeds(self.shop)}
        b.click(f'{key("ins-in-addsource")} summary', what="Add a source")
        b.type(f'{key("ins-in-addsource")} input[name="label"]', "Later notes")
        b.type(f'{key("ins-in-addsource")} input[name="path"]', str(self.later))
        b.click(key("ins-in-add"), what="Add and read")
        b.wait(has(key("ins-in-feeds"), "Later notes"), "the new source")
        added = next(f["id"] for f in feeds.feeds(self.shop) if f["id"] not in before and f["kind"] == "folder")
        b.click(key("ins-in-read-" + added), what="Read now")
        b.wait(f"/read \\d{{4}}-/.test(document.querySelector('{key('ins-in-feed-' + added)}').textContent)",
               "the source, read, with its time")
        self.step("the empty state, dark, 1440")
        self.go(f"#/p/{self.orders.pid}/insights", f"!!document.querySelector('{key('ins-in-empty')}')",
                "a project with no insights from elsewhere")
        self.step("light, 390")
        self.theme("light", "Light")
        self.narrow()
        self.project()
        b.wait(f"!!document.querySelector('{key('ins-in-feed-' + self.gone['id'])}')", "the sources, narrow")
        self.step("done")
        self.assertEqual(b.problems, [])


if __name__ == "__main__":
    unittest.main()
