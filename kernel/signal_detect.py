"""Where a project's users already talk (FR-SIG1, FB-0015): the sources of signals Rihma finds by rule.

The owner (2026-11-30, FB-0015): signals were added by hand; Rihma should ask where to collect them, end-user feedback
first, and do it. A **signal** is anything someone outside the build, or the running system, says about a product.
Each project is read for the places its users already talk, by rule and without a model, in six **families**:

- ``people``: people using it: an in-app or website feedback form, a Rihmasto feedback chat, store reviews;
- ``testers``: testers and playtests: a file of reports that says who found each (a tester, a player, a user), and
  playtest notes; the reports testers file on Try it are here too, kept by Rihmasto already;
- ``issues``: issue trackers: the GitHub repository's issues, a tracker kept in the repository (``.beads``);
- ``chat``: chat and community: a Telegram group or a Discord server the project links to;
- ``errors``: errors and monitoring: Rihmasto's incidents on the project that are not set-up gaps (Health tags
  those, kernel/health_causes.py ``SETUP``), and an error tracker the code uses;
- ``rihmasto``: Rihmasto's own feedback loop (kernel/feedback_loop.py), on Rihmasto's own project only.

Each find is a **proposal**: what it is (``label``), where (``where``), how many records it holds when that can be
counted without asking anyone, a few samples, and how it can be had: ``connectable`` (Rihma reads it on one signed
confirmation, kernel/signal_sources.py), ``built_in`` (Rihmasto keeps it already: nothing to set up), ``needs_it``
(an IT person sets a secret or an address first; the steps are said) or ``no_connector`` (no reader exists yet;
said, never faked). Reading the repository is read-only: its committed tree, from git's objects (the project's
mirror, or an attached repository), never a checkout and never a write.
"""

from __future__ import annotations

import json
import re
import threading
import time
from pathlib import Path
from typing import Any

FAMILIES: dict[str, dict[str, Any]] = {
    "people": {"label": "People using it", "plain": "what the people who use it say: a feedback form, a feedback "
               "chat on its website, store reviews", "personas": ("business_owner", "product_owner")},
    "testers": {"label": "Testers and playtests", "plain": "what testers and players report: their reports and "
                "playtest notes", "personas": ("product_owner", "end_user", "developer")},
    "issues": {"label": "Issue trackers", "plain": "the issues people file in its tracker",
               "personas": ("developer", "product_owner")},
    "chat": {"label": "Chat and community", "plain": "a chat group or community where its users talk",
             "personas": ("product_owner", "it")},
    "errors": {"label": "Errors and monitoring", "plain": "what the running system says: incidents that are real, "
               "not set-up gaps, and an error tracker", "personas": ("operations", "developer", "it")},
    "rihmasto": {"label": "Rihmasto feedback", "plain": "what people report about Rihmasto itself",
                 "personas": ("developer", "business_owner")},
}
HOW = ("connectable", "built_in", "needs_it", "no_connector")
# Who found a record, in the words files use: a person outside the build, or the build itself.
PERSON_WORDS = {"user", "users", "tester", "testers", "player", "players", "playtester", "playtest", "customer",
                "customers", "client", "end_user", "enduser", "end-user", "beta", "human", "person", "owner",
                "stakeholder", "support", "reviewer_human"}
PEOPLE_WORDS = {"customer", "customers", "client", "end_user", "enduser", "end-user", "support"}
WHO_KEYS = ("found_by", "reported_by", "reporter", "submitter", "author", "created_by", "opened_by", "by", "from")
_RECORDS = re.compile(r"(^|/)[\w.-]*(issues?|feedback|bugs?|tickets?|playtests?|reports?)[\w.-]*\.jsonl$|"
                      r"(^|/)[\w.-]*(issues|feedback|bugs|tickets)[\w.-]*\.json$", re.I)
_SKIP = re.compile(r"(?i)(^|/)(node_modules|vendor|third_party|\.venv|venv|site-packages|dist|fixtures?|tests?|"
                   r"__tests__|testdata|samples?|examples?|mocks?|archive|attic|deprecated|backups?)/")
