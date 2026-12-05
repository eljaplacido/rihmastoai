"""The loop you can follow, from what someone said to the fix running (FR-SIG1, with FR-FBL1 and the owner's bar).

The owner (2026-11-30): "the feedback loop traced seamlessly across dev and deployment (report -> fix commit -> CI ->
deploy -> running)". For one signal (a tester's report, a GitHub issue, a report about Rihmasto) ``stages`` says each
step from the records, never assumed:

1. **reported**: when and by whom, and where it is kept;
2. **fix commit**: the commit that fixed it, as its source or the feedback loop names it, with its date and words
   when the repository holds it;
3. **CI**: the project's CI runs Health read (kernel/checks/ci.py keeps each run's commit): the newest run on a commit
   that holds the fix, and how it ended; not measured when Health could not read CI, with Health's reason;
4. **shipped**: whether the fix is in the line it ships from: the project's upstream main as last fetched (Rihmasto's
   own: the main line of the code this cockpit runs);
5. **running**: Rihmasto's own fixes, whether this cockpit runs them (``git merge-base --is-ancestor``); a product's,
   not measured unless something records which commit runs where it is used, and said so;
6. **told**: whether the person who reported it was told (kernel/signal_marks.py ``told_step``, FR-SGA1): a person's
   mark, the tester's verdict on Try it or GitHub's own notice; said as its own clause, apart from running.

Every step is ``ok``, ``look`` (taken but not done), ``failing``, ``not_measured`` (with why) or ``waiting``, so a
missing link is visible, never a silent gap. Git runs read-only with a time limit.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

STEPS = (("reported", "Reported"), ("fix", "Fix commit"), ("ci", "CI"), ("shipped", "Shipped"), ("running", "Running"),
         ("told", "Told"))


def _git(repo: Path, *args: str) -> tuple[int, str]:
    import subprocess

    try:
        done = subprocess.run(["git", "-C", str(repo), *args], capture_output=True, text=True, timeout=15,
                              check=False, encoding="utf-8", errors="replace")
    except (OSError, subprocess.SubprocessError):
        return 2, ""
    return done.returncode, done.stdout.strip()


def _safe(value: str | None) -> bool:
    """A value git may be given as a revision: a word that cannot be read as one of its options."""
    return bool(value) and not str(value).startswith("-") and "\n" not in str(value)


class Reader:
    """Git answers for many records of one repository, read once (SW-perf-1: Your feedback's loop ran three to five
    git processes per record, about sixty for one page): each fix commit's date and words with one ``git log`` for
    all of them, and each line's commits (``git rev-list``) once, so whether a line holds a fix is a lookup. Made per
    read, never kept: a page that opens again asks git again."""

    def __init__(self, repo: Path | None) -> None:
        self.repo = repo
        self._commits: dict[str, dict[str, Any] | None] = {}
        self._lines: dict[str, frozenset[str] | None] = {}
        self._own_ref: str | None | bool = False

    def read(self, shas: list[Any]) -> None:
        """Every commit of ``shas`` read with one git process (one it does not hold is None)."""
        from kernel.signal_adapters import commit_id

        want = sorted({s for s in (commit_id(x) for x in shas) if s} - set(self._commits))
        if self.repo is None or not want:
            return
        code, out = _git(self.repo, "log", "--no-walk=unsorted", "--ignore-missing",
                         "--format=%H%x1f%cI%x1f%s", *want)
        if code != 0 and len(want) > 1:      # one value git refuses (an ambiguous short id): each read alone
            for sha in want:
                self.read([sha])
            return
        rows = [(line.split("\x1f") + ["", ""])[:3] for line in out.splitlines()] if code == 0 else []
        for sha in want:
            hit = next((r for r in rows if r[0].startswith(sha.lower())), None)
            self._commits[sha] = {"sha": hit[0], "at": hit[1], "subject": hit[2][:160]} if hit else None

    def commit(self, sha: str | None) -> dict[str, Any] | None:
        from kernel.signal_adapters import commit_id

        if self.repo is None or not commit_id(sha):
            return None
        self.read([sha])
        return self._commits.get(str(sha))

    def holds(self, sha: str, ref: str) -> bool | None:
        """Whether ``ref`` holds the commit ``sha``; None when that cannot be told."""
        if self.repo is None or not (_safe(sha) and _safe(ref)):
            return None
        if ref not in self._lines:
            code, out = _git(self.repo, "rev-list", ref, "--")
            self._lines[ref] = frozenset(out.split()) if code == 0 else None
        line = self._lines[ref]
        if line is None:
            return None
        return sha in line or (len(sha) < 40 and any(c.startswith(sha) for c in line))

    def own_ref(self) -> str | None:
        if self._own_ref is False:
            self._own_ref = _own_ref(self.repo) if self.repo is not None else None
        return self._own_ref  # type: ignore[return-value]


def commit(repo: Path | None, sha: str | None) -> dict[str, Any] | None:
    """The commit's full id, date and first line, when the repository holds it."""
    return Reader(repo).commit(sha)


