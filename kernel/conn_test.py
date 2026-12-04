"""Test connection wherever a connection is typed, before it is saved (FR-RCH2): one read-only test per kind.

A person types an address (an ssh address, an https address, a repository address, a folder, a host and port,
GitHub, a machine's name, or "the upstream") and presses Test connection. ``test`` runs **one** read-only test with a
hard time limit and answers in three states: **Works**, **Needs a fix** (the reason, and the steps for that
system), or **Not measured** (why: this computer is offline, a demo home, no ssh/git/gh here, a machine reached by
hand). It reuses the reachability doctor (kernel/reach.py: its verdicts, fixes and drafted ask), runs ssh through
kernel/machine_ssh.py (batch mode, an unknown host key fails, ``exit`` only), git through kernel/conn_test_git.py and
a TCP connect through kernel/itdata_actions.py. kernel/conn_policy.py says first whether the value is safe and may
be tested here, by this persona.

A test writes nothing: not a file, not a ledger record. Its result is kept in this process's memory for 15 minutes
(``_RECENT``: the kind, a hash of the value, the verdict), so a save that carries its ``test_id`` (Settings,
Machines' Add) keeps it as the item's last test (``keep_on_save``), signed and recorded as ``connection_tested``
with ``before_save``, never with the address.
"""

from __future__ import annotations

import collections
import hashlib
import secrets
import socket
import threading
import time
import urllib.error
import urllib.parse
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from kernel import conn_pin, conn_places, conn_policy, conn_test_git, itdata, machine_ssh, machines, reach
from kernel.conn_policy import ConnRefused

KINDS = ("auto", "ssh", "https", "git", "folder", "tcp", "github", "machine", "origin")
STATES = ("works", "fix", "not_measured")
STATE_WORDS = {"works": "Works", "fix": "Needs a fix", "not_measured": "Not measured"}
MORE = {
    "offline": "this computer has no network right now, so nothing was measured",
    "demo": "a demo home contacts no outside host: not measured",
    "not_allowed": "this address or folder is not tested here",
    "metadata": "a cloud metadata address (or one in its link-local range) is never tested",
    "repo_private": "the repository asks who is reading: it is private, or the address is wrong",
    "not_repo": "it answers, but there is no git repository at that path",
    "hand": "this machine is reached by hand: nothing connects to test",
    "redirect": "it answers with a redirect: it is up; the redirect is not followed",
    "asks_who": "it answers and asks who is calling, as an API does: it is up",
    "keys_only_savers": "this test would use this computer's ssh keys or GitHub sign-in: only who may save here "
                        "tests it",
    "no_upstream": "it has no upstream: nothing to follow",
    "credential": "the address carries a credential, so it is not tested: Rihmasto never takes one",
}
NOT_MEASURED = frozenset({"offline", "demo", "no_tool", "hand", "no_upstream"})
WORKS = frozenset({"ok", "redirect", "asks_who"})
NOTES = {"plain_http": "it answers over plain http: traffic to it is not encrypted",
         "not_git": "the folder is not a git working copy: it is taken as a snapshot",
         "proxy": "through a jump host from your ssh config",
         "adopt_ssh": "New project does not take an ssh address: clone it and give the folder, or use Another "
                      "machine in this dialog",
         "upload_pack": "git over ssh runs git-upload-pack there, read-only",
         "allow": "allowing it lets the cockpit read every folder under it"}
TTL_S, MAX_RECENT = 900, 200
SSH_S, HTTPS_S, TCP_S = 15, 10, 3
TCP_FIX = {"refused": ["Check the service runs there and listens on that port",
                       "Check a firewall allows this computer to reach that port", "Then test again"],
           "timeout": ["Check the host is on and awake", "Check a firewall allows this computer to reach that port",
                       "Then test again"]}
MORE_FIX = {"offline": ["Check this computer is on the network or the VPN", "Then test again"],
            "not_allowed": ["A private or loopback address is tested only where it is saved, by who may save it: "
                            "add it as a machine (Settings, Machines) to test it"],
            "not_allowed_folder": ["Not allowed here: IT allows it in Settings, Folders the cockpit may read"],
            "keys_only_savers": ["Ask a developer or IT (who may save it here) to test it"],
            "credential": ["Remove the user and password (or token) from the address, then test again"],
            "metadata": ["Give the service's own address instead"]}


