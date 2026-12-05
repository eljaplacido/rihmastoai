"""Where external research reads from (M-014, FR-RSH1): a platform-wide catalogue of public sources, each fetched under
fixed rules, kept by hash, and compared with the fetch before.

- The catalogue: generic public defaults (Gnomon's releases, the MCP specification's releases, the OWASP Top 10 for
  LLM applications, the OpenTelemetry GenAI conventions, the Python packaging advisories), plus what IT or the AI
  architect add in ``_factory/research_sources.json`` with a signed write (platform-wide, for every project).
- Per project, its declared Python dependencies are asked of OSV (never for a confidential project).
- ``fetch``: https only (http only to this machine, for tests); a redirect only on the same host; no cookies or
  credentials; 15 s and 512 KB at most. The text is read with the standard library (Atom or RSS, JSON, HTML headings).
- ``read``: the sha256, title and entries kept in ``_factory/research_cache/<id>.json``; the entries new since the
  fetch before. A failure is "not measured: <why>", never advice.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from typing import Any
from urllib.parse import urlsplit
from xml.etree import ElementTree

FILE = "research_sources.json"
CACHE = "research_cache"
TIMEOUT = 15.0
MAX_BYTES = 512 * 1024
MAX_ENTRIES = 40
EDITORS = ("it", "ai_architect")
LOOPBACK = {"127.0.0.1", "localhost", "::1"}
SID = re.compile(r"[a-z0-9][a-z0-9_-]{1,40}\Z")
TOPICS_ALL = ("models_fit", "evals_check", "integrations_radar", "architecture_sanity", "custom")
DEFAULTS: list[dict[str, Any]] = [
    {"id": "gnomon_releases", "label": "Gnomon releases", "url": "https://github.com/eljaplacido/gnomonharness/"
     "releases.atom", "topics": ["integrations_radar", "architecture_sanity", "models_fit"], "own": True,
     "areas": ["gnomon", "harness", "governance"]},
    {"id": "mcp_releases", "label": "MCP specification releases", "url": "https://github.com/modelcontextprotocol/"
     "modelcontextprotocol/releases.atom", "topics": ["integrations_radar"], "areas": ["mcp", "tool", "server"]},
    {"id": "owasp_llm", "label": "OWASP Top 10 for LLM applications", "url": "https://genai.owasp.org/llm-top-10/",
     "topics": ["evals_check", "architecture_sanity"], "areas": ["prompt injection", "security", "llm", "agent"]},
    {"id": "otel_genai", "label": "OpenTelemetry GenAI semantic conventions",
     "url": "https://opentelemetry.io/docs/specs/semconv/gen-ai/", "topics": ["evals_check", "integrations_radar"],
     "areas": ["telemetry", "tracing", "observability", "model"]},
    {"id": "python_advisories", "label": "Python packaging advisories",
     "url": "https://github.com/pypa/advisory-database/commits/main.atom", "topics": ["architecture_sanity"],
     "areas": ["dependency", "python", "cve", "security"]},
]
OSV = "https://api.osv.dev/v1/querybatch"
OFF_ENV = "RIHMA_RESEARCH_FETCH"


class Unread(Exception):
    """A source that could not be read now, with why (said as not measured)."""


class SourcesRefused(ValueError):
    """A catalogue change Rihmasto does not take, with why."""


from kernel.learn import factory_project as _home  # noqa: E402


def catalogue(factory: Any) -> dict[str, Any]:
    """The platform-wide catalogue: the defaults and the sources added, and who set them."""
    home = _home(factory, create=False)
    kept = (home.read(FILE, {}) if home is not None else {}) or {}
    added = [s for s in kept.get("sources") or [] if isinstance(s, dict)]
    off = set(kept.get("off") or [])
    rows = [dict(s, origin="default") for s in DEFAULTS] + [dict(s, origin="added") for s in added]
    return {"scope": "platform", "sources": [dict(s, on=s["id"] not in off) for s in rows],
            "set_by": kept.get("set_by"), "editors": list(EDITORS)}


def _port_ok(parts: Any) -> bool:
    try:
        return parts.port is None or parts.port > 0
    except ValueError:
        return False


def _has_creds(parts: Any) -> bool:
    return parts.username is not None or parts.password is not None or "@" in parts.netloc


def _public_host(host: str) -> bool:
    from kernel.cockpit_address import _inner_ip

    return bool(host) and host not in LOOPBACK and not host.endswith(".localhost") and not _inner_ip(host)


def _url_problem(url: str, *, allow_local_http: bool = False) -> str | None:
    """Why ``url`` is not an allowed research source address, or None when it is."""
    if not url or any(ch.isspace() or not ch.isprintable() for ch in url):
        return "a source address has no whitespace or control characters"
    parts = urlsplit(url)
    if not _port_ok(parts):
        return "a source address has a numeric port"
    if _has_creds(parts):
        return "a source address carries no username or password"
    host = (parts.hostname or "").lower()
    if allow_local_http and parts.scheme == "http" and host in LOOPBACK:
        return None
    if parts.scheme != "https":
        return "research reads https only"
    return None if _public_host(host) else "a source is read over https from a public address"


def _checked(row: Any) -> dict[str, Any]:
    if not isinstance(row, dict):
        raise SourcesRefused("a source is an object: id, label, url, topics")
    sid, url = str(row.get("id") or "").strip(), str(row.get("url") or "").strip()
    if not SID.match(sid) or sid in {s["id"] for s in DEFAULTS}:
        raise SourcesRefused(f"{sid!r}: a source id is lower-case letters, digits, - or _, and not a default's")
    why = _url_problem(url)
    if why:
        raise SourcesRefused(f"{url!r}: {why}")
    topics = [t for t in row.get("topics") or TOPICS_ALL if t in TOPICS_ALL]
    return {"id": sid, "label": str(row.get("label") or sid)[:80], "url": url[:400], "topics": topics,
            "areas": [str(a)[:40] for a in (row.get("areas") or [])][:8]}


def set_sources(factory: Any, sources: Any, *, off: Any = None, person: str, persona: str) -> dict[str, Any]:
    """IT or the AI architect sets the sources added and the defaults turned off, signed and ledgered."""
    from kernel.people import is_person
    from kernel.store import updating_json

    if not is_person(person) or persona not in EDITORS:
        raise SourcesRefused("IT or the AI architect sets research sources: a named person as one of them")
    rows = [_checked(r) for r in (sources or [])][:30]
    turned_off = sorted({str(x) for x in (off or []) if str(x) in {s["id"] for s in DEFAULTS}})
    home = _home(factory, create=True)
    with updating_json(home.path(FILE), {}) as doc:
        doc.update(sources=rows, off=turned_off, set_by={"person": person, "persona": persona,
                                                         "at": factory.clock.stamp()})
    home.log("research_sources_set", {"added": [r["id"] for r in rows], "off": turned_off, "person": person,
                                      "persona": persona})
    return catalogue(factory)


def for_topic(factory: Any, topic: str) -> list[dict[str, Any]]:
    return [s for s in catalogue(factory)["sources"] if s["on"] and (topic == "custom" or topic in s["topics"])]


# -- fetching ------------------------------------------------------------------------------------------------

class _SameHost(urllib.request.HTTPRedirectHandler):
    max_redirections = 3

    def redirect_request(self, req: Any, fp: Any, code: int, msg: str, headers: Any, newurl: str) -> Any:
        allowed(newurl)
        old, new = urlsplit(req.full_url), urlsplit(newurl)
        if ((new.hostname or "").lower() != (old.hostname or "").lower() or new.scheme != old.scheme
                or new.port != old.port):
            raise Unread(f"it redirects to another host or port ({new.netloc}), which research does not follow")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def allowed(url: str) -> None:
    why = _url_problem(url, allow_local_http=True)
    if why:
        raise Unread(f"{url[:120]}: {why}")


def fetch(url: str, data: bytes | None = None, *, timeout: float = TIMEOUT) -> tuple[str, bytes]:
    """One GET (or a JSON POST to OSV): the content type and at most MAX_BYTES; Unread with why otherwise. A machine
    that must not reach out (``RIHMA_RESEARCH_FETCH=off``, set by IT) reads nothing: not measured."""
    if os.environ.get(OFF_ENV, "").strip().lower() == "off":
        raise Unread(f"fetching is off on this machine ({OFF_ENV}=off)")
    allowed(url)
    headers = {"User-Agent": "rihmasto-research", "Accept": "application/atom+xml, application/json, text/html"}
    if data is not None:
        headers["Content-Type"] = "application/json"
    req = urllib.request.Request(url, data=data, headers=headers, method="POST" if data is not None else "GET")
    opener = urllib.request.build_opener(_SameHost())
    try:
        with opener.open(req, timeout=timeout) as res:   # noqa: S310 - https (loopback http for tests), checked above
            body = res.read(MAX_BYTES + 1)
            ctype = str(res.headers.get("Content-Type") or "")
    except Unread:
        raise
    except urllib.error.HTTPError as exc:
        exc.close()
        raise Unread(f"it answered HTTP {exc.code}") from None
    except (urllib.error.URLError, OSError, ValueError) as exc:
        raise Unread(f"it could not be reached ({str(getattr(exc, 'reason', exc))[:120]})") from None
    if len(body) > MAX_BYTES:
        raise Unread(f"its answer is larger than {MAX_BYTES // 1024} KB")
    return ctype, body


class _Headings(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.title = ""
        self._in: str | None = None
        self.heads: list[str] = []
        self._buf: list[str] = []

    def handle_starttag(self, tag: str, attrs: Any) -> None:
        if tag in ("title", "h1", "h2", "h3"):
            self._in, self._buf = tag, []

    def handle_data(self, data: str) -> None:
        if self._in:
            self._buf.append(data)

    def handle_endtag(self, tag: str) -> None:
        if tag == self._in:
            text = " ".join("".join(self._buf).split())[:200]
            if tag == "title":
                self.title = self.title or text
            elif text:
                self.heads.append(text)
            self._in = None


def _tag(node: Any) -> str:
    """An XML element's name without its namespace."""
    return str(node.tag).rsplit("}", 1)[-1]


