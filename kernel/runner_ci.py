"""The test commands a project's own CI states, each with the folder it runs in and the line that says so (F4).

A project's GitHub Actions workflows (``.github/workflows/*.yml``) are read at a revision of its repository, by rule
and with no YAML library:

- each step's ``run:`` (one line, or a ``|`` or ``>`` block of lines);
- the folder the step runs in: its own ``working-directory:``, else the one its job's ``defaults: run:`` names, else
  the workflow's; a ``cd <folder> &&`` in front of the command, or a ``cd <folder>`` line before it in the same
  block, moves it further;
- only the lines that run tests are kept: pytest, unittest, tox, nox, go test, cargo test, npm/yarn/pnpm test,
  mvn/gradle test, make test or check, or a script called with ``test`` as its last word; never a line that installs
  them (``pip install pytest``).

Each is kept with its file and line, so the record can say "stated in .github/workflows/verify.yml:40". Nothing
runs: git is only read, and what was read is remembered per repository and commit.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

FOLDER = ".github/workflows/"
MAX_FILES = 12
MAX_TEXT = 200_000
KEEP = 64            # repositories and commits remembered
_KEY = re.compile(r"^(\s*)(-\s+)?([A-Za-z_][\w-]*)\s*:\s*(.*)$")
_TEST = re.compile(r"\b(pytest|unittest|tox|nox|go test|cargo test|ctest)\b|\b(npm|yarn|pnpm|bun)( run)? test\b|"
                   r"\b(mvnw?|gradlew?)\b.*\b(test|verify|check)\b|\bmake (test|check)\b|\s(test|tests)$")
_CD = re.compile(r"^cd\s+(\S+)\s*(?:&&\s*(.*))?$")
# A line that installs tools (pip install ... pytest) names a test runner but runs no test (FR-HLT1)
_INSTALL = re.compile(r"^(?:python\d?(?:\.\d+)? -m |py -\d -m |uv )?(?:pip3?|npm|yarn|pnpm|bun|apt(?:-get)?|brew|"
                      r"choco|poetry|pipx|conda|gem|cargo) (?:install|add|ci|i)\b")
_BLOCK = ("|", ">", "|-", ">-", "|+", ">+")
_SEEN: dict[tuple[str, str], list[dict[str, Any]]] = {}


def folder(value: str) -> str | None:
    """A folder as a repository path: ``./agent/`` is ``agent``, ``.`` is the root (""); None for one outside the
    repository or made of an expression."""
    rel = value.strip().strip("'\"").replace("\\", "/")
    if "${{" in rel or "$" in rel or rel.startswith("/") or ":" in rel:
        return None
    parts = [p for p in rel.split("/") if p not in ("", ".")]
    return None if ".." in parts else "/".join(parts)


def _join(base: str, more: str) -> str | None:
    """``cd more`` from ``base``: None when it leaves the repository or is made of an expression."""
    text = more.strip().strip("'\"").replace("\\", "/")
    if "$" in text or text.startswith("/") or ":" in text:
        return None
    out = [p for p in base.split("/") if p]
    for part in text.split("/"):
        if part == "..":
            if not out:
                return None
            out.pop()
        elif part not in ("", "."):
            out.append(part)
    return "/".join(out)


def is_test(text: str) -> bool:
    return bool(_TEST.search(text)) and not _INSTALL.match(text)


def is_install(text: str) -> bool:
    """A line that installs what the project needs (``pip install -r requirements.txt``, ``npm ci``)."""
    return bool(_INSTALL.match(text))


def _commands(body: list[tuple[int, str]], cwd: str, keep: Any = is_test) -> list[dict[str, Any]]:
    """The test lines (or the lines ``keep`` takes) of one ``run:``, each with the folder it runs in after any ``cd``
    before it."""
    out: list[dict[str, Any]] = []
    for line_no, text in body:
        text = text.strip()
        m = _CD.match(text)
        if m:
            moved = _join(cwd, m.group(1))
            if moved is None:
                break                 # a folder made of an expression: what follows runs where nobody can say
            if not m.group(2):
                cwd = moved
                continue
            text, here = m.group(2).strip(), moved
        else:
            here = cwd
        if text and not text.startswith("#") and "${{" not in text and keep(text):
            out.append({"command": text, "cwd": here, "line": line_no})
    return out


def _block(lines: list[str], start: int, column: int) -> tuple[list[tuple[int, str]], int]:
    """A block scalar's lines (1-based line numbers) from ``start``, and where it ends."""
    body: list[tuple[int, str]] = []
    i = start
    while i < len(lines) and (not lines[i].strip() or len(lines[i]) - len(lines[i].lstrip()) > column):
        if lines[i].strip():
            body.append((i + 1, lines[i]))
        i += 1
    return body, i


