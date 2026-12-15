"""Gate verifier diffs and prompts (extracted from kernel/gate.py to keep modules <= 500 lines)."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any

from kernel import access_isolation as isolation

MAX_DIFF_CHARS = 12_000
EXCLUDED_PREFIXES = (".gnomon/", ".gnomon-audit/", ".gnomon-sessions/", ".factory-tasks/")


def _is_excluded(rel: str) -> bool:
    folded = rel.replace("\\", "/").casefold()
    while folded.startswith("./"):
        folded = folded[2:]
    return any(folded == p.rstrip("/") or folded.startswith(p) for p in EXCLUDED_PREFIXES)


def _changed_files(repo_dir: Path, rev_spec: str) -> list[str]:
    proc = subprocess.run(
        [*isolation.git(repo_dir), "-c", "core.quotePath=false", "diff", "--name-only", "--no-renames", "-z", rev_spec,
         "--"],
        cwd=repo_dir, capture_output=True, stdin=subprocess.DEVNULL,
    )
    if proc.returncode != 0:
        return []
    paths = [p.decode("utf-8", "replace") for p in proc.stdout.split(b"\0") if p]
    return [p for p in paths if not _is_excluded(p)]


def diff_excerpt(repo_dir: Path | None, base: str, head: str | None = None) -> str:
    """Return a bounded git diff block excluding machine-local audit and gnomon paths."""
    if repo_dir is None:
        return ""
    repo = Path(repo_dir)
    if not (repo / ".git").exists():
        return ""
    rev_spec = f"{base}...{head}" if head else base
    files = _changed_files(repo, rev_spec)
    if not files:
        body = "(no tracked changes outside machine-local directories)"
    else:
        proc = subprocess.run(
            [*isolation.git(repo), "-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff",
             "--no-textconv", "--no-renames", rev_spec, "--", *files],
            cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace", stdin=subprocess.DEVNULL,
        )
        diff = proc.stdout if proc.returncode == 0 else ""
        if len(diff) > MAX_DIFF_CHARS:
            stat = subprocess.run(
                [*isolation.git(repo), "-c", "core.quotePath=false", "diff", "--stat", "--no-color", "--no-renames",
                 rev_spec, "--", *files],
                cwd=repo, capture_output=True, text=True, encoding="utf-8", errors="replace",
                stdin=subprocess.DEVNULL,
            ).stdout
            body = f"{stat.rstrip()}\n\n{diff[:MAX_DIFF_CHARS]}\n[... diff truncated; read the changed files directly for remaining context ...]"
        else:
            body = diff.rstrip() or "(empty diff)"
    return ("\nChanges (`git diff` from base; read files only when surrounding context is needed):\n"
            f"```diff\n{body}\n```\n")


def build_verifier_prompt(contract: dict[str, Any], task_id: str, base: str, visible: list[str], *,
                          repo_dir: Path | None = None, head: str | None = None) -> str:
    """Build the read-only verifier prompt with fixed instructions first and task/diff last (FR-CTX1)."""
    task = next(t for t in contract["tasks"] if t["id"] == task_id)
    crit = {c["id"]: c for r in contract["requirements"] for c in r["acceptance"]}
    reqs = sorted({cid.rsplit("-AC-", 1)[0] for cid in task["criteria"]})
    statements = {r["id"]: r["statement"] for r in contract["requirements"]}
    listing = "\n".join(f"- {cid}: given {crit[cid]['given']}; when {crit[cid]['when']}; then {crit[cid]['then']}"
                        for cid in visible)
    diff = diff_excerpt(repo_dir, base, head)
    return f"""You review a change against the task named at the end. You may read files and run nothing else.
Ignore `.gnomon/`, `.gnomon-audit/`, `.gnomon-sessions/` and `.factory-tasks/`: never read or glob them.

Try to break it. Look for:
- a criterion that is not really met;
- a test that cannot fail, or that checks something other than its name says;
- a crash on ordinary input;
- data that is lost or leaks between requests.

Do not report style. Answer with this JSON in a ```json block:
{{"findings": [{{"criterion": "R-1-AC-1 or null", "in_scope": true, "severity": "high|medium|low",
   "finding": "what breaks", "repro": "how to see it"}}]}}
An empty list means you found nothing.
The change is for task {task_id}. Compare it with the base revision {base} (`git diff {base} -- app tests`).

Requirements:
{chr(10).join(f"- {r}: {statements[r]}" for r in reqs)}

Acceptance criteria the change must meet:
{listing}
{diff}"""


def build_change_verifier_prompt(contract: dict[str, Any], base: str, author: str, *,
                                 repo_dir: Path | None = None, head: str | None = None) -> str:
    """Build the verifier prompt for a workspace change without a named contract task."""
    lines = []
    for r in contract["requirements"]:
        if r.get("provenance") == "withdrawn":
            continue
        lines.append(f"- {r['id']}: {r['statement']}")
        lines += [f"    - {c['id']}: given {c.get('given', '-')}; when {c.get('when', '-')}; then {c['then']}"
                  for c in r["acceptance"] if (c.get("check") or {}).get("kind", "test") == "test"]
    diff = diff_excerpt(repo_dir, base, head)
    return f"""You review a change {author} made in this repository. Compare it with the base revision
{base} (`git diff {base}`). You may read files and run nothing else.
Ignore `.gnomon/`, `.gnomon-audit/`, `.gnomon-sessions/` and `.factory-tasks/`: never read or glob them.

The product's requirements and the criteria its tests check:
{chr(10).join(lines)}

Try to break it. Look for:
- a criterion the change stops meeting;
- a test that cannot fail, or that checks something other than its name says;
- a crash on ordinary input;
- data that is lost or leaks between requests.

Do not report style. Answer with this JSON in a ```json block:
{{"findings": [{{"criterion": "R-1-AC-1 or null", "in_scope": true, "severity": "high|medium|low",
   "finding": "what breaks", "repro": "how to see it"}}]}}
An empty list means you found nothing.
{diff}"""
