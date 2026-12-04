"""Folders where work happens that no project claims (FR-PRT1-AC-4, AC-5): kernel/unclaimed_folders.py finds them from
coding-agent sessions and repositories beside a project's, with the project each likely belongs to; a person adds it
as a part or says it is not a project, signed; Ask Rihma, the cockpit and the command line say the same."""

from __future__ import annotations

import contextlib
import io
import json
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import project_origin, project_parts  # noqa: E402
from kernel import unclaimed_folders as uf  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402
from kernel.local_agents import _norm  # noqa: E402
from kernel.source_guard import ROOTS_ENV  # noqa: E402

ORIGIN = "https://github.com/example-org/orders.git"


def repo(path: Path, origin: str | None = None) -> Path:
    path.mkdir(parents=True)
    subprocess.run(["git", "init", "-q", "-b", "main"], cwd=path, check=True)
    (path / "README.md").write_text(path.name, encoding="utf-8")
    subprocess.run(["git", "add", "-A"], cwd=path, check=True)
    subprocess.run(["git", *GIT_ID, "commit", "-q", "-m", "start"], cwd=path, check=True)
    if origin:
        subprocess.run(["git", "remote", "add", "origin", origin], cwd=path, check=True)
    return path


def session(user: Path, name: str, cwd: Path) -> None:
    """A Claude Code session that worked in ``cwd`` (its first rows, as Claude Code writes them)."""
    folder = user / ".claude" / "projects" / name
    folder.mkdir(parents=True, exist_ok=True)
    rows = [{"type": "user", "cwd": str(cwd), "message": {"content": "hi"}}, {"type": "assistant", "cwd": str(cwd)}]
    (folder / "s1.jsonl").write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")


def cursor(appdata: Path, name: str, opened: Path) -> None:
    """A Cursor workspace that opened ``opened``."""
    folder = appdata / "Cursor" / "User" / "workspaceStorage" / name
    folder.mkdir(parents=True)
    (folder / "workspace.json").write_text(json.dumps({"folder": opened.as_uri()}), encoding="utf-8")


def machine(case: FactoryTestCase) -> dict:
    """A project with its repository; a clone of it elsewhere (a Claude Code session), a repository beside it, the
    folder holding it (Cursor) and the project's own folder (a session too, claimed); the user's home and app data."""
    case.enterContext(mock.patch.dict(os.environ, {ROOTS_ENV: str(case.tmp)}))
    case.enterContext(mock.patch.object(uf, "temporary", lambda norm: False))   # the test's folders sit in TEMP
    project_origin.clear_cache()
    work = case.tmp / "work"
    main_repo = repo(work / "orders", ORIGIN)
    project = case.new(title="Orders")
    project.update_meta(upstream=str(main_repo))
    clone = repo(case.tmp / "laptop-copy" / "orders-hotfix", ORIGIN)
    beside = repo(work / "deploy-scripts")
    user, appdata = case.tmp / "user", case.tmp / "appdata"
    session(user, "c-laptop-copy", clone)
    session(user, "c-orders", main_repo)
    cursor(appdata, "abc123", work)
    return {"project": project, "main": main_repo, "clone": clone, "beside": beside, "work": work, "user": user,
            "appdata": appdata}


def rows(case: FactoryTestCase, m: dict) -> dict:
    got = uf.candidates(case.factory, m["user"], appdata=m["appdata"])
    return {r["path"]: r for r in got["folders"]}


