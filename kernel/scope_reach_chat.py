"""Ask Rihma, by rule: is Gnomon up to date, and what would a change for all projects reach (FR-TM3-AC-9, AC-10).

- "Is Gnomon up to date?", "which Gnomon is the latest?": the installed Gnomon against the latest release read
  (kernel/gnomon_latest.py), when it was read and from where, the projects whose recorded runs used an older one,
  and the next step: `gnomon update`, or Check now when the latest is not measured. Platform-wide, said so.
- "What would turning modules on for all projects change?", "which projects would a change of the runners for
  every project reach?": a change of the setting (turn on, enable, change, set, switch), previewed; a run or a
  check of it ("run the IT checks on all projects, what would fail?") is that area's own question. The projects the
  change reaches and those that keep their own (kernel/scope_reach.py), with Take me
  there to Settings › Where each setting applies, where Preview for all projects shows the same.

Nothing here writes a decision: the latest is what was kept, read again from the releases when it is a day old (the
cache only, never a ledger), and the reach is a preview.
"""

from __future__ import annotations

import re
from typing import Any

GNOMON = re.compile(r"\bgnomon\b[^?.!]{0,40}\b(?:up[ -]to[ -]date|latest|newest|current|outdated|old|behind|"
                    r"updat\w*|upgrad\w*)\b|\b(?:latest|newest)\b[^?.!]{0,20}\bgnomon\b", re.I)
NOT_GNOMON = re.compile(r"\b(?:posture|trust|surface|eval\w*|audit\w*|key|keys)\b", re.I)
ALL = re.compile(r"\b(?:for|across|on|to)\s+(?:all|every)\s+(?:the\s+|my\s+|our\s+)?(?:projects?|teams?)\b|"
                 r"\bplatform[- ]wide\b|\beverywhere\b|\bfor\s+everyone\b|\bkaikille\b", re.I)
PREVIEW = re.compile(r"\b(?:what|which|who|how\s+many)\b[^?.!]{0,60}\b(?:change|reach\w*|affect\w*|happen\w*|"
                     r"apply|applies|get)\b|\bpreview\b", re.I)
# A change of the setting, not a run of it: "turn modules on", "enable", "change", "set", "switch" ("a change of
# modules" too). "Run the IT checks on all projects" or "would the runners work?" is the area's own question.
CHANGE = re.compile(r"\bturn\w*\b[^?.!]{0,30}\b(?:on|off)\b|\b(?:enabl|disabl|chang|switch)\w*|\bset\b|\bsetting\b",
                    re.I)
RUN = re.compile(r"^\W*(?:please\s+|can\s+you\s+|could\s+you\s+)?(?:run|check|test|execute|verify)\b|"
                 r"\b(?:run|execute)\b[^?.!]{0,30}\b(?:checks?|tests?|automations?|runners?)\b|"
                 r"\bwould\b[^?.!]{0,40}\b(?:fail|pass|work)\w*", re.I)
SURFACE_WORDS = (("modules", r"\bmodules?\b"), ("itops", r"\bit\s+checks?\b|\bcheck\s+sets?\b|\bitops\b"),
                 ("runners", r"\b(?:cell\s+)?runners?\b"), ("roads", r"\b(?:paved\s+)?roads?\b"),
                 ("automations", r"\bautomations?\b"), ("models", r"\b(?:ai\s+)?models?\b"))
SETTINGS = {"route": "#/settings", "control": "scope_reach"}


def _out(text: str, nav: dict[str, Any], steps: list[dict[str, Any]], matches: str) -> dict[str, Any]:
    return {"answer": text, "navigate": nav, "steps": steps, "propose": [], "dropped": [], "sources": [],
            "by": "rule", "matches": [matches], "scope": "platform"}


def gnomon_answer(factory: Any, installed: str | None = None) -> dict[str, Any]:
    """The installed Gnomon against the latest release read, and the next step."""
    from kernel import gnomon_latest as gl

    if installed is None:
        from kernel.doctor import gnomon_version

        installed = gnomon_version(timeout=10).get("version")
    got = gl.latest(factory, refresh=True)     # a day old or never read: the releases are read again now
    cmp = gl.compare(installed, got["version"])
    behind = gl.behind(factory, got["version"])
    nav = {"route": "#/settings", "control": "gnomon_latest_check"}
    steps: list[dict[str, Any]] = []
    if not got["measured"]:
        steps.append({"text": "Press Check now on Settings › Where each setting applies › Gnomon (Take me there opens "
                              "it): it reads the latest release from Gnomon's releases.", "action": "navigate"})
    if cmp["state"] == "behind":
        steps.append({"text": "Upgrade Gnomon on this machine, then press Check this machine in Settings › About "
                              "and help.", "commands": ["gnomon update", "rihmasto doctor"]})
    if behind:
        steps.append({"text": "These projects' last recorded runs used an older Gnomon: "
                              + "; ".join(f"{b['title']} ({b['ran']})" for b in behind[:6])
                              + ". Their next run uses the Gnomon on this machine."})
    said = f"Gnomon {installed} is installed here" if installed and cmp["state"] == "not_measured" else cmp["said"]
    text = f"{said[0].upper() + said[1:]}. {got['line']} This is one setting for every project on this machine."
    if not steps:
        steps.append({"text": "Nothing to do now. Gnomon's releases are read again when this value is a day old and "
                              "Settings or this question reads it; Check now reads them at once."})
    return _out(text, nav, steps, "gnomon_latest_check")


def surface_of(question: str) -> str | None:
    return next((sid for sid, words in SURFACE_WORDS if re.search(words, question, re.I)), None)


def reach_answer(factory: Any, surface: str) -> dict[str, Any]:
    from kernel import scope_reach

    got = scope_reach.reach(factory, surface)
    steps = [{"text": "Open Settings › Where each setting applies and press Preview for all projects on its row "
                      "(Take me there opens it); its Change it for all projects link makes the change, signed.",
              "action": "navigate"}]
    if got["kept"]:
        steps.append({"text": "To have a project that keeps its own follow the setting for all projects, take its own "
                              "setting back on that project's page."})
    return _out(got["said"], SETTINGS, steps, "scope_reach")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """Gnomon's standing, or a change's reach across projects; None when the words ask something else."""
    q = " ".join(str(question or "").split())
    if GNOMON.search(q) and not NOT_GNOMON.search(q):
        return gnomon_answer(factory)
    if ALL.search(q) and PREVIEW.search(q) and CHANGE.search(q) and not RUN.search(q):
        surface = surface_of(q)
        if surface:
            return reach_answer(factory, surface)
    return None


__all__ = ["answer", "gnomon_answer", "reach_answer", "surface_of"]
