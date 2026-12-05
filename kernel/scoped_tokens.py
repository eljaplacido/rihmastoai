"""Scoped tokens a tool elsewhere presents at the intake door (C5): one store for every kind.

A relay on another machine reporting development events, a tool pushing insights: each holds a token that says
what it may send and where, made by a named person, shown once, and kept here only as its sha256 (as a reply link of
kernel/asks.py is). One table, ``KINDS``, says per kind:

- its ``prefix`` (``dr_``, ``xi_``), which also tells the kind of a token presented;
- who may issue and revoke it (``issuers``, from the factory: a team narrows it);
- how its scope is checked (``scope``: the kind's own function, which raises ``TokenRefused`` with why) and which of
  the scope's keys the ledger may hold (``logged``: names and ids, never an address, a path or a token);
- its lifetime in days (``days``: least, default, most), at most ``live`` live tokens per scope (0: no limit), and
  ``per_minute`` uses before a token waits (429);
- the ledger kinds of issuing and revoking, and whether the door also takes it as ``Authorization: Bearer`` when
  ``X-Rihmasto-Token`` is absent (``bearer``).

Each kind registers in its own marked block below. ``issue`` returns the token once; ``redeem`` compares hashes in
constant time and refuses an unknown, expired or revoked token, or one past its rate; ``used`` keeps counters;
``listed`` never shows a hash or a token. The store is ``_factory/scoped_tokens.json``.
"""

from __future__ import annotations

import datetime as dt
import hashlib
import hmac
import re
import secrets
import threading
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any

from kernel.machine_seen import stamp as _stamp

FILE = "scoped_tokens.json"
TOKEN = re.compile(r"([a-z]{2})_[A-Za-z0-9_-]{20,80}\Z")
KEEP_DAYS = 30                       # a revoked or expired row is listed this long, then dropped


class TokenRefused(ValueError):
    """A token not issued, not taken, or not valid now, with its HTTP status for the door."""

    def __init__(self, why: str, status: int = 401) -> None:
        super().__init__(why)
        self.status = status


Scope = Callable[[Any, dict[str, Any]], dict[str, Any]]      # (factory, scope asked) -> the scope kept


@dataclass(frozen=True)
class Kind:
    key: str                                     # "dev_relay"
    prefix: str                                  # "dr_": two lower-case letters and "_"
    label: str                                   # "relay token", in a sentence
    issuers: Callable[[Any], tuple[str, ...]]    # factory -> the personas who may issue and revoke it
    scope: Scope
    issued: str                                  # ledger kinds
    revoked: str
    logged: tuple[str, ...] = ()                 # scope keys the ledger may hold
    days: tuple[int, int, int] = (1, 30, 90)     # least, default, most
    live: int = 0                                # live tokens per scope at most (0: no limit)
    per_minute: int = 120
    bearer: bool = False                         # the door also takes Authorization: Bearer (no X-Rihmasto-Token)


KINDS: dict[str, Kind] = {}


def register(kind: Kind) -> Kind:
    """Add a kind to ``KINDS``; a key or prefix taken twice is refused."""
    if not re.fullmatch(r"[a-z]{2}_", kind.prefix):
        raise ValueError(f"a token prefix is two lower-case letters and '_': {kind.prefix!r}")
    if kind.key in KINDS or any(k.prefix == kind.prefix for k in KINDS.values()):
        raise ValueError(f"token kind {kind.key!r} or prefix {kind.prefix!r} is registered twice")
    KINDS[kind.key] = kind
    return kind


# Each area registers its kind between its own two markers (kernel/devlive_tokens.py, kernel/insight_import/push.py).
# >>> dev: development as it happens: the relay's token (FR-DEV3)
__import__("kernel.devlive_tokens")   # registers the relay token, dr_ (kernel/devlive_tokens.py)
# <<< dev

# >>> ins: insights from elsewhere: the push token (FR-INS4)
register(Kind(key="insight_push", prefix="xi_", label="push token",       # kernel/insight_import/push.py
              issuers=lambda factory: __import__("kernel.machines", fromlist=["editors"]).editors(factory),
              scope=lambda factory, s: __import__("kernel.insight_import.push", fromlist=["scope"]).scope(factory, s),
              issued="insight_token_made", revoked="insight_token_revoked", logged=("project", "feed"),
              days=(1, 90, 365), live=2, per_minute=30))
# <<< ins