_GENERATED = re.compile(r"(?i)(^|/)(output|out|tmp|temp|logs?|runs?)/")   # what a run wrote, not where people talk
_PLAYTEST = re.compile(r"(?i)(^|/)([^/]*playtests?[^/]*/[^/]+|[^/]*playtest[^/]*)\.md$")
_TEXTS = re.compile(r"(?i)^(readme[^/]*|[^/]+\.md|docs/[^/]+(/[^/]+)?\.md|(website|site|public|web|docs)/[^/]+\.html)$")
_MANIFESTS = re.compile(r"(?i)(^|/)(requirements[^/]*\.txt|pyproject\.toml|package\.json)$")
_DATE = re.compile(r"(20\d\d-[01]\d-[0-3]\d)")
CHAT_LINKS = (("telegram", re.compile(r"https?://t\.me/[A-Za-z0-9_+/-]{3,60}"), "a Telegram group"),
              ("discord", re.compile(r"https?://(?:www\.)?discord(?:\.gg|app\.com/invite|\.com/invite)/"
                                     r"[A-Za-z0-9-]{2,40}"),
               "a Discord server"))
STORES = re.compile(r"https?://(play\.google\.com/store/apps|apps\.apple\.com|store\.steampowered\.com/app|"
                    r"[a-z0-9-]+\.itch\.io)[^\s\"')<>]*")
FORM = re.compile(r"<form[^>]*\b(data-netlify|netlify)\b[^>]*>", re.I)
FORM_NAME = re.compile(r"\bname=[\"']([A-Za-z0-9_-]{2,60})[\"']")
ERROR_TOOLS = re.compile(r"(?i)\b(sentry[-_]sdk|@sentry/|sentry_dsn|bugsnag|rollbar|honeybadger)\b")
MAX_CANDIDATES, MAX_READ = 24, 12 * 1024 * 1024
MAX_TEXTS = 80
_lock = threading.Lock()
_trees: dict[tuple[str, str], Tree] = {}
_found: dict[tuple[str, str], list[dict[str, Any]]] = {}
_revisions: dict[str, tuple[float, tuple[Path, str] | None]] = {}
REVISION_S = 30.0


class Tree:
    """A committed revision's files, read from git's objects: their paths, and their text on demand (kept)."""

    def __init__(self, repo: Path, sha: str, blobs: dict[str, str]) -> None:
        self.repo, self.sha, self.blobs = repo, sha, blobs
        self.files = sorted(blobs)
        self._text: dict[str, str] = {}

    def texts(self, rels: list[str]) -> dict[str, str]:
        """The text of these files (those that exist), read in one ``git cat-file --batch``."""
        from kernel.repo_structure import _git

        want = [r for r in dict.fromkeys(rels) if r in self.blobs and r not in self._text]
        if want:
            raw = _git(self.repo, "cat-file", "--batch", data="\n".join(self.blobs[r] for r in want).encode() + b"\n")
            pos, by_sha = 0, {self.blobs[r]: r for r in want}
            while pos < len(raw):
                nl = raw.index(b"\n", pos)
                head = raw[pos:nl].split()
                if len(head) < 3 or head[1] != b"blob":
                    pos = nl + 1
                    continue
                size = int(head[2])
                rel = by_sha.get(head[0].decode())
                if rel:
                    self._text[rel] = raw[nl + 1:nl + 1 + size].decode("utf-8", "replace")
                pos = nl + 1 + size + 1
        return {r: self._text[r] for r in rels if r in self._text}

    def text(self, rel: str) -> str | None:
        return self.texts([rel]).get(rel)


def revision(project: Any) -> tuple[Path, str] | None:
    """The repository and revision Rihmasto reads the project from (kernel/repo_structure.py ``source_of``): an
    adopted project's upstream as last fetched in its mirror, an attached repository's branch; None without one.
    Kept for REVISION_S seconds: a page asks for it many times."""
    key = str(project.path("."))
    with _lock:
        got = _revisions.get(key)
        if got and time.monotonic() - got[0] < REVISION_S:
            return got[1]
    out = _revision(project)
    with _lock:
        _revisions[key] = (time.monotonic(), out)
    return out


def _revision(project: Any) -> tuple[Path, str] | None:
    from kernel.repo_structure import _git

    kind = project.meta.get("source_kind")
    if kind == "attached":
        info = project.meta.get("attached") or {}
        repo, rev = Path(info.get("repo") or ""), info.get("branch") or "HEAD"
    elif kind == "adopted" and project.path("repo.git").exists():
        adopted = project.read("adopted.json", {}) or {}
        repo = project.path("repo.git")
        upstream = f"refs/remotes/upstream/{adopted.get('default_branch') or adopted.get('branch') or 'main'}"
        found = _git(repo, "rev-parse", "--verify", "-q", upstream + "^{commit}").strip()
        rev = upstream if found else (adopted.get("baseline") or "main")
    else:
        return None
    try:
        sha = _git(repo, "rev-parse", "--verify", "-q", f"{rev}^{{commit}}").decode().strip()
    except OSError:
        return None
    return (repo, sha) if sha else None


