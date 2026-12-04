"""Each role's model as it stands: its preset, its last Test, and the models whose runs have no price (FR-CNX1,
FB-0021, FB-0014).

Models setup's Test sends a role's endpoint a tiny prompt and says whether it answered. The answer used to vanish
with the page, so nobody could see later which roles were tested, when, and whether they answered. ``keep`` now
keeps each role's last Test in the home (``itdata/model_tests.json``: when, by whom, the model and host, the time it
took or the error, never a key); it is not a ledger record (a Test changes nothing). ``roles(factory)`` reads, per
role: the preset its endpoint matches (OpenCode Go, Ollama on this machine, a GPU machine on your network...), its last Test, and whether
that Test is still about the model the role uses now.

``unpriced(factory)`` says which models ran without a price, how many runs, and what Rihma can fill in itself:

- a model served on this machine or your own network costs no API money: **mark it local** (its runs count at 0);
- a model served through a subscription plan (OpenCode Go) is paid by the plan, not per token: **covered by the
  plan** (priced at 0 per token, said as covered, never as free);
- a model whose runs recorded no token counts cannot be priced by any table: said, with which runs;
- any other hosted model needs its published price per million tokens, which only a person can give: Rihma asks
  for those two figures and nothing else.

Each suggestion is the ``set_model_price`` operation (kernel/agentops_prices.py), signed when a person confirms it.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import urlsplit

from kernel.store import read_json, updating_json

FILE = "model_tests.json"
STALE_DAYS = 7
# A host whose models are paid by a subscription plan, not per token (the plan's name as people say it).
PLAN_HOSTS = {("opencode.ai", "/zen/go"): "OpenCode Go"}


def _path(factory: Any) -> Any:
    from kernel import itdata

    return itdata.state_path(factory, FILE)


def kept(factory: Any) -> dict[str, dict[str, Any]]:
    """Every role's last Test, by role."""
    got = read_json(_path(factory), {})
    return {k: v for k, v in got.items() if isinstance(v, dict)} if isinstance(got, dict) else {}


def keep(factory: Any, role: str, result: dict[str, Any], *, person: str) -> dict[str, Any]:
    """Keep a role's Test result (never a key: the result is already scrubbed of it by kernel/models_setup.py)."""
    row = {"ok": bool(result.get("ok")), "model": result.get("model"), "host": result.get("host"),
           "latency_ms": result.get("latency_ms"), "error": str(result.get("error") or "")[:300] or None,
           "at": factory.clock.stamp(), "by": person}
    diag = result.get("diagnosis")          # the cause and the fix, by rule (kernel/model_diagnose.py, FR-MDL1-AC-11)
    if isinstance(diag, dict) and not row["ok"]:
        row["diagnosis"] = {k: diag.get(k) for k in ("cause", "said", "fix", "proposal", "retry")}
    with updating_json(_path(factory), {}) as doc:
        doc[str(role)] = row
    return row


