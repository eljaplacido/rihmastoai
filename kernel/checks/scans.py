"""The scans Rihmasto already has, as checks (FR-CHK1): its secret scan, the repo gate on an attached
repository's latest commits, and its own security gate over the project's scans."""

from __future__ import annotations

from pathlib import Path
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result, scan_coverage

SKIP = ("node_modules/**", ".venv/**", "venv/**", "dist/**", "build/**", ".gnomon*/**")


COVERED = scan_coverage.THRESHOLD     # a scan that read this share of the files gives a verdict, naming the skipped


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

    found, hits, covers = _scan_roots(ctx)
    cover = _together(covers)
    reason = cover.reason if cover else "no layer"
    covered = scan_coverage.of(cover) if cover is not None and cover.gaps else {}   # every file skipped (FR-SCV1)
    sh.keep(ctx.project, hits, coverage=covered)
    marked = sh.with_marks(ctx.project, hits)
    t = sh.tally(marked)
    measured = cover is not None and cover.applicable and cover.state == "measured"
    partial = bool(covered) and covered["share"] >= COVERED and not measured
    data = {"findings": len(found), "judged": t, "repo": _repo(ctx), **({"coverage": covered} if covered else {}),
            **({"parts": [label for label, _ in covers[1:]]} if len(covers) > 1 else {})}
    scope = f" ({covered['checked']} of {covered['of']} files checked)" if partial else ""
    from kernel.checks import secret_exclude  # what a person left out, with who and why (FR-HLT2)

    left = secret_exclude.evidence(ctx.project)
    return _said(t, _lead(marked) + scan_coverage.evidence(covered) + left, scope, data, found=bool(found),
                 measured=measured or partial, reason=reason)


def _scan_roots(ctx: Ctx) -> tuple[list[Any], list[dict[str, Any]], list[tuple[str, Any]]]:
    """The secret rules over the workspace and every part on this machine, as Scan reads them: the findings, the
    hits judged (a part's file named with its part) and each folder's coverage."""
    from kernel.checks import secret_exclude
    from kernel.checks import secret_hits as sh
    from kernel.redteam import static

    found, hits, covers = [], [], []
    left_out = [*SKIP, *(ctx.config.get("exclude") or []), *secret_exclude.paths(ctx.project)]
    for label, root in roots(ctx):
        report = static.scan([root], root=root, exclude=left_out)
        mine = [f for f in report.findings if f.layer == "secrets"]
        found += mine
        hits += [h | ({"file": f"{label}: {h['file']}", "part": label} if label else {})
                 for h in sh.judge(ctx.project, root, mine)]
        covers.append((label, next((c for c in report.coverage if c.layer == "secrets"), None)))
    return found, hits, covers


def roots(ctx: Ctx) -> list[tuple[str, Path]]:
    """The folders a file check reads: the project's workspace ("") and each part on this machine, by its label
    (kernel/project_parts.py). A part that is not here is left out, and the check's evidence says so."""
    from kernel import project_parts

    root, _ = ctx.workspace()
    out = [("", Path(root))]
    for part in project_parts.parts(ctx.project):
        path = Path(str(part["path"]))
        if path.is_dir():
            out.append((str(part.get("label") or path.name), path))
    return out


def _together(covers: list[tuple[str, Any]]) -> Any:
    """One coverage for every folder scanned: its files summed, each gap named with its part."""
    from kernel.redteam.report import Coverage

    got = [(label, c) for label, c in covers if c is not None and c.applicable]
    if len(covers) == 1 or not got:
        return covers[0][1] if len(covers) == 1 else None
    files = sum(c.files for _, c in got)
    gaps = [f"{label + ': ' if label else ''}{g}" for label, c in got for g in c.gaps]
    where = f"the main folder and {len(covers) - 1} part(s)"
    if not gaps:
        return Coverage("secrets", "measured", f"{files} files read and checked across {where}", files)
    state = "not measured" if len(gaps) >= files else "partial"
    return Coverage("secrets", state, f"{files - len(gaps)} of {files} files checked across {where}; not checked: "
                    + "; ".join(gaps[:3]) + (f" and {len(gaps) - 3} more" if len(gaps) > 3 else ""), files, gaps)


def _lead(marked: list[dict[str, Any]]) -> list[str]:
    """The evidence lines, the ones to look at first: each real or look value once, with the copies that repeat it
    (kernel/checks/secret_hits.py ``groups``), then each hit judged not secret."""
    from kernel.checks import secret_hits as sh

    def line(h: dict[str, Any], tail: str = "") -> str:
        return f"{h['file']}:{h['line']}: {h['rule']} {sh.REALNESS_WORDS[sh.realness(h)]}: {h['reason']}{tail}"

    out = []
    for g in sh.groups(marked, limit=sh.MAX_HITS):
        more = [f for f in g["files"] if f != g["file"]]
        out.append(line(g["hits"][0], f" ({len(more)} more cop{'ies' if len(more) != 1 else 'y'}: "
                                      + ", ".join(more[:5]) + (", ..." if len(more) > 5 else "") + ")" if more else ""))
    return out + [line(h) for h in marked if sh.realness(h) == "noise"]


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
                  ([f"secret rules over the workspace: {reason}"] if reason else []) + lead, **data)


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