def _entry(e: Any) -> dict[str, str]:
    f = {_tag(x): x for x in e}
    link = f.get("link")
    href = (link.get("href") or link.text or "") if link is not None else ""
    when = next((f[k].text for k in ("updated", "published", "pubDate", "date") if k in f), "")
    title = " ".join(str(f["title"].text or "").split()) if "title" in f else ""
    return {"title": title[:200], "date": str(when or "")[:40], "link": href.strip()[:400]}


def _feed(body: bytes) -> dict[str, Any]:
    root = ElementTree.fromstring(body)   # noqa: S314 - expat expands no external entities
    items = [e for e in root.iter() if _tag(e) in ("entry", "item")]
    title = next((x.text or "" for x in root if _tag(x) == "title"), "")
    if not title and _tag(root) == "rss":
        title = next((x.text or "" for x in root.iter() if _tag(x) == "title"), "")
    return {"title": title.strip()[:200], "entries": [_entry(e) for e in items[:MAX_ENTRIES]]}


def _first(r: dict[str, Any], keys: tuple[str, ...], limit: int) -> str:
    return str(next((r[k] for k in keys if r.get(k)), ""))[:limit]


def _rows(r: dict[str, Any]) -> list[dict[str, str]]:
    """One JSON row as entries: an OSV querybatch row is its advisories (none when it has none)."""
    if "vulns" in r or not r:
        return [{"title": str(v.get("id")), "date": str(v.get("modified") or "")[:40],
                 "link": f"https://osv.dev/vulnerability/{v.get('id')}"} for v in r.get("vulns") or []]
    return [{"title": _first(r, ("name", "tag_name", "id", "summary"), 200),
             "date": _first(r, ("published_at", "modified", "date"), 40), "link": _first(r, ("html_url", "url"), 400)}]


