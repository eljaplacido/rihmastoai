"""Readiness (FR-RDY1): what a project should have in six areas, by its kind of work and its maturity.

The owner asked to see, for each project, "now vs should" in the things every software project needs: tests, CI,
deployment, documentation, security and structure. This module says the *should*:

- ``AREAS``: tests, ci, deploy, docs, security, structure;
- ``LEVELS``: none < basic < solid < strict, each with what it means in each area (``MEANING``);
- ``EXPECT``: the shipped default per (family, maturity). The family comes from the project's work profile
  (kernel/profiles.py): a service (kernel/assess_context.py ``SERVICE_PROFILES``), something others use as published
  code (``PUBLISHED_PROFILES``), or local work; the maturity is one of kernel/store.py ``MATURITIES``;
- ``expected(factory, project)``: each area's level with why (profile, maturity) and where it is set: the shipped
  default, all projects (``home``) or this project (kernel/readiness_override.py).

The *now* is kernel/readiness_now.py; the cells comparing them are kernel/readiness_score.py. Reading only.
"""

from __future__ import annotations

from typing import Any

AREAS = ("tests", "ci", "deploy", "docs", "security", "structure")
AREA_WORD = {"tests": "Tests", "ci": "CI", "deploy": "Deploy", "docs": "Docs", "security": "Security",
             "structure": "Structure"}
LEVELS = ("none", "basic", "solid", "strict")
RANK = {lvl: n for n, lvl in enumerate(LEVELS)}
MEANING = {
    "tests": {"basic": "a test command that runs", "solid": "the tests pass in Health",
              "strict": "the tests pass and run in CI before a merge"},
    "ci": {"basic": "a CI pipeline", "solid": "the pipeline runs the tests",
           "strict": "required checks protect the main branch"},
    "deploy": {"basic": "deploy or release files", "solid": "a followed deployment or a release pipeline",
               "strict": "a followed deployment and a release pipeline"},
    "docs": {"basic": "a README", "solid": "a README and a licence or policy", "strict": "README, licence, security "
                                                                                       "policy and owners"},
    "security": {"basic": "the secret scan is clean", "solid": "secrets and dependencies checked",
                 "strict": "secrets, dependencies, a security policy and scan coverage"},
    "structure": {"basic": "one of: agent rules, owners, a contract", "solid": "two of them",
                  "strict": "agent rules, owners and a contract"},
}
FAMILY_WORD = {"service": "a service others reach", "published": "code others use", "local": "local work"}
UNKNOWN_FAMILY = "no work profile is chosen, so it is read as local work"

# The shipped default by maturity, then what a family changes: a local project deploys nothing, a service and
# published code are held to more as they mature.
_BASE: dict[str, dict[str, str]] = {
    "explore": {"tests": "basic", "ci": "none", "deploy": "none", "docs": "basic", "security": "basic",
                "structure": "none"},
    "demo": {"tests": "basic", "ci": "basic", "deploy": "none", "docs": "basic", "security": "basic",
             "structure": "basic"},
    "pilot": {"tests": "solid", "ci": "solid", "deploy": "basic", "docs": "solid", "security": "solid",
              "structure": "basic"},
    "production": {"tests": "solid", "ci": "solid", "deploy": "solid", "docs": "solid", "security": "solid",
                   "structure": "solid"},
}
_FAMILY: dict[str, dict[str, dict[str, str]]] = {
    "service": {"demo": {"deploy": "basic"}, "pilot": {"deploy": "solid"},
                "production": {"tests": "strict", "ci": "strict", "security": "strict"}},
    "published": {"pilot": {"deploy": "basic"}, "production": {"tests": "strict", "ci": "strict"}},
    "local": {"pilot": {"deploy": "none"}, "production": {"deploy": "none"}},
}
FAMILIES = tuple(_FAMILY)


def _table() -> dict[tuple[str, str], dict[str, str]]:
    from kernel.store import MATURITIES

    return {(fam, mat): {**_BASE[mat], **_FAMILY[fam].get(mat, {})} for fam in FAMILIES for mat in MATURITIES}


EXPECT = _table()


def family(project: Any) -> tuple[str, str]:
    """The project's family and the words saying why."""
    from kernel.assess_context import PUBLISHED_PROFILES, SERVICE_PROFILES

    meta = project.meta
    prof = meta.get("profile") or ((project.read("adopted.json", {}) or {}).get("profile") or {})
    prof = prof.get("profile") if isinstance(prof, dict) else prof
    if not prof:
        return "local", UNKNOWN_FAMILY
    word = str(prof).replace("_", " ")
    if prof in SERVICE_PROFILES:
        return "service", f"its work profile is {word}, {FAMILY_WORD['service']}"
    if prof in PUBLISHED_PROFILES:
        return "published", f"its work profile is {word}, {FAMILY_WORD['published']}"
    return "local", f"its work profile is {word}, {FAMILY_WORD['local']}"


def maturity(project: Any) -> str:
    from kernel.store import MATURITIES

    m = str(project.meta.get("maturity") or "demo")
    return m if m in MATURITIES else "demo"


def default(project: Any) -> dict[str, str]:
    return dict(EXPECT[(family(project)[0], maturity(project))])


def expected(factory: Any, project: Any) -> dict[str, dict[str, Any]]:
    """Each area's expected level for the project: the project's own override, else all projects', else the shipped
    default, each with why and where it is set (``source``: default, home or project)."""
    from kernel import readiness_override as ro

    fam, fam_why = family(project)
    mat = maturity(project)
    base = EXPECT[(fam, mat)]
    home, own = ro.levels(factory, None), ro.levels(factory, project)
    out: dict[str, dict[str, Any]] = {}
    for area in AREAS:
        why = f"{fam_why}; its maturity is {mat}"
        row = {"level": base[area], "source": "default", "why": why, "default": base[area], "reason": None}
        for source, kept in (("home", home), ("project", own)):
            if area in kept:
                row.update(level=kept[area]["level"], source=source, reason=kept[area].get("reason"),
                           person=kept[area].get("person"), at=kept[area].get("at"))
        out[area] = row
    return out


def meaning(area: str, level: str) -> str:
    if level == "none":
        return "nothing is expected" if area else "none"
    return MEANING[area][level]


def glossary() -> dict[str, Any]:
    """The words of the table, for the cockpit and Ask Rihma: the levels and what each means in each area."""
    return {"areas": [{"id": a, "word": AREA_WORD[a]} for a in AREAS], "levels": list(LEVELS),
            "meaning": {a: {"none": "nothing is expected", **MEANING[a]} for a in AREAS}}
