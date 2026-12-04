"""FR-DEV3-AC-1, FR-DEV3-AC-4, FR-DEV3-AC-5 and FR-DEV3-AC-6: Development now, a project's view and the top page.

This computer: a project adopted from a git working copy, a Claude Code session that ran pytest, a Codex session,
a VS Code workspace and a JetBrains recent project naming its folder, all in a temp home. Other machines: their
events in the buffer (read over a fake ssh, or posted). Attribution by the origin, a part, a mapped folder, the
folder above, and an unknown folder; the Swarm's lanes; who may write. Nothing connects anywhere."""

from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import subprocess
import sys
import time
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from devlive_fakes import REMOTE_CWD, ProbeHere, event, machine, remote_home  # noqa: E402
from factory_fakes import FactoryTestCase  # noqa: E402
from swarm_fixture import claude_session, now_utc  # noqa: E402

from kernel import (  # noqa: E402
    agent_sessions,
    devlive,
    devlive_across,
    devlive_contract,
    devlive_reading,
    devlive_remote,
    devlive_store,
    devlive_view,
    project_origin,
    scope_table,
    swarm,
)
from kernel.canon import DecisionRefused  # noqa: E402
from kernel.store import Factory, FixedClock  # noqa: E402

SID = "1a2b3c4d-1111-4222-8333-444455556666"


def tree(root: Path) -> str:
    h = hashlib.sha256()
    for p in sorted(root.rglob("*")):
        if p.is_file() and ".git" not in p.parts:
            h.update(str(p).encode() + p.read_bytes())
    return h.hexdigest()


def git(folder: Path, *args: str) -> None:
    subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=folder, check=True,
                   capture_output=True)


class ViewCase(FactoryTestCase):
    def setUp(self):
        super().setUp()
        self.now = now_utc()
        self.clock = FixedClock(self.now.strftime("%Y-%m-%dT%H:%M:%SZ"))
        self.factory = Factory(self.tmp / "home", clock=self.clock)
        project_origin.clear_cache()
        agent_sessions.clear_cache()
        devlive.clear_cache()
        self.agent_home = self.tmp / "person"
        sub = ("AppData", "Roaming") if sys.platform == "win32" else (
            ("Library", "Application Support") if sys.platform == "darwin" else (".config",))
        self.appdata = self.agent_home.joinpath(*sub)
        (self.agent_home / ".claude" / "projects").mkdir(parents=True)
        env = mock.patch.dict(os.environ, {"RIHMA_AGENTS_HOME": str(self.agent_home), "APPDATA": str(self.appdata)})
        env.start()
        self.addCleanup(env.stop)
        self.main = self.tmp / "work" / "shop"
        self.main.mkdir(parents=True)
        self.p = self.new(title="Shop")
        self.p.update_meta(source_kind="adopted", upstream=str(self.main))
        self.p.write("adopted.json", {"source": str(self.main), "source_kind": "path"})

    def stamp(self, minutes_ago: float = 1) -> str:
        return (self.now - dt.timedelta(minutes=minutes_ago)).strftime("%Y-%m-%dT%H:%M:%SZ")


