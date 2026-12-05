"""The link from a project to the board it keeps outside git (FR-XBD1-AC-1): which board, how to reach it, how its
words map to the Board's columns and which way changes flow.

Per project, in Rihmasto's own records (``board_link.json``)::

    {kind, address, token_env, direction, status_map, by, at}

- ``kind``: ``github_issues`` or ``github_project`` (read and written with gh's own sign-in), ``github_api`` (GitHub
  over its API with a token), ``jira``, ``linear``, ``agent`` (a board only a coding agent reaches: a Claude artifact,
  Notion, a tracker behind an agent's own connector; the agent carries the plan and reports back) or ``import`` (an
  export a person imports);
- ``token_env``: the **name** of an environment variable that holds the token, never a value; the value is read at
  call time and never stored, logged or echoed. With none, the platform-wide reference for the kind applies;
- ``direction``: ``pull`` (read only), ``push`` or ``both``;
- ``status_map``: the board's own word -> backlog | in_progress | review | done.

Platform-wide, in Rihmasto's own project (``board_link_defaults.json``): a default ``status_map`` and a credential
reference per kind (``env:NAME``). ``get`` says which applies to the project: its own map, the platform-wide one or
the built-in words. It is pre-filled from a board the latest scan found named in a skill or document.

``set`` and ``unset`` are signed by a person (``LINKERS``) and recorded as ``board_linked`` / ``board_unlinked``;
``set_defaults`` as ``board_link_defaults_set`` on Rihmasto's own record. Reading writes nothing.
"""

from __future__ import annotations

import os
import re
from typing import Any
from urllib.parse import urlsplit

from kernel.work_structures import COLUMNS

FILE = "board_link.json"
DEFAULTS = "board_link_defaults.json"
KINDS = {"github_issues": "GitHub issues (through gh's own sign-in)",
         "github_project": "a GitHub project (through gh's own sign-in)",
         "github_api": "GitHub over its API (a token)", "jira": "Jira (a token)", "linear": "Linear (a token)",
         "agent": "a board only a coding agent reaches (it carries the plan and reports back)",
         "import": "an export a person imports"}
TOKEN_KINDS = ("github_api", "jira", "linear")
DIRECTIONS = ("pull", "push", "both")
LINKERS = ("developer", "product_owner", "it", "business_owner")
TOKEN_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,63}\Z")
REF = re.compile(r"env:([A-Z][A-Z0-9_]{1,63})\Z")
MAX_MAP = 60
SECRETISH = re.compile(r"(?:token|key|secret|password|passwd|sig|auth)=", re.I)
TRACKER_KIND = {"a GitHub project": "github_project", "Jira": "jira", "Linear": "linear"}


class LinkRefused(ValueError):
    """A link that may not be kept: a value where a name belongs, a secret in an address (400)."""


def _signed(person: str, persona: str) -> str:
    """Who signs: a named person in a persona that links boards; else DecisionRefused (403)."""
    from kernel.canon import DecisionRefused
    from kernel.people import is_person

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: a board is linked by a named person, an agent proposes it")
    if persona not in LINKERS:
        raise DecisionRefused(f"a developer, product owner, business owner or IT links a board, not a "
                          f"{persona.replace('_', ' ')}")
    return person.strip()


def _factory_read(factory: Any) -> dict[str, Any]:
    from kernel.learn import factory_project

    fp = factory_project(factory, create=False)
    got = fp.read(DEFAULTS, {}) if fp is not None else {}
    return got if isinstance(got, dict) else {}


def clean_map(raw: Any) -> dict[str, str]:
    """A status map: each board word (short, plain) to one of the Board's columns; anything else is refused."""
    if raw in (None, ""):
        return {}
    if not isinstance(raw, dict) or len(raw) > MAX_MAP:
        raise ValueError(f"status_map maps each board word to {', '.join(COLUMNS)} (at most {MAX_MAP} words)")
    out = {}
    for k, v in raw.items():
        word, col = " ".join(str(k).split()).lower()[:40], str(v).strip().lower()
        if not word or col not in COLUMNS:
            raise ValueError(f"status_map: {k!r} -> {v!r}: a board word maps to {', '.join(COLUMNS)}")
        out[word] = col
    return out


def _address(kind: str, raw: Any) -> str:
    text = " ".join(str(raw or "").split())[:500]
    if kind == "import" and not text:
        return ""
    if not text:
        raise ValueError("say the board's address (its URL, owner/repo, or the Jira or Linear project key)")
    parts = urlsplit(text) if "://" in text else None
    if parts is not None and (parts.username or parts.password or SECRETISH.search(parts.query or "")):
        raise LinkRefused("the address carries a secret: keep the token in an environment variable and name it")
    return text


def _token_env(raw: Any) -> str:
    name = str(raw or "").strip()
    if name.startswith("env:"):
        name = name[4:]
    if name and not TOKEN_NAME.match(name):
        raise LinkRefused("token_env is the NAME of an environment variable (such as JIRA_TOKEN), never its value")
    return name


def detected(project: Any) -> list[dict[str, Any]]:
    """Boards the latest scan found named in a skill or document, each with the kind it would be linked as."""
    from kernel import project_scan

    doc = project_scan.latest(project) or {}
    out = []
    for b in (doc.get("structure") or {}).get("boards") or []:
        url = str(b.get("url") or "")
        kind = "github_project" if "github.com" in url and "/projects/" in url else \
            TRACKER_KIND.get(str(b.get("tracker")), "agent")
        out.append({"url": url, "tracker": b.get("tracker"), "path": b.get("path"), "line": b.get("line"),
                    "kind": kind})
    return out[:10]


