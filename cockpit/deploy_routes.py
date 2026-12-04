"""The cockpit's routes for followed deployments (FR-DPL1..3).

Reads, no approval:

- ``GET /api/projects/<pid>/deployments``: the followed deployments with their last reading, who may follow, the
  readers, the machines an SSH reader may name, the deploys seen and the cached suggestions;
- ``GET /api/projects/<pid>/deployments/suggest``: what Rihmasto finds it could follow (runs gh: outside the lock);
- ``GET /api/projects/<pid>/deployments/<name>/changes``: the commits not deployed yet, the feedback fixed in them,
  and the promotion gap to the next tier (``?commit=``: whether that commit is live there);
- ``GET /api/projects/<pid>/deployments/progress``: "check all" as it goes (``?since=``);
- ``GET /api/deployments``: what is deployed where, across projects.

Writes, signed by a person and persona (the kernel checks who may):

- ``POST /api/projects/<pid>/deployments``: follow, or change one (a refusal is a 400 with its words);
- ``POST /api/projects/<pid>/deployments/<name>/remove``: stop following;
- ``POST /api/projects/<pid>/deployments/<name>/check``: read it now (outside the lock: it reads the network);
- ``POST /api/projects/<pid>/deployments/check``: read every followed one, as a job with live progress (its start is
  recorded, signed, before the job runs).
"""

from __future__ import annotations

import contextvars
import re
import threading
from typing import Any

from kernel import progress as kprogress
from kernel.learn import FACTORY_PID

PID = r"(?P<pid>" + re.escape(FACTORY_PID) + r"|[a-z0-9][a-z0-9-]{0,80})"   # as cockpit/server.py PID
NAME = r"(?P<name>[a-z0-9][a-z0-9-]{0,30})"
ROUTES = [
    ("GET", rf"/api/projects/{PID}/deployments", "get_deployments"),
    ("GET", rf"/api/projects/{PID}/deployments/suggest", "get_deployments_suggest"),
    ("GET", rf"/api/projects/{PID}/deployments/progress", "get_deployments_progress"),
    ("GET", rf"/api/projects/{PID}/deployments/changes", "get_deployment_changes"),     # ?name=&commit=
    ("POST", rf"/api/projects/{PID}/deployments", "post_deployment"),
    ("POST", rf"/api/projects/{PID}/deployments/check", "post_deployments_check"),
    ("POST", rf"/api/projects/{PID}/deployments/{NAME}/remove", "post_deployment_remove"),
    ("POST", rf"/api/projects/{PID}/deployments/{NAME}/check", "post_deployment_check"),
    ("GET", r"/api/deployments", "get_deployments_all"),
]
UNLOCKED = {"get_deployments_suggest", "get_deployment_changes", "post_deployment_check", "post_deployments_check"}
KIND = "deployments"
Reply = tuple[int, dict[str, Any]]


def _error(status: int, message: str) -> Exception:
    from cockpit import server

    return server.ApiError(status, message)


def _cursor(query: dict[str, Any]) -> int:
    raw = str((query or {}).get("since") or "0").strip()
    return int(raw) if raw.isdigit() and len(raw) < 10 else 0


def check_all(project: Any, names: list[str], rep: kprogress.Reporter, person: str, persona: str) -> None:
    """Read each followed deployment in turn, one step each; a refusal or an error is said on its step."""
    from kernel import deploy_ssh
    from kernel.checks import store

    for name in names:
        rep.start(name, f"reading {name}")
        try:
            with deploy_ssh.asked():            # a person asked: a machine down a moment ago is tried again
                row = store.run(project, f"deployment:{name}", person=person, persona=persona, via="cockpit")
        except (ValueError, OSError) as exc:
            rep.failed(name, str(exc)[:200])
            continue
        rep.done(name, said=f"{row['verdict']}: {row['summary']}"[:200])
    rep.finish("done")


