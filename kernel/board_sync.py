"""Keep a board kept outside git in step, with a person in the loop (FR-XBD1-AC-2..4).

- ``read(project)``: the linked board's items through its adapter (gh, GitHub's API, Jira, Linear), or the last
  snapshot an agent reported or an export imported. When they cannot be read it says why (``not read: ...``),
  never 0 items.
- ``pull(project, person, persona)``: read now and keep the snapshot (kernel/external_board.py), signed and recorded
  as ``external_board_pulled`` with the count or why not. It changes nothing on the board.
- ``ours(project)``: what Rihmasto knows of the same work: the project's own cards of the latest scan with a person's
  moves applied (kernel/board_moves.py), and Rihmasto's tasks (``tasks.json``: merged is Done).
- ``plan(project)``: the deltas (kernel/external_board_sync.py) with the drift count, the last pull and push, and
  whether it is in step (None: not measured, when the board was never read).
- ``apply(project, delta_ids, person, persona, progress)``: writes the chosen push and create deltas through the
  adapter, one step each on a progress batch (``KIND``, shown on Jobs); a refusal is said on its step and never stops
  the rest; recorded as ``board_sync_applied`` with the counts. For a board only an agent reaches, the changes go to
  its outbox (kernel/external_board_agent.py) for the agent to carry.
- ``resolve(project, delta_id, keep, person, persona)``: a conflict kept ours (pushed next) or theirs (in step by
  decision), recorded as ``board_sync_resolved``; ``ignore`` drops an item only the board holds from the list.
"""

from __future__ import annotations

from typing import Any

from kernel import board_link, board_model, external_board
from kernel import external_board_sync as diff

STATE = "board_sync.json"
KIND = "board_sync"
OURS_KINDS = ("own", "own_source")
TASK_COLUMN = {"merged": "done", "done": "done", "accepted": "done", "in_progress": "in_progress",
               "building": "in_progress", "review": "review", "gate": "review"}


def state(project: Any) -> dict[str, Any]:
    got = project.read(STATE, {}) or {}
    return got if isinstance(got, dict) else {}


def _keep(project: Any, st: dict[str, Any]) -> None:
    project.write(STATE, st)


_signed = board_link._signed   # who signs: a named person in a persona that links boards


def _adapter_read(project: Any, link: dict[str, Any], status_map: dict[str, str]) -> list[dict[str, Any]]:
    kind = link.get("kind")
    if kind in ("github_issues", "github_project"):
        from kernel import board_sync_github

        return board_sync_github.read(link, status_map)
    tok = board_link.token(project, link)
    if kind == "github_api":
        from kernel import external_board_github

        return external_board_github.read(link, tok, status_map)
    from kernel import board_sync_rest

    if kind == "jira":
        return board_sync_rest.jira_read(link, tok)
    if kind == "linear":
        return board_sync_rest.linear_read(link, tok)
    raise ValueError(f"no adapter reads a {kind} board")


def _columns(project: Any, raw: list[dict[str, Any]], status_map: dict[str, str]) -> list[dict[str, Any]]:
    mdl = external_board.model(project)
    out = []
    for it in raw:
        col = external_board.column(it.get("status"), status_map, mdl)
        out.append({**it, "column": col["column"], "column_by": col["by"]})
    return out


def read(project: Any) -> dict[str, Any]:
    """The board's items as they are now, or why they are not read (an agent's or an import's: the last snapshot)."""
    from kernel.board_sync_github import AdapterError

    link = board_link.link_of(project)
    if not link.get("kind"):
        return {"items": None, "why": "not read: no board is linked to this project", "via": None}
    if link["kind"] in ("agent", "import"):
        snap = external_board.snapshot(project)
        if not snap:
            how = "the agent has not reported the board yet" if link["kind"] == "agent" else "no export was imported"
            return {"items": None, "why": f"not read: {how}", "via": link["kind"]}
        return {"items": snap["items"], "why": None, "via": snap.get("via"), "at": snap.get("at")}
    status_map = board_link.get(project)["status_map"]
    try:
        raw = _adapter_read(project, link, status_map)
    except (AdapterError, ValueError, OSError) as exc:
        return {"items": None, "why": f"not read: {exc}", "via": link["kind"]}
    return {"items": _columns(project, raw, status_map), "why": None, "via": link["kind"]}


