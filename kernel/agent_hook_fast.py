"""The fast path of Rihmasto's coding-agent hook (FR-SWM1): run on every tool call, so it imports nothing but json,
os and sys.

    python -I "<rihmasto>/kernel/agent_hook_fast.py" --home <home> --pid <project> --harness claude-code --event E

It reads the event from stdin, keeps the session's presence beat (at most once a minute for a tool call, always for
a start, a prompt, a stop, a notice or an end) and reads the mailbox's small pending index
(``agent_mailbox.pending.json``). When no nudge waits for this session or its tool, it exits there with no output.
When one does, it hands the event to kernel/agent_hook.py, which claims the nudge and answers Claude Code with its
text. Whatever fails, it exits 0: a hook never stands in an agent's way.
"""

import json
import os
import sys

ALWAYS = ("SessionStart", "Stop", "SessionEnd", "Notification", "UserPromptSubmit")
DELIVER = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop")
BEAT_S = 60


def _args(argv):
    out = {"harness": "claude-code"}
    it = iter(argv)
    for a in it:
        if a.startswith("--"):
            out[a[2:]] = next(it, "")
    return out


def _waits(project_dir, harness, session):
    try:
        with open(os.path.join(project_dir, "agent_mailbox.pending.json"), encoding="utf-8") as fh:
            targets = json.load(fh).get("targets") or {}
    except (OSError, ValueError, AttributeError):
        return False
    for key, n in targets.items():
        if not n:
            continue
        tool, _, sess = key.partition(":")
        if tool in (harness, "coding-agent") and (not sess or str(session).lower().startswith(sess)):
            return True
    return False


def _due(path, event):
    """Whether the beat is to be written: always for a start, a prompt, a stop, a notice or an end; else at most once a
    minute."""
    import time

    try:
        return event in ALWAYS or time.time() - os.stat(path).st_mtime >= BEAT_S
    except OSError:
        return True


def _old(path):
    try:
        with open(path, encoding="utf-8") as fh:
            return json.load(fh)
    except (OSError, ValueError):
        return {}


def _beat(project_dir, harness, session, event, payload):
    import time

    safe = "".join(c for c in str(session or "unknown") if c.isalnum() or c == "-")[:64] or "unknown"
    folder = os.path.join(project_dir, "agent_presence")
    path = os.path.join(folder, safe + ".json")
    if not _due(path, event):
        return
    old = _old(path)
    now = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    doc = {"harness": harness, "session": str(session or "")[:64], "event": event, "at": now,
           "first_at": old.get("first_at") or now, "cwd": str(payload.get("cwd") or "")[:400],
           "beats": int(old.get("beats") or 0) + 1, "waiting": event == "Notification", "ended": event == "SessionEnd"}
    if event == "Notification" and payload.get("message"):
        doc["note"] = str(payload["message"])[:140]
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)


def main(argv=None, stdin=None):
    a = _args(sys.argv[1:] if argv is None else argv)
    try:
        raw = (stdin or sys.stdin).read(1_000_000)
        payload = json.loads(raw) if raw.strip() else {}
        payload = payload if isinstance(payload, dict) else {}
        project_dir = os.path.join(a.get("home") or "", "projects", a.get("pid") or "")
        if not a.get("pid") or not os.path.isdir(project_dir):
            return 0
        session, event, harness = payload.get("session_id") or "", a.get("event") or "", a["harness"]
        if not (event in DELIVER and _waits(project_dir, harness, session)):
            _beat(project_dir, harness, session, event, payload)
            return 0
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from kernel import agent_hook

        out = agent_hook.handle(a["home"], a["pid"], harness, event, payload)
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as exc:  # noqa: BLE001 - a hook never stands in the agent's way
        sys.stderr.write(("rihmasto agent hook: %s: %s" % (type(exc).__name__, exc))[:300] + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
