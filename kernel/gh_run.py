"""The GitHub command line, run as the person's own sign-in and nothing else (C13).

Every gh call Rihmasto makes (a deployment's GitHub readers, cloud agents' pull requests and runs, the doctor's
``gh auth status``) goes through ``run``:

- the environment's tokens are removed (``GH_TOKEN``, ``GITHUB_TOKEN`` and the enterprise ones, ``GH_REPO``,
  ``GH_HOST``): gh would otherwise prefer a token a CI check left on the cockpit's host over the person's own sign-in,
  and act as that token's account;
- no prompt, no pager, no update notice, no colour; stdin is closed unless a call passes input;
- a timeout (``TIMEOUT``) and an output cap (``MAX_OUT``): past either the call is not measured, never a failure;
- a repository is one argument, ``--repo=owner/name`` (``repo_arg``), whose owner and name may not start with ``-`` or
  ``.``, so it can never be read as an option;
- every value from outside (a branch, a pull request number, a run id, a workflow's name, search words) is passed as
  ``run(args, values=[...])``: each is checked by ``value`` (no leading ``-``, no control character, new line or NUL)
  and put after ``--``, so gh can never read it as an option (``--web``, ``--jq=...``); ``args`` are the caller's
  constants;
- no shell: an argv list.

``RUNNER["gh"]`` is the seam tests replace: ``(argv, timeout, stdin, env) -> (exit code, stdout, stderr)``, raising
``subprocess.TimeoutExpired`` at the timeout. Nothing is kept here: the caller parses the output and drops it.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from collections.abc import Callable, Sequence
from typing import Any

TIMEOUT = 30
MAX_OUT = 8 * 1024 * 1024
ENV_DROP = ("GH_TOKEN", "GITHUB_TOKEN", "GH_ENTERPRISE_TOKEN", "GITHUB_ENTERPRISE_TOKEN", "GH_REPO", "GH_HOST")
ENV_SET = {"GH_PROMPT_DISABLED": "1", "GH_NO_UPDATE_NOTIFIER": "1", "GH_PAGER": "", "PAGER": "", "NO_COLOR": "1",
           "GIT_TERMINAL_PROMPT": "0"}
NO_DASH = {("repo", "clone"), ("repo", "fork")}    # gh hands what follows "--" there to git
SLUG = re.compile(r"(?![-.])[A-Za-z0-9_.-]{1,39}/(?![-.])[A-Za-z0-9_.-]{1,100}\Z")

Runner = Callable[[list[str], float, "bytes | None", dict[str, str]], tuple[int, bytes, bytes]]


class GhRefused(ValueError):
    """A gh call this module will not make, with the reason."""


def _subprocess(argv: list[str], timeout: float, stdin: bytes | None, env: dict[str, str]) -> tuple[int, bytes, bytes]:
    found = shutil.which("gh")
    if found is None:
        raise FileNotFoundError("gh")
    proc = subprocess.run([found, *argv[1:]], input=stdin, stdin=None if stdin is not None else subprocess.DEVNULL,
                          capture_output=True, timeout=timeout, env=env, check=False)
    return proc.returncode, proc.stdout, proc.stderr


RUNNER: dict[str, Runner] = {"gh": _subprocess}


def env() -> dict[str, str]:
    """The environment a gh call gets: the process's own, minus the tokens, plus no prompt and no pager."""
    return {k: v for k, v in os.environ.items() if k.upper() not in ENV_DROP} | ENV_SET


def repo_arg(slug: str) -> str:
    """``--repo=owner/name``, one argument; GhRefused for anything that is not a plain owner/name."""
    text = str(slug or "").strip()
    if not SLUG.match(text) or ".." in text:
        raise GhRefused("a repository is owner/name, neither starting with '-' or '.'")
    return f"--repo={text}"


def value(text: Any, what: str = "a value") -> str:
    """``text`` as a positional gh argument from outside; GhRefused when gh could read it as an option (a leading
    ``-``) or it holds a control character, a new line or NUL."""
    word = "" if text is None else str(text)
    if not word or word.startswith("-") or any(ord(c) < 32 or ord(c) == 127 for c in word):
        raise GhRefused(f"{what} is one line of text, not empty and not starting with '-'")
    return word


def run(args: list[str], *, values: Sequence[Any] = (), timeout: float = TIMEOUT, stdin: bytes | None = None,
        max_out: int = MAX_OUT) -> dict[str, Any]:
    """One gh call: ``{"code", "out", "err", "verdict", "measured"}``. ``args`` are the caller's constants;
    ``values`` (from outside) are checked by ``value`` and follow ``--`` (except where gh passes what follows ``--``
    to git: ``NO_DASH``). ``verdict`` is ``ok``, ``failed`` (gh answered with an error: the caller reads ``err``),
    ``timeout``, ``too_large`` or ``no_tool``; only ``ok`` and ``failed`` are measured. Text is decoded with
    replacement and never kept here."""
    checked = [value(v, "a value given to gh") for v in values]
    dash = ["--"] if checked and tuple(str(a) for a in args[:2]) not in NO_DASH else []
    argv = ["gh", *[str(a) for a in args], *dash, *checked]
    if any("\0" in a for a in argv):
        raise GhRefused("a gh argument holds no NUL")
    try:
        code, out, err = RUNNER["gh"](argv, timeout, stdin, env())
    except subprocess.TimeoutExpired:
        return {"code": None, "out": "", "err": "", "verdict": "timeout", "measured": False}
    except OSError:
        return {"code": None, "out": "", "err": "", "verdict": "no_tool", "measured": False}
    if len(out) > max_out:
        return {"code": code, "out": "", "err": "", "verdict": "too_large", "measured": False}
    return {"code": code, "out": out.decode("utf-8", "replace"), "err": err.decode("utf-8", "replace")[-4000:],
            "verdict": "ok" if code == 0 else "failed", "measured": True}


def reach_runner(argv: list[str], timeout: float) -> tuple[int, str]:
    """kernel/reach.py's runner shape ``(argv, timeout) -> (code, output)`` over ``run``, for ``reach.test_gh``."""
    got = run(argv[1:] if argv[:1] == ["gh"] else argv, timeout=timeout)
    return (255 if got["code"] is None else int(got["code"])), got["err"] + got["out"]
