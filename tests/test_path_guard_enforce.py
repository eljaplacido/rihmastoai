"""The path guard enforced at the agent and at the gate (M-013, FR-PTH1): a connected Claude Code session's edit of a
forbidden path is denied before it runs and one outside the allowed paths is asked of the person, from the guard's
small cache; the ledger records the glob and the session, never content; a hook that cannot read the guard lets the
edit run and exits 0; the gate fails a change that touches a forbidden path unless an approved enforcement card names
its commit. Invented folders, sessions and repositories only.
"""

from __future__ import annotations

import io
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))

from agent_connect_fixture import WHO, ConnectCase  # noqa: E402

from kernel import (  # noqa: E402
    agent_hook_fast,
    governance_holds_chat,
    ide_connect,
    path_guard,
    path_guard_enforce,
)
from kernel.gate import GateResult, Signal  # noqa: E402

SESSION = "9a9a9a9a-0000-4000-8000-000000000001"


def fake_run(*a, **k):
    return type("R", (), {"returncode": 0, "stdout": "", "stderr": ""})()


def git(cwd, *args) -> str:
    return subprocess.run(["git", "-c", "user.name=t", "-c", "user.email=t@example.invalid", *args], cwd=cwd,
                          check=True, capture_output=True, text=True, timeout=60).stdout.strip()


class AtTheAgent(ConnectCase):
    def guard(self) -> None:
        path_guard.set_policy(self.p, allowed_paths=["src/**", "tests/**"], forbidden_paths=["secrets/**", "*.pem"],
                              **WHO)

    def hook(self, payload: dict, home=None) -> dict | None:
        out, old = io.StringIO(), sys.stdout
        sys.stdout = out
        try:
            code = agent_hook_fast.main(["--home", str(home or self.factory.home), "--pid", self.p.pid, "--harness",
                                         "claude-code", "--event", "PreToolUse"], stdin=io.StringIO(json.dumps(payload)))
        finally:
            sys.stdout = old
        self.assertEqual(code, 0)
        return json.loads(out.getvalue()) if out.getvalue().strip() else None

    def edit(self, rel: str, tool: str = "Edit") -> dict:
        return {"session_id": SESSION, "cwd": str(self.main), "tool_name": tool,
                "tool_input": {"file_path": str(self.main / rel), "new_string": "do not record me"}}

    def test_FR_PTH1_AC_1_setting_the_guard_keeps_the_hooks_cache(self):
        self.guard()
        cache = json.loads(self.p.path(path_guard_enforce.FILE).read_text(encoding="utf-8"))
        self.assertEqual(cache["forbidden"], ["secrets/**", "*.pem"])
        self.assertIn(str(self.main), cache["roots"])
        path_guard.set_policy(self.p, allowed_paths=[], forbidden_paths=[], **WHO)
        self.assertFalse(self.p.path(path_guard_enforce.FILE).exists())

    def test_FR_PTH1_AC_2_a_forbidden_edit_is_denied_an_outside_one_asked_an_allowed_one_runs(self):
        self.guard()
        deny = self.hook(self.edit("secrets/keys.txt"))["hookSpecificOutput"]
        self.assertEqual(deny["permissionDecision"], "deny")
        self.assertIn("forbidden by the project's path guard", deny["permissionDecisionReason"])
        self.assertIn("escalation in the agent channel", deny["permissionDecisionReason"])
        ask = self.hook(self.edit("docs/readme.md", "Write"))["hookSpecificOutput"]
        self.assertEqual(ask["permissionDecision"], "ask")
        self.assertIsNone(self.hook(self.edit("src/app.py")))
        self.assertIsNone(self.hook(self.edit("secrets/keys.txt", "Bash")))          # not an edit: not answered
        rel_deny = self.hook({"session_id": SESSION, "cwd": str(self.main), "tool_name": "Edit",
                              "tool_input": {"file_path": "secrets/k.txt"}})
        self.assertIsNotNone(rel_deny)
        self.assertEqual(rel_deny["hookSpecificOutput"]["permissionDecision"], "deny")
        rel_ask = self.hook({"session_id": SESSION, "cwd": str(self.main), "tool_name": "Write",
                             "tool_input": {"file_path": "docs/notes.md"}})
        self.assertIsNotNone(rel_ask)
        self.assertEqual(rel_ask["hookSpecificOutput"]["permissionDecision"], "ask")
        recs = [r["event"]["payload"] for r in self.p.ledger().of_kind("path_guard_blocked")]
        self.assertEqual([(r["decision"], r["glob"]) for r in recs], [("deny", "secrets/**"),
                                                                       ("ask", "outside src/**, tests/**"),
                                                                       ("deny", "secrets/**"),
                                                                       ("ask", "outside src/**, tests/**")])
        self.assertNotIn("do not record me", json.dumps(recs))

    def test_FR_PTH1_AC_3_a_broken_home_or_cache_lets_the_edit_run_and_exits_0(self):
        self.guard()
        self.p.path(path_guard_enforce.FILE).write_text("{not json", encoding="utf-8")
        self.assertIsNone(self.hook(self.edit("secrets/keys.txt")))
        done = subprocess.run([sys.executable, "-I", agent_hook_fast.__file__, "--home", str(self.tmp / "nowhere"),
                               "--pid", self.p.pid, "--harness", "claude-code", "--event", "PreToolUse"],
                              input=json.dumps(self.edit("secrets/keys.txt")), capture_output=True, text=True,
                              timeout=60)
        self.assertEqual((done.returncode, done.stdout), (0, ""))

    def test_FR_PTH1_AC_3_whether_it_is_enforced_is_said_per_folder_and_asked_of_rihma(self):
        self.guard()
        got = path_guard_enforce.enforced(self.p)
        self.assertFalse(got["enforced"])
        self.assertIn("Reconnect to enforce", got["said"])
        ide_connect.connect(self.p, tool="claude", run=fake_run, which=lambda n: "claude", **WHO)
        got = path_guard_enforce.enforced(self.p)
        self.assertTrue(got["enforced"], got)
        a = governance_holds_chat.answer(self.factory, "is the path guard enforced", self.p, "developer")
        self.assertIn("Enforced on connected sessions", a["answer"])
        self.assertEqual(a["navigate"]["control"], "path_guard_enforced")


