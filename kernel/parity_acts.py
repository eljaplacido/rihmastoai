"""More of kernel/parity.py's tables, folded in last (after kernel/parity_more.py and kernel/parity_late.py, so each
of these wins on its control): the organic Board's own work, acting on the Square's signals, the Knowledge graph's
views, live sync alerts and the portfolio.

Kept apart so kernel/parity.py stays within the module size; tests/test_parity.py reads the folded tables.
"""

from __future__ import annotations

from typing import Any


def extend(ns: dict[str, Any]) -> None:
    """Fold these into kernel/parity.py's tables (``ns``: its globals)."""
    # >>> board: the organic board's own work (FR-OBD1)
    # A card moved or its move taken back, the scan's proposals decided, the session hooks, a person's lane choices and
    # Rihma's proposals applied: each proposed by rule in Ask Rihma (kernel/board_chat.py), confirmed and signed. A card
    # opened, a part's filter and the delivery documents only read; "show the board for <part>" is Ask's parts answer.
    ns["CHAT"].update({
        "board_move": ("op", "move_board_card"), "board_unmove": ("op", "unmove_board_card"),
        "scan_proposals": ("op", "accept_scan_proposals"), "scan_proposals_dismiss": ("op", "dismiss_scan_proposal"),
        "scan_proposals_source": ("op", "dismiss_scan_source"), "scan_proposals_auto": ("op", "set_scan_auto_own"),
        "scan_proposals_restore": ("op", "restore_scan_proposal"), "board_hooks_start": ("op", "set_board_hooks"),
        "board_hooks_end": ("op", "set_board_hooks"), "board_prefs": ("op", "save_board_prefs"),
        "ob_proposal_apply": ("op", "apply_fixes"), "board_part": ("chat", "kernel.ask_records_more:parts")})
    ns["READS"] = ns["READS"] | frozenset({"ob_card_open", "scan_delivery_docs"})
    ns["CLI_ROUTES"].update({"board move": "post_board_move", "board unmove": "post_board_unmove"})
    # <<< board
    # >>> square-signals-feedback: the Square's signals and themes, a tester's verdict, Not fixed (FR-SGA1, FBX1)
    # A signal told, reopened or not noise after all, a theme renamed, merged or marked noise, every open theme made a
    # change (kernel/signal_acts_chat.py), a tester's verdict on a fix (kernel/try_chat.py) and a fixed feedback item
    # moved back (kernel/feedback_loop_chat.py): each proposed by rule and signed on Confirm. The weekly volume only
    # reads.
    ns["CHAT"].update({
        "signal_told": ("op", "mark_signal_told"), "signal_reopen": ("op", "reopen_signal"),
        "signal_unmark": ("op", "unmark_signal"), "signal_theme_rename": ("op", "rename_signal_theme"),
        "signal_theme_merge": ("op", "merge_signal_themes"), "signal_theme_noise": ("op", "mark_theme_noise"),
        "signal_theme_unnoise": ("op", "unmark_theme_noise"),
        "signal_themes_all": ("op", "themes_to_changes"), "try_confirm": ("op", "try_confirm"),
        "try_reopen": ("op", "try_reopen"), "fbl_reopen": ("op", "reopen_feedback")})
    ns["READS"] = ns["READS"] | frozenset({"square_volume"})
    # <<< square-signals-feedback
    # >>> graph-views: bubbles, layers, pinned nodes and saved views on the Knowledge graph (FR-GRV3)
    # Expanding a cluster, a layer and a node pinned in place change no record (kernel/graph_bubble_chat.py and
    # kernel/graph_layers_chat.py open the map that way); a saved view is proposed by rule (kernel/graph_view_chat.py)
    # and confirmed, signed, as the person's preference (this wins over kernel/parity_more.py's open answer).
    ns["READS"] = ns["READS"] | frozenset({"graph_expand", "graph_layers", "graph_node_pin"})
    ns["CHAT"]["graph_presets"] = ("op", "save_graph_view")
    # <<< graph-views
    # >>> alerts-sources-portfolio: live sync alerts, what a scan read, the portfolio (w4)
    # The bell and its filters only read (FR-SAL1); Investigate now is proposed by rule (kernel/sync_alerts_chat.py),
    # signed. What the secret scan read only reads (FR-SCV1). The portfolio only reads; scanning its stale projects is
    # Rihma's scan fix, applied with one signature (apply_fixes, FR-PFL1).
    ns["READS"] = ns["READS"] | frozenset({"sync_alerts", "sync_alerts_filter", "health_scan_coverage",
                                           "portfolio_widget"})
    ns["CHAT"].update({"sync_alerts_investigate": ("op", "investigate_sync"), "portfolio_scan": ("op", "apply_fixes")})
    # <<< alerts-sources-portfolio
    _extend_w5(ns)


def _extend_w5(ns: dict[str, Any]) -> None:
    """Wave-5 additions to kernel/parity.py's tables."""
    # >>> board-structures-scan: questions/updates, priority/epics, ownership/contracts, PRs, starters, since, readiness
    ns["READS"] = ns["READS"] | frozenset({
        "board_questions_open", "board_updates_open", "board_since", "board_since_window", "board_prs",
        "ps_owners", "ps_decisions", "ps_contracts", "ps_agent", "scan_missing_starter",
    })
    ns["CHAT"].update({
        "scan_missing_file": ("action", "report_change"),
        "readiness_fix": ("chat", "kernel.scan_readiness_chat:answer"),
        "scan_accept": ("op", "accept_scan_sources"),
    })
    # <<< board-structures-scan
    # >>> context-knowledge-graph: knowledge given to agents, findings filed, capture, own requirements, the map (w5)
    # A note given to the agents or retired, a compression finding filed on Rihmasto, its own requirements imported
    # and a selection on the map named as a group: each proposed by rule (kernel/context_knowledge_chat.py,
    # kernel/context_findings_chat.py, kernel/own_reqs_chat.py, kernel/graph_chat.py), confirmed and signed. Checking a
    # term, the capture checklist and the comparison only read; an area's next step is Ask Rihma's capture answer.
    ns["CHAT"].update({"context_knowledge_add": ("op", "add_context_knowledge"),
                       "context_knowledge_retire": ("op", "retire_context_knowledge"),
                       "context_findings_file": ("op", "file_context_finding"),
                       "own_reqs_import": ("op", "import_own_requirements"), "graph_select": ("op", "name_group"),
                       "capture_next": ("chat", "kernel.capture_chat:answer")})
    ns["READS"] = ns["READS"] | frozenset({"context_knowledge_check", "capture_checklist", "own_reqs"})
    # <<< context-knowledge-graph
