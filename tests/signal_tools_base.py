"""The shared case for the Square's tools (FR-SIG1-AC-11, AC-12, AC-14, AC-15, AC-16; FR-CNX1-AC-8): the small game
of tests/signal_fixture.py adopted into a fresh home, a second product to move signals to, and the helpers that ring
a doorbell and deliver a Telegram update. Skipped when git is not installed. Generic names only."""

from __future__ import annotations

import base64
import json
import shutil
import tempfile
import unittest
from pathlib import Path
from typing import Any

import signal_fixture
from test_signals_square import tree_of

from kernel import signal_detect, signal_found, signal_sources, telegram_bot
from kernel.hooks import sign_standard
from kernel.store import Factory, FixedClock

WHO = {"person": "Aino Example", "persona": "product_owner"}
IT = {"person": "Ilkka Example", "persona": "it"}
KEY = b"square-tools-test-signing-key-0123"
SECRET = "whsec_" + base64.b64encode(KEY).decode("ascii")
CHAT = "-1001234567890"
ENV = {"TG_BOT_TOKEN": "bot-token-for-a-test", "TG_WEBHOOK_SEC": "telegram-hook-secret", "FORM_SECRET": SECRET,
       "TRACKER_SECRET": SECRET}


def ops(answer: dict[str, Any]) -> list[str]:
    """The operations an answer proposes (a Take me there is no operation)."""
    return [p["args"]["op"] for p in answer["propose"] if p.get("action") != "open"]


def snapshot(home: Path) -> dict[str, bytes]:
    return {p.relative_to(home).as_posix(): p.read_bytes() for p in home.rglob("*")
            if p.is_file() and not p.name.endswith(".lock")}


class ToolsCase(unittest.TestCase):
    def setUp(self) -> None:
        if shutil.which("git") is None:
            self.skipTest("git is not installed")
        self.tmp = Path(tempfile.mkdtemp(prefix="rihma-sqt-")).resolve()
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.clock = FixedClock("2026-11-23T12:00:00Z")
        self.factory = Factory(self.tmp / "home", clock=self.clock)
        signal_detect.clear()
        signal_found.forget()
        self.game = signal_fixture.adopted(self)
        self.repo = self.tmp / "sig-repo-lakeside-village"
        self.ferry = self.factory.new_project("Ferry timetable", mode="assume", maturity="demo", profile="web_service")
        self.n = 0

    def finds(self, project: Any = None) -> dict[str, dict[str, Any]]:
        signal_found.forget()
        return {f["key"]: f for f in signal_found.detect(self.factory, project or self.game)["finds"]}

    def connect(self, key: str, project: Any = None) -> dict[str, Any]:
        return signal_sources.connect(self.factory, project or self.game, key, **WHO)

    def telegram(self) -> None:
        telegram_bot.set_config(self.factory, token_env="TG_BOT_TOKEN", chat_id="-1009999999999",
                                webhook_secret_env="TG_WEBHOOK_SEC", **IT)

    def update(self, text: str, chat: str = CHAT, mid: int = 1, who: str = "lake_player") -> dict[str, Any]:
        payload = {"message": {"message_id": mid, "text": text, "chat": {"id": int(chat)},
                               "from": {"username": who}}}
        return telegram_bot.ingest_webhook(self.factory, self.game, payload, secret_header=ENV["TG_WEBHOOK_SEC"],
                                           environ=ENV)

    def ring(self, source: str, doc: dict[str, Any], *, msg_id: str | None = None,
             key: bytes = KEY) -> dict[str, Any]:
        from kernel import hooks

        self.n += 1
        body = json.dumps(doc).encode("utf-8")
        msg_id = msg_id or f"msg_{self.n}"
        stamp = int(self.clock.now().timestamp())
        headers = {"webhook-id": msg_id, "webhook-timestamp": str(stamp),
                   "webhook-signature": sign_standard(key, msg_id, stamp, body)}
        return hooks.receive(self.factory, source, headers, body, environ=ENV)


__all__ = ["CHAT", "ENV", "IT", "KEY", "SECRET", "ToolsCase", "WHO", "ops", "snapshot", "tree_of"]
