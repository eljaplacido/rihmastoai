"""Deploy, GitHub and database sync alerts (M-015, FR-SYA1): what fails beyond the IDE, CI and people in the loop.

kernel/agent_drift.py reads a project's IDE, CI/CD and people-in-the-loop alerts, and kernel/sync_deploy_alerts.py
the environments that fail or lag. This module adds the rest, read from records Rihmasto already keeps, never probed
again here:

- ``deploy``: the latest release failed or was rolled back (no done release after it); the road a person chose for
  an environment of the plan is not ready (what is missing said); an incident is open;
- ``github``: a GitHub connection test failed (its token refused, it could not be reached); the CI check could not read
  GitHub (not measured: an info alert, never a failure);
- ``database``: the latest test of a data connection failed, or the Database check failed.

Each alert has a next step (Test connection, Open the road, Open the release). Blocker-only nudges: only a failed
production release is critical and blocks work; everything else is a warning, and a source that cannot be read is an
info. Nothing is raised for what is not set up, and a later passing test or done release clears its alert. Read only.
"""

from __future__ import annotations

import re
from typing import Any

PROD_STEPS = ("deploy_candidate:production", "shadow:production", "canary:production", "promote:production",
              "deploy:production")
GITHUB = re.compile(r"github", re.I)
DATA = re.compile(r"\b(database|postgres\w*|mysql|mariadb|sqlite|sql ?server|mongo\w*|redis|bigquery|snowflake|"
                  r"warehouse|data ?store)\b", re.I)
UNREAD = re.compile(r"GitHub API answered|GitHub API could not be reached|could not say the repository|gave no runs it "
                    r"could read|is not set and the GitHub CLI", re.I)
REFUSED = re.compile(r"answered 40[13]\b", re.I)
CATEGORY_WORDS = {"github": ("github", "token", "repository"),
                  "database": ("database", "db", "data store", "connection")}


def _alert(project: Any, category: str, severity: str, title: str, detail: str, route: str, ask: str,
           nxt: dict[str, str], personas: list[str]) -> dict[str, Any]:
    pid = project.pid
    name = str(project.meta.get("title") or pid)
    return {"severity": severity, "project": pid, "project_title": name, "category": category,
            "blocking": severity == "critical", "personas": personas, "title": f"{title} in {name}",
            "detail": detail[:200], "route": route, "next": nxt,
            "ask_prompt": f"[UI focus · Sync alert] {title} in {name}: {detail[:160]}. {ask}"}


def _release_env(rel: dict[str, Any], prod: bool) -> str:
    if prod:
        return "production"
    step = str(rel.get("failed_step") or "")
    if ":" in step:
        return step.rsplit(":", 1)[-1].lower()
    from kernel.deliver import LANDING

    return str(LANDING.get(str(rel.get("maturity") or "")) or "")


def _release_said(said: list[dict[str, Any]] | None, env: str, n: Any) -> bool:
    """Whether ``said`` already carries a deploy alert for the same environment or release."""
    for a in said or []:
        if a.get("category") != "deploy":
            continue
        a_env = str(a.get("environment") or "").lower()
        text = f"{a.get('title') or ''} {a.get('detail') or ''}"
        if env and (a_env == env or (not a_env and re.search(rf"\b{re.escape(env)}\b", text, re.I))):
            return True
        if n is not None and (a.get("release") == n or re.search(rf"\brelease\s+{re.escape(str(n))}\b", text, re.I)):
            return True
    return False


