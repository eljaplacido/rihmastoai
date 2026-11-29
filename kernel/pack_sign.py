"""Offline-verifiable Ed25519 cryptographic signing for Evidence Packs & DEOs (inspired by Proofpane).

Uses pure stdlib + the host's ``openssl`` CLI (when present) for genuine Ed25519 key generation,
detached signing, and offline verification — zero third-party Python dependencies.
Never stores or logs private key contents; keys stay at the path IT provides.
"""

from __future__ import annotations

import base64
import hashlib
import json
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any


def canonical_bytes(payload: Any) -> bytes:
    """Deterministic UTF-8 canonical JSON representation for hashing and signing."""
    return json.dumps(payload, sort_keys=True, separators=(",", ":"), ensure_ascii=False).encode("utf-8")


def digest(payload: Any) -> str:
    """SHA-256 digest of a payload's canonical JSON form."""
    return "sha256:" + hashlib.sha256(canonical_bytes(payload)).hexdigest()


def openssl_path() -> str | None:
    return shutil.which("openssl")


def generate_keypair(private_path: Path, public_path: Path) -> dict[str, Any]:
    """Generate an Ed25519 PEM keypair via OpenSSL (refuses to overwrite existing private keys)."""
    exe = openssl_path()
    if not exe:
        raise RuntimeError("openssl is not installed on this host: Ed25519 signing is not available")
    priv, pub = Path(private_path), Path(public_path)
    if priv.exists():
        raise FileExistsError(f"private key already exists at {priv}")
    priv.parent.mkdir(parents=True, exist_ok=True)
    pub.parent.mkdir(parents=True, exist_ok=True)
    r1 = subprocess.run([exe, "genpkey", "-algorithm", "ED25519", "-out", str(priv)],
                        capture_output=True, text=True, timeout=10, check=False)
    if r1.returncode != 0:
        raise RuntimeError(f"openssl genpkey failed: {r1.stderr.strip()[:200]}")
    r2 = subprocess.run([exe, "pkey", "-in", str(priv), "-pubout", "-out", str(pub)],
                        capture_output=True, text=True, timeout=10, check=False)
    if r2.returncode != 0:
        raise RuntimeError(f"openssl pkey -pubout failed: {r2.stderr.strip()[:200]}")
    return {"algorithm": "ed25519", "private_key": str(priv), "public_key": str(pub)}


def sign(payload: Any, private_path: Path) -> dict[str, Any]:
    """Sign a canonical JSON payload with an Ed25519 private key PEM file."""
    exe = openssl_path()
    if not exe:
        raise RuntimeError("openssl is not installed on this host")
    raw = canonical_bytes(payload)
    dig = "sha256:" + hashlib.sha256(raw).hexdigest()
    with tempfile.TemporaryDirectory() as td:
        in_f, sig_f = Path(td) / "payload.json", Path(td) / "payload.sig"
        in_f.write_bytes(raw)
        done = subprocess.run(
            [exe, "pkeyutl", "-sign", "-inkey", str(private_path), "-rawin", "-in", str(in_f), "-out", str(sig_f)],
            capture_output=True, text=True, timeout=10, check=False,
        )
        if done.returncode != 0:
            raise RuntimeError(f"openssl sign failed: {done.stderr.strip()[:200]}")
        sig_b64 = base64.b64encode(sig_f.read_bytes()).decode("ascii")
    return {"algorithm": "ed25519", "digest": dig, "signature_b64": sig_b64}


def verify(payload: Any, bundle: dict[str, Any], public_path: Path) -> dict[str, Any]:
    """Verify a payload's canonical SHA-256 digest and detached Ed25519 signature offline."""
    raw = canonical_bytes(payload)
    actual = "sha256:" + hashlib.sha256(raw).hexdigest()
    dig_ok = actual == str(bundle.get("digest") or "")
    exe = openssl_path()
    if not exe:
        return {"valid": False, "digest_ok": dig_ok, "signature_ok": False,
                "reason": "openssl is not installed on this host"}
    try:
        sig_bytes = base64.b64decode(str(bundle.get("signature_b64") or ""), validate=True)
    except (ValueError, TypeError):
        return {"valid": False, "digest_ok": dig_ok, "signature_ok": False, "reason": "invalid base64 signature"}
    with tempfile.TemporaryDirectory() as td:
        in_f, sig_f = Path(td) / "payload.json", Path(td) / "payload.sig"
        in_f.write_bytes(raw)
        sig_f.write_bytes(sig_bytes)
        done = subprocess.run(
            [exe, "pkeyutl", "-verify", "-pubin", "-inkey", str(public_path),
             "-rawin", "-in", str(in_f), "-sigfile", str(sig_f)],
            capture_output=True, text=True, timeout=10, check=False,
        )
    sig_ok = done.returncode == 0
    reason = "verified offline" if (dig_ok and sig_ok) else (done.stderr.strip()[:160] or "verification failed")
    return {"valid": bool(dig_ok and sig_ok), "algorithm": "ed25519",
            "digest_ok": dig_ok, "signature_ok": sig_ok, "reason": reason}


__all__ = ["canonical_bytes", "digest", "generate_keypair", "openssl_path", "sign", "verify"]
