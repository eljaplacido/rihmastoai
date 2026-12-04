"""Operational figures of a running service (FR-ITO1): its uptime, its error rate and its database replication.

- **uptime**: the share of passed runs of the project's enabled app, probe and destinations checks over a window
  (``window_days`` 30), from the results Health keeps (kernel/checks/store.py). Each source's count is said, and its
  gaps (runs that could not measure, which count neither way). Failed under ``fail_pct`` (99.0), a warning under
  ``warn_pct`` (99.9); "not measured" with why below ``min_runs`` (12) runs or with no such check enabled;
- **error_rate**: the service's own figures from a declared ``metrics_url``: JSON (``requests`` and ``errors``, or
  ``error_rate`` as a fraction) or Prometheus text (``http_requests_total`` by status, the 5xx share; or
  ``<name>_errors_total`` over ``<name>_requests_total``), against ``max_error_pct`` (1.0, a warning at half). It
  says the window it read (a JSON ``window``, else "since the counters started"). "Not measured" with no
  ``metrics_url``, with how to expose one;
- **replication**: each declared replica (``replicas``: ``host:port`` or ``postgres://host:port``,
  ``mysql://host:port``; ``kind`` postgres or mysql when the entry names no scheme) answers its protocol's first round
  trip, the same handshake as the database check (no credential, no driver). Lag comes from a ``status_url`` (JSON
  ``replication_lag_s`` or ``seconds_behind_master``, or Prometheus ``pg_replication_lag`` or
  ``mysql_slave_status_seconds_behind_master``, the largest) against ``max_lag_s`` (30); with no ``status_url`` lag
  is "not measured": Rihmasto signs in to no database server.

Each reaches only the addresses it is given and sends no credential; a failure carries its remedy key, so it opens an
incident like the other infrastructure checks (kernel/itops_heal.py).
"""

from __future__ import annotations

import datetime as dt
import json
import math
import re
import urllib.error
from typing import Any

from kernel.checks import Check, Ctx, infra, infra_settings, not_measured, result
from kernel.checks import infra_targets as tg

SOURCES = ("app", "probe", "destinations")
PROM = re.compile(r"^([a-zA-Z_:][\w:]*)(\{[^}]*\})?\s+([-+0-9.eE]+|NaN|\+Inf)(?:\s+\d+)?$")
LAG_JSON = ("replication_lag_s", "seconds_behind_master")
LAG_PROM = ("pg_replication_lag", "mysql_slave_status_seconds_behind_master")


def _num(value: Any) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    val = float(value)
    return val if math.isfinite(val) else None


def decimal(ctx: Ctx, key: str, default: float) -> float:
    """A setting that is a number (a whole one, or a decimal as text: "99.5")."""
    value = ctx.config.get(key, default)
    try:
        if isinstance(value, bool):
            raise ValueError
        val = float(value)
        if not math.isfinite(val):
            raise ValueError
        return val
    except (TypeError, ValueError):
        raise ValueError(f"{key} is a number") from None


# -- uptime -----------------------------------------------------------------------------------------------------

def _window_rows(ctx: Ctx, days: int) -> dict[str, list[dict[str, Any]]]:
    from kernel.checks import store

    since = ctx.project.factory.clock.now() - dt.timedelta(days=days)
    keys = [k for k, e in store.enabled(ctx.project).items() if e.get("kind") in SOURCES]
    out: dict[str, list[dict[str, Any]]] = {}
    for key in keys:
        rows = [r for r in store.results(ctx.project, key, 5000) if (at := _stamp(r.get("at"))) and at >= since]
        out[key] = rows
    return out


def _stamp(value: Any) -> dt.datetime | None:
    try:
        got = dt.datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None
    return got if got.tzinfo else got.replace(tzinfo=dt.UTC)


