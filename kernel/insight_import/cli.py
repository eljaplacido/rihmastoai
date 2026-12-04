"""``rihmasto insights-in``: insights from elsewhere on the command line (FR-INS3, FR-INS4).

Each command does what its cockpit route does, signed with ``--person`` and ``--persona`` where it writes; a refusal
is one line on stderr and exit 2 (kernel/cli.py). ``_factory`` as the project means the feeds for all projects::

    rihmasto insights-in list [--project PID] [--state unvetted|accepted|dismissed|duplicate] [--json]
    rihmasto insights-in feeds PID
    rihmasto insights-in add PID --kind folder|machine|git|https|push [--label L] [--path P] [--machine M]
            [--address A] [--ref R] [--url U] [--token-env NAME] [--schedule daily|hourly|manual] --person … --persona …
    rihmasto insights-in read PID IF-1 --person … --persona …
    rihmasto insights-in stop PID IF-1 --person … --persona …
    rihmasto insights-in token PID IF-3 [--days N] [--base URL] --person … --persona developer|it
    rihmasto insights-in revoke PID IF-3 XI-ab12cd --person … --persona developer|it
    rihmasto insights-in import PID --file F.md|F.jsonl --person … --persona …
    rihmasto insights-in accept PID IN-0003 [IN-0007 …] [--as change|question] --person … --persona …
    rihmasto insights-in dismiss PID IN-0004 [...] --reason not_now|duplicate|wrong_project|not_true|other [--note N]
    rihmasto insights-in route IN-0009 [...] --to PID --person … --persona …
"""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path
from typing import Any

from kernel.insight_import import PLATFORM, inbox, push, vet, view
from kernel.insight_import import feeds as kfeeds

STATES = ("unvetted", "accepted", "dismissed", "duplicate")


def _signed(p: Any) -> Any:
    p.add_argument("--person", required=True)
    p.add_argument("--persona", required=True)
    return p


def add_parsers(sub: Any) -> None:
    g = sub.add_parser("insights-in", help="insights from elsewhere: feeds, push tokens, vetting (FR-INS3)")
    s = g.add_subparsers(dest="sub", required=True)
    p = s.add_parser("list", help="what came in, by state")
    p.add_argument("--project")
    p.add_argument("--state", choices=STATES)
    p.add_argument("--json", action="store_true")
    s.add_parser("feeds", help="a project's feeds (_factory: for all projects)").add_argument("pid")
    p = _signed(s.add_parser("add", help="add a feed"))
    p.add_argument("pid")
    p.add_argument("--kind", required=True, choices=kfeeds.ADDED)
    for name in ("label", "path", "machine", "address", "ref", "url", "token-env"):
        p.add_argument(f"--{name}")
    p.add_argument("--schedule", choices=("daily", "hourly", "manual"))
    for name, extra in (("read", ()), ("stop", ()), ("token", ()), ("revoke", ("token_id",))):
        p = _signed(s.add_parser(name, help=f"{name} a feed" if name in ("read", "stop") else f"{name} a push token"))
        for pos in ("pid", "feed", *extra):
            p.add_argument(pos)
        if name == "token":
            p.add_argument("--days", type=int)
            p.add_argument("--base", default="")
    p = _signed(s.add_parser("import", help="import insights from a file (a paste)"))
    p.add_argument("pid")
    p.add_argument("--file", required=True)
    p = _signed(s.add_parser("accept", help="accept insights as changes or questions"))
    p.add_argument("pid")
    p.add_argument("ids", nargs="+")
    p.add_argument("--as", dest="as_", choices=vet.AS, default="change")
    p = _signed(s.add_parser("dismiss", help="dismiss insights with a reason"))
    p.add_argument("pid")
    p.add_argument("ids", nargs="+")
    p.add_argument("--reason", required=True, choices=vet.REASONS)
    p.add_argument("--note", default="")
    p = _signed(s.add_parser("route", help="send unrouted insights to a project"))
    p.add_argument("ids", nargs="+")
    p.add_argument("--to", required=True)


