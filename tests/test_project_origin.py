"""Where a project lives (F3, FR-WHR1): kernel/project_origin.py, kernel/origin_files.py, kernel/origin_sessions.py,
the machines' aliases and runner labels (kernel/machines.py) and kernel/checks/repo_of.py.

Every repository, folder, machine and session here is invented in a temp folder; nothing reads the person's own
home or connects anywhere.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))
sys.path.insert(0, HERE)

from factory_fakes import FactoryTestCase  # noqa: E402
from test_cockpit import CockpitTestCase  # noqa: E402

from kernel import machines, origin_files, origin_sessions, project_origin  # noqa: E402
from kernel.assistant import ask  # noqa: E402
from kernel.checks.repo_of import repo_of  # noqa: E402
from kernel.cli import main  # noqa: E402
from kernel.lanes import GIT_ID  # noqa: E402
from kernel.learn import factory_project  # noqa: E402

DANA = {"person": "Dana Example", "persona": "developer"}

WORKFLOW = """name: CI
on:
  push:
    branches: [main]
  pull_request:
jobs:
  test:
    runs-on: ubuntu-latest
  nightly:
    runs-on: [self-hosted, windows, build-box]
  deploy-prod:
    runs-on: ubuntu-latest
    environment: production
"""
FILES = {
    ".github/workflows/ci.yml": WORKFLOW,
    "infra/terraform/environments/dev/main.tf": 'provider "google" {\n  region = "europe-north1"\n}\n',
    "infra/terraform/modules/cloudsql/main.tf": 'terraform {\n  required_providers {\n    aws = {\n'
                                                '      source = "hashicorp/aws"\n    }\n  }\n}\n',
    "aws/cdk/cdk.json": "{}\n",
    "apps/server/Dockerfile": "FROM python:3.12\n",
    "tests/fixtures/sample/Dockerfile": "FROM scratch\n",
    "DEPLOY.md": "# Deploying\n",
    "README.md": "# Shop\n",
}


def git(cwd: Path, *args: str) -> str:
    return subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True).stdout.decode().strip()


def repo(path: Path, files: dict[str, str] | None = None, origin: str | None = None) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    git(path, "init", "-q", "-b", "main")
    for rel, text in (files or {"README.md": "x\n"}).items():
        (path / rel).parent.mkdir(parents=True, exist_ok=True)
        (path / rel).write_text(text, encoding="utf-8")
    git(path, "add", "-A")
    git(path, *GIT_ID, "commit", "-q", "-m", "first")
    if origin:
        git(path, "remote", "add", "origin", origin)
    return path


def tree_hash(*roots: Path) -> str:
    h = hashlib.sha256()
    for root in roots:
        for p in sorted(root.rglob("*")):
            if p.is_file():
                h.update(str(p).encode() + p.read_bytes() + str(p.stat().st_mtime_ns).encode())
    return h.hexdigest()


class OriginTestCase(FactoryTestCase):
    def setUp(self) -> None:
        super().setUp()
        project_origin.clear_cache()
        self.root = Path(tempfile.mkdtemp(dir=self.tmp))

    def adopted(self, title: str, source: str, **adopted: object):
        p = self.new(title=title)
        kind = "url" if project_origin.is_address(source) else "path"
        p.update_meta(source_kind="adopted", upstream=source)
        p.write("adopted.json", {"source": source, "source_kind": kind, "default_branch": "main"} | adopted)
        return p


class FoldersAndOriginTest(OriginTestCase):
    def test_FR_WHR1_AC_1_folders_are_the_main_source_the_working_copy_and_every_part_said_with_where_they_are(self):
        main = repo(self.root / "shop", origin="https://github.com/acme/shop.git")
        deploy = repo(self.root / "shop-deploy")
        p = self.adopted("Shop", str(main))
        p.write("parts.json", [{"path": str(deploy), "label": "deploy", "kind": "git"},
                               {"path": str(self.root / "gone" / "elsewhere"), "label": "laptop copy",
                                "machine": "laptop"}])
        found = project_origin.folders(p)
        self.assertEqual([(f["label"], f["role"], f["here"], f["kind"]) for f in found],
                         [("main", "main", True, "git"), ("deploy", "part", True, "git"),
                          ("laptop copy", "part", False, None)])
        r = project_origin.resolve(p, home=self.root / "nobody", sessions=False)
        self.assertEqual(r["machines"]["on"][r["machines"]["this"]["machine"] or "this computer"],
                         ["main folder", "deploy folder"])
        self.assertTrue(any("(it is on laptop)" in c for c in r["machines"]["cannot_see"]))
        self.assertIn("2 of 3 folder(s) on this computer", r["said"])

    def test_FR_WHR1_AC_1_a_project_adopted_from_an_address_is_read_from_its_mirror(self):
        src = repo(self.root / "src", FILES)
        p = self.adopted("Remote shop", "https://github.com/acme/shop")
        git(self.root, "clone", "-q", "--bare", str(src), str(p.path("repo.git")))
        self.assertEqual(project_origin.folders(p), [])
        r = project_origin.resolve(p, home=self.root / "nobody", sessions=False)
        self.assertEqual(r["mirror"]["path"], str(p.path("repo.git")))
        self.assertEqual({c["folder"] for c in r["ci"]}, {"main (mirror)"})
        self.assertIn("terraform", {d["kind"] for d in r["deploy"]})
        self.assertEqual((r["origin"]["kind"], r["origin"]["slug"]), ("github", "acme/shop"))

    def test_FR_WHR1_AC_2_the_origin_is_followed_through_a_local_folder_and_classified(self):
        hub = repo(self.root / "hub", origin="git@github.com:acme/shop.git")
        main = repo(self.root / "shop", origin=str(hub))
        git(main, "update-ref", "refs/remotes/origin/trunk", "HEAD")
        git(main, "symbolic-ref", "refs/remotes/origin/HEAD", "refs/remotes/origin/trunk")
        p = self.adopted("Shop", str(main), default_branch="feature/x")
        org = project_origin.origin(p)
        self.assertEqual((org["kind"], org["slug"], org["via"]), ("github", "acme/shop", str(hub)))
        self.assertIn("origin of its folder", org["source"])
        b = project_origin.branches(p, project_origin.folders(p)[0])
        self.assertEqual((b["default"], b["adopted"], b["current"]), ("trunk", "feature/x", "main"))
        self.assertEqual(repo_of(p)["slug"], "acme/shop")
        lone = self.adopted("Lone", str(repo(self.root / "lone")))
        self.assertEqual(project_origin.origin(lone)["kind"], "local")
        self.assertIn("no remote", repo_of(lone)["why"])
        cases = {"https://gitlab.com/team/app.git": ("gitlab", "team/app"),
                 "https://dev.azure.com/org/proj/_git/app": ("azure_devops", "org/proj"),
                 "https://git.example.org/app": ("remote", None), "C:/dev/app": ("local", None), "": ("none", None)}
        for url, (kind, slug) in cases.items():
            got = project_origin.classify(url)
            self.assertEqual((got["kind"], got.get("slug")), (kind, slug), url)

    def test_FR_WHR1_AC_2_an_origin_on_a_machine_over_ssh_is_said_and_resolved_once_the_machine_is_known(self):
        p = self.adopted("Tools", str(repo(self.root / "tools")), origin="build-server:Desktop/tools")
        r = project_origin.resolve(p, home=self.root / "nobody", sessions=False)
        self.assertEqual((r["origin"]["kind"], r["origin"]["host"], r["origin"]["registered"]),
                         ("machine", "build-server", False))
        self.assertTrue(any("add the machine build-server" in c for c in r["machines"]["cannot_see"]))
        self.assertIsNone(repo_of(p)["slug"])
        self.assertIn("over ssh", repo_of(p)["why"])
        machines.add(self.factory, {"name": "builder", "reach": "ssh", "address": "me@build-server"}, **DANA)
        r = project_origin.resolve(p, home=self.root / "nobody", sessions=False)
        self.assertEqual((r["origin"]["machine"], r["origin"]["registered"]), ("builder", True))
        self.assertIn("origin", r["machines"]["on"]["builder"])
        self.assertFalse(any("add the machine" in c for c in r["machines"]["cannot_see"]))


class MachinesTest(OriginTestCase):
    def test_FR_WHR1_AC_3_a_machine_keeps_its_other_names_and_runner_labels_and_is_found_by_any_of_them(self):
        machines.add(self.factory, {"name": "gx", "reach": "ssh", "address": "me@gx-box", "aliases": "dgx, spark",
                                    "labels": ["build-box"]}, **DANA)
        for word in ("gx", "DGX", "spark", "build-box", "gx-box"):
            self.assertEqual(machines.resolve(self.factory, word)["name"], "gx", word)
        self.assertIsNone(machines.resolve(self.factory, "self-hosted"))
        self.assertIsNone(machines.resolve(self.factory, "laptop"))
        machines.add(self.factory, {"name": "gx", "note": "the desk box"}, **DANA)          # the rest is kept
        self.assertEqual(machines.get(self.factory, "gx")["aliases"], ["dgx", "spark"])
        refusals = ({"name": "lap", "labels": "self-hosted"}, {"name": "lap", "aliases": "spark"},
                    {"name": "lap", "aliases": "Not A Name!"})
        for bad, why in zip(refusals, ("names no one machine", "already names the machine gx", "not a machine's")):
            with self.assertRaisesRegex(machines.MachineRefused, why):
                machines.add(self.factory, bad, **DANA)
        own = factory_project(self.factory).path("ledger.jsonl").read_text(encoding="utf-8")
        self.assertIn('"aliases"', own)
        self.assertNotIn("gx-box", own)

    def test_FR_WHR1_AC_3_the_command_line_and_ask_rihma_give_aliases_and_labels(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(io.StringIO()):
            code = main(["--home", str(self.factory.home), "machines", "add", "gx", "--reach", "hand",
                         "--alias", "dgx", "--label", "build-box", "--person", "Dana Example",
                         "--persona", "developer"])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(buf.getvalue())["machine"]["labels"], ["build-box"])
        p = self.new(title="Webshop")
        out = ask(self.factory, "add the machine dgx2, reached by ssh me@dgx2, linux, also known as spark and "
                                "lab-box, runner label lab-runner", persona="developer", project_id=p.pid, model=None)
        self.assertEqual(out["propose"][0]["args"], {"name": "dgx2", "reach": "ssh", "address": "me@dgx2",
                                                     "os": "linux", "aliases": ["spark", "lab-box"],
                                                     "labels": ["lab-runner"]})
        self.assertIn("also known as dgx", ask(self.factory, "which machines do I have?", persona="developer",
                                               project_id=p.pid, model=None)["answer"])


class MachinesRouteTest(CockpitTestCase):
    def test_FR_WHR1_AC_3_the_machines_route_takes_aliases_and_labels_signed(self):
        status, body, _ = self.call("POST", "/api/machines", {"name": "gx", "reach": "hand", "aliases": "dgx",
                                                              "labels": "build-box", **DANA})
        self.assertEqual(status, 200, body)
        status, body, _ = self.call("GET", "/api/machines")
        self.assertEqual((body["machines"][0]["aliases"], body["machines"][0]["labels"]), (["dgx"], ["build-box"]))
        status, body, _ = self.call("POST", "/api/machines", {"name": "lap", "labels": "linux", **DANA})
        self.assertEqual(status, 400, body)


class FilesTest(OriginTestCase):
    def test_FR_WHR1_AC_4_ci_and_deploy_targets_are_read_from_the_files_by_rule(self):
        main = repo(self.root / "shop", FILES | {"node_modules/pkg/Dockerfile": "FROM node\n"})
        machines.add(self.factory, {"name": "desk", "labels": ["build-box"]}, **DANA)
        p = self.adopted("Shop", str(main))
        r = project_origin.resolve(p, home=self.root / "nobody", sessions=False)
        (gha,) = r["ci"]
        (w,) = gha["workflows"]
        self.assertEqual((gha["kind"], w["name"], w["triggers"]), ("github_actions", "CI", ["push", "pull_request"]))
        self.assertEqual(w["jobs"], ["test", "nightly", "deploy-prod"])
        self.assertEqual([(x["hosted"], x["machine"]) for x in w["runners"]],
                         [("github", None), ("self-hosted", "desk")])
        self.assertEqual((w["deploy_jobs"], w["environments"]), (["deploy-prod"], ["production"]))
        kinds = {d["kind"]: d for d in r["deploy"]}
        self.assertEqual(kinds["terraform"]["detail"], {"providers": ["aws", "google"], "environments": ["dev"],
                                                        "modules": ["cloudsql"]})
        self.assertEqual(kinds["dockerfile"]["paths"], ["apps/server/Dockerfile"])      # fixtures, node_modules out
        self.assertEqual(kinds["cdk"]["dirs"], ["aws/cdk"])
        self.assertEqual(kinds["deploy_doc"]["paths"], ["DEPLOY.md"])
        self.assertEqual(kinds["workflow"]["detail"], {"jobs": ["deploy-prod"], "environments": ["production"]})
        self.assertIn("CI .github/workflows/ci.yml", r["machines"]["on"]["desk"])
        self.assertIn("CI: GitHub Actions", r["said"])

    def test_FR_WHR1_AC_4_a_workflow_with_an_unknown_self_hosted_runner_says_which_label_to_give(self):
        text = "name: Nightly\non: [workflow_dispatch]\njobs:\n  gates:\n    runs-on:\n      - self-hosted\n" \
               "      - lab-pc\n"
        w = origin_files.workflow(text, ".github/workflows/n.yml", self.factory, [])
        self.assertEqual((w["triggers"], w["runners"][0]["labels"], w["runners"][0]["machine"]),
                         (["workflow_dispatch"], ["self-hosted", "lab-pc"], None))
        main = repo(self.root / "lab", {".github/workflows/n.yml": text})
        r = project_origin.resolve(self.adopted("Lab", str(main)), home=self.root / "nobody", sessions=False)
        self.assertTrue(any("give a machine the label lab-pc" in c for c in r["machines"]["cannot_see"]))


class SessionsTest(OriginTestCase):
    def session(self, home: Path, dirname: str, cwd: Path, name: str = "s1") -> Path:
        d = home / ".claude" / "projects" / dirname
        d.mkdir(parents=True, exist_ok=True)
        rows = [{"type": "summary", "summary": "x"}, {"type": "user", "cwd": str(cwd), "timestamp": "2026-11-30T10:00Z"},
                {"type": "assistant", "cwd": str(cwd)}]
        (d / f"{name}.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows), encoding="utf-8")
        return d

    def test_FR_WHR1_AC_5_claude_code_and_cursor_sessions_of_the_main_folder_and_every_part_are_matched_by_cwd(self):
        main = repo(self.root / "work" / "shop")
        part = repo(self.root / "work" / "shop_api")
        twin = self.root / "work" / "shop.x"                  # encodes like a folder inside shop, but is not
        twin.mkdir()
        p = self.adopted("Shop", str(main))
        p.write("parts.json", [{"path": str(part), "label": "api", "kind": "git"}])
        home, appdata = self.root / "home", self.root / "appdata"
        enc = origin_sessions.encode
        self.session(home, enc(str(main)), main)
        self.session(home, enc(str(part / "src")), part / "src")
        self.session(home, enc(str(twin)), twin)
        self.session(home, enc(str(main.parent)), main.parent)
        self.session(home, enc(str(self.root / "other")), self.root / "other")
        ws = appdata / "Cursor" / "User" / "workspaceStorage" / "abc"
        ws.mkdir(parents=True)
        (ws / "workspace.json").write_text(json.dumps({"folder": main.as_uri()}), encoding="utf-8")
        (home / ".cursor" / "projects" / origin_sessions._cursor_slug(part) / "agent-transcripts").mkdir(parents=True)
        s = project_origin.resolve(p, home=home, appdata=appdata, files=False)["sessions"]
        got = sorted((r["folder"], r["match"], Path(r["dir"]).name) for r in s["claude_code"]["found"])
        self.assertEqual(got, sorted([("main", "same", enc(str(main))), ("api", "inside", enc(str(part / "src"))),
                                      ("main", "parent", enc(str(main.parent)))]))
        self.assertEqual([(r["folder"], r["match"]) for r in s["cursor"]["found"]], [("main", "same")])
        self.assertEqual([r["folder"] for r in s["cursor"]["transcripts"]], ["api"])
        empty = project_origin.resolve(p, home=self.root / "nobody", files=False)["sessions"]
        self.assertIn("keeps no sessions", empty["claude_code"]["why"])


class IndexTest(OriginTestCase):
    def test_FR_WHR1_AC_6_any_folder_finds_its_project_the_most_specific_first_and_nothing_is_written(self):
        main = repo(self.root / "softwarefactory" / "factoryctl",
                    {".gitignore": "build/\n", ".github/workflows/ci.yml": WORKFLOW})
        run = main / "build" / "run-2"
        run.mkdir(parents=True)
        a = self.adopted("Factoryctl", str(main))
        b = self.new(title="Run two")
        b.write("parts.json", [{"path": str(run), "label": "run 2", "kind": "folder"}])
        self.assertEqual(project_origin.project_of(self.factory, run / "gates")["pid"], b.pid)
        hit = project_origin.project_of(self.factory, main / "src")
        self.assertEqual((hit["pid"], hit["match"]), (a.pid, "inside"))
        self.assertEqual(project_origin.project_of(self.factory, main)["match"], "same")
        self.assertIsNone(project_origin.project_of(self.factory, self.root / "softwarefactory"))
        before = tree_hash(self.factory.home, self.root)
        project_origin.resolve(a, home=self.root / "nobody")
        project_origin.folder_index(self.factory, fresh=True)
        self.assertEqual(tree_hash(self.factory.home, self.root), before)


if __name__ == "__main__":
    import unittest

    unittest.main()
