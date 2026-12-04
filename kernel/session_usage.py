"""What each coding agent session used, day by day (FR-SWM2-AC-1, FR-SWM2-AC-7): the tokens a Claude Code or Codex
session spent, read from its own transcript, never guessed.

kernel/agent_sessions.py reads a session's head and its last half megabyte, which says how full its context is at
its last turn. This module reads the whole transcript once, then only what was added since:

- ``of_session(row)``: one session's usage, ``{measured, days: {YYYY-MM-DD: totals}, by_model: {model: totals},
  total, first_at, last_at, partial_from?, why?}`` where totals are ``{input, output, cache_read, cache_write,
  turns, tokens}``. For Claude Code the transcript is read forward from a remembered offset (a cache keyed by its
  path: what was read, the hour buckets, the message ids seen), so a later read parses only the new bytes. Only
  lines holding ``"usage"`` are parsed. Claude Code writes one assistant message once per content block with the
  same usage, so a turn is counted once by ``message.id`` and ``requestId``. The first read is capped at
  ``MAX_FIRST_BYTES`` from the end; anything older is said as ``partial_from``. For Codex the rollout file under
  ``~/.codex/sessions`` that names the session is read for its ``token_count`` events. Cursor keeps no token counts
  Rihmasto can read: not measured, with why, never 0;
- ``since(row, since)``: the totals per model from an hour on, for the swarm's cost in a window (kernel/swarm_cost.py);
- ``daily(project, days=7)``: every session of the project per day: the tokens, the sessions active that day, per
  tool, today's top session, and the sessions not measured;
- ``priced(usage, factory)``: the cost from Agent operations' price table (kernel/agentops_prices.py), per day and in
  all; a model with no price makes it not measured with why and how to price it (FR-AOP2's words), a local model
  costs nothing and says so, a plan's model is covered by the plan.

Reading only: it writes nothing.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

from kernel.graph_records import object_of

MAX_FIRST_BYTES = 64 * 1024 * 1024
FIELDS = ("input", "output", "cache_read", "cache_write", "turns")
CLAUDE_KEYS = (("input", "input_tokens"), ("output", "output_tokens"), ("cache_read", "cache_read_input_tokens"),
               ("cache_write", "cache_creation_input_tokens"))
NOT_READ = {"cursor": "Cursor keeps no token counts Rihmasto can read",
            "opencode": "OpenCode's sessions are not read by Rihmasto yet",
            "agy": "Antigravity CLI's sessions are not read by Rihmasto yet"}
_cache: dict[str, dict[str, Any]] = {}


def clear_cache() -> None:
    _cache.clear()


def zero() -> dict[str, int]:
    return dict.fromkeys(FIELDS, 0)


def tokens_of(t: dict[str, Any]) -> int:
    return sum(int(t.get(k) or 0) for k in ("input", "output", "cache_read", "cache_write"))


def _add(into: dict[str, int], more: dict[str, Any]) -> None:
    for k in FIELDS:
        into[k] = into.get(k, 0) + int(more.get(k) or 0)


# -- Claude Code: the transcript read forward ------------------------------------------------------------------------

def _state() -> dict[str, Any]:
    return {"size": 0, "offset": 0, "hours": {}, "seen": set(), "first_at": None, "last_at": None,
            "partial_from": None}


def _claude_row(st: dict[str, Any], o: dict[str, Any]) -> None:
    msg = object_of(o.get("message"))
    usage = msg.get("usage")
    if o.get("type") != "assistant" or not isinstance(usage, dict) or msg.get("model") == "<synthetic>":
        return
    key = (msg.get("id"), o.get("requestId"))
    if key[0]:
        if key in st["seen"]:
            return
        st["seen"].add(key)
    at = str(o.get("timestamp") or "")
    if len(at) < 13:
        return
    bucket = st["hours"].setdefault(at[:13], {}).setdefault(str(msg.get("model") or "unknown"), zero())
    _add(bucket, {k: usage.get(src) for k, src in CLAUDE_KEYS} | {"turns": 1})
    st["first_at"] = min(filter(None, (st["first_at"], at)))
    st["last_at"] = max(filter(None, (st["last_at"], at)))


def _parse(st: dict[str, Any], data: bytes) -> None:
    for raw in data.split(b"\n"):
        if b'"usage"' not in raw:
            continue
        try:
            o = json.loads(raw)
        except ValueError:
            continue
        if isinstance(o, dict):
            _claude_row(st, o)


def _read_claude(path: Path) -> dict[str, Any]:
    """The hour buckets of one transcript, reading only the bytes added since the last read."""
    size = path.stat().st_size
    key = str(path)
    st = _cache.get(key)
    if st is not None and size < st["size"]:      # rewritten: read again
        st = None
    if st is not None and size == st["size"]:
        return st
    fresh = st is None
    st = st or _state()
    start = max(0, size - MAX_FIRST_BYTES) if fresh else st["offset"]
    with path.open("rb") as fh:
        fh.seek(start)
        data = fh.read(size - start)
    if fresh and start > 0:
        cut = data.find(b"\n")
        data = data[cut + 1:] if cut >= 0 else b""
        start = size - len(data)
        st["partial_from"] = True
    end = data.rfind(b"\n") + 1               # a line still being written is read next time
    _parse(st, data[:end])
    st["offset"], st["size"] = start + end, size
    if st["partial_from"] is True:
        st["partial_from"] = st["first_at"] or "unknown"
    _cache[key] = st
    return st


# -- Codex: its rollout's token counts ------------------------------------------------------------------------------

def _codex_file(row: dict[str, Any], home: Path) -> Path | None:
    root = home / ".codex" / "sessions"
    sid = str(row.get("id") or "")
    if not sid or not root.is_dir():
        return None
    return next((p for p in root.rglob(f"*{sid}*.jsonl") if p.is_file()), None)


def _codex_one(info: dict[str, Any], last_total: dict[str, int]) -> dict[str, Any] | None:
    """One token_count event's own usage: its last turn's, or the step of its running total."""
    one = info.get("last_token_usage")
    tot = info.get("total_token_usage")
    if not isinstance(one, dict) and isinstance(tot, dict):
        one = {k: int(tot.get(k) or 0) - last_total.get(k, 0) for k in tot}
        last_total.update({k: int(v or 0) for k, v in tot.items()})
    return one if isinstance(one, dict) else None


def _codex_event(st: dict[str, Any], o: dict[str, Any], last_total: dict[str, int]) -> None:
    pl = object_of(o.get("payload"))
    info = object_of(pl.get("info"))
    one = _codex_one(info, last_total) if pl.get("type") == "token_count" and info else None
    if one is None:
        return
    at = str(o.get("timestamp") or "")
    if len(at) < 13:
        return
    cached = int(one.get("cached_input_tokens") or 0)
    bucket = st["hours"].setdefault(at[:13], {}).setdefault(str(pl.get("model") or "codex"), zero())
    _add(bucket, {"input": int(one.get("input_tokens") or 0) - cached, "cache_read": cached,
                  "output": int(one.get("output_tokens") or 0), "turns": 1})
    st["first_at"] = min(filter(None, (st["first_at"], at)))
    st["last_at"] = max(filter(None, (st["last_at"], at)))


def _read_codex(path: Path) -> dict[str, Any]:
    st = _state()
    last_total: dict[str, int] = {}
    with path.open("rb") as fh:
        for raw in fh:
            if b"token_count" not in raw:
                continue
            try:
                o = json.loads(raw)
            except ValueError:
                continue
            if isinstance(o, dict):
                _codex_event(st, o, last_total)
    return st


# -- one session -----------------------------------------------------------------------------------------------------

def buckets(row: dict[str, Any], *, home: Path | None = None) -> tuple[dict[str, Any] | None, str | None]:
    """The session's hour buckets (``{hour: {model: totals}}`` with first_at, last_at, partial_from), or None and
    why it is not measured."""
    from kernel.agent_sessions import user_home

    harness = str(row.get("harness") or "")
    try:
        if harness == "claude-code":
            path = Path(str(row.get("transcript") or ""))
            return (_read_claude(path), None) if row.get("transcript") and path.is_file() else \
                (None, "its session file could not be found on this computer")
        if harness == "codex":
            found = _codex_file(row, home if home is not None else user_home())
            return (_read_codex(found), None) if found else (None, "its Codex rollout file was not found")
    except OSError as exc:
        return None, f"its session file could not be read: {exc.strerror or exc}"
    label = row.get("harness_label") or harness or "this agent"
    return None, NOT_READ.get(harness, f"{label} keeps no token counts Rihmasto can read")


def _sum(hours: dict[str, dict[str, dict[str, int]]], keep: Any = None, day_models: dict | None = None
         ) -> tuple[dict, dict, dict]:
    days: dict[str, dict[str, int]] = {}
    by_model: dict[str, dict[str, int]] = {}
    total = zero()
    for hour, models in sorted(hours.items()):
        if keep is not None and not keep(hour):
            continue
        for model, t in models.items():
            _add(days.setdefault(hour[:10], zero()), t)
            _add(by_model.setdefault(model, zero()), t)
            _add(total, t)
            if day_models is not None:
                _add(day_models.setdefault(hour[:10], {}).setdefault(model, zero()), t)
    return days, by_model, total


def _with_tokens(d: dict[str, dict[str, int]]) -> dict[str, dict[str, int]]:
    return {k: v | {"tokens": tokens_of(v)} for k, v in d.items()}


def of_session(row: dict[str, Any], *, home: Path | None = None, days: int | None = None,
               now: str | None = None) -> dict[str, Any]:
    """One session's usage per day and per model (``days``: only the last so many days before ``now``)."""
    st, why = buckets(row, home=home)
    if st is None:
        return {"measured": False, "why": why, "days": {}, "by_model": {}, "total": None}
    keep = None
    if days:
        first = (_day(now) - dt.timedelta(days=days - 1)).isoformat()
        keep = (lambda hour: hour[:10] >= first)   # noqa: E731
    day_models: dict[str, dict[str, dict[str, int]]] = {}
    by_day, by_model, total = _sum(st["hours"], keep, day_models)
    out = {"measured": True, "days": _with_tokens(by_day), "by_model": _with_tokens(by_model), "day_models": day_models,
           "total": total | {"tokens": tokens_of(total)}, "first_at": st["first_at"], "last_at": st["last_at"]}
    if st.get("partial_from"):
        out["partial_from"] = st["partial_from"]
        out["partial"] = f"partial: only the last {MAX_FIRST_BYTES // (1024 * 1024)} MB of its session file were read"
    return out


