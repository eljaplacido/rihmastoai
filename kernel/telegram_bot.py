"""Opt-in 2-way Telegram Bot connector (zero stored secrets: env var names only).

Lets IT configure a Telegram Bot token environment variable (e.g. ``$TELEGRAM_BOT_TOKEN``), a target
group ``chat_id``, and a webhook secret environment variable (``$TELEGRAM_WEBHOOK_SECRET``):
- ``send_message`` pushes formatted review prompts (``/o/`` live view + ``/r/`` signed answer link) straight
  into a Telegram group.
- ``ingest_webhook`` verifies ``X-Telegram-Bot-Api-Secret-Token`` with constant-time comparison and routes
  group feedback back into the project's People in the loop / agent channel with full Telegram attribution; a
  message from the project's own feedback chat (kernel/telegram_feedback.py) is also kept, masked, in its signal
  inbox, so the Square collects it (FR-SIG1-AC-15).
"""

from __future__ import annotations

import hmac
import json
import os
import re
import urllib.error
import urllib.request
from collections.abc import Callable, Mapping
from typing import Any

from kernel import agent_channel as ch
from kernel import hitl
from kernel.canon import DecisionRefused
from kernel.hooks import ENV_NAME
from kernel.learn import factory_project
from kernel.people import is_person

WEBHOOK_PREFIX = "/t/webhook/"
_CHAT_ID = re.compile(r"-?\d{5,20}\Z")
_ASK_ID = re.compile(r"\b(HQ-\d{3,6}|AK-\d{4,6})\b", re.I)   # a people-in-the-loop ask or an agent ask (FR-ITR1)
PostFn = Callable[[str, bytes, dict[str, str]], tuple[int, str]]


