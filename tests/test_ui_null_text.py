"""No view writes the word "null" on the page (FR-T1-AC-22; sweep SW-shell-2).

The cockpit's own ``h`` and ``fill`` (cockpit/static/core.js) leave out a part that is null, so a view may say
``cond ? button(...) : null``. The browser's own ``replaceChildren``, ``append`` and ``prepend`` do not: they write a
null as the text "null". The hand-off dialog showed a stray "null" above its buttons for any coding agent that has
no Run live button, and the graph's drawer did the same for a node with no fix or no source file. This test reads
every view's script and finds each call of the browser's own inserts that hands it a part which may be null: a
``... : null`` among its arguments, or a name whose nearest declaration is ``... : null`` and that the line does not
test first. Such a call goes through ``fill``, or drops the nulls first.
"""

import re
import unittest
from pathlib import Path

STATIC = Path(__file__).resolve().parents[1] / "cockpit" / "static"
INSERT = re.compile(r"\.(replaceChildren|append|prepend)\(")
DECLARED = re.compile(r"\b(?:const|let|var)\s+([A-Za-z_$][\w$]*)\s*=")
MAYBE_NULL = re.compile(r"[:?]\s*(?:null|undefined)\b")
NAME = re.compile(r"[A-Za-z_$][\w$]*\Z")
NL, BS = "\n", "\\"


def _skip_string(text: str, i: int) -> int:
    quote, i = text[i], i + 1
    while i < len(text) and text[i] != quote:
        i += 2 if text[i] == BS else 1
    return i + 1


def _skip_regex(text: str, i: int) -> int:
    i, in_class = i + 1, False
    while i < len(text) and text[i] != NL and (text[i] != "/" or in_class):
        if text[i] == BS:
            i += 1
        elif text[i] in "[]":
            in_class = text[i] == "["
        i += 1
    return i + 1


def _skip(text: str, i: int) -> int | None:
    """Past the string, regular expression or comment that starts at ``i``; None when none does."""
    c, nxt = text[i], text[i + 1:i + 2]
    if c in "\"'`":
        return _skip_string(text, i)
    if c == "/" and nxt == "/":
        end = text.find(NL, i)
        return len(text) if end < 0 else end
    if c == "/" and nxt == "*":
        end = text.find("*/", i + 2)
        return len(text) if end < 0 else end + 2
    before = text[:i].rstrip()[-1:]
    if c == "/" and (not before or before in "(,=:[!&|?{};"):
        return _skip_regex(text, i)
    return None


def _until(text: str, i: int, stops: str) -> int:
    """The index of the first of ``stops`` at nesting depth 0 from ``i`` (strings, regular expressions, comments
    and brackets skipped)."""
    depth = 0
    while i < len(text):
        past = _skip(text, i)
        if past is not None:
            i = past
            continue
        c = text[i]
        if depth == 0 and c in stops:
            return i
        depth += c in "([{"
        depth -= c in ")]}"
        i += 1
    return i


def _parts(text: str, start: int) -> list[str]:
    """The arguments of the call whose list starts at ``start``, as written."""
    parts, i = [], start
    while i < len(text):
        end = _until(text, i, ",)")
        parts.append(text[i:end].strip())
        if end >= len(text) or text[end] == ")":
            return parts
        i = end + 1
    return parts


def _top_level_null(expr: str) -> bool:
    depth, i = 0, 0
    while i < len(expr):
        past = _skip(expr, i)
        if past is not None:
            i = past
            continue
        if depth == 0 and MAYBE_NULL.match(expr, i):
            return True
        depth += expr[i] in "([{"
        depth -= expr[i] in ")]}"
        i += 1
    return False


def _maybe_null(text: str, name: str, at: int) -> bool:
    """Whether ``name``'s nearest declaration before ``at`` is ``cond ? ... : null``, and the line of the call
    does not test it first (``if (name``, ``name &&``)."""
    found = [m for m in DECLARED.finditer(text, 0, at) if m.group(1) == name]
    if not found:
        return False
    start = found[-1].end()
    line = text[text.rfind(NL, 0, at) + 1:at]
    word = re.escape(name)
    guarded = re.search(r"(\bif \(\s*" + word + r"\b|\b" + word + r"\s*(&&|\?))", line)
    return _top_level_null(text[start:_until(text, start, ";")]) and not guarded


def findings(name: str, text: str) -> list[str]:
    out = []
    for m in INSERT.finditer(text):
        for part in _parts(text, m.end()):
            if part.startswith("..."):
                continue
            if _top_level_null(part) or (NAME.match(part) and _maybe_null(text, part, m.start())):
                line = text.count(NL, 0, m.start()) + 1
                out.append(f"{name}:{line} {m.group(1)} gets {part[:60]!r}")
    return out


class NullTextTest(unittest.TestCase):
    def test_FR_T1_AC_22_no_view_hands_a_part_that_may_be_null_to_the_browsers_own_insert(self):
        found = [f for js in sorted(STATIC.glob("*.js")) for f in findings(js.name, js.read_text(encoding="utf-8"))]
        self.assertEqual(found, [], "use fill(el, ...) or drop the nulls first: the browser writes a null as 'null'")

    def test_FR_T1_AC_22_the_check_finds_both_forms(self):
        said = findings("x.js", "const live = ok ? button('Run', { onclick: () => x.replace(/[\"']/g, ''); }) : null;\n"
                                "// the agent's own\n"
                                "box.replaceChildren(live, h('p'));\n"
                                "box.append(h('p'), d.fix ? button('Fix') : null);\n"
                                "box.replaceChildren(...[live].filter(Boolean));\n"
                                "fill(box, live);\n"
                                "if (live) box.append(live);\n")
        self.assertEqual(len(said), 2, said)


if __name__ == "__main__":
    unittest.main()
