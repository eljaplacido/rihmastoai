"""Organic three-layer Mycelium map of a project (read-only): soil (dev & IDE agents) <-> core (Rihmasto
governance & coordination) <-> canopy (external CI/CD pipelines, local preview, and cloud/runtime destinations).

Every node carries its live state (active, healthy, attention, idle, missing), the lenses that highlight it, a direct
route, an honest ``why_missing`` explanation when a signal is absent, and a one-click Ask Rihma question. Read-only.
"""

from __future__ import annotations

import subprocess
from typing import Any

from kernel import agent_channel as ch
from kernel import agent_sessions, destinations, finding_state, native_sources, wip
from kernel.canon import Canon, deciders_of
from kernel.mycelium_spec import spec_node  # what the contract holds, what is proven, the next step (FR-LMP1)

PIPELINE_RULES: tuple[tuple[str, str, str], ...] = (
    (".github/workflows/", "GitHub Actions", "CI/CD workflow in GitHub Actions"),
    ("azure-pipelines", "Azure DevOps", "Azure DevOps pipeline descriptor"),
    (".gitlab-ci.yml", "GitLab CI", "GitLab CI pipeline"),
    ("cloudbuild.", "Google Cloud Build", "Google Cloud Build descriptor"),
    ("dockerfile", "Docker / Containers", "Container build definition"),
    ("docker-compose", "Docker Compose", "Multi-container local/deploy composition"),
    (".bicep", "Azure Bicep", "Azure infrastructure-as-code"),
    (".tf", "Terraform", "Cloud infrastructure-as-code"),
    ("netlify.toml", "Netlify", "Netlify site build and deploy"),
    ("vercel.json", "Vercel", "Vercel deploy settings"),
    ("fly.toml", "Fly.io", "Fly.io app deploy"),
    ("render.yaml", "Render", "Render blueprint"),
)


def _repo_files(project: Any) -> list[str]:
    if not native_sources.applies(project):
        return []
    try:
        repo, rev = native_sources.where(project)
        done = subprocess.run(["git", "--git-dir", str(repo), "ls-tree", "-r", "--name-only", rev],
                              capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=8, check=False)
    except (OSError, ValueError, RuntimeError, subprocess.SubprocessError):
        return []
    return done.stdout.splitlines() if done.returncode == 0 else []


def ci_pipelines(project: Any) -> dict[str, Any]:
    """Detect external CI/CD and cloud infrastructure descriptors in the project's repository (read-only)."""
    files = _repo_files(project)
    found: dict[str, list[str]] = {}
    for rel in files:
        low = rel.lower()
        for pat, name, _desc in PIPELINE_RULES:
            if pat in low:
                slot = found.setdefault(name, [])
                if len(slot) < 4:
                    slot.append(rel)
    items = [{"provider": name, "files": paths} for name, paths in sorted(found.items())]
    return {"detected": items, "count": len(items),
            "note": ("Rihmasto reads commits, gates, and HTTP probes directly; connect a cloud road or health probe "
                     "to monitor runs and deployments in external pipelines.") if items else
                    "No external CI/CD descriptor detected in the repository yet."}


def _node(nid: str, layer: str, label: str, sub: str, state: str, lenses: list[str], *,
          route: str, ask: str, why_missing: str | None = None, metrics: dict[str, Any] | None = None,
          origins: list[dict[str, str]] | None = None) -> dict[str, Any]:
    return {"id": nid, "layer": layer, "label": label, "sub": sub, "state": state, "lenses": lenses,
            "route": route, "ask_question": ask, "why_missing": why_missing, "metrics": metrics or {},
            "origins": origins or []}