def pull(project: Any, *, person: str, persona: str) -> dict[str, Any]:
    """Read the board now and keep what was read; signed, recorded with the count or why it was not read."""
    who = _signed(person, persona)
    got = read(project)
    by = {"person": who, "persona": persona}
    if got["items"] is not None and got["via"] not in ("agent", "import"):
        external_board.keep_snapshot(project, got["items"], str(got["via"]), by=by)
    st = state(project)
    st["last_pull"] = {"at": project.factory.clock.stamp(), "by": by, "via": got["via"],
                       "count": len(got["items"]) if got["items"] is not None else None, "why": got["why"]}
    _keep(project, st)
    project.log("external_board_pulled", {"via": got["via"], "count": st["last_pull"]["count"], "why": got["why"],
                                          "person": who, "persona": persona})
    return {"pulled": st["last_pull"], "plan": plan(project)}


def _own_cards(project: Any) -> list[dict[str, Any]]:
    from kernel import board_moves, project_scan

    doc = project_scan.latest(project) or {}
    own = [c for c in doc.get("cards") or [] if (c.get("source") or {}).get("kind") in OURS_KINDS
           and not c.get("old")]
    return [{"id": c["id"], "code": c.get("code") or "", "title": c.get("title") or "", "column": c.get("column"),
             "source": c.get("source")} for c in board_moves.apply(project, own)]


def _task_cards(project: Any) -> list[dict[str, Any]]:
    tasks = project.read("tasks.json", {}) or {}
    titles = {t.get("id"): t.get("title") for t in (project.read("contract.json") or {}).get("tasks", [])
              if isinstance(t, dict)}
    out = []
    for tid, row in tasks.items() if isinstance(tasks, dict) else []:
        status = str(row.get("status") or "pending") if isinstance(row, dict) else "pending"
        out.append({"id": f"task:{tid}", "code": str(tid), "title": str(titles.get(tid) or tid),
                    "column": TASK_COLUMN.get(status, "backlog"), "offer": False,
                    "source": {"kind": "task", "said": "Rihmasto's task", "path": "tasks.json"}})
    return out


def ours(project: Any) -> list[dict[str, Any]]:
    """Rihmasto's side: the project's own cards (moves applied) and its tasks."""
    return _own_cards(project) + _task_cards(project)


def _outbox_count(project: Any, kind: Any) -> int:
    if kind != "agent":
        return 0
    box = project.read("external_board.outbox.json", {}) or {}
    return len(box.get("queued") or []) if isinstance(box, dict) else 0


def plan(project: Any) -> dict[str, Any]:
    """The deltas, the drift and where the sync stands; reading writes nothing."""
    link = board_link.get(project)
    st = state(project)
    base = {"project": project.pid, "linked": link["linked"], "kind": link.get("kind"),
            "direction": link["direction"], "last_pull": st.get("last_pull"), "last_push": st.get("last_push"),
            "outbox": _outbox_count(project, link.get("kind"))}
    if not link["linked"] and not external_board.snapshot(project):
        return base | {"deltas": [], "counts": diff.counts([]), "drift": None, "in_step": None,
                       "why": "not measured: no board is linked", "next": "link"}
    snap = external_board.snapshot(project)
    if not snap:
        return base | {"deltas": [], "counts": diff.counts([]), "drift": None, "in_step": None,
                       "why": "not measured: the board was not read yet", "next": "pull"}
    vocab = board_model.vocabulary(external_board.model(project))
    deltas = diff.plan(snap["items"], ours(project), st, direction=link["direction"] if link["linked"] else "pull",
                       status_map=link["status_map"], vocab=vocab)
    c = diff.counts(deltas)
    drift = c["push"] + c["pull"] + c["conflict"]
    nxt = "resolve" if c["conflict"] else "push" if any(d["ticked"] for d in deltas) else "pull"
    return base | {"deltas": deltas, "counts": c, "drift": drift, "in_step": drift == 0, "next": nxt,
                   "read_at": snap.get("at"), "via": snap.get("via"), "items": len(snap["items"])}