class UnclaimedFoldersTest(FactoryTestCase):
    def test_FR_PRT1_AC_4_folders_with_recent_work_that_no_project_claims_are_found_with_their_likely_project(self):
        m = machine(self)
        found = rows(self, m)
        clone, beside, work = _norm(m["clone"]), _norm(m["beside"]), _norm(m["work"])
        self.assertEqual(set(found), {clone, beside, work}, found)          # the project's own folder is claimed
        self.assertEqual((found[clone]["seen"], found[clone]["guess"]["how"]), ("claude_code", "same_origin"))
        self.assertIn("same origin", found[clone]["guess"]["basis"])
        self.assertEqual((found[work]["seen"], found[work]["guess"]["how"]), ("cursor", "parent"))
        self.assertEqual(found[beside]["seen"], "next_to")
        self.assertEqual(found[clone]["guess"]["project"], m["project"].pid)
        self.assertEqual(found[clone]["question"], f"Which project does {clone} belong to?")
        self.assertEqual([o["id"] for o in found[clone]["options"]], ["add_part", "another", "adopt", "not_a_project"])
        got = uf.candidates(self.factory, m["user"], appdata=m["appdata"])
        self.assertEqual(got["scope"], "platform")
        project_parts.add(m["project"], str(m["clone"]), person="Aino", persona="developer")   # added: claimed
        self.assertNotIn(clone, rows(self, m))

    def test_FR_PRT1_AC_5_not_a_project_is_signed_kept_and_never_asked_again(self):
        m = machine(self)
        beside = _norm(m["beside"])
        with self.assertRaises(DecisionRefused):
            uf.dismiss(self.factory, str(m["beside"]), person="assistant", persona="developer")
        uf.dismiss(self.factory, str(m["beside"]), person="Aino", persona="developer", reason="old scripts")
        self.assertNotIn(beside, rows(self, m))
        kept = uf.dismissed(self.factory)
        self.assertEqual((kept[0]["norm"], kept[0]["by"]), (beside, "Aino"))
        from kernel.learn import factory_project

        rec = [r["event"]["payload"] for r in factory_project(self.factory).ledger().records()
               if r["event"]["kind"] == "folder_unclaimed_dismissed"]
        self.assertEqual((rec[-1]["person"], rec[-1]["reason"]), ("Aino", "old scripts"))

    def test_FR_PRT1_AC_4_ask_rihma_names_the_folders_and_proposes_the_part_and_the_dismissal(self):
        m = machine(self)
        with mock.patch("pathlib.Path.home", return_value=m["user"]), \
                mock.patch.dict(os.environ, {"APPDATA": str(m["appdata"]), "XDG_CONFIG_HOME": str(m["appdata"])}):
            a = ask(self.factory, "Which folders belong to no project?", persona="developer")
            self.assertEqual((a["by"], a["navigate"]["control"]), ("rule", "unclaimed_folder"))
            self.assertIn("orders-hotfix", a["answer"])
            ops = [(p["args"]["op"], p["args"].get("path"), p["args"].get("project")) for p in a["propose"]]
            self.assertIn(("add_part", _norm(m["clone"]), m["project"].pid), [(o, _norm(p or ""), j) for o, p, j in ops])
            self.assertIn("dismiss_folder", {o for o, _, _ in ops})
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(main(["--home", str(self.factory.home), "folders", "unclaimed"]), 0)
        self.assertIn(_norm(m["clone"]), {r["path"] for r in json.loads(out.getvalue())["folders"]})


class UnclaimedStartHereTest(FactoryTestCase):
    def test_FR_PRT1_AC_4_start_here_nudges_once_toward_the_folders_no_project_claims(self):
        m = machine(self)
        with mock.patch("pathlib.Path.home", return_value=m["user"]),                 mock.patch.dict(os.environ, {"APPDATA": str(m["appdata"]), "XDG_CONFIG_HOME": str(m["appdata"])}):
            for pid in (m["project"].pid, None):
                a = ask(self.factory, "What should I do here?", persona="developer", project_id=pid)
                self.assertIn("3 folders where you worked belong to no project", a["answer"])
                nudge = [s for s in a.get("steps") or [] if s.get("navigate", {}).get("control") == "unclaimed_folder"]
                self.assertEqual(len(nudge), 1, a.get("steps"))
                self.assertEqual(nudge[0]["navigate"]["route"], "#/projects")
            self.assertEqual(a["navigate"], {"route": "#/projects", "control": "unclaimed_folder"})   # no project
            for path in (m["clone"], m["beside"], m["work"]):
                uf.dismiss(self.factory, str(path), person="Aino", persona="developer", reason="not one")
            a = ask(self.factory, "What should I do here?", persona="developer", project_id=m["project"].pid)
        self.assertNotIn("belong to no project", a["answer"])                # none left: no nudge
        self.assertFalse(a.get("steps"))


class UnclaimedRoutesTest(CockpitTestCase):
    def test_FR_PRT1_AC_5_the_cockpit_lists_the_folders_and_dismisses_one_signed(self):
        m = machine(self)
        with mock.patch("pathlib.Path.home", return_value=m["user"]), \
                mock.patch.dict(os.environ, {"APPDATA": str(m["appdata"]), "XDG_CONFIG_HOME": str(m["appdata"])}):
            status, got, _ = self.call("GET", "/api/folders/unclaimed?days=30")
            self.assertEqual((status, got["days"]), (200, 30), got)
            self.assertIn(_norm(m["beside"]), {r["path"] for r in got["folders"]})
            body = {"path": str(m["beside"]), "reason": "old scripts"}
            self.assertEqual(self.call("POST", "/api/folders/unclaimed/dismiss",
                                       body | {"person": "assistant", "persona": "developer"})[0], 403)
            status, out, _ = self.call("POST", "/api/folders/unclaimed/dismiss",
                                       body | {"person": "Aino", "persona": "developer"})
            self.assertEqual((status, out["scope"]), (200, "platform"), out)
            self.assertNotIn(_norm(m["beside"]), {r["path"] for r in self.call("GET", "/api/folders/unclaimed")[1]
                                                  ["folders"]})


if __name__ == "__main__":
    unittest.main()
