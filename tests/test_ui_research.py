"""External research in a real browser (FR-RSH1 AC-2, AC-4, AC-6; M-014).

A fixture home holds one project. The research sources are a loopback fixture server's Atom feed (http is allowed
only to this machine, so nothing leaves it). A developer opens the project's Insights tab:

- Read the sources now: the report says what is new with its address, its mode chip reads "Read by rule" and its
  sources list says the feed changed;
- Schedule weekly: signed, the toast names the automation, and the card then says it runs weekly;
- Sources: the platform-wide catalogue opens; as a developer it is read only (IT and the AI architect set it).

Checked at 1440 and 390 pixels: nothing sideways, every control named, no console error, failed request or CSP
violation. Skipped when Chrome is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import contextlib
import http.server
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402
from ui_square_acts import SquareActsUi  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import research_auto  # noqa: E402
from kernel import research_sources as rs  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Example"
FEED = (b'<?xml version="1.0"?><feed xmlns="http://www.w3.org/2005/Atom"><title>Example notes</title><entry>'
        b'<title>v2.0: a breaking change to tool calls</title><updated>2026-12-01T00:00:00Z</updated>'
        b'<link href="https://example.org/notes/v2.0"/></entry></feed>')


class Feed(http.server.BaseHTTPRequestHandler):
    def log_message(self, *args: object) -> None:
        pass

    def do_GET(self) -> None:   # noqa: N802
        self.send_response(200)
        self.send_header("Content-Type", "application/atom+xml")
        self.send_header("Content-Length", str(len(FEED)))
        self.end_headers()
        self.wfile.write(FEED)


class ResearchUiTest(unittest.TestCase):
    check = SquareActsUi.check
    sign_in = SquareActsUi.sign_in
    toast = SquareActsUi.toast
    phone = SquareActsUi.phone

    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None:
            raise unittest.SkipTest("Chrome is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-rsh-ui-")).resolve()
        cls.feed = http.server.ThreadingHTTPServer(("127.0.0.1", 0), Feed)
        threading.Thread(target=cls.feed.serve_forever, daemon=True).start()
        url = f"http://127.0.0.1:{cls.feed.server_address[1]}/feed"
        cls.sources = mock.patch.object(rs, "DEFAULTS", [{"id": "notes", "label": "Example notes", "url": url,
                                                          "topics": ["models_fit", "integrations_radar"],
                                                          "areas": ["tool"]}])
        cls.sources.start()
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock("2026-12-03T12:00:00Z"))
        cls.p = cls.factory.new_project("Orders", mode="assume", maturity="demo")
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        cls.feed.shutdown()
        cls.feed.server_close()
        cls.sources.stop()
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)

    def test_FR_RSH1_AC_6_read_schedule_and_the_sources_on_the_research_card(self):
        self.sign_in(persona="developer", person=PERSON)
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#/p/{self.p.pid}/insights"})
        b.wait("!!document.querySelector('[data-panel=all-figures]')", "All figures", 40)
        b.eval("(() => { const f = document.querySelector('[data-panel=all-figures]'); if (!f.open) f.open = true; })()")
        b.wait("!!document.querySelector('[data-control=\"research_run\"]')", "the research card", 40)
        self.check("the research card before a run")
        b.click('[data-control="research_run"]', what="Read the sources now")
        b.wait("!!document.querySelector('[data-key^=\"res:RES-\"]')", "the report", 40)
        text = b.eval("document.querySelector('[data-key^=\"res:RES-\"]').textContent")
        self.assertIn("Read by rule", text)
        self.assertIn("v2.0: a breaking change to tool calls", text)
        self.assertIn("https://example.org/notes/v2.0", text)
        self.check("the research card with a report")

        b.click('[data-control="research_schedule"]', what="Schedule weekly")
        self.toast("Monday")
        b.wait("!!document.querySelector('[data-key=\"res-scheduled\"]')", "runs weekly", 20)
        self.assertIsNotNone(research_auto.scheduled(self.factory, self.p.pid))

        b.click('[data-control="research_sources"]', what="Sources")
        b.wait("!!document.querySelector('[data-key=\"res-src-on:notes\"]')", "the catalogue", 20)
        self.assertTrue(b.eval("document.querySelector('[data-key=\"res-src-save\"]').disabled"),
                        "a developer reads the catalogue; IT or the AI architect set it")
        self.check("the research sources")
        self.phone("the research sources")


if __name__ == "__main__":
    unittest.main()
