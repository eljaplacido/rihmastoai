"""A person's reply to a cloud agent on its pull request (FR-CLD2): an ask, posted as a comment or drafted to copy.

``reply`` files an ask to ``<harness>-cloud`` (the suffix keeps a local agent of the same name, connected over MCP,
from being mentioned by an ask meant for the agent on GitHub), with the output as its source. The words are posted as
a comment on the pull request only when every one holds:

- the home is solo (``posts_as_person``: team mode is solo, IT's access file is absent, the team holds one person,
  and the person replying is the one named on the first visit when one was; the gh sign-in on this computer is
  that person's own; in a team, or under IT's access file, Rihmasto never comments under this server's GitHub
  account);
- ``post`` is true, the output is a pull request of the project's GitHub repository, and gh is signed in.

Then the words go through stdin (never the command line), the ask is delivered by comment and ``cloud_reply_posted``
recorded (no text, no login). Otherwise nothing is sent to GitHub: the answer carries the person's words plus the ask
id to paste as a comment, and the ask reads delivered (copy). The follow answers the ask when the agent pushes or
comments after it (kernel/cloud_follow.py). ``preview`` says where a reply would go, and as whom, before it is sent.
"""

from __future__ import annotations

from typing import Any

from kernel import asks, cloud_agents, cloud_forge, cloud_rules, gh_run, teams
from kernel.incidents import mask_text

MAX_TEXT = 4000
TEAM_WHY = "in a team, Rihmasto never comments under this server's GitHub account"


def refusal(factory: Any, person: str | None = None) -> str | None:
    """Why a reply may not be posted under this computer's GitHub sign-in, or None when it may: the home is solo by
    its team mode (IT's access file absent), its team holds one person, and ``person`` (when given) is the one named
    on the first visit, when one was (kernel/heal_approval.py's rule for the solo person)."""
    from kernel import team

    if team.mode(factory) == team.IT_FILE:
        return "under IT's access file, Rihmasto never comments under this server's GitHub account"
    if team.mode(factory) != team.SOLO or not teams.is_solo(factory):
        return TEAM_WHY
    name = team.solo_name(factory)
    if person is not None and name and str(person).strip().casefold() != str(name).strip().casefold():
        return "only the person this home was set up for posts under this computer's GitHub sign-in"
    return None


def posts_as_person(factory: Any, person: str | None = None) -> bool:
    """Whether a reply goes out under this computer's gh sign-in as the person's own words (see ``refusal``)."""
    return refusal(factory, person) is None


def _output(project: Any, output_id: str) -> dict[str, Any]:
    """The output from the snapshot the follow keeps, else from the view (which reads gh)."""
    if not cloud_agents.OUTPUT_ID.match(str(output_id or "")):
        raise ValueError("an output is pr-<n>, commit-<sha>, branch-<name> or run-<id>")
    kept = cloud_agents.snapshot(project)["seen"].get(output_id)
    if kept:
        return dict(kept) | {"id": output_id}
    found = next((o for o in cloud_agents.view(project, "30d")["outputs"] if o["id"] == output_id), None)
    if found is None:
        raise KeyError(f"{project.pid} has no agent output {output_id}: read the cloud agents now first")
    return found


def _short(o: dict[str, Any]) -> str:
    return f"PR #{o['number']}" if o.get("kind") == "pr" else f"the {o.get('kind')} {o.get('branch') or o['id']}"


def _why_not(project: Any, o: dict[str, Any], post: bool, person: str | None) -> tuple[str | None, str | None]:
    """(slug, None) when the reply is posted; (None, why it is drafted) else. gh is asked only when all else holds."""
    if not post:
        return None, "you asked for a draft"
    if o.get("kind") != "pr" or not o.get("number"):
        return None, f"{_short(o)} is not a pull request, so there is nothing to comment on"
    refused = refusal(project.factory, person)
    if refused:
        return None, refused
    slug, why = cloud_forge.slug_of(project)
    if slug is None:
        return None, why
    status = cloud_forge.signed_in()
    if status != "ok":
        return None, {"no_tool": "the GitHub command line (gh) is not installed on this computer",
                      "timeout": "GitHub did not answer"}.get(status, "GitHub is not signed in on this computer")
    return slug, None


