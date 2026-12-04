"""Ask Rihma about Telegram replies to asks (M-012 D, FR-ITR1): "did anyone answer HQ-012 in Telegram?", "Telegram
replies waiting". Answered by rule from kernel/telegram_threads.py: who replied to which ask, and the signed accept
proposed for each (a Telegram user is not a signed person: a person accepts the reply as the answer).
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "accept_telegram_reply": ("Accept the Telegram reply as the answer", "POST",
                              "/api/projects/{pid}/telegram/replies/{reply}/accept", ("reply",), ("answer",),
                              "telegram_reply_accept"),
}
_ASKS = re.compile(r"\btelegram\b.{0,40}\b(repl(y|ies)|answer\w*)\b|\b(repl(y|ies)|answer\w*)\b.{0,40}\btelegram\b|"
                   r"\btelegram(issa|ista)\b.{0,30}\bvasta", re.I)
SHOWN = 5


def answer(factory: Any, question: str, project: Any, persona: str, view: str | None = None) -> dict | None:
    q = str(question or "")
    if not _ASKS.search(q):
        return None
    from kernel import telegram_threads as tt

    named = sorted({m.upper() for m in tt.ASK_ID.findall(q)})
    if project is None:
        return _out("Which project? Open it and ask again: Telegram replies are kept with the project's asks.",
                    "#/projects", [])
    route = f"#/p/{project.pid}/loop"
    rows = [r for r in tt.replies(project) if not named or set(named) & set(r["asks"])]
    if not rows:
        about = f" to {', '.join(named)}" if named else ""
        return _out(f"No Telegram reply{about} waits in {project.meta.get('title') or project.pid}. A reply counts "
                    "when it answers the bot's message for the ask, or names the ask id (HQ-012, AK-0001). To send an "
                    "ask into the group, make an answer link with Telegram as its channel.", route, [])
    return _waiting(factory, project, persona, rows, route)


def _waiting(factory: Any, project: Any, persona: str, rows: list[dict[str, Any]], route: str) -> dict:
    from kernel import assistant_ops

    props = [assistant_ops.proposal(factory, "accept_telegram_reply", {"reply": r["id"]}, persona=persona,
                                    project=project, summary=f"{', '.join(r['asks'])}: {r['words'][:60]}")
             for r in rows[:SHOWN]]
    lines = [f"- {r['from']} on {', '.join(r['asks'])} ({r['id']}): \"{r['words'][:140]}\"" for r in rows[:SHOWN]]
    return _out(f"{len(rows)} Telegram repl{'y' if len(rows) == 1 else 'ies'} wait for a person to accept:\n"
                + "\n".join(lines) + "\nA Telegram user is not signed in, so nothing is answered until you accept. "
                "Confirm below to accept one as the answer, signed by you (as the persona the ask was put to), or "
                "press Accept as answer on the ask.", route, [p for p in props if p])


def _out(text: str, route: str, propose: list[Any]) -> dict:
    return {"answer": text, "navigate": {"route": route, "control": "telegram_reply_accept"},
            "propose": propose or [{"action": "open", "args": {"route": route}, "why": "Take me there"}],
            "dropped": [], "sources": [], "by": "rule", "matches": ["telegram_reply_accept"]}


__all__ = ["OPS", "answer"]
