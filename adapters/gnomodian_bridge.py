"""Optional, zero-dependency bridge between Rihmasto AI and Gnomodian Anchor.

Strict zero-lock-in contract (D-0030):
- Rihmasto AI runs 100% standalone without Gnomodian.
- Gnomodian runs 100% standalone without Rihmasto AI.
- When an organization connects both, they exchange strictly metadata-only
  HMAC-SHA256-signed webhook events and HITL decision receipts over HTTP.
  Any payload containing raw source code, prompts, diffs, or API keys is
  refused immediately.
"""

from __future__ import annotations

import hashlib
import hmac
import json
from datetime import datetime, timezone
from typing import Any

SUPPORTED_EVENTS = frozenset({
    "decision.escalated_hitl",
    "policy.blocked",
    "surface.paper_only",
    "witness.tamper_detected",
})

FORBIDDEN_CONTENT_KEYS = frozenset({
    "source",
    "source_code",
    "diff",
    "patch",
    "prompt",
    "messages",
    "completion",
    "file_content",
    "api_key",
    "secret",
    "raw_trail",
})

VALID_VERDICTS = frozenset({
    "approved",
    "rejected",
    "staged_remediation",
    "accepted_risk_ttl",
    "needs_info",
})


def sign_gnomodian_payload(raw_body: bytes, secret: str) -> str:
    """Return `sha256=<hex>` HMAC-SHA256 signature matching Gnomodian event sinks."""
    mac = hmac.new(secret.encode("utf-8"), raw_body, hashlib.sha256).hexdigest()
    return f"sha256={mac}"


def verify_gnomodian_webhook(raw_body: bytes, signature_header: str | None, secret: str) -> bool:
    """Constant-time verification of Gnomodian's `X-Gnomodian-Signature` header."""
    if not signature_header or not secret:
        return False
    provided = signature_header.strip()
    if not provided.startswith("sha256="):
        return False
    expected = sign_gnomodian_payload(raw_body, secret)
    return hmac.compare_digest(provided, expected)


def _find_forbidden_key(obj: Any, prefix: str = "") -> str | None:
    if isinstance(obj, dict):
        for k, v in obj.items():
            key_l = str(k).lower()
            full = f"{prefix}.{k}" if prefix else str(k)
            if key_l in FORBIDDEN_CONTENT_KEYS:
                return full
            nested = _find_forbidden_key(v, full)
            if nested is not None:
                return nested
    elif isinstance(obj, list):
        for idx, item in enumerate(obj):
            nested = _find_forbidden_key(item, f"{prefix}[{idx}]")
            if nested is not None:
                return nested
    return None


def _first_text(mapping: dict[str, Any], *keys: str, default: str = "") -> str:
    for k in keys:
        val = mapping.get(k)
        if val:
            return str(val).strip()
    return default


def _normalize_severity(raw_severity: Any, event_type: str) -> str:
    default = "high" if ("blocked" in event_type or "tamper" in event_type) else "medium"
    sev = str(raw_severity or default).lower()
    return sev if sev in ("critical", "high", "medium", "low") else "medium"


def _opt_str(val: Any) -> str | None:
    return str(val) if val else None


def ingest_gnomodian_escalation(payload: dict[str, Any]) -> dict[str, Any]:
    """Normalize a metadata-only Gnomodian webhook into a Rihmasto decision signal.

    Raises ValueError if the event type is unsupported or if forbidden raw content
    fields (source code, prompts, diffs, secrets) are present.
    """
    forbidden = _find_forbidden_key(payload)
    if forbidden is not None:
        raise ValueError(f"refused Gnomodian payload containing forbidden content key: {forbidden}")

    event_type = _first_text(payload, "event", "type")
    if event_type not in SUPPORTED_EVENTS:
        raise ValueError(f"unsupported Gnomodian event type: {event_type!r}")

    data = payload["data"] if isinstance(payload.get("data"), dict) else payload
    org = (_first_text(data, "org") or _first_text(payload, "org")).lower()
    if not org:
        raise ValueError("missing required field: org")

    return {
        "source": "gnomodian",
        "event": event_type,
        "org": org,
        "decision_id": _first_text(data, "decision_id", "id") or None,
        "target_id": _first_text(data, "target_id", "repo", "decision_id", default="unknown"),
        "severity": _normalize_severity(data.get("severity"), event_type),
        "rationale": _first_text(data, "rationale", "summary", default=event_type)[:400],
        "surface_hash": _opt_str(data.get("surface_hash")),
        "decision_sha256": _opt_str(data.get("decision_sha256")),
        "received_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
        "metadata_only": True,
    }


def build_gnomodian_decision_receipt(
    *,
    org: str,
    decision_id: str,
    verdict: str,
    actor: str,
    rationale: str,
    surface_hash: str | None = None,
    secret: str | None = None,
) -> dict[str, Any]:
    """Build a metadata-only HITL resolution receipt ready to POST to Gnomodian."""
    v = verdict.strip().lower()
    if v not in VALID_VERDICTS:
        raise ValueError(f"invalid verdict: {verdict!r}")
    org_clean = org.strip().lower()
    did = decision_id.strip()
    if not org_clean or not did:
        raise ValueError("org and decision_id are required")

    body: dict[str, Any] = {
        "schema": "rihmasto.gnomodian_receipt/1",
        "org": org_clean,
        "decision_id": did,
        "verdict": v,
        "actor": actor.strip() or "rihmasto-hitl",
        "rationale": rationale.strip()[:400],
        "surface_hash": surface_hash.strip() if surface_hash else None,
        "resolved_at": datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"),
    }
    raw = json.dumps(body, sort_keys=True, separators=(",", ":")).encode("utf-8")
    body["receipt_sha256"] = hashlib.sha256(raw).hexdigest()
    if secret:
        body["signature"] = sign_gnomodian_payload(raw, secret)
    return body
