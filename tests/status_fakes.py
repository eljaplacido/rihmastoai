"""A project with a work structure of its own, for the status area's tests (FR-STA1).

Everything is invented in a temp folder: a main git repository with a backlog, epics, CODEOWNERS, a decisions log,
a hand-over note, a CDK app, a skill that names a board kept outside git and a branch carrying an item code; a
git-ignored run folder added as a part, with a task manifest and a checkpoint; and a stand-in for the person's home
with one Claude Code session that ran in the main folder (its to-do list) and a memory note with next steps.
Nothing reads the person's own home or connects anywhere.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from kernel.lanes import GIT_ID
from test_project_origin import git  # noqa: F401  (a git call in a temp folder; this module's callers use it too)

BACKLOG = {
    "epics": [{"id": "E-1", "title": "Sign-in", "stage": "delivery", "owner": "Mira", "items": ["S1-1", "S1-2"]},
              {"id": "E-2", "title": "Reports", "stage": "defined", "owner": "Olli", "items": ["S1-3"]}],
    "items": [
        {"code": "S1-1", "title": "Log in with a one-time code", "status": "done", "owner": "Mira", "epic": "E-1"},
        {"code": "S1-2", "title": "Remember the device", "status": "doing", "owner": "Mira", "epic": "E-1"},
        {"code": "S1-3", "title": "Monthly report export", "status": "review", "owner": "Olli", "epic": "E-2"},
        {"code": "S1-4", "title": "Report filters", "status": "refine", "owner": "Olli", "epic": "E-2",
         "blocked": True, "blocked_reason": "waits for the data model"},
    ],
}
TASKS_MD = "# Tasks\n\n- [ ] Write the onboarding guide\n- [x] Set up CI\n- [~] Tidy the logging\n"
SKILL = ("---\nname: backlog-sync\n---\n# Backlog sync\n\nThe team's board lives at "
         "https://claude.ai/code/artifact/0000-board-example with the collections epics, items, lanes and updates.\n")
MANIFEST = {"tasks": [{"id": "T-001", "title": "Scaffold the service", "status": "complete", "depends_on": []},
                      {"id": "T-002", "title": "Add the import endpoint", "status": "in_progress",
                       "depends_on": ["T-001"]},
                      {"id": "T-003", "title": "Write the end-to-end tests", "status": "pending",
                       "depends_on": ["T-002"]}]}
CHECKPOINT = {"phases": {"0": {"name": "intake", "status": "complete", "decision": "PASS"},
                         "1": {"name": "build", "status": "complete", "decision": "CONDITIONAL PASS"},
                         "2": {"name": "verify", "status": "pending"}}}


def write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")


def main_repo(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    write(path, {"README.md": "# Bookings\n", "backlog.json": json.dumps(BACKLOG, indent=1), "TASKS.md": TASKS_MD,
                 ".github/CODEOWNERS": "* @mira\n/reports/ @olli\n",
                 "docs/decisions.md": "# Decisions\n\n- D-0001 Use one-time codes\n- D-0002 Keep reports monthly\n",
                 "docs/handover/2026-11-20_mira.md": "# Hand-over\n", "infra/cdk.json": "{}\n",
                 ".claude/skills/backlog-sync/SKILL.md": SKILL, ".gitignore": "runs/\n"})
    git(path, "add", "-A")
    git(path, *GIT_ID, "commit", "-q", "-m", "first")
    git(path, "branch", "s1-2-remember-device")
    return path


def run_folder(path: Path) -> Path:
    write(path, {"specs/task_manifest.json": json.dumps(MANIFEST, indent=1),
                 "pipeline/checkpoint.json": json.dumps(CHECKPOINT, indent=1), "output/notes.md": "# Notes\n"})
    return path


def claude_home(home: Path, cwd: Path) -> Path:
    """A stand-in for the person's home: one Claude Code session in ``cwd`` with a to-do list, and a memory note."""
    enc = "".join(c if c.isalnum() else "-" for c in str(cwd).rstrip("\\/"))
    d = home / ".claude" / "projects" / enc
    (d / "memory").mkdir(parents=True, exist_ok=True)
    todos = [{"content": "Wire the device token into the session", "status": "in_progress", "activeForm": "Wiring"},
             {"content": "Add a test for the expired code", "status": "pending", "activeForm": "Adding"},
             {"content": "Read the old login code", "status": "completed", "activeForm": "Reading"}]
    rows = [{"type": "user", "cwd": str(cwd), "message": {"role": "user", "content": "go"}},
            {"type": "assistant", "cwd": str(cwd), "message": {"role": "assistant", "content": [
                {"type": "tool_use", "name": "TodoWrite", "input": {"todos": todos}}]}}]
    (d / "abc-session.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    (d / "memory" / "project_next.md").write_text("# Where we are\n\n## Next steps\n- Ship the device memory "
                                                  "behind a flag\n- Ask Olli about the report columns\n",
                                                  encoding="utf-8")
    return home


def project(factory: Any, root: Path, title: str = "Bookings") -> tuple[Any, Path, Path, Path]:
    """The project, its main folder, its run part and the stand-in home."""
    main = main_repo(root / "bookings")
    run = run_folder(main / "runs" / "run-2")
    p = factory.new_project(title, mode="mixed", maturity="demo")
    p.update_meta(source_kind="adopted", upstream=str(main))
    p.write("adopted.json", {"source": str(main), "source_kind": "path", "default_branch": "main"})
    p.write("parts.json", [{"path": str(run), "label": "run 2", "kind": "folder"}])
    home = claude_home(root / "person", main)
    return p, main, run, home


def handoff(project: Any, task: str | None, at: str, to: str = "claude-code") -> dict[str, Any]:
    """A hand-off as kernel/agent_bridge.py records one: the person's channel message and the ledger record."""
    from kernel import agent_channel as ch

    msg = ch.post(project, author=ch.person("Dana Example", "developer"), kind="handoff",
                  text=f"Handed off to {to} (brief copied)", refs={"tasks": [task] if task else []})
    project.log("agent_handoff", {"to": to, "via": "copy", "person": "Dana Example", "persona": "developer",
                                  "change": task, "sha256": "0" * 64, "message": msg["id"]})
    return msg


def agent_reply(project: Any, text: str, task: str | None = None, harness: str = "claude-code") -> dict[str, Any]:
    """A coding agent's post in the project's channel (as its MCP tools post one)."""
    from kernel import agent_channel as ch

    return ch.post(project, author=ch.agent(harness, "Dana Example", "developer", harness), kind="progress",
                   text=text, refs={"tasks": [task] if task else []})


def write_rows(case: Any, w: dict[str, Any]) -> list[tuple[Any, ...]]:
    """The status area's signed writes for the write-route inventories (tests/test_brief_ln.py): a scan of the
    built project, a reply linked to a hand-off on it, and a model preset for every role."""
    b = w["built"]
    given = handoff(b, "T-001", b.factory.clock.stamp())
    reply = agent_reply(b, "Round 1 committed")
    return [("post_project_scan", "POST", f"/api/projects/{b.pid}/scan",
             lambda who, got: {"person": who, "persona": "developer"}),
            ("post_handoff_link", "POST", f"/api/projects/{b.pid}/handoffs/link",
             lambda who, got: {"handoff": given["id"], "message": reply["id"], "person": who, "persona": "developer"}),
            ("put_models_preset", "PUT", "/api/models/presets/use",
             lambda who, got: {"preset": "llama_cpp", "roles": "all", "person": who, "persona": "it"})]


__all__ = ["BACKLOG", "agent_reply", "claude_home", "handoff", "main_repo", "project", "run_folder", "write_rows"]
