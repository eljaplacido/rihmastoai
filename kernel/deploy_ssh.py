"""A followed deployment read over SSH on a registered machine (FR-DPL1): fixed read-only templates, nothing else.

The ssh command line is kernel/machine_ssh.py's (the one place that builds one): the person's own ssh and config,
batch mode, a host key never accepted, no forwarding, the address from the machines list only and after ``--``. This
module adds only its **templates** and their **parsers**:

| template | runs on | reads |
|---|---|---|
| ``git_head`` | every system | ``git log -1`` of a checkout: its commit and date (git's default header, no ``%``) |
| ``docker`` | every system | ``docker inspect`` (JSON: image, revision label, state, start, restarts; its
  ``Env``, ``Args`` and ``Mounts`` are dropped unread) and ``docker logs --since 24h --tail 400`` (both streams; on
  Windows inside ``cmd /c``) |
| ``systemd`` | linux | ``systemctl show`` of a unit (a ``.timer``'s service: a scheduled job), ``journalctl -p err`` |
| ``version_file`` | linux, macos | ``head -c 4096`` of a file whose name says it holds a version |

A value in a template passes a strict rule with no shell character and is double-quoted (``machine_ssh.quoted`` for a
path), which is literal in sh, cmd.exe and PowerShell alike. Exit 255 is ssh's own failure, told by
``machine_ssh.classify``: not read, with the fix for that machine's system and a drafted ask to its agent. Any other
non-zero exit is the command's own ("no such container"): not read, with its first line masked. Log lines are only
counted and at most three kept, masked, in the check's result: never in the ledger. A container's revision label is
kept only when it is a commit hash. A machine that did not answer a moment ago is skipped by a scheduled read and
tried again when a person asks (``asked()``).
"""

from __future__ import annotations

import contextlib
import contextvars
import datetime as dt
import json
import re
from collections.abc import Iterator
from typing import Any

from kernel import machine_ssh, reach
from kernel.deploy_readers import READERS, DeploymentRefused, Reader, _commit, not_read, parse_version, reading
from kernel.deploy_readers import _version as _tag

SSH_S = 25
MAX_OUT = 64 * 1024
CONTAINER = re.compile(r"[A-Za-z0-9][A-Za-z0-9_.-]{0,127}\Z")
UNIT = re.compile(r"[A-Za-z0-9][A-Za-z0-9@_.:-]{0,127}\Z")
VERSION_FILES = ("VERSION", "REVISION", "BUILD", "version", "revision", "version.txt", "version.json", "build.json",
                 "release.txt")
ERROR_LINE = re.compile(r"\b(error|exception|fatal|panic|traceback)\b", re.IGNORECASE)
RUNNER: dict[str, Any] = {"ssh": None}      # the test seam: machine_ssh's runner (argv, stdin, timeout)
ASKED: contextvars.ContextVar[bool] = contextvars.ContextVar("deploy_ssh_asked", default=False)
POSIX = ("linux", "macos", "unknown")
TEMPLATES: dict[str, dict[str, Any]] = {
    "git_head": {"param": "path", "systems": ("windows", *POSIX), "words": "the commit a checkout is at"},
    "docker": {"param": "container", "systems": ("windows", *POSIX), "words": "a container's image and state"},
    "systemd": {"param": "unit", "systems": ("linux", "unknown"), "words": "a systemd service or timer"},
    "version_file": {"param": "path", "systems": POSIX, "words": "a version file"},
}


def _q(value: str) -> str:
    """A value checked by its rule (no quote, no shell character), double-quoted: literal in sh, cmd and PowerShell."""
    return '"' + value + '"'


