"""Portable Decision Evidence Object (DEO v1) and GitHub PR merge-gate workflow (inspired by ProvenanceCode).

Exports a compact, verifiable JSON Decision Evidence Object capturing who approved what, which judgement
lenses & N-of-M quorum rules held, path-guard status, ledger head hash, and optional Ed25519 signature —
plus a copyable GitHub Actions PR workflow that blocks merges when Rihmasto's gate or DEO is missing.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel import decision_holds, judgement, pack_sign, path_guard, quorum
from kernel.canon import Canon


def _decision_entry(project: Any, card: dict[str, Any]) -> dict[str, Any]:
    d = card.get("decision") or {}
    cid = str(card.get("id") or "")
    q = quorum.status(project, cid) if cid else {}
    return {
        "card": cid, "kind": card.get("kind"), "title": str(card.get("title") or "")[:140],
        "verdict": d.get("verdict"), "person": d.get("person"), "persona": d.get("persona"),
        "at": d.get("at"), "reason": str(d.get("reason") or "")[:240],
        "lenses_covered": q.get("lenses_covered") or [],
        "quorum_satisfied": decision_holds.satisfied(project, card) if cid else True,   # the decider counted (QRM1)
    }


def _head_commit(project: Any) -> str | None:
    """Resolve the local git repository's HEAD commit SHA (or mirror revision), or None when none is here."""
    from kernel import project_origin
    from kernel.material_git import git as git_read

    for folder in project_origin.folders(project):
        if not folder.get("here") or folder.get("kind") != "git":
            continue
        out = git_read(Path(folder["path"]), "rev-parse", "HEAD", timeout=5)
        if out and out.strip():
            return out.strip()
    mir = project_origin.mirror(project)
    return str(mir["rev"]) if mir and mir.get("rev") else None


def export_deo(factory: Any, project: Any, *, commit: str | None = None,
               sign_key: Path | None = None) -> dict[str, Any]:
    """Build a portable rihmasto.deo.v1 Decision Evidence Object (optionally Ed25519-signed)."""
    canon = Canon(project)
    decided = canon.cards(state="decided")[-10:]
    contract = project.read("contract.json", None) or {}
    ledger = project.ledger()
    head = ledger.head() if hasattr(ledger, "head") else None
    body: dict[str, Any] = {
        "schema": "rihmasto.deo.v1",
        "generated_at": factory.clock.stamp(),
        "project": project.pid,
        "title": project.meta.get("title") or project.pid,
        "commit": commit or (project.meta.get("adopted") or {}).get("revision") or _head_commit(project) or "HEAD",
        "contract_revision": contract.get("revision"),
        "ledger_head": head,
        "quorum_policy": quorum.policy(project),
        "path_guard_policy": path_guard.policy(project),
        "judgement_quality": judgement.quality_metrics(factory, project),
        "decisions": [_decision_entry(project, c) for c in decided],
    }
    dig = pack_sign.digest(body)
    from kernel import deo_keys

    sign_key = sign_key if sign_key is not None else (deo_keys.key_file() if pack_sign.openssl_path() else None)
    signature = pack_sign.sign(body, sign_key) if sign_key is not None else None
    pub = deo_keys.pub_file()
    try:
        pub_text = pub.read_text(encoding="utf-8") if pub else None
    except OSError:
        pub_text = None
    return {"deo": body, "digest": dig, "signature": signature, "signing": deo_keys.state(),
            "pub": pub_text, "ed25519_available": bool(pack_sign.openssl_path()), "verifier": verifier_source(),
            "verify_command": f"python3 .rihmasto/verify_deo.py --project {project.pid}"}


def verifier_source() -> str:
    """The standalone verifier (kernel/deo_verify.py) to commit as .rihmasto/verify_deo.py (FR-DEO1)."""
    return Path(__file__).with_name("deo_verify.py").read_text(encoding="utf-8")


def github_workflow_yaml(project: Any) -> str:
    """Ready-to-paste GitHub Actions PR merge-gate enforcing Rihmasto repo gate + Decision Evidence Object."""
    pid = project.pid
    return (
        "# Copy to .github/workflows/rihmasto-deo-gate.yml to enforce human decisions & gate on PRs.\n"
        "name: Rihmasto Decision & Gate Check\n\n"
        "on:\n"
        "  pull_request:\n"
        "    branches: [main]\n\n"
        "jobs:\n"
        "  rihmasto-gate:\n"
        "    runs-on: ubuntu-latest\n"
        "    steps:\n"
        "      - uses: actions/checkout@v4\n"
        "        with:\n"
        "          fetch-depth: 0\n"
        "      - uses: actions/setup-python@v5\n"
        "        with:\n"
        "          python-version: '3.12'\n"
        "      - name: Verify Decision Evidence Object (DEO)\n"
        "        run: |\n"
        "          if [ ! -f .rihmasto/deo.json ]; then\n"
        "            echo 'Missing .rihmasto/deo.json: export it from Rihmasto (Releases, Export DEO)'\n"
        "            exit 1\n"
        "          fi\n"
        "          python3 .rihmasto/verify_deo.py --project " + pid + " \\\n"
        "            --base origin/${{ github.base_ref }} --head ${{ github.event.pull_request.head.sha }}\n"
    )


__all__ = ["export_deo", "github_workflow_yaml", "verifier_source"]
