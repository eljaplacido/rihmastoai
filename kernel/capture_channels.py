"""The team's own work channels, captured from the committed tree (FR-CAP1, M-085), read-only.

kernel/signal_detect.py finds where a product's *users* talk (a Telegram group, a Discord server) as signal sources
(FR-SIG1). Where the *team* works is a different thing, and was never captured. ``channels(project)`` reads the
project's committed tree (``signal_detect.tree``, git objects, nothing checked out or run) and finds:

- links to a team channel (Slack, Microsoft Teams, Discord, Matrix, Mattermost, Google Chat, Zulip, Gitter,
  Telegram) in the README, CONTRIBUTING and the docs;
- ``.github/ISSUE_TEMPLATE/config.yml`` ``contact_links`` (their names and links);
- CI notify steps: a workflow that uses a Slack, Teams or Discord action, or names a webhook secret; the secret's
  **name** only, never its value, and never a webhook's address;

and adds the channels Rihmasto already holds for the project (its agent channel, the Telegram bot's configuration
by its variable names, people-in-the-loop links). A channel Rihmasto cannot read says so: "linked, not read: no
connector". Nothing is faked; a project with no repository is not measured, said with why.
"""

from __future__ import annotations

import re
from typing import Any

KINDS = (
    ("slack", "Slack", re.compile(r"https?://(?:join\.slack\.com|[a-z0-9-]+\.slack\.com)/[^\s)\"'<>\]]{0,160}", re.I)),
    ("teams", "Microsoft Teams", re.compile(r"https?://teams\.microsoft\.com/l/[^\s)\"'<>\]]{1,160}", re.I)),
    ("discord", "Discord", re.compile(r"https?://(?:www\.)?discord(?:\.gg|app\.com/invite|\.com/invite)/"
                                      r"[A-Za-z0-9-]{2,40}", re.I)),
    ("matrix", "Matrix", re.compile(r"https?://matrix\.to/#/[^\s)\"'<>\]]{2,160}", re.I)),
    ("mattermost", "Mattermost", re.compile(r"https?://[a-z0-9.-]*mattermost[a-z0-9.-]*/[^\s)\"'<>\]]{0,160}", re.I)),
    ("google_chat", "Google Chat", re.compile(r"https?://chat\.google\.com/[^\s)\"'<>\]]{1,160}", re.I)),
    ("zulip", "Zulip", re.compile(r"https?://[a-z0-9-]+\.zulipchat\.com[^\s)\"'<>\]]{0,160}", re.I)),
    ("gitter", "Gitter", re.compile(r"https?://(?:app\.)?gitter\.im/[^\s)\"'<>\]]{1,160}", re.I)),
    ("telegram", "Telegram", re.compile(r"https?://t\.me/[A-Za-z0-9_+/-]{3,60}", re.I)),
)
LABEL = {k: label for k, label, _ in KINDS}
NOTIFY_ACTIONS = (("slack", re.compile(r"uses:\s*[\w.-]*/[\w.-]*slack[\w.-]*", re.I)),
                  ("teams", re.compile(r"uses:\s*[\w.-]*/[\w.-]*teams[\w.-]*", re.I)),
                  ("discord", re.compile(r"uses:\s*[\w.-]*/[\w.-]*discord[\w.-]*", re.I)))
SECRET_NAME = re.compile(r"secrets\.([A-Z0-9_]*(?:SLACK|TEAMS|DISCORD|MATTERMOST|MATRIX|ZULIP|GCHAT|GOOGLE_CHAT|"
                         r"WEBHOOK)[A-Z0-9_]*)")
NEVER = re.compile(r"hooks\.slack\.com|webhook|/hooks/|outlook\.office\.com", re.I)   # a webhook's address: never kept
DOCS = re.compile(r"(?i)^(readme[^/]*|contributing[^/]*|support[^/]*|community[^/]*|docs/[^/]+(/[^/]+)?\.md|"
                  r"\.github/(contributing|support)[^/]*)$")
ISSUE_CONFIG = ".github/ISSUE_TEMPLATE/config.yml"
WORKFLOWS = re.compile(r"^\.github/workflows/[^/]+\.ya?ml$")
NOT_READ = "linked, not read: no connector"
MAX_FILES, MAX_FOUND = 40, 60


def _row(kind: str, path: str, line: int, *, how: str = NOT_READ, link: str | None = None,
         name: str | None = None, origin: str = "the repository") -> dict[str, Any]:
    return {"kind": kind, "label": LABEL.get(kind, kind.replace("_", " ")), "path": path, "line": line,
            "link": link, "name": name, "how": how, "origin": origin}