def since(row: dict[str, Any], since_at: str, *, home: Path | None = None) -> dict[str, Any]:
    """The totals per model from ``since_at``'s hour on: {measured, by_model, total, partial?, why?}."""
    st, why = buckets(row, home=home)
    if st is None:
        return {"measured": False, "why": why, "by_model": {}, "total": None}
    hour = str(since_at)[:13]
    _, by_model, total = _sum(st["hours"], lambda h: h >= hour)
    out = {"measured": True, "by_model": _with_tokens(by_model), "total": total | {"tokens": tokens_of(total)}}
    if st.get("partial_from") and str(st["partial_from"]) > hour:
        out["partial"] = f"partial: only the last {MAX_FIRST_BYTES // (1024 * 1024)} MB of its session file were read"
    return out


def _day(now: str | None) -> dt.date:
    try:
        if now:
            return dt.datetime.fromisoformat(str(now).replace("Z", "+00:00")).date()
        return dt.datetime.now(dt.UTC).date()
    except ValueError:
        return dt.datetime.now(dt.UTC).date()


# -- every session of a project, per day ---------------------------------------------------------------------------

def _label(row: dict[str, Any]) -> str:
    return f"{row.get('harness_label') or row.get('harness')} {str(row.get('id') or '')[:8]}"


def _session_days(row: dict[str, Any], home: Path | None, first: str) -> dict[str, Any]:
    st, why = buckets(row, home=home)
    if st is None:
        return {"why": why}
    by_day, _, _ = _sum(st["hours"], lambda h: h[:10] >= first)
    return {"days": {d: tokens_of(t) for d, t in by_day.items()}}


