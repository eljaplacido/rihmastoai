"""More of kernel/parity.py's tables, folded in after kernel/parity_more.py (so each of these wins on its control).

Kept apart so kernel/parity.py stays within the module size; tests/test_parity.py reads the folded tables.
"""

from __future__ import annotations

from typing import Any


def extend(ns: dict[str, Any]) -> None:
    """Fold these into kernel/parity.py's tables (``ns``: its globals)."""
    # >>> platform-models-folders-integrations: Gnomon's latest and a change's reach (FR-TM3) only read; a failing
    # model endpoint is fixed and tested again by rule (kernel/model_fix_chat.py, FR-MDL1), machine-wide; folders no
    # project claims are answered by rule with the part proposed (kernel/unclaimed_chat.py, FR-PRT1); what the code
    # connects to that its plan does not declare is declared or dismissed by rule (kernel/integration_detect_chat.py,
    # FR-ITD1).
    ns["READS"] = ns["READS"] | frozenset({"gnomon_latest_check", "scope_reach"})
    ns["CHAT"].update({
        "models_fix": ("op", "fix_model_endpoint"), "models_test": ("op", "test_model"),
        "unclaimed_folder": ("chat", "kernel.unclaimed_chat:answer"), "unclaimed_dismiss": ("op", "dismiss_folder"),
        "integrations_detected_declare": ("op", "declare_detected_integration"),
        "integrations_detected_dismiss": ("op", "dismiss_detected_integration")})
    # <<< platform-models-folders-integrations
    # >>> live map and swarm chat (FR-LMP1, FR-SWM1-AC-18..20)
    # The Live map's "things need you" list is said in Ask Rihma with the same items and their places to fix them
    # (kernel/mycelium_chat.py; across projects kernel/map_chat.py), its proposals by rule (Read the repository,
    # Connect).
    ns["CHAT"]["map_attention"] = ("chat", "kernel.mycelium_chat:answer")
    # <<< live map and swarm chat
    # >>> test runner: the one test-runner record on the Assessment tests card (FR-TRN1-AC-5)
    # Reading the record changes nothing (Ask Rihma answers it by rule, kernel/runner_chat.py); mapping it stays
    # assessment_runner_map, the op map_runner.
    ns["READS"] = ns["READS"] | frozenset({"test_runner_record"})
    # <<< test runner
