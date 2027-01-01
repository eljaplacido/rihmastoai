"""Signed and anchored ledger heads (FR-L3): what catches a ledger rewritten from its first record.

The hash chain (kernel/ledger.py) shows an edit to part of the ledger, but someone with file access can rewrite
every record and recompute every hash, and the chain is consistent again. An anchor closes that: it records the
ledger's head (its last sequence number and hash) at a moment, chained to the anchor before it, optionally signed
with an Ed25519 key (kernel/pack_sign.py) and copied to one or more witnesses outside this machine's reach, such as
a synced folder, a share on another machine, or a file committed to another repository. A ledger rewritten after an
anchor no longer has that anchor's hash at that sequence number, so `check` names the first anchor it contradicts.

What each part protects, said plainly by `check`:

- anchors beside the ledger, unsigned: an edit of the ledger that leaves the anchors file alone;
- signed anchors: a rewrite of both files by someone who does not hold the private key (keep it off this host);
- a witness: a rewrite of everything on this machine, if the witness is not writable from it.

Anchors are written on demand (`rihmasto ledger anchor`) and, when ``RIHMASTO_ANCHOR_KEY`` or
``RIHMASTO_ANCHOR_WITNESS`` is set, every ``RIHMASTO_ANCHOR_EVERY`` records (50 by default) as the ledger grows.
Nothing here ever changes the ledger itself.
"""

from __future__ import annotations

import json
import os
import sys
from collections.abc import Iterable, Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from kernel import pack_sign
from kernel.filelock import locked
from kernel.ledger import canonical_json, verify

KEY_ENV, PUBLIC_ENV, WITNESS_ENV, EVERY_ENV = ("RIHMASTO_ANCHOR_KEY", "RIHMASTO_ANCHOR_PUBLIC_KEY",
                                               "RIHMASTO_ANCHOR_WITNESS", "RIHMASTO_ANCHOR_EVERY")
DEFAULT_EVERY = 50
BODY_KEYS = ("ledger", "n", "seq", "hash", "at", "prev_anchor")


def anchors_path(ledger_path: Path) -> Path:
    """The anchors kept beside a ledger: ``ledger.jsonl`` -> ``ledger.jsonl.anchors``."""
    return ledger_path.with_name(ledger_path.name + ".anchors")


def _genesis(ledger_path: Path) -> str:
    """The first 12 characters of the ledger's first record hash: who this ledger is, wherever its home has moved."""
    try:
        with open(ledger_path, encoding="utf-8") as fh:
            first = json.loads(fh.readline() or "{}")
    except (OSError, json.JSONDecodeError):
        return "empty"
    return str(first.get("hash") or "empty")[:12] if isinstance(first, dict) else "empty"


def witness_file(witness: Path, ledger_path: Path) -> Path:
    """Where a witness folder keeps one ledger's anchors: one file per ledger, named by its project folder and its
    first record's hash, so one witness serves every project and every home without two ledgers sharing a file."""
    return Path(witness) / f"{ledger_path.parent.name}.{_genesis(ledger_path)}.{ledger_path.name}.anchors"


def _read(path: Path) -> list[Any]:
    if not path.exists():
        return []
    out: list[Any] = []
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                out.append(json.loads(line))
            except json.JSONDecodeError:
                out.append(line)       # kept, so that check reports it instead of it vanishing
    return out


