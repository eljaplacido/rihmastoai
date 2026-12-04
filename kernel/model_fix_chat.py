"""Ask Rihma fixes a failing model endpoint, by rule (FR-MDL1-AC-12).

"The model test fails", "model endpoint error", "fix the model endpoint", "fix the analyst's model": the
answer reads each role's last Test (kernel/model_status.py), says its cause and the steps from the diagnosis
(kernel/model_diagnose.py), and proposes the signed fix: the corrected base URL or model name through Models setup's
own write (``fix_model_endpoint``, PUT /api/models/<role>, the key's variable and privacy kept as they are), then a
Test of that role (``test_model``). Models setup is machine-wide: the answer says the fix is for every project on
this machine. Setting a model is IT's or a developer's; another persona is told whose it is. A role never tested is
offered its Test. Nothing here writes: a proposal runs only when the person confirms it.
"""

from __future__ import annotations

import re
from typing import Any

OPS = {
    "fix_model_endpoint": ("Fix the model endpoint", "PUT", "/api/models/{role}", ("role", "base_url", "model"),
                           ("base_url", "model", "key_env", "private"), "models_fix"),
    "test_model": ("Test the role's model", "POST", "/api/connect/test", ("role",), ("item", "role"), "models_test"),
}
SETTERS = ("it", "developer")
# A role's Test or its endpoint, never "fail" or "error" near "model" alone ("the model failed on cell 3" is a run's
# question, "fix the model routing" a development plan's): a Test that fails, an endpoint, "fix <the role's> model"
# as the whole request, or "my model is not working".
ASK = re.compile(r"\bmodel\b[^?.!]{0,40}\btest\w*\b[^?.!]{0,20}\b(?:fail\w*|error\w*|broke\w*)|"
                 r"\btest\w*\b[^?.!]{0,30}\bmodel\b[^?.!]{0,20}\b(?:fail\w*|error\w*|broke\w*)|"
                 r"\bfix\b[^?.!]{0,30}\bendpoint\b|"
                 r"\bendpoint\b[^?.!]{0,30}\b(?:error\w*|fail\w*|wrong|not working|broken|refus\w*)|"
                 r"\bfix\b[^?.!]{0,20}\bmodel\W*$|"
                 r"\bmodel\s+(?:is\s+)?(?:not working|doesn'?t (?:work|answer)|broken)|"
                 r"^\W*(?:please\s+)?(?:re-?)?test\b[^?.!]{0,30}\bmodel\b", re.I)
NOT = re.compile(r"\b(?:price|priced|cost|eval\w*|benchmark|use (?:claude|codex|open ?code))\b", re.I)
WHERE = "for every project on this machine"


def asks(question: str) -> bool:
    q = str(question or "")
    return bool(ASK.search(q)) and not NOT.search(q)


def _named_role(question: str, roles: list[str]) -> str | None:
    low = question.lower().replace("’", "'")
    return next((r for r in roles if re.search(rf"\b{r.replace('_', '[ _-]?')}\b", low)), None)


def _endpoint(role: str) -> dict[str, Any]:
    """The role's key variable and privacy as they are, so a fix changes only the address or the model."""
    from kernel import lanes
    from kernel.model_diagnose import base_of

    routing = lanes.read_routing() or {}
    spec = (routing.get("roles") or {}).get(role) or {}
    ep = (routing.get("endpoints") or {}).get(spec.get("endpoint")) or {}
    return {"base_url": base_of(str(ep.get("url") or "")), "model": spec.get("model"),
            "key_env": ep.get("api_key_env"), "private": bool(ep.get("private"))}


def _diag(role: str, test: dict[str, Any]) -> dict[str, Any]:
    kept = test.get("diagnosis")
    if isinstance(kept, dict) and kept.get("cause"):
        return kept
    from kernel.model_diagnose import for_role

    return for_role(role, {"ok": False, "error": test.get("error")}, listing=False) or {}


def _proposals(factory: Any, role: str, diag: dict[str, Any], persona: str) -> list[dict[str, Any]]:
    from kernel import assistant_ops

    out = []
    fix = diag.get("proposal") or {}
    if fix:
        now = _endpoint(role)
        args = {"role": role, "base_url": fix.get("base_url") or now["base_url"],
                "model": fix.get("model") or now["model"], "private": now["private"],
                **({"key_env": now["key_env"]} if now["key_env"] else {})}
        what = ", ".join(f"{k.replace('_', ' ')} {v}" for k, v in fix.items())
        p = assistant_ops.proposal(factory, "fix_model_endpoint", args, persona=persona,
                                   summary=f"Set the {role.replace('_', ' ')}'s {what} ({WHERE})")
        if p:
            out.append(p | {"why": f"The diagnosis proposes {what}; signed with your name, then Test runs again"})
    t = assistant_ops.proposal(factory, "test_model", {"role": role, "item": "model:*"}, persona=persona,
                               summary=f"Test the {role.replace('_', ' ')}'s model again")
    if t:
        out.append(t | {"why": "A tiny prompt to the role's endpoint, its result kept"})
    return out


def _line(role: str, diag: dict[str, Any]) -> str:
    steps = " ".join(f"{n}. {s}" for n, s in enumerate(diag.get("fix") or [], 1))
    return f"The {role.replace('_', ' ')}: {diag.get('said') or 'its Test failed'} {steps}".strip()


def answer(factory: Any, question: str, persona: str) -> dict[str, Any] | None:
    """Each failing role's cause, its steps and the signed fix; None when the words ask something else."""
    if not asks(question):
        return None
    from kernel import model_status

    kept = model_status.kept(factory)
    failed = {r: t for r, t in kept.items() if not t.get("ok")}
    named = _named_role(question, sorted(set(kept) | {"analyst", "builder", "verifier", "assistant",
                                                      "holdout_author"}))
    if named:
        failed = {r: t for r, t in failed.items() if r == named}
    if not failed:
        return _no_failure(factory, kept, named, persona)
    lines, props = [], []
    for role, test in sorted(failed.items()):
        diag = _diag(role, test)
        lines.append(_line(role, diag))
        if persona in SETTERS:
            props += _proposals(factory, role, diag, persona)
    tail = (f" Models setup is one setting {WHERE}: confirm below and it is signed with your name, then the role is "
            "tested again." if persona in SETTERS else
            f" Setting a model is IT's or a developer's ({WHERE}): switch persona in the person chip, or ask them.")
    return _out("\n".join(lines) + tail, props)


def _no_failure(factory: Any, kept: dict[str, Any], named: str | None, persona: str) -> dict[str, Any]:
    from kernel import assistant_ops

    if named:
        p = assistant_ops.proposal(factory, "test_model", {"role": named, "item": "model:*"}, persona=persona,
                                   summary=f"Test the {named.replace('_', ' ')}'s model")
        said = ("model was never tested here, so nothing says it fails yet: test it first" if named not in kept else
                "last Test passed: test it again to see whether it still answers")
        return _out(f"The {named.replace('_', ' ')}'s {said}.", [p] if p else [])
    return _out("No role's last Test failed. Press Test on Models setup to check one again, or name the role "
                "(\"test the analyst's model\").", [])


def _out(text: str, props: list[dict[str, Any]]) -> dict[str, Any]:
    return {"answer": text, "navigate": {"route": "#/models", "control": "models_fix"}, "propose": props,
            "dropped": [], "sources": [], "by": "rule", "matches": ["models_fix"], "scope": "platform"}


__all__ = ["OPS", "answer", "asks"]
