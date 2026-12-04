"""Who counts as an agent on the code host (FR-CLD1): shipped rules, identities people declare, and ignores.

Agents also work away from this computer: a cloud coding session that pushes a branch and opens a pull request, a
scheduled agent, a CI bot, an agent deployed as a service. Rihmasto recognises what they leave on the code host by
public signals, each said with the rule that matched it and whether it is certain or inferred:

- **shipped defaults** (``DEFAULT_RULES``, data only, scope ``default``): a session trailer or link
  (``Claude-Session:``, ``claude.ai/code/session_``, ``chatgpt.com/codex/tasks/``, ``cursor.com/agents``,
  ``app.devin.ai/sessions/``), a bot account (``copilot-swe-agent``, ``chatgpt-codex-connector``, ``dependabot``,
  ``renovate``, ``github-actions``, and any other ``[bot]``), a co-author trailer (``Co-Authored-By: Claude``,
  ``Copilot``, ``Cursor Agent``), and a branch prefix (``claude/``, ``codex/``, ``copilot/``, ``cursor/``: inferred);
- **declared identities**, for all projects (``_factory/cloud_agents.json``, kept by ``machines.editors``: a
  developer alone, IT in a team) or for one project (its ``cloud_agents.json``, by a developer, IT, the AI architect
  or operations), matching logins, trailers, labels, branch prefixes, session links or workflows;
- **ignored** names per project ("dependabot is not an agent here").

Precedence: an ignored name > declared for this project > declared for all projects > a session link or trailer >
a bot account > a co-author trailer > a label > a branch prefix. Logins are compared in one form (lower case, no
``app/`` prefix, no ``[bot]`` suffix), and a login rule matches a git commit's author name too. Emails are never a
match key. The ledger records an identity's name, scope, kind and how many values each key holds, never the values.
"""

from __future__ import annotations

import re
from typing import Any

from kernel import machines
from kernel.canon import DecisionRefused
from kernel.learn import factory_project
from kernel.people import PERSONAS, is_person
from kernel.store import read_json, updating_json

FILE = "cloud_agents.json"
KINDS = ("coding_agent", "scheduled", "ci_bot", "dependency_bot", "service")
MATCH_KEYS = ("logins", "trailers", "labels", "branch_prefixes", "session_links", "workflows")
CONFIDENCE = ("certain", "inferred")
SCOPES = ("project", "platform")
PROJECT_WRITERS = ("developer", "it", "ai_architect", "operations")
MAX_VALUES, MAX_VALUE = 12, 120
NAME = re.compile(r"[a-z0-9][a-z0-9._-]{0,40}\Z")
LOGIN = re.compile(r"(?:[A-Za-z0-9-]{1,39}(?:\[bot\])?|app/[A-Za-z0-9-]{1,60})\Z")
KEY_WORD = {"logins": "login", "trailers": "trailer", "labels": "label", "branch_prefixes": "branch prefix",
            "session_links": "session link", "workflows": "workflow"}
EMAIL = re.compile(r"\S+@\S+")
LINK = re.compile(r"https?://[^\s)<>\"']{4,300}")


def _rule(name: str, label: str, harness: str, kind: str, where: str | None, **match: list[str]) -> dict[str, Any]:
    return {"name": name, "label": label, "harness": harness, "kind": kind, "where": where, "match": match}