def _pid(text: str | None) -> str:
    return str(text or PLATFORM)


def _listed(factory: Any, args: Any, out: Callable[..., Any], say: Callable[..., Any]) -> int:
    if args.project:
        got = view.project_view(factory, args.project, state=args.state)
        if args.json:
            out(got)
            return 0
        for i in got["items"]:
            say(f"{i['id']}  {i['state']:<9} {i['feed']:<6} {i['title'][:80]}")
        say(f"{got['counts']['unvetted']} to vet, {got['counts']['accepted']} accepted, "
            f"{got['counts']['dismissed']} dismissed")
        return 0
    got = view.across(factory)
    if args.json:
        out(got)
        return 0
    for r in got["projects"]:
        say(f"{r['project']:<30} {r['unvetted']:>4} to vet  {r['feeds']} feeds  {r['unreachable']} not read now")
    return 0


def _feeds(factory: Any, args: Any, out: Callable[..., Any]) -> int:
    out(view.project_view(factory, _pid(args.pid))["feeds"])
    return 0


def _add(factory: Any, args: Any, out: Callable[..., Any]) -> int:
    fields = {k: getattr(args, k.replace("-", "_")) for k in ("label", "path", "machine", "address", "ref", "url",
                                                               "schedule") if getattr(args, k, None)}
    if args.token_env:
        fields["token_env"] = args.token_env
    out(kfeeds.add(factory, _pid(args.pid), {"kind": args.kind, **fields}, person=args.person,
                   persona=args.persona))
    return 0


def _read(factory: Any, args: Any, out: Callable[..., Any]) -> int:
    from kernel.insight_import import collect

    out(collect.read(factory, _pid(args.pid), args.feed, person=args.person, persona=args.persona, via="asked",
                     force=True))
    return 0


def _import(factory: Any, args: Any, out: Callable[..., Any]) -> int:
    path = Path(args.file)
    if not path.is_file() or path.stat().st_size > 64 * 1024:
        raise ValueError(f"{args.file} is not a file of at most 64 KB")
    fmt = "jsonl" if path.suffix.lower() in (".jsonl", ".ndjson") else "json" if path.suffix.lower() == ".json" \
        else "md"
    out(inbox.paste(factory, args.pid, path.read_text(encoding="utf-8", errors="replace"), person=args.person,
                    persona=args.persona, fmt=fmt))
    return 0


def handlers(out: Callable[..., Any], say: Callable[..., Any]) -> dict[str, Callable[[Any, Any], int]]:
    def who(a: Any) -> dict[str, str]:
        return {"person": a.person, "persona": a.persona}

    return {
        "insights-in list": lambda f, a: _listed(f, a, out, say),
        "insights-in feeds": lambda f, a: _feeds(f, a, out),
        "insights-in add": lambda f, a: _add(f, a, out),
        "insights-in read": lambda f, a: _read(f, a, out),
        "insights-in stop": lambda f, a: out(kfeeds.stop(f, _pid(a.pid), a.feed, **who(a))) or 0,
        "insights-in token": lambda f, a: out(push.make_token(f, _pid(a.pid), a.feed, days=a.days, base=a.base,
                                                              public=bool(a.base), **who(a))) or 0,
        "insights-in revoke": lambda f, a: out(push.revoke_token(f, _pid(a.pid), a.feed, a.token_id, **who(a))) or 0,
        "insights-in import": lambda f, a: _import(f, a, out),
        "insights-in accept": lambda f, a: out(vet.accept(f, a.pid, a.ids, as_=a.as_, **who(a))) or 0,
        "insights-in dismiss": lambda f, a: out(vet.dismiss(f, _pid(a.pid), a.ids, reason=a.reason, note=a.note,
                                                            **who(a))) or 0,
        "insights-in route": lambda f, a: out(vet.route(f, a.ids, to=a.to, **who(a))) or 0,
    }


__all__ = ["add_parsers", "handlers"]