class ThisComputerTest(ViewCase):
    def make_local(self) -> None:
        git(self.main, "init", "-q")
        (self.main / "app.py").write_text("print(1)\n", encoding="utf-8")
        git(self.main, "add", "-A")
        git(self.main, "commit", "-q", "-m", "first")
        git(self.main, "branch", "feat-cart")
        (self.main / "app.py").write_text("print(2)\n", encoding="utf-8")       # uncommitted
        path = claude_session(self.agent_home, self.main, SID, started=self.now - dt.timedelta(hours=1),
                              last=self.now - dt.timedelta(minutes=1), touched=[self.main / "app.py"],
                              title="Add the cart")
        text = path.read_text(encoding="utf-8").replace("python -m unittest discover -s tests", "python -m pytest -q")
        text = text.replace('"content": "OK"', '"content": "=== 41 passed, 2 failed in 3.10s ==="')
        path.write_text(text, encoding="utf-8")
        os.utime(path, ((self.now - dt.timedelta(minutes=1)).timestamp(),) * 2)
        codex = self.agent_home / ".codex" / "sessions" / "2026" / "12" / "02" / "rollout-2026-12-02-codex1.jsonl"
        codex.parent.mkdir(parents=True)
        codex.write_text(json.dumps({"type": "session_meta", "payload": {"id": "codex-1", "cwd": str(self.main),
                                                                         "git": {"branch": "feat-cart"},
                                                                         "timestamp": self.stamp(20)}}) + "\n",
                         encoding="utf-8")
        ws = self.appdata / "Code" / "User" / "workspaceStorage" / "abc123" / "workspace.json"
        ws.parent.mkdir(parents=True)
        ws.write_text(json.dumps({"folder": self.main.as_uri()}), encoding="utf-8")
        jb = self.appdata / "JetBrains" / "IdeaIC2026.1" / "options" / "recentProjects.xml"
        jb.parent.mkdir(parents=True)
        ms = int((self.now - dt.timedelta(minutes=5)).timestamp() * 1000)
        jb.write_text(f'<application><component name="RecentProjectsManager"><option name="additionalInfo"><map>'
                      f'<entry key="{self.main.as_posix()}"><value><RecentProjectMetaInfo>'
                      f'<option name="activationTimestamp" value="{ms}" /></RecentProjectMetaInfo></value></entry>'
                      f'</map></option></component></application>', encoding="utf-8")

    def test_FR_DEV3_AC_1_this_computers_sessions_work_in_progress_branches_and_ide_windows_are_listed(self):
        self.make_local()
        before_tree, before_ledger = tree(self.main), len(self.p.ledger().records())
        v = devlive_view.project_view(self.p, fresh=True)
        rows = {r["harness"]: r for r in v["rows"]}
        self.assertIn("claude-code", rows)
        cc = rows["claude-code"]
        self.assertEqual(cc["machine"], devlive.this_name(self.factory))
        self.assertTrue(cc["here"])
        self.assertEqual((cc["folder"], cc["files"]), ("main", ["app.py"]))
        self.assertEqual(cc["test"]["outcome"], "failed")
        self.assertEqual((cc["test"]["passed"], cc["test"]["failed"]), (41, 2))
        self.assertTrue(cc["started_at"] and cc["last_active_at"])
        self.assertLessEqual(len(cc["last_prompt"] or ""), 143)
        self.assertIn("codex", rows)
        self.assertTrue(v["wip"] and v["wip"][0]["reading"]["measured"])               # uncommitted, measured
        names = {b["name"] for g in v["branches"] for b in g["branches"] or []}
        self.assertIn("feat-cart", names)
        apps = {w["app"] for w in v["ide"]}
        self.assertTrue({"vscode", "jetbrains"} <= apps, v["ide"])
        self.assertEqual(tree(self.main), before_tree)                                 # nothing of it changed
        self.assertEqual(len(self.p.ledger().records()), before_ledger)


