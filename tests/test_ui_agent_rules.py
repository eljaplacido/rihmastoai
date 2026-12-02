"""The coding agents' context and who did what in a real browser (FR-AGR1-AC-9; the owner's FB-0014 for AI tools,
Context, Agent sessions, Agent operations and Who acted).

A fixture home holds two projects adopted from small repositories: one whose CLAUDE.md and AGENTS.md tell agents
different test commands and which Rihmasto has no record of, with Cursor working on it; one with only AGENTS.md, where
Claude Code works and reads none of it. A developer opens the first project's AI tools: the area's tiles, every agent
a row, a count opening the files behind it with why that agent reads them, the drift with its change. The missing
record says so and Rihma's fix, confirmed once and signed, records it: the tile is ok after. Agent operations compares
both projects; the Context view says what the coding agents are given; Agent sessions links each session into its
Swarm lane; Who acted lists the people and agents, a row opening its records and a record its trail. Checked at 1440
and 390 pixels: nothing scrolls sideways, every control has a name, no console error, failed request or CSP violation.

Skipped when Chrome or git is not installed (``RIHMA_CHROME`` names another browser binary).
"""

import contextlib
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

from test_agent_rules import FILES, adopted, sessions  # noqa: E402
from test_ui_drive import Browser, QuietRunner, find_chrome  # noqa: E402

from cockpit.server import make_server  # noqa: E402
from kernel import agent_rules, agent_rules_score  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

PERSON = "Aino Virtanen"
FITS = "document.documentElement.scrollWidth <= window.innerWidth"
NAMED = ("(() => { const bad = []; document.querySelectorAll('#main button, #main a[href], #main summary,"
         " #td-drawer[open] button, #td-drawer[open] a[href]').forEach((el) => {"
         " if (!el.getClientRects().length) return;"
         " const name = el.getAttribute('aria-label') || el.textContent.trim() || el.title;"
         " if (!name) bad.push(el.outerHTML.slice(0, 90)); }); return bad; })()")
DRAWER = ("(() => { const d = document.querySelector('#td-drawer[open]'); return d && !d.innerText.includes('Reading the records')"
          " ? d.innerText : ''; })()")
CURSOR = {"harness": "cursor", "id": "ws-1234abcd", "lane": "cursor:ws-1234a", "active": True,
          "last_active_at": "2026-11-30T10:00:00Z", "title": "styling the form"}
CLAUDE = {"harness": "claude-code", "id": "abcdef1234", "lane": "claude-code:abcdef12", "active": False,
          "last_active_at": "2026-11-30T09:00:00Z", "title": "translating the dialect"}


class AgentRulesUiTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.chrome = find_chrome()
        if cls.chrome is None or shutil.which("git") is None:
            raise unittest.SkipTest("Chrome or git is not installed (RIHMA_CHROME names another browser binary)")
        cls.tmp = Path(tempfile.mkdtemp(prefix="rihma-agr-ui-")).resolve()
        cls.lanes_env = os.environ.get("GF_LANES")
        os.environ["GF_LANES"] = str(cls.tmp / "lanes")
        cls.factory = Factory(cls.tmp / "home", clock=FixedClock())
        cls.p, _ = adopted(cls, FILES, title="Loans desk")
        cls.p.path(agent_rules.FILE).unlink(missing_ok=True)       # no record yet, as on 7 of 22 real projects
        cls.q, _ = adopted(cls, {"AGENTS.md": "# Dialect\n\nRun `make check`.\n", "a.py": "x = 1\n"}, title="Dialect")
        from kernel import modules

        modules.set_modules(cls.p, person=PERSON, persona="developer", enable=["agentobs"])   # its Agent sessions view
        by = {cls.p.pid: [CURSOR], cls.q.pid: [CLAUDE]}
        cls.patch = mock.patch("kernel.agent_sessions.sessions", side_effect=lambda project, **_: sessions(by.get(project.pid, [])))
        cls.patch.start()
        agent_rules.clear_cache()
        agent_rules_score.forget()
        cls.server, cls.bootstrap = make_server(cls.factory, 0, runner=QuietRunner())
        cls.thread = threading.Thread(target=cls.server.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True)
        cls.thread.start()
        cls.shots = Path(os.environ["RIHMA_UI_SHOTS"]) if os.environ.get("RIHMA_UI_SHOTS") else None

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(5)
        cls.patch.stop()
        if cls.lanes_env is None:
            os.environ.pop("GF_LANES", None)
        else:
            os.environ["GF_LANES"] = cls.lanes_env
        with contextlib.suppress(OSError):
            shutil.rmtree(cls.tmp, ignore_errors=True)

    def setUp(self):
        self.browser = Browser(self.chrome, self.tmp / "chrome-data")
        self.addCleanup(self.browser.close)
        self.browser.shots = self.shots

    def check(self, where: str) -> None:
        b = self.browser
        b.eval("1")
        time.sleep(0.3)
        self.assertEqual(b.problems, [], f"console errors or failed requests during {where}")
        self.assertEqual(b.violations(), [], f"CSP violations during {where}")
        self.assertTrue(b.eval(FITS), f"{where} scrolls sideways")
        self.assertEqual(b.eval(NAMED), [], f"{where}: a control without a name")
        if self.shots:
            self.shots.mkdir(parents=True, exist_ok=True)
            b.screenshot(self.shots / f"agr-{where.replace(' ', '-')}.png")

    def width(self, px: int) -> None:
        self.browser.cmd("Emulation.setDeviceMetricsOverride", {"width": px, "height": 900 if px > 500 else 800,
                                                                "deviceScaleFactor": 1, "mobile": px < 500})
        time.sleep(0.3)

    def go(self, route: str, ready: str, what: str) -> None:
        self.browser.cmd("Page.navigate", {"url": f"{self.server.origin}/{route}"})
        self.browser.wait(ready, what)

    def drawer(self, what: str) -> str:
        return self.browser.wait(DRAWER, what)

    def close_drawer(self) -> None:
        """Close the drawer and let its close event settle before the next one opens (as a person's next click)."""
        self.browser.eval("document.querySelector('#td-drawer').close()")
        self.browser.wait("!document.querySelector('#td-drawer[open]')", "the drawer closed")
        time.sleep(0.4)

    def aitools(self) -> None:
        self.go(f"#/p/{self.p.pid}/aitools", "!!document.querySelector('.agr-tbl tr[data-agent=\"cursor\"]') && "
                "document.querySelectorAll('.agr .nvs-tile').length === 4", "the agents' rules and the tiles")

    def test_FR_AGR1_AC_9_populated_per_project_a_row_drills_a_missing_record_says_how_and_the_fix_works(self):
        b = self.browser
        b.cmd("Page.navigate", {"url": f"{self.server.origin}/#k={self.bootstrap}"})
        b.wait("!document.documentElement.classList.contains('signed-out') && !!document.querySelector('#person-chip')",
               "the signed-in cockpit")
        b.click("#person-chip", what="the person chip")
        b.type("#person", PERSON)
        b.click('label[for="pp-developer"]', what="the developer persona")
        b.click("#pp-done", what="Done")

        # the project's AI tools: one sentence, the tiles, every agent a row, Cursor working first
        self.aitools()
        lede = b.eval("document.querySelector('.agr-lede').innerText")
        self.assertIn("Cursor worked here", lede)
        self.assertIn("Record the rules", lede)
        agents = b.eval("Array.from(document.querySelectorAll('.agr-tbl tbody tr')).map((r) => r.dataset.agent)")
        self.assertEqual(agents[0], "cursor")
        self.assertIn("claude-code", agents)
        self.assertIn("two test commands", b.eval("document.querySelector('[data-id=\"agr-drift\"]').innerText"))
        self.check("the AI tools view 1440")

        # a count opens the files behind it, each with why that agent reads it
        b.click('[data-key="agr-n:cursor:instructions"]', what="Cursor's rule files")
        text = self.drawer("Cursor's rule files")
        self.assertIn("AGENTS.md", text)
        self.assertIn("Cursor reads AGENTS.md", text)
        self.close_drawer()
        b.click('[data-key="agr-used:cursor"]', what="Cursor's sessions")
        self.assertIn("styling the form", self.drawer("Cursor's sessions"))
        self.assertTrue(b.eval("!!document.querySelector('#td-drawer a[href$=\"/swarm/cursor%3Aws-1234a\"]')"))
        self.close_drawer()

        # the missing record says so, and Rihma's fix records it, signed once
        tile = ("Array.from(document.querySelectorAll('.agr .nvs-cell')).find((x) => (x.getAttribute('aria-label') || '')"
                ".startsWith('Recorded:'))")
        self.assertEqual(b.eval(tile + ".dataset.state"), "gap")
        b.eval(tile + ".click()")
        text = self.drawer("the record's tile")
        self.assertIn("no record of the agents' rules", text)
        b.click('[data-key="td:agr-cell-fix:recorded"]', what="Fix it")
        b.wait("!!document.querySelector('[data-key=\"fx-confirm\"]')", "the fix's confirmation")
        self.assertIn(f"projects/{self.p.pid}/agent_context.json", b.eval("document.querySelector('.fx-confirm').innerText"))
        b.click('[data-key="fx-confirm"]', what="Apply")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && /applied|Recorded|done/i.test(t.textContent); })()",
               "the fix's toast")
        self.assertTrue(self.p.path(agent_rules.FILE).exists())
        self.assertEqual(self.p.read(agent_rules.FILE)["recorded"]["by"], PERSON)
        agent_rules_score.forget()
        self.aitools()
        b.wait(tile + ".dataset.state === 'ok'", "the record's tile ok now")
        b.click('[data-key="agr-record"]', what="Record them again")
        b.wait("(() => { const t = document.querySelector('#status .toast'); return t && /Recorded 4 files/.test(t.textContent); })()",
               "the record's toast")

        # the drift handed to the agent working there, signed once: then said where it stands, never offered twice
        b.click('[data-key^="agr-align:"]', what="Hand it to the agent")
        b.wait("!!document.querySelector('[data-key=\"fx-confirm\"]')", "the hand-over's confirmation")
        b.click('[data-key="fx-confirm"]', what="Apply the hand-over")
        b.wait("!!document.querySelector('[data-id=\"agr-drift\"] [data-key^=\"agr-handed:N-\"]')"
               " && !document.querySelector('[data-key^=\"agr-align:\"]')", "the drift handed to Cursor")
        self.assertIn("Handed to Cursor", b.eval("document.querySelector('[data-id=\"agr-drift\"]').innerText"))
        self.assertIn("Follow the change handed to Cursor", b.eval("document.querySelector('.agr-lede').innerText"))

        # across projects, on Agent operations: both projects, the second's agent with no rule it reads
        self.go("#/agentops", "document.querySelectorAll('[data-id=\"agr-matrix\"] .nvs-row').length === 2", "the matrix")
        gap = b.eval("Array.from(document.querySelectorAll('[data-id=\"agr-matrix\"] .nvs-cell')).filter((x) => "
                     "x.dataset.state === 'gap').map((x) => x.getAttribute('aria-label')).join(' | ')")
        self.assertIn("Dialect · Agents: Claude Code: none", gap)
        self.assertTrue(b.eval("!!document.querySelector('[data-key=\"agr-all:context.cover\"]')"))
        self.check("agent operations")

        # the Context view and Agent sessions: what the coding agents are given, their sessions into the Swarm
        self.go(f"#/p/{self.p.pid}/context", "!!document.querySelector('[data-id=\"cx-coding\"] .agr-src')", "the coding agents card")
        self.go(f"#/p/{self.p.pid}/agent_sessions", "!!document.querySelector('[data-id=\"agr-sessions\"] a[data-key^=\"agr-lane:\"]')",
                "the sessions per agent")

        # who did what: the person who adopted and recorded, a row opening its records, a record its trail
        self.go(f"#/p/{self.p.pid}/who", "!!document.querySelector('.who-row')", "who did what")
        b.click('[data-key="seg:who-window:all"], [data-key="who-window:all"]', what="All")
        b.wait(f"!!document.querySelector('[data-key=\"who:person:{PERSON}\"]')", "the person's row")
        b.click(f'[data-key="who:person:{PERSON}"]', what="the person's row")
        b.wait("!!document.querySelector('#td-drawer[open] [data-key^=\"who-rec:L-\"]')", "the person's records")
        b.eval("document.querySelector('#td-drawer[open] [data-key^=\"who-rec:L-\"]').click()")
        b.wait("(() => { const d = document.querySelector('#td-drawer[open]'); return d && d.innerText.includes('ledger.jsonl'); })()",
               "a record and its trail")
        self.check("who did what")
        self.close_drawer()

        # a phone: the same, nothing sideways
        self.width(390)
        self.aitools()
        self.check("the AI tools view 390")
        self.go(f"#/p/{self.p.pid}/who", "!!document.querySelector('.who-row')", "who did what at 390")
        self.check("who did what 390")


if __name__ == "__main__":
    unittest.main()
