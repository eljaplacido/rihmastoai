"""Ask Rihma about what is connected and what is needed (FR-CNX1), by rule and without a model, with Take me there.

- "What is not connected?", "what needs connecting?", "is everything connected?", "which projects cannot reach
  GitHub?": the IT view's one line, then what is needed first (grouped, each with how many projects; only the needs
  the question names when it names one), with Rihma's fix for it proposed (``apply_fixes``, signed once for every
  project it fits), the view's one-click setup proposed the same way, or the words that say how;
- "This computer runs the CI runner X": this computer added to the machines list with that label
  (``register_machine``, reached by hand); "use my local model for the blocked roles": ``use_local_model``, the local
  model Models setup offers, said as a change for every project;
- "Which models are not priced?": each model whose runs have no price and what Rihma fills in itself (mark it
  local, covered by its plan), proposed as ``set_model_price``; a model only a person can price is said so;
- "Do the models answer?", "which roles were tested?": each role's last Test, and testing the models proposed;
- "Who connected Claude Code?", "when was the gpu machine added?": who wrote that connection, when, and its record;
- "Test GitHub", "test the Cursor connection": ``test_connection``; "disconnect Rihmasto from Claude Code here",
  "disconnect Cursor": ``disconnect_connection``; "register the machine this project's code comes from":
  ``register_machine``; "only audit the connections" or "apply connection fixes": ``set_connect_mode``.

Each proposal runs only when the person confirms it (kernel/assistant_ops.py). Machines by name, their reach and
Test connection stay kernel/asks_chat.py's; "what does this project connect to?" stays kernel/itdata_chat.py's.
"""

from __future__ import annotations

import re
from typing import Any

from kernel.itdata_chat import _route  # the same view: a project's Integrations and data, or the platform's

OPS = {
    "test_connection": ("Test a connection now", "POST", "/api/connect/test", ("item",), ("project", "item"),
                        "connect_test"),
    "disconnect_connection": ("Disconnect a connection Rihmasto made", "POST", "/api/connect/disconnect", ("item",),
                              ("project", "item", "reason"), "connect_disconnect"),
    "register_machine": ("Register the machine a project's code comes from", "POST", "/api/connect/machine",
                         ("project",), ("project", "name", "address", "reach", "labels"), "connect_machine"),
    "set_connect_mode": ("Audit only or apply, for connections", "PUT", "/api/connect/mode", ("mode",),
                         ("project", "mode"), "connect_mode"),
    "use_local_model": ("Use my local model for the roles a confidential project blocks", "POST",
                        "/api/models/use-local", (), ("roles",), "use_local_model"),
}

NEEDED = re.compile(r"\b(?:what|which)\b[^?.!]{0,40}\b(?:is|are|isn'?t|aren'?t)\s+(?:not\s+|still\s+)?(?:yet\s+)?"
                    r"(?:connected|hooked up)\b|\bneeds?\s+(?:to\s+be\s+)?connect(?:ed|ing)?\b|\bconnected\s+(?:vs\.?|"
                    r"versus|or|against)\s+needed\b|\bmissing\s+connections?\b|\bwhat\s+(?:should|must)\s+(?:i|we)\s+"
                    r"connect\b|\bnot\s+connected\s+yet\b|\bmitä\s+(?:ei\s+ole\s+)?kytketty\b|"
                    r"\b(?:is|are)\s+(?:everything|all\s+\w+|every\s+\w+)\s+(?:\w+\s+)?connected\b|"
                    r"\b(?:can'?t|cannot|can\s+not|unable\s+to)\s+(?:\w+\s+){0,2}?reach\b|"
                    r"\bnot\s+reach(?:ed|able)\b", re.I)
RUNNER = re.compile(r"\bthis\s+(?:computer|machine|pc|laptop)\s+(?:runs|carries|is)\s+(?:the\s+)?(?:ci\s+)?runner\s+"
                    r"(?:labell?ed\s+)?(?P<label>[a-z0-9][\w.-]{0,40})", re.I)
