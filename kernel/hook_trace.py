"""One git hook traced (FR-AUM1-AC-14): what it is, what fires it, where, and the runs inferred from the commits.

A hook is named by its map item's id, ``{pid}:hook:{label}:{name}`` (kernel/automation_map.py), optionally with
``@<sha>`` for one commit. Git records no hook's result, so the trace says what can be read and no more:

1. **what it is**: the script's path in the folder, its size and when it last changed, and the maker recognised by
   a marker in its text (git-lfs, pre-commit, husky, lefthook, Rihmasto's own), else "a script of its own";
2. **what fires it**: the git event;
3. **where**: this machine and the folder;
4. **runs**: the commits made in that folder since the script last changed (``git log``, read only, at most 5 s).
   For pre-commit, prepare-commit-msg and commit-msg each commit that exists passed the hook: marked *inferred*, as
   a refused commit leaves no trace. Any other hook's result is not recorded;
5. **next step**: nothing to do, or that git does not record its result.

Reading only: nothing is run but ``git log``, with no hook, prompt or credential helper.
"""

from __future__ import annotations

import datetime as dt
import os
import re
import subprocess
from pathlib import Path
from typing import Any

from kernel.ci_run_trace import _step

SHA = re.compile(r"[0-9a-fA-F]{4,64}")

PASSES = ("pre-commit", "prepare-commit-msg", "commit-msg")    # a commit that exists passed these
EVENTS = {"pre-commit": "before each commit is made", "prepare-commit-msg": "when a commit message is prepared",
          "commit-msg": "when a commit message is written", "post-commit": "after each commit",
          "pre-push": "before each push", "post-checkout": "after each checkout or switch",
          "post-merge": "after each merge or pull", "pre-rebase": "before a rebase",
          "post-rewrite": "after an amend or a rebase", "pre-merge-commit": "before a merge commit"}
MAKERS = (("git-lfs", ("git lfs", "git-lfs")), ("pre-commit", ("pre-commit.com", "pre_commit", "INSTALL_PYTHON")),
          ("husky", ("husky",)), ("lefthook", ("lefthook",)), ("Rihmasto", ("rihmasto", "rihma ")))
RUNS = 10
TIMEOUT = 5


def parse(run: str) -> tuple[str, str, str, str | None]:
    """(project id, folder label, hook name, commit or None) from ``{pid}:hook:{label}:{name}[@sha]``."""
    text, at, sha = str(run).partition("@")
    pid, sep, rest = text.partition(":hook:")
    label, _, name = rest.rpartition(":")
    if not sep or not pid or not label or not name:
        raise KeyError(f"{run!r} is not a hook (project:hook:folder:name)")
    if at and not SHA.fullmatch(sha):
        raise KeyError(f"{run!r} has an invalid commit sha")
    return pid, label, name, sha or None


def maker(text: str) -> str:
    low = text.lower()
    return next((who for who, marks in MAKERS if any(m.lower() in low for m in marks)), "a script of its own")


def _commits(folder: str, since: dt.datetime, sha: str | None) -> list[dict[str, str]] | None:
    """The commits made in the folder since ``since`` (newest first), or the one ``sha``; None when git could not."""
    args = ["git", "-c", "core.hooksPath=" + os.devnull, "-c", "credential.helper=", "-C", folder, "log",
            "--format=%H|%cI|%s"]
    args += ["-n", "1", sha, "--"] if sha else ["-n", str(RUNS), "--since", since.strftime("%Y-%m-%dT%H:%M:%SZ"), "--"]
    try:
        proc = subprocess.run(args, capture_output=True, text=True, encoding="utf-8", errors="replace",
                              timeout=TIMEOUT, env=dict(os.environ, GIT_TERMINAL_PROMPT="0"))
    except (OSError, subprocess.SubprocessError):
        return None
    if proc.returncode != 0:
        return None
    rows = [line.split("|", 2) for line in proc.stdout.splitlines() if line.count("|") >= 2]
    return [{"sha": r[0], "at": r[1], "subject": r[2][:120]} for r in rows]


def _item(project: Any, run_id: str) -> dict[str, Any]:
    from kernel import automation_map as amap

    hooks = amap.project_items(project)["hooks"]
    found = next((h for h in hooks if h["id"] == run_id), None)
    if found is None:
        raise KeyError(f"no git hook {run_id} on this machine")
    return found


def _runs_step(name: str, commits: list[dict[str, str]] | None) -> dict[str, Any]:
    if commits is None:
        return _step("dashed", "Runs: not read (git log could not run in the folder)", tone="nm")
    if not commits:
        return _step("dashed", "Runs: no commit since the script last changed, so no run to infer", tone="nm")
    listed = "; ".join(f"{c['sha'][:8]} {c['subject']}" for c in commits[:5])
    if name in PASSES:
        return _step("check-circle", f"Runs (inferred: a commit that exists passed {name}; a refused commit leaves "
                     f"no trace): {len(commits)} commit(s) since it changed: {listed}", at=commits[0]["at"],
                     tone="good")
    return _step("dashed", f"Runs: {len(commits)} commit(s) since it changed ({listed}); its result is not recorded",
                 at=commits[0]["at"], tone="nm")


def trace(factory: Any, run: str) -> dict[str, Any]:
    """One hook as steps; KeyError for a hook that is not on this machine."""
    pid, label, name, sha = parse(run)
    project = factory.project(pid)
    base = run.partition("@")[0]
    item = _item(project, base)
    script = Path(item["folder"]) / ".git" / "hooks" / name
    try:
        st = script.stat()
        text = script.read_text(encoding="utf-8", errors="replace")[:20000]
    except OSError as exc:
        raise KeyError(f"the hook {name} could not be read ({type(exc).__name__})") from None
    changed = dt.datetime.fromtimestamp(st.st_mtime, dt.UTC)
    commits = _commits(item["folder"], changed, sha)
    inferred = name in PASSES and bool(commits)
    steps = [_step("code", f"What it is: .git/hooks/{name} in {label} ({st.st_size} bytes, changed "
                   f"{changed.strftime('%Y-%m-%d %H:%M')} UTC), made by {maker(text)}"),
             _step("clock", f"What fires it: git, {EVENTS.get(name, 'on its git event')}"),
             _step("server", f"Where: this machine, in {item['folder']}"),
             _runs_step(name, commits),
             _step("check", "Nothing to do: each commit above passed it") if inferred else
             _step("info", f"Next: git does not record {name}'s result; nothing here says it failed", tone="nm")]
    return {"run": run, "kind": "hook", "title": f"Git hook {name} ({label})", "project": pid,
            "project_title": str(project.meta.get("title") or pid), "outcome": "ok" if inferred else "not_measured",
            "said": "passed (inferred)" if inferred else "not recorded", "tone": "good" if inferred else "nm",
            "at": commits[0]["at"] if commits else None, "started": None, "machine": None, "steps": steps,
            "changed": [], "approximate": inferred, "record": None, "ledger": pid, "seq": None,
            "actions": {"folder": item["folder"], "item": base}, "url": None}


__all__ = ["maker", "parse", "trace"]
