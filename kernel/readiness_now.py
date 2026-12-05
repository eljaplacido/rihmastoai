"""Readiness now (FR-RDY1-AC-2): the level each of the six areas is at today, read from the project's own records.

Each area is read from the records that already say something about it, each named as evidence with a cockpit link:

- tests: Health's tests check, the test command adoption found (inventory.json), the assessment's tests in CI;
- ci: the assessment's ``cicd.*`` checks, Health's CI check, the CI files where the code lives (project_origin);
- deploy: deploy files where the code lives, followed deployments, the assessment's release pipeline;
- docs: the README adoption read, the licence and security policy and owners in the assessment;
- security: Health's secret scan and dependency check, the assessment's security policy and scan coverage;
- structure: the agent rules adoption read, owners (CODEOWNERS) in the assessment, a contract.

An area nothing has read is ``not measured``, with why: never ``none`` and never 0. ``none`` is said only when a
record was read and showed nothing. Reading only.
"""

from __future__ import annotations

from typing import Any

from kernel.readiness import AREAS, LEVELS

NOT_ASSESSED = "no assessment ran yet (Assessment, Run the assessment)"


def _href(project: Any, view: str, **q: str) -> str:
    from kernel.scorecard import href

    return href(project.pid, view, **q)


def _health(project: Any) -> dict[str, str]:
    """Health's cells by kind of check (kernel/scorecard_checks.py): ok, failing, look, gap, not_measured."""
    try:
        from kernel import scorecard_checks

        return {k: c.state for k, c in scorecard_checks.cells(project).items()}
    except Exception:  # noqa: BLE001 - an unreadable Health record reads as not measured, never as a level
        return {}


def _assessed(project: Any) -> dict[str, str] | None:
    """The latest assessment's verdict per check key, or None when none ran."""
    from kernel import assess

    try:
        record = assess.load(project)
    except (LookupError, OSError, ValueError):
        return None
    out: dict[str, str] = {}
    for c in record.get("checks") or []:
        cid = c.get("key") or c.get("id")
        if cid:
            out[str(cid)] = str(c.get("verdict"))
    return out


def _origin(project: Any) -> dict[str, Any] | None:
    try:
        from kernel import project_origin

        got = project_origin.resolve(project, files=True, sessions=False)
    except Exception:  # noqa: BLE001 - where the code lives cannot be read: not measured
        return None
    readable = any(f.get("here") for f in got.get("folders") or []) or bool((got.get("mirror") or {}).get("rev"))
    return got if readable else None


class Facts:
    """What the records say, read once for the six areas."""

    def __init__(self, project: Any) -> None:
        self.project = project
        self.health = _health(project)
        self.checks = _assessed(project)
        self.inv = project.read("inventory.json", None)
        self.origin = _origin(project)

    def passed(self, check: str) -> bool | None:
        """True or False for a check the assessment judged, None when it did not (or none ran)."""
        if self.checks is None or check not in self.checks:
            return None
        v = self.checks[check]
        return True if v == "passed" else False if v == "failed" else None


def _level(signals: int, steps: tuple[int, int, int] = (1, 2, 3)) -> str:
    """A count of signals as a level: none below the first step."""
    n = sum(1 for s in steps if signals >= s)
    return LEVELS[n]


def _row(level: str | None, why: str, evidence: list[dict[str, str]]) -> dict[str, Any]:
    return {"level": level, "measured": level is not None, "why": why, "evidence": evidence}


def tests(f: Facts) -> dict[str, Any]:
    p, h = f.project, f.health.get("tests")
    ev = [{"label": "Health: tests", "href": _href(p, "checks", explain="tests")}]
    in_ci = f.passed("cicd.tests_in_pipeline")
    if h == "ok":
        return _row("strict" if in_ci else "solid", "Health's tests pass" + (" and run in CI" if in_ci else ""), ev)
    if h in ("failing", "look"):
        return _row("basic", "a test command exists, and Health's tests fail or need a look", ev)
    cmd = (f.inv or {}).get("test_command") or {}
    if cmd.get("detected"):
        return _row("basic", "adoption found a test command; Health has not run it yet",
                    [{"label": "What Rihmasto understood", "href": _href(p, "overview")}])
    if isinstance(f.inv, dict):
        return _row("none", "adoption found no test command in the code", ev)
    return _row(None, "nothing has read its tests yet: no Health tests check and no adoption inventory", ev)


def ci(f: Facts) -> dict[str, Any]:
    p = f.project
    ev = [{"label": "Assessment: CI", "href": _href(p, "assessment")}, {"label": "Health: CI",
                                                                         "href": _href(p, "checks", explain="ci")}]
    pipe = f.passed("cicd.pipeline")
    if pipe is not None:
        if not pipe:
            return _row("none", "the assessment found no CI pipeline", ev)
        strict = bool(f.passed("cicd.required_checks")) and bool(f.passed("cicd.protected_main"))
        solid = bool(f.passed("cicd.tests_in_pipeline"))
        lvl = "strict" if solid and strict else "solid" if solid else "basic"
        return _row(lvl, f"the assessment found a pipeline; tests in it: {'yes' if solid else 'no'}; required checks "
                         f"on main: {'yes' if strict else 'no'}", ev)
    if f.health.get("ci") in ("ok", "failing", "look"):
        return _row("basic", "Health reads its CI runs", ev)
    if f.origin is not None:
        rows = f.origin.get("ci") or []
        return _row("basic" if rows else "none",
                    f"CI files where the code lives: {len(rows)} provider{'s' * (len(rows) != 1)}" if rows
                    else "no CI files where the code lives", ev)
    return _row(None, f"{NOT_ASSESSED}, Health does not read CI and no folder of its code is readable here", ev)