LOCAL = re.compile(r"\buse\s+(?:my|a|the|our)\s+local\s+models?\b[^?.!]{0,40}\b(?:blocked|confidential)\b|"
                   r"\b(?:blocked|confidential)\b[^?.!]{0,40}\buse\s+(?:my|a|the|our)\s+local\s+models?\b", re.I)
# Words of a question that say nothing about which need it is about; the others narrow the answer to the needs that
# name them ("which projects cannot reach GitHub?" answers with the code host's needs only).
VAGUE = frozenset(["what", "which", "that", "this", "these", "those", "there", "their", "with", "from", "into",
                   "should", "would", "could", "must", "still", "have", "does", "doing", "done", "need", "needs",
                   "needed", "connect", "connected", "connecting", "connection", "connections", "everything", "project",
                   "projects", "reach", "reached", "reachable", "cannot", "can't", "why", "rihmasto", "rihma", "here",
                   "yet", "not", "about", "tell", "show", "list", "give", "where", "whats", "isnt", "arent", "missing",
                   "every", "thing", "things"])
# Words that name one column of the IT view: the question is about that column's needs only (none is an answer too).
COLUMN_WORDS = {"github": "code_host", "gh": "code_host", "gitlab": "code_host", "bitbucket": "code_host",
                "cursor": "swarm_cursor", "claude": "swarm_claude", "models": "models", "model": "models",
                "runner": "where", "runners": "where", "integration": "integrations", "integrations": "integrations"}
COLUMN_NAMES = {"code_host": "the code host (GitHub)", "swarm_cursor": "Cursor", "swarm_claude": "Claude Code",
                "models": "the models", "where": "where the projects live and their CI runners",
                "integrations": "the data integrations"}
UNPRICED = re.compile(r"\b(?:not|un|no)\s*-?priced\b|\bwithout\s+(?:a\s+)?prices?\b|\bno\s+prices?\b|\bmissing\s+"
                      r"prices?\b|\bwhich\s+models?\b[^?.!]{0,30}\bprices?\b", re.I)
TESTED = re.compile(r"\b(?:do|does|are|is)\s+(?:the\s+|my\s+|our\s+)?(?:models?|roles?)\s+(?:answer\w*|working|"
                    r"reachable|tested)\b|\bwhich\s+(?:models?|roles?)\b[^?.!]{0,30}\btest\w*\b|\bmodels?\s+status\b|"
                    r"\btest\s+(?:every|all|the)\s+(?:roles?|models?)\b", re.I)
WHO = re.compile(r"\b(?:who|when)\b[^?.!]{0,30}\b(?:connected|set\s+up|added|wrote|registered|installed)\s+(?:the\s+)?"
                 r"(?P<what>[\w .:/-]{2,60}?)\s*(?:\?|$|\bhere\b)", re.I)
TEST = re.compile(r"\btest\s+(?:the\s+)?(?P<what>github|cursor|claude\s*code|gh)(?:\s+(?:connection|access|sign-?in))?"
                  r"\b", re.I)
DISCONNECT = re.compile(r"\bdisconnect\b[^?.!]{0,40}?\b(?P<what>cursor|claude\s*code|claude)\b", re.I)
REGISTER = re.compile(r"\b(?:register|add)\s+(?:the\s+|its\s+|this\s+project'?s?\s+)?(?:(?P<name>[\w.-]+)\s+"
                      r"(?:as\s+an?\s+)?)?machine\b(?!\s+(?:called|named)\b)", re.I)
# Words for a machine that name none in particular: "add the GPU machine" is the one the projects' code comes from.
ANY_MACHINE = frozenset({"a", "an", "gpu", "remote", "other", "new", "build", "this", "that", "my", "our", "its"})
MODE = re.compile(r"\b(?:only\s+audit|audit\s+only|just\s+audit|trace\s+only)\b[^?.!]{0,40}\bconnect\w*\b|"
                  r"\bconnect\w*\b[^?.!]{0,40}\b(?:audit\s+only|only\s+audit|to\s+audit)\b|"
                  r"\b(?:apply|enforce)\b[^?.!]{0,20}\bconnect\w*\s+fix\w*\b|"
                  r"\bconnect\w*\b[^?.!]{0,30}\bto\s+apply\b", re.I)
SHOWN = 4


