"""Text kept with a stray control character, said with the escape it came from (FR-FBL1, sweep SW-projects-1).

A Windows path typed into a string that reads backslash escapes (a shell's, a script's or a model's) loses a
backslash: in ``C:\\dev\\vault`` the ``\\v`` becomes a vertical tab. The feedback loop said such characters again as
their escapes; an archive reason, the same slip, still showed the control character. ``clean`` is the one rule for
both, used where the text is stored and where it is shown.
"""

from __future__ import annotations

import re
from typing import Any

_ESCAPES = {"\a": "\\a", "\b": "\\b", "\v": "\\v", "\f": "\\f", "\0": "\\0"}
_CONTROL = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")


def clean(text: Any) -> Any:
    """Text with its stray control characters said as the escapes they came from (\\v, \\b, \\f, \\a), others
    dropped; newlines and tabs stay. A record's values are cleaned all the way down."""
    if isinstance(text, dict):
        return {k: clean(v) for k, v in text.items()}
    if not isinstance(text, str) or not _CONTROL.search(text):
        return text
    return _CONTROL.sub(lambda m: _ESCAPES.get(m.group(0), ""), text)


__all__ = ["clean"]