class AtTheGate(ConnectCase):
    def test_FR_PTH1_AC_4_a_change_touching_a_forbidden_path_is_a_violation_unless_an_approved_card_names_it(self):
        repo = self.tmp / "repo"
        repo.mkdir()
        git(repo, "init", "-q")
        (repo / "app.py").write_text("x = 1\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "one")
        base = git(repo, "rev-parse", "HEAD")
        (repo / "secrets").mkdir()
        (repo / "secrets" / "keys.txt").write_text("placeholder\n", encoding="utf-8")
        git(repo, "add", "-A")
        git(repo, "commit", "-q", "-m", "two")
        head = git(repo, "rev-parse", "HEAD")
        path_guard.set_policy(self.p, forbidden_paths=["secrets/**"], **WHO)
        out = path_guard_enforce.at_gate(self.p, repo, base, head, GateResult("T-1", base, head,
                                                                              [Signal("tests", "passed")]))
        self.assertEqual(out.verdict, "violation")
        self.assertTrue(any("secrets/keys.txt" in o for o in out.objections))
        from kernel.canon import Canon

        canon = Canon(self.p)
        cid = canon.card("enforcement", f"Allow the key file at {head[:12]}", refs={"commit": head})["id"]
        canon.decide(cid, "approve", reason="a placeholder, reviewed", person="Aino Example", persona="compliance")
        again = path_guard_enforce.at_gate(self.p, repo, base, head, GateResult("T-1", base, head,
                                                                                [Signal("tests", "passed")]))
        self.assertEqual(again.verdict, "passed")


if __name__ == "__main__":
    import unittest

    unittest.main()