class OtherMachinesTest(ViewCase):
    def setUp(self):
        super().setUp()
        machine(self.factory)
        devlive_reading.set_reading(self.factory, "build-server", on=True, person="Aino", persona="it")
        self.remote = self.tmp / "remote"

    def pull(self) -> None:
        devlive_remote.pull(self.factory, "build-server", runner=ProbeHere(self.remote), force=True)
        devlive.clear_cache()
        agent_sessions.clear_cache()

    def test_FR_DEV3_AC_4_sessions_elsewhere_are_attributed_by_folder_and_an_unknown_one_waits_to_be_mapped(self):
        self.p.write("adopted.json", {"source": str(self.main), "source_kind": "path",
                                      "origin": "dev@build-server.example.com:~/src/shop"})   # its origin there
        project_origin.clear_cache()
        remote_home(self.remote, cwd=REMOTE_CWD, sid="aaaa0000-0000-4000-8000-000000000001")
        remote_home(self.remote, cwd="/home/dev/src", sid="aaaa0000-0000-4000-8000-000000000002",   # the folder above
                    touched="shop/app/cart.py")
        remote_home(self.remote, cwd="/home/dev/src/shop-docs", sid="aaaa0000-0000-4000-8000-000000000003")
        remote_home(self.remote, cwd="/home/dev/elsewhere", sid="aaaa0000-0000-4000-8000-000000000004")
        devlive_reading.map_folder(self.p, machine="build-server", path="/home/dev/src/shop-docs", person="Aino",
                                   persona="developer")
        self.pull()
        rows = devlive.attributed(self.factory, "build-server", here=False, now=time.time())
        by = {str(r.get("session") or r.get("id"))[-1]: r for r in rows}
        self.assertEqual(by["1"]["pid"], self.p.pid)
        self.assertEqual(by["3"]["pid"], self.p.pid)
        self.assertIn("build-server", by["3"]["matched_by"])
        self.assertEqual((by["1"]["pid"], by["1"]["match"]), (self.p.pid, "same"))   # its origin there, ~/src/shop
        self.assertEqual((by["2"]["pid"], by["2"]["match"]), (self.p.pid, "parent"))  # the folder above, ~ expanded
        self.assertIn("1 file under", by["2"]["matched_by"])
        self.assertIsNone(by["4"]["pid"])
        # a working copy elsewhere on the machine whose git remote is the project's origin
        clone = "/home/dev/clones/shop-copy"
        at = self.stamp(1)
        recs = [devlive_contract.normalise(e, machine="build-server", person="Aino", source="ssh", now=time.time())
                for e in (event(at, session="aaaa0000-0000-4000-8000-000000000005", harness="claude-code", cwd=clone),
                          event(at, "git.state", session=None, harness="git", cwd=clone,
                                git={"branch": "main", "remote": "dev@build-server.example.com:~/src/shop"}))]
        kept = [{k: v for k, v in r.items() if k != "dropped"} for r in recs]
        devlive_store.add(self.factory, "build-server", kept, now=time.time())
        devlive.clear_cache()
        rows = devlive.attributed(self.factory, "build-server", here=False, now=time.time())
        by = {str(r.get("session") or r.get("id"))[-1]: r for r in rows}
        self.assertEqual((by["5"]["pid"], by["5"]["match"]), (self.p.pid, "origin"))
        self.assertEqual(by["5"]["matched_by"], "its repository's origin")
        across = devlive_across.across(self.factory, persona="developer")
        self.assertEqual([u["cwd"] for u in across["unattributed"] if "elsewhere" in u["cwd"]], ["/home/dev/elsewhere"])
        with self.assertRaises(DecisionRefused):
            devlive_reading.map_folder(self.p, machine="build-server", path="/home/dev/elsewhere", person="Aino",
                                       persona="business_owner")
        devlive_reading.map_folder(self.p, machine="build-server", path="/home/dev/elsewhere", person="Aino",
                                   persona="it")
        logged = self.p.ledger().of_kind(devlive_reading.MAPPED)[-1]["event"]["payload"]
        self.assertEqual((logged["machine"], logged["folder"]), ("build-server", "elsewhere"))
        self.assertNotIn("/home/dev", json.dumps(logged))                              # the base name only
        devlive.clear_cache()
        rows = devlive.attributed(self.factory, "build-server", here=False, now=time.time())
        self.assertEqual({str(r.get("session") or r.get("id"))[-1]: r["pid"] for r in rows}["4"], self.p.pid)  # and every later one

    def test_FR_DEV3_AC_5_the_top_page_says_who_works_on_what_where_and_the_swarm_has_each_lane_once(self):
        claude_session(self.agent_home, self.main, SID, started=self.now - dt.timedelta(hours=1),
                       last=self.now - dt.timedelta(minutes=1))
        devlive_reading.map_folder(self.p, machine="build-server", path=REMOTE_CWD, person="Aino", persona="it")
        remote_home(self.remote)
        self.pull()
        machine(self.factory, "cloud-box", reach="https")
        devlive_store.add(self.factory, "cloud-box", [devlive_contract.normalise(
            event(self.stamp(2), session="oc-7", project=self.p.pid, cwd=None), machine="cloud-box", person="Bea",
            source="relay", now=time.time()) | {"scope": [self.p.pid]}], now=time.time())
        devlive.clear_cache()
        top = devlive_across.across(self.factory, persona="developer")
        self.assertIn("across 3 computers", top["said"])
        self.assertEqual([g["project"] for g in top["projects"]], [self.p.pid])
        machines = {m["machine"]: m for m in top["machines"]}
        self.assertEqual(machines[devlive.this_name(self.factory)]["word"], "Read on this computer")
        self.assertEqual(machines["build-server"]["word"], "Read over ssh")
        self.assertEqual(machines["cloud-box"]["word"], "Reports live")
        actives = [r["active"] for r in top["rows"]]
        self.assertEqual(actives, sorted(actives, reverse=True))                      # active first
        view = swarm.view(self.p)
        lanes = [l for l in view["lanes"] if l.get("session")]
        self.assertEqual(len({l["key"] for l in lanes}), len(lanes))                  # each lane once
        away = [l for l in lanes if l.get("machine") == "build-server"]
        self.assertEqual(len(away), 1)
        self.assertEqual((away[0]["reach"]["level"], away[0]["reach"]["fix"]["label"]),
                         ("by_ask", "Ask the agent there"))
        self.assertIn("on build-server", away[0]["sub"])

    def test_FR_DEV3_AC_6_who_may_write_and_what_applies_where(self):
        from kernel import machines

        with self.assertRaises(DecisionRefused):
            devlive_reading.set_reading(self.factory, "build-server", on=False, person="Aino", persona="operations")
        machines.add(self.factory, {"name": "laptop", "reach": "hand"}, person="Aino", persona="it")
        with self.assertRaises(DecisionRefused):                                     # ssh machines only
            devlive_reading.set_reading(self.factory, "laptop", on=True, person="Aino", persona="it")
        with mock.patch("kernel.teams.is_solo", return_value=False):
            with self.assertRaises(DecisionRefused):                                 # a team: IT's alone
                devlive_reading.set_reading(self.factory, "build-server", on=False, person="Aino", persona="developer")
            with self.assertRaises(DecisionRefused):
                devlive_remote.import_lines(self.factory, "laptop", b"", person="Aino", persona="developer")
            with self.assertRaises(DecisionRefused):
                devlive_store.forget(self.factory, "laptop", person="Aino", persona="developer")
            devlive_reading.map_folder(self.p, machine="build-server", path="/srv/shop", person="Aino",
                                       persona="developer")                             # a mapping: developer or IT
        logged = [r["event"]["payload"] for r in __import__("kernel.learn", fromlist=["x"]).factory_project(
            self.factory).ledger().of_kind(devlive_reading.SET)]
        self.assertTrue(logged)
        self.assertNotIn("example.com", json.dumps(logged))                           # never an address
        before = {p.pid: len(p.ledger().records()) for p in self.factory.projects()}
        remote_home(self.remote)
        self.pull()                                                                   # a read records nothing
        devlive_view.project_view(self.p)
        self.assertEqual({p.pid: len(p.ledger().records()) for p in self.factory.projects()}, before)
        rows = {s["id"]: s for s in scope_table.rows(self.factory, self.p)}
        self.assertEqual((rows["devlive_reading"]["source"], rows["devlive_reading"]["scopes"]),
                         ("home", ["default", "home"]))
        self.assertEqual(rows["devlive_tokens"]["source"], "default")                 # no live token yet
        self.assertEqual((rows["devlive_folders"]["source"], rows["devlive_folders"]["scopes"]),
                         ("project", ["project"]))
