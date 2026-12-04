"""The fast path of Rihmasto's coding-agent hook (FR-SWM1): run on every tool call, so it imports nothing but json,
os and sys.

    python -I "<rihmasto>/kernel/agent_hook_fast.py" --home <home> --pid <project> --harness claude-code --event E

It reads the event from stdin, keeps the session's presence beat (at most once a minute for a tool call, always for
a start, a prompt, a stop, a notice or an end) and reads the mailbox's small pending index
(``agent_mailbox.pending.json``). When no nudge waits for this session or its tool, it exits there with no output.
When one does, or the session starts or ends (``BOARD_EVENTS``), it hands the event to kernel/agent_hook.py, which
claims the nudge, gives a starting session the Board's open cards, starts the rescan at its end, and answers Claude
Code with its text. Whatever fails, it exits 0: a hook never stands in an agent's way.

Before any of that (FR-SWM2-AC-10, FR-PTH1): a session a person paused from Rihmasto (``agent_holds/<id>.json``,
kernel/agent_hold.py) is stopped at its next tool call, tool result or prompt (``continue: false``, and a ``deny``
before a tool call) and left alone at its stop; an edit (Edit, Write, MultiEdit, NotebookEdit) of a path the project's
path guard forbids is denied before it runs, one outside the allowed paths is asked of the person, from the guard's
small cache (``path_guard.json``, kernel/path_guard_enforce.py). Cursor's events (``beforeSubmitPrompt``, ``stop``)
are delivered like Claude Code's, its session being the ``conversation_id`` (FR-SWM2-AC-3).
"""

import json
import os
import sys

ALWAYS = ("SessionStart", "Stop", "SessionEnd", "Notification", "UserPromptSubmit", "beforeSubmitPrompt", "stop")
DELIVER = ("SessionStart", "UserPromptSubmit", "PostToolUse", "Stop", "beforeSubmitPrompt", "stop")   # + Cursor's
BOARD_EVENTS = ("SessionStart", "SessionEnd")   # the Board's open cards at a start, a rescan at the end (FR-OBD1)
BEAT_S = 60
HOLD_AT = ("PreToolUse", "PostToolUse", "UserPromptSubmit")   # a paused session stops at its next step (SWM2-AC-10)
EDITS = ("Edit", "Write", "MultiEdit", "NotebookEdit")         # the tool calls the path guard answers (FR-PTH1)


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


def _held(project_dir, session):
    """The hold a person put on this session from Rihmasto (kernel/agent_hold.py), or None: an exists test first."""
    sid = "".join(c for c in str(session or "") if c.isalnum() or c == "-")[:8].lower()
    path = os.path.join(project_dir, "agent_holds", (sid or "unknown") + ".json")
    if not sid or not os.path.exists(path):
        return None
    try:
        with open(path, encoding="utf-8") as fh:
            doc = json.load(fh)
    except (OSError, ValueError):
        doc = {}
    return doc if isinstance(doc, dict) else {}


def _stopped(event, hold):
    reason = (": " + hold["reason"]) if hold.get("reason") else ""
    why = f"Paused from Rihmasto by {hold.get('by') or 'a person'}{reason}. It resumes when they resume it."
    out = {"continue": False, "stopReason": why}
    if event == "PreToolUse":
        out["hookSpecificOutput"] = {"hookEventName": "PreToolUse", "permissionDecision": "deny",
                                     "permissionDecisionReason": why}
    return out


def _matches(rel, patterns):
    import fnmatch

    for pat in patterns:
        if fnmatch.fnmatch(rel, pat) or (pat.endswith("/**") and rel.startswith(pat[:-2])):
            return pat
    return None


def _relative(target, roots):
    norm = os.path.normcase(os.path.abspath(target))
    for root in roots:
        base = os.path.normcase(os.path.abspath(root))
        if norm == base or norm.startswith(base.rstrip("/" + os.sep) + os.sep):
            return os.path.relpath(norm, base).replace("\\", "/")
    return None


def _policy(project_dir):
    """The path guard's small cache (kernel/path_guard_enforce.py), or None when there is none to read."""
    try:
        with open(os.path.join(project_dir, "path_guard.json"), encoding="utf-8") as fh:
            pol = json.load(fh)
    except (OSError, ValueError):
        return None
    return pol if isinstance(pol, dict) else None