def _write_line(path: Path, entry: dict[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8", newline="\n") as fh:
        fh.write(canonical_json(entry) + "\n")
        fh.flush()
        os.fsync(fh.fileno())


def _append(path: Path, entry: dict[str, Any]) -> None:
    with locked(path.with_name(path.name + ".lock")):
        _write_line(path, entry)


def _now() -> str:
    return datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def _body(entry: dict[str, Any]) -> dict[str, Any]:
    return {k: entry.get(k) for k in BODY_KEYS}


def env_witnesses() -> list[Path]:
    raw = os.environ.get(WITNESS_ENV, "")
    return [Path(p) for p in raw.split(os.pathsep) if p.strip()]


def env_key() -> Path | None:
    raw = os.environ.get(KEY_ENV, "").strip()
    return Path(raw) if raw else None


def env_public_key() -> Path | None:
    raw = os.environ.get(PUBLIC_ENV, "").strip()
    return Path(raw) if raw else None


def anchors(store: Any) -> list[Any]:
    """The anchors kept beside a ledger store, oldest first."""
    return _read(anchors_path(store.path))


def _write_witness(target: Path, prior: list[dict[str, Any]], entry: dict[str, Any] | None) -> bool:
    """Seed a brand-new witness with prior local anchors plus ``entry``, or append only ``entry`` to an existing
    witness (never rewriting one). Returns True when at least one anchor was written."""
    if not target.exists():
        items = [*prior, *([entry] if entry is not None else [])]
        for item in items:
            _append(target, item)
        return bool(items)
    if entry is None:
        return False
    _append(target, entry)
    return True


def _push_witnesses(store: Any, witnesses: Sequence[Path], prior: list[dict[str, Any]],
                    entry: dict[str, Any] | None) -> tuple[list[str], list[dict[str, str]]]:
    witnessed: list[str] = []
    failed: list[dict[str, str]] = []
    for w in witnesses:
        target = witness_file(Path(w), store.path)
        try:
            if _write_witness(target, prior, entry):
                witnessed.append(str(target))
        except OSError as exc:
            failed.append({"witness": str(target), "why": str(exc)})
    return witnessed, failed


def anchor(store: Any, *, key: Path | None = None, witnesses: Sequence[Path] = (), at: str | None = None,
           by: str | None = None) -> dict[str, Any]:
    """Anchor the ledger's current head: chained to the last anchor, signed when a private key is given, and copied
    to every witness. A brand-new witness is seeded with any prior local anchors so its chain stays intact.
    Anchoring the head already anchored adds nothing locally (but still seeds a new witness). A witness that cannot
    be written is said in ``witness_failed``; the local anchor stands."""
    head = store.head()
    if head["seq"] < 0:
        raise ValueError("the ledger is empty: there is no head to anchor yet")
    if not verify(store.records()).intact:
        raise ValueError("the ledger's chain is broken: anchoring it now would vouch for a damaged ledger; "
                         "run `rihmasto ledger check` and restore it first")
    path = anchors_path(store.path)
    with locked(path.with_name(path.name + ".lock")):
        prior = [a for a in _read(path) if isinstance(a, dict)]
        last = prior[-1] if prior else None
        if last and last.get("seq") == head["seq"] and last.get("hash") == head["hash"]:
            witnessed, failed = _push_witnesses(store, witnesses, prior, None)
            return {"anchor": last, "new": False, "signed": "signature" in last, "witnessed": witnessed,
                    "witness_failed": failed}
        body = {"ledger": store.path.name, "n": len(prior), "seq": head["seq"], "hash": head["hash"],
                "at": at or _now(), "prev_anchor": last.get("digest") if last else None}
        entry: dict[str, Any] = {**body, "digest": pack_sign.digest(body)}
        if by:
            entry["by"] = by
        if key is not None:
            entry["signature"] = pack_sign.sign(body, Path(key))
        _write_line(path, entry)
    witnessed, failed = _push_witnesses(store, witnesses, prior, entry)
    return {"anchor": entry, "new": True, "signed": key is not None, "witnessed": witnessed, "witness_failed": failed}


def _against_ledger(a: dict[str, Any], records: list[Any], where: str) -> str | None:
    seq = a.get("seq")
    if type(seq) is not int or seq < 0:
        return f"{where}: an anchor without a sequence number"
    if seq >= len(records):
        return (f"{where}: anchor {a.get('n')} vouches for record {seq} (at {a.get('at')}), but the ledger now ends "
                f"at record {len(records) - 1}: records were removed")
    rec = records[seq]
    if not isinstance(rec, dict) or rec.get("hash") != a.get("hash"):
        return (f"{where}: record {seq} no longer has the hash anchored at {a.get('at')}: the ledger was rewritten "
                f"from that point or before")
    return None


def _check_entries(entries: list[Any], records: list[Any], where: str, public_key: Path | None) -> list[str]:
    problems: list[str] = []
    prev = None
    for i, a in enumerate(entries):
        if not isinstance(a, dict):
            problems.append(f"{where}: line {i + 1} is not an anchor")
            prev = None
            continue
        if pack_sign.digest(_body(a)) != a.get("digest"):
            problems.append(f"{where}: anchor {i} was edited after it was written (its digest no longer matches)")
        if a.get("prev_anchor") != prev:
            problems.append(f"{where}: anchor {i} does not follow the anchor before it: anchors were removed or "
                            f"reordered")
        if public_key is not None:
            if "signature" not in a:
                problems.append(f"{where}: anchor {i} is not signed, but a public key was given to check it")
            elif not pack_sign.verify(_body(a), a["signature"], public_key).get("valid"):
                problems.append(f"{where}: anchor {i}'s signature does not verify with the public key given")
        said = _against_ledger(a, records, where)
        if said:
            problems.append(said)
        prev = a.get("digest")
    return problems


def _check_witness(target: Path, local: list[Any], records: list[Any],
                   public_key: Path | None) -> tuple[list[str], dict[str, Any]]:
    """One witness's anchors against the ledger, and any it holds that are gone from beside the ledger."""
    if not target.exists():
        project = target.name.split(".", 1)[0]
        others = sorted(p.name for p in target.parent.glob(f"{project}.*.anchors")) if target.parent.is_dir() else []
        why = (f"witness {target.parent}: holds anchors for a ledger of {project} whose first record differs "
               f"({', '.join(others)}): this ledger was rewritten from its first record" if others else
               f"witness {target}: holds no anchors for this ledger")
        return [why], {"witness": str(target), "anchors": 0}
    entries = _read(target)
    problems = _check_entries(entries, records, f"witness {target}", public_key)
    local_digests = {a.get("digest") for a in local if isinstance(a, dict)}
    missing = [a.get("n") for a in entries if isinstance(a, dict) and a.get("digest") not in local_digests]
    if missing:
        problems.append(f"witness {target}: holds anchors {missing} that are gone from beside the ledger")
    return problems, {"witness": str(target), "anchors": len(entries)}


def check(store: Any, *, public_key: Path | None = None, witnesses: Iterable[Path] = ()) -> dict[str, Any]:
    """Check the ledger's chain, its anchors and every witness against each other, and say what that protects."""
    witnesses = list(witnesses)
    records = store.records()
    chain = verify(records)
    local = _read(anchors_path(store.path))
    problems = []
    if not chain.intact:
        problems.append(f"the ledger's chain is broken at record {chain.broken_seq}")
    problems += _check_entries(local, records, "beside the ledger", public_key)
    seen = []
    for w in witnesses:
        said, row = _check_witness(witness_file(Path(w), store.path), local, records, public_key)
        problems += said
        seen.append(row)
    good = [a for a in local if isinstance(a, dict)]
    last = good[-1] if good else None
    last_seq = seq if last and type(seq := last.get("seq")) is int else -1
    unanchored = len(records) - 1 - last_seq
    problems += _missing(len(records), len(good), unanchored, public_key, list(witnesses))
    signed = sum(1 for a in good if "signature" in a)
    return {
        "intact": not problems, "chain_intact": chain.intact, "records": len(records), "anchors": len(good),
        "signed": signed, "last_anchor": ({"seq": last.get("seq"), "at": last.get("at")} if last else None),
        "unanchored_records": unanchored, "witnesses": seen,
        "problems": problems, "protects": _protects(len(good), signed, seen, public_key),
    }


def _every() -> int:
    try:
        return max(1, int(os.environ.get(EVERY_ENV, DEFAULT_EVERY)))
    except ValueError:
        return DEFAULT_EVERY


def _missing(records: int, anchors_n: int, unanchored: int, public_key: Path | None,
             witnesses: list[Path]) -> list[str]:
    """Anchors that should be there and are not. Removing the anchors file cannot be told apart from never
    anchoring, except where anchoring is expected: a public key to check with, a witness, or automatic anchoring
    (then far more records than RIHMASTO_ANCHOR_EVERY without an anchor means anchors were cut back)."""
    if not records:
        return []
    expected = public_key is not None or bool(witnesses) or bool(env_key() or env_witnesses())
    if expected and not anchors_n:
        return ["anchoring is expected here (a public key, a witness or automatic anchoring) but no anchor is "
                "beside the ledger: never anchored, or the anchors were removed"]
    if (env_key() or env_witnesses()) and unanchored > 2 * _every():
        return [f"{unanchored} records since the last anchor while the ledger anchors itself every {_every()}: "
                "the latest anchors may have been removed"]
    return []


def _protects(n: int, signed: int, witnesses: list[dict[str, Any]], public_key: Path | None) -> str:
    if not n:
        return ("No anchors yet: the chain shows an edit to part of the ledger, but a rewrite of the whole ledger is "
                "not detected. Run `rihmasto ledger anchor`, ideally with a key and a witness.")
    parts = ["an edit of the ledger that leaves its anchors alone"]
    if public_key is not None:      # with a public key, an unsigned or wrongly signed anchor is itself a problem
        parts.append("forged anchors: a rewrite that re-anchors without the private key")
    elif signed:
        parts.append(f"forged anchors, once checked with the public key (--public-key or {PUBLIC_ENV})")
    if witnesses:
        parts.append("a rewrite of everything on this machine, removed anchors included, as long as the witness is "
                     "out of its reach")
    else:
        parts.append("not: anchors removed together with a rewrite (only a witness off this machine catches that)")
    return "Detects: " + "; ".join(parts) + "."


def due(store: Any, record: dict[str, Any]) -> bool:
    """Whether the ledger's growth calls for an automatic anchor: only when a key or a witness is configured, never
    inside an all-or-nothing change (kernel/journal.py may still cut its records back out, and a witness cannot be
    cut back), and once ``RIHMASTO_ANCHOR_EVERY`` records have been added since the last anchor, so an anchor put off
    by a change is made at the next append after it."""
    if not (env_key() or env_witnesses()):
        return False
    from kernel import journal
    if journal._kept() is not None:
        return False
    every = _every()
    good = [a for a in anchors(store) if isinstance(a, dict)]
    last = good[-1].get("seq", -1) if good else -1
    return int(record.get("seq", 0)) - int(last if isinstance(last, int) else -1) >= every


def auto(store: Any, record: dict[str, Any]) -> None:
    """Called after each append: anchor when due. A failed automatic anchor never fails the write that triggered
    it; it is said on stderr and the next due append tries again."""
    if not due(store, record):
        return
    try:
        done = anchor(store, key=env_key(), witnesses=env_witnesses())
        for f in done.get("witness_failed", []):
            sys.stderr.write(f"rihmasto: the ledger anchor could not reach witness {f['witness']}: {f['why']}\n")
    except Exception as exc:  # noqa: BLE001  an anchor never fails the write that triggered it; said, retried
        sys.stderr.write(f"rihmasto: the automatic ledger anchor failed: {exc}\n")


__all__ = ["anchor", "anchors", "anchors_path", "auto", "check", "due", "witness_file"]