def deploy(f: Facts) -> dict[str, Any]:
    p = f.project
    ev = [{"label": "Releases and destinations", "href": _href(p, "destinations")}]
    followed = 0
    try:
        from kernel import deploy_follow

        followed = len(deploy_follow.listed(p))
    except Exception:  # noqa: BLE001 - nothing followed is read as none followed
        followed = 0
    release = bool(f.passed("cicd.release"))
    files = len((f.origin or {}).get("deploy") or [])
    files_said = "not read" if f.origin is None else str(files)
    if f.origin is None and not followed and not release:
        lead = f"{NOT_ASSESSED}, " if f.checks is None else ""
        return _row(None, f"{lead}no deployment is followed, release pipeline: no, deploy files: not read "
                          "(no folder of its code is readable here)", ev)
    lvl = "strict" if followed and release else "solid" if followed or release else "basic" if files else "none"
    return _row(lvl, f"{followed} followed deployment{'s' * (followed != 1)}, "
                f"release pipeline: {'yes' if release else 'no'}, "
                     f"deploy files: {files_said}", ev)


def _licence(f: Facts) -> bool:
    return any(v == "passed" for k, v in (f.checks or {}).items() if "licen" in k)


def _has_readme(f: Facts) -> bool | None:
    """Whether a README was found (True/False), or None when nothing checked it."""
    doc_check = f.passed("maintenance.docs")
    inv_readme: bool | None = None
    if isinstance(f.inv, dict):
        found = f.inv.get("readme") or {}
        inv_readme = bool(found.get("first_paragraph") or found.get("file"))
    if inv_readme is None and doc_check is None:
        return None
    return bool(inv_readme) or bool(doc_check)


def docs(f: Facts) -> dict[str, Any]:
    p = f.project
    ev = [{"label": "What Rihmasto understood", "href": _href(p, "overview")},
          {"label": "Assessment", "href": _href(p, "assessment")}]
    if f.inv is None and f.checks is None:
        return _row(None, f"{NOT_ASSESSED}, and no adoption inventory read its README", ev)
    readme = _has_readme(f)
    if readme is None:
        return _row(None, "no adoption inventory and no assessment README check ran", ev)
    if not readme:
        return _row("none", "no README was found", ev)
    licence, policy, owners = _licence(f), bool(f.passed("security.policy")), bool(f.passed("maintenance.ownership"))
    n = 1 + int(licence or policy) + int(licence and policy and owners)
    return _row(LEVELS[n], f"README: yes; licence: {'yes' if licence else 'no'}; security policy: "
                           f"{'yes' if policy else 'no'}; owners: {'yes' if owners else 'no'}", ev)


def security(f: Facts) -> dict[str, Any]:
    p = f.project
    ev = [{"label": "Health: secret scan", "href": _href(p, "checks", explain="secrets")},
          {"label": "Assessment", "href": _href(p, "assessment")}]
    secrets, deps = f.health.get("secrets"), f.health.get("dependencies")
    if secrets in ("failing", "look"):
        return _row("none", "the secret scan found what may be a real secret", ev)
    if secrets != "ok":
        return _row(None, "the secret scan has not run clean here yet (Health, secret scan)", ev)
    extra = int(bool(f.passed("security.policy")) and bool(f.passed("security.scan_coverage")))
    lvl = "basic" if deps != "ok" else LEVELS[2 + extra]
    return _row(lvl, f"secret scan clean; dependencies checked: {'yes' if deps == 'ok' else 'no'}", ev)


def structure(f: Facts) -> dict[str, Any]:
    p = f.project
    ev = [{"label": "AI tools and rules", "href": _href(p, "overview")},
          {"label": "Alignment", "href": _href(p, "align")}]
    material = p.read("material.json", None) or {}
    contract = p.read("contract.json", None) or {}
    if f.inv is None and f.checks is None and not contract:
        return _row(None, f"{NOT_ASSESSED}, no adoption inventory and no contract yet", ev)
    rules = bool((material.get("agent_context") or {}).get("instructions"))
    owners = bool(f.passed("maintenance.ownership"))
    has_contract = bool(contract.get("requirements"))
    n = int(rules) + int(owners) + int(has_contract)
    return _row(_level(n), f"agent rules: {'yes' if rules else 'no'}; owners: {'yes' if owners else 'no'}; a "
                           f"contract: {'yes' if has_contract else 'no'}", ev)


READERS = {"tests": tests, "ci": ci, "deploy": deploy, "docs": docs, "security": security, "structure": structure}


def now(project: Any) -> dict[str, dict[str, Any]]:
    """Each area's level now with why and its evidence; an area that fails to read is not measured, with why."""
    f = Facts(project)
    out: dict[str, dict[str, Any]] = {}
    for area in AREAS:
        try:
            out[area] = READERS[area](f)
        except Exception as exc:  # noqa: BLE001 - one unreadable record never takes the table down
            out[area] = _row(None, f"its records could not be read ({type(exc).__name__})", [])
    return out