# Shipped defaults: public signals of agent products, in precedence order (session, bot account, co-author, branch).
DEFAULT_RULES: tuple[dict[str, Any], ...] = (
    _rule("claude-code", "Claude Code", "claude-code", "coding_agent", "cloud", trailers=["Claude-Session"],
          session_links=["claude.ai/code/session_"]),
    _rule("codex", "Codex", "codex", "coding_agent", "cloud", session_links=["chatgpt.com/codex/tasks/"]),
    _rule("cursor", "Cursor background agent", "cursor", "coding_agent", "cloud", session_links=["cursor.com/agents"]),
    _rule("devin", "Devin", "devin", "coding_agent", "cloud", session_links=["app.devin.ai/sessions/"]),
    _rule("copilot", "Copilot coding agent", "copilot", "coding_agent", "cloud", logins=["copilot-swe-agent"]),
    _rule("codex", "Codex", "codex", "coding_agent", "cloud", logins=["chatgpt-codex-connector"]),
    _rule("dependabot", "Dependabot", "dependabot", "dependency_bot", "cloud", logins=["dependabot"]),
    _rule("renovate", "Renovate", "renovate", "dependency_bot", "cloud", logins=["renovate"]),
    _rule("github-actions", "GitHub Actions", "github-actions", "ci_bot", "cloud", logins=["github-actions"]),
    _rule("claude-code", "Claude Code", "claude-code", "coding_agent", None, trailers=["Co-Authored-By: Claude"]),
    _rule("copilot", "Copilot coding agent", "copilot", "coding_agent", None, trailers=["Co-Authored-By: Copilot"]),
    _rule("cursor", "Cursor background agent", "cursor", "coding_agent", None,
          trailers=["Co-Authored-By: Cursor Agent"]),
    _rule("claude-code", "Claude Code", "claude-code", "coding_agent", None, branch_prefixes=["claude/"]),
    _rule("codex", "Codex", "codex", "coding_agent", None, branch_prefixes=["codex/"]),
    _rule("copilot", "Copilot coding agent", "copilot", "coding_agent", None, branch_prefixes=["copilot/"]),
    _rule("cursor", "Cursor background agent", "cursor", "coding_agent", None, branch_prefixes=["cursor/"]),
)
_GENERIC_BOT_AT = 9           # the generic "[bot]" rule sits after the named bots, before the co-author trailers


class IdentityRefused(ValueError):
    """An identity that is not taken, with the reason."""


# -- evidence ---------------------------------------------------------------------------------------------------

def login(value: Any) -> str:
    """A login in one form: lower case, no ``app/`` prefix, no ``[bot]`` suffix (gh says ``app/dependabot``, git
    says ``dependabot[bot]``)."""
    text = str(value or "").strip().lower()
    return text.removeprefix("app/").removesuffix("[bot]").strip()


def trailers(text: str) -> list[tuple[str, str]]:
    """``Key: value`` trailer lines of a commit message (its first 4 KB), keys in lower case."""
    out = []
    for raw in str(text or "")[:4096].replace("\x1d", "\n").splitlines():
        m = re.match(r"\s*([A-Za-z][A-Za-z0-9-]{1,40}):\s*(\S.{0,200})$", raw)
        if m:     # an email is never kept: "Co-Authored-By: Claude <...>" keeps "Claude"
            value = EMAIL.sub("", re.sub(r"<[^>]*>", "", m.group(2))).strip()
            out.append((m.group(1).lower(), value))
    return out


def links(text: str) -> list[str]:
    """The addresses a message or a body holds (its first 8 KB), for session links."""
    return LINK.findall(str(text or "")[:8192])[:40]


def evidence(*, logins: list[str] | None = None, author_name: str | None = None, text: str = "",
             labels: list[str] | None = None, branch: str | None = None, workflow: str | None = None,
             is_bot: bool = False) -> dict[str, Any]:
    """What an output shows of who made it; ``text`` (a message or a body) is read for trailers and links, then
    dropped."""
    return {"logins": [login(x) for x in logins or [] if login(x)], "author": login(author_name),
            "raw_logins": [str(x) for x in logins or [] if x], "author_raw": str(author_name or ""),
            "trailers": trailers(text), "links": links(text), "labels": [str(x).lower() for x in labels or []],
            "branch": str(branch or ""), "workflow": str(workflow or "").lower(), "is_bot": bool(is_bot)}


# -- matching ---------------------------------------------------------------------------------------------------

def _trailer_hit(spec: str, ev: dict[str, Any]) -> bool:
    key, _, start = spec.partition(":")
    key, start = key.strip().lower(), start.strip().lower()
    return any(k == key and v.lower().startswith(start) for k, v in ev["trailers"])


def _hit(key: str, value: str, ev: dict[str, Any]) -> bool:
    v = value.strip()
    if key == "logins":
        return login(v) in ev["logins"] or (bool(ev["author"]) and login(v) == ev["author"])
    if key == "trailers":
        return _trailer_hit(v, ev)
    if key == "labels":
        return v.lower() in ev["labels"]
    if key == "branch_prefixes":
        return bool(ev["branch"]) and ev["branch"].startswith(v)
    if key == "session_links":
        return any(v.lower() in u.lower() for u in ev["links"])
    return key == "workflows" and bool(ev["workflow"]) and ev["workflow"] == v.lower()


