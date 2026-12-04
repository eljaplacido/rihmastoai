"""The command-line areas of the build (C18): each area names its own command module in its marked block.

kernel/cli.py loads every module named here: its ``add_parsers(sub)`` adds the area's commands, and its
``handlers(out, say)`` returns their handlers by command (``"official-copy read"``), which join cli.py's
``CAPABILITY`` table (a write is signed by a named person and persona there, as every other command). With no area
named, nothing is added: the command line is what it was. A module of ``kernel/`` is named without its package
(``"machine_copy_cli"``); a command named twice is refused.
"""

from __future__ import annotations

import importlib
from collections.abc import Callable
from typing import Any

MODULES: list[str] = []

# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
MODULES.append("machine_copy_cli")     # rihmasto official-copy show|read|set|probe
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
MODULES.append("devlive_cli")   # rihmasto devlive ... (kernel/devlive_cli.py)
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
MODULES.append("deploy_cli")   # rihmasto deployments ...
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
MODULES.append("cloud_cli")     # rihmasto cloud ... (kernel/cloud_cli.py)
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
MODULES.append("insight_import.cli")
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
MODULES.append("agent_review_cli")
# <<< rev

# >>> agent-connect-hooks: pause, resume, re-run, set up, connect any agent; held decisions (FR-SWM2, FR-QRM1)
MODULES.append("swarm_controls_cli")   # rihmasto swarm pause|unpause|resume|rerun|setup, deo, decisions
# <<< agent-connect-hooks
# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-SWM2, FR-XAG2, FR-RMN1)
MODULES.append("agent_delivery_cli")   # rihmasto agent-delivery ... (kernel/agent_delivery_cli.py)
# <<< w5-agent-delivery-asks
# >>> pru: readiness, tab compare, where it lives, Cynefin (FR-RDY1, FR-TAB1, FR-WHR1, FR-CYN1)
MODULES.append("readiness_cli")   # rihmasto readiness|where|cynefin ...
# <<< pru
# >>> w5-gft: governance, feedback and teams (FR-TCL1)
MODULES.append("address_cli")   # rihmasto address show|set|test (kernel/address_cli.py)
# <<< w5-gft
# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU1, FR-CAU2, FR-SCH1)
MODULES.append("stages_cli")   # rihmasto maintain ..., model-version ..., claim-check (kernel/stages_cli.py)
# <<< smc


def modules() -> list[Any]:
    """The areas' command modules, imported in the order named."""
    return [importlib.import_module(f"kernel.{name}") for name in MODULES]


def add_parsers(sub: Any) -> None:
    for module in modules():
        module.add_parsers(sub)


def handlers(out: Callable[..., Any], say: Callable[..., Any]) -> dict[str, Any]:
    """Every area's handlers, by command; a command two areas both handle is refused."""
    table: dict[str, Any] = {}
    for module in modules():
        for name, handler in module.handlers(out, say).items():
            if name in table:
                raise ValueError(f"the command {name!r} is handled by two areas")
            table[name] = handler
    return table