def _json(body: bytes) -> dict[str, Any]:
    doc = json.loads(body.decode("utf-8", errors="replace"))
    rows = doc if isinstance(doc, list) else (doc.get("vulns") or doc.get("results") or doc.get("items") or [])
    out = [e for r in rows[:MAX_ENTRIES] if isinstance(r, dict) for e in _rows(r)]
    return {"title": "", "entries": out[:MAX_ENTRIES]}


def extract(ctype: str, body: bytes) -> dict[str, Any]:
    """Title and entries from Atom or RSS, JSON or HTML (its headings)."""
    head = body.lstrip()[:200].lower()
    try:
        if "json" in ctype or head[:1] in (b"{", b"["):
            return _json(body)
        if "xml" in ctype or head.startswith(b"<?xml") or b"<feed" in head or b"<rss" in head:
            return _feed(body)
    except (ValueError, ElementTree.ParseError) as exc:
        raise Unread(f"its answer could not be read ({str(exc)[:80]})") from None
    p = _Headings()
    p.feed(body.decode("utf-8", errors="replace"))
    return {"title": p.title, "entries": [{"title": t, "date": "", "link": ""} for t in p.heads[:MAX_ENTRIES]]}


def _key(e: dict[str, Any]) -> str:
    return str(e.get("link") or e.get("title") or "")


