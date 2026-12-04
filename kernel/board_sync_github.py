"""The GitHub adapter through gh's own sign-in (FR-XBD1-AC-2, AC-4): issues and GitHub projects, read and written.

Rihmasto never holds a GitHub token here: gh runs on this computer as the person signed in to it. Every call goes
through ``RUNNER["gh"]`` (a test puts a fake gh there).

- **issues** (``github_issues``, address ``owner/repo`` or its URL): read with ``gh issue list --state all``; an
  issue's board word is its first label the status map knows, else ``open`` / ``closed``. Written by ``gh issue
  close`` (Done), ``gh issue reopen`` (out of Done) and ``gh issue edit --add-label/--remove-label`` (the column's
  word); a create is ``gh issue create``.
- **a project** (``github_project``, address ``https://github.com/orgs|users/<owner>/projects/<n>``): read with
  ``gh project item-list``, the board word being its Status field; written with ``gh project item-edit`` on that
  field's option for the column's word (the project's id, the field and its options read with ``gh project view``
  and ``gh project field-list``).

A failure is an ``AdapterError`` saying why and what to do (sign in, the address), never a silent empty board.
"""

from __future__ import annotations

import json
import re
from collections.abc import Callable
from typing import Any

SLUG = re.compile(r"(?:https?://github\.com/)?([A-Za-z0-9][A-Za-z0-9_.-]{0,99}/[A-Za-z0-9][A-Za-z0-9_.-]{0,99}?)"
                  r"(?:\.git)?/?\Z")
PROJECT = re.compile(r"https?://github\.com/(orgs|users)/([A-Za-z0-9][A-Za-z0-9_.-]{0,99})/projects/(\d{1,6})/?\Z")
ISSUE_NUM = re.compile(r"\d{1,9}\Z")
ITEM_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}\Z")
ISSUE_URL = re.compile(r"/issues/(\d{1,9})\b")
LIMIT = "300"


class AdapterError(ValueError):
    """The board could not be read or written: said with why and what to do."""


# gh on this computer, as kernel/signal_adapters.py runs it; a test puts a fake gh here
RUNNER: dict[str, Callable[[list[str]], tuple[int, str]]] = {
    "gh": lambda argv: __import__("kernel.signal_adapters", fromlist=["_gh"])._gh(argv)}


def _run(argv: list[str], what: str) -> str:
    code, out = RUNNER["gh"](["gh", *argv])
    if code != 0:
        raise AdapterError(f"gh could not {what}: {str(out).strip()[:300]} (sign in with gh auth login on this "
                           "computer, or check the board's address)")
    return out


def _json(out: str, what: str) -> Any:
    try:
        return json.loads(out or "null")
    except ValueError:
        raise AdapterError(f"gh answered something that is not {what}") from None


def slug(address: str) -> str:
    m = SLUG.match(str(address or "").strip())
    if not m or ".." in m.group(1):
        raise AdapterError("a GitHub repository is owner/repo or its https://github.com/owner/repo address")
    return m.group(1)


def project_of(address: str) -> tuple[str, str]:
    m = PROJECT.match(str(address or "").strip())
    if not m or ".." in m.group(2):
        raise AdapterError("a GitHub project's address is https://github.com/orgs/<owner>/projects/<n> (or users/)")
    return m.group(2), m.group(3)


def issue_number(raw: Any) -> str:
    """A GitHub issue number: digits only, never a path segment or CLI flag."""
    num = str(raw or "").strip()
    if not ISSUE_NUM.fullmatch(num):
        raise AdapterError(f"not a GitHub issue number: {num!r}")
    return num


def item_id(raw: Any) -> str:
    """A GitHub project item id: alphanumeric/underscore/hyphen, never starting with '-'."""
    val = str(raw or "").strip()
    if not ITEM_ID.fullmatch(val):
        raise AdapterError(f"not a GitHub project item id: {val!r}")
    return val


def _issue_word(o: dict[str, Any], status_map: dict[str, str]) -> str:
    labels = [str((x or {}).get("name") or "").lower() for x in o.get("labels") or []]
    if str(o.get("state")).upper() == "CLOSED":
        return next((lb for lb in labels if status_map.get(lb) == "done"), "closed")
    return next((lb for lb in labels if lb in status_map), "open")


def _project_row(o: dict[str, Any]) -> dict[str, Any]:
    content = o.get("content") or {}
    return {"id": str(o.get("id")), "title": str(o.get("title") or content.get("title") or ""),
            "status": str(o.get("status") or "").lower(), "url": str(content.get("url") or ""),
            "code": f"#{content['number']}" if content.get("number") else "",
            "owner": ", ".join(o.get("assignees") or [])[:80]}