def command(template: str, params: dict[str, Any], system: str = "linux") -> list[str]:
    """The remote commands of one template, in order (pure: nothing runs). DeploymentRefused for anything else."""
    if template not in TEMPLATES:
        raise DeploymentRefused(f"an SSH reader's template is one of {', '.join(TEMPLATES)}")
    if system not in TEMPLATES[template]["systems"]:
        raise DeploymentRefused(f"the {template} template does not run on {system}: on Windows use git_head or docker")
    value = _param(template, params.get(TEMPLATES[template]["param"]))
    if template == "git_head":
        return [f"git --no-optional-locks -C {machine_ssh.quoted(value)} log -1 --date=iso-strict"]
    if template == "docker":
        return [f"docker inspect {_q(value)}", _docker_logs(value, system)]
    if template == "systemd":
        return [f"systemctl show {_q(value)} --no-pager "
                "--property=ActiveState,SubState,Result,ActiveEnterTimestamp,ExecMainStatus,NRestarts",
                f"journalctl -u {_q(value)} --since=-24h -p err --no-pager -q -n 400"]
    return [f"head -c 4096 {machine_ssh.quoted(value)}"]


def _docker_logs(container: str, system: str) -> str:
    """Both of a container's log streams on stdout. On Windows the joining ``2>&1`` runs inside ``cmd /c``: Windows
    PowerShell 5.1, a common OpenSSH default shell, turns a native command's redirected stderr into errors and exit 1.
    ``cmd /c "docker logs ... "web" 2>&1"`` is one argument to cmd from PowerShell (adjacent strings join) and from
    cmd (the outer quotes are stripped), so the redirection is cmd's in both."""
    if system == "windows":
        return f'cmd /c "docker logs --since 24h --tail 400 {_q(container)} 2>&1"'
    return f"docker logs --since 24h --tail 400 {_q(container)} 2>&1"


@contextlib.contextmanager
def asked() -> Iterator[None]:
    """A person asked to read now (Check now in the cockpit or Ask Rihma, the command line, an agent's signed check):
    a machine that did not answer a moment ago is tried again at once (plan C4: ``force``)."""
    token = ASKED.set(True)
    try:
        yield
    finally:
        ASKED.reset(token)


def _param(template: str, value: Any) -> str:
    text = str(value or "").strip()
    name = TEMPLATES[template]["param"]
    if not text:
        raise DeploymentRefused(f"the {template} template needs its {name}")
    if name == "container" and not CONTAINER.match(text):
        raise DeploymentRefused("a container is named with letters, digits and _ . - (not starting with one of them)")
    if name == "unit" and not UNIT.match(text):
        raise DeploymentRefused("a unit is named with letters, digits and @ _ . : - (such as web.service)")
    if name == "path":
        try:
            text = machine_ssh.remote_path(text)
        except machine_ssh.RemoteRefused as exc:
            raise DeploymentRefused(str(exc)) from None
        last = text.rstrip("/").split("/")[-1]
        if template == "version_file" and not (last in VERSION_FILES or (last.endswith(".version") and
                                                                          len(last) > len(".version"))):
            raise DeploymentRefused("a version file is named VERSION, REVISION, BUILD, version.txt, version.json, "
                                    "build.json, release.txt or *.version: Rihmasto never reads another file there")
    return text


def validate(reader: dict[str, Any], *, project: Any = None, persona: str = "") -> dict[str, Any]:
    """An SSH reader's settings: a registered ssh machine, a template that runs on its system, its one value; only a
    developer or IT adds one (a command on another machine)."""
    if not machine_ssh.may_use(persona):
        raise DeploymentRefused(f"an SSH reader is added by a {' or '.join(machine_ssh.USERS)} persona, not "
                                f"{persona.replace('_', ' ') or 'nobody'}")
    if project is None:
        raise DeploymentRefused("an SSH reader belongs to a project")
    try:
        m = machine_ssh.machine_for_read(project.factory, str(reader.get("machine") or ""))
    except machine_ssh.RemoteRefused as exc:
        raise DeploymentRefused(str(exc)) from None
    template = str(reader.get("template") or "")
    system = str(m.get("os") or "unknown")
    command(template, reader, system)
    param = TEMPLATES[template]["param"]
    return {"kind": "ssh", "machine": m["name"], "template": template, param: _param(template, reader.get(param))}


