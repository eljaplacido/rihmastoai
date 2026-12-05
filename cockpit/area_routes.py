"""The build areas' cockpit routes (C18): each area names its routes module in its marked block.

A routes module is built as every other ``cockpit/*_routes.py``: ``ROUTES`` (method, path pattern, handler name), an
optional ``UNLOCKED`` set (reads that need no project lock), and a mixin class holding the handlers, which joins the
API class's bases (cockpit/server.py). An area adds one line in its block::

    AREAS.append(("cockpit.machine_copy_routes", "MachineCopyRoutes"))

With every block empty, the server's routes are what they were. A route name defined by two areas is refused.
"""

from __future__ import annotations

import importlib
from typing import Any

AREAS: list[tuple[str, str]] = []     # (module, mixin class)

# >>> mch: projects on several machines (FR-MCH1, FR-MCH2)
AREAS.append(("cockpit.machine_copy_routes", "MachineCopyRoutes"))   # FR-MCH1, FR-MCH2
# <<< mch

# >>> dev: development as it happens (FR-DEV3, FR-DEV4, FR-OBS2)
AREAS.append(("cockpit.devlive_routes", "DevliveRoutes"))   # /api/devlive... (FR-DEV3)
# <<< dev

# >>> run: following existing deployments (FR-DPL1..3)
AREAS.append(("cockpit.deploy_routes", "DeployRoutes"))
# <<< run

# >>> cld: cloud and remote agents' outputs (FR-CLD1, FR-CLD2)
AREAS.append(("cockpit.cloud_routes", "CloudRoutes"))
# <<< cld

# >>> ins: insights from elsewhere (FR-INS3, FR-INS4)
AREAS.append(("cockpit.insights_in_routes", "InsightsInRoutes"))
# <<< ins

# >>> rev: agent reviews and the brief's test command (FR-ARV1, FR-ARV2, FR-BTC1)
AREAS.append(("cockpit.agent_review_routes", "AgentReviewRoutes"))
# <<< rev

# >>> conn: Test connection everywhere (FR-RCH2, FR-RCH3)
AREAS.append(("cockpit.conn_test_routes", "ConnTestRoutes"))   # Test connection, Test all
# <<< conn

# >>> agent-connect-hooks: pause, resume, re-run, set up, connect any agent; held decisions (FR-SWM2, FR-QRM1)
AREAS.append(("cockpit.swarm_controls_routes", "SwarmControlsRoutes"))
# <<< agent-connect-hooks
# >>> w5-agent-delivery-asks: work and asks delivered to agents where they are (FR-XAG2, FR-RMN1, FR-SWM2, FR-HOF1)
AREAS.append(("cockpit.ask_inbox_routes", "AskInboxRoutes"))            # /api/asks/inbox, the poller (FR-XAG2)
AREAS.append(("cockpit.agent_delivery_routes", "AgentDeliveryRoutes"))  # hand-off into a session, resend, pull tokens
# <<< w5-agent-delivery-asks
# >>> w5-board: board variants and the discipline board, the external board in step (FR-STA2, FR-XBD1)
AREAS.append(("cockpit.board_variant_routes", "BoardVariantRoutes"))   # /api/board/variant, .../board/disciplines
AREAS.append(("cockpit.external_board_routes", "ExternalBoardRoutes"))   # .../board/link, .../board/sync, import
# <<< w5-board
# >>> pru: readiness, tab compare, evidence controls, understood, where it lives, Cynefin (FR-RDY1, FR-TAB1, FR-UND1)
AREAS.append(("cockpit.readiness_routes", "ReadinessRoutes"))       # readiness now vs should, a tab's comparison
AREAS.append(("cockpit.evidence_routes", "EvidenceRoutes"))         # a control's proof, detected line, activity
AREAS.append(("cockpit.understood_routes", "UnderstoodRoutes"))     # understood across projects, where it lives
AREAS.append(("cockpit.cynefin_routes", "CynefinRoutes"))           # Cynefin, advice only, measured in shadow
# <<< pru
# >>> data-review-charts-walkthrough: data re-read and budgets, review since last look, charts' impact, area tours
AREAS.append(("cockpit.data_budget_routes", "DataBudgetRoutes"))   # a folder map read again, store budgets
# <<< data-review-charts-walkthrough
# >>> w5-gft: governance, feedback and teams (FR-RSH1, FR-ITR1, FR-CLR1)
AREAS.append(("cockpit.gft_routes", "GftRoutes"))   # research sources and schedule, Telegram replies, view clarity
# <<< w5-gft
# >>> insights-capacity: capacity, shared quotas and which project needs attention (FR-F1, FR-QTA1, FR-STA1)
AREAS.append(("cockpit.capacity_routes", "CapacityRoutes"))
# <<< insights-capacity
# >>> w5-aia: the first notification channel (FR-NOT1)
AREAS.append(("cockpit.notify_routes", "NotifyRoutes"))   # /api/notify/... (FR-NOT1)
# <<< w5-aia
# >>> smc: stage 8, model versions and the causal layer (FR-STG8, FR-MLO1..3, FR-CAU1, FR-CAU2, FR-SCH1)
AREAS.append(("cockpit.maintain_routes", "MaintainRoutes"))   # stage 8, the effect, the canary, claims
AREAS.append(("cockpit.model_versions_routes", "ModelVersionsRoutes"))   # model versions (FR-MLO1, FR-MLO3)
# <<< smc


def _load() -> tuple[list[tuple[str, str, str]], set[str], tuple[type, ...]]:
    routes: list[tuple[str, str, str]] = []
    unlocked: set[str] = set()
    mixins: list[type] = []
    for module_name, mixin in AREAS:
        module = importlib.import_module(module_name)
        for method, pattern, name in module.ROUTES:
            if any(name == r[2] for r in routes):
                raise ValueError(f"the route {name!r} is defined by two areas")
            routes.append((method, pattern, name))
        unlocked |= set(getattr(module, "UNLOCKED", ()))
        mixins.append(getattr(module, mixin))
    return routes, unlocked, tuple(mixins)


ROUTES, UNLOCKED, MIXINS = _load()