def tree(project: Any) -> Tree | None:
    """The project's committed tree at its revision, kept while the revision stays the same; None without code."""
    from kernel.repo_structure import _git

    found = revision(project)
    if found is None:
        return None
    repo, sha = found
    key = (str(repo), sha)
    with _lock:
        if key in _trees:
            return _trees[key]
    blobs = {}
    for entry in _git(repo, "ls-tree", "-r", "-z", sha).split(b"\0"):
        head, _, path = entry.partition(b"\t")
        parts = head.split()
        if len(parts) == 3 and parts[1] == b"blob":
            blobs[path.decode("utf-8", "replace")] = parts[2].decode()
    t = Tree(repo, sha, blobs)
    with _lock:
        if len(_trees) > 48:
            _trees.clear()
            _found.clear()
        _trees[key] = t
    return t


def forget(project: Any) -> None:
    """Forget what is kept about one project (Look again, FR-SIG1-AC-12): its revision, and the finds of its
    repository's revisions, so a place committed since is found on the next read."""
    key = str(project.path("."))
    with _lock:
        got = _revisions.pop(key, None)
        repo = str(got[1][0]) if got and got[1] else None
        for k in [k for k in _found if k[0] == repo]:
            _found.pop(k, None)


def clear() -> None:
    """Forget the trees and finds kept (a test, or after a sync)."""
    with _lock:
        _trees.clear()
        _found.clear()
        _revisions.clear()


# -- reading records ------------------------------------------------------------------------------------------------

def jsonl(text: str) -> list[tuple[int, dict[str, Any]]]:
    """Each JSON object of a JSON Lines text with its line number; a line that is not one is skipped."""
    out = []
    for n, line in enumerate(text.splitlines(), 1):
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(obj, dict):
            out.append((n, obj))
    return out


def records_of(text: str, rel: str) -> list[tuple[int, dict[str, Any]]]:
    """The records a file holds, each with its line (0 when a JSON document does not say)."""
    if rel.lower().endswith(".jsonl"):
        return jsonl(text)
    try:
        doc = json.loads(text)
    except json.JSONDecodeError:
        return []
    if isinstance(doc, dict):
        lists = [v for v in doc.values() if isinstance(v, list) and v and all(isinstance(x, dict) for x in v)]
        doc = lists[0] if len(lists) == 1 else []
    return [(0, d) for d in doc if isinstance(d, dict)] if isinstance(doc, list) else []