def _first_hit(identity: dict[str, Any], ev: dict[str, Any]) -> tuple[str, str] | None:
    for key in ("session_links", "trailers", "logins", "workflows", "labels", "branch_prefixes"):
        for value in (identity.get("match") or {}).get(key) or []:
            if _hit(key, str(value), ev):
                return key, str(value)
    return None


def _default_words(key: str, value: str) -> tuple[str, str]:
    """(matched_by, confidence) of a shipped rule's hit."""
    if key == "session_links":
        return "its session link", "certain"
    if key == "trailers" and ":" not in value:
        return f"its session trailer {value}", "certain"
    if key == "trailers":
        return f"the trailer {value}", "certain"
    if key == "logins":
        return f"the bot account {value}", "certain"
    if key == "labels":
        return f"the label {value} (inferred)", "inferred"
    return f"the branch prefix {value} (inferred)", "inferred"


def _generic_bot(ev: dict[str, Any]) -> dict[str, Any] | None:
    raw = next((x for x in [*ev["raw_logins"], ev["author_raw"]] if x.lower().endswith("[bot]")), None)
    if raw is None and not (ev["is_bot"] and ev["logins"]):
        return None
    name = login(raw) if raw else ev["logins"][0]
    if not NAME.match(name):
        return None
    return {"name": name, "label": name, "harness": "bot", "kind": "ci_bot", "where": "cloud",
            "matched_by": f"the bot account {name}", "confidence": "certain", "scope": "default", "operator": None}


def _found(identity: dict[str, Any], scope: str, words: str, confidence: str) -> dict[str, Any]:
    where = identity.get("where") or ("cloud" if identity.get("kind") in ("scheduled", "service") else None)
    return {"name": identity["name"], "label": identity.get("label") or identity["name"],
            "harness": identity.get("harness") or "custom", "kind": identity.get("kind") or "coding_agent",
            "where": where, "matched_by": words, "confidence": confidence, "scope": scope,
            "operator": identity.get("operator")}


def _declared(rules: dict[str, Any], ev: dict[str, Any]) -> dict[str, Any] | None:
    for scope, said in (("project", "declared for this project"), ("platform", "declared for all projects")):
        for identity in rules.get(scope) or []:
            hit = _first_hit(identity, ev)
            if hit:
                return _found(identity, scope, f"{said}: {KEY_WORD[hit[0]]} {hit[1]}", "certain")
    return None


def _shipped(ev: dict[str, Any]) -> dict[str, Any] | None:
    for i, rule in enumerate(DEFAULT_RULES):
        if i == _GENERIC_BOT_AT and (bot := _generic_bot(ev)):
            return bot
        hit = _first_hit(rule, ev)
        if hit:
            words, confidence = _default_words(*hit)
            return _found(rule, "default", words, confidence)
    return None


def attribute(ev: dict[str, Any], rules: dict[str, Any]) -> dict[str, Any] | None:
    """The agent an output is from, with the rule that matched in words and its confidence; None when no rule
    matches (a person's own work) or the agent it names is ignored on this project."""
    got = _declared(rules, ev) or _shipped(ev)
    if got is None or got["name"] in set(rules.get("ignored") or []):
        return None
    return got


# -- the identities, read and kept ---------------------------------------------------------------------------------

def _platform_path(factory: Any, create: bool = False) -> Any:
    fp = factory_project(factory, create=create)
    return fp.path(FILE) if fp is not None else None


def rules(factory: Any, project: Any = None) -> dict[str, Any]:
    """What ``attribute`` reads: the platform's and the project's identities, and the project's ignores."""
    path = _platform_path(factory)
    platform = (read_json(path, {}) or {}).get("identities") or [] if path is not None else []
    own = (project.read(FILE, {}) or {}) if project is not None else {}
    return {"platform": list(platform), "project": list(own.get("identities") or []),
            "ignored": list(own.get("ignored") or [])}


