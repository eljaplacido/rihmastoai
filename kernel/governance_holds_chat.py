"""Ask Rihma on decisions held by the quorum, the enforced path guard and the signed DEO (FR-QRM1, FR-PTH1, FR-DEO1).

By rule, from the real state:

- "why is C-012 held", "what does C-012 need", "can I approve C-012": kernel/decision_holds.py ``status`` for the
  asker: what is missing (approvals, viewpoints, another person when the asker opened it), or that nothing holds it;
  working alone, that the quorum steps aside;
- "endorse C-012 from security", "approve C-012 from the legal viewpoint": ``endorse_card`` (the lens named, verdict
  approve; "object to C-012 from security": object), proposed for a person to confirm, signed;
- "is the path guard enforced", "does the path guard stop my agents": kernel/path_guard_enforce.py ``enforced``, per
  folder, with Connect when a folder needs it again;
- "is the DEO signed", "how do I verify the DEO", "export the signed decision record": kernel/deo_keys.py ``state``,
  the verifier's command and Take me there to the export (a read: nothing is written);
- "set the quorum to 2", "require 2 approvals": ``set_quorum`` proposed, signed; working alone it says the quorum
  steps aside until a second person joins (solo has no approvals).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "endorse_card": ("Endorse a decision from a viewpoint", "POST", "/api/projects/{pid}/cards/{card}/endorse",
                     ("card",), ("lens", "verdict", "note"), "quorum_endorse"),
    "set_quorum": ("Set how many people approve a decision", "PUT", "/api/projects/{pid}/quorum",
                   ("required_approvals",), ("required_approvals", "no_self_approval", "require_touched_lenses"),
                   "quorum_set"),
}
_CARD = r"(?P<card>C-\d{1,6})"
HELD = re.compile(r"\bwhy is " + _CARD + r" (?:held|blocked|waiting)\b|\bwhat does " + _CARD.replace("card", "c2")
                  + r" need\b|\bcan(?:'t|not)? i (?:approve|accept) " + _CARD.replace("card", "c3") + r"\b", re.I)
ENDORSE = re.compile(r"^(?:please )?(?P<verb>endorse|approve|object to) " + _CARD
                     + r" (?:from|as|for) (?:the )?(?P<lens>[a-z_ ]{2,30}?)(?: viewpoint| lens)?$", re.I)
GUARD = re.compile(r"\bpath guard (?:enforced|on)\b|\bis the path guard\b|\bdoes the path guard stop\b", re.I)
DEO = re.compile(r"\b(?:is the deo signed|verify (?:the )?deo|deo (?:signing|signed|verif\w*)|sign (?:the )?deo|export "
                 r"(?:the )?(?:signed )?(?:deo|decision (?:evidence|record)))\b", re.I)
QUORUM = re.compile(r"^(?:please )?(?:set (?:the )?quorum to|require) (?P<n>[1-5])(?: approvals?| people)?\s*$", re.I)


def _out(text: str, route: str, propose: list | None = None, control: str | None = None) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": route, "control": control},
            "propose": [p for p in propose or [] if p],
            "dropped": [], "sources": ["the project's governance"], "by": "rule", "matches": ["governance"]}


def _card(project: Any, cid: str) -> dict[str, Any] | None:
    from kernel.canon import Canon

    try:
        return Canon(project).get_card(cid.upper())
    except (KeyError, ValueError):
        return None


def held(factory: Any, project: Any, persona: str, cid: str, person: str | None) -> dict[str, Any] | None:
    from kernel import decision_holds

    card = _card(project, cid)
    route = f"#/p/{project.pid}/inbox"
    if card is None:
        return _out(f"No card {cid.upper()} on this project.", route) if cid.upper().startswith("C-") else None
    st = decision_holds.status(project, card, person)
    if st["solo"] and st["covered"]:
        return _out(f"{card['id']}: {st['said'] or 'nothing holds it'}", route)
    if not st["held"]:
        why = "its kind is not one the quorum covers" if not st["covered"] else "its quorum is met"
        return _out(f"{card['id']} is not held: {why}. Decide it in the inbox.", route, [], "quorum_endorse")
    lenses = st["lenses"] or ["customer"]
    p = __import__("kernel.assistant_ops", fromlist=["proposal"]).proposal(
        factory, "endorse_card", {"project": project.pid, "card": card["id"], "lens": lenses[0], "verdict": "approve"},
        persona=persona, project=project, summary=f"Endorse {card['id']} from the {lenses[0]} viewpoint")
    return _out(f"{card['id']}: {st['said']}", route, [p], "quorum_endorse")


def endorse(factory: Any, project: Any, persona: str, m: re.Match[str]) -> dict[str, Any] | None:
    from kernel import assistant_ops

    cid = m.group("card").upper()
    if _card(project, cid) is None:
        return _out(f"No card {cid} on this project.", f"#/p/{project.pid}/inbox") if cid.startswith("C-") else None
    lens = m.group("lens").strip().lower().replace(" ", "_")
    verdict = "object" if m.group("verb").lower().startswith("object") else "approve"
    p = assistant_ops.proposal(factory, "endorse_card", {"project": project.pid, "card": cid, "lens": lens,
                                                         "verdict": verdict}, persona=persona, project=project,
                               summary=f"{'Object to' if verdict == 'object' else 'Endorse'} {cid} ({lens})")
    return _out(f"{'Objecting to' if verdict == 'object' else 'Endorsing'} {cid} from the {lens} viewpoint, signed "
                "with your name and persona. Confirm below.", f"#/p/{project.pid}/inbox", [p], "quorum_endorse")


def guard(project: Any) -> dict[str, Any]:
    from kernel import path_guard_enforce

    got = path_guard_enforce.enforced(project)
    lines = "\n".join(f"- {f['folder']}: {'guarded' if f['enforced'] else 'not guarded: Connect it again'}"
                      for f in got.get("folders") or [])
    return _out(got["said"] + (f"\n{lines}" if lines else ""), f"#/p/{project.pid}/releases", [], "path_guard_enforced")


def deo(project: Any) -> dict[str, Any]:
    from kernel import deo_keys

    st = deo_keys.state()
    return _out(f"{st['said']} (platform-wide, one key for every project). On a pull request the workflow runs "
                f"python3 .rihmasto/verify_deo.py --project {project.pid}: it checks the digest, the signature, the "
                "project, that its commit is the head or an ancestor, every decision's quorum and the forbidden "
                "paths, and says each failure.", f"#/p/{project.pid}/releases", [], "deo_verify_copy")


def quorum(factory: Any, project: Any, persona: str, n: int) -> dict[str, Any]:
    from kernel import assistant_ops, decision_holds
    from kernel import quorum as kquorum

    now = kquorum.policy(project)["required_approvals"]
    alone = n > 1 and decision_holds.solo(project)
    p = assistant_ops.proposal(factory, "set_quorum", {"project": project.pid, "required_approvals": n},
                               persona=persona, project=project, summary=f"Quorum: {n} approval{'s' if n != 1 else ''}")
    tail = (" You work alone now, so the quorum steps aside until a second person joins (Settings, Teams): a decision"
            " goes on as it does." if alone else " A change, enforcement, road or deploy-gate card is then held until "
            f"{n} people approved it.")
    return _out(f"The quorum on {project.meta.get('title') or project.pid} is {now} now; setting it to {n} is signed "
                f"with your name and persona (business owner, product owner, IT or compliance).{tail} Confirm below.",
                f"#/p/{project.pid}/releases", [p], "quorum_set")


def answer(factory: Any, question: str, project: Any, persona: str, person: str | None = None) -> dict[str, Any] | None:
    if project is None:
        return None
    q = " ".join(str(question or "").split()).rstrip("?.!")
    m = HELD.search(q)
    if m:
        return held(factory, project, persona, m.group("card") or m.group("c2") or m.group("c3"), person)
    m = ENDORSE.match(q)
    if m:
        return endorse(factory, project, persona, m)
    m = QUORUM.match(q)
    if m:
        return quorum(factory, project, persona, int(m.group("n")))
    if GUARD.search(q):
        return guard(project)
    if DEO.search(q):
        return deo(project)
    return None


__all__ = ["OPS", "answer"]
