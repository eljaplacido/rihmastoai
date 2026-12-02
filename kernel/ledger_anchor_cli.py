"""`rihmasto ledger`: anchor a project's ledger head, check it against its anchors and witnesses, and make the key
pair that signs anchors (FR-L3, kernel/ledger_anchor.py)."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel import ledger_anchor, pack_sign


def add_parsers(sub: Any) -> None:
    lg = sub.add_parser("ledger", help="anchor and check a project's ledger head (FR-L3)").add_subparsers(
        dest="sub", required=True)
    a = lg.add_parser("anchor", help="anchor the ledger's head: signed with --key, copied to each --witness")
    a.add_argument("pid")
    a.add_argument("--key", help=f"the Ed25519 private key file (default: ${ledger_anchor.KEY_ENV})")
    a.add_argument("--witness", action="append", help=f"a folder outside this machine's reach "
                                                       f"(default: ${ledger_anchor.WITNESS_ENV})")
    c = lg.add_parser("check", help="check the ledger against its anchors and witnesses, and say what that detects")
    c.add_argument("pid")
    c.add_argument("--public-key", help=f"the public key that verifies signed anchors "
                                        f"(default: ${ledger_anchor.PUBLIC_ENV})")
    c.add_argument("--witness", action="append")
    k = lg.add_parser("keygen", help="make an Ed25519 key pair for signing anchors (needs openssl)")
    k.add_argument("private")
    k.add_argument("public")


def _anchor(f: Any, a: Any) -> dict[str, Any]:
    key = Path(a.key) if a.key else ledger_anchor.env_key()
    witnesses = [Path(w) for w in a.witness] if a.witness else ledger_anchor.env_witnesses()
    return ledger_anchor.anchor(f.project(a.pid).ledger(), key=key, witnesses=witnesses)


def _check(f: Any, a: Any) -> dict[str, Any]:
    pub = Path(a.public_key) if a.public_key else ledger_anchor.env_public_key()
    witnesses = [Path(w) for w in a.witness] if a.witness else ledger_anchor.env_witnesses()
    return ledger_anchor.check(f.project(a.pid).ledger(), public_key=pub, witnesses=witnesses)


COMMANDS: dict[str, Callable[[Any, Any], dict[str, Any]]] = {
    "ledger anchor": _anchor,
    "ledger check": _check,
    "ledger keygen": lambda f, a: pack_sign.generate_keypair(Path(a.private), Path(a.public)) | {
        "next": f"keep {a.private} off this host if you can; set {ledger_anchor.KEY_ENV} to it where anchors are "
                f"written, and {ledger_anchor.PUBLIC_ENV} to {a.public} where they are checked"},
}


def handlers(show: Callable[[Any], Any], say: Any = None) -> dict[str, Callable[[Any, Any], int]]:
    """Each command prints its answer with ``show``; a refusal is one line and exit 2, as `rihmasto dev`."""
    from kernel import devcli

    def run(name: str, fn: Callable[[Any, Any], dict[str, Any]]) -> Callable[[Any, Any], dict[str, Any]]:
        def go(f: Any, a: Any) -> dict[str, Any]:
            try:
                return fn(f, a)
            except (FileExistsError, RuntimeError) as exc:
                raise ValueError(str(exc)) from exc
        return go

    return {name: devcli._run(show, name, run(name, fn)) for name, fn in COMMANDS.items()}