# -- parsers ------------------------------------------------------------------------------------------------------

def summarise(lines: list[str], *, all_errors: bool = False) -> dict[str, Any]:
    """The error-line count of the last 24 h and the last three error lines, each masked: never the whole log."""
    from kernel.incidents import mask_text

    hits = [ln for ln in lines if ln.strip() and (all_errors or ERROR_LINE.search(ln))]
    return {"errors": len(hits), "window": "24h", "lines": [mask_text(ln.strip(), 200) for ln in hits[-3:]]}


def parse_git_head(text: str) -> dict[str, Any]:
    commit = re.search(r"^commit ([0-9a-f]{40})", text, re.M)
    date = re.search(r"^Date:\s+(\S+)", text, re.M)
    return {"commit": commit.group(1) if commit else None, "at": date.group(1) if date else None}


def parse_inspect(text: str) -> dict[str, Any]:
    """Only the image, its revision label, the state and the restarts: the rest (Env, Args, Mounts) is dropped."""
    try:
        doc = json.loads(text)
    except ValueError:
        return {}
    doc = doc[0] if isinstance(doc, list) and doc else doc
    if not isinstance(doc, dict):
        return {}
    config, state = doc.get("Config") or {}, doc.get("State") or {}
    image = str(config.get("Image") or "")
    labels = config.get("Labels") or {}
    tail = image.rsplit("/", 1)[-1]
    status = str(state.get("Status") or "")
    deploy = {"running": "success", "exited": "failure", "restarting": "failure", "dead": "failure"}.get(status,
                                                                                                         "unknown")
    revision = labels.get("org.opencontainers.image.revision") if isinstance(labels, dict) else None
    return {"image": image[:200], "version": _tag(tail.split(":", 1)[1][:64]) if ":" in tail else None,
            "commit": _commit(revision),           # a label is anyone's text: only a commit hash is kept
            "status": status, "at": state.get("StartedAt"), "exit_code": state.get("ExitCode"),
            "restarts": doc.get("RestartCount"), "deploy": deploy}


def _systemd_time(text: str) -> str | None:
    for fmt in ("%a %Y-%m-%d %H:%M:%S %Z", "%Y-%m-%d %H:%M:%S %Z"):
        try:
            return dt.datetime.strptime(text.strip(), fmt).replace(tzinfo=dt.UTC).isoformat().replace("+00:00", "Z")
        except ValueError:
            continue
    return None


def parse_systemd(text: str) -> dict[str, Any]:
    props = dict(line.split("=", 1) for line in text.splitlines() if "=" in line)
    active, result = props.get("ActiveState", ""), props.get("Result", "")
    if active == "active" or (active == "inactive" and result == "success"):
        deploy = "success"
    elif active in ("activating", "reloading"):
        deploy = "in_progress"
    elif active in ("failed", "inactive"):
        deploy = "failure"
    else:
        deploy = "unknown"
    return {"deploy": deploy, "state": f"{active}/{props.get('SubState', '')}".strip("/"), "result": result,
            "at": _systemd_time(props.get("ActiveEnterTimestamp", "")), "restarts": props.get("NRestarts")}


# -- reading ------------------------------------------------------------------------------------------------------

def _failed(m: dict[str, Any], got: dict[str, Any]) -> dict[str, Any]:
    """A run that did not read: a connection verdict (exit 255) with its fix and a drafted ask, or the command's own
    error, masked."""
    from kernel.incidents import mask_text
    from kernel.run_events import this_machine

    verdict, system = str(got.get("verdict") or "unknown"), str(m.get("os") or "unknown")
    if verdict in reach.VERDICTS and verdict != "ok":
        steps = machine_ssh.fix(verdict, system, str(m.get("address") or ""))
        draft = reach.draft_ask(m, {"fix": steps, "verdict": verdict, "tested_from": this_machine()}) \
            if m.get("agents") else None
        return not_read("ssh", f"{m['name']}: {reach.VERDICTS[verdict]}", verdict=verdict, fix=steps, draft=draft)
    said = (str(got.get("why") or "").strip().splitlines() or [machine_ssh.words(verdict)])[0]
    first = mask_text(said, 200)
    return not_read("ssh", f"{m['name']}: {first}", verdict=verdict, fix=machine_ssh.fix(verdict, system))


