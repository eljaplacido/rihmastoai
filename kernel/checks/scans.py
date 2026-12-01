"""The scans Rihmasto already has, as checks (FR-CHK1): its secret scan, the repo gate on an attached
repository's latest commits, and its own security gate over the project's scans."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result

SKIP = ("node_modules/**", ".venv/**", "venv/**", "dist/**", "build/**", ".gnomon*/**")


COVERED = 0.95     # a scan that checked this share of the files gives a verdict, naming the files it skipped


def _repo(ctx: Ctx) -> str | None:
    """The GitHub repository behind the project, kept on the result so projects that share one group (FR-HLT1)."""
    from kernel.checks.repo_of import repo_of

    try:
        return repo_of(ctx.project).get("slug")
    except (OSError, ValueError, KeyError):
        return None


def secrets(ctx: Ctx) -> dict[str, Any]:
    """Rihmasto's secret rules (kernel/redteam/secretscan.py) over the workspace, each hit judged by rule and by
    people's marks (kernel/checks/secret_hits.py): it fails only on a hit that is real or needs a look. Every judged
    hit is kept; the evidence is masked."""
    from kernel.checks import secret_hits as sh
    from kernel.redteam import static

    root, _ = ctx.workspace()
    report = static.scan([Path(root)], root=Path(root), exclude=[*SKIP, *(ctx.config.get("exclude") or [])])
    found = [f for f in report.findings if f.layer == "secrets"]
    cover = next((c for c in report.coverage if c.layer == "secrets"), None)
    reason = cover.reason if cover else "no layer"
    covered = sh.coverage_of(reason)
    hits = sh.judge(ctx.project, Path(root), found)
    sh.keep(ctx.project, hits, coverage=covered)
    marked = sh.with_marks(ctx.project, hits)
    t = sh.tally(marked)
    measured = cover is not None and cover.applicable and cover.state == "measured"
    partial = bool(covered) and covered["share"] >= COVERED and not measured
    data = {"findings": len(found), "judged": t, "repo": _repo(ctx), **({"coverage": covered} if covered else {})}
    scope = f" ({covered['checked']} of {covered['of']} files checked)" if partial else ""
    return _said(t, _lead(marked), scope, data, found=bool(found), measured=measured or partial, reason=reason)


def _lead(marked: list[dict[str, Any]]) -> list[str]:
    """The evidence lines: each hit with its realness and reason, the ones to look at first."""
    from kernel.checks import secret_hits as sh

    return [f"{h['file']}:{h['line']}: {h['rule']} {sh.REALNESS_WORDS[sh.realness(h)]}: {h['reason']}"
            for h in sorted(marked, key=lambda h: sh.REALNESS.index(sh.realness(h)))]


def _said(t: dict[str, int], lead: list[str], scope: str, data: dict[str, Any], *, found: bool, measured: bool,
          reason: str) -> dict[str, Any]:
    """The scan's verdict from its judged hits: failed on real or look, else passed, or not measured."""
    from kernel.checks import secret_hits as sh

    if t["real"] or t["look"]:
        cause = "secrets_real" if t["real"] else "secrets_look"
        return result("failed", f"{sh.said(t)}{scope}", lead, cause=cause, **data)
    if not measured:
        return not_measured(f"the secret scan did not measure the workspace ({reason})", lead, cause="scan_partial",
                            **data)
    if found:
        return result("passed", f"{sh.said(t)}{scope}", lead, cause="secrets_noise", **data)
    return result("passed", "no committed secret, credential of a known shape or secret-looking value" + scope,
                  [f"secret rules over the workspace: {reason}"] if reason else [], **data)


def repo_gate(ctx: Ctx) -> dict[str, Any]:
    """The gate (kernel/gate_external.py) on the commits since the last gate, without the model verifier
    unless ``verifier`` is true; recorded as the gate records itself."""
    from kernel import gate_external
    from kernel.attach import AttachRefused

    if not ctx.project.meta.get("attached"):
        return not_measured("the repo gate judges an attached repository; a built project's changes meet the gate "
                            "on every merge already")
    try:
        out = gate_external.gate(ctx.project, person=ctx.person, persona=ctx.persona,
                                 verifier=ctx.config.get("verifier") is True)
    except AttachRefused as exc:
        return not_measured(str(exc))
    lines = [f"{s['name']}: {s['verdict']}" + (f" ({s['detail']})" if s.get("detail") else "") for s in out["signals"]]
    lines += [f"objection: {o}" for o in out["objections"][:5]]
    verdict = out["verdict"] if out["verdict"] in ("passed", "failed") else (
        "failed" if out["verdict"] in ("regressed", "violation") else "not measured")
    summary = f"the gate on {out['base'][:12]}..{out['head'][:12]}: {out['verdict']}"
    if out.get("enforcement"):        # what the stage's enforcement levels said (FR-ENF2)
        lines.insert(0, f"enforcement: {out['enforcement']['says']}")
    if out.get("held"):
        summary += f"; held until {out['held']['card']} is decided"
    return result(verdict, summary if verdict != "not measured" else f"not measured: {summary}", lines,
                  head=out["head"])


def security_gate(ctx: Ctx) -> dict[str, Any]:
    from kernel import security

    out = security.security_gate(ctx.project)
    lines = [f"{b.get('id')}: {b.get('rule') or b.get('title') or ''} ({b.get('level')})" for b in out["blocking"]]
    lines += [f"scan: {s.get('tool')} {s.get('scope') or ''}".strip() for s in out["scans"]][:5]
    verdict = out["verdict"] if out["verdict"] in ("passed", "failed") else "not measured"
    if verdict == "not measured":
        return not_measured(out.get("reason") or "no security scan", lines)
    return result(verdict, out.get("reason") or verdict, lines)


CHECKS = (
    Check("secrets", "Secret scan", "Rihmasto's own secret scan of the workspace: committed secret files, credentials "
          "of a known shape and secret-looking values", secrets, options=("exclude",), every="1d"),
    Check("repo_gate", "Repo gate", "the gate on the latest commits of an attached repository (tests, criteria, "
          "fail-first; the verifier when asked)", repo_gate, options=("verifier",), runs_code=True),
    Check("security_gate", "Security gate", "Rihmasto's own security gate over the project's scans and the risks "
          "people accepted", security_gate, every="1d"),
)