def _soil_wip(project: Any, pid: str) -> dict[str, Any]:
    try:
        w = wip.read(project)
    except (OSError, ValueError, RuntimeError):
        w = {"measured": False, "why": "working copy could not be read"}
    if not w.get("measured"):
        return _node("working_copy", "soil", "Working copy", "Not reachable locally", "missing",
                     ["delivery", "operations"], route=f"#/p/{pid}/overview",
                     why_missing=str(w.get("why") or "no local working copy"),
                     ask="Why can't Rihmasto see my local uncommitted work, and how do I connect it?")
    total = int((w.get("work") or {}).get("total") or 0)
    branch = w.get("branch") or "detached"
    state = "attention" if w.get("nudge") else ("active" if total else "healthy")
    sub = f"{branch} · {total} uncommitted" if total else f"{branch} · clean"
    origins = [{"kind": "path", "label": "Working copy", "ref": str(w.get("path"))}] if w.get("path") else []
    return _node("working_copy", "soil", "Working copy", sub, state, ["delivery", "operations"],
                 route=f"#/p/{pid}/board", ask="What uncommitted work is sitting in my local working copy?",
                 metrics={"branch": branch, "changed": total, "areas": [a["area"] for a in (w.get("areas") or [])[:4]]},
                 origins=origins)


SOIL_MAX = 6     # one soil node per coding agent session, the active ones then the newest (FR-SWM2-AC-1)


def _agent_origins(s: dict[str, Any], word: str) -> list[dict[str, Any]]:
    origins = [{"kind": "session", "label": f"{word} session", "ref": str(s.get("id") or "")}]
    origins += [{"kind": "file", "label": "Transcript", "ref": str(s["transcript"])}] if s.get("transcript") else []
    return origins + [{"kind": "file", "label": "Touched", "ref": fp} for fp in (s.get("files_touched") or [])[:4]]


def _use_metrics(use: dict[str, Any] | None) -> dict[str, Any]:
    """A session's tokens today and over seven days, per day; None when not measured, never 0."""
    if not use:
        return {"tokens_today": None, "tokens_7d": None, "daily": []}
    return {"tokens_today": use["tokens_today"], "tokens_7d": use["tokens"],
            "daily": [{"day": d, "tokens": n} for d, n in sorted((use.get("days") or {}).items())]}


def _agent_node(pid: str, s: dict[str, Any], use: dict[str, Any] | None) -> dict[str, Any]:
    h = str(s.get("harness") or "agent")
    word = str(s.get("harness_label") or h)
    active = bool(s.get("active"))
    lbl = f"{word} {str(s.get('id') or '')[:8]}".strip()
    title = str(s.get("title") or ("Active session" if active else "Recent session"))[:60]
    lane = str(s.get("lane") or f"{h}:{str(s.get('id') or '')[:8]}")
    return _node(f"agent_{lane}", "soil", lbl, title, "active" if active else "healthy", ["delivery", "insight"],
                 route=f"#/p/{pid}/swarm?focus={lane}", ask=f"What has {lbl} been working on in this project?",
                 metrics={"active": active, "branch": s.get("branch"), "last_active": s.get("last_active_at"),
                          "tools": s.get("tools") or {}, "files_touched": (s.get("files_touched") or [])[:6],
                          "harness": h, "lane": lane, **_use_metrics(use)},
                 origins=_agent_origins(s, word))


def _more_node(pid: str, more: int, usage: dict[str, Any]) -> dict[str, Any]:
    return _node("agent_more", "soil", f"{more} more session{'s' if more != 1 else ''}", "On the Swarm, one lane each",
                 "healthy", ["delivery", "insight"], route=f"#/p/{pid}/swarm",
                 ask="What are all my coding agent sessions doing?",
                 metrics={"more": more, "daily": [{"day": d["day"], "tokens": d["tokens"], "by_tool": d["by_tool"]}
                                                  for d in usage.get("by_day") or []]})


