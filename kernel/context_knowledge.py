"""What the team told the agents: knowledge given to a project's agents by a person (FR-CTX1-AC-9, M-213).

Ask Rihma could say that a term is in the project's records but in no agent's context pack, or in no record at all
(kernel/context_chat.py ``why_not_answer``), and nothing could be done about it. Here a person gives it to them:

- a **note** is kept in the project's own records of Rihmasto (``context_knowledge.json``, this project only):
  ``{id K-n, term, text (at most 1000 characters), source (the record it came from, or "a person"), surfaces (a
  subset of handoff, mcp and assistant; handoff and mcp by default), by {person, persona}, at, reason, retired}``;
- ``draft(project, term)``: by rule, the sentence or sentences around the term in the record that holds it, with
  that record as its source; credential-shaped text is refused (kernel/redteam/masking.py, the secret scan's
  patterns), never kept and never given;
- ``add``: signed by a person as a developer, product owner, business owner or IT, recorded as
  ``context_knowledge_added``; ``retire``: the same, recorded as ``context_knowledge_retired`` (a retired note stays
  in the file, said retired, and reaches no agent);
- ``given(project)``: the notes each agent gets now, and ``lines(notes, surface)``: the brief's section "What the
  team told agents". The hand-off brief carries it (kernel/agent_bridge.py ``brief`` and ``render``), so the
  hand-off pack, the MCP hand-off tool and the hand-off dialog carry it with it; Ask Rihma says a note given to the
  assistant when asked why it did not know.

Reading writes nothing.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.people import is_person

FILE = "context_knowledge.json"
SURFACES = ("handoff", "mcp", "assistant")
SURFACE_LABEL = {"handoff": "the hand-off brief", "mcp": "the MCP tools", "assistant": "Ask Rihma"}
DEFAULT_SURFACES = ("handoff", "mcp")
WRITERS = ("developer", "product_owner", "business_owner", "it")
MAX_TEXT = 1000
MAX_TERM = 120
MAX_NOTES = 50            # notes given at once: an agent's brief stays a brief
SCOPE = "this project only"
SECTION = "What the team told agents"
_SENTENCE = re.compile(r"(?<=[.!?])\s+|\n{1,}")


class KnowledgeRefused(PermissionError):
    """A note written by no person, or by a persona that does not write knowledge for the agents: 403."""


def _records(project: Any) -> dict[str, str]:
    from kernel.context_chat import _records_text

    return _records_text(project)


def notes(project: Any, *, retired: bool = False) -> list[dict[str, Any]]:
    got = project.read(FILE, None)
    rows = [n for n in (got.get("notes") if isinstance(got, dict) else []) or [] if isinstance(n, dict)]
    return [n for n in rows if retired or not n.get("retired")]


def given(project: Any, surface: str | None = None) -> list[dict[str, Any]]:
    """The notes the agents get now (on ``surface``, when named), the newest last, at most MAX_NOTES."""
    rows = [n for n in notes(project) if surface is None or surface in (n.get("surfaces") or ())]
    return rows[-MAX_NOTES:]


def secret_in(text: str) -> bool:
    """Whether the text holds a credential the secret scan's patterns recognise (it would be masked)."""
    from kernel.redteam.masking import mask

    return mask(text) != text


def _strings(text: str) -> list[str]:
    """A record's words: the string values of a JSON record, or the text itself."""
    import json

    try:
        doc = json.loads(text)
    except ValueError:
        return [text]
    out: list[str] = []
    stack = [doc]
    while stack:
        v = stack.pop()
        if isinstance(v, str):
            out.append(v)
        elif isinstance(v, dict):
            stack.extend(reversed(list(v.values())))
        elif isinstance(v, list):
            stack.extend(reversed(v))
    return out


def _sentences(text: str, term: str) -> str:
    needle = term.lower()
    parts = [s.strip() for chunk in _strings(text) for s in _SENTENCE.split(chunk) if s.strip()]
    hit = [s for s in parts if needle in s.lower()]
    return " ".join(hit)[:MAX_TEXT]


def draft(project: Any, term: str) -> dict[str, Any]:
    """A note for ``term`` drafted from the record that holds it; ``text`` is empty when no record holds it."""
    term = _term(term)
    for where, text in _records(project).items():
        if term.lower() not in text.lower():
            continue
        said = _sentences(text, term)
        if said and secret_in(said):
            return {"term": term, "text": "", "source": where, "refused": "the record around it holds a credential: "
                                                                      "it is never given to an agent"}
        if said:
            return {"term": term, "text": said, "source": where, "refused": None}
    return {"term": term, "text": "", "source": "a person", "refused": None,
            "why": f"no record of this project mentions “{term}”: say what it means and give it"}


def _term(term: Any) -> str:
    t = " ".join(str(term or "").split()).strip("\"'“”")
    if not t:
        raise ValueError("name the term the agents should know")
    if len(t) > MAX_TERM:
        raise ValueError(f"a term is at most {MAX_TERM} characters")
    return t


