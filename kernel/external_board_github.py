"""GitHub over its API with a token (``github_api``, FR-XBD1-AC-2, AC-4): issues over REST, a project over GraphQL.

For a machine where gh is not signed in (a server, another person's computer), the link names the environment
variable holding a token (kernel/board_link.py); its value is read at call time and never kept. Requests go through
kernel/board_sync_rest.py ``request`` (``HTTP["call"]``, a fake in tests).

- address ``owner/repo`` (or its URL): issues, the board word being the first label the status map knows, else
  ``open`` / ``closed``. Read is a pull; a write, only from a signed push, sets the state (Done closes it, leaving
  Done reopens it), swaps the column's label and leaves a comment saying the change came from Rihmasto's Board.
- address ``https://github.com/orgs|users/<owner>/projects/<n>``: the project's items with their Status field, read
  over GraphQL; a write sets the Status to the option of the column's word (``updateProjectV2ItemFieldValue``).
"""

from __future__ import annotations

from typing import Any

from kernel.board_sync_github import PROJECT, AdapterError, issue_number, item_id, project_of, slug
from kernel.board_sync_rest import request

API = "https://api.github.com"
GRAPHQL = API + "/graphql"
NOTE = "Moved from Rihmasto's Board (a signed push)."


def _project_query(kind: str) -> str:
    owner = "organization" if kind == "orgs" else "user"
    return ("query($login: String!, $n: Int!) { " + owner + "(login: $login) { projectV2(number: $n) { id "
            "field(name: \"Status\") { ... on ProjectV2SingleSelectField { id options { id name } } } "
            "items(first: 100) { nodes { id fieldValueByName(name: \"Status\") { ... on "
            "ProjectV2ItemFieldSingleSelectValue { name } } content { ... on Issue { number title url updatedAt } "
            "... on DraftIssue { title } ... on PullRequest { number title url } } } } } } }")


def _project(link: dict[str, Any], token: str | None) -> dict[str, Any]:
    m = PROJECT.match(str(link.get("address") or ""))
    owner, number = project_of(link.get("address", ""))
    doc = request("POST", GRAPHQL, token, {"query": _project_query(m.group(1) if m else "orgs"),
                                           "variables": {"login": owner, "n": int(number)}},
                  what="read the GitHub project")
    if doc.get("errors"):
        raise AdapterError(f"could not read the GitHub project: {str(doc['errors'][0].get('message'))[:200]}")
    data = doc.get("data") or {}
    proj = (data.get("organization") or data.get("user") or {}).get("projectV2")
    if not proj:
        raise AdapterError("the project is not visible to the token: check its address and the token's scopes")
    return proj


def _project_item(n: dict[str, Any]) -> dict[str, Any]:
    c = n.get("content") or {}
    return {"id": str(n.get("id")), "title": str(c.get("title") or ""), "url": str(c.get("url") or ""),
            "code": f"#{c['number']}" if c.get("number") else "", "at": c.get("updatedAt"),
            "status": str((n.get("fieldValueByName") or {}).get("name") or "").lower()}


def _issue_word(o: dict[str, Any], status_map: dict[str, str]) -> str:
    labels = [str((x or {}).get("name") or "").lower() for x in o.get("labels") or []]
    if str(o.get("state") or "").lower() == "closed":
        return next((lb for lb in labels if status_map.get(lb) == "done"), "closed")
    return next((lb for lb in labels if lb in status_map), "open")


def _issue_item(o: dict[str, Any], status_map: dict[str, str]) -> dict[str, Any]:
    return {"id": str(o.get("number")), "code": f"#{o.get('number')}", "title": str(o.get("title") or ""),
            "status": _issue_word(o, status_map), "url": str(o.get("html_url") or ""), "at": o.get("updated_at"),
            "owner": ", ".join(str((a or {}).get("login") or "") for a in o.get("assignees") or [])[:80]}


def read(link: dict[str, Any], token: str | None, status_map: dict[str, str]) -> list[dict[str, Any]]:
    """The board's items with their own words (a pull request on the issue list is not one)."""
    if PROJECT.match(str(link.get("address") or "")):
        return [_project_item(n) for n in (_project(link, token).get("items") or {}).get("nodes") or []]
    repo = slug(link.get("address", ""))
    rows = request("GET", f"{API}/repos/{repo}/issues?state=all&per_page=100", token, what=f"read {repo}'s issues")
    return [_issue_item(o, status_map) for o in (rows if isinstance(rows, list) else []) if not o.get("pull_request")]


def _issue_write(link: dict[str, Any], change: dict[str, Any], token: str | None,
                 status_map: dict[str, str]) -> str:
    repo = slug(link.get("address", ""))
    if change["op"] == "create":
        made = request("POST", f"{API}/repos/{repo}/issues", token, {"title": change["title"][:240], "body": NOTE},
                       what="create the issue")
        num = str(made.get("number") or "")
        change["created"] = {"id": num, "code": f"#{num}" if num else "", "url": str(made.get("html_url") or "")}
        return f"created #{num}"
    number = issue_number(change.get("external_id"))
    issue = request("GET", f"{API}/repos/{repo}/issues/{number}", token, what=f"read issue #{number}")
    labels = [str((x or {}).get("name")) for x in issue.get("labels") or []
              if str((x or {}).get("name")).lower() not in status_map]
    word = str(change["to_word"])
    if change["to_column"] != "done" and word not in ("open", "closed"):
        labels.append(word)
    body = {"state": "closed" if change["to_column"] == "done" else "open", "labels": labels}
    request("PATCH", f"{API}/repos/{repo}/issues/{number}", token, body, what=f"change issue #{number}")
    request("POST", f"{API}/repos/{repo}/issues/{number}/comments", token, {"body": NOTE},
            what=f"comment on issue #{number}")
    return f"#{number} {body['state']}" + (f", labelled {word}" if word in labels else "")


def write(link: dict[str, Any], change: dict[str, Any], token: str | None, status_map: dict[str, str]) -> str:
    """Apply one change on the board; what was done, in words."""
    if not PROJECT.match(str(link.get("address") or "")):
        return _issue_write(link, change, token, status_map)
    if change["op"] == "create":
        raise AdapterError("a GitHub project item is made from an issue: link the repository's issues to create one")
    iid = item_id(change.get("external_id"))
    proj = _project(link, token)
    field = proj.get("field") or {}
    want = str(change["to_word"]).lower()
    option = next((o for o in field.get("options") or [] if str(o.get("name")).lower() == want), None)
    if option is None:
        raise AdapterError(f"the project's Status has no option {change['to_word']!r}: map the column to one of its "
                           "words in the link's status map")
    mutation = ("mutation($p: ID!, $i: ID!, $f: ID!, $o: String!) { updateProjectV2ItemFieldValue(input: "
                "{projectId: $p, itemId: $i, fieldId: $f, value: {singleSelectOptionId: $o}}) { projectV2Item { id } "
                "} }")
    doc = request("POST", GRAPHQL, token, {"query": mutation, "variables": {
        "p": proj.get("id"), "i": iid, "f": field.get("id"), "o": option.get("id")}},
        what="move the project's item")
    if doc.get("errors"):
        raise AdapterError(f"could not move the item: {str(doc['errors'][0].get('message'))[:200]}")
    return f"moved to {option.get('name')}"


__all__ = ["read", "write"]