def _soil_agents(project: Any, pid: str) -> list[dict[str, Any]]:
    from kernel import session_usage

    la = agent_sessions.project_view(project)      # the source the Swarm reads
    rows = sorted(la.get("sessions") or [], key=lambda r: str(r.get("last_active_at") or ""), reverse=True)
    rows.sort(key=lambda r: not r.get("active"))   # the active ones first, then the newest
    if not rows:
        why = "; ".join(la.get("cannot_see") or ["no local Claude Code, Cursor or Codex trace found for this folder"])
        return [_node("ide_agents", "soil", "IDE & terminal agents", "No local trace found", "missing",
                      ["delivery", "insight"], route=f"#/p/{pid}/trace", why_missing=why,
                      ask="I don't see my Cursor or terminal agent activity here — why, and how do I trace it?")]
    try:
        usage = session_usage.daily(project, 7)
    except (OSError, ValueError):
        usage = {"sessions": [], "by_day": []}
    use = {u["lane"]: u for u in usage.get("sessions") or []}
    out = [_agent_node(pid, s, use.get(str(s.get("lane")))) for s in rows[:SOIL_MAX]]
    more = max(len(rows), int(la.get("total") or 0)) - SOIL_MAX
    return out + ([_more_node(pid, more, usage)] if more > 0 else [])


def _soil_sources(project: Any, pid: str) -> dict[str, Any]:
    if not native_sources.applies(project):
        return _node("sources", "soil", "Repo sources", "Managed inside Rihmasto", "idle",
                     ["concept", "delivery"], route=f"#/p/{pid}/spec",
                     ask="Where do this project's requirements and tasks come from?")
    mapped = native_sources.active(project)
    if not mapped:
        return _node("sources", "soil", "Repo roadmap & issues", "Not mapped yet", "missing",
                     ["concept", "delivery", "business"], route=f"#/p/{pid}/overview",
                     why_missing="This repository's roadmap, issue logs, and test files are not mapped in Sources yet.",
                     ask="What roadmap, issue logs, or test files should I map from this repository?")
    last = native_sources.latest_read(project) or {}
    tasks = last.get("tasks") or []
    open_f = finding_state.open_of(last.get("findings"))
    sub = f"{len(mapped)} mapped · {len(tasks)} task(s) · {len(open_f)} open finding(s)"
    s_origins = [{"kind": "file", "label": s.get("kind") or "source", "ref": str(s.get("glob") or "")}
                 for s in mapped[:5] if s.get("glob")]
    return _node("sources", "soil", "Repo roadmap & issues", sub, "attention" if open_f else "healthy",
                 ["concept", "delivery", "business"], route=f"#/p/{pid}/board",
                 ask="Summarise the open issues and roadmap tasks from this repository's own sources.",
                 metrics={"mapped": len(mapped), "tasks": len(tasks), "open_findings": len(open_f)},
                 origins=s_origins)


def _core_nodes(project: Any, pid: str) -> list[dict[str, Any]]:
    from kernel import hitl

    cards = Canon(project).cards(state="open")
    asks = hitl.asks(project, state="open")
    waiting = len(cards) + len(asks)
    deciders = sorted({p for c in cards for p in deciders_of(c)}
                      | {str((a.get("to") or {}).get("persona") or "") for a in asks
                         if (a.get("to") or {}).get("persona")})
    msgs = ch.read(project).get("messages") or []
    hitl_state = "attention" if waiting else "healthy"
    ch_state = "active" if msgs else "idle"
    hitl_sub = f"{waiting} open decision{'s' * (waiting != 1)}" if waiting else "No blockers waiting"
    ch_sub = f"{len(msgs)} post{'s' * (len(msgs) != 1)} recorded" if msgs else "No agent posts yet"
    return [
        spec_node(project, pid),
        _node("hitl", "core", "People in the loop", hitl_sub, hitl_state,
              ["business", "concept", "compliance"], route=f"#/p/{pid}/loop",
              ask="Which decisions are waiting on people right now, and who needs to act?",
              metrics={"open_cards": len(cards), "open_asks": len(asks), "deciders": deciders[:5]}),
        _node("channel", "core", "Agent channel", ch_sub, ch_state,
              ["delivery", "insight"], route=f"#/p/{pid}/agents",
              why_missing=None if msgs else "No coding agent has posted progress or questions to this channel yet.",
              ask="What are the latest updates and conversations on the agent channel?",
              metrics={"messages": len(msgs)}),
    ]


