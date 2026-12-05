"""Jira and Linear over their APIs (FR-XBD1-AC-2, AC-4), with a token read from an environment variable at call time.

The token is never stored, logged or returned: kernel/board_link.py names the variable, kernel/board_sync.py reads
its value just before the call and passes it here. Every request goes through ``HTTP["call"]`` (a test puts a fake
there), with a timeout; a failure is an ``AdapterError`` saying why and what to do.

- **Jira** (address ``https://<site>/browse/KEY`` or ``https://<site>`` with the project key after a space, such as
  ``https://team.example.net KEY``): read ``/rest/api/2/search?jql=project=KEY``, the board word being the issue's
  status name; written by the transition whose target status is the column's word (``/transitions``). A token
  ``email:token`` is sent as Basic, any other as Bearer.
- **Linear** (address the team key, or a ``https://linear.app/<workspace>/team/<KEY>`` URL): read the team's issues
  over GraphQL, the board word being the state's name; written with ``issueUpdate`` to the team's state of that
  name; a create is ``issueCreate``.
"""

from __future__ import annotations

import base64
import http.client
import ipaddress
import json
import re
import socket
import urllib.error
import urllib.request
from collections.abc import Callable
from typing import Any
from urllib.parse import quote, urlsplit

from kernel.board_sync_github import AdapterError

TIMEOUT = 20
LINEAR = "https://api.linear.app/graphql"
KEY = re.compile(r"\b([A-Z][A-Z0-9]{1,9})\b")
JIRA_ISSUE = re.compile(r"[A-Z][A-Z0-9]{1,9}-\d{1,9}\Z")
LINEAR_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]{0,99}\Z")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> Any:
        return None  # redirects are refused (prevents https->http downgrade or cross-host token leak)


def _public_ip(raw: str) -> bool:
    ip = ipaddress.ip_address(raw)
    return ip.is_global and not (ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved
                                 or ip.is_multicast or ip.is_unspecified)


def _check_host(host: str | None) -> str:
    from kernel.deploy_readers import is_private_host

    clean = (host or "").strip().lower().rstrip(".").strip("[]")
    if not clean or is_private_host(clean):
        raise AdapterError("the board's host must be a public address (loopback, private and local hosts are refused)")
    try:
        ipaddress.ip_address(clean)
    except ValueError:
        return clean
    if not _public_ip(clean):
        raise AdapterError("the board's host must be a public address (reserved and multicast hosts are refused)")
    return clean


def _guarded_connect(address: tuple[str, int], timeout: Any = TIMEOUT, source_address: Any = None,
                     **_: Any) -> socket.socket:
    found = socket.getaddrinfo(address[0], address[1], type=socket.SOCK_STREAM)
    ips = [str(info[4][0]).split("%", 1)[0] for info in found]
    if not ips or not all(_public_ip(ip) for ip in ips):
        raise OSError("the board's host resolves to a non-public IP address")
    last: OSError = OSError("no address to connect to")
    for ip in ips:
        try:
            return socket.create_connection((ip, address[1]), timeout, source_address)
        except OSError as exc:
            last = exc
    raise last


def _opened(host: str, **kw: Any) -> http.client.HTTPSConnection:
    conn = http.client.HTTPSConnection(host, **kw)
    conn._create_connection = _guarded_connect  # type: ignore[attr-defined]
    return conn


class _GuardedHTTPS(urllib.request.HTTPSHandler):
    def https_open(self, req: Any) -> Any:
        return self.do_open(_opened, req, context=self._context)  # type: ignore[attr-defined]


def _call(method: str, url: str, headers: dict[str, str], body: bytes | None) -> tuple[int, str]:
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        return 0, "the board's address must be https://"
    try:
        _check_host(parts.hostname)
    except AdapterError as exc:
        return 0, str(exc)
    req = urllib.request.Request(url, data=body, method=method, headers=headers)
    opener = urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect(), _GuardedHTTPS())
    try:
        with opener.open(req, timeout=TIMEOUT) as resp:  # noqa: S310 - https only, public host, no redirects
            return resp.status, resp.read(4 * 1024 * 1024).decode("utf-8", "replace")
    except urllib.error.HTTPError as exc:
        body_text = exc.read(4000).decode("utf-8", "replace") if exc.fp is not None else str(exc.reason or "")
        exc.close()
        return exc.code, body_text
    except (urllib.error.URLError, OSError) as exc:
        return 0, f"{type(exc).__name__}: {getattr(exc, 'reason', exc)}"


