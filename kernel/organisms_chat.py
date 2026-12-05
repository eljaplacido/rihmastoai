"""Ask Rihma about the nature-inspired features (FR-NAT1): "explain the nature-inspired features", "which organisms
inspired Rihmasto?", "luonnosta inspiroituneet ominaisuudet", "mitkä eliöt?".

Answered in the question's language from kernel/organisms.py: each organism, the mechanism it lends, where it lives in
Rihmasto now or the open item it waits on; each row is a Take me there to its view (guide, don't describe). A
question about one organism ("what is the slime-mould trail?") answers that one first.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import organisms

ASKS = re.compile(r"\b(nature[- ]inspired|inspired by nature|organisms?|biolog\w+ (inspiration|metaphors?)|"
                  r"why (is it )?called (rihmasto|mycelium))\b|luonnosta inspiroitu\w*|\beliö\w*|\bluonto\w*\b|"
                  r"\bmi(tkä|ksi) .{0,20}(eliö|sienirihmasto)", re.I)
FINNISH = re.compile(r"[äö]|\b(mitkä|mikä|miksi|luonto|luonnosta|eliöt|kerro|selitä|ominaisuudet)\b", re.I)


def lang_of(question: str) -> str:
    return "fi" if FINNISH.search(question) else "en"


def _route(view: str, pid: str | None) -> str:
    from kernel.assistant_rules import ui_map

    v = next((x for x in ui_map()["views"] if x["id"] == view), None)
    route = v["route"] if v else "#/settings"
    if "{pid}" in route:
        return route.replace("{pid}", pid) if pid else "#/projects"
    return route


_STEMS: dict[str, re.Pattern[str]] = {
    "mycelium": re.compile(r"\b(?:mycelium(?!\s+map)|sienirihmast\w*)\b", re.I),
    "slime_mould": re.compile(r"\b(?:slime[- ]mould(?:\s+trail)?|limasien\w*)\b", re.I),
    "t_cell": re.compile(r"\b(?:t[- ]cell\s+priming|t[- ]solu\w*\s+aktivoin\w*)\b", re.I),
    "innate_immunity": re.compile(r"\b(?:innate\s+immunity|synnynnäi\w+\s+immuniteet\w*)\b", re.I),
    "immune_memory": re.compile(r"\b(?:immune\s+memory|immuunimuist\w*)\b", re.I),
    "octopus": re.compile(r"\b(?:octopus\s+arms?|mustekalan\s+lonker\w*)\b", re.I),
    "termites": re.compile(r"\b(?:termites?|termiit\w*)\b", re.I),
    "bees_ants": re.compile(r"\b(?:bees\s+and\s+ants|mehiläis\w+\s+ja\s+muurahais\w*)\b", re.I),
    "harvester_ants": re.compile(r"\b(?:harvester\s+ants?|sadonkorjuumuurahai\w*)\b", re.I),
    "reef": re.compile(r"\b(?:reef|koralliriut\w*)\b", re.I),
}


def _named(question: str, rows: list[dict[str, Any]]) -> dict[str, Any] | None:
    low = question.lower()
    if re.search(r"\bmycelium\s+map\b", low):
        return None
    for r in rows:
        pat = _STEMS.get(r["key"])
        if (pat and pat.search(question)) or r["en"].lower() in low or r["fi"].lower() in low:
            return r
    return None


WORDS = {"en": {"head": "Rihmasto's nature-inspired features, one organism at a time: ", "now": "now",
                "tail": " Pick one below and I take you there.", "go": "Take me there"},
         "fi": {"head": "Rihmaston luonnosta inspiroituneet ominaisuudet, eliö kerrallaan: ", "now": "nyt",
                "tail": " Valitse alta, niin vien sinut sinne.", "go": "vie minut sinne"}}


def _row(r: dict[str, Any], lang: str) -> str:
    """One organism said: its name in both languages, the mechanism, where it lives, and its open item if any."""
    other = r["en"] if lang == "fi" else r["fi"]
    waits = f" [{r['status_said']}: {r['open']}]" if r.get("open") else ""
    return f"{r['name']} ({other}): {r['mechanism']}, {WORDS[lang]['now']} {r['where']}{waits}"


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    q = str(question or "")
    lang = lang_of(q)
    rows = organisms.rows(lang)
    one = _named(q, rows)
    if not ASKS.search(q) and one is None:
        return None
    w = WORDS[lang]
    pid = project.pid if project is not None and not project.pid.startswith("_") else None
    first = [one] + [r for r in rows if r is not one] if one else rows
    said = "; ".join(_row(r, lang) for r in first)
    propose = [{"action": "open", "args": {"route": _route(r["view"], pid)}, "why": f"{r['name']}: {w['go']}",
                "project": pid} for r in first[:6]]
    return {"answer": w["head"] + said + "." + w["tail"],
            "navigate": {"route": "#/settings", "control": "organisms_card"},
            "propose": propose, "dropped": [], "sources": [], "by": "rule",
            "matches": ["organisms_card"]}


__all__ = ["ASKS", "answer", "lang_of"]