@dataclass
class Probes:
    """Every way out of this computer a test takes, each replaceable in a test."""
    ssh: Any = None                                   # kernel/remote_io.py Runner for machine_ssh.run_remote
    opener: reach.Opener | None = None                # url, timeout -> HTTP status (raises HTTPError for 3xx-5xx)
    git: conn_test_git.GitRunner | None = None        # argv, env, timeout -> (code, stdout, stderr)
    connect: Callable[..., Any] | None = None         # socket.create_connection's shape (itdata_actions.connect)
    route: Callable[[str], bool] = conn_policy.has_route
    resolve: Callable[..., Any] = socket.getaddrinfo
    ssh_config: Callable[[str], dict[str, str]] = conn_policy.ssh_config
    gh: reach.Runner | None = None
    clock: Callable[[], float] = time.monotonic


PROBES = Probes()          # the real ones; tests put fakes here


@dataclass
class _Ctx:
    factory: Any
    kind: str
    value: str
    place: str
    project: Any
    persona: str
    probes: Probes
    draft: dict[str, Any] | None
    saver: bool
    shown: str = ""
    notes: list[str] = field(default_factory=list)
    steps: list[dict[str, Any]] = field(default_factory=list)


def words(verdict: str) -> str:
    return MORE.get(verdict) or reach.VERDICTS.get(verdict) or machine_ssh.words(verdict)


def state_of(verdict: str) -> str:
    return "works" if verdict in WORKS else "not_measured" if verdict in NOT_MEASURED else "fix"


# -- the network gate, shared by every kind that leaves this computer ----------------------------------------------

def _gate(c: _Ctx, host: str) -> tuple[str | None, str | None]:
    """(a verdict that stops the test, or None; the address the policy judged)."""
    if itdata.demo_home(c.factory):
        return "demo", None
    private = conn_places.PLACES[c.place]["private"] and c.saver
    verdict, ip = conn_policy.judge(host, may_private=private, resolver=c.probes.resolve)
    if verdict == "dns" and conn_policy.offline(None, c.probes.route):
        return "offline", None
    if verdict:
        return verdict, None
    return ("offline", None) if conn_policy.offline(ip, c.probes.route) else (None, ip)


def _ssh_gate(c: _Ctx, address: str) -> str | None:
    """The verdict that stops a test over ssh (it lends this computer's keys), or None. The host judged is the one
    ``ssh -G`` gives, so an alias only the person's ssh config knows is never looked up in DNS."""
    if itdata.demo_home(c.factory):
        return "demo"
    if not c.saver:
        return "keys_only_savers"
    cfg = c.probes.ssh_config(address)
    proxied = any(str(cfg.get(k) or "none").lower() != "none" for k in ("proxyjump", "proxycommand"))
    real = str(cfg.get("hostname") or address.rsplit("@", 1)[-1])
    if proxied:
        c.notes.append(NOTES["proxy"])
        metadata = conn_policy.judge(real, may_private=True, resolver=lambda *a: [])[0] == "metadata"
        return "metadata" if metadata else None
    return _gate(c, real)[0]


def _ssh_login(c: _Ctx, address: str) -> dict[str, Any]:
    """``ssh -v`` batch mode, ``exit`` only, after the host was judged as ``ssh -G`` resolves it."""
    stop = _ssh_gate(c, address)
    if stop:
        return {"verdict": stop}
    got = machine_ssh.run_remote({"name": "", "address": address}, "exit", factory=None, verbose=True, force=True,
                                 runner=c.probes.ssh, timeout=SSH_S)
    return {"verdict": got["verdict"], "address": address}


# -- one test per kind ---------------------------------------------------------------------------------------------

def _test_ssh(c: _Ctx) -> dict[str, Any]:
    got = _ssh_login(c, c.value)
    return got | {"detail": f"ssh -v, batch mode, exit only: {got['verdict']}"}