def _public(identity: dict[str, Any], scope: str) -> dict[str, Any]:
    keep = ("name", "label", "harness", "kind", "operator", "match", "note", "by", "persona", "at")
    return {k: identity.get(k) for k in keep if k in identity} | {"scope": scope}


def identities(factory: Any, project: Any = None) -> dict[str, Any]:
    """Every identity by scope, the project's ignores, and who may change each scope."""
    r = rules(factory, project)
    return {"default": [_public(x, "default") for x in DEFAULT_RULES] + [
        {"name": "any [bot] account", "label": "Any other bot account", "harness": "bot", "kind": "ci_bot",
         "match": {"logins": ["*[bot]"]}, "scope": "default"}],
        "platform": [_public(x, "platform") for x in r["platform"]],
        "project": [_public(x, "project") for x in r["project"]], "ignored": r["ignored"],
        "editors": {"platform": list(machines.editors(factory)), "project": list(PROJECT_WRITERS)}}


def may_write(factory: Any, scope: str, persona: str) -> str | None:
    """Why ``persona`` may not change identities at ``scope``, naming who may; None when it may."""
    allowed = machines.editors(factory) if scope == "platform" else PROJECT_WRITERS
    if persona in allowed:
        return None
    where = "all projects" if scope == "platform" else "this project"
    who = " or ".join(a.replace("_", " ") for a in allowed)
    return f"which accounts count as agents for {where} is kept by the {who} persona, not {persona.replace('_', ' ')}"


def _signed(factory: Any, scope: str, person: str, persona: str) -> None:
    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: an agent identity is kept by a named person")
    if persona not in PERSONAS:
        raise DecisionRefused(f"{persona!r} is not a persona")
    if scope not in SCOPES:
        raise IdentityRefused("an identity is kept for this project or for all projects (project, platform)")
    why = may_write(factory, scope, persona)
    if why:
        raise DecisionRefused(why)


def _text(value: Any, limit: int, what: str) -> str:
    text = " ".join(str(value or "").split())
    if len(text) > limit or any(ord(c) < 32 for c in text):
        raise IdentityRefused(f"{what} is one line of at most {limit} characters")
    return text


def _plain(key: str, item: Any) -> str:
    text = str(item or "")
    if not text.strip() or len(text) > MAX_VALUE or any(ord(c) < 32 or ord(c) == 127 for c in text):
        raise IdentityRefused(f"a {KEY_WORD[key]} is plain text of 1 to {MAX_VALUE} characters")
    text = text.strip()
    if key == "session_links" and not text.lower().startswith("https://"):
        raise IdentityRefused("a session link is the start of an https:// address")
    if key == "logins" and not LOGIN.match(text):
        raise IdentityRefused("a login is a GitHub account name (nightly-bot, renovate[bot] or app/renovate)")
    return text


def _values(key: str, raw: Any) -> list[str]:
    items = raw if isinstance(raw, list) else [raw] if isinstance(raw, str) else None
    if items is None or len(items) > MAX_VALUES:
        raise IdentityRefused(f"{KEY_WORD[key]}s are a list of at most {MAX_VALUES}")
    return [_plain(key, item) for item in items]


def _match(raw: Any) -> dict[str, list[str]]:
    if not isinstance(raw, dict) or set(raw) - set(MATCH_KEYS):
        raise IdentityRefused(f"what an identity matches is an object of {', '.join(MATCH_KEYS)}")
    match = {k: _values(k, v) for k, v in raw.items() if v not in (None, "", [])}
    if not any(match.values()):
        raise IdentityRefused("an identity matches at least one login, trailer, label, branch prefix, link or workflow")
    return match


def _plain_name(value: Any, default: str, why: str) -> str:
    name = str(value or default).strip().lower()
    if not NAME.match(name):
        raise IdentityRefused(why)
    return name


