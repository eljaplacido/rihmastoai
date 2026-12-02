"""The code parses on Python 3.11, the oldest Python Rihmasto supports (FR-T1-AC-21).

Python 3.12 (PEP 701) lets an f-string's expression hold a backslash, a comment, a line break or a string in the same
quote as the f-string; Python 3.11 refuses the whole module, so every test that imports it fails there (an f-string
with a backslash in kernel/archived_state.py once broke 140 test modules on 3.11 CI). This test reads the f-strings
with 3.12's tokenizer, so a developer on 3.12+ hears of it before CI does; on 3.11 the import itself is the test.
"""

from __future__ import annotations

import io
import sys
import tokenize
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
FOLDERS = ("kernel", "cockpit", "mcp", "tools", "tests")
SKIP = {".git", "node_modules", "__pycache__", ".venv", "blueprint"}


def _quote(tok: str) -> str:
    s = tok.lstrip("rRbBfFuU")
    return s[:3] if s[:3] in ('"""', "'''") else s[:1]


def problems(source: str) -> list[tuple[int, str]]:
    """Each (line, what) an f-string has that Python 3.11 cannot parse."""
    out: list[tuple[int, str]] = []
    quotes: list[str] = []
    for t in tokenize.generate_tokens(io.StringIO(source).readline):
        if t.type == tokenize.FSTRING_START:
            if quotes and _quote(t.string) == quotes[-1]:
                out.append((t.start[0], "a nested f-string reuses the enclosing quote"))
            quotes.append(_quote(t.string))
        elif t.type == tokenize.FSTRING_END:
            quotes.pop()
        elif quotes and t.type != tokenize.FSTRING_MIDDLE:
            out.extend(_inside(t, quotes[-1]))
    return out


def _inside(t: tokenize.TokenInfo, quote: str) -> list[tuple[int, str]]:
    found = []
    if t.type == tokenize.COMMENT:
        found.append((t.start[0], "a comment inside an f-string"))
    if t.type == tokenize.STRING and "\\" in t.string:
        found.append((t.start[0], "a backslash in an f-string's expression"))
    if t.type == tokenize.STRING and (_quote(t.string) == quote if len(quote) == 3 else _quote(t.string)[:1] == quote):
        found.append((t.start[0], "a string in an f-string's expression in the same quote"))
    if t.type in (tokenize.NL, tokenize.NEWLINE) and len(quote) == 1:
        found.append((t.start[0], "a line break inside a one-line f-string's expression"))
    return found


@unittest.skipIf(sys.version_info < (3, 12), "on 3.11 importing the modules is the check")
class Py311SyntaxTest(unittest.TestCase):
    def test_FR_T1_AC_21_the_reader_finds_each_form_311_refuses(self):
        bs, q, sq = chr(92), chr(34), chr(39)
        nl = chr(10)
        backslash = "x = f" + q + "{" + sq + bs + "n" + sq + ".join(y)}" + q + nl
        same_quote = "x = f" + q + "{" + q + "a" + q + "}" + q + nl
        fine = "x = f" + q + "{" + sq + "a" + sq + "}" + q + nl
        in_triple = "x = f" + q * 3 + "{d.get(" + q + "a" + q + ")}" + q * 3 + nl
        self.assertEqual([w for _, w in problems(backslash)], ["a backslash in an f-string's expression"])
        self.assertEqual([w for _, w in problems(same_quote)],
                         ["a string in an f-string's expression in the same quote"])
        self.assertEqual(problems(fine), [])
        self.assertEqual(problems(in_triple), [])

    def test_FR_T1_AC_21_no_module_holds_an_f_string_python_311_cannot_parse(self):
        bad = []
        for folder in FOLDERS:
            for path in sorted((ROOT / folder).rglob("*.py")):
                if SKIP & set(path.parts):
                    continue
                bad += [f"{path.relative_to(ROOT)}:{line}: {what}"
                        for line, what in problems(path.read_text(encoding="utf-8", errors="replace"))]
        self.assertEqual(bad, [])


if __name__ == "__main__":
    unittest.main()