def _release(project: Any, said: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    from kernel.deliver import latest_release

    try:
        rel = latest_release(project) or {}
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if rel.get("state") != "failed" and not rel.get("rollback"):
        return []
    n = rel.get("release")
    step = str(rel.get("failed_step") or "")
    prod = step in PROD_STEPS or step.endswith(":production") or bool(rel.get("rollback"))
    env = _release_env(rel, prod)
    if _release_said(said, env, n):
        return []
    what = "rolled back" if rel.get("rollback") else "failed"
    route = f"#/p/{project.pid}/releases"
    return [_alert(project, "deploy", "critical" if prod else "warning", f"Release {n} {what}"
                   + (" in production" if prod else ""), str(rel.get("reason") or step or "the release did not finish"),
                   route, "Explain what failed and what to do first.",
                   {"label": "Open the release", "route": route}, ["operations", "developer", "it"])]


def _roads(project: Any) -> list[dict[str, Any]]:
    """The environments whose road a person chose (or IT configured) and that is not ready; none when none chosen."""
    if not project.meta.get("paved_road"):
        return []
    from kernel import road_settings

    try:
        rows = road_settings.project_view(project).get("environments") or []
    except (OSError, ValueError, KeyError, TypeError, RuntimeError):
        return []
    route = f"#/p/{project.pid}/releases"
    return [_alert(project, "deploy", "warning", f"The road for {r['environment']} is not ready",
                   f"{r['road']}: " + "; ".join(str(m) for m in r["missing"][:3]), route,
                   "What is missing on the road, and who sets it?", {"label": "Open the road", "route": route},
                   ["it", "operations"]) for r in rows if r.get("road") and not r.get("ready")]


def _incidents(project: Any) -> list[dict[str, Any]]:
    from kernel import incidents

    try:
        rows = incidents.incidents(project.factory, pid=project.pid, state="open")
    except (OSError, ValueError, KeyError, TypeError):
        return []
    if not rows:
        return []
    route = f"#/p/{project.pid}/incidents"
    return [_alert(project, "deploy", "warning", f"{len(rows)} open incident{'s' if len(rows) != 1 else ''}",
                   "; ".join(str(i.get("title") or i.get("id")) for i in rows[:3]), route,
                   "What happened and what should be done first?", {"label": "Open the incidents", "route": route},
                   ["operations", "developer"])]


def _tests(project: Any) -> dict[str, dict[str, Any]]:
    """The latest connection test of each connection on the project (its ledger, and the factory's naming it)."""
    from kernel.learn import factory_project

    latest: dict[str, tuple[tuple[str, int, int], dict[str, Any]]] = {}
    home = factory_project(project.factory, create=False)
    sources = [project] + ([home] if home is not None and home.pid != project.pid else [])
    for n, src in enumerate(sources):
        for when, key, p in _tested(src, n, project.pid):
            if key not in latest or when >= latest[key][0]:
                latest[key] = (when, p)
    return {k: v[1] for k, v in latest.items()}


def _tested(src: Any, n: int, pid: str) -> list[tuple[tuple[str, int, int], str, dict[str, Any]]]:
    """Each connection test in one ledger: when, the connection and the payload (the factory's: platform-wide or this
    project's)."""
    try:
        records = src.ledger().of_kind("connection_tested")
    except (OSError, ValueError, KeyError):
        return []
    out = []
    for r in records:
        p = r["event"].get("payload") or {}
        key = str(p.get("id") or "")
        if key and not (n and p.get("project") not in (None, "", pid)):
            out.append(((str(r["event"].get("at") or ""), n, int(r.get("seq") or 0)), key, p))
    return out


def _connections(project: Any) -> list[dict[str, Any]]:
    out = []
    route = f"#/p/{project.pid}/destinations"
    for key, p in sorted(_tests(project).items()):
        if p.get("ok") is not False:
            continue
        words = f"{key} {p.get('label') or ''}"
        cat = "github" if GITHUB.search(words) else "database" if DATA.search(words) else None
        if cat is None:
            continue
        why = str(p.get("why") or "the test did not pass")
        title = (f"GitHub refuses the token of {p.get('label') or key}" if cat == "github" and REFUSED.search(why)
                 else f"{p.get('label') or key} did not pass its test")
        out.append(_alert(project, cat, "warning", title, why, "#/connections" if cat == "github" else route,
                          "Why does the connection fail, and how do I fix it?",
                          {"label": "Test connection", "route": "#/connections", "control": "connect_test"},
                          ["it", "developer"]))
    return out


def _checks(project: Any) -> list[dict[str, Any]]:
    from kernel.checks import store as cstore

    try:
        enabled = cstore.enabled(project)
    except (OSError, ValueError, RuntimeError):
        return []
    if not isinstance(enabled, dict):
        return []
    out = []
    route = f"#/p/{project.pid}/checks"
    for key, entry in sorted(enabled.items()):
        last = (cstore.results(project, key, limit=1) or [{}])[-1]
        said = str(last.get("summary") or "")
        if entry.get("kind") == "database" and last.get("verdict") == "failed":
            out.append(_alert(project, "database", "warning", "The Database check failed", said, route,
                              "What fails in the database, and what do I do first?",
                              {"label": "Test connection", "route": route, "control": "connect_test"},
                              ["it", "operations", "developer"]))
        elif entry.get("kind") == "ci" and last.get("verdict") == "not measured" and UNREAD.search(said):
            refused = REFUSED.search(said)
            out.append(_alert(project, "github", "warning" if refused else "info",
                              "GitHub refuses the CI check's token" if refused else "CI/CD not measured: GitHub "
                              "could not be read", said, route, "Why can GitHub not be read, and how do I fix it?",
                              {"label": "Test connection", "route": "#/connections", "control": "connect_test"},
                              ["it", "developer"]))
    return out


def alerts(project: Any, said: list[dict[str, Any]] | None = None) -> list[dict[str, Any]]:
    """The project's deploy, GitHub and database alerts; a failed release already said for the same environment or
    release (kernel/sync_deploy_alerts.py) is not said twice."""
    out: list[dict[str, Any]] = _release(project, said)
    for read in (_roads, _incidents, _connections, _checks):
        try:
            out += read(project)
        except (OSError, ValueError, KeyError, TypeError, RuntimeError):
            continue
    return out


__all__ = ["CATEGORY_WORDS", "alerts"]
