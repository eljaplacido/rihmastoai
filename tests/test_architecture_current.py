"""The architecture page (docs/architecture.md) and its picture stay current: every kernel/, cockpit/ or tools/ path the
page names exists, the views a reviewer must find there (the swarm, your feedback, the board, connections,
destinations, health, agent activity) are named, the picture carries the same new parts, and neither names a private
machine, project or customer (the release export's local denylist when this checkout has one, and machine details by
their shape)."""

import re
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))
sys.path.insert(0, str(Path(__file__).parent))

import release_export  # noqa: E402
from test_docs import HOME_PATH, PRIVATE_ADDRESS, WINDOWS_USER_PATH  # noqa: E402

from kernel.assistant_rules import ui_map  # noqa: E402

PAGE = REPO / "docs" / "architecture.md"
SVG = REPO / "docs" / "assets" / "architecture.svg"
NAMED = re.compile(r"`((?:kernel|cockpit|tools|mcp)/[\w*./-]*)`")
# Reviewed 2026-12-02: the views the page must name, by their label in cockpit/ui_map.json.
MUST_NAME = ("swarm", "feedback", "board", "connections", "destinations", "health_all", "agents_all")
# The parts added since 29 November that the picture draws as boxes.
PICTURE = ("Scan, then the Board", "Agent swarm", "Connect, Test", "Machines and asks", "Teams and scope",
           "Your feedback")


def text(path: Path) -> str:
    return path.read_text(encoding="utf-8")


def denylist() -> list:
    """The release export's local denylist (never tracked), from this checkout or the main work tree it shares."""
    places = [REPO / release_export.DENYLIST_NAME]
    common = release_export.common_dir(REPO)
    if common is not None:
        places.append(common.parent / release_export.DENYLIST_NAME)
    found = next((p for p in places if p.is_file()), None)
    return release_export.load_denylist(found) if found else []


class ArchitectureCurrentTest(unittest.TestCase):
    def test_every_path_the_page_names_exists(self):
        named = NAMED.findall(text(PAGE))
        self.assertGreater(len(named), 40)
        missing = [p for p in named if not (any(REPO.glob(p)) if "*" in p else (REPO / p).exists())]
        self.assertEqual(missing, [])

    def test_the_new_parts_are_named_with_their_code(self):
        page = text(PAGE)
        for path in ("kernel/nudge.py", "kernel/swarm.py", "kernel/feedback_loop.py", "kernel/project_scan.py",
                     "kernel/connect_view.py", "kernel/ide_connect.py", "kernel/scope_table.py",
                     "kernel/machines.py", "kernel/asks.py", "kernel/agent_drift.py"):
            self.assertIn(f"`{path}`", page)

    def test_the_reviewed_views_are_named_by_their_label(self):
        page = " ".join(text(PAGE).split()).lower()
        labels = {v["id"]: v["label"] for v in ui_map()["views"]}
        for view in MUST_NAME:
            self.assertIn(view, labels, f"{view} is no longer a view: update MUST_NAME")
            self.assertIn(labels[view].lower(), page, view)

    def test_the_picture_draws_the_new_parts_and_stays_well_formed(self):
        import xml.dom.minidom

        svg = text(SVG)
        xml.dom.minidom.parseString(svg.encode("utf-8"))
        for box in PICTURE:
            self.assertIn(f">{box}<", svg)
        view = re.search(r'viewBox="0 0 (\d+) (\d+)"', svg)
        height = int(view.group(2))
        bottoms = [int(y) + int(h) for y, h in re.findall(r'<rect class="\w+" x="\d+" y="(\d+)" width="\d+" '
                                                          r'height="(\d+)"', svg)]
        self.assertLessEqual(max(bottoms), height)                # nothing drawn below the picture's edge

    def test_neither_names_a_private_machine_project_or_customer(self):
        words = denylist()
        for path in (PAGE, SVG):
            body = text(path)
            self.assertIsNone(WINDOWS_USER_PATH.search(body), path.name)
            self.assertIsNone(HOME_PATH.search(body), path.name)
            self.assertIsNone(PRIVATE_ADDRESS.search(body), path.name)
            hits = release_export.denylist_hits(path.name, body.splitlines(), words)
            self.assertEqual([f"{h.path}:{h.line}" for h in hits], [], "a denylisted word (masked)")


if __name__ == "__main__":
    unittest.main()
