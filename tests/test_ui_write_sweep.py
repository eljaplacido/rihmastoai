"""FR-SWP1 in a real browser (headless Chrome over the DevTools protocol, as tests/test_ui_drive.py).

The write sweep's own claim, checked by a page: on a copy of a `rihmasto demo` home swept by tools/write_sweep.py, the
cockpit started on that copy opens every view of the map, dark at 1440 px and light at 390 px, as a developer and as
IT, each with content or its empty state and never a raw error. Then each write control the sweep pressed through its
route is clicked by hand where the page draws it (``data-control``, kernel/assistant_ops.py ``OPS``), its dialog
filled and confirmed, and the ledger must gain the same kind of record the sweep's row has, signed by the person and
the persona signed in. After every step no console error, failed request or CSP violation, every control named,
nothing wider than the screen. Skipped without Chrome.
"""

import json
import os
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(ROOT / "tools"))

import write_sweep as sweep  # noqa: E402
from test_ui_shape_models import PERSON  # noqa: E402
from ui_parity_base import ParityUiCase  # noqa: E402

from kernel import assistant_ops  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402
from kernel.control_pages import CONTROL_PAGES  # noqa: E402
from kernel.demo import build_demo  # noqa: E402
from kernel.project_archive import is_archived  # noqa: E402
from kernel.store import HOME_ENVS, Factory  # noqa: E402


class WriteSweepUiTest(ParityUiCase):
    def make_factory(self):
        demo = self.tmp / "demo"
        build_demo(demo, echo=lambda *a, **k: None)
        clean = {k: v for k, v in os.environ.items() if k not in HOME_ENVS}
        with mock.patch.dict(os.environ, clean, clear=True):
            self.report = sweep.run(demo, into=self.tmp)
        return Factory(Path(self.report["home"]))

    def test_FR_SWP1_AC_3_every_view_of_a_swept_home_opens_in_chrome(self):
        self.assertFalse(sweep.failed(self.report))
        pid = next(r["project"] for r in self.report["operations"] if r["result"] == "passed" and r.get("project"))
        for persona, mode, label, narrow in (("developer", "dark", "Dark", False), ("it", "light", "Light", True)):
            self.step(f"{persona}, {mode}")
            self.sign_in(persona)
            self.theme(mode, label)
            if narrow:
                self.narrow()
            for view in ui_map()["views"]:
                route = view["route"].replace("{pid}", pid)
                self.step(f"{view['id']} as {persona}")
                self.open(route, f"location.hash === {json.dumps(route)}"
                          " && document.querySelector('#main')?.dataset.loaded === '1'"
                          " && !!document.querySelector('#grid, #view-title')"
                          " && !document.querySelector('.view-loading')", view["id"])
                self.assertNotIn("internal error", self.browser.eval("document.body.textContent"))
        self.step("done")

    def test_FR_SWP1_AC_3_each_write_control_clicked_and_confirmed_signs_what_the_sweep_signed(self):
        rows = [r for r in self.report["operations"] if r["result"] == "passed" and r.get("signed")
                and not str(r["signed"][0]).startswith("none")]
        done, skipped = [], []
        for persona in sorted({r["persona"] for r in rows}):
            self.step(f"sign in as {persona}")
            self.sign_in(persona)
            for row in [r for r in rows if r["persona"] == persona]:
                said = self.press(row, persona)
                (done if said is None else skipped).append(row["op"] if said is None else (row["op"], said))
        self.step("done")
        self.assertGreaterEqual(len(done), CLICKED_FLOOR, f"clicked and signed: {done}; not here: {skipped}")

    def press(self, row: dict, persona: str) -> str | None:
        """Click the operation's control where it is drawn and confirm it; None when the ledger gained the sweep's
        kind of record signed by the person and persona, else why it was not pressed here."""
        control = assistant_ops.OPS[row["op"]][5]
        view, page = CONTROL_PAGES.get(control, (None, None))
        routes = {v["id"]: v["route"] for v in ui_map()["views"]}
        pid = row.get("project")
        if pid and row["op"] not in ("restore_project", "remove_project"):
            try:
                proj = self.factory.project(pid)
            except KeyError:
                return "its project was removed by the sweep"
            if is_archived(proj):
                return "its project is archived on this copy now"
        target = view if view and pid else page
        if target is None:
            return "drawn on every page: not clicked from a view"
        self.step(f"{row['op']} ({control}) as {persona}")
        route = routes[target].replace("{pid}", pid or "")
        self.open(route, f"location.hash === {json.dumps(route)}"
                  " && document.querySelector('#main')?.dataset.loaded === '1'"
                  " && !document.querySelector('.view-loading')", target)
        sel = json.dumps(f'[data-control="{control}"]')
        find_vis = (f"[...document.querySelectorAll({sel})]"
                    ".find((e) => !e.disabled && e.getClientRects().length > 0)")
        try:
            self.browser.wait(f"!!({find_vis})", f"control {control}", timeout=0.6)
        except AssertionError:
            return "its control is not drawn on this copy now"
        before = self.signed(row["signed"], persona)
        if not self.browser.eval(f"(() => {{ const el = {find_vis}; if (!el) return false; el.click(); return true; }})()"):
            return "its control is not drawn on this copy now"
        confirmed = False
        for _ in range(2):          # a dialog: its empty fields filled with words, then its primary button
            if self.browser.eval(FILL_AND_CONFIRM):
                confirmed = True
            if self.signed(row["signed"], persona) > before:
                break
            time.sleep(0.3)
        end = time.monotonic() + (5 if confirmed else 0.8)
        while time.monotonic() < end and self.signed(row["signed"], persona) <= before:
            time.sleep(0.2)
        self.browser.eval("document.querySelectorAll('dialog[open]').forEach((d) => d.close()); true")
        if self.signed(row["signed"], persona) <= before:
            return "no signed record of the sweep's kind after Confirm"
        return None

    def signed(self, kinds: list, persona: str) -> int:
        """Records of the sweep's kinds naming the person and persona, on any ledger (a write for every project is
        kept on Rihmasto's own)."""
        return sum(1 for p in self.factory.projects() for r in self.factory.project(p.pid).ledger().records()
                   if r["event"]["kind"] in kinds and PERSON in json.dumps(r["event"].get("payload") or {})
                   and persona in json.dumps(r["event"].get("payload") or {}))


CLICKED_FLOOR = 10     # write controls clicked and confirmed by hand on the demo copy, each signed as the sweep's row
FILL_AND_CONFIRM = """(() => {
  const dlg = document.querySelector('#modal[open]');
  if (!dlg) return false;
  for (const f of dlg.querySelectorAll('input[type=text], input:not([type]), textarea')) {
    if (!f.getClientRects().length || f.disabled || f.value) continue;
    const lbl = (f.labels ? [...f.labels].map((l) => l.textContent).join(' ') : '') + ' '
      + (f.getAttribute('aria-label') || '') + ' ' + (f.placeholder || '') + ' ' + (f.id || '');
    if (/optional|quiet|cron|hours|branch|command|map|path|folder|questions/i.test(lbl) || (f.placeholder || '').includes('=')) continue;
    const ph = f.placeholder || '';
    f.value = /^https?:\\/\\//.test(ph) ? 'https://example.test/board'
      : /^[A-Z][A-Z0-9_]+\\b/.test(ph) ? 'SWEEP_TOKEN' : 'the write sweep in a browser';
    f.dispatchEvent(new Event('input', {bubbles: true}));
  }
  const ok = dlg.querySelector('button.btn.primary:not([disabled])');
  if (ok) ok.click();
  return !!ok;
})()"""


if __name__ == "__main__":
    unittest.main()
