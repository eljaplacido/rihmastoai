"""Agent observability: what the IDE agents did in a project's repository, per project (FR-OBS1, FR-OBS2).

The owner (2026-11-24): "this should be a per-project view for the developer and maybe the IT persona; maybe not
on by default but a module to plug in, but still something embedded inside the platform."

The sessions are read from one of two sources. With no external service set, from **Rihmasto's own intake**
(kernel/agentobs/intake_source.py): the development buffer every harness reports into over OpenTelemetry, the relay
or ``rihma_dev_report``, attributed to the project by folder. With an external agent observability service set by
IT, from that service's read API (``client``), mapped to a project of its own. Either way only metadata is read
(what ran, where, how long, what failed and what it touched; never a prompt, a response or a line of source):

- **settings** (this file): the external service's address, set by IT, kept in the factory's own canon. A loopback
  or private address, or one IT declares private, is read at once; a hosted address only with IT's explicit consent,
  over https. A token is named by its environment variable, never kept. IT also sets, platform-wide, the marker file
  names that say a repository reports (``markers``), the catalog annotation key that names its project
  (``annotation``) and a setup note for the external service (``note``);
- ``client``: the read-only HTTP client; ``intake_source``: the same answers from Rihmasto's intake;
- ``mapping``: which external project is this project's (by the catalog annotation IT names, the git remote or the
  folder's name, chosen by a person, recorded), and whether the repository reports (generic markers, by file name
  or one settings file's keys: nothing run);
- ``view`` and ``derive``: the Agent sessions view; ``snapshot``: a person's or an automation's record of what it
  showed; ``feeds``: what Insights, Review, the agent channel, the copilot and the checks read from it;
- ``ask``: Ask Rihma's answers; ``cli``: ``rihmasto agentobs``.

Rihmasto is the system of record for decisions and evidence, not for telemetry (D-0017): nothing here copies the
events into a ledger, and the module is off until a person turns it on (kernel/modules.py, ``optin``). It installs
nothing in a repository: the setup steps are Rihmasto's own (Connect it, OpenTelemetry to the intake, the relay).
"""

from __future__ import annotations

import re
import urllib.parse
from typing import Any

from kernel.canon import DecisionRefused
from kernel.confidential import is_local
from kernel.people import is_person

MODULE = "agentobs"
VIEW = "agent_sessions"
SEES = ("developer", "it")                    # the personas the view is for
SETTERS = ("it",)                             # who sets the address, the markers, the annotation and the note
MAPPERS = ("developer", "it")                 # who maps a project and records a snapshot
FILE = "agentobs.json"
ENV_NAME = re.compile(r"[A-Z][A-Z0-9_]{1,63}\Z")
PLACEHOLDER_URL = "https://observability.example.internal"   # an example address, never a default
TOKEN_ENV_EXAMPLE = "AGENTOBS_TOKEN"
HUB = "the agent observability service"
DEFAULT_ANNOTATION = "rihmasto.dev/project"
ANNOTATION_KEY = re.compile(r"[a-z0-9.-]+/[a-z0-9-]+\Z")
MAX_MARKERS = 20
NOTE_LIMIT = 300


class HostedRefused(DecisionRefused):
    """A hosted hub address without IT's explicit consent."""


def module_on(target: Any) -> bool:
    """Whether the module is on for a project (its own set, or the factory's) or for the factory."""
    from kernel import modules

    return modules.is_on(target, MODULE)


def on_anywhere(factory: Any) -> bool:
    """Whether a person turned the module on for the factory or for any project."""
    from kernel.learn import FACTORY_PID

    return module_on(factory) or any(module_on(p) for p in factory.projects() if p.pid != FACTORY_PID)


def where(url: str, *, private: bool = False) -> str:
    """Where an address is: ``loopback``, ``private`` (a private network address or name), ``declared`` (IT says
    so) or ``hosted``."""
    host = (urllib.parse.urlsplit(url).hostname or "").lower()
    if host in ("localhost", "::1") or host.startswith("127."):
        return "loopback"
    if is_local(url):
        return "private"
    return "declared" if private else "hosted"


def check_url(url: str, *, private: bool = False, hosted: bool = False) -> str:
    """The address as kept, or why not: http(s), a host, no credentials, query or fragment in it; a hosted one only
    with consent and over https."""
    text = url.strip().rstrip("/")
    parts = urllib.parse.urlsplit(text)
    if parts.scheme not in ("http", "https") or not parts.hostname:
        raise ValueError(f"the service's address is an http or https URL, such as {PLACEHOLDER_URL}")
    if parts.username or parts.password or parts.query or parts.fragment:
        raise ValueError("the service's address holds no credentials, query or fragment: name a token's "
                         "environment variable instead")
    if where(text, private=private) == "hosted":
        if not hosted:
            raise HostedRefused(f"{text} is a hosted address: the service's records (file paths, session shapes) "
                                "would be read across the internet. IT consents explicitly to use it (`--hosted`, or "
                                "'I consent to a hosted service' in Settings), or declares it private when it is on "
                                "your own network")
        if parts.scheme != "https":
            raise ValueError("a hosted service is read over https only")
    return text