HTTP: dict[str, Callable[[str, str, dict[str, str], bytes | None], tuple[int, str]]] = {"call": _call}


def _auth_header(token: str, auth: str) -> tuple[str, tuple[str, ...]]:
    if auth == "basic":
        b64 = base64.b64encode(token.encode("utf-8")).decode("ascii")
        value = "Basic " + b64
        part = token.split(":", 1)[1] if ":" in token else ""
        secrets = (value, b64, token, part) if len(part) >= 4 else (value, b64, token)
        return value, secrets
    if auth == "raw":
        return token, (token,)
    value = "Bearer " + token
    return value, (value, token)


def _redact(text: str, secrets: tuple[str, ...]) -> str:
    said = text or ""
    for secret in secrets:
        if secret:
            said = said.replace(secret, "***")
    return said[:240]


def request(method: str, url: str, token: str | None, body: Any = None, *, auth: str = "bearer",
            what: str = "reach the board") -> Any:
    """One JSON request with the token in its header; the answer, or an AdapterError (the token never in it)."""
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.hostname:
        raise AdapterError("the board's address must be https://")
    _check_host(parts.hostname)
    if not token:
        raise AdapterError("no token: set the environment variable the link names, then pull again")
    value, secrets = _auth_header(token, auth)
    headers = {"Authorization": value, "Accept": "application/json", "Content-Type": "application/json",
               "User-Agent": "rihmasto-board-sync"}
    status, text = HTTP["call"](method, url, headers, json.dumps(body).encode("utf-8") if body is not None else None)
    if not 200 <= status < 300:
        said = _redact(text, secrets)
        raise AdapterError(f"could not {what}: {status or 'no answer'} {said}".strip())
    try:
        return json.loads(text) if text.strip() else {}
    except ValueError:
        raise AdapterError(f"could not {what}: the answer is not JSON") from None


# -- Jira --------------------------------------------------------------------------------------------------------

def jira_where(address: str) -> tuple[str, str]:
    """The site's base address and the project key."""
    text = str(address or "").strip()
    url, _, rest = text.partition(" ")
    parts = urlsplit(url)
    if parts.scheme != "https" or not parts.netloc or not parts.hostname or parts.username or parts.password or \
            "@" in parts.netloc:
        raise AdapterError("a Jira board is https://<site>/browse/KEY (or the site's address and the key)")
    _check_host(parts.hostname)
    m = KEY.search(rest) or KEY.search(parts.path.rsplit("/", 1)[-1])
    if not m:
        raise AdapterError("say the Jira project key, such as https://<site>/browse/GAME")
    return f"https://{parts.netloc}", m.group(1)


def _jira_auth(token: str | None) -> str:
    return "basic" if token and ":" in token else "bearer"


def jira_read(link: dict[str, Any], token: str | None) -> list[dict[str, Any]]:
    base, key = jira_where(link.get("address", ""))
    doc = request("GET", f"{base}/rest/api/2/search?jql={quote(f'project={key}')}&maxResults=200&fields="
                         "summary,status,assignee,updated", token, auth=_jira_auth(token), what="read Jira's issues")
    out = []
    for it in doc.get("issues") or []:
        f = it.get("fields") or {}
        out.append({"id": str(it.get("key")), "code": str(it.get("key")), "title": str(f.get("summary") or ""),
                    "status": str((f.get("status") or {}).get("name") or "").lower(),
                    "owner": str((f.get("assignee") or {}).get("displayName") or ""), "at": f.get("updated"),
                    "url": f"{base}/browse/{it.get('key')}"})
    return out