def _out(answer: str, project: Any, propose: list | None = None, control: str = "itdata_map",
         route: str | None = None) -> dict[str, Any]:
    route = route or _route(project)
    open_it = {"action": "open", "args": {"route": route}, "why": "See what is connected and what is needed, test or "
               "disconnect each, from there", "project": project.pid if project is not None else None}
    return {"answer": answer, "navigate": {"route": route, "control": control}, "propose": [*(propose or []), open_it],
            "dropped": [], "sources": [], "by": "map", "matches": ["connections"]}


def _act(factory: Any, op: str, args: dict[str, Any], persona: str, project: Any, summary: str) -> list:
    from kernel import assistant_ops

    full = {**args, **({"project": project.pid} if project is not None and "project" not in args else {})}
    found = assistant_ops.proposal(factory, op, full, persona=persona, project=project, summary=summary)
    return [found | {"why": summary}] if found else []


def _scope(project: Any) -> str:
    return str(project.meta.get("title") or project.pid) if project is not None else "Your projects"


# -- what is needed -------------------------------------------------------------------------------------------------

def _fix_props(factory: Any, project: Any, persona: str, groups: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The first fixes the needs name (the connect area's and the swarm's), as apply_fixes proposals."""
    from kernel import fixes_hub

    have = {f["id"]: f for f in fixes_hub.suggest(factory, project)}
    out: list[dict[str, Any]] = []
    for g in groups:
        fix = have.get(g.get("fix") or "")
        if fix is None or len(out) >= 2:
            continue
        pids = [p for p in fix["projects"] if p in {x["project"] for x in g["projects"]}] or fix["projects"]
        out += _act(factory, "apply_fixes", {"fixes": [fix["id"]], "projects": pids}, persona, None,
                    f"{fix['title']} ({len(pids)} project{'s' if len(pids) != 1 else ''})")
    return out


def _about(groups: list[dict[str, Any]], question: str) -> tuple[list[dict[str, Any]], list[str]]:
    """The needs the question names, or all of them. A word that names a column (GitHub: the code host) keeps that
    column's needs, even none; another word (a machine's or a project's name, four letters or a digit) keeps the needs
    whose words hold it."""
    named, words = _question_words(question)
    if named:
        return [g for g in groups if g["column"] in named], named
    texts = [(g, _words_of(g)) for g in groups]
    hit = [w for w in words if any(w in t for _, t in texts)]
    picked = [g for g, t in texts if any(w in t for w in hit)]
    return (picked, hit) if picked else (groups, [])


def _question_words(question: str) -> tuple[list[str], list[str]]:
    """The columns a question names, and its other telling words (four letters or more, or holding a digit)."""
    words = [w.strip(".-") for w in re.findall(r"[a-z0-9][\w.-]*", question.lower())]
    named = sorted({COLUMN_WORDS[w] for w in words if w in COLUMN_WORDS})
    telling = [w for w in dict.fromkeys(words) if w not in VAGUE and (len(w) >= 4 or any(c.isdigit() for c in w))]
    return named, telling


def _words_of(g: dict[str, Any]) -> str:
    """A need's words, lower case: its column, label, reason and every project's title and reason."""
    return " ".join([g["column_label"] or "", g["label"], g["why"], *(p["title"] + " " + p["why"]
                                                                      for p in g["projects"])]).lower()


def _runner_prop(factory: Any, persona: str, g: dict[str, Any], hp: dict[str, Any]) -> list:
    """This computer runs the group's unknown CI runner: register_machine, reached by hand, with its label."""
    here = hp.get("this_machine") or {}
    r = next((r for r in hp.get("runners") or [] if r["project"] in {p["project"] for p in g["projects"]}), None)
    if not (r and here.get("host")):
        return []
    return _act(factory, "register_machine", {"name": here.get("machine") or here["host"], "reach": "hand",
                                              "labels": r["label"], "project": r["project"]}, persona,
                factory.project(r["project"]), f"This computer ({here['host']}) runs the CI runner {r['label']}")


def _model_test_props(factory: Any, persona: str, view: dict[str, Any]) -> list:
    """The model endpoints whose roles were never tested (two at most): test_connection each."""
    out: list = []
    for x in [x for x in view.get("items") or [] if x["kind"] == "model"
              and x.get("tested") not in ("passed", "a fallback only")][:2]:
        out += _act(factory, "test_connection", {"item": x["id"]}, persona, None, f"Test the models at {x['label']}")
    return out


def _helper_props(factory: Any, persona: str, g: dict[str, Any], view: dict[str, Any]) -> list:
    """The one-click setups the view offers beside the ranked fixes, proposed the same way: this computer runs an
    unknown CI runner; the blocked roles of a confidential project use the local model; the untested roles are
    tested."""
    hp = view.get("helpers") or {}
    if g["column"] == "where" and g["label"] == "CI runner unknown":
        return _runner_prop(factory, persona, g, hp)
    if g["column"] == "models" and g["label"].endswith("blocked") and hp.get("local_offer"):
        o = hp["local_offer"]
        return _act(factory, "use_local_model", {}, persona, None,
                    f"Point the {', '.join(r.replace('_', ' ') for r in o['roles'])} at {o['model']} on {o['host']} "
                    "(Models setup, for every project)")
    if g["column"] == "models" and g["state"] in ("not_measured", "look"):
        return _model_test_props(factory, persona, view)
    return []


def _need_line(g: dict[str, Any], applying: bool, offered: bool) -> str:
    """One need in one line: where, on which projects, why, and whether Rihma can fix it."""
    names = ", ".join(p["title"] for p in g["projects"][:3]) + (" and more" if len(g["projects"]) > 3 else "")
    how = ("audit only: traced, no fix offered" if not applying else
           "Rihma can fix it: confirm below" if g.get("fix") or offered else "the sentence says how")
    return f"- {g['column_label']}: {g['label']} on {names}. {g['why'][:1].upper()}{g['why'][1:]} ({how})."


def needed(factory: Any, project: Any, persona: str, question: str = "") -> dict[str, Any]:
    from kernel import connect_view

    view = connect_view.project(project, persona) if project is not None else connect_view.platform(factory, persona)
    s = view["summary"]
    groups, hit = _about(s["groups"], question)
    about = ", ".join(COLUMN_NAMES.get(w, w) for w in hit)
    lines = [f"{_scope(project)}: {s['line']}"] + ([f"About {about}:"] if hit else [])
    if hit and not groups:
        lines.append(f"Nothing is needed for {about}: every project has it, or does not need it. The matrix on the "
                     "view shows each project's cell and its last test.")
    applying = view["mode"] == "apply"
    helpers: list = []
    for g in groups[:SHOWN]:
        offered = _helper_props(factory, persona, g, view) if applying and not g.get("fix") else []
        helpers += offered
        lines.append(_need_line(g, applying, bool(offered)))
    if len(groups) > SHOWN:
        lines.append(f"- and {len(groups) - SHOWN} more kinds of need on the view.")
    if not applying:
        lines.append("Connections are audited only here: Rihma traces what is missing and offers no fix. Say "
                     "\"apply connection fixes\" to have them offered.")
    props = (_fix_props(factory, project, persona, groups) + helpers)[:3] if applying else []
    return _out("\n".join(lines), project, props, "fixes_apply" if props else "itdata_map")


def runner_here(factory: Any, project: Any, persona: str, label: str) -> dict[str, Any]:
    """"This computer runs the CI runner X": this computer added to the machines list with that runner label (reached
    by hand: nothing connects to it), for the project whose workflow names the label."""
    from kernel import connect_needs, machines, project_origin

    pids = [project.pid] if project is not None else [p.pid for p in factory.projects() if not p.pid.startswith("_")]
    owner = next((factory.project(pid) for pid in pids
                  if any(r["label"] == label for r in connect_needs.unknown_runners(factory.project(pid)))), project)
    here = project_origin.this_machine(machines.listed(factory))
    if owner is None:
        return _out(f"No project's CI workflow runs on a self-hosted runner labelled {label} that no machine carries, "
                    "so there is nothing to register for it.", project)
    name = here.get("machine") or here["host"]
    return _out(f"I can add this computer ({here['host']}) to the machines list as {name}, reached by hand, with the "
                f"CI runner label {label}: {_scope(owner)}'s workflow then runs on a known machine. You confirm it, "
                "signed.",
                owner, _act(factory, "register_machine", {"name": name, "reach": "hand", "labels": label,
                                                          "project": owner.pid}, persona, owner,
                            f"This computer ({here['host']}) runs the CI runner {label}"), "connect_machine")


def _local_offer() -> dict[str, Any] | None:
    from kernel import confidential_local

    try:
        return confidential_local.offer()
    except (OSError, ValueError, KeyError):
        return None


def _role(r: str) -> str:
    from kernel.itdata_project import AGENTS

    return next((a["label"] for a in AGENTS if a["id"] == r), r.replace("_", " ")).lower()


def _points(o: dict[str, Any]) -> str:
    """What pointing the blocked roles at the local model does, for every project, and which role stays and why."""
    left = "; ".join(f"the {_role(r)} stays: {why}" for r, why in (o.get("left") or {}).items())
    return (f"point the {', '.join(_role(r) for r in o['roles'])} at {o['model']} on {o['host']}, the local model you "
            "already use. This changes Models setup for every project, not only the confidential ones"
            + (f" ({left})" if left else ""))


def local_hint() -> str:
    """The next step a read question's answer names in words and never proposes (SW-ask-do-2)."""
    o = _local_offer()
    if o is None:
        return " Next: Use my local model for these roles, once Models setup has one on this machine or your network."
    return (" Next: Use my local model for these roles. Say \"use my local model for the blocked roles\" and I can "
            f"{_points(o)}.")


def use_local(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    """"Use my local model for the blocked roles": the local model Models setup offers, proposed for those roles."""
    o = _local_offer()
    if o is None:
        return _out("No local or private model is in use by any role yet, so there is none to point the blocked roles "
                    "at: set one up in Models setup first (a server on this machine or your own network).", project,
                    control="use_local_model", route="#/models")
    roles = ", ".join(_role(r) for r in o["roles"])
    return _out(f"I can {_points(o)}. You confirm it, signed.", project,
                _act(factory, "use_local_model", {}, persona, None, f"Point the {roles} at {o['model']} on "
                                                                    f"{o['host']}"),
                "use_local_model", "#/models")


# -- models: priced, tested ------------------------------------------------------------------------------------------

def unpriced(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import model_status

    u = model_status.unpriced(factory)
    lines = [u["line"]]
    props: list = []
    for m in u["models"]:
        s = m["suggest"]
        lines.append(f"- {m['model']}: {s['said']}.")
        if s["args"] and len(props) < 3:
            props += _act(factory, "set_model_price", s["args"], persona, None, f"{s['label']}: {m['model']}")
        elif s["kind"] == "ask":
            lines.append(f"  Say \"set the price of {m['model']} to <input> and <output> per million tokens\".")
    if props:
        lines.append("Rihma can fill these in from where each model runs: confirm below.")
    return _out("\n".join(lines), None, props, "agent_ops_price" if props else "models_test", "#/models")


def tested(factory: Any, project: Any, persona: str) -> dict[str, Any]:
    from kernel import connect_needs, model_status, models_setup

    view = models_setup.models_view(probe=False)
    s = model_status.summary(factory, view)
    lines = [s["line"]] + [f"- {r.replace('_', ' ')}: {v['said']}" + (f" (preset {v['preset']['label']})"
                                                                     if v.get("preset") else "")
                           for r, v in s["roles"].items()]
    props: list = []
    if s["counts"].get("untested") or s["counts"].get("failed") or s["counts"].get("stale"):
        eps = {r["endpoint"] for r in view["roles"]}
        for ep in sorted(eps)[:2]:
            props += _act(factory, "test_connection", {"item": f"model:{ep}"}, persona, None,
                          f"Test the models at {ep}")
    connect_needs.forget()
    return _out("\n".join(lines), None, props, "models_test", "#/models")


# -- one connection: who wrote it, test it, disconnect it -------------------------------------------------------------

def _items(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import connect_actions, connect_items, itdata

    items = connect_actions.inventory(factory, project)
    itdata.with_health(factory, [x for x in items if "state" not in x])
    return connect_items.describe(factory, items)


def _match(items: list[dict[str, Any]], what: str) -> dict[str, Any] | None:
    w = re.sub(r"\s+", " ", what.lower()).strip()
    w = {"gh": "github", "claude": "claude code", "claudecode": "claude code"}.get(w.replace(" ", ""), w)
    return next((x for x in items if w in x["label"].lower() or w == x["id"].split(":")[-1]), None)


def _matches(items: list[dict[str, Any]], what: str) -> list[dict[str, Any]]:
    """Every connection the words name (Claude Code is connected in several folders), the first one first."""
    first = _match(items, what)
    if first is None:
        return []
    w = re.sub(r"\s+", " ", what.lower()).strip()
    w = {"gh": "github", "claude": "claude code", "claudecode": "claude code"}.get(w.replace(" ", ""), w)
    return [first] + [x for x in items if x is not first and w in x["label"].lower()]


def _who_line(x: dict[str, Any]) -> str:
    wr = x.get("written") or {}
    by = (f"by {wr['by']}" + (f" ({str(wr.get('persona')).replace('_', ' ')})" if wr.get("persona") else "")
          if wr.get("by") else "with no person on record")
    when = (" on " + str(wr["at"])[:16].replace("T", " ")) if wr.get("at") else ""
    rec = f", recorded as {wr['record']}" if wr.get("record") else ""
    kept = "; kept in " + ", ".join(x.get("kept_in") or []) if x.get("kept_in") else ""
    return f"{x['label']}: {wr.get('what')}, {by}{when}{rec}{kept}. Its last test: {_tested(x)}."


def who(factory: Any, project: Any, what: str) -> dict[str, Any] | None:
    found = _matches(_items(factory, project), what)
    if not found:
        return None
    lines = [_who_line(x) for x in found[:SHOWN]]
    if len(found) > SHOWN:
        lines.append(f"And {len(found) - SHOWN} more on the view.")
    return _out(("\n- ".join([f"{len(found)} connections match {what}:", *lines]) if len(found) > 1 else lines[0]),
                project)


def _tested(x: dict[str, Any]) -> str:
    h = x.get("health")
    if not h:
        return "never tested"
    return ("passed" if h.get("ok") else "failed" if h.get("ok") is False else "nothing to measure") + \
        f" {h.get('at')}: {h.get('why')}"


def test_one(factory: Any, project: Any, persona: str, what: str) -> dict[str, Any]:
    x = _match(_items(factory, project), what)
    if x is None:
        return _out(f"I found no {what} connection here: the view lists each one.", project)
    return _out(f"I can test {x['label']} now: {x['test']['said']}. The result is kept and recorded; you confirm it, "
                "signed.", project, _act(factory, "test_connection", {"item": x["id"]}, persona, project,
                                         f"Test {x['label']}"), "connect_test")


def disconnect_one(factory: Any, project: Any, persona: str, what: str) -> dict[str, Any]:
    x = _match([i for i in _items(factory, project) if i["kind"] == "agent"], what)
    if x is None:
        return _out(f"Nothing Rihmasto connected for {what} is found here, so there is nothing to disconnect.", project)
    owner = factory.project(x["projects"][0]) if x.get("projects") else None
    return _out(f"I can disconnect {x['label']}: {x['disconnect']['said']}. You confirm it, signed.", project,
                _act(factory, "disconnect_connection", {"item": x["id"], **({"project": owner.pid} if owner else {})},
                     persona, owner, f"Disconnect {x['label']}"), "connect_disconnect")


def _not_waiting(name: str, project: Any) -> dict[str, Any]:
    """A machine named that no project's code comes from: never another machine registered in its place."""
    where = f"{_scope(project)}'s code does not come from" if project is not None else "No project's code comes from"
    return _out(f"{where} a machine called {name} that is missing from the machines list, so there is nothing of it "
                f"to register: to add it, say \"add the machine {name}, ssh <alias>\".", project)


def _register_across(factory: Any, persona: str, name: str | None) -> dict[str, Any]:
    """Every project whose code comes from a machine not in the list, one fix each; only the one named, if named."""
    from kernel import connect_needs, fixes_hub

    regs = [f for f in fixes_hub.suggest(factory) if f["id"].startswith("connect.register-machine.")
            and (name is None or f["id"].endswith("." + connect_needs.host_slug(name)))]
    if not regs:
        return _not_waiting(name, None) if name else             _out("No project's code comes from a machine that is "
                                                                      "missing from the machines list.", None)
    props = []
    for f in regs[:2]:
        props += _act(factory, "apply_fixes", {"fixes": [f["id"]], "projects": f["projects"]}, persona, None,
                      f"{f['title']} ({len(f['projects'])} project(s))")
    said = "; ".join(f"{f['title'].removeprefix('Register the machine ')} for {len(f['projects'])} project(s)"
                     for f in regs)
    return _out(f"Machines to register: {said}. Each is one line in Rihmasto's own list; confirm below, signed.",
                None, props, "fixes_apply")


def register(factory: Any, project: Any, persona: str, name: str | None = None) -> dict[str, Any]:
    """The machine the projects' code comes from, registered; a machine the words name must be that one."""
    from kernel import connect_needs, project_origin

    name = None if not name or name.lower() in ANY_MACHINE else name.lower()
    if project is None:
        return _register_across(factory, persona, name)
    org = project_origin.origin(project)
    if org.get("kind") != "machine":
        return _out(f"{_scope(project)}'s code does not come from a machine over ssh ({org.get('url') or 'no origin'}),"
                    " so there is no machine to register for it. To add another, say \"add the machine <machine>, ssh "
                    "<alias>\".", project)
    if org.get("registered"):
        return _out(f"{org.get('machine')} is in the machines list already: test it with \"test the connection to "
                    f"{org.get('machine')}\".", project)
    host = str(org.get("host"))
    if name and connect_needs.host_slug(name) != connect_needs.host_slug(host):
        return _not_waiting(name, project)
    return _out(f"Its code comes from {org.get('url')}: I can add {host} to Rihmasto's machines list (reached by ssh "
                f"{host}), so it can be tested and asks carried there. You confirm it, signed.", project,
                _act(factory, "register_machine", {"name": connect_needs.host_slug(host), "address": host}, persona,
                     project, f"Register the machine {host}"), "connect_machine")


def set_mode(factory: Any, project: Any, persona: str, question: str) -> dict[str, Any]:
    audit = bool(re.search(r"audit|trace", question, re.I)) and not re.search(r"\b(?:apply|enforce)\b", question, re.I)
    mode = "audit" if audit else "apply"
    said = ("audit only: Rihma traces what is missing and offers no fix" if audit else
            "apply: Rihma offers each fix, and you confirm it, signed")
    return _out(f"I can set the connections of {_scope(project).lower() if project is None else _scope(project)} to "
                f"{said}.", project, _act(factory, "set_connect_mode", {"mode": mode}, persona, project,
                                          f"Connections: {'audit only' if audit else 'apply'}"), "connect_mode")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The answer by rule, or None when the question is not about connections, prices or model tests."""
    q = " ".join(str(question or "").split())
    if project is not None and str(project.pid).startswith("_"):
        project = None
    if MODE.search(q):
        return set_mode(factory, project, persona, q)
    if m := RUNNER.search(q):
        return runner_here(factory, project, persona, m["label"].rstrip(".").lower())
    if LOCAL.search(q):
        return use_local(factory, project, persona)
    if m := REGISTER.search(q):
        return register(factory, project, persona, m["name"])
    if m := DISCONNECT.search(q):
        return disconnect_one(factory, project, persona, m["what"])
    if UNPRICED.search(q):
        return unpriced(factory, project, persona)
    if TESTED.search(q):
        return tested(factory, project, persona)
    if m := TEST.search(q):
        return test_one(factory, project, persona, m["what"])
    if m := WHO.search(q):
        found = who(factory, project, m["what"])
        if found:
            return found
    if NEEDED.search(q):
        return needed(factory, project, persona, q)
    return None


__all__ = ["OPS", "answer", "needed", "runner_here", "tested", "unpriced", "use_local"]
