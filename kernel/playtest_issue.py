"""An issue reported from the play-test map, filed for the developer and tied to its part (FR-INS2-AC-10, M-199).

A tester who finds something broken in play files it from the map, signed:

- ``report(project, subsystem=, text=, person=, persona=)`` files a defect change card (kernel/change.py ``submit``,
  then ``triage`` as POST /api/projects/<pid>/changes does) worded "Play-test issue in <part>: <text>", and records
  ``playtest_issue_reported`` (card, part, the build's revision, person, persona) in the project's ledger. Refused
  (insights_playtest.PlaytestRefused) when the person is not a person, the persona does not record play-tests, the
  text is empty or over 2000 characters, or the part is not on the map (``*`` is the whole build); then nothing is
  written. Nothing is ever written into the project's own folder.
- ``reported(project)``: per part, the cards reported from play-tests, newest first, with each card's state now;
- ``annotate(project, view)``: the play-test map with ``reported`` (the latest five and a count) on each row and
  the total on the map.
"""

from __future__ import annotations

from typing import Any

KIND = "playtest_issue_reported"
MAX_TEXT = 2000
SHOWN = 5


def _part_label(view: dict[str, Any], sub: str) -> str:
    if sub == "*":
        return "the whole build"
    return next((str(r.get("label") or sub) for r in view["rows"] if r["key"] == sub), sub)


def report(project: Any, *, subsystem: str, text: str, person: str, persona: str) -> dict[str, Any]:
    """File the issue as a defect card for the developer, tied to the part; signed and recorded."""
    from kernel import change, insights_playtest
    from kernel.people import PERSONAS, is_person

    refused = insights_playtest.PlaytestRefused
    if not is_person(person):
        raise refused(f"{person!r} is not a person: an issue is reported by the person who played")
    if persona not in PERSONAS or persona not in insights_playtest.RECORDERS:
        raise refused(f"a play-test issue is reported as {', '.join(insights_playtest.RECORDERS)}, not {persona}")
    words = str(text or "").strip()
    if not words:
        raise refused("say what went wrong: the issue is empty")
    if len(words) > MAX_TEXT:
        raise refused(f"the issue is over {MAX_TEXT} characters: shorten it")
    sub = str(subsystem or "*").strip().lower()[:80]
    view = insights_playtest.view(project)
    if sub != "*" and sub not in {r["key"] for r in view["rows"]}:
        raise refused(f"no part {sub!r} on the play-test map; the parts are "
                      f"{', '.join(sorted(r['key'] for r in view['rows'])[:12]) or 'none yet'}")
    label = _part_label(view, sub)
    card = change.submit(project, persona=persona, person=person.strip(),
                         text=f"Play-test issue in {label}: {words}", kind_hint="defect")
    change.triage(project, card["id"], model=None)
    project.log(KIND, {"card": card["id"], "subsystem": sub, "revision": view["build"]["revision"],
                       "person": person.strip(), "persona": persona})
    insights_playtest.clear_cache()
    return {"card": card["id"], "subsystem": sub,
            "said": f"{card['id']} filed for the developer: play-test issue in {label}, signed by {person.strip()}."}


def reported(project: Any) -> dict[str, list[dict[str, Any]]]:
    """Per part, the cards reported from play-tests (newest first), each with its state now."""
    from kernel.canon import Canon

    canon = Canon(project)
    out: dict[str, list[dict[str, Any]]] = {}
    for r in reversed(project.ledger().of_kind(KIND)):
        ev = r["event"]
        pl = ev["payload"]
        try:
            card = canon.get_card(str(pl.get("card")))
        except (KeyError, OSError, ValueError):
            continue
        out.setdefault(str(pl.get("subsystem") or "*"), []).append(
            {"card": card["id"], "title": str(card.get("title") or "")[:160], "state": card.get("state"),
             "at": ev.get("at"), "href": f"#/p/{project.pid}/inbox?card={card['id']}"})
    return out


def annotate(project: Any, view: dict[str, Any]) -> dict[str, Any]:
    """The map with what was reported from play-tests on each row (the latest five, a count) and its total."""
    got = reported(project)
    view["rows"] = [dict(r, reported={"count": len(got.get(r["key"], [])), "items": got.get(r["key"], [])[:SHOWN]})
                    for r in view.get("rows") or []]
    view["reported"] = {"count": sum(len(v) for v in got.values()), "whole": got.get("*", [])[:SHOWN]}
    return view


__all__ = ["KIND", "annotate", "report", "reported"]
