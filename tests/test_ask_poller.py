"""FR-XAG2-AC-8: the ask poller (tools/rihma_ask_poller.py) is one standard-library file for Python 3.8 that fetches an
agent's asks through a real cockpit server with its inbox token, drops each as a file, posts the answers written
beside them, and never prints the token; https only, http on loopback for this test."""

from __future__ import annotations

import ast
import io
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "tools"))

import rihma_ask_poller as poller  # noqa: E402
from test_ask_inbox import InboxCase  # noqa: E402

from kernel import asks  # noqa: E402

FILE = Path(__file__).resolve().parent.parent / "tools" / "rihma_ask_poller.py"
STDLIB = {"__future__", "argparse", "json", "os", "re", "subprocess", "sys", "time", "urllib"}


class PollerFileTest(unittest.TestCase):
    def test_FR_XAG2_AC_8_the_poller_is_python_3_8_and_the_standard_library_only(self):
        tree = ast.parse(FILE.read_text(encoding="utf-8"), feature_version=(3, 8))
        used = {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        used |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertLessEqual(used, STDLIB)

    def test_FR_XAG2_AC_8_https_only_and_no_token_no_round(self):
        self.assertTrue(poller.allowed("https://rihmasto.example.com"))
        self.assertTrue(poller.allowed("http://127.0.0.1:8787"))
        self.assertFalse(poller.allowed("http://rihmasto.example.com"))
        said = []
        self.assertEqual(poller.main(["--url", "https://x.example.com", "--drop", "d", "--once"], {}, said.append), 2)
        self.assertIn("set RIHMA_ASK_TOKEN", said[0])
        self.assertEqual(poller.main(["--url", "http://x.example.com", "--drop", "d", "--once"],
                                     {"RIHMA_ASK_TOKEN": "xq_x"}, said.append), 2)


class PollerRoundTest(InboxCase):
    def test_FR_XAG2_AC_8_one_round_drops_the_asks_and_posts_the_answers_written_beside_them(self):
        tok = self.inbox()["token"]
        a1 = self.put()
        folder = self.tmp / "drop"
        said: list[str] = []
        args = ["--url", self.origin, "--drop", str(folder), "--once"]
        self.assertEqual(poller.main(args, {"RIHMA_ASK_TOKEN": tok}, said.append), 0)
        stem = f"{self.p.pid}__{a1['id']}"
        dropped = (folder / f"{stem}.md").read_text(encoding="utf-8")
        self.assertIn("run the suite and report the failures", dropped)
        self.assertIn(f"{stem}.answer.md", dropped)
        (folder / f"{stem}.answer.md").write_text("all green", encoding="utf-8")
        self.assertEqual(poller.main(args, {"RIHMA_ASK_TOKEN": tok}, said.append), 0)
        self.assertEqual(asks.get(self.p, a1["id"])["state"], "answered")
        self.assertTrue((folder / f"{stem}.answer.sent.md").is_file())
        self.assertTrue(any("1 answer(s) posted" in s for s in said))
        self.assertFalse(any(tok in s for s in said))                       # never printed
        out = io.StringIO()
        self.assertEqual(poller.main(args, {"RIHMA_ASK_TOKEN": "xq_" + "B" * 43}, out.write), 1)   # refused: one line
        self.assertNotIn("xq_BBBB", out.getvalue())

    def test_FR_XAG2_AC_8_drop_rejects_traversal_and_separates_asks_across_projects(self):
        folder = self.tmp / "safe-drop"
        poller.drop(str(folder), [
            {"project": self.p.pid, "ask": "../escaped", "text": "escape attempt"},
            {"project": "../bad", "ask": "AK-0001", "text": "bad project"},
        ])
        self.assertFalse((self.tmp / "escaped.md").exists())
        self.assertEqual(list(folder.iterdir()), [])
        # wildcard token across two projects with identical per-project ask ids (AK-0001)
        tok = self.inbox(projects=["*"])["token"]
        a_p = self.put(project=self.p, text="check webshop build")
        a_q = self.put(project=self.q, text="check orders build")
        self.assertEqual(a_p["id"], a_q["id"])
        said: list[str] = []
        args = ["--url", self.origin, "--drop", str(folder), "--once"]
        self.assertEqual(poller.main(args, {"RIHMA_ASK_TOKEN": tok}, said.append), 0)
        stem_p, stem_q = f"{self.p.pid}__{a_p['id']}", f"{self.q.pid}__{a_q['id']}"
        self.assertIn("check webshop build", (folder / f"{stem_p}.md").read_text(encoding="utf-8"))
        self.assertIn("check orders build", (folder / f"{stem_q}.md").read_text(encoding="utf-8"))
        (folder / f"{stem_p}.answer.md").write_text("webshop green", encoding="utf-8")
        (folder / f"{stem_q}.answer.md").write_text("orders green", encoding="utf-8")
        self.assertEqual(poller.main(args, {"RIHMA_ASK_TOKEN": tok}, said.append), 0)
        self.assertEqual(asks.get(self.p, a_p["id"])["answer"]["text"], "webshop green")
        self.assertEqual(asks.get(self.q, a_q["id"])["answer"]["text"], "orders green")

    def test_FR_XAG2_AC_8_run_pipes_each_ask_to_the_command_and_posts_its_output(self):
        tok = self.inbox()["token"]
        a1 = self.put(text="count the passing tests")
        cmd = f'"{sys.executable}" -c "import sys; body = sys.stdin.read(); print(\'ran:\', body.splitlines()[0])"'
        said: list[str] = []
        args = ["--url", self.origin, "--run", cmd, "--once"]
        self.assertEqual(poller.main(args, {"RIHMA_ASK_TOKEN": tok}, said.append), 0)
        got = asks.get(self.p, a1["id"])
        self.assertEqual(got["state"], "answered")
        self.assertIn(f"ran: # Rihmasto ask {a1['id']}", got["answer"]["text"])
        self.assertTrue(any("1 answer(s) posted" in s for s in said))


if __name__ == "__main__":
    unittest.main()