# >>> w5-agent-delivery-asks: an agent's inbox (FR-XAG2) and a machine's remote hook (FR-RMN1)
__import__("kernel.ask_inbox")    # registers the inbox token, xq_ (kernel/ask_inbox.py)
__import__("kernel.nudge_pull")   # registers the pull token, np_ (kernel/nudge_pull.py)
# <<< w5-agent-delivery-asks


# -- the store ----------------------------------------------------------------------------------------------------

def _path(factory: Any, *, create: bool = True) -> Any:
    from kernel.learn import factory_project

    own = factory_project(factory, create=create)
    return own.path(FILE) if own is not None else None


def _now(factory: Any) -> dt.datetime:
    return factory.clock.now()


def _when(text: Any) -> dt.datetime | None:
    try:
        return dt.datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def _sha(token: str) -> str:
    """The only form a token is kept in."""
    return hashlib.sha256(bytes(token, "utf-8")).hexdigest()


def _kind(key: str) -> Kind:
    kind = KINDS.get(key)
    if kind is None:
        raise TokenRefused(f"there is no token kind {key!r}", 400)
    return kind


def _signed(factory: Any, kind: Kind, person: str, persona: str) -> None:
    from kernel.people import is_person

    if not is_person(person):
        raise TokenRefused(f"a {kind.label} is made by a named person", 403)
    allowed = kind.issuers(factory)
    if persona not in allowed:
        raise TokenRefused(f"a {kind.label} is made or revoked by {', '.join(allowed)}, not {persona}", 403)


def _live(row: dict[str, Any], now: dt.datetime) -> bool:
    until = _when(row.get("expires"))
    return not row.get("revoked") and until is not None and now < until


def _public(row: dict[str, Any], now: dt.datetime) -> dict[str, Any]:
    out = {k: v for k, v in row.items() if k != "sha"}
    out["state"] = "revoked" if row.get("revoked") else ("live" if _live(row, now) else "expired")
    return out


def _logged(kind: Kind, scope: dict[str, Any]) -> dict[str, Any]:
    return {k: scope[k] for k in kind.logged if k in scope}


def _ledger(factory: Any, event: str, payload: dict[str, Any]) -> None:
    from kernel.learn import factory_project

    factory_project(factory).log(event, payload)


def issue(factory: Any, key: str, scope: dict[str, Any], *, person: str, persona: str,
          days: int | None = None) -> dict[str, Any]:
    """A new token of kind ``key`` for ``scope``: ``{"id", "token" (shown once), "kind", "scope", "expires"}``.
    Signed by a person in one of the kind's issuers; the ledger names the id, the kind, the days and the logged
    scope."""
    kind = _kind(key)
    _signed(factory, kind, person, persona)
    least, default, most = kind.days
    life = default if days is None else days
    if isinstance(life, bool) or not isinstance(life, int) or not least <= life <= most:
        raise TokenRefused(f"a {kind.label} lasts {least} to {most} days", 400)
    kept = kind.scope(factory, dict(scope or {}))
    now = _now(factory)
    token = kind.prefix + secrets.token_urlsafe(32)
    row = {"id": f"{kind.prefix[:2].upper()}-{secrets.token_hex(3)}", "kind": kind.key, "sha": _sha(token),
           "scope": kept, "person": person, "persona": persona, "made_at": _stamp(now),
           "expires": _stamp(now + dt.timedelta(days=life)), "revoked": None, "last_used_at": None, "counts": {}}
    with _updating(factory) as doc:
        rows = doc.setdefault("tokens", [])
        same = [r for r in rows if r.get("kind") == kind.key and r.get("scope") == kept and _live(r, now)]
        if kind.live and len(same) >= kind.live:
            raise TokenRefused(f"at most {kind.live} live {kind.label}s for the same scope: revoke one first", 409)
        rows[:] = [r for r in rows if _kept(r, now)] + [row]
    _ledger(factory, kind.issued, {"token": row["id"], "kind": kind.key, "days": life, **_logged(kind, kept),
                                   "person": person, "persona": persona})
    return {"id": row["id"], "token": token, "kind": kind.key, "scope": kept, "expires": row["expires"]}


def _kept(row: dict[str, Any], now: dt.datetime) -> bool:
    """Whether an old row stays listed: live, or revoked or expired less than KEEP_DAYS ago."""
    ended = _when(row.get("revoked", {}).get("at") if row.get("revoked") else row.get("expires"))
    return ended is None or now - ended < dt.timedelta(days=KEEP_DAYS)