def _test_https(c: _Ctx) -> dict[str, Any]:
    parts = urllib.parse.urlsplit(c.value)
    if parts.scheme == "http":
        if c.place not in conn_places.HTTP_PLACES:
            raise ConnRefused("this place takes https:// addresses")
        c.notes.append(NOTES["plain_http"])
    stop, ip = _gate(c, parts.hostname or "")
    if stop:
        return {"verdict": stop}
    seen: dict[str, str] = {}
    pinned = conn_pin.opener(str(ip), c.probes.opener)     # to the judged address: never a second lookup

    def opener(url: str, timeout: float) -> int:
        try:
            return pinned(url, timeout)
        except urllib.error.HTTPError as exc:
            seen["location"] = str(exc.headers.get("Location") or "") if exc.headers is not None else ""
            raise
    start = c.probes.clock()
    verdict, status = reach.test_https(c.value, opener=opener, timeout=HTTPS_S)
    ms = round((c.probes.clock() - start) * 1000)
    if verdict == "http_error" and status and 300 <= status < 400:
        verdict = "redirect"
        to = urllib.parse.urlsplit(urllib.parse.urljoin(c.value, seen.get("location") or "")).hostname
        c.notes.append(f"it redirects to {to}" if to else "it redirects")
    elif verdict == "http_error" and status in (401, 403, 405) and c.place in conn_places.API_PLACES:
        verdict = "asks_who"
    return {"verdict": verdict, "status": status, "latency_ms": ms if status else None,
            "detail": f"one GET, redirects not followed: {('HTTP ' + str(status)) if status else verdict}"}


def _git_host(url: str) -> tuple[str, str | None]:
    """(the host, the ssh address to log in to first, or None: a forge, or a port given)."""
    from kernel import project_origin

    if "://" in url:
        p = urllib.parse.urlsplit(url)
        host = p.hostname or ""
        login = (f"{p.username}@{host}" if p.username else host) if p.scheme == "ssh" and not p.port else None
    else:
        m = project_origin.SCP.match(url)
        host = m.group("host") if m else ""
        login = url.split(":", 1)[0]
    forge = host.lower() in project_origin.HOSTS
    return host, None if forge or not conn_test_git.is_ssh(url) else login


def _test_git(c: _Ctx) -> dict[str, Any]:
    url = c.value
    host, login = _git_host(url)
    ssh = conn_test_git.is_ssh(url)
    if ssh and c.place == "adopt.source":
        c.notes.append(NOTES["adopt_ssh"])
    if login:                        # ssh -G judges the host (an ssh config alias needs no DNS name), then it logs in
        first = _ssh_login(c, login)
        if "address" not in first:
            return first             # stopped by the policy: no process ran
        c.steps.append({"what": "ssh login", "verdict": first["verdict"], "said": words(first["verdict"])})
        if first["verdict"] != "ok":
            return {"verdict": first["verdict"], "address": login, "detail": "ssh login first: " + first["verdict"]}
    ip = None
    if not login:
        stop, ip = (_ssh_gate(c, host), None) if ssh else _gate(c, host)
        if stop:
            return {"verdict": stop}
    if ssh:
        c.notes.append(NOTES["upload_pack"])
    lend = c.saver and url.startswith("https://github.com/")
    verdict, branch = conn_test_git.test_git(url, runner=c.probes.git, lend=lend, ip=ip)   # git to the judged ip
    c.steps.append({"what": "git repository", "verdict": verdict, "said": words(verdict)})
    return {"verdict": verdict, "branch": branch, "address": login,
            "detail": f"git ls-remote --symref -- <address> HEAD: {verdict}"}


