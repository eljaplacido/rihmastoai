"""The shared browser harness for the Square's tools (FR-SIG1-AC-4, AC-11, AC-12, AC-14, AC-15, AC-16): the game of
tests/signal_fixture.py adopted with its reports collected (tests/ui_square_acts.py), a second product to move
signals to, Telegram set up platform-wide, and helpers for the one-project coverage strip. Imported only by the
tests/test_ui_* files that drive Chrome; skipped when Chrome or git is missing."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from ui_square_acts import DRAWER, TOAST, SquareActsUi  # noqa: E402

from kernel import telegram_bot  # noqa: E402

IT = {"person": "Ilkka Example", "persona": "it"}
CHAT = "-1001234567890"


class SquareToolsUi(SquareActsUi):
    @classmethod
    def seed(cls) -> None:
        cls.ferry = cls.factory.new_project("Ferry timetable", mode="assume", maturity="demo", profile="web_service")
        telegram_bot.set_config(cls.factory, token_env="TG_BOT_TOKEN", chat_id="-1009999999999",
                                webhook_secret_env="TG_WEBHOOK_SEC", **IT)

    def tile(self, label: str) -> str:
        """The JavaScript for the coverage strip's cell of one family (one project shown)."""
        return ("((Array.from(document.querySelectorAll('.sqs-cov .nvs-tile')).find((t) => "
                f"(t.querySelector('.nvs-tile-t') || {{}}).textContent === '{label}') || {{}})"
                ".querySelector?.('.nvs-cell'))")

    def open_tile(self, label: str) -> str:
        self.browser.wait(f"!!({self.tile(label)})", f"the tile {label}")
        self.browser.eval(f"({self.tile(label)}).click()")
        return self.browser.wait(DRAWER, f"the drawer of {label}")

    def dark(self) -> None:
        b = self.browser
        b.cmd("Emulation.setEmulatedMedia", {"features": [{"name": "prefers-color-scheme", "value": "dark"}]})
        b.eval("document.documentElement.dataset.theme = 'dark'")


__all__ = ["CHAT", "DRAWER", "IT", "SquareToolsUi", "TOAST"]
