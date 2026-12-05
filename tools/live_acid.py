"""The live acid test's harness (docs/acceptance.md, "The live acid test"): L0, L7 (Keycloak and oauth2-proxy) and L8
(PostgreSQL), runnable on a box that has docker, skipped cleanly on one that has not. Standard library only.

    python tools/live_acid.py plan                      L0: what is ready and what is missing, in order
    python tools/live_acid.py up idp|postgres [--run]   the exact docker commands (printed; run only with --run)
    python tools/live_acid.py realm [--run]             import the realm; passwords and the client secret from env
    python tools/live_acid.py down [--run]              remove the containers it starts
    python tools/live_acid.py idp-setup --home H --issuer URL --origin URL [--pid P]
                                                        a throwaway home's access.json and jwks.json from the realm
    python tools/live_acid.py sheet --out FOLDER        a run-sheet template, outside the repository

Rules it keeps, each tested offline (tests/test_live_acid_tool.py):

- every container publishes on 127.0.0.1 only, and is pulled by digest from docs/live/images.json; an image whose
  digest is not filled is refused (the person running the test fills it and records it on the run sheet);
- no secret is ever in a file or a command: passwords and the client secret are named environment variables, passed
  with ``docker -e NAME`` (the value comes from the caller's environment and is never printed);
- the realm (docs/live/keycloak-realm.json) has groups owners, it and developers, users test-owner, test-it,
  test-dev and test-outsider, and the client rihmasto-cockpit with the audience mapper and the groups scope; its
  passwords are set from the environment by the admin API, never written;
- ``idp-setup`` writes only into the throwaway home it is given (never the live one) and refuses an issuer or an
  origin that is not loopback; the keys come from the realm's own certs endpoint;
- ``sheet`` refuses a folder inside the repository: a run sheet may name what is private.
"""

from __future__ import annotations

import argparse
import json
import os
import shlex
import shutil
import subprocess
import sys
import urllib.parse
import urllib.request
from collections.abc import Callable
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
LIVE = ROOT / "docs" / "live"
LOOPBACK = ("127.0.0.1", "localhost", "::1")
REALM = "rihmasto-test"
CLIENT = "rihmasto-cockpit"
NAMES = {"idp": ("rihma-acid-keycloak", "rihma-acid-proxy"), "postgres": ("rihma-acid-postgres",)}
ENV = {"admin": "KC_BOOTSTRAP_ADMIN_PASSWORD", "client": "OAUTH2_PROXY_CLIENT_SECRET",
       "cookie": "OAUTH2_PROXY_COOKIE_SECRET", "postgres": "POSTGRES_PASSWORD", "user": "RIHMA_LIVE_PASSWORD_{}"}
USERS = ("test-owner", "test-it", "test-dev", "test-outsider")


class Refused(Exception):
    """Something the harness will not do, with why."""


def images(path: Path | None = None) -> dict[str, dict[str, str]]:
    doc = json.loads((path or LIVE / "images.json").read_text(encoding="utf-8"))
    return {k: v for k, v in doc.items() if not k.startswith("_")}


def pinned(name: str, table: dict[str, dict[str, str]]) -> str:
    """``image@sha256:...``; Refused for an image whose digest is not filled."""
    row = table[name]
    digest = str(row.get("digest") or "")
    if not digest.startswith("sha256:") or len(digest) != 71:
        raise Refused(f"{name}: no digest in docs/live/images.json for {row['image']}:{row['tag']}; fill it "
                      f"(docker buildx imagetools inspect {row['image']}:{row['tag']}) and record it on the run sheet")
    return f"{row['image']}@{digest}"


def commands(what: str, table: dict[str, dict[str, str]], *, certs: str = "./certs") -> list[list[str]]:
    """The docker commands that start ``idp`` (Keycloak with TLS, then oauth2-proxy) or ``postgres``."""
    if what == "postgres":
        return [["docker", "run", "-d", "--rm", "--name", NAMES["postgres"][0], "-p", "127.0.0.1:5432:5432",
                 "-e", ENV["postgres"], "-e", "POSTGRES_USER=reader", "-e", "POSTGRES_DB=stock",
                 pinned("postgres", table)]]
    if what != "idp":
        raise Refused("up takes idp or postgres")
    kc, proxy = NAMES["idp"]
    issuer = f"https://127.0.0.1:8443/realms/{REALM}"
    return [["docker", "run", "-d", "--rm", "--name", kc, "-p", "127.0.0.1:8443:8443",
             "-e", "KC_BOOTSTRAP_ADMIN_USERNAME=admin", "-e", ENV["admin"],
             "-v", f"{certs}:/opt/keycloak/conf/certs:ro", pinned("keycloak", table), "start-dev",
             "--https-port=8443", "--https-certificate-file=/opt/keycloak/conf/certs/tls.crt",
             "--https-certificate-key-file=/opt/keycloak/conf/certs/tls.key", "--hostname=https://127.0.0.1:8443"],
            ["docker", "run", "-d", "--rm", "--name", proxy, "--network", "host",
             "-e", ENV["client"], "-e", ENV["cookie"], pinned("oauth2-proxy", table),
             "--http-address=127.0.0.1:4180", "--provider=keycloak-oidc", f"--oidc-issuer-url={issuer}",
             f"--client-id={CLIENT}", "--upstream=http://127.0.0.1:8787", "--pass-authorization-header=true",
             "--email-domain=*", "--scope=openid email profile groups", "--code-challenge-method=S256"]]