def _dest_node(pid: str, i: dict[str, Any]) -> dict[str, Any]:
    st = "attention" if i.get("state") == "failing" else ("active" if i.get("state") == "healthy" else "healthy")
    d_origins = [{"kind": "url", "label": "Endpoint", "ref": str(i["url"])}] if i.get("url") else []
    return _node(f"dest_{i['id']}", "canopy", str(i.get("label") or i["id"]),
                 f"{i.get('environment') or i.get('group')} · {i.get('state')}", st,
                 ["operations", "business", "compliance"], route=f"#/p/{pid}/destinations",
                 ask=f"What is the status and health of {i.get('label')}?",
                 metrics={"state": i.get("state"), "url": i.get("url"), "group": i.get("group")},
                 origins=d_origins)


def _canopy_nodes(project: Any, pid: str, pipes: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    if pipes["detected"]:
        names = ", ".join(p["provider"] for p in pipes["detected"][:3])
        pipe_origins = [{"kind": "file", "label": p["provider"], "ref": fp}
                        for p in pipes["detected"][:3] for fp in (p.get("files") or [])[:2]]
        out.append(_node("pipelines", "canopy", "External CI/CD", names, "healthy",
                         ["delivery", "operations", "compliance"], route=f"#/p/{pid}/destinations",
                         ask="How can Rihmasto track and audit what happens in my external CI/CD pipeline?",
                         metrics={"providers": [p["provider"] for p in pipes["detected"]]}, origins=pipe_origins))
    try:
        dest = destinations.view(project)
    except (OSError, ValueError, RuntimeError):
        dest = {"items": []}
    live = [i for i in (dest.get("items") or []) if i.get("state") in ("delivered", "healthy", "failing", "configured")]
    if not live:
        out.append(_node("deploy_reach", "canopy", "Local preview / Deploy",
                         "No cloud target yet · preview locally or attach", "idle",
                         ["operations", "business", "compliance"], route=f"#/p/{pid}/destinations",
                         why_missing="No cloud endpoint or runtime probe is configured yet — you can preview/emulate "
                                     "locally on localhost or attach AWS, Azure, GCP, or an HTTP probe.",
                         ask="No cloud endpoint is configured yet — how can I preview this locally on localhost or "
                             "connect a deployment monitor?"))
        return out
    return out + [_dest_node(pid, i) for i in live[:4]]


def _edges(nodes: list[dict[str, Any]]) -> list[dict[str, Any]]:
    soil = [n for n in nodes if n["layer"] == "soil"]
    canopy = [n for n in nodes if n["layer"] == "canopy"]
    edges: list[dict[str, Any]] = []
    for n in soil:
        target = "channel" if n["id"].startswith("agent_") else "spec"
        edges.append({"from": n["id"], "to": target, "dashed": n["state"] == "missing",
                      "active": n["state"] == "active"})
    edges.append({"from": "spec", "to": "hitl", "dashed": False, "active": False})
    edges.append({"from": "channel", "to": "hitl", "dashed": False, "active": False})
    for n in canopy:
        edges.append({"from": "hitl", "to": n["id"], "dashed": n["state"] in ("idle", "missing"),
                      "active": n["state"] == "active"})
    return edges


def graph(project: Any) -> dict[str, Any]:
    """Full three-layer Mycelium map for ``project``."""
    pid = project.pid
    pipes = ci_pipelines(project)
    nodes = [_soil_wip(project, pid), *_soil_agents(project, pid), _soil_sources(project, pid),
             *_core_nodes(project, pid), *_canopy_nodes(project, pid, pipes)]
    edges = _edges(nodes)
    missing = [n for n in nodes if n["state"] == "missing"]
    active = [n for n in nodes if n["state"] == "active"]
    return {"project": pid, "title": project.meta.get("title") or pid, "layers": ["soil", "core", "canopy"],
            "nodes": nodes, "edges": edges, "pipelines": pipes,
            "summary": {"total": len(nodes), "active": len(active), "missing": len(missing),
                        "line": f"{len(active)} active signal(s) · {len(missing)} blind spot(s) to connect"}}


__all__ = ["ci_pipelines", "graph"]
