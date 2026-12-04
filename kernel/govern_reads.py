"""The governance areas read on one project (FR-GOV1): each area's items, now against what they should be.

Each reader takes (factory, project) and returns kernel/govern.py ``item`` rows, or an empty list when the area
does not apply to the project. Every row rests on records a person can open: an assessment's version (``AS-<n>``),
a ledger record (``L-<seq>``), a card, or the file the setting is kept in; and a row that is not as it should be
names the fix Rihma proposes (kernel/govern_scorecard.py, applied through kernel/fixes.py ``apply``; re-assessing is
the Data area's fix) or the Ask Rihma line that takes it further. What cannot be known here (no repository, no
working copy) is said as such, never as a zero. Reading only: nothing here writes a file or runs a project's code.
"""

from __future__ import annotations

import datetime as dt
from typing import Any

from kernel.govern import item, link
from kernel.work_structures import plural

STALE_DAYS = 14          # an assessment older than this needs a look
ANCHOR_EVERY = 50        # as kernel/ledger_anchor.py DEFAULT_EVERY: records since the last anchor that need one
POSTURE_OK = 70          # a Gnomon posture total (of 100) that governs well
GNOMON_FILES = "a .gnomon folder with config.toml and policy.toml"
CATALOGUE_WORDS = {"in_use": "in use", "pilot": "in a pilot", "trying": "being tried", "building": "being built",
                   "shaping": "being shaped", "proposed": "proposed"}


def _days(factory: Any, at: str | None) -> float | None:
    try:
        then = dt.datetime.fromisoformat(str(at).replace("Z", "+00:00"))
    except ValueError:
        return None
    if then.tzinfo is None:
        then = then.replace(tzinfo=dt.UTC)
    return (factory.clock.now() - then).total_seconds() / 86400


def ago(days: float | None) -> str:
    if days is None:
        return "at an unknown time"
    if days < 1:
        return "today"
    return plural(int(days), "day") + " ago"


def own(project: Any) -> bool:
    return project.pid.startswith("_")


def title(project: Any) -> str:
    """A project's name as people read it: Rihmasto's own records are "Rihmasto itself" (the view's own title)."""
    return "Rihmasto itself" if project.pid.startswith("_") else str(project.meta.get("title") or project.pid)


# -- assessment ------------------------------------------------------------------------------------------------------

def _behind(project: Any, revision: str | None) -> tuple[str | None, int | None]:
    """The revision the code is at now (Rihmasto's copy of its default branch) and how many commits the assessed
    revision is behind it; (head, None) when that cannot be told, (None, None) without a copy."""
    from kernel.project_origin import _git, mirror

    mir = mirror(project) or {}
    head = mir.get("rev")
    if not head:
        return None, None
    if not revision or head.startswith(revision[:12]):
        return head, 0
    n = _git(mir["path"], "rev-list", "--count", f"{revision}..{head}")
    return head, int(n) if n and n.isdigit() else None


def _open_serious(project: Any, record: dict[str, Any]) -> tuple[list[dict[str, Any]], int]:
    """The critical and high findings still open: failed, not judged noise, not filed as a change. And how many
    serious ones are put aside as noise or filed."""
    from kernel import assess_cards, assess_precise

    seen = assess_precise.overlay(project, record) or record
    filed = assess_cards.filed(project)
    serious = [c for c in seen.get("checks") or [] if c.get("verdict") == "failed"
               and c.get("severity") in ("critical", "high")]
    still = [c for c in serious if not assess_precise.is_noise(c) and c.get("key") not in filed]
    return still, len(serious) - len(still)


def _never_assessed(project: Any) -> dict[str, Any]:
    if not project.path("repo.git").is_dir():
        return item("assessed", "Assessed", "na", "no code Rihmasto holds", "assessed once it has code",
                    why="It has no code Rihmasto holds yet, so there is nothing to assess; adopt or attach its "
                        "repository first.")
    return item("assessed", "Assessed", "gap", "never assessed", f"assessed within {STALE_DAYS} days",
                why="Its code has never been assessed: its security, CI, maintenance and compliance are unknown.",
                href=link(project.pid, "assessment"), fix="data.assessment.missing", ask=f"assess {title(project)}")


