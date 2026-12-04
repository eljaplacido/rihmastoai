"""What each area says about a machine on the machines list (C7): one generic row of parts, drawn the same everywhere.

Settings, Machines (cockpit/static/asks.js ``machineRow``), ``GET /api/machines`` and the MCP machines tool show,
beside each machine, short parts other areas know about it: the official copies it holds and when it was last seen,
whether its development is read and how, when a connection to it was last tested. Each area adds one provider in its
own marked block below: ``(factory, machine) -> [part]``, a part being ``{key, label, value, tone, href}``:

- ``key``: unique per machine (``copy:shop``), ``label`` and ``value``: short words, never an address;
- ``tone``: one of ``TONES``; ``href``: a cockpit route (``#/...``) or None.

A provider that cannot read its records gives "not measured" for its area, never "failed" and never a blank row.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

TONES = ("good", "warning", "bad", "neutral", "info")
Part = dict[str, Any]
Provider = Callable[[Any, dict[str, Any]], list[Part]]

PROVIDERS: list[tuple[str, Provider]] = []      # (area, provider), in order

# >>> mch: projects on several machines: the official copies it holds, last seen (FR-MCH1)
PROVIDERS.append(("mch", lambda factory, machine: __import__("kernel.machine_copy", fromlist=["part"]).part(
    factory, machine)))
# <<< mch

# >>> dev: development as it happens: the reading level (FR-DEV3)
def _devlive(factory: Any, machine: dict[str, Any]) -> list[Part]:
    """Whether the machine's development is read, and how (kernel/devlive.py); nothing without a factory home."""
    if factory is None:
        return []
    try:
        state = __import__("kernel.devlive", fromlist=["machine_state"]).machine_state(factory, machine["name"])
    except (OSError, ValueError, KeyError) as exc:   # unreadable records: not measured, never failed
        return [{"key": "devlive", "label": "Development", "value": f"not measured ({type(exc).__name__})",
                 "tone": "neutral", "href": "#/devlive"}]
    tone = {"critical": "bad"}.get(state["tone"], state["tone"])
    return [{"key": "devlive", "label": "Development", "value": state["word"],
             "tone": tone if tone in TONES else "neutral", "href": "#/devlive"}]


PROVIDERS.append(("dev", _devlive))
# <<< dev

# >>> conn: Test connection everywhere: the kept test (FR-RCH2)
PROVIDERS.append(("conn", lambda factory, m: __import__("kernel.conn_places", fromlist=["tested_part"])
                  .tested_part(factory, m)))   # "Tested 2 h ago: works", or "not tested yet"
# <<< conn


def _clean(area: str, part: Any) -> Part | None:
    if not isinstance(part, dict) or not part.get("key") or not part.get("label"):
        return None
    href = part.get("href")
    return {"key": f"{area}:{part['key']}", "label": str(part["label"])[:60],
            "value": str(part.get("value") or "")[:120],
            "tone": part.get("tone") if part.get("tone") in TONES else "neutral",
            "href": href if isinstance(href, str) and href.startswith("#/") else None}


def parts(factory: Any, machine: dict[str, Any]) -> list[Part]:
    """Every area's parts for ``machine``, in the providers' order."""
    out: list[Part] = []
    for area, provider in PROVIDERS:
        try:
            got = provider(factory, machine) or []
        except Exception:   # noqa: BLE001 - one area's bug or one malformed record must not take the list down
            got = [{"key": "unread", "label": area, "value": "not measured: its records could not be read"}]
        out.extend(p for p in (_clean(area, x) for x in got) if p is not None)
    return out


def rows(factory: Any, listed: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The machines with their ``parts`` (an empty list when no area says anything)."""
    return [{**m, "parts": parts(factory, m)} for m in listed]