def holds(repo: Path | None, sha: str, ref: str) -> bool | None:
    """Whether ``ref`` holds the commit ``sha``; None when that cannot be told."""
    return Reader(repo).holds(sha, ref)


def _step(sid: str, state: str, said: str, at: str | None = None, href: str | None = None) -> dict[str, Any]:
    return {"id": sid, "label": dict(STEPS)[sid], "state": state, "said": said, "at": at, "href": href}


def _run_step(run: dict[str, Any]) -> dict[str, Any]:
    """A CI run on a commit that holds the fix, as the CI step."""
    end = run.get("conclusion")
    state = "ok" if end == "success" else ("failing" if end else "look")
    return _step("ci", state, f"{run.get('name') or 'CI'} on {run['commit'][:9]}: {end or run.get('status')}",
                 at=run.get("at"))


def _ci(project: Any, git: Reader, sha: str) -> dict[str, Any]:
    from kernel.checks import store

    href = f"#/p/{project.pid}/checks"
    rows = store.results(project, "ci", limit=1)
    if not rows:
        return _step("ci", "not_measured", "CI is not read for this project: Health's CI check has not run", href=href)
    last = rows[-1]
    runs = last.get("runs") or []
    if not runs:
        return _step("ci", "not_measured", f"CI not read: {last.get('summary') or last.get('verdict')}",
                     at=last.get("at"), href=href)
    hit = next((r for r in runs if r.get("commit") and git.holds(sha, r["commit"])), None)
    if hit is not None:
        return _run_step(hit)
    return _step("ci", "waiting", f"no CI run read yet on a commit that holds it (newest read: "
                 f"{(runs[0].get('commit') or '?')[:9]})", at=last.get("at"), href=href)


def _own_ref(repo: Path) -> str | None:
    for ref in ("refs/remotes/origin/main", "refs/remotes/origin/HEAD", "refs/heads/main"):
        code, _ = _git(repo, "rev-parse", "--verify", "-q", ref)
        if code == 0:
            return ref
    return None


def stages(project: Any, rec: dict[str, Any], *, own: bool = False, git: Reader | None = None) -> list[dict[str, Any]]:
    """The six steps of one record (see the module's docstring). ``git``: a Reader shared by a page's records
    (``reader``), so their commits and lines are read once."""
    from kernel.signal_adapters import commit_id
    from kernel.signal_marks import told_step

    out = [_step("reported", "ok", f"said{' by ' + rec['who'] if rec.get('who') else ''}"
                 f"{' in ' + rec['path'] if rec.get('path') else ''}", at=rec.get("at"))]
    sha = commit_id(rec.get("fixed_commit"))
    if not sha:
        return _worded(out + _unfixed(rec), rec) + [told_step(project, rec, own=own)]
    git = git if git is not None else reader(project, own)
    c = git.commit(sha)
    out.append(_step("fix", "ok", f"{sha[:9]}: {c['subject']}" if c else f"{sha[:9]} (not in the code Rihmasto holds)",
                     at=c["at"] if c else None) | ({"plain": f"done: {c['subject']}"} if c else {}))
    full = c["sha"] if c else sha
    out.append(_ci(project, git, full) if project is not None else _step("ci", "not_measured", "no project"))
    out.append(_shipped(project, git, full, own, c is not None))
    out.append(_running(git, full, own))
    return _worded(out, rec) + [told_step(project, rec, own=own)]


def reader(project: Any, own: bool = False, records: list[dict[str, Any]] | None = None) -> Reader:
    """The Reader of the repository a project's records are fixed in (Rihmasto's own code for its own records),
    with ``records``' fix commits read at once."""
    from kernel import signal_detect as sd
    from kernel.store import REPO_ROOT

    repo = Path(REPO_ROOT) if own else ((sd.revision(project) or (None, None))[0] if project is not None else None)
    git = Reader(repo)
    git.read([r.get("fixed_commit") for r in records or []])
    return git