class DeployRoutes:
    """Mixed into the cockpit's Api: it has ``factory``, ``_project`` and ``_who``."""

    factory: Any

    def _project(self, pid: str) -> Any:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _who(self, body: dict[str, Any], pid: str | None) -> tuple[str, str]:  # pragma: no cover - Api's own
        raise NotImplementedError

    def _followed(self, project: Any, name: str) -> dict[str, Any]:
        from kernel import deploy_follow

        spec = deploy_follow.get(project, name)
        if spec is None:
            raise _error(404, f"{project.pid} follows no deployment named {name}")
        return spec

    def get_deployments(self, pid: str, **_: object) -> Reply:
        from kernel import deploy_view

        return 200, deploy_view.describe(self._project(pid))

    def get_deployments_suggest(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        from kernel import deploy_discover

        return 200, deploy_discover.suggest(self._project(pid), refresh=(query or {}).get("refresh") == "1")

    def get_deployments_progress(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        rep = kprogress.live(kprogress.key_for(self._project(pid), KIND))
        return 200, {"progress": rep.since(_cursor(query or {})) if rep is not None else None}

    def get_deployment_changes(self, pid: str, query: dict[str, Any] | None = None, **_: object) -> Reply:
        """What is not live yet on ``?name=`` (and whether ``?commit=`` is); without a name, on every one followed."""
        from kernel import deploy_follow

        project, query = self._project(pid), query or {}
        if query.get("name"):
            return 200, self._changes(project, self._followed(project, str(query["name"])), query)
        return 200, {"project": project.pid, "deployments": [{"name": s["name"], **self._changes(project, s, query)}
                                                             for s in deploy_follow.listed(project)]}

    def _changes(self, project: Any, spec: dict[str, Any], query: dict[str, Any]) -> dict[str, Any]:
        from kernel import deploy_drift, deploy_follow, deploy_view

        name = spec["name"]
        row = next((r for r in deploy_view._rows(project) if r["id"] == f"followed:{name}"), {})
        deployed = (row.get("details") or {}).get("deployed")
        out = deploy_drift.changes(project, spec, deployed)
        rank = {"dev": 0, "test": 1, "prod": 2}
        mine = rank.get(deploy_follow.tier(project, spec["environment"])["tier"], 2)
        nxt = next((s for s in deploy_follow.listed(project)
                    if rank.get(deploy_follow.tier(project, s["environment"])["tier"], 2) == mine + 1), None)
        out["gap"] = deploy_drift.gap(project, name, nxt["name"]) if nxt else None
        commit = str(query.get("commit") or "")
        if commit:
            out["live"] = deploy_drift.contains(project, commit, (deployed or {}).get("commit") or "")
        return out

    def get_deployments_all(self, **_: object) -> Reply:
        from kernel import deploy_view

        rows = deploy_view.across(self.factory)
        return 200, {"rows": rows, "scope": "project", "count": len(rows)}

    def post_deployment(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import deploy_follow

        project = self._project(pid)
        person, persona = self._who(body, pid)
        fields = {k: body[k] for k in deploy_follow.FIELDS if k in body}
        out = deploy_follow.follow(project, fields, person=person, persona=persona)
        return (201 if out["followed"] else 200), out

    def post_deployment_remove(self, pid: str, name: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import deploy_follow

        project = self._project(pid)
        person, persona = self._who(body, pid)
        return 200, deploy_follow.unfollow(project, name, person=person, persona=persona)

    def post_deployment_check(self, pid: str, name: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import deploy_ssh
        from kernel.checks import store

        project = self._project(pid)
        person, persona = self._who(body, pid)
        self._followed(project, name)
        with deploy_ssh.asked():                # a person's Check now (here or Ask Rihma's Confirm): never skipped
            return 200, store.run(project, f"deployment:{name}", person=person, persona=persona, via="cockpit")

    def post_deployments_check(self, pid: str, body: dict[str, Any], **_: object) -> Reply:
        from kernel import deploy_follow
        from kernel.checks import store

        project = self._project(pid)
        person, persona = self._who(body, pid)
        names = [s["name"] for s in deploy_follow.listed(project)]
        if not names:
            raise _error(400, f"{pid} follows no deployment: follow one first")
        store.may(project, f"deployment:{names[0]}", person, persona)
        project.log("deployments_check_started", {"count": len(names), "person": person, "persona": persona,
                                                  "via": "cockpit"})
        rep = kprogress.register(kprogress.key_for(project, KIND),
                                 kprogress.Reporter(KIND, "Reading the followed deployments",
                                                    stamp=self.factory.clock.stamp))
        rep.plan([kprogress.group("followed", "Followed deployments", [kprogress.step(n, n) for n in names])])
        ctx = contextvars.copy_context()
        threading.Thread(target=ctx.run, args=(check_all, project, names, rep, person, persona), daemon=True,
                         name=f"deployments-{pid}").start()
        return 200, {"started": len(names), "progress": rep.since(0)}


__all__ = ["DeployRoutes", "ROUTES", "UNLOCKED"]