def checked(identity: Any) -> dict[str, Any]:
    """The identity as kept, or IdentityRefused saying why."""
    if not isinstance(identity, dict):
        raise IdentityRefused("an identity is an object with a name, a kind and what it matches")
    name = _plain_name(identity.get("name"), "",
                       "an identity's name is lower-case letters, digits, dots and hyphens (nightly-bot)")
    kind = identity.get("kind") or "coding_agent"
    if kind not in KINDS:
        raise IdentityRefused(f"an identity's kind is one of {', '.join(KINDS)}")
    harness = _plain_name(identity.get("harness"), "custom", "a harness is a plain name (claude-code, codex, custom)")
    match = _match(identity.get("match"))
    operator = identity.get("operator")
    if operator not in (None, "") and (not is_person(operator) or len(str(operator)) > 80):
        raise IdentityRefused("an identity's operator is a person's name")
    return {"name": name, "label": _text(identity.get("label") or name, 60, "a label"), "kind": kind,
            "harness": harness, "operator": operator or None, "match": match,
            "note": _text(identity.get("note"), 300, "a note")}


def _store(factory: Any, project: Any, scope: str) -> tuple[Any, Any]:
    """(the file the scope's identities are kept in, the ledger they are recorded in)."""
    if scope == "platform":
        fp = factory_project(factory)
        return fp.path(FILE), fp
    if project is None:
        raise IdentityRefused("an identity for this project needs a project")
    return project.path(FILE), project


def _record(where: Any, kind: str, rec: dict[str, Any], scope: str, person: str, persona: str) -> None:
    counts = {k: len(v) for k, v in (rec.get("match") or {}).items()}
    where.log(kind, {"name": rec["name"], "scope": scope, "kind": rec.get("kind"), "harness": rec.get("harness"),
                     "matches": counts, "person": person, "persona": persona})


def declare(factory: Any, project: Any, identity: dict[str, Any], *, scope: str, person: str,
            persona: str) -> dict[str, Any]:
    """Count an account, trailer, label, branch prefix, link or workflow as an agent, for one project or all."""
    _signed(factory, scope, person, persona)
    rec = checked(identity) | {"by": person, "persona": persona, "at": factory.clock.stamp()}
    path, ledger = _store(factory, project, scope)
    with updating_json(path, {"identities": []}) as doc:
        rows = [r for r in doc.setdefault("identities", []) if r.get("name") != rec["name"]]
        doc["identities"] = [*rows, rec]
    _record(ledger, "cloud_identity_declared", rec, scope, person, persona)
    where = "all projects" if scope == "platform" else "this project"
    return {"identity": _public(rec, scope), "said": f"{rec['label']} counts as an agent for {where}."}


def forget(factory: Any, project: Any, name: str, *, scope: str, person: str, persona: str) -> dict[str, Any]:
    _signed(factory, scope, person, persona)
    key = str(name or "").strip().lower()
    path, ledger = _store(factory, project, scope)
    with updating_json(path, {"identities": []}) as doc:
        rows = doc.setdefault("identities", [])
        gone = next((r for r in rows if r.get("name") == key), None)
        if gone is None:
            raise IdentityRefused(f"no identity {key!r} is declared for "
                                  f"{'all projects' if scope == 'platform' else 'this project'}")
        doc["identities"] = [r for r in rows if r.get("name") != key]
    _record(ledger, "cloud_identity_removed", gone, scope, person, persona)
    return {"removed": key, "scope": scope, "said": f"{gone.get('label') or key} no longer counts as an agent."}


def ignore(factory: Any, project: Any, name: str, *, on: bool, person: str, persona: str) -> dict[str, Any]:
    """Say an agent of the shipped rules or of all projects is not an agent on this project (or is again)."""
    _signed(factory, "project", person, persona)
    key = str(name or "").strip().lower()
    if not NAME.match(key):
        raise IdentityRefused("name the agent to ignore (dependabot, nightly-bot)")
    with updating_json(project.path(FILE), {"identities": []}) as doc:
        kept = [x for x in doc.get("ignored") or [] if x != key]
        doc["ignored"] = sorted([*kept, key]) if on else kept
    project.log("cloud_identity_ignored", {"name": key, "scope": "project", "on": bool(on), "person": person,
                                           "persona": persona})
    return {"name": key, "ignored": bool(on),
            "said": f"{key} is {'not an agent' if on else 'an agent again'} on this project."}


__all__ = ["CONFIDENCE", "DEFAULT_RULES", "FILE", "IdentityRefused", "KINDS", "MATCH_KEYS", "attribute", "checked",
           "declare", "evidence", "forget", "identities", "ignore", "login", "may_write", "rules"]