def uptime(ctx: Ctx) -> dict[str, Any]:
    days, least = infra.number(ctx, "window_days", 30), infra.number(ctx, "min_runs", 12)
    fail, warn = decimal(ctx, "fail_pct", 99.0), decimal(ctx, "warn_pct", 99.9)
    by = _window_rows(ctx, days)
    if not by:
        return not_measured("no app, probe or destinations check is enabled on this project to count its runs "
                            "(enable the app check with the service's health address, then uptime counts its runs)")
    lines, passed, failed = [], 0, 0
    for key, rows in sorted(by.items()):
        p = sum(1 for r in rows if r.get("verdict") == "passed")
        f = sum(1 for r in rows if r.get("verdict") == "failed")
        gaps = len(rows) - p - f
        passed, failed = passed + p, failed + f
        lines.append(f"{key}: {p} passed, {f} failed" + (f", {gaps} not measured (gaps)" if gaps else "")
                     + f" in {days} days")
    runs = passed + failed
    data = {"window_days": days, "runs": runs, "sources": sorted(by)}
    if runs < least:
        return not_measured(f"{runs} measured run(s) in {days} days, fewer than {least}: uptime needs at least "
                            f"{least} (schedule the app check every hour, or lower min_runs)", lines, **data)
    pct = round(passed * 100 / runs, 3)
    data["uptime_pct"] = pct
    if pct < fail:
        return result("failed", f"uptime {pct}% over {days} days, under {fail}% ({failed} failed run(s) of {runs})",
                      lines, remedy="uptime", **data)
    warning = [f"uptime {pct}% is under the warning level {warn}%"] if pct < warn else []
    return result("passed", f"uptime {pct}% over {days} days ({runs} runs)" + (f"; warning: {warning[0]}"
                                                                               if warning else ""),
                  lines, warning=warning, **data)


# -- the service's own metrics ----------------------------------------------------------------------------------

def prometheus(text: str) -> list[tuple[str, dict[str, str], float]]:
    """Each sample of a Prometheus text exposition: its name, labels and value (comments and bad lines skipped)."""
    out = []
    for line in text.splitlines():
        m = PROM.match(line.strip())
        if not m or line.startswith("#"):
            continue
        labels = dict(re.findall(r'(\w+)="([^"]*)"', m.group(2) or ""))
        try:
            val = float(m.group(3))
        except ValueError:
            continue
        if not math.isfinite(val):
            continue
        out.append((m.group(1), labels, val))
    return out


def _from_json(doc: dict[str, Any]) -> tuple[float | None, str]:
    window = str(doc.get("window") or "the window the service reports")
    req, err = _num(doc.get("requests")), _num(doc.get("errors"))
    if req is not None and err is not None:
        return (round(err * 100 / req, 3) if req else None), f"{int(err)} errors of {int(req)} requests, {window}"
    rate = _num(doc.get("error_rate"))
    if rate is not None:
        return round(rate * 100, 3), f"error_rate {doc['error_rate']}, {window}"
    return None, "the JSON has neither requests and errors nor error_rate"


def _from_prometheus(samples: list[tuple[str, dict[str, str], float]]) -> tuple[float | None, str]:
    http = [(lab, v) for name, lab, v in samples if name == "http_requests_total"]
    if http:
        total = sum(v for _, v in http)
        bad = sum(v for lab, v in http if str(lab.get("status") or lab.get("code") or "").startswith("5"))
        return (round(bad * 100 / total, 3) if total else None), \
            f"{int(bad)} 5xx of {int(total)} requests (http_requests_total), since the counters started"
    sums: dict[str, float] = {}
    for name, _, v in samples:
        sums[name] = sums.get(name, 0.0) + v
    for name in sums:
        if name.endswith("_errors_total") and (req := name[: -len("_errors_total")] + "_requests_total") in sums:
            total = sums[req]
            return (round(sums[name] * 100 / total, 3) if total else None), \
                f"{int(sums[name])} of {int(total)} ({name} over {req}), since the counters started"
    return None, "no http_requests_total, nor a <name>_errors_total with its <name>_requests_total"


def read_metrics(url: str, timeout: float = 10.0) -> dict[str, Any]:
    """GET a metrics address (no credential) and its body as JSON or Prometheus text."""
    got = infra.fetch(url, timeout=timeout)
    if got["status"] != 200:
        raise OSError(f"{url} answered {got['status']}")
    text = got["body"].decode("utf-8", "replace")
    try:
        doc = json.loads(text)
    except ValueError:
        return {"json": None, "samples": prometheus(text)}
    return {"json": doc if isinstance(doc, dict) else None, "samples": []}


def error_rate(ctx: Ctx) -> dict[str, Any]:
    if bad := infra_settings.unusable("error_rate", ctx.config):
        return not_measured(bad)
    url = str(ctx.config.get("metrics_url") or "").strip()
    if not url:
        return not_measured("no metrics address: give this check metrics_url, where the service serves its request "
                            "and error counts (JSON requests and errors, or Prometheus http_requests_total by status)")
    limit = decimal(ctx, "max_error_pct", 1.0)
    try:
        got = read_metrics(url)
    except (urllib.error.URLError, OSError, ValueError) as exc:
        return result("failed", f"{url} could not be read ({getattr(exc, 'reason', exc)})", [f"GET {url}: {exc}"],
                      remedy="error_rate")
    pct, said = _from_json(got["json"]) if got["json"] is not None else _from_prometheus(got["samples"])
    lines = [f"GET {url}: {said}"]
    if pct is None:
        return not_measured(f"{url} serves no error figure Rihmasto reads: {said}", lines)
    data = {"error_pct": pct, "max_error_pct": limit}
    if pct > limit:
        return result("failed", f"error rate {pct}%, over {limit}% ({said})", lines, remedy="error_rate", **data)
    warning = [f"error rate {pct}% is at or over half the limit ({limit}%)"] if pct >= limit / 2 else []
    return result("passed", f"error rate {pct}% (at most {limit}%)" + (f"; warning: {warning[0]}" if warning else ""),
                  lines, warning=warning, **data)


