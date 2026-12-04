"""The product is Rihmasto everywhere a reader meets it: in every file the public export ships, on the two design
pages and in the Server header the cockpit and every scaffolded product send. The old working name stays only as
"formerly ..." and in the decision records, which keep what was decided in the words of the day. The file-format ids
(``gnomonfactory.contract/1`` and the like) keep the old name on purpose, so existing files stay valid; they are not
the phrase this test looks for."""

import re
import subprocess
import sys
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "tools"))

import release_export  # noqa: E402

from cockpit.server import CockpitHandler  # noqa: E402
from kernel import scaffold  # noqa: E402

# Joined at run time, so this file never carries the old name itself.
OLD = " ".join(["Gnomon", "Factory"])
FORMERLY = re.compile(r"formerly\s+" + re.escape(OLD))
# Reviewed: the decision records are history. Each says what was decided then, under the name of the day (D-0010 is
# the rename itself), and a record is never rewritten after the decision.
HISTORICAL = ("decisions/",)
DESIGN_PAGES = ("docs/gnomon-factory.html", "docs/gnomon-factory-vision.html")


def shipped_files() -> list[str]:
    """The tracked files the public export ships: git ls-files less release/exclude.txt's patterns."""
    proc = subprocess.run(["git", "-C", str(REPO), "ls-files", "-z"], capture_output=True, check=False)
    if proc.returncode != 0:
        raise unittest.SkipTest("not a git checkout: the shipped set is not known here")
    rules = release_export.compile_rules((REPO / release_export.EXCLUDE_FILE).read_text(encoding="utf-8"))
    names = [n for n in proc.stdout.decode("utf-8", "replace").split("\0") if n]
    return [n for n in names if not release_export.excluded(n, rules)]


def old_name_lines(text: str) -> list[int]:
    """The lines that name the old working name other than as 'formerly ...'."""
    return [i for i, line in enumerate(text.splitlines(), 1) if OLD in FORMERLY.sub("", line)]


class ProductNameTest(unittest.TestCase):
    def test_no_shipped_file_names_the_old_working_name_except_as_formerly(self):
        found = []
        for name in shipped_files():
            if name.startswith(HISTORICAL) or not (REPO / name).is_file():
                continue
            data = (REPO / name).read_bytes()
            if b"\0" in data[:4096]:
                continue                                        # an image or other binary file
            lines = old_name_lines(data.decode("utf-8", "replace"))
            found += [f"{name}:{n}" for n in lines]
        self.assertEqual(found, [])

    def test_the_check_reads_formerly_as_allowed_and_a_bare_mention_as_not(self):
        self.assertEqual(old_name_lines(f"Rihmasto (formerly {OLD}) is ...\n{OLD} is its own system."), [2])
        self.assertEqual(old_name_lines("gnomonfactory.contract/1 keeps the working name"), [])

    def test_the_specs_are_titled_rihmasto_and_say_formerly_once(self):
        titles = {"constitution.md": "# Rihmasto — Constitution", "plan.md": "# Implementation Plan — Rihmasto",
                  "spec.md": "# Rihmasto — Functional Specification",
                  "traceability.md": "# Traceability Matrix — Rihmasto"}
        for name, title in titles.items():
            text = (REPO / "specs" / "001-initial" / name).read_text(encoding="utf-8")
            self.assertEqual(text.splitlines()[0], title, name)
            self.assertEqual(old_name_lines(text), [], name)
        for name in ("constitution.md", "plan.md", "spec.md"):
            text = (REPO / "specs" / "001-initial" / name).read_text(encoding="utf-8")
            self.assertEqual(len(FORMERLY.findall(text)), 1, name)
            self.assertIn(f"Rihmasto (formerly {OLD})", text, name)

    def test_the_design_pages_brand_and_title_say_rihmasto(self):
        for name in DESIGN_PAGES:
            page = REPO / name
            if not page.exists():                               # the public export leaves them out
                continue
            text = page.read_text(encoding="utf-8")
            self.assertRegex(re.search(r"<title>([^<]*)</title>", text).group(1), r"^Rihmasto\b", name)
            self.assertEqual(old_name_lines(text), [], name)
            self.assertRegex(text, r"formerly\s+" + re.escape(OLD), name)   # the meta line keeps the history
        vision = REPO / DESIGN_PAGES[1]
        if vision.exists():
            nav = re.search(r'<nav class="nav"[^>]*>\s*<div class="wrap">\s*<b>([^<]*)</b>',
                            vision.read_text(encoding="utf-8"))
            self.assertEqual(nav.group(1), "Rihmasto")

    def test_the_server_headers_are_rihmasto_for_the_cockpit_and_every_scaffolded_product(self):
        self.assertTrue(CockpitHandler.server_version.startswith("RihmaCockpit"))
        product = re.search(r'^\s*server_version = "([^"]+)"', scaffold.SERVER_PY, re.MULTILINE)
        self.assertIsNotNone(product)
        self.assertTrue(product.group(1).startswith("rihmasto"), product.group(1))


if __name__ == "__main__":
    unittest.main()