def read(factory: Any, source: dict[str, Any], data: bytes | None = None) -> dict[str, Any]:
    """Fetch one source, keep it, and say what is new since the fetch before (changed, unchanged or failed)."""
    from kernel.store import read_json, write_json

    base = {"id": source["id"], "label": source.get("label"), "url": source["url"], "at": factory.clock.stamp()}
    home = _home(factory, create=True)
    path = home.path(CACHE, f"{source['id']}.json")
    before = read_json(path, None) or {}
    try:
        ctype, body = fetch(source["url"], data)
        got = extract(ctype, body)
    except Unread as exc:
        return base | {"state": "failed", "said": f"not measured: {exc}", "new": [],
                       "last_read": before.get("fetched_at")}
    digest = hashlib.sha256(body).hexdigest()
    seen = {_key(e) for e in before.get("entries") or []}
    new = [] if digest == before.get("sha256") else [e for e in got["entries"] if _key(e) not in seen]
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, {"id": source["id"], "url": source["url"], "sha256": digest, "fetched_at": base["at"],
                      "title": got["title"], "entries": got["entries"]})
    state = "unchanged" if digest == before.get("sha256") or (before and not new) else "changed"
    return base | {"state": state, "sha256": digest, "title": got["title"], "new": new[:10],
                   "said": f"{len(new)} new since {before.get('fetched_at')}" if before else
                   f"first read: {len(got['entries'])} entries", "last_read": before.get("fetched_at")}


def cached(factory: Any, sid: str) -> dict[str, Any] | None:
    home = _home(factory, create=False)
    return home.read(f"{CACHE}/{sid}.json", None) if home is not None else None


def osv_source(project: Any) -> tuple[dict[str, Any], bytes] | None:
    """OSV for the project's declared Python dependencies (requirements.txt pins); None when it declares none here.
    Never for a confidential project."""
    if project.meta.get("confidential"):
        return None
    from kernel import wip

    repo, _ = wip.working_copy(project)
    req = repo / "requirements.txt" if repo is not None else None
    if req is None or not req.is_file():
        return None
    pins = re.findall(r"^\s*([A-Za-z0-9_.-]+)\s*==\s*([A-Za-z0-9_.+-]+)", req.read_text(encoding="utf-8",
                                                                                      errors="replace"), re.M)
    if not pins:
        return None
    queries = [{"package": {"name": n, "ecosystem": "PyPI"}, "version": v} for n, v in pins[:50]]
    src = {"id": f"osv-{project.pid}"[:41], "label": f"Advisories for {project.pid}'s dependencies", "url": OSV,
           "topics": list(TOPICS_ALL), "areas": ["dependency", "cve"], "origin": "project"}
    return src, json.dumps({"queries": queries}).encode("utf-8")


__all__ = ["DEFAULTS", "EDITORS", "SourcesRefused", "Unread", "allowed", "cached", "catalogue", "extract", "fetch",
           "for_topic", "osv_source", "read", "set_sources"]
