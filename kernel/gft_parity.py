"""The governance, feedback and teams build's parity rows (kernel/parity_areas.py folds them in): how Ask Rihma does
each new control, which new controls only read, and each new signed command's cockpit route (FR-SET1-AC-8)."""

from __future__ import annotations

READS: set[str] = {
    "fbl_select",           # ticks an item for Close selected; changes nothing by itself (FR-FBL2)
    "as_risk_cell",         # lists one cell's findings; Ask Rihma answers "where are the risks?" (kernel/risk_chat.py)
    "deploy_rail_stop",     # opens where a stop is fixed; Ask Rihma answers "where is it stuck?" (kernel/risk_chat.py)
    "view_clarity",         # how clear each view is; Ask Rihma answers by rule (kernel/view_rubric_chat.py, FR-CLR1)
}
CHAT: dict[str, tuple[str, str]] = {
    # a person's verdict on feedback and a batch (kernel/feedback_verdict_chat.py, feedback_close_chat.py, FR-FBL2)
    "fbl_works": ("op", "confirm_feedback"), "fbl_close": ("op", "close_feedback"),
    "fbl_reopen_closed": ("op", "reopen_closed_feedback"), "fbl_batch": ("op", "batch_feedback"),
    # research and its schedule and sources (kernel/research_chat.py, FR-RSH1); a Telegram reply accepted (FR-ITR1)
    "research_run": ("op", "run_research"), "research_schedule": ("op", "schedule_research"),
    "research_sources": ("op", "set_research_sources"), "telegram_reply_accept": ("op", "accept_telegram_reply"),
}
CLI_ROUTES: dict[str, str] = {
    # a team's own settings and the address others use, from a terminal (kernel/team_settings_cli.py, address_cli.py)
    "teams settings-set": "post_team_settings", "teams settings-undo": "post_team_settings_undo",
    "address set": "post_reach_address",
}
