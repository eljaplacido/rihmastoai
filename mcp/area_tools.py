"""The build areas' MCP tools (C18): each area names its tools module in its marked block.

A tools module is built as mcp/bridge_tools.py: ``register(ns)`` adds its tools to the server's table and their
handlers to its class (``ns``: mcp/server.py's globals), and adds a write tool's route to ``ns["WRITE_ROUTES"]``. An
area adds one line in its block::

    MODULES.append("mcp.machine_tools")

With every block empty, the server's tools are what they were.
"""

from __future__ import annotations

import importlib
from typing import Any

MODULES: list[str] = []

# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
MODULES.append("mcp.machine_tools")      # rihma_official_copy, rihma_machines, ...
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
MODULES.append("mcp.devlive_tools")   # rihma_dev_now, rihma_dev_machines, rihma_dev_report
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
MODULES.append("mcp.deploy_tools")
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
MODULES.append("mcp.cloud_tools")
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
MODULES.append("mcp.insight_tools")
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
MODULES.append("mcp.agent_review_tools")
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
MODULES.append("mcp.conn_tools")   # rihma_test_connection, rihma_connections
# <<< conn
# >>> pru: which project a folder is, where it lives, readiness (FR-WHR1-AC-7, FR-RDY1)
MODULES.append("mcp.where_tools")   # rihma_which_project, rihma_where, rihma_readiness
# <<< pru

# >>> w5-board: a board kept outside git carried by a coding agent (FR-XBD1-AC-5)
MODULES.append("mcp.board_tools")   # rihma_board_read, rihma_board_outbox, rihma_board_report
# <<< w5-board

# >>> w5-gft: governance, feedback and teams (FR-FBL2)
MODULES.append("mcp.feedback_tools")   # rihma_feedback_report: an agent files feedback, signed for its operator
# <<< w5-gft


ADDED: dict[str, list[str]] = {"tools": [], "write_routes": []}    # what the areas added, for the registry test


def refusing(fn: Any, tool_error: type) -> Any:
    """A tool handler whose plain refusal (ValueError, KeyError, LookupError) reaches the agent as a tool error."""
    def wrapped(self: Any, *args: Any, **kwargs: Any) -> Any:
        try:
            return fn(self, *args, **kwargs)
        except (ValueError, KeyError, LookupError) as exc:
            raise tool_error(str(exc.args[0] if isinstance(exc, KeyError) and exc.args else exc)) from None
    wrapped.__name__ = fn.__name__
    return wrapped


def register(ns: dict[str, Any]) -> None:
    """Register every area's tools into the MCP server's namespace, in the order named."""
    tools, writes = set(ns["TOOLS"]), set(ns["WRITE_ROUTES"])
    for name in MODULES:
        importlib.import_module(name).register(ns)
    ADDED["tools"] = sorted(set(ns["TOOLS"]) - tools)
    ADDED["write_routes"] = sorted(set(ns["WRITE_ROUTES"]) - writes)
