"""The lines of the "Where it runs" map (FR-AUM1-AC-16): what each place's automations read, and what they act on.

``links(factory, got, bands)`` reads the map's own items and bands (kernel/automation_map.py) and returns
``{nodes, links}``:

- **run places**: the bands that have items (This PC, a machine, GitHub's cloud runners, a self-hosted runner);
- **read places**: where a project's code is read from (each item's ``reads``: a GitHub repository, a machine over
  ssh, another hosted repository), marked ``copy`` when only a local copy of it was read, never fetched from it;
- **act sinks**: what an automation's action and its notify reach (a relay subscription, an environment probed, Rihmasto
  itself for proposals, signals and answers, the project for a gate, an advance, an output, a rescan or a command),
  and the environments a CI workflow deploys to.

Each link is ``{from, to, kind: "reads"|"acts", items, count, words}``, one per pair of places and kind, its items
listed. It reads only what the map already read and reaches no network.
"""

from __future__ import annotations

from typing import Any

PROJECT_ACTS = ("gate", "advance", "output", "rescan", "command")
RIHMASTO_ACTS = ("change", "signal", "ask", "watch")
NOUN = {"automation": "automation", "check": "scheduled check", "ci": "CI workflow", "hook": "git hook"}


def _acts_on(act: dict[str, Any], it: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(key, label, kind) of what an automation's action acts on."""
    kind = act.get("kind")
    if kind == "notify":
        return [(f"sub:{act.get('subscription')}", f"the relay subscription {act.get('subscription')}",
                 "subscription")]
    if kind == "probe":
        env = act.get("environment") or "production"
        return [(f"env:{env}", f"the {env} environment", "environment")]
    if kind in RIHMASTO_ACTS:
        return [("rihmasto", "Rihmasto (proposals and signals)", "rihmasto")]
    if kind in PROJECT_ACTS:
        return [(f"project:{pid}", f"the project {pid}", "project") for pid in it.get("projects") or []]
    return []


def _sinks(a: dict[str, Any] | None, it: dict[str, Any]) -> list[tuple[str, str, str]]:
    """(key, label, kind) of each sink one item acts on."""
    out: list[tuple[str, str, str]] = []
    if it["kind"] == "ci":
        out += [(f"env:{e}", f"the {e} environment", "environment") for e in it.get("deploys") or []]
    if a is None:
        return out
    out += _acts_on(a.get("action") or {}, it)
    if (n := a.get("notify")) and n.get("subscription"):
        out.append((f"sub:{n['subscription']}", f"the relay subscription {n['subscription']}", "subscription"))
    return out


def _reads(it: dict[str, Any]) -> list[tuple[str, str, str, bool]]:
    """(key, label, kind, copy) of each place one item reads, this computer's own folder left out."""
    return [(f"read:{r['place']}:{r.get('ref')}", str(r.get("words") or r.get("ref")), r["place"].split(":")[0],
             bool(r.get("copy"))) for r in it.get("reads") or [] if r.get("place") != "this"]


def _noun(kinds: list[str], n: int) -> str:
    same = set(kinds)
    word = NOUN[kinds[0]] if len(same) == 1 and kinds[0] in NOUN else "thing that runs"
    if n == 1:
        return f"1 {word}"
    return f"{n} " + ("things that run" if word == "thing that runs" else word + "s")


def links(factory: Any, got: dict[str, Any], bands: list[dict[str, Any]]) -> dict[str, Any]:
    """The map's nodes and its read and act links, aggregated by place pair."""
    from kernel import automations as au

    by_id = {a["id"]: a for a in au.automations(factory)}
    rows = {it["id"]: it for it in got["items"]}
    nodes: dict[str, dict[str, Any]] = {}
    pairs: dict[tuple[str, str, str], list[str]] = {}
    for b in bands:
        if not b["items"]:
            continue
        nodes[b["key"]] = {"key": b["key"], "label": b["label"], "side": "run", "kind": b["kind"]}
        for iid in dict.fromkeys(b["items"]):
            if iid in rows:
                _place(b["key"], rows[iid], by_id, nodes, pairs)
    return {"nodes": list(nodes.values()), "links": _said(pairs, rows, nodes)}


def _place(band: str, it: dict[str, Any], by_id: dict[str, Any], nodes: dict[str, dict[str, Any]],
           pairs: dict[tuple[str, str, str], list[str]]) -> None:
    """One item's reads and acts added to the nodes and the place pairs of its band."""
    for key, label, kind, copy in _reads(it):
        node = nodes.setdefault(key, {"key": key, "label": label, "side": "reads", "kind": kind, "copy": copy})
        node["copy"] = node["copy"] and copy
        pairs.setdefault((band, key, "reads"), []).append(it["id"])
    for key, label, kind in _sinks(by_id.get(it["id"]) if it["kind"] == "automation" else None, it):
        nodes.setdefault(key, {"key": key, "label": label, "side": "acts", "kind": kind})
        pairs.setdefault((band, key, "acts"), []).append(it["id"])


def _said(pairs: dict[tuple[str, str, str], list[str]], rows: dict[str, Any],
          nodes: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Each place pair as a link, its things counted and said in words."""
    out = []
    for (src, dst, kind), ids in sorted(pairs.items()):
        ids = list(dict.fromkeys(ids))
        noun = _noun([rows[i]["kind"] for i in ids], len(ids))
        verb = "read" if kind == "reads" else "act on"
        if len(ids) == 1:
            verb = "reads" if kind == "reads" else "acts on"
        out.append({"from": src, "to": dst, "kind": kind, "items": ids, "count": len(ids),
                    "words": f"{noun} on {nodes[src]['label']} {verb} {nodes[dst]['label']}"})
    return out


def said(view: dict[str, Any], item: str | None = None) -> str:
    """One sentence of what is read and acted on: across the map (plural), or for one item (singular)."""
    ln = view.get("links") or {"nodes": [], "links": []}
    label = {n["key"]: n["label"] for n in ln["nodes"]}
    rows = [x for x in ln["links"] if item is None or item in x["items"]]
    reads = sorted({label[x["to"]] for x in rows if x["kind"] == "reads"})
    acts = sorted({label[x["to"]] for x in rows if x["kind"] == "acts"})
    r_verb, a_verb = ("read", "act on") if item is None else ("reads", "acts on")
    parts = ([f"{r_verb} {', '.join(reads)}"] if reads else []) + ([f"{a_verb} {', '.join(acts)}"] if acts else [])
    return "; ".join(parts)


__all__ = ["links", "said"]
