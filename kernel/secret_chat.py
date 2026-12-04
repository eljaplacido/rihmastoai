"""Ask Rihma about the secret scan's exclusions and rotations (FR-HLT2), by rule and without a model.

- "leave tests/fixtures out of the secret scan because they hold made-up keys": the exclusion proposed
  (``exclude_secret_path``), signed with the why said; no why said, the answer asks for one;
- "read tests/fixtures in the secret scan again because ...", "stop excluding tests/fixtures": the exclusion revoked;
- "what is left out of the secret scan?": each exclusion with who, when and why, and Revoke's next step;
- "which secrets are being rotated?", "is the rotation of settings.py done?": each rotation, its change card and state,
  with the next step: follow the open card, or confirm a remaining hit real to start one.

Each navigates to the secret scan's Explain on Health.
"""

from __future__ import annotations

import re
from typing import Any

_PATH = r"(?P<path>[\w./\\*-]{1,200})"
_WHY = r"(?:\s*(?:,\s*)?(?:because|since|as|:|-)\s+(?P<why>.{3,300}))?\s*$"
EXCLUDE = re.compile(r"^\W*(?:please\s+)?(?:leave|keep|take|exclude|skip|ignore)\s+"
                     r"(?:the\s+(?:folder|file|path)\s+)?" + _PATH
                     + r"\s+(?:out\s+of|from)\s+(?:the\s+)?secret\s+scan" + _WHY, re.I)
REVOKE = re.compile(r"^\W*(?:please\s+)?(?:(?:read|scan|include)\s+(?:the\s+(?:folder|file|path)\s+)?" + _PATH
                    + r"\s+(?:(?:in|into)\s+(?:the\s+)?secret\s+scan\s+again|again\s+(?:in|into)\s+(?:the\s+)?secret"
                    r"\s+scan)|(?:stop\s+excluding|un-?exclude|revoke\s+(?:the\s+)?(?:secret\s+scan\s+)?exclusion\s+"
                    r"(?:of|for)\s+)\s*(?P<path2>[\w./\\*-]{1,200}))" + _WHY, re.I)
LISTED = re.compile(r"\bwhat(?:'s| is| was)?\s+(?:left\s+out\s+of|excluded\s+from|skipped\s+by\s+choice\s+in)\s+"
                    r"(?:the\s+)?secret\s+scan\b|\bsecret\s+scan\s+exclusions?\b", re.I)
ROTATION = re.compile(r"\brotat\w*\b[^?.!]{0,40}\b(?:secrets?|keys?|passwords?|done|open|started)\b|"
                      r"\b(?:secrets?|keys?|passwords?)\b[^?.!]{0,30}\brotat\w*", re.I)
CONTROL = "secret_exclude"


def _explain(project: Any) -> str:
    return f"#/p/{project.pid}/checks?explain=secrets"


def excluded(factory: Any, project: Any, persona: str, path: str, why: str | None) -> dict[str, Any]:
    from kernel.checks import secret_exclude
    from kernel.health_ops import offered, out, propose, title

    try:
        rel = secret_exclude.normalise(path)
    except ValueError as exc:
        return out(f"I cannot leave that out: {exc}.", _explain(project), CONTROL)
    if not why:
        return out(f"Say why {rel} is left out of the secret scan on {title(project)} (for example: \"leave {rel} out "
                   "of the secret scan because it holds made-up test keys\"): the why is kept with who left it out, "
                   "and anyone may read it again later.", _explain(project), CONTROL)
    made = [propose(factory, "exclude_secret_path", {"path": rel, "why": why, "project": project.pid}, persona=persona,
                    project=project, summary=f"Leave {rel} out of the secret scan on {title(project)}")]
    return offered(f"{rel} is not read by the secret scan from its next run; Explain lists it with your why, and "
                   "Revoke reads it again.", made, _explain(project), CONTROL)


def revoked(factory: Any, project: Any, persona: str, path: str, why: str | None) -> dict[str, Any]:
    from kernel.checks import secret_exclude
    from kernel.health_ops import offered, out, propose, title

    active = {r["path"]: r for r in secret_exclude.listed(project, "secrets") if r.get("state") == "active"}
    try:
        rel = secret_exclude.normalise(path)
    except ValueError:
        rel = path.strip().replace("\\", "/")
    target = next((c for c in (rel, f"{rel}/**", rel.removesuffix("/**")) if c in active), None)
    if target is None:
        names = ", ".join(active) or "nothing"
        return out(f"{rel} is not left out of the secret scan on {title(project)}; what is: {names}.",
                   _explain(project), "secret_exclude_revoke")
    made = [propose(factory, "revoke_secret_exclusion", {"path": target, "why": why or "read again from Ask Rihma",
                                                         "project": project.pid}, persona=persona, project=project,
                    summary=f"Read {target} in the secret scan again")]
    return offered(f"{target} was left out by {active[target].get('by')}: {active[target].get('why')}.", made,
                   _explain(project), "secret_exclude_revoke")


def listing(project: Any) -> dict[str, Any]:
    from kernel.checks import secret_exclude
    from kernel.health_ops import out, title

    rows = [r for r in secret_exclude.listed(project, "secrets") if r.get("state") == "active"]
    if not rows:
        return out(f"Nothing is left out of the secret scan on {title(project)} by a person: it reads every file it "
                   "can (its built-in skips aside, which Explain's What the scan read lists).", _explain(project),
                   CONTROL)
    lines = [f"- {r['path']}: by {r.get('by')} as {r.get('persona')} on {str(r.get('at'))[:10]}: {r.get('why')}"
             for r in rows]
    return out("\n".join([f"Left out of the secret scan on {title(project)} ({len(rows)}):", *lines,
                          "Next: Read it again on Explain (or say \"read <path> in the secret scan again\")."]),
               _explain(project), "secret_exclude_revoke")


def rotations(project: Any) -> dict[str, Any]:
    from kernel import secret_rotation
    from kernel.health_ops import out, title

    rows = secret_rotation.listed(project)
    if not rows:
        return out(f"No secret is being rotated on {title(project)}: a rotation starts when a person confirms a "
                   "secret-scan hit real (Explain, Confirm real), and files a change card to rotate it.",
                   _explain(project), "health_secret_mark")
    lines = [f"- {r['file']}: {r.get('card')} ({r.get('state')}), started by {r.get('by')}"
             for r in rows]
    still = [r for r in rows if r.get("state") == "open"]
    nxt = (f"Next: follow {still[0].get('card')}: rotate the key at its provider, take it out of the file and its "
           "history, then run the secret scan again." if still else "Every rotation is done.")
    return out("\n".join([f"Rotations on {title(project)}:", *lines, nxt]), _explain(project), "health_secret_mark")


def answer(factory: Any, question: str, project: Any, persona: str) -> dict[str, Any] | None:
    """The secret scan's exclusions and rotations, by rule; None for other words."""
    q = " ".join(str(question or "").split())
    if not q or project is None or project.pid.startswith("_"):
        return None
    if (m := EXCLUDE.search(q)) is not None:
        return excluded(factory, project, persona, m.group("path"), m.group("why"))
    if (m := REVOKE.search(q)) is not None:
        return revoked(factory, project, persona, m.group("path") or m.group("path2"), m.group("why"))
    if LISTED.search(q):
        return listing(project)
    if ROTATION.search(q):
        return rotations(project)
    return None


__all__ = ["answer"]
