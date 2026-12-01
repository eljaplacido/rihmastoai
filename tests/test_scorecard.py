"""The scorecard: how each project stands now against what it should have, by area, in one vocabulary (FR-SCO1).

The projects live in a temporary factory home; Health's cells are read from check records written for the test.
Nothing here runs a check, and no network is used.
"""

import json
import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import scorecard  # noqa: E402
from kernel.scorecard import Cell, Column, Provider  # noqa: E402

STATIC = Path(__file__).resolve().parents[1] / "cockpit" / "static"


def views() -> set[str]:
    """The cockpit's views, from its route table (cockpit/static/core.js PAGE_ROUTES)."""
    core = (STATIC / "core.js").read_text(encoding="utf-8")
    return set(json.loads(re.search(r"PAGE_ROUTES = (\{.*?\});", core, re.S).group(1)))


def fake(area: str, table: dict, *, title: str = "", fail_on: str = "") -> Provider:
    """A provider whose cells come from ``table``: {title: {column: Cell}}; a project not in it has no columns."""

    def columns(project):
        if project.meta.get("title") == fail_on:
            raise OSError("unreadable")
        return [Column(k, k.title(), personas=("compliance",) if k == "secrets" else ())
                for k in table.get(project.meta.get("title"), {})]

    def cells(project):
        return dict(table.get(project.meta.get("title"), {}))

    return Provider(area=area, title=title or area.title(), columns=columns, cells=cells,
                    href=lambda pid: scorecard.href(pid, "automations"))


def enable(project, results: dict, enabled=("tests", "secrets")) -> None:
    """Health's records on ``project``: ``enabled`` kinds on, and each kind's last verdict in ``results``."""
    project.write("checks.json", {"enabled": {k: {"kind": k} for k in enabled}})
    project.path("checks").mkdir(exist_ok=True)
    project.write("checks/results.json", {k: [{"verdict": v, "summary": f"{k} said {v}", "at": "2026-11-30T10:00:00Z"}]
                                          for k, v in results.items()})


class Registered(FactoryTestCase):
    """A test's own providers, taken away again when it ends; Health's own stays as shipped."""

    def use(self, *providers: Provider) -> None:
        for p in providers:
            scorecard.register(p)
            self.addCleanup(scorecard.unregister, p.area)


class CellTest(unittest.TestCase):
    def test_FR_SCO1_AC_1_one_vocabulary_and_a_cell_outside_it_is_refused(self):
        self.assertEqual(list(scorecard.STATES), ["failing", "look", "not_measured", "gap", "suggested", "paused",
                                                  "unavailable", "ok", "na"])
        for bad in ({"state": "passed"}, {"state": "ok", "count": -1}, {"state": "ok", "count": True},
                    {"state": "ok", "evidence_href": "https://example.org/x"}):
            with self.assertRaises(ValueError, msg=bad):
                Cell(**bad)
        out = Cell("failing", count=11, why="11 failed", evidence_href="#/p/x/checks", fix="enable_check:ci").public()
        self.assertEqual(out, {"state": "failing", "count": 11, "label": "failing", "why": "11 failed",
                               "evidence_href": "#/p/x/checks", "fix": "enable_check:ci"})
        self.assertEqual(scorecard.worst(["ok", "gap", "not_measured", "na"]), "not_measured")
        self.assertEqual(scorecard.worst([]), "na")
        self.assertEqual(scorecard.href("a b", "checks", "k:1", kind="ci", empty=""), "#/p/a%20b/checks/k%3A1?kind=ci")