def _updating(factory: Any) -> Any:
    from kernel.store import updating_json

    return updating_json(_path(factory), {"tokens": []})


def _rows(factory: Any) -> list[dict[str, Any]]:
    from kernel.store import read_json

    path = _path(factory, create=False)
    if path is None:
        return []
    rows = (read_json(path, {"tokens": []}) or {}).get("tokens")
    return [r for r in rows if isinstance(r, dict)] if isinstance(rows, list) else []


def listed(factory: Any, key: str | None = None) -> list[dict[str, Any]]:
    """Every token (of ``key``), newest first, with its state; never a hash or a token. Reading creates nothing."""
    now = _now(factory)
    out = [_public(r, now) for r in _rows(factory) if key is None or r.get("kind") == key]
    return sorted(out, key=lambda r: str(r.get("made_at") or ""), reverse=True)


def revoke(factory: Any, key: str, tid: str, *, person: str, persona: str, why: str = "") -> dict[str, Any]:
    """Revoke token ``tid`` of kind ``key`` at once; signed by one of the kind's issuers; logged with its id."""
    kind = _kind(key)
    _signed(factory, kind, person, persona)
    now = _now(factory)
    with _updating(factory) as doc:
        row = next((r for r in doc.setdefault("tokens", []) if r.get("id") == tid and r.get("kind") == key), None)
        if row is None:
            raise TokenRefused(f"there is no {kind.label} {tid}", 404)
        if not row.get("revoked"):
            row["revoked"] = {"by": person, "persona": persona, "at": _stamp(now), "why": str(why or "")[:200]}
        public = _public(row, now)
    _ledger(factory, kind.revoked, {"token": tid, "kind": key, "person": person, "persona": persona})
    return public


class _Rate:
    """Uses per token in the last minute, in memory, for one server process."""

    def __init__(self) -> None:
        self.lock = threading.Lock()
        self.seen: dict[str, list[float]] = {}

    def take(self, tid: str, now: float, per_minute: int) -> bool:
        with self.lock:
            recent = [t for t in self.seen.get(tid, []) if now - t < 60]
            if len(recent) >= per_minute:
                self.seen[tid] = recent
                return False
            self.seen[tid] = [*recent, now]
            if len(self.seen) > 5000:
                for old in [k for k, v in self.seen.items() if not any(now - t < 60 for t in v)]:
                    self.seen.pop(old, None)
            return True


RATE = _Rate()


def kind_of(token: str) -> Kind | None:
    """The kind a token's prefix names, or None."""
    m = TOKEN.match(str(token or ""))
    return next((k for k in KINDS.values() if m and k.prefix == m.group(1) + "_"), None)


def redeem(factory: Any, token: str, *, kinds: tuple[str, ...] | None = None) -> dict[str, Any]:
    """The row ``token`` opens (without its hash), or TokenRefused: 401 not valid, 403 revoked or expired or of
    another kind, 429 past its kind's rate. Hashes are compared in constant time over every row."""
    kind = kind_of(token)
    if kind is None:
        raise TokenRefused("this token is not valid")
    if kinds is not None and kind.key not in kinds:
        raise TokenRefused(f"a {kind.label} is not taken here", 403)
    want = _sha(token)
    row = None
    for r in _rows(factory):
        if hmac.compare_digest(str(r.get("sha") or ""), want):
            row = r
    if row is None or row.get("kind") != kind.key:
        raise TokenRefused("this token is not valid")
    now = _now(factory)
    if row.get("revoked"):
        raise TokenRefused(f"this {kind.label} was revoked: ask for a new one", 403)
    if not _live(row, now):
        raise TokenRefused(f"this {kind.label} has expired: ask for a new one", 403)
    if not RATE.take(row["id"], now.timestamp(), kind.per_minute):
        raise TokenRefused(f"too many uses of this {kind.label}: wait a minute", 429)
    return _public(row, now)


def used(factory: Any, tid: str, **counts: int) -> None:
    """Add to a token's counters (``accepted=3, refused=1``) and note when it was last used."""
    now = _stamp(_now(factory))
    with _updating(factory) as doc:
        row = next((r for r in doc.setdefault("tokens", []) if r.get("id") == tid), None)
        if row is None:
            return
        row["last_used_at"] = now
        have = row.setdefault("counts", {})
        for name, n in counts.items():
            have[name] = int(have.get(name) or 0) + max(0, int(n))