def settings(factory: Any) -> dict[str, Any]:
    """The settings: the external service's address (None until IT sets one; then the intake is read), the token's
    environment variable name, whether IT declared it private or consented to a hosted one, IT's marker names, the
    catalog annotation key and IT's setup note (platform-wide), and who set them."""
    from kernel.learn import factory_project

    store = factory_project(factory, create=False)
    saved = (store.read(FILE, None) if store is not None else None) or {}
    keys = ("url", "token_env", "private", "hosted_consent", "set_by", "persona", "at", "reason")
    out = {k: saved.get(k) for k in keys}
    out["where"] = where(out["url"], private=bool(out["private"])) if out["url"] else None
    out["markers"] = [str(m) for m in saved.get("markers") or []]
    out["annotation"] = str(saved.get("annotation") or DEFAULT_ANNOTATION)
    out["note"] = saved.get("note") or None
    out["scope"] = "platform-wide"
    return out


def check_markers(names: Any) -> list[str]:
    """IT's marker file names: at most 20 relative names, no '..', no absolute path."""
    if names is None:
        return []
    if isinstance(names, str):
        names = [n for n in names.split(",")]
    if not isinstance(names, list):
        raise ValueError("markers is a list of file names relative to a repository")
    out = []
    for raw in names:
        name = str(raw).strip().replace("\\", "/")
        if not name:
            continue
        if len(name) > 200 or name.startswith(("/", "~")) or re.match(r"[A-Za-z]:", name) or ".." in name.split("/"):
            raise ValueError(f"{name[:60]!r} is not a file name relative to a repository (no '..', no absolute path)")
        if name not in out:
            out.append(name)
    if len(out) > MAX_MARKERS:
        raise ValueError(f"at most {MAX_MARKERS} marker file names")
    return out


def check_annotation(key: Any) -> str:
    """The catalog annotation key that names a repository's project (rihmasto.dev/project by default)."""
    text = str(key or "").strip()
    if not text:
        return DEFAULT_ANNOTATION
    if not ANNOTATION_KEY.match(text):
        raise ValueError("the annotation key is lower-case domain/name, such as rihmasto.dev/project")
    return text


def _address(before: dict[str, Any], url: str | None, token_env: str | None, private: bool | None,
             hosted: bool) -> tuple[str | None, str, bool]:
    """The external address checked, its token's variable and whether it is private; ``None`` keeps them."""
    keep = url is None            # only the platform-wide keys change: the address and its token stay as they are
    address = str(before["url"] or "") if keep else str(url or "")
    env = (str(before["token_env"] or "") if keep else str(token_env or "")) if token_env is None else token_env
    env = env.strip()
    if env and not ENV_NAME.match(env):
        raise ValueError(f"the token is named by its environment variable ({TOKEN_ENV_EXAMPLE}), never given itself")
    priv = (bool(before["private"]) if keep else False) if private is None else bool(private)
    consented = hosted or bool(before["hosted_consent"] and address == before["url"])
    return (check_url(address, private=priv, hosted=consented) if address.strip() else None), env, priv


def _platform(before: dict[str, Any], markers: Any, annotation: str | None,
              note: str | None) -> tuple[list[str], str, str]:
    """IT's marker names, annotation key and note, checked; ``None`` keeps each."""
    marks = before["markers"] if markers is None else check_markers(markers)
    key = before["annotation"] if annotation is None else check_annotation(annotation)
    said = (str(before["note"] or "") if note is None else str(note)).strip()
    if len(said) > NOTE_LIMIT:
        raise ValueError(f"IT's note is at most {NOTE_LIMIT} characters")
    return marks, key, said


def set_settings(factory: Any, *, person: str, persona: str, url: str | None = None, token_env: str | None = None,
                 private: bool | None = None, hosted: bool = False, reason: str = "", markers: Any = None,
                 annotation: str | None = None, note: str | None = None) -> dict[str, Any]:
    """IT sets (or, with an empty address, clears) the external service's address, and the platform-wide markers,
    annotation key and note; recorded in the factory's ledger. ``None`` keeps a setting as it is. The token's value
    is never read here, kept or recorded: only its environment variable's name."""
    from kernel.learn import factory_project

    if not is_person(person):
        raise DecisionRefused(f"{person!r} is not a person: agent observability is set by a named person")
    if persona not in SETTERS:
        raise DecisionRefused(f"a {persona} may not set agent observability's settings; IT does")
    before = settings(factory)
    kept, env, private = _address(before, url, token_env, private, hosted)
    marks, key, said = _platform(before, markers, annotation, note)
    store = factory_project(factory)
    at = factory.clock.stamp()
    consent = ({"by": person, "persona": persona, "at": at} if hosted else before["hosted_consent"]) \
        if kept and where(kept) == "hosted" else None
    doc = {"url": kept, "token_env": env or None, "private": bool(private and kept), "hosted_consent": consent,
           "set_by": person, "persona": persona, "at": at, "reason": reason.strip()[:300], "markers": marks,
           "annotation": key, "note": said or None}
    store.write(FILE, doc)
    store.log("agentobs_settings_set", {"url": kept, "token_env": doc["token_env"], "private": doc["private"],
                                        "hosted_consent": consent is not None, "where": where(kept, private=private)
                                        if kept else None, "person": person, "persona": persona,
                                        "reason": doc["reason"], "markers": marks, "annotation": key,
                                        "note": doc["note"]})
    return settings(factory)