def config(factory: Any, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Current Telegram Bot configuration (env var names only, never secret values)."""
    env = os.environ if environ is None else environ
    tg = (hitl.settings(factory).get("channels") or {}).get("telegram") or {}
    t_env = tg.get("token_env") or ""
    s_env = tg.get("webhook_secret_env") or ""
    chat_id = tg.get("chat_id") or ""
    return {
        "token_env": t_env or None,
        "chat_id": chat_id or None,
        "webhook_secret_env": s_env or None,
        "configured": bool(t_env and chat_id),
        "token_present": bool(t_env and env.get(t_env)),
        "webhook_ready": bool(s_env and env.get(s_env)),
    }


def _validate_cfg(t_env: str, s_env: str, cid: str) -> None:
    if t_env and not ENV_NAME.match(t_env):
        raise ValueError("token_env must be an environment variable name (like TELEGRAM_BOT_TOKEN), never the token")
    if s_env and not ENV_NAME.match(s_env):
        raise ValueError("webhook_secret_env must be an environment variable name (like TELEGRAM_WEBHOOK_SECRET)")
    if cid and not _CHAT_ID.match(cid):
        raise ValueError("chat_id must be the numeric Telegram group/chat ID (like -1001234567890)")


def set_config(factory: Any, *, token_env: str | None, chat_id: str | None,
               webhook_secret_env: str | None, person: str, persona: str) -> dict[str, Any]:
    """IT configures Telegram Bot env var names and group chat_id (never raw secrets)."""
    if not is_person(person) or persona != "it":
        raise DecisionRefused("IT configures the Telegram Bot channel: a named person as IT")
    t_env, s_env, cid = str(token_env or "").strip(), str(webhook_secret_env or "").strip(), str(chat_id or "").strip()
    _validate_cfg(t_env, s_env, cid)
    factory_project(factory)
    with hitl.updating_settings(factory) as cfg:
        cfg.setdefault("channels", {})["telegram"] = {
            "token_env": t_env or None, "chat_id": cid or None, "webhook_secret_env": s_env or None,
        }
    factory_project(factory).log("telegram_channel_set", {
        "configured": bool(t_env and cid), "token_env": t_env or None,
        "webhook_secret_env": s_env or None, "person": person, "persona": persona,
    })
    return config(factory)


def _http_post(url: str, body: bytes, headers: dict[str, str]) -> tuple[int, str]:
    req = urllib.request.Request(url, data=body, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=12) as resp:  # noqa: S310  (fixed https://api.telegram.org)
            return int(resp.status), resp.read(2048).decode("utf-8", errors="replace")
    except urllib.error.HTTPError as exc:
        return int(exc.code), exc.read(512).decode("utf-8", errors="replace")


def send_message(factory: Any, text: str, *, environ: Mapping[str, str] | None = None,
                 post: PostFn | None = None) -> dict[str, Any]:
    """Send a formatted message directly to the configured Telegram group."""
    env = os.environ if environ is None else environ
    cfg = config(factory, env)
    if not cfg["configured"]:
        return {"ok": False, "outcome": "not_configured",
                "said": ("Telegram Bot is not configured yet: IT sets $TELEGRAM_BOT_TOKEN "
                         "and group chat_id under Channels.")}
    token = env.get(cfg["token_env"] or "") or ""
    if not token:
        return {"ok": False, "outcome": "missing_env",
                "said": f"Environment variable ${cfg['token_env']} is not set on this host."}
    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = json.dumps({"chat_id": cfg["chat_id"], "text": str(text or "")[:4000],
                          "disable_web_page_preview": False}).encode("utf-8")
    sender = post or _http_post
    try:
        status, _body = sender(url, payload, {"Content-Type": "application/json"})
    except OSError as exc:
        clean = str(exc).replace(token, f"<${cfg['token_env']}>")
        return {"ok": False, "outcome": "failed", "said": f"Telegram send failed: {clean[:180]}"}
    ok = 200 <= status < 300
    mid = re.search(r'"message_id"\s*:\s*(\d+)', _body or "") if ok else None   # kept for replies (FR-ITR1)
    return {"ok": ok, "status": status, "outcome": "delivered" if ok else "failed",
            "message_id": int(mid.group(1)) if mid else None,
            "said": "Sent directly to your Telegram group." if ok else f"Telegram API returned HTTP {status}."}


def _sender_name(msg: dict[str, Any]) -> str:
    sender = msg.get("from") or {}
    return f"@{sender['username']}" if sender.get("username") else str(sender.get("first_name") or "Telegram reviewer")


def check_secret(factory: Any, secret_header: str | None, environ: Mapping[str, str] | None = None) -> None:
    """Refuse (PermissionError) unless the header carries the configured webhook secret."""
    env = os.environ if environ is None else environ
    cfg = config(factory, env)
    expected = env.get(cfg["webhook_secret_env"] or "") if cfg["webhook_secret_env"] else ""
    if not expected or not hmac.compare_digest(str(secret_header or ""), expected):
        raise PermissionError("invalid or unconfigured Telegram webhook secret")


def ingest_webhook(factory: Any, project: Any, payload: dict[str, Any], *,
                   secret_header: str | None, environ: Mapping[str, str] | None = None) -> dict[str, Any]:
    """Verify Telegram webhook secret and route group feedback into Rihmasto with full attribution."""
    check_secret(factory, secret_header, environ)
    msg = payload.get("message") or payload.get("edited_message") or {}
    text = str(msg.get("text") or "").strip()
    if not text:
        return {"ok": True, "ignored": True, "reason": "no text message"}
    who = _sender_name(msg)
    linked = __import__("kernel.telegram_threads", fromlist=["on_message"]).on_message(factory, project, msg, who, text)
    if linked:   # a reply to an ask: a proposed answer a person accepts (FR-ITR1)
        return {"ok": True, "recorded": True, "message_id": linked["proposal"], "from": who, "asks": linked["asks"]}
    ask_match = _ASK_ID.search(text)
    ask_ref = ask_match.group(1).upper() if ask_match else None
    posted = ch.post(project, author=ch.person(f"{who} (Telegram)", "end_user"), kind="note",
                     text=f"[Telegram group feedback] {text[:2000]}",
                     refs={"cards": [], "tasks": [], "criteria": []})
    project.log("telegram_feedback_received", {"from": who, "message_id": posted["id"], "ask_ref": ask_ref})
    return {"ok": True, "recorded": True, "message_id": posted["id"], "from": who, "ask_ref": ask_ref,
            **_as_signal(factory, project, msg, text, who)}


def _as_signal(factory: Any, project: Any, msg: dict[str, Any], text: str, who: str) -> dict[str, Any]:
    """A message from the project's own feedback chat, kept in its signal inbox (masked); another chat: nothing."""
    from kernel import signal_inbox, telegram_feedback

    chat = str((msg.get("chat") or {}).get("id") or "")
    if not chat or chat != telegram_feedback.chat_of(project):
        return {}
    rid = msg.get("message_id") if isinstance(msg.get("message_id"), int) else None
    if rid is None:
        return {}
    kept = signal_inbox.keep(project, f"telegram:{chat}", rid=rid, text=text, who=who,
                             at=factory.clock.stamp(), kind="feedback")
    return {"signal": f"telegram:{chat}:{rid}", "kept": kept is not None}


_PID = re.compile(r"[a-z0-9][a-z0-9-]{0,80}")


def ours(path: str) -> bool:
    return path.startswith(WEBHOOK_PREFIX)


def serve(handler: Any, factory: Any) -> None:
    """Handle POST /t/webhook/<pid> verified strictly by X-Telegram-Bot-Api-Secret-Token."""
    pid = handler.path[len(WEBHOOK_PREFIX):].split("?", 1)[0].strip("/")
    secret = handler.headers.get("X-Telegram-Bot-Api-Secret-Token")
    try:
        check_secret(factory, secret)        # before anything is read or looked up: no answer tells of a project
        length = int(handler.headers.get("Content-Length") or "0")
        raw = handler.rfile.read(min(length, 65536)) if length > 0 else b"{}"
        payload = json.loads(raw.decode("utf-8")) if raw else {}
        if not _PID.fullmatch(pid):
            raise ValueError("no such project")
        try:
            project = factory.project(pid)
        except KeyError:                     # the kernel's words name the home's folder: not for an outside caller
            raise ValueError("no such project") from None
        out = ingest_webhook(factory, project, payload if isinstance(payload, dict) else {},
                             secret_header=secret)
        handler._json(200, out)
    except PermissionError as exc:
        handler._json(403, {"error": str(exc)})
    except RecursionError:
        handler._json(400, {"error": "the body is not valid JSON"})
    except (KeyError, ValueError, json.JSONDecodeError) as exc:
        handler._json(400, {"error": str(exc)})


__all__ = ["WEBHOOK_PREFIX", "config", "ingest_webhook", "ours", "send_message", "serve", "set_config"]