class _Walk:
    """Where the reader is in a workflow: the job, its steps, the step, and the folders said so far."""

    def __init__(self) -> None:
        self.jobs: int | None = None
        self.job: int | None = None
        self.steps: int | None = None
        self.step: dict[str, Any] | None = None
        self.top = ""
        self.job_cwd: str | None = None
        self.found: list[dict[str, Any]] = []

    def _closes(self, column: int) -> None:
        """A plain key line at ``column`` ends the steps it is not inside, and opens a job when it names one."""
        if self.steps is not None and column <= self.steps:
            self.steps, self.step = None, None
        if self.jobs is not None and column > self.jobs and (self.job is None or column <= self.job):
            self.job, self.job_cwd, self.steps, self.step = column, None, None, None

    def _opens_step(self, column: int) -> bool:
        """A list item at ``column`` is a new step: one inside the steps, at no deeper level than the last."""
        return self.steps is not None and (self.step is None or column <= self.step["column"])

    def place(self, column: int, dash: bool, key: str) -> None:
        """Move to the job, the steps or the step a key line at ``column`` opens or closes."""
        if not dash:
            self._closes(column)
            if key == "jobs" and column == 0:
                self.jobs = column
            elif key == "steps":
                self.steps, self.step = column, None
        elif self._opens_step(column):          # a list deeper inside a step opens no step
            default = self.job_cwd if self.job_cwd is not None else self.top
            self.step = {"column": column, "cwd": None, "default": default, "runs": []}

    def cwd(self, column: int, value: str) -> None:
        said = folder(value)
        if said is None:
            said = "?"                # an expression: no line in that folder is kept
        if self.step is not None and column >= self.step["column"]:
            self.step["cwd"] = said
        elif self.job is not None:
            self.job_cwd = said
        else:
            self.top = said

    def run(self, body: list[tuple[int, str]]) -> None:
        if self.step is not None:
            self.step["runs"].append(body)
            self.found.append(self.step)


def _unquoted(value: str) -> str:
    """A one-line ``run:`` value without the quotes around it; a quote that ends a command (``-e ".[dev]"``) stays."""
    if len(value) > 1 and value[0] == value[-1] and value[0] in "'\"":
        return value[1:-1]
    return value


def steps(text: str, keep: Any = is_test) -> list[dict[str, Any]]:
    """Each test command (or line ``keep`` takes) one workflow's text runs: ``{"command", "cwd", "line"}`` in the order
    written."""
    lines = text.splitlines()
    walk = _Walk()
    i = 0
    while i < len(lines):
        raw = lines[i]
        i += 1
        m = _KEY.match(raw)
        if not m or raw.lstrip().startswith("#"):
            continue
        column = len(m.group(1)) + len(m.group(2) or "")
        key, value = m.group(3), m.group(4).split(" #")[0].strip()
        walk.place(column, bool(m.group(2)), key)
        if key == "working-directory":
            walk.cwd(column, value)
        elif key == "run" and walk.step is not None:
            if value in _BLOCK:
                body, i = _block(lines, i, column)
            else:
                body = [(i, _unquoted(value))]
            walk.run(body)
    out: list[dict[str, Any]] = []
    for step in {id(s): s for s in walk.found}.values():
        cwd = step["cwd"] if step["cwd"] is not None else step["default"]
        if cwd == "?":
            continue
        for body in step["runs"]:
            out += _commands(body, cwd, keep)
    return sorted(out, key=lambda r: r["line"])


def stated(repo: Path, rev: str, keep: Any = is_test) -> list[dict[str, Any]]:
    """Each test command (or line ``keep`` takes: ``is_install``) the workflows at ``rev`` of the repository ``repo``
    state, with ``file``, ``line`` and ``said``; [] when there is no such repository, revision or workflow."""
    from kernel.repo_structure import _git

    sha = _git(repo, "rev-parse", "--verify", "-q", f"{rev}^{{commit}}").decode("utf-8", "replace").strip()
    if not sha:
        return []
    key = (str(repo), sha if keep is is_test else f"{sha}:{keep.__name__}")
    if key in _SEEN:
        return _SEEN[key]
    names = _git(repo, "ls-tree", "--name-only", sha, FOLDER).decode("utf-8", "replace").splitlines()
    out: list[dict[str, Any]] = []
    for name in [n for n in names if n.endswith((".yml", ".yaml"))][:MAX_FILES]:
        text = _git(repo, "show", f"{sha}:{name}").decode("utf-8", "replace")
        if len(text) <= MAX_TEXT:
            out += [s | {"file": name, "said": f"stated in {name}:{s['line']}"} for s in steps(text, keep)]
    if len(_SEEN) >= KEEP:
        _SEEN.pop(next(iter(_SEEN)))
    _SEEN[key] = out
    return out