def _run(m: dict[str, Any], remote: str, factory: Any) -> dict[str, Any]:
    return machine_ssh.run_remote(m, remote, factory=factory, force=ASKED.get(), runner=RUNNER.get("ssh"),
                                  timeout=SSH_S, max_out=MAX_OUT)


def read(project: Any, reader: dict[str, Any], spec: dict[str, Any] | None = None) -> dict[str, Any]:
    """Read one SSH reader: never raising, never a failure for a machine that cannot be read."""
    factory = project.factory
    try:
        m = machine_ssh.machine_for_read(factory, str(reader.get("machine") or ""))
        remotes = command(str(reader.get("template") or ""), reader, str(m.get("os") or "unknown"))
    except (machine_ssh.RemoteRefused, DeploymentRefused) as exc:
        return not_read("ssh", str(exc))
    first = _run(m, remotes[0], factory)
    if not first["ok"]:
        return _failed(m, first)
    text = bytes(first["out"]).decode("utf-8", "replace")
    template = reader["template"]
    if template in ("git_head", "version_file"):
        return _version(m, template, text)
    found = parse_inspect(text) if template == "docker" else parse_systemd(text)
    if not found:
        return not_read("ssh", f"{m['name']}: the answer could not be read")
    return _service(m, reader, found, _run(m, remotes[1], factory))


def _version(m: dict[str, Any], template: str, text: str) -> dict[str, Any]:
    """A checkout's commit (git_head), or a VERSION file's commit or version."""
    if template == "git_head":
        found = parse_git_head(text)
        return reading("ssh", commit=found["commit"], at=found["at"], deploy="success") if found["commit"] else \
            not_read("ssh", f"{m['name']}: git gave no commit Rihmasto could read")
    commit, version = parse_version(text)
    return reading("ssh", commit=commit, version=version, deploy="success") if commit or version else \
        not_read("ssh", f"{m['name']}: the version file holds no commit or version Rihmasto could read")


def _service(m: dict[str, Any], reader: dict[str, Any], found: dict[str, Any], logs: dict[str, Any]
             ) -> dict[str, Any]:
    """A container's or unit's reading, with its logs summarised (every secret masked)."""
    template = reader["template"]
    lines = bytes(logs["out"]).decode("utf-8", "replace").splitlines() if logs["ok"] else []
    summary = summarise(lines, all_errors=template == "systemd") if logs["ok"] else None
    what = f"{template} {reader.get(TEMPLATES[template]['param'])} on {m['name']}"
    failures = [{"at": found.get("at"), "what": f"{what}: {found.get('status') or found.get('state')}",
                 "url": None}] if found["deploy"] == "failure" else []
    return reading("ssh", commit=found.get("commit"), version=found.get("version"), at=found.get("at"),
                   deploy=found["deploy"], logs=summary, failures=failures,
                   detail={"state": found.get("status") or found.get("state"), "restarts": found.get("restarts"),
                           "machine": m["name"], "agents": list(m.get("agents") or [])[:3]})


READERS["ssh"] = Reader(
    "ssh", "A read-only command over SSH",
    {"machine": (r"[A-Za-z0-9][A-Za-z0-9_.-]{0,40}", "a machine of the Machines list (Settings)"),
     "template": ("|".join(TEMPLATES), "one of " + ", ".join(TEMPLATES)),
     "path": (r".{1,300}", "a folder or file on that machine, such as /srv/app"),
     "container": (CONTAINER.pattern[:-2], "a container's name, such as web"),
     "unit": (UNIT.pattern[:-2], "a systemd unit, such as web.service")},
    ("machine", "template"), "ssh", read)