def preview(project: Any, output_id: str, person: str | None = None) -> dict[str, Any]:
    """Where a reply would go and as whom: ``{"posts", "as", "why", "url", "to"}`` (reads only)."""
    o = _output(project, output_id)
    slug, why = _why_not(project, o, True, person)
    return {"output": output_id, "posts": slug is not None, "as": cloud_forge.account() if slug else None,
            "why": why, "url": o.get("url"), "to": f"{o.get('harness') or o.get('agent')}-cloud",
            "said": (f"Your reply is posted as a comment on {_short(o)}" if slug else
                     f"Your reply is drafted for you to paste: {why}")}


def _post(project: Any, o: dict[str, Any], slug: str, text: str, aid: str, who: tuple[str, str]) -> str | None:
    """Comment on the pull request; None when posted, else why not."""
    try:
        got = cloud_forge.comment(slug, int(o["number"]), f"{text}\n\n(Rihmasto ask {aid})")
    except gh_run.GhRefused as e:
        return str(e)
    if got["verdict"] != "ok":
        return f"GitHub did not take the comment ({got['verdict']})"
    asks.mark_delivered(project, aid, "comment", by=who[0])
    project.log("cloud_reply_posted", {"output": o["id"], "ask": aid, "number": o["number"], "how": "comment",
                                       "person": who[0], "persona": who[1]})
    return None


def _agents_turn(project: Any, output_id: str) -> None:
    """A posted reply makes it the agent's turn in the snapshot the Review, the Swarm and Agent activity read (the
    next follow sees the comment and agrees, so nothing is recorded twice). A drafted reply changes nothing: the
    agent has not been told until the person pastes it."""
    from kernel.store import updating_json

    with updating_json(project.path(cloud_rules.FILE), {"identities": []}) as doc:
        seen = doc.get("seen") or {}
        if isinstance(seen.get(output_id), dict):
            seen[output_id] = dict(seen[output_id]) | {"turn": "agent",
                                                       "asked_at": project.factory.clock.stamp()}
            doc["seen"] = seen


def reply(project: Any, output_id: str, text: str, *, person: str, persona: str, post: bool = True
          ) -> dict[str, Any]:
    """Reply to the agent that made ``output_id`` (see the module): ``{"ask", "posted", "how", "copy", "url",
    "said"}``."""
    o = _output(project, output_id)
    words = asks._clean(text, MAX_TEXT, "text", required=True)
    to = f"{o.get('harness') or o.get('agent')}-cloud"
    made = asks.create(project, to=to, text=words, why=f"a reply on {_short(o)}",
                       expects="a new commit or a comment on the pull request",
                       source={"cloud_output": o["id"], "url": o.get("url")}, person=person, persona=persona)
    aid = made["ask"]["id"]
    slug, why = _why_not(project, o, post, person)
    if slug is not None:
        why = _post(project, o, slug, words, aid, (person, persona))
        if why is None:
            cloud_agents.clear_cache()               # the view reads the comment, not a cached page
            _agents_turn(project, o["id"])
            return {"ask": asks.get(project, aid), "posted": True, "how": "comment", "copy": None,
                    "url": o.get("url"), "said": f"{aid}: your reply is posted on {_short(o)}. The follow tells you "
                                                 "when the agent answers."}
    cloud_agents.clear_cache()
    asks.mark_delivered(project, aid, "copy", by=person)
    where = f"Paste it as a comment on {o['url']}" if o.get("url") else "Paste it where the agent reads"
    copy = f"{words}\n\n(Rihmasto ask {aid})"
    return {"ask": asks.get(project, aid), "posted": False, "how": "copy", "copy": copy, "url": o.get("url"),
            "said": f"{aid} drafted, not posted: {mask_text(str(why), 200)}. {where}."}


__all__ = ["MAX_TEXT", "posts_as_person", "preview", "refusal", "reply"]
