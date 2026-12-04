"""Ask Rihma gives the agents what they are missing, and takes it back (FR-CTX1-AC-9, M-213), by rule.

- "Why didn't Rihma know about the night shift?" (kernel/context_chat.py ``why_not_answer``): when the term is in the
  records but in no agent's pack, the answer proposes ``add_context_knowledge`` with a note drafted from the record
  that holds it, saying which surfaces will carry it; when no record holds it, it says how to give it in words;
- "Tell the agents that the night shift means the 22-06 crew" ("give the agents: ..."): the note proposed as said;
- "Stop telling the agents about the night shift" ("retire K-2"): the note proposed retired;
- "What did we tell the agents?": the notes given now, per surface, with Take me there to the Context view's card.

A note is given by a developer, product owner, business owner or IT (kernel/context_knowledge.py ``WRITERS``); to
another persona the answer says whose act it is and proposes nothing. Nothing is written until a person confirms.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import context_knowledge as ck

# op -> (label, method, path template, the arguments it needs, the arguments it sends, the map's control)
OPS: dict[str, tuple[str, str, str, tuple[str, ...], tuple[str, ...], str]] = {
    "add_context_knowledge": ("Give the agents a piece of knowledge", "POST", "/api/projects/{pid}/context/knowledge",
                              ("term", "text"), ("term", "text", "surfaces", "source", "reason"),
                              "context_knowledge_add"),
    "retire_context_knowledge": ("Stop giving the agents a piece of knowledge", "POST",
                                 "/api/projects/{pid}/context/knowledge/{note}/retire", ("note",), ("reason",),
                                 "context_knowledge_retire"),
}
TELL = re.compile(r"\b(?:tell|teach|give)\s+(?:the\s+|our\s+|its\s+)?(?:coding\s+)?agents?\s*(?:that|:)?\s*"
                  r"(?P<term>[^.:;!?]{2,120}?)\s+(?:means|is|are|stands for)\s+(?P<text>.{2,1000}?)\s*[.!]?\s*$",
                  re.I | re.S)
RETIRE = re.compile(r"\b(?:stop telling|stop giving|retire|forget|take back)\b.{0,40}?(?:\b(?P<kid>K-\d{1,6})\b|"
                    r"\babout\s+(?P<term>.{2,120}?)\s*[.!?]?\s*$)", re.I)
LIST = re.compile(r"\bwhat (?:did|have) (?:we|i|the team|you) (?:told|tell|given|give)n? (?:to )?(?:the )?agents?\b"
                  r"|\bwhat the team told (?:the )?agents\b|\bknowledge (?:given|we gave) (?:to )?(?:the )?agents\b",
                  re.I)
ROUTE = "#/p/{pid}/context"


def _out(text: str, pid: str, propose: list[Any] | None = None, **more: Any) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": ROUTE.format(pid=pid), "control": "context_knowledge_add"},
            "propose": [p for p in propose or [] if p], "dropped": [], "sources": [pid], "by": "context",
            "matches": ["context", "context_knowledge"], **more}


def surfaces_said(surfaces: Any = ck.DEFAULT_SURFACES) -> str:
    return " and ".join(ck.SURFACE_LABEL[s] for s in surfaces)


def whose(persona: str | None) -> str | None:
    """Why the persona may not give the agents knowledge, with whose act it is; None when it may."""
    if persona in ck.WRITERS:
        return None
    names = ", ".join(w.replace("_", " ") for w in ck.WRITERS)
    return f"Knowledge for the agents is given by a {names}: switch persona in the person chip, or ask one of them."


def give_proposal(factory: Any, project: Any, persona: str, term: str, text: str, source: str) -> Any:
    from kernel import assistant_ops

    if whose(persona) or not text or ck.secret_in(text):
        return None
    return assistant_ops.proposal(factory, "add_context_knowledge",
                                  {"term": term, "text": text, "source": source,
                                   "surfaces": list(ck.DEFAULT_SURFACES)}, persona=persona, project=project,
                                  summary=f"Give the agents “{term}” in {surfaces_said()}")


def tell_answer(factory: Any, project: Any, term: str, text: str, persona: str) -> dict[str, Any]:
    term, text = term.strip().strip("\"'“”"), " ".join(text.split())
    if ck.secret_in(text) or ck.secret_in(term):
        return _out("That holds a credential: a secret is never given to an agent. Say what it means without it.",
                    project.pid)
    refused = whose(persona)
    if refused:
        return _out(refused, project.pid)
    p = give_proposal(factory, project, persona, term, text[:ck.MAX_TEXT], "a person")
    return _out(f"Rihma proposes to tell the agents of {project.meta.get('title') or project.pid} that “{term}” "
                f"means: {text[:200]}. Once confirmed, {surfaces_said()} carry it under “{ck.SECTION}”, "
                f"{ck.SCOPE}; confirm below.", project.pid, [p])


def retire_answer(factory: Any, project: Any, kid: str | None, term: str | None, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops

    rows = ck.notes(project)
    note = next((n for n in rows if kid and n["id"] == kid.upper()), None) or next(
        (n for n in rows if term and n["term"].lower() == term.strip().strip("\"'“”").lower()), None)
    if note is None:
        given = ", ".join(f"{n['id']} ({n['term']})" for n in rows) or "none"
        return _out(f"No note given now matches that; the notes given are: {given}.", project.pid)
    refused = whose(persona)
    if refused:
        return _out(refused, project.pid)
    p = assistant_ops.proposal(factory, "retire_context_knowledge", {"note": note["id"], "reason": "asked in chat"},
                               persona=persona, project=project, summary=f"Stop giving “{note['term']}” ({note['id']})")
    return _out(f"{note['id']} tells the agents that “{note['term']}” means: {note['text'][:160]}. Rihma proposes to "
                "stop giving it; it stays in the records, said retired. Confirm below.", project.pid, [p])


def list_answer(project: Any) -> dict[str, Any]:
    rows = ck.notes(project)
    if not rows:
        return _out("Nothing yet: no one has told this project's agents anything beyond its records. Ask why Rihma "
                    "did not know something, or say “tell the agents that X means Y”.", project.pid)
    said = "; ".join(f"{n['id']} “{n['term']}” to {surfaces_said(n['surfaces'])}" for n in rows[:6])
    return _out(f"The team told {project.meta.get('title') or project.pid}'s agents {len(rows)} thing"
                f"{'s' if len(rows) != 1 else ''}: {said}.", project.pid)


def answer(factory: Any, project: Any, question: str, persona: str) -> dict[str, Any] | None:
    """Tell, retire or list what the team told the agents; None for anything else."""
    if project is None or project.pid.startswith("_"):
        return None
    q = str(question or "").strip()
    m = RETIRE.search(q)
    if m and (m.group("kid") or re.search(r"\bagents?\b", q, re.I)):
        return retire_answer(factory, project, m.group("kid"), m.group("term"), persona)
    m = TELL.search(q)
    if m:
        return tell_answer(factory, project, m.group("term"), m.group("text"), persona)
    if LIST.search(q):
        return list_answer(project)
    return None


__all__ = ["OPS", "answer", "give_proposal", "surfaces_said", "whose"]