class GridTest(Registered):
    def setUp(self):
        super().setUp()
        self.a, self.b, self.c = (self.new(title=t) for t in ("Alpha", "Bravo", "Charlie"))

    def test_FR_SCO1_AC_2_one_area_across_projects_worst_first_with_na_for_a_column_elsewhere(self):
        self.use(fake("jobs", {
            "Alpha": {"tests": Cell("ok"), "secrets": Cell("ok")},
            "Bravo": {"tests": Cell("failing", count=3, why="3 failed"), "secrets": Cell("gap", fix="enable:secrets"),
                      "probe": Cell("look")},
            "Charlie": {"tests": Cell("ok")}}))   # no secrets column on Charlie: na there, never a pass
        out = scorecard.grid(self.factory, area="jobs")
        self.assertEqual([c["key"] for c in out["columns"]], ["tests", "secrets", "probe"])
        self.assertEqual([r["title"] for r in out["rows"]], ["Bravo", "Alpha", "Charlie"])
        bravo, _, charlie = out["rows"]
        self.assertEqual((bravo["worst"], bravo["tally"]), ("failing", {"failing": 1, "gap": 1, "look": 1}))
        self.assertEqual(bravo["cells"]["tests"]["count"], 3)
        self.assertEqual(charlie["cells"]["secrets"]["state"], "na")
        self.assertIn("1 failing", out["line"])
        one = scorecard.grid(self.factory, area="jobs", project=self.c.pid)
        self.assertEqual([r["project"] for r in one["rows"]], [self.c.pid])
        self.assertEqual([c["key"] for c in one["columns"]], ["tests"])
        with self.assertRaises(KeyError):
            scorecard.grid(self.factory, area="no_such_area")

    def test_FR_SCO1_AC_2_a_project_the_area_cannot_read_is_unavailable_and_the_others_still_show(self):
        self.use(fake("jobs", {"Alpha": {"tests": Cell("ok")}, "Bravo": {"tests": Cell("ok")}}, fail_on="Bravo"))
        rows = {r["title"]: r for r in scorecard.grid(self.factory, area="jobs")["rows"]}
        self.assertEqual(rows["Alpha"]["cells"]["tests"]["state"], "ok")
        self.assertEqual(rows["Bravo"]["cells"]["_unread"]["state"], "unavailable")
        self.assertIn("OSError", rows["Bravo"]["cells"]["_unread"]["why"])
        self.assertNotIn("Charlie", rows)   # the area has no column on Charlie: no row

    def test_FR_SCO1_AC_2_a_column_with_no_cell_is_not_measured_never_ok(self):
        def columns(project):
            return [Column("ci", "CI")]

        self.use(Provider("bare", "Bare", columns=columns, cells=lambda project: {}))
        row = scorecard.grid(self.factory, area="bare", project=self.a.pid)["rows"][0]
        self.assertEqual(row["cells"]["ci"]["state"], "not_measured")
        self.assertTrue(row["cells"]["ci"]["why"])

    def test_FR_SCO1_AC_3_every_area_as_one_column_its_worst_cell_with_the_areas_page_and_first_fix(self):
        self.use(fake("jobs", {"Bravo": {"tests": Cell("ok"), "secrets": Cell("gap", fix="enable:secrets"),
                                         "probe": Cell("gap", fix="enable:probe")}}, title="Automations"))
        out = scorecard.grid(self.factory)
        self.assertIn("jobs", [c["key"] for c in out["columns"]])
        self.assertIn("health", [a["area"] for a in out["areas"]])   # Health's own provider, as shipped
        rows = {r["title"]: r for r in out["rows"]}
        cell = rows["Bravo"]["cells"]["jobs"]
        self.assertEqual((cell["state"], cell["count"], cell["label"], cell["fix"]),
                         ("gap", 2, "2 of 3", "enable:secrets"))
        self.assertEqual(cell["evidence_href"], f"#/p/{self.b.pid}/automations")
        self.assertIn("Secrets", cell["why"])
        self.assertEqual(rows["Alpha"]["cells"]["jobs"]["state"], "na")   # the area does not apply there

    def test_FR_SCO1_AC_3_the_personas_columns_lead(self):
        self.use(fake("jobs", {"Alpha": {"tests": Cell("ok"), "secrets": Cell("ok")}}))
        cols = scorecard.grid(self.factory, area="jobs", persona="compliance")["columns"]
        self.assertEqual([(c["key"], c["focus"]) for c in cols], [("secrets", True), ("tests", False)])


class HealthProviderTest(FactoryTestCase):
    def test_FR_SCO1_AC_4_health_reads_the_checks_records_and_a_suggested_check_not_enabled_is_a_gap(self):
        p = self.new(title="Loans")
        p.path("repo.git").mkdir()             # it has code: a suggested check not on is missing (FR-HLT1)
        enable(p, {"tests": "failed", "secrets": "passed"}, enabled=("tests", "secrets", "probe"))
        before = len(p.ledger().records())
        row = scorecard.grid(self.factory, area="health", project=p.pid)["rows"][0]
        cells = row["cells"]
        self.assertEqual(cells["tests"]["state"], "failing")
        self.assertEqual(cells["secrets"]["state"], "ok")
        self.assertEqual(cells["probe"]["state"], "not_measured")   # enabled, never run: not a pass
        self.assertIn("not run yet", cells["probe"]["why"])
        self.assertEqual((cells["ci"]["state"], cells["ci"]["fix"]), ("gap", "health.enable.ci"))   # FR-HLT1
        known = views()
        for c in cells.values():
            self.assertIn(c["evidence_href"].split("/")[3].split("?")[0], known, c)
        self.assertEqual(len(p.ledger().records()), before)   # reading writes nothing


