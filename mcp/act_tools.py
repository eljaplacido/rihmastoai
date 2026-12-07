"""``rihma_act``: an Ask Rihma operation carried out over MCP (FR-SET1-AC-12), registered on mcp/server.py by one line.

``rihma_ask`` returns proposals (``propose[].args.call``) a coding agent could not carry out. ``rihma_act`` does one:
it takes an operation of kernel/assistant_ops.py ``OPS`` that is on the allow-list kernel/parity_more.py ``MCP_OPS``
(a read, a check or a scan run, a build, or a proposal filed for people to decide; never an operation that decides,
answers, approves, settles, delegates, sets the autonomy or the enforcement, changes a person's access, pauses,
stops, archives or removes: people make those in the cockpit), its project and its arguments, and:

1. checks it as the cockpit's Confirm would be offered (kernel/assistant_ops.py ``check``: the operation exists, its
   arguments are plain, its project is there and not archived, the persona may), which fills the call from the
   table, never from the client's words;
2. refuses it where its module is off (kernel/modules.py, as the cockpit does for every write) and, with access
   enforced, where the server's persona is not granted on the project;
3. runs the filled call in-process through the cockpit's own route (cockpit/server.py ``Api``), signed with the
   server's person and persona, so every rule of the route applies, and notes ``mcp_write`` in the ledger.
"""

from __future__ import annotations

import importlib
import json
from typing import Any

ARGS_LIMIT = 20000


def register(ns: dict[str, Any]) -> None:
    """Add ``rihma_act`` to the server's table and its handler to its class (``ns``: the server's globals)."""
    p = ns["_p"]
    ns["TOOLS"]["rihma_act"] = {
        "title": "Do an Ask Rihma operation", "read": False,
        "params": {"op": p("The operation, as rihma_ask proposes it (propose[].args.op).", limit=64),
                   "pid": p("The project id (omit for a Rihmasto-wide operation).", required=False, limit=81),
                   "args": p("Its arguments as a JSON object, as proposed.", required=False, limit=ARGS_LIMIT)},
        "description": "Carry out one operation rihma_ask proposed, through the cockpit's own route, signed and "
                       "checked as Confirm is. Only the operations on its allow-list: never a decision, an answer "
                       "or an "
                       "approval."}
    # Ask Rihma's own route is core; the operation's own route is checked where it runs (_run: require_route)
    ns["WRITE_ROUTES"]["rihma_act"] = "post_assistant"
    cls, tool_error = ns["RihmaMCP"], ns["ToolError"]

    def tool_act(self: Any, op: str, pid: str | None = None, args: str | None = None) -> dict[str, Any]:
        return act(self, op, pid, args, tool_error)

    cls.tool_act = tool_act


def _arguments(text: str | None, tool_error: type[Exception]) -> dict[str, Any]:
    if not text:
        return {}
    try:
        value = json.loads(text)
    except ValueError:
        raise tool_error("args is a JSON object, such as {\"check\": \"secrets\"}") from None
    if not isinstance(value, dict):
        raise tool_error("args is a JSON object, such as {\"check\": \"secrets\"}")
    return value


def act(mcp: Any, op: str, pid: str | None, text: str | None, tool_error: type[Exception]) -> dict[str, Any]:
    """Check the operation, then run its filled call through the cockpit's route; the route's answer, signed."""
    from kernel import assistant_ops
    from kernel.learn import FACTORY_PID, factory_project
    from kernel.parity_more import MCP_OPS

    if op not in assistant_ops.OPS:
        raise tool_error(f"refused: {op!r} is not an Ask Rihma operation. Decisions (deciding a card, answering a "
                         "question, approving, pausing, deploying) are made in the cockpit.")
    if op not in MCP_OPS:
        raise tool_error(f"refused: {op!r} decides, answers, approves or changes who may do what: people make it in "
                         "the cockpit. Over MCP: " + ", ".join(sorted(MCP_OPS)) + ".")
    if op == "ask_agent":    # the cockpit's route signs a person; an agent's own words go out as an agent's
        raise tool_error("refused: over MCP an agent speaks in the channel as itself: use rihma_channel_post "
                         "(or rihma_ask_rihma). ask_agent is a person's message, sent from the cockpit.")
    given = _arguments(text, tool_error)
    if not pid and isinstance(given.get("project"), str) and given["project"]:
        pid = given["project"]              # named in args: the same project checks, grant and ledger as pid
    project = mcp._project(pid) if pid else None
    full = {**given, "op": op, **({"project": pid} if pid else {})}
    why = assistant_ops.check(mcp.kernel_factory, project, mcp.persona, full)
    if why:
        raise tool_error(f"refused: {why}")
    call = full["call"]
    mcp._granted(pid or FACTORY_PID)
    status, out, route = _run(mcp, call, tool_error)
    where = project if project is not None else factory_project(mcp.kernel_factory)
    return {"op": op, "project": pid, "route": route, "status": status, "call": call, "result": out,
            "signed": mcp._signed(where, f"act:{op}", call["path"]),
            "note": "Carried out through the cockpit's own route. Decisions are made in the cockpit."}


def _run(mcp: Any, call: dict[str, Any], tool_error: type[Exception]) -> tuple[int, Any, str]:
    """The cockpit's route for ``call``, run in-process as a page's request would be, signed by the server."""
    from kernel import access as kaccess
    from kernel import modules as kmodules
    from kernel.canon import DecisionRefused

    cs = importlib.import_module("cockpit.server")   # the cockpit's own routes (read at run time, not typed here)
    found = cs._route(call["method"], call["path"])
    if found is None:
        raise tool_error(f"refused: {call['method']} {call['path']} is not a cockpit route")
    match, name = found
    pid = match.groupdict().get("pid")
    body = {**call["body"], "person": mcp.person, "persona": mcp.persona}
    server = cs.CockpitServer(mcp.kernel_factory, 0)   # one call's server, on a free loopback port it never serves
    try:
        api = cs.Api(server, kaccess.load(mcp.kernel_factory), mcp.identity)
        api.request_origin = server.origin
        api.forwarded = False
        with (kaccess.signing(mcp.identity), cs.kisolation.serving(mcp.kernel_factory), cs.kjournal.all_or_nothing()):
            kmodules.require_route(mcp.kernel_factory, name, pid)
            cs.refuse_archived(mcp.kernel_factory, name, pid)
            body = cs.ksolo_routes.as_needed(api, name, match.groupdict(), body)
            status, out = getattr(api, name)(body=body, query={}, **match.groupdict())
    except kmodules.ModuleOff as exc:
        raise tool_error(f"refused: {exc}") from None
    except cs.ApiError as exc:
        raise tool_error(f"refused ({exc.status}): {exc.message}") from None
    except (DecisionRefused, ValueError, PermissionError, KeyError, LookupError) as exc:
        raise tool_error(f"refused: {exc}") from None
    finally:
        server.server_close()
    return status, out, name