def _surfaces(value: Any) -> list[str]:
    if value in (None, "", []):
        return list(DEFAULT_SURFACES)
    picked = [str(v).strip() for v in (value.split(",") if isinstance(value, str) else value) if str(v).strip()]
    unknown = [s for s in picked if s not in SURFACES]
    if unknown:
        raise ValueError(f"no surface {', '.join(unknown)}: one of {', '.join(SURFACES)}")
    return [s for s in SURFACES if s in picked]


def _signer(person: str, persona: str) -> None:
    if not is_person(person):
        raise KnowledgeRefused(f"{person!r} is not a person: a person gives the agents knowledge, an agent proposes it")
    if persona not in WRITERS:
        raise KnowledgeRefused("knowledge for the agents is given by a developer, a product owner, a business owner "
                               f"or IT, not {persona.replace('_', ' ')}")


def add(project: Any, *, term: str, text: str, person: str, persona: str, surfaces: Any = None,
        source: str | None = None, reason: str = "") -> dict[str, Any]:
    """A note given to the agents, signed, recorded as ``context_knowledge_added``."""
    from kernel.store import updating_json

    _signer(person, persona)
    term, body = _term(term), " ".join(str(text or "").split())
    if not body:
        raise ValueError("say what the agents should know about it")
    if len(body) > MAX_TEXT:
        raise ValueError(f"a note is at most {MAX_TEXT} characters")
    if secret_in(body) or secret_in(term):
        raise ValueError("refused: the note holds a credential; a secret is never given to an agent")
    chosen = _surfaces(surfaces)
    note = {"term": term, "text": body, "source": str(source or "a person")[:120], "surfaces": chosen,
            "by": {"person": person, "persona": persona}, "at": project.factory.clock.stamp(),
            "reason": str(reason or "")[:300], "retired": None}
    with updating_json(project.path(FILE), {"notes": []}) as doc:
        rows = doc.setdefault("notes", [])
        if len([n for n in rows if not n.get("retired")]) >= MAX_NOTES:
            raise ValueError(f"{MAX_NOTES} notes are given already: retire one first")
        note = {"id": f"K-{len(rows) + 1}", **note}
        rows.append(note)
    project.log("context_knowledge_added", {"id": note["id"], "term": term, "surfaces": chosen,
                                            "source": note["source"], "chars": len(body), "person": person,
                                            "persona": persona, "reason": note["reason"] or None})
    return note


def retire(project: Any, kid: str, *, person: str, persona: str, reason: str = "") -> dict[str, Any]:
    """A note no longer given to any agent, signed, recorded as ``context_knowledge_retired``."""
    from kernel.store import updating_json

    _signer(person, persona)
    with updating_json(project.path(FILE), {"notes": []}) as doc:
        note = next((n for n in doc.get("notes") or [] if n.get("id") == kid), None)
        if note is None:
            raise KeyError(f"no note {kid} in this project")
        if note.get("retired"):
            raise ValueError(f"{kid} is retired already")
        note["retired"] = {"person": person, "persona": persona, "at": project.factory.clock.stamp(),
                           "reason": str(reason or "")[:300]}
        out = dict(note)
    project.log("context_knowledge_retired", {"id": kid, "term": out["term"], "person": person, "persona": persona,
                                              "reason": str(reason or "")[:300] or None})
    return out


def lines(rows: list[dict[str, Any]] | None, surface: str = "handoff") -> list[str]:
    """The brief's section: each note given on ``surface``, as Markdown; nothing when none."""
    picked = [n for n in rows or [] if surface in (n.get("surfaces") or ())]
    if not picked:
        return []
    out = [f"## {SECTION}", ""]
    out += [f"- **{n['term']}**: {n['text']} ({n['id']}, from {n['source']})" for n in picked]
    return [*out, ""]


def by_ref(b: dict[str, Any]) -> list[dict[str, Any]]:
    """The MCP hand-off tool's notes beside its Markdown: one the Markdown carries by its id (said once), one given
    to the MCP tools only in full."""
    rows = [n for n in b.get("knowledge") or [] if "mcp" in (n.get("surfaces") or ())]
    return [{"id": n["id"], "term": n["term"]} if "handoff" in (n.get("surfaces") or ()) else
            {k: n[k] for k in ("id", "term", "text", "source")} for n in rows]


def view(project: Any) -> dict[str, Any]:
    """The Context view's card: every note (retired ones too, said so), the surfaces and who may give one."""
    rows = notes(project, retired=True)
    active = [n for n in rows if not n.get("retired")]
    return {"project": project.pid, "scope": SCOPE, "notes": rows, "active": len(active),
            "surfaces": [{"id": s, "label": SURFACE_LABEL[s]} for s in SURFACES],
            "default_surfaces": list(DEFAULT_SURFACES), "writers": list(WRITERS), "max_text": MAX_TEXT,
            "preview": "\n".join(lines(active)) or None, "section": SECTION}


__all__ = ["DEFAULT_SURFACES", "FILE", "SURFACES", "WRITERS", "KnowledgeRefused", "add", "by_ref", "draft", "given",
           "lines", "notes", "retire", "secret_in", "view"]