def _assessed(factory: Any, project: Any, aid: str, record: dict[str, Any]) -> dict[str, Any]:
    days = _days(factory, record.get("at"))
    head, behind = _behind(project, record.get("revision"))
    now = f"{aid}, {ago(days)}, at {str(record.get('revision') or '')[:8] or 'an unknown revision'}"
    if behind:
        now += f" ({plural(behind, 'commit')} behind the code)"
    elif behind is None and head:
        now += f" (the code is now at {head[:8]})"
    old = days is not None and days > STALE_DAYS
    if old or behind or (behind is None and head):
        return item("assessed", "Assessed", "look", now, f"assessed within {STALE_DAYS} days, at the code's revision",
                    href=link(project.pid, "assessment"), ref=aid, source=f"assessments/{aid}.json",
                    fix="data.assessment", why=f"{now}: what changed since is not assessed.")
    return item("assessed", "Assessed", "ok", now, f"assessed within {STALE_DAYS} days, at the code's revision",
                href=link(project.pid, "assessment"), ref=aid, source=f"assessments/{aid}.json",
                why="Assessed at the revision the code is at, recently.")


def _intact(project: Any, entry: dict[str, Any]) -> dict[str, Any]:
    from kernel import assess

    aid, should = entry["id"], "the record hashes to the sha256 in the ledger"
    common: dict[str, Any] = {"href": link(project.pid, "ledger"), "ref": aid, "source": f"assessments/{aid}.json"}
    if assess.intact(project, entry):
        return item("intact", "Record intact", "ok", "matches the ledger", should,
                    why="Its record still hashes to what the ledger recorded.", **common)
    return item("intact", "Record intact", "failing", "does not match the sha256 the ledger holds", should,
                fix="data.assessment", why=f"{aid} was changed after it was written: assess again and keep the old "
                                           "record for the audit.", **common)


def _serious(project: Any, aid: str, record: dict[str, Any]) -> dict[str, Any]:
    still, aside = _open_serious(project, record)
    should = "each critical or high finding filed as a change or marked not relevant"
    common: dict[str, Any] = {"href": link(project.pid, "assessment"), "ref": aid, "source": f"assessments/{aid}.sarif",
              "ask": f"which findings matter in {title(project)}?"}
    put = f"; {aside} judged noise or filed" if aside else ""
    if not still:
        return item("serious", "Serious findings decided", "ok", "no serious finding open" + put, should,
                    why="Every critical or high finding is filed as a change, judged noise or marked not relevant.",
                    **common)
    crit = sum(1 for c in still if c.get("severity") == "critical")
    return item("serious", "Serious findings decided", "look",
                f"{plural(len(still), 'serious finding')} open ({crit} critical){put}", should, count=len(still),
                why="; ".join(f"{c.get('severity')}: {c.get('title')}" for c in still[:3]), **common)