def _change(d: dict[str, Any]) -> dict[str, Any]:
    return {"op": "create" if d["kind"] == "create" else "status", "external_id": d.get("external_id"),
            "to_column": d.get("ours"), "to_word": d.get("to_word"), "from_word": d.get("their_word"),
            "title": str(d.get("title") or "")[:240], "delta": d["id"], "code": d.get("code")}


def _write(project: Any, link: dict[str, Any], change: dict[str, Any], status_map: dict[str, str]) -> str:
    kind = link.get("kind")
    if kind in ("github_issues", "github_project"):
        from kernel import board_sync_github

        return board_sync_github.write(link, change, status_map)
    tok = board_link.token(project, link)
    if kind == "github_api":
        from kernel import external_board_github

        return external_board_github.write(link, change, tok, status_map)
    from kernel import board_sync_rest

    if kind == "jira":
        return board_sync_rest.jira_write(link, change, tok)
    if kind == "linear":
        return board_sync_rest.linear_write(link, change, tok)
    raise ValueError(f"a {kind} board is not written by Rihmasto")


def chosen(project: Any, delta_ids: list[str]) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """The plan and the push or create deltas chosen from it; a choice that is not one is refused before anything."""
    p = plan(project)
    if not p["linked"]:
        raise ValueError("no board is linked to this project: link it first")
    if p["direction"] == "pull":
        raise ValueError("the link only pulls: change its direction to push or both to write to the board")
    by_id = {d["id"]: d for d in p["deltas"]}
    wanted = [str(x) for x in delta_ids or []][:500]
    bad = [x for x in wanted if x not in by_id or by_id[x]["kind"] not in ("push", "create")]
    if not wanted:
        raise ValueError("choose the changes to push (the plan's push and create deltas)")
    if bad:
        raise ValueError(f"not a change to push in the current plan: {', '.join(bad[:5])} (read the plan again)")
    return p, [by_id[x] for x in wanted]


def plan_steps(rep: Any, picked: list[dict[str, Any]]) -> None:
    """The push's steps on its progress batch, one per change (once: a reporter planned by its caller keeps it)."""
    from kernel import progress as kprogress

    if getattr(rep, "steps", None) == {}:
        rep.plan([kprogress.group("push", "Changes pushed to the board",
                                  [kprogress.step(d["id"], f"{d.get('code') or d.get('title')}") for d in picked])])


def _record_applied(st: dict[str, Any], items: list[dict[str, Any]], d: dict[str, Any], ch: dict[str, Any],
                    stamp: str) -> bool:
    """Keep sync state and snapshot in step with one applied push or create delta; returns True if snapshot changed."""
    if d.get("external_id"):
        ext_id = str(d["external_id"])
        st.setdefault("synced", {})[ext_id] = {"ours": d["ours"], "theirs": d["ours"], "at": stamp}
        st.setdefault("mapping", {})[ext_id] = d.get("card")
        word = str(d.get("to_word") or "").lower()
        for it in items:
            if str(it.get("id")) == ext_id:
                it["column"] = d["ours"]
                if word:
                    it["status"] = word
                it["at"] = stamp
                return True
        return False
    raw_created = ch.get("created")
    created: dict[str, Any] = raw_created if isinstance(raw_created, dict) else {}
    ext_id = str(created.get("id") or "").strip() or f"created:{d.get('card') or d['id']}"
    st.setdefault("synced", {})[ext_id] = {"ours": d["ours"], "theirs": d["ours"], "at": stamp}
    st.setdefault("mapping", {})[ext_id] = d.get("card")
    items.append({"id": ext_id, "code": str(created.get("code") or d.get("code") or ""),
                  "title": str(d.get("title") or ""), "status": str(d.get("to_word") or "").lower(),
                  "column": d["ours"], "url": str(created.get("url") or ""), "at": stamp})
    return True


