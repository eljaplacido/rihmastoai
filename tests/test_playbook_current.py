"""The daily playbook (docs/playbook.md) stays current with the cockpit: every top-level view in the map is either
named in it or left out on purpose in the reviewed list below, every view and control id it cites exists, and every
Ask Rihma phrase it gives takes the person to a view or control that same step cites, without describing a view
(UI and chat parity). A phrase is asked across projects when its step cites a view outside a project or a
Settings control, else inside an attached project with a folder, as the step says."""

import re
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from alignment_fixture import make_repo  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402

from kernel.assistant import ask  # noqa: E402
from kernel.assistant_rules import ui_map  # noqa: E402
from kernel.attach import attach  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
PLAYBOOK = REPO / "docs" / "playbook.md"
CITED = re.compile(r"\b(view|control) `([a-z][a-z0-9_]*)`")
ASKED = re.compile(r'\*"([^"]+)"\*')
STEP = re.compile(r"\n(?=\d+\. )")
# An answer that only describes a view ("Review shows ...") instead of giving the next step from real state.
DESCRIBES = re.compile(r"^[A-Z][\w' -]{0,40} shows ")
# Reviewed 2026-12-02: views a daily move does not start from. Each is reached from a view the playbook names (a
# project's tabs from its Overview, settings pages from Settings) or is a setup or specialist page with its own guide.
NOT_IN_PLAYBOOK = (
    "catalogue", "projects", "floor", "settings", "shape", "models", "runners", "overview", "inbox", "questions",
    "assumptions", "plan", "spec", "tasks", "cell", "releases", "try", "changes", "ledger", "evidence", "jobs",
    "outputs", "assessment", "automations_all", "automations", "console", "insights", "graph_all", "graph",
    "review", "agents", "agents_all", "aitools", "context", "data_all", "govern_all", "itdata", "gnomon_posture",
    "itops", "agent_sessions", "incidents", "agentops_all", "agentops", "trace", "enforcement", "vocabulary",
    "maintain", "model_versions",
)
PERSONAS = ("## Everyone", "## Developer", "## IT", "## Product owner", "## Business owner")


def page() -> str:
    return PLAYBOOK.read_text(encoding="utf-8")


def cited(text: str) -> tuple[set, set]:
    found = CITED.findall(" ".join(text.split()))
    return {i for k, i in found if k == "view"}, {i for k, i in found if k == "control"}


class PlaybookCurrentTest(unittest.TestCase):
    def test_every_top_level_view_is_in_the_playbook_or_left_out_on_purpose(self):
        views, _ = cited(page())
        missing = [v["id"] for v in ui_map()["views"] if v["id"] not in views and v["id"] not in NOT_IN_PLAYBOOK]
        self.assertEqual(missing, [], "name the new view in docs/playbook.md, or list it in NOT_IN_PLAYBOOK")

    def test_every_view_and_control_the_playbook_cites_exists(self):
        views, controls = cited(page())
        m = ui_map()
        self.assertEqual(sorted(views - {v["id"] for v in m["views"]}), [])
        self.assertEqual(sorted(controls - {c["id"] for c in m["controls"]}), [])
        self.assertGreater(len(controls), 20)

    def test_the_left_out_list_names_only_views_that_exist_and_none_the_playbook_names(self):
        ids = {v["id"] for v in ui_map()["views"]}
        views, _ = cited(page())
        self.assertEqual(sorted(set(NOT_IN_PLAYBOOK) - ids), [])
        self.assertEqual(sorted(set(NOT_IN_PLAYBOOK) & views), [])

    def test_each_persona_has_its_section_and_the_daily_moves_are_there(self):
        text = page()
        for heading in PERSONAS:
            self.assertIn(heading, text)
        views, controls = cited(text)
        for view in ("home", "board", "swarm", "connections", "feedback", "health_all", "loop", "destinations"):
            self.assertIn(view, views)
        for control in ("project_scan", "swarm_nudge", "swarm_withdraw", "connect_test", "ide_connect", "fb_loop",
                        "start_here"):
            self.assertIn(control, controls)

    def test_every_guide_the_playbook_links_exists(self):
        for link in re.findall(r"\]\(([^)#\s]+)", page()):
            self.assertTrue((PLAYBOOK.parent / link).exists(), link)

    def test_the_docs_index_links_the_playbook(self):
        self.assertIn("](playbook.md)", (REPO / "docs" / "README.md").read_text(encoding="utf-8"))


def steps(text: str) -> list[tuple[set, list[str]]]:
    """Each numbered step's cited ids and its Ask Rihma phrases."""
    out = []
    for section in text.split("\n## ")[1:]:
        for step in STEP.split(section):
            flat = " ".join(step.split())
            phrases = ASKED.findall(flat)
            if phrases:
                out.append(({i for _, i in CITED.findall(flat)}, phrases))
    return out


def across(ids: set, m: dict) -> bool:
    """Whether a step is about the whole home: it cites a view outside any project or a Settings control."""
    views = {v["id"]: v for v in m["views"]}
    controls = {c["id"]: c for c in m["controls"]}
    return any(i in views and "{pid}" not in views[i]["route"] for i in ids) or any(
        i in controls and str(controls[i].get("where", "")).startswith("Settings") for i in ids)


def landed(out: dict, ids: set, m: dict, pid: str) -> bool:
    """Whether the answer takes the person to a view or control the step cites. A rule's answer from real state that
    takes them to the first thing to do (Start here's) counts when it names the cited control as what it answered;
    a map answer's matches never count, as those only say which areas the words were near."""
    nav = out.get("navigate") or {}
    route = str(nav.get("route") or "").split("?")[0]
    view = next((v["id"] for v in m["views"] if v["route"].replace("{pid}", pid) == route), None)
    ruled = out.get("by") == "rule" and bool(ids & set(out.get("matches") or []))
    return nav.get("control") in ids or view in ids or ruled


class PlaybookAskTest(FactoryTestCase):
    def test_every_ask_rihma_phrase_takes_you_to_what_its_step_cites(self):
        project = attach(self.factory, "Loans", repo=make_repo(self.tmp / "loans"), person="Aino Example",
                         persona="developer")
        m = ui_map()
        asked = steps(page())
        self.assertGreater(sum(len(p) for _, p in asked), 15)
        for ids, phrases in asked:
            self.assertTrue(ids, phrases)
            pid = None if across(ids, m) else project.pid
            for q in phrases:
                out = ask(self.factory, q, persona="developer", project_id=pid)
                self.assertTrue(landed(out, ids, m, project.pid), (q, sorted(ids), out.get("navigate")))
                self.assertIsNone(DESCRIBES.match(out["answer"]), (q, out["answer"][:120]))

    def test_cross_project_steps_are_asked_with_no_project_open(self):
        m = ui_map()
        for ids in ({"health_all"}, {"insights_all"}, {"machines_page"}, {"connections"}):
            self.assertTrue(across(ids, m), ids)
        for ids in ({"board"}, {"ide_connect"}, {"swarm"}):
            self.assertFalse(across(ids, m), ids)


if __name__ == "__main__":
    unittest.main()