KCADM = "/opt/keycloak/bin/kcadm.sh"


def realm_commands() -> list[list[str]]:
    """Import the realm and set each test user's password and the client's secret from the environment: each value is
    passed by name into the container (``docker exec -e NAME``) and expanded there, never printed or written."""
    kc = NAMES["idp"][0]
    login = (f"{KCADM} config credentials --server https://127.0.0.1:8443 --realm master --user admin "
             f'--password "${ENV["admin"]}"')
    out = [["docker", "cp", str(LIVE / "keycloak-realm.json"), f"{kc}:/tmp/realm.json"],
           ["docker", "exec", kc, "sh", "-c", f"{login} && {KCADM} create realms -f /tmp/realm.json"]]
    for u in USERS:
        var = ENV["user"].format(u.upper().replace("-", "_"))
        out.append(["docker", "exec", "-e", var, kc, "sh", "-c",
                    f'{login} && {KCADM} set-password -r {REALM} --username {u} --new-password "${var}"'])
    find = f"$({KCADM} get clients -r {REALM} -q clientId={CLIENT} --fields id --format csv --noquotes)"
    out.append(["docker", "exec", "-e", ENV["client"], kc, "sh", "-c",
                f'{login} && {KCADM} update clients/{find} -r {REALM} -s "secret=${ENV["client"]}"'])
    return out


def ports(cmds: list[list[str]]) -> list[str]:
    """Every address a command listens on: its -p mappings and an --http-address."""
    out = []
    for c in cmds:
        out += [c[i + 1] for i, a in enumerate(c) if a == "-p"]
        out += [a.split("=", 1)[1] for a in c if a.startswith("--http-address=")]
    return out


def _which(name: str) -> bool:
    return shutil.which(name) is not None


def plan(environ: dict[str, str] | None = None, which: Callable[[str], bool] = _which,
         table: dict[str, dict[str, str]] | None = None) -> list[dict[str, Any]]:
    """L0, in order: each check ok or missing, with what to do."""
    env = os.environ if environ is None else environ
    table = images() if table is None else table
    rows = [("python", sys.version_info >= (3, 11), "Python 3.11 or later"),
            ("git", which("git"), "install git"),
            ("gnomon", which("gnomon"), "install Gnomon (rihmasto doctor names the version)"),
            ("docker", which("docker"), "install docker: the services run as disposable containers"),
            ("routing", (ROOT / "kernel" / "routing.local.json").exists(),
             "route every role in kernel/routing.local.json (docs/guides/local-models.md)")]
    for name in table:
        try:
            pinned(name, table)
            rows.append((f"image {name}", True, ""))
        except Refused as exc:
            rows.append((f"image {name}", False, str(exc)))
    rows += [(f"env {v}", bool(env.get(v)), f"set {v} in this shell (never in a file)")
             for v in (ENV["admin"], ENV["client"], ENV["cookie"], ENV["postgres"])]
    rows.append(("offline matrix", True, "python -m unittest discover -s tests/acceptance -t tests"))
    return [{"check": c, "ok": bool(ok), "todo": "" if ok and c != "offline matrix" else todo} for c, ok, todo in rows]


def access_doc(issuer: str, origin: str, subjects: dict[str, str], pid: str | None = None) -> dict[str, Any]:
    """The enforced access file of docs/acceptance.md's identity test: owners business owner everywhere, test-it IT
    everywhere, test-dev developer on one project (or everywhere when none is named)."""
    _loopback(issuer, "issuer")
    _loopback(origin, "origin")
    who = {u: f"{issuer}#{s}" for u, s in subjects.items()}
    return {"schema": "rihmasto.access/1", "mode": "enforced", "changed_by": who["test-it"],
            "proxy": {"preset": "oauth2-proxy", "issuer": issuer, "origin": origin, "audience": CLIENT,
                      "groups_claim": "groups"},
            "people": [{"identity": i, "name": u} for u, i in who.items()],
            "bindings": [{"group": "owners", "persona": "business_owner", "scope": "*"},
                         {"subject": who["test-it"], "persona": "it", "scope": "*"},
                         {"subject": who["test-dev"], "persona": "developer", "scope": [pid] if pid else "*"}]}


def _loopback(url: str, what: str) -> None:
    if urllib.parse.urlsplit(url).hostname not in LOOPBACK:
        raise Refused(f"the {what} {url} is not loopback: the live test runs on this machine only")