def _test_folder(c: _Ctx) -> dict[str, Any]:
    from pathlib import Path

    from kernel import source_guard

    try:
        if c.place == "roots.folder":
            if not c.saver:
                return {"verdict": "not_allowed"}
            path = source_guard._allowable(c.value)
            c.notes.append(NOTES["allow"])
        else:
            path = source_guard.check_folder(c.value, c.persona, c.factory.home)
    except source_guard.SourceRefused:
        return {"verdict": "not_allowed", "detail": "the folder guard refused it; whether it exists is not said"}
    except ValueError:
        return {"verdict": "not_found"}
    if (Path(path) / ".git").exists() or c.place == "roots.folder":
        return {"verdict": "ok", "detail": "a folder the cockpit may read" + (", a git working copy"
                                                                               if c.place != "roots.folder" else "")}
    if c.place in ("adopt.source", "parts.folder"):
        c.notes.append(NOTES["not_git"])
        return {"verdict": "ok", "detail": "a folder the cockpit may read, not a git working copy"}
    return {"verdict": "not_git"}


def _connect(c: _Ctx, ip: str, port: int) -> tuple[str, int | None]:
    import errno

    from kernel import itdata_actions

    start = c.probes.clock()
    try:
        with (c.probes.connect or itdata_actions.connect)((ip, int(port)), timeout=TCP_S):
            pass
    except ConnectionRefusedError:
        return "refused", None
    except TimeoutError:
        return "timeout", None
    except OSError as exc:
        return ("no_route" if exc.errno in (errno.ENETUNREACH, errno.EHOSTUNREACH) else "unknown"), None
    return "ok", round((c.probes.clock() - start) * 1000)


def _test_tcp(c: _Ctx) -> dict[str, Any]:
    targets = [x.strip() for x in c.value.split(",") if x.strip()][:conn_places.MAX_LIST]
    first: dict[str, Any] | None = None
    for one in targets:
        host, port = conn_policy.host_port(one) or ("", 0)
        stop, ip = _gate(c, host)
        verdict, ms = (stop, None) if stop or ip is None else _connect(c, ip, port)
        c.steps.append({"what": f"{host}:{port}", "verdict": verdict, "said": words(str(verdict))})
        if first is None or (first["verdict"] == "ok" and verdict != "ok"):
            first = {"verdict": verdict, "latency_ms": ms}
    out = first or {"verdict": "unknown", "latency_ms": None}
    if len(targets) == 1:
        c.steps.clear()
    return out | {"detail": "a TCP connect only: nothing is sent, no credential is used"}


def _test_github(c: _Ctx) -> dict[str, Any]:
    if itdata.demo_home(c.factory):
        return {"verdict": "demo"}
    return {"verdict": reach.test_gh(runner=c.probes.gh), "detail": "gh auth status"}


def _test_machine(c: _Ctx) -> dict[str, Any]:
    m = machines.get(c.factory, c.value)
    if m is None:
        raise ConnRefused("there is no machine of that name: type its address to test it, or add it")
    c.shown = m["name"]
    if m["reach"] == "hand":
        return {"verdict": "hand", "machine": m}
    c.saver = True                   # a registered machine: the doctor tests it for anyone (FR-RCH1)
    sub = _Ctx(c.factory, m["reach"], m["address"], c.place, c.project, c.persona, c.probes, None, True)
    got = (_test_ssh if m["reach"] == "ssh" else _test_https)(sub)
    c.notes += sub.notes
    return got | {"machine": m, "os": m.get("os")}


def _test_origin(c: _Ctx) -> dict[str, Any]:
    from kernel import project_origin

    if c.project is None:
        raise ConnRefused("open a project first: the upstream is a project's")
    org = project_origin.origin(c.project)
    if org.get("kind") == "none" or not org.get("url"):
        return {"verdict": "no_upstream"}
    url = str(org["url"])
    c.shown, credential = conn_places.shown(url)
    if credential:
        return {"verdict": "credential"}
    kind = "folder" if org["kind"] == "local" else "git"
    try:
        _, value = conn_policy.checked(kind, url, c.place, c.factory)
    except ConnRefused:              # a token in a remote, or a local remote that is a network share
        return {"verdict": "credential" if kind == "git" else "not_allowed"}
    sub = _Ctx(c.factory, kind, value, c.place, c.project, c.persona, c.probes, c.draft, c.saver, c.shown)
    got = (_test_folder if kind == "folder" else _test_git)(sub)
    c.notes += sub.notes
    c.steps += sub.steps
    return got


