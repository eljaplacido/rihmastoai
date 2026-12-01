"""The checks a solution type starts from (FR-CHK1): what Health suggests first for the project's profile, the way
automations are suggested (kernel/automation_suggest.py). A suggestion is offered, never enabled on its own: the
person enables each one, signed, as any check.
"""

from __future__ import annotations

from typing import Any

# By profile (kernel/profiles.py): the kinds of check that type needs first, most useful first.
BY_PROFILE: dict[str, tuple[str, ...]] = {
    "web_service": ("tests", "probe", "ci", "dependencies", "secrets", "destinations"),
    "integration": ("tests", "probe", "destinations", "ci", "secrets", "dependencies"),
    "mobile_prototype": ("tests", "ci", "dependencies", "licences"),
    "ml_pipeline": ("tests", "executions", "dependencies", "licences", "secrets"),
    "agentic_workflow": ("tests", "secrets", "security_gate", "dependencies", "ci"),
    "harness_engineering": ("tests", "ci", "secrets", "security_gate"),
    "ops_agent": ("tests", "secrets", "security_gate", "ci"),
    "automation": ("tests", "executions", "secrets", "ci"),
}
DEFAULT = ("tests", "ci", "dependencies", "secrets")
# The kinds that read where the project runs, not its code: the only ones a project with no code yet can measure.
NO_CODE = ("probe", "destinations", "executions")
NEEDS_WORDS = {"url": "the address it should call", "command": "the command it runs", "report": "the report it reads"}


def _waits(check: Any, coded: bool) -> str | None:
    """Why a suggested kind cannot be enabled as it is (no code yet, or a setting only a person can give), or None."""
    if not coded and check.kind not in NO_CODE:
        return "the project has no code yet: attach its code first"
    if check.needs:
        return "needs " + ", ".join(NEEDS_WORDS.get(n, n) for n in check.needs) + ": set it in Enable a check"
    return None


def for_project(project: Any, enabled: Any = ()) -> dict[str, Any]:
    """The kinds suggested for the project's type, which of them are not enabled yet, and the type in words. Of
    those not enabled, ``ready`` can be enabled as they are; ``waiting`` says why each other one cannot yet."""
    from kernel.checks import catalogue
    from kernel.health_causes import has_code
    from kernel.profiles import PROFILES

    profile = str(project.meta.get("profile") or "")
    cat = catalogue()
    kinds = [k for k in BY_PROFILE.get(profile, DEFAULT) if k in cat]
    on = {str(k).split(":")[0] for k in enabled}
    label = (PROFILES.get(profile) or {}).get("label") or "this kind of project"
    missing = [k for k in kinds if k not in on]
    coded = has_code(project)
    waiting = {k: why for k in missing if (why := _waits(cat[k], coded))}
    return {"profile": profile or None, "label": label, "kinds": kinds, "missing": missing,
            "ready": [k for k in missing if k not in waiting],
            "waiting": [{"kind": k, "label": cat[k].label, "why": why} for k, why in waiting.items()]}
