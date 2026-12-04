"""A dependency audit (FR-CHK1): known vulnerabilities in the project's dependencies, by the tools that know.

Each ecosystem the workspace holds is audited by its own tool when it is installed: ``pip-audit`` for Python
requirements (``requirements*.txt``, else the project in ``pyproject.toml``), ``npm audit`` for a
``package-lock.json``, ``cargo audit`` for a ``Cargo.lock``; ``osv-scanner`` audits any lockfile when it is
installed and the ecosystem's own tool is not. Each package folder is audited in its own folder: the repository's
root and every folder up to three levels down that holds a manifest (a monorepo's backend, game server, tools),
never installed packages or build output (FR-HLT1). Rihmasto installs nothing. An ecosystem with no tool here is
not measured, and says which tool would measure it; so is a run whose output cannot be read.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from pathlib import Path
from typing import Any

from kernel.checks import Check, Ctx, not_measured, result
from kernel.checks.tools import first_found, json_of, run_tool
from kernel.verdicts import combine_verdicts


def _count_pip(doc: Any) -> int | None:
    deps = doc.get("dependencies") if isinstance(doc, dict) else doc
    if not isinstance(deps, list):
        return None
    return sum(len(d.get("vulns") or []) for d in deps if isinstance(d, dict))


def _count_npm(doc: Any) -> int | None:
    meta = ((doc or {}).get("metadata") or {}).get("vulnerabilities") if isinstance(doc, dict) else None
    if isinstance(meta, dict):
        return sum(int(v) for k, v in meta.items() if k != "total" and isinstance(v, int))
    return None


def _count_cargo(doc: Any) -> int | None:
    vulns = (doc or {}).get("vulnerabilities") if isinstance(doc, dict) else None
    return int(vulns.get("count", 0)) if isinstance(vulns, dict) else None


def _count_osv(doc: Any) -> int | None:
    results = (doc or {}).get("results") if isinstance(doc, dict) else None
    if not isinstance(results, list):
        return None
    return sum(len(p.get("vulnerabilities") or []) for r in results if isinstance(r, dict)
               for p in r.get("packages") or [] if isinstance(p, dict))


def _python_args(root: Path) -> list[str] | None:
    reqs = sorted(p.name for p in root.glob("requirements*.txt"))
    if reqs:
        return [w for r in reqs for w in ("-r", r)]
    return ["."] if (root / "pyproject.toml").is_file() else None


def _ecosystems(root: Path) -> list[tuple[str, list[str], str, Any]]:
    """(ecosystem, its tool's argv, the tool's name, how to count its findings) for what the workspace holds."""
    found = []
    py = _python_args(root)
    if py is not None:
        found.append(("python", ["pip-audit", "--format", "json", "--progress-spinner", "off", *py], "pip-audit",
                      _count_pip))
    if (root / "package-lock.json").is_file():
        found.append(("node", ["npm", "audit", "--json"], "npm", _count_npm))
    if (root / "Cargo.lock").is_file():
        found.append(("rust", ["cargo", "audit", "--json"], "cargo-audit", _count_cargo))
    return found


def _audit(ctx: Ctx, eco: str, argv: list[str], tool: str, count: Any, cwd: str = "") -> dict[str, Any]:
    where = f"{eco} in {cwd}" if cwd else eco
    if tool == "cargo-audit" and not ctx.which("cargo-audit"):
        tool = ""
    if not tool or not ctx.which(argv[0]):
        if ctx.which("osv-scanner"):
            argv, tool, count = ["osv-scanner", "--format", "json", "-r", "."], "osv-scanner", _count_osv
        else:
            return not_measured(f"{where}: {argv[0] if eco != 'rust' else 'cargo-audit'} (or osv-scanner) is not "
                                "installed; Rihmasto installs nothing", cause="tool_missing")
    ran = run_tool(ctx, argv, cwd=cwd)
    if ran.code is None:
        return not_measured(f"{where}: {ran.why}")
    n = count(json_of(ran.out))
    if n is None:
        return not_measured(f"{where}: {tool} exited {ran.code} with output that could not be read", ran.tail(3))
    line = f"{where}: {tool} found {n} known vulnerabilit{'y' if n == 1 else 'ies'}"
    return result("failed" if n else "passed", line, [line])


# Folders a package's manifest is never looked for in: installed packages, build output, archives.
NOT_PACKAGES = frozenset((".git", "node_modules", ".venv", "venv", "env", "output", "outputs", "archive", "dist",
                          "build", "target", "__pycache__", "site-packages", ".tox", "vendor"))
DEPTH = 3
# The file names the audit reads in a package folder (_ecosystems, _python_args), and a root lockfile osv-scanner
# reads: by name alone, whether the audit can measure a project whose code is not checked out here (recommend.py).
MANIFESTS = re.compile(r"^(?:requirements[^/]*\.txt|pyproject\.toml|package-lock\.json|Cargo\.lock)$")
ROOT_LOCK = re.compile(r"^[^/]+\.lock$")


def lists_packages(names: Iterable[str]) -> bool:
    """Whether a repository's file paths hold what the audit reads: a manifest or lockfile in a package folder up to
    DEPTH levels down (never installed packages or build output), or a lockfile at the root."""
    for name in names:
        parts = name.split("/")
        if ROOT_LOCK.match(name):
            return True
        if (len(parts) - 1 <= DEPTH and MANIFESTS.match(parts[-1])
                and not any(d in NOT_PACKAGES or d.startswith(".") for d in parts[:-1])):
            return True
    return False


def packages(root: Path, depth: int = DEPTH) -> list[str]:
    """The folders that hold a package's own manifest or lockfile: the repository's root first, then each package
    folder up to ``depth`` levels down (a monorepo's backend, its game server, its tools), as relative paths."""
    out = [""] if _ecosystems(root) else []
    level = [root]
    for _ in range(depth):
        nxt = []
        for folder in level:
            try:
                subs = sorted(p for p in folder.iterdir() if p.is_dir() and p.name not in NOT_PACKAGES
                              and not p.name.startswith("."))
            except OSError:
                continue
            for sub in subs:
                if _ecosystems(sub):
                    out.append(sub.relative_to(root).as_posix())
                nxt.append(sub)
        level = nxt[:500]
    return out[:20]


def dependencies(ctx: Ctx) -> dict[str, Any]:
    root, _ = ctx.workspace()
    folders = packages(Path(root))
    ecos = [(*eco, cwd) for cwd in folders for eco in _ecosystems(Path(root) / cwd)]
    if not ecos and first_found(ctx, "osv-scanner") and any(Path(root).glob("*.lock")):
        ecos = [("lockfiles", ["osv-scanner", "--format", "json", "-r", "."], "osv-scanner", _count_osv, "")]
    if not ecos:
        return not_measured(f"no dependency manifest or lockfile was found in the repository or its package folders "
                            f"(up to {DEPTH} levels down: requirements*.txt, pyproject.toml, package-lock.json, "
                            "Cargo.lock)", cause="deps_no_manifest")
    return _combined([_audit(ctx, *eco) for eco in ecos], {"packages": [cwd or "." for cwd in folders]})


def _combined(parts: list[dict[str, Any]], seen: dict[str, Any]) -> dict[str, Any]:
    """Every package's audit as one result, with the cause of the first that could not measure."""
    verdict = combine_verdicts([p["verdict"] for p in parts])
    summary = "; ".join(p["summary"].removeprefix("not measured: ") for p in parts)
    evidence = [e for p in parts for e in (p["evidence"] or [p["summary"]])]
    if verdict == "not measured":
        cause = next((p["cause"] for p in parts if p.get("cause")), None)
        return not_measured(summary, evidence, **seen, **({"cause": cause} if cause else {}))
    return result(verdict, summary, evidence, **seen, **({"cause": "deps_vulnerable"} if verdict == "failed" else {}))


CHECKS = (Check("dependencies", "Dependency audit", "known vulnerabilities in the dependencies: pip-audit, npm audit, "
                "cargo audit or osv-scanner, when installed", dependencies, options=("timeout",), every="1d"),)