_BY_KIND: dict[str, Callable[[_Ctx], dict[str, Any]]] = {
    "ssh": _test_ssh, "https": _test_https, "git": _test_git, "folder": _test_folder, "tcp": _test_tcp,
    "github": _test_github, "machine": _test_machine, "origin": _test_origin}


# -- the result ----------------------------------------------------------------------------------------------------

def _fix(c: _Ctx, verdict: str, got: dict[str, Any], system: str) -> list[str]:
    if verdict in WORKS or verdict in ("demo", "hand", "no_upstream"):
        return []
    if c.kind == "tcp" and verdict in TCP_FIX:
        return list(TCP_FIX[verdict])
    if verdict in MORE_FIX:
        return list(MORE_FIX[verdict + ("_folder" if c.kind == "folder" and verdict == "not_allowed" else "")])
    if verdict in conn_test_git.FIXES_GIT:
        return list(conn_test_git.FIXES_GIT[verdict])
    key = reach.public_key()[1] if verdict == "auth_denied" else None
    steps = reach.fix(verdict, system, address=str(got.get("address") or c.value), key=key)
    return (["Check this computer is on the network or the VPN"] + steps) if verdict in ("dns", "no_route") else steps


def _draft(c: _Ctx, got: dict[str, Any], out: dict[str, Any]) -> dict[str, Any] | None:
    """The doctor's drafted ask to the agent there, when the machine is registered or the form names its agents."""
    if out["state"] != "fix" or out["verdict"] not in reach.VERDICTS:
        return None
    m = got.get("machine")
    if m is None and got.get("address"):
        m = machines.resolve(c.factory, str(got["address"]).rsplit("@", 1)[-1])
    if m is None and c.draft and c.draft.get("name") and c.draft.get("agents"):
        agents = c.draft["agents"]
        agents = [a.strip() for a in agents.split(",") if a.strip()] if isinstance(agents, str) else list(agents)
        m = {"name": str(c.draft["name"])[:41], "agents": agents[:12] or ["agent"]}
    return reach.draft_ask(m, out) if m is not None else None


def _measured(got: dict[str, Any]) -> str:
    """" (HTTP 200, 340 ms)", " (12 ms)" or ""."""
    bits = ([f"HTTP {got['status']}"] if got.get("status") else []) + (
        [f"{got['latency_ms']} ms"] if got.get("latency_ms") is not None else [])
    return f" ({', '.join(bits)})" if bits else ""


def _result(c: _Ctx, got: dict[str, Any]) -> dict[str, Any]:
    verdict = str(got["verdict"])
    state = state_of(verdict)
    system = str(got.get("os") or (c.draft or {}).get("os") or "unknown")
    branch = f"; its default branch is {got['branch']}" if got.get("branch") else ""
    out = {"kind": c.kind, "place": c.place, "scope": conn_places.PLACES[c.place]["scope"], "target": c.shown,
           "verdict": verdict, "state": state, "state_word": STATE_WORDS[state],
           "ok": True if state == "works" else None if state == "not_measured" else False,
           "said": f"{c.shown}: {words(verdict)}{_measured(got)}{branch}.", "detail": str(got.get("detail") or verdict),
           "notes": c.notes, "steps": c.steps, "status": got.get("status"), "latency_ms": got.get("latency_ms"),
           "branch": got.get("branch"), "os": system, "tested_from": reach.this_machine(),
           "at": c.factory.clock.stamp(), "test_id": "CT-" + secrets.token_hex(6)}
    out["fix"] = _fix(c, verdict, got, system)
    draft = _draft(c, got, out)
    if draft is not None:
        out["draft"] = draft
    return out


_LOCK = threading.Lock()
_RECENT: collections.OrderedDict[str, dict[str, Any]] = collections.OrderedDict()


def _sha(kind: str, value: str) -> str:
    return hashlib.sha256(f"{kind}\n{value.strip()}".encode()).hexdigest()