def write_access(home: Path, doc: dict[str, Any], jwks: dict[str, Any], live: Path | None = None) -> Path:
    """The throwaway home's access folder; refused for the live home or a folder that is no home."""
    home = Path(home).resolve()
    if live is not None and (home == live.resolve() or live.resolve() in home.parents):
        raise Refused(f"{home} is the live home: the live test writes only a throwaway one")
    if not (home / "projects").is_dir():
        raise Refused(f"{home} is not a Rihmasto home (no projects folder): make one with python -m kernel.demo")
    folder = home / "projects" / "_factory" / "access"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "access.json").write_text(json.dumps(doc, indent=2), encoding="utf-8", newline="\n")
    (folder / "jwks.json").write_text(json.dumps(jwks, indent=2), encoding="utf-8", newline="\n")
    return folder


def _get(url: str, opener: Callable[[str], bytes] | None = None) -> Any:
    if opener is not None:
        return json.loads(opener(url))
    with urllib.request.urlopen(url, timeout=20) as res:   # noqa: S310 - loopback only, checked first
        return json.loads(res.read())


def idp_setup(home: Path, issuer: str, origin: str, subjects: dict[str, str], *, pid: str | None = None,
              opener: Callable[[str], bytes] | None = None, live: Path | None = None) -> Path:
    """Fetch the realm's public keys and write the throwaway home's access file beside them."""
    doc = access_doc(issuer, origin, subjects, pid)
    jwks = _get(f"{issuer.rstrip('/')}/protocol/openid-connect/certs", opener)
    if not isinstance(jwks, dict) or not jwks.get("keys"):
        raise Refused("the realm answered no keys: is Keycloak up and the realm imported?")
    return write_access(home, doc, jwks, live)


SHEET = """# Live acid run sheet

| Field | Value |
|---|---|
| Date | |
| Box | |
| Rihmasto commit | {commit} |
| Gnomon version | |
| Routing (model and family per role) | |
| Road | |
| Image digests | {digests} |

## Persona actions (time, persona, what was done, what was answered)

| Time | Persona | Action | Answer |
|---|---|---|---|

## Cells

| Cell | State (passes, fails, not measured) | What differed from the offline cell |
|---|---|---|
"""


def sheet(out: Path, table: dict[str, dict[str, str]] | None = None, commit: str = "") -> Path:
    out = Path(out).resolve()
    if out == ROOT or ROOT in out.parents:
        raise Refused("a run sheet is kept outside the repository: it may name what is private")
    table = images() if table is None else table
    digests = ", ".join(f"{k} {v.get('digest') or 'not filled'}" for k, v in table.items())
    out.mkdir(parents=True, exist_ok=True)
    path = out / "run-sheet.md"
    path.write_text(SHEET.format(commit=commit or "", digests=digests), encoding="utf-8", newline="\n")
    return path


def _commit() -> str:
    try:
        return subprocess.run(["git", "-C", str(ROOT), "rev-parse", "HEAD"], capture_output=True, text=True,
                              check=False).stdout.strip()
    except OSError:
        return ""


def _run(cmds: list[list[str]], go: bool) -> int:
    for c in cmds:
        print(shlex.join(c))
        if go and subprocess.run(c, check=False).returncode != 0:
            return 1
    if not go:
        print("(printed only: add --run to start them)")
    return 0


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("plan")
    rl = sub.add_parser("realm", help="import the realm, set the users' passwords and the client secret (from env)")
    rl.add_argument("--run", action="store_true")
    up = sub.add_parser("up")
    up.add_argument("what", choices=("idp", "postgres"))
    up.add_argument("--certs", default="./certs", help="the folder holding tls.crt and tls.key for Keycloak")
    up.add_argument("--run", action="store_true")
    down = sub.add_parser("down")
    down.add_argument("--run", action="store_true")
    st = sub.add_parser("idp-setup")
    st.add_argument("--home", required=True)
    st.add_argument("--issuer", default=f"https://127.0.0.1:8443/realms/{REALM}")
    st.add_argument("--origin", default="http://127.0.0.1:4180")
    st.add_argument("--subjects", required=True, help="a JSON file: {username: Keycloak user id} for the four users")
    st.add_argument("--pid", help="the G1 project test-dev is a developer on")
    sh = sub.add_parser("sheet")
    sh.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    try:
        if args.cmd == "plan":
            rows = plan()
            for r in rows:
                print(f"{'ok  ' if r['ok'] else 'MISSING'} {r['check']}" + (f": {r['todo']}" if r["todo"] else ""))
            return 0 if all(r["ok"] for r in rows) else 1
        if args.cmd == "up":
            return _run(commands(args.what, images(), certs=args.certs), args.run)
        if args.cmd == "realm":
            return _run(realm_commands(), args.run)
        if args.cmd == "down":
            return _run([["docker", "rm", "-f", *[n for v in NAMES.values() for n in v]]], args.run)
        if args.cmd == "idp-setup":
            from kernel.store import home_from_env

            live = home_from_env(os.environ)
            subjects = json.loads(Path(args.subjects).read_text(encoding="utf-8"))
            print(idp_setup(Path(args.home), args.issuer, args.origin, subjects, pid=args.pid,
                            live=Path(live) if live else None))
            return 0
        print(sheet(Path(args.out), commit=_commit()))
        return 0
    except Refused as exc:
        print(f"refused: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