class RouteTest(CockpitTestCase):
    def ledger_sizes(self):
        return {p.pid: len(p.ledger().records()) for p in self.factory.projects()}

    def test_FR_SCO1_AC_5_the_route_serves_the_grid_by_area_and_project_and_writes_nothing(self):
        p = self.new(title="Loans")
        enable(p, {"tests": "passed"})
        before = self.ledger_sizes()
        status, out, _ = self.call("GET", "/api/scorecard")
        self.assertEqual(status, 200, out)
        self.assertIn("health", [c["key"] for c in out["columns"]])
        self.assertEqual({s["state"] for s in out["states"]}, set(scorecard.STATES))
        status, out, _ = self.call("GET", f"/api/scorecard?area=health&project={p.pid}&persona=compliance")
        self.assertEqual(status, 200, out)
        self.assertEqual([r["project"] for r in out["rows"]], [p.pid])
        lead = [(c["key"], c["focus"]) for c in out["columns"][:2]]   # compliance looks at the supply chain first
        self.assertEqual(lead, [("dependencies", True), ("secrets", True)])
        self.assertEqual(self.call("GET", "/api/scorecard?area=nope")[0], 400)
        self.assertEqual(self.call("GET", "/api/scorecard?project=no-such-project")[0], 404)
        self.assertEqual(self.call("GET", "/api/scorecard", token=None)[0], 401)
        self.assertEqual(self.ledger_sizes(), before)


class RendererTest(unittest.TestCase):
    def test_FR_SCO1_AC_6_one_renderer_draws_every_state_by_class_icon_and_word(self):
        js = (STATIC / "scorecard.js").read_text(encoding="utf-8")
        css = (STATIC / "scorecard.css").read_text(encoding="utf-8")
        index = (STATIC / "index.html").read_text(encoding="utf-8")
        for name in ("matrix", "strip", "cell", "legend", "table"):
            self.assertRegex(js, rf"export function {name}\(", name)
        self.assertIn('href="/static/scorecard.css"', index)
        icons = set(re.findall(r'id="i-([\w-]+)"', index))
        for state, v in scorecard.STATES.items():
            self.assertIn(f".nvs-cell.s-{state} ", css, state)
            self.assertIn(state + ":", js.replace('"', ""), state)
            if v["icon"]:
                self.assertIn(v["icon"], icons, state)
                self.assertIn(f'icon: "{v["icon"]}"', js, state)
        self.assertNotRegex(js, r"setAttribute\(\s*\"style\"|style=\"", "no inline style attribute (CSP)")
        used = set(re.findall(r'class: "([\w -]+?)[" ]', js)) | set(re.findall(r'"(nvs-[\w-]+)', js))
        for cls in {c for c in used if c.startswith("nvs")}:
            self.assertIn("." + cls, css, cls)


class RecentTest(Registered):
    """A page's grid is reused while no ledger changed, measured again after a signed write or on ``fresh``."""

    def test_FR_SCO1_AC_2_a_page_reuses_the_grid_until_a_ledger_changes(self):
        a = self.new(title="Alpha")
        table = {"Alpha": {"tests": Cell("ok")}}
        self.use(fake("jobs", table))
        first = scorecard.recent(self.factory, area="jobs")
        self.assertIn("measured_at", first)
        table["Alpha"]["tests"] = Cell("failing", count=1)            # changed behind Rihmasto's back
        self.assertEqual(scorecard.recent(self.factory, area="jobs")["rows"][0]["worst"], "ok")   # reused
        self.assertEqual(scorecard.recent(self.factory, area="jobs", fresh=True)["rows"][0]["worst"], "failing")
        table["Alpha"]["tests"] = Cell("gap")
        a.log("check_ran", {"kind": "tests"})                           # a signed write: measured again
        self.assertEqual(scorecard.recent(self.factory, area="jobs")["rows"][0]["worst"], "gap")


if __name__ == "__main__":
    unittest.main()