def daily(project: Any, days: int = 7, *, home: Path | None = None, now: str | None = None) -> dict[str, Any]:
    """Every session of the project, per day over the last ``days`` days (today included)."""
    from kernel import agent_sessions

    now = now or project.factory.clock.stamp()
    today = _day(now)
    span = [(today - dt.timedelta(days=i)).isoformat() for i in range(days - 1, -1, -1)]
    found = agent_sessions.sessions(project, home=home)["sessions"]
    rows: list[dict[str, Any]] = []
    not_measured: list[dict[str, Any]] = []
    for s in found:
        got = _session_days(s, home, span[0])
        if "why" in got:
            not_measured.append({"lane": s["lane"], "label": _label(s), "tool": s["harness"], "why": got["why"]})
            continue
        rows.append({"lane": s["lane"], "label": _label(s), "tool": s["harness"], "days": got["days"],
                     "tokens_today": got["days"].get(span[-1], 0), "tokens": sum(got["days"].values())})
    by_day = [{"day": d, "tokens": sum(r["days"].get(d, 0) for r in rows),
               "sessions_active": sum(1 for r in rows if r["days"].get(d)),
               "by_tool": _per_tool(rows, d)} for d in span]
    top = max((r for r in rows if r["tokens_today"]), key=lambda r: r["tokens_today"], default=None)
    return {"measured": bool(rows), "days": days, "by_day": by_day, "today": by_day[-1] | {"top": top},
            "by_tool": _per_tool(rows, None), "sessions": sorted(rows, key=lambda r: -r["tokens"]),
            "not_measured": not_measured,
            "said": _said(by_day[-1], top, rows, not_measured)}