def jira_write(link: dict[str, Any], change: dict[str, Any], token: str | None) -> str:
    base, key = jira_where(link.get("address", ""))
    auth = _jira_auth(token)
    if change["op"] == "create":
        made = request("POST", f"{base}/rest/api/2/issue", token, {"fields": {
            "project": {"key": key}, "summary": change["title"][:240], "issuetype": {"name": "Task"}}}, auth=auth,
            what="create the Jira issue")
        created = str(made.get("key") or "")
        change["created"] = {"id": created, "code": created, "url": f"{base}/browse/{created}" if created else ""}
        return f"created {created}"
    ext_id = str(change.get("external_id") or "").strip()
    if not JIRA_ISSUE.fullmatch(ext_id):
        raise AdapterError(f"not a Jira issue key: {ext_id!r}")
    issue = quote(ext_id, safe="")
    doc = request("GET", f"{base}/rest/api/2/issue/{issue}/transitions", token, auth=auth, what="read transitions")
    want = str(change["to_word"]).lower()
    hit = next((t for t in doc.get("transitions") or [] if str((t.get("to") or {}).get("name") or t.get("name"))
                .lower() == want), None)
    if hit is None:
        raise AdapterError(f"{ext_id} has no transition to {change['to_word']!r} from where it is")
    request("POST", f"{base}/rest/api/2/issue/{issue}/transitions", token, {"transition": {"id": hit["id"]}},
            auth=auth, what="move the Jira issue")
    return f"{ext_id} moved to {change['to_word']}"


# -- Linear ------------------------------------------------------------------------------------------------------

def linear_team(address: str) -> str:
    text = str(address or "").strip()
    m = re.search(r"/team/([A-Za-z0-9]{1,10})", text)
    if m:
        return m.group(1).upper()
    if KEY.fullmatch(text.upper()):
        return text.upper()
    raise AdapterError("a Linear board is its team key (such as GAME) or https://linear.app/<workspace>/team/KEY")


def _gql(query: str, variables: dict[str, Any], token: str | None, what: str) -> dict[str, Any]:
    doc = request("POST", LINEAR, token, {"query": query, "variables": variables}, auth="raw", what=what)
    if doc.get("errors"):
        raise AdapterError(f"could not {what}: {str(doc['errors'][0].get('message'))[:200]}")
    return doc.get("data") or {}


ISSUES = ("query($key: String!) { teams(filter: {key: {eq: $key}}) { nodes { id states { nodes { id name } } "
          "issues(first: 200) { nodes { id identifier title url updatedAt state { name } assignee { name } } } } } }")


def _team(link: dict[str, Any], token: str | None) -> dict[str, Any]:
    teams = (_gql(ISSUES, {"key": linear_team(link.get("address", ""))}, token, "read Linear's issues")
             .get("teams") or {}).get("nodes") or []
    if not teams:
        raise AdapterError("no Linear team with that key is visible to the token")
    return teams[0]


def linear_read(link: dict[str, Any], token: str | None) -> list[dict[str, Any]]:
    team = _team(link, token)
    return [{"id": str(i.get("id")), "code": str(i.get("identifier") or ""), "title": str(i.get("title") or ""),
             "status": str((i.get("state") or {}).get("name") or "").lower(), "url": str(i.get("url") or ""),
             "owner": str((i.get("assignee") or {}).get("name") or ""), "at": i.get("updatedAt")}
            for i in (team.get("issues") or {}).get("nodes") or []]


def linear_write(link: dict[str, Any], change: dict[str, Any], token: str | None) -> str:
    team = _team(link, token)
    want = str(change["to_word"]).lower()
    state = next((s for s in (team.get("states") or {}).get("nodes") or [] if str(s.get("name")).lower() == want),
                 None)
    if state is None:
        raise AdapterError(f"the Linear team has no state {change['to_word']!r}: map the column to one of its states")
    if change["op"] == "create":
        made = _gql("mutation($t: String!, $team: String!, $s: String!) { issueCreate(input: {title: $t, teamId: "
                    "$team, stateId: $s}) { success issue { id identifier url } } }",
                    {"t": change["title"][:240], "team": team["id"], "s": state["id"]}, token,
                    "create the Linear issue")
        issue = ((made.get("issueCreate") or {}).get("issue") or {})
        change["created"] = {"id": str(issue.get("id") or ""), "code": str(issue.get("identifier") or ""),
                             "url": str(issue.get("url") or "")}
        return "created in Linear"
    ext_id = str(change.get("external_id") or "").strip()
    if not LINEAR_ID.fullmatch(ext_id):
        raise AdapterError(f"not a Linear issue id: {ext_id!r}")
    _gql("mutation($id: String!, $s: String!) { issueUpdate(id: $id, input: {stateId: $s}) { success } }",
         {"id": ext_id, "s": state["id"]}, token, "move the Linear issue")
    return f"moved to {state.get('name')}"


__all__ = ["HTTP", "jira_read", "jira_where", "jira_write", "linear_read", "linear_team", "linear_write", "request"]