def preset_of(url: str | None, presets: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The preset an endpoint's address matches (its host and path), or None for an address set by hand."""
    parts = urlsplit(str(url or ""))
    for p in presets:
        base = urlsplit(str(p.get("base_url") or ""))
        if base.hostname and base.hostname == parts.hostname and parts.path.startswith(base.path.rstrip("/")):
            return {"id": p["id"], "label": p["label"]}
    return None


def plan_of(url: str | None) -> str | None:
    """The subscription plan an endpoint's models are paid by, or None."""
    parts = urlsplit(str(url or ""))
    return next((name for (host, path), name in PLAN_HOSTS.items()
                 if parts.hostname == host and parts.path.startswith(path)), None)


def _age_days(factory: Any, at: str | None) -> float | None:
    import datetime as dt

    if not at:
        return None
    try:
        then = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return None
    return (factory.clock.now() - then).total_seconds() / 86400


def test_state(factory: Any, role: dict[str, Any], test: dict[str, Any] | None) -> dict[str, Any]:
    """A role's Test in words: answered, failed, never tested, too old, or tested on another model than it uses now."""
    if not test:
        return {"state": "untested", "said": "never tested here: press Test"}
    days = _age_days(factory, test.get("at"))
    if test.get("model") and test["model"] != role.get("model"):
        return {"state": "untested", "said": f"tested on {test['model']}, and it uses {role.get('model')} now: "
                                             "press Test"}
    if not test.get("ok"):
        diag = test.get("diagnosis")
        said = (diag.get("said") if isinstance(diag, dict) else None) or test.get("error") or "no answer"
        return {"state": "failed", "said": f"failed its last Test: {said}"}
    if days is not None and days > STALE_DAYS:
        return {"state": "stale", "said": f"answered, {int(days)} days ago: Test again"}
    return {"state": "answered", "said": f"answered in {test.get('latency_ms')} ms"}


def roles(factory: Any, view: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Per role of Models setup's view: its preset, its last Test and that Test in words."""
    tests = kept(factory)
    out = {}
    for r in view.get("roles") or []:
        t = tests.get(r["role"])
        out[r["role"]] = {"preset": preset_of(r.get("url"), view.get("presets") or []), "plan": plan_of(r.get("url")),
                          "test": t, **test_state(factory, r, t)}
    return out


def summary(factory: Any, view: dict[str, Any]) -> dict[str, Any]:
    """How the roles stand together: how many answered, failed, were never tested; one line."""
    per = roles(factory, view)
    counts = {s: sum(1 for r in per.values() if r["state"] == s) for s in ("answered", "failed", "stale", "untested")}
    n = len(per)
    parts = [f"{counts['answered']} of {n} answered their last Test"]
    if counts["failed"]:
        parts.append(f"{counts['failed']} failed")
    if counts["stale"]:
        parts.append(f"{counts['stale']} tested over {STALE_DAYS} days ago")
    if counts["untested"]:
        parts.append(f"{counts['untested']} never tested")
    return {"roles": per, "counts": counts, "line": ", ".join(parts) + "."}


# -- the models whose runs have no price ---------------------------------------------------------------------------

def _endpoints_by_model() -> dict[str, dict[str, Any]]:
    """Each model the routing names (a role's or a fallback's), with its endpoint's address and locality."""
    from kernel import lanes
    from kernel.models_setup import is_local

    routing = lanes.read_routing() or {}
    eps = routing.get("endpoints") or {}
    out: dict[str, dict[str, Any]] = {}
    for spec in (routing.get("roles") or {}).values():
        for s in (spec, spec.get("fallback") or {}):
            if s.get("model") and s.get("endpoint") in eps:
                ep = eps[s["endpoint"]]
                row = {"url": ep.get("url"), "local": is_local(str(ep.get("url") or ""), ep), "endpoint": s["endpoint"]}
                # A model served by several endpoints (a role's own, and another role's fallback at the same server)
                # is local when any of them is: its runs cost no API money however they reached it.
                if str(s["model"]) not in out or (row["local"] and not out[str(s["model"])]["local"]):
                    out[str(s["model"])] = row
    return out


def _suggest(model: str, row: dict[str, Any], served: dict[str, Any] | None) -> dict[str, Any]:
    """What Rihma can fill in for one unpriced model, and the price it would set. A model already priced whose
    unpriced runs recorded no tokens gets no button again (the price is set; no price measures those runs)."""
    priced_runs = row["unpriced"] - row["no_tokens"]
    if row.get("priced") and not priced_runs:
        how = f"covered by {row['plan']}" if row.get("plan") else "marked local" if row.get("local") else "priced"
        return {"kind": "no_tokens", "label": None, "args": None,
                "said": f"{model} is {how} already; its {row['unpriced']} run(s) recorded no token counts, so no price "
                        "can measure them: its runs from now on are priced"}
    later = (f". Its {row['unpriced']} run(s) so far recorded no token counts, so this prices its runs from now on"
             if not priced_runs else "")
    if served and served["local"]:
        return {"kind": "local", "label": "Mark it local", "args": {"model": model, "local": True},
                "said": f"{model} is served on this machine or your own network: it costs no API money, so its "
                        "runs count at 0" + later}
    plan = plan_of(served["url"]) if served else None
    if plan:
        return {"kind": "plan", "label": f"Covered by {plan}", "args": {"model": model, "plan": plan},
                "said": f"{model} is served through {plan}, a subscription paid by the plan, not per token: Rihma "
                        "prices its tokens at 0 and says its cost is the plan's" + later}
    if not priced_runs:
        return {"kind": "no_tokens", "label": None, "args": None,
                "said": f"its {row['unpriced']} run(s) recorded no token counts: no price can measure them"}
    return {"kind": "ask", "label": "Price it", "args": None,
            "said": f"{model} is hosted and its price per million tokens is not known here: give its input and output "
                    "price once (from the provider's price page)"}


def unpriced(factory: Any, window: str = "30d", pid: str | None = None) -> dict[str, Any]:
    """The models whose runs have no price (every project's, or one project's), each with what Rihma can fill in
    itself; one line. Insights counts the runs with no price from here too (FR-SWO1)."""
    from kernel import agentops, agentops_prices

    prices = agentops_prices.load(factory)
    rows = agentops.run_rows(agentops.scope_of(factory, pid, window), prices)
    table = agentops_prices.summary(factory, rows, prices)
    served = _endpoints_by_model()
    out = []
    for m in table["models"]:
        if not m["unpriced"]:
            continue
        s = _suggest(m["model"], m, served.get(m["model"]))
        out.append({"model": m["model"], "runs": m["runs"], "unpriced": m["unpriced"], "no_tokens": m["no_tokens"],
                    "served": served.get(m["model"]), "suggest": s})
    runs = sum(m["unpriced"] for m in out)
    line = (f"{runs} run(s) of {len(out)} model(s) have no price in the last {window}: "
            + "; ".join(f"{m['model']} {m['unpriced']}" for m in out) + "." if out else
            f"Every run in the last {window} has a price.")
    return {"models": out, "runs": runs, "window": window, "line": line, "currency": table["currency"],
            "who": table["who"]}


__all__ = ["FILE", "keep", "kept", "plan_of", "preset_of", "roles", "summary", "test_state", "unpriced"]