def _links(rel: str, text: str) -> list[dict[str, Any]]:
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, _, rx in KINDS:
            for m in rx.finditer(line):
                url = m.group(0).rstrip(".,;:")
                if not NEVER.search(url):
                    out.append(_row(kind, rel, n, link=url[:200]))
    return out


def _contact_links(text: str) -> list[dict[str, Any]]:
    """``contact_links`` of the issue chooser: each name and URL (only a team channel's kind is named)."""
    out: list[dict[str, Any]] = []
    name: str | None = None
    for n, line in enumerate(text.splitlines(), 1):
        got = re.match(r"^\s*-?\s*name:\s*['\"]?(.+?)['\"]?\s*$", line)
        if got:
            name = got.group(1)[:80]
            continue
        url = re.match(r"^\s*url:\s*['\"]?(\S+?)['\"]?\s*$", line)
        if url and not NEVER.search(url.group(1)):
            kind = next((k for k, _, rx in KINDS if rx.match(url.group(1))), "contact")
            out.append(_row(kind, ISSUE_CONFIG, n, link=url.group(1)[:200], name=name))
            name = None
    return out


def _notify(rel: str, text: str) -> list[dict[str, Any]]:
    """A workflow that tells a channel: the action it uses and the webhook secret it names (names only)."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        for kind, rx in NOTIFY_ACTIONS:
            if rx.search(line):
                out.append(_row(kind, rel, n, how="CI posts to it; " + NOT_READ, name=line.split("uses:", 1)[1]
                                .strip()[:80]))
        for secret in SECRET_NAME.findall(line):
            kind = next((k for k, _, _ in KINDS if k.upper() in secret), "webhook")
            out.append(_row(kind, rel, n, how="CI posts to it through a secret; " + NOT_READ,
                            name=f"secret {secret} (its name only)"))
    return out


def _held(project: Any) -> list[dict[str, Any]]:
    """The channels Rihmasto itself holds for the project: read by Rihmasto."""
    from kernel import agent_channel, hitl_links, telegram_bot

    out = []
    msgs = agent_channel.read(project).get("messages") or []
    if msgs:
        out.append(_row("agent_channel", "agent_channel.json", 1, how="read by Rihmasto",
                        name=f"the agent channel ({len(msgs)} messages)", origin="Rihmasto"))
    tg = telegram_bot.config(project.factory)
    if tg.get("configured"):
        out.append(_row("telegram", "Settings", 1, how="read by Rihmasto: its bot", origin="Rihmasto",
                        name=f"the Telegram bot (token in {tg.get('token_env')})"))
    links = hitl_links.links(project.factory, project.pid)
    if links:
        out.append(_row("hitl", "people in the loop", 1, how="read by Rihmasto", origin="Rihmasto",
                        name=f"{len(links)} people-in-the-loop link{'s' if len(links) != 1 else ''}"))
    return out


def _dedup(found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    seen: set[tuple[Any, ...]] = set()
    unique: list[dict[str, Any]] = []
    for r in found:
        key = (r["kind"], r["link"] or r["name"], r["path"])
        if key not in seen:
            seen.add(key)
            unique.append(r)
    return unique


def channels(project: Any) -> dict[str, Any]:
    """The team's channels found in the committed tree and held by Rihmasto; not measured without a repository."""
    from kernel import signal_detect

    held = _held(project)
    try:
        tree = signal_detect.tree(project)
    except (OSError, ValueError) as exc:
        return {"measured": False, "why": f"its repository could not be read ({type(exc).__name__})",
                "found": held}
    if tree is None:
        return {"measured": False, "why": "no repository of its own to read: nothing to look for links in",
                "found": held}
    docs = [r for r in tree.files if DOCS.match(r)][:MAX_FILES]
    flows = [r for r in tree.files if WORKFLOWS.match(r)][:MAX_FILES]
    texts = tree.texts(docs + flows + ([ISSUE_CONFIG] if ISSUE_CONFIG in tree.blobs else []))
    found: list[dict[str, Any]] = []
    for rel in docs:
        found += _links(rel, texts.get(rel) or "")
    if ISSUE_CONFIG in texts:
        found += _contact_links(texts[ISSUE_CONFIG])
    for rel in flows:
        found += _notify(rel, texts.get(rel) or "")
    return {"measured": True, "why": None, "read": len(docs) + len(flows),
            "found": (_dedup(found) + held)[:MAX_FOUND], "revision": tree.sha}


__all__ = ["NOT_READ", "channels"]
