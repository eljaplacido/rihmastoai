"""Where the DEO signing key lives (FR-DEO1): named by the environment, never stored in Rihmasto's home.

``RIHMA_DEO_KEY_FILE`` names an Ed25519 private key PEM file (made with ``openssl genpkey -algorithm ED25519``, or
``rihmasto deo keygen``); its public half sits beside it as ``<name>.pub`` (or ``RIHMA_DEO_PUB_FILE``). When it is set
and openssl is here, every DEO export is signed; otherwise the export says the signature is not measured, never that it
failed. The key's content is never read into a record, a reply or the ledger: only whether it is set and its file name.
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any

ENV, PUB_ENV = "RIHMA_DEO_KEY_FILE", "RIHMA_DEO_PUB_FILE"


def key_file() -> Path | None:
    raw = os.environ.get(ENV, "").strip()
    return Path(raw) if raw and Path(raw).is_file() else None


def pub_file() -> Path | None:
    raw = os.environ.get(PUB_ENV, "").strip()
    if raw:
        return Path(raw) if Path(raw).is_file() else None
    key = key_file()
    pub = key.with_name(key.name + ".pub") if key else None
    return pub if pub and pub.is_file() else None


def state() -> dict[str, Any]:
    """Whether DEO exports are signed here, and how to make them so (platform-wide: one key per Rihmasto)."""
    from kernel import pack_sign

    key, pub = key_file(), pub_file()
    openssl = bool(pack_sign.openssl_path())
    if key and openssl:
        said = f"Signed with the key {ENV} names; commit its public half ({pub.name if pub else 'missing'}) as " \
               ".rihmasto/deo.pub"
    elif not openssl:
        said = "Not signed: openssl is not installed here, so the signature is not measured"
    else:
        said = f"Not signed: set {ENV} to an Ed25519 private key file (rihmasto deo keygen makes one)"
    return {"signed": bool(key and openssl), "env": ENV, "openssl": openssl, "has_pub": bool(pub),
            "scope": "platform", "said": said}


def keygen(where: Path) -> dict[str, Any]:
    """Make a new key pair at ``where`` (refused when a key is already there); says the variable to set."""
    from kernel import pack_sign

    where = Path(where)
    pack_sign.generate_keypair(where, where.with_name(where.name + ".pub"))
    return {"key": str(where), "pub": str(where.with_name(where.name + ".pub")),
            "said": f"Set {ENV}={where} where Rihmasto runs, then export the DEO again: it is signed."}


__all__ = ["ENV", "PUB_ENV", "key_file", "keygen", "pub_file", "state"]