def apply(project: Any, delta_ids: list[str], *, person: str, persona: str, progress: Any = None) -> dict[str, Any]:
    """Push the chosen changes through the adapter (or to the agent's outbox), one refusal never stopping the rest."""
    from kernel import progress as kprogress
    from kernel.board_sync_github import AdapterError

    who = _signed(person, persona)
    _, picked = chosen(project, delta_ids)
    link = board_link.link_of(project)
    rep = progress if progress is not None else kprogress.SILENT
    plan_steps(rep, picked)
    if link.get("kind") in ("agent", "import"):
        if link.get("kind") == "import":
            raise ValueError("an imported export is read only: link the board itself to push to it")
        from kernel import external_board_agent

        out = external_board_agent.queue(project, [_change(d) for d in picked], person=who, persona=persona)
        rep.finish("done", result={"queued": len(picked)})
        return out
    status_map = board_link.get(project)["status_map"]
    st = state(project)
    snap = external_board.snapshot(project)
    items = [dict(it) for it in (snap or {}).get("items") or []]
    snap_dirty = False
    applied, refused = [], []
    for d in picked:
        rep.start(d["id"], f"{d.get('code') or d.get('title')}: {d['kind']}")
        ch = _change(d)
        try:
            said = _write(project, link, ch, status_map)
        except (AdapterError, ValueError, OSError) as exc:
            refused.append({"id": d["id"], "why": str(exc)[:300]})
            rep.failed(d["id"], str(exc)[:200])
            continue
        applied.append({"id": d["id"], "said": said})
        if _record_applied(st, items, d, ch, project.factory.clock.stamp()):
            snap_dirty = True
        rep.done(d["id"], said=said[:200])
    by = {"person": who, "persona": persona}
    if snap_dirty and snap is not None:
        external_board.keep_snapshot(project, items, str(snap.get("via") or link.get("kind")), by=by)
    st["last_push"] = {"at": project.factory.clock.stamp(), "by": by,
                       "applied": len(applied), "refused": len(refused)}
    _keep(project, st)
    project.log("board_sync_applied", {"applied": len(applied), "refused": len(refused), "kind": link.get("kind"),
                                       "refusals": refused[:20], "person": who, "persona": persona})
    rep.finish("done", result={"applied": len(applied), "refused": len(refused)})
    return {"applied": applied, "refused": refused, "said": f"{len(applied)} pushed, {len(refused)} refused"}


def resolve(project: Any, delta_id: str, keep: str, *, person: str, persona: str) -> dict[str, Any]:
    """A conflict kept ours or theirs, or an item only the board holds ignored; signed."""
    who = _signed(person, persona)
    if keep not in ("ours", "theirs", "ignore"):
        raise ValueError("keep is ours, theirs or ignore")
    d = next((x for x in plan(project)["deltas"] if x["id"] == delta_id), None)
    if d is None:
        raise ValueError(f"no delta {delta_id} in the current plan (read the plan again)")
    st = state(project)
    if keep == "ignore":
        st.setdefault("ignored", []).append(delta_id)
    else:
        if d["kind"] != "conflict":
            raise ValueError(f"{delta_id} is not a conflict: push it, or ignore an item only the board holds")
        st.setdefault("decided", {})[str(d["external_id"])] = {"keep": keep, "ours": d["ours"],
                                                              "theirs": d["theirs"]}
    _keep(project, st)
    project.log("board_sync_resolved", {"delta": delta_id, "keep": keep, "code": d.get("code"), "person": who,
                                        "persona": persona})
    return {"resolved": delta_id, "keep": keep, "plan": plan(project)}


__all__ = ["KIND", "STATE", "apply", "chosen", "ours", "plan", "plan_steps", "pull", "read", "resolve", "state"]