def _issue_row(o: dict[str, Any], status_map: dict[str, str]) -> dict[str, Any]:
    return {"id": str(o.get("number")), "code": f"#{o.get('number')}", "title": str(o.get("title") or ""),
            "status": _issue_word(o, status_map), "url": str(o.get("url") or ""), "at": o.get("updatedAt"),
            "owner": ", ".join(str((a or {}).get("login") or "") for a in o.get("assignees") or [])[:80]}


def read(link: dict[str, Any], status_map: dict[str, str]) -> list[dict[str, Any]]:
    """The board's items, each with its own word: issues or a project's items."""
    if link.get("kind") == "github_project":
        owner, number = project_of(link.get("address", ""))
        doc = _json(_run(["project", "item-list", "--owner", owner, "--format", "json", "--limit", LIMIT, "--", number],
                         "list the project's items"), "a list of project items")
        rows = (doc or {}).get("items") if isinstance(doc, dict) else doc
        return [_project_row(o) for o in rows or []]
    repo = slug(link.get("address", ""))
    rows = _json(_run(["issue", "list", "--repo", repo, "--state", "all", "--limit", LIMIT, "--json",
                       "number,title,state,labels,assignees,url,updatedAt"], f"list {repo}'s issues"), "issues")
    return [_issue_row(o, status_map) for o in rows or []]


def _issue_create(repo: str, change: dict[str, Any]) -> str:
    out = _run(["issue", "create", "--repo", repo, "--title", change["title"][:240], "--body",
                change.get("body") or "Created from Rihmasto's Board."], "create the issue")
    url = out.strip()[:200]
    m = ISSUE_URL.search(url)
    num = m.group(1) if m else ""
    change["created"] = {"id": num, "code": f"#{num}" if num else "", "url": url if url.startswith("https://") else ""}
    return f"created {url}"


def _issue_close(repo: str, number: str, old: str, status_map: dict[str, str]) -> str:
    _run(["issue", "close", "--repo", repo, "--", number], f"close issue #{number}")
    if old and old in status_map and status_map.get(old) != "done":
        _run(["issue", "edit", "--repo", repo, "--remove-label", old, "--", number],
             f"remove label from issue #{number}")
    return f"closed #{number}"


def _issue_write(repo: str, change: dict[str, Any], status_map: dict[str, str]) -> str:
    if change["op"] == "create":
        return _issue_create(repo, change)
    number, col, word = issue_number(change.get("external_id")), change["to_column"], str(change.get("to_word") or "")
    old = str(change.get("from_word") or "").lower()
    if col == "done":
        return _issue_close(repo, number, old, status_map)
    said = []
    if old == "closed":
        _run(["issue", "reopen", "--repo", repo, "--", number], f"reopen issue #{number}")
        said.append("reopened")
    if word and word not in ("open", "closed"):
        argv = ["issue", "edit", "--repo", repo, "--add-label", word]
        if old and old in status_map and old != word:
            argv += ["--remove-label", old]
        _run([*argv, "--", number], f"label issue #{number}")
        said.append(f"labelled {word}")
    return f"#{number} " + (" and ".join(said) or "left as it is (no word for that column)")


def _project_write(link: dict[str, Any], change: dict[str, Any]) -> str:
    owner, number = project_of(link.get("address", ""))
    if change["op"] == "create":
        raise AdapterError("a GitHub project item is made from an issue: create the issue in its repository and add "
                           "it to the project, or link the repository's issues instead")
    iid = item_id(change.get("external_id"))
    view = _json(_run(["project", "view", "--owner", owner, "--format", "json", "--", number], "read the project"),
                 "a project")
    fields = _json(_run(["project", "field-list", "--owner", owner, "--format", "json", "--", number],
                        "read the project's fields"), "a list of fields")
    rows = (fields or {}).get("fields") if isinstance(fields, dict) else fields
    status = next((f for f in rows or [] if str(f.get("name")).lower() == "status"), None)
    if status is None:
        raise AdapterError("the project has no Status field to move items in")
    want = str(change["to_word"]).lower()
    option = next((o for o in status.get("options") or [] if str(o.get("name")).lower() == want), None)
    if option is None:
        raise AdapterError(f"the project's Status has no option {change['to_word']!r}: map the column to one of its "
                           "words in the link's status map")
    _run(["project", "item-edit", "--id", iid, "--project-id", str((view or {}).get("id")),
          "--field-id", str(status.get("id")), "--single-select-option-id", str(option.get("id"))],
         "move the project's item")
    return f"moved to {option.get('name')}"


def write(link: dict[str, Any], change: dict[str, Any], status_map: dict[str, str]) -> str:
    """Apply one change on the board; what was done, in words."""
    if link.get("kind") == "github_project":
        return _project_write(link, change)
    return _issue_write(slug(link.get("address", "")), change, status_map)


__all__ = ["RUNNER", "AdapterError", "issue_number", "item_id", "project_of", "read", "slug", "write"]
