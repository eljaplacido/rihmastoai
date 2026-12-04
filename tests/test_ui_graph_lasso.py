"""A selection on the Knowledge graph's map, formalized, in a real browser (FR-GRV2-AC-9, M-227;
cockpit/static/graph_lasso.js, graph_formalize.js, graph_map.js).

On a game-shaped project (tests/graph_map_fixture.py) a product owner opens the map grouped by area. Shift and drag
over the three rules of apps/game/data selects the nodes inside the rectangle: the selection bar says how many;
Shift and click takes one out and puts it back; Formalize opens the group dialog; Make an epic posts the project's
own rules (native_refs) and says what the epic holds. Space toggles the focused node and Escape clears. The
rectangle and the bar carry no style attribute (the CSP). Dark and light at 1440 and 390 pixels; no console error,
failed request or CSP violation at any step.

Not run by the builder: the integrator runs it (tests/ui_context_graph_base.py).
"""

import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from graph_map_fixture import rich  # noqa: E402
from ui_context_graph_base import UiCase  # noqa: E402

from kernel import epics  # noqa: E402

RULES = ("rule:bow.draw", "rule:ford.cross", "rule:ford.wade")
BAR = "#graph .gv-selbar"
COUNT = f"(document.querySelector('{BAR} .gv-sel-n') || {{textContent: ''}}).textContent"
PICKED = "[...document.querySelectorAll('#graph .gv-n.picked')].map((g) => g.dataset.id).sort()"


class LassoUiTest(UiCase):
    folder = "rihma-ui-lasso-"

    @classmethod
    def build(cls):
        cls.game = rich(cls.case)

    def open(self):
        self.go(f"#/p/{self.game.pid}/graph?cluster=area",
                "!!document.querySelector('#graph[data-drawn] .gv-map .gv-n')", "the map grouped by area")
        self.browser.eval("document.querySelector('#graph').scrollIntoView({block: 'center'}); true")
        self.browser.wait("new Promise((r) => requestAnimationFrame(() => requestAnimationFrame(() => r(true))))",
                          "the map fitted")

    def mouse(self, kind: str, x: float, y: float, shift: bool = True) -> None:
        self.browser.cmd("Input.dispatchMouseEvent", {"type": kind, "x": x, "y": y, "button": "left", "clickCount": 1,
                                                      "buttons": 1 if kind != "mouseReleased" else 0,
                                                      "modifiers": 8 if shift else 0})

    def centre(self, nid: str) -> tuple[float, float]:
        x, y = self.browser.eval(
            f"(() => {{ const g = document.querySelector('#graph .gv-n[data-id=\"{nid}\"]');"
            " const r = (g.querySelector('circle, rect, polygon, path') || g).getBoundingClientRect();"
            " return [r.x + r.width / 2, r.y + r.height / 2]; })()")
        return x, y

    def drag_over(self, ids: tuple[str, ...]) -> list:
        """Shift and drag a rectangle around the nodes; the ids whose centres fall inside it, as the page sees them."""
        pts = [self.centre(i) for i in ids]
        x0, y0 = min(p[0] for p in pts) - 10, min(p[1] for p in pts) - 10
        x1, y1 = max(p[0] for p in pts) + 10, max(p[1] for p in pts) + 10
        inside = self.browser.eval(
            f"[...document.querySelectorAll('#graph .gv-n:not(.gv-bub):not(.gv-ghost)')].filter((g) => {{"
            " const r = (g.querySelector('circle, rect, polygon, path') || g).getBoundingClientRect();"
            " const x = r.x + r.width / 2; const y = r.y + r.height / 2;"
            f" return x >= {x0} && x <= {x1} && y >= {y0} && y <= {y1}; }}).map((g) => g.dataset.id).sort()")
        self.mouse("mousePressed", x0, y0)
        for k in range(1, 6):
            self.mouse("mouseMoved", x0 + (x1 - x0) * k / 5, y0 + (y1 - y0) * k / 5)
        self.mouse("mouseReleased", x1, y1)
        return inside

    def shift_click(self, nid: str) -> None:
        x, y = self.centre(nid)
        self.mouse("mousePressed", x, y)
        self.mouse("mouseReleased", x, y)

    def test_FR_GRV2_AC_9_shift_drag_selects_formalize_and_make_an_epic_of_the_projects_own_rules(self):
        b = self.browser
        self.step("sign in")
        self.sign_in("product_owner")

        self.step("shift and drag over the rules")
        self.open()
        inside = self.drag_over(RULES)
        self.assertTrue(set(RULES) <= set(inside), inside)
        b.wait(f"{COUNT} === '{len(inside)} selected'", f"{len(inside)} selected")
        self.assertEqual(b.eval(PICKED), inside)
        self.assertFalse(b.eval(f"document.querySelector('{BAR}').classList.contains('off')"))
        styled = "document.querySelectorAll('#graph .gv-selbar[style], #graph .gv-lasso[style]').length"
        self.assertEqual(b.eval(styled), 0)

        self.step("shift and click toggles one")
        self.shift_click(RULES[0])
        b.wait(f"{COUNT} === '{len(inside) - 1} selected'", "one fewer")
        self.shift_click(RULES[0])
        b.wait(f"{COUNT} === '{len(inside)} selected'", "back again")

        self.step("formalize opens the group dialog")
        b.click(f'{BAR} [data-key="gv-sel-group"]', what="Formalize")
        b.wait("!!document.querySelector('.modal input[aria-label=\"Name of the group\"]')", "the group dialog")
        b.key("Escape", 27)
        b.wait("!document.querySelector('.modal input[aria-label=\"Name of the group\"]')", "the dialog closed")

        self.step("make an epic of the selection")
        b.click(f'{BAR} [data-key="gv-sel-epic"]', what="Make an epic")
        b.wait("(document.querySelector('.modal') || {textContent: ''}).textContent.includes(\"3 of the project's own "
               "rules\")", "the epic's preview")
        b.click(".modal button", text="Create the epic", what="Create the epic")
        self.toast("holds")
        tree = epics.tree(self.game)
        self.assertEqual(sorted(r["ref"] for r in tree["epics"][-1]["native_refs"]),
                         ["bow.draw", "ford.cross", "ford.wade"])

        self.step("space toggles, escape clears")
        self.open()
        b.eval(f"document.querySelector('#graph .gv-n[data-id=\"{RULES[1]}\"]').focus()")
        b.key(" ", 32)
        b.wait(f"{COUNT} === '1 selected'", "1 selected")
        b.key("Escape", 27)
        b.wait(f"document.querySelector('{BAR}').classList.contains('off')", "the selection cleared")

        self.every_look(f"#/p/{self.game.pid}/graph?cluster=area",
                        "!!document.querySelector('#graph[data-drawn]')", "the map")
        self.step("done")


if __name__ == "__main__":
    unittest.main()
