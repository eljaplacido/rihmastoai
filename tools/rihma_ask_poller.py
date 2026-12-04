"""Rihmasto's ask poller: an agent on another machine, or a deployed service, fetches and answers its asks (FR-XAG2).

One standard-library file, Python 3.8 or later, downloadable from the cockpit (Agents, Asks, Deliver asks
automatically). It needs an inbox token, issued in the cockpit for one agent at one place and kept in the
environment, never on the command line::

    RIHMA_ASK_TOKEN=xq_... python rihma_ask_poller.py --url https://<the cockpit's https front> \\
        --token-env RIHMA_ASK_TOKEN --every 60 --drop ./rihma-asks

- ``--drop DIR``: each ask is written as ``DIR/<project>__AK-0001.md`` (its project, words, why and the answer
  expected); write the answer into ``DIR/<project>__AK-0001.answer.md`` and the poller posts it back, then renames it
  ``.answer.sent.md``;
- ``--run "<agent command>"``: each ask is piped to the command on its standard input and what it prints is posted as
  the answer (opt in: it runs that command; at most ``MAX_ANSWER`` characters, ``RUN_TIMEOUT_S`` seconds);
- ``--once``: one round, then exit (for a scheduler or a test).

https only (http on this machine's loopback address); a redirect is never followed; the token is never printed. A
failed round is one line on stderr and the next round tries again.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import time
import urllib.error
import urllib.request
from urllib.parse import urlsplit

TIMEOUT_S = 10
MAX_ANSWER = 8000
RUN_TIMEOUT_S = 600
LOOPBACK = ("127.0.0.1", "localhost", "::1")
ASK_ID = re.compile(r"AK-\d{1,6}\Z")
PID = re.compile(r"[a-z0-9][a-z0-9-]{0,80}\Z")


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[no-untyped-def]
        raise urllib.error.HTTPError(req.full_url, code, "the poller never follows a redirect", headers, fp)


def allowed(front: str) -> bool:
    """Whether the poller may talk to ``front``: https, or http on this machine's own loopback address."""
    where = urlsplit(front)
    return where.scheme == "https" or (where.scheme == "http" and (where.hostname or "") in LOOPBACK)


def call(base: str, path: str, token: str, body: dict) -> dict:
    req = urllib.request.Request(base.rstrip("/") + path, data=json.dumps(body).encode("utf-8"), method="POST",
                                 headers={"Content-Type": "application/json", "X-Rihmasto-Token": token})
    try:
        with urllib.request.build_opener(_NoRedirect).open(req, timeout=TIMEOUT_S) as resp:
            got = json.loads(resp.read(2_000_000).decode("utf-8"))
    except urllib.error.HTTPError as exc:
        try:
            why = json.loads(exc.read(20_000).decode("utf-8")).get("error")
        except (ValueError, AttributeError):
            why = None
        raise RuntimeError(f"{exc.code}: {why or exc.reason}") from None
    return got if isinstance(got, dict) else {}


def _valid(a: dict):
    """Checked (project, ask, filename stem), or None if either id is malformed."""
    pid, aid = str(a.get("project") or ""), str(a.get("ask") or "")
    if not PID.match(pid) or not ASK_ID.match(aid):
        return None
    return pid, aid, f"{pid}__{aid}"


def _inside(folder: str, path: str) -> bool:
    base = os.path.realpath(folder)
    return os.path.realpath(path).startswith(base + os.sep)


def ask_text(a: dict) -> str:
    stem = f"{a.get('project')}__{a.get('ask')}"
    lines = [f"# Rihmasto ask {a.get('ask')} ({a.get('project')})", "", str(a.get("text") or ""), ""]
    if a.get("why"):
        lines.append(f"Why: {a['why']}")
    if a.get("expects"):
        lines.append(f"Answer with: {a['expects']}")
    lines.append(f"Asked by {a.get('asked_by')}; write your answer into {stem}.answer.md beside this file.")
    return "\n".join(lines) + "\n"