def _unfixed(rec: dict[str, Any]) -> list[dict[str, Any]]:
    """The steps after reported, for a record that names no fixing commit."""
    done = rec.get("status") in ("fixed", "closed")
    said = ("closed by its own record, with no commit named" if done else
            "not fixed yet" if rec.get("status") == "open" else "its source keeps no status")
    return [_step("fix", "look" if done else "waiting", said),
            *[_step(s, "waiting", "after a fix commit") for s in ("ci", "shipped", "running")]]


# Each step in a business owner's words: its name (``LABEL_PLAIN``) and its answer (``plain``), by its step and
# state; ``label`` and ``said`` keep the technical ones.
LABEL_PLAIN = {"reported": "Reported", "fix": "Fixed in the code", "ci": "Automatic checks",
               "shipped": "In the main version", "running": "Running", "told": "Said back"}
PLAIN = {("fix", "ok"): "done", ("fix", "look"): "closed, with no fix named",
         ("ci", "ok"): "passed on the fix", ("ci", "failing"): "failed on the fix", ("ci", "look"): "still running",
         ("ci", "not_measured"): "not read: Rihmasto does not read this project's automatic checks yet (Health says "
         "why)", ("shipped", "ok"): "yes", ("shipped", "waiting"): "not yet",
         ("shipped", "not_measured"): "cannot be told", ("running", "ok"): "yes, here",
         ("running", "waiting"): "not here yet",
         ("running", "not_measured"): "not known: nothing tells which version runs where it is used"}


def _worded(steps: list[dict[str, Any]], rec: dict[str, Any]) -> list[dict[str, Any]]:
    """The steps, each with its plain words beside the technical ones."""
    for s in steps:
        s["plain_label"] = LABEL_PLAIN[s["id"]]
        if s.get("plain"):
            continue
        if s["id"] == "reported":
            s["plain"] = "said" + (f" by {rec['who']}" if rec.get("who") else "")
        elif s["state"] == "waiting" and s["id"] in ("ci", "shipped", "running") and s["said"] == "after a fix commit":
            s["plain"] = "after it is fixed"
        elif s["id"] == "fix" and s["state"] == "waiting":
            s["plain"] = "not yet" if rec.get("status") == "open" else "its source does not say whether it is fixed"
        elif s["id"] == "ci" and s["state"] == "waiting":
            s["plain"] = "none has run on the fix yet"
        else:
            s["plain"] = PLAIN.get((s["id"], s["state"]), s["said"])
    return steps


def _shipped(project: Any, git: Reader, sha: str, own: bool, known: bool) -> dict[str, Any]:
    from kernel import signal_detect as sd

    if not known:
        return _step("shipped", "not_measured", "the commit is not in the code Rihmasto holds, so where it is cannot "
                     "be told")
    ref = git.own_ref() if own else (sd.revision(project) or (None, None))[1]
    if not ref:
        return _step("shipped", "not_measured", "no main line to compare with")
    inside = git.holds(sha, ref)
    short = ref.removeprefix("refs/remotes/").removeprefix("refs/heads/")
    where = f"the main line ({short})" if own else "its upstream main as last fetched"
    if inside is None:
        return _step("shipped", "not_measured", f"git could not say whether {where} holds it")
    return _step("shipped", "ok" if inside else "waiting", f"in {where}" if inside else f"not in {where} yet")


def _running(git: Reader, sha: str, own: bool) -> dict[str, Any]:
    if not own:
        return _step("running", "not_measured", "nothing records which commit runs where it is used: a release "
                     "through Rihmasto, or a probe that reports its version, would say")
    live = git.holds(sha, "HEAD")      # own records: the Reader reads the code this cockpit runs
    if live is None:
        return _step("running", "not_measured", "this cockpit does not run from a git checkout")
    return _step("running", "ok" if live else "waiting", "this cockpit runs it" if live else "not running here yet")


def summary(steps: list[dict[str, Any]]) -> str:
    """The furthest step reached, in words; whether the reporter was told is its own clause, after it."""
    loop = [s for s in steps if s["id"] != "told"]
    told = next((s for s in steps if s["id"] == "told"), None)
    reached = "reported"
    for s in loop:
        if s["state"] != "ok":
            break
        reached = s["label"].lower()
    nxt = next((s for s in loop if s["state"] != "ok"), None)
    out = f"reached {reached}" + (f"; next: {nxt['label'].lower()} ({nxt['said']})" if nxt else "; running")
    return out + (f"; told: {told['said']}" if told else "")


__all__ = ["STEPS", "Reader", "commit", "holds", "reader", "stages", "summary"]