def who_key(objs: list[dict[str, Any]]) -> str | None:
    """The field that says who found each record, when most records have it."""
    for k in WHO_KEYS:
        if sum(1 for o in objs if isinstance(o.get(k), str) and o.get(k)) >= max(1, len(objs) // 2):
            return k
    return None


def voice(value: Any) -> str:
    """``person`` when the words say a person outside the build found it, else ``machine``."""
    low = str(value or "").strip().lower()
    return "person" if low in PERSON_WORDS or low.split(":")[0] in PERSON_WORDS else "machine"


def _rev(o: dict[str, Any]) -> int:
    """A record's revision number; 0 when it has none or a file writes something that is not a number there."""
    try:
        return int(o.get("rev") or 0)
    except (TypeError, ValueError):
        return 0


def latest(rows: list[tuple[int, dict[str, Any]]]) -> list[tuple[int, dict[str, Any]]]:
    """One row per record id, its latest revision (a file that keeps every revision of a record counts it once)."""
    by_id: dict[str, tuple[int, dict[str, Any]]] = {}
    plain = []
    for n, o in rows:
        rid = o.get("id") or o.get("number") or o.get("key")
        if rid is None:
            plain.append((n, o))
            continue
        k = str(rid)
        if k not in by_id or _rev(o) >= _rev(by_id[k][1]):
            by_id[k] = (n, o)
    return [*by_id.values(), *plain]


def _sample(objs: list[dict[str, Any]]) -> list[str]:
    from kernel.incidents import mask_text

    keys = ("summary", "title", "text", "message", "body", "description")
    out = []
    for o in objs[-3:]:
        said = next((str(o[k]) for k in keys if o.get(k)), "")
        if said:
            out.append(mask_text(said, 140))
    return out


def _is_tracker(rel: str, key: str | None, objs: list[dict[str, Any]]) -> bool:
    """The repository's own issue tracker: a ``.beads`` folder, or records with an issue type and no finder."""
    return rel.startswith(".beads/") or (key is None and any("issue_type" in o for o in objs[:20]))


def _family(people: list[dict[str, Any]], key: str | None, tracker: bool) -> str:
    if tracker:
        return "issues"
    words = {str(o.get(key) or "").lower() for o in people} if key else set()
    return "people" if words and words <= PEOPLE_WORDS else "testers"


def _open(objs: list[dict[str, Any]]) -> int:
    """How many are still open, counted as the reader counts them once collected (kernel/signal_adapters.py
    ``status_of``) by the one rule (kernel/finding_state.py): a tracker's ``ready`` or ``blocked`` is open, a word
    the Board puts in Done is not, and a record with no status is not counted as open."""
    from kernel import finding_state
    from kernel.signal_adapters import STATUS_KEYS, status_of

    return sum(1 for o in objs
               if finding_state.is_open({"status": status_of(next((o[k] for k in STATUS_KEYS if o.get(k)), None))}))


def _records_file(rel: str, text: str) -> dict[str, Any] | None:
    """A file of reports as a proposal: testers or people when it says a person found some, an issue tracker when it
    is the repository's own tracker; None when only the build itself found them (Health and Findings own those)."""
    objs = [o for _, o in latest(records_of(text, rel))]
    key = who_key(objs) if objs else None
    tracker = bool(objs) and _is_tracker(rel, key, objs)
    people = [o for o in objs if key and voice(o.get(key)) == "person"]
    if not (tracker or people):
        return None
    kept = people or objs
    count = len(kept)
    said = (f"{count} {'reports' if count != 1 else 'report'} people found ({_open(kept)} open), of {len(objs)} "
            "records" if people else f"{count} issues ({_open(kept)} open)")
    return proposal(f"file:{rel}", _family(people, key, tracker), "records_file", f"the reports in {rel}", rel,
                    count=count, said=said, samples=_sample(kept), who_key=key)


def proposal(key: str, family: str, adapter: str, label: str, where: str, *, how: str = "connectable",
             count: int | None = None, said: str = "", samples: list[str] | None = None, why: str = "",
             steps: list[str] | None = None, **more: Any) -> dict[str, Any]:
    """One find, in the shape every page and Ask Rihma read."""
    return {"key": key, "family": family, "adapter": adapter, "label": label, "where": where, "how": how,
            "count": count, "said": said, "samples": samples or [], "why": why, "steps": steps or [], **more}


def _candidates(t: Tree) -> list[str]:
    files = [r for r in t.files if not _SKIP.search(r) and not _GENERATED.search(r)]
    recs = sorted((r for r in files if _RECORDS.search(r)), key=lambda r: (r.count("/"), r))[:MAX_CANDIDATES]
    return recs + [r for r in t.files if r.startswith(".beads/") and r.endswith("issues.jsonl")][:1]


def _file_finds(t: Tree) -> list[dict[str, Any]]:
    out, budget = [], MAX_READ
    for rel in dict.fromkeys(_candidates(t)):
        if budget <= 0:
            break
        text = t.text(rel) or ""
        budget -= len(text)
        found = _records_file(rel, text)
        if found:
            out.append(found)
    return out


def _playtests(t: Tree) -> list[dict[str, Any]]:
    from kernel.signal_adapters import note_rows

    notes = [r for r in t.files if _PLAYTEST.search(r) and not _SKIP.search(r)]
    if not notes:
        return []
    texts = t.texts(notes[:60])
    rows = [row for rel, text in texts.items() for row in note_rows(text, rel)]
    if not rows:
        return []
    folders = sorted({r.rsplit("/", 1)[0] if "/" in r else "" for r in texts})
    where = folders[0] + (f" and {len(folders) - 1} more folders" if len(folders) > 1 else "")
    return [proposal(f"playtest:{folders[0]}", "testers", "playtest_notes",
                     f"the playtest notes in {where or 'the root'}",
                     where, count=len(rows), said=f"{len(rows)} notes from {len(texts)} playtest "
                     f"{'files' if len(texts) != 1 else 'file'}", samples=[r["text"][:140] for r in rows[:3]],
                     folders=folders)]


def _links(rel: str, text: str, seen: set[str]) -> list[dict[str, Any]]:
    """A chat group and store pages a document links to (each kind once)."""
    out = []
    for kind, pat, what in CHAT_LINKS:
        if kind not in seen and pat.search(text):
            seen.add(kind)
            out.append(_chat(kind, what, rel))
    for m in STORES.finditer(text):
        host = m.group(1).split("/")[0]
        if f"store:{host}" not in seen:
            seen.add(f"store:{host}")
            out.append(proposal(f"store:{host}", "people", "store", f"its page on {host}", rel, how="no_connector",
                                why=f"{rel} links to its store page; Rihmasto has no reader for store reviews yet"))
    return out


def _error_tool(rel: str, found: re.Match[str]) -> dict[str, Any]:
    tool = found.group(1).lower().strip("@/_-")
    return proposal("errors_tool", "errors", "error_tracker", f"the error tracker its code uses ({tool})", rel,
                    how="no_connector", why=f"{rel} uses {tool}; Rihmasto has no reader for it yet. IT can send its "
                    "alerts to a Standard Webhooks doorbell (rihmasto hooks add).",
                    steps=["rihmasto hooks add --scheme standard --secret-env ERRORS_WEBHOOK_SECRET"])


def _text_finds(t: Tree) -> list[dict[str, Any]]:
    """Links and forms the project's documents and website name: a chat group, a store page, a feedback form, an
    error tracker in its dependencies."""
    names = sorted((r for r in t.files if (_TEXTS.search(r) or _MANIFESTS.search(r)) and not _SKIP.search(r)),
                   key=lambda r: (not r.lower().endswith(".html"), r.count("/"), r))[:MAX_TEXTS]
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for rel, text in t.texts(names).items():
        out += _links(rel, text, seen)
        if rel.lower().endswith(".html") and "form" not in seen and FORM.search(text):
            seen.add("form")
            out.append(_form(rel, text))
        if _MANIFESTS.search(rel) and "errors_tool" not in seen and (found := ERROR_TOOLS.search(text)):
            seen.add("errors_tool")
            out.append(_error_tool(rel, found))
    return out


def _chat(kind: str, what: str, rel: str) -> dict[str, Any]:
    if kind == "telegram":
        return proposal("telegram", "chat", "telegram", what, rel, how="needs_it",
                        why=f"{rel} links to {what}. Rihmasto reads it as this project's feedback chat once IT names "
                            "the bot's token (platform-wide) and the group's chat id (this project); it never sets a "
                            "secret itself.",
                        steps=["Settings, Telegram: IT names the bot token's variable and sets it in the cockpit's "
                               "environment (platform-wide)",
                               "This find, Read this Telegram group: IT names the group's chat id (this project)"])
    return proposal("discord", "chat", "discord", what, rel, how="no_connector",
                    why=f"{rel} links to {what}; Rihmasto has no reader for Discord yet.")


def _form(rel: str, text: str) -> dict[str, Any]:
    m = FORM.search(text)
    name = FORM_NAME.search(m.group(0)) if m else None
    form = name.group(1) if name else "its form"
    return proposal("form", "people", "website_form", f"the feedback form on its website ({form})", rel,
                    how="needs_it", form=form,
                    why=f"{rel} declares the form {form}; its host mails each report. Rihmasto can take them once IT "
                        "adds an outgoing webhook to a Rihmasto doorbell, and you decide that a doorbell may keep a "
                        "report's text (today a doorbell keeps ids only).",
                    steps=["This find, Add the doorbell: IT names its id and the secret's variable, e.g. "
                           "FORM_WEBHOOK_SECRET (this project)",
                           "Point the form host's outgoing webhook at the doorbell's address (IT)"])


def tree_finds(project: Any) -> tuple[Tree | None, list[dict[str, Any]]]:
    """What the project's committed tree shows (kept per revision): report files, playtest notes, links, forms."""
    t = tree(project)
    if t is None:
        return None, []
    key = (str(t.repo), t.sha)
    with _lock:
        if key in _found:
            return t, _found[key]
    found = [*_file_finds(t), *_playtests(t), *_text_finds(t)]
    with _lock:
        _found[key] = found
    return t, found


__all__ = ["FAMILIES", "HOW", "Tree", "forget", "jsonl", "latest", "proposal", "records_of", "revision", "tree",
           "tree_finds", "voice", "who_key"]
