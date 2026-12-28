---
id: D-0030
kind: compatibility & integration boundary
proposed_by: operator session (Antigravity)
proposed_on: 2026-12-28
status: proposed
---

# Gnomon v0.6.23+ Posture Compatibility and Zero-Lock-In Gnomodian Bridge

## Context

`D-0003` pinned early GPU-box verification against `gnomon/0.6.5+fb458ea5`. Since then,
three-machine field audits across 88+ repositories highlighted concrete adoption signals:

1. **Configured-on-paper surfaces**: `.gnomon/` directories committed with `audit.enabled = false`
   or missing `[verify]`.
2. **Developer friction cliff**: `gate = "on_write"` without `readonly_bash = "allow"` blocks
   harmless read-only shell commands and drives teams to disable the guard.
3. **Granular engine synergy (v0.6.23+)**: `ETP v1` session release headers, prefix-isolated
   `[context.side_ops]`, and 5-tier conformal audit routing (`T0->T4`).

## Decision

1. **Advance compatibility target to Gnomon v0.6.23+**: `adapters/gnomon_ingest.py` adds
   stdlib `inspect_gnomon_surface_posture(repo_root)` to detect `paper_only_surface`,
   `friction_risk_readonly_bash`, `side_ops_enabled`, and `adoption_stage` (0–5) without
   reading source code, prompts, or secrets.
2. **Keep strict 3-Ring zero mutual lock-in**:
   - **Ring 1 (Gnomodian)** runs standalone as an enterprise control plane & RFC 3161 witness.
   - **Ring 2 (Gnomon Open Core)** runs standalone as a local deterministic runtime & guard.
   - **Ring 3 (Rihmasto AI)** runs standalone as HITL decision, spec, and deployment middleware.
3. **Opt-in signed webhook bridge (`adapters/gnomodian_bridge.py`)**: Organizations that run
   both Rihmasto and Gnomodian exchange strictly metadata-only HMAC-SHA256 webhook events
   (`decision.escalated_hitl`, `policy.blocked`, `surface.paper_only`, `witness.tamper_detected`)
   and signed `rihmasto.gnomodian_receipt/1` resolution receipts. Any payload containing raw
   source code, prompts, diffs, or credentials is refused.