def _per_tool(rows: list[dict[str, Any]], day: str | None) -> dict[str, int]:
    out: dict[str, int] = {}
    for r in rows:
        n = r["days"].get(day, 0) if day else r["tokens"]
        if n:
            out[r["tool"]] = out.get(r["tool"], 0) + n
    return out


def _said(today: dict[str, Any], top: dict[str, Any] | None, rows: list, not_measured: list) -> str:
    if not rows:
        why = not_measured[0]["why"] if not_measured else "no coding agent session was seen on this project"
        return f"Agent token use is not measured: {why}."
    head = (f"Today the coding agents used {today['tokens']:,} tokens in {today['sessions_active']} session"
            f"{'s' if today['sessions_active'] != 1 else ''}")
    if top:
        head += f"; the most: {top['label']} ({top['tokens_today']:,})"
    tail = f" {len(not_measured)} session(s) not measured." if not_measured else ""
    return head + "." + tail


# -- what it cost -------------------------------------------------------------------------------------------------

def _price_one(model: str, t: dict[str, Any], prices: dict[str, Any]) -> dict[str, Any]:
    from kernel.pricing import price_run

    entry = (prices.get("models") or {}).get(model) or {}
    got = price_run(model, {"in": int(t.get("input") or 0) + int(t.get("cache_read") or 0)
                            + int(t.get("cache_write") or 0), "out": int(t.get("output") or 0),
                            "cached": int(t.get("cache_read") or 0)}, prices=prices)
    if got.get("measured") and entry.get("plan"):
        got["kind"] = "plan"
        got["plan"] = entry["plan"]
    return got


def priced(usage: dict[str, Any], factory: Any) -> dict[str, Any]:
    """What a session's usage cost: per day and in all, or not measured with why and how (never $0 for unknown)."""
    from kernel import agentops_prices
    from kernel.agentops import HOW_PRICE

    if not usage.get("measured"):
        return {"measured": False, "amount": None, "why": f"not measured: {usage.get('why')}", "how": None}
    prices = agentops_prices.load(factory)
    per_model = {m: _price_one(m, t, prices) for m, t in (usage.get("by_model") or {}).items()}
    missing = sorted(m for m, p in per_model.items() if not p.get("measured"))
    currency = prices.get("currency") or "USD"
    if missing:
        return {"measured": False, "amount": None, "currency": currency, "unpriced": missing, "how": HOW_PRICE,
                "why": f"not measured: {', '.join(missing)} has no price, set one on Agent operations"}
    amount = round(sum(p["amount"] for p in per_model.values()), 6)
    note = _note({p["kind"] for p in per_model.values()})
    return {"measured": True, "amount": amount, "currency": currency, "note": note, "by_day": _by_day(usage, prices),
            "by_model": {m: p["amount"] for m, p in per_model.items()}}


def _note(kinds: set[str]) -> str | None:
    """A local model costs nothing and says so; a plan's model is covered by the plan."""
    if kinds == {"local"}:
        return "runs locally"
    return "covered by the plan" if "plan" in kinds and kinds <= {"plan", "local"} else None


def _by_day(usage: dict[str, Any], prices: dict[str, Any]) -> dict[str, float]:
    return {d: round(sum(_price_one(m, t, prices)["amount"] for m, t in models.items()), 6)
            for d, models in (usage.get("day_models") or {}).items()}


__all__ = ["MAX_FIRST_BYTES", "buckets", "clear_cache", "daily", "of_session", "priced", "since", "tokens_of"]