def platform(factory: Any) -> dict[str, Any]:
    """The platform-wide defaults: the status map and a credential reference per kind (names only)."""
    got = _factory_read(factory)
    creds = {k: str(v) for k, v in (got.get("credentials") or {}).items() if k in KINDS and REF.match(str(v))}
    return {"status_map": clean_map(got.get("status_map") or {}), "credentials": creds, "by": got.get("by"),
            "scope": "Every project (platform-wide)"}


def credential(project: Any, link: dict[str, Any]) -> str | None:
    """The environment variable's NAME this link reads its token from: its own, else the platform's for the kind."""
    own = str(link.get("token_env") or "")
    if own:
        return own
    m = REF.match(platform(project.factory)["credentials"].get(str(link.get("kind")), ""))
    return m.group(1) if m else None


def token(project: Any, link: dict[str, Any]) -> str | None:
    """The token's value, read now from the environment; never kept, logged or returned by a reader."""
    name = credential(project, link)
    return os.environ.get(name) if name else None


def get(project: Any) -> dict[str, Any]:
    """The project's link as the panel shows it, with which status map applies and the boards the scan found."""
    own = project.read(FILE, {}) or {}
    own = own if isinstance(own, dict) else {}
    plat = platform(project.factory)
    mine = clean_map(own.get("status_map") or {})
    used, scope = (mine, "this project only") if mine else (plat["status_map"], "every project (platform-wide)") \
        if plat["status_map"] else ({}, "the Board's own words (none set)")
    found = detected(project)
    out = {"project": project.pid, "linked": bool(own.get("kind")), "kind": own.get("kind"),
           "kind_said": KINDS.get(str(own.get("kind")), ""), "address": own.get("address") or "",
           "token_env": own.get("token_env") or "", "direction": own.get("direction") or "both",
           "status_map": used, "status_map_scope": scope, "own_map": mine, "platform": plat,
           "link_scope": "this project only", "by": own.get("by"), "at": own.get("at"),
           "kinds": KINDS, "directions": list(DIRECTIONS), "detected": found}
    name = credential(project, own) if own.get("kind") in TOKEN_KINDS else None
    out["token"] = ({"name": name, "set": bool(os.environ.get(name)), "from": "this project" if own.get("token_env")
                     else "every project (platform-wide)"} if name else
                    {"name": None, "set": False, "needed": own.get("kind") in TOKEN_KINDS})
    if not out["linked"] and found:
        out["suggested"] = {"kind": found[0]["kind"], "address": found[0]["url"],
                            "said": f"named in {found[0]['path']}:{found[0]['line']}"}
    return out


def set_link(project: Any, fields: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """Link (or change) the project's board; signed and recorded as ``board_linked``."""
    who = _signed(person, persona)
    kind = str(fields.get("kind") or "").strip()
    if kind not in KINDS:
        raise ValueError(f"kind is one of {', '.join(KINDS)}")
    direction = str(fields.get("direction") or "both").strip()
    if direction not in DIRECTIONS:
        raise ValueError(f"direction is one of {', '.join(DIRECTIONS)}")
    if kind == "import" and direction != "pull":
        direction = "pull"     # an imported export is read only: nothing is written to a file someone exported
    rec = {"kind": kind, "address": _address(kind, fields.get("address")), "token_env": _token_env(fields.get(
        "token_env")), "direction": direction, "status_map": clean_map(fields.get("status_map")),
           "by": {"person": who, "persona": persona}, "at": project.factory.clock.stamp()}
    was = project.read(FILE, {}) or {}
    project.write(FILE, rec)
    project.log("board_linked", {"kind": kind, "address": rec["address"], "direction": direction,
                                 "token_env": rec["token_env"] or None, "words": len(rec["status_map"]),
                                 "changed": bool(was.get("kind")), "person": who, "persona": persona})
    return get(project)


def unset(project: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Unlink the board: the link is removed, what was pulled stays as it was read; recorded as ``board_unlinked``."""
    who = _signed(person, persona)
    was = project.read(FILE, {}) or {}
    if not was.get("kind"):
        raise ValueError("no board is linked to this project")
    project.path(FILE).unlink(missing_ok=True)
    project.log("board_unlinked", {"kind": was.get("kind"), "address": was.get("address"), "person": who,
                                   "persona": persona})
    return get(project)


def set_defaults(factory: Any, fields: dict[str, Any], *, person: str, persona: str) -> dict[str, Any]:
    """The platform-wide status map and credential references; signed on Rihmasto's own record."""
    from kernel.learn import factory_project

    who = _signed(person, persona)
    got = _factory_read(factory)
    if "status_map" in fields:
        got["status_map"] = clean_map(fields.get("status_map"))
    creds = fields.get("credentials")
    if creds is not None:
        if not isinstance(creds, dict) or any(k not in KINDS or not REF.match(str(v)) for k, v in creds.items()):
            raise LinkRefused("credentials name a reference per kind (env:NAME), never a value")
        got["credentials"] = {k: str(v) for k, v in creds.items()}
    got["by"] = {"person": who, "persona": persona, "at": factory.clock.stamp()}
    fp = factory_project(factory)
    fp.write(DEFAULTS, got)
    fp.log("board_link_defaults_set", {"words": len(got.get("status_map") or {}),
                                       "kinds": sorted(got.get("credentials") or {}), "person": who,
                                       "persona": persona})
    return platform(factory)


def link_of(project: Any) -> dict[str, Any]:
    """The stored link (what an adapter reads), empty when none."""
    got = project.read(FILE, {}) or {}
    return got if isinstance(got, dict) else {}


__all__ = ["DIRECTIONS", "KINDS", "LINKERS", "LinkRefused", "clean_map", "credential", "detected", "get", "link_of",
           "platform", "set_defaults", "set_link", "token", "unset"]