# -- replication ------------------------------------------------------------------------------------------------

def _replica(entry: str, kind: str) -> tuple[str, str, int] | None:
    scheme = entry.split("://", 1)[0].lower() if "://" in entry else ""
    hp = tg.host_port(entry) if scheme else infra_settings.host_entry(entry)
    if hp is None:
        return None
    return ({"postgresql": "postgres"}.get(scheme, scheme) or kind), hp[0], hp[1]


def _lag(url: str) -> tuple[float | None, str]:
    got = read_metrics(url)
    if got["json"] is not None:
        found = [v for k in LAG_JSON if (v := _num(got["json"].get(k))) is not None]
        return (max(found) if found else None), "from " + ", ".join(k for k in LAG_JSON if k in got["json"])
    found = [v for name, _, v in got["samples"] if name in LAG_PROM]
    return (max(found) if found else None), "from " + ", ".join(sorted({n for n, _, _ in got["samples"]
                                                                        if n in LAG_PROM}))


def _round_trips(entries: list[str], kind: str, budget: int) -> tuple[list[str], list[str], int]:
    from kernel.checks import infra_data

    lines, problems, ok = [], [], 0
    for entry in entries[:10]:
        r = _replica(entry, kind)
        if r is None:
            problems.append(f"{entry}: names no host")
            continue
        try:
            got = infra_data._handshake(r[0], r[1], r[2], budget)
        except OSError as exc:
            got = {"ok": False, "why": f"it could not be reached ({type(exc).__name__}: {exc})"}
        lines.append(f"{entry} ({r[0]}): " + (got["said"] if got["ok"] else got["why"]))
        if got["ok"]:
            ok += 1
        else:
            problems.append(f"{entry}: {got['why']}")
    return lines, problems, ok


def replication(ctx: Ctx) -> dict[str, Any]:
    if bad := infra_settings.unusable("replication", ctx.config):
        return not_measured(bad)
    entries, kind = tg.as_list(ctx.config.get("replicas")), str(ctx.config.get("kind") or "postgres").lower()
    if not entries:
        return not_measured("no replica declared: give this check replicas (host:port, or postgres://host:port), and "
                            "a status_url that serves the replication lag")
    lines, problems, ok = _round_trips(entries, kind, infra.number(ctx, "max_ms", 500))
    data: dict[str, Any] = {"replicas": len(entries), "answered": ok}
    status, limit = str(ctx.config.get("status_url") or "").strip(), infra.number(ctx, "max_lag_s", 30)
    if not status:
        lines.append("lag: not measured (Rihmasto signs in to no database server: give this check a status_url "
                     "that serves replication_lag_s or pg_replication_lag)")
    else:
        try:
            lag, said = _lag(status)
        except (urllib.error.URLError, OSError, ValueError) as exc:
            lag, said = None, f"could not be read ({getattr(exc, 'reason', exc)})"
        lines.append(f"lag: {lag} s {said} (at most {limit} s)" if lag is not None else f"lag: not measured, "
                     f"{status} {said}")
        if lag is not None:
            data["lag_s"] = lag
            if lag > limit:
                problems.append(f"replication lag {lag:g} s, over {limit} s")
    if problems:
        return result("failed", "; ".join(problems), lines, remedy="replication", **data)
    tail = f", lag {data['lag_s']:g} s" if "lag_s" in data else ", lag not measured"
    return result("passed", f"{ok} replica(s) answered{tail}", lines, **data)


CHECKS = (
    Check("uptime", "Uptime", "the share of passed runs of the service's health checks over a window, with each "
          "source's count and gaps", uptime, options=("window_days", "min_runs", "fail_pct", "warn_pct"), every="1d"),
    Check("error_rate", "Error rate", "the service's own request and error counts, from its metrics address, "
          "against a limit", error_rate, options=("metrics_url", "max_error_pct"), every="1h"),
    Check("replication", "Database replication", "each declared replica answers, and the replication lag a status "
          "address reports is in bounds", replication,
          options=("replicas", "kind", "status_url", "max_lag_s", "max_ms"), every="1h"),
)
