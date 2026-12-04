"""FR-RMN1-AC-8: the remote hook (kernel/nudge_remote_hook.py) is one standard-library file for Python 3.8 that a
machine runs as its agent's hook: through a real cockpit server it prints the nudges for its session as the hook's
output; with no token, a broken cockpit or a refusal it prints nothing and exits 0; it asks at most once a minute on
a tool call; https only (loopback http for this test); the token never printed."""

from __future__ import annotations

import ast
import io
import json
import sys
import time
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).parent))

from test_nudge_pull import DANA, SESSION, PullCase  # noqa: E402

from kernel import nudge  # noqa: E402
from kernel import nudge_remote_hook as hook  # noqa: E402

FILE = Path(hook.__file__)
STDLIB = {"__future__", "argparse", "json", "os", "sys", "tempfile", "time", "urllib"}


class HookFileTest(unittest.TestCase):
    def test_FR_RMN1_AC_8_the_hook_is_python_3_8_and_the_standard_library_only(self):
        tree = ast.parse(FILE.read_text(encoding="utf-8"), feature_version=(3, 8))
        used = {(n.module or "").split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.ImportFrom)}
        used |= {a.name.split(".")[0] for n in ast.walk(tree) if isinstance(n, ast.Import) for a in n.names}
        self.assertLessEqual(used, STDLIB)

    def test_FR_RMN1_AC_8_no_token_or_a_plain_http_cockpit_prints_nothing_and_exits_0(self):
        out = io.StringIO()
        stdin = io.StringIO(json.dumps({"session_id": SESSION}))
        self.assertEqual(hook.run(["--pid", "x", "--event", "Stop"], stdin, out, {}), 0)
        stdin = io.StringIO(json.dumps({"session_id": SESSION}))
        env = {"RIHMA_PULL_TOKEN": "np_x", "RIHMA_COCKPIT": "http://rihmasto.example.com"}
        self.assertEqual(hook.run(["--pid", "x", "--event", "Stop"], stdin, out, env), 0)
        self.assertEqual(out.getvalue(), "")

    def test_FR_RMN1_AC_8_a_tool_call_asks_at_most_once_a_minute(self):
        sid = "rate-" + str(int(time.time()))
        now = time.time()
        self.assertTrue(hook.due("PostToolUse", sid, now))
        self.assertFalse(hook.due("PostToolUse", sid, now + 10))
        self.assertTrue(hook.due("Stop", sid, now + 10))                  # a stop always asks


class HookRoundTest(PullCase):
    def run_hook(self, token, event="UserPromptSubmit", cockpit=None):
        out, err = io.StringIO(), io.StringIO()
        env = {"RIHMA_PULL_TOKEN": token, "RIHMA_COCKPIT": cockpit or self.origin}
        with mock.patch.object(sys, "stderr", err):
            code = hook.run(["--pid", self.p.pid, "--event", event], io.StringIO(json.dumps(
                {"session_id": SESSION, "cwd": "/srv/trainer"})), out, env)
        return code, out.getvalue(), err.getvalue()

    def test_FR_RMN1_AC_8_the_hook_prints_the_sessions_nudge_as_its_own_output(self):
        tok = self.pull_token()["token"]
        nudge.create(self.p, to="claude-code", text="Lower the learning rate", **DANA)
        code, out, err = self.run_hook(tok)
        self.assertEqual(code, 0, err)
        self.assertIn("Lower the learning rate", json.loads(out)["hookSpecificOutput"]["additionalContext"])
        self.assertNotIn(tok, out + err)
        code, out, _ = self.run_hook(tok)
        self.assertEqual((code, out), (0, ""))                             # nothing more waits: nothing printed
        code, out, err = self.run_hook("np_" + "C" * 43)                  # refused: silent, exit 0
        self.assertEqual((code, out), (0, ""))
        self.assertNotIn("np_CCC", err)
        code, out, _ = self.run_hook(tok, cockpit="http://127.0.0.1:9")    # nobody listens: silent, exit 0
        self.assertEqual((code, out), (0, ""))


if __name__ == "__main__":
    unittest.main()
