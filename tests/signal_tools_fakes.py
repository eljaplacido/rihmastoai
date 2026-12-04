"""The write-route inventories' rows for signals collected by themselves (FR-SIG1-AC-11, AC-12, AC-15, AC-16;
tests/test_brief_ln.py, tests/test_access.py): IT adds a webhook source whose rings are collected on the built
project's Square, a person says its find is not where users talk, IT binds it to a second project, names the built
project's Telegram feedback chat, adds a doorbell for its website form, and removes the webhook source. Each is
signed; a secret is named by its variable only. Moving a signal goes through ``post_signal_mark`` (its rows are
tests/signal_fakes.py's)."""

from __future__ import annotations

from typing import Any

HOOK = "tracker"
CHAT = "-1001234567890"


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    b, a = w["built"].pid, w["asking"].pid

    def it(who: str) -> dict[str, str]:
        return {"person": who, "persona": "it"}

    return [("post_hook_source", "POST", "/api/hooks/sources",
             lambda who, got: {"id": HOOK, "scheme": "standard", "secret_env": "TRACKER_WEBHOOK_SECRET",
                               "becomes": "project_signal", "bind": [b], **it(who)}),
            ("post_signal_find_dismiss", "POST", f"/api/projects/{b}/signal-sources/dismiss",
             lambda who, got: {"source": f"inbox:hook:{HOOK}", "reason": "a test sender, not its users",
                               "person": who, "persona": "product_owner"}),
            ("post_hook_source_bind", "POST", f"/api/hooks/sources/{HOOK}/bind",
             lambda who, got: {"projects": [b, a], **it(who)}),
            ("put_feedback_chat", "PUT", f"/api/projects/{b}/feedback-chat",
             lambda who, got: {"chat_id": CHAT, **it(who)}),
            ("post_signal_doorbell", "POST", f"/api/projects/{b}/signal-sources/doorbell",
             lambda who, got: {"id": f"{b[:30]}-form", "scheme": "standard", "secret_env": "FORM_WEBHOOK_SECRET",
                               **it(who)}),
            ("post_hook_source_remove", "POST", f"/api/hooks/sources/{HOOK}/remove", lambda who, got: it(who))]


__all__ = ["CHAT", "HOOK", "write_rows"]