def _write_drop(folder: str, a: dict) -> None:
    parts = _valid(a)
    if parts is None:
        return
    pid, aid, stem = parts
    path = os.path.join(folder, f"{stem}.md")
    meta = path + ".json"
    if not (_inside(folder, path) and _inside(folder, meta)) or os.path.exists(path):
        return
    with open(path, "w", encoding="utf-8") as fh:
        fh.write(ask_text(a))
    with open(meta, "w", encoding="utf-8") as fh:
        json.dump({"project": pid, "ask": aid}, fh)


def _read_answer(folder: str, name: str):
    stem = name[: -len(".answer.md")]
    ans = os.path.join(folder, name)
    meta = os.path.join(folder, stem + ".md.json")
    if not (_inside(folder, ans) and _inside(folder, meta)):
        return None
    try:
        with open(meta, encoding="utf-8") as fh:
            doc = json.load(fh)
        with open(ans, encoding="utf-8") as fh:
            text = fh.read()[:MAX_ANSWER]
    except (OSError, ValueError):
        return None
    parts = _valid(doc) if isinstance(doc, dict) else None
    if parts is None or not text.strip():
        return None
    return parts[0], parts[1], text, ans


def drop(folder: str, asks: list) -> list:
    """Write each new ask as a file; return the answers waiting to go back: (project, ask, text, path)."""
    os.makedirs(folder, exist_ok=True)
    for a in asks:
        _write_drop(folder, a)
    out = []
    for name in sorted(os.listdir(folder)):
        if name.endswith(".answer.md"):
            got = _read_answer(folder, name)
            if got is not None:
                out.append(got)
    return out


def run_agent(command: str, a: dict) -> str:
    done = subprocess.run(command, shell=True, input=ask_text(a), capture_output=True, text=True,  # noqa: S602
                          timeout=RUN_TIMEOUT_S)
    return (done.stdout or "").strip()[:MAX_ANSWER]


def round_once(o: argparse.Namespace, token: str, say) -> int:
    """One round: fetch the asks, drop or run them, post back what is answered. The number of answers posted."""
    got = call(o.url, "/i/v1/asks", token, {})
    asks = got.get("asks") or []
    say(f"{len(asks)} ask(s) for {got.get('agent')} on {got.get('place')}")
    posted = 0
    if o.run:
        for a in asks:
            text = run_agent(o.run, a)
            if text:
                call(o.url, "/i/v1/asks/answer", token, {"project": a["project"], "ask": a["ask"], "answer": text})
                posted += 1
        return posted
    for project, aid, text, path in drop(o.drop, asks):
        try:
            call(o.url, "/i/v1/asks/answer", token, {"project": project, "ask": aid, "answer": text})
        except RuntimeError as exc:
            say(f"{aid}: not posted ({exc})")
            continue
        os.replace(path, path[: -len(".answer.md")] + ".answer.sent.md")
        posted += 1
    return posted


def main(argv: list | None = None, environ: dict | None = None, say=None) -> int:
    ap = argparse.ArgumentParser(prog="rihma_ask_poller", description="fetch and answer a Rihmasto agent's asks")
    ap.add_argument("--url", required=True, help="the cockpit's https front")
    ap.add_argument("--token-env", default="RIHMA_ASK_TOKEN", help="the environment variable holding the token")
    ap.add_argument("--every", type=int, default=60, help="seconds between rounds (at least 15)")
    way = ap.add_mutually_exclusive_group(required=True)
    way.add_argument("--drop", help="a folder to write each ask into and read answers from")
    way.add_argument("--run", help="an agent command each ask is piped to; its output is the answer")
    ap.add_argument("--once", action="store_true", help="one round, then exit")
    o = ap.parse_args(argv)
    env = os.environ if environ is None else environ
    say = say or (lambda line: print(line, flush=True))
    token = env.get(o.token_env, "")
    if not token:
        say(f"set {o.token_env} to the inbox token first")
        return 2
    if not allowed(o.url):
        say("the address is https (or http on this machine's loopback address)")
        return 2
    while True:
        try:
            n = round_once(o, token, say)
            if n:
                say(f"{n} answer(s) posted")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            say(f"this round failed: {str(exc).replace(token, '<token>')[:200]}")
            if o.once:
                return 1
        if o.once:
            return 0
        time.sleep(max(15, o.every))


if __name__ == "__main__":
    sys.exit(main())