def assessment(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import assess

    if own(project):
        return []
    index = assess.history(project)
    if not index:
        return [_never_assessed(project)]
    last, record = index[-1], assess.load(project)
    return [_assessed(factory, project, last["id"], record), _intact(project, last),
            _serious(project, last["id"], record)]


# -- IT checks -------------------------------------------------------------------------------------------------------

def _coverage(project: Any, rows: list[dict[str, Any]], types: str) -> dict[str, Any]:
    missing = [r for r in rows if not r["enabled"]]
    now = f"{len(rows) - len(missing)} of {len(rows)} on ({types})"
    should = f"the {len(rows)} checks a {types} needs, on"
    common: dict[str, Any] = {"href": link(project.pid, "itops"), "source": "checks.json"}
    if not missing:
        return item("coverage", "IT checks on", "ok", now, should, why="Every check its type needs is on.", **common)
    return item("coverage", "IT checks on", "gap", now, should, fix="govern.itops", count=len(missing),
                why=f"Not on: {', '.join(r['label'] for r in missing)}. Rihma turns them on with their usual "
                    "schedule.", **common)


def _results(project: Any, on: list[dict[str, Any]]) -> dict[str, Any]:
    unrun = [r for r in on if r["state"] == "not run yet"]
    failed = [r for r in on if r["state"] == "failed"]
    should = "every check on, run and passing"
    common: dict[str, Any] = {"href": link(project.pid, "checks"), "source": "checks/results.json"}
    if failed:
        return item("results", "IT checks passing", "failing",
                    f"{plural(len(failed), 'failing check')}: {', '.join(r['label'] for r in failed)}", should,
                    ask=f"why is {failed[0]['label'].lower()} failing in {title(project)}?", count=len(failed),
                    why="; ".join(f"{r['label']}: {r.get('summary') or r['state']}" for r in failed[:3]), **common)
    if unrun:
        return item("results", "IT checks passing", "not_measured", f"{plural(len(unrun), 'check')} never run",
                    should, fix="govern.itops.run", count=len(unrun),
                    why="Turned on but never run: run them now to know.", **common)
    return item("results", "IT checks passing", "ok", f"all {len(on)} passing or measured", should,
                why="Each check on has a result.", **common)


def itops(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import itops as kitops

    if own(project):
        return []
    s = kitops.check_set(project)
    rows = s["checks"]
    if not rows:
        return [item("coverage", "IT checks on", "na", "none needed", "the checks its type needs", why=s["line"],
                     href=link(project.pid, "itops"))]
    types = ", ".join(t["label"] for t in s["types"]) or "no type"
    on = [r for r in rows if r["enabled"]]
    guessed = not s["chosen"] and all(w.startswith("nothing else was found") for t in s["types"] for w in t["why"])
    if guessed and not on and not project.path("repo.git").is_dir():   # nothing of it runs or is held yet
        return [item("coverage", "IT checks on", "na", "none needed yet", "the checks its type needs, once it runs",
                     why=f"Its type is only the default guess ({types}) and Rihmasto holds no code of it: the checks "
                         "are offered once its code, an address or a deploy is here, or IT names its type.",
                     href=link(project.pid, "itops"))]
    return [_coverage(project, rows, types)] + ([_results(project, on)] if on else [])


# -- Gnomon posture --------------------------------------------------------------------------------------------------

def _not_set_up(project: Any, v: dict[str, Any]) -> dict[str, Any]:
    if "no local working copy" in str(v.get("why")):
        return item("setup", "Gnomon set up", "unavailable", "its code is not reachable here",
                    "set up where its code is", why=v["why"], href=link(project.pid, "gnomon_posture"))
    card = ((v.get("suggestions") or [{}])[0] or {}).get("card")
    if card:
        return item("setup", "Gnomon set up", "look", f"not yet; filed as {card}", GNOMON_FILES,
                    href=link(project.pid, "inbox"), ref=card, why=f"{v['why']}. The change {card} waits for a person.")
    return item("setup", "Gnomon set up", "suggested", "no .gnomon folder", GNOMON_FILES,
                href=link(project.pid, "gnomon_posture"), fix="govern.posture.init", args={"suggestion": "GP-init"},
                why=f"{v['why']}. Rihma files it as a change for the team to make in the project's own folder.")


def _high(project: Any, suggestions: list[dict[str, Any]]) -> dict[str, Any]:
    high = [s for s in suggestions if s.get("severity") == "high"]
    unfiled = [s for s in high if not s.get("card")]
    should = "each high setting filed as a change for the team"
    ref = next((s["card"] for s in high if s.get("card")), None)
    common: dict[str, Any] = {"href": link(project.pid, "gnomon_posture"), "ref": ref}
    if not unfiled:
        now = f"{plural(len(high), 'high setting')} filed" if high else "no high setting open"
        return item("high", "High settings decided", "ok", now, should, why="No high setting waits to be filed.",
                    **common)
    first = unfiled[0]
    return item("high", "High settings decided", "look",
                f"{plural(len(unfiled), 'high setting')} not filed: " + "; ".join(s["title"] for s in unfiled[:2]),
                should, fix="govern.posture.high", args={"suggestion": first["id"]}, count=len(unfiled),
                why=f"{first['title']}: {first['why']} (set {first['setting']} in {first['file']})", **common)


def posture(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel.gnomon_posture.view import build

    if own(project):
        return []
    v = build(factory, project)
    if not v["measured"]:
        return [_not_set_up(project, v)]
    total = int(v.get("total") or 0)
    score = item("score", "Posture", "ok" if total >= POSTURE_OK else "look", f"{total} of 100",
                 f"{POSTURE_OK} or more of 100", href=link(project.pid, "gnomon_posture"),
                 source="its working copy: .gnomon/config.toml, .gnomon/policy.toml", why=v.get("said") or "",
                 ask=f"what should I tighten first in {title(project)}'s Gnomon?")
    return [score, _high(project, v.get("suggestions") or [])]


# -- enforcement -----------------------------------------------------------------------------------------------------

def in_production(project: Any) -> bool:
    from kernel.dashboard import catalogue_state

    return project.meta.get("maturity") == "production" or catalogue_state(project) == "in_use"


def _production(factory: Any, project: Any) -> dict[str, Any]:
    from kernel import enforcement as ke

    prod = {c["family"]: c for c in ke.grid(factory, project) if c["env"] == "prod"}
    families = ("security", "governance")
    loose = [f for f in families if ke.RANK[prod[f]["level"]] < ke.RANK["require_review"]]
    words = ", ".join(f"{f} {prod[f]['level'].replace('_', ' ')} ({prod[f]['scope']})" for f in families)
    common: dict[str, Any] = {"href": link(project.pid, "enforcement"), "source": "enforcement.json"}
    if not in_production(project):
        return item("production", "Production reviewed", "ok", words, "reviewed once it is used in production",
                    why="It is not used in production yet: advising is enough until it is.", **common)
    should = "security and governance reviewed or held in production"
    if not loose:
        return item("production", "Production reviewed", "ok", words, should,
                    why="A change entering production is reviewed or held for security and governance.", **common)
    return item("production", "Production reviewed", "gap", words, should, fix="govern.enforce",
                args={"preset": "split"}, why=f"It is used in production, yet a change there is only noted for "
                                              f"{' and '.join(loose)}. Rihma sets: free in development, reviewed in "
                                              "testing, enforced in production.", **common)


def _reviews(project: Any) -> dict[str, Any]:
    from kernel.canon import Canon

    cards = Canon(project).cards(state="open", kind="enforcement")
    should = "each review or hold decided by its reviewer"
    if not cards:
        return item("reviews", "Reviews decided", "ok", "none waiting", should, href=link(project.pid, "inbox"),
                    why="No change waits on an enforcement review.")
    return item("reviews", "Reviews decided", "look", plural(len(cards), "review") + " waiting", should,
                href=link(project.pid, "inbox"), ref=cards[0]["id"], count=len(cards),
                why="; ".join(c["title"] for c in cards[:3]))


def _outcomes(project: Any) -> dict[str, Any]:
    from kernel.enforcement_guard import recent

    last = recent(project, 50)
    should, here = "changes pass, or are held until decided", link(project.pid, "enforcement")
    if not last:
        return item("outcomes", "What the levels did", "ok", "not asked yet", should, href=here,
                    why="No gate, deploy or automation has asked the levels yet.")
    held = sum(1 for r in last if r.get("outcome") == "refused")
    return item("outcomes", "What the levels did", "look" if held else "ok",
                f"{plural(len(last), 'time')} asked, {held} held", should, href=here, count=held or None,
                why="The guard was asked at a gate, a deploy or an automation: "
                    + ", ".join(sorted({str(r.get('outcome')) for r in last})))


def enforcement(factory: Any, project: Any) -> list[dict[str, Any]]:
    if own(project):
        return []
    return [_production(factory, project), _reviews(project), _outcomes(project)]


# -- ledger and evidence ---------------------------------------------------------------------------------------------

def _chain(project: Any, c: dict[str, Any]) -> dict[str, Any]:
    head = c["records"] - 1
    common: dict[str, Any] = {"href": link(project.pid, "ledger", seq=str(head) if head >= 0 else ""),
                              "ref": f"L-{head}" if head >= 0 else None, "source": "ledger.jsonl"}
    should = "every record follows the one before, unchanged"
    if c["chain_intact"]:
        return item("chain", "Chain intact", "ok", f"{plural(c['records'], 'record')}, intact", should,
                    why="Every record still follows the one before it.", **common)
    return item("chain", "Chain intact", "failing", "broken", should, why="; ".join(c["problems"][:2]), **common)


def _anchored(project: Any, c: dict[str, Any]) -> dict[str, Any]:
    common: dict[str, Any] = {"href": link(project.pid, "ledger", kind="ledger_anchored"),
                              "source": "ledger.jsonl.anchors"}
    young = (c["unanchored_records"] <= ANCHOR_EVERY and not own(project)
             and not project.path("repo.git").is_dir())
    if not c["anchors"] and young:   # no code held and few records: within what an anchor allows, offered later
        return item("anchored", "Anchored", "ok", f"not anchored yet, {plural(c['records'], 'record')}",
                    f"anchored within {ANCHOR_EVERY} records", why=f"Rihma offers an anchor once more than "
                    f"{ANCHOR_EVERY} records are not covered; 'Anchor the ledger now' on its Ledger does it sooner.",
                    **common)
    if not c["anchors"]:
        return item("anchored", "Anchored", "gap", "never anchored", "anchored, so a rewrite of the whole ledger "
                    "shows", fix="govern.anchor", why="Without an anchor, a rewrite of every record from the first "
                                                      "would not show. Rihma records the head now (signed and "
                                                      "witnessed where a key or witness is set up).", **common)
    seq = (c["last_anchor"] or {}).get("seq")
    bad = [p for p in c["problems"] if "anchor" in p]
    late = c["unanchored_records"] > ANCHOR_EVERY
    state = "failing" if bad else "look" if late else "ok"
    return item("anchored", "Anchored", state,
                f"{plural(c['anchors'], 'anchor')}, the last at L-{seq}; {plural(c['unanchored_records'], 'record')} "
                "since", f"anchored within {ANCHOR_EVERY} records", ref=f"L-{seq}",
                fix="govern.anchor" if late and not bad else None, why="; ".join(bad[:2]) or c["protects"],
                **(common | ({"href": link(project.pid, "ledger", seq=str(seq))} if isinstance(seq, int) else {})))


def _witness(project: Any, c: dict[str, Any]) -> dict[str, Any]:
    should = "anchors signed with a key kept off this machine, or copied to a witness"
    common: dict[str, Any] = {"href": link(project.pid, "ledger", kind="ledger_anchored"),
                              "ask": "how do I protect the ledger with a witness?"}
    if c["witnesses"] or c["signed"]:
        return item("witness", "Signed or witnessed", "ok", f"{c['signed']} signed, {len(c['witnesses'])} "
                    "witness(es)", should, why=c["protects"], **common)
    return item("witness", "Signed or witnessed", "suggested", "neither", should,
                why="IT sets a witness folder off this machine (RIHMASTO_ANCHOR_WITNESS) or a signing key "
                    "(RIHMASTO_ANCHOR_KEY) on the cockpit's machine.", **common)


def ledger(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel import ledger_anchor as la

    c = la.check(project.ledger(), public_key=la.env_public_key(), witnesses=la.env_witnesses())
    if not c["records"]:
        return [_chain(project, c)]
    return [_chain(project, c), _anchored(project, c), _witness(project, c)]


# -- catalogue -------------------------------------------------------------------------------------------------------

def catalogue_reason(project: Any, state: str) -> str:
    meta = project.meta
    if state == "in_use":
        if meta.get("source_kind") == "adopted":
            return "its owner says it runs in production"
        return "production runs its current release"
    if state in ("pilot", "trying"):
        return "a release reached people who try it"
    return f"stage {meta.get('stage', 1)}: nothing delivered to people yet"


def _adopted_proof(project: Any, state: str) -> list[dict[str, Any]]:
    from kernel import assess

    if not project.path("repo.git").is_dir():
        return []
    index = assess.history(project)
    should, here = "an assessment of the code it runs", link(project.pid, "assessment")
    if index:
        aid = index[-1]["id"]
        return [item("proof", "Proof", "ok", f"assessed ({aid})", should, href=here, ref=aid,
                     source=f"assessments/{aid}.json", why="Its assessment is its proof here.")]
    if state in ("in_use", "pilot"):
        return [item("proof", "Proof", "gap", "used, never assessed", should, href=here, fix="data.assessment.missing",
                     why="It is used, but nothing shows how its code stands: Rihma assesses it.")]
    return []


def _built_proof(project: Any) -> list[dict[str, Any]]:
    from kernel.deliver import releases

    rels, packs = releases(project), project.read("packs.json", []) or []
    should, here = "a valid capability pack for its latest release", link(project.pid, "releases")
    if not packs:
        if not rels:
            return []
        return [item("proof", "Proof", "gap", f"{plural(len(rels), 'release')}, no capability pack", should,
                     href=here, fix="govern.pack", why="A release without its pack cannot be handed on with its "
                                                       "proof.")]
    rel = packs[-1].get("release")
    pack = project.read(f"releases/{rel}/capability-pack.json") or {}
    source = f"releases/{rel}/capability-pack.json"
    if (pack.get("acceptance") or {}).get("valid"):
        return [item("proof", "Proof", "ok", f"pack v{pack.get('version', '?')} valid", should, href=here,
                     source=source, why="Its pack is valid.")]
    return [item("proof", "Proof", "look", f"pack v{pack.get('version', '?')} not valid", should, href=here,
                 source=source, fix="govern.pack", why="Its pack does not pass its own acceptance: build it again "
                                                       "after the fix.")]


def catalogue(factory: Any, project: Any) -> list[dict[str, Any]]:
    from kernel.dashboard import catalogue_state

    if own(project):
        return []
    state = catalogue_state(project)
    word = CATALOGUE_WORDS.get(state, state)
    rows = [item("state", "Where it stands", "ok", word, "said from what was delivered", href="#/catalogue",
                 source="project.json", why=f"{word.capitalize()}: {catalogue_reason(project, state)}.")]
    if project.meta.get("source_kind") == "adopted":
        return rows + _adopted_proof(project, state)
    return rows + _built_proof(project)


__all__ = ["CATALOGUE_WORDS", "ago", "assessment", "catalogue", "catalogue_reason", "enforcement", "in_production",
           "itops", "ledger", "posture", "title"]