def _edited(payload, pol):
    """The edited file relative to the session's folder or one of the project's, or None."""
    inp = payload.get("tool_input") or {}
    target = inp.get("file_path") or inp.get("notebook_path") or ""
    if not target:
        return None
    cwd = payload.get("cwd")
    if cwd and not os.path.isabs(target):
        target = os.path.join(cwd, target)
    roots = [r for r in [cwd] + list(pol.get("roots") or []) if r]
    return _relative(target, roots)


def _guard(project_dir, payload):
    """The path guard's answer to an edit (FR-PTH1): (decision, glob, path), or None to let it run."""
    pol = _policy(project_dir) if payload.get("tool_name") in EDITS else None
    rel = _edited(payload, pol) if pol else None
    if rel is None:
        return None
    hit = _matches(rel, pol.get("forbidden") or [])
    if hit:
        return "deny", hit, rel
    allowed = pol.get("allowed") or []
    return ("ask", "outside " + ", ".join(allowed[:3]), rel) if allowed and not _matches(rel, allowed) else None


def _guarded(decision, glob, rel):
    why = (f"{rel} is forbidden by the project's path guard ({glob}): ask a person for an escalation in the agent "
           "channel" if decision == "deny" else
           f"{rel} is outside the paths the project's path guard allows ({glob}): a person confirms it")
    return {"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": decision,
                                   "permissionDecisionReason": why}}


def _beat(project_dir, harness, session, event, payload, paused=False):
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
           "beats": int(old.get("beats") or 0) + 1, "waiting": event == "Notification", "ended": event == "SessionEnd",
           "paused": bool(paused)}
    if event == "Notification" and payload.get("message"):
        doc["note"] = str(payload["message"])[:140]
    os.makedirs(folder, exist_ok=True)
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(doc, fh)
    os.replace(tmp, path)


def _hands_over(project_dir, harness, session, event):
    """A start or an end (the Board's), or a nudge that waits for this session: the full hook takes it."""
    return event in BOARD_EVENTS or (event in DELIVER and _waits(project_dir, harness, session))


def _early(a, project_dir, harness, session, event, payload):
    """A paused session stopped (or left alone at its stop), an edit the path guard answers: True when it is done."""
    hold = _held(project_dir, session) if event in HOLD_AT or event == "Stop" else None
    if hold is not None:
        _beat(project_dir, harness, session, event, payload, paused=True)
        if event in HOLD_AT:
            sys.stdout.write(json.dumps(_stopped(event, hold)))
        return True
    got = _guard(project_dir, payload) if event == "PreToolUse" else None
    if got is None:
        return False
    sys.stdout.write(json.dumps(_guarded(*got)))
    sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    from kernel import path_guard_enforce  # the ledger's path_guard_blocked, by the slow path

    path_guard_enforce.record(a["home"], a["pid"], session, got[0], got[1])
    return True


def _payload(stdin):
    """The event as JSON on stdin, a dict; Cursor's first workspace root as its ``cwd``."""
    raw = (stdin or sys.stdin).read(1_000_000)
    payload = json.loads(raw) if raw.strip() else {}
    payload = payload if isinstance(payload, dict) else {}
    if not payload.get("cwd") and payload.get("workspace_roots"):
        payload["cwd"] = str(payload["workspace_roots"][0])
    return payload


def main(argv=None, stdin=None):
    a = _args(sys.argv[1:] if argv is None else argv)
    try:
        payload = _payload(stdin)
        project_dir = os.path.join(a.get("home") or "", "projects", a.get("pid") or "")
        if not a.get("pid") or not os.path.isdir(project_dir):
            return 0
        session = payload.get("session_id") or payload.get("conversation_id") or ""   # Cursor: conversation_id
        event, harness = a.get("event") or "", a["harness"]
        if _early(a, project_dir, harness, session, event, payload):
            return 0
        if not _hands_over(project_dir, harness, session, event):
            _beat(project_dir, harness, session, event, payload)
            return 0
        sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        from kernel import agent_hook

        out = agent_hook.handle(a["home"], a["pid"], harness, event, payload)
        if out:
            sys.stdout.write(json.dumps(out))
    except Exception as exc:  # noqa: BLE001 - a hook never stands in the agent's way
        sys.stderr.write(f"rihmasto agent hook: {type(exc).__name__}: {exc}"[:300] + "\n")
    return 0


if __name__ == "__main__":
    sys.exit(main())
