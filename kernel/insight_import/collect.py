"""Reading a feed now (FR-INS3, FR-INS4): its transport, the files parsed, the items ingested, the read recorded.

``read`` is the one path a person's Read now, the feed's daily automation, adding a feed and Ask Rihma's proposal
all take. When the feed cannot be read now (a machine that does not answer, a folder that is gone, an address that
refuses), the feed's ``last`` keeps the previous read's time and counts and records the verdict, why and the fix:
**it never writes zero counts for a feed it did not read**. The ledger's ``insight_feed_read`` holds the feed's id,
how it was read, the verdict and the counts, never a path, an address or a word of an insight.
"""

from __future__ import annotations

from typing import Any

from kernel.insight_import import FeedRefused, holder, parse, signer, transport
from kernel.insight_import import feeds as kfeeds

REFUSED_KEPT = 50          # refused lines kept with the read, with their path, line and why


def _files(factory: Any, pid: str, feed: dict[str, Any], persona: str, force: bool) -> dict[str, Any]:
    kind = feed["kind"]
    if kind == "folder":
        return transport.local_folder(factory, feed, persona)
    if kind == "machine":
        return transport.machine_folder(factory, feed, force=force)
    if kind == "git":
        return transport.git_repo(factory, feed, holder=pid, force=force)
    return transport.https_pull(factory, feed)


def _unread(project: Any, feed: dict[str, Any], exc: transport.FeedUnread, now: str) -> dict[str, Any]:
    before = feed.get("last") or {}
    last = {**before, "at": now, "verdict": exc.verdict, "why": exc.why, "fix": exc.fix, "draft": exc.draft,
            "read_at": before.get("read_at")}
    kfeeds._set(project, feed["id"], last=last)
    said = f"not read now: {transport.words(exc.verdict)}"
    return {"state": "not_read_now", "feed": feed["id"], "verdict": exc.verdict, "said": said, "why": exc.why,
            "fix": exc.fix, "ask": exc.draft, "machine": exc.machine, "last_read_at": before.get("read_at"),
            "counts": None}


def _read_ok(factory: Any, project: Any, pid: str, feed: dict[str, Any], got: dict[str, Any], via: str,
             now: str) -> dict[str, Any]:
    from kernel.insight_import import inbox

    items, refused, skipped = parse.files(got["files"], feed.get("formats") or parse.FORMATS)
    skipped = list(got.get("skipped") or []) + skipped
    counts = inbox.ingest(factory, pid, feed, items, via=via)
    counts.update(refused=len(refused), skipped=len(skipped), dropped=sum(int(i.get("dropped") or 0) for i in items),
                  files=len(got["files"]))
    last = {"at": now, "read_at": now, "verdict": "ok", "why": None, "fix": [], "draft": None,
            **{k: counts[k] for k in ("new", "updated", "unchanged", "duplicates", "dismissed_again", "refused",
                                      "skipped", "dropped", "files", "full")},
            "refused_rows": refused[:REFUSED_KEPT], "skipped_rows": skipped[:REFUSED_KEPT]}
    kfeeds._set(project, feed["id"], last=last)
    said = f"read: {counts['new']} new, {counts['updated']} updated, {counts['duplicates']} duplicates" + (
        f"; {counts['full']} not kept: {inbox.full_line(pid)}" if counts["full"] else "")
    return {"state": "read", "feed": feed["id"], "verdict": "ok", "said": said, "counts": counts,
            "refused": refused[:REFUSED_KEPT], "skipped": skipped[:REFUSED_KEPT]}


def read(factory: Any, pid: str | None, fid: str, *, person: str, persona: str, via: str = "asked",
         force: bool = False) -> dict[str, Any]:
    """Read feed ``fid`` of ``pid`` (None: a feed for all projects) now; see the module's docstring."""
    signer(person, persona)
    pid = pid or "_factory"
    project = holder(factory, pid)
    feed = kfeeds.get(project, fid)
    if feed.get("state") != "active":
        raise FeedRefused(f"{fid} was stopped: add the same source again to read it")
    if feed["kind"] not in kfeeds.READ_KINDS:
        raise FeedRefused(f"{fid} is a {feed['kind']} feed: its insights arrive, there is nothing to read")
    now = factory.clock.stamp()
    try:
        out = _read_ok(factory, project, pid, feed, _files(factory, pid, feed, persona, force), via, now)
    except transport.FeedUnread as exc:
        out = _unread(project, feed, exc, now)
    c = out.get("counts") or {}
    project.log("insight_feed_read", {"feed": fid, "via": via, "verdict": out["verdict"],
                                      **{k: c.get(k) for k in ("new", "updated", "duplicates", "dismissed_again",
                                                               "refused", "skipped")},
                                      "person": person.strip(), "persona": persona})
    return out


__all__ = ["read"]