def _remember(out: dict[str, Any], kind: str, value: str, clock: Callable[[], float]) -> None:
    with _LOCK:
        _RECENT[out["test_id"]] = {"kind": kind, "sha": _sha(kind, value), "verdict": out["verdict"],
                                   "ok": out["ok"], "latency_ms": out["latency_ms"], "t": clock(),
                                   "place": out["place"]}
        while len(_RECENT) > MAX_RECENT:
            _RECENT.popitem(last=False)


def _context(factory: Any, value: Any, kind: str, place: str | None, project: Any, persona: str,
             draft: dict[str, Any] | None, probes: Probes) -> _Ctx:
    if kind not in KINDS:
        raise ConnRefused("the kind is one of " + ", ".join(KINDS))
    if place is not None and place not in conn_places.PLACES:
        raise ConnRefused("that is not a place where a connection is typed")
    kind, checked = conn_policy.checked(kind, value, place, factory)
    place = place or conn_places.DEFAULT_PLACE[kind]
    if kind not in conn_places.PLACES[place]["kinds"] and kind not in ("machine", "origin"):
        raise ConnRefused(f"{conn_places.PLACES[place]['label']} takes {', '.join(conn_places.PLACES[place]['kinds'])}")
    saver = persona in conn_places.savers(factory, place)
    shown, _ = conn_places.shown(checked)
    return _Ctx(factory, kind, checked, place, project, persona, probes, draft, saver, shown)


def test(factory: Any, value: Any, *, kind: str = "auto", place: str | None = None, project: Any = None,
         persona: str, person: str | None = None, draft: dict[str, Any] | None = None, probes: Probes | None = None,
         key: str | None = None) -> dict[str, Any]:
    """One read-only test of a typed value (see the module's docstring). Writes nothing. ``key`` counts it toward
    the rate limit (a person, else an identity or an address); ConnRefused for input or policy refused."""
    p = probes or PROBES
    c = _context(factory, value, kind, place, project, persona, draft if isinstance(draft, dict) else None, p)
    if key is not None:
        conn_policy.rate(key, p.clock)
    out = _result(c, _BY_KIND[c.kind](c))
    _remember(out, c.kind, c.value, p.clock)
    return out


def keep_on_save(factory: Any, item_key: str, test_id: str | None, kind: str, value: str, *, person: str,
                 persona: str, project: Any = None, place: str, label: str | None = None,
                 clock: Callable[[], float] | None = None) -> dict[str, Any] | None:
    """Keep a test of the same kind and value, within TTL_S, as the saved item's last test (signed, recorded as
    ``connection_tested`` with ``before_save``; never the address). Any mismatch keeps nothing: "not tested yet"."""
    from kernel import connect_needs
    from kernel.learn import factory_project
    from kernel.store import updating_json

    now = (clock or PROBES.clock)()
    with _LOCK:
        rec = _RECENT.get(str(test_id or ""))
    if (rec is None or rec["kind"] != kind or rec["sha"] != _sha(kind, str(value or "")) or rec["place"] != place
            or now - rec["t"] > TTL_S):
        return None
    with updating_json(itdata.state_path(factory, "health.json"), {}) as kept:
        prior = (kept.get(item_key) or {}).get("failures") or 0
        row = {"ok": rec["ok"], "latency_ms": rec["latency_ms"], "why": words(rec["verdict"]),
               "at": factory.clock.stamp(), "by": "check", "person": person,
               "failures": prior + 1 if rec["ok"] is False else 0}
        kept[item_key] = row
    (project if project is not None else factory_project(factory)).log("connection_tested", {
        "id": item_key, "label": label or item_key, "ok": rec["ok"], "why": row["why"], "person": person,
        "persona": persona, "project": project.pid if project is not None else None, "place": place,
        "before_save": True})
    connect_needs.forget()
    return row


def forget() -> None:
    """Forget every draft result and counter (a test)."""
    with _LOCK:
        _RECENT.clear()
    conn_policy.forget()


__all__ = ["KINDS", "MORE", "NOT_MEASURED", "PROBES", "STATES", "STATE_WORDS", "ConnRefused", "Probes", "forget",
           "keep_on_save", "state_of", "test", "words"]
