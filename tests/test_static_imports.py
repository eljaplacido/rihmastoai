"""Every cockpit module imports the core.js helpers it calls (cockpit/static/*.js are ES modules).

An ES module that calls a core.js export without importing it throws a ReferenceError only when that line runs
(for example, the Context view's "building them again now" note, drawn only while the packs are rebuilt), and the
view's catch then replaces the whole view with the error. A static read catches it before a browser does.
"""

import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "cockpit" / "static"


def exports(text):
    return set(re.findall(r"export (?:async )?function (\w+)", text)) | set(re.findall(r"export (?:const|let) (\w+)",
                                                                                         text))


def imported(text):
    out = set()
    for m in re.finditer(r"import\s*\{([^}]*)\}\s*from", text):
        out |= {n.strip().split(" as ")[-1].strip() for n in m.group(1).split(",") if n.strip()}
    return out


def defined(text):
    return (set(re.findall(r"(?:function|const|let|var|class)\s+(\w+)", text))
            | set(re.findall(r"[(,]\s*(\w+)\s*(?:=[^,)]*)?[,)]\s*=>", text)))


class StaticImportsTest(unittest.TestCase):
    def test_every_core_helper_a_module_calls_is_imported(self):
        core = exports((STATIC / "core.js").read_text(encoding="utf-8"))
        self.assertIn("fmtAt", core)
        missing = []
        for f in sorted(STATIC.glob("*.js")):
            if f.name == "core.js":
                continue
            text = f.read_text(encoding="utf-8")
            known = imported(text) | defined(text)
            missing += [f"{f.name}: {name}" for name in sorted(core - known)
                        if re.search(r"(?<![\w.$])" + name + r"\(", text)]
        self.assertEqual(missing, [], "import these from ./core.js")

    def test_a_module_that_calls_a_helper_it_does_not_import_is_caught(self):
        text = 'import { h } from "./core.js";\nconst x = fmtAt(t) + h("p");\n'
        known = imported(text) | defined(text)
        self.assertNotIn("fmtAt", known)
        self.assertIn("h", known)


if __name__ == "__main__":
    unittest.main()
