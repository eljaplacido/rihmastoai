"""The swarm's controls and the held decisions on the command line (FR-SWM2, FR-QRM1, FR-DEO1).

    rihmasto swarm pause <pid> <lane> [--reason R] --person P --persona X     stop it at its next tool call
    rihmasto swarm unpause <pid> <lane> --person P --persona X                let it carry on
    rihmasto swarm resume <pid> <lane> --text T --person P --persona X        resume an ended session headless
    rihmasto swarm rerun <pid> <lane> [--mark M] --person P --persona X       re-run a pipeline lane's run
    rihmasto swarm setup <pid> [--to claude-code|cursor|codex|opencode|agy] [--json]   how it comes to hear you
    rihmasto swarm connect-all [--json]                                       every swarm fix as one plan
    rihmasto decisions held <pid> <card> [--for P]    [--json]                is approving it held, and why
    rihmasto deo state [--json]                                               is the DEO signed here
    rihmasto deo keygen <path>                                                a new Ed25519 key pair for signing

A write is signed by the person and persona named; a refusal is one line and exit 2, as `rihmasto dev`.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable
from typing import Any

from kernel.asks_cli import _signed  # --person and --persona, required

Args = argparse.Namespace
TOOLS = ("claude-code", "cursor", "codex", "opencode", "agy")


def add_parsers(sub: Any) -> None:
    s = sub.add_parser("swarm", help="the agent swarm's lanes: pause, resume, re-run, set up (FR-SWM2)"
                       ).add_subparsers(dest="sub", required=True)
    for name, helped in (("pause", "pause a connected session at its next tool call (signed)"),
                         ("unpause", "let a paused session carry on (signed)"),
                         ("resume", "resume an ended session headless, as a console job (signed)"),
                         ("rerun", "re-run a pipeline lane's run (signed)")):
        p = s.add_parser(name, help=helped)
        p.add_argument("pid")
        p.add_argument("lane", help="the lane's key, such as claude-code:1a2b3c4d or au:AU-3")
        if name == "pause":
            p.add_argument("--reason", default="")
        if name == "resume":
            p.add_argument("--text", required=True, help="what it should do next")
        if name == "rerun":
            p.add_argument("--mark", default=None, help="the record to re-run (the newest when not named)")
        _signed(p)
    st = s.add_parser("setup", help="how an agent comes to hear a nudge: the steps from where it stands")
    st.add_argument("pid")
    st.add_argument("--to", choices=TOOLS, default="claude-code")
    st.add_argument("--json", action="store_true")
    ca = s.add_parser("connect-all", help="every swarm fix across projects, as one plan (apply: rihmasto fixes apply)")
    ca.add_argument("--json", action="store_true")
    d = sub.add_parser("decisions", help="decisions held by the project's quorum (FR-QRM1)"
                       ).add_subparsers(dest="sub", required=True)
    h = d.add_parser("held", help="whether approving the card is held, and what it needs")
    h.add_argument("pid")
    h.add_argument("card")
    h.add_argument("--for", dest="for_person", default=None, help="whose approval to check (you, by default)")
    h.add_argument("--json", action="store_true")
    e = sub.add_parser("deo", help="the Decision Evidence Object's signing (FR-DEO1)").add_subparsers(dest="sub",
                                                                                                    required=True)
    es = e.add_parser("state", help="whether DEO exports are signed here")
    es.add_argument("--json", action="store_true")
    ek = e.add_parser("keygen", help="make an Ed25519 key pair at a path (never overwrites a key)")
    ek.add_argument("path")


def _pause(f: Any, a: Args) -> dict[str, Any]:
    from kernel import agent_hold

    return agent_hold.hold(f.project(a.pid), a.lane, person=a.person, persona=a.persona, reason=a.reason)


def _unpause(f: Any, a: Args) -> dict[str, Any]:
    from kernel import agent_hold

    return agent_hold.release(f.project(a.pid), a.lane, person=a.person, persona=a.persona)


def _resume(f: Any, a: Args) -> dict[str, Any]:
    from kernel import session_resume

    return session_resume.resume(f.project(a.pid), a.lane, a.text, person=a.person, persona=a.persona)


def _rerun(f: Any, a: Args) -> dict[str, Any]:
    from kernel import swarm_rerun

    return swarm_rerun.rerun(f.project(a.pid), a.lane, a.mark, person=a.person, persona=a.persona)


def _setup(f: Any, a: Args) -> dict[str, Any]:
    from kernel import swarm_setup

    out = swarm_setup.offer(f.project(a.pid), a.to)
    return out | {"said": out["said"] + "".join(f"\n  {i}. {s['said']}" for i, s in enumerate(out["steps"], 1))}


def _connect_all(f: Any, a: Args) -> dict[str, Any]:
    from kernel import swarm_batch

    out = swarm_batch.all_fixes(f)
    return out | {"said": out["said"] + "".join(f"\n  {r['title']}: {r['label']}" for r in out["rows"])}


def _held(f: Any, a: Args) -> dict[str, Any]:
    from kernel import decision_holds
    from kernel.canon import Canon

    project = f.project(a.pid)
    out = decision_holds.status(project, Canon(project).get_card(a.card.upper()), a.for_person)
    return out | {"said": out["said"] or ("not held" if out["covered"] else "its kind is not one the quorum covers")}


def _deo_state(f: Any, a: Args) -> dict[str, Any]:
    from kernel import deo_keys

    return deo_keys.state()


def _keygen(f: Any, a: Args) -> dict[str, Any]:
    from pathlib import Path

    from kernel import deo_keys

    return deo_keys.keygen(Path(a.path))


COMMANDS: dict[str, Callable[[Any, Args], dict[str, Any]]] = {
    "swarm pause": _pause, "swarm unpause": _unpause, "swarm resume": _resume, "swarm rerun": _rerun,
    "swarm setup": _setup, "swarm connect-all": _connect_all, "decisions held": _held, "deo state": _deo_state,
    "deo keygen": _keygen,
}


def _with_form(run: Callable[[Any, Args], dict[str, Any]]) -> Callable[[Any, Args], tuple[dict[str, Any], bool]]:
    return lambda f, a: (run(f, a), bool(getattr(a, "json", False)))


def handlers(show: Callable[[Any], Any], say: Callable[..., Any] | None = None
             ) -> dict[str, Callable[[Any, Args], int]]:
    """Each command prints its answer's words, or its record with ``--json``; a refusal is one line, exit 2."""
    from kernel import devcli

    def shown(res: tuple[dict[str, Any], bool]) -> Any:
        record, as_json = res
        return show(record) if as_json or say is None else say(record.get("said", record))

    mapped: dict[str, Callable[[Any, Args], Any]] = {name: _with_form(run) for name, run in COMMANDS.items()}
    return devcli.runners(shown, mapped)


__all__ = ["COMMANDS", "add_parsers", "handlers"]
